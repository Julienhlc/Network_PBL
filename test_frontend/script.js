"use strict";

const HTTP_BASE_URL = "http://127.0.0.1:8000";
const WEBSOCKET_URL = "ws://127.0.0.1:8001";
const MAX_IMAGE_SIZE = 5 * 1024 * 1024;
const ALLOWED_IMAGE_TYPES = ["image/jpeg", "image/png", "image/webp"];
const REACTIONS = ["👍", "❤️", "😂", "😮", "😢"];

let sessionToken = null;
let currentUser = null;
let users = [];
let conversations = [];
let activeConversationId = null;
let messages = [];
let websocket = null;
let websocketAuthenticated = false;
let intentionallyClosingWebSocket = false;
let onlineUserIds = new Set();
let typingUsersByConversation = new Map();
let unreadConversationIds = new Set();
let replyToMessage = null;
let typingStopTimer = null;
let sentTypingStart = false;
let imageObjectUrls = new Map();

const loginView = document.querySelector("#login-view");
const appView = document.querySelector("#app-view");
const loginForm = document.querySelector("#login-form");
const loginError = document.querySelector("#login-error");
const currentUserLabel = document.querySelector("#current-user");
const connectionStatus = document.querySelector("#connection-status");
const reconnectButton = document.querySelector("#reconnect-button");
const logoutButton = document.querySelector("#logout-button");
const appNotice = document.querySelector("#app-notice");
const conversationList = document.querySelector("#conversation-list");
const directForm = document.querySelector("#direct-form");
const directUserSelect = document.querySelector("#direct-user");
const groupForm = document.querySelector("#group-form");
const groupNameInput = document.querySelector("#group-name");
const conversationTitle = document.querySelector("#conversation-title");
const conversationDetails = document.querySelector("#conversation-details");
const groupControls = document.querySelector("#group-controls");
const messageList = document.querySelector("#message-list");
const typingIndicator = document.querySelector("#typing-indicator");
const composerForm = document.querySelector("#composer-form");
const messageInput = document.querySelector("#message-input");
const sendMessageButton = document.querySelector("#send-message");
const imageInput = document.querySelector("#image-input");
const sendImageButton = document.querySelector("#send-image");
const selectedFile = document.querySelector("#selected-file");
const replyPreview = document.querySelector("#reply-preview");
const replyText = document.querySelector("#reply-text");
const cancelReplyButton = document.querySelector("#cancel-reply");

function showNotice(message, isError = false) {
  appNotice.textContent = message;
  appNotice.classList.toggle("error", isError);
}

function errorMessage(error) {
  return error instanceof Error ? error.message : "An unexpected error occurred.";
}

async function apiRequest(path, method = "GET", body = null) {
  const headers = new Headers({Accept: "application/json"});
  if (sessionToken) {
    headers.set("Authorization", `Bearer ${sessionToken}`);
  }

  const options = {method, headers};
  if (body !== null) {
    headers.set("Content-Type", "application/json");
    options.body = JSON.stringify(body);
  }

  const response = await fetch(`${HTTP_BASE_URL}${path}`, options);
  const responseData = await response.json().catch(() => null);
  if (!response.ok) {
    throw new Error(responseData?.error || `Request failed with status ${response.status}.`);
  }
  return responseData;
}

function activeConversation() {
  return conversations.find((conversation) => conversation.id === activeConversationId) || null;
}

function displayName(user) {
  if (!user) {
    return "Deleted user";
  }
  return user.display_name || user.username;
}

function conversationName(conversation) {
  if (conversation.type !== "direct") {
    return conversation.name;
  }
  const otherUser = conversation.participants.find((participant) => participant.id !== currentUser.id);
  return otherUser ? displayName(otherUser) : "Direct conversation";
}

function directConversationIsOnline(conversation) {
  if (conversation.type !== "direct") {
    return false;
  }
  return conversation.participants.some(
    (participant) => participant.id !== currentUser.id && onlineUserIds.has(participant.id),
  );
}

