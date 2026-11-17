"""Integration tests for the AirMes HTTP API."""

import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path

from backend import database, login_limiter
from backend.http_server import create_http_server
from backend.sessions import delete_session
from backend.users import create_user, get_user_by_username


class HttpServerTests(unittest.TestCase):
    def setUp(self) -> None:
        tests_directory = Path(__file__).resolve().parent
        self.temporary_directory = tempfile.TemporaryDirectory(dir=tests_directory)
        self.original_database_path = database.DATABASE_PATH
        database.DATABASE_PATH = Path(self.temporary_directory.name) / "test.db"
        database.initialize_database()
        create_user("xavier", "Xavier", "correct password")
        login_limiter.reset_login_failures()

        self.http_server = create_http_server("127.0.0.1", 0)
        self.server_thread = threading.Thread(
            target=self.http_server.serve_forever,
            daemon=True,
        )
        self.server_thread.start()
        self.server_port = self.http_server.server_address[1]
        self.created_session_tokens: list[str] = []

    def tearDown(self) -> None:
        self.http_server.shutdown()
        self.http_server.server_close()
        self.server_thread.join()
        for session_token in self.created_session_tokens:
            delete_session(session_token)
        database.DATABASE_PATH = self.original_database_path
        self.temporary_directory.cleanup()

    def send_request(
        self,
        method: str,
        path: str,
        json_data: object | None = None,
        raw_body: str | None = None,
        session_token: str | None = None,
    ) -> tuple[int, str, object]:
        """Send one request to the test server and parse its JSON response."""
        headers = {}
        request_body = raw_body

        if json_data is not None:
            request_body = json.dumps(json_data)
        if request_body is not None:
            headers["Content-Type"] = "application/json"
        if session_token is not None:
            headers["Authorization"] = f"Bearer {session_token}"

        connection = http.client.HTTPConnection(
            "127.0.0.1",
            self.server_port,
            timeout=5,
        )
        try:
            connection.request(method, path, body=request_body, headers=headers)
            response = connection.getresponse()
            response_body = response.read()
        finally:
            connection.close()

        self.assertEqual(response.getheader("Content-Type"), "application/json")
        self.assertEqual(
            int(response.getheader("Content-Length")),
            len(response_body),
        )
        response_text = response_body.decode("utf-8")
        return response.status, response_text, json.loads(response_text)

    def log_in(
        self,
        username: str = "xavier",
        password: str = "correct password",
    ) -> str:
        """Log in one test user and return the new session token."""
        status, _, response_data = self.send_request(
            "POST",
            "/api/login",
            {"username": username, "password": password},
        )
        self.assertEqual(status, 200)

        session_token = response_data["token"]
        self.created_session_tokens.append(session_token)
        return session_token

    def test_health_endpoint_returns_ok(self) -> None:
        status, _, response_data = self.send_request("GET", "/api/health")

        self.assertEqual(status, 200)
        self.assertEqual(response_data, {"status": "ok"})

    def test_successful_login(self) -> None:
        session_token = self.log_in()

        self.assertIsInstance(session_token, str)
        self.assertTrue(session_token)

    def test_separate_logins_create_different_tokens(self) -> None:
        first_token = self.log_in()
        second_token = self.log_in()

        self.assertNotEqual(first_token, second_token)

    def test_incorrect_password_returns_unauthorized(self) -> None:
        status, _, response_data = self.send_request(
            "POST",
            "/api/login",
            {"username": "xavier", "password": "incorrect password"},
        )

        self.assertEqual(status, 401)
        self.assertEqual(response_data["error"], "Invalid username or password")

    def test_unknown_username_returns_unauthorized(self) -> None:
        status, _, response_data = self.send_request(
            "POST",
            "/api/login",
            {"username": "missing", "password": "correct password"},
        )

        self.assertEqual(status, 401)
        self.assertEqual(response_data["error"], "Invalid username or password")

    def test_missing_login_fields_return_bad_request(self) -> None:
        incomplete_requests = [
            {},
            {"username": "xavier"},
            {"password": "correct password"},
        ]

        for request_data in incomplete_requests:
            with self.subTest(request_data=request_data):
                status, _, response_data = self.send_request(
                    "POST",
                    "/api/login",
                    request_data,
                )
                self.assertEqual(status, 400)
                self.assertFalse(response_data["success"])

    def test_malformed_json_returns_bad_request(self) -> None:
        status, _, response_data = self.send_request(
            "POST",
            "/api/login",
            raw_body="{malformed JSON",
        )

        self.assertEqual(status, 400)
        self.assertFalse(response_data["success"])

    def test_list_users_requires_authentication(self) -> None:
        status, _, response_data = self.send_request("GET", "/api/users")

        self.assertEqual(status, 401)
        self.assertFalse(response_data["success"])

    def test_list_users_rejects_an_invalid_token(self) -> None:
        status, _, response_data = self.send_request(
            "GET",
            "/api/users",
            session_token="invalid-token",
        )

        self.assertEqual(status, 401)
        self.assertFalse(response_data["success"])

    def test_list_users_returns_non_sensitive_fields_with_valid_token(self) -> None:
        session_token = self.log_in()
        status, response_text, response_data = self.send_request(
            "GET",
            "/api/users",
            session_token=session_token,
        )

        self.assertEqual(status, 200)
        self.assertEqual(response_data["users"][0]["username"], "xavier")
        self.assertNotIn("password_hash", response_data["users"][0])

        stored_user = get_user_by_username("xavier")
        self.assertNotIn(stored_user["password_hash"], response_text)
        self.assertNotIn("correct password", response_text)

    def test_me_returns_the_authenticated_user(self) -> None:
        session_token = self.log_in()

        status, _, response_data = self.send_request(
            "GET",
            "/api/me",
            session_token=session_token,
        )

        self.assertEqual(status, 200)
        self.assertEqual(
            response_data["user"],
            {
                "id": 1,
                "username": "xavier",
                "display_name": "Xavier",
                "profile_picture": None,
                "last_seen": None,
            },
        )

    def test_logout_invalidates_the_session_token(self) -> None:
        session_token = self.log_in()

        logout_status, _, logout_data = self.send_request(
            "POST",
            "/api/logout",
            session_token=session_token,
        )
        users_status, _, _ = self.send_request(
            "GET",
            "/api/users",
            session_token=session_token,
        )

        self.assertEqual(logout_status, 200)
        self.assertEqual(logout_data, {"success": True})
        self.assertEqual(users_status, 401)

    def test_session_tokens_are_not_stored_in_sqlite(self) -> None:
        session_token = self.log_in()

        connection = database.get_database_connection()
        try:
            table_names = [
                row["name"]
                for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'"
                ).fetchall()
            ]
            user_rows = [
                tuple(row)
                for row in connection.execute("SELECT * FROM users").fetchall()
            ]
        finally:
            connection.close()

        self.assertEqual(
            set(table_names),
            {
                "users",
                "conversations",
                "conversation_members",
                "messages",
                "group_owners",
                "message_reactions",
            },
        )
        self.assertNotIn(session_token, str(user_rows))

    def test_conversation_endpoints_require_authentication(self) -> None:
        requests = [
            ("GET", "/api/conversations", None),
            ("POST", "/api/conversations/direct", {"username": "xavier"}),
            ("GET", "/api/conversations/1/messages", None),
            ("POST", "/api/conversations/1/messages", {"content": "Hello"}),
        ]

        for method, path, request_data in requests:
            with self.subTest(method=method, path=path):
                status, _, _ = self.send_request(method, path, request_data)
                self.assertEqual(status, 401)

    def test_general_conversation_is_listed_and_stores_messages(self) -> None:
        session_token = self.log_in()

        list_status, _, list_data = self.send_request(
            "GET",
            "/api/conversations",
            session_token=session_token,
        )
        general_conversation = list_data["conversations"][0]
        send_status, _, send_data = self.send_request(
            "POST",
            f"/api/conversations/{general_conversation['id']}/messages",
            {"content": "Hello, General", "sender_id": 999},
            session_token=session_token,
        )
        history_status, _, history_data = self.send_request(
            "GET",
            f"/api/conversations/{general_conversation['id']}/messages",
            session_token=session_token,
        )

        self.assertEqual(list_status, 200)
        self.assertEqual(general_conversation["type"], "general")
        self.assertEqual(general_conversation["name"], "General")
        self.assertEqual(send_status, 201)
        self.assertEqual(send_data["message"]["sender"]["username"], "xavier")
        self.assertEqual(history_status, 200)
        self.assertEqual(
            [message["content"] for message in history_data["messages"]],
            ["Hello, General"],
        )

    def test_empty_message_is_rejected(self) -> None:
        session_token = self.log_in()

        status, _, response_data = self.send_request(
            "POST",
            "/api/conversations/1/messages",
            {"content": "   "},
            session_token=session_token,
        )

        self.assertEqual(status, 400)
        self.assertEqual(response_data["error"], "Message content cannot be empty.")

    def test_direct_conversation_is_created_once_for_the_same_pair(self) -> None:
        create_user("bob", "Bob", "bob password")
        session_token = self.log_in()

        first_status, _, first_data = self.send_request(
            "POST",
            "/api/conversations/direct",
            {"username": "bob"},
            session_token=session_token,
        )
        second_status, _, second_data = self.send_request(
            "POST",
            "/api/conversations/direct",
            {"username": "bob"},
            session_token=session_token,
        )

        self.assertEqual(first_status, 201)
        self.assertEqual(second_status, 200)
        self.assertEqual(
            first_data["conversation"]["id"],
            second_data["conversation"]["id"],
        )
        participant_usernames = {
            participant["username"]
            for participant in first_data["conversation"]["participants"]
        }
        self.assertEqual(participant_usernames, {"xavier", "bob"})

    def test_direct_conversation_rejects_self_and_unknown_user(self) -> None:
        session_token = self.log_in()

        self_status, _, _ = self.send_request(
            "POST",
            "/api/conversations/direct",
            {"username": "xavier"},
            session_token=session_token,
        )
        missing_status, _, _ = self.send_request(
            "POST",
            "/api/conversations/direct",
            {"username": "missing"},
            session_token=session_token,
        )

        self.assertEqual(self_status, 400)
        self.assertEqual(missing_status, 404)

    def test_non_member_cannot_read_or_send_direct_messages(self) -> None:
        create_user("bob", "Bob", "bob password")
        create_user("charlie", "Charlie", "charlie password")
        xavier_token = self.log_in()
        charlie_token = self.log_in("charlie", "charlie password")
        _, _, direct_data = self.send_request(
            "POST",
            "/api/conversations/direct",
            {"username": "bob"},
            session_token=xavier_token,
        )
        conversation_id = direct_data["conversation"]["id"]

        read_status, _, _ = self.send_request(
            "GET",
            f"/api/conversations/{conversation_id}/messages",
            session_token=charlie_token,
        )
        send_status, _, _ = self.send_request(
            "POST",
            f"/api/conversations/{conversation_id}/messages",
            {"content": "Not allowed"},
            session_token=charlie_token,
        )

        self.assertEqual(read_status, 403)
        self.assertEqual(send_status, 403)

    def test_direct_conversation_members_can_send_and_read_messages(self) -> None:
        create_user("bob", "Bob", "bob password")
        xavier_token = self.log_in()
        bob_token = self.log_in("bob", "bob password")
        _, _, direct_data = self.send_request(
            "POST",
            "/api/conversations/direct",
            {"username": "bob"},
            session_token=xavier_token,
        )
        conversation_id = direct_data["conversation"]["id"]

        first_status, _, _ = self.send_request(
            "POST",
            f"/api/conversations/{conversation_id}/messages",
            {"content": "Hello Bob"},
            session_token=xavier_token,
        )
        second_status, _, _ = self.send_request(
            "POST",
            f"/api/conversations/{conversation_id}/messages",
            {"content": "Hello Xavier"},
            session_token=bob_token,
        )
        history_status, _, history_data = self.send_request(
            "GET",
            f"/api/conversations/{conversation_id}/messages",
            session_token=bob_token,
        )

        self.assertEqual(first_status, 201)
        self.assertEqual(second_status, 201)
        self.assertEqual(history_status, 200)
        self.assertEqual(
            [message["content"] for message in history_data["messages"]],
            ["Hello Bob", "Hello Xavier"],
        )
        self.assertEqual(
            [message["sender"]["username"] for message in history_data["messages"]],
            ["xavier", "bob"],
        )

    def test_unknown_conversation_returns_not_found(self) -> None:
        session_token = self.log_in()

        read_status, _, _ = self.send_request(
            "GET",
            "/api/conversations/999/messages",
            session_token=session_token,
        )
        send_status, _, _ = self.send_request(
            "POST",
            "/api/conversations/999/messages",
            {"content": "Hello"},
            session_token=session_token,
        )

        self.assertEqual(read_status, 404)
        self.assertEqual(send_status, 404)

    def test_group_members_can_message_and_non_members_cannot(self) -> None:
        create_user("bob", "Bob", "bob password")
        create_user("charlie", "Charlie", "charlie password")
        xavier_token = self.log_in()
        bob_token = self.log_in("bob", "bob password")
        charlie_token = self.log_in("charlie", "charlie password")

        create_status, _, create_data = self.send_request(
            "POST",
            "/api/groups",
            {"name": "Network Project"},
            session_token=xavier_token,
        )
        group_id = create_data["group"]["id"]
        add_status, _, _ = self.send_request(
            "POST",
            f"/api/groups/{group_id}/members",
            {"username": "bob"},
            session_token=xavier_token,
        )
        send_status, _, _ = self.send_request(
            "POST",
            f"/api/conversations/{group_id}/messages",
            {"content": "Group hello"},
            session_token=bob_token,
        )
        history_status, _, history_data = self.send_request(
            "GET",
            f"/api/conversations/{group_id}/messages",
            session_token=xavier_token,
        )
        outsider_status, _, _ = self.send_request(
            "GET",
            f"/api/conversations/{group_id}/messages",
            session_token=charlie_token,
        )
        non_owner_add_status, _, _ = self.send_request(
            "POST",
            f"/api/groups/{group_id}/members",
            {"username": "charlie"},
            session_token=bob_token,
        )
        unknown_user_status, _, _ = self.send_request(
            "POST",
            f"/api/groups/{group_id}/members",
            {"username": "missing"},
            session_token=xavier_token,
        )
        remove_status, _, _ = self.send_request(
            "DELETE",
            f"/api/groups/{group_id}/members",
            {"username": "bob"},
            session_token=xavier_token,
        )
        removed_member_status, _, _ = self.send_request(
            "GET",
            f"/api/conversations/{group_id}/messages",
            session_token=bob_token,
        )

        self.assertEqual(create_status, 201)
        self.assertEqual(add_status, 200)
        self.assertEqual(send_status, 201)
        self.assertEqual(history_status, 200)
        self.assertEqual(history_data["messages"][0]["content"], "Group hello")
        self.assertEqual(outsider_status, 403)
        self.assertEqual(non_owner_add_status, 403)
        self.assertEqual(unknown_user_status, 404)
        self.assertEqual(remove_status, 200)
        self.assertEqual(removed_member_status, 403)

    def test_group_owner_actions_and_leave_routes(self) -> None:
        create_user("bob", "Bob", "bob password")
        xavier_token = self.log_in()
        bob_token = self.log_in("bob", "bob password")
        _, _, create_data = self.send_request(
            "POST",
            "/api/groups",
            {"name": "Original"},
            session_token=xavier_token,
        )
        group_id = create_data["group"]["id"]
        self.send_request(
            "POST",
            f"/api/groups/{group_id}/members",
            {"username": "bob"},
            session_token=xavier_token,
        )

        forbidden_status, _, _ = self.send_request(
            "POST",
            f"/api/groups/{group_id}/name",
            {"name": "Not allowed"},
            session_token=bob_token,
        )
        rename_status, _, rename_data = self.send_request(
            "POST",
            f"/api/groups/{group_id}/name",
            {"name": "Renamed"},
            session_token=xavier_token,
        )
        transfer_status, _, transfer_data = self.send_request(
            "POST",
            f"/api/groups/{group_id}/owner",
            {"username": "bob"},
            session_token=xavier_token,
        )
        leave_status, _, _ = self.send_request(
            "POST",
            f"/api/groups/{group_id}/leave",
            session_token=xavier_token,
        )
        owner_leave_status, _, _ = self.send_request(
            "POST",
            f"/api/groups/{group_id}/leave",
            session_token=bob_token,
        )
        delete_status, _, _ = self.send_request(
            "DELETE",
            f"/api/groups/{group_id}",
            session_token=bob_token,
        )

        self.assertEqual(forbidden_status, 403)
        self.assertEqual(rename_status, 200)
        self.assertEqual(rename_data["group"]["name"], "Renamed")
        self.assertEqual(transfer_status, 200)
        self.assertEqual(transfer_data["group"]["owner"]["username"], "bob")
        self.assertEqual(leave_status, 200)
        self.assertEqual(owner_leave_status, 400)
        self.assertEqual(delete_status, 200)

    def test_reply_edit_delete_and_reaction_endpoints(self) -> None:
        create_user("bob", "Bob", "bob password")
        xavier_token = self.log_in()
        bob_token = self.log_in("bob", "bob password")

        _, _, conversations = self.send_request(
            "GET",
            "/api/conversations",
            session_token=xavier_token,
        )
        general_id = conversations["conversations"][0]["id"]
        _, _, original_data = self.send_request(
            "POST",
            f"/api/conversations/{general_id}/messages",
            {"content": "Original"},
            session_token=xavier_token,
        )
        original_id = original_data["message"]["id"]
        reply_status, _, reply_data = self.send_request(
            "POST",
            f"/api/conversations/{general_id}/messages",
            {"content": "Reply", "reply_to_id": original_id},
            session_token=bob_token,
        )
        reply_id = reply_data["message"]["id"]

        forbidden_edit, _, _ = self.send_request(
            "PATCH",
            f"/api/messages/{original_id}",
            {"content": "Not Bob's message"},
            session_token=bob_token,
        )
        edit_status, _, edit_data = self.send_request(
            "PATCH",
            f"/api/messages/{original_id}",
            {"content": "Corrected"},
            session_token=xavier_token,
        )
        first_reaction, _, _ = self.send_request(
            "PUT",
            f"/api/messages/{original_id}/reaction",
            {"reaction": "👍"},
            session_token=xavier_token,
        )
        second_reaction, _, reaction_data = self.send_request(
            "PUT",
            f"/api/messages/{original_id}/reaction",
            {"reaction": "❤️"},
            session_token=bob_token,
        )
        replace_reaction, _, replace_data = self.send_request(
            "PUT",
            f"/api/messages/{original_id}/reaction",
            {"reaction": "😂"},
            session_token=xavier_token,
        )
        remove_reaction, _, remove_data = self.send_request(
            "DELETE",
            f"/api/messages/{original_id}/reaction",
            session_token=bob_token,
        )
        delete_status, _, _ = self.send_request(
            "DELETE",
            f"/api/messages/{original_id}",
            session_token=xavier_token,
        )
        _, _, history_data = self.send_request(
            "GET",
            f"/api/conversations/{general_id}/messages",
            session_token=bob_token,
        )

        self.assertEqual(reply_status, 201)
        self.assertEqual(reply_data["message"]["reply_to"]["id"], original_id)
        self.assertEqual(forbidden_edit, 403)
        self.assertEqual(edit_status, 200)
        self.assertEqual(edit_data["message"]["content"], "Corrected")
        self.assertIsNotNone(edit_data["message"]["edited_at"])
        self.assertEqual(first_reaction, 200)
        self.assertEqual(second_reaction, 200)
        self.assertEqual(len(reaction_data["message"]["reactions"]), 2)
        self.assertEqual(replace_reaction, 200)
        self.assertEqual(
            {item["reaction"] for item in replace_data["message"]["reactions"]},
            {"😂", "❤️"},
        )
        self.assertEqual(remove_reaction, 200)
        self.assertEqual(
            [item["reaction"] for item in remove_data["message"]["reactions"]],
            ["😂"],
        )
        self.assertEqual(delete_status, 200)
        self.assertEqual([item["id"] for item in history_data["messages"]], [reply_id])
        self.assertIsNone(history_data["messages"][0]["reply_to"])

    def test_cross_conversation_and_missing_replies_are_rejected(self) -> None:
        create_user("bob", "Bob", "bob password")
        xavier_token = self.log_in()
        _, _, conversation_data = self.send_request(
            "GET",
            "/api/conversations",
            session_token=xavier_token,
        )
        general_id = conversation_data["conversations"][0]["id"]
        _, _, direct_data = self.send_request(
            "POST",
            "/api/conversations/direct",
            {"username": "bob"},
            session_token=xavier_token,
        )
        direct_id = direct_data["conversation"]["id"]
        _, _, direct_message = self.send_request(
            "POST",
            f"/api/conversations/{direct_id}/messages",
            {"content": "Direct"},
            session_token=xavier_token,
        )

        cross_status, _, _ = self.send_request(
            "POST",
            f"/api/conversations/{general_id}/messages",
            {"content": "Invalid", "reply_to_id": direct_message["message"]["id"]},
            session_token=xavier_token,
        )
        missing_status, _, _ = self.send_request(
            "POST",
            f"/api/conversations/{general_id}/messages",
            {"content": "Missing", "reply_to_id": 999},
            session_token=xavier_token,
        )

        self.assertEqual(cross_status, 400)
        self.assertEqual(missing_status, 404)

    def test_message_mutation_endpoints_require_authentication(self) -> None:
        requests = [
            ("PATCH", "/api/messages/1", {"content": "Edit"}),
            ("DELETE", "/api/messages/1", None),
            ("PUT", "/api/messages/1/reaction", {"reaction": "👍"}),
            ("DELETE", "/api/messages/1/reaction", None),
        ]

        for method, path, request_data in requests:
            with self.subTest(method=method, path=path):
                status, _, _ = self.send_request(method, path, request_data)
                self.assertEqual(status, 401)

    def test_unknown_route_returns_not_found(self) -> None:
        status, _, response_data = self.send_request("GET", "/api/missing")

        self.assertEqual(status, 404)
        self.assertEqual(response_data, {"error": "Not found"})

    def test_malformed_resource_ids_return_clean_not_found_errors(self) -> None:
        for path in (
            "/api/conversations/not-a-number/messages",
            "/api/messages/not-a-number/image",
            "/api/groups/not-a-number",
        ):
            with self.subTest(path=path):
                status, response_text, response_data = self.send_request("GET", path)
                self.assertEqual(status, 404)
                self.assertEqual(response_data, {"error": "Not found"})
                self.assertNotIn("Traceback", response_text)

    def test_known_route_with_wrong_method_is_rejected(self) -> None:
        status, _, response_data = self.send_request("GET", "/api/login")

        self.assertEqual(status, 405)
        self.assertEqual(response_data, {"error": "Method not allowed"})


if __name__ == "__main__":
    unittest.main()
