//
//  ChatView.swift
//  messanger
//

import SwiftUI
import Combine
import UniformTypeIdentifiers

struct ChatView: View {
    @EnvironmentObject private var ui: MainViewModel
    @EnvironmentObject private var realtime: RealtimeClient
    @Environment(\.scenePhase) private var scenePhase

    let conversation: Conversation
    let currentUser: User
    let imageStore: ImageStore
    private let conversationStore: ConversationStore

    @StateObject private var chat: ChatStore
    @State private var editingMessage: Message?
    @State private var messagePendingDelete: Message?
    @State private var isFileImporterPresented = false
    @State private var attachmentError: String?
    @State private var isNearBottom = true

    init(
        conversation: Conversation,
        currentUser: User,
        environment: AppEnvironment
    ) {
        self.conversation = conversation
        self.currentUser = currentUser
        self.imageStore = environment.imageStore
        self.conversationStore = environment.conversations
        _chat = StateObject(wrappedValue: ChatStore(
                conversation: conversation,
                currentUser: currentUser,
                api: environment.api,
                conversationStore: environment.conversations,
                realtime: environment.realtime
            ))
    }

    var body: some View {
        HStack(spacing: 0) {
            VStack(spacing: 0) {
                header
                Divider().opacity(0.5)
                messageList
                if let attachmentError {
                    ErrorBanner(
                        message: attachmentError,
                        retryTitle: "OK",
                        onRetry: { self.attachmentError = nil },
                        onDismiss: { self.attachmentError = nil }
                    )
                    .padding(.vertical, 4)
                }
                if let errorMessage = chat.errorMessage {
                    ErrorBanner(
                        message: errorMessage,
                        onRetry: {
                            Task {
                                if chat.attachment != nil { await chat.send() }
                                else { await chat.load() }
                            }
                        },
                        onDismiss: { chat.errorMessage = nil }
                    )
                    .padding(.vertical, 4)
                }
                if let reply = chat.replyTo {
                    replyBanner(for: reply)
                }
                if let typingText {
                    Text(typingText)
                        .font(.caption)
                        .foregroundStyle(.secondary)
                        .frame(maxWidth: .infinity, alignment: .leading)
                        .padding(.horizontal, 14)
                }
                ComposerView(
                    chat: chat,
                    onAttach: { isFileImporterPresented = true }
                )
            }
            if ui.isInfoPanelVisible {
                ChatInfoPanel(
                    conversation: conversation,
                    currentUser: currentUser,
                    messages: chat.messages,
                    imageStore: imageStore
                )
                .transition(.move(edge: .trailing))
            }
        }
        .task {
            chat.imageDeleted = { id in
                Task { await imageStore.remove(messageID: id) }
            }
            conversationStore.setVisible(scenePhase == .active ? conversation.id : nil)
            await chat.load()
        }
        .onDisappear {
            chat.stopTyping()
            if conversationStore.visibleConversationID == conversation.id {
                conversationStore.setVisible(nil)
            }
        }
        .onChange(of: scenePhase) {
            conversationStore.setVisible(scenePhase == .active ? conversation.id : nil)
            if scenePhase != .active { chat.stopTyping() }
        }
        .sheet(item: $editingMessage) { message in
            EditMessageSheet(message: message) { newText in
                await chat.edit(message, content: newText)
            }
        }
        .alert(
            "Delete message?",
            isPresented: Binding(
                get: { messagePendingDelete != nil },
                set: { if !$0 { messagePendingDelete = nil } }
            ),
            presenting: messagePendingDelete
        ) { message in
            Button("Delete", role: .destructive) {
                Task { await chat.delete(message) }
            }
            Button("Cancel", role: .cancel) {}
        } message: { _ in
            Text("This message will be permanently deleted. This cannot be undone.")
        }
        .fileImporter(
            isPresented: $isFileImporterPresented,
            allowedContentTypes: [.jpeg, .png, .webP],
            allowsMultipleSelection: false
        ) { result in
            handleFileImport(result)
        }
    }

