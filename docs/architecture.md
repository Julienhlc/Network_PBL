# Architecture

AirMes is a Computer Networks student project built as a centralized
client-server messaging application.

## Current milestone

- A small Python backend package provides the application entry point.
- The backend initializes a SQLite database stored on the server.
- Persistent users, conversations, memberships, and message metadata are
  stored in SQLite. Image bytes are stored as server-side files.
- A server-side administrator CLI can create, list, and delete users.
- Passwords are stored as salted PBKDF2-SHA256 hashes, never as plaintext.
- A standard-library HTTP server exposes health, login, logout, current-user,
  and user-list routes.
- Random session tokens associate authenticated requests with user IDs.
- Authenticated HTTP routes list conversations, create or reuse two-person
  direct conversations, and store and retrieve message history.
- Persistent groups support one owner, explicit membership, renaming,
  ownership transfer, leaving, and deletion.
- Text messages support replies, author-only editing and permanent deletion,
  and five predefined emoji reactions.
- JPEG, PNG, and WebP image messages up to 5 MiB are stored under the configured
  `backend/media/` runtime directory. The server generates every stored
  filename; client filenames are display metadata only.
- Image messages support replies, reactions, authenticated retrieval, and
  author deletion. Group deletion also removes the group's image files.
- A synchronous WebSocket server on a separate development port publishes
  successful HTTP message mutations and carries temporary typing and presence.
- WebSocket clients authenticate with the existing process-local session token
  in their first message. Tokens are never placed in WebSocket URLs.
- The HTTP server uses unencrypted local development traffic.
- A small explicit CORS allowlist permits the planned static development
  frontend on port 8080 to call the API on port 8000.

## Planned architecture

```text
Browser frontend
      |
      | HTTP requests (implemented for local development)
      | Future HTTPS requests
      | WebSocket real-time events (implemented for local development)
      | Future encrypted WSS
      |
Centralized Python backend
      |
      | Persistent server-side data
      |
SQLite database
```

The central Python backend currently uses `ThreadingHTTPServer` to handle a
small JSON API and stores persistent data in SQLite on the server. HTTP traffic
is unencrypted and intended for local development. HTTPS is planned before
deployment.

Session tokens and authenticated WebSocket connection state are stored only in
thread-safe process memory. They are not written to SQLite, and all sessions,
presence, and typing state disappear when the backend restarts. Users,
conversations, messages, and image metadata remain persistent in SQLite.

The backend uses the `websockets` synchronous threading API, so the existing
HTTP and database code remains synchronous. One process owns both servers and
shuts both down together. HTTPS/WSS can be terminated by deployment TLS or a
reverse proxy later.

See [`deployment.md`](deployment.md) for the intended reverse-proxy boundary
and the current operational limitations.

Non-image attachments, typing timeouts, thumbnails, resizing, compression,
profile-picture upload, and a frontend are not implemented.
