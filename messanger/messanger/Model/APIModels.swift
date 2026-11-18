//
//  APIModels.swift
//  messanger
//
//  Codable-модели, повторяющие JSON из backend API.
//

import Foundation

// MARK: - Users

nonisolated struct User: Codable, Identifiable, Hashable, Sendable {
    let id: Int
    let username: String
    let displayName: String
    var profilePicture: String?
    var lastSeen: String?

    enum CodingKeys: String, CodingKey {
        case id
        case username
        case displayName = "display_name"
        case profilePicture = "profile_picture"
        case lastSeen = "last_seen"
    }

    init(id: Int, username: String, displayName: String, profilePicture: String? = nil, lastSeen: String? = nil) {
        self.id = id
        self.username = username
        self.displayName = displayName
        self.profilePicture = profilePicture
        self.lastSeen = lastSeen
    }

    init(from decoder: Decoder) throws {
        let container = try decoder.container(keyedBy: CodingKeys.self)
        id = try container.decode(Int.self, forKey: .id)
        username = try container.decode(String.self, forKey: .username)
        displayName = try container.decodeIfPresent(String.self, forKey: .displayName) ?? username
        profilePicture = try container.decodeIfPresent(String.self, forKey: .profilePicture)
        lastSeen = try container.decodeIfPresent(String.self, forKey: .lastSeen)
    }

    var initials: String {
        let source = displayName.isEmpty ? username : displayName
        let parts = source.split(separator: " ").prefix(2)
        let letters = parts.compactMap { $0.first }.map(String.init).joined()
        return letters.isEmpty ? "?" : letters.uppercased()
    }
}

// MARK: - Conversations

nonisolated enum ConversationType: String, Codable, Sendable {
    case general
    case direct
    case group
    case unknown

    init(from decoder: Decoder) throws {
        let raw = try decoder.singleValueContainer().decode(String.self)
        self = ConversationType(rawValue: raw) ?? .unknown
    }
}

nonisolated struct Conversation: Codable, Identifiable, Hashable, Sendable {
    let id: Int
    let type: ConversationType
    let name: String?
    var participants: [User]
    var owner: User?

    enum CodingKeys: String, CodingKey {
        case id
        case type
        case name
        case participants
        case owner
    }

    init(
        id: Int,
        type: ConversationType,
        name: String?,
        participants: [User] = [],
        owner: User? = nil
    ) {
        self.id = id
        self.type = type
        self.name = name
        self.participants = participants
        self.owner = owner
    }

    init(from decoder: Decoder) throws {
        let container = try decoder.container(keyedBy: CodingKeys.self)
        id = try container.decode(Int.self, forKey: .id)
        type = try container.decode(ConversationType.self, forKey: .type)
        name = try container.decodeIfPresent(String.self, forKey: .name)
        participants = try container.decodeIfPresent([User].self, forKey: .participants) ?? []
        owner = try container.decodeIfPresent(User.self, forKey: .owner)
    }

    func title(currentUserID: Int) -> String {
        switch type {
        case .general:
            return name ?? "General"
        case .group:
            return name ?? "Group"
        case .direct:
            if let other = otherParticipant(currentUserID: currentUserID) {
                return other.displayName.isEmpty ? other.username : other.displayName
            }
            return "Direct message"
        case .unknown:
            return name ?? "Conversation"
        }
    }

    func otherParticipant(currentUserID: Int) -> User? {
        participants.first { $0.id != currentUserID }
    }

    func isMember(_ userID: Int) -> Bool {
        participants.contains { $0.id == userID }
    }
}

// MARK: - Messages

nonisolated enum MessageType: String, Codable, Sendable {
    case text
    case image
    case unknown

    init(from decoder: Decoder) throws {
        let raw = try decoder.singleValueContainer().decode(String.self)
        self = MessageType(rawValue: raw) ?? .unknown
    }
}

