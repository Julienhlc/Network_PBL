//
//  LoginView.swift
//  messanger
//

import SwiftUI
import Combine

struct LoginView: View {
    @EnvironmentObject private var auth: AuthStore

    @State private var username = ""
    @State private var password = ""
    @State private var isPasswordVisible = false
    @FocusState private var focusedField: Field?

    private enum Field {
        case username
        case password
    }

    private var visibleError: String? {
        if let loginError = auth.loginError {
            return loginError
        }
        if case .loggedOut(let message) = auth.state {
            return message
        }
        return nil
    }

    var body: some View {
        ZStack {
            Color(nsColor: .windowBackgroundColor)
                .ignoresSafeArea()

            VStack(spacing: 24) {
                VStack(spacing: 10) {
                    ZStack {
                        RoundedRectangle(cornerRadius: 18, style: .continuous)
                            .fill(Color.blue)
                            .frame(width: 64, height: 64)
                        Image(systemName: "bubble.left.and.bubble.right.fill")
                            .font(.system(size: 26, weight: .semibold))
                            .foregroundStyle(.white)
                    }

                    Text("AirMes")
                        .font(.system(size: 30, weight: .bold, design: .rounded))
                    Text("Sign in to continue chatting")
                        .font(.callout)
                        .foregroundStyle(.secondary)
                }

                VStack(spacing: 12) {
                    loginField(
                        icon: "person",
                        title: "Username",
                        text: $username,
                        isSecure: false
                    )
                    .focused($focusedField, equals: .username)
                    .onSubmit { focusedField = .password }

                    loginField(
                        icon: "lock",
                        title: "Password",
                        text: $password,
                        isSecure: !isPasswordVisible,
                        trailing: {
                            Button {
                                isPasswordVisible.toggle()
                            } label: {
                                Image(systemName: isPasswordVisible ? "eye.slash" : "eye")
                                    .foregroundStyle(.secondary)
                            }
                            .buttonStyle(.plain)
                        }
                    )
                    .focused($focusedField, equals: .password)
                    .onSubmit { submit() }
                }

                if let visibleError {
                    HStack(spacing: 8) {
                        Image(systemName: "exclamationmark.circle.fill")
                            .foregroundStyle(.red)
                        Text(visibleError)
                            .font(.callout)
                            .foregroundStyle(.primary)
                        Spacer(minLength: 0)
                    }
                    .padding(.horizontal, 12)
                    .padding(.vertical, 9)
                    .background(Color.red.opacity(0.1), in: RoundedRectangle(cornerRadius: 10))
                }
                if let warning = auth.credentialWarning {
                    Text(warning)
                        .font(.caption)
                        .foregroundStyle(.orange)
                }

                Button(action: submit) {
                    HStack(spacing: 8) {
                        if auth.isBusy {
                            ProgressView()
                                .controlSize(.small)
                        }
                        Text(auth.isBusy ? "Signing in…" : "Sign In")
                            .fontWeight(.semibold)
                    }
                    .frame(maxWidth: .infinity)
                    .padding(.vertical, 10)
                }
                .buttonStyle(.borderedProminent)
                .controlSize(.large)
                .disabled(auth.isBusy)

                serverStatusRow

                //Text("Accounts are provided by your server administrator.")
                    .font(.caption)
                    .foregroundStyle(.tertiary)
                //Text("Your login is saved securely in Keychain for automatic sign-in. Signing out removes it.")
                    .font(.caption2)
                    .foregroundStyle(.secondary)
                    .multilineTextAlignment(.center)
            }
            .padding(28)
            .frame(width: 380)
            .background(.ultraThinMaterial, in: RoundedRectangle(cornerRadius: 22, style: .continuous))
            .overlay {
                RoundedRectangle(cornerRadius: 22, style: .continuous)
                    .stroke(Color.primary.opacity(0.08), lineWidth: 1)
            }
            .shadow(color: .black.opacity(0.18), radius: 30, y: 16)
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .task {
            if username.isEmpty { username = auth.savedUsername ?? "" }
            focusedField = .username
            await auth.checkServer()
        }
    }

    private var serverStatusRow: some View {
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
        case .some(true): return "Server available"
        case .some(false): return "Server unavailable"
        case .none: return "Checking connection…"
        }
    }

    @ViewBuilder
    private func loginField<Trailing: View>(
        icon: String,
        title: String,
        text: Binding<String>,
        isSecure: Bool,
        @ViewBuilder trailing: () -> Trailing = { EmptyView() }
    ) -> some View {
        HStack(spacing: 10) {
            Image(systemName: icon)
                .foregroundStyle(.secondary)
                .frame(width: 16)

            Group {
                if isSecure {
                    SecureField(title, text: text)
                } else {
                    TextField(title, text: text)
                }
            }
            .textFieldStyle(.plain)

            trailing()
        }
        .padding(.horizontal, 12)
        .padding(.vertical, 10)
        .background(Color.primary.opacity(0.06), in: RoundedRectangle(cornerRadius: 10))
        .overlay {
            RoundedRectangle(cornerRadius: 10)
                .stroke(Color.primary.opacity(0.08), lineWidth: 1)
        }
    }

    private func submit() {
        guard !auth.isBusy else { return }
        Task {
            await auth.login(username: username, password: password)
        }
    }
}
