"""Database operations for persistent AirMes text and image messages."""

from datetime import datetime, timezone

from backend.conversations import user_can_access_conversation
from backend.database import get_database_connection
from backend.media import remove_image_file


ALLOWED_REACTIONS = ("👍", "❤️", "😂", "😮", "😢")


def _public_sender_from_row(row) -> dict | None:
    """Build public sender fields from a selected message row."""
    sender_id = row["sender_id"]
    if sender_id is None:
        return None

    return {
        "id": sender_id,
        "username": row["sender_username"],
        "display_name": row["sender_display_name"],
    }


def _get_reply_summary(connection, reply_to_id: int | None) -> dict | None:
    """Return a small, non-recursive summary of the replied-to message."""
    if reply_to_id is None:
        return None

    row = connection.execute(
        """
        SELECT
            messages.id,
            messages.message_type,
            messages.content,
            messages.image_filename,
            messages.image_content_type,
            users.id AS reply_sender_id,
            users.username AS reply_sender_username,
            users.display_name AS reply_sender_display_name
        FROM messages
        LEFT JOIN users ON users.id = messages.sender_id
        WHERE messages.id = ?
        """,
        (reply_to_id,),
    ).fetchone()
    if row is None:
        return None

    return {
        "id": row["id"],
        "sender": (
            {
                "id": row["reply_sender_id"],
                "username": row["reply_sender_username"],
                "display_name": row["reply_sender_display_name"],
            }
            if row["reply_sender_id"] is not None
            else None
        ),
        "message_type": row["message_type"],
        "content": row["content"],
        "image": _public_image_from_row(row),
    }


def _public_image_from_row(row) -> dict | None:
    """Build public image metadata without exposing its stored path."""
    if row["message_type"] != "image":
        return None
    return {
        "filename": row["image_filename"],
        "content_type": row["image_content_type"],
        "url": f"/api/messages/{row['id']}/image",
    }


def _get_message_reactions(connection, message_id: int) -> list[dict]:
    """Return reactions grouped by emoji with public reacting users."""
    rows = connection.execute(
        """
        SELECT
            message_reactions.reaction,
            users.id,
            users.username,
            users.display_name
        FROM message_reactions
        JOIN users ON users.id = message_reactions.user_id
        WHERE message_reactions.message_id = ?
        ORDER BY users.id
        """,
        (message_id,),
    ).fetchall()

    reactions = []
    for allowed_reaction in ALLOWED_REACTIONS:
        users = [
            {
                "id": row["id"],
                "username": row["username"],
                "display_name": row["display_name"],
            }
            for row in rows
            if row["reaction"] == allowed_reaction
        ]
        if users:
            reactions.append({"reaction": allowed_reaction, "users": users})

    return reactions


def _message_from_row(connection, row) -> dict:
    """Build one public message dictionary from a joined database row."""
    return {
        "id": row["id"],
        "conversation_id": row["conversation_id"],
        "message_type": row["message_type"],
        "sender": _public_sender_from_row(row),
        "content": row["content"],
        "image": _public_image_from_row(row),
        "created_at": row["created_at"],
        "edited_at": row["edited_at"],
        "reply_to": _get_reply_summary(connection, row["reply_to_id"]),
        "reactions": _get_message_reactions(connection, row["id"]),
    }


def _select_message(connection, message_id: int):
    """Select one message with public sender information."""
    return connection.execute(
        """
        SELECT
            messages.id,
            messages.conversation_id,
            messages.message_type,
            messages.content,
            messages.image_path,
            messages.image_filename,
            messages.image_content_type,
            messages.created_at,
            messages.edited_at,
            messages.reply_to_id,
            users.id AS sender_id,
            users.username AS sender_username,
            users.display_name AS sender_display_name
        FROM messages
        LEFT JOIN users ON users.id = messages.sender_id
        WHERE messages.id = ?
        """,
        (message_id,),
    ).fetchone()


def get_message(message_id: int) -> dict | None:
    """Return one public message if it exists."""
    connection = get_database_connection()
    try:
        row = _select_message(connection, message_id)
        if row is None:
            return None
        return _message_from_row(connection, row)
    finally:
        connection.close()


def create_message(
    conversation_id: int,
    sender_id: int,
    content: str,
    reply_to_id: int | None = None,
) -> dict:
    """Store and return one non-empty text message, optionally as a reply."""
    if not content.strip():
        raise ValueError("Message content cannot be empty.")

    connection = get_database_connection()
    try:
        if reply_to_id is not None:
            reply_row = connection.execute(
                """
                SELECT conversation_id
                FROM messages
                WHERE id = ?
                """,
                (reply_to_id,),
            ).fetchone()
            if reply_row is None:
                raise LookupError("Reply message not found.")
            if reply_row["conversation_id"] != conversation_id:
                raise ValueError("Reply message belongs to another conversation.")

        created_at = datetime.now(timezone.utc).isoformat()
        cursor = connection.execute(
            """
            INSERT INTO messages (
                conversation_id,
                sender_id,
                message_type,
                content,
                created_at,
                reply_to_id
            )
            VALUES (?, ?, 'text', ?, ?, ?)
            """,
            (conversation_id, sender_id, content, created_at, reply_to_id),
        )
        connection.commit()
        message_row = _select_message(connection, cursor.lastrowid)
        return _message_from_row(connection, message_row)
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def get_messages(conversation_id: int) -> list[dict]:
    """Return a conversation's messages from oldest to newest."""
    connection = get_database_connection()
    try:
        rows = connection.execute(
            """
            SELECT
                messages.id,
                messages.conversation_id,
                messages.message_type,
                messages.content,
                messages.image_path,
                messages.image_filename,
                messages.image_content_type,
                messages.created_at,
                messages.edited_at,
                messages.reply_to_id,
                users.id AS sender_id,
                users.username AS sender_username,
                users.display_name AS sender_display_name
            FROM messages
            LEFT JOIN users ON users.id = messages.sender_id
            WHERE messages.conversation_id = ?
            ORDER BY messages.created_at, messages.id
            """,
            (conversation_id,),
        ).fetchall()
        return [_message_from_row(connection, row) for row in rows]
    finally:
        connection.close()


