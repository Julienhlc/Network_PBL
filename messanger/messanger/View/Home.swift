//
//  Home.swift
//  messanger
//
//  Created by Andrei Smetanin on 19.10.2026.
//

import SwiftUI

// Screen...
var screen = NSScreen.main!.visibleFrame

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
                    NavigationSplitView {
                        AllChatsView()
                    } detail: {
                        Text("Select a chat")
                            .frame(maxWidth: .infinity, maxHeight: .infinity)
                    }
                case "Personal" : Text("Personal")
                case "Bots" : Text("Bots")
                case "Settings" : Text("Settings")
                default: Text("Not implemented")
                }
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity)
        }

        .ignoresSafeArea(edges: .all)
        .frame(width: screen.width / 1.2, height: screen.height - 60)
        .environmentObject(homeData)
    }
}

struct Home_Previews: PreviewProvider {
    static var previews: some View {
        Home()
    }
}