    // MARK: - Header

    private var header: some View {
        HStack(spacing: 12) {
            Button {
                withAnimation(.easeInOut(duration: 0.2)) {
                    ui.isChatListVisible.toggle()
                }
            } label: {
                Image(systemName: "sidebar.left")
                    .font(.system(size: 15, weight: .semibold))
                    .foregroundStyle(ui.isChatListVisible ? Color.accentColor : .primary)
            }
            .buttonStyle(.plain)
            .help(ui.isChatListVisible ? "Hide chat list" : "Show chat list")

            AvatarView(
                conversation: conversation,
                currentUserID: currentUser.id,
                size: 34,
                isOnline: conversation.type == .direct
                    ? conversation.otherParticipant(currentUserID: currentUser.id).flatMap { realtime.isOnline($0.id) }
                    : nil
            )

            VStack(alignment: .leading, spacing: 1) {
                Text(conversation.title(currentUserID: currentUser.id))
                    .font(.system(size: 14, weight: .semibold))
                    .lineLimit(1)

                Text(conversation.type == .direct
                     && conversation.otherParticipant(currentUserID: currentUser.id).flatMap({ realtime.isOnline($0.id) }) == true
                     ? "Online" : chat.subtitle)
                    .font(.system(size: 10))
                    .foregroundStyle(.secondary)
                    .lineLimit(1)
            }

            Spacer()

            Button {
                withAnimation(.easeInOut(duration: 0.2)) {
                    ui.isInfoPanelVisible.toggle()
                }
            } label: {
                Image(systemName: "sidebar.right")
                    .font(.system(size: 15, weight: .semibold))
                    .foregroundStyle(ui.isInfoPanelVisible ? Color.accentColor : .primary)
            }
            .buttonStyle(.plain)
            .help(ui.isInfoPanelVisible ? "Hide chat info" : "Show chat info")

            Button {
                Task { await chat.load() }
            } label: {
                Image(systemName: "arrow.clockwise")
            }
            .buttonStyle(.plain)
            .keyboardShortcut("r", modifiers: .command)
            .help("Refresh messages (⌘R)")
            .disabled(chat.isLoading)
        }
        .padding(.horizontal, 14)
        .padding(.vertical, 10)
    }

    private var typingText: String? {
        let users = realtime.typingUsers[conversation.id, default: [:]].values
            .filter { $0.id != currentUser.id }
            .sorted { $0.id < $1.id }
        guard !users.isEmpty else { return nil }
        let names = users.map { $0.displayName.isEmpty ? $0.username : $0.displayName }
        return names.joined(separator: ", ") + (users.count == 1 ? " is typing…" : " are typing…")
    }

    // MARK: - Messages

    private var messageList: some View {
        ScrollViewReader { proxy in
            ScrollView {
                if chat.isLoading && chat.messages.isEmpty {
                    LoadingStateView(title: "Loading messages…")
                        .frame(minHeight: 240)
                } else if chat.messages.isEmpty {
                    EmptyStateView(
                        icon: "hand.wave",
                        title: "Start a conversation",
                        message: "Send the first message in this chat."
                    )
                } else {
                    LazyVStack(spacing: 2) {
                        ForEach(chat.messageSections) { section in
                            dayHeader(section.day)

                            ForEach(section.messages) { message in
                                MessageRowView(
                                    message: message,
                                    currentUser: currentUser,
                                    showsSenderName: conversation.type != .direct,
                                    imageStore: imageStore,
                                    onReply: { chat.beginReply(to: message) },
                                    onEdit: { editingMessage = message },
                                    onDelete: { messagePendingDelete = message },
                                    onReact: { reaction in
                                        Task { await chat.toggleReaction(reaction, on: message) }
                                    }
                                )
                                .id(message.id)
                            }
                        }

                        Color.clear
                            .frame(height: 1)
                            .id("bottom")
                    }
                    .padding(.horizontal, 12)
                    .padding(.vertical, 10)
                }
            }
            .onScrollGeometryChange(for: Bool.self) { geometry in
                geometry.contentSize.height - geometry.visibleRect.maxY < 100
            } action: { _, nearBottom in
                isNearBottom = nearBottom
            }
            .onAppear {
                scrollToBottom(proxy, animated: false)
            }
            .onChange(of: chat.messages.count) {
                if isNearBottom || chat.isSending || chat.isUploading
                    || chat.messages.last?.sender?.id == currentUser.id {
                    scrollToBottom(proxy, animated: true)
                }
            }
            .onChange(of: chat.isLoading) {
                if !chat.isLoading {
                    scrollToBottom(proxy, animated: false)
                }
            }
        }
    }

