"""HTTP integration tests for AirMes image messages."""

import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from backend import config, database
from backend.config import MAX_IMAGE_SIZE
from backend.http_server import create_http_server
from backend.sessions import delete_session
from backend.users import create_user


PNG_BYTES = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
    "0000000d49444154789c6360f8cff00000040101005cfdd40000000049454e44ae426082"
)
JPEG_BYTES = bytes.fromhex("ffd8ffe000104a46494600010100000100010000ffd9")
WEBP_BYTES = b"RIFF\x04\x00\x00\x00WEBP"


class ImageMessageTests(unittest.TestCase):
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
        create_user("bob", "Bob", "bob password")
        create_user("charlie", "Charlie", "charlie password")

        self.http_server = create_http_server("127.0.0.1", 0)
        self.server_thread = threading.Thread(
            target=self.http_server.serve_forever,
            daemon=True,
        )
        self.server_thread.start()
        self.server_port = self.http_server.server_address[1]
        self.session_tokens = []
        self.alice_token = self.log_in("alice", "alice password")

        _, general_data = self.request("GET", "/api/conversations", token=self.alice_token)
        self.general_id = general_data["conversations"][0]["id"]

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
        filename: str | None = None,
        content_length: int | None = None,
    ) -> tuple[http.client.HTTPResponse, bytes | dict]:
        headers = {}
        if token is not None:
            headers["Authorization"] = f"Bearer {token}"
        if content_type is not None:
            headers["Content-Type"] = content_type
        if filename is not None:
            headers["X-Filename"] = filename
        if content_length is not None:
            headers["Content-Length"] = str(content_length)

        connection = http.client.HTTPConnection("127.0.0.1", self.server_port, timeout=5)
        connection.request(method, path, body=body, headers=headers)
        response = connection.getresponse()
        response_bytes = response.read()
        connection.close()
        if response.getheader("Content-Type") == "application/json":
            return response, json.loads(response_bytes.decode("utf-8"))
        return response, response_bytes

    def json_request(
        self,
        method: str,
        path: str,
        data: dict | None,
        token: str,
    ) -> tuple[http.client.HTTPResponse, dict]:
        body = None if data is None else json.dumps(data)
        response, response_data = self.request(
            method,
            path,
            body,
            token,
            "application/json" if data is not None else None,
        )
        return response, response_data

    def log_in(self, username: str, password: str) -> str:
        body = json.dumps({"username": username, "password": password})
        response, data = self.request("POST", "/api/login", body, content_type="application/json")
        self.assertEqual(response.status, 200)
        token = data["token"]
        self.session_tokens.append(token)
        return token

    def upload(
        self,
        conversation_id: int,
        image_data: bytes,
        content_type: str,
        token: str | None = None,
        filename: str | None = None,
    ) -> tuple[http.client.HTTPResponse, dict]:
        response, data = self.request(
            "POST",
            f"/api/conversations/{conversation_id}/images",
            image_data,
            token if token is not None else self.alice_token,
            content_type,
            filename,
        )
        return response, data

    def create_direct_conversation(self) -> int:
        response, data = self.json_request(
            "POST",
            "/api/conversations/direct",
            {"username": "bob"},
            self.alice_token,
        )
        self.assertIn(response.status, (200, 201))
        return data["conversation"]["id"]

    def create_group(self) -> int:
        response, data = self.json_request(
            "POST",
            "/api/groups",
            {"name": "Images"},
            self.alice_token,
        )
        self.assertEqual(response.status, 201)
        return data["group"]["id"]

    def test_supported_uploads_history_and_raw_retrieval(self) -> None:
        samples = (
            (PNG_BYTES, "image/png", "photo.png"),
            (JPEG_BYTES, "image/jpeg", "photo.jpg"),
            (WEBP_BYTES, "image/webp", "photo.webp"),
        )
        message_ids = []
        for image_data, content_type, filename in samples:
            response, data = self.upload(
                self.general_id,
                image_data,
                content_type,
                filename=filename,
            )
            self.assertEqual(response.status, 201)
            message = data["message"]
            self.assertEqual(message["message_type"], "image")
            self.assertIsNone(message["content"])
            self.assertEqual(message["image"]["content_type"], content_type)
            self.assertNotIn("image_path", str(message))
            message_ids.append(message["id"])

            image_response, returned_bytes = self.request(
                "GET",
                message["image"]["url"],
                token=self.alice_token,
            )
            self.assertEqual(image_response.status, 200)
            self.assertEqual(image_response.getheader("Content-Type"), content_type)
            self.assertEqual(int(image_response.getheader("Content-Length")), len(image_data))
            self.assertEqual(returned_bytes, image_data)

        _, history = self.request(
            "GET",
            f"/api/conversations/{self.general_id}/messages",
            token=self.alice_token,
        )
        self.assertEqual([message["id"] for message in history["messages"]], message_ids)

    def test_invalid_empty_mismatched_and_oversized_uploads_are_rejected(self) -> None:
        invalid_response, _ = self.upload(self.general_id, b"not an image", "image/png")
        empty_response, _ = self.upload(self.general_id, b"", "image/png")
        mismatch_response, _ = self.upload(self.general_id, PNG_BYTES, "image/jpeg")
        oversized_response, _ = self.request(
            "POST",
            f"/api/conversations/{self.general_id}/images",
            b"x",
            self.alice_token,
            "image/png",
            content_length=MAX_IMAGE_SIZE + 1,
        )

        self.assertEqual(invalid_response.status, 400)
        self.assertEqual(empty_response.status, 400)
        self.assertEqual(mismatch_response.status, 400)
        self.assertEqual(oversized_response.status, 413)
        self.assertFalse(config.MEDIA_DIRECTORY.exists())

    def test_upload_requires_authentication_and_conversation_access(self) -> None:
        direct_id = self.create_direct_conversation()
        group_id = self.create_group()
        charlie_token = self.log_in("charlie", "charlie password")

        unauthenticated, _ = self.request(
            "POST",
            f"/api/conversations/{self.general_id}/images",
            PNG_BYTES,
            content_type="image/png",
        )
        direct_forbidden, _ = self.upload(direct_id, PNG_BYTES, "image/png", charlie_token)
        group_forbidden, _ = self.upload(group_id, PNG_BYTES, "image/png", charlie_token)

        self.assertEqual(unauthenticated.status, 401)
        self.assertEqual(direct_forbidden.status, 403)
        self.assertEqual(group_forbidden.status, 403)

    def test_non_member_cannot_retrieve_direct_image(self) -> None:
        direct_id = self.create_direct_conversation()
        _, upload_data = self.upload(direct_id, PNG_BYTES, "image/png")
        charlie_token = self.log_in("charlie", "charlie password")

        response, _ = self.request(
            "GET",
            upload_data["message"]["image"]["url"],
            token=charlie_token,
        )
        self.assertEqual(response.status, 403)

    def test_filename_is_display_only_and_cannot_control_storage_path(self) -> None:
        response, data = self.upload(
            self.general_id,
            PNG_BYTES,
            "image/png",
            filename="../../outside.png",
        )
        self.assertEqual(response.status, 201)
        self.assertEqual(data["message"]["image"]["filename"], "outside.png")

        connection = database.get_database_connection()
        try:
            stored_path = connection.execute(
                "SELECT image_path FROM messages WHERE id = ?",
                (data["message"]["id"],),
            ).fetchone()["image_path"]
        finally:
            connection.close()
        self.assertNotEqual(stored_path, "outside.png")
        self.assertEqual(Path(stored_path).parent, Path("."))
        self.assertTrue((config.MEDIA_DIRECTORY / stored_path).is_file())

    def test_text_reply_reaction_and_image_edit_policy(self) -> None:
        _, text_data = self.json_request(
            "POST",
            f"/api/conversations/{self.general_id}/messages",
            {"content": "Text still works"},
            self.alice_token,
        )
        _, image_data = self.upload(self.general_id, PNG_BYTES, "image/png")
        image_id = image_data["message"]["id"]
        reply_response, reply_data = self.json_request(
            "POST",
            f"/api/conversations/{self.general_id}/messages",
            {"content": "Image reply", "reply_to_id": image_id},
            self.alice_token,
        )
        reaction_response, reaction_data = self.json_request(
            "PUT",
            f"/api/messages/{image_id}/reaction",
            {"reaction": "👍"},
            self.alice_token,
        )
        edit_response, _ = self.json_request(
            "PATCH",
            f"/api/messages/{image_id}",
            {"content": "No replacement"},
            self.alice_token,
        )

        self.assertEqual(text_data["message"]["message_type"], "text")
        self.assertIsNone(text_data["message"]["image"])
        self.assertEqual(reply_response.status, 201)
        self.assertEqual(reply_data["message"]["reply_to"]["message_type"], "image")
        self.assertEqual(reaction_response.status, 200)
        self.assertEqual(reaction_data["message"]["reactions"][0]["reaction"], "👍")
        self.assertEqual(edit_response.status, 400)

    def test_deleting_image_and_group_removes_files(self) -> None:
        _, image_data = self.upload(self.general_id, PNG_BYTES, "image/png")
        image_id = image_data["message"]["id"]
        stored_files = list(config.MEDIA_DIRECTORY.iterdir())
        self.assertEqual(len(stored_files), 1)

        delete_response, _ = self.json_request(
            "DELETE",
            f"/api/messages/{image_id}",
            None,
            self.alice_token,
        )
        self.assertEqual(delete_response.status, 200)
        self.assertFalse(stored_files[0].exists())

        group_id = self.create_group()
        self.upload(group_id, JPEG_BYTES, "image/jpeg")
        group_file = next(config.MEDIA_DIRECTORY.iterdir())
        group_delete_response, _ = self.json_request(
            "DELETE",
            f"/api/groups/{group_id}",
            None,
            self.alice_token,
        )
        self.assertEqual(group_delete_response.status, 200)
        self.assertFalse(group_file.exists())

    def test_cleanup_failure_does_not_undo_database_deletions(self) -> None:
        _, image_data = self.upload(self.general_id, PNG_BYTES, "image/png")
        image_id = image_data["message"]["id"]
        image_file = next(config.MEDIA_DIRECTORY.iterdir())

        with (
            patch(
                "backend.messages.remove_image_file",
                side_effect=OSError("private test path"),
            ),
            patch("builtins.print") as message_warning,
        ):
            delete_response, delete_data = self.json_request(
                "DELETE",
                f"/api/messages/{image_id}",
                None,
                self.alice_token,
            )

        self.assertEqual(delete_response.status, 200)
        self.assertEqual(delete_data, {"success": True})
        self.assertTrue(image_file.exists())
        self.assertNotIn("private test path", str(delete_data))
        message_warning.assert_called_once_with(
            "Warning: a deleted message's media file could not be removed."
        )

        connection = database.get_database_connection()
        try:
            message_count = connection.execute(
                "SELECT COUNT(*) FROM messages WHERE id = ?",
                (image_id,),
            ).fetchone()[0]
        finally:
            connection.close()
        self.assertEqual(message_count, 0)

        existing_files = set(config.MEDIA_DIRECTORY.iterdir())
        group_id = self.create_group()
        self.upload(group_id, JPEG_BYTES, "image/jpeg")
        group_file = (set(config.MEDIA_DIRECTORY.iterdir()) - existing_files).pop()

        with (
            patch(
                "backend.groups.remove_image_file",
                side_effect=OSError("another private test path"),
            ),
            patch("builtins.print") as group_warning,
        ):
            group_response, group_data = self.json_request(
                "DELETE",
                f"/api/groups/{group_id}",
                None,
                self.alice_token,
            )

        self.assertEqual(group_response.status, 200)
        self.assertEqual(group_data, {"success": True})
        self.assertTrue(group_file.exists())
        self.assertNotIn("another private test path", str(group_data))
        group_warning.assert_called_once_with(
            "Warning: a deleted group's media file could not be removed."
        )

        connection = database.get_database_connection()
        try:
            group_count = connection.execute(
                "SELECT COUNT(*) FROM conversations WHERE id = ?",
                (group_id,),
            ).fetchone()[0]
        finally:
            connection.close()
        self.assertEqual(group_count, 0)

    def test_database_failure_after_write_removes_new_file(self) -> None:
        with patch(
            "backend.http_server.create_image_message",
            side_effect=RuntimeError("test database failure"),
        ):
            response, response_data = self.upload(
                self.general_id,
                PNG_BYTES,
                "image/png",
            )

        self.assertEqual(response.status, 500)
        self.assertEqual(
            response_data,
            {"error": "Image message could not be stored."},
        )
        self.assertNotIn("test database failure", str(response_data))
        self.assertNotIn(str(config.MEDIA_DIRECTORY), str(response_data))
        self.assertTrue(config.MEDIA_DIRECTORY.exists())
        self.assertEqual(list(config.MEDIA_DIRECTORY.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
