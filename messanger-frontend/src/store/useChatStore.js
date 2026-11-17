import { create } from "zustand";
import { clearImageCache, forgetImage } from "../lib/imageCache";

// The session token lives only in memory: no localStorage, no cookie.
// Reloading the page therefore requires a new login, by design.
const emptyState = {
  session: null,
  conversations: [],
  activeConversationId: null,
  messages: [],
  onlineUserIds: {},
  typingByConversation: {},
  unreadConversationIds: {},
  connectionStatus: "offline",
};

function sortById(messages) {
  return [...messages].sort((left, right) => left.id - right.id);
}

export const useChatStore = create((set, get) => ({
  ...emptyState,
  sessionNotice: "",

  startSession: (token, user) => set({ ...emptyState, session: { token, user }, sessionNotice: "" }),

  endSession: (notice = "") => {
    if (!get().session) {
      return;
    }
    clearImageCache();
    set({ ...emptyState, sessionNotice: notice });
  },

  setConnectionStatus: (connectionStatus) => set({ connectionStatus }),

  setConversations: (conversations) => set({ conversations }),

  addConversation: (conversation) =>
    set((state) => ({
      conversations: state.conversations.some((item) => item.id === conversation.id)
        ? state.conversations
        : [...state.conversations, conversation],
    })),

  removeConversation: (conversationId) =>
    set((state) => ({
      conversations: state.conversations.filter((item) => item.id !== conversationId),
      activeConversationId:
        state.activeConversationId === conversationId ? null : state.activeConversationId,
      messages: state.activeConversationId === conversationId ? [] : state.messages,
    })),

  selectConversation: (conversationId) =>
    set((state) => {
      const unreadConversationIds = { ...state.unreadConversationIds };
      delete unreadConversationIds[conversationId];
      return { activeConversationId: conversationId, messages: [], unreadConversationIds };
    }),

  setMessages: (conversationId, messages) => {
    if (get().activeConversationId === conversationId) {
      set({ messages: sortById(messages) });
    }
  },

  // HTTP responses and WebSocket notifications both land here; the message
  // ID de-duplicates them so one message never shows twice.
  upsertMessage: (message) =>
    set((state) => {
      if (message.conversation_id !== state.activeConversationId) {
        return {};
      }
      const others = state.messages.filter((item) => item.id !== message.id);
      return { messages: sortById([...others, message]) };
    }),

  removeMessage: (conversationId, messageId) => {
    forgetImage(messageId);
    set((state) =>
      conversationId === state.activeConversationId
        ? { messages: state.messages.filter((item) => item.id !== messageId) }
        : {},
    );
  },

  updateReactions: (conversationId, messageId, reactions) =>
    set((state) =>
      conversationId === state.activeConversationId
        ? {
            messages: state.messages.map((item) =>
              item.id === messageId ? { ...item, reactions } : item,
            ),
          }
        : {},
    ),

  markUnread: (conversationId) =>
    set((state) => ({
      unreadConversationIds: { ...state.unreadConversationIds, [conversationId]: true },
    })),

  setPresenceSnapshot: (users) =>
    set({ onlineUserIds: Object.fromEntries(users.map((user) => [user.id, true])) }),

  setPresence: (user, online) =>
    set((state) => {
      const onlineUserIds = { ...state.onlineUserIds };
      if (online) {
        onlineUserIds[user.id] = true;
      } else {
        delete onlineUserIds[user.id];
      }
      return { onlineUserIds };
    }),

  setTyping: (conversationId, user, isTyping) =>
    set((state) => {
      const users = { ...(state.typingByConversation[conversationId] || {}) };
      if (isTyping) {
        users[user.id] = user;
      } else {
        delete users[user.id];
      }
      return {
        typingByConversation: { ...state.typingByConversation, [conversationId]: users },
      };
    }),
}));

export function conversationTitle(conversation, currentUser) {
  if (!conversation) {
    return "";
  }
  if (conversation.type === "general") {
    return conversation.name || "General";
  }
  if (conversation.type === "direct") {
    const other = conversation.participants?.find((user) => user.id !== currentUser?.id);
    return other?.display_name || other?.username || "Direct chat";
  }
  return conversation.name || "Group";
}

export function directPartner(conversation, currentUser) {
  if (conversation?.type !== "direct") {
    return null;
  }
  return conversation.participants?.find((user) => user.id !== currentUser?.id) || null;
}
