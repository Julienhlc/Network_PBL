"""Database operations for AirMes conversations."""

from datetime import datetime, timezone

from backend.database import get_database_connection


def _get_conversation_participants(connection, conversation_id: int) -> list[dict]:
    """Return public participant fields using an existing connection."""
    rows = connection.execute(
        """
        SELECT users.id, users.username, users.display_name
        FROM users
        JOIN conversation_members
            ON conversation_members.user_id = users.id
        WHERE conversation_members.conversation_id = ?
        ORDER BY users.id
        """,
        (conversation_id,),
    ).fetchall()
    return [dict(row) for row in rows]


def _conversation_from_row(connection, row) -> dict:
    """Build one public conversation dictionary from a database row."""
    conversation = {
        "id": row["id"],
        "type": row["type"],
        "name": row["name"],
    }

    if row["type"] in ("direct", "group"):
        conversation["participants"] = _get_conversation_participants(
            connection,
            row["id"],
        )

    if row["type"] == "group":
        owner_row = connection.execute(
            """
            SELECT users.id, users.username, users.display_name
            FROM group_owners
            JOIN users ON users.id = group_owners.owner_id
            WHERE group_owners.conversation_id = ?
            """,
            (row["id"],),
        ).fetchone()
        conversation["owner"] = dict(owner_row) if owner_row else None

    return conversation


def get_conversation(conversation_id: int) -> dict | None:
    """Return a conversation and its public participant data if it exists."""
    connection = get_database_connection()

    try:
        row = connection.execute(
            """
            SELECT id, type, name
            FROM conversations
            WHERE id = ?
            """,
            (conversation_id,),
        ).fetchone()

        if row is None:
            return None

        return _conversation_from_row(connection, row)
    finally:
        connection.close()


def _find_direct_conversation(connection, user_id: int, other_user_id: int):
    """Find an existing two-person direct conversation, if there is one."""
    candidate_rows = connection.execute(
        """
        SELECT conversations.id, conversations.type, conversations.name
        FROM conversations
        JOIN conversation_members
            ON conversation_members.conversation_id = conversations.id
        WHERE conversations.type = 'direct'
          AND conversation_members.user_id = ?
        ORDER BY conversations.id
        """,
        (user_id,),
    ).fetchall()

    expected_user_ids = {user_id, other_user_id}
    for candidate_row in candidate_rows:
        member_rows = connection.execute(
            """
            SELECT user_id
            FROM conversation_members
            WHERE conversation_id = ?
            """,
            (candidate_row["id"],),
        ).fetchall()
        member_ids = {member_row["user_id"] for member_row in member_rows}

        if member_ids == expected_user_ids:
            return candidate_row

    return None


def create_or_get_direct_conversation(
    user_id: int,
    other_user_id: int,
) -> tuple[dict, bool]:
    """Create or reuse a two-person direct conversation.

    The returned boolean is True only when a new conversation was created.
    """
    if user_id == other_user_id:
        raise ValueError("A direct conversation requires two different users.")

    connection = get_database_connection()

    try:
        existing_row = _find_direct_conversation(
            connection,
            user_id,
            other_user_id,
        )
        if existing_row is not None:
            return _conversation_from_row(connection, existing_row), False

        created_at = datetime.now(timezone.utc).isoformat()
        cursor = connection.execute(
            """
            INSERT INTO conversations (type, name, created_at)
            VALUES ('direct', NULL, ?)
            """,
            (created_at,),
        )
        conversation_id = cursor.lastrowid

        connection.execute(
            """
            INSERT INTO conversation_members (conversation_id, user_id)
            VALUES (?, ?)
            """,
            (conversation_id, user_id),
        )
        connection.execute(
            """
            INSERT INTO conversation_members (conversation_id, user_id)
            VALUES (?, ?)
            """,
            (conversation_id, other_user_id),
        )
        connection.commit()

        created_row = connection.execute(
            """
            SELECT id, type, name
            FROM conversations
            WHERE id = ?
            """,
            (conversation_id,),
        ).fetchone()
        return _conversation_from_row(connection, created_row), True
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def list_user_conversations(user_id: int) -> list[dict]:
    """Return General and member-only conversations available to one user."""
    connection = get_database_connection()

    try:
        general_row = connection.execute(
            """
            SELECT id, type, name
            FROM conversations
            WHERE type = 'general'
            LIMIT 1
            """
        ).fetchone()
        conversations = [_conversation_from_row(connection, general_row)]

        member_conversation_rows = connection.execute(
            """
            SELECT conversations.id, conversations.type, conversations.name
            FROM conversations
            JOIN conversation_members
                ON conversation_members.conversation_id = conversations.id
            WHERE conversations.type IN ('direct', 'group')
              AND conversation_members.user_id = ?
            ORDER BY conversations.id
            """,
            (user_id,),
        ).fetchall()

        for conversation_row in member_conversation_rows:
            conversations.append(
                _conversation_from_row(connection, conversation_row)
            )

        return conversations
    finally:
        connection.close()


def user_can_access_conversation(user_id: int, conversation_id: int) -> bool:
    """Return whether a user may read and send in a conversation."""
    connection = get_database_connection()

    try:
        conversation_row = connection.execute(
            """
            SELECT type
            FROM conversations
            WHERE id = ?
            """,
            (conversation_id,),
        ).fetchone()

        if conversation_row is None:
            return False
        if conversation_row["type"] == "general":
            return True

        membership_row = connection.execute(
            """
            SELECT 1
            FROM conversation_members
            WHERE conversation_id = ? AND user_id = ?
            """,
            (conversation_id, user_id),
        ).fetchone()
        return membership_row is not None
    finally:
        connection.close()