function renderUserChoices() {
  directUserSelect.replaceChildren();
  const availableUsers = users.filter((user) => user.id !== currentUser.id);
  if (availableUsers.length === 0) {
    const option = new Option("No other users", "");
    option.disabled = true;
    directUserSelect.add(option);
    directUserSelect.disabled = true;
    return;
  }

  directUserSelect.disabled = false;
  for (const user of availableUsers) {
    directUserSelect.add(new Option(`${displayName(user)} (@${user.username})`, user.username));
  }
}

function renderConversations() {
  conversationList.replaceChildren();
  if (conversations.length === 0) {
    conversationList.textContent = "No conversations available.";
    return;
  }

  for (const conversation of conversations) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "conversation-button";
    button.classList.toggle("active", conversation.id === activeConversationId);
    button.classList.toggle("unread", unreadConversationIds.has(conversation.id));

    const name = document.createElement("span");
    if (directConversationIsOnline(conversation)) {
      const dot = document.createElement("span");
      dot.className = "online-dot";
      dot.title = "Online";
      name.append(dot);
    }
    name.append(conversationName(conversation));
    button.append(name);
    button.addEventListener("click", () => selectConversation(conversation.id));
    conversationList.append(button);
  }
}

function renderConversationHeader() {
  const conversation = activeConversation();
  if (!conversation) {
    conversationTitle.textContent = "Choose a conversation";
    conversationDetails.textContent = "";
    groupControls.hidden = true;
    return;
  }

  conversationTitle.textContent = conversationName(conversation);
  if (conversation.type === "general") {
    conversationDetails.textContent = "Shared by every AirMes user";
  } else if (conversation.type === "direct") {
    const otherUser = conversation.participants.find((participant) => participant.id !== currentUser.id);
    conversationDetails.textContent = otherUser && onlineUserIds.has(otherUser.id) ? "Online" : "Offline";
  } else {
    const memberNames = conversation.participants.map(displayName).join(", ");
    conversationDetails.textContent = `Owner: ${displayName(conversation.owner)} · Members: ${memberNames}`;
  }

  groupControls.hidden = conversation.type !== "group";
  if (conversation.type === "group") {
    const isOwner = conversation.owner.id === currentUser.id;
    document.querySelectorAll(".owner-control").forEach((button) => {
      button.hidden = !isOwner;
    });
    document.querySelectorAll(".member-control").forEach((button) => {
      button.hidden = isOwner;
    });
  }
}

function formatDate(timestamp) {
  return new Date(timestamp).toLocaleString();
}

function reactionBelongsToCurrentUser(reactionGroup) {
  return reactionGroup.users.some((user) => user.id === currentUser.id);
}

function summarizeReply(reply) {
  const author = displayName(reply.sender);
  if (reply.message_type === "image") {
    return `${author}: image ${reply.image?.filename || "attachment"}`;
  }
  return `${author}: ${reply.content}`;
}

function revokeImageObjectUrls() {
  for (const objectUrl of imageObjectUrls.values()) {
    URL.revokeObjectURL(objectUrl);
  }
  imageObjectUrls.clear();
}

async function loadProtectedImage(message, imageElement) {
  try {
    const response = await fetch(`${HTTP_BASE_URL}${message.image.url}`, {
      headers: {Authorization: `Bearer ${sessionToken}`},
    });
    if (!response.ok) {
      throw new Error(`Image request failed with status ${response.status}.`);
    }
    const imageBlob = await response.blob();
    if (!imageElement.isConnected || !messages.some((item) => item.id === message.id)) {
      return;
    }
    const objectUrl = URL.createObjectURL(imageBlob);
    imageObjectUrls.set(message.id, objectUrl);
    imageElement.src = objectUrl;
    imageElement.alt = message.image.filename || "Authenticated image message";
  } catch (error) {
    if (imageElement.isConnected) {
      imageElement.alt = `Image unavailable: ${errorMessage(error)}`;
    }
  }
}

