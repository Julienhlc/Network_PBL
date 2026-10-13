"""Simple configuration values for the AirMes backend."""

from pathlib import Path


BACKEND_DIRECTORY = Path(__file__).resolve().parent
DATABASE_PATH = BACKEND_DIRECTORY / "airmes.db"
MEDIA_DIRECTORY = BACKEND_DIRECTORY / "media"
MAX_IMAGE_SIZE = 5 * 1024 * 1024

DEFAULT_BACKEND_HOST = "127.0.0.1"
DEFAULT_BACKEND_PORT = 8000
DEFAULT_WEBSOCKET_HOST = "127.0.0.1"
DEFAULT_WEBSOCKET_PORT = 8001

ALLOWED_DEVELOPMENT_ORIGINS = (
    "http://127.0.0.1:8080",
    "http://localhost:8080",
)
