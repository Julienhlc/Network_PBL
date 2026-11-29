//
//  AvatarView.swift
//  messanger
//

import SwiftUI
import Combine

struct AvatarView: View {
    let title: String
    let seed: Int
    var size: CGFloat = 40
    var isOnline: Bool?

    private static let palette: [Color] = [
        Color(red: 0.38, green: 0.55, blue: 0.96),
        Color(red: 0.92, green: 0.45, blue: 0.52),
        Color(red: 0.36, green: 0.73, blue: 0.58),
        Color(red: 0.95, green: 0.65, blue: 0.32),
        Color(red: 0.63, green: 0.49, blue: 0.93),
        Color(red: 0.29, green: 0.69, blue: 0.83)
    ]

    private var initials: String {
        let parts = title.split(separator: " ").prefix(2)
        let letters = parts.compactMap { $0.first }.map(String.init).joined()
        return letters.isEmpty ? "?" : letters.uppercased()
    }

    private var color: Color {
        Self.palette[abs(seed) % Self.palette.count]
    }

    var body: some View {
        ZStack(alignment: .bottomTrailing) {
            Circle()
                .fill(
                    LinearGradient(
                        colors: [color.opacity(0.95), color.opacity(0.65)],
                        startPoint: .topLeading,
                        endPoint: .bottomTrailing
                    )
                )
                .overlay {
                    Text(initials)
                        .font(.system(size: size * 0.36, weight: .semibold, design: .rounded))
                        .foregroundStyle(.white)
                }
                .frame(width: size, height: size)

            if let isOnline {
                Circle()
                    .fill(isOnline ? Color.green : Color.gray)
                    .frame(width: size * 0.28, height: size * 0.28)
                    .overlay {
                        Circle().stroke(Color(nsColor: .windowBackgroundColor), lineWidth: 2)
                    }
                    .offset(x: 1, y: 1)
            }
        }
        .frame(width: size, height: size)
    }
}

extension AvatarView {
    init(user: User, size: CGFloat = 40, isOnline: Bool? = nil) {
        self.init(
            title: user.displayName.isEmpty ? user.username : user.displayName,
            seed: user.id,
            size: size,
            isOnline: isOnline
        )
    }

    init(conversation: Conversation, currentUserID: Int, size: CGFloat = 40, isOnline: Bool? = nil) {
        let title: String
        let seed: Int
        switch conversation.type {
        case .general:
            title = conversation.name ?? "General"
            seed = conversation.id
        case .group:
            title = conversation.name ?? "Group"
            seed = conversation.id
        case .direct:
            let other = conversation.otherParticipant(currentUserID: currentUserID)
            title = other?.displayName ?? other?.username ?? "?"
            seed = other?.id ?? conversation.id
        case .unknown:
            title = conversation.name ?? "?"
            seed = conversation.id
        }
        self.init(title: title, seed: seed, size: size, isOnline: isOnline)
    }
}
