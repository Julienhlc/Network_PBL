# AirMes macOS

SwiftUI client for the HTTP and WebSocket API.

The interface is English-only, including errors, tooltips, confirmations and date labels.
User-generated names and message contents are displayed unchanged.

For a detailed explanation of the implementation, state ownership, networking,
authentication, realtime behavior, and testing, see [ARCHITECTURE.md](ARCHITECTURE.md).

## Run

1. The client connects to the deployed backend by default:
   - HTTP API: `https://api.nayx.eu`
   - WebSocket: `wss://api.nayx.eu/ws`
2. Open `messanger.xcodeproj`, select **messanger / My Mac**, then Run.
3. Sign in with an account provided by the backend administrator. There is no public registration.

The session token is kept in memory only. After a successful manual sign-in, the username and
password are saved in macOS Keychain for that backend address (not in preferences or plain files).
On the next app launch, the client signs in automatically to obtain a fresh token.
Signing out removes saved credentials and disables automatic sign-in, even if Keychain denies deletion.
If the network is unavailable, saved credentials are retained. Invalid saved credentials are removed;
there is no automatic retry loop. Keychain errors fall back to manual sign-in with an English warning.
macOS may ask you to allow Keychain access. Automatic sign-in is disabled in Xcode previews.
All windows share one session. Different accounts require separate app processes.
The Debug build permits local networking; production requires HTTPS/WSS.

For local UTM development, forward ports 8000/8001 and override addresses using
the Xcode scheme's environment variables:

```text
AIRMES_HTTP_URL=http://127.0.0.1:8000
AIRMES_WS_URL=ws://127.0.0.1:8001
```

## Implemented

- Login/logout, Keychain-backed automatic sign-in at launch, global protected-route `401` handling, server health.
- Conversations, local search, new/reused direct chats and group creation.
- History, text, replies, editing, permanent deletion and five supported reactions.
- Raw JPEG/PNG/WebP uploads (up to 5 MiB), authenticated image loading, memory cache and image viewer.
- Group members, renaming, ownership transfer, leaving and deletion, with role-aware controls.
- WS authentication, presence, typing, message/reaction events, reconnect and HTTP resynchronization.
- Refresh via `⌘R`, new chat via `⌘N`, Enter sends / Shift+Enter inserts a line break.

## Images and reactions

- Click the **paperclip** (`⇧⌘I`) and choose a JPEG/PNG/WebP file up to 5 MiB.
  The selected image is sent immediately.
- Right-click a sent message and choose **React** to select one of the five supported emoji.
  Choosing the same reaction again removes it; choosing another replaces it.
  Existing reaction chips are also clickable.
- Image filenames are optional in the API. Null or missing names display as **Image**
  rather than preventing the entire conversation from loading.

## Tests

```sh
swift test
```

The Swift package compiles the same core source files used by Xcode.
Tests use `URLProtocol` stubs, not fake data in the production UI.

Opt-in **read-only** checks against the running backend:

```sh
AIRMES_LIVE_TESTS=1 swift test --filter LiveBackendTests
```

The optional authenticated check additionally reads `AIRMES_TEST_USERNAME` and
`AIRMES_TEST_PASSWORD` from the environment. Do not commit credentials or put them in source files.
It logs in, reads me/users/conversations/history, then logs out; it creates no persistent data.

`LiveMediaTests` additionally verifies PNG upload, authenticated download by a second user,
and reaction creation/replacement/removal with WS delivery. Enable it with
`AIRMES_MUTATION_TESTS=1` and provide the second account through `AIRMES_OTHER_USERNAME` /
`AIRMES_OTHER_PASSWORD` (plus the first account variables above). The test creates one temporary
group and deletes it afterward; existing messages and conversations are not modified.

## Current limitations / verification still needed

- Authenticated reads and two-account PNG/reaction delivery are verified against UTM.
  Group creation, member addition and cleanup are covered by that test.
  Native picker/popover interactions, other group management actions and sleep/wake still
  require manual UI verification.
- Unread indicators are session-local dots, not authoritative counts or cross-device read markers.
- The API has no history pagination or conversation previews. Initial previews load history for up
  to 12 chats; other chats acquire a preview when opened or when an event arrives.
- The backend has no group-change events. The list refreshes every 30 seconds while active,
  on foreground activation and on reconnect; access errors are still enforced by the server.
- WS reconnect reloads the open history and conversation list; closed-chat histories are not
  downloaded in full to reconstruct missed unread counts.
- No automatic retry of persistent mutations (avoids sending the same message twice).
- No profile editing, voice/files, blocking, reporting, APNs or persistent local history.
