# AirMes Complete Technical Code Bible

**A repository-grounded reference for the AirMes university Computer Networks project**

Document version: 1.0  
Repository state reviewed: 13 October 2026  
Audience: students preparing to read, demonstrate, maintain, and defend AirMes  
Scope: the current Python backend, HTML/CSS/JavaScript test client, SQLite schema, tests, protocols, and deployment model

> This manual describes the implementation in the repository at the date above. It separates current behavior from recommendations. A statement labelled *planned* or *deployment recommendation* is not implemented by AirMes itself.

## How to use this manual

Read Chapters 1-4 for orientation, Chapters 5-10 for storage and transport foundations, and Chapters 11-24 to trace features end to end. Chapters 26-28 map the client and tests. Chapters 29-33 connect the code to networking theory and realistic execution. Chapters 34-41 are reference and oral-exam material. Approximate source line numbers are navigation aids and may move after edits.

## Table of contents

1. What AirMes is
2. Design philosophy
3. Complete repository tree
4. Global architecture
5. Program startup
6. Configuration
7. SQLite database
8. Passwords
9. Users
10. Administrator CLI
11. Sessions
12. HTTP server
13. Login
14. Conversations
15. Groups
16. Messages
17. Message lifecycle
18. Replies
19. Editing and deletion
20. Reactions
21. Image and media system
22. Realtime and WebSockets
23. WebSocket authentication
24. Presence
25. Typing and realtime mutation notifications
26. CORS
27. Temporary frontend
28. Authenticated image display
29. Tests
30. Complete networking theory mapping
31. LAN deployment
32. Security
33. Failure scenarios and end-to-end scenarios
34. Module dependency map
35. Function index
36. HTTP API reference
37. WebSocket protocol reference
38. Database reference
39. Professor questions
40. Glossary
41. Final cheat sheets

# 1. What AirMes is

AirMes is a centralized messaging system built as a university Computer Networks project. A browser runs the temporary test client. It makes HTTP requests to a Python backend for durable work and maintains a WebSocket connection for immediate notifications. The backend stores relational data in SQLite and image bytes in a local media directory.

The system is deliberately small enough to follow from a key press to a SQL statement. It nevertheless demonstrates a realistic boundary: **HTTP performs persistent mutations; WebSocket distributes transient realtime information and notifications**. A message is never created over WebSocket. The browser first commits it through HTTP, then the HTTP handler publishes the committed representation to eligible sockets.

The current implementation includes user administration, password login, process-local sessions, the implicit General conversation, reusable direct conversations, owned groups, text and image messages, replies, edits, deletion, reactions, authenticated image retrieval, presence, and typing. It does not include TLS, session expiry, message creation over WebSocket, distributed storage, or production hardening.

The three storage classes are easy to distinguish:

| Data | Location | Survives backend restart? |
|---|---|---:|
| users, conversations, membership, messages, reactions | `backend/airmes.db` | yes |
| uploaded JPEG/PNG/WebP bytes | `backend/media/` | yes |
| session tokens, sockets, presence, typing | Python process memory | no |

# 2. Design philosophy

AirMes favors explicit code over framework convenience. The backend uses Python's standard HTTP server, direct `sqlite3` calls, direct SQL, plain dictionaries, and small modules. The only runtime package outside the standard library is `websockets==17.2`.

There is no Django or Flask routing layer, no ORM, no dependency-injection container, and no model hierarchy. This is intentional for teaching: the student can point to the code that reads `Content-Length`, authenticates a Bearer token, executes an `INSERT`, commits it, serializes a dictionary, and writes a response. Locks and threads are used only where shared process state or concurrent servers require them.

The trade-off is repetition. `backend/http_server.py` is long because routing and error translation are visible. Direct SQL couples domain functions to SQLite. The in-memory session registry cannot scale across processes. These are acceptable boundaries for this project and must not be mistaken for production recommendations.

Design rules visible throughout the code are:

- persistent facts go through HTTP and SQLite;
- transient connection state stays in the realtime process;
- access is checked again at the point of use;
- clients receive public user fields, never password hashes;
- each function opens and closes its own database connection unless a private helper is explicitly passed one;
- commits occur only after a complete mutation; `finally` closes connections;
- SQL and error conditions remain readable to students.

# 3. Complete repository tree

```text
Network_PBL/
|-- .gitignore
|-- README.md
|-- requirements.txt
|-- backend/
|   |-- __init__.py
|   |-- admin_cli.py
|   |-- config.py
|   |-- conversations.py
|   |-- database.py
|   |-- groups.py
|   |-- http_server.py
|   |-- media.py
|   |-- messages.py
|   |-- passwords.py
|   |-- realtime.py
|   |-- server.py
|   |-- sessions.py
|   |-- users.py
|   `-- README.md
|-- docs/
|   |-- api.md
|   |-- architecture.md
|   |-- database.md
|   |-- deployment.md
|   |-- websocket.md
|   |-- AirMes_Code_Bible.md
|   |-- AirMes_Code_Bible.pdf
|   `-- bible_diagrams/
|-- test_frontend/
|   |-- index.html
|   |-- style.css
|   |-- script.js
|   `-- README.md
`-- tests/
    |-- __init__.py
    |-- test_conversations.py
    |-- test_cors.py
    |-- test_groups.py
    |-- test_http_server.py
    |-- test_images.py
    |-- test_message_features.py
    |-- test_passwords.py
    |-- test_realtime.py
    `-- test_users.py
```

`backend/` contains production code. `test_frontend/` is a deliberately small browser client, not a separate build system. `tests/` uses `unittest` plus temporary databases, media folders, and listening ports. Existing Markdown files remain useful focused references; this Bible integrates them and resolves behavior against source code. Runtime files such as `backend/airmes.db`, `backend/media/`, caches, virtual environments, and IDE metadata belong outside version control through `.gitignore`.

## 3.1 Existing documentation map

| File | Role in the repository |
|---|---|
| `README.md` | top-level project status, setup, run commands, feature overview |
| `backend/README.md` | backend-focused module and operation notes |
| `docs/api.md` | HTTP routes, payloads, status behavior |
| `docs/architecture.md` | component boundaries and persistent/temporary state |
| `docs/database.md` | schema and relational deletion rules |
| `docs/deployment.md` | local/LAN/TLS deployment considerations |
| `docs/websocket.md` | authentication, event shapes, presence, typing, filtering |
| `test_frontend/README.md` | how to serve and use the temporary client |

Where an older prose phrase is broader or narrower than current behavior, executable source and tests are authoritative. In particular, the browser client is implemented now; descriptions from earlier milestones that speak of it as future work should be treated as historical rather than current capability.

# 4. Global architecture

![Figure 4.1 - Overall AirMes architecture](bible_diagrams/01_overall_architecture.svg)

The browser obtains HTML, CSS, and JavaScript from a simple static server, normally port 8080. JavaScript sends HTTP over TCP to `127.0.0.1:8000` and opens WebSocket over TCP to `127.0.0.1:8001`. HTTP handlers call domain modules; those modules issue SQL or operate on media. Both HTTP and realtime code consult the process-local session registry.

`127.0.0.1` is the IPv4 loopback address. Traffic addressed to it never leaves the machine. A port identifies the listening application within that host: 8080 is the static frontend, 8000 is AirMes HTTP, and 8001 is AirMes WebSocket. HTTP and WebSocket are application-layer protocols carried by TCP.

![Figure 4.2 - Persistent and temporary state](bible_diagrams/02_state_boundaries.svg)

SQLite and media persist independently of the Python process. Session tokens, authenticated connection objects, locks, online/offline state, and typing state live only in memory. Restarting therefore preserves accounts and history while logging everyone out and dropping realtime connections. Presence is derived from live authenticated sockets; it is not a database fact.

## 4.1 Primary data flows

| Flow | Input | Processing | Output |
|---|---|---|---|
| login | username/password JSON | user lookup, PBKDF2 verification, session creation | public user + token JSON |
| message mutation | Bearer token + JSON/raw bytes | auth, access check, SQL/filesystem commit | message JSON + WS event |
| typing | authenticated WS JSON | current membership check | filtered WS event; no persistence |
| image read | Bearer token + message id | auth, conversation access, safe path lookup | binary body and MIME type |

# 5. Program startup

The supported command is:

```console
python -m backend.server
```

Python imports `backend.server` as a module. The `if __name__ == "__main__"` guard invokes `main()` only for this execution mode. `server.py` imports configuration, database initialization, the HTTP factory, and the realtime factory. On Windows it restores the default `SIGBREAK` behavior when available so Ctrl+Break is a usable interruption.

![Figure 5.1 - Program startup and shutdown](bible_diagrams/04_program_startup.svg)

## 5.1 `backend/server.py` block-by-block

`main()` (approximately lines 17-57) has no parameters and returns `None`. It is called by the module guard. Its effects are creating the database schema if needed, binding two TCP listeners, starting a worker thread, printing addresses, accepting requests, and closing resources during shutdown.

Execution order:

1. `initialize_database()` opens SQLite, creates all tables with `CREATE TABLE IF NOT EXISTS`, and ensures General exists.
2. `create_http_server(DEFAULT_BACKEND_HOST, DEFAULT_BACKEND_PORT)` creates a `ThreadingHTTPServer` but does not yet serve.
3. `create_realtime_server(DEFAULT_WEBSOCKET_HOST, DEFAULT_WEBSOCKET_PORT)` creates the WebSocket server. If this fails, the already-created HTTP server is closed before the exception is re-raised.
4. A normal (non-daemon) `threading.Thread` targets realtime `serve_forever`.
5. The realtime thread starts, then HTTP `serve_forever()` runs in the main thread.
6. `KeyboardInterrupt` is intentionally accepted as normal shutdown.
7. The `finally` block closes the HTTP server socket, calls realtime `shutdown()`, and joins the realtime thread.

Why two execution contexts? Both listeners need to accept connections concurrently. `ThreadingHTTPServer` creates handler threads for HTTP requests, while the WebSocket library manages its own server loop in a dedicated thread. The realtime thread is non-daemon, so explicit `shutdown()` and `join()` are essential for orderly process exit.

Failure cases include a port already in use, database file errors, or failure to start the WebSocket listener. Cleanup protects against leaving the HTTP listening socket allocated after partial startup.

# 6. Configuration

`backend/config.py` is a flat list of explicit constants. It imports `Path` so paths can be anchored to the source tree rather than the caller's current working directory.

| Constant | Current value | Meaning |
|---|---|---|
| `BACKEND_DIRECTORY` | directory containing `config.py` | stable base for runtime paths |
| `DATABASE_PATH` | `BACKEND_DIRECTORY / "airmes.db"` | SQLite file |
| `MEDIA_DIRECTORY` | `BACKEND_DIRECTORY / "media"` | uploaded image bytes |
| `MAX_IMAGE_SIZE` | `5 * 1024 * 1024` | maximum raw body: 5 MiB |
| `DEFAULT_BACKEND_HOST` | `"127.0.0.1"` | HTTP bind address |
| `DEFAULT_BACKEND_PORT` | `8000` | HTTP listener port |
| `DEFAULT_WEBSOCKET_HOST` | `"127.0.0.1"` | WS bind address |
| `DEFAULT_WEBSOCKET_PORT` | `8001` | WS listener port |
| `ALLOWED_DEVELOPMENT_ORIGINS` | `127.0.0.1:8080`, `localhost:8080` | accepted test-client origins |

`Path(__file__).resolve().parent` is important. If a student starts the server from another directory, the database and media location remain beside the backend package. A relative path such as `Path("airmes.db")` would instead follow the shell's working directory and could silently create multiple databases.

`localhost` is a hostname normally resolved locally; `127.0.0.1` is the explicit IPv4 loopback address. They may reach the same computer but are different HTTP origins because origin comparison includes scheme, host, and port. `0.0.0.0` means “bind all IPv4 interfaces” for a server. It is not a destination for browser configuration and is not the current default. Binding it would expose AirMes to reachable networks and requires corresponding CORS, firewall, URL, and security decisions (Chapter 31).

# 7. SQLite database

`backend/database.py` owns connection construction and schema initialization. SQLite is an embedded relational database: the server calls a library that reads one local file rather than connecting to a separate database service.

## 7.1 Connection lifecycle

`get_database_connection() -> sqlite3.Connection` (lines 9-14) calls `sqlite3.connect(DATABASE_PATH)`, sets `row_factory = sqlite3.Row`, enables `PRAGMA foreign_keys = ON`, and returns the open connection. A `Row` supports column-name access such as `row["username"]`. The pragma is connection-specific, so every new connection must enable it. The caller is responsible for closing the connection.

`initialize_database() -> None` (lines 17-144) opens one connection, executes explicit schema statements, inserts General if absent, commits, and closes in `finally`. If an exception occurs before `commit()`, Python unwinds to `finally` and closes the connection; uncommitted changes are not accepted as a successful initialization. Repeated startup is safe because tables use `IF NOT EXISTS` and General is selected before insertion.

```python
connection = get_database_connection()

try:
    # CREATE TABLE IF NOT EXISTS ...
    connection.commit()
finally:
    connection.close()
