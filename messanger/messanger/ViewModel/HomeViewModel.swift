//
//  HomeViewModel.swift
//  messanger
//
//  Created by Andrei Smetanin on 19.10.2026.
//

import SwiftUI
import Combine

@MainActor
class HomeViewModel: ObservableObject {
    @Published var selectedTab = "All Chats"
    
    @Published var msgs : [RecentMessage] = recentMsgs
    
    // Selected Recent Tab...
    @Published var selectedrecentMsg: String? = recentMsgs.first?.id
    
    // Search...
    @Published var search: String = ""
    
    // Message...
    @Published var message = ""
    
    // Expended Viev...
    @Published var isExpanded: Bool = false
    
    // Piced Exanded Teb...
    @Published var pickedTab: String = "Media"

    // Chat list visibility...
    @Published var isChatListVisible = true
}