def edit_message(message_id: int, user_id: int, new_content: str) -> dict:
    """Edit and return a message when requested by its original sender."""
    if not new_content.strip():
        raise ValueError("Message content cannot be empty.")

    connection = get_database_connection()
    try:
        message_row = connection.execute(
            "SELECT sender_id, message_type FROM messages WHERE id = ?",
            (message_id,),
        ).fetchone()
        if message_row is None:
            raise LookupError("Message not found.")
        if message_row["sender_id"] != user_id:
            raise PermissionError("Only the message sender may edit it.")
        if message_row["message_type"] != "text":
            raise ValueError("Image messages cannot be edited.")

        edited_at = datetime.now(timezone.utc).isoformat()
        connection.execute(
            """
            UPDATE messages
            SET content = ?, edited_at = ?
            WHERE id = ?
            """,
            (new_content, edited_at, message_id),
        )
        connection.commit()
        updated_row = _select_message(connection, message_id)
        return _message_from_row(connection, updated_row)
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def delete_message(message_id: int, user_id: int) -> int:
    """Delete a sender's message and return its conversation ID."""
    connection = get_database_connection()
    try:
        message_row = connection.execute(
            """
            SELECT sender_id, conversation_id, image_path
            FROM messages
            WHERE id = ?
            """,
            (message_id,),
        ).fetchone()
        if message_row is None:
            raise LookupError("Message not found.")
        if message_row["sender_id"] != user_id:
            raise PermissionError("Only the message sender may delete it.")

        connection.execute("DELETE FROM messages WHERE id = ?", (message_id,))
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()

    try:
        remove_image_file(message_row["image_path"])
    except OSError:
        print("Warning: a deleted message's media file could not be removed.")

    return int(message_row["conversation_id"])


def create_image_message(
    conversation_id: int,
    sender_id: int,
    image_path: str,
    image_filename: str | None,
    image_content_type: str,
) -> dict:
    """Store and return metadata for one server-managed image file."""
    connection = get_database_connection()
    try:
        created_at = datetime.now(timezone.utc).isoformat()
        cursor = connection.execute(
            """
            INSERT INTO messages (
                conversation_id,
                sender_id,
                message_type,
                content,
                image_path,
                image_filename,
                image_content_type,
                created_at
            )
            VALUES (?, ?, 'image', NULL, ?, ?, ?, ?)
            """,
            (
                conversation_id,
                sender_id,
                image_path,
                image_filename,
                image_content_type,
                created_at,
            ),
        )
        connection.commit()
        message_row = _select_message(connection, cursor.lastrowid)
        return _message_from_row(connection, message_row)
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def get_image_file_information(message_id: int) -> dict | None:
    """Return internal file metadata for an image message, or None."""
    connection = get_database_connection()
    try:
        row = connection.execute(
            """
            SELECT
                conversation_id,
                message_type,
                image_path,
                image_filename,
                image_content_type
            FROM messages
            WHERE id = ?
            """,
            (message_id,),
        ).fetchone()
        if row is None or row["message_type"] != "image":
            return None
        return dict(row)
    finally:
        connection.close()


def set_message_reaction(message_id: int, user_id: int, reaction: str) -> dict:
    """Create or replace one user's reaction and return the message."""
    if reaction not in ALLOWED_REACTIONS:
        raise ValueError("Unsupported reaction.")

    connection = get_database_connection()
    try:
        message_row = connection.execute(
            "SELECT conversation_id FROM messages WHERE id = ?",
            (message_id,),
        ).fetchone()
        if message_row is None:
            raise LookupError("Message not found.")
        if not user_can_access_conversation(
            user_id,
            message_row["conversation_id"],
        ):
            raise PermissionError("Conversation access denied.")

        connection.execute(
            """
            INSERT INTO message_reactions (message_id, user_id, reaction)
            VALUES (?, ?, ?)
            ON CONFLICT (message_id, user_id)
            DO UPDATE SET reaction = excluded.reaction
            """,
            (message_id, user_id, reaction),
        )
        connection.commit()
        updated_row = _select_message(connection, message_id)
        return _message_from_row(connection, updated_row)
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def remove_message_reaction(message_id: int, user_id: int) -> dict:
    """Remove one user's reaction if present and return the message."""
    connection = get_database_connection()
    try:
        message_row = connection.execute(
            "SELECT conversation_id FROM messages WHERE id = ?",
            (message_id,),
        ).fetchone()
        if message_row is None:
            raise LookupError("Message not found.")
        if not user_can_access_conversation(
            user_id,
            message_row["conversation_id"],
        ):
            raise PermissionError("Conversation access denied.")

        connection.execute(
            """
            DELETE FROM message_reactions
            WHERE message_id = ? AND user_id = ?
            """,
            (message_id, user_id),
        )
        connection.commit()
        updated_row = _select_message(connection, message_id)
        return _message_from_row(connection, updated_row)
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()
