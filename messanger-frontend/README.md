# AirMes — Web Client

A web-based messenger developed as part of the Computer Networks PBL Project.
It is the browser client of the AirMes backend in [`../backend`](../backend).

## Overview

The Web Client is built with React and Vite. It talks to the backend over
HTTPS for every persistent action (login, history, sending text and images)
and over a WebSocket for realtime events (new messages, presence, typing).

The session token is kept only in memory: reloading the page asks for a new
login. Accounts are created by the administrator with
`python -m backend.admin_cli create-user <name>`; there is no public sign-up.

## Features

- Login and logout against the real backend.
- General, direct and group conversations, with local search.
- Starting a direct conversation by username.
- Realtime messages, presence dots, unread markers and typing indicator.
- Image messages: resized in the browser (max 1600 px, WebP) before upload,
  downloaded once per session and only when visible.
- Leaving a group from the conversation menu.
- Automatic WebSocket reconnection (1 s, 2 s, 4 s ... up to 30 s) followed by
  a history refresh.

Not implemented yet: group creation and management, reactions, editing,
deleting and replying to messages, history pagination.

## Technologies

- React, React Router, Zustand, Axios
- JavaScript, CSS
- Vite

## Configuration

Backend addresses come from Vite environment files:

| File | Purpose |
| --- | --- |
| `.env.development` | Local backend: `http://127.0.0.1:8000` and `ws://127.0.0.1:8001` |
| `.env.production.example` | Template for the deployed backend |

Before a production build, copy the template and replace `<DOMAINE>`:

```bash
cp .env.production.example .env.production
# VITE_API_URL=https://api.<DOMAINE>
# VITE_WS_URL=wss://api.<DOMAINE>/ws
```

The backend must allow the site's origin with
`AIRMES_ALLOWED_ORIGINS=https://<DOMAINE>,https://www.<DOMAINE>`.

## Run locally

```bash
npm ci
npm run dev
```

The dev server runs on `http://127.0.0.1:8080`, one of the backend's default
development origins. Start the backend first with `python -m backend.server`
from the repository root.

## Build and publish on Hostinger

```bash
npm run build
```

Upload the contents of `dist/` to `public_html/`. The build includes
`.htaccess`, which sends every route to `index.html` so that reloading
`/messenger` works. Enable SSL for the domain in hPanel: an HTTPS page can only
call an HTTPS/WSS backend.

## Project Structure

```text
src/
├── api/            HTTP (axios) and WebSocket clients
├── components/     Sidebar, ProtectedImage
├── hooks/          useRealtime
├── lib/            image cache and image resizing
├── pages/          LoginPage, MessengerPage
├── store/          useChatStore (zustand)
├── App.jsx
└── main.jsx
```
