//
//  SettingsView.swift
//  messanger
//

import SwiftUI
import Combine

struct SettingsView: View {
    @EnvironmentObject private var auth: AuthStore

    @State private var isLogoutConfirmationPresented = false

    private var user: User? {
        auth.currentUser
    }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 20) {
                Text("Settings")
                    .font(.system(size: 22, weight: .bold))

                accountSection
                serverSection
                aboutSection

                Spacer(minLength: 20)
            }
            .padding(24)
            .frame(maxWidth: 640, alignment: .leading)
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
        .alert("Sign out?", isPresented: $isLogoutConfirmationPresented) {
            Button("Sign Out", role: .destructive) {
                Task { await auth.logout() }
            }
            Button("Cancel", role: .cancel) {}
        } message: {
            Text("Your server session will be ended and saved login credentials will be removed from Keychain.")
        }
    }

    private var accountSection: some View {
        VStack(alignment: .leading, spacing: 12) {
            sectionTitle("Account")

            HStack(spacing: 12) {
                if let user {
                    AvatarView(user: user, size: 48)

                    VStack(alignment: .leading, spacing: 2) {
                        Text(user.displayName.isEmpty ? user.username : user.displayName)
                            .font(.headline)
                        Text("@\(user.username)")
                            .font(.caption)
                            .foregroundStyle(.secondary)
                    }
                }

                Spacer()
            }

            Text("Automatic sign-in uses macOS Keychain. Signing out removes saved credentials.")
                .font(.caption)
                .foregroundStyle(.secondary)
            if let warning = auth.credentialWarning {
                Text(warning).font(.caption).foregroundStyle(.orange)
            }

            Button("Sign Out") {
                isLogoutConfirmationPresented = true
            }
            .buttonStyle(.bordered)
            .disabled(auth.isBusy)
        }
        .padding(16)
        .background(Color.primary.opacity(0.04), in: RoundedRectangle(cornerRadius: 12))
    }

    private var serverSection: some View {
        VStack(alignment: .leading, spacing: 10) {
            sectionTitle("Server")

            labeledValue("HTTP", value: AppConfig.httpBaseURLString)
            labeledValue("WebSocket", value: AppConfig.webSocketURL.absoluteString)

            HStack(spacing: 8) {
                Circle()
                    .fill(serverColor)
                    .frame(width: 8, height: 8)

                Text(serverText)
                    .font(.caption)
                    .foregroundStyle(.secondary)

                Spacer()

                Button("Check") {
                    Task { await auth.checkServer() }
                }
                .buttonStyle(.borderless)
                .font(.caption)
            }

            Text("Set AIRMES_HTTP_URL and AIRMES_WS_URL at launch to change the server addresses.")
                .font(.caption2)
                .foregroundStyle(.tertiary)
                .fixedSize(horizontal: false, vertical: true)
        }
        .padding(16)
        .background(Color.primary.opacity(0.04), in: RoundedRectangle(cornerRadius: 12))
    }

    private var aboutSection: some View {
        VStack(alignment: .leading, spacing: 10) {
            sectionTitle("About")

            labeledValue("Version", value: appVersion)
            labeledValue("Client", value: "AirMes macOS")
        }
        .padding(16)
        .background(Color.primary.opacity(0.04), in: RoundedRectangle(cornerRadius: 12))
    }

    private func sectionTitle(_ title: String) -> some View {
        Text(title.uppercased())
            .font(.system(size: 10, weight: .semibold))
            .foregroundStyle(.secondary)
    }

    private func labeledValue(_ title: String, value: String) -> some View {
        HStack(alignment: .firstTextBaseline) {
            Text(title)
                .font(.caption)
                .foregroundStyle(.secondary)
                .frame(width: 80, alignment: .leading)

            Text(value)
                .font(.system(size: 12, design: .monospaced))
                .textSelection(.enabled)
                .lineLimit(1)
                .truncationMode(.middle)

            Spacer(minLength: 0)
        }
    }

    private var serverColor: Color {
        switch auth.serverAvailable {
        case .some(true): return .green
        case .some(false): return .red
        case .none: return .gray
        }
    }

    private var serverText: String {
        switch auth.serverAvailable {
        case .some(true): return "Available"
        case .some(false): return "Unavailable"
        case .none: return "Not checked"
        }
    }

    private var appVersion: String {
        let version = Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? "1.0"
        let build = Bundle.main.infoDictionary?["CFBundleVersion"] as? String ?? "1"
        return "\(version) (\(build))"
    }
}
