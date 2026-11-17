import { WS_URL } from "./config";

const MAX_RECONNECT_DELAY_MS = 30000;

/**
 * Open the AirMes realtime connection and keep it alive.
 *
 * The session token is sent as the first message, never in the URL. When
 * the connection drops, it reconnects after 1 s, 2 s, 4 s... up to 30 s.
 */
export function createRealtimeConnection({ getToken, onEvent, onStatus, onAuthenticated, onRejected }) {
  let socket = null;
  let reconnectDelay = 1000;
  let reconnectTimer = null;
  let closedOnPurpose = false;
  let authenticated = false;

  function scheduleReconnect() {
    if (closedOnPurpose || !getToken()) {
      return;
    }
    onStatus("offline");
    reconnectTimer = setTimeout(open, reconnectDelay);
    reconnectDelay = Math.min(reconnectDelay * 2, MAX_RECONNECT_DELAY_MS);
  }

  function open() {
    reconnectTimer = null;
    const token = getToken();
    if (!token || closedOnPurpose) {
      return;
    }
    onStatus("connecting");
    authenticated = false;
    const currentSocket = new WebSocket(WS_URL);
    socket = currentSocket;

    currentSocket.addEventListener("open", () => {
      currentSocket.send(JSON.stringify({ type: "authenticate", token }));
    });

    currentSocket.addEventListener("message", (message) => {
      let event;
      try {
        event = JSON.parse(message.data);
      } catch {
        return;
      }
      if (event.type === "authenticated") {
        authenticated = true;
        reconnectDelay = 1000;
        onStatus("online");
        onAuthenticated();
        return;
      }
      if (event.type === "error" && !authenticated) {
        // The server refused the token: the session no longer exists.
        closedOnPurpose = true;
        onRejected();
        return;
      }
      onEvent(event);
    });

    currentSocket.addEventListener("close", () => {
      if (socket === currentSocket) {
        socket = null;
        scheduleReconnect();
      }
    });
  }

  function send(event) {
    if (socket?.readyState === WebSocket.OPEN && authenticated) {
      socket.send(JSON.stringify(event));
      return true;
    }
    return false;
  }

  function close() {
    closedOnPurpose = true;
    clearTimeout(reconnectTimer);
    if (socket) {
      const closingSocket = socket;
      socket = null;
      closingSocket.close();
    }
    onStatus("offline");
  }

  open();
  return { send, close };
}
