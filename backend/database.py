"""SQLite connection and initialization helpers for AirMes."""

import sqlite3
from datetime import datetime, timezone

from backend.config import DATABASE_PATH


def get_database_connection() -> sqlite3.Connection:
    """Open a database connection that the caller is responsible for closing."""
    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def initialize_database() -> None:
    """Create the initial AirMes database schema when it does not exist."""
    connection = get_database_connection()

    try:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY,
                username TEXT NOT NULL UNIQUE,
                display_name TEXT,
                password_hash TEXT NOT NULL,
                profile_picture TEXT,
                last_seen TEXT
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS conversations (
                id INTEGER PRIMARY KEY,
                type TEXT NOT NULL CHECK (
                    type IN ('general', 'direct', 'group')
                ),
                name TEXT,
                created_at TEXT NOT NULL
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS conversation_members (
                conversation_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                PRIMARY KEY (conversation_id, user_id),
                FOREIGN KEY (conversation_id)
                    REFERENCES conversations (id) ON DELETE CASCADE,
                FOREIGN KEY (user_id)
                    REFERENCES users (id) ON DELETE CASCADE
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY,
                conversation_id INTEGER NOT NULL,
                sender_id INTEGER,
                message_type TEXT NOT NULL CHECK (
                    message_type IN ('text', 'image')
                ),
                content TEXT,
                image_path TEXT,
                image_filename TEXT,
                image_content_type TEXT,
                created_at TEXT NOT NULL,
                reply_to_id INTEGER,
                edited_at TEXT,
                CHECK (
                    (message_type = 'text'
                        AND content IS NOT NULL
                        AND image_path IS NULL
                        AND image_filename IS NULL
                        AND image_content_type IS NULL)
                    OR
                    (message_type = 'image'
                        AND content IS NULL
                        AND image_path IS NOT NULL
                        AND image_content_type IS NOT NULL)
                ),
                FOREIGN KEY (conversation_id)
                    REFERENCES conversations (id) ON DELETE CASCADE,
                FOREIGN KEY (sender_id)
                    REFERENCES users (id) ON DELETE SET NULL,
                FOREIGN KEY (reply_to_id)
                    REFERENCES messages (id) ON DELETE SET NULL
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS message_reactions (
                message_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                reaction TEXT NOT NULL,
                PRIMARY KEY (message_id, user_id),
                FOREIGN KEY (message_id)
                    REFERENCES messages (id) ON DELETE CASCADE,
                FOREIGN KEY (user_id)
                    REFERENCES users (id) ON DELETE CASCADE
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS group_owners (
                conversation_id INTEGER PRIMARY KEY,
                owner_id INTEGER NOT NULL,
                FOREIGN KEY (conversation_id)
                    REFERENCES conversations (id) ON DELETE CASCADE,
                FOREIGN KEY (owner_id)
                    REFERENCES users (id) ON DELETE RESTRICT
            )
            """
        )

        general_conversation = connection.execute(
            """
            SELECT id
            FROM conversations
            WHERE type = 'general'
            LIMIT 1
            """
        ).fetchone()

        if general_conversation is None:
            created_at = datetime.now(timezone.utc).isoformat()
            connection.execute(
                """
                INSERT INTO conversations (type, name, created_at)
                VALUES ('general', 'General', ?)
                """,
                (created_at,),
            )

        connection.commit()
    finally:
        connection.close()
