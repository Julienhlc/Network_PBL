//
//  Home.swift
//  messanger
//
//  Created by Andrei Smetanin on 19.10.2026.
//

import SwiftUI

struct Home: View {
    @StateObject var homeData = HomeViewModel()

    var body: some View {

        HStack(spacing: 0) {
            VStack {
                // Tab button

                TabButton(image: "message", title: "All Chats", selectedTab: $homeData.selectedTab)

                TabButton(image: "person", title: "Personal", selectedTab: $homeData.selectedTab)

                TabButton(image: "bubble", title: "Bots", selectedTab: $homeData.selectedTab)

                Spacer()

                TabButton(image: "gear", title: "Settings", selectedTab: $homeData.selectedTab)

            }
            .padding()
            .padding(.top, 35)
            .background(BlurView())

            // Tab Content...

            ZStack {
                switch homeData.selectedTab {
                //case "All Chats" : NavigationView{AllChatsView()}
                case "All Chats":
                    NavigationSplitView(columnVisibility: Binding(
                        get: { homeData.isChatListVisible ? .all : .detailOnly },
                        set: { homeData.isChatListVisible = ($0 != .detailOnly) }
                    )) {
                        AllChatsView()
                            // Держим колонку чатов в разумных пределах,
                            // чтобы на широком экране она не растягивалась.
                            .navigationSplitViewColumnWidth(min: 240, ideal: 280, max: 360)
                    } detail: {
                        Text("Select a chat")
                            .frame(maxWidth: .infinity, maxHeight: .infinity)
                    }
                    // Убираем системный тулбар окна
                    // Переключатель списка чатов теперь в шапке диалога.
                    .toolbar(.hidden, for: .windowToolbar)
                case "Personal" : Text("Personal")
                case "Bots" : Text("Bots")
                case "Settings" : Text("Settings")
                default: Text("Not implemented")
                }
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity)
        }
        // Тянем контент на всё доступное пространство окна (в т.ч. на весь экран)
        // вместо фиксированного размера от NSScreen.
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .ignoresSafeArea(edges: .all)
        .environmentObject(homeData)
    }
}

struct Home_Previews: PreviewProvider {
    static var previews: some View {
        Home()
    }
}