```

This explicit structure matters because a `sqlite3.Connection` context manager commits or rolls back but does not itself guarantee closing the connection.

## 7.2 Relationship diagram

![Figure 7.1 - Database relationships](bible_diagrams/03_database_relationships.svg)

## 7.3 Tables and columns

### `users`

| Column | Type and constraint | Purpose |
|---|---|---|
| `id` | `INTEGER PRIMARY KEY` | stable user identity |
| `username` | `TEXT NOT NULL UNIQUE` | login and lookup name |
| `display_name` | `TEXT` nullable | human-facing name |
| `password_hash` | `TEXT NOT NULL` | PBKDF2 representation; private |
| `profile_picture` | `TEXT` nullable | future/public profile reference |
| `last_seen` | `TEXT` nullable | optional timestamp field; live presence does not depend on it |

### `conversations`

| Column | Constraint | Purpose |
|---|---|---|
| `id` | integer primary key | conversation identity |
| `type` | non-null, check in `general/direct/group` | determines membership behavior |
| `name` | nullable text | General/group label; direct display name is derived |
| `created_at` | non-null text | UTC ISO timestamp |

### `conversation_members`

`conversation_id` and `user_id` are non-null foreign keys and together form the primary key. The pair prevents duplicate membership. Both foreign keys use `ON DELETE CASCADE`, so deleting either referenced row removes membership edges.

### `group_owners`

`conversation_id` is both primary key and cascading foreign key to `conversations`. `owner_id` is a non-null foreign key to `users` with `ON DELETE RESTRICT`. A group has one owner row. SQLite refuses deletion of an owning user until ownership is transferred or the group is deleted.

### `messages`

| Column | Constraint | Purpose |
|---|---|---|
| `id` | integer primary key | message identity |
| `conversation_id` | non-null FK, cascade | containing conversation |
| `sender_id` | nullable FK, set null | author; history can remain after user deletion |
| `message_type` | non-null check `text/image` | representation discriminator |
| `content` | nullable text | text body |
| `image_path` | nullable text | generated stored filename |
| `image_filename` | nullable text | sanitized display filename |
| `image_content_type` | nullable text | detected MIME type |
| `created_at` | non-null text | creation timestamp |
| `reply_to_id` | nullable self-FK, set null | replied-to message |
| `edited_at` | nullable text | latest text edit timestamp |

A table-level `CHECK` requires text messages to have text and no image fields, and image messages to have all image metadata and no text content.

### `message_reactions`

`message_id` and `user_id` form the composite primary key; `reaction` is non-null text. A user therefore has at most one reaction per message. Both foreign keys cascade, so deleting the message or user removes related reactions.

## 7.4 Constraint vocabulary and deletion effects

`PRIMARY KEY` uniquely identifies a row. `UNIQUE` prevents duplicate values. `NOT NULL` requires a value. `FOREIGN KEY` requires a referenced row. `CHECK` enforces a row rule. `CASCADE` deletes dependent rows, `SET NULL` preserves the dependent row but removes its reference, and `RESTRICT` blocks deletion while the reference exists.

- Deleting a user cascades memberships and reactions, sets their sent messages' `sender_id` to null, and is blocked if they still own a group.
- Deleting a message cascades its reactions and sets other messages' `reply_to_id` to null. Image-file deletion is an application-level best-effort step, not a foreign-key operation.
- Deleting a group conversation cascades its member, owner, message, and reaction rows. The group service collects image filenames and removes the corresponding files after the database commit.

A transaction groups statements into one atomic outcome. Domain functions call `commit()` only after all required statements succeed. Closing an uncommitted connection after an exception prevents a partial logical mutation.

# 8. Passwords

`backend/passwords.py` imports `hashlib`, `hmac`, `secrets`, and the PBKDF2 constants. It defines 600,000 iterations, a 16-byte random salt, and a 32-byte derived key.

![Figure 8.1 - Password processing](bible_diagrams/18_password_processing.svg)

> Figure 8.1 is represented in the PDF as a derived teaching diagram: plaintext password + random 16-byte salt + 600,000 PBKDF2-HMAC-SHA256 iterations yields the stored representation.

`hash_password(password: str) -> str` (lines 14-31) rejects an empty password, obtains `secrets.token_bytes(16)`, derives 32 bytes using `hashlib.pbkdf2_hmac("sha256", ...)`, hex-encodes salt and derived bytes, and joins algorithm, iteration count, salt, and hash with dollar signs:

```text
pbkdf2_sha256$600000$<salt_hex>$<derived_key_hex>
```

Its only nondeterminism is secure random salt generation. The same password hashes differently for different users. The function does not touch SQLite; `users.create_user` stores its return value.

`verify_password(password: str, stored_password_hash: str) -> bool` (lines 34-67) splits the representation into four fields, rejects malformed formats, validates the algorithm and integer iteration count, converts hex safely, derives a candidate using stored parameters, and compares bytes with `hmac.compare_digest`. Format, conversion, or derivation errors return `False` rather than escaping to the login handler.

This is hashing, not encryption. There is no decryption key and no operation intended to recover the plaintext. PBKDF2 deliberately repeats HMAC-SHA256 to make each password guess expensive. Salt defeats precomputed tables and ensures identical passwords do not reveal equality. `compare_digest` avoids the obvious timing leakage of a byte-by-byte early exit.

# 9. Users

`backend/users.py` defines two domain exceptions and five functions. It imports database access and password hashing. Public-return functions omit `password_hash`.

## 9.1 Exceptions

`DuplicateUsernameError` reports the database uniqueness condition as a domain error. `UserOwnsGroupsError` tells the CLI that `ON DELETE RESTRICT` has semantic meaning: transfer ownership or delete the group first.

## 9.2 Functions

`create_user(username: str, display_name: str | None, password: str) -> dict[str, object]` (lines 17-57) validates stripped text, hashes the plaintext, opens SQLite, inserts the row, commits, and returns public fields containing the new id, normalized username, display name, and null `last_seen`. An `sqlite3.IntegrityError` caused by duplicate username is translated to `DuplicateUsernameError`; the connection closes in `finally`. The plaintext is never stored.

`list_users() -> list[dict[str, object]]` (lines 60-75) selects public columns ordered by username and converts rows to dictionaries. It has no mutation. The CLI and authenticated HTTP user listing call it.

`get_user_by_username(username) -> dict | None` (lines 78-98) returns a private login record including `password_hash`; only authentication code should use it. This distinction is critical: it must not be serialized into API or WebSocket output.

`get_public_user_by_id(user_id) -> dict | None` (lines 101-120) selects only id, username, display name, profile picture, and last seen. Conversation and realtime serialization use it.

`delete_user(username) -> bool` (lines 123-166) begins by finding the user. Missing users return `False`. It explicitly checks `group_owners` and raises `UserOwnsGroupsError` before deletion if any owner row exists. Otherwise it deletes and commits, returning whether a row changed. Memberships/reactions cascade and message authors become null by schema rules. All paths close the connection.

# 10. Administrator CLI

`backend/admin_cli.py` is the trusted local account-management boundary. It uses `argparse` for subcommands and `getpass` so passwords are not echoed on the terminal.

`create_argument_parser() -> argparse.ArgumentParser` (lines 16-29) constructs commands `create-user`, `list-users`, and `delete-user`. The parser performs syntax validation before domain logic.

`run_create_user_command(username) -> int` prompts twice, rejects mismatches through user-facing output, calls `create_user`, prints success or a duplicate/validation message, and returns a shell exit code. `run_list_users_command() -> int` prints public fields. `run_delete_user_command(username) -> int` reports missing users or the ownership restriction. `main(argument_list=None) -> int` initializes the database, parses arguments, dispatches by command, and is passed to `SystemExit` from the module guard.

Trace for `python -m backend.admin_cli create-user xavier`:

1. Python executes the module guard and calls `main()`.
2. `initialize_database()` makes schema availability independent of server startup.
3. `argparse` identifies `create-user` and `xavier`.
4. `getpass` reads and confirms plaintext without display.
5. `users.create_user` validates, calls `passwords.hash_password`, and inserts SQLite.
6. The CLI prints the outcome and exits with 0 on success or nonzero on failure.

Console output and SQLite mutation are the side effects. There is no network request and no API for public registration.

# 11. Sessions

`backend/sessions.py` contains a dictionary mapping token strings to integer user ids and a `threading.Lock` protecting it. Both are module globals and process-local.

```text
_sessions
+----------------------------------------------+
| "long_random_token_A" -> 4                  |
| "long_random_token_B" -> 9                  |
+----------------------------------------------+
```

`create_session(user_id: int) -> str` generates `secrets.token_urlsafe(32)`, acquires the lock, stores the mapping, and returns the token. `get_session_user_id(token) -> int | None` looks up while holding the lock. `delete_session(token) -> bool` removes exactly that key and reports whether it existed.

The lock makes a read or mutation of the shared dictionary mutually exclusive among HTTP handler and WebSocket threads. It does not persist state. A restart creates an empty dictionary, invalidating every prior token.

HTTP uses Bearer authentication:

```http
Authorization: Bearer <session-token>
```

The request handler parses the scheme and passes the token to `get_session_user_id`. The WebSocket cannot rely on normal custom HTTP headers from simple browser construction, so its first application message carries the same token (Chapter 23). Logout deletes one exact token and closes only sockets authenticated with that token; other sessions for the same user remain valid.

# 12. HTTP server

`backend/http_server.py` is the largest backend module. It imports the standard `BaseHTTPRequestHandler` and `ThreadingHTTPServer`, JSON and URL helpers, domain functions, configuration, sessions, and realtime publication functions. `AirMesRequestHandler` receives one HTTP connection/request context; `ThreadingHTTPServer` allows requests to be processed concurrently.

![Figure 12.1 - HTTP request lifecycle](bible_diagrams/06_http_request_lifecycle.svg)

## 12.1 Core response helpers

`send_cors_headers(include_preflight_headers=False)` reads `Origin`; if it is in the allowlist it emits `Access-Control-Allow-Origin` and `Vary: Origin`. For preflight it also emits allowed methods and headers.

`send_json_response(status_code, data)` JSON-encodes to UTF-8, sends status, CORS, content type and exact byte `Content-Length`, ends headers, then writes the body. `send_binary_response(...)` performs the same protocol framing for bytes, including content type and optional display filename. Explicit length lets the client know where the body ends on a persistent TCP stream.

`read_json_request_body()` parses `Content-Length`, reads exactly that many bytes, decodes UTF-8, and loads JSON. Empty, invalid, or malformed bodies lead to request errors handled by route code. `read_image_request_body()` separately enforces a positive size and the configured maximum before reading raw bytes.

## 12.2 HTTP method dispatch

The standard library invokes methods named `do_GET`, `do_POST`, `do_PUT`, `do_PATCH`, `do_DELETE`, or `do_OPTIONS`. Each method compares `self.path`, uses route-parsing helpers for numeric ids, and either calls a focused handler or returns an error. It is explicit routing rather than a framework decorator table.

`do_OPTIONS()` accepts only paths under `/api/` and returns the preflight headers. `do_GET()` handles health, users, current user, conversations, histories, and protected images. `do_POST()` handles login/logout, direct/group creation, messages/images, and group actions. `do_PUT()` sets a reaction. `do_PATCH()` edits a message. `do_DELETE()` deletes messages, reactions, groups, or group memberships according to the parsed suffix.

The route parsers `get_message_route_conversation_id`, `get_image_upload_conversation_id`, `get_group_route`, and `get_message_resource_route` split known path shapes, require decimal integer ids, and return `None` for mismatches. This keeps method dispatch readable and stops arbitrary strings reaching SQL parameters.

## 12.3 Authentication and error translation

`get_authenticated_session() -> tuple[str, int] | None` checks the `Authorization` header, exact Bearer scheme structure, and session lookup. Returning both token and user id enables token-specific logout. `require_authenticated_user_id()` wraps it, writes 401 when absent, and returns only the user id for normal protected routes.

`send_missing_login_fields_response`, `send_unauthorized_response`, `send_message_error_response`, and `send_group_error_response` centralize repeated JSON error shapes. Domain exceptions become meaningful 400/403/404/409 responses rather than uncaught tracebacks. Unexpected failures are not silently reported as success.

## 12.4 Complete route matrix

| Method | Path | Auth | Request | Success | Principal call |
|---|---|---:|---|---:|---|
| GET | `/api/health` | no | none | 200 | inline health JSON |
| POST | `/api/login` | no | username/password JSON | 200 | user lookup, verify, create session |
| POST | `/api/logout` | yes | none | 200 | delete session, close token sockets |
| GET | `/api/me` | yes | none | 200 | `get_public_user_by_id` |
| GET | `/api/users` | yes | none | 200 | `list_users` |
| GET | `/api/conversations` | yes | none | 200 | `list_user_conversations` |
| POST | `/api/conversations/direct` | yes | username JSON | 200/201 | `create_or_get_direct_conversation` |
| GET | `/api/conversations/{id}/messages` | yes | none | 200 | access check, `get_messages` |
| POST | `/api/conversations/{id}/messages` | yes | content/reply JSON | 201 | `create_message`, broadcast |
| POST | `/api/conversations/{id}/images` | yes | raw bytes + headers | 201 | media write, image message, broadcast |
| GET | `/api/messages/{id}/image` | yes | none | 200 | image information, access, file read |
| PATCH | `/api/messages/{id}` | yes | content JSON | 200 | `edit_message`, broadcast |
| DELETE | `/api/messages/{id}` | yes | none | 200 | `delete_message`, broadcast |
| PUT | `/api/messages/{id}/reaction` | yes | reaction JSON | 200 | `set_message_reaction`, broadcast |
| DELETE | `/api/messages/{id}/reaction` | yes | none | 200 | `remove_message_reaction`, broadcast |
| POST | `/api/groups` | yes | name JSON | 201 | `create_group` |
| POST | `/api/groups/{id}/members` | yes | username JSON | 200 | `add_group_member` |
| DELETE | `/api/groups/{id}/members` | yes | username JSON | 200 | `remove_group_member` |
| POST | `/api/groups/{id}/name` | yes | name JSON | 200 | `rename_group` |
| POST | `/api/groups/{id}/owner` | yes | username JSON | 200 | `transfer_group_ownership` |
| POST | `/api/groups/{id}/leave` | yes | none | 200 | `leave_group` |
| DELETE | `/api/groups/{id}` | yes | none | 200 | `delete_group` |

Common failures are 400 malformed/invalid input, 401 missing or invalid session, 403 denied access or ownership, 404 missing resource/route, 409 state conflict, and 413 oversized image. Chapter 36 gives examples and exact protocol shapes.

## 12.5 Mutation ordering

For messages, images, edits, deletion, and reactions, the handler first authenticates and validates, then calls a domain function that commits, sends the HTTP representation, and publishes a WebSocket event. Publication is notification of an already-persistent result. Clients must treat HTTP as authoritative if a socket is temporarily absent.

# 13. Login

![Figure 13.1 - Login architecture flow](bible_diagrams/05_login_sequence.svg)

The browser's `login(event)` prevents default form navigation, calls `apiRequest("/api/login", "POST", {username, password})`, and retains the returned token in JavaScript memory. `apiRequest` JSON-encodes the body and uses the HTTP base URL.

The server's `do_POST()` selects `handle_login_request()` (around lines 456-503). That handler requires an object with nonempty string fields, calls `get_user_by_username`, and passes the submitted plaintext plus stored representation to `verify_password`. Missing user and wrong password produce the same unauthorized outcome, avoiding useful account-probing detail. Success calls `create_session(user["id"])`, obtains a public user shape, and responds with token and user.

```http
POST /api/login HTTP/1.1
Host: 127.0.0.1:8000
Origin: http://127.0.0.1:8080
Content-Type: application/json

