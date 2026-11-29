import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { logout } from "../../src/api/auth";
import { createDirectConversation, listConversations } from "../../src/api/conversations";
import { getMessages, sendImageMessage, sendTextMessage } from "../../src/api/messages";
import { useRealtime } from "../../src/hooks/useRealtime";
import { ACCEPTED_IMAGE_TYPES, prepareImageForUpload } from "../../src/lib/prepareImage";
import { conversationTitle, directPartner, useChatStore } from "../../src/store/useChatStore";
import Avatar from "./Avatar";
import Dialog from "./Dialog";
import { refreshDirectory, useDirectory } from "./directory";
import { describeError } from "./errors";
import { FEATURES } from "./features";
import { CreateGroupDialog, GroupSettingsDialog } from "./GroupDialogs";
import {
  BackIcon,
  ChatIcon,
  CloseIcon,
  HashIcon,
  LogoMark,
  LogoutIcon,
  PaperclipIcon,
  PlusIcon,
  SearchIcon,
  SendIcon,
  SettingsIcon,
  SparkleIcon,
  UsersIcon,
} from "./icons";
import MessageItem from "./MessageItem";
import ProfileDialog from "./ProfileDialog";

const TYPING_STOP_DELAY_MS = 1500;
const GROUP_WINDOW_MS = 5 * 60 * 1000;
// Group membership changes have no realtime event: refresh periodically.
const REFRESH_INTERVAL_MS = 45 * 1000;

const dayFormat = new Intl.DateTimeFormat(undefined, {
  weekday: "long",
  day: "numeric",
  month: "long",
});

function displayName(user) {
  return user ? user.display_name || user.username : "Deleted user";
}

function dayLabel(date) {
  const today = new Date();
  const yesterday = new Date();
  yesterday.setDate(today.getDate() - 1);
  if (date.toDateString() === today.toDateString()) return "Today";
  if (date.toDateString() === yesterday.toDateString()) return "Yesterday";
  return dayFormat.format(date);
}

// Turn the flat message list into day separators and sender groups.
function buildTimeline(messages) {
  const items = [];
  let previous = null;
  for (const message of messages) {
    const date = new Date(message.created_at);
    const day = date.toDateString();
    if (!previous || previous.day !== day) {
      items.push({ kind: "day", key: `day-${day}`, label: dayLabel(date) });
    }
    const senderId = message.sender?.id ?? null;
    const continues =
      previous &&
      previous.day === day &&
      previous.senderId === senderId &&
      date - previous.date < GROUP_WINDOW_MS;
    items.push({ kind: "message", key: message.id, message, date, continues });
    previous = { day, senderId, date };
  }
  return items;
}

