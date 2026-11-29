import { useEffect, useRef } from "react";
import { createRealtimeConnection } from "../api/realtime";
import { listConversations } from "../api/conversations";
import { getMessages } from "../api/messages";
import { useChatStore } from "../store/useChatStore";

/**
 * Keep one authenticated WebSocket open while a session exists and route
 * its events into the store. Returns a stable `send(event)` function.
 * Events the store does not handle are passed to the optional `onOtherEvent`.
 */
export function useRealtime(onNotice, onOtherEvent) {
  const token = useChatStore((state) => state.session?.token);
  const connectionRef = useRef(null);
  const onNoticeRef = useRef(onNotice);
  const onOtherEventRef = useRef(onOtherEvent);

  useEffect(() => {
    onNoticeRef.current = onNotice;
    onOtherEventRef.current = onOtherEvent;
  }, [onNotice, onOtherEvent]);

  useEffect(() => {
    if (!token) {
      return undefined;
    }
    const store = useChatStore.getState;

    // After every (re)connection, fetch what may have been missed while the
    // socket was down: realtime events are never replayed by the server.
    async function resynchronize() {
      try {
        store().setConversations(await listConversations());
        const conversationId = store().activeConversationId;
        if (conversationId !== null) {
          store().setMessages(conversationId, await getMessages(conversationId));
        }
      } catch {
        // HTTP errors (including an expired session) are handled elsewhere.
      }
    }

    function handleEvent(event) {
      const state = store();
      const currentUserId = state.session?.user.id;
      switch (event.type) {
        case "presence_snapshot":
          state.setPresenceSnapshot(event.users);
          break;
        case "presence":
          state.setPresence(event.user, event.online);
          break;
        case "typing_start":
        case "typing_stop":
          if (event.user?.id !== currentUserId) {
            state.setTyping(event.conversation_id, event.user, event.type === "typing_start");
          }
          break;
        case "message_created":
        case "message_updated": {
          const { message } = event;
          if (message.sender) {
            state.setTyping(event.conversation_id, message.sender, false);
          }
          if (event.conversation_id === state.activeConversationId) {
            state.upsertMessage(message);
          } else if (event.type === "message_created") {
            state.markUnread(event.conversation_id);
            if (!state.conversations.some((item) => item.id === event.conversation_id)) {
              // Someone opened a new conversation with us.
              listConversations().then(state.setConversations).catch(() => {});
            }
          }
          break;
        }
        case "message_deleted":
          state.removeMessage(event.conversation_id, event.message_id);
          break;
        case "reaction_updated":
          state.updateReactions(event.conversation_id, event.message_id, event.reactions);
          break;
        case "error":
          onNoticeRef.current?.(`Realtime: ${event.error}`);
          break;
        default:
          onOtherEventRef.current?.(event);
          break;
      }
    }

    const connection = createRealtimeConnection({
      getToken: () => store().session?.token,
      onEvent: handleEvent,
      onStatus: (status) => store().setConnectionStatus(status),
      onAuthenticated: resynchronize,
      onRejected: () => store().endSession("Your session expired. Please log in again."),
    });
    connectionRef.current = connection;

    return () => {
      connection.close();
      connectionRef.current = null;
    };
  }, [token]);

  return (event) => connectionRef.current?.send(event) ?? false;
}
