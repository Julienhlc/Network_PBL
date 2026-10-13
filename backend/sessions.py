"""Thread-safe in-memory authentication sessions for AirMes."""

import secrets
import threading


SESSION_TOKEN_BYTES = 32

_sessions_by_token: dict[str, int] = {}
_sessions_lock = threading.Lock()


def create_session(user_id: int) -> str:
    """Create an in-memory session and return its random token."""
    with _sessions_lock:
        session_token = secrets.token_urlsafe(SESSION_TOKEN_BYTES)
        while session_token in _sessions_by_token:
            session_token = secrets.token_urlsafe(SESSION_TOKEN_BYTES)

        _sessions_by_token[session_token] = user_id

    return session_token


def get_session_user_id(token: str) -> int | None:
    """Return the user ID associated with a valid session token."""
    with _sessions_lock:
        return _sessions_by_token.get(token)


def delete_session(token: str) -> bool:
    """Delete a session and return whether the token existed."""
    with _sessions_lock:
        return _sessions_by_token.pop(token, None) is not None
