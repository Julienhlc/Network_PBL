# AirMes backend

The backend initializes the local SQLite database, provides an administrator
CLI, and runs a minimal HTTP API for local development.

## Files

- `__init__.py` marks `backend` as a Python package.
- `config.py` contains database, media, image-size, host, port, and allowed
  development-origin settings.
- `database.py` opens SQLite connections and creates the current schema.
- `passwords.py` hashes and verifies passwords with salted PBKDF2-SHA256.
- `users.py` creates, lists, and deletes users in SQLite.
- `sessions.py` stores thread-safe login sessions in server memory.
- `realtime.py` authenticates WebSockets and manages temporary presence,
  typing, and conversation notifications.
- `conversations.py` creates direct conversations and lists all accessible
  conversation types.
- `messages.py` stores, serializes, replies to, edits, deletes, and reacts to
  text and image messages.
- `media.py` validates image signatures and manages generated media filenames.
- `groups.py` implements group ownership and membership operations.
- `admin_cli.py` provides the server-side administrator commands.
- `http_server.py` handles the implemented HTTP routes and JSON responses.
- `server.py` initializes SQLite and starts both development servers.

## Run

Install the WebSocket dependency, then run from the repository root:

```text
python -m pip install -r requirements.txt
python -m backend.server
```

On the first run, SQLite automatically creates `backend/airmes.db`.
`initialize_database()` then creates the tables and the General conversation if
they do not already exist. HTTP listens on `http://127.0.0.1:8000` and
WebSocket connections use `ws://127.0.0.1:8001`. Re-running database
initialization is safe.

This student project does not include schema migration tooling. Back up an
older runtime database whose schema predates current features, then let the
current milestone initialize a fresh database.

Press Ctrl+C to stop the server cleanly. Traffic is currently unencrypted HTTP
and is intended only for local development. HTTPS is planned for deployment.

The API accepts browser requests from the two development origins configured
in `config.py`: `http://127.0.0.1:8080` and `http://localhost:8080`. This is an
explicit allowlist, not a wildcard. Deployment must replace or front this
local policy appropriately; see [`../docs/deployment.md`](../docs/deployment.md).

The database file and `backend/media/` directory are ignored by Git because
they contain local runtime data.

## Manage users

Create a user:

```text
python -m backend.admin_cli create-user xavier
```

The CLI asks for the display name, password, and password confirmation. Password
input is hidden and is never accepted as a command-line argument.

List users or delete a username:

```text
python -m backend.admin_cli list-users
python -m backend.admin_cli delete-user xavier
```

An account that currently owns a group cannot be deleted. Transfer ownership
or delete the group first; the CLI prints a readable error instead of choosing
a new owner automatically.

Every command initializes the database first, so the CLI also works when
`backend/airmes.db` does not exist yet.

## HTTP endpoints

- `GET /api/health` reports whether the server is running.
- `POST /api/login` verifies credentials and creates an in-memory session.
- `POST /api/logout` deletes the current session.
- `GET /api/me` returns the authenticated user's public fields.
- `GET /api/users` lists non-sensitive user fields for authenticated clients.
- `GET /api/conversations` lists General and the user's direct and group
  conversations.
- `POST /api/conversations/direct` creates or reuses a direct conversation.
- `GET /api/conversations/{id}/messages` returns accessible message history.
- `POST /api/conversations/{id}/messages` stores a text message.
- `POST /api/conversations/{id}/images` stores a raw JPEG, PNG, or WebP image.
- `GET /api/messages/{id}/image` returns authenticated raw image bytes.
- `PATCH /api/messages/{id}` edits the sender's message.
- `DELETE /api/messages/{id}` permanently deletes the sender's message.
- `PUT /api/messages/{id}/reaction` creates or replaces a reaction.
- `DELETE /api/messages/{id}/reaction` removes the current user's reaction.
- `POST /api/groups` creates an owned group.
- `POST /api/groups/{id}/members` adds a group member.
- `DELETE /api/groups/{id}/members` removes a group member.
- `POST /api/groups/{id}/name` renames a group.
- `POST /api/groups/{id}/owner` transfers group ownership.
- `POST /api/groups/{id}/leave` leaves a group as a normal member.
- `DELETE /api/groups/{id}` deletes a group as its owner.

`OPTIONS` requests under `/api/` support browser preflight for the configured
development origins. The allowed methods cover the implemented routes, and
the allowed request headers are `Authorization`, `Content-Type`, and
`X-Filename`.

Protected requests send the token returned by login in an
`Authorization: Bearer SESSION_TOKEN` header. Sessions are not stored in SQLite
and disappear whenever the backend process stops. Logout requires a currently
valid token; reusing a logged-out token returns `401 Unauthorized`.

See [`../docs/api.md`](../docs/api.md) for request and response details.
Replies are supplied through the existing message-creation endpoint with an
optional `reply_to_id`. Supported reactions are `👍`, `❤️`, `😂`, `😮`, and
`😢`.

Image uploads use the raw request body, not multipart or Base64 JSON. They are
limited to 5 MiB. The server verifies the bytes, generates the storage
filename, and keeps only image metadata in SQLite. Deleting an image message
deletes its file; deleting a group also removes that group's image files.

Persistent changes continue to use HTTP. WebSockets publish successful message
and reaction changes and carry temporary typing and presence events. They do
not provide a second message-creation path. See
[`../docs/websocket.md`](../docs/websocket.md) for the protocol.

Thumbnails, resizing, compression, profile-picture upload, TLS/WSS, and
frontend code are not implemented.
