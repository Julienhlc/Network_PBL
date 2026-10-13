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

The CORS allowlist is defined in `backend/config.py`. Unknown origins receive
no CORS permission headers. Change the allowlist deliberately if the frontend
development address changes; do not replace it with a wildcard by default.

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
port 8000 and WSS traffic to port 8001. Installing or configuring that proxy is
outside the current project.

## Current limitations

- HTTP and WebSocket traffic is unencrypted during local development.
- Session tokens live only in process memory, have no time-based expiration,
  and are invalid after restart.
- The standard-library development server has no production hardening, rate
  limiting, or multi-process session sharing.
- SQLite and uploaded image files are local to one backend host. Backups and
  schema migrations are not automated.
- The CORS policy only names the two local port-8080 development origins.
- There is no frontend, profile-picture upload, general file attachment,
  thumbnail generation, image resizing, or image compression yet.
