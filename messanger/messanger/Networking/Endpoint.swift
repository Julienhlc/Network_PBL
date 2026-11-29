//
//  Endpoint.swift
//  messanger
//

import Foundation

nonisolated enum HTTPMethod: String, Sendable {
    case get = "GET"
    case post = "POST"
    case put = "PUT"
    case patch = "PATCH"
    case delete = "DELETE"
}

nonisolated struct Endpoint: Sendable {
    var method: HTTPMethod
    var path: String
    var body: Data? = nil
    var contentType: String? = nil
    var extraHeaders: [String: String] = [:]
    var requiresAuth: Bool = true
}

extension Endpoint {
    static let health = Endpoint(
        method: .get,
        path: "/api/health",
        requiresAuth: false
    )

    static func login(username: String, password: String) -> Endpoint {
        Endpoint(
            method: .post,
            path: "/api/login",
            body: jsonBody(["username": username, "password": password]),
            contentType: "application/json",
            requiresAuth: false
        )
    }

    static let logout = Endpoint(method: .post, path: "/api/logout")

    static let me = Endpoint(method: .get, path: "/api/me")

    static let users = Endpoint(method: .get, path: "/api/users")

    static let conversations = Endpoint(method: .get, path: "/api/conversations")

    static func directConversation(username: String) -> Endpoint {
        Endpoint(
            method: .post,
            path: "/api/conversations/direct",
            body: jsonBody(["username": username]),
            contentType: "application/json"
        )
    }

    static func messages(conversationID: Int) -> Endpoint {
        Endpoint(method: .get, path: "/api/conversations/\(conversationID)/messages")
    }

    static func sendMessage(
        conversationID: Int,
        content: String,
        replyToID: Int?
    ) -> Endpoint {
        var payload: [String: Any] = ["content": content]
        if let replyToID {
            payload["reply_to_id"] = replyToID
        }
        return Endpoint(
            method: .post,
            path: "/api/conversations/\(conversationID)/messages",
            body: jsonBody(payload),
            contentType: "application/json"
        )
    }

    static func uploadImage(
        conversationID: Int,
        data: Data,
        contentType: String,
        filename: String?
    ) -> Endpoint {
        var headers: [String: String] = [:]
        if let filename, !filename.isEmpty {
            headers["X-Filename"] = filename
        }
        return Endpoint(
            method: .post,
            path: "/api/conversations/\(conversationID)/images",
            body: data,
            contentType: contentType,
            extraHeaders: headers
        )
    }

    static func editMessage(messageID: Int, content: String) -> Endpoint {
        Endpoint(
            method: .patch,
            path: "/api/messages/\(messageID)",
            body: jsonBody(["content": content]),
            contentType: "application/json"
        )
    }

    static func deleteMessage(messageID: Int) -> Endpoint {
        Endpoint(method: .delete, path: "/api/messages/\(messageID)")
    }

    static func setReaction(messageID: Int, reaction: String) -> Endpoint {
        Endpoint(
            method: .put,
            path: "/api/messages/\(messageID)/reaction",
            body: jsonBody(["reaction": reaction]),
            contentType: "application/json"
        )
    }

    static func removeReaction(messageID: Int) -> Endpoint {
        Endpoint(method: .delete, path: "/api/messages/\(messageID)/reaction")
    }

    // MARK: - Groups

    static func createGroup(name: String) -> Endpoint {
        Endpoint(
            method: .post,
            path: "/api/groups",
            body: jsonBody(["name": name]),
            contentType: "application/json"
        )
    }

    static func addGroupMember(groupID: Int, username: String) -> Endpoint {
        Endpoint(
            method: .post,
            path: "/api/groups/\(groupID)/members",
            body: jsonBody(["username": username]),
            contentType: "application/json"
        )
    }

    static func removeGroupMember(groupID: Int, username: String) -> Endpoint {
        Endpoint(
            method: .delete,
            path: "/api/groups/\(groupID)/members",
            body: jsonBody(["username": username]),
            contentType: "application/json"
        )
    }

    static func renameGroup(groupID: Int, name: String) -> Endpoint {
        Endpoint(
            method: .post,
            path: "/api/groups/\(groupID)/name",
            body: jsonBody(["name": name]),
            contentType: "application/json"
        )
    }

    static func transferGroupOwnership(groupID: Int, username: String) -> Endpoint {
        Endpoint(
            method: .post,
            path: "/api/groups/\(groupID)/owner",
            body: jsonBody(["username": username]),
            contentType: "application/json"
        )
    }

    static func leaveGroup(groupID: Int) -> Endpoint {
        Endpoint(method: .post, path: "/api/groups/\(groupID)/leave")
    }

    static func deleteGroup(groupID: Int) -> Endpoint {
        Endpoint(method: .delete, path: "/api/groups/\(groupID)")
    }

    // MARK: - Helpers

    private static func jsonBody(_ object: [String: Any]) -> Data? {
        try? JSONSerialization.data(withJSONObject: object)
    }
}
