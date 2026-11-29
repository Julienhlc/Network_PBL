import { useState } from "react";
import logoUrl from "../assets/logo.png";

function Sidebar({
  chats,
  currentUserName,
  selectedChatId,
  onSelectChat,
  onAddChat,
  onLogout,
}) {
  const [search, setSearch] = useState("");
  const [showProfileMenu, setShowProfileMenu] = useState(false);

  const filteredChats = chats.filter((chat) =>
    chat.name.toLowerCase().includes(search.toLowerCase())
  );

  return (
    <aside className="sidebar">
      <div className="sidebar-brand">
        <img src={logoUrl} alt="" aria-hidden="true" />
        <span>AirMes</span>
      </div>

      <div className="profile profile-menu-container">
        <button
          className="profile-button"
          type="button"
          onClick={() => setShowProfileMenu((prev) => !prev)}
          aria-expanded={showProfileMenu}
        >
          <div className="avatar profile-avatar" />
          <span className="profile-name">{currentUserName}</span>
        </button>

        {showProfileMenu && (
          <div className="profile-dropdown">
            <button
              type="button"
              onClick={() => {
                setShowProfileMenu(false);
                onLogout();
              }}
            >
              LOGOUT
            </button>
          </div>
        )}
      </div>

      <input
        className="search-input"
        type="search"
        placeholder="SEARCH"
        aria-label="Search chats"
        value={search}
        onChange={(event) => setSearch(event.target.value)}
      />

      <div className="chat-list">
        {filteredChats.map((chat) => (
          <button
            className={`chat-item ${
              selectedChatId === chat.id ? "active" : ""
            }`}
            key={chat.id}
            onClick={() => onSelectChat(chat.id)}
            type="button"
          >
            <div className="avatar chat-avatar">
              {chat.name.charAt(0).toUpperCase()}
              {chat.online !== null && (
                <span
                  className={`presence-dot ${chat.online ? "online" : ""}`}
                  aria-label={chat.online ? "online" : "offline"}
                />
              )}
            </div>
            <span className="chat-name">{chat.name}</span>
            {chat.unread && (
              <span className="unread-dot" aria-label="unread messages" />
            )}
          </button>
        ))}

        {filteredChats.length === 0 && search.trim() && (
          <p className="no-results">NO CHATS FOUND ♡</p>
        )}
      </div>

      <button
        className="add-chat-button"
        type="button"
        onClick={onAddChat}
      >
        ADD CHAT
      </button>
    </aside>
  );
}

export default Sidebar;
