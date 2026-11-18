import SwiftUI

struct GroupManagementSheet: View {
    @Environment(\.dismiss) private var dismiss
    @EnvironmentObject private var environment: AppEnvironment
    @EnvironmentObject private var auth: AuthStore
    @EnvironmentObject private var conversations: ConversationStore

    @State var group: Conversation
    @State private var name = ""
    @State private var users: [User] = []
    @State private var query = ""
    @State private var isBusy = false
    @State private var errorMessage: String?
    @State private var confirmation: Operation?

    private enum Operation {
        case rename, add(User), remove(User), transfer(User), leave, delete

        var confirmationTitle: String {
            switch self {
            case .remove(let user): return "Remove \(user.displayName) from the group?"
            case .transfer(let user): return "Transfer ownership to \(user.displayName)?"
            case .leave: return "Leave group?"
            case .delete: return "Permanently delete group?"
            default: return "Confirm action?"
            }
        }
    }

    private var isOwner: Bool { group.owner?.id == auth.currentUser?.id }
    private var availableUsers: [User] {
        users.filter { user in
            !group.isMember(user.id) &&
            (query.isEmpty || user.username.localizedCaseInsensitiveContains(query)
             || user.displayName.localizedCaseInsensitiveContains(query))
        }
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            HStack {
                Text("Manage Group").font(.headline)
                Spacer()
                Button("Done") { dismiss() }.keyboardShortcut(.cancelAction)
            }
            if let errorMessage {
                ErrorBanner(message: errorMessage, onDismiss: { self.errorMessage = nil })
            }
            HStack {
                TextField("Group name", text: $name).textFieldStyle(.roundedBorder)
                    .disabled(!isOwner || isBusy)
                if isOwner {
                    Button("Save") { perform(.rename) }
                        .disabled(isBusy || name.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
                }
            }
            Text("Members · \(group.participants.count)").font(.subheadline.weight(.semibold))
            List(group.participants) { user in
                HStack {
                    AvatarView(user: user, size: 28)
                    VStack(alignment: .leading) {
                        Text(user.displayName)
                        Text("@\(user.username)").font(.caption).foregroundStyle(.secondary)
                    }
                    Spacer()
                    if user.id == group.owner?.id {
                        Label("Owner", systemImage: "crown.fill").font(.caption)
                    } else if isOwner {
                        Menu {
                            Button("Transfer Ownership") { confirmation = .transfer(user) }
                            Button("Remove Member", role: .destructive) { confirmation = .remove(user) }
                        } label: {
                            Image(systemName: "ellipsis")
                        }
                        .menuStyle(.borderlessButton)
                        .frame(width: 24)
                        .disabled(isBusy)
                    }
                }
            }
            .frame(minHeight: 100, maxHeight: 180)

            if isOwner {
                Text("Add Member").font(.subheadline.weight(.semibold))
                TextField("Search by name or username", text: $query).textFieldStyle(.roundedBorder)
                if availableUsers.isEmpty {
                    Text("No users available.").font(.caption).foregroundStyle(.secondary)
                } else {
                    List(availableUsers) { user in
                        HStack {
                            Text("\(user.displayName) · @\(user.username)").font(.callout)
                            Spacer()
                            Button("Add") { perform(.add(user)) }.disabled(isBusy)
                        }
                    }
                    .frame(height: 120)
                }
            }
            HStack {
                if isBusy { ProgressView().controlSize(.small) }
                Spacer()
                if isOwner {
                    Text("Transfer ownership before leaving.")
                        .font(.caption).foregroundStyle(.secondary)
                    Button("Delete Group", role: .destructive) { confirmation = .delete }
                        .disabled(isBusy)
                } else {
                    Button("Leave Group", role: .destructive) { confirmation = .leave }
                        .disabled(isBusy)
                }
            }
        }
        .padding(20)
        .frame(width: 560)
        .task {
            name = group.name ?? ""
            do {
                users = try await environment.api.users()
            } catch let error as APIError { errorMessage = error.userMessage }
            catch { errorMessage = "Unable to load users." }
        }
        .alert(
            confirmation?.confirmationTitle ?? "",
            isPresented: Binding(
                get: { confirmation != nil },
                set: { if !$0 { confirmation = nil } }
            ),
            presenting: confirmation
        ) { operation in
            Button("Confirm", role: .destructive) { perform(operation) }
            Button("Cancel", role: .cancel) {}
        } message: { _ in
            Text("This action will affect the group for all its members.")
        }
    }

    private func perform(_ operation: Operation) {
        guard !isBusy else { return }
        isBusy = true
        errorMessage = nil
        let token = environment.tokenStore.token
        Task {
            defer { isBusy = false }
            do {
                let api = environment.api
                let updated: Conversation?
                switch operation {
                case .rename:
                    updated = try await api.renameGroup(groupID: group.id, name: name.trimmingCharacters(in: .whitespacesAndNewlines))
                case .add(let user):
                    updated = try await api.addGroupMember(groupID: group.id, username: user.username).group
                case .remove(let user):
                    updated = try await api.removeGroupMember(groupID: group.id, username: user.username)
                case .transfer(let user):
                    updated = try await api.transferGroupOwnership(groupID: group.id, username: user.username)
                case .leave:
                    try await api.leaveGroup(groupID: group.id)
                    updated = nil
                case .delete:
                    try await api.deleteGroup(groupID: group.id)
                    updated = nil
                }
                guard environment.tokenStore.token == token else { return }
                if let updated {
                    group = updated
                    name = updated.name ?? ""
                    conversations.upsert(updated)
                } else {
                    conversations.remove(conversationID: group.id)
                    // Group deletion revokes access to all its cached images.
                    await environment.imageStore.reset()
                    dismiss()
                }
            } catch let error as APIError {
                errorMessage = error.userMessage
                if error == .notFound || error == .forbidden {
                    if let user = auth.currentUser { await conversations.load(currentUserID: user.id) }
                }
            } catch {
                errorMessage = "Unable to update the group."
            }
        }
    }
}