{"username":"xavier","password":"student-secret"}
```

```json
{
  "token": "<random URL-safe token>",
  "user": {"id": 1, "username": "xavier", "display_name": "Xavier", "profile_picture": null, "last_seen": null}
}
```

The password exists temporarily in browser and handler memory. It is not returned, logged by application code, or written to SQLite. The token is a bearer credential: possession authorizes requests, so it must be protected. After success the client loads conversations and opens WebSocket, whose first message authenticates with the token.

# 14. Conversations

`backend/conversations.py` serializes conversations, creates/reuses directs, lists visible conversations, and answers access-control questions.

`_get_conversation_participants(connection, conversation_id)` joins membership to public user columns and returns ordered participant dictionaries. It is private because the caller must already own the connection lifecycle.

`_conversation_from_row(connection, row)` builds the common API shape. For General, participants are not required to define access. For direct/group rows, it attaches explicit members; for group it also reads owner identity. This serializer prevents route code from rebuilding shapes.

`get_conversation(conversation_id) -> dict | None` opens a connection, selects one row, serializes if present, and closes. It is used after mutations to return current state.

`_find_direct_conversation(connection, user_id, other_user_id)` uses grouped membership SQL to find a `direct` conversation with exactly those two distinct members and no third member. It returns a row or `None`.

`create_or_get_direct_conversation(user_id: int, other_user_id: int) -> tuple[dict, bool]` rejects equal ids. It reuses `_find_direct_conversation`; otherwise it inserts a direct conversation and two membership rows in one transaction. The HTTP handler, not this function, converts the submitted username to `other_user_id`. The returned Boolean tells HTTP whether 200 (existing) or 201 (created) is appropriate.

`list_user_conversations(user_id)` selects every General row plus conversations for which the user has a membership row. It serializes each. This is why every user sees General without thousands of redundant membership records.

`user_can_access_conversation(user_id, conversation_id) -> bool` selects the type. Missing returns false; General returns true; direct/group require a matching membership row. HTTP and realtime both call it, so recipient filtering uses current membership rather than stale information recorded when a socket connected.

The first query in `_find_direct_conversation` is the exact current source excerpt:

```sql
SELECT conversations.id, conversations.type, conversations.name
FROM conversations
JOIN conversation_members
    ON conversation_members.conversation_id = conversations.id
WHERE conversations.type = 'direct'
  AND conversation_members.user_id = ?
ORDER BY conversations.id
```

For each candidate, a second exact query selects `user_id` from `conversation_members` by conversation id. Python constructs `member_ids` and returns the candidate only when `member_ids == {user_id, other_user_id}`. Parameters, not string interpolation, carry ids. This avoids SQL injection and rejects a candidate with an extra member.

# 15. Groups

`backend/groups.py` implements group state changes and translates invalid states through explicit exceptions. Private helpers receive an open connection so a multi-statement action stays inside one transaction.

![Figure 15.1 - Group ownership transitions](bible_diagrams/14_group_ownership.svg)

`_get_group_row(connection, group_id)` selects only a conversation whose type is `group`; missing/direct/General are treated as not-a-group. `_require_group_owner(...)` joins `group_owners` and raises the permission exception if the caller is not the current owner. `_get_user_id(...)` converts username to an id or raises the not-found domain error.

`create_group(owner_id, name) -> int` strips and validates the name, inserts a group conversation with UTC time, adds the owner as a member, inserts the owner row, commits, and returns the new id. Three writes succeed or fail together.

`add_group_member(group_id, owner_id, username) -> bool` requires ownership, resolves the user, performs `INSERT OR IGNORE`, commits, and returns whether membership was new. Re-adding an existing member is therefore a successful no-op reported as `False` to the handler. `remove_group_member(...)` requires ownership, resolves the target, prevents removal of the owner through this operation, deletes membership, and commits.

`rename_group(group_id, owner_id, new_name)` validates the new text, requires ownership, updates the conversation name, and commits. `transfer_group_ownership(group_id, owner_id, new_owner_username)` requires the caller to own the group and the target to already be a member, then updates one owner row. The old owner remains a normal member.

`leave_group(group_id, user_id)` checks membership and prevents the owner from leaving while still owner. A non-owner membership is deleted. `delete_group(group_id, owner_id)` requires ownership, selects stored image filenames, deletes the conversation (allowing cascades), commits, then best-effort removes image files.

The post-commit cleanup order is deliberate. Database correctness is primary; a filesystem deletion failure should not roll back a database transaction that has already removed the conversation. It can leave an orphan file, but it cannot expose a live database message pointing to a half-deleted group. Conversely, an image upload removes a newly written file if creating its database message fails.

# 16. Messages

`backend/messages.py` is the durable messaging service. It contains serializers, selection helpers, and mutation functions. Route code authenticates and checks conversation access; the message module additionally enforces authorship where necessary.

## 16.1 Serialization helpers

`_public_sender_from_row(row) -> dict | None` converts joined sender columns into a public user object. If `sender_id` is null after user deletion it returns `None`, allowing history to survive without inventing an account.

`_get_reply_summary(connection, reply_to_id) -> dict | None` returns a compact representation of the referenced message: identity, type, text/image summary, and public sender. It returns `None` when `reply_to_id` is null or has been cleared by `ON DELETE SET NULL`.

`_public_image_from_row(row) -> dict | None` returns display metadata and an authenticated API URL, not an internal filesystem path. `_get_message_reactions(connection, message_id)` groups stored reaction rows with public users for display. `_message_from_row(connection, row)` combines sender, reply, image, reaction, timestamps, and content into the canonical API/WS message dictionary.

`_select_message(connection, message_id)` contains the shared `SELECT` with a left join to users. `get_message(message_id)` owns a connection, invokes it, serializes, and closes.

## 16.2 Creating and reading text

`create_message(conversation_id, sender_id, content, reply_to_id=None) -> dict` strips/validates nonempty content. If replying, it selects the target and requires the same conversation. It inserts a `text` row with UTC timestamp, commits, then selects the canonical representation. A missing or cross-conversation reply raises a domain error before insertion.

`get_messages(conversation_id) -> list[dict]` selects messages ordered by id/creation order and serializes each. It does not itself decide whether the caller may see the conversation; the HTTP handler performs that access check first.

## 16.3 Editing and deleting

`edit_message(message_id, user_id, new_content) -> dict` requires nonempty text, finds the message, requires type `text`, and compares `sender_id` to the authenticated user. It updates `content` and `edited_at`, commits, and returns the full updated message. Image messages are not editable through the text route.

`delete_message(message_id, user_id) -> int` finds the message, requires authorship, records any image filename, deletes and commits, then best-effort removes the media file. The returned integer is the conversation id needed for `message_deleted` recipient filtering. Database cascades delete reactions; replies to it become null.

## 16.4 Images and reactions

`create_image_message(conversation_id, sender_id, stored_filename, display_filename, content_type, reply_to_id=None)` validates reply locality, inserts an `image` row, commits, and returns its canonical representation. The HTTP layer writes bytes before this call and removes them if the database operation fails.

`get_image_file_information(message_id) -> dict | None` returns the conversation id, stored filename, display filename, and MIME type required for protected retrieval. This private storage metadata is used inside the server and is not sent as the public message shape.

`set_message_reaction(message_id, user_id, reaction) -> dict` validates nonempty reaction and uses an upsert on the composite key. A second choice by the same user replaces the prior reaction. `remove_message_reaction(...)` deletes the pair if present. Both return the complete updated message to the HTTP handler. HTTP returns that message, while its WebSocket notification sends the smaller `message_id` plus current `reactions` list.

## 16.5 Why canonical serialization matters

The HTTP response and realtime event carry the same message model. Callers do not manually reconstruct reaction lists or reply summaries. Internal file paths and password hashes never enter it. This reduces mismatches between initial history, mutation response, and later notification.

# 17. Message lifecycle

![Figure 17.1 - Text message persistent and realtime lifecycle](bible_diagrams/07_text_message_lifecycle.svg)

For a General text message:

1. `sendTextMessage(event)` in `test_frontend/script.js` reads the composer and optional reply id.
2. `apiRequest` sends `POST /api/conversations/{id}/messages` with JSON and a Bearer token.
3. `AirMesRequestHandler.do_POST` parses the route and calls `handle_create_message_request`.
4. The handler authenticates, checks `user_can_access_conversation`, and parses `content`/`reply_to_id`.
5. `messages.create_message` validates and executes `INSERT INTO messages`, then commits.
6. The handler returns 201 with the canonical message.
7. It calls `broadcast_conversation_event` with `type: "message_created"`.
8. Realtime takes a registry snapshot and re-checks each connected user's current access.
9. Each eligible connection is sent JSON under its per-connection send lock.
10. Bob's `handleWebSocketMessage` calls `upsertMessage`; Xavier's HTTP response also calls the same updater. Identity-based replacement prevents duplicate display.

This sequence provides durable-before-live ordering. WebSocket is not an alternative database write path. If notification delivery fails, the committed message remains available through history refresh.

# 18. Replies

Replies are represented by nullable `messages.reply_to_id`, a self-referencing foreign key. The API accepts `reply_to_id` when creating text or image messages.

Three rules are enforced:

- the target id must exist;
- the target must be in the same conversation;
- deletion of the target sets the dependent field to null.

Before target deletion:

```json
{
  "id": 52,
  "content": "I agree",
  "reply_to": {"id": 49, "message_type": "text", "content": "Use TCP?", "sender": {"username": "bob"}}
}
```

After deleting message 49, SQLite applies `ON DELETE SET NULL`; serialization of 52 returns `"reply_to": null`. Message 52 is preserved. This is preferable to cascading the reply because a reply has its own meaning and history.

The frontend `chooseReply(message)` stores the selected message, displays a compact preview, and focuses the composer. `clearReply()` removes that state. `summarizeReply(reply)` generates safe display text. Creation includes the target id; it never trusts a client-provided reply summary.

# 19. Editing and deletion

Editing uses `PATCH /api/messages/{id}` with `{"content":"..."}`. The handler authenticates and calls `edit_message`, which requires the caller to be the original sender and the record to be text. `created_at` remains unchanged; `edited_at` receives a new UTC value. Success produces HTTP 200 and `message_updated` to currently eligible recipients.

Deletion uses `DELETE /api/messages/{id}`. Only the author may delete. The domain function removes the row, commits, and returns its conversation id. Reactions cascade. Replies elsewhere remain but their `reply_to_id` becomes null. For an image, the associated media file is removed after commit on a best-effort basis. The handler publishes `message_deleted` with message and conversation ids.

The commit/media distinction is important. SQLite cannot atomically transact a normal filesystem unlink. AirMes chooses a correct database as the authoritative state. A rare unlink failure may leave an unused file but does not resurrect a deleted message. The inverse upload path compensates by removing the file when row creation fails.

# 20. Reactions

The table primary key `(message_id, user_id)` encodes “one reaction choice per user per message.” Setting a reaction uses SQLite upsert behavior; the existing pair's `reaction` text is updated. Removing it deletes the pair. The message need not be authored by the reacting user, but the HTTP handler requires access to its conversation.

![Figure 20.1 - Reaction replacement and notification](bible_diagrams/13_reaction_lifecycle.svg)

A heart reaction trace:

Rendered UTF-8 reaction example: ❤️ (heart).

1. Bob selects the heart button in `toggleReaction(message, reaction)`.
2. If his current reaction differs, `setReaction` sends `PUT /api/messages/{id}/reaction` with `{"reaction":"❤️"}`.
3. The server authenticates Bob, finds the message, and checks conversation access.
4. `set_message_reaction` executes the parameterized upsert and commits.
5. The full message now contains grouped reactions and public users.
6. HTTP returns the full message; realtime publishes `reaction_updated` with `message_id` and the current `reactions` list.
7. Xavier's client finds the message by id, replaces its reactions, and rerenders its controls.

Emoji is UTF-8 JSON text and SQLite `TEXT`. It is not interpreted as executable markup. The client uses `textContent` when displaying user-controlled text.

# 21. Image and media system

`backend/media.py` owns byte-level format recognition and safe local filenames. It imports `Path`, `uuid`, and configuration. The HTTP and message layers coordinate validation, storage, metadata insertion, access control, and cleanup.

![Figure 21.1 - Image upload flow](bible_diagrams/08_image_upload.svg)

## 21.1 Media functions

`detect_image_format(image_data: bytes) -> str | None` recognizes only formats the project supports. PNG requires the signature and a valid early `IHDR` arrangement with sufficient length; JPEG requires start and end markers; WebP requires RIFF framing and `WEBP`. It returns a MIME type or `None`. This is signature validation, not a complete decoder or malware scan.

`sanitize_display_filename(filename: str | None) -> str | None` takes a basename so supplied directories cannot survive, removes non-printable characters, trims whitespace, limits length to 255, and returns `None` for empty results. The display name is metadata only and is never the storage path.

`write_image_file(image_data, image_format) -> str` creates the media directory, maps detected type to an extension, generates `uuid4().hex`, writes bytes, and returns only the generated filename. Random server-side names avoid collisions and stop the user controlling paths.

`get_stored_image_path(stored_filename) -> Path` joins the trusted stored name to `MEDIA_DIRECTORY`. `remove_image_file(stored_filename)` returns immediately for null, resolves the path through that helper, and unlinks with missing-file tolerance.

## 21.2 Upload protocol

The browser sends raw file bytes, not multipart form data and not Base64. `Content-Type` identifies what the browser believes it selected, but the server detects actual signatures. `X-Filename` carries a display name. `Content-Length` is checked before the body is read; more than 5 MiB receives 413.

The handler then checks conversation access, detects the format, sanitizes the name, writes the UUID file, and calls `create_image_message`. If row creation raises, it deletes the just-written file. Success returns 201 and broadcasts `message_created`.

Raw binary is simpler and about one-third smaller than Base64. Base64 would increase payload size and add encoding/decoding without helping HTTP carry bytes.

## 21.3 Retrieval protocol

![Figure 21.2 - Authenticated image retrieval](bible_diagrams/09_image_retrieval.svg)

`GET /api/messages/{id}/image` requires Bearer authentication. The handler gets internal file information, verifies the requesting user can access the conversation now, reads the generated path, and sends bytes with detected/stored MIME and optional content disposition name. A missing database message or missing disk file produces an error instead of exposing an arbitrary path.

Storing bytes on disk avoids putting large blobs into the relational database and allows straightforward binary streaming. SQLite keeps searchable relationships and metadata. The trade-off is cross-resource cleanup, handled as described above.

# 22. Realtime and WebSockets

`backend/realtime.py` uses `websockets==17.2`. WebSocket begins with an HTTP upgrade, then supplies a long-lived full-duplex message channel over TCP. Either side can send without creating a new HTTP request.

The `AuthenticatedConnection` dataclass stores three facts: the library `websocket`, authenticated `user_id`, and exact `session_token`. It also owns a send lock so concurrent broadcaster threads do not interleave writes on one socket.

Global state is a set of authenticated connection objects plus a registry lock. A user may have multiple objects: several tabs, browsers, or session tokens.

`_public_realtime_user(user_id)` delegates to public user lookup. `_send_event(connection, event)` JSON-encodes and sends under the connection lock. `_send_error(websocket, error_message)` sends a small unauthenticated/authentication error response. `_connection_snapshot()` copies the registry under lock, then releases the global lock before network I/O.

`_register_connection(websocket, user_id, session_token)` adds an object and returns it plus whether this is the user's first live connection. `_unregister_connection(connection)` removes it and reports whether the user now has no live connections. These Booleans drive presence transitions.

`_broadcast_presence(user_id, online)` sends public identity and state to authenticated connections. `broadcast_conversation_event(conversation_id, event)` snapshots connections and calls `user_can_access_conversation` for each user's current membership before sending. A removed member therefore stops receiving future group events even if their socket predates removal.

`close_connections_for_session(session_token)` selects only connections holding that exact token and closes them. It does not close every socket for the user. This supports independent logins.

`_read_client_event(raw_message)` requires a text JSON object and returns `None` for bytes, malformed JSON, or non-object input. `_authenticate_connection(websocket)` requires the first acceptable message to be an authenticate event, resolves the token, registers, sends `authenticated` and `presence_snapshot`, and broadcasts online only for the first connection.

`_handle_typing_event(connection, event)` accepts only start/stop with an integer conversation id, re-checks sender access, builds a public-user event, and sends only to other currently eligible sockets. `handle_websocket_connection(websocket)` authenticates, loops over messages, routes typing or sends an error, and always unregisters; it broadcasts offline only after the last connection. `create_realtime_server(host, port)` returns the library server object with that handler.

![Figure 22.1 - WebSocket connection lifecycle](bible_diagrams/10_websocket_authentication.svg)

There is deliberately no `message_create` client event. Durable changes belong to HTTP.

# 23. WebSocket authentication

The browser constructs `new WebSocket("ws://127.0.0.1:8001")`. Once open, it sends:

```json
{"type":"authenticate","token":"<AirMes session token>"}
```

![Figure 23.1 - Authenticate, register, acknowledge, snapshot](bible_diagrams/10_websocket_authentication.svg)

The server resolves the same token dictionary used by HTTP. Invalid, absent, binary, or wrongly shaped initial data produces an error and closure. Success registers the exact token, replies `authenticated`, then provides `presence_snapshot`. This ordering lets the client know authentication succeeded before consuming normal live events.

Putting a bearer token in a URL would expose it to browser history, access logs, reverse-proxy logs, monitoring, and copy/paste. The first WebSocket message keeps it in application data after transport establishment. In production, WSS is still necessary because plain WS does not encrypt that message.

# 24. Presence

Presence is derived from authenticated connection count, not a periodically updated database flag.

![Figure 24.1 - First/last connection presence semantics](bible_diagrams/11_presence_lifecycle.svg)

When Xavier opens tab 1, registration sees no previous Xavier connection and broadcasts online. Opening tab 2 creates another connection but no second online transition. Closing tab 1 leaves a connection, so Xavier remains online. Closing tab 2 makes the count zero and broadcasts offline.

The initial `presence_snapshot` gives a newly authenticated client the current online public users. Later `presence` events describe transitions. Network loss triggers handler cleanup through `finally` when the WebSocket library observes closure.

Presence is intentionally temporary. Persisting every tab open/close would create noisy writes and could leave stale “online” rows after process or network failure. `users.last_seen` exists as a nullable schema field but current live presence does not depend on it.

# 25. Typing and realtime mutation notifications

## 25.1 Typing

![Figure 25.1 - Typing lifecycle](bible_diagrams/12_typing_lifecycle.svg)

`handleTypingInput()` sends `typing_start` while the composer contains text. A client timer schedules `typing_stop` after 1.5 seconds without new input. Empty input, blur, sending, conversation change, and reset also stop local typing state. The backend verifies current conversation access and excludes the originating connection when relaying.

Typing is advisory and unpersisted. An event has `type`, `conversation_id`, and public `user`. `updateRemoteTyping` updates an in-memory map/timer, and `renderTypingIndicator` displays only users relevant to the active conversation. If a stop packet is missed, client expiry prevents a permanent indicator.

## 25.2 Persistent mutation notifications

| Event | Published by HTTP action | Payload core | Recipients |
|---|---|---|---|
| `message_created` | text/image POST | `conversation_id`, full `message` | current conversation access |
| `message_updated` | message PATCH | `conversation_id`, full `message` | current conversation access |
| `message_deleted` | message DELETE | `conversation_id`, `message_id` | current conversation access after delete |
| `reaction_updated` | reaction PUT/DELETE | `conversation_id`, `message_id`, `reactions` | current conversation access |

General filtering returns true for every authenticated user. Direct filtering requires one of the two membership rows. Group filtering requires current membership. The check occurs at send time for every connection, so remove/leave operations affect later events immediately.

# 26. CORS

Same-origin policy is a browser security rule. An origin is the tuple scheme + host + port. `http://127.0.0.1:8080` and `http://127.0.0.1:8000` differ by port, so frontend JavaScript needs server permission to read API responses.

