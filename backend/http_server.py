"""Minimal HTTP server and request handling for AirMes."""

import ipaddress
import json
from urllib.parse import parse_qs, urlsplit
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from backend import config
from backend.config import MAX_IMAGE_SIZE
from backend.conversations import (
    create_or_get_direct_conversation,
    get_conversation,
    list_user_conversations,
    user_can_access_conversation,
)
from backend.groups import (
    add_group_member,
    create_group,
    delete_group,
    leave_group,
    remove_group_member,
    rename_group,
    transfer_group_ownership,
)
from backend.messages import (
    create_image_message,
    delete_message,
    edit_message,
    create_message,
    get_image_file_information,
    get_messages,
    remove_message_reaction,
    set_message_reaction,
)
from backend.login_limiter import (
    clear_login_failures,
    get_retry_after_seconds,
    record_login_failure,
)
from backend.media import (
    IMAGE_FORMATS,
    detect_image_format,
    get_stored_image_path,
    remove_image_file,
    sanitize_display_filename,
    write_image_file,
)
from backend.passwords import verify_password
from backend.realtime import (
    broadcast_conversation_event,
    broadcast_user_updated,
    close_connections_for_session,
)
from backend.sessions import create_session, delete_session, get_session_user_id
from backend.users import (
    get_profile_picture,
    get_public_user_by_id,
    get_user_by_username,
    list_users,
    replace_profile_picture,
)

PROFILE_PICTURE_PATH = "/api/me/profile-picture"
IMMUTABLE_CACHE_CONTROL = "private, max-age=31536000, immutable"


