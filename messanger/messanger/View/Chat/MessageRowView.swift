//
//  MessageRowView.swift
//  messanger
//

import SwiftUI
import Combine
import AppKit

struct MessageRowView: View {
    let message: Message
    let currentUser: User
    let showsSenderName: Bool
    let imageStore: ImageStore
    var onReply: () -> Void
    var onEdit: () -> Void
    var onDelete: () -> Void
    var onReact: (String) -> Void

    private var isMine: Bool {
        message.isMine(userID: currentUser.id)
    }

    private var senderName: String {
        guard let sender = message.sender else { return "Deleted user" }
        return sender.displayName.isEmpty ? sender.username : sender.displayName
    }

    private var bubbleColor: Color {
        isMine ? Color.accentColor : Color.primary.opacity(0.09)
    }

    private var bubbleForeground: Color {
        isMine ? .white : .primary
    }

    var body: some View {
        HStack(alignment: .top, spacing: 8) {
            if isMine {
                Spacer(minLength: 60)
            } else if let sender = message.sender {
                AvatarView(user: sender, size: 26)
                    .padding(.top, 2)
            } else {
                AvatarView(title: "?", seed: 0, size: 26)
                    .padding(.top, 2)
            }

            VStack(alignment: isMine ? .trailing : .leading, spacing: 3) {
                if showsSenderName && !isMine {
                    Text(senderName)
                        .font(.system(size: 10, weight: .semibold))
                        .foregroundStyle(.secondary)
                        .padding(.leading, 2)
                }

                bubble

                if !message.reactions.isEmpty {
                    reactionChips
                }

                HStack(spacing: 5) {
                    Text(DateFormatters.messageTime(message.createdAt))
                        .font(.system(size: 9))
                        .foregroundStyle(.tertiary)

                    if message.editedAt != nil {
                        Text("edited")
                            .font(.system(size: 9))
                            .foregroundStyle(.tertiary)
                    }
                }
                .padding(.horizontal, 3)
            }

            if isMine {
                // пузырь прижат вправо
            } else {
                Spacer(minLength: 60)
            }
        }
        .padding(.vertical, 2)
        .contextMenu {
            if message.id > 0 {
            Button {
                onReply()
            } label: {
                Label("Reply", systemImage: "arrowshape.turn.up.left")
            }

            Menu {
                ForEach(MessageReaction.allowed, id: \.self) { reaction in
                    Button(reaction) {
                        onReact(reaction)
                    }
                }
            } label: {
                Label("React", systemImage: "face.smiling")
            }

            if let content = message.content, !content.isEmpty {
                Button {
                    NSPasteboard.general.clearContents()
                    NSPasteboard.general.setString(content, forType: .string)
                } label: {
                    Label("Copy Text", systemImage: "doc.on.doc")
                }
            }

            if isMine && message.isText {
                Divider()
                Button {
                    onEdit()
                } label: {
                    Label("Edit", systemImage: "pencil")
                }
            }

            if isMine {
                Divider()
                Button(role: .destructive) {
                    onDelete()
                } label: {
                    Label("Delete", systemImage: "trash")
                }
            }
            }
        }
    }

    private var bubble: some View {
        VStack(alignment: .leading, spacing: 6) {
            if let reply = message.replyTo {
                replyPreview(reply)
            }

            if message.isImage, let image = message.image {
                MessageImageView(
                    message: message,
                    fallback: image,
                    imageStore: imageStore
                )
                .clipShape(RoundedRectangle(cornerRadius: 9, style: .continuous))
            }

            if let content = message.content, !content.isEmpty {
                Text(content)
                    .font(.system(size: 12.5))
                    .foregroundStyle(bubbleForeground)
                    .textSelection(.enabled)
                    .fixedSize(horizontal: false, vertical: true)
            }
        }
        .padding(message.isImage && (message.content ?? "").isEmpty ? 4 : 9)
        .background(
            RoundedRectangle(cornerRadius: 12, style: .continuous)
                .fill(bubbleColor)
        )
        .frame(maxWidth: 520, alignment: isMine ? .trailing : .leading)
    }

    private func replyPreview(_ reply: ReplyPreview) -> some View {
        HStack(spacing: 6) {
            RoundedRectangle(cornerRadius: 1)
                .fill(bubbleForeground.opacity(0.45))
                .frame(width: 2)

            VStack(alignment: .leading, spacing: 1) {
                Text(reply.sender?.displayName ?? "Deleted user")
                    .font(.system(size: 9, weight: .semibold))
                    .foregroundStyle(bubbleForeground.opacity(0.9))

                Text(reply.messageType == .image ? "Image" : (reply.content ?? ""))
                    .font(.system(size: 10))
                    .foregroundStyle(bubbleForeground.opacity(0.7))
                    .lineLimit(1)
            }
        }
        .padding(.vertical, 2)
        .padding(.horizontal, 5)
        .background(bubbleForeground.opacity(0.08), in: RoundedRectangle(cornerRadius: 6))
    }

    private var reactionChips: some View {
        HStack(spacing: 4) {
            ForEach(message.reactions) { group in
                let isMine = group.contains(userID: currentUser.id)
                Button {
                    onReact(group.reaction)
                } label: {
                    HStack(spacing: 3) {
                        Text(group.reaction)
                            .font(.system(size: 11))
                        if group.users.count > 1 {
                            Text("\(group.users.count)")
                                .font(.system(size: 9, weight: .medium))
                        }
                    }
                    .padding(.horizontal, 5)
                    .padding(.vertical, 2)
                    .background(
                        isMine ? Color.accentColor.opacity(0.18) : Color.primary.opacity(0.07),
                        in: Capsule()
                    )
                    .overlay {
                        Capsule()
                            .stroke(isMine ? Color.accentColor.opacity(0.45) : Color.clear, lineWidth: 1)
                    }
                }
                .buttonStyle(.plain)
                .help(group.users.map(\.displayName).joined(separator: ", "))
            }
        }
    }
}
