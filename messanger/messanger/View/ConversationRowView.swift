//
//  ConversationRowView.swift
//  messanger
//

import SwiftUI
import Combine

struct ConversationRowView: View {
    @EnvironmentObject private var realtime: RealtimeClient
    let conversation: Conversation
    let currentUserID: Int
    let preview: Message?
    var hasUnread = false

    private var title: String {
        conversation.title(currentUserID: currentUserID)
    }

    private var otherUser: User? {
        conversation.otherParticipant(currentUserID: currentUserID)
    }

    private var previewText: String {
        guard let preview else {
            return conversation.type == .general ? "General chat" : "No messages"
        }

        let body: String
        switch preview.messageType {
        case .image:
            body = "Image"
        case .text, .unknown:
            body = preview.content ?? ""
        }

        if preview.isMine(userID: currentUserID) {
            return "You: \(body)"
        }
        if conversation.type == .group, let sender = preview.sender {
            return "\(sender.displayName): \(body)"
        }
        return body
    }

    private var timestamp: String? {
        guard let preview else { return nil }
        return DateFormatters.listTimestamp(preview.createdAt)
    }

    var body: some View {
        HStack(spacing: 10) {
            AvatarView(
                conversation: conversation,
                currentUserID: currentUserID,
                size: 38,
                isOnline: conversation.type == .direct ? otherUser.flatMap { realtime.isOnline($0.id) } : nil
            )

            VStack(alignment: .leading, spacing: 3) {
                HStack(spacing: 6) {
                    Text(title)
                        .font(.system(size: 13, weight: .semibold))
                        .lineLimit(1)

                    if conversation.type == .group {
                        Image(systemName: "person.2.fill")
                            .font(.system(size: 9))
                            .foregroundStyle(.secondary)
                    }

                    Spacer(minLength: 4)
                    if hasUnread {
                        Circle().fill(Color.accentColor).frame(width: 7, height: 7)
                            .accessibilityLabel("Unread messages")
                    }

                    if let timestamp {
                        Text(timestamp)
                            .font(.system(size: 10))
                            .foregroundStyle(.secondary)
                    }
                }

                Text(previewText)
                    .font(.system(size: 11))
                    .foregroundStyle(.secondary)
                    .lineLimit(1)
            }
        }
        .padding(.vertical, 4)
        .contentShape(Rectangle())
    }
}
