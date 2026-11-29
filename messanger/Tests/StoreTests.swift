import Foundation
import XCTest
import Combine
@testable import MessengerCore

@MainActor
final class StoreTests: XCTestCase {
    private let user = User(id: 1, username: "alice", displayName: "Alice")

    func testLoginAndLogoutClearSession() async {
        let tokens = TokenStore()
        let api = testAPI(tokens: tokens)
        let auth = AuthStore(api: api, tokenStore: tokens)
        MockURLProtocol.handler = { request in
            if request.url?.path == "/api/login" {
                return (200, Data(#"{"success":true,"token":"session","user":\#(userJSON)}"#.utf8), [:])
            }
            return (200, Data(#"{"success":true}"#.utf8), [:])
        }
        await auth.login(username: " alice ", password: "secret")
        XCTAssertTrue(auth.isAuthenticated)
        XCTAssertEqual(tokens.token, "session")
        await auth.logout()
        XCTAssertNil(tokens.token)
        XCTAssertFalse(auth.isAuthenticated)
    }

    func testEmptyLoginDoesNotHitNetwork() async {
        MockURLProtocol.handler = { _ in
            XCTFail("Should not request")
            return (500, Data(), [:])
        }
        let tokens = TokenStore()
        let auth = AuthStore(api: testAPI(tokens: tokens), tokenStore: tokens)
        await auth.login(username: "  ", password: "password")
        XCTAssertNotNil(auth.loginError)
        XCTAssertFalse(auth.isAuthenticated)
    }

    func testProtected401EndsCurrentSession() async throws {
        let tokens = TokenStore()
        let api = testAPI(tokens: tokens)
        let auth = AuthStore(api: api, tokenStore: tokens)
        MockURLProtocol.handler = { request in
            if request.url?.path == "/api/login" {
                return (200, Data(#"{"success":true,"token":"current-session","user":\#(userJSON)}"#.utf8), [:])
            }
            return (401, Data(#"{"error":"Unauthorized"}"#.utf8), [:])
        }
        await auth.login(username: "alice", password: "secret")
        let ended = expectation(description: "session ended")
        let subscription = auth.$state.dropFirst().sink { state in
            if case .loggedOut = state { ended.fulfill() }
        }
        _ = try? await api.currentUser()
        await fulfillment(of: [ended], timeout: 2)
        XCTAssertFalse(auth.isAuthenticated)
        XCTAssertNil(tokens.token)
        subscription.cancel()
    }

    func testRealtimeDedupAndDeletion() throws {
        let api = testAPI()
        let conversations = ConversationStore(api: api)
        let chat = ChatStore(
            conversation: Conversation(id: 1, type: .general, name: "General"),
            currentUser: user, api: api, conversationStore: conversations
        )
        let message = try fixtureMessage()
        chat.apply(.messageCreated(message))
        chat.apply(.messageCreated(message))
        XCTAssertEqual(chat.messages.count, 1)
        chat.apply(.messageUpdated(try fixtureMessage(content: "Edited")))
        XCTAssertEqual(chat.messages.first?.content, "Edited")
        chat.apply(.messageDeleted(conversationID: 1, messageID: 10))
        XCTAssertTrue(chat.messages.isEmpty)
    }

    func testFailedSendRestoresDraft() async {
        MockURLProtocol.handler = { _ in (500, Data(#"{"error":"Unavailable"}"#.utf8), [:]) }
        let api = testAPI()
        let chat = ChatStore(
            conversation: Conversation(id: 1, type: .general, name: "General"),
            currentUser: user, api: api, conversationStore: ConversationStore(api: api)
        )
        chat.draft = "Do not lose me"
        await chat.send()
        XCTAssertEqual(chat.draft, "Do not lose me")
        XCTAssertTrue(chat.messages.isEmpty)
        XCTAssertNotNil(chat.errorMessage)
        XCTAssertFalse(chat.isSending)
    }

    func testImageCanBePreparedAndRemovedBeforeSending() throws {
        let api = testAPI()
        let chat = ChatStore(
            conversation: Conversation(id: 1, type: .general, name: "General"),
            currentUser: user, api: api, conversationStore: ConversationStore(api: api)
        )
        XCTAssertFalse(chat.canSend)
        try chat.prepareAttachment(
            data: Data([137, 80, 78, 71, 13, 10, 26, 10]), filename: "photo.png"
        )
        XCTAssertNotNil(chat.attachment)
        XCTAssertTrue(chat.canSend)
        chat.removeAttachment()
        XCTAssertNil(chat.attachment)
        XCTAssertFalse(chat.canSend)
    }

    func testImageAndTextSendInOrder() async throws {
        var paths: [String] = []
        MockURLProtocol.handler = { request in
            let path = request.url!.path
            paths.append(path)
            let response = path.hasSuffix("/images") ? imageMessageJSON : messageJSON
            return (201, Data("{\"message\":\(response)}".utf8), [:])
        }
        let api = testAPI()
        let chat = ChatStore(
            conversation: Conversation(id: 1, type: .general, name: "General"),
            currentUser: user, api: api, conversationStore: ConversationStore(api: api)
        )
        try chat.prepareAttachment(data: Data([137, 80, 78, 71, 13, 10, 26, 10]), filename: "photo.png")
        chat.draft = "Hello"
        await chat.send()
        XCTAssertEqual(paths, ["/api/conversations/1/images", "/api/conversations/1/messages"])
        XCTAssertEqual(chat.messages.count, 2)
        XCTAssertTrue(chat.messages.contains { $0.isImage })
        XCTAssertNil(chat.attachment)
        XCTAssertEqual(chat.draft, "")
    }

    func testFailedImageSendPreservesAttachmentAndTextForRetry() async throws {
        MockURLProtocol.handler = { _ in (500, Data(#"{"error":"Unavailable"}"#.utf8), [:]) }
        let api = testAPI()
        let chat = ChatStore(
            conversation: Conversation(id: 1, type: .general, name: "General"),
            currentUser: user, api: api, conversationStore: ConversationStore(api: api)
        )
        try chat.prepareAttachment(data: Data([137, 80, 78, 71, 13, 10, 26, 10]), filename: "photo.png")
        chat.draft = "Keep this text"
        let attachmentID = chat.attachment?.id
        await chat.send()
        XCTAssertEqual(chat.attachment?.id, attachmentID)
        XCTAssertEqual(chat.draft, "Keep this text")
        XCTAssertTrue(chat.messages.isEmpty)
        XCTAssertFalse(chat.isUploading)
        XCTAssertTrue(chat.canSend)
        XCTAssertNotNil(chat.errorMessage)
    }

    func testWSBeforeHTTPDoesNotDuplicateOptimisticMessage() async throws {
        let realtime = RealtimeClient()
        let api = testAPI()
        let chat = ChatStore(
            conversation: Conversation(id: 1, type: .general, name: "General"),
            currentUser: user, api: api,
            conversationStore: ConversationStore(api: api), realtime: realtime
        )
        let saved = try fixtureMessage()
        MockURLProtocol.handler = { _ in
            // Simulate the server event arriving before the HTTP response is applied.
            Task { @MainActor in realtime.events.send(.messageCreated(saved)) }
            return (201, Data("{\"message\":\(messageJSON)}".utf8), [:])
        }
        chat.draft = "Hello"
        await chat.send()
        await Task.yield()
        XCTAssertEqual(chat.messages.map(\.id), [10])
    }

    func testUnreadOnlyForOtherUserAndHiddenChat() throws {
        let conversations = ConversationStore(api: testAPI())
        let message = try fixtureMessage()
        conversations.apply(.messageCreated(message), currentUserID: 2)
        XCTAssertTrue(conversations.unreadIDs.contains(1))
        conversations.setVisible(1)
        XCTAssertFalse(conversations.unreadIDs.contains(1))
        conversations.apply(.messageCreated(try fixtureMessage(id: 11)), currentUserID: 2)
        XCTAssertTrue(conversations.unreadIDs.isEmpty)
    }

    func testSessionEndClearsMessagesAndPreviews() throws {
        let api = testAPI()
        let conversations = ConversationStore(api: api)
        let chat = ChatStore(
            conversation: Conversation(id: 1, type: .general, name: "General"),
            currentUser: user, api: api, conversationStore: conversations
        )
        let message = try fixtureMessage()
        chat.apply(.messageCreated(message))
        conversations.registerPreview(message)
        NotificationCenter.default.post(name: .sessionDidEnd, object: nil)
        XCTAssertTrue(chat.messages.isEmpty)
        XCTAssertTrue(conversations.previews.isEmpty)
        chat.apply(.messageCreated(message))
        XCTAssertTrue(chat.messages.isEmpty)
    }
}
