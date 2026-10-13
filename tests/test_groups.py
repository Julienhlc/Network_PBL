"""Tests for persistent group conversations and ownership."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend import database
from backend.admin_cli import run_delete_user_command
from backend.conversations import (
    create_or_get_direct_conversation,
    get_conversation,
    list_user_conversations,
    user_can_access_conversation,
)
from backend.groups import (
    add_group_member,
    create_group,
    delete_group,
    leave_group,
    remove_group_member,
    rename_group,
    transfer_group_ownership,
)
from backend.messages import create_message, get_messages
from backend.users import UserOwnsGroupsError, create_user, delete_user


class GroupTests(unittest.TestCase):
    def setUp(self) -> None:
        tests_directory = Path(__file__).resolve().parent
        self.temporary_directory = tempfile.TemporaryDirectory(dir=tests_directory)
        self.original_database_path = database.DATABASE_PATH
        database.DATABASE_PATH = Path(self.temporary_directory.name) / "test.db"
        database.initialize_database()
        self.alice = create_user("alice", "Alice", "alice password")
        self.bob = create_user("bob", "Bob", "bob password")
        self.charlie = create_user("charlie", "Charlie", "charlie password")

    def tearDown(self) -> None:
        database.DATABASE_PATH = self.original_database_path
        self.temporary_directory.cleanup()

    def create_test_group(self) -> int:
        return create_group(int(self.alice["id"]), "Network Project")

    def test_creator_becomes_owner_and_member(self) -> None:
        group_id = self.create_test_group()
        group = get_conversation(group_id)
        conversation_ids = {
            conversation["id"]
            for conversation in list_user_conversations(int(self.alice["id"]))
        }

        self.assertEqual(group["type"], "group")
        self.assertEqual(group["name"], "Network Project")
        self.assertEqual(group["owner"]["username"], "alice")
        self.assertEqual(
            [participant["username"] for participant in group["participants"]],
            ["alice"],
        )
        self.assertIn(group_id, conversation_ids)

    def test_empty_group_name_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            create_group(int(self.alice["id"]), "   ")

    def test_owner_adds_member_once_and_non_owner_cannot_add(self) -> None:
        group_id = self.create_test_group()

        self.assertTrue(
            add_group_member(group_id, int(self.alice["id"]), "bob")
        )
        self.assertFalse(
            add_group_member(group_id, int(self.alice["id"]), "bob")
        )
        with self.assertRaises(PermissionError):
            add_group_member(group_id, int(self.bob["id"]), "charlie")

        connection = database.get_database_connection()
        try:
            bob_memberships = connection.execute(
                """
                SELECT COUNT(*)
                FROM conversation_members
                WHERE conversation_id = ? AND user_id = ?
                """,
                (group_id, self.bob["id"]),
            ).fetchone()[0]
        finally:
            connection.close()

        self.assertEqual(bob_memberships, 1)

    def test_removing_member_revokes_access_but_preserves_messages(self) -> None:
        group_id = self.create_test_group()
        add_group_member(group_id, int(self.alice["id"]), "bob")
        create_message(group_id, int(self.bob["id"]), "Historical message")

        remove_group_member(group_id, int(self.alice["id"]), "bob")

        self.assertFalse(user_can_access_conversation(int(self.bob["id"]), group_id))
        self.assertEqual(get_messages(group_id)[0]["content"], "Historical message")
        with self.assertRaises(ValueError):
            remove_group_member(group_id, int(self.alice["id"]), "alice")

    def test_only_owner_can_rename_group(self) -> None:
        group_id = self.create_test_group()
        add_group_member(group_id, int(self.alice["id"]), "bob")

        with self.assertRaises(PermissionError):
            rename_group(group_id, int(self.bob["id"]), "Not allowed")
        rename_group(group_id, int(self.alice["id"]), "Renamed")

        self.assertEqual(get_conversation(group_id)["name"], "Renamed")

    def test_ownership_transfer_requires_member_and_keeps_old_owner(self) -> None:
        group_id = self.create_test_group()

        with self.assertRaises(ValueError):
            transfer_group_ownership(group_id, int(self.alice["id"]), "bob")

        add_group_member(group_id, int(self.alice["id"]), "bob")
        transfer_group_ownership(group_id, int(self.alice["id"]), "bob")
        group = get_conversation(group_id)

        self.assertEqual(group["owner"]["username"], "bob")
        self.assertEqual(
            {participant["username"] for participant in group["participants"]},
            {"alice", "bob"},
        )

    def test_member_can_leave_but_owner_cannot(self) -> None:
        group_id = self.create_test_group()
        add_group_member(group_id, int(self.alice["id"]), "bob")

        with self.assertRaises(ValueError):
            leave_group(group_id, int(self.alice["id"]))
        leave_group(group_id, int(self.bob["id"]))

        self.assertFalse(user_can_access_conversation(int(self.bob["id"]), group_id))

    def test_only_owner_can_delete_and_cascades_clean_related_rows(self) -> None:
        group_id = self.create_test_group()
        add_group_member(group_id, int(self.alice["id"]), "bob")
        create_message(group_id, int(self.bob["id"]), "Temporary")

        with self.assertRaises(PermissionError):
            delete_group(group_id, int(self.bob["id"]))
        delete_group(group_id, int(self.alice["id"]))

        connection = database.get_database_connection()
        try:
            related_counts = [
                connection.execute(
                    f"SELECT COUNT(*) FROM {table} WHERE conversation_id = ?",
                    (group_id,),
                ).fetchone()[0]
                for table in ("group_owners", "conversation_members", "messages")
            ]
        finally:
            connection.close()

        self.assertIsNone(get_conversation(group_id))
        self.assertEqual(related_counts, [0, 0, 0])

    def test_deleting_non_owner_preserves_historical_message(self) -> None:
        group_id = self.create_test_group()
        add_group_member(group_id, int(self.alice["id"]), "bob")
        create_message(group_id, int(self.bob["id"]), "Keep this")

        self.assertTrue(delete_user("bob"))
        message = get_messages(group_id)[0]

        self.assertEqual(message["content"], "Keep this")
        self.assertIsNone(message["sender"])

    def test_owner_deletion_is_blocked_until_transfer(self) -> None:
        group_id = self.create_test_group()
        add_group_member(group_id, int(self.alice["id"]), "bob")

        with self.assertRaises(UserOwnsGroupsError):
            delete_user("alice")
        with patch("builtins.print") as mocked_print:
            self.assertEqual(run_delete_user_command("alice"), 1)
            self.assertIn("must transfer ownership", mocked_print.call_args.args[0])

        transfer_group_ownership(group_id, int(self.alice["id"]), "bob")
        self.assertTrue(delete_user("alice"))
        self.assertEqual(get_conversation(group_id)["owner"]["username"], "bob")

    def test_group_operations_reject_general_and_direct_conversations(self) -> None:
        general_id = list_user_conversations(int(self.alice["id"]))[0]["id"]
        direct, _ = create_or_get_direct_conversation(
            int(self.alice["id"]),
            int(self.bob["id"]),
        )

        for conversation_id in (general_id, direct["id"]):
            with self.subTest(conversation_id=conversation_id):
                with self.assertRaises(ValueError):
                    rename_group(
                        conversation_id,
                        int(self.alice["id"]),
                        "Invalid",
                    )


if __name__ == "__main__":
    unittest.main()
