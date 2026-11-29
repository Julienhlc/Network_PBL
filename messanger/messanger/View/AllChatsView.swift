//
//  AllChatsView.swift
//  messanger
//

import SwiftUI
import Combine

enum ConversationFilter {
    case all
    case direct

    func includes(_ conversation: Conversation) -> Bool {
        switch self {
        case .all:
            return true
        case .direct:
            return conversation.type == .direct
        }
    }
}

struct AllChatsView: View {
    @EnvironmentObject private var auth: AuthStore
    @EnvironmentObject private var conversations: ConversationStore
    @EnvironmentObject private var realtime: RealtimeClient

    var filter: ConversationFilter = .all

    @State private var isNewChatPresented = false

    private var currentUserID: Int {
        auth.currentUser?.id ?? 0
    }

    private var visibleConversations: [Conversation] {
        conversations.filteredConversations.filter(filter.includes)
    }

    var body: some View {
        VStack(spacing: 0) {
            HStack {
                Text(filter == .all ? "All Chats" : "Direct")
                    .font(.system(size: 15, weight: .bold))

                Spacer()

                Button {
                    isNewChatPresented = true
                } label: {
                    Image(systemName: "square.and.pencil")
                        .font(.system(size: 16, weight: .semibold))
                        .foregroundStyle(.secondary)
                }
                .buttonStyle(.plain)
                .keyboardShortcut("n", modifiers: .command)
                .help("New Chat (⌘N)")
            }
            .padding(.horizontal, 16)
            .padding(.top, 14)
            .padding(.bottom, 8)

            HStack(spacing: 7) {
                Image(systemName: "magnifyingglass")
                    .font(.system(size: 11))
                    .foregroundStyle(.secondary)

                TextField("Search", text: $conversations.search)
                    .textFieldStyle(.plain)
                    .font(.system(size: 12))

                if !conversations.search.isEmpty {
                    Button {
                        conversations.search = ""
                    } label: {
                        Image(systemName: "xmark.circle.fill")
                            .font(.system(size: 11))
                            .foregroundStyle(.secondary)
                    }
                    .buttonStyle(.plain)
                }
            }
            .padding(.vertical, 7)
            .padding(.horizontal, 10)
            .background(Color.primary.opacity(0.07), in: RoundedRectangle(cornerRadius: 9))
            .padding(.horizontal, 12)
            .padding(.bottom, 8)

            if let errorMessage = conversations.errorMessage {
                ErrorBanner(
                    message: errorMessage,
                    onRetry: {
                        Task {
                            await conversations.load(currentUserID: currentUserID)
                        }
                    },
                    onDismiss: { conversations.errorMessage = nil }
                )
                .padding(.bottom, 6)
            }

            if conversations.isLoading && conversations.conversations.isEmpty {
                LoadingStateView(title: "Loading chats…")
            } else if visibleConversations.isEmpty {
                EmptyStateView(
                    icon: conversations.search.isEmpty ? "bubble.left.and.bubble.right" : "magnifyingglass",
                    title: conversations.search.isEmpty ? "No chats yet" : "No results",
                    message: conversations.search.isEmpty
                        ? "Start a conversation with another user."
                        : "Try a different search.",
                    actionTitle: conversations.search.isEmpty ? "New Chat" : nil,
                    action: conversations.search.isEmpty ? { isNewChatPresented = true } : nil
                )
            } else {
                List(selection: $conversations.selectedID) {
                    ForEach(visibleConversations) { conversation in
                        ConversationRowView(
                            conversation: conversation,
                            currentUserID: currentUserID,
                            preview: conversations.previews[conversation.id],
                            hasUnread: conversations.unreadIDs.contains(conversation.id)
                        )
                        .tag(conversation.id)
                        .listRowInsets(EdgeInsets(top: 2, leading: 6, bottom: 2, trailing: 6))
                    }
                }
                .listStyle(.sidebar)
                .scrollContentBackground(.hidden)
            }
            HStack(spacing: 6) {
                Circle()
                    .fill(realtime.state == .connected ? Color.green : Color.orange)
                    .frame(width: 6, height: 6)
                Text(realtime.state.title).font(.caption2).foregroundStyle(.secondary)
                Spacer()
                if realtime.state != .connected {
                    Button("Retry") { realtime.reconnect() }.font(.caption2)
                        .buttonStyle(.borderless)
                }
            }
            .help(realtime.lastError ?? realtime.state.title)
            .padding(10)
        }
        .background(Color(nsColor: .windowBackgroundColor).opacity(0.35))
        .sheet(isPresented: $isNewChatPresented) {
            NewChatSheet()
        }
    }
}
