import Foundation
import AppKit
import XCTest
@testable import MessengerCore

/// Opt-in writes are confined to a new temporary group, deleted at the end.
final class LiveMediaTests: XCTestCase {
    func testImageDeliveryAndReactionBetweenTwoAccounts() async throws {
        let env = ProcessInfo.processInfo.environment
        guard env["AIRMES_MUTATION_TESTS"] == "1",
              let username = env["AIRMES_TEST_USERNAME"],
              let password = env["AIRMES_TEST_PASSWORD"],
              let otherUsername = env["AIRMES_OTHER_USERNAME"],
              let otherPassword = env["AIRMES_OTHER_PASSWORD"] else {
            throw XCTSkip("Enable mutation tests and provide two test accounts through the environment")
        }
        let aliceTokens = TokenStore()
        let bobTokens = TokenStore()
        let alice = APIClient(tokenStore: aliceTokens)
        let bob = APIClient(tokenStore: bobTokens)
        let aliceLogin = try await alice.login(username: username, password: password)
        aliceTokens.set(aliceLogin.token)
        do {
            let bobLogin = try await bob.login(username: otherUsername, password: otherPassword)
            bobTokens.set(bobLogin.token)
            do {
                let group = try await alice.createGroup(name: "Temporary media test \(UUID().uuidString.prefix(8))")
                do {
                    _ = try await alice.addGroupMember(groupID: group.id, username: otherUsername)
                    try await verifyImageAndReactions(alice: alice, bob: bob, groupID: group.id, bobToken: bobLogin.token)
                    try await alice.deleteGroup(groupID: group.id)
                } catch {
                    try? await alice.deleteGroup(groupID: group.id)
                    throw error
                }
                try await bob.logout()
            } catch {
                try? await bob.logout()
                throw error
            }
            try await alice.logout()
        } catch {
            try? await alice.logout()
            throw error
        }
    }

    private func verifyImageAndReactions(alice: APIClient, bob: APIClient, groupID: Int, bobToken: String) async throws {
        let session = URLSession(configuration: .ephemeral)
        defer { session.invalidateAndCancel() }
        let socket = session.webSocketTask(with: AppConfig.webSocketURL)
        socket.resume()
        let deadline = Task {
            do {
                try await Task.sleep(for: .seconds(20))
                socket.cancel(with: .goingAway, reason: nil)
            } catch {}
        }
        defer {
            deadline.cancel()
            socket.cancel(with: .goingAway, reason: nil)
        }
        let authentication = try JSONSerialization.data(withJSONObject: [
            "type": "authenticate", "token": bobToken
        ])
        try await socket.send(.string(String(decoding: authentication, as: UTF8.self)))
        guard case .authenticated = try await receive(socket) else {
            return XCTFail("Bob's WebSocket did not authenticate")
        }

        let png = try XCTUnwrap(Data(base64Encoded:
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
        ))
        XCTAssertNotNil(NSImage(data: png))
        let image = try await alice.uploadImage(
            conversationID: groupID, data: png, contentType: "image/png", filename: nil
        )
        XCTAssertTrue(image.isImage)
        XCTAssertEqual(image.image?.filename, "Image")
        while true {
            let event = try await receive(socket)
            if case .messageCreated(let received) = event, received.id == image.id {
                XCTAssertEqual(received.image?.contentType, "image/png")
                break
            }
        }
        let bytes = try await bob.imageData(messageID: image.id)
        XCTAssertEqual(bytes, png)
        let history = try await bob.messages(conversationID: groupID)
        XCTAssertTrue(history.contains { $0.id == image.id && $0.isImage })

        let reacted = try await bob.setReaction(messageID: image.id, reaction: "👍")
        XCTAssertEqual(reacted.reactions.first?.reaction, "👍")
        while true {
            let event = try await receive(socket)
            if case .reactionUpdated(_, let id, let reactions) = event, id == image.id {
                XCTAssertEqual(reactions.first?.reaction, "👍")
                break
            }
        }
        let replaced = try await bob.setReaction(messageID: image.id, reaction: "❤️")
        XCTAssertEqual(replaced.reactions.map(\.reaction), ["❤️"])
        let cleared = try await bob.removeReaction(messageID: image.id)
        XCTAssertTrue(cleared.reactions.isEmpty)
        let aliceHistory = try await alice.messages(conversationID: groupID)
        XCTAssertTrue(aliceHistory.first { $0.id == image.id }?.reactions.isEmpty == true)
    }

    private func receive(_ socket: URLSessionWebSocketTask) async throws -> RealtimeEvent {
        let message = try await socket.receive()
        let data: Data
        switch message {
        case .string(let text): data = Data(text.utf8)
        case .data(let bytes): data = bytes
        @unknown default: throw APIError.invalidResponse
        }
        return try APIClient.makeDecoder().decode(RealtimeEvent.self, from: data)
    }
}
