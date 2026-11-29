//
//  ConversationStore.swift
//  messanger
//

import Foundation
import Combine

@MainActor
final class ConversationStore: ObservableObject {
    @Published private(set) var conversations: [Conversation] = []
    @Published private(set) var previews: [Int: Message] = [:]
    @Published private(set) var isLoading = false
    @Published private(set) var previewsLoading = false
    @Published private(set) var unreadIDs: Set<Int> = []
    @Published var errorMessage: String?
    @Published var search = ""
    @Published var selectedID: Int?

    private let api: APIClient
    private var previewsLoadedFor: Set<Int> = []
    private var cancellables: Set<AnyCancellable> = []
    private var previewTask: Task<Void, Never>?
    private var generation = UUID()
    private(set) var visibleConversationID: Int?

    init(api: APIClient) {
        self.api = api

        NotificationCenter.default.publisher(for: .sessionDidEnd)
            .sink { [weak self] _ in
                self?.reset()
            }
            .store(in: &cancellables)
    }

    var filteredConversations: [Conversation] {
        let query = search.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !query.isEmpty else { return conversations }
        return conversations.filter { conversation in
            conversation.searchText.contains { text in
                text.localizedCaseInsensitiveContains(query)
            }
        }
    }

    var selectedConversation: Conversation? {
        guard let selectedID else { return nil }
        return conversations.first { $0.id == selectedID }
    }

    func load(currentUserID: Int) async {
        guard !isLoading else { return }
        let generation = self.generation

        isLoading = true
        errorMessage = nil
        defer { if self.generation == generation { isLoading = false } }

        do {
            let loaded = try await api.conversations()
            try Task.checkCancellation()
            guard self.generation == generation else { return }
            conversations = sort(loaded)
            if let selectedID, !loaded.contains(where: { $0.id == selectedID }) {
                self.selectedID = nil
            }
            if !loaded.isEmpty {
                previewTask = Task { [weak self] in
                    await self?.loadPreviews(currentUserID: currentUserID)
                }
            }
        } catch let error as APIError {
            if self.generation == generation { errorMessage = error.userMessage }
        } catch is CancellationError {
            return
        } catch {
            errorMessage = "Unable to load chats."
        }
    }

    /// В API нет last_message, поэтому превью собираем из истории.
    /// Ограничение: только для первых 12 чатов и один раз на сессию.
    func loadPreviews(currentUserID: Int) async {
        guard !previewsLoading else { return }
        let generation = self.generation
        previewsLoading = true
        defer { if self.generation == generation { previewsLoading = false } }

        for conversation in conversations.prefix(12) {
            guard !Task.isCancelled, self.generation == generation else { return }
            guard !previewsLoadedFor.contains(conversation.id) else { continue }
            guard let messages = try? await api.messages(conversationID: conversation.id) else {
                continue
            }
            guard !Task.isCancelled, self.generation == generation else { return }
            previewsLoadedFor.insert(conversation.id)
            if let last = messages.last {
                registerPreview(last)
            }
        }
    }

    func registerPreview(_ message: Message) {
        let current = previews[message.conversationId]
        if current == nil || current!.id <= message.id {
            previews[message.conversationId] = message
        }
    }

    func setHistoryPreview(conversationID: Int, messages: [Message]) {
        previews[conversationID] = messages.last(where: { $0.id > 0 })
        markPreviewLoaded(conversationID: conversationID)
    }

    func setVisible(_ id: Int?) {
        visibleConversationID = id
        if let id { unreadIDs.remove(id) }
    }

    func apply(_ event: RealtimeEvent, currentUserID: Int) {
        switch event {
        case .messageCreated(let message):
            let isNew = (previews[message.conversationId]?.id ?? 0) < message.id
            registerPreview(message)
            if isNew, message.sender?.id != currentUserID, visibleConversationID != message.conversationId {
                unreadIDs.insert(message.conversationId)
            }
        case .messageUpdated(let message):
            if previews[message.conversationId]?.id == message.id {
                previews[message.conversationId] = message
            }
        case .messageDeleted(let conversationID, let messageID):
            if previews[conversationID]?.id == messageID {
                previews[conversationID] = nil
                previewsLoadedFor.remove(conversationID)
            }
        default: break
        }
    }

    func markPreviewLoaded(conversationID: Int) {
        previewsLoadedFor.insert(conversationID)
    }

    func createDirectConversation(username: String) async throws -> Conversation {
        let generation = self.generation
        let conversation = try await api.directConversation(withUsername: username)
        guard generation == self.generation else { throw CancellationError() }
        upsert(conversation)
        selectedID = conversation.id
        return conversation
    }

    func createGroup(name: String) async throws -> Conversation {
        let generation = self.generation
        let conversation = try await api.createGroup(name: name)
        guard generation == self.generation else { throw CancellationError() }
        upsert(conversation)
        selectedID = conversation.id
        return conversation
    }

    func upsert(_ conversation: Conversation) {
        if let index = conversations.firstIndex(where: { $0.id == conversation.id }) {
            conversations[index] = conversation
        } else {
            conversations.append(conversation)
            conversations = sort(conversations)
        }
    }

    func remove(conversationID: Int) {
        conversations.removeAll { $0.id == conversationID }
        previews[conversationID] = nil
        previewsLoadedFor.remove(conversationID)
        if selectedID == conversationID {
            selectedID = nil
        }
    }

    func reset() {
        generation = UUID()
        previewTask?.cancel()
        previewTask = nil
        isLoading = false
        previewsLoading = false
        unreadIDs = []
        visibleConversationID = nil
        conversations = []
        previews = [:]
        previewsLoadedFor = []
        selectedID = nil
        search = ""
        errorMessage = nil
    }

    private func sort(_ input: [Conversation]) -> [Conversation] {
        input.sorted { lhs, rhs in
            if lhs.type == .general { return rhs.type != .general }
            if rhs.type == .general { return false }
            return lhs.id < rhs.id
        }
    }
}

private extension Conversation {
    var searchText: [String] {
        var values: [String] = []
        if let name { values.append(name) }
        for participant in participants {
            values.append(participant.username)
            values.append(participant.displayName)
        }
        return values
    }
}
