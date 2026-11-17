"""Simple configuration values for the AirMes backend."""

import os
from collections.abc import Mapping
from pathlib import Path


BACKEND_DIRECTORY = Path(__file__).resolve().parent
DATABASE_PATH = BACKEND_DIRECTORY / "airmes.db"
MEDIA_DIRECTORY = BACKEND_DIRECTORY / "media"
MAX_IMAGE_SIZE = 5 * 1024 * 1024

DEFAULT_BACKEND_HOST = "127.0.0.1"
DEFAULT_BACKEND_PORT = 8000
DEFAULT_WEBSOCKET_HOST = "127.0.0.1"
DEFAULT_WEBSOCKET_PORT = 8001

ALLOWED_ORIGINS_ENVIRONMENT_VARIABLE = "AIRMES_ALLOWED_ORIGINS"
DEFAULT_DEVELOPMENT_ORIGINS = (
    "http://127.0.0.1:8080",
    "http://localhost:8080",
)

LOGIN_FAILURE_LIMIT = 5
LOGIN_FAILURE_WINDOW_SECONDS = 60


def load_allowed_origins(environ: Mapping[str, str]) -> tuple[str, ...]:
    """Return the browser origins allowed by CORS and WebSocket checks.

    The value is a comma-separated list. Without a non-empty value, the local
    development origins are used. A wildcard is rejected because AirMes keeps
    an explicit allowlist.
    """
    raw_value = environ.get(ALLOWED_ORIGINS_ENVIRONMENT_VARIABLE, "")
    origins = tuple(
        origin.strip() for origin in raw_value.split(",") if origin.strip()
    )
    if not origins:
        return DEFAULT_DEVELOPMENT_ORIGINS
    if "*" in origins:
        raise ValueError(
            f"{ALLOWED_ORIGINS_ENVIRONMENT_VARIABLE} must list explicit origins; "
            "the '*' wildcard is not allowed."
        )
    return origins


ALLOWED_ORIGINS = load_allowed_origins(os.environ)
