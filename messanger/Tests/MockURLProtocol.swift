import Foundation
import XCTest
@testable import MessengerCore

final class MockURLProtocol: URLProtocol, @unchecked Sendable {
    static var handler: ((URLRequest) throws -> (Int, Data, [String: String]))?

    override class func canInit(with request: URLRequest) -> Bool { true }
    override class func canonicalRequest(for request: URLRequest) -> URLRequest { request }

    override func startLoading() {
        do {
            let (status, data, headers) = try Self.handler!(request)
            let response = HTTPURLResponse(
                url: request.url!, statusCode: status, httpVersion: "HTTP/1.1", headerFields: headers
            )!
            client?.urlProtocol(self, didReceive: response, cacheStoragePolicy: .notAllowed)
            client?.urlProtocol(self, didLoad: data)
            client?.urlProtocolDidFinishLoading(self)
        } catch {
            client?.urlProtocol(self, didFailWithError: error)
        }
    }

    override func stopLoading() {}
}

func testAPI(tokens: TokenStore = TokenStore()) -> APIClient {
    let config = URLSessionConfiguration.ephemeral
    config.protocolClasses = [MockURLProtocol.self]
    return APIClient(
        baseURL: URL(string: "http://test.invalid:8000")!,
        tokenStore: tokens,
        session: URLSession(configuration: config)
    )
}

func requestBody(_ request: URLRequest) -> Data {
    if let data = request.httpBody { return data }
    guard let stream = request.httpBodyStream else { return Data() }
    stream.open()
    defer { stream.close() }
    var data = Data()
    var buffer = [UInt8](repeating: 0, count: 4096)
    while stream.hasBytesAvailable {
        let count = stream.read(&buffer, maxLength: buffer.count)
        if count <= 0 { break }
        data.append(buffer, count: count)
    }
    return data
}

let userJSON = #"{"id":1,"username":"alice","display_name":"Alice"}"#
let messageJSON = """
{
  "id":10,"conversation_id":1,"message_type":"text",
  "sender":\(userJSON),"content":"Hello","image":null,
  "created_at":"2026-10-12T06:00:00.123456+00:00",
  "edited_at":null,"reply_to":null,"reactions":[]
}
"""

let imageMessageJSON = """
{
  "id":51,"conversation_id":1,"message_type":"image",
  "sender":\(userJSON),"content":null,
  "image":{"filename":"photo.png","content_type":"image/png","url":"/api/messages/51/image"},
  "created_at":"2026-10-12T05:59:00.123456+00:00",
  "edited_at":null,"reply_to":null,"reactions":[]
}
"""

func fixtureMessage(id: Int = 10, content: String = "Hello") throws -> Message {
    let data = Data(messageJSON.replacingOccurrences(of: "\"id\":10", with: "\"id\":\(id)")
        .replacingOccurrences(of: "\"Hello\"", with: "\"\(content)\"").utf8)
    return try APIClient.makeDecoder().decode(Message.self, from: data)
}
