import Foundation
import XCTest
@testable import MessengerCore

final class ModelTests: XCTestCase {
    func testNullDisplayNameFallsBackToUsername() throws {
        let user = try JSONDecoder().decode(
            User.self, from: Data(#"{"id":1,"username":"alice","display_name":null}"#.utf8)
        )
        XCTAssertEqual(user.displayName, "alice")
    }

    func testImageValidationAndHeaderSanitization() throws {
        XCTAssertEqual(try ImageUpload.contentType(for: Data([0xFF, 0xD8, 0xFF, 0x00])), "image/jpeg")
        XCTAssertThrowsError(try ImageUpload.contentType(for: Data("not an image".utf8)))
        XCTAssertThrowsError(try ImageUpload.contentType(for: Data(count: ImageUpload.maximumBytes + 1)))
        XCTAssertEqual(ImageUpload.headerFilename("/folder/photo.png"), "photo.png")
        XCTAssertNil(ImageUpload.headerFilename("x\r\nAuthorization: secret"))
        XCTAssertNil(ImageUpload.headerFilename("Фото.png"))
    }
    func testGeneralOmitsParticipants() throws {
        let conversation = try APIClient.makeDecoder().decode(
            Conversation.self, from: Data(#"{"id":1,"type":"general","name":"General"}"#.utf8)
        )
        XCTAssertEqual(conversation.participants, [])
        XCTAssertNil(conversation.owner)
        XCTAssertEqual(conversation.title(currentUserID: 1), "General")
    }

    func testImageReplyAndDeletedSender() throws {
        let raw = """
        {"id":51,"conversation_id":3,"message_type":"image","sender":null,"content":null,
         "image":{"filename":"photo.png","content_type":"image/png","url":"/api/messages/51/image"},
         "created_at":"2026-10-12T06:00:00+00:00","edited_at":null,
         "reply_to":{"id":10,"sender":null,"message_type":"text","content":"Hi","image":null},
         "reactions":[{"reaction":"👍","users":[\(userJSON)]}]}
        """
        let message = try APIClient.makeDecoder().decode(Message.self, from: Data(raw.utf8))
        XCTAssertNil(message.sender)
        XCTAssertNil(message.content)
        XCTAssertTrue(message.isImage)
        XCTAssertEqual(message.replyTo?.id, 10)
        XCTAssertEqual(message.reactions.first?.users.first?.displayName, "Alice")
    }

    func testImageWithoutDisplayFilenameDoesNotBreakHistory() throws {
        for replacement in [
            "\"filename\":null,",
            "",
            "\"filename\":\"\","
        ] {
            let raw = imageMessageJSON.replacingOccurrences(
                of: "\"filename\":\"photo.png\",", with: replacement
            )
            let history = try APIClient.makeDecoder().decode(
                MessagesResponse.self, from: Data("{\"messages\":[\(raw)]}".utf8)
            )
            XCTAssertEqual(history.messages.first?.image?.filename, "Image")
            XCTAssertEqual(history.messages.first?.image?.url, "/api/messages/51/image")
        }
    }

    func testFractionalAndNonfractionalDates() {
        XCTAssertNotNil(DateFormatters.apiDate(from: "2026-10-12T06:00:00+00:00"))
        XCTAssertNotNil(DateFormatters.apiDate(from: "2026-10-12T06:00:00.123456+00:00"))
        XCTAssertNil(DateFormatters.apiDate(from: "yesterday"))
    }

    func testUnknownEnumValuesDoNotCrash() throws {
        let unknown = try JSONDecoder().decode(ConversationType.self, from: Data(#""future""#.utf8))
        XCTAssertEqual(unknown, .unknown)
    }

    func testReactionEventContainsCompleteArray() throws {
        let event = try APIClient.makeDecoder().decode(RealtimeEvent.self, from: Data("""
        {"type":"reaction_updated","conversation_id":1,"message_id":10,
        "reactions":[{"reaction":"❤️","users":[\(userJSON)]}]}
        """.utf8))
        guard case .reactionUpdated(let id, let messageID, let reactions) = event else {
            return XCTFail("Wrong event")
        }
        XCTAssertEqual(id, 1)
        XCTAssertEqual(messageID, 10)
        XCTAssertEqual(reactions.first?.reaction, "❤️")
    }

    func testAllRealtimeEnvelopes() throws {
        let samples = [
            #"{"type":"authenticated","user":\#(userJSON)}"#,
            #"{"type":"presence_snapshot","users":[\#(userJSON)]}"#,
            #"{"type":"presence","user":\#(userJSON),"online":false}"#,
            #"{"type":"typing_start","conversation_id":1,"user":\#(userJSON)}"#,
            #"{"type":"typing_stop","conversation_id":1,"user":\#(userJSON)}"#,
            "{\"type\":\"message_created\",\"conversation_id\":1,\"message\":\(messageJSON)}",
            "{\"type\":\"message_updated\",\"conversation_id\":1,\"message\":\(messageJSON)}",
            #"{"type":"message_deleted","conversation_id":1,"message_id":10}"#,
            #"{"type":"error","error":"Authentication failed."}"#
        ]
        for raw in samples {
            XCTAssertNoThrow(try APIClient.makeDecoder().decode(RealtimeEvent.self, from: Data(raw.utf8)))
        }
        let unknown = try APIClient.makeDecoder().decode(RealtimeEvent.self, from: Data(#"{"type":"future"}"#.utf8))
        guard case .unknown("future") = unknown else { return XCTFail("No fallback") }
    }
}
