# Development and deployment

AirMes currently runs as a local development backend. It opens two localhost
listeners in one Python process:

```text
HTTP API   http://127.0.0.1:8000
WebSocket  ws://127.0.0.1:8001
```

Install dependencies and start it from the repository root:

```text
python -m pip install -r requirements.txt
python -m backend.server
```

Create users separately with the administrator CLI, for example:

```text
python -m backend.admin_cli create-user xavier
```

## Static frontend development

A simple HTML/CSS/JavaScript frontend can be served from either configured
development origin:

```text
http://127.0.0.1:8080
http://localhost:8080
```

JavaScript sends persistent operations to the HTTP API. After login, protected
requests include `Authorization: Bearer SESSION_TOKEN`. Raw image uploads also
send the image MIME type as `Content-Type` and may send display metadata in
`X-Filename`.

JavaScript connects separately to `ws://127.0.0.1:8001` for notifications,
presence, and typing. Its first AirMes message must authenticate with the token
returned by HTTP login. Tokens are not placed in WebSocket URLs. WebSocket does
not create persistent messages; those mutations remain HTTP operations.

The allowed browser origins are defined in `backend/config.py`. They are used
both for CORS and for the WebSocket `Origin` check. Unknown origins receive no
CORS permission headers and cannot open a WebSocket. Without configuration, the
two local port-8080 development origins are allowed.

For a deployment, set the `AIRMES_ALLOWED_ORIGINS` environment variable to a
comma-separated list of explicit origins before starting the backend:

```text
AIRMES_ALLOWED_ORIGINS=https://<DOMAIN>,https://www.<DOMAIN>
```

The `*` wildcard is rejected at startup.

## Intended deployed boundary

The Python application does not implement TLS. A future deployment can put a
TLS reverse proxy in front of both local listeners:

```text
Browser
   |
HTTPS / WSS
   v
TLS reverse proxy
   |
HTTP / WS on localhost
   v
AirMes Python backend
```

The reverse proxy would provide certificates and route HTTPS API traffic to
port 8000 and WSS traffic to port 8001, for example `/ws*` to 8001 and every
other path to 8000. It must append the client address to `X-Forwarded-For`:
the login rate limit uses the last value of that header when the direct peer is
a loopback address. Installing or configuring that proxy is outside the
current project.

## Current limitations

- HTTP and WebSocket traffic is unencrypted during local development.
- Session tokens live only in process memory, have no time-based expiration,
  and are invalid after restart.
- The standard-library development server has no production hardening or
  multi-process session sharing. Only failed logins are rate limited (5 per IP
  per 60 seconds, in memory).
- SQLite and uploaded image files are local to one backend host. Backups and
  schema migrations are not automated.
- There is no profile-picture upload, general file attachment, or server-side
  thumbnail generation. The React frontend resizes images before upload.
