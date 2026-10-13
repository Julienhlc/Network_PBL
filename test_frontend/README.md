# AirMes test frontend

This directory contains an intentionally simple browser client for manually
testing the completed AirMes backend. It uses plain HTML, CSS, and JavaScript:
there is no framework, package manager, build step, or frontend dependency.

The client covers login and logout, conversation history, direct and group
management, text and image messages, replies, edits, deletion, reactions,
presence, typing, and realtime message updates. Persistent changes always use
HTTP. WebSocket carries only authentication, presence, typing, and realtime
notifications. Successful HTTP responses are applied immediately; matching
WebSocket notifications are de-duplicated by message ID.

The session token is held only in a JavaScript variable. It is never placed in
the WebSocket URL, browser storage, cookies, page content, or console output.
Authenticated images are fetched as blobs and their temporary object URLs are
revoked when messages are redrawn or the user logs out.

## Run locally

From the repository root, install the backend dependency if needed:

```text
python -m pip install -r requirements.txt
```

Start the backend in one terminal:

```text
python -m backend.server
```

Start the static frontend server in another terminal:

```text
python -m http.server 8080 --directory test_frontend
```

Open <http://127.0.0.1:8080/>. The frontend expects HTTP at
`http://127.0.0.1:8000` and WebSocket at `ws://127.0.0.1:8001`, matching the
backend development defaults and CORS allowlist.

## Create test users

The backend deliberately provides no public registration endpoint. Create test
accounts from the repository root with the administrator CLI, then enter those
credentials in the login form:

```text
python -m backend.admin_cli create-user alice
python -m backend.admin_cli create-user bob
```

The CLI prompts for each display name, password, and password confirmation so
passwords do not appear in shell history.

Use separate browser windows or profiles to test multi-user presence, typing,
and recipient filtering. This frontend is a development test tool, not a
production UI; it uses unencrypted local HTTP and WebSocket connections.
