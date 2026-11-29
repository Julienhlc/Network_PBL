import Foundation
import XCTest
@testable import MessengerCore

final class InterfaceLanguageTests: XCTestCase {
    func testRelativeDateLabelsAreEnglish() throws {
        let calendar = Calendar.current
        let today = calendar.startOfDay(for: Date())
        let yesterday = try XCTUnwrap(calendar.date(byAdding: .day, value: -1, to: today))

        XCTAssertEqual(DateFormatters.dayHeader(today), "Today")
        XCTAssertEqual(DateFormatters.dayHeader(yesterday), "Yesterday")
        XCTAssertEqual(DateFormatters.listTimestamp(yesterday), "Yesterday")
    }

    func testMonthNamesUseEnglish() throws {
        let calendar = Calendar(identifier: .gregorian)
        let date = try XCTUnwrap(calendar.date(from: DateComponents(
            year: 2000, month: 1, day: 15, hour: 12
        )))
        XCTAssertTrue(DateFormatters.dayHeader(date).contains("January"))
        XCTAssertEqual(DateFormatters.interfaceLocale.identifier, "en_US")
    }

    func testAppSourceHasNoRemainingRussianInterfaceStrings() throws {
        let root = URL(fileURLWithPath: #filePath)
            .deletingLastPathComponent().deletingLastPathComponent()
            .appendingPathComponent("messanger")
        let files = try XCTUnwrap(FileManager.default.enumerator(
            at: root, includingPropertiesForKeys: nil
        ))
        for case let url as URL in files where url.pathExtension == "swift" {
            let contents = try String(contentsOf: url, encoding: .utf8)
            for (index, line) in contents.components(separatedBy: .newlines).enumerated() {
                // Developer comments are not interface text.
                guard !line.trimmingCharacters(in: .whitespaces).hasPrefix("//"),
                      line.contains("\"") else { continue }
                XCTAssertNil(
                    line.range(of: "\\p{Cyrillic}", options: .regularExpression),
                    "\(url.lastPathComponent):\(index + 1) contains a Russian interface string"
                )
            }
        }
    }
}
