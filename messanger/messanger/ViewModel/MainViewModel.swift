//
//  MainViewModel.swift
//  messanger
//
//  UI-состояние основного окна. Данные живут в ConversationStore/ChatStore.
//

import SwiftUI
import Combine

@MainActor
final class MainViewModel: ObservableObject {
    @Published var selectedTab = "All Chats"
    @Published var isChatListVisible = true
    @Published var isInfoPanelVisible = false
}