function renderMessages() {
  revokeImageObjectUrls();
  messageList.replaceChildren();
  if (!activeConversationId) {
    const empty = document.createElement("p");
    empty.className = "empty-state";
    empty.textContent = "Select a conversation to load its messages.";
    messageList.append(empty);
    return;
  }
  if (messages.length === 0) {
    const empty = document.createElement("p");
    empty.className = "empty-state";
    empty.textContent = "No messages yet.";
    messageList.append(empty);
    return;
  }

  for (const message of messages) {
    const article = document.createElement("article");
    article.className = "message";
    const isOwnMessage = message.sender?.id === currentUser.id;
    article.classList.toggle("own", isOwnMessage);

    const meta = document.createElement("div");
    meta.className = "message-meta";
    const author = document.createElement("strong");
    author.textContent = displayName(message.sender);
    const date = document.createElement("time");
    date.dateTime = message.created_at;
    date.textContent = formatDate(message.created_at);
    meta.append(author, date);
    if (message.edited_at) {
      const edited = document.createElement("span");
      edited.textContent = "edited";
      meta.append(edited);
    }
    article.append(meta);

    if (message.reply_to) {
      const reply = document.createElement("p");
      reply.className = "reply-summary";
      reply.textContent = `Replying to ${summarizeReply(message.reply_to)}`;
      article.append(reply);
    }

    if (message.message_type === "text") {
      const content = document.createElement("p");
      content.className = "message-content";
      content.textContent = message.content;
      article.append(content);
    } else if (message.image) {
      const image = document.createElement("img");
      image.className = "message-image";
      image.alt = "Loading authenticated image…";
      article.append(image);
      loadProtectedImage(message, image);
    }

    const reactions = document.createElement("div");
    reactions.className = "reactions";
    for (const reaction of REACTIONS) {
      const reactionGroup = message.reactions.find((group) => group.reaction === reaction);
      const reactionButton = document.createElement("button");
      reactionButton.type = "button";
      reactionButton.className = "reaction-button";
      reactionButton.classList.toggle(
        "selected",
        Boolean(reactionGroup && reactionBelongsToCurrentUser(reactionGroup)),
      );
      reactionButton.textContent = `${reaction} ${reactionGroup?.users.length || 0}`;
      reactionButton.title = reactionGroup
        ? reactionGroup.users.map(displayName).join(", ")
        : `React with ${reaction}`;
      reactionButton.addEventListener("click", () => toggleReaction(message, reaction));
      reactions.append(reactionButton);
    }
    article.append(reactions);

    const actions = document.createElement("div");
    actions.className = "message-actions";
    const replyButton = document.createElement("button");
    replyButton.type = "button";
    replyButton.textContent = "Reply";
    replyButton.addEventListener("click", () => chooseReply(message));
    actions.append(replyButton);

    if (isOwnMessage && message.message_type === "text") {
      const editButton = document.createElement("button");
      editButton.type = "button";
      editButton.textContent = "Edit";
      editButton.addEventListener("click", () => editMessage(message));
      actions.append(editButton);
    }
    if (isOwnMessage) {
      const deleteButton = document.createElement("button");
      deleteButton.type = "button";
      deleteButton.textContent = "Delete";
      deleteButton.addEventListener("click", () => deleteMessage(message));
      actions.append(deleteButton);
    }
    article.append(actions);
    messageList.append(article);
  }
  messageList.scrollTop = messageList.scrollHeight;
}

function renderTypingIndicator() {
  const typingUsers = typingUsersByConversation.get(activeConversationId);
  if (!typingUsers || typingUsers.size === 0) {
    typingIndicator.textContent = "";
    return;
  }
  const names = [...typingUsers.values()].map(displayName);
  typingIndicator.textContent = `${names.join(", ")} ${names.length === 1 ? "is" : "are"} typing…`;
}

