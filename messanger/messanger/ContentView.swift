//
//  ContentView.swift
//  messanger
//

import SwiftUI
import Combine

struct ContentView: View {
    @EnvironmentObject private var environment: AppEnvironment

    var body: some View {
        SessionGate(auth: environment.auth)
            .environment(\.locale, DateFormatters.interfaceLocale)
            .environmentObject(environment)
            .environmentObject(environment.auth)
            .environmentObject(environment.conversations)
            .environmentObject(environment.realtime)
    }
}

private struct SessionGate: View {
    @ObservedObject var auth: AuthStore

    var body: some View {
        Group {
            if auth.isRestoringSession {
                LoadingStateView(title: "Signing in…")
            } else {
                switch auth.state {
                case .loggedOut:
                    LoginView()
                case .authenticated:
                    Home()
                }
            }
        }
        .task { await auth.restoreSession() }
    }
}

#Preview {
    ContentView()
        .environmentObject(AppEnvironment())
}
