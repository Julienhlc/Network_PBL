//
//  DateFormatters.swift
//  messanger
//

import Foundation

nonisolated enum DateFormatters {
    static let interfaceLocale = Locale(identifier: "en_US")

    static func apiDate(from raw: String) -> Date? {
        let basic = ISO8601DateFormatter()
        basic.formatOptions = [.withInternetDateTime]
        if let date = basic.date(from: raw) {
            return date
        }

        let fractional = ISO8601DateFormatter()
        fractional.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
        return fractional.date(from: raw)
    }

    /// Chat list timestamps use English labels and the user's local time zone.
    static func listTimestamp(_ date: Date) -> String {
        let calendar = Calendar.current
        if calendar.isDateInToday(date) {
            return messageTime(date)
        }
        if calendar.isDateInYesterday(date) {
            return "Yesterday"
        }
        if let days = calendar.dateComponents([.day], from: date, to: Date()).day,
           days < 7 {
            return date.formatted(.dateTime.weekday(.abbreviated).locale(interfaceLocale))
        }
        return date.formatted(Date.FormatStyle(date: .numeric, time: .omitted).locale(interfaceLocale))
    }

    /// Time displayed beneath a message.
    static func messageTime(_ date: Date) -> String {
        date.formatted(Date.FormatStyle(date: .omitted, time: .shortened).locale(interfaceLocale))
    }

    /// Date headers within message history.
    static func dayHeader(_ date: Date) -> String {
        let calendar = Calendar.current
        if calendar.isDateInToday(date) {
            return "Today"
        }
        if calendar.isDateInYesterday(date) {
            return "Yesterday"
        }
        return date.formatted(Date.FormatStyle(date: .long, time: .omitted).locale(interfaceLocale))
    }

    static func dayKey(_ date: Date) -> Date {
        Calendar.current.startOfDay(for: date)
    }
}