function setComposerEnabled(enabled) {
  messageInput.disabled = !enabled;
  sendMessageButton.disabled = !enabled;
  imageInput.disabled = !enabled;
  sendImageButton.disabled = !enabled;
}

async function selectConversation(conversationId) {
  if (conversationId === activeConversationId) {
    return;
  }
  stopSendingTyping();
  activeConversationId = conversationId;
  unreadConversationIds.delete(conversationId);
  messages = [];
  clearReply();
  renderConversations();
  renderConversationHeader();
  renderMessages();
  renderTypingIndicator();
  setComposerEnabled(true);

  try {
    const requestedConversationId = conversationId;
    const data = await apiRequest(`/api/conversations/${conversationId}/messages`);
    if (activeConversationId !== requestedConversationId) {
      return;
    }
    messages = data.messages;
    renderMessages();
  } catch (error) {
    showNotice(errorMessage(error), true);
  }
}

function setConnectionState(state, label) {
  connectionStatus.className = `status ${state}`;
  connectionStatus.textContent = label;
  reconnectButton.hidden = state !== "offline" || !sessionToken;
}

function sendWebSocketEvent(event) {
  if (websocket?.readyState === WebSocket.OPEN && websocketAuthenticated) {
    websocket.send(JSON.stringify(event));
    return true;
  }
  return false;
}

function connectWebSocket() {
  if (!sessionToken) {
    return;
  }
  if (websocket && [WebSocket.CONNECTING, WebSocket.OPEN].includes(websocket.readyState)) {
    return;
  }

  intentionallyClosingWebSocket = false;
  websocketAuthenticated = false;
  setConnectionState("connecting", "WebSocket connecting");
  const newWebSocket = new WebSocket(WEBSOCKET_URL);
  websocket = newWebSocket;

  newWebSocket.addEventListener("open", () => {
    if (websocket === newWebSocket && sessionToken) {
      newWebSocket.send(JSON.stringify({type: "authenticate", token: sessionToken}));
    }
  });

  newWebSocket.addEventListener("message", (event) => {
    if (websocket !== newWebSocket) {
      return;
    }
    let message;
    try {
      message = JSON.parse(event.data);
    } catch {
      showNotice("The WebSocket server sent invalid JSON.", true);
      return;
    }
    handleWebSocketMessage(message);
  });

  newWebSocket.addEventListener("error", () => {
    if (websocket === newWebSocket) {
      showNotice("The WebSocket connection encountered an error.", true);
    }
  });

  newWebSocket.addEventListener("close", () => {
    if (websocket !== newWebSocket) {
      return;
    }
    websocket = null;
    websocketAuthenticated = false;
    onlineUserIds.clear();
    typingUsersByConversation.clear();
    renderConversations();
    renderConversationHeader();
    renderTypingIndicator();
    if (!intentionallyClosingWebSocket && sessionToken) {
      setConnectionState("offline", "WebSocket disconnected");
    }
  });
}

function handleWebSocketMessage(event) {
  switch (event.type) {
    case "authenticated":
      websocketAuthenticated = true;
      setConnectionState("online", "WebSocket connected");
      showNotice("");
      break;
    case "presence_snapshot":
      onlineUserIds = new Set(event.users.map((user) => user.id));
      renderConversations();
      renderConversationHeader();
      break;
    case "presence":
      if (event.online) {
        onlineUserIds.add(event.user.id);
      } else {
        onlineUserIds.delete(event.user.id);
      }
      renderConversations();
      renderConversationHeader();
      break;
    case "typing_start":
    case "typing_stop":
      updateRemoteTyping(event);
      break;
    case "message_created":
    case "message_updated":
      if (event.conversation_id === activeConversationId) {
        upsertMessage(event.message);
      } else if (event.type === "message_created") {
        unreadConversationIds.add(event.conversation_id);
        renderConversations();
      }
      break;
    case "message_deleted":
      if (event.conversation_id === activeConversationId) {
        messages = messages.filter((message) => message.id !== event.message_id);
        renderMessages();
      }
      break;
    case "reaction_updated": {
      if (event.conversation_id === activeConversationId) {
        const message = messages.find((item) => item.id === event.message_id);
        if (message) {
          message.reactions = event.reactions;
          renderMessages();
        }
      }
      break;
    }
    case "error":
      showNotice(`WebSocket: ${event.error}`, true);
      break;
    default:
      showNotice(`Unknown WebSocket event: ${event.type}`, true);
  }
}

