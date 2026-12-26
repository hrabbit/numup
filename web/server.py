#!/usr/bin/env python3
"""Zero-dependency Python HTTP + SSE server for NumUp Web UI.

Run locally (safe default):
    python3 -m web.server --port 8080

Expose on LAN / all interfaces explicitly:
    python3 -m web.server --host 0.0.0.0 --port 8080
"""

import argparse
import json
import mimetypes
import queue
import sys
import threading
import time
from collections import deque
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from web.db import UserStore
from web.room_manager import RoomManager

STATIC_DIR = (Path(__file__).parent / "static").resolve()
ASSETS_DIR = (Path(__file__).parent.parent / "reports" / "assets").resolve()

MAX_BODY_BYTES = 64 * 1024  # 64 KB cap on JSON request bodies
SOCKET_TIMEOUT_SECONDS = 15.0
AUTH_RATE_WINDOW_SECONDS = 60.0
AUTH_RATE_MAX_REQUESTS = 20

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": (
        "default-src 'self'; "
        "script-src 'self'; "
        "style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data:; "
        "connect-src 'self'; "
        "frame-ancestors 'none'"
    ),
}


class RateLimiter:
    """Thread-safe per-IP sliding-window rate limiter for auth endpoints."""

    def __init__(self, max_requests: int = AUTH_RATE_MAX_REQUESTS, window: float = AUTH_RATE_WINDOW_SECONDS):
        self.max_requests = max_requests
        self.window = window
        self._lock = threading.Lock()
        self._hits: dict[str, deque[float]] = {}

    def allow(self, client_ip: str) -> bool:
        now = time.monotonic()
        cutoff = now - self.window
        with self._lock:
            bucket = self._hits.setdefault(client_ip, deque())
            while bucket and bucket[0] < cutoff:
                bucket.popleft()
            if len(bucket) >= self.max_requests:
                return False
            bucket.append(now)
            return True


class NumUpHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(
        self,
        server_address,
        handler_class,
        db_path: str = "web/numup.db",
        auth_rate_max: int = AUTH_RATE_MAX_REQUESTS,
    ):
        super().__init__(server_address, handler_class)
        self.user_store = UserStore(db_path=db_path)
        self.room_manager = RoomManager(self.user_store)
        self.auth_limiter = RateLimiter(max_requests=auth_rate_max)

    def handle_error(self, request, client_address):
        """Suppress noisy tracebacks from abrupt scanner disconnects / timeouts."""
        exc_type, _, _ = sys.exc_info()
        if exc_type in (ConnectionResetError, BrokenPipeError, TimeoutError, ConnectionAbortedError):
            return
        super().handle_error(request, client_address)

    def server_close(self):
        self.room_manager.stop()
        super().server_close()


class NumUpRequestHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = SOCKET_TIMEOUT_SECONDS

    def log_message(self, format: str, *args):
        # Keep console output tidy (suppress noisy SSE/static logs unless needed)
        pass

    def _send_security_headers(self):
        for k, v in SECURITY_HEADERS.items():
            self.send_header(k, v)

    def _send_json(self, data: Any, status: int = HTTPStatus.OK):
        raw = json.dumps(data).encode()
        self.send_response(status)
        self._send_security_headers()
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def _send_error_json(self, message: str, status: int = HTTPStatus.BAD_REQUEST):
        self._send_json({"error": message}, status=status)

    def _read_json_body(self) -> dict:
        raw_len = self.headers.get("Content-Length", "0")
        try:
            length = int(raw_len)
        except ValueError as exc:
            raise ValueError("Invalid Content-Length header.") from exc
        if length < 0:
            raise ValueError("Invalid Content-Length header.")
        if length > MAX_BODY_BYTES:
            raise OverflowError("Request body exceeds 64 KB limit.")
        if length == 0:
            return {}
        raw = self.rfile.read(length)
        return json.loads(raw.decode("utf-8"))

    def _get_token(self, query_params: dict) -> str | None:
        auth = self.headers.get("Authorization", "")
        if auth.startswith("Bearer "):
            return auth[7:].strip()
        if "token" in query_params and query_params["token"]:
            return query_params["token"][0]
        return None

    def _require_user(self, query_params: dict) -> dict | None:
        token = self._get_token(query_params)
        user = self.server.user_store.get_user_by_token(token)
        if not user:
            self._send_error_json("Authentication required.", HTTPStatus.UNAUTHORIZED)
            return None
        return user

    def _serve_safe_file(self, base_dir: Path, rel_path: str):
        try:
            candidate = (base_dir / rel_path).resolve()
        except OSError:
            self.send_error(HTTPStatus.FORBIDDEN)
            return
        if not candidate.is_relative_to(base_dir):
            self.send_error(HTTPStatus.FORBIDDEN)
            return
        if not candidate.exists() or not candidate.is_file():
            self.send_error(HTTPStatus.NOT_FOUND, "Not found")
            return
        mime, _ = mimetypes.guess_type(str(candidate))
        data = candidate.read_bytes()
        self.send_response(HTTPStatus.OK)
        self._send_security_headers()
        self.send_header("Content-Type", mime or "application/octet-stream")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _handle_sse(self, room_id: str, user: dict):
        rm: RoomManager = self.server.room_manager
        try:
            q = rm.subscribe(room_id)
            initial = rm.get_room_state(room_id, user)
        except ValueError as e:
            self._send_error_json(str(e), HTTPStatus.NOT_FOUND)
            return

        # Long-lived SSE connection: disable short read timeout while streaming
        self.connection.settimeout(None)
        self.send_response(HTTPStatus.OK)
        self._send_security_headers()
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "keep-alive")
        self.end_headers()

        try:
            payload = f"data: {json.dumps(initial)}\n\n".encode()
            self.wfile.write(payload)
            self.wfile.flush()

            while True:
                try:
                    q.get(timeout=15.0)
                    try:
                        state = rm.get_room_state(room_id, user)
                    except ValueError:
                        chunk = f"data: {json.dumps({'abandoned': True, 'room_id': room_id})}\n\n".encode()
                        self.wfile.write(chunk)
                        self.wfile.flush()
                        break
                    chunk = f"data: {json.dumps(state)}\n\n".encode()
                    self.wfile.write(chunk)
                    self.wfile.flush()
                except queue.Empty:
                    self.wfile.write(b": heartbeat\n\n")
                    self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, OSError, ValueError):
            pass
        finally:
            rm.unsubscribe(room_id, q)

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)

        # Static assets
        if path == "/" or path == "/index.html":
            self._serve_safe_file(STATIC_DIR, "index.html")
            return
        if path.startswith("/static/"):
            self._serve_safe_file(STATIC_DIR, path[len("/static/"):])
            return
        if path.startswith("/assets/"):
            self._serve_safe_file(ASSETS_DIR, path[len("/assets/"):])
            return

        # API GET routes
        if path == "/api/me":
            user = self._require_user(qs)
            if user:
                self._send_json({"user": user})
            return

        if path == "/api/rooms":
            user = self._require_user(qs)
            if user:
                self._send_json({"rooms": self.server.room_manager.list_rooms()})
            return

        parts = [p for p in path.split("/") if p]
        # /api/rooms/<room_id>
        if len(parts) == 3 and parts[0] == "api" and parts[1] == "rooms":
            user = self._require_user(qs)
            if not user:
                return
            try:
                state = self.server.room_manager.get_room_state(parts[2], user)
                self._send_json(state)
            except ValueError as e:
                self._send_error_json(str(e), HTTPStatus.NOT_FOUND)
            return

        # /api/rooms/<room_id>/events (SSE)
        if len(parts) == 4 and parts[0] == "api" and parts[1] == "rooms" and parts[3] == "events":
            user = self._require_user(qs)
            if not user:
                return
            self._handle_sse(parts[2], user)
            return

        self._send_error_json("Endpoint not found.", HTTPStatus.NOT_FOUND)

    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)

        try:
            body = self._read_json_body()
        except OverflowError as e:
            self._send_error_json(str(e), HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
            return
        except Exception:
            self._send_error_json("Invalid JSON body.")
            return

        # Public auth routes (rate-limited per client IP)
        if path in ("/api/auth/register", "/api/auth/login"):
            client_ip = self.client_address[0] if self.client_address else "unknown"
            if not self.server.auth_limiter.allow(client_ip):
                self._send_error_json(
                    "Too many authentication attempts. Please wait a minute.",
                    HTTPStatus.TOO_MANY_REQUESTS,
                )
                return

        if path == "/api/auth/register":
            try:
                res = self.server.user_store.register(
                    body.get("username", ""),
                    body.get("display_name", ""),
                    body.get("password", ""),
                )
                self._send_json(res, HTTPStatus.CREATED)
            except ValueError as e:
                self._send_error_json(str(e))
            return

        if path == "/api/auth/login":
            try:
                res = self.server.user_store.login(
                    body.get("username", ""),
                    body.get("password", ""),
                )
                self._send_json(res)
            except ValueError as e:
                self._send_error_json(str(e), HTTPStatus.UNAUTHORIZED)
            return

        if path == "/api/auth/logout":
            token = self._get_token(qs)
            self.server.user_store.logout(token)
            self._send_json({"logged_out": True})
            return

        # Authenticated routes
        user = self._require_user(qs)
        if not user:
            return

        rm: RoomManager = self.server.room_manager

        if path == "/api/rooms":
            try:
                room = rm.create_room(user, body)
                self._send_json(room.to_state_for_player(f"u_{user['id']}"), HTTPStatus.CREATED)
            except ValueError as e:
                self._send_error_json(str(e))
            return

        parts = [p for p in path.split("/") if p]
        if len(parts) == 4 and parts[0] == "api" and parts[1] == "rooms":
            room_id, action = parts[2], parts[3]
            try:
                if action == "join":
                    room = rm.join_room(room_id, user)
                elif action == "add-bot":
                    room = rm.add_bot(room_id, user, body.get("skill", "casual"))
                elif action == "remove-bot":
                    room = rm.remove_bot(room_id, user, body.get("bot_id", ""))
                elif action == "start":
                    room = rm.start_game(room_id, user)
                elif action == "lobby":
                    room = rm.back_to_lobby(room_id, user)
                elif action == "submit":
                    room = rm.submit_equation(
                        room_id,
                        user,
                        body.get("card_ids", []),
                        pass_turn=bool(body.get("pass", False)),
                    )
                elif action == "cycle":
                    room = rm.submit_cycle(room_id, user, body.get("discard_card_ids", []))
                elif action == "draw-replacement":
                    room = rm.draw_replacement(room_id, user, body.get("pile_type", "N"))
                elif action == "place-replacement":
                    room = rm.place_replacement(room_id, user, int(body.get("slot_index", -1)))
                elif action == "abandon":
                    res = rm.abandon_room(room_id, user)
                    self._send_json(res)
                    return
                else:
                    self._send_error_json("Unknown room action.", HTTPStatus.NOT_FOUND)
                    return

                self._send_json(room.to_state_for_player(f"u_{user['id']}"))
            except ValueError as e:
                self._send_error_json(str(e))
            return

        self._send_error_json("Endpoint not found.", HTTPStatus.NOT_FOUND)


def main():  # pragma: no cover
    parser = argparse.ArgumentParser(description="NumUp Multiplayer Web Server")
    parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="Bind host (default 127.0.0.1; pass 0.0.0.0 to expose on LAN)",
    )
    parser.add_argument("--port", type=int, default=8080, help="Bind port (default 8080)")
    parser.add_argument("--db", default="web/numup.db", help="SQLite database path")
    args = parser.parse_args()

    server = NumUpHTTPServer((args.host, args.port), NumUpRequestHandler, db_path=args.db)
    print(f"NumUp Web Server running at http://{args.host}:{args.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down NumUp server...")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
