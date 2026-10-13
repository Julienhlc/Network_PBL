"""Tests for AirMes user database operations."""

import sqlite3
import tempfile
import unittest
from pathlib import Path

from backend import database
from backend.passwords import verify_password
from backend.users import (
    DuplicateUsernameError,
    create_user,
    delete_user,
    list_users,
)


class UserTests(unittest.TestCase):
    def setUp(self) -> None:
        tests_directory = Path(__file__).resolve().parent
        self.temporary_directory = tempfile.TemporaryDirectory(dir=tests_directory)
        self.original_database_path = database.DATABASE_PATH
        database.DATABASE_PATH = Path(self.temporary_directory.name) / "test.db"
        database.initialize_database()

    def tearDown(self) -> None:
        database.DATABASE_PATH = self.original_database_path
        self.temporary_directory.cleanup()

    def test_create_user_stores_a_hash_instead_of_plaintext(self) -> None:
        create_user("alice", "Alice", "plain password")

        connection = sqlite3.connect(database.DATABASE_PATH)
        try:
            stored_password_hash = connection.execute(
                "SELECT password_hash FROM users WHERE username = ?",
                ("alice",),
            ).fetchone()[0]
        finally:
            connection.close()

        self.assertNotEqual(stored_password_hash, "plain password")
        self.assertTrue(verify_password("plain password", stored_password_hash))

    def test_duplicate_username_is_rejected(self) -> None:
        create_user("alice", "Alice", "first password")

        with self.assertRaises(DuplicateUsernameError):
            create_user("alice", "Another Alice", "second password")

    def test_empty_username_and_password_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            create_user("   ", "No Username", "password")

        with self.assertRaises(ValueError):
            create_user("alice", "Alice", "")

    def test_list_users_does_not_expose_password_hashes(self) -> None:
        create_user("alice", "Alice", "password")

        users = list_users()

        self.assertEqual(len(users), 1)
        self.assertEqual(users[0]["username"], "alice")
        self.assertNotIn("password_hash", users[0])

    def test_delete_existing_and_missing_users(self) -> None:
        create_user("alice", "Alice", "password")

        self.assertTrue(delete_user("alice"))
        self.assertFalse(delete_user("alice"))
        self.assertEqual(list_users(), [])


if __name__ == "__main__":
    unittest.main()
