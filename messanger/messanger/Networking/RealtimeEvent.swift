import Foundation

nonisolated enum RealtimeEvent: Decodable, Sendable {
    case authenticated(User)
    case presenceSnapshot([User])
    case presence(user: User, online: Bool)
    case typing(conversationID: Int, user: User, active: Bool)
    case messageCreated(Message)
    case messageUpdated(Message)
    case messageDeleted(conversationID: Int, messageID: Int)
    case reactionUpdated(conversationID: Int, messageID: Int, reactions: [ReactionGroup])
    case error(String)
    case unknown(String)

    private enum CodingKeys: String, CodingKey {
        case type, user, users, online, message, reactions, error
        case conversationID = "conversation_id"
        case messageID = "message_id"
    }

    init(from decoder: Decoder) throws {
        let container = try decoder.container(keyedBy: CodingKeys.self)
        let type = try container.decode(String.self, forKey: .type)
        switch type {
        case "authenticated":
            self = .authenticated(try container.decode(User.self, forKey: .user))
        case "presence_snapshot":
            self = .presenceSnapshot(try container.decode([User].self, forKey: .users))
        case "presence":
            self = .presence(
                user: try container.decode(User.self, forKey: .user),
                online: try container.decode(Bool.self, forKey: .online)
            )
        case "typing_start", "typing_stop":
            self = .typing(
                conversationID: try container.decode(Int.self, forKey: .conversationID),
                user: try container.decode(User.self, forKey: .user),
                active: type == "typing_start"
            )
        case "message_created":
            self = .messageCreated(try container.decode(Message.self, forKey: .message))
        case "message_updated":
            self = .messageUpdated(try container.decode(Message.self, forKey: .message))
        case "message_deleted":
            self = .messageDeleted(
                conversationID: try container.decode(Int.self, forKey: .conversationID),
                messageID: try container.decode(Int.self, forKey: .messageID)
            )
        case "reaction_updated":
            self = .reactionUpdated(
                conversationID: try container.decode(Int.self, forKey: .conversationID),
                messageID: try container.decode(Int.self, forKey: .messageID),
                reactions: try container.decode([ReactionGroup].self, forKey: .reactions)
            )
        case "error":
            self = .error(try container.decode(String.self, forKey: .error))
        default:
            self = .unknown(type)
        }
    }
}