nonisolated struct ImageAttachment: Codable, Hashable, Sendable {
    let filename: String
    let contentType: String
    let url: String

    enum CodingKeys: String, CodingKey {
        case filename
        case contentType = "content_type"
        case url
    }

    init(from decoder: Decoder) throws {
        let container = try decoder.container(keyedBy: CodingKeys.self)
        let displayName = try container.decodeIfPresent(String.self, forKey: .filename)
        filename = displayName.flatMap { $0.isEmpty ? nil : $0 } ?? "Image"
        contentType = try container.decode(String.self, forKey: .contentType)
        url = try container.decode(String.self, forKey: .url)
    }
}

nonisolated struct ReplyPreview: Codable, Identifiable, Hashable, Sendable {
    let id: Int
    let sender: User?
    let messageType: MessageType?
    let content: String?
    let image: ImageAttachment?

    enum CodingKeys: String, CodingKey {
        case id
        case sender
        case messageType = "message_type"
        case content
        case image
    }
}

nonisolated struct ReactionGroup: Codable, Hashable, Sendable, Identifiable {
    let reaction: String
    let users: [User]

    var id: String { reaction }

    func contains(userID: Int) -> Bool {
        users.contains { $0.id == userID }
    }
}

nonisolated struct Message: Codable, Identifiable, Hashable, Sendable {
    let id: Int
    let conversationId: Int
    let messageType: MessageType
    let sender: User?
    let content: String?
    let image: ImageAttachment?
    let createdAt: Date
    let editedAt: Date?
    let replyTo: ReplyPreview?
    var reactions: [ReactionGroup]

    enum CodingKeys: String, CodingKey {
        case id
        case conversationId = "conversation_id"
        case messageType = "message_type"
        case sender
        case content
        case image
        case createdAt = "created_at"
        case editedAt = "edited_at"
        case replyTo = "reply_to"
        case reactions
    }

    init(
        id: Int,
        conversationId: Int,
        messageType: MessageType,
        sender: User?,
        content: String?,
        image: ImageAttachment?,
        createdAt: Date,
        editedAt: Date? = nil,
        replyTo: ReplyPreview? = nil,
        reactions: [ReactionGroup] = []
    ) {
        self.id = id
        self.conversationId = conversationId
        self.messageType = messageType
        self.sender = sender
        self.content = content
        self.image = image
        self.createdAt = createdAt
        self.editedAt = editedAt
        self.replyTo = replyTo
        self.reactions = reactions
    }

    var isText: Bool { messageType == .text }
    var isImage: Bool { messageType == .image }

    func isMine(userID: Int) -> Bool {
        sender?.id == userID
    }
}

// MARK: - Group responses

nonisolated struct GroupOperationResult: Decodable, Sendable {
    let group: Conversation
    let memberAdded: Bool?

    enum CodingKeys: String, CodingKey {
        case group
        case memberAdded = "member_added"
    }
}

// MARK: - Auth responses

nonisolated struct LoginResult: Decodable, Sendable {
    let success: Bool
    let token: String
    let user: User
}

nonisolated struct UserResponse: Decodable, Sendable {
    let user: User
}

nonisolated struct UsersResponse: Decodable, Sendable {
    let users: [User]
}

nonisolated struct ConversationsResponse: Decodable, Sendable {
    let conversations: [Conversation]
}

nonisolated struct ConversationResponse: Decodable, Sendable {
    let conversation: Conversation
}

nonisolated struct MessagesResponse: Decodable, Sendable {
    let messages: [Message]
}

nonisolated struct MessageResponse: Decodable, Sendable {
    let message: Message
}

nonisolated struct HealthResponse: Decodable, Sendable {
    let status: String
}

nonisolated struct SuccessResponse: Decodable, Sendable {
    let success: Bool
}

// MARK: - Constants

nonisolated enum MessageReaction {
    static let allowed = ["👍", "❤️", "😂", "😮", "😢"]
}
