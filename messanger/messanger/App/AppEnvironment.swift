//
//  AppEnvironment.swift
//  messanger
//

import Foundation
import Combine
import AppKit

@MainActor
final class AppEnvironment: ObservableObject {
    let tokenStore: TokenStore
    let api: APIClient
    let auth: AuthStore
    let conversations: ConversationStore
    let imageStore: ImageStore
    let realtime: RealtimeClient
    private var cancellables: Set<AnyCancellable> = []
    private var realtimeToken: String?

    init() {
        let tokenStore = TokenStore()
        let api = APIClient(baseURL: AppConfig.httpBaseURL, tokenStore: tokenStore)

        self.tokenStore = tokenStore
        self.api = api
        self.auth = AuthStore(
            api: api,
            tokenStore: tokenStore,
            credentialStore: ProcessInfo.processInfo.environment["XCODE_RUNNING_FOR_PREVIEWS"] == "1"
                ? nil : KeychainCredentialStore(serverURL: AppConfig.httpBaseURL)
        )
        self.conversations = ConversationStore(api: api)
        self.imageStore = ImageStore(api: api)
        self.realtime = RealtimeClient()

        auth.$state.dropFirst().sink { [weak self] state in
            guard let self else { return }
            switch state {
            case .authenticated:
                if let token = tokenStore.token, self.realtimeToken != token {
                    self.realtimeToken = token
                    self.realtime.start(token: token)
                }
            case .loggedOut:
                self.realtimeToken = nil
                self.realtime.stop()
                self.conversations.reset()
                Task { await self.imageStore.reset() }
            }
        }.store(in: &cancellables)

        realtime.events.sink { [weak self] event in
            guard let self, let user = self.auth.currentUser else { return }
            self.conversations.apply(event, currentUserID: user.id)
            if case .messageDeleted(_, let id) = event {
                Task { await self.imageStore.remove(messageID: id) }
            }
            if case .messageCreated(let message) = event,
               !self.conversations.conversations.contains(where: { $0.id == message.conversationId }) {
                Task { await self.conversations.load(currentUserID: user.id) }
            }
        }.store(in: &cancellables)

        realtime.didConnect.sink { [weak self] in
            guard let self, let user = self.auth.currentUser else { return }
            Task { await self.conversations.load(currentUserID: user.id) }
        }.store(in: &cancellables)

        NSWorkspace.shared.notificationCenter.publisher(for: NSWorkspace.didWakeNotification)
            .receive(on: RunLoop.main)
            .sink { [weak self] _ in self?.realtime.reconnect() }
            .store(in: &cancellables)
    }
}
