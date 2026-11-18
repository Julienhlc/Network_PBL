import Foundation
import XCTest
@testable import MessengerCore

/// Opt-in, read-only checks against UTM. No messages, groups or accounts are created.
final class LiveBackendTests: XCTestCase {
    private func requireLiveTests() throws {
        guard ProcessInfo.processInfo.environment["AIRMES_LIVE_TESTS"] == "1" else {
            throw XCTSkip("Set AIRMES_LIVE_TESTS=1 to check the running backend")
        }
    }

    func testHealthOnRunningBackend() async throws {
        try requireLiveTests()
        try await APIClient(tokenStore: TokenStore()).health()
    }

    func testProtectedRouteRejectsMissingSession() async throws {
        try requireLiveTests()
        do {
            _ = try await APIClient(tokenStore: TokenStore()).currentUser()
            XCTFail("Protected route accepted a missing session")
        } catch let error as APIError {
            XCTAssertEqual(error, .unauthorized)
        }
    }

    func testWebSocketRejectsInvalidSession() async throws {
        try requireLiveTests()
        let session = URLSession(configuration: .ephemeral)
        defer { session.invalidateAndCancel() }
        let socket = session.webSocketTask(with: AppConfig.webSocketURL)
        socket.resume()
        let deadline = Task {
            do {
                try await Task.sleep(for: .seconds(5))
                socket.cancel(with: .goingAway, reason: nil)
            } catch {}
        }
        defer {
            deadline.cancel()
            socket.cancel(with: .goingAway, reason: nil)
        }
        try await socket.send(.string(#"{"type":"authenticate","token":"invalid-integration-probe"}"#))
        let received = try await socket.receive()
        guard case .string(let text) = received else { return XCTFail("Expected JSON error") }
        let event = try APIClient.makeDecoder().decode(RealtimeEvent.self, from: Data(text.utf8))
        guard case .error(let error) = event else { return XCTFail("Expected authentication error") }
        XCTAssertFalse(error.isEmpty)
    }

    func testAuthenticatedReadOnlyFlowWhenCredentialsProvided() async throws {
        try requireLiveTests()
        let env = ProcessInfo.processInfo.environment
        guard let username = env["AIRMES_TEST_USERNAME"], let password = env["AIRMES_TEST_PASSWORD"] else {
            throw XCTSkip("Optional: provide credentials for login/me/users/conversations/history checks")
        }
        let tokens = TokenStore()
        let api = APIClient(tokenStore: tokens)
        let login = try await api.login(username: username, password: password)
        tokens.set(login.token)
        do {
            let me = try await api.currentUser()
            XCTAssertEqual(me.id, login.user.id)
            let users = try await api.users()
            XCTAssertTrue(users.contains { $0.id == me.id })
            let conversations = try await api.conversations()
            XCTAssertTrue(conversations.contains { $0.type == .general })
            if let general = conversations.first(where: { $0.type == .general }) {
                _ = try await api.messages(conversationID: general.id)
            }
            try await api.logout()
            tokens.clear()
        } catch {
            try? await api.logout()
            throw error
        }
    }
}
