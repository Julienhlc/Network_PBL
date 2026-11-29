//
//  ChatInfoPanel.swift
//  messanger
//

import SwiftUI
import Combine

struct ChatInfoPanel: View {
    let conversation: Conversation
    let currentUser: User
    let messages: [Message]
    let imageStore: ImageStore

    @EnvironmentObject private var ui: MainViewModel
    @EnvironmentObject private var realtime: RealtimeClient
    @State private var isGroupManagementPresented = false

    private var imageMessages: [Message] {
        messages.filter { $0.isImage }
    }

    private var title: String {
        conversation.title(currentUserID: currentUser.id)
    }

    var body: some View {
        HStack(spacing: 0) {
            Divider()

            ScrollView {
                VStack(spacing: 18) {
                    closedHeader

                    AvatarView(
                        conversation: conversation,
                        currentUserID: currentUser.id,
                        size: 88
                    )

                    VStack(spacing: 3) {
                        Text(title)
                            .font(.title3.weight(.bold))
                            .multilineTextAlignment(.center)

                        Text(typeDescription)
                            .font(.caption)
                            .foregroundStyle(.secondary)
                    }

                    if conversation.type == .group || conversation.type == .direct {
                        membersSection
                    }
                    if conversation.type == .group {
                        Button("Manage Group") { isGroupManagementPresented = true }
                    }

                    if !imageMessages.isEmpty {
                        mediaSection
                    }
                }
                .padding(.horizontal, 16)
                .padding(.bottom, 24)
            }
            .frame(width: 280)
        }
        .background(Color(nsColor: .windowBackgroundColor).opacity(0.5))
        .sheet(isPresented: $isGroupManagementPresented) {
            GroupManagementSheet(group: conversation)
        }
    }

    private var closedHeader: some View {
        HStack {
            Text("Chat Info")
                .font(.system(size: 11, weight: .semibold))
                .foregroundStyle(.secondary)

            Spacer()

            Button {
                withAnimation(.easeInOut(duration: 0.2)) {
                    ui.isInfoPanelVisible = false
                }
            } label: {
                Image(systemName: "xmark")
                    .font(.system(size: 10, weight: .bold))
                    .foregroundStyle(.secondary)
            }
            .buttonStyle(.plain)
        }
        .padding(.top, 14)
    }

    private var typeDescription: String {
        switch conversation.type {
        case .general:
            return "General chat for all users"
        case .group:
            let count = conversation.participants.count
            return "Group · \(count) member\(count == 1 ? "" : "s")"
        case .direct:
            if let other = conversation.otherParticipant(currentUserID: currentUser.id) {
                return "@\(other.username)"
            }
            return "Direct message"
        case .unknown:
            return "Chat"
        }
    }

    private var membersSection: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack {
                Text("Members")
                    .font(.system(size: 11, weight: .semibold))
                    .foregroundStyle(.secondary)
                Spacer()
                Text("\(conversation.participants.count)")
                    .font(.system(size: 10))
                    .foregroundStyle(.tertiary)
            }

            VStack(spacing: 2) {
                ForEach(conversation.participants) { participant in
                    HStack(spacing: 8) {
                        AvatarView(user: participant, size: 26, isOnline: realtime.isOnline(participant.id))

                        VStack(alignment: .leading, spacing: 0) {
                            Text(participant.displayName.isEmpty ? participant.username : participant.displayName)
                                .font(.system(size: 12, weight: .medium))
                                .lineLimit(1)
                            Text("@\(participant.username)")
                                .font(.system(size: 9))
                                .foregroundStyle(.secondary)
                                .lineLimit(1)
                        }

                        Spacer()

                        if conversation.owner?.id == participant.id {
                            Image(systemName: "crown.fill")
                                .font(.system(size: 9))
                                .foregroundStyle(.orange)
                                .help("Group owner")
                        }

                        if participant.id == currentUser.id {
                            Text("you")
                                .font(.system(size: 9, weight: .medium))
                                .foregroundStyle(.secondary)
                                .padding(.horizontal, 5)
                                .padding(.vertical, 1)
                                .background(Color.primary.opacity(0.07), in: Capsule())
                        }
                    }
                    .padding(.vertical, 3)
                }
            }
        }
        .padding(10)
        .background(Color.primary.opacity(0.035), in: RoundedRectangle(cornerRadius: 10))
    }

    private var mediaSection: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack {
                Text("Media")
                    .font(.system(size: 11, weight: .semibold))
                    .foregroundStyle(.secondary)
                Spacer()
                Text("\(imageMessages.count)")
                    .font(.system(size: 10))
                    .foregroundStyle(.tertiary)
            }

            LazyVGrid(
                columns: Array(repeating: GridItem(.flexible(), spacing: 6), count: 3),
                spacing: 6
            ) {
                ForEach(imageMessages.prefix(9)) { message in
                    if let image = message.image {
                        MessageImageView(
                            message: message,
                            fallback: image,
                            imageStore: imageStore
                        )
                        .frame(width: 72, height: 72)
                        .clipped()
                        .clipShape(RoundedRectangle(cornerRadius: 6))
                    }
                }
            }
        }
        .padding(10)
        .background(Color.primary.opacity(0.035), in: RoundedRectangle(cornerRadius: 10))
    }
}
