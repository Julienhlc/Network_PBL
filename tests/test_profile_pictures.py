"""HTTP integration tests for AirMes profile pictures."""

import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path

from backend import config, database
from backend.http_server import create_http_server
from backend.sessions import delete_session
from backend.users import create_user


PNG_BYTES = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
    "0000000d49444154789c6360f8cff00000040101005cfdd40000000049454e44ae426082"
)
JPEG_BYTES = bytes.fromhex("ffd8ffe000104a46494600010100000100010000ffd9")


class ProfilePictureTests(unittest.TestCase):
    def setUp(self) -> None:
        tests_directory = Path(__file__).resolve().parent
        self.temporary_directory = tempfile.TemporaryDirectory(dir=tests_directory)
        temporary_path = Path(self.temporary_directory.name)
        self.original_database_path = database.DATABASE_PATH
        self.original_media_directory = config.MEDIA_DIRECTORY
        database.DATABASE_PATH = temporary_path / "test.db"
        config.MEDIA_DIRECTORY = temporary_path / "media"
        database.initialize_database()
        self.alice = create_user("alice", "Alice", "alice password")
        create_user("bob", "Bob", "bob password")

        self.http_server = create_http_server("127.0.0.1", 0)
        self.server_thread = threading.Thread(
            target=self.http_server.serve_forever,
            daemon=True,
        )
        self.server_thread.start()
        self.server_port = self.http_server.server_address[1]
        self.session_tokens = []
        self.alice_token = self.log_in("alice", "alice password")
        self.bob_token = self.log_in("bob", "bob password")

    def tearDown(self) -> None:
        self.http_server.shutdown()
        self.http_server.server_close()
        self.server_thread.join()
        for session_token in self.session_tokens:
            delete_session(session_token)
        database.DATABASE_PATH = self.original_database_path
        config.MEDIA_DIRECTORY = self.original_media_directory
        self.temporary_directory.cleanup()

    def request(
        self,
        method: str,
        path: str,
        body: bytes | str | None = None,
        token: str | None = None,
        content_type: str | None = None,
    ) -> tuple[http.client.HTTPResponse, bytes | dict]:
        headers = {}
        if token is not None:
            headers["Authorization"] = f"Bearer {token}"
        if content_type is not None:
            headers["Content-Type"] = content_type
        connection = http.client.HTTPConnection("127.0.0.1", self.server_port, timeout=5)
        connection.request(method, path, body=body, headers=headers)
        response = connection.getresponse()
        response_bytes = response.read()
        connection.close()
        if response.getheader("Content-Type") == "application/json":
            return response, json.loads(response_bytes.decode("utf-8"))
        return response, response_bytes

    def log_in(self, username: str, password: str) -> str:
        body = json.dumps({"username": username, "password": password})
        response, data = self.request("POST", "/api/login", body, content_type="application/json")
        self.assertEqual(response.status, 200)
        self.session_tokens.append(data["token"])
        return data["token"]

    def media_files(self) -> list[Path]:
        if not config.MEDIA_DIRECTORY.exists():
            return []
        return list(config.MEDIA_DIRECTORY.iterdir())

    def test_upload_replace_read_and_remove(self) -> None:
        picture_path = f"/api/users/{self.alice['id']}/profile-picture"

        response, _ = self.request("GET", picture_path, token=self.bob_token)
        self.assertEqual(response.status, 404)

        response, data = self.request(
            "PUT", "/api/me/profile-picture", PNG_BYTES, self.alice_token, "image/png"
        )
        self.assertEqual(response.status, 200)
        first_version = data["user"]["profile_picture"]
        self.assertTrue(first_version.endswith(".png"))
        self.assertEqual(len(self.media_files()), 1)

        response, image_data = self.request(
            "GET", f"{picture_path}?v={first_version}", token=self.bob_token
        )
        self.assertEqual(response.status, 200)
        self.assertEqual(image_data, PNG_BYTES)
        self.assertEqual(response.getheader("Content-Type"), "image/png")
        self.assertIn("immutable", response.getheader("Cache-Control"))

        response, _ = self.request("GET", picture_path, token=self.bob_token)
        self.assertEqual(response.getheader("Cache-Control"), "private, no-cache")

        _, users_data = self.request("GET", "/api/users", token=self.bob_token)
        alice = next(user for user in users_data["users"] if user["username"] == "alice")
        self.assertEqual(alice["profile_picture"], first_version)

        response, data = self.request(
            "PUT", "/api/me/profile-picture", JPEG_BYTES, self.alice_token, "image/jpeg"
        )
        self.assertEqual(response.status, 200)
        self.assertNotEqual(data["user"]["profile_picture"], first_version)
        self.assertEqual(len(self.media_files()), 1)

        response, data = self.request("DELETE", "/api/me/profile-picture", token=self.alice_token)
        self.assertEqual(response.status, 200)
        self.assertIsNone(data["user"]["profile_picture"])
        self.assertEqual(self.media_files(), [])

    def test_invalid_uploads_and_authentication(self) -> None:
        response, _ = self.request("PUT", "/api/me/profile-picture", PNG_BYTES, None, "image/png")
        self.assertEqual(response.status, 401)

        response, _ = self.request(
            "PUT", "/api/me/profile-picture", PNG_BYTES, self.alice_token, "image/jpeg"
        )
        self.assertEqual(response.status, 400)

        response, _ = self.request(
            "PUT", "/api/me/profile-picture", b"not an image", self.alice_token, "text/plain"
        )
        self.assertEqual(response.status, 400)

        response, _ = self.request(
            "GET", f"/api/users/{self.alice['id']}/profile-picture", token=None
        )
        self.assertEqual(response.status, 401)
        self.assertEqual(self.media_files(), [])


if __name__ == "__main__":
    unittest.main()
