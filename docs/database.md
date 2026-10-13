# Database

AirMes uses SQLite through Python's standard-library `sqlite3` module. The
configured runtime database is `backend/airmes.db`. SQLite creates this file
automatically the first time the backend is run.

The project intentionally has no migration framework. `CREATE TABLE IF NOT
EXISTS` initializes new databases but does not rewrite existing tables.
Earlier milestone databases whose table definitions lack current columns or
constraints must therefore be backed up and replaced before using new schema
features.

## `users` table

| Column | SQLite definition | Purpose |
| --- | --- | --- |
| `id` | `INTEGER PRIMARY KEY` | Unique numeric identifier for a user. |
| `username` | `TEXT NOT NULL UNIQUE` | Required account name; no two users may share it. |
| `display_name` | `TEXT` | Optional name shown to other users. |
| `password_hash` | `TEXT NOT NULL` | Required password hash. Plain-text passwords must never be stored. |
| `profile_picture` | `TEXT` | Optional path or identifier for a profile image. |
| `last_seen` | `TEXT` | Optional timestamp for the user's latest activity. |

SQLite's `INTEGER PRIMARY KEY` supplies the row identifier automatically.
Nullable optional fields can be filled in during later application flows.

## `conversations` table

| Column | SQLite definition | Purpose |
| --- | --- | --- |
| `id` | `INTEGER PRIMARY KEY` | Unique numeric conversation identifier. |
| `type` | `TEXT NOT NULL` | `general`, `direct`, or `group`. |
| `name` | `TEXT` | Required by application logic for General and groups; `NULL` for direct conversations. |
| `created_at` | `TEXT NOT NULL` | UTC creation timestamp in ISO 8601 format. |

Initialization creates the General conversation if it is missing. Running
initialization again reuses it instead of creating another one. Every
authenticated user can access General, so it does not need membership rows.

## `conversation_members` table

| Column | SQLite definition | Purpose |
| --- | --- | --- |
| `conversation_id` | `INTEGER NOT NULL` | Direct or group conversation identifier. |
| `user_id` | `INTEGER NOT NULL` | User who belongs to that conversation. |

The two columns form the primary key. Direct conversations have one row for
each of their two users. Groups have one row for every current member. General
uses implicit access for every authenticated user and has no membership rows.
Deleting a conversation or user removes related membership rows through
`ON DELETE CASCADE`.

## `group_owners` table

| Column | SQLite definition | Purpose |
| --- | --- | --- |
| `conversation_id` | `INTEGER PRIMARY KEY` | Group conversation with exactly one ownership row. |
| `owner_id` | `INTEGER NOT NULL` | Current owner, who must also be a group member. |

Deleting a group removes its ownership row through `ON DELETE CASCADE`. The
application performs ownership and membership updates in transactions. It
refuses to remove or delete the current owner until ownership is transferred,
so a group cannot silently become ownerless. The administrator CLI also
refuses to delete an account that owns a group.

## `messages` table

| Column | SQLite definition | Purpose |
| --- | --- | --- |
| `id` | `INTEGER PRIMARY KEY` | Unique numeric message identifier. |
| `conversation_id` | `INTEGER NOT NULL` | Conversation containing the message. |
| `sender_id` | `INTEGER` | User who sent the message, or `NULL` after that user is deleted. |
| `message_type` | `TEXT NOT NULL` | Either `text` or `image`. |
| `content` | `TEXT` | Text content for a text message; otherwise `NULL`. |
| `image_path` | `TEXT` | Generated server-side file identifier for an image; otherwise `NULL`. |
| `image_filename` | `TEXT` | Optional sanitized original display filename. |
| `image_content_type` | `TEXT` | Validated image MIME type; otherwise `NULL`. |
| `created_at` | `TEXT NOT NULL` | UTC creation timestamp in ISO 8601 format. |
| `reply_to_id` | `INTEGER` | Optional message being replied to. |
| `edited_at` | `TEXT` | UTC timestamp of the latest edit, or `NULL` when unedited. |

Deleting a conversation deletes its messages through `ON DELETE CASCADE`.
Deleting a sender preserves the message and changes `sender_id` to `NULL`
through `ON DELETE SET NULL`. Foreign-key enforcement is enabled on every
SQLite connection.

`reply_to_id` references another message with `ON DELETE SET NULL`. Replies
remain stored if the original message is permanently deleted, but their reply
summary becomes `null`. Editing changes `content` and `edited_at` while leaving
`created_at` unchanged. Full edit history is not stored.

A table constraint keeps the two message representations distinct. Text
messages have non-null `content` and null image columns. Image messages have
null `content`, a generated `image_path`, and a validated content type. Image
messages cannot be edited, but replies and reactions work normally.

Image binary data is stored as files under the configured `backend/media/`
runtime directory, not as SQLite blobs. This keeps database rows readable and
avoids inflating SQLite with binary payloads. Base64 JSON is also avoided
because it increases request size and needlessly encodes bytes that HTTP can
carry directly. API responses never expose `image_path`.

## `message_reactions` table

| Column | SQLite definition | Purpose |
| --- | --- | --- |
| `message_id` | `INTEGER NOT NULL` | Message receiving the reaction. |
| `user_id` | `INTEGER NOT NULL` | User who reacted. |
| `reaction` | `TEXT NOT NULL` | One predefined emoji reaction. |

`message_id` and `user_id` form the composite primary key, so each user has at
most one reaction per message. Setting another reaction replaces that user's
existing value. Message and user deletion remove related reactions through
`ON DELETE CASCADE`. The supported values are `👍`, `❤️`, `😂`, `😮`, and `😢`.

## Password storage

The `password_hash` value uses this format:

```text
pbkdf2_sha256$ITERATIONS$SALT$HASH
```

AirMes derives the hash with PBKDF2-HMAC-SHA256, a random salt, and a fixed
iteration count. The hexadecimal salt and derived hash are stored with the
algorithm and iteration count so the password can be verified later. The
plaintext password is never stored or printed.

Sessions and tokens are not stored in SQLite. Non-image attachments,
profile-picture upload, thumbnails, image resizing, and compression are not
implemented.
