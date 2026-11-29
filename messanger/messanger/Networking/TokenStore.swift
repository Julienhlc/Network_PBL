//
//  TokenStore.swift
//  messanger
//
//  Session tokens remain in memory. Saved account credentials are managed
//  separately by CredentialStore using macOS Keychain, never plain files.
//

import Foundation

nonisolated final class TokenStore: @unchecked Sendable {
    private let lock = NSLock()
    private var storedToken: String?

    var token: String? {
        lock.lock()
        defer { lock.unlock() }
        return storedToken
    }

    func set(_ token: String?) {
        lock.lock()
        storedToken = token
        lock.unlock()
    }

    func clear() {
        set(nil)
    }
}
