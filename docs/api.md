# HTTP API

The development server listens on `http://127.0.0.1:8000` by default. Run it
from the repository root:

```text
python -m backend.server
```

API responses use UTF-8 JSON except for successful image retrieval, which
returns raw image bytes. Current traffic is unencrypted HTTP and is only
appropriate for local development. HTTPS is planned for deployment. Realtime
notifications use the separate development WebSocket endpoint documented in
[`websocket.md`](websocket.md); encrypted WSS is planned for deployment.

## Browser development and CORS

The API permits cross-origin browser requests from these local development
origins:

```text
http://127.0.0.1:8080
http://localhost:8080
```

An allowed origin receives its own value in `Access-Control-Allow-Origin`.
API `OPTIONS` preflight responses also allow the implemented HTTP methods and
the `Authorization`, `Content-Type`, and `X-Filename` request headers. Unknown
origins receive no CORS permission headers, and requests without an `Origin`
header continue to work normally.

For a deployment, set `AIRMES_ALLOWED_ORIGINS` to a comma-separated list of
explicit origins, for example `https://<DOMAIN>,https://www.<DOMAIN>`. It
replaces the two development origins. The `*` wildcard is rejected at startup.
See [`deployment.md`](deployment.md).

Protected endpoints require the session token returned by login:

```text
Authorization: Bearer SESSION_TOKEN
```

Sessions exist only in server memory. They are not stored in SQLite, and users
must log in again after every backend restart. Sessions do not have time-based
expiration in this milestone; they end when the client logs out or the backend
process stops.

## `GET /api/health`

Returns `200 OK` when the backend is running:

```json
{
  "status": "ok"
}
```

## `POST /api/login`

Request body:

```json
{
  "username": "xavier",
  "password": "example"
}
```

Valid credentials return `200 OK`:

```json
{
  "success": true,
  "token": "SESSION_TOKEN",
  "user": {
    "id": 1,
    "username": "xavier",
    "display_name": "Xavier"
  }
}
```

Invalid credentials return `401 Unauthorized` without revealing which field
was incorrect:

```json
{
  "success": false,
  "error": "Invalid username or password"
}
```

After 5 failed attempts from the same client IP within 60 seconds, further
login requests from that IP return `429 Too Many Requests` with a
`Retry-After` header (seconds), without checking the password:

```json
{
  "success": false,
  "error": "Too many login attempts. Try again later."
}
```

A successful login clears the failures for that IP. Behind the local TLS
reverse proxy, the client IP is the last `X-Forwarded-For` value; that header
is trusted only when the direct peer is a loopback address. The counters live
in server memory and reset when the backend restarts.

Missing fields, malformed JSON, or non-UTF-8 JSON return `400 Bad Request`.
Login creates an in-memory session but does not create a cookie.

## `POST /api/logout`

Requires a valid Bearer token. It deletes that session and returns `200 OK`:

```json
{
  "success": true
}
```

Logout requires a currently valid token. Reusing the token after logout returns
`401 Unauthorized`.

## `GET /api/me`

Requires a valid Bearer token. It returns `200 OK` with the authenticated user's
public fields:

```json
{
  "user": {
    "id": 1,
    "username": "xavier",
    "display_name": "Xavier",
    "profile_picture": null,
    "last_seen": null
  }
}
```

## `GET /api/users`

Requires a valid Bearer token. It returns `200 OK` with existing non-sensitive
user fields:

```json
{
  "users": [
    {
      "id": 1,
      "username": "xavier",
      "display_name": "Xavier",
      "last_seen": null
    }
  ]
}
```

Password hashes are never returned.

## `GET /api/conversations`

Requires a valid Bearer token. It returns `200 OK` with General followed by the
direct and group conversations that include the authenticated user:

```json
{
  "conversations": [
    {
      "id": 1,
      "type": "general",
      "name": "General"
    },
    {
      "id": 2,
      "type": "direct",
      "name": null,
      "participants": [
        {"id": 1, "username": "xavier", "display_name": "Xavier"},
        {"id": 2, "username": "bob", "display_name": "Bob"}
      ]
    }
  ]
}
```

## `POST /api/conversations/direct`

Requires a valid Bearer token. The request identifies the other participant:

```json
{
  "username": "bob"
}
```

A new two-person direct conversation returns `201 Created`. If the same pair
already has a direct conversation, that conversation is reused and returned
with `200 OK`. Both responses contain a `conversation` object in the format
shown above. The endpoint returns `400 Bad Request` for a missing username or
the authenticated user's own username, and `404 Not Found` for an unknown
username.

