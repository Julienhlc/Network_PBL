import Foundation
import XCTest
@testable import MessengerCore

final class APIClientTests: XCTestCase {
    override func tearDown() {
        MockURLProtocol.handler = nil
        super.tearDown()
    }

    func testLoginDoesNotSendBearerAndEncodesCredentials() async throws {
        let tokens = TokenStore()
        tokens.set("old-token")
        MockURLProtocol.handler = { request in
            XCTAssertEqual(request.httpMethod, "POST")
            XCTAssertEqual(request.url?.path, "/api/login")
            XCTAssertNil(request.value(forHTTPHeaderField: "Authorization"))
            let body = try JSONSerialization.jsonObject(with: requestBody(request)) as! [String: String]
            XCTAssertEqual(body["username"], "alice")
            XCTAssertEqual(body["password"], "secret")
            return (200, Data(#"{"success":true,"token":"session","user":\#(userJSON)}"#.utf8), [:])
        }
        let response = try await testAPI(tokens: tokens).login(username: "alice", password: "secret")
        XCTAssertEqual(response.token, "session")
        XCTAssertEqual(response.user.displayName, "Alice")
    }

    func testProtectedRequestSendsBearer() async throws {
        let tokens = TokenStore()
        tokens.set("session")
        MockURLProtocol.handler = { request in
            XCTAssertEqual(request.value(forHTTPHeaderField: "Authorization"), "Bearer session")
            return (200, Data(#"{"user":\#(userJSON)}"#.utf8), [:])
        }
        let user = try await testAPI(tokens: tokens).currentUser()
        XCTAssertEqual(user.id, 1)
    }

    func testMessageBodyIncludesReplyButNeverSender() throws {
        let endpoint = Endpoint.sendMessage(conversationID: 3, content: "Hi", replyToID: 12)
        let body = try JSONSerialization.jsonObject(with: endpoint.body!) as! [String: Any]
        XCTAssertEqual(body["reply_to_id"] as? Int, 12)
        XCTAssertNil(body["sender_id"])
        XCTAssertEqual(endpoint.path, "/api/conversations/3/messages")
    }

    func testRawImageUploadAndAuthenticatedFetch() async throws {
        let png = Data([137, 80, 78, 71, 13, 10, 26, 10])
        MockURLProtocol.handler = { request in
            if request.httpMethod == "POST" {
                XCTAssertEqual(requestBody(request), png)
                XCTAssertEqual(request.value(forHTTPHeaderField: "Content-Type"), "image/png")
                XCTAssertEqual(request.value(forHTTPHeaderField: "X-Filename"), "photo.png")
                return (201, Data("{\"message\":\(messageJSON)}".utf8), [:])
            }
            return (200, png, ["Content-Type": "image/png"])
        }
        let api = testAPI()
        _ = try await api.uploadImage(conversationID: 1, data: png, contentType: "image/png", filename: "photo.png")
        let received = try await api.imageData(messageID: 10)
        XCTAssertEqual(received, png)
    }

    func testHTTPErrorMapping() async throws {
        let cases: [(Int, APIError)] = [
            (400, .badRequest("Invalid")), (401, .unauthorized), (403, .forbidden),
            (404, .notFound), (413, .payloadTooLarge), (429, .rateLimited(retryAfter: 60)),
            (500, .server(status: 500, message: "Invalid"))
        ]
        for (status, expected) in cases {
            MockURLProtocol.handler = { _ in
                (status, Data(#"{"error":"Invalid"}"#.utf8), ["Retry-After": "60"])
            }
            do {
                try await testAPI().health()
                XCTFail("Expected HTTP \(status) to fail")
            } catch let error as APIError {
                XCTAssertEqual(error, expected)
            }
        }
    }

    func testMalformedJSONFailsDecoding() async {
        MockURLProtocol.handler = { _ in (200, Data("not json".utf8), [:]) }
        do {
            try await testAPI().health()
            XCTFail("Expected decoding error")
        } catch let error as APIError {
            guard case .decoding = error else { return XCTFail("\(error)") }
        } catch { XCTFail("\(error)") }
    }

    func testNetworkFailureIsTransportError() async {
        MockURLProtocol.handler = { _ in throw URLError(.cannotConnectToHost) }
        do {
            try await testAPI().health()
            XCTFail("Expected transport error")
        } catch let error as APIError {
            guard case .transport = error else { return XCTFail("\(error)") }
        } catch { XCTFail("\(error)") }
    }
}