function updateRemoteTyping(event) {
  let typingUsers = typingUsersByConversation.get(event.conversation_id);
  if (!typingUsers) {
    typingUsers = new Map();
    typingUsersByConversation.set(event.conversation_id, typingUsers);
  }
  if (event.type === "typing_start") {
    typingUsers.set(event.user.id, event.user);
  } else {
    typingUsers.delete(event.user.id);
  }
  renderTypingIndicator();
}

function upsertMessage(message) {
  const existingIndex = messages.findIndex((item) => item.id === message.id);
  if (existingIndex === -1) {
    messages.push(message);
  } else {
    messages[existingIndex] = message;
  }
  messages.sort((left, right) => left.id - right.id);
  renderMessages();
}

function stopSendingTyping() {
  if (typingStopTimer) {
    clearTimeout(typingStopTimer);
    typingStopTimer = null;
  }
  if (sentTypingStart && activeConversationId) {
    sendWebSocketEvent({type: "typing_stop", conversation_id: activeConversationId});
  }
  sentTypingStart = false;
}

function handleTypingInput() {
  if (!activeConversationId || !messageInput.value.trim()) {
    stopSendingTyping();
    return;
  }
  if (!sentTypingStart) {
    sentTypingStart = sendWebSocketEvent({
      type: "typing_start",
      conversation_id: activeConversationId,
    });
  }
  if (typingStopTimer) {
    clearTimeout(typingStopTimer);
  }
  typingStopTimer = setTimeout(stopSendingTyping, 1500);
}

function chooseReply(message) {
  replyToMessage = message;
  replyText.textContent = `Replying to ${displayName(message.sender)}: ${
    message.message_type === "image" ? "image" : message.content
  }`;
  replyPreview.hidden = false;
  messageInput.focus();
}

function clearReply() {
  replyToMessage = null;
  replyText.textContent = "";
  replyPreview.hidden = true;
}

async function sendTextMessage(event) {
  event.preventDefault();
  const content = messageInput.value.trim();
  if (!activeConversationId || !content) {
    return;
  }
  stopSendingTyping();
  try {
    const body = {content};
    if (replyToMessage) {
      body.reply_to_id = replyToMessage.id;
    }
    const data = await apiRequest(
      `/api/conversations/${activeConversationId}/messages`,
      "POST",
      body,
    );
    messageInput.value = "";
    clearReply();
    upsertMessage(data.message);
  } catch (error) {
    showNotice(errorMessage(error), true);
  }
}