function Workspace() {
  const fileInputRef = useRef(null);
  const composerRef = useRef(null);
  const scrollRef = useRef(null);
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

  const [search, setSearch] = useState("");
  const [messageText, setMessageText] = useState("");
  const [pendingImage, setPendingImage] = useState(null);
  const [notice, setNotice] = useState(null);
  const [sending, setSending] = useState(false);
  // One dialog at a time: "direct" | "group" | "settings" | "profile" | "news".
  const [dialog, setDialog] = useState(null);

  const showError = useCallback((error) => {
    setNotice({ kind: "error", text: typeof error === "string" ? error : describeError(error) });
  }, []);
  const showInfo = useCallback((text) => setNotice({ kind: "info", text }), []);

  const handleOtherEvent = useCallback((event) => {
    if (event.type === "user_updated" && event.user) {
      useDirectory.getState().upsertUser(event.user);
    }
  }, []);

  const sendRealtimeEvent = useRealtime(showError, handleOtherEvent);
  const currentUser = session.user;

  const chats = useMemo(
    () =>
      conversations.map((conversation) => {
        const partner = directPartner(conversation, currentUser);
        return {
          id: conversation.id,
          type: conversation.type,
          name: conversationTitle(conversation, currentUser),
          partner,
          online: partner ? Boolean(onlineUserIds[partner.id]) : null,
          unread: Boolean(unreadConversationIds[conversation.id]),
        };
      }),
    [conversations, currentUser, onlineUserIds, unreadConversationIds],
  );

  const query = search.trim().toLowerCase();
  const visibleChats = chats.filter((chat) => chat.name.toLowerCase().includes(query));
  const channels = visibleChats.filter((chat) => chat.type !== "direct");
  const directs = visibleChats.filter((chat) => chat.type === "direct");

  const selectedConversation = conversations.find(
    (conversation) => conversation.id === activeConversationId,
  );
  const selectedChat = chats.find((chat) => chat.id === activeConversationId);
  const typingNames = Object.values(typingByConversation[activeConversationId] || {}).map(
    displayName,
  );
  const timeline = useMemo(() => buildTimeline(messages), [messages]);

  // Initial load, then refresh conversations and profiles on focus and on a
  // slow timer (groups have no realtime notifications).
  useEffect(() => {
    function refresh() {
      listConversations()
        .then((list) => {
          const store = useChatStore.getState();
          store.setConversations(list);
          if (
            store.activeConversationId !== null &&
            !list.some((item) => item.id === store.activeConversationId)
          ) {
            store.selectConversation(null);
          }
        })
        .catch(() => {});
      refreshDirectory().catch(() => {});
    }
    listConversations().then(useChatStore.getState().setConversations).catch(showError);
    refreshDirectory().catch(() => {});
    const timer = setInterval(refresh, REFRESH_INTERVAL_MS);
    window.addEventListener("focus", refresh);
    return () => {
      clearInterval(timer);
      window.removeEventListener("focus", refresh);
    };
  }, [showError]);

  const lastMessageId = messages.at(-1)?.id;
  useEffect(() => {
    const element = scrollRef.current;
    if (element) element.scrollTop = element.scrollHeight;
  }, [lastMessageId, activeConversationId]);

  useEffect(() => () => clearTimeout(typingTimerRef.current), []);

  useEffect(() => {
    if (!notice) return undefined;
    const timer = setTimeout(() => setNotice(null), 6000);
    return () => clearTimeout(timer);
  }, [notice]);

  function stopTyping() {
    clearTimeout(typingTimerRef.current);
    typingTimerRef.current = null;
    if (typingConversationRef.current !== null) {
      sendRealtimeEvent({ type: "typing_stop", conversation_id: typingConversationRef.current });
      typingConversationRef.current = null;
    }
  }

  function handleTyping(value) {
    setMessageText(value);
    if (!activeConversationId) return;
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
    if (pendingImage?.url) URL.revokeObjectURL(pendingImage.url);
    setPendingImage(null);
  }

  async function handleSelectChat(conversationId) {
    stopTyping();
    clearPendingImage();
    setMessageText("");
    setNotice(null);
    const store = useChatStore.getState();
    store.selectConversation(conversationId);
    try {
      store.setMessages(conversationId, await getMessages(conversationId));
    } catch (error) {
      if ([403, 404].includes(error?.response?.status)) {
        // Deleted group, or we were removed from it.
        store.removeConversation(conversationId);
        showInfo("This conversation is no longer available.");
      } else {
        showError(error);
      }
    }
    composerRef.current?.focus();
  }

  function handleBack() {
    stopTyping();
    clearPendingImage();
    setMessageText("");
    useChatStore.getState().selectConversation(null);
  }

  function replaceConversation(group) {
    const store = useChatStore.getState();
    store.setConversations(
      store.conversations.map((item) => (item.id === group.id ? { ...item, ...group } : item)),
    );
  }

  function handleGroupRemoved() {
    if (!selectedConversation) return;
    useChatStore.getState().removeConversation(selectedConversation.id);
    setDialog(null);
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
  }

  function acceptImage(file) {
    if (!file) return;
    if (!ACCEPTED_IMAGE_TYPES.includes(file.type)) {
      showError("Only JPEG, PNG and WebP images are supported.");
      return;
    }
    clearPendingImage();
    setPendingImage({ file, url: URL.createObjectURL(file) });
    composerRef.current?.focus();
  }

  function handleFileInput(event) {
    const file = event.target.files?.[0];
    event.target.value = "";
    acceptImage(file);
  }

  function handlePaste(event) {
    const file = [...(event.clipboardData?.files || [])].find((item) =>
      item.type.startsWith("image/"),
    );
    if (file) {
      event.preventDefault();
      acceptImage(file);
    }
  }

  async function handleSend(event) {
    event?.preventDefault();
    if (!activeConversationId || sending) return;
    const text = messageText.trim();
    if (!text && !pendingImage) return;

    const conversationId = activeConversationId;
    const store = useChatStore.getState();
    setSending(true);
    setNotice(null);
    stopTyping();
    try {
      // The backend stores images and text as separate messages.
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
      composerRef.current?.focus();
    }
  }

  function handleComposerKeyDown(event) {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      handleSend(event);
    }
  }

  async function handleCreateDirect(username) {
    const conversation = await createDirectConversation(username);
    useChatStore.getState().addConversation(conversation);
    setDialog(null);
    await handleSelectChat(conversation.id);
  }

  async function handleGroupCreated(group, failures) {
    useChatStore.getState().addConversation(group);
    setDialog(null);
    await handleSelectChat(group.id);
    if (failures.length) {
      showError(`Group created, but these users could not be added: ${failures.join(", ")}.`);
    }
  }

  const connectionLabel =
    connectionStatus === "online"
      ? "Connected"
      : connectionStatus === "connecting"
        ? "Connecting…"
        : "Reconnecting…";

  return (
    <div className={`workspace ${selectedConversation ? "has-active" : ""}`}>
      <aside className="sidebar">
        <header className="sidebar-header">
          <div className="brand">
            <LogoMark size={26} />
            <span>AirMes</span>
          </div>
          <button
            className="icon-button"
            type="button"
            title="New direct message"
            aria-label="New direct message"
            onClick={() => setDialog("direct")}
          >
            <PlusIcon />
          </button>
        </header>

        <label className="search">
          <SearchIcon />
          <input
            type="search"
            placeholder="Search conversations"
            aria-label="Search conversations"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
          />
        </label>

        <nav className="conversation-nav" aria-label="Conversations">
          <ChatSection
            title="Channels & groups"
            chats={channels}
            activeId={activeConversationId}
            onSelect={handleSelectChat}
            action={
              <button
                className="section-action"
                type="button"
                title="Create a group"
                aria-label="Create a group"
                onClick={() => setDialog("group")}
              >
                <PlusIcon />
              </button>
            }
          />
          <ChatSection
            title="Direct messages"
            chats={directs}
            activeId={activeConversationId}
            onSelect={handleSelectChat}
            action={
              <button
                className="section-action"
                type="button"
                title="New direct message"
                aria-label="New direct message"
                onClick={() => setDialog("direct")}
              >
                <PlusIcon />
              </button>
            }
          />
          {query && visibleChats.length === 0 && (
            <p className="nav-empty">No conversation matches “{search.trim()}”.</p>
          )}
        </nav>

        <button className="whats-new" type="button" onClick={() => setDialog("news")}>
          <SparkleIcon />
          <span>What&apos;s new</span>
          <span className="badge badge-accent">{FEATURES.length}</span>
        </button>

        <footer className="sidebar-footer">
          <button
            className="me-button"
            type="button"
            title="Your profile"
            onClick={() => setDialog("profile")}
          >
            <Avatar
              name={displayName(currentUser)}
              userId={currentUser.id}
              online={connectionStatus === "online"}
            />
            <span className="me">
              <span className="me-name">{displayName(currentUser)}</span>
              <span className={`me-status status-${connectionStatus}`}>{connectionLabel}</span>
            </span>
          </button>
          <button
            className="icon-button"
            type="button"
            title="Sign out"
            aria-label="Sign out"
            onClick={handleLogout}
          >
            <LogoutIcon />
          </button>
        </footer>
      </aside>

      <main className="panel">
        {notice && (
          <div className={`toast toast-${notice.kind}`} role="alert">
            <span>{notice.text}</span>
            <button type="button" aria-label="Dismiss" onClick={() => setNotice(null)}>
              <CloseIcon size={14} />
            </button>
          </div>
        )}

        {!selectedConversation ? (
          <div className="panel-empty">
            <div className="panel-empty-icon">
              <ChatIcon />
            </div>
            <h1>Welcome, {displayName(currentUser)}</h1>
            <p>Pick a conversation in the sidebar, start a direct message or create a group.</p>
            <div className="panel-empty-actions">
              <button className="button button-secondary" type="button" onClick={() => setDialog("direct")}>
                <PlusIcon /> Direct message
              </button>
              <button className="button button-secondary" type="button" onClick={() => setDialog("group")}>
                <UsersIcon /> New group
              </button>
            </div>
          </div>
        ) : (
          <>
            <header className="panel-header">
              <button className="icon-button back-button" type="button" aria-label="Back" onClick={handleBack}>
                <BackIcon />
              </button>
              <ChatGlyph chat={selectedChat} />
              <div className="panel-title">
                <h1>{selectedChat?.name}</h1>
                <span className="panel-subtitle">
                  {selectedConversation.type === "direct"
                    ? selectedChat?.online
                      ? "Online"
                      : "Offline"
                    : selectedConversation.type === "general"
                      ? "Everyone in the workspace"
                      : `${selectedConversation.participants?.length ?? 0} members · owner ${displayName(
                          selectedConversation.owner,
                        )}`}
                </span>
              </div>

              {selectedConversation.type === "group" && (
                <button
                  className="icon-button"
                  type="button"
                  title="Group settings"
                  aria-label="Group settings"
                  onClick={() => setDialog("settings")}
                >
                  <SettingsIcon />
                </button>
              )}
            </header>

            <div className="timeline" ref={scrollRef}>
              {timeline.length === 0 && (
                <div className="timeline-empty">
                  <ChatGlyph chat={selectedChat} large />
                  <h2>{selectedChat?.name}</h2>
                  <p>This is the beginning of the conversation.</p>
                </div>
              )}
              {timeline.map((item) =>
                item.kind === "day" ? (
                  <div className="day-divider" key={item.key}>
                    <span>{item.label}</span>
                  </div>
                ) : (
                  <MessageItem
                    key={item.key}
                    message={item.message}
                    date={item.date}
                    continues={item.continues}
                    currentUserId={currentUser.id}
                    onError={showError}
                  />
                ),
              )}
            </div>

            <div className="composer-area">
              <p className="typing" aria-live="polite">
                {typingNames.length > 0 && (
                  <>
                    <span className="typing-dots" aria-hidden="true">
                      <i />
                      <i />
                      <i />
                    </span>
                    {typingNames.join(", ")} {typingNames.length > 1 ? "are" : "is"} typing…
                  </>
                )}
              </p>

              <form className="composer" onSubmit={handleSend}>
                {pendingImage && (
                  <div className="attachment">
                    <img src={pendingImage.url} alt="" />
                    <span className="attachment-name">{pendingImage.file.name}</span>
                    <button type="button" aria-label="Remove image" onClick={clearPendingImage}>
                      <CloseIcon size={14} />
                    </button>
                  </div>
                )}
                <div className="composer-row">
                  <button
                    className="icon-button"
                    type="button"
                    title="Attach an image"
                    aria-label="Attach an image"
                    onClick={() => fileInputRef.current?.click()}
                  >
                    <PaperclipIcon />
                  </button>
                  <input
                    ref={fileInputRef}
                    className="visually-hidden"
                    type="file"
                    accept={ACCEPTED_IMAGE_TYPES.join(",")}
                    onChange={handleFileInput}
                    tabIndex={-1}
                  />
                  <textarea
                    ref={composerRef}
                    rows={1}
                    placeholder={`Message ${selectedChat?.name ?? ""}`}
                    aria-label="Message"
                    value={messageText}
                    onChange={(event) => handleTyping(event.target.value)}
                    onKeyDown={handleComposerKeyDown}
                    onPaste={handlePaste}
                  />
                  <button
                    className="send-button"
                    type="submit"
                    aria-label="Send"
                    disabled={sending || (!messageText.trim() && !pendingImage)}
                  >
                    <SendIcon />
                  </button>
                </div>
              </form>
              <p className="composer-hint">
                <kbd>Enter</kbd> to send · <kbd>Shift</kbd> + <kbd>Enter</kbd> for a new line
              </p>
            </div>
          </>
        )}
      </main>

      {dialog === "direct" && (
        <NewChatDialog onClose={() => setDialog(null)} onCreate={handleCreateDirect} />
      )}
      {dialog === "group" && (
        <CreateGroupDialog
          currentUser={currentUser}
          onClose={() => setDialog(null)}
          onCreated={handleGroupCreated}
        />
      )}
      {dialog === "settings" && selectedConversation?.type === "group" && (
        <GroupSettingsDialog
          key={selectedConversation.id}
          group={selectedConversation}
          currentUser={currentUser}
          onClose={() => setDialog(null)}
          onUpdated={replaceConversation}
          onRemoved={handleGroupRemoved}
        />
      )}
      {dialog === "profile" && <ProfileDialog onClose={() => setDialog(null)} />}
      {dialog === "news" && <WhatsNewDialog onClose={() => setDialog(null)} />}
    </div>
  );
}

