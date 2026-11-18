//
//  ChatStore.swift
//  messanger
//

import Foundation
import Combine

struct MessageSection: Identifiable {
    let day: Date
    var messages: [Message]

    var id: Date { day }
}

@MainActor
final class ChatStore: ObservableObject {
    let conversation: Conversation
    let currentUser: User

    @Published private(set) var messages: [Message] = []
    @Published private(set) var isLoading = false
    @Published private(set) var isSending = false
    @Published private(set) var isUploading = false
    @Published private(set) var attachment: ImageUploadDraft?
    @Published var draft = ""
    @Published var replyTo: Message?
    @Published var errorMessage: String?

    private let api: APIClient
    private let conversationStore: ConversationStore
    private let realtime: RealtimeClient?
    private var cancellables: Set<AnyCancellable> = []
    private var bufferedEvents: [RealtimeEvent] = []
    private var sessionEnded = false
    private var temporaryID = -1
    private var pendingReactions: Set<Int> = []

    init(
        conversation: Conversation,
        currentUser: User,
        api: APIClient,
        conversationStore: ConversationStore,
        realtime: RealtimeClient? = nil
    ) {
        self.conversation = conversation
        self.currentUser = currentUser
        self.api = api
        self.conversationStore = conversationStore
        self.realtime = realtime
        realtime?.events.sink { [weak self] event in
            guard let self, !self.sessionEnded else { return }
            if self.isLoading { self.bufferedEvents.append(event) }
            self.apply(event)
        }.store(in: &cancellables)
        realtime?.didConnect.sink { [weak self] in
            Task { [weak self] in await self?.load() }
        }.store(in: &cancellables)
        NotificationCenter.default.publisher(for: .sessionDidEnd).sink { [weak self] _ in
            self?.sessionEnded = true
            self?.messages = []
            self?.draft = ""
            self?.replyTo = nil
            self?.attachment = nil
        }.store(in: &cancellables)
    }

    var title: String {
        conversation.title(currentUserID: currentUser.id)
    }

    var canSend: Bool {
        (!draft.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty || attachment != nil)
            && !isSending && !isUploading && !sessionEnded
    }

    var participantsWithoutMe: [User] {
        conversation.participants.filter { $0.id != currentUser.id }
    }

    var messageSections: [MessageSection] {
        var result: [MessageSection] = []
        for message in messages {
            let day = DateFormatters.dayKey(message.createdAt)
            if let lastIndex = result.indices.last, result[lastIndex].day == day {
                result[lastIndex].messages.append(message)
            } else {
                result.append(MessageSection(day: day, messages: [message]))
            }
        }
        return result
    }


    var subtitle: String {
        switch conversation.type {
        case .general:
            return "All users"
        case .group:
            let count = conversation.participants.count
            return "\(count) member\(count == 1 ? "" : "s")"
        case .direct:
            return "Direct message"
        case .unknown:
            return ""
        }
    }

    // MARK: - Loading

    func load() async {
        guard !isLoading, !sessionEnded else { return }

        isLoading = true
        errorMessage = nil
        bufferedEvents = []
        defer {
            isLoading = false
            if !sessionEnded {
                bufferedEvents.forEach(apply)
                conversationStore.setHistoryPreview(conversationID: conversation.id, messages: messages)
            }
            bufferedEvents = []
        }

        do {
            let history = try await api.messages(conversationID: conversation.id)
            try Task.checkCancellation()
            guard !sessionEnded else { return }
            messages = history + messages.filter { $0.id < 0 }
        } catch let error as APIError {
            if !sessionEnded { errorMessage = error.userMessage }
        } catch is CancellationError {
            return
        } catch {
            errorMessage = "Unable to load messages."
        }
    }

    // MARK: - Sending

    func send() async {
        guard canSend else { return }
        if let pending = attachment {
            let sent = await sendImage(
                data: pending.data, contentType: pending.contentType, filename: pending.filename
            )
            guard sent, !sessionEnded else { return }
            if attachment?.id == pending.id { attachment = nil }
        }
        await sendText()
    }

    func prepareAttachment(data: Data, filename: String) throws {
        guard !isUploading, !sessionEnded else { return }
        attachment = try ImageUploadDraft(data: data, filename: filename)
        errorMessage = nil
    }

    func removeAttachment() {
        guard !isUploading else { return }
        attachment = nil
    }

