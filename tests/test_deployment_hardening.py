"""Tests for the settings and protections added for the public deployment."""

import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from websockets.exceptions import InvalidStatus
from websockets.sync.client import connect

from backend import config, database, login_limiter
from backend.http_server import create_http_server
from backend.realtime import create_realtime_server
from backend.sessions import delete_session
from backend.users import create_user


PNG_BYTES = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
    "0000000d49444154789c6360f8cff00000040101005cfdd40000000049454e44ae426082"
)


class AllowedOriginsConfigTests(unittest.TestCase):
    def test_missing_variable_uses_development_origins(self) -> None:
        self.assertEqual(
            config.load_allowed_origins({}),
            config.DEFAULT_DEVELOPMENT_ORIGINS,
        )

    def test_blank_variable_uses_development_origins(self) -> None:
        self.assertEqual(
            config.load_allowed_origins({"AIRMES_ALLOWED_ORIGINS": " , "}),
            config.DEFAULT_DEVELOPMENT_ORIGINS,
        )

    def test_comma_separated_origins_are_trimmed(self) -> None:
        origins = config.load_allowed_origins(
            {"AIRMES_ALLOWED_ORIGINS": " https://example.fr ,https://www.example.fr,"}
        )

        self.assertEqual(origins, ("https://example.fr", "https://www.example.fr"))

    def test_wildcard_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            config.load_allowed_origins(
                {"AIRMES_ALLOWED_ORIGINS": "https://example.fr,*"}
            )

    def test_configured_origin_receives_cors_headers(self) -> None:
        http_server = create_http_server("127.0.0.1", 0)
        server_thread = threading.Thread(target=http_server.serve_forever, daemon=True)
        server_thread.start()
        try:
            with mock.patch.object(config, "ALLOWED_ORIGINS", ("https://example.fr",)):
                connection = http.client.HTTPConnection(
                    "127.0.0.1", http_server.server_address[1], timeout=5
                )
                connection.request(
                    "GET", "/api/health", headers={"Origin": "https://example.fr"}
                )
                response = connection.getresponse()
                response.read()
                connection.close()
        finally:
            http_server.shutdown()
            http_server.server_close()
            server_thread.join()

        self.assertEqual(
            response.getheader("Access-Control-Allow-Origin"),
            "https://example.fr",
        )


