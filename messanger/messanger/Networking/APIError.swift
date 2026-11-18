//
//  APIError.swift
//  messanger
//

import Foundation

nonisolated enum APIError: Error, Sendable, Equatable {
    case unauthorized
    case forbidden
    case notFound
    case badRequest(String)
    case payloadTooLarge
    case rateLimited(retryAfter: Int?)
    case server(status: Int, message: String?)
    case transport(String)
    case decoding(String)
    case invalidResponse

    var userMessage: String {
        switch self {
        case .unauthorized:
            return "Your session has expired. Please sign in again."
        case .forbidden:
            return "You don't have permission to do this."
        case .notFound:
            return "Not found on the server."
        case .badRequest(let message):
            return message.isEmpty ? "Invalid request." : message
        case .payloadTooLarge:
            return "The file exceeds the 5 MiB limit."
        case .rateLimited(let retryAfter):
            if let retryAfter {
                return "Too many attempts. Try again in \(retryAfter) seconds."
            }
            return "Too many attempts. Please try again later."
        case .server(_, let message):
            return message ?? "Server error."
        case .transport:
            return "Unable to connect to the server. Make sure the backend is running."
        case .decoding:
            return "The server returned an unexpected response."
        case .invalidResponse:
            return "Invalid server response."
        }
    }

    var isUnauthorized: Bool {
        if case .unauthorized = self { return true }
        return false
    }
}

nonisolated struct ServerErrorBody: Decodable, Sendable {
    let error: String?
    let success: Bool?
}
