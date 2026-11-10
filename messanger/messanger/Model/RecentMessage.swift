//
//  RecentMessage.swift
//  messanger
//
//  Created by Andrei Smetanin on 19.10.2026.
//

import SwiftUI

struct RecentMessage : Identifiable {

    var id = UUID().uuidString
    var lastMsg : String
    var lastMsgTime : String
    var pendingMsgs : String
    var userName : String
    var userImage : String
    var allMsgs: [Message]
}

var recentMsgs : [RecentMessage] = [

    RecentMessage( lastMsg: "Apple Tech", lastMsgTime: "15:00", pendingMsgs: "9", userName:
        "iJustine", userImage: "p", allMsgs: Eachmsg.shuffled()),
    RecentMessage(lastMsg: "New Album Is Going To Be Released!!!!", lastMsgTime: "14:32",
        pendingMsgs: "2", userName: "Taylor", userImage: "p", allMsgs: Eachmsg.shuffled())
    ,RecentMessage( lastMsg: "Hi this is Steve Rogers !!!", lastMsgTime: "14:35", pendingMsgs:
        "2", userName: "Steve", userImage: "p", allMsgs: Eachmsg.shuffled())
]
