//
//  APIClient.swift
//  messanger
//

import Foundation
import OSLog

nonisolated final class APIClient: @unchecked Sendable {
    private let baseURL: URL
    private let tokenStore: TokenStore
    private let session: URLSession
    private let logger = Logger(subsystem: "MES.messanger", category: "api")

    init(
        baseURL: URL = AppConfig.httpBaseURL,
        tokenStore: TokenStore,
        session: URLSession? = nil
    ) {
        self.baseURL = baseURL
        self.tokenStore = tokenStore

        let configuration = URLSessionConfiguration.ephemeral
        configuration.timeoutIntervalForRequest = 30
        configuration.timeoutIntervalForResource = 120
        configuration.waitsForConnectivity = false
        configuration.httpAdditionalHeaders = ["Accept": "application/json"]
        self.session = session ?? URLSession(configuration: configuration)
    }

    // MARK: - Auth

    func health() async throws {
        let _: HealthResponse = try await send(.health)
    }

    func login(username: String, password: String) async throws -> LoginResult {
        try await send(.login(username: username, password: password))
    }

    func logout() async throws {
        let _: SuccessResponse = try await send(.logout)
    }

    func currentUser() async throws -> User {
        let response: UserResponse = try await send(.me)
        return response.user
    }

    func users() async throws -> [User] {
        let response: UsersResponse = try await send(.users)
        return response.users
    }

    // MARK: - Conversations

    func conversations() async throws -> [Conversation] {
        let response: ConversationsResponse = try await send(.conversations)
        return response.conversations
    }

    func directConversation(withUsername username: String) async throws -> Conversation {
        let response: ConversationResponse = try await send(
            .directConversation(username: username)
        )
        return response.conversation
    }

    func messages(conversationID: Int) async throws -> [Message] {
        let response: MessagesResponse = try await send(
            .messages(conversationID: conversationID)
        )
        return response.messages
    }

    func sendMessage(
        conversationID: Int,
        content: String,
        replyToID: Int? = nil
    ) async throws -> Message {
        let response: MessageResponse = try await send(
            .sendMessage(
                conversationID: conversationID,
                content: content,
                replyToID: replyToID
            )
        )
        return response.message
    }

    func uploadImage(
        conversationID: Int,
        data: Data,
        contentType: String,
        filename: String?
    ) async throws -> Message {
        let detectedType = try ImageUpload.contentType(for: data)
        guard detectedType == contentType else {
            throw APIError.badRequest("The file type does not match its contents.")
        }
        let response: MessageResponse = try await send(
            .uploadImage(
                conversationID: conversationID,
                data: data,
                contentType: contentType,
                filename: ImageUpload.headerFilename(filename)
            )
        )
        return response.message
    }

    func imageData(messageID: Int) async throws -> Data {
        try await perform(Endpoint(method: .get, path: "/api/messages/\(messageID)/image"))
    }

    // MARK: - Message actions

    func editMessage(messageID: Int, content: String) async throws -> Message {
        let response: MessageResponse = try await send(
            .editMessage(messageID: messageID, content: content)
        )
        return response.message
    }

    func deleteMessage(messageID: Int) async throws {
        let _: SuccessResponse = try await send(.deleteMessage(messageID: messageID))
    }

    func setReaction(messageID: Int, reaction: String) async throws -> Message {
        let response: MessageResponse = try await send(
            .setReaction(messageID: messageID, reaction: reaction)
        )
        return response.message
    }

    func removeReaction(messageID: Int) async throws -> Message {
        let response: MessageResponse = try await send(
            .removeReaction(messageID: messageID)
        )
        return response.message
    }

    // MARK: - Groups

    func createGroup(name: String) async throws -> Conversation {
        let response: GroupOperationResult = try await send(.createGroup(name: name))
        return response.group
    }

    @discardableResult
    func addGroupMember(groupID: Int, username: String) async throws -> GroupOperationResult {
        try await send(.addGroupMember(groupID: groupID, username: username))
    }

    func removeGroupMember(groupID: Int, username: String) async throws -> Conversation {
        let response: GroupOperationResult = try await send(
            .removeGroupMember(groupID: groupID, username: username)
        )
        return response.group
    }

    func renameGroup(groupID: Int, name: String) async throws -> Conversation {
        let response: GroupOperationResult = try await send(
            .renameGroup(groupID: groupID, name: name)
        )
        return response.group
    }

    func transferGroupOwnership(groupID: Int, username: String) async throws -> Conversation {
        let response: GroupOperationResult = try await send(
            .transferGroupOwnership(groupID: groupID, username: username)
        )
        return response.group
    }

    func leaveGroup(groupID: Int) async throws {
        let _: SuccessResponse = try await send(.leaveGroup(groupID: groupID))
    }

    func deleteGroup(groupID: Int) async throws {
        let _: SuccessResponse = try await send(.deleteGroup(groupID: groupID))
    }

    // MARK: - Transport

    private func send<T: Decodable>(_ endpoint: Endpoint) async throws -> T {
        let data = try await perform(endpoint)
        do {
            return try Self.makeDecoder().decode(T.self, from: data)
        } catch {
            logger.error("Decoding failed for \(endpoint.path, privacy: .public)")
            throw APIError.decoding(String(describing: error))
        }
    }

    @discardableResult
    private func perform(_ endpoint: Endpoint) async throws -> Data {
        guard let url = URL(string: endpoint.path, relativeTo: baseURL)?.absoluteURL else {
            throw APIError.invalidResponse
        }

        var request = URLRequest(url: url)
        request.httpMethod = endpoint.method.rawValue
        request.httpBody = endpoint.body

        if let contentType = endpoint.contentType {
            request.setValue(contentType, forHTTPHeaderField: "Content-Type")
        }
        for (name, value) in endpoint.extraHeaders {
            request.setValue(value, forHTTPHeaderField: name)
        }
        let requestToken = endpoint.requiresAuth ? tokenStore.token : nil
        if let token = requestToken {
            request.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization")
        }

        let startedAt = Date()
        let data: Data
        let response: URLResponse
        do {
            (data, response) = try await session.data(for: request)
        } catch {
            if Task.isCancelled || (error as? URLError)?.code == .cancelled {
                throw CancellationError()
            }
            logger.error("Transport error for \(endpoint.path, privacy: .public): \(String(describing: error), privacy: .public)")
            throw APIError.transport(String(describing: error))
        }

        guard let httpResponse = response as? HTTPURLResponse else {
            throw APIError.invalidResponse
        }

        let duration = Date().timeIntervalSince(startedAt)
        logger.debug(
            "\(endpoint.method.rawValue, privacy: .public) \(endpoint.path, privacy: .public) -> \(httpResponse.statusCode) in \(duration, format: .fixed(precision: 2))s"
        )

        switch httpResponse.statusCode {
        case 200..<300:
            return data
        case 401:
            if endpoint.requiresAuth, let requestToken {
                NotificationCenter.default.post(name: .apiUnauthorized, object: requestToken)
            }
            throw APIError.unauthorized
        case 403:
            throw APIError.forbidden
        case 404:
            throw APIError.notFound
        case 413:
            throw APIError.payloadTooLarge
        case 429:
            let retryAfter = httpResponse.value(
                forHTTPHeaderField: "Retry-After"
            ).flatMap(Int.init)
            throw APIError.rateLimited(retryAfter: retryAfter)
        case 400:
            throw APIError.badRequest(Self.errorMessage(from: data) ?? "")
        default:
            throw APIError.server(
                status: httpResponse.statusCode,
                message: Self.errorMessage(from: data)
            )
        }
    }

    private static func errorMessage(from data: Data) -> String? {
        guard !data.isEmpty else { return nil }
        if let body = try? JSONDecoder().decode(ServerErrorBody.self, from: data),
           let error = body.error, !error.isEmpty {
            return error
        }
        return String(data: data, encoding: .utf8)
    }

    static func makeDecoder() -> JSONDecoder {
        let decoder = JSONDecoder()
        decoder.dateDecodingStrategy = .custom { decoder in
            let container = try decoder.singleValueContainer()
            let raw = try container.decode(String.self)
            if let date = DateFormatters.apiDate(from: raw) {
                return date
            }
            throw DecodingError.dataCorruptedError(
                in: container,
                debugDescription: "Unsupported date: \(raw)"
            )
        }
        return decoder
    }
}
