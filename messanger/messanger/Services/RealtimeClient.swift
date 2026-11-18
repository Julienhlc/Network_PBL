import Foundation
import Combine

/// One socket per signed-in session. Persistent writes always go through HTTP.
@MainActor
final class RealtimeClient: ObservableObject {
    enum State: Equatable {
        case disconnected, connecting, authenticating, connected, reconnecting

        var title: String {
            switch self {
            case .disconnected: return "Realtime disconnected"
            case .connecting: return "Connecting…"
            case .authenticating: return "Authenticating…"
            case .connected: return "Realtime connected"
            case .reconnecting: return "Reconnecting…"
            }
        }
    }

    @Published private(set) var state: State = .disconnected
    /// nil means unknown (connection lost), not offline.
    @Published private(set) var onlineUserIDs: Set<Int>?
    @Published private(set) var typingUsers: [Int: [Int: User]] = [:]
    @Published private(set) var lastError: String?

    let events = PassthroughSubject<RealtimeEvent, Never>()
    let didConnect = PassthroughSubject<Void, Never>()

    private let url: URL
    private let session: URLSession
    private var socket: URLSessionWebSocketTask?
    private var connectionTask: Task<Void, Never>?
    private var typingStopTask: Task<Void, Never>?
    private var expiryTasks: [String: Task<Void, Never>] = [:]
    private var activeTypingConversationID: Int?
    private var lastTypingStart: Date = .distantPast
    private var token: String?
    private var generation = UUID()

    init(url: URL = AppConfig.webSocketURL) {
        self.url = url
        let configuration = URLSessionConfiguration.ephemeral
        configuration.timeoutIntervalForRequest = 15
        session = URLSession(configuration: configuration)
    }

    func start(token: String) {
        stop()
        self.token = token
        let generation = self.generation
        connectionTask = Task { [weak self] in
            await self?.run(token: token, generation: generation)
        }
    }

    func reconnect() {
        guard let token else { return }
        start(token: token)
    }

    func stop() {
        generation = UUID()
        connectionTask?.cancel()
        connectionTask = nil
        typingStopTask?.cancel()
        socket?.cancel(with: .goingAway, reason: nil)
        socket = nil
        token = nil
        state = .disconnected
        clearEphemeralState()
    }

    func isOnline(_ userID: Int) -> Bool? {
        onlineUserIDs.map { $0.contains(userID) }
    }

    func draftChanged(_ text: String, conversationID: Int) {
        guard state == .connected else { return }
        if text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
            stopTyping()
            return
        }
        if activeTypingConversationID != conversationID {
            stopTyping()
        }
        if activeTypingConversationID == nil || Date().timeIntervalSince(lastTypingStart) > 2 {
            activeTypingConversationID = conversationID
            lastTypingStart = Date()
            sendTyping(type: "typing_start", conversationID: conversationID)
        }
        typingStopTask?.cancel()
        typingStopTask = Task { [weak self] in
            do {
                try await Task.sleep(for: .milliseconds(1500))
                self?.stopTyping()
            } catch {}
        }
    }

    func stopTyping() {
        typingStopTask?.cancel()
        typingStopTask = nil
        if let id = activeTypingConversationID, state == .connected {
            sendTyping(type: "typing_stop", conversationID: id)
        }
        activeTypingConversationID = nil
    }

    private func run(token: String, generation: UUID) async {
        var failures = 0
        while !Task.isCancelled, self.generation == generation {
            state = failures == 0 ? .connecting : .reconnecting
            let socket = session.webSocketTask(with: url)
            self.socket = socket
            socket.resume()
            state = .authenticating
            do {
                let auth = try JSONSerialization.data(withJSONObject: [
                    "type": "authenticate", "token": token
                ])
                try await socket.send(.string(String(decoding: auth, as: UTF8.self)))
                // Avoid waiting forever for an authentication response.
                let deadline = Task {
                    do {
                        try await Task.sleep(for: .seconds(15))
                        socket.cancel(with: .goingAway, reason: nil)
                    } catch {}
                }
                do {
                    let first = try await decode(socket.receive())
                    deadline.cancel()
                    guard self.generation == generation, !Task.isCancelled else { return }
                    guard case .authenticated = first else {
                        if case .error = first {
                            NotificationCenter.default.post(name: .apiUnauthorized, object: token)
                        }
                        throw APIError.unauthorized
                    }
                    state = .connected
                    lastError = nil
                    failures = 0
                    events.send(first)
                    didConnect.send()
                } catch {
                    deadline.cancel()
                    throw error
                }
                while !Task.isCancelled, self.generation == generation {
                    let event = try await decode(socket.receive())
                    guard self.generation == generation else { return }
                    apply(event)
                    events.send(event)
                }
            } catch {
                guard self.generation == generation, !Task.isCancelled else { return }
                socket.cancel(with: .goingAway, reason: nil)
                clearEphemeralState()
                if (error as? APIError) == .unauthorized { return }
                lastError = "Connection lost. You can refresh messages manually."
                state = .reconnecting
                failures += 1
                let delay = min(pow(2, Double(min(failures - 1, 5))), 30)
                do {
                    try await Task.sleep(for: .seconds(delay + Double.random(in: 0...0.5)))
                } catch { return }
            }
        }
    }

    private func decode(_ received: URLSessionWebSocketTask.Message) throws -> RealtimeEvent {
        let data: Data
        switch received {
        case .string(let text): data = Data(text.utf8)
        case .data(let bytes): data = bytes
        @unknown default: return .unknown("binary")
        }
        return try APIClient.makeDecoder().decode(RealtimeEvent.self, from: data)
    }

    private func apply(_ event: RealtimeEvent) {
        switch event {
        case .presenceSnapshot(let users):
            onlineUserIDs = Set(users.map(\.id))
        case .presence(let user, let online):
            if online { onlineUserIDs?.insert(user.id) }
            else {
                onlineUserIDs?.remove(user.id)
                for id in Array(typingUsers.keys) { removeTyping(userID: user.id, conversationID: id) }
            }
        case .typing(let id, let user, let active):
            removeTyping(userID: user.id, conversationID: id)
            guard active else { return }
            typingUsers[id, default: [:]][user.id] = user
            let key = "\(id):\(user.id)"
            expiryTasks[key] = Task { [weak self] in
                do {
                    try await Task.sleep(for: .seconds(6))
                    self?.removeTyping(userID: user.id, conversationID: id)
                } catch {}
            }
        case .messageCreated(let message):
            if let user = message.sender {
                removeTyping(userID: user.id, conversationID: message.conversationId)
            }
        case .error(let text):
            lastError = text
        default: break
        }
    }

    private func sendTyping(type: String, conversationID: Int) {
        guard let socket else { return }
        Task {
            guard let data = try? JSONSerialization.data(withJSONObject: [
                "type": type, "conversation_id": conversationID
            ]) else { return }
            try? await socket.send(.string(String(decoding: data, as: UTF8.self)))
        }
    }

    private func removeTyping(userID: Int, conversationID: Int) {
        let key = "\(conversationID):\(userID)"
        expiryTasks.removeValue(forKey: key)?.cancel()
        typingUsers[conversationID]?[userID] = nil
    }

    private func clearEphemeralState() {
        onlineUserIDs = nil
        typingUsers = [:]
        expiryTasks.values.forEach { $0.cancel() }
        expiryTasks = [:]
        activeTypingConversationID = nil
    }
}
