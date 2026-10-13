"""Database operations for AirMes group conversations."""

from datetime import datetime, timezone

from backend.database import get_database_connection
from backend.media import remove_image_file


def _get_group_row(connection, group_id: int):
    """Return a group row or raise a clear lookup or type error."""
    conversation_row = connection.execute(
        """
        SELECT id, type, name
        FROM conversations
        WHERE id = ?
        """,
        (group_id,),
    ).fetchone()

    if conversation_row is None:
        raise LookupError("Group not found.")
    if conversation_row["type"] != "group":
        raise ValueError("Conversation is not a group.")

    return conversation_row


def _require_group_owner(connection, group_id: int, user_id: int) -> None:
    """Raise PermissionError unless the user currently owns the group."""
    _get_group_row(connection, group_id)
    owner_row = connection.execute(
        """
        SELECT owner_id
        FROM group_owners
        WHERE conversation_id = ?
        """,
        (group_id,),
    ).fetchone()

    if owner_row is None:
        raise RuntimeError("Group has no owner.")
    if owner_row["owner_id"] != user_id:
        raise PermissionError("Only the group owner may perform this action.")


def _get_user_id(connection, username: str) -> int:
    """Return a username's ID using the current transaction."""
    user_row = connection.execute(
        """
        SELECT id
        FROM users
        WHERE username = ?
        """,
        (username.strip(),),
    ).fetchone()

    if user_row is None:
        raise LookupError("User not found.")

    return int(user_row["id"])


def create_group(owner_id: int, name: str) -> int:
    """Create a named group and return its conversation ID."""
    normalized_name = name.strip()
    if not normalized_name:
        raise ValueError("Group name cannot be empty.")

    connection = get_database_connection()
    try:
        created_at = datetime.now(timezone.utc).isoformat()
        cursor = connection.execute(
            """
            INSERT INTO conversations (type, name, created_at)
            VALUES ('group', ?, ?)
            """,
            (normalized_name, created_at),
        )
        group_id = cursor.lastrowid
        connection.execute(
            """
            INSERT INTO conversation_members (conversation_id, user_id)
            VALUES (?, ?)
            """,
            (group_id, owner_id),
        )
        connection.execute(
            """
            INSERT INTO group_owners (conversation_id, owner_id)
            VALUES (?, ?)
            """,
            (group_id, owner_id),
        )
        connection.commit()
        return int(group_id)
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def add_group_member(
    group_id: int,
    owner_id: int,
    username: str,
) -> bool:
    """Add a user to a group and return whether membership was new."""
    connection = get_database_connection()
    try:
        _require_group_owner(connection, group_id, owner_id)
        user_id = _get_user_id(connection, username)
        cursor = connection.execute(
            """
            INSERT OR IGNORE INTO conversation_members (
                conversation_id,
                user_id
            )
            VALUES (?, ?)
            """,
            (group_id, user_id),
        )
        connection.commit()
        return cursor.rowcount > 0
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def remove_group_member(
    group_id: int,
    owner_id: int,
    username: str,
) -> None:
    """Remove a non-owner member from a group."""
    connection = get_database_connection()
    try:
        _require_group_owner(connection, group_id, owner_id)
        user_id = _get_user_id(connection, username)
        if user_id == owner_id:
            raise ValueError("The group owner cannot remove themselves.")

        cursor = connection.execute(
            """
            DELETE FROM conversation_members
            WHERE conversation_id = ? AND user_id = ?
            """,
            (group_id, user_id),
        )
        if cursor.rowcount == 0:
            raise ValueError("User is not a group member.")
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def rename_group(group_id: int, owner_id: int, new_name: str) -> None:
    """Rename a group when requested by its owner."""
    normalized_name = new_name.strip()
    if not normalized_name:
        raise ValueError("Group name cannot be empty.")

    connection = get_database_connection()
    try:
        _require_group_owner(connection, group_id, owner_id)
        connection.execute(
            """
            UPDATE conversations
            SET name = ?
            WHERE id = ?
            """,
            (normalized_name, group_id),
        )
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def transfer_group_ownership(
    group_id: int,
    owner_id: int,
    new_owner_username: str,
) -> None:
    """Transfer ownership to an existing member without changing membership."""
    connection = get_database_connection()
    try:
        _require_group_owner(connection, group_id, owner_id)
        new_owner_id = _get_user_id(connection, new_owner_username)
        membership_row = connection.execute(
            """
            SELECT 1
            FROM conversation_members
            WHERE conversation_id = ? AND user_id = ?
            """,
            (group_id, new_owner_id),
        ).fetchone()
        if membership_row is None:
            raise ValueError("New owner must already be a group member.")

        connection.execute(
            """
            UPDATE group_owners
            SET owner_id = ?
            WHERE conversation_id = ?
            """,
            (new_owner_id, group_id),
        )
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def leave_group(group_id: int, user_id: int) -> None:
    """Remove a normal member from a group."""
    connection = get_database_connection()
    try:
        _get_group_row(connection, group_id)
        owner_row = connection.execute(
            """
            SELECT owner_id
            FROM group_owners
            WHERE conversation_id = ?
            """,
            (group_id,),
        ).fetchone()
        if owner_row is None:
            raise RuntimeError("Group has no owner.")
        if owner_row["owner_id"] == user_id:
            raise ValueError("Transfer ownership before leaving the group.")

        cursor = connection.execute(
            """
            DELETE FROM conversation_members
            WHERE conversation_id = ? AND user_id = ?
            """,
            (group_id, user_id),
        )
        if cursor.rowcount == 0:
            raise PermissionError("User is not a group member.")
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def delete_group(group_id: int, owner_id: int) -> None:
    """Delete a group, its related rows, and its stored image files."""
    connection = get_database_connection()
    try:
        _require_group_owner(connection, group_id, owner_id)
        image_rows = connection.execute(
            """
            SELECT image_path
            FROM messages
            WHERE conversation_id = ? AND message_type = 'image'
            """,
            (group_id,),
        ).fetchall()
        connection.execute(
            """
            DELETE FROM conversations
            WHERE id = ?
            """,
            (group_id,),
        )
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()

    for image_row in image_rows:
        try:
            remove_image_file(image_row["image_path"])
        except OSError:
            print("Warning: a deleted group's media file could not be removed.")