AirMes allows exactly the configured local frontend origins. For an allowed request it returns:

```http
Access-Control-Allow-Origin: http://127.0.0.1:8080
Vary: Origin
```

For a non-simple method/header, the browser may preflight:

```http
OPTIONS /api/messages/12 HTTP/1.1
Origin: http://127.0.0.1:8080
Access-Control-Request-Method: PATCH
Access-Control-Request-Headers: authorization, content-type
```

The response states allowed methods and headers. `Vary: Origin` tells caches that the response depends on origin. CORS is not authentication and does not stop non-browser clients; protected routes still require a token. `localhost` and `127.0.0.1` are separate origins even when both resolve to the same machine.

# 27. Temporary frontend

The test frontend is current implemented code, despite its intentionally minimal status. Neither file introduces a framework or build step.

`index.html` contains two top-level states: `login-view` with username/password inputs and `app-view`, initially hidden. The application view has a top bar with the current user, WebSocket state, reconnect, and logout; a sidebar with the conversation list plus direct/group creation forms; and a chat panel. The panel contains title/details, owner/member group controls, the live message list, typing indicator, reply preview, text composer, and JPEG/PNG/WebP file input. `role="alert"`, `role="status"`, `aria-live`, labels, and the visually hidden message label provide basic accessibility semantics.

`style.css` establishes the color variables and base typography, a centered login card, top bar, and a two-column `.workspace`. It styles conversation active/unread/online indicators; own messages separately from received messages; message metadata, images, reply summaries, reactions and selected reactions; group controls; connection states; typing; the composer and file label; hidden reply state; and a `.visually-hidden` accessibility utility. Its responsive media rule collapses the workspace for narrower screens. CSS changes presentation only; permissions still come from the backend.

`script.js` is a single explicit client module. Its global state includes the token/current user, user and conversation collections, active conversation id, messages, online user ids, typing users/timers, WebSocket, local typing state/timer, reply target, and Blob object URLs.

## 27.1 Utility and rendering functions

| Function | Responsibility |
|---|---|
| `showNotice` | display success/error text |
| `errorMessage` | normalize thrown values |
| `apiRequest` | construct fetch, Bearer/JSON headers, parse result, throw API message |
| `activeConversation` | return selected conversation |
| `displayName` | prefer display name, fall back to username |
| `conversationName` | derive General/direct/group label |
| `directConversationIsOnline` | inspect other direct participant against online set |
| `renderUserChoices` | rebuild direct/group user choices |
| `renderConversations` | rebuild clickable conversation list |
| `renderConversationHeader` | show title, participants, ownership controls, presence |
| `formatDate` | present stored timestamp in local format |
| `reactionBelongsToCurrentUser` | check a grouped reaction's public users |
| `summarizeReply` | compact text/image reply preview |
| `revokeImageObjectUrls` | release browser Blob URLs |
| `loadProtectedImage` | authenticated fetch, Blob, object URL, assign image source |
| `renderMessages` | create safe DOM for messages, replies, media, actions, reactions |
| `renderTypingIndicator` | show current remote typers |
| `setComposerEnabled` | enable only when a conversation is usable |

The renderer builds DOM nodes and assigns user text with safe text properties. It does not insert password, token, or server filesystem path data.

## 27.2 Conversation and WebSocket functions

`selectConversation(conversationId)` stops typing, clears reply, revokes old Blob URLs, updates selection, fetches history, and rerenders. `setConnectionState` presents connecting/online/offline state. `sendWebSocketEvent` sends only if the socket is open.

`connectWebSocket()` closes/replaces prior state, opens the configured URL, sends authenticate on `open`, routes `message` to `handleWebSocketMessage`, and updates UI on error/close. `handleWebSocketMessage` parses event JSON and switches over authenticated, snapshot, presence, typing, message mutations, reactions, and errors. A reaction event finds its message id and replaces only `message.reactions`; create/update events use `upsertMessage`. `updateRemoteTyping` maintains expiry. `upsertMessage` replaces or appends by id, preventing HTTP-response plus WebSocket duplicate display.

## 27.3 Composer and mutation functions

`stopSendingTyping` sends stop once and clears the timer. `handleTypingInput` implements start/debounce. `chooseReply` and `clearReply` manage reply UI. `sendTextMessage` posts JSON and upserts the authoritative response. `uploadImage` posts raw file bytes with `Content-Type` and `X-Filename`.

`editMessage` prompts for replacement text and PATCHes. `deleteMessage` confirms and DELETEs. `setReaction` PUTs, and `toggleReaction` chooses PUT or DELETE based on current user's reaction.

`refreshConversations` loads users/conversations and preserves a preferred selection when possible. `createDirectConversation`, `createGroup`, and `runGroupRequest` wrap the corresponding API routes. `askForUsername` gathers a username for member/owner actions.

`login` stores successful state, reveals the application, loads data, and connects WebSocket. `resetApplication` closes the socket, clears timers/Blob URLs/state, and returns to login. `logout` calls HTTP logout while the token is still available, then resets regardless so local credentials are removed.

The file's event-listener section connects forms, buttons, file input, composer input/blur, and window cleanup to these named functions.

# 28. Authenticated image display

Plain `<img src="protected-url">` cannot attach AirMes's custom `Authorization: Bearer ...` header. The HTML image fetch would therefore receive 401.

The implemented chain is:

```text
fetch(image URL, Authorization header)
    -> Response.blob()
    -> URL.createObjectURL(blob)
    -> img.src = temporary blob URL
```

