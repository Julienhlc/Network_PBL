//
//  RecentCardView.swift
//  messanger
//
//  Created by Andrei Smetanin on 19.10.2026.
//

import SwiftUI

struct RecentCardView: View {
    var recentMsg: RecentMessage
    var body: some View {
        HStack{
            Image(recentMsg.userImage)
                .resizable()
                .aspectRatio(contentMode: .fill)
                .frame(width: 40, height: 40)
                .clipShape(Circle())
                //.padding(.leading, 10)
            VStack(spacing: 4){
                HStack{
                    VStack(alignment: .leading, spacing: 4, content: {
                        Text(recentMsg.userName)
                            .fontWeight(.bold)
                        Text(recentMsg.lastMsg)
                            .font(.caption)
                    })
                    
                    Spacer(minLength: 10)
                    
                    VStack{
                        Text(recentMsg.lastMsgTime)
                            .font(.caption)
                        
                        Text(recentMsg.pendingMsgs)
                            .font(.caption2)
                            .padding(5)
                            .foregroundColor(.white)
                            .background(Color.blue)
                            .clipShape(Circle())
                            
                    }
                }
            }
        }
    }
}
