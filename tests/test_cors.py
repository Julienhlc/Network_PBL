"""Browser-readiness tests for the AirMes development CORS policy."""

import http.client
import threading
import unittest

from backend.http_server import create_http_server


class CorsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.http_server = create_http_server("127.0.0.1", 0)
        self.server_thread = threading.Thread(
            target=self.http_server.serve_forever,
            daemon=True,
        )
        self.server_thread.start()
        self.server_port = self.http_server.server_address[1]

    def tearDown(self) -> None:
        self.http_server.shutdown()
        self.http_server.server_close()
        self.server_thread.join()

    def request(
        self,
        method: str,
        path: str,
        origin: str | None = None,
    ) -> tuple[int, dict[str, str], bytes]:
        """Send one request and return its status, headers, and body."""
        headers = {}
        if origin is not None:
            headers["Origin"] = origin
        if method == "OPTIONS":
            headers["Access-Control-Request-Method"] = "POST"
            headers["Access-Control-Request-Headers"] = (
                "Authorization, Content-Type, X-Filename"
            )

        connection = http.client.HTTPConnection(
            "127.0.0.1",
            self.server_port,
            timeout=5,
        )
        try:
            connection.request(method, path, headers=headers)
            response = connection.getresponse()
            response_body = response.read()
            response_headers = dict(response.getheaders())
            return response.status, response_headers, response_body
        finally:
            connection.close()

    def test_allowed_origin_preflight_includes_required_permissions(self) -> None:
        status, headers, response_body = self.request(
            "OPTIONS",
            "/api/conversations/1/images",
            "http://127.0.0.1:8080",
        )

        self.assertEqual(status, 204)
        self.assertEqual(response_body, b"")
        self.assertEqual(
            headers["Access-Control-Allow-Origin"],
            "http://127.0.0.1:8080",
        )
        self.assertIn("POST", headers["Access-Control-Allow-Methods"])
        allowed_headers = headers["Access-Control-Allow-Headers"]
        self.assertIn("Authorization", allowed_headers)
        self.assertIn("Content-Type", allowed_headers)
        self.assertIn("X-Filename", allowed_headers)

    def test_second_allowed_origin_is_accepted(self) -> None:
        status, headers, _ = self.request(
            "OPTIONS",
            "/api/login",
            "http://localhost:8080",
        )

        self.assertEqual(status, 204)
        self.assertEqual(
            headers["Access-Control-Allow-Origin"],
            "http://localhost:8080",
        )

    def test_allowed_origin_appears_on_actual_api_response(self) -> None:
        status, headers, _ = self.request(
            "GET",
            "/api/health",
            "http://127.0.0.1:8080",
        )

        self.assertEqual(status, 200)
        self.assertEqual(
            headers["Access-Control-Allow-Origin"],
            "http://127.0.0.1:8080",
        )

    def test_unknown_origin_receives_no_cors_permission_headers(self) -> None:
        _, preflight_headers, _ = self.request(
            "OPTIONS",
            "/api/login",
            "http://example.com",
        )
        _, actual_headers, _ = self.request(
            "GET",
            "/api/health",
            "http://example.com",
        )

        for headers in (preflight_headers, actual_headers):
            self.assertNotIn("Access-Control-Allow-Origin", headers)
            self.assertNotIn("Access-Control-Allow-Methods", headers)
            self.assertNotIn("Access-Control-Allow-Headers", headers)

    def test_request_without_origin_behaves_normally(self) -> None:
        status, headers, response_body = self.request("GET", "/api/health")

        self.assertEqual(status, 200)
        self.assertEqual(response_body, b'{"status": "ok"}')
        self.assertNotIn("Access-Control-Allow-Origin", headers)


if __name__ == "__main__":
    unittest.main()