`loadProtectedImage` checks the HTTP result, converts the bytes to a browser `Blob`, creates an origin-local object URL, records it, and assigns it to the image element. `revokeImageObjectUrls` calls `URL.revokeObjectURL` when history is rerendered, the conversation changes, or application state resets. Revocation lets the browser release retained bytes and prevents a long-running chat UI from accumulating object URLs.

# 29. Tests

The project uses Python `unittest`. Test code patches module configuration to a temporary directory/database, calls `initialize_database`, and restores state during teardown. HTTP integration cases bind port 0 so the operating system chooses an unused port. Realtime tests similarly use isolated listeners and real WebSocket clients. The development `backend/airmes.db` and media directory are not used.

| Module | Primary coverage |
|---|---|
| `test_passwords.py` | salt variability, correct verification, rejection |
| `test_users.py` | create/list/public-private fields, duplicate/delete behavior |
| `test_conversations.py` | General access, direct creation/reuse/list/access |
| `test_groups.py` | ownership, members, rename, transfer, leave, deletion restrictions |
| `test_http_server.py` | health/login/session routes, routing, auth, conversations/messages |
| `test_message_features.py` | replies, edit/delete permissions, reactions and cascades |
| `test_images.py` | signatures, size, upload/retrieval/auth, cleanup |
| `test_realtime.py` | auth, presence, multiple connections, filtering, typing, logout closure |
| `test_cors.py` | allowed/disallowed origin and preflight behavior |

Representative unit tests call domain functions directly to make rules obvious. Integration helpers start a server in a thread, create users through production functions, issue HTTP requests, inspect responses, and shut down in `finally`/cleanup. Realtime tests authenticate multiple clients, provoke HTTP mutations or socket typing, and assert which client receives which event.

Isolation matters because tests can freely delete users, transfer owners, remove media, or restart servers without damaging a student's development data. Temporary paths also make outcomes repeatable and expose accidental dependence on the shell's working directory.

# 30. Complete networking theory mapping

| Concept | Definition | Where AirMes demonstrates it |
|---|---|---|
| client-server | clients request service from a central server | browser to AirMes processes |
| IP address | network-layer host/interface identifier | `127.0.0.1`; LAN would use `192.168.x.x` |
| localhost | name for the local host | alternate allowed frontend origin |
| port | transport endpoint number | 8080 static, 8000 HTTP, 8001 WS |
| socket | OS communication endpoint | HTTP and WebSocket listening servers |
| TCP | reliable ordered byte stream | carrier for HTTP and WebSocket |
| HTTP | stateless request/response application protocol | persistent mutations and queries |
| header | HTTP metadata separate from body | Authorization, Content-Type, Length, Origin |
| status code | three-digit result category | 200, 201, 400, 401, 403, 404, 409, 413 |
| JSON | UTF-8 structured text format | API bodies and WS events |
| binary body | uninterpreted bytes | raw image upload/download |
| persistent connection | transport reused/kept open | WebSocket lives across events |
| WebSocket | framed full-duplex application protocol | notifications, typing, presence |
| CORS | browser permission for cross-origin response access | local port 8080 to port 8000 |
| authentication | establishing identity | password login, token lookup |
| authorization | deciding allowed action | membership and authorship/ownership checks |
| HTTP vs HTTPS | plaintext vs HTTP protected by TLS | current HTTP is plaintext; HTTPS is recommended |
| WS vs WSS | plaintext vs TLS WebSocket | current WS is plaintext; WSS is recommended |

TCP gives ordered reliable delivery for one connection, but it does not make an application mutation durable. SQLite commit does that. HTTP is logically stateless between requests; AirMes adds an opaque session token so the server can associate requests with a user. WebSocket keeps an authenticated connection for server-initiated delivery, but membership is still checked at each relevant event.

# 31. LAN deployment

![Figure 31.1 - A second computer connecting over a LAN](bible_diagrams/16_lan_deployment.svg)

Current defaults bind both application servers to `127.0.0.1`, so another computer cannot connect. A LAN demonstration would require explicit changes outside the current defaults: bind the listeners to the server's LAN interface or `0.0.0.0`; find Xavier's address such as `192.168.1.20`; configure Bob's frontend HTTP and WS base URLs to that address; serve the frontend on a reachable interface; add the actual frontend origin to CORS; and permit the selected ports through the host firewall.

