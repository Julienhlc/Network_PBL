import { useState } from "react";
import {
  addGroupMember,
  createGroup,
  deleteGroup,
  leaveGroup,
  removeGroupMember,
  renameGroup,
  transferGroupOwnership,
} from "./api";
import Avatar from "./Avatar";
import Dialog from "./Dialog";
import { useDirectory } from "./directory";
import { describeError } from "./errors";

function displayName(user) {
  return user.display_name || user.username;
}

function sortByName(users) {
  return [...users].sort((left, right) => displayName(left).localeCompare(displayName(right)));
}

export function CreateGroupDialog({ currentUser, onClose, onCreated }) {
  const usersById = useDirectory((state) => state.usersById);
  const candidates = sortByName(Object.values(usersById).filter((user) => user.id !== currentUser.id));
  const [name, setName] = useState("");
  const [selected, setSelected] = useState({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  function toggle(username) {
    setSelected((current) => ({ ...current, [username]: !current[username] }));
  }

  async function handleSubmit() {
    if (!name.trim() || busy) return;
    setBusy(true);
    setError("");
    try {
      let group = await createGroup(name.trim());
      const failures = [];
      for (const username of Object.keys(selected).filter((key) => selected[key])) {
        try {
          group = await addGroupMember(group.id, username);
        } catch {
          failures.push(username);
        }
      }
      onCreated(group, failures);
    } catch (createError) {
      setError(describeError(createError));
      setBusy(false);
    }
  }

  return (
    <Dialog
      title="Create a group"
      onClose={onClose}
      onSubmit={handleSubmit}
      footer={
        <>
          <button className="button button-ghost" type="button" onClick={onClose}>
            Cancel
          </button>
          <button className="button button-primary" type="submit" disabled={busy || !name.trim()}>
            {busy ? "Creating…" : "Create group"}
          </button>
        </>
      }
    >
      <label className="field">
        <span>Group name</span>
        <input
          type="text"
          placeholder="e.g. Network Project"
          value={name}
          maxLength={80}
          onChange={(event) => setName(event.target.value)}
          autoFocus
        />
      </label>
      <div className="field">
        <span>Members {candidates.length > 0 && <em>({Object.values(selected).filter(Boolean).length} selected)</em>}</span>
        <div className="pick-list">
          {candidates.length === 0 && <p className="pick-empty">No other users yet.</p>}
          {candidates.map((user) => (
            <label className="pick-item" key={user.id}>
              <input
                type="checkbox"
                checked={Boolean(selected[user.username])}
                onChange={() => toggle(user.username)}
              />
              <Avatar name={displayName(user)} userId={user.id} size="sm" />
              <span className="pick-name">{displayName(user)}</span>
              <span className="pick-username">@{user.username}</span>
            </label>
          ))}
        </div>
      </div>
      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}
    </Dialog>
  );
}

export function GroupSettingsDialog({ group, currentUser, onClose, onUpdated, onRemoved }) {
  const usersById = useDirectory((state) => state.usersById);
  const isOwner = group.owner?.id === currentUser.id;
  const members = sortByName(group.participants || []);
  const memberIds = new Set(members.map((member) => member.id));
  const addable = sortByName(Object.values(usersById).filter((user) => !memberIds.has(user.id)));

  const [name, setName] = useState(group.name || "");
  const [newMember, setNewMember] = useState("");
  const [confirming, setConfirming] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function run(action, after = onUpdated) {
    setBusy(true);
    setError("");
    try {
      const result = await action();
      setConfirming(null);
      after(result);
    } catch (actionError) {
      setError(describeError(actionError));
    } finally {
      setBusy(false);
    }
  }

  // Destructive actions need a second click on the same button.
  function confirmThen(key, action, after) {
    if (confirming !== key) {
      setConfirming(key);
      return;
    }
    run(action, after);
  }

  return (
    <Dialog title="Group settings" onClose={onClose} wide>
      <section className="settings-section">
        <h3>Name</h3>
        {isOwner ? (
          <form
            className="inline-form"
            onSubmit={(event) => {
              event.preventDefault();
              if (name.trim() && name.trim() !== group.name) {
                run(() => renameGroup(group.id, name.trim()));
              }
            }}
          >
            <input
              type="text"
              value={name}
              maxLength={80}
              onChange={(event) => setName(event.target.value)}
              aria-label="Group name"
            />
            <button
              className="button button-secondary"
              type="submit"
              disabled={busy || !name.trim() || name.trim() === group.name}
            >
              Rename
            </button>
          </form>
        ) : (
          <p className="settings-value">{group.name}</p>
        )}
      </section>

      <section className="settings-section">
        <h3>
          Members <span className="count">{members.length}</span>
        </h3>
        <ul className="member-list">
          {members.map((member) => {
            const memberIsOwner = member.id === group.owner?.id;
            const isMe = member.id === currentUser.id;
            return (
              <li className="member" key={member.id}>
                <Avatar name={displayName(member)} userId={member.id} size="sm" />
                <span className="member-name">
                  {displayName(member)}
                  <span className="member-username">@{member.username}</span>
                </span>
                {memberIsOwner && <span className="badge badge-accent">Owner</span>}
                {isMe && !memberIsOwner && <span className="badge">You</span>}
                {isOwner && !memberIsOwner && (
                  <span className="member-actions">
                    <button
                      className={`chip-button ${confirming === `owner-${member.id}` ? "is-confirm" : ""}`}
                      type="button"
                      disabled={busy}
                      onClick={() =>
                        confirmThen(`owner-${member.id}`, () =>
                          transferGroupOwnership(group.id, member.username),
                        )
                      }
                    >
                      {confirming === `owner-${member.id}` ? "Confirm transfer" : "Make owner"}
                    </button>
                    <button
                      className={`chip-button chip-danger ${confirming === `remove-${member.id}` ? "is-confirm" : ""}`}
                      type="button"
                      disabled={busy}
                      onClick={() =>
                        confirmThen(`remove-${member.id}`, () =>
                          removeGroupMember(group.id, member.username),
                        )
                      }
                    >
                      {confirming === `remove-${member.id}` ? "Confirm" : "Remove"}
                    </button>
                  </span>
                )}
              </li>
            );
          })}
        </ul>

        {isOwner && (
          <form
            className="inline-form"
            onSubmit={(event) => {
              event.preventDefault();
              if (newMember) {
                run(
                  () => addGroupMember(group.id, newMember),
                  (updated) => {
                    setNewMember("");
                    onUpdated(updated);
                  },
                );
              }
            }}
          >
            <select
              value={newMember}
              onChange={(event) => setNewMember(event.target.value)}
              aria-label="User to add"
              disabled={addable.length === 0}
            >
              <option value="">{addable.length ? "Add a member…" : "Everyone is already here"}</option>
              {addable.map((user) => (
                <option key={user.id} value={user.username}>
                  {displayName(user)} (@{user.username})
                </option>
              ))}
            </select>
            <button className="button button-secondary" type="submit" disabled={busy || !newMember}>
              Add
            </button>
          </form>
        )}
      </section>

      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}

      <section className="settings-section danger-zone">
        {isOwner ? (
          <>
            <div>
              <h3>Delete this group</h3>
              <p>Removes the group, its messages and images for every member. To leave instead, make someone else the owner first.</p>
            </div>
            <button
              className={`button button-danger ${confirming === "delete" ? "is-confirm" : ""}`}
              type="button"
              disabled={busy}
              onClick={() => confirmThen("delete", () => deleteGroup(group.id), onRemoved)}
            >
              {confirming === "delete" ? "Click again to delete" : "Delete group"}
            </button>
          </>
        ) : (
          <>
            <div>
              <h3>Leave this group</h3>
              <p>You will stop receiving its messages. The owner can add you back.</p>
            </div>
            <button
              className={`button button-danger ${confirming === "leave" ? "is-confirm" : ""}`}
              type="button"
              disabled={busy}
              onClick={() => confirmThen("leave", () => leaveGroup(group.id), onRemoved)}
            >
              {confirming === "leave" ? "Click again to leave" : "Leave group"}
            </button>
          </>
        )}
      </section>
    </Dialog>
  );
}
