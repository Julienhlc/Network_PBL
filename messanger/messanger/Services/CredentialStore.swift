import Foundation
import Security

nonisolated struct SavedCredentials: Codable, Sendable, Equatable {
    let username: String
    let password: String
}

nonisolated protocol CredentialStore: Sendable {
    func load() async throws -> SavedCredentials?
    func save(_ credentials: SavedCredentials) async throws
    func delete() async throws
}

/// Passwords are stored only in Keychain, scoped to the configured backend.
actor KeychainCredentialStore: CredentialStore {
    private let account: String
    private let enabledKey: String

    init(serverURL: URL) {
        account = serverURL.absoluteString
        enabledKey = "autoSignIn.enabled.\(serverURL.absoluteString)"
    }

    private var query: [String: Any] {
        [
            kSecClass as String: kSecClassGenericPassword,
            kSecAttrService as String: "MES.messanger.credentials",
            kSecAttrAccount as String: account,
            kSecAttrSynchronizable as String: false
        ]
    }

    func load() throws -> SavedCredentials? {
        // This preference contains no credentials. It also prevents automatic login
        // after sign-out if Keychain denies deletion of a locked item.
        guard UserDefaults.standard.object(forKey: enabledKey) as? Bool != false else { return nil }
        var request = query
        request[kSecReturnData as String] = true
        request[kSecMatchLimit as String] = kSecMatchLimitOne
        var result: CFTypeRef?
        let status = SecItemCopyMatching(request as CFDictionary, &result)
        if status == errSecItemNotFound { return nil }
        guard status == errSecSuccess else { throw StorageError.keychain(status) }
        guard let data = result as? Data else { throw StorageError.invalidData }
        return try JSONDecoder().decode(SavedCredentials.self, from: data)
    }

    func save(_ credentials: SavedCredentials) throws {
        UserDefaults.standard.set(false, forKey: enabledKey)
        let data = try JSONEncoder().encode(credentials)
        let updates = [kSecValueData as String: data]
        var status = SecItemUpdate(query as CFDictionary, updates as CFDictionary)
        if status == errSecItemNotFound {
            var item = query
            item[kSecValueData as String] = data
            item[kSecAttrLabel as String] = "AirMes automatic sign-in"
            item[kSecAttrAccessible as String] = kSecAttrAccessibleWhenUnlockedThisDeviceOnly
            status = SecItemAdd(item as CFDictionary, nil)
        }
        guard status == errSecSuccess else { throw StorageError.keychain(status) }
        UserDefaults.standard.set(true, forKey: enabledKey)
    }

    func delete() throws {
        UserDefaults.standard.set(false, forKey: enabledKey)
        let status = SecItemDelete(query as CFDictionary)
        guard status == errSecSuccess || status == errSecItemNotFound else {
            throw StorageError.keychain(status)
        }
    }

    private enum StorageError: Error {
        case keychain(OSStatus)
        case invalidData
    }
}