function ChatGlyph({ chat, large = false }) {
  if (!chat) return null;
  if (chat.type === "direct") {
    return (
      <Avatar
        name={chat.name}
        userId={chat.partner?.id}
        size={large ? "xl" : "md"}
        online={large ? null : chat.online}
      />
    );
  }
  return (
    <span className={`glyph ${large ? "glyph-xl" : ""}`} aria-hidden="true">
      {chat.type === "general" ? <HashIcon /> : <UsersIcon />}
    </span>
  );
}

function ChatSection({ title, chats, activeId, onSelect, action = null }) {
  return (
    <section className="nav-section">
      <div className="nav-section-title">
        <span>{title}</span>
        {action}
      </div>
      {chats.map((chat) => (
        <button
          key={chat.id}
          type="button"
          className={`nav-item ${chat.id === activeId ? "is-active" : ""} ${
            chat.unread ? "is-unread" : ""
          }`}
          aria-current={chat.id === activeId ? "page" : undefined}
          onClick={() => onSelect(chat.id)}
        >
          {chat.type === "direct" ? (
            <Avatar name={chat.name} userId={chat.partner?.id} size="sm" online={chat.online} />
          ) : (
            <span className="nav-glyph" aria-hidden="true">
              {chat.type === "general" ? <HashIcon /> : <UsersIcon />}
            </span>
          )}
          <span className="nav-label">{chat.name}</span>
          {chat.unread && <span className="unread-badge" aria-label="Unread messages" />}
        </button>
      ))}
    </section>
  );
}

