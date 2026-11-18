import Foundation
import XCTest
@testable import MessengerCore

final class ImageStoreTests: XCTestCase {
    func testRepeatedAndConcurrentReadsShareCacheAndLogoutClearsIt() async throws {
        var requests = 0
        MockURLProtocol.handler = { _ in
            requests += 1
            return (200, Data([1, 2, 3]), [:])
        }
        let images = ImageStore(api: testAPI())
        async let first = images.data(for: 10)
        async let second = images.data(for: 10)
        let (a, b) = try await (first, second)
        XCTAssertEqual(a, b)
        _ = try await images.data(for: 10)
        XCTAssertEqual(requests, 1)
        await images.reset()
        _ = try await images.data(for: 10)
        XCTAssertEqual(requests, 2)
    }
}
