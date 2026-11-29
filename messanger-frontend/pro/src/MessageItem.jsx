import { useEffect, useRef, useState } from "react";
import ProtectedImage from "../../src/components/ProtectedImage";
import { useChatStore } from "../../src/store/useChatStore";
import { deleteMessage, editMessage, REACTIONS, removeReaction, setReaction } from "./api";
import Avatar from "./Avatar";
import { EditIcon, SmileIcon, TrashIcon } from "./icons";

const timeFormat = new Intl.DateTimeFormat(undefined, { hour: "2-digit", minute: "2-digit" });

function displayName(user) {
  return user ? user.display_name || user.username : "Deleted user";
}

function MessageItem({ message, date, continues, currentUserId, onError }) {
  const mine = message.sender?.id === currentUserId;
  const author = displayName(message.sender);
  const time = Number.isNaN(date.getTime()) ? "" : timeFormat.format(date);
  const reactions = message.reactions || [];
  const myReaction = reactions.find((group) =>
    group.users.some((user) => user.id === currentUserId),
  )?.reaction;

  const [pickerOpen, setPickerOpen] = useState(false);
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState("");
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [busy, setBusy] = useState(false);
  const editorRef = useRef(null);

  useEffect(() => {
    if (editing) {
      const element = editorRef.current;
      element?.focus();
      element?.setSelectionRange(element.value.length, element.value.length);
    }
  }, [editing]);

  async function run(action) {
    setBusy(true);
    try {
      await action();
    } catch (error) {
      onError(error);
    } finally {
      setBusy(false);
    }
  }

  function toggleReaction(emoji) {
    setPickerOpen(false);
    run(async () => {
      const updated =
        myReaction === emoji
          ? await removeReaction(message.id)
          : await setReaction(message.id, emoji);
      useChatStore.getState().upsertMessage(updated);
    });
  }

  function startEditing() {
    setDraft(message.content || "");
    setEditing(true);
    setPickerOpen(false);
  }

  function saveEdit() {
    const content = draft.trim();
    if (!content || content === message.content) {
      setEditing(false);
      return;
    }
    run(async () => {
      useChatStore.getState().upsertMessage(await editMessage(message.id, content));
      setEditing(false);
    });
  }

  function handleDelete() {
    if (!confirmDelete) {
      setConfirmDelete(true);
      return;
    }
    run(async () => {
      await deleteMessage(message.id);
      useChatStore.getState().removeMessage(message.conversation_id, message.id);
    });
  }

  return (
    <article
      className={`message ${continues ? "is-continued" : ""} ${pickerOpen || confirmDelete ? "is-focused" : ""}`}
      onMouseLeave={() => {
        setPickerOpen(false);
        setConfirmDelete(false);
      }}
    >
      <div className="message-gutter">
        {continues ? (
          <time className="message-time-hover" dateTime={message.created_at}>
            {time}
          </time>
        ) : (
          <Avatar name={author} userId={message.sender?.id} />
        )}
      </div>

      <div className="message-body">
        {!continues && (
          <header className="message-meta">
            <span className="message-author">{author}</span>
            {mine && <span className="you-tag">you</span>}
            <time dateTime={message.created_at}>{time}</time>
          </header>
        )}

        {message.message_type === "text" &&
          (editing ? (
            <div className="message-editor">
              <textarea
                ref={editorRef}
                value={draft}
                rows={1}
                aria-label="Edit message"
                onChange={(event) => setDraft(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
                    event.preventDefault();
                    saveEdit();
                  }
                  if (event.key === "Escape") setEditing(false);
                }}
              />
              <div className="message-editor-actions">
                <span>
                  <kbd>Esc</kbd> to cancel · <kbd>Enter</kbd> to save
                </span>
                <button className="button button-ghost button-small" type="button" onClick={() => setEditing(false)}>
                  Cancel
                </button>
                <button
                  className="button button-primary button-small"
                  type="button"
                  disabled={busy || !draft.trim()}
                  onClick={saveEdit}
                >
                  Save
                </button>
              </div>
            </div>
          ) : (
            <p className="message-content">
              {message.content}
              {message.edited_at && (
                <span className="edited-tag" title={new Date(message.edited_at).toLocaleString()}>
                  (edited)
                </span>
              )}
            </p>
          ))}

        {message.message_type === "image" && message.image && (
          <div className="message-media">
            <ProtectedImage message={message} />
          </div>
        )}

        {reactions.length > 0 && (
          <div className="reactions">
            {reactions.map((group) => (
              <button
                key={group.reaction}
                type="button"
                className={`reaction ${group.reaction === myReaction ? "is-mine" : ""}`}
                title={group.users.map(displayName).join(", ")}
                disabled={busy}
                onClick={() => toggleReaction(group.reaction)}
              >
                <span className="reaction-emoji">{group.reaction}</span>
                <span className="reaction-count">{group.users.length}</span>
              </button>
            ))}
          </div>
        )}
      </div>

      {!editing && (
        <div className="message-toolbar" role="toolbar" aria-label="Message actions">
          {pickerOpen ? (
            <div className="reaction-picker">
              {REACTIONS.map((emoji) => (
                <button
                  key={emoji}
                  type="button"
                  className={emoji === myReaction ? "is-mine" : ""}
                  aria-label={`React with ${emoji}`}
                  onClick={() => toggleReaction(emoji)}
                >
                  {emoji}
                </button>
              ))}
            </div>
          ) : (
            <button
              type="button"
              title="Add reaction"
              aria-label="Add reaction"
              onClick={() => {
                setPickerOpen(true);
                setConfirmDelete(false);
              }}
            >
              <SmileIcon />
            </button>
          )}
          {mine && message.message_type === "text" && (
            <button type="button" title="Edit" aria-label="Edit message" onClick={startEditing}>
              <EditIcon />
            </button>
          )}
          {mine && (
            <button
              type="button"
              className={`toolbar-danger ${confirmDelete ? "is-confirm" : ""}`}
              title="Delete"
              aria-label={confirmDelete ? "Confirm delete" : "Delete message"}
              disabled={busy}
              onClick={handleDelete}
            >
              <TrashIcon />
              {confirmDelete && <span>Delete?</span>}
            </button>
          )}
        </div>
      )}
    </article>
  );
}

export default MessageItem;
