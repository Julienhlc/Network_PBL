# AirMes

AirMes is a Computer Networks student project for a centralized messaging
application. A browser frontend will communicate with a central Python backend,
which stores persistent data in SQLite.

The backend currently provides database initialization, a server-side
administrator CLI, in-memory login sessions, and an HTTP API for persistent
General, direct, and owned group-conversation messages. The backend code is in
[`backend/`](backend/) and the project documentation is in [`docs/`](docs/).
Text and image messages work in General, direct, and group conversations.
Messages support replies, permanent author deletion, and predefined emoji
reactions; text messages also support author editing. Authenticated WebSocket
connections provide realtime message notifications, typing, and presence.

## Clients

- Web client (main) and web client "pro": see [`messanger-frontend/`](messanger-frontend/).
- macOS client (SwiftUI): see [`messanger/README.md`](messanger/README.md) and
  [`messanger/ARCHITECTURE.md`](messanger/ARCHITECTURE.md).

## Start the backend

From the repository root, run:

```text
python -m backend.server
```

The command creates `backend/airmes.db` automatically when needed and starts the
development HTTP server at `http://127.0.0.1:8000`. Press Ctrl+C to stop it. The
database file and uploaded files under `backend/media/` are runtime artifacts
and are ignored by Git.

The current server uses unencrypted HTTP for local development. HTTPS is planned
for deployment. Login sessions are kept only in server memory, so users must log
in again whenever the backend restarts.

The same command also starts the development WebSocket server at
`ws://127.0.0.1:8001`. Install its one dependency first:

```text
python -m pip install -r requirements.txt
```

WebSocket traffic is currently unencrypted. HTTPS and WSS can be provided by
TLS or reverse-proxy infrastructure when AirMes is deployed.

A separate local frontend may be served from `http://127.0.0.1:8080` or
`http://localhost:8080`. Those two origins are explicitly allowed by the
development CORS policy; other origins receive no CORS permission headers.
See [`docs/deployment.md`](docs/deployment.md) before exposing the backend
outside a local development machine.

## Administrator CLI

The administrator CLI creates, lists, and deletes users directly on the server:

```text
python -m backend.admin_cli create-user xavier
python -m backend.admin_cli list-users
python -m backend.admin_cli delete-user xavier
```

User creation asks interactively for a display name and password confirmation.
Passwords are never accepted as command-line arguments or stored as plaintext.
An owner must transfer ownership or delete their groups before the
administrator can delete that user account.

The backend's only external Python package is the pinned `websockets`
dependency used for realtime connections.

JPEG, PNG, and WebP image messages up to 5 MiB are implemented. Other files,
thumbnails, resizing, compression, profile-picture upload, and frontend code
are not implemented yet. Typing and presence are implemented only as temporary
WebSocket events; no frontend is included.
