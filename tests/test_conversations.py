"""Tests for persistent conversations and messages."""

import tempfile
import unittest
from pathlib import Path

from backend import database
from backend.conversations import (
    create_or_get_direct_conversation,
    list_user_conversations,
)
from backend.messages import create_message, get_messages
from backend.users import create_user, delete_user


class ConversationTests(unittest.TestCase):
    def setUp(self) -> None:
        tests_directory = Path(__file__).resolve().parent
        self.temporary_directory = tempfile.TemporaryDirectory(dir=tests_directory)
        self.original_database_path = database.DATABASE_PATH
        database.DATABASE_PATH = Path(self.temporary_directory.name) / "test.db"
        database.initialize_database()
        self.xavier = create_user("xavier", "Xavier", "xavier password")
        self.bob = create_user("bob", "Bob", "bob password")
        self.charlie = create_user("charlie", "Charlie", "charlie password")

    def tearDown(self) -> None:
        database.DATABASE_PATH = self.original_database_path
        self.temporary_directory.cleanup()

    def test_initialization_creates_exactly_one_general_conversation(self) -> None:
        database.initialize_database()

        connection = database.get_database_connection()
        try:
            general_count = connection.execute(
                "SELECT COUNT(*) FROM conversations WHERE type = 'general'"
            ).fetchone()[0]
            member_count = connection.execute(
                "SELECT COUNT(*) FROM conversation_members"
            ).fetchone()[0]
        finally:
            connection.close()

        self.assertEqual(general_count, 1)
        self.assertEqual(member_count, 0)

    def test_every_user_can_list_general(self) -> None:
        for user in (self.xavier, self.bob, self.charlie):
            with self.subTest(username=user["username"]):
                conversations = list_user_conversations(int(user["id"]))
                self.assertEqual(conversations[0]["type"], "general")
                self.assertEqual(conversations[0]["name"], "General")

    def test_direct_conversation_is_visible_only_to_its_members(self) -> None:
        direct_conversation, was_created = create_or_get_direct_conversation(
            int(self.xavier["id"]),
            int(self.bob["id"]),
        )

        xavier_ids = {
            conversation["id"]
            for conversation in list_user_conversations(int(self.xavier["id"]))
        }
        bob_ids = {
            conversation["id"]
            for conversation in list_user_conversations(int(self.bob["id"]))
        }
        charlie_ids = {
            conversation["id"]
            for conversation in list_user_conversations(int(self.charlie["id"]))
        }

        self.assertTrue(was_created)
        self.assertIn(direct_conversation["id"], xavier_ids)
        self.assertIn(direct_conversation["id"], bob_ids)
        self.assertNotIn(direct_conversation["id"], charlie_ids)

    def test_messages_are_persistent_and_ordered_oldest_first(self) -> None:
        general_conversation = list_user_conversations(int(self.xavier["id"]))[0]
        create_message(
            general_conversation["id"],
            int(self.xavier["id"]),
            "First",
        )
        create_message(
            general_conversation["id"],
            int(self.bob["id"]),
            "Second",
        )

        database.initialize_database()
        messages = get_messages(general_conversation["id"])

        self.assertEqual(
            [message["content"] for message in messages],
            ["First", "Second"],
        )
        self.assertTrue(messages[0]["created_at"].endswith("+00:00"))

    def test_deleting_sender_preserves_message_with_null_sender(self) -> None:
        general_conversation = list_user_conversations(int(self.xavier["id"]))[0]
        create_message(
            general_conversation["id"],
            int(self.bob["id"]),
            "Remember this",
        )

        self.assertTrue(delete_user("bob"))
        messages = get_messages(general_conversation["id"])

        self.assertEqual(messages[0]["content"], "Remember this")
        self.assertIsNone(messages[0]["sender"])

    def test_foreign_keys_are_enabled_for_every_connection(self) -> None:
        connection = database.get_database_connection()
        try:
            foreign_keys_enabled = connection.execute(
                "PRAGMA foreign_keys"
            ).fetchone()[0]
        finally:
            connection.close()

        self.assertEqual(foreign_keys_enabled, 1)


if __name__ == "__main__":
    unittest.main()