async function uploadImage() {
  const file = imageInput.files[0];
  if (!activeConversationId || !file) {
    showNotice("Choose an image before uploading.", true);
    return;
  }
  if (!ALLOWED_IMAGE_TYPES.includes(file.type)) {
    showNotice("Images must be JPEG, PNG, or WebP.", true);
    return;
  }
  if (file.size > MAX_IMAGE_SIZE) {
    showNotice("Images must be no larger than 5 MiB.", true);
    return;
  }

  try {
    const response = await fetch(`${HTTP_BASE_URL}/api/conversations/${activeConversationId}/images`, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${sessionToken}`,
        "Content-Type": file.type,
        "X-Filename": file.name,
      },
      body: file,
    });
    const responseData = await response.json().catch(() => null);
    if (!response.ok) {
      throw new Error(responseData?.error || `Upload failed with status ${response.status}.`);
    }
    imageInput.value = "";
    selectedFile.textContent = "No image selected";
    upsertMessage(responseData.message);
  } catch (error) {
    showNotice(errorMessage(error), true);
  }
}

async function editMessage(message) {
  const content = window.prompt("Edit message:", message.content);
  if (content === null || !content.trim() || content === message.content) {
    return;
  }
  try {
    const data = await apiRequest(`/api/messages/${message.id}`, "PATCH", {content: content.trim()});
    upsertMessage(data.message);
  } catch (error) {
    showNotice(errorMessage(error), true);
  }
}

async function deleteMessage(message) {
  if (!window.confirm("Permanently delete this message?")) {
    return;
  }
  try {
    await apiRequest(`/api/messages/${message.id}`, "DELETE");
    messages = messages.filter((item) => item.id !== message.id);
    renderMessages();
  } catch (error) {
    showNotice(errorMessage(error), true);
  }
}

async function setReaction(messageId, reaction) {
  try {
    const data = await apiRequest(`/api/messages/${messageId}/reaction`, "PUT", {reaction});
    upsertMessage(data.message);
  } catch (error) {
    showNotice(errorMessage(error), true);
  }
}

async function toggleReaction(message, reaction) {
  const reactionGroup = message.reactions.find((group) => group.reaction === reaction);
  if (!reactionGroup || !reactionBelongsToCurrentUser(reactionGroup)) {
    await setReaction(message.id, reaction);
    return;
  }
  try {
    const data = await apiRequest(`/api/messages/${message.id}/reaction`, "DELETE");
    upsertMessage(data.message);
  } catch (error) {
    showNotice(errorMessage(error), true);
  }
}

async function refreshConversations(preferredConversationId = activeConversationId) {
  const data = await apiRequest("/api/conversations");
  conversations = data.conversations;
  renderConversations();
  const preferredExists = conversations.some((conversation) => conversation.id === preferredConversationId);
  const nextConversation = preferredExists
    ? preferredConversationId
    : conversations.find((conversation) => conversation.type === "general")?.id;
  if (nextConversation !== activeConversationId) {
    activeConversationId = null;
    messages = [];
    if (nextConversation) {
      await selectConversation(nextConversation);
    }
  } else {
    renderConversationHeader();
  }
}

async function createDirectConversation(event) {
  event.preventDefault();
  try {
    const data = await apiRequest("/api/conversations/direct", "POST", {
      username: directUserSelect.value,
    });
    await refreshConversations(data.conversation.id);
    if (activeConversationId !== data.conversation.id) {
      await selectConversation(data.conversation.id);
    }
  } catch (error) {
    showNotice(errorMessage(error), true);
  }
}

async function createGroup(event) {
  event.preventDefault();
  const name = groupNameInput.value.trim();
  if (!name) {
    return;
  }
  try {
    const data = await apiRequest("/api/groups", "POST", {name});
    groupNameInput.value = "";
    await refreshConversations(data.group.id);
    if (activeConversationId !== data.group.id) {
      await selectConversation(data.group.id);
    }
  } catch (error) {
    showNotice(errorMessage(error), true);
  }
}

async function runGroupRequest(path, method, body = null, preferredConversationId = activeConversationId) {
  try {
    await apiRequest(path, method, body);
    await refreshConversations(preferredConversationId);
    showNotice("Group updated.");
  } catch (error) {
    showNotice(errorMessage(error), true);
  }
}

function askForUsername(action) {
  const username = window.prompt(`Username to ${action}:`);
  return username?.trim() || null;
}

async function login(event) {
  event.preventDefault();
  loginError.textContent = "";
  const formData = new FormData(loginForm);
  try {
    const data = await apiRequest("/api/login", "POST", {
      username: formData.get("username"),
      password: formData.get("password"),
    });
    sessionToken = data.token;
    const [meData, usersData, conversationsData] = await Promise.all([
      apiRequest("/api/me"),
      apiRequest("/api/users"),
      apiRequest("/api/conversations"),
    ]);
    currentUser = meData.user;
    users = usersData.users;
    conversations = conversationsData.conversations;
    currentUserLabel.textContent = `${displayName(currentUser)} (@${currentUser.username})`;
    renderUserChoices();
    renderConversations();
    loginView.hidden = true;
    appView.hidden = false;
    loginForm.reset();
    connectWebSocket();

    const generalConversation = conversations.find((conversation) => conversation.type === "general");
    if (generalConversation) {
      await selectConversation(generalConversation.id);
    }
  } catch (error) {
    resetApplication();
    loginError.textContent = errorMessage(error);
  }
}

function resetApplication() {
  stopSendingTyping();
  intentionallyClosingWebSocket = true;
  if (websocket) {
    websocket.close();
  }
  websocket = null;
  websocketAuthenticated = false;
  sessionToken = null;
  currentUser = null;
  users = [];
  conversations = [];
  activeConversationId = null;
  messages = [];
  onlineUserIds.clear();
  typingUsersByConversation.clear();
  unreadConversationIds.clear();
  clearReply();
  revokeImageObjectUrls();
  setComposerEnabled(false);
  loginView.hidden = false;
  appView.hidden = true;
  setConnectionState("offline", "WebSocket offline");
}

async function logout() {
  const tokenWasPresent = Boolean(sessionToken);
  try {
    if (tokenWasPresent) {
      await apiRequest("/api/logout", "POST");
    }
  } catch (error) {
    loginError.textContent = `Logged out locally. Server response: ${errorMessage(error)}`;
  } finally {
    resetApplication();
  }
}

loginForm.addEventListener("submit", login);
logoutButton.addEventListener("click", logout);
reconnectButton.addEventListener("click", connectWebSocket);
directForm.addEventListener("submit", createDirectConversation);
groupForm.addEventListener("submit", createGroup);
composerForm.addEventListener("submit", sendTextMessage);
messageInput.addEventListener("input", handleTypingInput);
messageInput.addEventListener("blur", stopSendingTyping);
cancelReplyButton.addEventListener("click", clearReply);
sendImageButton.addEventListener("click", uploadImage);
imageInput.addEventListener("change", () => {
  selectedFile.textContent = imageInput.files[0]?.name || "No image selected";
});

document.querySelector("#rename-group").addEventListener("click", () => {
  const conversation = activeConversation();
  const name = window.prompt("New group name:", conversation?.name || "");
  if (conversation && name?.trim()) {
    runGroupRequest(`/api/groups/${conversation.id}/name`, "POST", {name: name.trim()});
  }
});

document.querySelector("#add-member").addEventListener("click", () => {
  const conversation = activeConversation();
  const username = askForUsername("add");
  if (conversation && username) {
    runGroupRequest(`/api/groups/${conversation.id}/members`, "POST", {username});
  }
});

document.querySelector("#remove-member").addEventListener("click", () => {
  const conversation = activeConversation();
  const username = askForUsername("remove");
  if (conversation && username) {
    runGroupRequest(`/api/groups/${conversation.id}/members`, "DELETE", {username});
  }
});

document.querySelector("#transfer-owner").addEventListener("click", () => {
  const conversation = activeConversation();
  const username = askForUsername("make owner");
  if (conversation && username) {
    runGroupRequest(`/api/groups/${conversation.id}/owner`, "POST", {username});
  }
});

document.querySelector("#leave-group").addEventListener("click", () => {
  const conversation = activeConversation();
  if (conversation && window.confirm(`Leave ${conversation.name}?`)) {
    runGroupRequest(`/api/groups/${conversation.id}/leave`, "POST", null, null);
  }
});

document.querySelector("#delete-group").addEventListener("click", () => {
  const conversation = activeConversation();
  if (conversation && window.confirm(`Permanently delete ${conversation.name}?`)) {
    runGroupRequest(`/api/groups/${conversation.id}`, "DELETE", null, null);
  }
});

window.addEventListener("beforeunload", () => {
  stopSendingTyping();
  intentionallyClosingWebSocket = true;
  websocket?.close();
  revokeImageObjectUrls();
});
