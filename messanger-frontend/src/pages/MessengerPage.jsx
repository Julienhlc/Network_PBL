import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Navigate, useNavigate } from "react-router-dom";
import Sidebar from "../components/Sidebar";
import ProtectedImage from "../components/ProtectedImage";
import { logout } from "../api/auth";
import {
  createDirectConversation,
  leaveGroup,
  listConversations,
} from "../api/conversations";
import { errorMessage } from "../api/http";
import { getMessages, sendImageMessage, sendTextMessage } from "../api/messages";
import { useRealtime } from "../hooks/useRealtime";
import { ACCEPTED_IMAGE_TYPES, prepareImageForUpload } from "../lib/prepareImage";
import { conversationTitle, directPartner, useChatStore } from "../store/useChatStore";
import "./MessengerPage.css";

const TYPING_STOP_DELAY_MS = 1500;

function initial(name) {
  return (name || "?").charAt(0).toUpperCase();
}

function MessengerPage() {
  const navigate = useNavigate();
  const fileInputRef = useRef(null);
  const messagesEndRef = useRef(null);
  const typingTimerRef = useRef(null);
  const typingConversationRef = useRef(null);

  const session = useChatStore((state) => state.session);
  const conversations = useChatStore((state) => state.conversations);
  const activeConversationId = useChatStore((state) => state.activeConversationId);
  const messages = useChatStore((state) => state.messages);
  const onlineUserIds = useChatStore((state) => state.onlineUserIds);
  const typingByConversation = useChatStore((state) => state.typingByConversation);
  const unreadConversationIds = useChatStore((state) => state.unreadConversationIds);
  const connectionStatus = useChatStore((state) => state.connectionStatus);

  const [chatMenuOpen, setChatMenuOpen] = useState(false);
  const [attachmentMenuOpen, setAttachmentMenuOpen] = useState(false);
  const [messageText, setMessageText] = useState("");
  const [pendingImage, setPendingImage] = useState(null);
  const [notice, setNotice] = useState("");
  const [sending, setSending] = useState(false);

  const showError = useCallback((error) => {
    setNotice(typeof error === "string" ? error : errorMessage(error));
  }, []);

  const sendRealtimeEvent = useRealtime(showError);
  const currentUser = session?.user;

  const chats = useMemo(
    () =>
      conversations.map((conversation) => {
        const partner = directPartner(conversation, currentUser);
        return {
          id: conversation.id,
          name: conversationTitle(conversation, currentUser),
          online: partner ? Boolean(onlineUserIds[partner.id]) : null,
          unread: Boolean(unreadConversationIds[conversation.id]),
        };
      }),
    [conversations, currentUser, onlineUserIds, unreadConversationIds],
  );

  const selectedConversation = conversations.find(
    (conversation) => conversation.id === activeConversationId,
  );
  const selectedName = conversationTitle(selectedConversation, currentUser);
  const typingNames = Object.values(typingByConversation[activeConversationId] || {}).map(
    (user) => user.display_name || user.username,
  );

  useEffect(() => {
    if (!session) {
      return;
    }
    listConversations()
      .then(useChatStore.getState().setConversations)
      .catch(showError);
  }, [session, showError]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ block: "end" });
  }, [messages, activeConversationId]);

  useEffect(() => () => clearTimeout(typingTimerRef.current), []);

  function stopTyping() {
    clearTimeout(typingTimerRef.current);
    typingTimerRef.current = null;
    if (typingConversationRef.current !== null) {
      sendRealtimeEvent({
        type: "typing_stop",
        conversation_id: typingConversationRef.current,
      });
      typingConversationRef.current = null;
    }
  }

  function handleTyping(value) {
    setMessageText(value);
    if (!activeConversationId) {
      return;
    }
    if (!value.trim()) {
      stopTyping();
      return;
    }
    if (typingConversationRef.current !== activeConversationId) {
      stopTyping();
      if (sendRealtimeEvent({ type: "typing_start", conversation_id: activeConversationId })) {
        typingConversationRef.current = activeConversationId;
      }
    }
    clearTimeout(typingTimerRef.current);
    typingTimerRef.current = setTimeout(stopTyping, TYPING_STOP_DELAY_MS);
  }

  function clearPendingImage() {
    if (pendingImage?.url) {
      URL.revokeObjectURL(pendingImage.url);
    }
    setPendingImage(null);
  }

  async function handleSelectChat(conversationId) {
    stopTyping();
    clearPendingImage();
    setMessageText("");
    setChatMenuOpen(false);
    setAttachmentMenuOpen(false);
    setNotice("");
    const store = useChatStore.getState();
    store.selectConversation(conversationId);
    try {
      store.setMessages(conversationId, await getMessages(conversationId));
    } catch (error) {
      showError(error);
    }
  }

  async function handleAddChat() {
    const name = window.prompt("Enter your friend's username ♡");
    if (!name?.trim()) return;

    try {
      const conversation = await createDirectConversation(name.trim());
      useChatStore.getState().addConversation(conversation);
      await handleSelectChat(conversation.id);
    } catch (error) {
      showError(error);
    }
  }

  async function handleLeaveGroup() {
    if (!selectedConversation) return;
    setChatMenuOpen(false);
    if (!window.confirm(`Leave group ${selectedName}?`)) return;

    try {
      await leaveGroup(selectedConversation.id);
      useChatStore.getState().removeConversation(selectedConversation.id);
    } catch (error) {
      showError(error);
    }
  }

  async function handleLogout() {
    stopTyping();
    clearPendingImage();
    try {
      await logout();
    } catch {
      // The session is cleared locally either way.
    }
    useChatStore.getState().endSession();
    navigate("/login");
  }

  function handleImageSelection(event) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;

    if (!ACCEPTED_IMAGE_TYPES.includes(file.type)) {
      showError("Please select a JPEG, PNG or WebP image.");
      return;
    }

    clearPendingImage();
    setPendingImage({ file, url: URL.createObjectURL(file) });
    setAttachmentMenuOpen(false);
  }

  async function handleSendMessage(event) {
    event.preventDefault();
    if (!activeConversationId || sending) return;

    const text = messageText.trim();
    if (!text && !pendingImage) return;

    const conversationId = activeConversationId;
    const store = useChatStore.getState();
    setSending(true);
    setNotice("");
    stopTyping();
    try {
      // A bubble with both an image and text becomes two messages: the
      // backend stores images and text separately.
      if (pendingImage) {
        const { blob, filename } = await prepareImageForUpload(pendingImage.file);
        store.upsertMessage(await sendImageMessage(conversationId, blob, filename));
        clearPendingImage();
      }
      if (text) {
        store.upsertMessage(await sendTextMessage(conversationId, text));
        setMessageText("");
      }
    } catch (error) {
      showError(error);
    } finally {
      setSending(false);
    }
  }

  if (!session) {
    return <Navigate to="/login" replace />;
  }

  return (
    <main className="messenger-page">
      <div className="sparkle sparkle-1">✦</div>
      <div className="sparkle sparkle-2">✧</div>
      <div className="sparkle sparkle-3">✦</div>
      <div className="sparkle sparkle-4">✧</div>
      <div className="sparkle sparkle-5">✦</div>
      <div className="sparkle sparkle-6">✧</div>

      <Sidebar
        chats={chats}
        currentUserName={currentUser.display_name || currentUser.username}
        selectedChatId={activeConversationId}
        onSelectChat={handleSelectChat}
        onAddChat={handleAddChat}
        onLogout={handleLogout}
      />

      <section className="chat-area">
        {connectionStatus !== "online" && (
          <p className="connection-status" role="status">
            {connectionStatus === "connecting" ? "CONNECTING..." : "OFFLINE, RECONNECTING..."}
          </p>
        )}

        {notice && (
          <p className="app-notice" role="alert">
            {notice}
            <button type="button" aria-label="Dismiss" onClick={() => setNotice("")}>
              ×
            </button>
          </p>
        )}

        {!selectedConversation ? (
          <div className="empty-chat">
            <h1>CHOOSE CHAT</h1>
          </div>
        ) : (
          <>
            <header className="conversation-header">
              <h1>{selectedName}</h1>

              {selectedConversation.type === "group" && (
                <div className="chat-menu-container">
                  <button
                    className="header-menu-button"
                    type="button"
                    aria-label="Chat options"
                    aria-expanded={chatMenuOpen}
                    onClick={() => setChatMenuOpen((prev) => !prev)}
                  >
                    <span />
                    <span />
                    <span />
                  </button>

                  {chatMenuOpen && (
                    <div className="chat-dropdown">
                      <button type="button" onClick={handleLeaveGroup}>
                        LEAVE GROUP
                      </button>
                    </div>
                  )}
                </div>
              )}
            </header>

            <div className="messages-area">
              {messages.map((message) => {
                const mine = message.sender?.id === currentUser.id;
                const authorName = message.sender
                  ? message.sender.display_name || message.sender.username
                  : "Deleted user";
                return (
                  <div
                    className={`message-row ${mine ? "mine" : "theirs"}`}
                    key={message.id}
                  >
                    {!mine && (
                      <div className="avatar message-avatar">{initial(authorName)}</div>
                    )}

                    <div className="message-bubble">
                      <span className="message-author">{authorName}</span>

                      {message.message_type === "text" && (
                        <span className="message-text">{message.content}</span>
                      )}

                      {message.message_type === "image" && message.image && (
                        <ProtectedImage message={message} />
                      )}
                    </div>

                    {mine && (
                      <div className="avatar message-avatar">
                        {initial(currentUser.display_name || currentUser.username)}
                      </div>
                    )}
                  </div>
                );
              })}
              <div ref={messagesEndRef} />
            </div>

            {typingNames.length > 0 && (
              <p className="typing-indicator" aria-live="polite">
                {typingNames.join(", ")} {typingNames.length > 1 ? "ARE" : "IS"} TYPING...
              </p>
            )}

            {pendingImage && (
              <div className="image-preview">
                <img src={pendingImage.url} alt="Selected preview" />
                <span>{pendingImage.file.name}</span>

                <button
                  type="button"
                  aria-label="Remove selected image"
                  onClick={clearPendingImage}
                >
                  ×
                </button>
              </div>
            )}

            <form className="message-bar" onSubmit={handleSendMessage}>
              <div className="attachment-container">
                <button
                  className="menu-button"
                  type="button"
                  aria-label="Add attachment"
                  aria-expanded={attachmentMenuOpen}
                  onClick={() => setAttachmentMenuOpen((prev) => !prev)}
                >
                  <span />
                  <span />
                  <span />
                </button>

                {attachmentMenuOpen && (
                  <div className="attachment-dropdown">
                    <button
                      type="button"
                      onClick={() => fileInputRef.current?.click()}
                    >
                      ADD IMAGE
                    </button>
                  </div>
                )}

                <input
                  ref={fileInputRef}
                  className="hidden-file-input"
                  type="file"
                  accept={ACCEPTED_IMAGE_TYPES.join(",")}
                  onChange={handleImageSelection}
                />
              </div>

              <input
                className="message-input"
                type="text"
                placeholder="TYPING..."
                aria-label="Type a message"
                value={messageText}
                onChange={(event) => handleTyping(event.target.value)}
              />

              <button
                className="send-button"
                type="submit"
                aria-label="Send message"
                disabled={sending}
              >
                ↑
              </button>
            </form>
          </>
        )}
      </section>
    </main>
  );
}

export default MessengerPage;
