# WebSocket protocol

AirMes runs one backend process with two development listeners:

```text
HTTP       http://127.0.0.1:8000
WebSocket  ws://127.0.0.1:8001
```

Install the required `websockets` package with:

```text
python -m pip install -r requirements.txt
```

HTTP remains responsible for every persistent operation: creating, editing,
and deleting messages; uploading images; changing reactions; group operations;
and history retrieval. WebSocket connections only receive realtime
notifications and carry temporary typing and presence state. Messages cannot
be created over WebSocket.

## Allowed origins

The opening handshake is accepted only when its `Origin` header is one of the
allowed browser origins (`AIRMES_ALLOWED_ORIGINS`, or the two local development
origins by default). Other origins receive `403 Forbidden` before any AirMes
message is exchanged. Clients that send no `Origin` header, such as tests and
command-line tools, are accepted and must still authenticate.

## Authentication

Browser WebSocket clients cannot normally add AirMes's Bearer header to the
opening handshake. The session token is not placed in the URL because URLs may
be logged. Instead, the first valid AirMes message is:

```json
{"type": "authenticate", "token": "SESSION_TOKEN"}
```

The server validates the token through the same in-memory session store used by
HTTP and associates the connection with that session and user. It never echoes
or logs the token. Success produces an `authenticated` event containing the
user's public ID, username, and display name, followed by a presence snapshot.
An invalid token produces a small error and closes the connection. Before
authentication, typing and other AirMes functionality is rejected.

WebSocket authentication depends on process-local HTTP sessions. A backend
restart invalidates all sessions and WebSocket authentication, so clients must
log in and reconnect. Reconnecting does not replay missed realtime events;
clients retrieve persistent history over HTTP.

## Presence

A user is online while at least one authenticated WebSocket connection exists.
HTTP login alone does not make a user online. Several tabs or devices may use
the same or different sessions for one user.

The first authenticated connection broadcasts:

```json
{"type": "presence", "user": {"id": 1, "username": "xavier", "display_name": "Xavier"}, "online": true}
```

Closing one of several connections doesn't change presence. The last closing
connection broadcasts the same event with `online` set to `false`. Every new
authenticated connection also receives:

```json
{"type": "presence_snapshot", "users": []}
```

The snapshot contains the public representations of all currently online
users. Presence is temporary and is never stored in SQLite.

## Typing

Authenticated clients may send:

```json
{"type": "typing_start", "conversation_id": 3}
{"type": "typing_stop", "conversation_id": 3}
```

The server verifies that the conversation exists and that the sender currently
has access. It then sends the event, conversation ID, and public user to other
connections whose users currently have access. The originating connection is
not echoed. Typing is not stored, and the server doesn't implement typing
timeouts; clients send `typing_stop`.

Malformed JSON, missing types, unknown client event types, missing conversation
IDs, unknown conversations, and denied access receive a small `error` event and
do not crash the handler.

## Persistent-operation notifications

After a successful HTTP database mutation, eligible connections receive one of:

- `message_created` with `conversation_id` and the complete public text or
  image message. Image bytes are omitted; clients use the HTTP image URL.
- `message_updated` with `conversation_id` and the complete edited message.
- `message_deleted` with `conversation_id` and `message_id`, without deleted
  contents.
- `reaction_updated` with `conversation_id`, `message_id`, and the complete
  current grouped reaction representation.

General events go to every authenticated connection. Direct events go only to
the two members, and group events go only to current members. Access is checked
when each event is sent rather than cached at login, so removed or departed
group members stop receiving later events. There is no persistent subscription
table.

## Logout and connection safety

HTTP logout invalidates one exact session token and closes only WebSockets that
authenticated with that token. Other sessions and connections for the same user
remain active. The user becomes offline only when their final authenticated
connection closes.

Connection registry access is protected by a standard-library lock. Each
connection has its own send lock so broadcasts and logout cannot write
concurrently to the same WebSocket.

Realtime events, presence, typing, connections, and subscriptions are not
persisted. Persistent messages and image metadata remain in SQLite, while image
bytes remain in server-managed media files.

The current `ws://` connection is unencrypted development traffic. Deployment
can expose HTTP as HTTPS and WebSocket as WSS through TLS or reverse-proxy
infrastructure. No frontend behavior is implemented in this milestone.
