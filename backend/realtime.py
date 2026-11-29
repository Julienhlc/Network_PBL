"""Thread-safe WebSocket notifications and temporary realtime state."""

import json
import threading
from dataclasses import dataclass, field

from websockets.exceptions import ConnectionClosed
from websockets.sync.server import ServerConnection, serve

from backend import config
from backend.conversations import get_conversation, user_can_access_conversation
from backend.sessions import get_session_user_id
from backend.users import get_public_user_by_id


@dataclass(eq=False)
class AuthenticatedConnection:
    """Associate one WebSocket connection with its AirMes session."""

    websocket: ServerConnection
    user_id: int
    session_token: str
    send_lock: threading.Lock = field(default_factory=threading.Lock)


_active_connections: set[AuthenticatedConnection] = set()
_connections_lock = threading.Lock()


def _public_realtime_user(user_id: int) -> dict | None:
    """Return the three public user fields used in realtime events."""
    user = get_public_user_by_id(user_id)
    if user is None:
        return None
    return {
        "id": user["id"],
        "username": user["username"],
        "display_name": user["display_name"],
    }


def _send_event(connection: AuthenticatedConnection, event: dict) -> None:
    """Serialize one event and send it without overlapping another send."""
    event_text = json.dumps(event, ensure_ascii=False)
    try:
        with connection.send_lock:
            connection.websocket.send(event_text)
    except ConnectionClosed:
        pass


def _send_error(websocket: ServerConnection, error_message: str) -> None:
    """Send a small pre-authentication error without exposing internals."""
    try:
        websocket.send(json.dumps({"type": "error", "error": error_message}))
    except ConnectionClosed:
        pass


def _connection_snapshot() -> list[AuthenticatedConnection]:
    """Return a stable snapshot of current authenticated connections."""
    with _connections_lock:
        return list(_active_connections)


def _register_connection(
    websocket: ServerConnection,
    user_id: int,
    session_token: str,
) -> tuple[AuthenticatedConnection, bool, list[int]]:
    """Register a connection and return presence transition information."""
    connection = AuthenticatedConnection(websocket, user_id, session_token)
    with _connections_lock:
        user_was_online = any(
            active.user_id == user_id for active in _active_connections
        )
        _active_connections.add(connection)
        online_user_ids = sorted({active.user_id for active in _active_connections})
    return connection, not user_was_online, online_user_ids


def _unregister_connection(connection: AuthenticatedConnection) -> bool:
    """Remove a connection and report whether its user became offline."""
    with _connections_lock:
        _active_connections.discard(connection)
        return not any(
            active.user_id == connection.user_id for active in _active_connections
        )


def _broadcast_presence(user_id: int, online: bool) -> None:
    """Broadcast one online or offline transition to authenticated clients."""
    user = _public_realtime_user(user_id)
    if user is None:
        return
    event = {"type": "presence", "user": user, "online": online}
    for connection in _connection_snapshot():
        _send_event(connection, event)


def broadcast_user_updated(user: dict) -> None:
    """Tell every authenticated client that a user's public profile changed."""
    event = {"type": "user_updated", "user": user}
    for connection in _connection_snapshot():
        _send_event(connection, event)


def broadcast_conversation_event(conversation_id: int, event: dict) -> None:
    """Send an event only to users who currently access the conversation."""
    for connection in _connection_snapshot():
        if user_can_access_conversation(connection.user_id, conversation_id):
            _send_event(connection, event)


def close_connections_for_session(session_token: str) -> None:
    """Close connections authenticated with exactly one logged-out token."""
    matching_connections = [
        connection
        for connection in _connection_snapshot()
        if connection.session_token == session_token
    ]
    for connection in matching_connections:
        try:
            with connection.send_lock:
                connection.websocket.close(1000, "Session logged out")
        except ConnectionClosed:
            pass


def _read_client_event(raw_message: str | bytes) -> dict | None:
    """Parse one client JSON object, returning None for invalid input."""
    if not isinstance(raw_message, str):
        return None
    try:
        event = json.loads(raw_message)
    except json.JSONDecodeError:
        return None
    return event if isinstance(event, dict) else None


