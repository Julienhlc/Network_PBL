
import { useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import Sidebar from "../components/Sidebar";
import "./MessengerPage.css";

const initialChats = [
  {
    id: 1,
    name: "USER1",
    messages: [
      { id: 1, text: "HELLO, HOW ARE YOU?", mine: false },
      { id: 2, text: "I AM FINE, THANK YOU!", mine: true },
    ],
  },
  {
    id: 2,
    name: "USER2",
    messages: [
      { id: 3, text: "HI! ♡", mine: false },
    ],
  },
];

function MessengerPage() {
  const navigate = useNavigate();
  const fileInputRef = useRef(null);

  const [chats, setChats] = useState(initialChats);
  const [selectedChatId, setSelectedChatId] = useState(null);
  const [chatMenuOpen, setChatMenuOpen] = useState(false);
  const [attachmentMenuOpen, setAttachmentMenuOpen] = useState(false);
  const [messageText, setMessageText] = useState("");
  const [pendingImage, setPendingImage] = useState(null);

  const selectedChat = chats.find(
    (chat) => chat.id === selectedChatId
  );

  function handleAddChat() {
    const name = window.prompt("Enter your friend's username ♡");

    if (!name?.trim()) return;

    const cleanName = name.trim();
    const existingChat = chats.find(
      (chat) => chat.name.toLowerCase() === cleanName.toLowerCase()
    );

    if (existingChat) {
      setSelectedChatId(existingChat.id);
      return;
    }

    const newChat = {
      id: Date.now(),
      name: cleanName,
      messages: [],
    };

    setChats((previous) => [...previous, newChat]);
    setSelectedChatId(newChat.id);
    setChatMenuOpen(false);
  }

  function handleDeleteChat() {
    if (!selectedChat) return;

    const confirmed = window.confirm(
      `Delete chat with ${selectedChat.name}?`
    );

    if (!confirmed) return;

    setChats((previous) =>
      previous.filter((chat) => chat.id !== selectedChatId)
    );

    setSelectedChatId(null);
    setChatMenuOpen(false);
  }

  function handleBlockChat() {
    if (!selectedChat) return;

    const confirmed = window.confirm(
      `Block ${selectedChat.name}?`
    );

    if (!confirmed) return;

    setChats((previous) =>
      previous.map((chat) =>
        chat.id === selectedChatId
          ? { ...chat, blocked: true }
          : chat
      )
    );

    setChatMenuOpen(false);
    window.alert(`${selectedChat.name} is blocked in this demo.`);
  }

  function handleLogout() {
    
    setSelectedChatId(null);
    navigate("/");
  }

  function handleImageSelection(event) {
    const file = event.target.files?.[0];

    if (!file) return;

    if (!file.type.startsWith("image/")) {
      window.alert("Please select an image file.");
      event.target.value = "";
      return;
    }

    if (pendingImage?.url) {
      URL.revokeObjectURL(pendingImage.url);
    }

    setPendingImage({
      file,
      url: URL.createObjectURL(file),
    });

    setAttachmentMenuOpen(false);
    event.target.value = "";
  }

  function handleSendMessage(event) {
    event.preventDefault();

    if (!selectedChat || selectedChat.blocked) return;

    const text = messageText.trim();

    if (!text && !pendingImage) return;

    const newMessage = {
      id: Date.now(),
      text,
      mine: true,
      image: pendingImage
        ? {
            name: pendingImage.file.name,
            url: pendingImage.url,
          }
        : null,
    };

    setChats((previous) =>
      previous.map((chat) =>
        chat.id === selectedChatId
          ? { ...chat, messages: [...chat.messages, newMessage] }
          : chat
      )
    );

    setMessageText("");
    setPendingImage(null);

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
        selectedChatId={selectedChatId}
        onSelectChat={(id) => {
          setSelectedChatId(id);
          setChatMenuOpen(false);
          setAttachmentMenuOpen(false);
        }}
        onAddChat={handleAddChat}
        onLogout={handleLogout}
      />

      <section className="chat-area">
        {!selectedChat ? (
          <div className="empty-chat">
            <h1>CHOOSE CHAT</h1>
          </div>
        ) : (
          <>
            <header className="conversation-header">
              <h1>{selectedChat.name}</h1>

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
                    <button
                      type="button"
                      onClick={handleDeleteChat}
                    >
                      DELETE CHAT
                    </button>

                    <button
                      type="button"
                      onClick={handleBlockChat}
                    >
                      {selectedChat.blocked ? "BLOCKED" : "BLOCK CHAT"}
                    </button>
                  </div>
                )}
              </div>
            </header>

            <div className="messages-area">
              {selectedChat.messages.map((message) => (
                <div
                  className={`message-row ${
                    message.mine ? "mine" : "theirs"
                  }`}
                  key={message.id}
                >
                  {!message.mine && (
                    <div className="avatar message-avatar">
                      {selectedChat.name.charAt(0).toUpperCase()}
                    </div>
                  )}

                  <div className="message-bubble">
                    <span className="message-author">
                      {message.mine ? "MY NAME" : selectedChat.name}
                    </span>

                    {message.text && (
                      <span className="message-text">
                        {message.text}
                      </span>
                    )}

                    {message.image && (
                      <img
                        className="message-image"
                        src={message.image.url}
                        alt={message.image.name}
                      />
                    )}
                  </div>

                  {message.mine && (
                    <div className="avatar message-avatar">
                      M
                    </div>
                  )}
                </div>
              ))}
            </div>

            {pendingImage && (
              <div className="image-preview">
                <img src={pendingImage.url} alt="Selected preview" />
                <span>{pendingImage.file.name}</span>

                <button
                  type="button"
                  aria-label="Remove selected image"
                  onClick={() => {
                    URL.revokeObjectURL(pendingImage.url);
                    setPendingImage(null);
                  }}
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
                  onClick={() =>
                    setAttachmentMenuOpen((prev) => !prev)
                  }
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
                  accept="image/*"
                  onChange={handleImageSelection}
                />
              </div>

              <input
                className="message-input"
                type="text"
                placeholder={
                  selectedChat.blocked ? "CHAT BLOCKED" : "TYPING..."
                }
                aria-label="Type a message"
                value={messageText}
                onChange={(event) => setMessageText(event.target.value)}
                disabled={selectedChat.blocked}
              />

              <button
                className="send-button"
                type="submit"
                aria-label="Send message"
                disabled={selectedChat.blocked}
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