class AirMesRequestHandler(BaseHTTPRequestHandler):
    """Handle the HTTP endpoints implemented by the current milestone."""

    def send_cors_headers(self, include_preflight_headers: bool = False) -> None:
        """Allow configured browser origins to call the development API."""
        request_origin = self.headers.get("Origin")
        if request_origin not in config.ALLOWED_ORIGINS:
            return

        self.send_header("Access-Control-Allow-Origin", request_origin)
        self.send_header("Vary", "Origin")
        if include_preflight_headers:
            self.send_header(
                "Access-Control-Allow-Methods",
                "GET, POST, PUT, PATCH, DELETE, OPTIONS",
            )
            self.send_header(
                "Access-Control-Allow-Headers",
                "Authorization, Content-Type, X-Filename",
            )

    def get_client_ip(self) -> str:
        """Return the client IP, trusting only the proxy-appended value.

        Behind the local TLS reverse proxy every peer address is loopback.
        The proxy appends the real client address as the last
        X-Forwarded-For entry; earlier entries can be forged by the client.
        """
        peer_ip = self.client_address[0]
        forwarded_for = self.headers.get("X-Forwarded-For")
        if forwarded_for is None:
            return peer_ip
        try:
            peer_is_loopback = ipaddress.ip_address(peer_ip).is_loopback
        except ValueError:
            return peer_ip
        if not peer_is_loopback:
            return peer_ip
        forwarded_values = [
            value.strip() for value in forwarded_for.split(",") if value.strip()
        ]
        if not forwarded_values:
            return peer_ip
        return forwarded_values[-1]

    def send_json_response(
        self,
        status_code: int,
        data: object,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        """Send one UTF-8 JSON response with an accurate content length."""
        response_body = json.dumps(data, ensure_ascii=False).encode("utf-8")

        self.send_response(status_code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(response_body)))
        for header_name, header_value in (extra_headers or {}).items():
            self.send_header(header_name, header_value)
        self.send_cors_headers()
        self.end_headers()
        self.wfile.write(response_body)

    def send_binary_response(
        self,
        content_type: str,
        data: bytes,
        filename: str | None,
        cache_control: str = IMMUTABLE_CACHE_CONTROL,
    ) -> None:
        """Send one raw image response with metadata and cache headers.

        Stored images never change, so browsers may keep them indefinitely.
        The response depends on the caller's token, so caching stays private.
        """
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", cache_control)
        self.send_cors_headers()
        if filename is not None:
            ascii_filename = filename.encode("ascii", "ignore").decode("ascii")
            ascii_filename = ascii_filename.replace('"', "")
            if ascii_filename:
                self.send_header(
                    "Content-Disposition",
                    f'inline; filename="{ascii_filename}"',
                )
        self.end_headers()
        self.wfile.write(data)

    def do_OPTIONS(self) -> None:
        """Answer browser preflight requests for API routes."""
        if not self.path.startswith("/api/"):
            self.send_json_response(HTTPStatus.NOT_FOUND, {"error": "Not found"})
            return

        self.send_response(HTTPStatus.NO_CONTENT)
        self.send_header("Content-Length", "0")
        self.send_cors_headers(include_preflight_headers=True)
        self.end_headers()

    def read_json_request_body(self) -> object:
        """Read and parse the request body using its Content-Length header."""
        content_length_text = self.headers.get("Content-Length")
        if content_length_text is None:
            raise ValueError("Content-Length is required.")

        try:
            content_length = int(content_length_text)
        except ValueError as error:
            raise ValueError("Content-Length must be an integer.") from error

        if content_length < 0:
            raise ValueError("Content-Length cannot be negative.")

        request_bytes = self.rfile.read(content_length)
        if len(request_bytes) != content_length:
            raise ValueError("Request body was shorter than Content-Length.")

        try:
            request_text = request_bytes.decode("utf-8")
            return json.loads(request_text)
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise ValueError("Request body must be valid UTF-8 JSON.") from error

    def do_GET(self) -> None:
        """Handle the implemented GET routes."""
        if self.path == "/api/health":
            self.send_json_response(HTTPStatus.OK, {"status": "ok"})
            return

        if self.path == "/api/users":
            authenticated_session = self.get_authenticated_session()
            if authenticated_session is None:
                self.send_unauthorized_response()
                return

            self.send_json_response(HTTPStatus.OK, {"users": list_users()})
            return

        if self.path == "/api/me":
            authenticated_session = self.get_authenticated_session()
            if authenticated_session is None:
                self.send_unauthorized_response()
                return

            session_token, user_id = authenticated_session
            user = get_public_user_by_id(user_id)
            if user is None:
                delete_session(session_token)
                self.send_unauthorized_response()
                return

            self.send_json_response(HTTPStatus.OK, {"user": user})
            return

        if self.path == "/api/conversations":
            self.handle_list_conversations_request()
            return

        profile_picture_user_id = self.get_profile_picture_user_id()
        if profile_picture_user_id is not None:
            self.handle_get_profile_picture_request(profile_picture_user_id)
            return

        message_route = self.get_message_resource_route()
        if message_route is not None:
            message_id, message_action = message_route
            if message_action == "image":
                self.handle_get_image_request(message_id)
                return

        conversation_id = self.get_message_route_conversation_id()
        if conversation_id is not None:
            self.handle_get_messages_request(conversation_id)
            return

        if self.path == "/api/conversations/direct":
            self.send_json_response(
                HTTPStatus.METHOD_NOT_ALLOWED,
                {"error": "Method not allowed"},
            )
            return

        if self.path == "/api/groups" or self.get_group_route() is not None:
            self.send_json_response(
                HTTPStatus.METHOD_NOT_ALLOWED,
                {"error": "Method not allowed"},
            )
            return

        if self.path in ("/api/login", "/api/logout"):
            self.send_json_response(
                HTTPStatus.METHOD_NOT_ALLOWED,
                {"error": "Method not allowed"},
            )
            return

        self.send_json_response(HTTPStatus.NOT_FOUND, {"error": "Not found"})

    def do_POST(self) -> None:
        """Handle the implemented POST routes."""
        if self.path == "/api/login":
            self.handle_login_request()
            return

        if self.path == "/api/logout":
            self.handle_logout_request()
            return

        if self.path == "/api/conversations/direct":
            self.handle_create_direct_conversation_request()
            return

        if self.path == "/api/groups":
            self.handle_create_group_request()
            return

        image_conversation_id = self.get_image_upload_conversation_id()
        if image_conversation_id is not None:
            self.handle_create_image_request(image_conversation_id)
            return

        group_route = self.get_group_route()
        if group_route is not None:
            group_id, group_action = group_route
            if group_action == "members":
                self.handle_add_group_member_request(group_id)
                return
            if group_action == "name":
                self.handle_rename_group_request(group_id)
                return
            if group_action == "owner":
                self.handle_transfer_group_ownership_request(group_id)
                return
            if group_action == "leave":
                self.handle_leave_group_request(group_id)
                return
            self.send_json_response(
                HTTPStatus.METHOD_NOT_ALLOWED,
                {"error": "Method not allowed"},
            )
            return

        conversation_id = self.get_message_route_conversation_id()
        if conversation_id is not None:
            self.handle_create_message_request(conversation_id)
            return

        if self.path in (
            "/api/health",
            "/api/users",
            "/api/me",
            "/api/conversations",
        ):
            self.send_json_response(
                HTTPStatus.METHOD_NOT_ALLOWED,
                {"error": "Method not allowed"},
            )
            return

        self.send_json_response(HTTPStatus.NOT_FOUND, {"error": "Not found"})

    def do_DELETE(self) -> None:
        """Handle the implemented DELETE routes."""
        if self.path == PROFILE_PICTURE_PATH:
            self.handle_remove_profile_picture_request()
            return

        message_route = self.get_message_resource_route()
        if message_route is not None:
            message_id, message_action = message_route
            if message_action is None:
                self.handle_delete_message_request(message_id)
                return
            if message_action == "reaction":
                self.handle_remove_message_reaction_request(message_id)
                return

        group_route = self.get_group_route()
        if group_route is None:
            self.send_json_response(HTTPStatus.NOT_FOUND, {"error": "Not found"})
            return

        group_id, group_action = group_route
        if group_action is None:
            self.handle_delete_group_request(group_id)
            return
        if group_action == "members":
            self.handle_remove_group_member_request(group_id)
            return

        self.send_json_response(
            HTTPStatus.METHOD_NOT_ALLOWED,
            {"error": "Method not allowed"},
        )

    def do_PATCH(self) -> None:
        """Handle editing an existing message."""
        message_route = self.get_message_resource_route()
        if message_route is None:
            self.send_json_response(HTTPStatus.NOT_FOUND, {"error": "Not found"})
            return

        message_id, message_action = message_route
        if message_action is not None:
            self.send_json_response(
                HTTPStatus.METHOD_NOT_ALLOWED,
                {"error": "Method not allowed"},
            )
            return

        self.handle_edit_message_request(message_id)

    def do_PUT(self) -> None:
        """Handle reactions and profile-picture uploads."""
        if self.path == PROFILE_PICTURE_PATH:
            self.handle_set_profile_picture_request()
            return

        message_route = self.get_message_resource_route()
        if message_route is None:
            self.send_json_response(HTTPStatus.NOT_FOUND, {"error": "Not found"})
            return

        message_id, message_action = message_route
        if message_action != "reaction":
            self.send_json_response(
                HTTPStatus.METHOD_NOT_ALLOWED,
                {"error": "Method not allowed"},
            )
            return

        self.handle_set_message_reaction_request(message_id)

    def get_message_route_conversation_id(self) -> int | None:
        """Return the conversation ID from an explicit message-history path."""
        path_parts = self.path.strip("/").split("/")
        if len(path_parts) != 4:
            return None
        if path_parts[:2] != ["api", "conversations"]:
            return None
        if path_parts[3] != "messages":
            return None

        try:
            conversation_id = int(path_parts[2])
        except ValueError:
            return None

        if conversation_id < 1:
            return None

        return conversation_id

    def get_image_upload_conversation_id(self) -> int | None:
        """Return the conversation ID from an explicit image-upload path."""
        path_parts = self.path.strip("/").split("/")
        if len(path_parts) != 4:
            return None
        if path_parts[:2] != ["api", "conversations"]:
            return None
        if path_parts[3] != "images":
            return None
        try:
            conversation_id = int(path_parts[2])
        except ValueError:
            return None
        return conversation_id if conversation_id > 0 else None

    def get_group_route(self) -> tuple[int, str | None] | None:
        """Return the group ID and optional action from a group path."""
        path_parts = self.path.strip("/").split("/")
        if len(path_parts) not in (3, 4):
            return None
        if path_parts[:2] != ["api", "groups"]:
            return None

        try:
            group_id = int(path_parts[2])
        except ValueError:
            return None
        if group_id < 1:
            return None

        group_action = path_parts[3] if len(path_parts) == 4 else None
        if group_action not in (None, "members", "name", "owner", "leave"):
            return None

        return group_id, group_action

    def get_profile_picture_user_id(self) -> int | None:
        """Return the user ID from /api/users/{id}/profile-picture[?v=...]."""
        path_parts = urlsplit(self.path).path.strip("/").split("/")
        if len(path_parts) != 4:
            return None
        if path_parts[:2] != ["api", "users"] or path_parts[3] != "profile-picture":
            return None
        try:
            user_id = int(path_parts[2])
        except ValueError:
            return None
        return user_id if user_id > 0 else None

    def get_message_resource_route(self) -> tuple[int, str | None] | None:
        """Return the message ID and optional action from a message path."""
        path_parts = self.path.strip("/").split("/")
        if len(path_parts) not in (3, 4):
            return None
        if path_parts[:2] != ["api", "messages"]:
            return None

        try:
            message_id = int(path_parts[2])
        except ValueError:
            return None
        if message_id < 1:
            return None

        message_action = path_parts[3] if len(path_parts) == 4 else None
        if message_action not in (None, "reaction", "image"):
            return None

        return message_id, message_action

    def read_image_request_body(self) -> bytes | None:
        """Validate an image length and read exactly that many bytes."""
        content_length_text = self.headers.get("Content-Length")
        if content_length_text is None:
            self.send_json_response(
                HTTPStatus.BAD_REQUEST,
                {"error": "Content-Length is required."},
            )
            return None
        try:
            content_length = int(content_length_text)
        except ValueError:
            self.send_json_response(
                HTTPStatus.BAD_REQUEST,
                {"error": "Content-Length must be an integer."},
            )
            return None
        if content_length <= 0:
            self.send_json_response(
                HTTPStatus.BAD_REQUEST,
                {"error": "Image body cannot be empty."},
            )
            return None
        if content_length > MAX_IMAGE_SIZE:
            self.send_json_response(
                HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
                {"error": "Image exceeds the 5 MiB limit."},
            )
            return None

        image_data = self.rfile.read(content_length)
        if len(image_data) != content_length:
            self.send_json_response(
                HTTPStatus.BAD_REQUEST,
                {"error": "Request body was shorter than Content-Length."},
            )
            return None
        return image_data

    def handle_login_request(self) -> None:
        """Validate login JSON and verify the supplied user credentials."""
        try:
            request_data = self.read_json_request_body()
        except ValueError as error:
            self.send_json_response(
                HTTPStatus.BAD_REQUEST,
                {"success": False, "error": str(error)},
            )
            return

        if not isinstance(request_data, dict):
            self.send_json_response(
                HTTPStatus.BAD_REQUEST,
                {"success": False, "error": "JSON body must be an object."},
            )
            return

        username = request_data.get("username")
        password = request_data.get("password")

        if not isinstance(username, str) or not username.strip():
            self.send_missing_login_fields_response()
            return
        if not isinstance(password, str) or not password:
            self.send_missing_login_fields_response()
            return

        client_ip = self.get_client_ip()
        retry_after_seconds = get_retry_after_seconds(client_ip)
        if retry_after_seconds is not None:
            self.send_json_response(
                HTTPStatus.TOO_MANY_REQUESTS,
                {
                    "success": False,
                    "error": "Too many login attempts. Try again later.",
                },
                {"Retry-After": str(retry_after_seconds)},
            )
            return

        user = get_user_by_username(username)
        if user is None or not verify_password(password, user["password_hash"]):
            record_login_failure(client_ip)
            self.send_json_response(
                HTTPStatus.UNAUTHORIZED,
                {"success": False, "error": "Invalid username or password"},
            )
            return

        clear_login_failures(client_ip)
        session_token = create_session(int(user["id"]))
        self.send_json_response(
            HTTPStatus.OK,
            {
                "success": True,
                "token": session_token,
                "user": {
                    "id": user["id"],
                    "username": user["username"],
                    "display_name": user["display_name"],
                },
            },
        )

    def handle_logout_request(self) -> None:
        """Delete the current valid session token."""
        authenticated_session = self.get_authenticated_session()
        if authenticated_session is None:
            self.send_unauthorized_response()
            return

        session_token, _ = authenticated_session
        if not delete_session(session_token):
            self.send_unauthorized_response()
            return

        close_connections_for_session(session_token)
        self.send_json_response(HTTPStatus.OK, {"success": True})

    def handle_list_conversations_request(self) -> None:
        """Return conversations available to the authenticated user."""
        user_id = self.require_authenticated_user_id()
        if user_id is None:
            return

        conversations = list_user_conversations(user_id)
        self.send_json_response(
            HTTPStatus.OK,
            {"conversations": conversations},
        )

    def handle_create_direct_conversation_request(self) -> None:
        """Create or reuse a direct conversation with a target username."""
        user_id = self.require_authenticated_user_id()
        if user_id is None:
            return

        try:
            request_data = self.read_json_request_body()
        except ValueError as error:
            self.send_json_response(
                HTTPStatus.BAD_REQUEST,
                {"error": str(error)},
            )
            return

        if not isinstance(request_data, dict):
            self.send_json_response(
                HTTPStatus.BAD_REQUEST,
                {"error": "JSON body must be an object."},
            )
            return

        target_username = request_data.get("username")
        if not isinstance(target_username, str) or not target_username.strip():
            self.send_json_response(
                HTTPStatus.BAD_REQUEST,
                {"error": "username is required"},
            )
            return

        target_user = get_user_by_username(target_username)
        if target_user is None:
            self.send_json_response(
                HTTPStatus.NOT_FOUND,
                {"error": "User not found"},
            )
            return

        target_user_id = int(target_user["id"])
        if target_user_id == user_id:
            self.send_json_response(
                HTTPStatus.BAD_REQUEST,
                {"error": "Cannot create a direct conversation with yourself"},
            )
            return

        conversation, was_created = create_or_get_direct_conversation(
            user_id,
            target_user_id,
        )
        status_code = HTTPStatus.CREATED if was_created else HTTPStatus.OK
        self.send_json_response(
            status_code,
            {"conversation": conversation},
        )

    def handle_get_messages_request(self, conversation_id: int) -> None:
        """Return message history when the authenticated user has access."""
        user_id = self.require_authenticated_user_id()
        if user_id is None:
            return

        conversation = get_conversation(conversation_id)
        if conversation is None:
            self.send_json_response(
                HTTPStatus.NOT_FOUND,
                {"error": "Conversation not found"},
            )
            return

        if not user_can_access_conversation(user_id, conversation_id):
            self.send_json_response(
                HTTPStatus.FORBIDDEN,
                {"error": "Conversation access denied"},
            )
            return

        self.send_json_response(
            HTTPStatus.OK,
            {"messages": get_messages(conversation_id)},
        )

    def handle_create_message_request(self, conversation_id: int) -> None:
        """Store a text message using the authenticated user as sender."""
        user_id = self.require_authenticated_user_id()
        if user_id is None:
            return

        conversation = get_conversation(conversation_id)
        if conversation is None:
            self.send_json_response(
                HTTPStatus.NOT_FOUND,
                {"error": "Conversation not found"},
            )
            return

        if not user_can_access_conversation(user_id, conversation_id):
            self.send_json_response(
                HTTPStatus.FORBIDDEN,
                {"error": "Conversation access denied"},
            )
            return

        try:
            request_data = self.read_json_request_body()
        except ValueError as error:
            self.send_json_response(
                HTTPStatus.BAD_REQUEST,
                {"error": str(error)},
            )
            return

        if not isinstance(request_data, dict):
            self.send_json_response(
                HTTPStatus.BAD_REQUEST,
                {"error": "JSON body must be an object."},
            )
            return

        content = request_data.get("content")
        if not isinstance(content, str) or not content.strip():
            self.send_json_response(
                HTTPStatus.BAD_REQUEST,
                {"error": "Message content cannot be empty."},
            )
            return

        reply_to_id = request_data.get("reply_to_id")
        if reply_to_id is not None:
            if isinstance(reply_to_id, bool) or not isinstance(reply_to_id, int):
                self.send_json_response(
                    HTTPStatus.BAD_REQUEST,
                    {"error": "reply_to_id must be an integer."},
                )
                return
            if reply_to_id < 1:
                self.send_json_response(
                    HTTPStatus.BAD_REQUEST,
                    {"error": "reply_to_id must be positive."},
                )
                return

        try:
            message = create_message(
                conversation_id,
                user_id,
                content,
                reply_to_id,
            )
        except LookupError as error:
            self.send_json_response(HTTPStatus.NOT_FOUND, {"error": str(error)})
            return
        except ValueError as error:
            self.send_json_response(HTTPStatus.BAD_REQUEST, {"error": str(error)})
            return

        self.send_json_response(
            HTTPStatus.CREATED,
            {"message": message},
        )
        broadcast_conversation_event(
            conversation_id,
            {
                "type": "message_created",
                "conversation_id": conversation_id,
                "message": message,
            },
        )

    def handle_create_image_request(self, conversation_id: int) -> None:
        """Validate, store, and create one authenticated image message."""
        user_id = self.require_authenticated_user_id()
        if user_id is None:
            return

        conversation = get_conversation(conversation_id)
        if conversation is None:
            self.send_json_response(
                HTTPStatus.NOT_FOUND,
                {"error": "Conversation not found"},
            )
            return
        if not user_can_access_conversation(user_id, conversation_id):
            self.send_json_response(
                HTTPStatus.FORBIDDEN,
                {"error": "Conversation access denied"},
            )
            return

        declared_content_type = self.headers.get("Content-Type")
        supported_content_types = {
            content_type for _, content_type in IMAGE_FORMATS.values()
        }
        if declared_content_type not in supported_content_types:
            self.send_json_response(
                HTTPStatus.BAD_REQUEST,
                {"error": "Content-Type must be image/jpeg, image/png, or image/webp."},
            )
            return

        image_data = self.read_image_request_body()
        if image_data is None:
            return

        image_format = detect_image_format(image_data)
        if image_format is None:
            self.send_json_response(
                HTTPStatus.BAD_REQUEST,
                {"error": "Image data is not a supported JPEG, PNG, or WebP file."},
            )
            return
        _, detected_content_type = IMAGE_FORMATS[image_format]
        if declared_content_type != detected_content_type:
            self.send_json_response(
                HTTPStatus.BAD_REQUEST,
                {"error": "Content-Type does not match the image data."},
            )
            return

        display_filename = sanitize_display_filename(self.headers.get("X-Filename"))
        try:
            stored_filename = write_image_file(image_data, image_format)
        except OSError:
            self.send_json_response(
                HTTPStatus.INTERNAL_SERVER_ERROR,
                {"error": "Image file could not be stored."},
            )
            return
        try:
            message = create_image_message(
                conversation_id,
                user_id,
                stored_filename,
                display_filename,
                detected_content_type,
            )
        except Exception:
            remove_image_file(stored_filename)
            self.send_json_response(
                HTTPStatus.INTERNAL_SERVER_ERROR,
                {"error": "Image message could not be stored."},
            )
            return

        self.send_json_response(HTTPStatus.CREATED, {"message": message})
        broadcast_conversation_event(
            conversation_id,
            {
                "type": "message_created",
                "conversation_id": conversation_id,
                "message": message,
            },
        )

    def handle_get_image_request(self, message_id: int) -> None:
        """Return raw image bytes when the authenticated user has access."""
        user_id = self.require_authenticated_user_id()
        if user_id is None:
            return

        image_information = get_image_file_information(message_id)
        if image_information is None:
            self.send_json_response(HTTPStatus.NOT_FOUND, {"error": "Image not found"})
            return
        if not user_can_access_conversation(
            user_id,
            image_information["conversation_id"],
        ):
            self.send_json_response(
                HTTPStatus.FORBIDDEN,
                {"error": "Conversation access denied"},
            )
            return

        image_path = get_stored_image_path(image_information["image_path"])
        try:
            image_data = image_path.read_bytes()
        except FileNotFoundError:
            self.send_json_response(HTTPStatus.NOT_FOUND, {"error": "Image file not found"})
            return

        self.send_binary_response(
            image_information["image_content_type"],
            image_data,
            image_information["image_filename"],
        )

    def handle_get_profile_picture_request(self, user_id: int) -> None:
        """Return a user's profile picture to any authenticated user.

        Clients add ``?v=<version>`` (the stored filename) to the URL; such
        versioned URLs never change content and may be cached indefinitely.
        """
        if self.require_authenticated_user_id() is None:
            return

        stored_filename = get_profile_picture(user_id)
        if stored_filename is None:
            self.send_json_response(
                HTTPStatus.NOT_FOUND,
                {"error": "Profile picture not found"},
            )
            return

        content_type = None
        for extension, image_content_type in IMAGE_FORMATS.values():
            if stored_filename.endswith(extension):
                content_type = image_content_type
        try:
            image_data = get_stored_image_path(stored_filename).read_bytes()
        except FileNotFoundError:
            content_type = None
        if content_type is None:
            self.send_json_response(
                HTTPStatus.NOT_FOUND,
                {"error": "Profile picture not found"},
            )
            return

        versioned = "v" in parse_qs(urlsplit(self.path).query)
        self.send_binary_response(
            content_type,
            image_data,
            None,
            IMMUTABLE_CACHE_CONTROL if versioned else "private, no-cache",
        )

    def handle_set_profile_picture_request(self) -> None:
        """Validate and store the authenticated user's new profile picture."""
        user_id = self.require_authenticated_user_id()
        if user_id is None:
            return

        declared_content_type = self.headers.get("Content-Type")
        supported_content_types = {
            content_type for _, content_type in IMAGE_FORMATS.values()
        }
        if declared_content_type not in supported_content_types:
            self.send_json_response(
                HTTPStatus.BAD_REQUEST,
                {"error": "Content-Type must be image/jpeg, image/png, or image/webp."},
            )
            return

        image_data = self.read_image_request_body()
        if image_data is None:
            return

        image_format = detect_image_format(image_data)
        if image_format is None or IMAGE_FORMATS[image_format][1] != declared_content_type:
            self.send_json_response(
                HTTPStatus.BAD_REQUEST,
                {"error": "Image data is not a matching JPEG, PNG, or WebP file."},
            )
            return

        try:
            stored_filename = write_image_file(image_data, image_format)
        except OSError:
            self.send_json_response(
                HTTPStatus.INTERNAL_SERVER_ERROR,
                {"error": "Image file could not be stored."},
            )
            return
        try:
            previous_filename = replace_profile_picture(user_id, stored_filename)
        except Exception:
            remove_image_file(stored_filename)
            self.send_json_response(
                HTTPStatus.INTERNAL_SERVER_ERROR,
                {"error": "Profile picture could not be stored."},
            )
            return

        remove_image_file(previous_filename)
        self.send_profile_update(user_id)

    def handle_remove_profile_picture_request(self) -> None:
        """Remove the authenticated user's profile picture, if any."""
        user_id = self.require_authenticated_user_id()
        if user_id is None:
            return

        try:
            previous_filename = replace_profile_picture(user_id, None)
        except LookupError:
            self.send_unauthorized_response()
            return
        remove_image_file(previous_filename)
        self.send_profile_update(user_id)

    def send_profile_update(self, user_id: int) -> None:
        """Answer with the updated user and notify realtime clients."""
        user = get_public_user_by_id(user_id)
        self.send_json_response(HTTPStatus.OK, {"user": user})
        if user is not None:
            broadcast_user_updated(user)

    def handle_edit_message_request(self, message_id: int) -> None:
        """Edit a message using its authenticated sender."""
        user_id = self.require_authenticated_user_id()
        if user_id is None:
            return

        content = self.read_required_text_field("content")
        if content is None:
            return

        try:
            message = edit_message(message_id, user_id, content)
        except (LookupError, PermissionError, ValueError) as error:
            self.send_message_error_response(error)
            return

        self.send_json_response(HTTPStatus.OK, {"message": message})
        broadcast_conversation_event(
            message["conversation_id"],
            {
                "type": "message_updated",
                "conversation_id": message["conversation_id"],
                "message": message,
            },
        )

    def handle_delete_message_request(self, message_id: int) -> None:
        """Permanently delete a message using its authenticated sender."""
        user_id = self.require_authenticated_user_id()
        if user_id is None:
            return

        try:
            conversation_id = delete_message(message_id, user_id)
        except (LookupError, PermissionError, ValueError) as error:
            self.send_message_error_response(error)
            return

        self.send_json_response(HTTPStatus.OK, {"success": True})
        broadcast_conversation_event(
            conversation_id,
            {
                "type": "message_deleted",
                "conversation_id": conversation_id,
                "message_id": message_id,
            },
        )

    def handle_set_message_reaction_request(self, message_id: int) -> None:
        """Create or replace the authenticated user's message reaction."""
        user_id = self.require_authenticated_user_id()
        if user_id is None:
            return

        reaction = self.read_required_text_field("reaction")
        if reaction is None:
            return

        try:
            message = set_message_reaction(message_id, user_id, reaction)
        except (LookupError, PermissionError, ValueError) as error:
            self.send_message_error_response(error)
            return

        self.send_json_response(HTTPStatus.OK, {"message": message})
        broadcast_conversation_event(
            message["conversation_id"],
            {
                "type": "reaction_updated",
                "conversation_id": message["conversation_id"],
                "message_id": message_id,
                "reactions": message["reactions"],
            },
        )

    def handle_remove_message_reaction_request(self, message_id: int) -> None:
        """Remove the authenticated user's reaction if one exists."""
        user_id = self.require_authenticated_user_id()
        if user_id is None:
            return

        try:
            message = remove_message_reaction(message_id, user_id)
        except (LookupError, PermissionError, ValueError) as error:
            self.send_message_error_response(error)
            return

        self.send_json_response(HTTPStatus.OK, {"message": message})
        broadcast_conversation_event(
            message["conversation_id"],
            {
                "type": "reaction_updated",
                "conversation_id": message["conversation_id"],
                "message_id": message_id,
                "reactions": message["reactions"],
            },
        )

    def send_message_error_response(self, error: Exception) -> None:
        """Map a message operation error to a simple JSON HTTP response."""
        if isinstance(error, LookupError):
            status_code = HTTPStatus.NOT_FOUND
        elif isinstance(error, PermissionError):
            status_code = HTTPStatus.FORBIDDEN
        else:
            status_code = HTTPStatus.BAD_REQUEST

        self.send_json_response(status_code, {"error": str(error)})

    def read_required_text_field(self, field_name: str) -> str | None:
        """Read a JSON object and return one required non-empty text field."""
        try:
            request_data = self.read_json_request_body()
        except ValueError as error:
            self.send_json_response(
                HTTPStatus.BAD_REQUEST,
                {"error": str(error)},
            )
            return None

        if not isinstance(request_data, dict):
            self.send_json_response(
                HTTPStatus.BAD_REQUEST,
                {"error": "JSON body must be an object."},
            )
            return None

        field_value = request_data.get(field_name)
        if not isinstance(field_value, str) or not field_value.strip():
            self.send_json_response(
                HTTPStatus.BAD_REQUEST,
                {"error": f"{field_name} is required"},
            )
            return None

        return field_value

    def handle_create_group_request(self) -> None:
        """Create a group owned by the authenticated user."""
        user_id = self.require_authenticated_user_id()
        if user_id is None:
            return

        group_name = self.read_required_text_field("name")
        if group_name is None:
            return

        try:
            group_id = create_group(user_id, group_name)
        except (LookupError, PermissionError, ValueError, RuntimeError) as error:
            self.send_group_error_response(error)
            return

        self.send_json_response(
            HTTPStatus.CREATED,
            {"group": get_conversation(group_id)},
        )

    def handle_add_group_member_request(self, group_id: int) -> None:
        """Add a username to a group when requested by its owner."""
        user_id = self.require_authenticated_user_id()
        if user_id is None:
            return

        username = self.read_required_text_field("username")
        if username is None:
            return

        try:
            member_was_added = add_group_member(group_id, user_id, username)
        except (LookupError, PermissionError, ValueError, RuntimeError) as error:
            self.send_group_error_response(error)
            return

        self.send_json_response(
            HTTPStatus.OK,
            {
                "member_added": member_was_added,
                "group": get_conversation(group_id),
            },
        )

    def handle_remove_group_member_request(self, group_id: int) -> None:
        """Remove a username from a group when requested by its owner."""
        user_id = self.require_authenticated_user_id()
        if user_id is None:
            return

        username = self.read_required_text_field("username")
        if username is None:
            return

        try:
            remove_group_member(group_id, user_id, username)
        except (LookupError, PermissionError, ValueError, RuntimeError) as error:
            self.send_group_error_response(error)
            return

        self.send_json_response(
            HTTPStatus.OK,
            {"group": get_conversation(group_id)},
        )

    def handle_rename_group_request(self, group_id: int) -> None:
        """Rename a group when requested by its owner."""
        user_id = self.require_authenticated_user_id()
        if user_id is None:
            return

        group_name = self.read_required_text_field("name")
        if group_name is None:
            return

        try:
            rename_group(group_id, user_id, group_name)
        except (LookupError, PermissionError, ValueError, RuntimeError) as error:
            self.send_group_error_response(error)
            return

        self.send_json_response(
            HTTPStatus.OK,
            {"group": get_conversation(group_id)},
        )

    def handle_transfer_group_ownership_request(self, group_id: int) -> None:
        """Transfer a group to an existing member."""
        user_id = self.require_authenticated_user_id()
        if user_id is None:
            return

        username = self.read_required_text_field("username")
        if username is None:
            return

        try:
            transfer_group_ownership(group_id, user_id, username)
        except (LookupError, PermissionError, ValueError, RuntimeError) as error:
            self.send_group_error_response(error)
            return

        self.send_json_response(
            HTTPStatus.OK,
            {"group": get_conversation(group_id)},
        )

    def handle_leave_group_request(self, group_id: int) -> None:
        """Remove the authenticated normal member from a group."""
        user_id = self.require_authenticated_user_id()
        if user_id is None:
            return

        try:
            leave_group(group_id, user_id)
        except (LookupError, PermissionError, ValueError, RuntimeError) as error:
            self.send_group_error_response(error)
            return

        self.send_json_response(HTTPStatus.OK, {"success": True})

    def handle_delete_group_request(self, group_id: int) -> None:
        """Delete a group when requested by its owner."""
        user_id = self.require_authenticated_user_id()
        if user_id is None:
            return

        try:
            delete_group(group_id, user_id)
        except (LookupError, PermissionError, ValueError, RuntimeError) as error:
            self.send_group_error_response(error)
            return

        self.send_json_response(HTTPStatus.OK, {"success": True})

    def send_group_error_response(self, error: Exception) -> None:
        """Map a group operation error to a simple JSON HTTP response."""
        if isinstance(error, LookupError):
            status_code = HTTPStatus.NOT_FOUND
        elif isinstance(error, PermissionError):
            status_code = HTTPStatus.FORBIDDEN
        elif isinstance(error, ValueError):
            status_code = HTTPStatus.BAD_REQUEST
        else:
            status_code = HTTPStatus.INTERNAL_SERVER_ERROR

        self.send_json_response(status_code, {"error": str(error)})

    def get_authenticated_session(self) -> tuple[str, int] | None:
        """Resolve a valid Bearer token to its token and user ID."""
        authorization_header = self.headers.get("Authorization")
        if authorization_header is None:
            return None

        authorization_parts = authorization_header.split()
        if len(authorization_parts) != 2:
            return None

        authorization_scheme, session_token = authorization_parts
        if authorization_scheme != "Bearer" or not session_token:
            return None

        user_id = get_session_user_id(session_token)
        if user_id is None:
            return None

        return session_token, user_id

    def require_authenticated_user_id(self) -> int | None:
        """Return the authenticated user ID or send a 401 response."""
        authenticated_session = self.get_authenticated_session()
        if authenticated_session is None:
            self.send_unauthorized_response()
            return None

        _, user_id = authenticated_session
        return user_id

    def send_missing_login_fields_response(self) -> None:
        """Send the shared error for missing or empty login fields."""
        self.send_json_response(
            HTTPStatus.BAD_REQUEST,
            {"success": False, "error": "username and password are required"},
        )

    def send_unauthorized_response(self) -> None:
        """Send the shared response for missing or invalid authentication."""
        self.send_json_response(
            HTTPStatus.UNAUTHORIZED,
            {"success": False, "error": "Authentication required"},
        )


def create_http_server(host: str, port: int) -> ThreadingHTTPServer:
    """Create an AirMes HTTP server bound to the requested address."""
    return ThreadingHTTPServer((host, port), AirMesRequestHandler)
