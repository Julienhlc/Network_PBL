"""Tests for replies, message editing, deletion, and reactions."""

import tempfile
import unittest
from pathlib import Path

from backend import database
from backend.conversations import (
    create_or_get_direct_conversation,
    list_user_conversations,
)
from backend.groups import add_group_member, create_group
from backend.messages import (
    ALLOWED_REACTIONS,
    create_message,
    delete_message,
    edit_message,
    get_message,
    get_messages,
    remove_message_reaction,
    set_message_reaction,
)
from backend.users import create_user, get_user_by_username


class MessageFeatureTests(unittest.TestCase):
    def setUp(self) -> None:
        tests_directory = Path(__file__).resolve().parent
        self.temporary_directory = tempfile.TemporaryDirectory(dir=tests_directory)
        self.original_database_path = database.DATABASE_PATH
        database.DATABASE_PATH = Path(self.temporary_directory.name) / "test.db"
        database.initialize_database()
        self.alice = create_user("alice", "Alice", "alice password")
        self.bob = create_user("bob", "Bob", "bob password")
        self.charlie = create_user("charlie", "Charlie", "charlie password")
        self.general_id = list_user_conversations(int(self.alice["id"]))[0]["id"]

    def tearDown(self) -> None:
        database.DATABASE_PATH = self.original_database_path
        self.temporary_directory.cleanup()

    def test_reply_appears_in_history_without_recursive_data(self) -> None:
        original = create_message(
            self.general_id,
            int(self.bob["id"]),
            "Are we meeting tomorrow?",
        )
        reply = create_message(
            self.general_id,
            int(self.alice["id"]),
            "Yes!",
            original["id"],
        )

        history = get_messages(self.general_id)

        self.assertEqual(reply["reply_to"]["id"], original["id"])
        self.assertEqual(reply["reply_to"]["sender"]["username"], "bob")
        self.assertEqual(reply["reply_to"]["content"], original["content"])
        self.assertNotIn("reply_to", reply["reply_to"])
        self.assertEqual(history[1]["reply_to"], reply["reply_to"])

    def test_invalid_and_cross_conversation_replies_are_rejected(self) -> None:
        direct, _ = create_or_get_direct_conversation(
            int(self.alice["id"]),
            int(self.bob["id"]),
        )
        direct_message = create_message(
            direct["id"],
            int(self.alice["id"]),
            "Direct message",
        )

        with self.assertRaises(LookupError):
            create_message(
                self.general_id,
                int(self.alice["id"]),
                "Missing reply",
                999,
            )
        with self.assertRaises(ValueError):
            create_message(
                self.general_id,
                int(self.alice["id"]),
                "Cross-conversation reply",
                direct_message["id"],
            )

    def test_deleting_original_preserves_reply_and_clears_reference(self) -> None:
        original = create_message(
            self.general_id,
            int(self.alice["id"]),
            "Original",
        )
        reply = create_message(
            self.general_id,
            int(self.bob["id"]),
            "Reply",
            original["id"],
        )

        delete_message(original["id"], int(self.alice["id"]))

        self.assertIsNone(get_message(original["id"]))
        self.assertIsNone(get_message(reply["id"])["reply_to"])

    def test_sender_edits_message_and_created_timestamp_stays_unchanged(self) -> None:
        message = create_message(
            self.general_id,
            int(self.alice["id"]),
            "First version",
        )

        first_edit = edit_message(
            message["id"],
            int(self.alice["id"]),
            "Second version",
        )
        second_edit = edit_message(
            message["id"],
            int(self.alice["id"]),
            "Third version",
        )

        self.assertEqual(first_edit["created_at"], message["created_at"])
        self.assertEqual(second_edit["created_at"], message["created_at"])
        self.assertIsNotNone(first_edit["edited_at"])
        self.assertNotEqual(second_edit["edited_at"], first_edit["edited_at"])
        self.assertEqual(second_edit["content"], "Third version")

    def test_non_sender_and_empty_edits_are_rejected(self) -> None:
        message = create_message(
            self.general_id,
            int(self.alice["id"]),
            "Original",
        )

        with self.assertRaises(PermissionError):
            edit_message(message["id"], int(self.bob["id"]), "Not allowed")
        with self.assertRaises(ValueError):
            edit_message(message["id"], int(self.alice["id"]), "   ")

    def test_sender_deletes_message_and_non_sender_cannot(self) -> None:
        message = create_message(
            self.general_id,
            int(self.alice["id"]),
            "Delete me",
        )

        with self.assertRaises(PermissionError):
            delete_message(message["id"], int(self.bob["id"]))
        delete_message(message["id"], int(self.alice["id"]))

        self.assertEqual(get_messages(self.general_id), [])

    def test_all_allowed_reactions_replace_one_user_row(self) -> None:
        message = create_message(
            self.general_id,
            int(self.alice["id"]),
            "React to me",
        )

        for reaction in ALLOWED_REACTIONS:
            returned_message = set_message_reaction(
                message["id"],
                int(self.alice["id"]),
                reaction,
            )
            self.assertEqual(returned_message["reactions"][0]["reaction"], reaction)

        connection = database.get_database_connection()
        try:
            reaction_count = connection.execute(
                "SELECT COUNT(*) FROM message_reactions WHERE message_id = ?",
                (message["id"],),
            ).fetchone()[0]
        finally:
            connection.close()

        self.assertEqual(reaction_count, 1)
        self.assertEqual(get_message(message["id"])["reactions"][0]["reaction"], "😢")

    def test_multiple_users_react_and_one_user_removes_reaction(self) -> None:
        message = create_message(
            self.general_id,
            int(self.alice["id"]),
            "Shared reaction",
        )
        set_message_reaction(message["id"], int(self.alice["id"]), "👍")
        set_message_reaction(message["id"], int(self.bob["id"]), "👍")

        reacted_message = get_message(message["id"])
        self.assertEqual(
            {user["username"] for user in reacted_message["reactions"][0]["users"]},
            {"alice", "bob"},
        )

        remove_message_reaction(message["id"], int(self.alice["id"]))
        remove_message_reaction(message["id"], int(self.alice["id"]))
        remaining_users = get_message(message["id"])["reactions"][0]["users"]
        self.assertEqual([user["username"] for user in remaining_users], ["bob"])

    def test_unsupported_reaction_and_private_non_member_are_rejected(self) -> None:
        direct, _ = create_or_get_direct_conversation(
            int(self.alice["id"]),
            int(self.bob["id"]),
        )
        message = create_message(
            direct["id"],
            int(self.alice["id"]),
            "Private",
        )

        with self.assertRaises(ValueError):
            set_message_reaction(message["id"], int(self.alice["id"]), "🔥")
        with self.assertRaises(PermissionError):
            set_message_reaction(message["id"], int(self.charlie["id"]), "👍")

    def test_group_member_can_react_but_non_member_cannot(self) -> None:
        group_id = create_group(int(self.alice["id"]), "Group")
        add_group_member(group_id, int(self.alice["id"]), "bob")
        message = create_message(group_id, int(self.bob["id"]), "Group message")

        set_message_reaction(message["id"], int(self.alice["id"]), "❤️")
        with self.assertRaises(PermissionError):
            set_message_reaction(message["id"], int(self.charlie["id"]), "😂")

    def test_deleting_message_cascades_reactions_without_sensitive_data(self) -> None:
        message = create_message(
            self.general_id,
            int(self.alice["id"]),
            "Temporary",
        )
        reacted_message = set_message_reaction(
            message["id"],
            int(self.bob["id"]),
            "😮",
        )
        stored_bob = get_user_by_username("bob")

        self.assertNotIn("password_hash", str(reacted_message))
        self.assertNotIn(stored_bob["password_hash"], str(reacted_message))
        delete_message(message["id"], int(self.alice["id"]))

        connection = database.get_database_connection()
        try:
            reaction_count = connection.execute(
                "SELECT COUNT(*) FROM message_reactions"
            ).fetchone()[0]
        finally:
            connection.close()

        self.assertEqual(reaction_count, 0)


if __name__ == "__main__":
    unittest.main()