class DeploymentHardeningTests(unittest.TestCase):
    def setUp(self) -> None:
        tests_directory = Path(__file__).resolve().parent
        self.temporary_directory = tempfile.TemporaryDirectory(dir=tests_directory)
        temporary_path = Path(self.temporary_directory.name)
        self.original_database_path = database.DATABASE_PATH
        self.original_media_directory = config.MEDIA_DIRECTORY
        database.DATABASE_PATH = temporary_path / "test.db"
        config.MEDIA_DIRECTORY = temporary_path / "media"
        database.initialize_database()
        create_user("alice", "Alice", "alice password")
        login_limiter.reset_login_failures()

        self.http_server = create_http_server("127.0.0.1", 0)
        self.http_thread = threading.Thread(
            target=self.http_server.serve_forever,
            daemon=True,
        )
        self.http_thread.start()
        self.http_port = self.http_server.server_address[1]
        self.session_tokens: list[str] = []

    def tearDown(self) -> None:
        self.http_server.shutdown()
        self.http_server.server_close()
        self.http_thread.join()
        for session_token in self.session_tokens:
            delete_session(session_token)
        login_limiter.reset_login_failures()
        database.DATABASE_PATH = self.original_database_path
        config.MEDIA_DIRECTORY = self.original_media_directory
        self.temporary_directory.cleanup()

    def request(
        self,
        method: str,
        path: str,
        body: bytes | str | None = None,
        headers: dict[str, str] | None = None,
    ) -> http.client.HTTPResponse:
        connection = http.client.HTTPConnection("127.0.0.1", self.http_port, timeout=5)
        connection.request(method, path, body=body, headers=headers or {})
        response = connection.getresponse()
        response.body = response.read()
        connection.close()
        return response

    def attempt_login(
        self,
        password: str,
        forwarded_for: str | None = None,
    ) -> http.client.HTTPResponse:
        headers = {"Content-Type": "application/json"}
        if forwarded_for is not None:
            headers["X-Forwarded-For"] = forwarded_for
        body = json.dumps({"username": "alice", "password": password})
        response = self.request("POST", "/api/login", body, headers)
        if response.status == 200:
            self.session_tokens.append(json.loads(response.body)["token"])
        return response

    def test_sixth_failed_login_is_rate_limited_without_password_check(self) -> None:
        for _ in range(config.LOGIN_FAILURE_LIMIT):
            self.assertEqual(self.attempt_login("wrong").status, 401)

        with mock.patch("backend.http_server.verify_password") as verify_password:
            response = self.attempt_login("alice password")

        self.assertEqual(response.status, 429)
        verify_password.assert_not_called()
        self.assertGreaterEqual(int(response.getheader("Retry-After")), 1)
        self.assertEqual(
            json.loads(response.body),
            {"success": False, "error": "Too many login attempts. Try again later."},
        )

    def test_successful_login_clears_failures(self) -> None:
        for _ in range(config.LOGIN_FAILURE_LIMIT - 1):
            self.attempt_login("wrong")
        self.assertEqual(self.attempt_login("alice password").status, 200)

        for _ in range(config.LOGIN_FAILURE_LIMIT - 1):
            self.assertEqual(self.attempt_login("wrong").status, 401)
        self.assertEqual(self.attempt_login("alice password").status, 200)

    def test_failures_expire_after_the_window(self) -> None:
        clock = [1000.0]
        with mock.patch.object(login_limiter.time, "monotonic", lambda: clock[0]):
            for _ in range(config.LOGIN_FAILURE_LIMIT):
                self.attempt_login("wrong")
            self.assertEqual(self.attempt_login("wrong").status, 429)
            clock[0] += config.LOGIN_FAILURE_WINDOW_SECONDS + 1
            self.assertEqual(self.attempt_login("alice password").status, 200)

    def test_last_forwarded_address_identifies_the_client(self) -> None:
        for _ in range(config.LOGIN_FAILURE_LIMIT):
            self.attempt_login("wrong", forwarded_for="198.51.100.7, 203.0.113.1")

        blocked = self.attempt_login("wrong", forwarded_for="198.51.100.8, 203.0.113.1")
        other_client = self.attempt_login("wrong", forwarded_for="203.0.113.2")

        self.assertEqual(blocked.status, 429)
        self.assertEqual(other_client.status, 401)

    def test_image_response_is_privately_cacheable(self) -> None:
        token = json.loads(self.attempt_login("alice password").body)["token"]
        auth = {"Authorization": f"Bearer {token}"}
        conversations = json.loads(self.request("GET", "/api/conversations", headers=auth).body)
        general_id = conversations["conversations"][0]["id"]
        upload = self.request(
            "POST",
            f"/api/conversations/{general_id}/images",
            PNG_BYTES,
            {**auth, "Content-Type": "image/png"},
        )
        image_url = json.loads(upload.body)["message"]["image"]["url"]

        image = self.request("GET", image_url, headers=auth)
        missing = self.request("GET", "/api/messages/9999/image", headers=auth)

        self.assertEqual(image.status, 200)
        self.assertEqual(
            image.getheader("Cache-Control"),
            "private, max-age=31536000, immutable",
        )
        self.assertEqual(missing.status, 404)
        self.assertIsNone(missing.getheader("Cache-Control"))


class WebSocketOriginTests(unittest.TestCase):
    def setUp(self) -> None:
        self.websocket_server = create_realtime_server("127.0.0.1", 0)
        self.websocket_thread = threading.Thread(
            target=self.websocket_server.serve_forever,
            daemon=True,
        )
        self.websocket_thread.start()
        self.websocket_url = (
            f"ws://127.0.0.1:{self.websocket_server.socket.getsockname()[1]}"
        )

    def tearDown(self) -> None:
        self.websocket_server.shutdown()
        self.websocket_thread.join()

    def test_unknown_origin_is_rejected_during_handshake(self) -> None:
        with self.assertRaises(InvalidStatus) as context:
            connect(self.websocket_url, origin="https://evil.example", proxy=None, open_timeout=5)

        self.assertEqual(context.exception.response.status_code, 403)

    def test_allowed_origin_and_missing_origin_are_accepted(self) -> None:
        for origin in (config.ALLOWED_ORIGINS[0], None):
            with connect(
                self.websocket_url, origin=origin, proxy=None, open_timeout=5
            ):
                pass


if __name__ == "__main__":
    unittest.main()
