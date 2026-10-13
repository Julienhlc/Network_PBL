"""Integration tests for AirMes WebSocket realtime notifications."""

import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path

from websockets.exceptions import ConnectionClosed
from websockets.sync.client import connect

from backend import config, database
from backend.http_server import create_http_server
from backend.realtime import create_realtime_server
from backend.sessions import delete_session
from backend.users import create_user


PNG_BYTES = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
    "0000000d49444154789c6360f8cff00000040101005cfdd40000000049454e44ae426082"
)


class RealtimeTests(unittest.TestCase):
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
        self.http_thread = threading.Thread(
            target=self.http_server.serve_forever,
            daemon=True,
        )
        self.http_thread.start()
        self.http_port = self.http_server.server_address[1]

        self.websocket_server = create_realtime_server("127.0.0.1", 0)
        self.websocket_thread = threading.Thread(
            target=self.websocket_server.serve_forever,
            daemon=True,
        )
        self.websocket_thread.start()
        self.websocket_port = self.websocket_server.socket.getsockname()[1]

        self.session_tokens = []
        self.websocket_clients = []
        self.alice_token = self.log_in("alice", "alice password")
        self.bob_token = self.log_in("bob", "bob password")
        self.charlie_token = self.log_in("charlie", "charlie password")
        _, conversations = self.json_request(
            "GET", "/api/conversations", token=self.alice_token
        )
        self.general_id = conversations["conversations"][0]["id"]

    def tearDown(self) -> None:
        for websocket in self.websocket_clients:
            try:
                websocket.close()
            except ConnectionClosed:
                pass
        self.websocket_server.shutdown()
        self.websocket_thread.join()
        self.http_server.shutdown()
        self.http_server.server_close()
        self.http_thread.join()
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
    ) -> tuple[int, bytes]:
        headers = {}
        if token is not None:
            headers["Authorization"] = f"Bearer {token}"
        if content_type is not None:
            headers["Content-Type"] = content_type
        connection = http.client.HTTPConnection("127.0.0.1", self.http_port, timeout=5)
        connection.request(method, path, body=body, headers=headers)
        response = connection.getresponse()
        response_body = response.read()
        status = response.status
        connection.close()
        return status, response_body

    def json_request(
        self,
        method: str,
        path: str,
        data: dict | None = None,
        token: str | None = None,
    ) -> tuple[int, dict]:
        body = None if data is None else json.dumps(data)
        status, response_body = self.request(
            method,
            path,
            body,
            token,
            "application/json" if data is not None else None,
        )
        return status, json.loads(response_body.decode("utf-8"))

    def log_in(self, username: str, password: str) -> str:
        status, response = self.json_request(
            "POST",
            "/api/login",
            {"username": username, "password": password},
        )
        self.assertEqual(status, 200)
        session_token = response["token"]
        self.session_tokens.append(session_token)
        return session_token

    def open_websocket(self):
        websocket = connect(
            f"ws://127.0.0.1:{self.websocket_port}",
            proxy=None,
            legacy=True,
            open_timeout=5,
            close_timeout=1,
        )
        self.websocket_clients.append(websocket)
        return websocket

    def authenticate_websocket(self, session_token: str):
        websocket = self.open_websocket()
        websocket.send(json.dumps({"type": "authenticate", "token": session_token}))
        authenticated = self.receive_type(websocket, "authenticated")
        snapshot = self.receive_type(websocket, "presence_snapshot")
        self.assertNotIn(session_token, json.dumps(authenticated))
        self.assertNotIn(session_token, json.dumps(snapshot))
        self.drain(websocket)
        return websocket, authenticated, snapshot

    def receive_type(self, websocket, event_type: str, timeout: float = 2) -> dict:
        for _ in range(20):
            event = json.loads(websocket.recv(timeout=timeout))
            if event.get("type") == event_type:
                return event
        self.fail(f"Did not receive event type {event_type}")

    def drain(self, websocket) -> list[dict]:
        events = []
        while True:
            try:
                events.append(json.loads(websocket.recv(timeout=0.03)))
            except TimeoutError:
                return events

    def assert_no_event_type(self, websocket, event_type: str) -> None:
        events = self.drain(websocket)
        self.assertNotIn(event_type, [event.get("type") for event in events])

    def create_direct(self) -> int:
        status, response = self.json_request(
            "POST",
            "/api/conversations/direct",
            {"username": "bob"},
            self.alice_token,
        )
        self.assertIn(status, (200, 201))
        return response["conversation"]["id"]

    def create_group_with_bob(self) -> int:
        status, response = self.json_request(
            "POST", "/api/groups", {"name": "Realtime"}, self.alice_token
        )
        self.assertEqual(status, 201)
        group_id = response["group"]["id"]
        status, _ = self.json_request(
            "POST",
            f"/api/groups/{group_id}/members",
            {"username": "bob"},
            self.alice_token,
        )
        self.assertEqual(status, 200)
        return group_id

    def test_authentication_errors_and_unknown_events_are_safe(self) -> None:
        invalid_websocket = self.open_websocket()
        invalid_websocket.send(json.dumps({"type": "authenticate", "token": "invalid"}))
        invalid_event = json.loads(invalid_websocket.recv(timeout=2))
        self.assertEqual(invalid_event["type"], "error")
        self.assertNotIn("invalid", invalid_event["error"])
        with self.assertRaises(ConnectionClosed):
            invalid_websocket.recv(timeout=2)

        websocket = self.open_websocket()
        websocket.send("not JSON")
        self.assertEqual(json.loads(websocket.recv(timeout=2))["type"], "error")
        websocket.send(json.dumps({"type": "typing_start", "conversation_id": 1}))
        self.assertEqual(json.loads(websocket.recv(timeout=2))["type"], "error")
        websocket.send(json.dumps({"type": "authenticate", "token": self.alice_token}))
        self.receive_type(websocket, "authenticated")
        self.receive_type(websocket, "presence_snapshot")
        self.drain(websocket)
        websocket.send(json.dumps({"missing": "type"}))
        self.assertEqual(json.loads(websocket.recv(timeout=2))["type"], "error")
        websocket.send(json.dumps({"type": "unknown"}))
        self.assertEqual(json.loads(websocket.recv(timeout=2))["type"], "error")

    def test_presence_snapshot_and_first_last_connection_transitions(self) -> None:
        bob_websocket, _, bob_snapshot = self.authenticate_websocket(self.bob_token)
        self.assertEqual([user["username"] for user in bob_snapshot["users"]], ["bob"])

        alice_first, _, alice_snapshot = self.authenticate_websocket(self.alice_token)
        self.assertEqual(
            {user["username"] for user in alice_snapshot["users"]},
            {"alice", "bob"},
        )
        online_event = self.receive_type(bob_websocket, "presence")
        self.assertEqual(online_event["user"]["username"], "alice")
        self.assertTrue(online_event["online"])

        alice_second, _, _ = self.authenticate_websocket(self.alice_token)
        self.assert_no_event_type(bob_websocket, "presence")
        alice_first.close()
        self.assert_no_event_type(bob_websocket, "presence")
        alice_second.close()
        offline_event = self.receive_type(bob_websocket, "presence")
        self.assertEqual(offline_event["user"]["username"], "alice")
        self.assertFalse(offline_event["online"])

    def test_general_direct_and_group_message_recipients(self) -> None:
        alice_websocket, _, _ = self.authenticate_websocket(self.alice_token)
        bob_websocket, _, _ = self.authenticate_websocket(self.bob_token)
        charlie_websocket, _, _ = self.authenticate_websocket(self.charlie_token)
        self.drain(alice_websocket)
        self.drain(bob_websocket)
        self.drain(charlie_websocket)

        status, _ = self.json_request(
            "POST",
            f"/api/conversations/{self.general_id}/messages",
            {"content": "General realtime"},
            self.alice_token,
        )
        self.assertEqual(status, 201)
        for websocket in (alice_websocket, bob_websocket, charlie_websocket):
            event = self.receive_type(websocket, "message_created")
            self.assertEqual(event["message"]["content"], "General realtime")

        direct_id = self.create_direct()
        self.json_request(
            "POST",
            f"/api/conversations/{direct_id}/messages",
            {"content": "Private realtime"},
            self.alice_token,
        )
        self.receive_type(alice_websocket, "message_created")
        self.receive_type(bob_websocket, "message_created")
        self.assert_no_event_type(charlie_websocket, "message_created")

        group_id = self.create_group_with_bob()
        self.json_request(
            "POST",
            f"/api/conversations/{group_id}/messages",
            {"content": "Group realtime"},
            self.alice_token,
        )
        self.receive_type(alice_websocket, "message_created")
        self.receive_type(bob_websocket, "message_created")
        self.assert_no_event_type(charlie_websocket, "message_created")

    def test_image_edit_reaction_and_delete_events(self) -> None:
        alice_websocket, _, _ = self.authenticate_websocket(self.alice_token)
        self.drain(alice_websocket)

        status, image_body = self.request(
            "POST",
            f"/api/conversations/{self.general_id}/images",
            PNG_BYTES,
            self.alice_token,
            "image/png",
        )
        self.assertEqual(status, 201)
        image_response = json.loads(image_body.decode("utf-8"))
        image_event = self.receive_type(alice_websocket, "message_created")
        self.assertEqual(image_event["message"]["message_type"], "image")
        self.assertNotIn("image_path", json.dumps(image_event))
        self.assertNotIn(PNG_BYTES.hex(), json.dumps(image_event))

        status, text_response = self.json_request(
            "POST",
            f"/api/conversations/{self.general_id}/messages",
            {"content": "Before edit"},
            self.alice_token,
        )
        self.assertEqual(status, 201)
        text_id = text_response["message"]["id"]
        self.receive_type(alice_websocket, "message_created")

        self.json_request(
            "PATCH",
            f"/api/messages/{text_id}",
            {"content": "After edit"},
            self.alice_token,
        )
        updated_event = self.receive_type(alice_websocket, "message_updated")
        self.assertEqual(updated_event["message"]["content"], "After edit")

        self.json_request(
            "PUT",
            f"/api/messages/{text_id}/reaction",
            {"reaction": "👍"},
            self.bob_token,
        )
        reaction_event = self.receive_type(alice_websocket, "reaction_updated")
        self.assertEqual(reaction_event["reactions"][0]["reaction"], "👍")

        self.json_request(
            "DELETE", f"/api/messages/{text_id}", token=self.alice_token
        )
        deleted_event = self.receive_type(alice_websocket, "message_deleted")
        self.assertEqual(deleted_event["message_id"], text_id)
        self.assertNotIn("content", deleted_event)
        self.assertEqual(
            image_response["message"]["image"], image_event["message"]["image"]
        )

    def test_typing_access_for_general_direct_and_group(self) -> None:
        alice_websocket, _, _ = self.authenticate_websocket(self.alice_token)
        bob_websocket, _, _ = self.authenticate_websocket(self.bob_token)
        charlie_websocket, _, _ = self.authenticate_websocket(self.charlie_token)
        self.drain(alice_websocket)
        self.drain(bob_websocket)
        self.drain(charlie_websocket)

        alice_websocket.send(
            json.dumps({"type": "typing_start", "conversation_id": self.general_id})
        )
        self.receive_type(bob_websocket, "typing_start")
        self.receive_type(charlie_websocket, "typing_start")

        direct_id = self.create_direct()
        alice_websocket.send(
            json.dumps({"type": "typing_stop", "conversation_id": direct_id})
        )
        self.receive_type(bob_websocket, "typing_stop")
        self.assert_no_event_type(charlie_websocket, "typing_stop")

        group_id = self.create_group_with_bob()
        alice_websocket.send(
            json.dumps({"type": "typing_start", "conversation_id": group_id})
        )
        self.receive_type(bob_websocket, "typing_start")
        self.assert_no_event_type(charlie_websocket, "typing_start")
        charlie_websocket.send(
            json.dumps({"type": "typing_start", "conversation_id": group_id})
        )
        error = self.receive_type(charlie_websocket, "error")
        self.assertEqual(error["error"], "Conversation access denied.")

    def test_removed_and_departed_group_members_stop_receiving_events(self) -> None:
        alice_websocket, _, _ = self.authenticate_websocket(self.alice_token)
        bob_websocket, _, _ = self.authenticate_websocket(self.bob_token)
        self.drain(alice_websocket)
        self.drain(bob_websocket)
        group_id = self.create_group_with_bob()

        self.json_request(
            "DELETE",
            f"/api/groups/{group_id}/members",
            {"username": "bob"},
            self.alice_token,
        )
        self.json_request(
            "POST",
            f"/api/conversations/{group_id}/messages",
            {"content": "After removal"},
            self.alice_token,
        )
        self.receive_type(alice_websocket, "message_created")
        self.assert_no_event_type(bob_websocket, "message_created")

        self.json_request(
            "POST",
            f"/api/groups/{group_id}/members",
            {"username": "bob"},
            self.alice_token,
        )
        self.json_request("POST", f"/api/groups/{group_id}/leave", token=self.bob_token)
        alice_websocket.send(
            json.dumps({"type": "typing_start", "conversation_id": group_id})
        )
        self.assert_no_event_type(bob_websocket, "typing_start")

    def test_logout_closes_only_connections_for_matching_session(self) -> None:
        alice_second_token = self.log_in("alice", "alice password")
        alice_first, _, _ = self.authenticate_websocket(self.alice_token)
        alice_second, _, _ = self.authenticate_websocket(alice_second_token)
        bob_websocket, _, _ = self.authenticate_websocket(self.bob_token)
        self.drain(alice_first)
        self.drain(alice_second)
        self.drain(bob_websocket)

        status, _ = self.json_request(
            "POST", "/api/logout", token=self.alice_token
        )
        self.assertEqual(status, 200)
        with self.assertRaises(ConnectionClosed):
            alice_first.recv(timeout=2)

        alice_second.send(
            json.dumps({"type": "typing_start", "conversation_id": self.general_id})
        )
        typing_event = self.receive_type(bob_websocket, "typing_start")
        self.assertEqual(typing_event["user"]["username"], "alice")
        self.assert_no_event_type(bob_websocket, "presence")


if __name__ == "__main__":
    unittest.main()
