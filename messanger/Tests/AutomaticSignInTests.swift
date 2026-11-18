import Foundation
import XCTest
@testable import MessengerCore

private actor MemoryCredentialStore: CredentialStore {
    var value: SavedCredentials?
    var loads = 0
    private let failSaving: Bool

    init(_ value: SavedCredentials? = nil, failSaving: Bool = false) {
        self.value = value
        self.failSaving = failSaving
    }

    func load() -> SavedCredentials? {
        loads += 1
        return value
    }

    func save(_ credentials: SavedCredentials) throws {
        if failSaving { throw URLError(.cannotWriteToFile) }
        value = credentials
    }

    func delete() { value = nil }
}

@MainActor
final class AutomaticSignInTests: XCTestCase {
    func testSuccessfulLoginSavesCredentialsAndNewStoreSignsInAutomatically() async {
        let credentials = MemoryCredentialStore()
        MockURLProtocol.handler = { request in
            XCTAssertEqual(request.url?.path, "/api/login")
            let body = try JSONSerialization.jsonObject(with: requestBody(request)) as! [String: String]
            XCTAssertEqual(body["username"], "alice")
            XCTAssertEqual(body["password"], "test-password")
            return (200, Data(#"{"success":true,"token":"session","user":\#(userJSON)}"#.utf8), [:])
        }
        let firstTokens = TokenStore()
        let first = AuthStore(api: testAPI(tokens: firstTokens), tokenStore: firstTokens, credentialStore: credentials)
        await first.login(username: " alice ", password: "test-password")
        let saved = await credentials.value
        XCTAssertEqual(saved, SavedCredentials(username: "alice", password: "test-password"))

        let newTokens = TokenStore()
        let relaunched = AuthStore(api: testAPI(tokens: newTokens), tokenStore: newTokens, credentialStore: credentials)
        XCTAssertNil(newTokens.token)
        await relaunched.restoreSession()
        XCTAssertTrue(relaunched.isAuthenticated)
        XCTAssertEqual(newTokens.token, "session")
        XCTAssertFalse(relaunched.isRestoringSession)
        await relaunched.restoreSession()
        let loads = await credentials.loads
        XCTAssertEqual(loads, 1)
    }

    func testFailedLoginDoesNotSavePassword() async {
        let credentials = MemoryCredentialStore()
        MockURLProtocol.handler = { _ in (401, Data(#"{"error":"Invalid"}"#.utf8), [:]) }
        let tokens = TokenStore()
        let auth = AuthStore(api: testAPI(tokens: tokens), tokenStore: tokens, credentialStore: credentials)
        await auth.login(username: "alice", password: "wrong")
        let saved = await credentials.value
        XCTAssertNil(saved)
        XCTAssertFalse(auth.isAuthenticated)
    }

    func testInvalidSavedPasswordIsRemovedWithoutRetryLoop() async {
        let credentials = MemoryCredentialStore(SavedCredentials(username: "alice", password: "old"))
        var requests = 0
        MockURLProtocol.handler = { _ in
            requests += 1
            return (401, Data(#"{"error":"Invalid"}"#.utf8), [:])
        }
        let tokens = TokenStore()
        let auth = AuthStore(api: testAPI(tokens: tokens), tokenStore: tokens, credentialStore: credentials)
        await auth.restoreSession()
        await auth.restoreSession()
        let saved = await credentials.value
        XCTAssertNil(saved)
        XCTAssertEqual(requests, 1)
        XCTAssertFalse(auth.isRestoringSession)
        XCTAssertNotNil(auth.loginError)
    }

    func testOfflineStartupPreservesCredentials() async {
        let stored = SavedCredentials(username: "alice", password: "test-password")
        let credentials = MemoryCredentialStore(stored)
        MockURLProtocol.handler = { _ in throw URLError(.cannotConnectToHost) }
        let tokens = TokenStore()
        let auth = AuthStore(api: testAPI(tokens: tokens), tokenStore: tokens, credentialStore: credentials)
        await auth.restoreSession()
        let saved = await credentials.value
        XCTAssertEqual(saved, stored)
        XCTAssertFalse(auth.isAuthenticated)
        XCTAssertFalse(auth.isRestoringSession)
    }

    func testSignOutDeletesCredentialsEvenWhenBackendIsOffline() async {
        let credentials = MemoryCredentialStore(SavedCredentials(username: "alice", password: "test-password"))
        MockURLProtocol.handler = { _ in throw URLError(.cannotConnectToHost) }
        let tokens = TokenStore()
        let auth = AuthStore(api: testAPI(tokens: tokens), tokenStore: tokens, credentialStore: credentials)
        await auth.logout()
        let saved = await credentials.value
        XCTAssertNil(saved)
        XCTAssertFalse(auth.isAuthenticated)
    }

    func testKeychainFailureDoesNotPreventManualLogin() async {
        let credentials = MemoryCredentialStore(failSaving: true)
        MockURLProtocol.handler = { _ in
            (200, Data(#"{"success":true,"token":"session","user":\#(userJSON)}"#.utf8), [:])
        }
        let tokens = TokenStore()
        let auth = AuthStore(api: testAPI(tokens: tokens), tokenStore: tokens, credentialStore: credentials)
        await auth.login(username: "alice", password: "test-password")
        XCTAssertTrue(auth.isAuthenticated)
        XCTAssertNotNil(auth.credentialWarning)
    }
}