def _authenticate_connection(websocket: ServerConnection):
    """Wait for a valid first authentication event and register it."""
    for raw_message in websocket:
        event = _read_client_event(raw_message)
        if event is None:
            _send_error(websocket, "Message must be a JSON object.")
            continue
        if event.get("type") != "authenticate":
            _send_error(websocket, "Authenticate before using realtime features.")
            continue

        session_token = event.get("token")
        if not isinstance(session_token, str) or not session_token:
            _send_error(websocket, "A valid session token is required.")
            websocket.close(1008, "Authentication failed")
            return None
        user_id = get_session_user_id(session_token)
        if user_id is None:
            _send_error(websocket, "Authentication failed.")
            websocket.close(1008, "Authentication failed")
            return None

        user = _public_realtime_user(user_id)
        if user is None:
            _send_error(websocket, "Authentication failed.")
            websocket.close(1008, "Authentication failed")
            return None

        connection, became_online, online_user_ids = _register_connection(
            websocket,
            user_id,
            session_token,
        )
        _send_event(connection, {"type": "authenticated", "user": user})
        online_users = []
        for online_user_id in online_user_ids:
            online_user = _public_realtime_user(online_user_id)
            if online_user is not None:
                online_users.append(online_user)
        _send_event(
            connection,
            {"type": "presence_snapshot", "users": online_users},
        )
        if became_online:
            _broadcast_presence(user_id, True)
        return connection
    return None


def _handle_typing_event(
    connection: AuthenticatedConnection,
    event: dict,
) -> None:
    """Validate and broadcast a temporary typing event."""
    conversation_id = event.get("conversation_id")
    if isinstance(conversation_id, bool) or not isinstance(conversation_id, int):
        _send_event(
            connection,
            {"type": "error", "error": "conversation_id must be an integer."},
        )
        return
    if get_conversation(conversation_id) is None:
        _send_event(
            connection,
            {"type": "error", "error": "Conversation not found."},
        )
        return
    if not user_can_access_conversation(connection.user_id, conversation_id):
        _send_event(
            connection,
            {"type": "error", "error": "Conversation access denied."},
        )
        return

    user = _public_realtime_user(connection.user_id)
    if user is None:
        return
    typing_event = {
        "type": event["type"],
        "conversation_id": conversation_id,
        "user": user,
    }
    for recipient in _connection_snapshot():
        if recipient is connection:
            continue
        if user_can_access_conversation(recipient.user_id, conversation_id):
            _send_event(recipient, typing_event)


def handle_websocket_connection(websocket: ServerConnection) -> None:
    """Authenticate and process temporary client realtime events."""
    connection = None
    try:
        connection = _authenticate_connection(websocket)
        if connection is None:
            return

        for raw_message in websocket:
            event = _read_client_event(raw_message)
            if event is None:
                _send_event(
                    connection,
                    {"type": "error", "error": "Message must be a JSON object."},
                )
                continue
            event_type = event.get("type")
            if event_type in ("typing_start", "typing_stop"):
                _handle_typing_event(connection, event)
            elif not isinstance(event_type, str):
                _send_event(
                    connection,
                    {"type": "error", "error": "Event type is required."},
                )
            else:
                _send_event(
                    connection,
                    {"type": "error", "error": "Unknown client event type."},
                )
    except ConnectionClosed:
        pass
    finally:
        if connection is not None and _unregister_connection(connection):
            _broadcast_presence(connection.user_id, False)


def create_realtime_server(host: str, port: int):
    """Create the synchronous AirMes WebSocket server.

    Browsers always send an Origin header, so only allowlisted pages may
    connect. Clients without an Origin header (tests, command-line tools)
    remain accepted; they still have to authenticate with a session token.
    """
    allowed_origins = [*config.ALLOWED_ORIGINS, None]
    return serve(handle_websocket_connection, host, port, origins=allowed_origins)
