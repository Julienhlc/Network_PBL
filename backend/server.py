"""Entry point for the AirMes HTTP and WebSocket servers."""

import signal
import threading

from backend.config import (
    DEFAULT_BACKEND_HOST,
    DEFAULT_BACKEND_PORT,
    DEFAULT_WEBSOCKET_HOST,
    DEFAULT_WEBSOCKET_PORT,
)
from backend.database import initialize_database
from backend.http_server import create_http_server
from backend.realtime import create_realtime_server


def main() -> None:
    """Initialize storage and run both development servers."""
    if hasattr(signal, "SIGBREAK"):
        signal.signal(signal.SIGBREAK, signal.default_int_handler)

    initialize_database()
    http_server = create_http_server(DEFAULT_BACKEND_HOST, DEFAULT_BACKEND_PORT)
    try:
        websocket_server = create_realtime_server(
            DEFAULT_WEBSOCKET_HOST,
            DEFAULT_WEBSOCKET_PORT,
        )
    except Exception:
        http_server.server_close()
        raise

    websocket_thread = threading.Thread(
        target=websocket_server.serve_forever,
        name="AirMes WebSocket server",
    )
    websocket_thread.start()
    print(
        f"AirMes HTTP server listening on "
        f"http://{DEFAULT_BACKEND_HOST}:{DEFAULT_BACKEND_PORT}",
        flush=True,
    )
    print(
        f"AirMes WebSocket server listening on "
        f"ws://{DEFAULT_WEBSOCKET_HOST}:{DEFAULT_WEBSOCKET_PORT}",
        flush=True,
    )

    try:
        http_server.serve_forever()
    except KeyboardInterrupt:
        print("\nAirMes backend stopped.")
    finally:
        http_server.server_close()
        websocket_server.shutdown()
        websocket_thread.join()


if __name__ == "__main__":
    main()
