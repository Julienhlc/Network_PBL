//
//  EditMessageSheet.swift
//  messanger
//

import SwiftUI
import Combine

struct EditMessageSheet: View {
    @Environment(\.dismiss) private var dismiss

    let message: Message
    let onSave: (String) async -> Bool

    @State private var text: String
    @State private var isSaving = false

    init(message: Message, onSave: @escaping (String) async -> Bool) {
        self.message = message
        self.onSave = onSave
        _text = State(initialValue: message.content ?? "")
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            Text("Edit Message")
                .font(.headline)

            TextEditor(text: $text)
                .font(.system(size: 13))
                .scrollContentBackground(.hidden)
                .padding(6)
                .frame(minHeight: 90)
                .background(Color.primary.opacity(0.06), in: RoundedRectangle(cornerRadius: 9))
                .overlay {
                    RoundedRectangle(cornerRadius: 9)
                        .stroke(Color.primary.opacity(0.08), lineWidth: 1)
                }

            HStack {
                Spacer()

                Button("Cancel") {
                    dismiss()
                }
                .keyboardShortcut(.cancelAction)

                Button(isSaving ? "Saving…" : "Save") {
                    save()
                }
                .buttonStyle(.borderedProminent)
                .keyboardShortcut(.defaultAction)
                .disabled(
                    isSaving
                        || text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
                )
            }
        }
        .padding(18)
        .frame(width: 420)
    }

    private func save() {
        guard !isSaving else { return }
        isSaving = true

        Task {
            let saved = await onSave(text)
            isSaving = false
            if saved {
                dismiss()
            }
        }
    }
}