## `GET /api/conversations/{id}/messages`

Requires a valid Bearer token. General is available to every authenticated
user. A direct conversation is available only to its two members. Messages are
returned from oldest to newest:

```json
{
  "messages": [
    {
      "id": 1,
      "conversation_id": 1,
      "message_type": "text",
      "sender": {
        "id": 1,
        "username": "xavier",
        "display_name": "Xavier"
      },
      "content": "Hello, General",
      "image": null,
      "created_at": "2026-10-12T06:00:00+00:00",
      "edited_at": null,
      "reply_to": null,
      "reactions": []
    }
  ]
}
```

The `sender` value is `null` if that user was deleted after sending the
message. A nonexistent conversation returns `404 Not Found`; an existing
direct conversation requested by a non-member returns `403 Forbidden`.

## `POST /api/conversations/{id}/messages`

Requires a valid Bearer token and the same conversation access described
above. The request body is:

```json
{
  "content": "Hello",
  "reply_to_id": 12
}
```

`reply_to_id` is optional. It must identify an existing message in the same
conversation. A missing target returns `404 Not Found`; a target in another
conversation returns `400 Bad Request`. The returned `reply_to` value contains
only the original message ID, public sender, and content—it does not recursively
include another reply.

The server derives the sender from the Bearer token. It ignores any client
`sender_id` value. A stored message returns `201 Created` in a `message` object.
Missing or whitespace-only content returns `400 Bad Request`. A nonexistent
conversation returns `404 Not Found`, and a non-member receives
`403 Forbidden` for an existing direct conversation.

The same two message endpoints work for groups. Current group members can read
and send messages; non-members receive `403 Forbidden`. Removing a member does
not remove that user's historical messages.

## `POST /api/conversations/{id}/images`

Requires a valid Bearer token and access to the conversation. The request body
is the raw JPEG, PNG, or WebP file—never multipart data or Base64 JSON:

```text
Authorization: Bearer SESSION_TOKEN
Content-Type: image/png
Content-Length: 1234
X-Filename: optional-display-name.png
```

Images are limited to 5 MiB. `Content-Length` must be a positive integer and is
checked before the body is read; an oversized request returns `413 Payload Too
Large`. The server then verifies that the bytes have the JPEG, PNG, or WebP
signature. The declared `Content-Type` must match the detected format. Missing,
unsupported, malformed, truncated, or mismatched input returns `400 Bad
Request`.

`X-Filename` is optional display metadata. It is reduced to a basename and
never controls storage. The server generates a unique `.jpg`, `.png`, or
`.webp` filename and stores the bytes under `backend/media/`. SQLite stores only
the message type, generated identifier, display filename, and validated MIME
type. Success returns `201 Created`:

```json
{
  "message": {
    "id": 51,
    "conversation_id": 3,
    "message_type": "image",
    "sender": {"id": 1, "username": "xavier", "display_name": "Xavier"},
    "content": null,
    "image": {
      "filename": "photo.png",
      "content_type": "image/png",
      "url": "/api/messages/51/image"
    },
    "created_at": "2026-10-12T06:00:00+00:00",
    "edited_at": null,
    "reply_to": null,
    "reactions": []
  }
}
```

## `GET /api/messages/{id}/image`

Requires authentication and current access to the image message's
conversation. Success returns raw bytes with accurate `Content-Type` and
`Content-Length` headers, plus an inline `Content-Disposition` when an ASCII
display filename is available. Successful responses also send
`Cache-Control: private, max-age=31536000, immutable` because stored images
never change; error responses are not cacheable. It does not return JSON on
success. Missing
authentication returns `401`, denied conversation access returns `403`, and a
missing message, non-image message, or missing physical file returns `404`.

## `PATCH /api/messages/{id}`

Edits a text message using `{"content": "Corrected text"}`. Only its original
sender may edit it. Image messages cannot be edited. Success returns `200 OK`
with the updated `message`.
Whitespace-only content returns `400 Bad Request`, another user receives
`403 Forbidden`, and an unknown message returns `404 Not Found`. Editing keeps
`created_at` unchanged and sets `edited_at` to the latest UTC edit time. Edit
history is not stored.

## `DELETE /api/messages/{id}`