Bob must use `http://192.168.1.20:8000` and `ws://192.168.1.20:8001`, not `127.0.0.1` (which would mean Bob's own PC). The machines need routable LAN connectivity through Wi-Fi/Ethernet and must not be isolated by guest-network policy.

Exposing these plaintext services lets observers on an untrusted network capture passwords, bearer tokens, messages, and images. LAN reachability is therefore a controlled demonstration configuration, not production security.

# 32. Security

## 32.1 Implemented protections

- Passwords use per-password random salts and PBKDF2-HMAC-SHA256 with 600,000 iterations.
- Verification uses `compare_digest` and login does not reveal whether username or password was wrong.
- Session tokens use `secrets.token_urlsafe(32)` and are required on protected HTTP and the first WS message.
- Public serializers omit password hashes, tokens, and filesystem paths.
- Conversation membership, message authorship, and group ownership are checked server-side.
- Image reads are authenticated and membership-protected.
- Server-generated UUID filenames and basename sanitization limit path traversal.
- SQL uses parameter placeholders.
- CORS restricts which configured browser origins may read responses.
- Registry/session locks protect shared in-process collections.

## 32.2 Known limitations

HTTP and WS are plaintext; there is no TLS. Sessions have no expiry, rotation, or persistent revocation store. Process-local state does not support multiple backend processes. There is no login rate limiting, CSRF-specific mechanism, audit log, content scanning, quota, database encryption, backup automation, or production-grade HTTP framework. SQLite and the local filesystem are single-host resources. Signature checking confirms a supported-looking format but is not complete image decoding or malware detection.

## 32.3 Recommended TLS boundary (not implemented)

![Figure 32.1 - Planned HTTPS/WSS reverse-proxy deployment](bible_diagrams/17_tls_reverse_proxy.svg)

A production-like deployment would place a TLS reverse proxy on port 443. The browser would use HTTPS and WSS to the proxy; it would terminate TLS with a trusted certificate and forward private traffic to AirMes ports. The proxy would need correct WebSocket upgrade forwarding, body limits, timeouts, and security headers. AirMes does not contain this proxy or certificate configuration; the diagram is a deployment model only.

# 33. Failure scenarios and complete end-to-end scenarios

## 33.1 Failure behavior

| Situation | Detection point | Observable outcome | Persistent effect |
|---|---|---|---|
| wrong password | `verify_password` in login | 401 JSON | none |
| invalid/expired-by-restart session | session lookup | 401; WS auth error/close | none |
| malformed JSON | request-body parser/handler | 400 JSON | none |
| unknown route | method dispatcher | 404 JSON | none |
| unsupported method/path combination | dispatcher | 404 or method-specific rejection | none |
| inaccessible conversation | `user_can_access_conversation` | 403/404-style domain response | none |
| non-owner group action | `_require_group_owner` | 403 | none |
| missing message | message selection | 404 | none |
| image exceeds 5 MiB | length guard | 413 before normal processing | none |
| invalid image signature | `detect_image_format` | 400 | no retained file/row |
| media file missing | protected image handler | not-found response | metadata remains until another mutation |
| WebSocket disconnect | library loop/finally | registry cleanup; last socket -> offline | none |
| backend restart | process termination | tokens/sockets/presence lost | SQLite/media retained |

## 33.2 Scenario 1 - Xavier logs in

Frontend `login` sends JSON by HTTP POST to `/api/login`. The handler reads fields, `get_user_by_username` performs a parameterized `SELECT`, `verify_password` derives and compares the candidate, and `create_session` inserts token -> user id under a lock. HTTP returns 200 with public user and token. No filesystem operation occurs. The browser refreshes users/conversations and opens WS, then sends `authenticate`; the backend registers and returns `authenticated` plus `presence_snapshot`.

## 33.3 Scenario 2 - Xavier sends a General message

`sendTextMessage` sends `POST /api/conversations/{general_id}/messages` with `{content, reply_to_id?}` and Bearer token. General access is implicit. `create_message` executes an `INSERT` into `messages`, commits, and returns the serialized row. HTTP returns 201. `message_created` is published to every authenticated connection whose current access function accepts General. Xavier's `upsertMessage` may observe both HTTP and WS copies but keeps one id.

## 33.4 Scenario 3 - Bob receives the General message

Bob has already authenticated a socket. The broadcast snapshot contains his connection; `user_can_access_conversation` sees type `general` and returns true. `_send_event` acquires Bob connection's send lock and transmits JSON. `handleWebSocketMessage` recognizes `message_created`, `upsertMessage` adds/replaces, and `renderMessages` updates the DOM. Bob makes no SQL request for this notification.

## 33.5 Scenario 4 - Xavier creates a direct conversation

`createDirectConversation` sends `POST /api/conversations/direct` with Bob's username. The handler authenticates, resolves Bob through `get_user_by_username`, rejects self-conversation, then calls `create_or_get_direct_conversation(user_id, target_user_id)`. That service searches for exactly the two-member direct and either returns it (200) or inserts conversation + two member rows (201). The client refreshes/selects it. There is no dedicated direct-creation WebSocket event.

## 33.6 Scenario 5 - Xavier sends Bob an image

`uploadImage` sends raw bytes to `/api/conversations/{id}/images` with Bearer, real browser MIME, and `X-Filename`. The server validates length, access, signature, and display basename. `write_image_file` creates a UUID filename under `backend/media`; `create_image_message` inserts metadata and commits. Failure removes the new file. Success returns 201 and broadcasts `message_created` only to current direct members. Bob later fetches the protected image bytes with Bearer and creates a Blob URL.

## 33.7 Scenario 6 - Bob reacts with a heart

`toggleReaction` determines Bob has no heart and calls `setReaction`. HTTP PUT `/api/messages/{id}/reaction` carries a JSON heart. The handler authenticates, loads the message, checks direct membership, and calls the reaction upsert. SQLite inserts/replaces Bob's pair and commits. HTTP returns the full current message. `reaction_updated` carries the conversation id, message id, and current reactions; other clients patch that field and rerender.

## 33.8 Scenario 7 - Xavier edits a message

`editMessage` obtains new text and PATCHes `/api/messages/{id}`. `edit_message` finds it, requires `sender_id == Xavier`, requires type text, updates `content` and `edited_at`, and commits. A full updated message is returned and broadcast as `message_updated`. Bob replaces the existing id; creation time remains stable.

## 33.9 Scenario 8 - Xavier deletes a message

`deleteMessage` confirms then DELETEs `/api/messages/{id}`. The service requires authorship, deletes the row, commits, and removes an image file if applicable. SQLite cascades reactions and nulls replies. HTTP returns deletion metadata; WS `message_deleted` supplies conversation/message ids. Clients filter it from local history.

## 33.10 Scenario 9 - Xavier creates a group

`createGroup` POSTs `/api/groups` with a name. `create_group` inserts conversation type group, Xavier membership, and owner row in one transaction. HTTP returns 201 with the serialized conversation. The client refreshes and selects it. This action itself has no generic WS “group created” event.

## 33.11 Scenario 10 - Xavier adds Bob

The owner UI obtains Bob's username and `runGroupRequest` POSTs `/api/groups/{id}/members`. `_require_group_owner` verifies Xavier; `_get_user_id` finds Bob; membership is inserted and committed. The response reflects current group state. Subsequent message/typing broadcasts include Bob because each event re-checks membership.

## 33.12 Scenario 11 - Xavier transfers ownership

POST `/api/groups/{id}/owner` names Bob. The service verifies Xavier owns the group and Bob is already a member, then updates `group_owners.owner_id` and commits. Xavier remains in `conversation_members`. Bob now may rename/add/remove/delete; Xavier may leave but may no longer perform owner-only actions.

## 33.13 Scenario 12 - Bob starts typing

`handleTypingInput` sends WS `{type:"typing_start", conversation_id}` and resets its 1.5-second timer. `_handle_typing_event` verifies Bob still has access and relays a public Bob identity to other eligible connections, not to the originating connection. Xavier's `updateRemoteTyping` records it and renders an indicator. Timer/input termination sends `typing_stop`; no SQL/filesystem work occurs.

## 33.14 Scenario 13 - Bob closes his browser

The WebSocket closes. `handle_websocket_connection` reaches `finally`, `_unregister_connection` removes exactly that object, and only if no Bob connections remain does `_broadcast_presence(..., False)` send offline. Session token remains in the in-memory dictionary unless logout occurs; closing a browser is not server logout.

## 33.15 Scenario 14 - Xavier logs out

`logout` POSTs `/api/logout` with Xavier's current Bearer token. The handler gets both token and user id, deletes that exact session, and calls `close_connections_for_session(token)`. Sockets created with another Xavier token are untouched. The closing socket triggers normal registry/presence rules. HTTP returns success; the frontend clears token/state/timers/Blob URLs and shows login.

# 34. Module dependency map

![Figure 34.1 - Production module dependencies](bible_diagrams/15_module_dependencies.svg)

`server` is the composition root: it creates the HTTP and realtime servers after database initialization. `http_server` is the request adapter and calls sessions plus domain modules. `realtime` calls sessions/users/conversations and is called by HTTP for publication or token-specific closure. `users` calls passwords and database. `conversations`, `groups`, and `messages` call database; group/message cleanup calls media. `config` supplies paths, listeners, image size, and CORS origins.

Dependencies generally point inward from transport adapters to business/storage helpers. There is one intentional bridge from HTTP to realtime notification functions. Domain modules do not know browser DOM details or start servers.

# 35. Function index

This index covers every project-defined production Python function/method and every named JavaScript function. “DB” means SQLite read/write; “FS” filesystem; “WS” WebSocket output; “mem” process-local state.

## 35.1 Backend functions and methods

| Function | File | Purpose / called by | Side effects |
|---|---|---|---|
| `create_argument_parser()` | `backend/admin_cli.py` | build CLI; `main` | none |
| `run_create_user_command(username)` | admin_cli | prompt/create; `main` | console, DB through user service |
| `run_list_users_command()` | admin_cli | list public users; `main` | console, DB read |
| `run_delete_user_command(username)` | admin_cli | delete/report; `main` | console, DB |
| `main(argument_list=None)` | admin_cli | initialize and dispatch; module guard | DB initialization, console |
| `_get_conversation_participants(connection, conversation_id)` | conversations | serialize members; serializer | DB read |
| `_conversation_from_row(connection, row)` | conversations | canonical conversation; public functions | DB reads |
| `get_conversation(conversation_id)` | conversations | fetch one; group/HTTP code | DB read |
| `_find_direct_conversation(connection, user_id, other_user_id)` | conversations | exact-pair lookup; direct creator | DB read |
| `create_or_get_direct_conversation(user_id, other_user_id)` | conversations | reuse/create direct; HTTP | DB read/write |
| `list_user_conversations(user_id)` | conversations | visible list; HTTP | DB read |
| `user_can_access_conversation(user_id, conversation_id)` | conversations | authorization; HTTP/realtime | DB read |
| `get_database_connection()` | database | configured connection; domain modules | opens DB connection |
| `initialize_database()` | database | schema + General; server/CLI/tests | DB DDL/write |
| `_get_group_row(connection, group_id)` | groups | group validation; group functions | DB read |
| `_require_group_owner(connection, group_id, user_id)` | groups | ownership guard; group functions | DB read / may raise |
| `_get_user_id(connection, username)` | groups | resolve target; member/owner functions | DB read / may raise |
| `create_group(owner_id, name)` | groups | group/member/owner transaction; HTTP | DB write |
| `add_group_member(group_id, owner_id, username)` | groups | owner adds user; HTTP | DB write |
| `remove_group_member(group_id, owner_id, username)` | groups | owner removes non-owner; HTTP | DB write |
| `rename_group(group_id, owner_id, new_name)` | groups | owner renames; HTTP | DB write |
| `transfer_group_ownership(group_id, owner_id, new_owner_username)` | groups | change owner; HTTP | DB write |
| `leave_group(group_id, user_id)` | groups | non-owner leaves; HTTP | DB write |
| `delete_group(group_id, owner_id)` | groups | owner deletes/cascades; HTTP | DB write, FS cleanup |
| `send_cors_headers(include_preflight_headers=False)` | http_server | CORS headers; response helpers/OPTIONS | socket output |
| `send_json_response(status_code, data)` | http_server | framed JSON; handlers | socket output |
| `send_binary_response(content_type, data, filename)` | http_server | 200 image bytes; image handler | socket output |
| `do_OPTIONS()` | http_server | CORS preflight; stdlib server | socket output |
| `read_json_request_body()` | http_server | length/decode/parse; handlers | socket input |
| `do_GET()` | http_server | GET routing; stdlib server | DB/FS reads, response |
| `do_POST()` | http_server | POST routing; stdlib server | varied mutations/output |
| `do_DELETE()` | http_server | DELETE routing; stdlib server | DB/FS mutations/output |
| `do_PATCH()` | http_server | edit routing; stdlib server | DB mutation/output |
| `do_PUT()` | http_server | reaction routing; stdlib server | DB mutation/output |
| `get_message_route_conversation_id()` | http_server | parse history/text path; dispatch | none |
| `get_image_upload_conversation_id()` | http_server | parse image upload path; dispatch | none |
| `get_group_route()` | http_server | parse group id/action; dispatch | none |
| `get_message_resource_route()` | http_server | parse message id/action; dispatch | none |
| `read_image_request_body()` | http_server | enforce length/read bytes; upload | socket input |
| `handle_login_request()` | http_server | verify/create session | DB read, mem write, response |
| `handle_logout_request()` | http_server | revoke token/socket | mem write, WS close, response |
| `handle_list_conversations_request()` | http_server | authorized list | DB read, response |
| `handle_create_direct_conversation_request()` | http_server | validate/create direct | DB write, response |
| `handle_get_messages_request(conversation_id)` | http_server | access/history | DB read, response |
| `handle_create_message_request(conversation_id)` | http_server | persist text/publish | DB write, response, WS |
| `handle_create_image_request(conversation_id)` | http_server | store image row/file/publish | DB, FS, response, WS |
| `handle_get_image_request(message_id)` | http_server | protected binary read | DB/FS read, response |
| `handle_edit_message_request(message_id)` | http_server | author edit/publish | DB write, response, WS |
| `handle_delete_message_request(message_id)` | http_server | author delete/publish | DB/FS write, response, WS |
| `handle_set_message_reaction_request(message_id)` | http_server | upsert/publish | DB write, response, WS |
| `handle_remove_message_reaction_request(message_id)` | http_server | delete/publish | DB write, response, WS |
| `send_message_error_response(error)` | http_server | map message errors | response |
| `read_required_text_field(field_name)` | http_server | parse required JSON string | socket input/possible response |
| `handle_create_group_request()` | http_server | create group | DB write, response |
| `handle_add_group_member_request(group_id)` | http_server | owner add | DB write, response |
| `handle_remove_group_member_request(group_id)` | http_server | owner remove | DB write, response |
| `handle_rename_group_request(group_id)` | http_server | owner rename | DB write, response |
| `handle_transfer_group_ownership_request(group_id)` | http_server | owner transfer | DB write, response |
| `handle_leave_group_request(group_id)` | http_server | member leave | DB write, response |
| `handle_delete_group_request(group_id)` | http_server | owner delete | DB/FS write, response |
| `send_group_error_response(error)` | http_server | map group errors | response |
| `get_authenticated_session()` | http_server | Bearer -> token/user | mem read |
| `require_authenticated_user_id()` | http_server | auth guard | mem read/possible response |
| `send_missing_login_fields_response()` | http_server | standard 400 | response |
| `send_unauthorized_response()` | http_server | standard 401 | response |
| `create_http_server(host, port)` | http_server | construct threaded listener; server/tests | binds socket |
| `detect_image_format(image_data)` | media | signature detection; upload | none |
| `sanitize_display_filename(filename)` | media | safe display basename; upload | none |
| `write_image_file(image_data, image_format)` | media | UUID storage; upload | FS write |
| `get_stored_image_path(stored_filename)` | media | configured path; retrieval/cleanup | none |
| `remove_image_file(stored_filename)` | media | best-effort cleanup | FS delete |
| `_public_sender_from_row(row)` | messages | public author; serializer | none |
| `_get_reply_summary(connection, reply_to_id)` | messages | compact reply; serializer | DB read |
| `_public_image_from_row(row)` | messages | safe image metadata; serializer | none |
| `_get_message_reactions(connection, message_id)` | messages | grouped reactions; serializer | DB read |
| `_message_from_row(connection, row)` | messages | canonical model; message functions | DB reads |
| `_select_message(connection, message_id)` | messages | common select; message functions | DB read |
| `get_message(message_id)` | messages | fetch canonical message; HTTP | DB read |
| `create_message(conversation_id, sender_id, content, reply_to_id=None)` | messages | insert text; HTTP | DB write |
| `get_messages(conversation_id)` | messages | ordered history; HTTP | DB read |
| `edit_message(message_id, user_id, new_content)` | messages | author text edit; HTTP | DB write |
| `delete_message(message_id, user_id)` | messages | author delete; HTTP | DB write, FS cleanup |
| `create_image_message(conversation_id, sender_id, stored_filename, display_filename, content_type, reply_to_id=None)` | messages | insert image metadata; HTTP | DB write |
| `get_image_file_information(message_id)` | messages | internal media locator; HTTP | DB read |
| `set_message_reaction(message_id, user_id, reaction)` | messages | one-user upsert; HTTP | DB write |
| `remove_message_reaction(message_id, user_id)` | messages | remove pair; HTTP | DB write |
| `hash_password(password)` | passwords | PBKDF2 representation; users | secure randomness, CPU |
| `verify_password(password, stored_password_hash)` | passwords | robust comparison; login | CPU |
| `_public_realtime_user(user_id)` | realtime | safe user for events | DB read |
| `_send_event(connection, event)` | realtime | locked JSON send | WS output |
| `_send_error(websocket, error_message)` | realtime | protocol error | WS output |
| `_connection_snapshot()` | realtime | copy registry | mem read |
| `_register_connection(websocket, user_id, session_token)` | realtime | add/live transition | mem write |
| `_unregister_connection(connection)` | realtime | remove/offline transition | mem write |
| `_broadcast_presence(user_id, online)` | realtime | presence fan-out | DB read, WS output |
| `broadcast_conversation_event(conversation_id, event)` | realtime | current-access fan-out | DB reads, WS output |
| `close_connections_for_session(session_token)` | realtime | exact-token closure; logout | WS close |
| `_read_client_event(raw_message)` | realtime | safe JSON object parse | none |
| `_authenticate_connection(websocket)` | realtime | first-message auth/register/snapshot | mem read/write, DB read, WS |
| `_handle_typing_event(connection, event)` | realtime | validate/filter/relay | DB reads, WS output |
| `handle_websocket_connection(websocket)` | realtime | lifecycle loop/cleanup | mem, WS |
| `create_realtime_server(host, port)` | realtime | construct listener; server/tests | binds socket |
| `create_session(user_id)` | sessions | new token mapping; login | randomness, mem write |
| `get_session_user_id(token)` | sessions | resolve token; HTTP/WS | mem read |
| `delete_session(token)` | sessions | revoke exact token; logout | mem write |
| `main()` | server | compose/start/stop services; module guard | DB, sockets, thread, console |
| `create_user(username, display_name, password)` | users | validate/hash/insert; CLI/tests | DB write |
| `list_users()` | users | public ordered list; CLI/HTTP | DB read |
| `get_user_by_username(username)` | users | private login record; HTTP | DB read |
| `get_public_user_by_id(user_id)` | users | safe public record; serializers | DB read |
| `delete_user(username)` | users | remove subject to owner restriction; CLI | DB write |

## 35.2 Frontend functions

| Function | Lines (approx.) | Called by / purpose | Side effects |
|---|---:|---|---|
| `showNotice(message, isError = false)` | 55 | UI operations; status/error | DOM |
| `errorMessage(error)` | 60 | catch blocks; normalize | none |
| `apiRequest(path, method = "GET", body = null)` | 64 | all HTTP features; fetch wrapper | network |
| `activeConversation()` | 84 | render/mutations; selected model | none |
| `displayName(user)` | 88 | renderers; label fallback | none |
| `conversationName(conversation)` | 95 | list/header | none |
| `directConversationIsOnline(conversation)` | 103 | conversation UI | none |
| `renderUserChoices()` | 112 | refresh/login | DOM |
| `renderConversations()` | 129 | refresh/presence/select | DOM |
| `renderConversationHeader()` | 157 | select/presence | DOM |
| `formatDate(timestamp)` | 189 | message renderer | none |
| `reactionBelongsToCurrentUser(reactionGroup)` | 193 | reaction buttons | none |
| `summarizeReply(reply)` | 197 | reply renderer | none |
| `revokeImageObjectUrls()` | 205 | rerender/reset | Blob URL cleanup |
| `loadProtectedImage(message, imageElement)` | 212 | message renderer | HTTP, Blob URL, DOM |
| `renderMessages()` | 235 | history/events | DOM, protected fetches |
| `renderTypingIndicator()` | 342 | typing changes | DOM |
| `setComposerEnabled(enabled)` | 352 | selection/reset | DOM |
| `selectConversation(conversationId)` | 359 | conversation click | HTTP, state, DOM |
| `setConnectionState(state, label)` | 387 | WS callbacks | DOM |
| `sendWebSocketEvent(event)` | 393 | auth/typing | WS output |
| `connectWebSocket()` | 401 | login/reconnect | WS lifecycle |
| `handleWebSocketMessage(event)` | 458 | WS message callback | state, DOM |
| `updateRemoteTyping(event)` | 516 | WS typing events | timers/state/DOM |
| `upsertMessage(message)` | 530 | HTTP + WS mutations | state/DOM |
| `stopSendingTyping()` | 541 | send/select/logout | timer, WS |
| `handleTypingInput()` | 552 | composer input | timer, WS |
| `chooseReply(message)` | 569 | reply action | state/DOM |
| `clearReply()` | 578 | cancel/send/reset | state/DOM |
| `sendTextMessage(event)` | 584 | composer submit | HTTP/state/DOM |
| `uploadImage()` | 609 | file action | HTTP/state/DOM |
| `editMessage(message)` | 646 | edit action | prompt, HTTP/state |
| `deleteMessage(message)` | 659 | delete action | confirm, HTTP/state |
| `setReaction(messageId, reaction)` | 672 | toggle helper | HTTP/state |
| `toggleReaction(message, reaction)` | 681 | reaction click | HTTP/state |
| `refreshConversations(preferredConversationId = activeConversationId)` | 695 | login/group/direct | HTTP/state/DOM |
| `createDirectConversation(event)` | 714 | direct form | HTTP/state |
| `createGroup(event)` | 729 | group form | HTTP/state |
| `runGroupRequest(path, method, body = null, preferredConversationId = activeConversationId)` | 747 | group controls | HTTP/state |
| `askForUsername(action)` | 757 | group controls | prompt |
| `login(event)` | 762 | login form | HTTP/state/WS/DOM |
| `resetApplication()` | 798 | logout/failure | state/timers/WS/Blob/DOM |
| `logout()` | 823 | logout button | HTTP then reset |

The two tables above index 154 production callables: 111 Python functions/methods and 43 named JavaScript functions. Class declarations and exception types are documented in their module chapters but are not counted as functions.

## 35.3 Test callable index

The test suite defines another 122 functions/methods: 86 `test_...` cases and 36 fixture/helper methods. `unittest` calls each `setUp`, test, and `tearDown`; individual tests call the listed request/login/construction helpers. Their effects are confined to temporary SQLite/media paths, loopback test servers, in-memory sessions/sockets, and assertions. The lists below are complete and preserve the exact source names.

### `test_conversations.py` (8)

```text
setUp; tearDown; test_initialization_creates_exactly_one_general_conversation;
test_every_user_can_list_general; test_direct_conversation_is_visible_only_to_its_members;
test_messages_are_persistent_and_ordered_oldest_first;
test_deleting_sender_preserves_message_with_null_sender;
test_foreign_keys_are_enabled_for_every_connection
```

### `test_cors.py` (8)

```text
setUp; tearDown; request; test_allowed_origin_preflight_includes_required_permissions;
test_second_allowed_origin_is_accepted; test_allowed_origin_appears_on_actual_api_response;
test_unknown_origin_receives_no_cors_permission_headers;
test_request_without_origin_behaves_normally
```

### `test_groups.py` (14)

```text
setUp; tearDown; create_test_group; test_creator_becomes_owner_and_member;
test_empty_group_name_is_rejected; test_owner_adds_member_once_and_non_owner_cannot_add;
test_removing_member_revokes_access_but_preserves_messages;
test_only_owner_can_rename_group;
test_ownership_transfer_requires_member_and_keeps_old_owner;
test_member_can_leave_but_owner_cannot;
test_only_owner_can_delete_and_cascades_clean_related_rows;
test_deleting_non_owner_preserves_historical_message;
test_owner_deletion_is_blocked_until_transfer;
test_group_operations_reject_general_and_direct_conversations
```

### `test_http_server.py` (33)

```text
setUp; tearDown; send_request; log_in; test_health_endpoint_returns_ok;
test_successful_login; test_separate_logins_create_different_tokens;
test_incorrect_password_returns_unauthorized; test_unknown_username_returns_unauthorized;
test_missing_login_fields_return_bad_request; test_malformed_json_returns_bad_request;
test_list_users_requires_authentication; test_list_users_rejects_an_invalid_token;
test_list_users_returns_non_sensitive_fields_with_valid_token;
test_me_returns_the_authenticated_user; test_logout_invalidates_the_session_token;
test_session_tokens_are_not_stored_in_sqlite;
test_conversation_endpoints_require_authentication;
test_general_conversation_is_listed_and_stores_messages; test_empty_message_is_rejected;
test_direct_conversation_is_created_once_for_the_same_pair;
test_direct_conversation_rejects_self_and_unknown_user;
test_non_member_cannot_read_or_send_direct_messages;
test_direct_conversation_members_can_send_and_read_messages;
test_unknown_conversation_returns_not_found;
test_group_members_can_message_and_non_members_cannot;
test_group_owner_actions_and_leave_routes;
test_reply_edit_delete_and_reaction_endpoints;
test_cross_conversation_and_missing_replies_are_rejected;
test_message_mutation_endpoints_require_authentication;
test_unknown_route_returns_not_found;
test_malformed_resource_ids_return_clean_not_found_errors;
test_known_route_with_wrong_method_is_rejected
```

### `test_images.py` (17)

```text
setUp; tearDown; request; json_request; log_in; upload;
create_direct_conversation; create_group;
test_supported_uploads_history_and_raw_retrieval;
test_invalid_empty_mismatched_and_oversized_uploads_are_rejected;
test_upload_requires_authentication_and_conversation_access;
test_non_member_cannot_retrieve_direct_image;
test_filename_is_display_only_and_cannot_control_storage_path;
test_text_reply_reaction_and_image_edit_policy;
test_deleting_image_and_group_removes_files;
test_cleanup_failure_does_not_undo_database_deletions;
test_database_failure_after_write_removes_new_file
```

### `test_message_features.py` (13)

```text
setUp; tearDown; test_reply_appears_in_history_without_recursive_data;
test_invalid_and_cross_conversation_replies_are_rejected;
test_deleting_original_preserves_reply_and_clears_reference;
test_sender_edits_message_and_created_timestamp_stays_unchanged;
test_non_sender_and_empty_edits_are_rejected;
test_sender_deletes_message_and_non_sender_cannot;
test_all_allowed_reactions_replace_one_user_row;
test_multiple_users_react_and_one_user_removes_reaction;
test_unsupported_reaction_and_private_non_member_are_rejected;
test_group_member_can_react_but_non_member_cannot;
test_deleting_message_cascades_reactions_without_sensitive_data
```

### `test_passwords.py` (3)

```text
test_random_salts_produce_different_hashes;
test_incorrect_password_fails_verification;
test_malformed_hashes_fail_safely
```

### `test_realtime.py` (19)

```text
setUp; tearDown; request; json_request; log_in; open_websocket;
authenticate_websocket; receive_type; drain; assert_no_event_type;
create_direct; create_group_with_bob;
test_authentication_errors_and_unknown_events_are_safe;
test_presence_snapshot_and_first_last_connection_transitions;
test_general_direct_and_group_message_recipients;
test_image_edit_reaction_and_delete_events;
test_typing_access_for_general_direct_and_group;
test_removed_and_departed_group_members_stop_receiving_events;
test_logout_closes_only_connections_for_matching_session
```

### `test_users.py` (7)

```text
setUp; tearDown; test_create_user_stores_a_hash_instead_of_plaintext;
test_duplicate_username_is_rejected;
test_empty_username_and_password_are_rejected;
test_list_users_does_not_expose_password_hashes;
test_delete_existing_and_missing_users
```

The full project index therefore covers 276 named callables: 154 production functions/methods plus 122 test functions/helpers.

# 36. HTTP API reference

All responses use JSON unless the image retrieval route succeeds. Protected calls use `Authorization: Bearer <token>`. JSON requests use `Content-Type: application/json`. Route-level validation may return 400, authentication 401, permission 403, missing resource 404, conflict 409, or oversized image 413.

## 36.1 Core/session examples

```http
GET /api/health

200
{"status":"ok"}
```

```http
POST /api/login
Content-Type: application/json

{"username":"xavier","password":"secret"}
```

Success is 200 with `token` and public `user`. Logout is `POST /api/logout` with Bearer and returns 200. `GET /api/me` returns the authenticated public user. `GET /api/users` returns public users only.

## 36.2 Conversation/message examples

```http
POST /api/conversations/direct
Authorization: Bearer <token>
Content-Type: application/json

{"username":"bob"}
```

The result is 201 if created or 200 if reused. `GET /api/conversations` lists General plus memberships.

```http
POST /api/conversations/1/messages
Authorization: Bearer <token>
Content-Type: application/json

{"content":"Hello network class","reply_to_id":null}
```

Success 201 returns the canonical message. `GET` on the same `/messages` path returns ordered history. `PATCH /api/messages/42` with `{"content":"Corrected text"}` edits an authored text message. `DELETE /api/messages/42` deletes an authored message.

```http
PUT /api/messages/42/reaction
Authorization: Bearer <token>
Content-Type: application/json

{"reaction":"❤️"}
```

`DELETE` on the reaction path removes the caller's choice.

## 36.3 Image example

```http
POST /api/conversations/1/images
Authorization: Bearer <token>
Content-Type: image/png
X-Filename: diagram.png
Content-Length: <byte count>

<raw PNG bytes>
```

Success is 201. `GET /api/messages/{id}/image` returns protected bytes with the stored MIME type. There is no multipart form or Base64 JSON.

## 36.4 Group examples

| Method/path | Body | Rule | Success |
|---|---|---|---:|
| POST `/api/groups` | `{"name":"Project Team"}` | any authenticated user becomes owner/member | 201 |
| POST `/api/groups/{id}/members` | `{"username":"bob"}` | owner only | 200 |
| DELETE `/api/groups/{id}/members` | `{"username":"bob"}` | owner; cannot remove owner this way | 200 |
| POST `/api/groups/{id}/name` | `{"name":"New Name"}` | owner only | 200 |
| POST `/api/groups/{id}/owner` | `{"username":"bob"}` | owner; target already member | 200 |
| POST `/api/groups/{id}/leave` | none | member; owner must transfer/delete first | 200 |
| DELETE `/api/groups/{id}` | none | owner only | 200 |

The complete 22-route method/path/auth/status/function matrix appears in Section 12.4.

# 37. WebSocket protocol reference

Endpoint: `ws://127.0.0.1:8001`. Every frame described here is JSON text. The first client event must authenticate.

## 37.1 Client to server

| Type | Required fields | Persistence | Result |
|---|---|---:|---|
| `authenticate` | `token` | none | register or error/close |
| `typing_start` | integer `conversation_id` | none | filtered relay |
| `typing_stop` | integer `conversation_id` | none | filtered relay |

```json
{"type":"authenticate","token":"<token>"}
```

```json
{"type":"typing_start","conversation_id":3}
```

## 37.2 Server to client

| Type | Principal fields | Meaning |
|---|---|---|
| `authenticated` | `user` | first-message authentication succeeded |
| `presence_snapshot` | `users` | currently connected public users |
| `presence` | `user`, `online` | first/last connection transition |
| `typing_start` | `conversation_id`, `user` | member began/repeated typing |
| `typing_stop` | `conversation_id`, `user` | member stopped typing |
| `message_created` | `conversation_id`, `message` | committed HTTP create |
| `message_updated` | `conversation_id`, `message` | committed HTTP edit |
| `message_deleted` | `conversation_id`, `message_id` | committed HTTP delete |
| `reaction_updated` | `conversation_id`, `message_id`, `reactions` | committed reaction change |
| `error` | `error` | invalid authentication/event/input |

```json
{
  "type":"message_deleted",
  "conversation_id":3,
  "message_id":42
}
```

Server mutation notifications are produced by HTTP handlers after domain commit. General reaches all authenticated users; direct/group reach sockets whose user has current access. One user can hold multiple registered connections. Logout closes only connections carrying the exact revoked token.

# 38. Database reference

## 38.1 Schema summary

| Table | Primary key | Foreign keys | Important checks/uniqueness |
|---|---|---|---|
| `users` | `id` | none | `username UNIQUE NOT NULL`; hash non-null |
| `conversations` | `id` | none | type in general/direct/group; created non-null |
| `conversation_members` | `(conversation_id,user_id)` | both cascade | no duplicate member edge |
| `group_owners` | `conversation_id` | conversation cascade; owner restrict | one owner per group |
| `messages` | `id` | conversation cascade; sender/reply set null | type and text/image field consistency |
| `message_reactions` | `(message_id,user_id)` | both cascade | one choice per user/message |

## 38.2 Operational queries

AirMes uses parameter placeholders (`?`) for values. General access first reads conversation type. Direct reuse groups members and requires exactly the desired pair. Message history left-joins sender so a null author remains serializable. Reactions join users to return public identities. Group owner operations query the owner row inside the same connection used for the mutation.

Foreign keys must be enabled for every connection with `PRAGMA foreign_keys = ON`. Useful integrity diagnostics are:

```sql
PRAGMA foreign_key_check;
PRAGMA quick_check;
```

The first reports broken references; an empty result is healthy. The second returns `ok` for a structurally consistent database. Tests point `DATABASE_PATH` at temporary files, so these commands against development data are separate from test fixtures.

# 39. Professor questions

The following answers are intentionally concise enough for an oral examination but tied to the current source.

## 39.1 Architecture

1. **What kind of architecture is AirMes?** A centralized client-server system: browsers connect to one Python backend that owns authentication, rules, persistence, and realtime delivery.
2. **Why are there separate HTTP and WebSocket ports?** The project runs a standard-library HTTP server on 8000 and a WebSocket server on 8001 as separate listeners with different protocol lifecycles.
3. **What runs on port 8080?** A simple static server for `test_frontend`; it is not the AirMes API.
4. **Where is the composition root?** `backend/server.py:main`, which initializes storage, constructs both servers, starts the realtime thread, and manages shutdown.
5. **What is persistent?** SQLite rows and media files. Sessions, connection registry, presence, and typing are temporary.
6. **Why no framework or ORM?** The educational design keeps routing, SQL, headers, and lifecycle explicit and explainable.
7. **Why does HTTP create messages instead of WebSocket?** HTTP is the authoritative persistent mutation path; WS only announces committed results and transports ephemeral signals.
8. **What is the most coupled module?** `http_server.py`, because it adapts transport requests to sessions and all feature modules, then publishes realtime events.

## 39.2 TCP/IP and sockets

9. **What is `127.0.0.1`?** IPv4 loopback: connections remain on the same host.
10. **What does a port identify?** A transport endpoint/application listener on a host; AirMes uses 8000 and 8001.
11. **Does TCP make a message durable?** No. TCP reliably orders bytes for a connection; SQLite commit makes the message durable.
12. **Why can Bob not use `127.0.0.1` to reach Xavier?** On Bob's computer that address refers to Bob's own host; he must use Xavier's LAN address.
13. **What does binding `0.0.0.0` do?** It listens on all local IPv4 interfaces, increasing reachability and exposure.
14. **Does WebSocket use TCP?** Yes. After an HTTP upgrade, WebSocket frames travel over a long-lived TCP connection.

## 39.3 HTTP

15. **What does `Content-Length` mean here?** The number of body bytes; handlers use it to read exact JSON or image data and frame responses.
16. **Why is image upload not JSON?** Raw binary avoids Base64 expansion and unnecessary conversion.
17. **Difference between 200 and 201?** 200 reports successful normal/reused results; 201 reports creation such as a new message/group/direct.
18. **What produces 401?** A missing/malformed Bearer header, unknown token, or failed login.
19. **What produces 403?** Authenticated identity lacks membership, authorship, or group ownership.
20. **What is OPTIONS for?** A browser CORS preflight that asks whether the cross-origin method/headers are allowed.
21. **Why is `Vary: Origin` returned?** It tells caches that the allowed response headers depend on request origin.
22. **Is CORS authentication?** No. It limits browser script response access; non-browser clients still reach the service, so tokens and authorization remain essential.
23. **How are route ids parsed safely?** Explicit route helpers validate known segment shapes and decimal ids before calling domain code.

## 39.4 WebSocket

24. **Why authenticate in the first WS message?** Browser WebSocket construction cannot conveniently attach the normal Bearer header; the token is sent as application data after connection.
25. **Why not put the token in the URL?** URLs commonly leak into logs, history, telemetry, and screenshots.
26. **Can one user have two sockets?** Yes. The registry stores connection objects, not a single socket per user.
27. **How does logout choose sockets?** Each authenticated connection records its session token; logout closes exact-token matches only.
28. **How are concurrent sends made safe?** Each connection has a send lock.
29. **Why copy the connection registry before sending?** It avoids holding the global registry lock during potentially slow network I/O.
30. **What WS events persist data?** None. Mutation events report HTTP-committed changes; typing/presence are transient.
31. **How does a removed group member stop events?** Broadcast checks `user_can_access_conversation` at delivery time.

## 39.5 SQLite

32. **Why enable foreign keys on every connection?** SQLite's foreign-key enforcement setting is connection-local.
33. **Why use `sqlite3.Row`?** It supports clear column-name access instead of fragile numeric indexes.
34. **Why explicitly close in `finally`?** A connection context manager handles transactions but does not guarantee close; `finally` releases it on success or error.
35. **Why is initialization idempotent?** Tables use `IF NOT EXISTS`, and General is inserted only when absent.
36. **What does `ON DELETE SET NULL` do for message senders?** It preserves message history after account deletion while representing the author as absent.
37. **Why does group ownership use RESTRICT?** It prevents deletion of a user who still owns a group, forcing an explicit ownership decision.
38. **What does the reactions composite key model?** At most one reaction per user on each message.
39. **Why parameterized SQL?** Values are bound separately from SQL syntax, preventing injection and avoiding manual quoting.

## 39.6 Concurrency

40. **Where are locks used?** The session dictionary has a lock; the realtime registry has a lock; each connection has a send lock.
41. **Does a lock make SQLite transactions unnecessary?** No. Locks protect Python memory; SQLite transactions protect relational writes.
42. **Why use `ThreadingHTTPServer`?** A slow request need not block all other HTTP clients.
43. **Why is WebSocket in another thread?** HTTP `serve_forever` occupies the main thread, while the second listener must run concurrently.
44. **What race does first/last presence avoid?** It prevents one user's second tab from sending duplicate online and the first tab closing from falsely sending offline.

## 39.7 Security

45. **Is PBKDF2 encryption?** No. It is a one-way password derivation/hash; verification recomputes rather than decrypts.
46. **What is the salt for?** It makes identical passwords produce different stored values and defeats precomputed lookup tables.
47. **Why 600,000 iterations?** Repetition raises the cost of password guessing; the current constant is stored with the representation.
48. **What does `compare_digest` improve?** It avoids straightforward timing differences from early-exit equality comparisons.
49. **What is a bearer token?** A credential whose possession is sufficient for authorization; it must remain secret.
50. **What is AirMes's largest transport security limitation?** HTTP and WS are unencrypted, so credentials and content can be observed on an untrusted network.
51. **Does a UUID filename fully validate an image?** No. It prevents client-chosen storage paths/collisions; signature checks are also limited and not a malware scan.
52. **Can API responses leak hashes?** Intended public serializers omit them; only private username lookup returns the hash to login code.

## 39.8 Images

53. **How are formats detected?** `media.detect_image_format` inspects PNG, JPEG, or WebP signatures, independent of a claimed browser MIME string.
54. **Why retain a display filename separately?** The user can see a sanitized original name while storage uses a safe generated name.
55. **Why is cleanup called best-effort after deletion?** SQLite and filesystem cannot share one atomic transaction; the committed database remains authoritative.
56. **Why does upload delete the file on row failure?** It compensates for writing bytes before committing their metadata.
57. **Why can an ordinary image tag not read protected media?** It cannot attach AirMes's Bearer header, so JavaScript fetches bytes and supplies a Blob URL.

## 39.9 Frontend/backend and design decisions

58. **How are duplicate mutation displays avoided?** `upsertMessage` replaces/appends by message id when both HTTP response and WS notification arrive.
59. **Why are Blob URLs revoked?** They retain browser-managed data; revocation avoids memory accumulation.
60. **What happens to sessions after restart?** The module dictionary is recreated empty, so clients must log in again.
61. **Why is General membership implicit?** Every authenticated user may access it without a membership row per user.
62. **How does AirMes reuse a direct conversation?** SQL finds a direct with exactly the two requested members before inserting.
63. **Can an owner leave a group?** Not while owner; ownership must be transferred or the group deleted.
64. **What differs between edit and reaction notifications?** `message_updated` carries the full message; `reaction_updated` carries `message_id` and the current reactions list. The HTTP reaction response still contains the full message.
65. **What would be needed for multiple backend processes?** Shared session/presence/pub-sub state and coordinated storage; current dictionaries and socket registry are per process.

# 40. Glossary

| Term | Meaning in AirMes |
|---|---|
| API | the documented `/api/...` HTTP interface between browser and backend |
| application layer | protocol logic visible to programs: HTTP, WebSocket, JSON |
| authentication | proving/establishing user identity at login and token lookup |
| authorization | checking whether that identity may read or mutate a resource |
| Bearer | token scheme where possessing the token grants its associated session identity |
| binary data | image bytes sent without JSON/Base64 |
| Blob | browser object holding fetched protected image bytes |
| cascade | automatic deletion of referencing SQLite rows |
| client | the test frontend/browser initiating HTTP and WS connections |
| commit | making the current SQLite transaction durable |
| composite key | primary key made of multiple columns; used for members/reactions |
| connection | an open SQLite handle or a live network/WebSocket channel, depending on context |
| CORS | browser-controlled cross-origin response permission implemented in HTTP headers |
| derived key | PBKDF2's fixed-length password-derived bytes |
| endpoint | method plus path, such as POST `/api/login` |
| foreign key | a column relationship requiring a referenced row and defining delete behavior |
| full-duplex | both WebSocket peers can send independently over one connection |
| hash | one-way derived representation used for passwords |
| header | HTTP metadata such as Authorization, Origin, MIME type, or body length |
| HMAC | keyed hash construction used inside PBKDF2-HMAC-SHA256 |
| host | computer/interface address on which a service listens |
| HTTP | request/response protocol used for every persistent AirMes mutation |
| HTTPS | HTTP protected by TLS; recommended but not implemented directly |
| idempotent initialization | repeated schema setup produces the same usable structure |
| IP address | network address; AirMes defaults to loopback `127.0.0.1` |
| JSON | structured text representation for API bodies and WS events |
| LAN | local network across which another computer could reach a reconfigured server |
| localhost | local-host name; not necessarily the same browser origin string as 127.0.0.1 |
| lock | mutual exclusion object protecting shared session/registry/send operations |
| media | uploaded image bytes stored beneath `backend/media` |
| membership | `conversation_members` edge granting direct/group access |
| MIME type | content classification such as `image/png` or `application/json` |
| ORM | object-relational mapper; deliberately not used |
| origin | scheme + host + port used by browser same-origin/CORS rules |
| password hash | PBKDF2 algorithm/iterations/salt/derived key string; never public |
| PBKDF2 | intentionally repeated password-based key derivation function |
| port | numbered TCP application endpoint: 8000, 8001, or 8080 here |
| presence | online/offline state derived from authenticated socket count |
| primary key | unique row identity, sometimes a two-column pair |
| process-local | state existing only in one Python process and lost at restart |
| protocol | agreed message/behavior rules between network peers |
| realtime | immediate WS delivery without polling, not a guarantee of persistence |
| request | HTTP method/path/headers/body sent by a client |
| response | HTTP status/headers/body returned by the server |
| rollback | discarding an uncommitted transaction after failure |
| salt | random bytes stored with a password hash to make equal passwords differ |
| server | program listening for and handling client connections |
| session | in-memory association from random token to user id |
| socket | operating-system endpoint underlying a TCP connection/listener |
| SQL | language used explicitly to query and mutate SQLite |
| SQLite | embedded relational database stored as `backend/airmes.db` |
| status code | HTTP numeric result such as 200, 401, or 413 |
| TCP | reliable ordered byte-stream transport under HTTP and WebSocket |
| thread | concurrent execution context used for listeners/HTTP handlers |
| TLS | encryption/authentication layer needed for HTTPS/WSS |
| token | random session credential created with `secrets.token_urlsafe(32)` |
| transaction | group of SQLite work accepted together by commit |
| unique | database constraint preventing duplicate usernames/keys |
| WebSocket | long-lived framed full-duplex channel for AirMes realtime behavior |
| WS/WSS | plaintext WebSocket / WebSocket protected by TLS |

# 41. Final cheat sheets

## 41.1 Architecture cheat sheet

```text
Static frontend :8080
   |-- HTTP -> AirMes :8000 -> domain functions -> SQLite/media
   `-- WS   -> AirMes :8001 -> sessions + live registry

Persistent: SQLite + media
Temporary: tokens + connections + presence + typing
Rule: HTTP mutates; WS notifies or carries transient state.
```

## 41.2 Networking cheat sheet

| Item | AirMes value |
|---|---|
| HTTP bind | `127.0.0.1:8000` |
| WebSocket bind | `127.0.0.1:8001` |
| frontend example | `127.0.0.1:8080` |
| transport | TCP |
| durable protocol path | HTTP request/response |
| live protocol path | WebSocket frames |
| LAN requirement | bind reachable interface, server LAN IP, firewall, URLs, CORS |
| production requirement | TLS via HTTPS/WSS, preferably reverse proxy |

## 41.3 HTTP status cheat sheet

| Code | Meaning in project |
|---:|---|
| 200 | successful read/update/reuse/logout |
| 201 | resource created |
| 400 | malformed or invalid input |
| 401 | login or Bearer authentication failed |
| 403 | authenticated but not permitted |
| 404 | route/resource missing |
| 409 | state conflict such as duplicate/incompatible membership |
| 413 | image body exceeds 5 MiB |

## 41.4 Database cheat sheet

```text
users 1---* conversation_members *---1 conversations
users 1---* messages (sender SET NULL)
conversations 1---* messages (CASCADE)
groups 1---1 group_owners (owner deletion RESTRICT)
messages 1---* message_reactions (CASCADE)
messages 1---* replies (reply reference SET NULL)
```

Always: parameterized SQL, commit complete mutation, close in `finally`, enable foreign keys on each connection.

## 41.5 WebSocket event cheat sheet

Client -> server: `authenticate`, `typing_start`, `typing_stop`.  
Server -> client: `authenticated`, `presence_snapshot`, `presence`, `typing_start`, `typing_stop`, `message_created`, `message_updated`, `message_deleted`, `reaction_updated`, `error`.

## 41.6 File/module cheat sheet

| File | One-line responsibility |
|---|---|
| `config.py` | stable paths, bind values, size and CORS settings |
| `database.py` | connection policy and complete schema |
| `passwords.py` | PBKDF2 hash/verify |
| `users.py` | user CRUD/public-private lookup |
| `sessions.py` | locked in-memory token map |
| `conversations.py` | General/direct list, creation, access |
| `groups.py` | owned group state machine |
| `messages.py` | canonical messages, replies, edits, reactions, image metadata |
| `media.py` | image signatures, filenames, disk operations |
| `http_server.py` | HTTP parsing, routes, auth, responses, publication |
| `realtime.py` | authenticated sockets, presence, typing, filtered broadcast |
| `server.py` | startup, concurrent serving, shutdown |
| `admin_cli.py` | local account administration |
| `test_frontend/script.js` | client state, HTTP, WS, DOM behavior |

## 41.7 Commands cheat sheet

```console
# Create/list/delete users (create prompts for password)
python -m backend.admin_cli create-user xavier
python -m backend.admin_cli list-users
python -m backend.admin_cli delete-user xavier

# Run backend
python -m backend.server

# In another terminal, serve the test client
python -m http.server 8080 --directory test_frontend

# Run all tests
python -m unittest discover -s tests -v
```

## 41.8 Oral-exam summary

AirMes is a centralized Python client-server application. HTTP on port 8000 authenticates Bearer sessions and performs every durable SQLite/filesystem operation. WebSocket on port 8001 authenticates with the same token in its first message and provides presence, typing, and filtered notifications. SQLite foreign keys express lifecycle rules; explicit `try/finally` closes connections. A temporary JavaScript client on port 8080 uses authenticated fetch, Blob URLs for protected images, and id-based upsert for HTTP/WS convergence. The design is intentionally explicit and educational; TLS, expiry, rate limiting, distributed state, and production deployment hardening remain outside the implementation.




