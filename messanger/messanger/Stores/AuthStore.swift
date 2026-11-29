//
//  AuthStore.swift
//  messanger
//

import Foundation
import Combine

@MainActor
final class AuthStore: ObservableObject {
    enum State: Equatable {
        case loggedOut(message: String?)
        case authenticated(User)
    }

    @Published private(set) var state: State = .loggedOut(message: nil)
    @Published private(set) var isBusy = false
    @Published private(set) var isRestoringSession = true
    @Published private(set) var savedUsername: String?
    @Published private(set) var credentialWarning: String?
    @Published private(set) var serverAvailable: Bool?
    @Published var loginError: String?

    private let api: APIClient
    private let tokenStore: TokenStore
    private let credentialStore: (any CredentialStore)?
    private var didAttemptRestore = false
    private var cancellables: Set<AnyCancellable> = []

    init(api: APIClient, tokenStore: TokenStore, credentialStore: (any CredentialStore)? = nil) {
        self.api = api
        self.tokenStore = tokenStore
        self.credentialStore = credentialStore

        NotificationCenter.default.publisher(for: .apiUnauthorized)
            .receive(on: RunLoop.main)
            .sink { [weak self] notification in
                guard let self, let rejectedToken = notification.object as? String,
                      rejectedToken == self.tokenStore.token else { return }
                self.handleUnauthorized()
            }
            .store(in: &cancellables)
    }

    var currentUser: User? {
        if case .authenticated(let user) = state {
            return user
        }
        return nil
    }

    var isAuthenticated: Bool {
        currentUser != nil
    }

    func checkServer() async {
        do {
            try await api.health()
            serverAvailable = true
        } catch {
            serverAvailable = false
        }
    }

    func login(username: String, password: String) async {
        didAttemptRestore = true
        isRestoringSession = false
        await authenticate(username: username, password: password, automatic: false)
    }

    /// One attempt per app launch; network failures retain credentials for the next launch.
    func restoreSession() async {
        guard !didAttemptRestore else { return }
        didAttemptRestore = true
        defer { isRestoringSession = false }
        guard !isAuthenticated else { return }
        do {
            guard let credentials = try await credentialStore?.load() else { return }
            savedUsername = credentials.username
            await authenticate(username: credentials.username, password: credentials.password, automatic: true)
        } catch {
            loginError = "Unable to read saved credentials from Keychain. Please sign in manually."
        }
    }

    private func authenticate(username: String, password: String, automatic: Bool) async {
        guard !isBusy else { return }

        let trimmedUsername = username.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmedUsername.isEmpty else {
            loginError = "Enter your username."
            return
        }
        guard !password.isEmpty else {
            loginError = "Enter your password."
            return
        }

        isBusy = true
        loginError = nil
        credentialWarning = nil
        defer { isBusy = false }

        do {
            let result = try await api.login(
                username: trimmedUsername,
                password: password
            )
            tokenStore.set(result.token)
            if !automatic {
                do {
                    try await credentialStore?.save(SavedCredentials(username: trimmedUsername, password: password))
                    savedUsername = trimmedUsername
                } catch {
                    credentialWarning = "Signed in, but credentials could not be saved to Keychain. Automatic sign-in is unavailable."
                }
            }
            serverAvailable = true
            state = .authenticated(result.user)
        } catch let error as APIError {
            loginError = error.isUnauthorized ? "Invalid username or password." : error.userMessage
            if automatic, error.isUnauthorized {
                do {
                    try await credentialStore?.delete()
                    savedUsername = nil
                } catch {
                    credentialWarning = "Saved credentials could not be removed from Keychain."
                }
            }
            if case .transport = error {
                serverAvailable = false
            }
        } catch {
            loginError = "Unable to sign in."
        }
    }

    func logout() async {
        guard !isBusy else { return }
        isBusy = true
        credentialWarning = nil
        defer { isBusy = false }

        do {
            try await credentialStore?.delete()
            savedUsername = nil
        } catch {
            credentialWarning = "Saved credentials could not be removed from Keychain. Automatic sign-in has been disabled."
        }
        // Если сервер уже недоступен, локальный выход всё равно должен работать.
        try? await api.logout()
        finishSession(message: nil)
    }

    func refreshProfile() async {
        guard isAuthenticated, let token = tokenStore.token else { return }
        guard let user = try? await api.currentUser(), tokenStore.token == token else { return }
        state = .authenticated(user)
    }

    func handleUnauthorized() {
        guard isAuthenticated else { return }
        finishSession(message: "Your session has expired. Please sign in again.")
    }

    private func finishSession(message: String?) {
        tokenStore.clear()
        state = .loggedOut(message: message)
        NotificationCenter.default.post(name: .sessionDidEnd, object: nil)
    }
}
