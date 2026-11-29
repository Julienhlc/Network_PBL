//
//  NewChatSheet.swift
//  messanger
//

import SwiftUI
import Combine

struct NewChatSheet: View {
    private enum Mode: String, CaseIterable {
        case direct = "Direct"
        case group = "Group"

        var title: String {
            switch self {
            case .direct: return "Direct Message"
            case .group: return "Group"
            }
        }
    }

    @Environment(\.dismiss) private var dismiss
    @EnvironmentObject private var auth: AuthStore
    @EnvironmentObject private var conversations: ConversationStore
    @EnvironmentObject private var environment: AppEnvironment

    @State private var mode: Mode = .direct
    @State private var search = ""
    @State private var users: [User] = []
    @State private var groupName = ""
    @State private var isLoadingUsers = false
    @State private var isSubmitting = false
    @State private var errorMessage: String?
    @State private var submittingUsername: String?

    private var filteredUsers: [User] {
        let currentID = auth.currentUser?.id
        let query = search.trimmingCharacters(in: .whitespacesAndNewlines)
        return users.filter { user in
            guard user.id != currentID else { return false }
            guard !query.isEmpty else { return true }
            return user.username.localizedCaseInsensitiveContains(query)
                || user.displayName.localizedCaseInsensitiveContains(query)
        }
    }

    var body: some View {
        VStack(spacing: 0) {
            HStack {
                Text("New Chat")
                    .font(.title3.weight(.semibold))
                Spacer()
                Button {
                    dismiss()
                } label: {
                    Image(systemName: "xmark")
                        .font(.system(size: 12, weight: .bold))
                }
                .buttonStyle(.plain)
            }
            .padding(16)

            Picker("", selection: $mode) {
                ForEach(Mode.allCases, id: \.self) { mode in
                    Text(mode.title).tag(mode)
                }
            }
            .pickerStyle(.segmented)
            .labelsHidden()
            .padding(.horizontal, 16)
            .padding(.bottom, 12)

            if let errorMessage {
                ErrorBanner(message: errorMessage, onDismiss: { self.errorMessage = nil })
                    .padding(.bottom, 6)
            }

            switch mode {
            case .direct:
                directContent
            case .group:
                groupContent
            }
        }
        .frame(width: 420, height: 500)
        .background(Color(nsColor: .windowBackgroundColor))
        .task {
            await loadUsers()
        }
    }

    private var directContent: some View {
        VStack(spacing: 8) {
            HStack(spacing: 7) {
                Image(systemName: "magnifyingglass")
                    .font(.system(size: 11))
                    .foregroundStyle(.secondary)

                TextField("Username or name", text: $search)
                    .textFieldStyle(.plain)
                    .font(.system(size: 12))
            }
            .padding(.vertical, 7)
            .padding(.horizontal, 10)
            .background(Color.primary.opacity(0.07), in: RoundedRectangle(cornerRadius: 9))
            .padding(.horizontal, 16)

            if isLoadingUsers {
                LoadingStateView(title: "Loading users…")
            } else if filteredUsers.isEmpty {
                EmptyStateView(
                    icon: "person.crop.circle.badge.questionmark",
                    title: "No users found",
                    message: "Check the username or ask your administrator to create an account."
                )
            } else {
                List(filteredUsers) { user in
                    Button {
                        createDirect(with: user)
                    } label: {
                        HStack(spacing: 10) {
                            AvatarView(user: user, size: 30)

                            VStack(alignment: .leading, spacing: 1) {
                                Text(user.displayName.isEmpty ? user.username : user.displayName)
                                    .font(.system(size: 13, weight: .medium))
                                Text("@\(user.username)")
                                    .font(.system(size: 11))
                                    .foregroundStyle(.secondary)
                            }

                            Spacer()

                            if submittingUsername == user.username {
                                ProgressView().controlSize(.small)
                            } else {
                                Image(systemName: "chevron.right")
                                    .font(.system(size: 10, weight: .semibold))
                                    .foregroundStyle(.tertiary)
                            }
                        }
                        .contentShape(Rectangle())
                    }
                    .buttonStyle(.plain)
                    .disabled(isSubmitting)
                }
                .listStyle(.inset)
            }
        }
    }

    private var groupContent: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text("Group name")
                .font(.caption)
                .foregroundStyle(.secondary)
                .padding(.horizontal, 16)

            TextField("For example, Network Project", text: $groupName)
                .textFieldStyle(.plain)
                .padding(.horizontal, 16)

            Button {
                createGroup()
            } label: {
                HStack {
                    if isSubmitting {
                        ProgressView().controlSize(.small)
                    }
                    Text("Create Group")
                }
                .frame(maxWidth: .infinity)
                .padding(.vertical, 8)
            }
            .buttonStyle(.borderedProminent)
            .disabled(groupName.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty || isSubmitting)
            .padding(.horizontal, 16)

            Text("You'll own this group and can add members.")
                .font(.caption)
                .foregroundStyle(.secondary)
                .padding(.horizontal, 16)

            Spacer()
        }
        .padding(.top, 8)
    }

    private func loadUsers() async {
        guard users.isEmpty, !isLoadingUsers else { return }
        isLoadingUsers = true
        defer { isLoadingUsers = false }

        do {
            users = try await environment.api.users()
        } catch let error as APIError {
            errorMessage = error.userMessage
        } catch {
            errorMessage = "Unable to load users."
        }
    }

    private func createDirect(with user: User) {
        guard !isSubmitting else { return }
        isSubmitting = true
        submittingUsername = user.username
        errorMessage = nil

        Task {
            defer {
                isSubmitting = false
                submittingUsername = nil
            }
            do {
                _ = try await conversations.createDirectConversation(username: user.username)
                dismiss()
            } catch let error as APIError {
                errorMessage = error.userMessage
            } catch {
                errorMessage = "Unable to create the chat."
            }
        }
    }

    private func createGroup() {
        let name = groupName.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !name.isEmpty, !isSubmitting else { return }

        isSubmitting = true
        errorMessage = nil

        Task {
            defer { isSubmitting = false }
            do {
                _ = try await conversations.createGroup(name: name)
                dismiss()
            } catch let error as APIError {
                errorMessage = error.userMessage
            } catch {
                errorMessage = "Unable to create the group."
            }
        }
    }
}
