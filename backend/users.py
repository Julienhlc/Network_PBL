"""Database operations for AirMes users."""

import sqlite3

from backend.database import get_database_connection
from backend.passwords import hash_password


class DuplicateUsernameError(Exception):
    """Raised when a new user has a username that already exists."""


class UserOwnsGroupsError(Exception):
    """Raised when deletion would leave one or more groups ownerless."""


def create_user(
    username: str,
    display_name: str | None,
    password: str,
) -> dict[str, object]:
    """Create a user and return its non-sensitive fields."""
    normalized_username = username.strip()

    if not normalized_username:
        raise ValueError("Username cannot be empty.")
    if not password:
        raise ValueError("Password cannot be empty.")

    password_hash = hash_password(password)
    connection = get_database_connection()

    try:
        cursor = connection.execute(
            """
            INSERT INTO users (username, display_name, password_hash)
            VALUES (?, ?, ?)
            """,
            (normalized_username, display_name, password_hash),
        )
        connection.commit()
    except sqlite3.IntegrityError as error:
        connection.rollback()
        if "UNIQUE constraint failed: users.username" in str(error):
            raise DuplicateUsernameError(
                f"Username '{normalized_username}' already exists."
            ) from error
        raise
    finally:
        connection.close()

    return {
        "id": cursor.lastrowid,
        "username": normalized_username,
        "display_name": display_name,
        "last_seen": None,
    }


def list_users() -> list[dict[str, object]]:
    """Return all users without password hashes or other sensitive data."""
    connection = get_database_connection()

    try:
        rows = connection.execute(
            """
            SELECT id, username, display_name, profile_picture, last_seen
            FROM users
            ORDER BY username
            """
        ).fetchall()
    finally:
        connection.close()

    return [dict(row) for row in rows]


def get_user_by_username(username: str) -> dict[str, object] | None:
    """Return the fields needed to authenticate one username, if it exists."""
    normalized_username = username.strip()
    connection = get_database_connection()

    try:
        row = connection.execute(
            """
            SELECT id, username, display_name, password_hash
            FROM users
            WHERE username = ?
            """,
            (normalized_username,),
        ).fetchone()
    finally:
        connection.close()

    if row is None:
        return None

    return dict(row)


def get_public_user_by_id(user_id: int) -> dict[str, object] | None:
    """Return one user's public fields, if the user exists."""
    connection = get_database_connection()

    try:
        row = connection.execute(
            """
            SELECT id, username, display_name, profile_picture, last_seen
            FROM users
            WHERE id = ?
            """,
            (user_id,),
        ).fetchone()
    finally:
        connection.close()

    if row is None:
        return None

    return dict(row)


def get_profile_picture(user_id: int) -> str | None:
    """Return the stored profile-picture filename of one user, if any."""
    connection = get_database_connection()

    try:
        row = connection.execute(
            """
            SELECT profile_picture
            FROM users
            WHERE id = ?
            """,
            (user_id,),
        ).fetchone()
    finally:
        connection.close()

    if row is None:
        return None

    return row["profile_picture"]


def replace_profile_picture(user_id: int, stored_filename: str | None) -> str | None:
    """Store a new profile picture (or None) and return the previous filename."""
    connection = get_database_connection()

    try:
        row = connection.execute(
            """
            SELECT profile_picture
            FROM users
            WHERE id = ?
            """,
            (user_id,),
        ).fetchone()
        if row is None:
            raise LookupError("User not found.")
        connection.execute(
            """
            UPDATE users
            SET profile_picture = ?
            WHERE id = ?
            """,
            (stored_filename, user_id),
        )
        connection.commit()
    finally:
        connection.close()

    return row["profile_picture"]


def delete_user(username: str) -> bool:
    """Delete a username and return whether a user was deleted."""
    normalized_username = username.strip()
    connection = get_database_connection()

    try:
        user_row = connection.execute(
            """
            SELECT id
            FROM users
            WHERE username = ?
            """,
            (normalized_username,),
        ).fetchone()
        if user_row is None:
            return False

        owned_group = connection.execute(
            """
            SELECT 1
            FROM group_owners
            WHERE owner_id = ?
            LIMIT 1
            """,
            (user_row["id"],),
        ).fetchone()
        if owned_group is not None:
            raise UserOwnsGroupsError(
                "User owns one or more groups and must transfer ownership first."
            )

        cursor = connection.execute(
            """
            DELETE FROM users
            WHERE username = ?
            """,
            (normalized_username,),
        )
        connection.commit()
        user_was_deleted = cursor.rowcount > 0
    finally:
        connection.close()

    return user_was_deleted