Permanently deletes a message when requested by its original sender and
returns `200 OK` with `{"success": true}`. Another user receives
`403 Forbidden`; an unknown message returns `404 Not Found`. This is
Discord-style permanent deletion: no replacement text is stored. Reactions are
cascade-deleted, while replies remain and their `reply_to` value becomes null.
Deleting an image message also removes its physical media file. A file that is
already missing does not prevent the database message from being deleted.

## `PUT /api/messages/{id}/reaction`

Creates or replaces the authenticated user's reaction:

```json
{
  "reaction": "👍"
}
```

Allowed reactions are exactly `👍`, `❤️`, `😂`, `😮`, and `😢`. A user has at
most one reaction per message; a later PUT replaces their earlier reaction.
The user must currently have access to the message's conversation. Success
returns `200 OK` with the updated message. Unsupported values return
`400 Bad Request`, inaccessible conversations return `403 Forbidden`, and an
unknown message returns `404 Not Found`.

Reactions are grouped for clients:

```json
{
  "reaction": "👍",
  "users": [
    {"id": 1, "username": "xavier", "display_name": "Xavier"},
    {"id": 2, "username": "bob", "display_name": "Bob"}
  ]
}
```

## `DELETE /api/messages/{id}/reaction`

Removes the authenticated user's reaction and returns `200 OK` with the updated
message. Removal is idempotent: it also succeeds when that user has no current
reaction. Conversation access is still required. Unknown messages return
`404 Not Found`, and inaccessible conversations return `403 Forbidden`.

## Group endpoints

Every group endpoint requires a valid Bearer token. Group objects contain the
group's public owner and participant information:

```json
{
  "id": 5,
  "type": "group",
  "name": "Network Project",
  "participants": [
    {"id": 1, "username": "xavier", "display_name": "Xavier"}
  ],
  "owner": {
    "id": 1,
    "username": "xavier",
    "display_name": "Xavier"
  }
}
```

### `POST /api/groups`

Creates a group from `{"name": "Network Project"}`. The authenticated user
becomes both owner and member. A successful request returns `201 Created` with
a `group` object. A missing or empty name returns `400 Bad Request`.

### `POST /api/groups/{id}/members`

Owner only. It accepts `{"username": "bob"}` and returns `200 OK` with the
updated group. Adding an existing member is safe and returns
`"member_added": false`. An unknown username returns `404 Not Found`, a
non-owner receives `403 Forbidden`, and a General or direct conversation ID
returns `400 Bad Request`.

### `DELETE /api/groups/{id}/members`

Owner only. It accepts `{"username": "bob"}` and removes that member. The
owner cannot remove themselves. Missing membership or an owner-removal attempt
returns `400 Bad Request`; unknown users return `404 Not Found`.

### `POST /api/groups/{id}/name`

Owner only. It accepts `{"name": "New group name"}` and returns the updated
group with `200 OK`. Empty names return `400 Bad Request`, and non-owners
receive `403 Forbidden`.

### `POST /api/groups/{id}/owner`

Owner only. It accepts `{"username": "bob"}`. The target must already be a
member. A successful transfer returns the updated group with `200 OK`; the old
owner remains a normal member. An unknown username returns `404 Not Found`, and
a known non-member returns `400 Bad Request`.

### `POST /api/groups/{id}/leave`

A normal member leaves the group and receives `200 OK`. The current owner
receives `400 Bad Request` with an instruction to transfer ownership first. A
non-member receives `403 Forbidden`.

### `DELETE /api/groups/{id}`

Owner only. It deletes the conversation and returns `200 OK`. SQLite cascades
remove its ownership row, memberships, and messages. Non-owners receive
`403 Forbidden`. General and direct conversations return `400 Bad Request` and
cannot be deleted through this endpoint.

Deleting a group also removes files belonging to its image messages after the
rows disappear through SQLite cascades. For all group operations, a nonexistent
group ID returns `404 Not Found`.

Image replies and reactions use the same endpoints and access rules as text
messages. Reply summaries identify the replied-to message type and include
public image metadata where applicable.

Successful message creation, edit, deletion, and reaction changes publish
WebSocket notifications after their HTTP database operation commits. HTTP
remains the only interface for persistent mutations and history retrieval.

Thumbnails, resizing, compression, profile-picture upload, typing timeouts,
and frontend behavior are not implemented.

## Other responses

- Unknown paths return `404 Not Found` with a JSON error.
- A known route requested with the wrong supported method returns
  `405 Method Not Allowed`.
- Missing, malformed, logged-out, or otherwise invalid Bearer tokens
  return `401 Unauthorized` on protected endpoints.