    private func dayHeader(_ day: Date) -> some View {
        HStack {
            Spacer()
            Text(DateFormatters.dayHeader(day))
                .font(.system(size: 10, weight: .medium))
                .foregroundStyle(.secondary)
                .padding(.horizontal, 9)
                .padding(.vertical, 3)
                .background(Color.primary.opacity(0.05), in: Capsule())
            Spacer()
        }
        .padding(.vertical, 8)
    }

    private func scrollToBottom(_ proxy: ScrollViewProxy, animated: Bool) {
        guard !chat.messages.isEmpty else { return }
        if animated {
            withAnimation(.easeOut(duration: 0.2)) {
                proxy.scrollTo("bottom", anchor: .bottom)
            }
        } else {
            proxy.scrollTo("bottom", anchor: .bottom)
        }
    }

    // MARK: - Reply

    private func replyBanner(for message: Message) -> some View {
        HStack(spacing: 8) {
            RoundedRectangle(cornerRadius: 1)
                .fill(Color.accentColor)
                .frame(width: 2, height: 26)

            VStack(alignment: .leading, spacing: 1) {
                Text("Replying to \(message.sender?.displayName ?? "Deleted user")")
                    .font(.system(size: 10, weight: .semibold))
                    .foregroundStyle(Color.accentColor)

                Text(message.isImage ? "Image" : (message.content ?? ""))
                    .font(.system(size: 11))
                    .foregroundStyle(.secondary)
                    .lineLimit(1)
            }

            Spacer()

            Button {
                chat.cancelReply()
            } label: {
                Image(systemName: "xmark")
                    .font(.system(size: 10, weight: .bold))
                    .foregroundStyle(.secondary)
            }
            .buttonStyle(.plain)
        }
        .padding(.horizontal, 14)
        .padding(.vertical, 6)
        .background(Color.primary.opacity(0.04))
    }

    // MARK: - Attachments

    private func handleFileImport(_ result: Result<[URL], Error>) {
        switch result {
        case .success(let urls):
            attachmentError = nil
            guard let url = urls.first else { return }
            let didAccess = url.startAccessingSecurityScopedResource()
            defer {
                if didAccess {
                    url.stopAccessingSecurityScopedResource()
                }
            }

            do {
                let values = try url.resourceValues(forKeys: [.fileSizeKey])
                guard let size = values.fileSize, size > 0, size <= ImageUpload.maximumBytes else {
                    attachmentError = "Choose a non-empty image up to 5 MiB."
                    return
                }
                let data = try Data(contentsOf: url)
                let contentType = try ImageUpload.contentType(for: data)
                Task {
                    await chat.sendImage(
                        data: data,
                        contentType: contentType,
                        filename: url.lastPathComponent
                    )
                }
            } catch let error as APIError {
                attachmentError = error.userMessage
            } catch {
                attachmentError = "Unable to read the file."
            }
        case .failure:
            attachmentError = "No file selected."
        }
    }
}

struct ChatPlaceholderView: View {
    var body: some View {
        EmptyStateView(
            icon: "bubble.left.and.bubble.right",
            title: "Select a chat",
            message: "Choose a conversation on the left or start a new one."
        )
    }
}
