//
//  Home.swift
//  messanger
//

import SwiftUI
import Combine

struct Home: View {
    @EnvironmentObject private var auth: AuthStore
    @EnvironmentObject private var conversations: ConversationStore
    @EnvironmentObject private var environment: AppEnvironment
    @Environment(\.scenePhase) private var scenePhase

    @StateObject private var ui = MainViewModel()

    var body: some View {
        HStack(spacing: 0) {
            tabRail

            ZStack {
                switch ui.selectedTab {
                case "All Chats":
                    splitView(filter: .all)
                case "Direct":
                    splitView(filter: .direct)
                case "Settings":
                    SettingsView()
                default:
                    splitView(filter: .all)
                }
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity)
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .ignoresSafeArea(edges: .all)
        .environmentObject(ui)
        .task {
            guard let user = auth.currentUser else { return }
            await auth.refreshProfile()
            guard auth.currentUser?.id == user.id, !Task.isCancelled else { return }
            await conversations.load(currentUserID: user.id)
            // Group membership/name/ownership changes have no WS notifications.
            while !Task.isCancelled {
                do { try await Task.sleep(for: .seconds(30)) }
                catch { return }
                guard auth.currentUser?.id == user.id else { return }
                if scenePhase == .active {
                    await conversations.load(currentUserID: user.id)
                }
            }
        }
        .onChange(of: ui.selectedTab) {
            guard ui.selectedTab == "Direct",
                  let selected = conversations.selectedConversation,
                  selected.type != .direct else {
                return
            }
            conversations.selectedID = nil
        }
        .onChange(of: scenePhase) {
            guard scenePhase == .active, let user = auth.currentUser else { return }
            environment.realtime.reconnect()
            Task { await conversations.load(currentUserID: user.id) }
        }
    }

    private var tabRail: some View {
        VStack {
            TabButton(image: "message", title: "All Chats", selectedTab: $ui.selectedTab)
            TabButton(image: "person", title: "Direct", selectedTab: $ui.selectedTab)

            Spacer()

            TabButton(image: "gear", title: "Settings", selectedTab: $ui.selectedTab)
        }
        .padding()
        .padding(.top, 35)
        .background(BlurView())
    }

    @ViewBuilder
    private func splitView(filter: ConversationFilter) -> some View {
        NavigationSplitView(
            columnVisibility: Binding(
                get: { ui.isChatListVisible ? .all : .detailOnly },
                set: { ui.isChatListVisible = ($0 != .detailOnly) }
            )
        ) {
            AllChatsView(filter: filter)
                .navigationSplitViewColumnWidth(min: 240, ideal: 290, max: 360)
        } detail: {
            if let user = auth.currentUser,
               let conversation = conversations.selectedConversation {
                ChatView(
                    conversation: conversation,
                    currentUser: user,
                    environment: environment
                )
                .id(conversation.id)
            } else {
                ChatPlaceholderView()
            }
        }
        .toolbar(.hidden, for: .windowToolbar)
    }
}

struct Home_Previews: PreviewProvider {
    static var previews: some View {
        let environment = AppEnvironment()
        Home()
            .environmentObject(environment)
            .environmentObject(environment.auth)
            .environmentObject(environment.conversations)
            .environmentObject(environment.realtime)
    }
}