function NewChatDialog({ onClose, onCreate }) {
  const [username, setUsername] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function handleSubmit() {
    if (!username.trim() || busy) return;
    setBusy(true);
    setError("");
    try {
      await onCreate(username.trim());
    } catch (createError) {
      setError(describeError(createError));
      setBusy(false);
    }
  }

  return (
    <Dialog
      title="New direct message"
      onClose={onClose}
      onSubmit={handleSubmit}
      footer={
        <>
          <button className="button button-ghost" type="button" onClick={onClose}>
            Cancel
          </button>
          <button className="button button-primary" type="submit" disabled={busy || !username.trim()}>
            {busy ? "Opening…" : "Start conversation"}
          </button>
        </>
      }
    >
      <label className="field">
        <span>Username</span>
        <input
          type="text"
          placeholder="e.g. xavier"
          autoCapitalize="none"
          spellCheck="false"
          value={username}
          onChange={(event) => setUsername(event.target.value)}
          autoFocus
        />
      </label>
      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}
    </Dialog>
  );
}

function WhatsNewDialog({ onClose }) {
  return (
    <Dialog
      title="What's new in AirMes"
      onClose={onClose}
      wide
      footer={
        <button className="button button-primary" type="button" onClick={onClose}>
          Got it
        </button>
      }
    >
      <ul className="feature-list">
        {FEATURES.map((feature) => (
          <li key={feature.title}>
            <span className="feature-check" aria-hidden="true" />
            <div>
              <strong>{feature.title}</strong>
              <p>{feature.text}</p>
            </div>
          </li>
        ))}
      </ul>
    </Dialog>
  );
}

export default Workspace;