    private func sendText() async {
        let content = draft
        let trimmed = content.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty, !isSending, !sessionEnded else { return }
        realtime?.stopTyping()

        isSending = true
        errorMessage = nil
        defer { isSending = false }

        let optimistic = Message(
            id: nextTemporaryID(),
            conversationId: conversation.id,
            messageType: .text,
            sender: currentUser,
            content: content,
            image: nil,
            createdAt: Date(),
            replyTo: replyPreview(from: replyTo)
        )

        messages.append(optimistic)
        draft = ""
        let pendingReplyID = replyTo?.id
        let pendingReply = replyTo
        replyTo = nil

        do {
            let saved = try await api.sendMessage(
                conversationID: conversation.id,
                content: content,
                replyToID: pendingReplyID
            )
            guard !sessionEnded else { return }
            replaceOptimistic(optimistic, with: saved)
            conversationStore.registerPreview(saved)
        } catch let error as APIError {
            guard !sessionEnded else { return }
            messages.removeAll { $0.id == optimistic.id }
            if draft.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
                draft = content
                replyTo = pendingReply
            }
            errorMessage = error.userMessage
        } catch {
            guard !sessionEnded else { return }
            messages.removeAll { $0.id == optimistic.id }
            if draft.isEmpty { draft = content; replyTo = pendingReply }
            errorMessage = "Message not sent."
        }
    }

    @discardableResult
    func sendImage(data: Data, contentType: String, filename: String?) async -> Bool {
        guard !isUploading, !sessionEnded else { return false }
        realtime?.stopTyping()

        isUploading = true
        errorMessage = nil
        defer { isUploading = false }

        do {
            let saved = try await api.uploadImage(
                conversationID: conversation.id,
                data: data,
                contentType: contentType,
                filename: filename
            )
            guard !sessionEnded else { return false }
            appendIfNeeded(saved)
            conversationStore.registerPreview(saved)
            return true
        } catch let error as APIError {
            if !sessionEnded { errorMessage = error.userMessage }
        } catch {
            if !sessionEnded { errorMessage = "Image not sent." }
        }
        return false
    }

    private func replaceOptimistic(_ optimistic: Message, with saved: Message) {
        messages.removeAll { $0.id == optimistic.id }
        appendIfNeeded(saved)
    }

    private func appendIfNeeded(_ message: Message) {
        if let index = messages.firstIndex(where: { $0.id == message.id }) {
            messages[index] = message
        } else {
            messages.append(message)
            messages.sort { $0.createdAt < $1.createdAt || ($0.createdAt == $1.createdAt && $0.id < $1.id) }
        }
    }

    private func nextTemporaryID() -> Int {
        defer { temporaryID -= 1 }
        return temporaryID
    }

    private func replyPreview(from message: Message?) -> ReplyPreview? {
        guard let message else { return nil }
        return ReplyPreview(
            id: message.id,
            sender: message.sender,
            messageType: message.messageType,
            content: message.content,
            image: message.image
        )
    }

    // MARK: - Message actions

    func beginReply(to message: Message) {
        if message.id > 0 { replyTo = message }
    }

    func cancelReply() {
        replyTo = nil
    }

    func canEdit(_ message: Message) -> Bool {
        message.isText && message.isMine(userID: currentUser.id)
    }

    func canDelete(_ message: Message) -> Bool {
        message.isMine(userID: currentUser.id)
    }

    func edit(_ message: Message, content: String) async -> Bool {
        guard canEdit(message), message.id > 0, !sessionEnded else { return false }
        let trimmed = content.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else {
            errorMessage = "Message text cannot be empty."
            return false
        }

        do {
            let updated = try await api.editMessage(
                messageID: message.id,
                content: content
            )
            guard !sessionEnded else { return false }
            appendIfNeeded(updated)
            conversationStore.apply(.messageUpdated(updated), currentUserID: currentUser.id)
            return true
        } catch let error as APIError {
            errorMessage = error.userMessage
            return false
        } catch {
            errorMessage = "Unable to edit the message."
            return false
        }
    }

    func delete(_ message: Message) async {
        guard canDelete(message), message.id > 0, !sessionEnded else { return }
        do {
            try await api.deleteMessage(messageID: message.id)
            guard !sessionEnded else { return }
            apply(.messageDeleted(conversationID: conversation.id, messageID: message.id))
            conversationStore.setHistoryPreview(conversationID: conversation.id, messages: messages)
            if message.isImage {
                // Clear cached bytes even when realtime is unavailable.
                imageDeleted?(message.id)
            }
        } catch let error as APIError {
            errorMessage = error.userMessage
        } catch {
            errorMessage = "Unable to delete the message."
        }
    }

    func toggleReaction(_ reaction: String, on message: Message) async {
        guard message.id > 0, !sessionEnded else { return }
        guard MessageReaction.allowed.contains(reaction) else { return }
        guard !pendingReactions.contains(message.id) else { return }

        pendingReactions.insert(message.id)
        defer { pendingReactions.remove(message.id) }

        let hasReaction = (messages.first { $0.id == message.id } ?? message).reactions
            .first { $0.reaction == reaction }?
            .contains(userID: currentUser.id) ?? false

        do {
            let updated = hasReaction
                ? try await api.removeReaction(messageID: message.id)
                : try await api.setReaction(messageID: message.id, reaction: reaction)
            guard !sessionEnded else { return }
            appendIfNeeded(updated)
        } catch let error as APIError {
            errorMessage = error.userMessage
        } catch {
            errorMessage = "Unable to update the reaction."
        }
    }

    var imageDeleted: ((Int) -> Void)?

    func draftChanged() {
        realtime?.draftChanged(draft, conversationID: conversation.id)
    }

    func stopTyping() {
        realtime?.stopTyping()
    }

    func apply(_ event: RealtimeEvent) {
        guard !sessionEnded else { return }
        switch event {
        case .messageCreated(let message), .messageUpdated(let message):
            guard message.conversationId == conversation.id else { return }
            appendIfNeeded(message)
        case .messageDeleted(let id, let messageID):
            guard id == conversation.id else { return }
            messages.removeAll { $0.id == messageID }
            if replyTo?.id == messageID { replyTo = nil }
            for index in messages.indices where messages[index].replyTo?.id == messageID {
                messages[index] = messages[index].removingReply()
            }
        case .reactionUpdated(let id, let messageID, let reactions):
            guard id == conversation.id,
                  let index = messages.firstIndex(where: { $0.id == messageID }) else { return }
            messages[index].reactions = reactions
        default: break
        }
    }
}

private extension Message {
    func removingReply() -> Message {
        Message(
            id: id,
            conversationId: conversationId,
            messageType: messageType,
            sender: sender,
            content: content,
            image: image,
            createdAt: createdAt,
            editedAt: editedAt,
            replyTo: nil,
            reactions: reactions
        )
    }
}
