# AirMes macOS: Architecture and How the Application Works

**Implementation reference date:** November 23, 2026

This document describes the application **as it is currently implemented**, rather
than the proposed architecture in `INTEGRATION_PLAN.md`. It explains how the
SwiftUI interface, shared stores, HTTP client, WebSocket connection, Keychain,
and image cache work together.

All source paths in this document are relative to the repository root.

## Contents

1. [Application overview](#1-application-overview)
2. [High-level architecture](#2-high-level-architecture)
3. [Source code organization](#3-source-code-organization)
4. [Object ownership and state](#4-object-ownership-and-state)
5. [Startup and navigation](#5-startup-and-navigation)
6. [Authentication and automatic sign-in](#6-authentication-and-automatic-sign-in)
7. [Configuration and server addresses](#7-configuration-and-server-addresses)
8. [HTTP networking](#8-http-networking)
9. [Data models and JSON decoding](#9-data-models-and-json-decoding)
10. [Conversation list and unread indicators](#10-conversation-list-and-unread-indicators)
11. [Message history and sending](#11-message-history-and-sending)
12. [Replies, editing, deletion, and reactions](#12-replies-editing-deletion-and-reactions)
13. [Image upload, display, and caching](#13-image-upload-display-and-caching)
14. [Realtime communication](#14-realtime-communication)
15. [Group management](#15-group-management)
16. [Concurrency and lifecycle safety](#16-concurrency-and-lifecycle-safety)
17. [Interface conventions and macOS integration](#17-interface-conventions-and-macos-integration)
18. [Security and persistence boundaries](#18-security-and-persistence-boundaries)
19. [Testing and development workflow](#19-testing-and-development-workflow)
20. [Current limitations and troubleshooting](#20-current-limitations-and-troubleshooting)

---

## 1. Application overview

AirMes is a native macOS messaging client. The Xcode project and application
entry point retain the original name `messanger`.

The application supports:

- Username/password authentication and automatic sign-in through macOS Keychain.
- A shared General conversation, direct conversations, and groups.
- Text messages, replies, editing, permanent deletion, and emoji reactions.
- JPEG, PNG, and WebP image messages.
- Realtime message updates, presence, and typing indicators.
- Group creation, membership management, renaming, ownership transfer, leaving,
  and deletion.

The backend is an external service. The client does not implement its database,
account administration, authorization rules, or media-file storage.

### Technology stack

| Area | Implementation |
|---|---|
| Interface | SwiftUI |
| macOS-specific integration | AppKit |
| Observable state and event distribution | Combine, `ObservableObject`, `@Published` |
| Asynchronous work | Swift concurrency: `async`/`await`, `Task`, actors |
| HTTP | Foundation `URLSession` |
| WebSocket | `URLSessionWebSocketTask` |
| Credential persistence | Security framework and macOS Keychain |
| In-memory image cache | `NSCache` inside an actor |
| Logging | `OSLog.Logger` |
| Tests | XCTest and a Swift package compiling the application core |

There are no third-party Swift runtime dependencies declared in `Package.swift`.
The Xcode application currently targets macOS **26.4** and uses Swift **5 language
mode** with a modern Swift toolchain. The core test package declares macOS 26.0
as its minimum platform.

## 2. High-level architecture

The design is best described as **SwiftUI views backed by observable stores,
with a small service layer and an MVVM-style navigation model**.

It is not a strict implementation of Clean Architecture or a complete
repository/use-case architecture. For example, group operations are coordinated
inside `GroupManagementSheet`, and there is no separate `GroupStore`,
`PresenceStore`, or generic repository layer.

```mermaid
flowchart TD
    App["messangerApp"] --> Env["AppEnvironment"]
    App --> Root["ContentView / SessionGate"]
    Root --> Login["LoginView"]
    Root --> Home["Home / MainViewModel"]
    Home --> List["AllChatsView"]
    Home --> Chat["ChatView / ChatStore"]
    Home --> Settings["SettingsView"]
    Home --> Sheets["NewChatSheet / GroupManagementSheet"]

    Env --> Auth["AuthStore"]
    Env --> Conversations["ConversationStore"]
    Env --> API["APIClient"]
    Env --> WS["RealtimeClient"]
    Env --> Images["ImageStore"]
    Env --> Tokens["TokenStore"]

    Login --> Auth
    Settings --> Auth
    Auth --> Credentials["KeychainCredentialStore"]
    Auth --> API
    API --> Tokens
    List --> Conversations
    Conversations --> API
    Chat --> API
    Chat --> Images
    Chat --> WS
    Sheets --> API
    API --> HTTP["HTTPS API"]
    WS --> WSS["WSS notifications / presence / typing"]
```

The most important architectural rule is:

> **HTTP reads and changes persistent server data. WebSocket distributes
> notifications and temporary presence/typing state.**

Sending a chat message does not mean sending a WebSocket command. The client
creates the message through HTTP and then reconciles the HTTP response with any
WebSocket notification for the same message.

## 3. Source code organization

```text
messanger/
├── messangerApp.swift                 Application entry point and window setup
├── ContentView.swift                  Dependency injection and session gate
├── App/
│   ├── AppConfig.swift                HTTP/WS URLs and notification names
│   └── AppEnvironment.swift           Dependency construction and coordination
├── Model/
│   └── APIModels.swift                Users, conversations, messages, responses
├── Networking/
│   ├── Endpoint.swift                 HTTP routes, methods, bodies, headers
│   ├── APIClient.swift                Transport, decoding, typed API methods
│   ├── APIError.swift                 Error categories and interface messages
│   ├── ImageUpload.swift              Image validation and upload-draft model
│   ├── RealtimeEvent.swift            WebSocket event decoding
│   └── TokenStore.swift               Thread-safe in-memory session token
├── Services/
│   ├── CredentialStore.swift          Credential protocol and Keychain actor
│   ├── DateFormatters.swift           API date parsing and English presentation
│   ├── ImageStore.swift               Authenticated image cache
│   └── RealtimeClient.swift           Socket lifecycle, presence, typing
├── Stores/
│   ├── AuthStore.swift                Authentication and credential lifecycle
│   ├── ConversationStore.swift        Conversation list, previews, unread dots
│   └── ChatStore.swift                One chat's messages and message actions
├── ViewModel/
│   └── MainViewModel.swift            Tabs and panel visibility
└── View/
    ├── Home.swift                     Main split-view shell
    ├── AllChatsView.swift             Searchable conversation sidebar
    ├── ConversationRowView.swift      Conversation preview row
    ├── Login/                        Sign-in screen
    ├── Chat/                         Chat, composer, messages, images, info panel
    ├── Group/                        Group management sheet
    ├── Sheets/                       New-chat and edit-message sheets
    ├── Settings/                     Account and server information
    └── Common/                       Avatars and loading/empty/error components

Configuration/DebugInfo.plist          Local-network ATS configuration for Debug
messanger.xcodeproj/                   Application build and signing configuration
Package.swift                         Core test build definition
Tests/                                Unit and opt-in live integration tests
```

## 4. Object ownership and state

### 4.1 Application-wide dependencies

`messangerApp` owns one `AppEnvironment` using `@StateObject`.

`AppEnvironment` constructs and retains:

| Object | Responsibility | Lifetime |
|---|---|---|
| `TokenStore` | Current Bearer token | Application process |
| `APIClient` | HTTP transport and typed API operations | Application process |
| `AuthStore` | Current user, login state, automatic sign-in | Application process |
| `ConversationStore` | Conversations, selection, previews, unread dots | Application process; cleared on session end |
| `ImageStore` | Cached image bytes and shared image requests | Application process; reset on session end |
| `RealtimeClient` | Current socket, presence, typing | Application process; connection follows the session |

`ContentView` injects the environment and observable stores into the SwiftUI
environment. Descendant views access them through `@EnvironmentObject`.

The environment is also the central coordinator:

- A newly authenticated token starts the WebSocket connection.
- A profile refresh with the same token does not restart that connection.
- Logout stops realtime communication and resets conversation/image state.
- Realtime message events update conversation previews and unread dots.
- Message-deletion events invalidate cached images.
- A message for an unknown conversation triggers a conversation-list refresh.
- A successful socket authentication triggers a conversation-list refresh.
- Waking the Mac triggers a reconnect.

### 4.2 Window and chat state

Each `Home` owns a `MainViewModel` with:

- The selected tab.
- Chat-list visibility.
- Chat-info-panel visibility.

Each selected `ChatView` owns a `ChatStore` using `@StateObject`.
`Home` applies `.id(conversation.id)` to the chat view, so selecting a different
conversation creates a new chat-view identity and associated store.

`ChatStore` owns the loaded history, composer draft, reply target, upload/sending
flags, errors, and pending reaction operations for that chat.

SwiftUI sheets use local `@State` for transient form input and presentation.
For example, a new-group name does not belong in a global store.

### 4.3 Multiple windows

All windows in the same application process share authentication, the
conversation store, image cache, and WebSocket connection. They do not provide
independent account sessions.

Although panel/tab state is window-local, conversation selection and the
single `visibleConversationID` are shared. Fully independent multi-window
conversation visibility is not modeled. Separate app processes are required
to use different accounts simultaneously.

## 5. Startup and navigation

The startup path is:

```text
messangerApp
  → create AppEnvironment
  → open ContentView
  → SessionGate calls AuthStore.restoreSession()
      → show "Signing in…" while restoring
      → authenticated: show Home
      → otherwise: show LoginView
```

`SessionGate` directly observes `AuthStore`. This is important because observing
only the environment container would not automatically observe changes inside
its child store.

After authentication, `Home`:

1. Refreshes the user through `GET /api/me`.
2. Loads the conversation list.
3. Refreshes that list every 30 seconds while the scene is active.
4. Reconnects realtime communication and reloads the list when the scene becomes
   active again.

The main shell contains:

- **All Chats:** every accessible conversation.
- **Direct:** a local filter showing only direct conversations.
- **Settings:** account, server addresses, health check, version, and sign-out.

Chats use `NavigationSplitView`: conversation list on the left, selected chat on
the right, and an optional information panel inside the chat.

## 6. Authentication and automatic sign-in

### 6.1 Manual sign-in

`LoginView` owns the username/password field contents. It delegates authentication
to `AuthStore`, not directly to `URLSession`.

The store:

1. Trims whitespace from the username, but not from the password.
2. Rejects empty input locally.
3. Sets `isBusy` to prevent overlapping attempts.
4. Calls `POST /api/login`.
5. Places the returned token in `TokenStore`.
6. Attempts to save the successful credentials in Keychain.
7. Publishes `.authenticated(user)`.

If Keychain saving fails, the successful server login is still accepted. An
English warning explains that automatic sign-in is unavailable.

```mermaid
sequenceDiagram
    participant View as LoginView
    participant Auth as AuthStore
    participant API as APIClient
    participant Server as Backend
    participant Keychain as KeychainCredentialStore
    participant Env as AppEnvironment
    participant WS as RealtimeClient

    View->>Auth: login(username, password)
    Auth->>API: login(...)
    API->>Server: POST /api/login
    Server-->>API: token + user
    API-->>Auth: LoginResult
    Auth->>Auth: Update in-memory TokenStore
    Auth->>Keychain: Save successful credentials
    Auth-->>Env: Publish authenticated state
    Env->>WS: start(token)
    WS->>Server: Open WSS; send authenticate message
    Server-->>WS: authenticated + presence_snapshot
```

### 6.2 What Keychain contains

`KeychainCredentialStore` is an actor implementing the asynchronous
`CredentialStore` protocol.

It stores a generic-password item with:

- Service: `MES.messanger.credentials`.
- Account: the configured HTTP base URL's absolute string.
- Value: JSON-encoded `SavedCredentials` containing username and password.
- Synchronization disabled.
- `kSecAttrAccessibleWhenUnlockedThisDeviceOnly` requested when adding an item.

The JSON representation is stored **inside Keychain**, not as a plaintext JSON
file. Actual access remains subject to macOS Keychain permissions and platform
behavior.

The backend URL is part of the item's identity. Switching from localhost to the
production server therefore does not reuse localhost credentials automatically.

### 6.3 Automatic sign-in

At launch, `AuthStore.restoreSession()` attempts restoration once:

1. Load credentials for the configured backend.
2. If none exist, show manual login.
3. If credentials exist, perform a new `POST /api/login`.
4. Keep the newly issued token in memory.

This is **credential-based reauthentication**, not restoration of a persisted
session token and not a refresh-token flow.

Failure behavior is deliberate:

| Situation | Behavior |
|---|---|
| Backend unavailable | Keep credentials; show login/error state |
| Saved password rejected with `401` | Attempt to remove saved credentials |
| Keychain read denied or fails | Fall back to manual sign-in |
| No stored credentials | Show manual sign-in |
| Repeated view appearance | Do not start another automatic attempt |

Automatic sign-in is disabled in Xcode previews to avoid reading real account
credentials or signing into a server from a preview.

### 6.4 Expired sessions and explicit sign-out

For a protected HTTP request, `APIClient` posts `.apiUnauthorized` on `401`,
including the token used by that request.

`AuthStore` compares it with the current token before ending the session. This
prevents a delayed response for an old session from logging out a newer session.

A rejected login itself does not post this global notification.

A runtime session failure returns the interface to Login. It does **not**
automatically repeat the startup credential flow in a loop. Saved credentials
remain available for the next application launch unless an automatic login
attempt determines that they are invalid.

Explicit **Sign Out**:

1. Disables automatic sign-in and attempts Keychain deletion.
2. Attempts `POST /api/logout`.
3. Clears the local token and publishes logged-out state even if the server call
   fails.
4. Posts `.sessionDidEnd` so session-bound stores can clear their state.

A non-secret UserDefaults flag records whether automatic sign-in is enabled for
that server. It is set to false before credential deletion, so a denied Keychain
deletion cannot silently re-enable login on the next launch.

## 7. Configuration and server addresses

`AppConfig` currently defaults to:

```text
HTTP API:  https://api.nayx.eu
WebSocket: wss://api.nayx.eu/ws
```

Each address is resolved independently, in this order:

1. Environment variable (`AIRMES_HTTP_URL` or `AIRMES_WS_URL`).
2. UserDefaults override (`server.httpURL` or `server.wsURL`).
3. Compiled default.

For local UTM development:

```text
AIRMES_HTTP_URL=http://127.0.0.1:8000
AIRMES_WS_URL=ws://127.0.0.1:8001
```

`AppConfig` exposes setter/reset helpers for persisted overrides. Settings
displays the addresses but does not currently provide an address-editing form.

`APIClient`, `RealtimeClient`, and the credential store capture their addresses
when constructed. Changing configuration is therefore not a live migration of
existing dependencies; restart the application after changing the server.

## 8. HTTP networking

### 8.1 Endpoint descriptions

`Endpoint` is a `Sendable` value containing:

- HTTP method.
- Relative path.
- Optional body bytes.
- Optional content type.
- Additional headers.
- Whether authentication is required.

Factories in `Endpoint.swift` encode known request shapes. JSON requests use
`JSONSerialization`; image requests use raw `Data`.

### 8.2 Request execution

`APIClient` exposes typed methods such as `conversations()`,
`sendMessage(...)`, and `renameGroup(...)`. Views/stores generally work with
decoded models rather than JSON envelopes.

Its common transport path:

1. Resolve the endpoint path against the configured base URL.
2. Create a `URLRequest` and set method/body/headers.
3. Read a snapshot of the token and add `Authorization: Bearer ...` for protected
   routes.
4. Execute with `URLSession.data(for:)`.
5. Verify the response is HTTP and inspect its status.
6. Decode the expected response envelope, or return raw bytes for images.

The default HTTP session is ephemeral, has a 30-second request timeout and a
120-second resource timeout, and does not wait for connectivity.
The client does not implement an automatic persistent-mutation retry queue.

### 8.3 API surface

| Feature | HTTP routes used by the client |
|---|---|
| Health | `GET /api/health` |
| Authentication | `POST /api/login`, `POST /api/logout`, `GET /api/me` |
| User selection | `GET /api/users` |
| Conversations | `GET /api/conversations`, `POST /api/conversations/direct` |
| History and text | `GET/POST /api/conversations/{id}/messages` |
| Images | `POST /api/conversations/{id}/images`, `GET /api/messages/{id}/image` |
| Message editing/deletion | `PATCH/DELETE /api/messages/{id}` |
| Reactions | `PUT/DELETE /api/messages/{id}/reaction` |
| Group creation/deletion | `POST /api/groups`, `DELETE /api/groups/{id}` |
| Group membership | `POST/DELETE /api/groups/{id}/members` |
| Group name/owner/leave | `POST /api/groups/{id}/name`, `/owner`, `/leave` |

### 8.4 Error translation and logging

`APIError` distinguishes unauthorized, forbidden, not found, bad request,
oversized payload, rate limiting, server errors, transport errors, decoding
errors, and invalid responses.

Specific mappings include:

- `400` → `.badRequest`.
- `401` → `.unauthorized`.
- `403` → `.forbidden`.
- `404` → `.notFound`.
- `413` → `.payloadTooLarge`.
- `429` → `.rateLimited`, with an integer `Retry-After` when supplied.
- Other non-success statuses → `.server`.

Cancellation is preserved as `CancellationError` rather than presented as an
ordinary connectivity failure.

Logging records method, path, response code, timing, and transport/decoding
diagnostics. Request bodies and Bearer tokens are not explicitly logged.

## 9. Data models and JSON decoding

`Model/APIModels.swift` contains value-type DTOs that closely match the backend.
There is no separate persistence-model mapping layer.

| Model | Meaning |
|---|---|
| `User` | Public identity, optional profile-picture metadata and last-seen value |
| `Conversation` | General/direct/group identity, participants, optional owner |
| `Message` | Sender, content or image, dates, reply summary, reactions |
| `ImageAttachment` | Display filename, MIME type, relative media URL |
| `ReplyPreview` | Non-recursive summary of another message |
| `ReactionGroup` | An emoji and the users who selected it |

Response envelopes such as `MessagesResponse` and `MessageResponse` represent
the API's top-level JSON objects.

Decoding rules matter:

- Explicit `CodingKeys` map fields such as `display_name`, `conversation_id`, and
  `created_at`; the decoder does not globally convert every key automatically.
- General conversations may omit `participants`; these decode as an empty array.
- A null display name falls back to the username.
- A deleted sender is represented by `sender == nil`, not a decoding failure.
- Image messages may have `content == nil`.
- A null, missing, or empty image display filename becomes `"Image"`.
- Unknown conversation/message types decode as `.unknown`.
- ISO-8601 timestamps are accepted with or without fractional seconds.

The image-filename fallback prevents a valid image with no optional filename
from breaking decoding of an entire conversation history.

## 10. Conversation list and unread indicators

`ConversationStore` is responsible for:

- Loading accessible conversations.
- Keeping General first and sorting other entries by ID.
- Local search over conversation names and participant names/usernames.
- Selection through `selectedID`.
- Message previews by conversation ID.
- Session-local unread dots.
- Upserting newly created or updated conversations.

A direct conversation's display title comes from the other participant, not
from its nullable `name` field.

### Preview loading

The API does not provide a `last_message` field in the conversation list.
As a workaround, the store loads history **sequentially for up to the first
12 conversations**, once per successfully preview-loaded conversation per
session, and uses the final message.

Opening a chat and receiving realtime messages also update previews. This is a
bounded workaround, not a paginated or server-optimized conversation-summary
service.

### Unread dots

`unreadIDs` is an in-memory set of conversation IDs. A newer incoming message
marks a conversation unread if:

- It is not from the current user.
- That conversation is not considered visible.

Making a conversation visible removes its dot.

These are not message counts, read receipts, persisted read markers, or
cross-device unread state. After an event gap, the client cannot reconstruct
all closed-chat unread state from the conversation list alone.

## 11. Message history and sending

### 11.1 Loading history

`ChatView` starts `ChatStore.load()` when opened. The store retrieves the full
history with `GET /api/conversations/{id}/messages`.

While loading, realtime events are applied immediately and also buffered. After
the HTTP response replaces the server-backed history, the buffered events are
applied again. This reduces the risk that an HTTP snapshot erases a message or
reaction received during the request.

Pending optimistic messages with negative IDs are preserved when history is
replaced. History loading also updates the conversation preview.

The view renders date sections in a `LazyVStack` inside a scroll view.
There is no history pagination in the current client/API integration.

### 11.2 Optimistic text messages

Sending text follows this sequence:

```text
User presses Enter or clicks the send icon
  → validate non-whitespace text
  → stop outgoing typing state
  → append a local message with a negative ID
  → clear the composer and capture the reply target
  → POST the text over HTTP
      success:
        remove the negative-ID message
        upsert the server message by its positive ID
        update the conversation preview
      failure:
        remove the optimistic message
        restore text/reply if doing so would not overwrite a newer draft
        show an error
```

The current user determines bubble ownership through
`message.sender?.id == currentUser.id`; ownership is not stored as a separate
server-supplied `myMessage` flag.

### 11.3 Reconciling HTTP and WebSocket

The same saved message can arrive through:

1. The response to the sender's HTTP request.
2. A `message_created` WebSocket notification.

`appendIfNeeded` upserts by server message ID. Replacing an optimistic entry first
removes its temporary ID, then upserts the saved message. This avoids keeping
two final bubbles for the same ID regardless of arrival order.

This is not end-to-end exactly-once delivery. There is no client idempotency key:
if the server commits a message but its HTTP response is lost, a manual retry can
create a new server message.

## 12. Replies, editing, deletion, and reactions

`MessageRowView` exposes actions through its **right-click context menu**.
There is no separate always-visible React button in the current compact UI.

### Replies

Replying stores a message as `replyTo` and displays a banner above the composer.
The next text request includes `reply_to_id`.
Replies display a compact sender/content summary; image targets display an
image label. Reply summaries are not recursively nested.

### Editing and deletion

- Editing is offered for the current user's text messages.
- `EditMessageSheet` submits `PATCH /api/messages/{id}` and applies the returned
  full message.
- Deletion requires confirmation and calls `DELETE /api/messages/{id}`.
- A successful deletion removes the row and clears loaded reply references to
  that message.
- Deleting an image also invalidates its local image cache entry.

The backend remains responsible for enforcing ownership and conversation access.
Hiding a menu item is a usability feature, not an authorization boundary.

### Reactions

The allowed emoji are centralized in `MessageReaction.allowed`:

```text
👍  ❤️  😂  😮  😢
```

Choosing an emoji uses `PUT /api/messages/{id}/reaction`. Choosing the current
user's already-selected emoji uses `DELETE` instead. Selecting another emoji
replaces that user's previous choice.

The store prevents overlapping reaction requests for the same message.
Reaction changes are applied from server responses/events, rather than through
an optimistic local counter.

Grouped reaction chips display the emoji and, for multiple users, a count.
Their tooltips list participants, and clicking a chip toggles that reaction.

## 13. Image upload, display, and caching

### 13.1 Current attachment interface

The paperclip opens a native file importer. **The selected image is sent
immediately**, without a separate attachment-preview/send-confirmation step.

`ChatView.handleFileImport`:

1. Starts security-scoped access to the selected URL.
2. Checks that the file is non-empty and no larger than 5 MiB.
3. Reads its bytes.
4. Detects JPEG, PNG, or WebP from its signature.
5. Starts `ChatStore.sendImage(...)`.
6. Releases security-scoped file access after the bytes have been read.

The limit is `5 × 1024 × 1024` bytes. There is no automatic conversion of HEIC,
GIF, or other formats, and no client-side resizing/compression.

`APIClient` validates the signature/MIME agreement again before upload. These
client checks do not replace backend validation.

### 13.2 Upload format

Images use raw binary HTTP bodies:

```http
POST /api/conversations/{id}/images
Authorization: Bearer <session token>
Content-Type: image/png
X-Filename: optional-name.png

<raw image bytes>
```

The client does not send multipart form data or Base64 JSON. `URLSession`
handles the body length.

The optional display filename is reduced to a basename and included only if it
is safe printable ASCII, non-empty, and at most 200 UTF-8 bytes. Otherwise the
header is omitted. This is why missing filename metadata must be tolerated.

Uploads show a busy spinner, not percentage progress. Images are added to the
history after a server response or realtime event; they do not use the
negative-ID optimistic text-message mechanism.

### 13.3 Authenticated display

`MessageImageView` loads image bytes through `ImageStore` and converts them to
`NSImage`. It supplies loading/failure states and a retry action. Clicking a
loaded image opens a larger sheet.

It does not use a bare `AsyncImage` URL, because image retrieval requires the
Bearer header.

Although models include the API's relative media URL, the current download
method builds `/api/messages/{id}/image` from the message ID.

The information panel reuses the same image view/cache for its media grid,
currently limited to up to nine image messages from the loaded history.

### 13.4 Cache behavior

`ImageStore` is an actor containing:

- `NSCache<NSNumber, NSData>` keyed by message ID.
- A dictionary of in-flight `Task<Data, Error>` values.
- A generation identifier for cache resets.

A request first checks the cache, then shares any existing request for the same
ID, otherwise starts one authenticated download.

The cache is configured for 200 entries and a 128 MiB total cost limit.
These are `NSCache` limits, not a guarantee that entries remain available.
Evicted entries can be downloaded again.

The cache stores encoded image bytes; it is not a measured limit on all decoded
`NSImage` memory used by visible views.

Deletion cancels/removes an individual entry. Reset cancels outstanding
downloads, clears the cache, and changes the generation so old results cannot
repopulate the new session's cache. There is no application-managed disk image
cache or persistent offline message database.

### 13.5 Retained attachment-draft support

The core still contains `ImageUploadDraft`, `prepareAttachment`, and
`removeAttachment`, with tests for preview-style image/text sending and retry
retention. The current paperclip interface does **not** use this path; it calls
`sendImage` directly.

Consequently, those core capabilities should not be mistaken for a visible
attachment queue or automatic upload retry in the current UI.

## 14. Realtime communication

### 14.1 Connection and authentication

`RealtimeClient` is a main-actor observable service using a dedicated ephemeral
`URLSession`.

Its states are:

```text
disconnected → connecting → authenticating → connected
                                 |
                      failure / connection loss
                                 ↓
                           reconnecting
```

After opening the socket, the first message is:

```json
{"type": "authenticate", "token": "<session token>"}
```

The token is not put into the URL. The client expects `authenticated` before
normal event processing and uses a 15-second authentication-response deadline.
An authentication error can invalidate the matching local session.

### 14.2 Event routing

`RealtimeEvent` decodes by the JSON `type` field:

| Event | Client behavior |
|---|---|
| `authenticated` | Complete socket authentication and trigger resynchronization |
| `presence_snapshot` | Replace the set of online user IDs |
| `presence` | Add/remove an online user ID |
| `typing_start`, `typing_stop` | Update temporary per-conversation typing state |
| `message_created` | Upsert a loaded chat message; update list preview/unread state |
| `message_updated` | Replace the loaded message; update its list preview when applicable |
| `message_deleted` | Remove the message/reply reference and invalidate media |
| `reaction_updated` | Replace the message's grouped reactions |
| `error` | Retain an error description for connection feedback |
| Unknown type | Decode to `.unknown` without treating it as a known mutation |

`events` is a Combine `PassthroughSubject`; `didConnect` is a separate subject
used for HTTP resynchronization. `AppEnvironment` and chat stores subscribe to
these subjects.

### 14.3 Reconnect and resynchronization

Connection failures retry with increasing delays, approximately:

```text
1 s → 2 s → 4 s → 8 s → 16 s → 30 s
```

Each delay adds 0–0.5 seconds of jitter. Successful authentication resets the
failure counter. A generation ID prevents an older connection loop from
continuing after stop/restart.

The protocol does not replay missed events. After authentication:

- `AppEnvironment` reloads the conversation list.
- Each subscribed chat store requests its history again.

Only the loaded/open history is refreshed this way; the app does not fetch
every closed conversation to reconstruct missed unread counts.

There is also a manual refresh action, foreground reconnect behavior, and an
`NSWorkspace.didWakeNotification` reconnect hook. There is no separate
application-level heartbeat scheduler or network-path monitor in the current
implementation.

### 14.4 Presence

Presence lives in `RealtimeClient.onlineUserIDs`, not in a separate store.

- A set means presence is known from the current connection.
- `nil` means presence is unknown, for example after disconnection.
- A disconnected client does not claim that all other users are definitely
  offline.

The interface uses this information for direct-chat avatars and group member
avatars. Presence is temporary and is not written to disk.

### 14.5 Typing

When the composer changes:

1. Send `typing_start` when typing begins.
2. During continuous input, allow another start notification after two seconds.
3. Schedule `typing_stop` after 1.5 seconds without input.
4. Also stop on sending, clearing the composer, leaving the chat, or scene
   deactivation.

Incoming typing state expires locally after six seconds unless refreshed.
This prevents an indicator from remaining indefinitely if a stop event is
missed. Disconnect/reset clears the temporary state.

## 15. Group management

`NewChatSheet` handles both:

- Creating/reusing a direct conversation by username.
- Creating a group by name.

Direct creation accepts either a newly created or existing conversation
response. `ConversationStore.upsert` prevents duplicate list entries for the
same ID.

`GroupManagementSheet` coordinates group operations directly with `APIClient`.
It maintains a local group snapshot and form state; there is no standalone
`GroupStore`.

Owner controls include renaming, adding/removing members, transferring ownership
to an existing member, and deleting the group. A non-owner member can leave.
The owner is told to transfer ownership before leaving.

After an operation:

- Updated group objects replace the local snapshot and update the conversation
  store.
- Leave/delete removes the group from the list and clears selection if needed.
- The image store is reset on leave/delete.
- A token snapshot prevents applying a successful response to a different
  session.

The backend has no group-change WebSocket events in the integrated protocol.
The 30-second active-scene list refresh, foreground refresh, and reconnect
refresh compensate for that gap. They are not equivalent to immediate
group-membership push notifications.

## 16. Concurrency and lifecycle safety

The Xcode project enables default main-actor isolation and approachable
concurrency. Types explicitly document the exceptions they need.

| Component | Concurrency approach |
|---|---|
| Observable stores and navigation | `@MainActor` |
| Realtime client | `@MainActor`; asynchronous socket operations |
| API DTOs and endpoint values | `nonisolated`, `Sendable` |
| `APIClient` | `nonisolated`, `@unchecked Sendable`, immutable dependencies |
| `TokenStore` | `@unchecked Sendable`; token access protected by `NSLock` |
| `ImageStore` | Actor isolation |
| `KeychainCredentialStore` | Actor isolation |

`@unchecked Sendable` is a responsibility, not automatic proof of thread safety.
The HTTP client's mutable token access is delegated to the locked token store;
its decoder is constructed per decoding operation.

Lifecycle protections include:

- Conversation-store generation checks reject results from a previous session.
- Preview work is canceled when conversation state resets.
- Image-store generation changes reject pre-reset downloads.
- WebSocket generation changes stop superseded reconnect loops.
- Chat stores mark themselves ended on `.sessionDidEnd`, clear sensitive UI
  state, and ignore later message events.
- Many asynchronous operations use busy flags to prevent duplicate requests.
- Combine subscriptions are retained in `AnyCancellable` collections, commonly
  using weak captures.

These protections do not constitute a persistent offline synchronization engine,
and not every asynchronous operation is managed by one global cancellation
registry.

## 17. Interface conventions and macOS integration

The interface is English-only:

- `ContentView` injects the `en_US` locale.
- `DateFormatters` explicitly uses English date presentation.
- Message times use the user's local time zone.
- Names, group titles, filenames, and message content remain unchanged.

The login background and logo fill are flat rather than gradient-based.

Avatars use initials and a deterministic color based on ID. The `User` model
can decode profile-picture metadata, but the current avatar component does not
provide profile-image uploading or a full remote-avatar pipeline.

Keyboard interactions:

| Shortcut | Action |
|---|---|
| `⌘N` | New chat |
| `⌘R` | Refresh the selected chat's history |
| `⇧⌘I` | Choose an image |
| Enter | Send text |
| Shift+Enter | Insert a line break |

The minimum window size is 900 × 600. AppKit is used for screen sizing,
pasteboard copy, native images, blur/material support, and wake notifications.

The sandbox configuration enables outgoing network connections and read-only
access to user-selected files. `Configuration/DebugInfo.plist` enables local
networking for development without a broad arbitrary-loads ATS exception.

## 18. Security and persistence boundaries

| Data | Where it lives |
|---|---|
| Current session token | Process memory |
| Saved username/password | Keychain, scoped by backend URL |
| Automatic-sign-in enabled flag | UserDefaults; no password/token |
| Optional server URL overrides | UserDefaults |
| Conversation list, selected chat, previews | Process memory |
| Loaded messages, drafts, reply target | Chat-store memory |
| Unread dots | Process memory |
| Presence and typing | Realtime-client memory |
| Cached image bytes | In-memory `NSCache` |

There is no client-side SQLite/Core Data/SwiftData message database.

The production defaults use HTTPS/WSS and the standard platform TLS trust
mechanism. The app does not implement certificate pinning or end-to-end
encryption. HTTPS/WSS protects transport; it is not the same as preventing the
backend from reading message content.

Local HTTP/WS overrides are development options and send traffic without TLS.

Keychain access failures are handled as user-visible warnings or manual-login
fallbacks. Credentials should never be added to source files, diagnostic logs,
README examples, or committed environment files.

Server authorization remains authoritative for:

- Conversation membership.
- Message ownership.
- Group ownership.
- Image access.

## 19. Testing and development workflow

### 19.1 Core tests without an application build

`Package.swift` compiles the same core files used by the Xcode application as
`MessengerCore`. It excludes the UI, navigation model, application entry point,
assets, and `AppEnvironment`.

Run:

```sh
swift test
```

`MockURLProtocol` intercepts requests in an injected test `URLSession`. Tests
therefore exercise the real HTTP client without contacting the production
server by default.

| Test file | Main coverage |
|---|---|
| `APIClientTests.swift` | Requests, Bearer headers, bodies, raw media, HTTP/transport/decoding errors |
| `ModelTests.swift` | DTOs, optional/null fields, dates, unknown types, realtime payloads |
| `StoreTests.swift` | Draft recovery, session reset, reactions/events, deduplication, attachment-draft support |
| `ImageStoreTests.swift` | Shared downloads, cache reuse, cache reset |
| `AutomaticSignInTests.swift` | Save/restore, invalid credentials, offline behavior, logout, storage failures |
| `InterfaceLanguageTests.swift` | English date labels and source checks for Russian interface strings |

Automatic-sign-in tests use an in-memory `CredentialStore`, not a real user's
Keychain. They verify control flow, not macOS access prompts or signed-app
Keychain permissions.

### 19.2 Opt-in live tests

`LiveBackendTests` is enabled with `AIRMES_LIVE_TESTS=1`. It checks health and
authentication rejection; an optional credentialed case reads the current user,
users, conversations, and history.

For a local test backend:

```sh
AIRMES_HTTP_URL=http://127.0.0.1:8000 \
AIRMES_WS_URL=ws://127.0.0.1:8001 \
AIRMES_LIVE_TESTS=1 \
swift test --filter LiveBackendTests
```

The authenticated case reads `AIRMES_TEST_USERNAME` and
`AIRMES_TEST_PASSWORD` from the environment.

`LiveMediaTests` additionally requires `AIRMES_MUTATION_TESTS=1` and two accounts:
the variables above plus `AIRMES_OTHER_USERNAME` and `AIRMES_OTHER_PASSWORD`.
It creates a temporary group, adds the second account, uploads a PNG, verifies
authenticated download and realtime delivery, changes/removes reactions, and
attempts cleanup.

**Select the intended backend explicitly before running live tests.** Without
URL overrides, the compiled defaults point to the deployed service.
Mutation tests write real server data; use dedicated test accounts.

### 19.3 Building and checking the interface

```sh
xcodebuild \
  -project messanger.xcodeproj \
  -scheme messanger \
  -configuration Debug \
  -destination 'platform=macOS' \
  build
```

Use Xcode Run for native interaction checks. Unit/integration tests do not
replace manual verification of the file picker, context menus, Keychain
permission prompts, window behavior, or sleep/wake recovery.

### 19.4 Extending the implementation

For a new server-backed feature:

1. Confirm the backend contract.
2. Add/update a DTO and decoding tests.
3. Describe the route in `Endpoint`.
4. Add a typed `APIClient` method.
5. Add store/coordinator behavior and session-safety checks.
6. If applicable, add realtime decoding and application logic.
7. Connect the view and provide loading/error feedback.
8. Add unit tests and, when justified, an opt-in integration test.

Do not add persistent message mutations to the WebSocket client merely because
it already has an open connection.

## 20. Current limitations and troubleshooting

### Architectural limitations

- No persistent offline history, durable outbox, or background message queue.
- No history pagination.
- Conversation previews require extra history requests.
- Unread dots are local and cannot be reliably reconstructed across devices or
  missed events.
- Shared multi-window selection/visibility is not independently modeled.
- Group changes are eventually discovered by refresh, not group-specific push.
- Images have no generated thumbnails, compression, resizing, or upload
  percentage reporting.
- The compact picker path does not expose the retained attachment-draft queue.
- Avatars are generated initials, not editable profile photos.
- No voice messages, general file attachments, bots, blocking, reporting, APNs,
  or read receipts.
- Permission checks and server payload validity still need server enforcement;
  client checks only improve usability.

### Common symptoms

| Symptom                                              | Likely area to inspect                                                                                                     |
| ---------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------- |
| Login cannot reach the server                        | Effective `AppConfig` overrides, TLS/network access, `/api/health`                                                         |
| HTTP works but messages do not update live           | WSS address/path, socket authentication, `RealtimeClient.state`                                                            |
| Login appears again after backend restart            | In-memory backend session invalidated; runtime `401` ends the client session                                               |
| Automatic login does not run                         | No credentials for this exact server URL, sign-out flag disabled, Keychain denial, or one launch attempt already completed |
| Every message disappears after loading an image chat | DTO decoding; especially nullable image filename metadata                                                                  |
| A selected photo is rejected                         | Unsupported format, empty file, or size above 5 MiB; no HEIC conversion                                                    |
| Reactions seem hidden                                | Right-click a saved message and open **React**, or click an existing chip                                                  |
| A removed group remains briefly visible              | No group-change push; wait for refresh or reactivate the scene                                                             |
| Old images download again                            | `NSCache` eviction, session/cache reset, or a different message ID                                                         |

