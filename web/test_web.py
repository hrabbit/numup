#!/usr/bin/env python3
"""End-to-end HTTP integration tests for the NumUp Web UI server."""

import json
import tempfile
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from web.server import NumUpHTTPServer, NumUpRequestHandler


class TestNumUpWebServer(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self._tmp.close()
        self.server = NumUpHTTPServer(
            ("127.0.0.1", 0), NumUpRequestHandler, db_path=self._tmp.name
        )
        self.port = self.server.server_address[1]
        self.base = f"http://127.0.0.1:{self.port}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()

    def _req(self, path, method="GET", body=None, token=None):
        headers = {}
        data = None
        if body is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(body).encode("utf-8")
        if token:
            headers["Authorization"] = f"Bearer {token}"
        req = Request(self.base + path, data=data, headers=headers, method=method)
        with urlopen(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))

    def test_static_and_logo_assets_served(self):
        for path in (
            "/",
            "/static/styles.css",
            "/static/app.js",
            "/assets/numup_logo.png",
            "/assets/numup_watermark.png",
        ):
            with urlopen(self.base + path, timeout=5) as resp:
                self.assertEqual(resp.status, 200)
                self.assertGreater(len(resp.read()), 100)

    def test_full_registration_room_bots_and_round_flow(self):
        # 1. Register & login
        st, reg = self._req(
            "/api/auth/register",
            "POST",
            {"username": "alice", "display_name": "Alice", "password": "secret"},
        )
        self.assertEqual(st, 201)
        token = reg["token"]
        self.assertEqual(reg["user"]["username"], "alice")

        st, login = self._req(
            "/api/auth/login", "POST", {"username": "alice", "password": "secret"}
        )
        self.assertEqual(st, 200)
        self.assertIn("token", login)

        # Duplicate registration should fail
        with self.assertRaises(HTTPError) as ctx:
            self._req(
                "/api/auth/register",
                "POST",
                {"username": "alice", "display_name": "Alice2", "password": "secret"},
            )
        self.assertEqual(ctx.exception.code, 400)

        # 2. Create room & add bots of all 3 skill levels
        st, room = self._req(
            "/api/rooms",
            "POST",
            {
                "name": "Test Table",
                "max_players": 4,
                "table_layout": "NN_OP_N",
                "round_seconds": 60,
                "target_score": 15,
            },
            token=token,
        )
        self.assertEqual(st, 201)
        rid = room["room_id"]

        for skill in ("novice", "casual", "expert"):
            st, room = self._req(
                f"/api/rooms/{rid}/add-bot", "POST", {"skill": skill}, token=token
            )
            self.assertEqual(st, 200)
        self.assertEqual(len(room["players"]), 4)

        # 3. Start game -> SOLVING
        st, room = self._req(f"/api/rooms/{rid}/start", "POST", {}, token=token)
        self.assertEqual(st, 200)
        self.assertEqual(room["phase"], "SOLVING")
        self.assertIsNotNone(room["target"])
        self.assertGreater(room["time_left"], 0)

        me = next(p for p in room["players"] if p["player_id"] == room["viewer_id"])
        self.assertEqual(len(me["hand"]), 6)

        # Find a valid 1-op submission from my hand (prefer '+' or '-' or '*')
        nums = [c for c in me["hand"] if c["type"] == "N"]
        ops = [c for c in me["hand"] if c["type"] == "OP"]
        safe_op = next((o for o in ops if o["value"] != "/"), None)
        if safe_op:
            st, room = self._req(
                f"/api/rooms/{rid}/submit",
                "POST",
                {"card_ids": [nums[0]["id"], safe_op["id"], nums[1]["id"]]},
                token=token,
            )
        else:
            st, room = self._req(
                f"/api/rooms/{rid}/submit", "POST", {"pass": True}, token=token
            )
        self.assertEqual(st, 200)
        # Since all bots auto-solve, room immediately resolves to CYCLING
        self.assertEqual(room["phase"], "CYCLING")

        # 4. Optional hand refresh & refill -> REPLACING (bots auto-replace up to human turn)
        st, room = self._req(
            f"/api/rooms/{rid}/cycle", "POST", {"discard_card_ids": []}, token=token
        )
        self.assertEqual(st, 200)
        self.assertEqual(room["phase"], "REPLACING")
        self.assertEqual(room["active_replacer"], room["viewer_id"])

        # 5. Human draws and places replacement(s) -> transitions to Round 2 SOLVING!
        while room["phase"] == "REPLACING" and room["active_replacer"] == room["viewer_id"]:
            st, room = self._req(
                f"/api/rooms/{rid}/draw-replacement",
                "POST",
                {"pile_type": "N"},
                token=token,
            )
            self.assertEqual(st, 200)
            self.assertIsNotNone(room["pending_draw_card"])
            legal_slot = next(s for s in room["table_slots"] if s["legal_target"])
            st, room = self._req(
                f"/api/rooms/{rid}/place-replacement",
                "POST",
                {"slot_index": legal_slot["index"]},
                token=token,
            )
            self.assertEqual(st, 200)

        self.assertEqual(room["phase"], "SOLVING")
        self.assertEqual(room["round_number"], 2)

        # 6. Host abandons the room -> removed from /api/rooms
        st, ab = self._req(f"/api/rooms/{rid}/abandon", "POST", {}, token=token)
        self.assertEqual(st, 200)
        self.assertTrue(ab["abandoned"])
        self.assertTrue(ab["room_deleted"])

        st, rooms_after = self._req("/api/rooms", "GET", token=token)
        self.assertEqual(st, 200)
        self.assertFalse(any(r["room_id"] == rid for r in rooms_after["rooms"]))

    def test_unlimited_timer_room(self):
        st, reg = self._req(
            "/api/auth/register",
            "POST",
            {"username": "timeless", "display_name": "Timeless", "password": "secret"},
        )
        token = reg["token"]
        st, room = self._req(
            "/api/rooms",
            "POST",
            {
                "name": "Relaxed Table",
                "max_players": 2,
                "round_seconds": 0,
                "replacement_seconds": 0,
            },
            token=token,
        )
        self.assertEqual(st, 201)
        rid = room["room_id"]
        self.assertEqual(room["settings"]["round_seconds"], 0)
        self.assertEqual(room["settings"]["replacement_seconds"], 0)
        self._req(f"/api/rooms/{rid}/add-bot", "POST", {"skill": "casual"}, token=token)
        st, room = self._req(f"/api/rooms/{rid}/start", "POST", {}, token=token)
        self.assertEqual(st, 200)
        self.assertEqual(room["phase"], "SOLVING")
        self.assertIsNone(room["time_left"])
        # Pass & cycle -> enter REPLACING with unlimited replacement timer (time_left is None)
        self._req(f"/api/rooms/{rid}/submit", "POST", {"pass": True}, token=token)
        st, room = self._req(
            f"/api/rooms/{rid}/cycle", "POST", {"discard_card_ids": []}, token=token
        )
        self.assertEqual(room["phase"], "REPLACING")
        self.assertIsNone(room["time_left"])

    def test_replacement_timer_auto_place_and_user_stats_update(self):
        st, reg = self._req(
            "/api/auth/register",
            "POST",
            {"username": "bob", "display_name": "Bob", "password": "secret"},
        )
        token = reg["token"]
        # Target score 5 so game finishes quickly; 2 players
        st, room = self._req(
            "/api/rooms",
            "POST",
            {"name": "Quick Stats", "max_players": 2, "target_score": 5},
            token=token,
        )
        rid = room["room_id"]
        self._req(f"/api/rooms/{rid}/add-bot", "POST", {"skill": "expert"}, token=token)
        st, room = self._req(f"/api/rooms/{rid}/start", "POST", {}, token=token)

        # Play rounds until GAME_OVER; test replacement timer & timeout auto-place on round 1
        checked_repl_timer = False
        for _ in range(10):
            if room["phase"] == "GAME_OVER":
                break
            if room["phase"] == "SOLVING":
                st, room = self._req(
                    f"/api/rooms/{rid}/submit", "POST", {"pass": True}, token=token
                )
            if room["phase"] == "CYCLING":
                st, room = self._req(
                    f"/api/rooms/{rid}/cycle", "POST", {"discard_card_ids": []}, token=token
                )
            if room["phase"] == "REPLACING":
                if not checked_repl_timer:
                    self.assertIsNotNone(room["time_left"])
                    self.assertLessEqual(room["time_left"], 30.0)
                    # Trigger timeout auto-placement directly and verify game advances cleanly
                    rm_room = self.server.room_manager.rooms[rid]
                    while rm_room.phase == "REPLACING":
                        rm_room.auto_place_timed_out_replacement()
                    st, room = self._req(f"/api/rooms/{rid}", "GET", token=token)
                    self.assertEqual(room["phase"], "SOLVING")
                    checked_repl_timer = True
                else:
                    rm_room = self.server.room_manager.rooms[rid]
                    while rm_room.phase == "REPLACING":
                        rm_room.auto_place_timed_out_replacement()
                    st, room = self._req(f"/api/rooms/{rid}", "GET", token=token)

        self.assertEqual(room["phase"], "GAME_OVER")
        st, me = self._req("/api/me", "GET", token=token)
        self.assertEqual(me["user"]["games_played"], 1)

    def test_full_hand_all_in_scoring_and_zero_floor(self):
        from web.room_manager import CardItem, GameRoom, RoomPlayer

        p1 = RoomPlayer(player_id="u_1", user_id=1, name="Alice")
        p2 = RoomPlayer(player_id="u_2", user_id=2, name="Bob")
        room = GameRoom(room_id="ALLIN1", name="All-In Test", host=p1, max_players=2, target_score=15)
        room.players.append(p2)
        room.start_game()
        room.target = 20

        # Case 1: p1 hits Exact using all 6 cards -> +3 Exact + 1 All-In = 4 pts
        # p2 also uses all 6 cards but misses (1+2+3+4 = 10, off by 10) -> -1 floored at 0
        p1.hand = [
            CardItem("n1", "N", 1), CardItem("n2", "N", 0),
            CardItem("n3", "N", 5), CardItem("n4", "N", 5),
            CardItem("o1", "OP", "+"), CardItem("o2", "OP", "+"),
        ]
        p2.hand = [
            CardItem("n5", "N", 1), CardItem("n6", "N", 2),
            CardItem("n7", "N", 3), CardItem("n8", "N", 4),
            CardItem("o3", "OP", "+"), CardItem("o4", "OP", "+"),
        ]
        p1.score = 0
        p2.score = 0
        room.submit_human_equation("u_1", ["n1", "n2", "o1", "n3", "o2", "n4"])  # 10 + 5 + 5 = 20
        room.submit_human_equation("u_2", ["n5", "n6", "o3", "n7", "o4", "n8"])  # 12 + 3 + 4 = 19

        self.assertEqual(p1.score, 4)
        self.assertEqual(p1.full_hand_delta, 1)
        self.assertEqual(p2.score, 0)  # Floored at 0 (not -1)
        self.assertEqual(p2.full_hand_delta, -1)

    def test_equation_timeout_penalty_and_zero_floor(self):
        from web.room_manager import GameRoom, RoomPlayer

        p1 = RoomPlayer(player_id="u_1", user_id=1, name="Alice")
        p2 = RoomPlayer(player_id="u_2", user_id=2, name="Bob")
        p3 = RoomPlayer(player_id="u_3", user_id=3, name="Cara")
        room = GameRoom(room_id="TIME01", name="Timeout Test", host=p1, max_players=3, target_score=15)
        room.players.extend([p2, p3])
        room.start_game()
        p1.score = 3
        p2.score = 0
        p3.score = 2

        # p3 explicitly passes (no penalty); p1 and p2 run out of time
        room.submit_human_equation("u_3", [], pass_turn=True)
        room.resolve_round()

        self.assertTrue(p1.timed_out)
        self.assertEqual(p1.score, 2)  # 3 - 1
        self.assertEqual(p1.last_round_points, -1)
        self.assertTrue(p2.timed_out)
        self.assertEqual(p2.score, 0)  # Floored at 0
        self.assertFalse(p3.timed_out)
        self.assertEqual(p3.score, 2)  # Passing in time incurs no penalty

    def test_auth_validation_and_http_error_paths(self):
        # Invalid registration inputs
        for payload in (
            {"username": "a", "display_name": "A", "password": "secret"},
            {"username": "bad name!", "display_name": "B", "password": "secret"},
            {"username": "validuser", "display_name": "V", "password": "12"},
        ):
            with self.assertRaises(HTTPError) as ctx:
                self._req("/api/auth/register", "POST", payload)
            self.assertEqual(ctx.exception.code, 400)

        # Bad login (unknown user & wrong password)
        self._req(
            "/api/auth/register",
            "POST",
            {"username": "charlie", "display_name": "Charlie", "password": "secret"},
        )
        for creds in (
            {"username": "nobody", "password": "secret"},
            {"username": "charlie", "password": "wrong"},
        ):
            with self.assertRaises(HTTPError) as ctx:
                self._req("/api/auth/login", "POST", creds)
            self.assertEqual(ctx.exception.code, 401)

        # Unauthenticated API access -> 401
        with self.assertRaises(HTTPError) as ctx:
            self._req("/api/me")
        self.assertEqual(ctx.exception.code, 401)

        # Unknown endpoint -> 404; static 404; path traversal -> 403
        for path, expected in (
            ("/api/does-not-exist", 404),
            ("/static/missing.js", 404),
            ("/static/../db.py", 403),
            ("/assets/../rulebook.html", 403),
        ):
            with self.assertRaises(HTTPError) as ctx:
                urlopen(self.base + path, timeout=5)
            self.assertEqual(ctx.exception.code, expected)

        # Invalid JSON body -> 400
        bad_req = Request(
            self.base + "/api/auth/login",
            data=b"{not-json",
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with self.assertRaises(HTTPError) as ctx:
            urlopen(bad_req, timeout=5)
        self.assertEqual(ctx.exception.code, 400)

    def test_equation_parser_edge_cases(self):
        from web.room_manager import CardItem, parse_and_evaluate_cards

        n0 = CardItem("n0", "N", 0)
        n5 = CardItem("n5", "N", 5)
        n7 = CardItem("n7", "N", 7)
        n2 = CardItem("n2", "N", 2)
        op_p = CardItem("op1", "OP", "+")
        op_d = CardItem("op2", "OP", "/")

        self.assertIsNotNone(parse_and_evaluate_cards([])[2])
        self.assertIsNotNone(parse_and_evaluate_cards([op_p, n5])[2])
        self.assertIsNotNone(parse_and_evaluate_cards([n5, op_p, op_p, n2])[2])
        self.assertIsNotNone(parse_and_evaluate_cards([n0, n5, op_p, n2])[2])
        self.assertIsNotNone(parse_and_evaluate_cards([n5, op_p, n0, n2])[2])
        self.assertIsNotNone(parse_and_evaluate_cards([n5, n2])[2])
        self.assertIsNotNone(parse_and_evaluate_cards([n7, op_d, n2], "exact")[2])
        self.assertIsNotNone(parse_and_evaluate_cards([n7, op_d, n0], "round")[2])
        val, eq, err = parse_and_evaluate_cards([n7, op_d, n2], "round")
        self.assertIsNone(err)
        self.assertEqual(val, 4)
        self.assertIn("= 4", eq)

    def test_multiplayer_join_lobby_remove_bot_abandon_and_sse(self):
        _, r1 = self._req(
            "/api/auth/register",
            "POST",
            {"username": "hostp", "display_name": "HostP", "password": "secret"},
        )
        _, r2 = self._req(
            "/api/auth/register",
            "POST",
            {"username": "guestp", "display_name": "GuestP", "password": "secret"},
        )
        t1, t2 = r1["token"], r2["token"]

        _, room = self._req(
            "/api/rooms",
            "POST",
            {
                "name": "Multi Table",
                "max_players": 3,
                "table_layout": "NN_OP_N_OP_N",
                "replacement_order": "winner_last",
                "division_rule": "round",
            },
            token=t1,
        )
        rid = room["room_id"]

        # Add & remove a bot
        _, room = self._req(f"/api/rooms/{rid}/add-bot", "POST", {"skill": "novice"}, token=t1)
        bot_id = next(p["player_id"] for p in room["players"] if p["is_bot"])
        _, room = self._req(f"/api/rooms/{rid}/remove-bot", "POST", {"bot_id": bot_id}, token=t1)
        self.assertEqual(len(room["players"]), 1)

        # Guest joins, then abandons in lobby, then rejoins
        _, room = self._req(f"/api/rooms/{rid}/join", "POST", {}, token=t2)
        self.assertEqual(len(room["players"]), 2)
        _, ab = self._req(f"/api/rooms/{rid}/abandon", "POST", {}, token=t2)
        self.assertFalse(ab["room_deleted"])
        _, room = self._req(f"/api/rooms/{rid}/join", "POST", {}, token=t2)

        # Unknown room action -> 404
        with self.assertRaises(HTTPError) as ctx:
            self._req(f"/api/rooms/{rid}/not-an-action", "POST", {}, token=t1)
        self.assertEqual(ctx.exception.code, 404)

        # Non-host cannot start -> 400
        with self.assertRaises(HTTPError) as ctx:
            self._req(f"/api/rooms/{rid}/start", "POST", {}, token=t2)
        self.assertEqual(ctx.exception.code, 400)

        # Start game
        _, room = self._req(f"/api/rooms/{rid}/start", "POST", {}, token=t1)
        self.assertEqual(room["phase"], "SOLVING")

        # SSE stream returns initial room state frame
        with urlopen(f"{self.base}/api/rooms/{rid}/events?token={t1}", timeout=5) as resp:
            first_line = resp.readline().decode("utf-8")
            self.assertTrue(first_line.startswith("data: "))
            sse_data = json.loads(first_line[6:])
            self.assertEqual(sse_data["room_id"], rid)

        # Guest abandons mid-game -> AI takes over seat, game continues!
        _, ab_mid = self._req(f"/api/rooms/{rid}/abandon", "POST", {}, token=t2)
        self.assertFalse(ab_mid["room_deleted"])

        # Host passes -> resolves to CYCLING; host cycles 1 number card
        _, room = self._req(f"/api/rooms/{rid}/submit", "POST", {"pass": True}, token=t1)
        self.assertEqual(room["phase"], "CYCLING")
        me = next(p for p in room["players"] if p["player_id"] == room["viewer_id"])
        first_num = next(c["id"] for c in me["hand"] if c["type"] == "N")
        _, room = self._req(
            f"/api/rooms/{rid}/cycle", "POST", {"discard_card_ids": [first_num]}, token=t1
        )
        self.assertEqual(room["phase"], "REPLACING")

        # Test pending_draw_card timeout auto-placement
        _, room = self._req(
            f"/api/rooms/{rid}/draw-replacement", "POST", {"pile_type": "OP"}, token=t1
        )
        self.assertIsNotNone(room["pending_draw_card"])
        rm_room = self.server.room_manager.rooms[rid]
        while rm_room.phase == "REPLACING":
            rm_room.auto_place_timed_out_replacement()

        # Return to lobby
        _, room = self._req(f"/api/rooms/{rid}/lobby", "POST", {}, token=t1)
        self.assertEqual(room["phase"], "LOBBY")

        # Host abandons -> room deleted -> GET returns 404
        self._req(f"/api/rooms/{rid}/abandon", "POST", {}, token=t1)
        with self.assertRaises(HTTPError) as ctx:
            self._req(f"/api/rooms/{rid}", "GET", token=t1)
        self.assertEqual(ctx.exception.code, 404)

    def test_security_headers_body_limit_logout_expiry_and_rate_limit(self):
        # 1. Security headers present on HTML and JSON responses
        with urlopen(self.base + "/", timeout=5) as resp:
            self.assertEqual(resp.headers.get("X-Content-Type-Options"), "nosniff")
            self.assertEqual(resp.headers.get("X-Frame-Options"), "DENY")
            self.assertEqual(resp.headers.get("Referrer-Policy"), "no-referrer")
            self.assertIn("default-src 'self'", resp.headers.get("Content-Security-Policy", ""))

        # 2. Oversized POST body (>64KB) rejected with 413
        big_req = Request(
            self.base + "/api/auth/login",
            data=b"x" * (65 * 1024),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with self.assertRaises(HTTPError) as ctx:
            urlopen(big_req, timeout=5)
        self.assertEqual(ctx.exception.code, 413)

        # 3. Logout revokes token immediately
        _, reg = self._req(
            "/api/auth/register",
            "POST",
            {"username": "secuser", "display_name": "SecUser", "password": "secret"},
        )
        tok = reg["token"]
        st, out = self._req("/api/auth/logout", "POST", {}, token=tok)
        self.assertEqual(st, 200)
        self.assertTrue(out["logged_out"])
        with self.assertRaises(HTTPError) as ctx:
            self._req("/api/me", "GET", token=tok)
        self.assertEqual(ctx.exception.code, 401)

        # 4. Expired session token is automatically rejected
        _, login = self._req(
            "/api/auth/login", "POST", {"username": "secuser", "password": "secret"}
        )
        tok2 = login["token"]
        with self.server.user_store._connect() as conn:
            conn.execute("UPDATE sessions SET created_at = 0 WHERE token = ?", (tok2,))
        self.assertIsNone(self.server.user_store.get_user_by_token(tok2))

        # 5. Idle room pruning & MAX_ROOMS enforcement
        _, login2 = self._req(
            "/api/auth/login", "POST", {"username": "secuser", "password": "secret"}
        )
        tok3 = login2["token"]
        _, room = self._req("/api/rooms", "POST", {"name": "Idle Test"}, token=tok3)
        rid = room["room_id"]
        rm = self.server.room_manager
        rm.rooms[rid].last_activity = 0.0
        rm._prune_idle_rooms(10**9)
        self.assertNotIn(rid, rm.rooms)

        # 6. Auth rate limiter returns 429 when limit exceeded
        self.server.auth_limiter.max_requests = 1
        self.server.auth_limiter._hits.clear()
        with self.assertRaises(HTTPError) as ctx:
            self._req("/api/auth/login", "POST", {"username": "secuser", "password": "bad"})
        self.assertEqual(ctx.exception.code, 401)
        with self.assertRaises(HTTPError) as ctx:
            self._req("/api/auth/login", "POST", {"username": "secuser", "password": "bad"})
        self.assertEqual(ctx.exception.code, 429)

    def test_server_http_sse_and_error_edge_cases(self):
        import queue as _q
        import threading
        import time
        from unittest.mock import patch

        from web.server import RateLimiter

        # 1. db.logout(None) early return
        self.server.user_store.logout(None)

        # 2. RateLimiter expires old hits cleanly
        rl = RateLimiter(max_requests=1, window=0.01)
        self.assertTrue(rl.allow("1.2.3.4"))
        time.sleep(0.02)
        self.assertTrue(rl.allow("1.2.3.4"))

        # 3. handle_error suppresses ConnectionResetError and delegates others
        try:
            raise ConnectionResetError("reset")
        except ConnectionResetError:
            self.server.handle_error(None, ("127.0.0.1", 1234))
        with patch("socketserver.TCPServer.handle_error") as mock_super:
            try:
                raise RuntimeError("boom")
            except RuntimeError:
                self.server.handle_error(None, ("127.0.0.1", 1234))
            mock_super.assert_called_once()

        # 4. Static path traversal (403), missing file (404), and OSError on resolve (403)
        with self.assertRaises(HTTPError) as ctx:
            urlopen(self.base + "/static/../../README.md", timeout=5)
        self.assertEqual(ctx.exception.code, 403)
        with self.assertRaises(HTTPError) as ctx:
            urlopen(self.base + "/static/does_not_exist.js", timeout=5)
        self.assertEqual(ctx.exception.code, 404)
        with patch("pathlib.Path.resolve", side_effect=OSError("bad path")):
            with self.assertRaises(HTTPError) as ctx:
                urlopen(self.base + "/static/app.js", timeout=5)
            self.assertEqual(ctx.exception.code, 403)

        # 5. Unauthenticated GET /api/rooms/<id>, SSE, and POST /api/rooms -> 401; unknown GET/POST -> 404
        with self.assertRaises(HTTPError) as ctx:
            self._req("/api/rooms/NOPE", "GET")
        self.assertEqual(ctx.exception.code, 401)
        with self.assertRaises(HTTPError) as ctx:
            self._req("/api/rooms/NOPE/events", "GET")
        self.assertEqual(ctx.exception.code, 401)
        with self.assertRaises(HTTPError) as ctx:
            self._req("/api/rooms", "POST", {})
        self.assertEqual(ctx.exception.code, 401)
        with self.assertRaises(HTTPError) as ctx:
            self._req("/api/not-a-route", "GET")
        self.assertEqual(ctx.exception.code, 404)

        # Empty-body POST (Content-Length: 0) hits length == 0 -> {}
        empty_req = Request(self.base + "/api/auth/logout", data=b"", method="POST")
        with urlopen(empty_req, timeout=5) as resp:
            self.assertEqual(resp.status, 200)

        # Register user
        _, reg = self._req(
            "/api/auth/register",
            "POST",
            {"username": "edge1", "display_name": "Edge1", "password": "secret"},
        )
        tok = reg["token"]

        with self.assertRaises(HTTPError) as ctx:
            self._req("/api/not-a-route", "POST", {}, token=tok)
        self.assertEqual(ctx.exception.code, 404)
        with self.assertRaises(HTTPError) as ctx:
            self._req("/api/rooms/NOPE/events", "GET", token=tok)
        self.assertEqual(ctx.exception.code, 404)

        # 6. Invalid Content-Length (raw socket) and invalid JSON body
        import socket

        host, port = self.server.server_address
        for bad_hdr in (b"Content-Length: abc", b"Content-Length: -5"):
            with socket.create_connection((host, port), timeout=5) as s:
                s.sendall(
                    b"POST /api/auth/login HTTP/1.1\r\nHost: localhost\r\n"
                    + bad_hdr
                    + b"\r\n\r\n"
                )
                resp_raw = s.recv(4096)
                self.assertIn(b"400", resp_raw)

        # 7. SSE live update + heartbeat + room abandoned stream
        _, room = self._req("/api/rooms", "POST", {"name": "SSE Live"}, token=tok)
        rid = room["room_id"]
        received = []

        def read_sse():
            with urlopen(f"{self.base}/api/rooms/{rid}/events?token={tok}", timeout=5) as resp:
                for _ in range(20):
                    line = resp.readline().decode("utf-8")
                    if not line:
                        break
                    if line.strip():
                        received.append(line.strip())
                    if '"abandoned": true' in line:
                        break

        # Trigger heartbeat via patched Queue.get raising Empty once, then normal updates
        orig_get = _q.Queue.get
        hb_done = {"flag": False}

        def get_with_hb(self_q, block=True, timeout=None):
            if not hb_done["flag"]:
                hb_done["flag"] = True
                raise _q.Empty
            return orig_get(self_q, block=block, timeout=timeout)

        with patch.object(_q.Queue, "get", get_with_hb):
            t = threading.Thread(target=read_sse, daemon=True)
            t.start()
            time.sleep(0.15)
            # Send a normal room update (add bot), then abandon room
            self._req(f"/api/rooms/{rid}/add-bot", "POST", {"skill": "casual"}, token=tok)
            time.sleep(0.1)
            self._req(f"/api/rooms/{rid}/abandon", "POST", {}, token=tok)
            t.join(timeout=4)

        self.assertTrue(any(": heartbeat" in line for line in received))
        self.assertTrue(any('"abandoned": true' in line for line in received))

        # 8. POST /api/rooms when MAX_ROOMS reached -> 400
        rm = self.server.room_manager
        orig_max = rm.MAX_ROOMS
        rm.MAX_ROOMS = len(rm.rooms)
        try:
            with self.assertRaises(HTTPError) as ctx:
                self._req("/api/rooms", "POST", {"name": "Overflow"}, token=tok)
            self.assertEqual(ctx.exception.code, 400)
        finally:
            rm.MAX_ROOMS = orig_max

    def test_room_manager_and_game_room_full_edge_cases(self):
        import queue as _q
        import random
        import time

        from simulation.engine import Deck
        from web.room_manager import CardItem, GameRoom, RoomPlayer

        _, u1_res = self._req(
            "/api/auth/register",
            "POST",
            {"username": "rm1", "display_name": "RM1", "password": "secret"},
        )
        _, u2_res = self._req(
            "/api/auth/register",
            "POST",
            {"username": "rm2", "display_name": "RM2", "password": "secret"},
        )
        _, u3_res = self._req(
            "/api/auth/register",
            "POST",
            {"username": "rm3", "display_name": "RM3", "password": "secret"},
        )
        u1 = u1_res["user"]
        u2 = u2_res["user"]
        u3 = u3_res["user"]
        rm = self.server.room_manager

        # Direct GameRoom edge cases
        host_p = RoomPlayer("u_1", 1, "H", is_bot=False)
        gr = GameRoom("EDGE1", "Edge", host_p, max_players=2, table_layout="N_OP_N")
        for i in range(35):
            gr._log(f"msg {i}")
        self.assertEqual(len(gr.activity_log), 30)
        self.assertEqual(gr._reclaim_table("N"), [])
        self.assertIsNone(gr._table_eval())

        # Empty decks in _refill_player and _init_table
        gr.num_deck = Deck([], random.Random(1))
        gr.op_deck = Deck([], random.Random(1))
        gr._refill_player(host_p)
        with self.assertRaises(RuntimeError):
            gr._init_table()

        # _init_table fails all 200 attempts when only 0 and '/' exist
        gr.num_deck = Deck([CardItem(f"n{i}", "N", 0) for i in range(10)], random.Random(1))
        gr.op_deck = Deck([CardItem(f"o{i}", "OP", "/") for i in range(10)], random.Random(1))
        with self.assertRaises(RuntimeError):
            gr._init_table()

        # start_game requires >= 2 players
        with self.assertRaises(ValueError):
            gr.start_game()

        # Start with N_OP_N layout + bot whose hand has no valid solution
        bot_p = RoomPlayer("bot_1", None, "Bot", is_bot=True, skill="casual")
        gr.players.append(bot_p)
        gr.start_game()
        self.assertIsNotNone(gr._table_eval())
        bot_p.hand = [CardItem("x1", "N", 1)]
        gr._bot_solve_round(bot_p)
        self.assertEqual(bot_p.submission_equation, "Passed")

        # submit_human_equation error guards
        gr.phase = "LOBBY"
        with self.assertRaises(ValueError):
            gr.submit_human_equation("u_1", [])
        gr.phase = "SOLVING"
        with self.assertRaises(ValueError):
            gr.submit_human_equation("unknown", [])
        host_p.submitted = True
        with self.assertRaises(ValueError):
            gr.submit_human_equation("u_1", [])  # already submitted
        host_p.submitted = False
        c0 = host_p.hand[0]
        with self.assertRaises(ValueError):
            gr.submit_human_equation("u_1", [c0.card_id, c0.card_id])
        with self.assertRaises(ValueError):
            gr.submit_human_equation("u_1", ["not_in_hand"])
        nums_in_hand = [c.card_id for c in host_p.hand if c.card_type == "N"]
        with self.assertRaises(ValueError):
            gr.submit_human_equation("u_1", nums_in_hand[:2])  # no operator

        # submit_human_cycle error guards
        with self.assertRaises(ValueError):
            gr.submit_human_cycle("u_1", [])
        gr.phase = "CYCLING"
        with self.assertRaises(ValueError):
            gr.submit_human_cycle("unknown", [])
        host_p.cycled_ready = True
        gr.submit_human_cycle("u_1", [])  # no-op
        host_p.cycled_ready = False
        with self.assertRaises(ValueError):
            gr.submit_human_cycle("u_1", ["missing"])
        with self.assertRaises(ValueError):
            gr.submit_human_cycle("u_1", nums_in_hand[:2])  # >1 number
        ops_in_hand = [c.card_id for c in host_p.hand if c.card_type == "OP"]
        gr.submit_human_cycle("u_1", [ops_in_hand[0]])  # valid OP discard

        # REPLACING error guards (draw & place & auto-place)
        gr.phase = "SOLVING"
        with self.assertRaises(ValueError):
            gr.human_draw_replacement("u_1", "N")
        with self.assertRaises(ValueError):
            gr.human_place_replacement("u_1", 0)
        gr.auto_place_timed_out_replacement()  # no-op outside REPLACING

        gr.phase = "REPLACING"
        gr.replacement_queue = [("u_1", 2)]
        gr.pending_draw_card = None
        with self.assertRaises(ValueError):
            gr.human_draw_replacement("bot_1", "N")
        with self.assertRaises(ValueError):
            gr.human_draw_replacement("u_1", "BAD")
        with self.assertRaises(ValueError):
            gr.human_place_replacement("bot_1", 0)
        with self.assertRaises(ValueError):
            gr.human_place_replacement("u_1", 0)  # not drawn yet

        # Draw valid card, re-draw returns same pending card
        drawn = gr.human_draw_replacement("u_1", "N")
        self.assertEqual(gr.human_draw_replacement("u_1", "N"), drawn)

        # Invalid slot index, wrong card type, invalid division slot
        with self.assertRaises(ValueError):
            gr.human_place_replacement("u_1", 99)
        op_slot = gr.table.indices_for_type("OP")[0]
        with self.assertRaises(ValueError):
            gr.human_place_replacement("u_1", op_slot)

        # Force invalid division slot on NN_OP_N (slot 2 is '/', try placing 0 on slot 3)
        gr.table.stacks[0] = [CardItem("t0", "N", 1)]
        gr.table.stacks[1] = [CardItem("t1", "N", 7)]
        gr.table.stacks[2] = [CardItem("t2", "OP", "/")]
        gr.table.stacks[3] = [CardItem("t3", "N", 1)]
        gr.pending_draw_card = CardItem("z0", "N", 0)
        with self.assertRaises(ValueError):
            gr.human_place_replacement("u_1", 3)

        # Unplaceable pending_draw_card during auto_place falls through to fresh random draw
        gr.table.stacks[3] = [CardItem("t3", "N", 0)]
        gr.pending_draw_card = CardItem("bad_op", "OP", "/")
        gr.auto_place_timed_out_replacement()
        self.assertEqual(gr.replacement_queue[0][1], 1)  # rem decremented from 2 -> 1

        # Empty deck during human_draw_replacement and _bot_do_one_replacement (no buried cards to reclaim)
        gr.pending_draw_card = None
        for st in gr.table.stacks:
            del st[:-1]
        gr.num_deck = Deck([], random.Random(1))
        gr.op_deck = Deck([], random.Random(1))
        gr._bot_do_one_replacement(bot_p)
        with self.assertRaises(ValueError):
            gr.human_draw_replacement("u_1", "N")

        # Deck with only unplaceable cards -> "Could not draw a card with a legal table placement."
        gr.table.stacks[0] = [CardItem("t0", "N", 1)]
        gr.table.stacks[1] = [CardItem("t1", "N", 7)]
        gr.table.stacks[2] = [CardItem("t2", "OP", "/")]
        gr.table.stacks[3] = [CardItem("t3", "N", 0)]
        gr.op_deck = Deck([CardItem(f"d{i}", "OP", "/") for i in range(15)], random.Random(1))
        with self.assertRaises(ValueError):
            gr.human_draw_replacement("u_1", "OP")

        # Also cover N_OP_N fallback branch in _table_eval
        from simulation.engine import Table

        gr.table_layout = "N_OP_N"
        gr.table = Table("N_OP_N")
        gr.table.stacks = [
            [CardItem("a0", "N", 4)],
            [CardItem("a1", "OP", "+")],
            [CardItem("a2", "N", 5)],
        ]
        self.assertEqual(gr._table_eval(), 9)

        # RoomManager error & lifecycle guards
        with self.assertRaises(ValueError):
            rm.subscribe("NO_SUCH")
        for fn in (
            lambda: rm.join_room("NO_SUCH", u1),
            lambda: rm.add_bot("NO_SUCH", u1),
            lambda: rm.remove_bot("NO_SUCH", u1, "b"),
            lambda: rm.start_game("NO_SUCH", u1),
            lambda: rm.back_to_lobby("NO_SUCH", u1),
            lambda: rm.submit_equation("NO_SUCH", u1, []),
            lambda: rm.submit_cycle("NO_SUCH", u1, []),
            lambda: rm.draw_replacement("NO_SUCH", u1, "N"),
            lambda: rm.place_replacement("NO_SUCH", u1, 0),
            lambda: rm.abandon_room("NO_SUCH", u1),
        ):
            with self.assertRaises(ValueError):
                fn()

        r = rm.create_room(u1, {"name": "Guards", "max_players": 2, "replacement_order": "winner_last"})
        rid = r.room_id

        # Full subscriber queue gets pruned by _broadcast
        full_q: _q.Queue = _q.Queue(maxsize=1)
        full_q.put_nowait("x")
        r.subscribers.append(full_q)
        rm._broadcast(r)
        self.assertNotIn(full_q, r.subscribers)

        # Already in room -> returns room; non-host guards; invalid bot skill; room full
        self.assertEqual(rm.join_room(rid, u1).room_id, rid)
        rm.join_room(rid, u2)
        with self.assertRaises(ValueError):
            rm.join_room(rid, u3)  # room full
        with self.assertRaises(ValueError):
            rm.add_bot(rid, u2, "casual")  # non-host
        with self.assertRaises(ValueError):
            rm.add_bot(rid, u1, "casual")  # room full
        with self.assertRaises(ValueError):
            rm.remove_bot(rid, u2, "bot_1")  # non-host
        with self.assertRaises(ValueError):
            rm.back_to_lobby(rid, u2)  # non-host
        with self.assertRaises(ValueError):
            rm.abandon_room(rid, u3)  # not in room

        # Bad bot skill when space exists
        rm.abandon_room(rid, u2)
        with self.assertRaises(ValueError):
            rm.add_bot(rid, u1, "invalid_skill")
        rm.join_room(rid, u2)

        # Start game -> in-progress guards
        rm.start_game(rid, u1)
        with self.assertRaises(ValueError):
            rm.join_room(rid, u3)
        with self.assertRaises(ValueError):
            rm.add_bot(rid, u1, "casual")
        with self.assertRaises(ValueError):
            rm.remove_bot(rid, u1, "bot_1")
        with self.assertRaises(ValueError):
            rm.start_game(rid, u1)

        # Abandon mid-CYCLING (u2 leaves while in CYCLING -> bot takes over and advances)
        rm.submit_equation(rid, u1, [], pass_turn=True)
        rm.submit_equation(rid, u2, [], pass_turn=True)
        self.assertEqual(r.phase, "CYCLING")
        rm.submit_cycle(rid, u1, [])
        res_ab = rm.abandon_room(rid, u2)
        self.assertFalse(res_ab["room_deleted"])
        self.assertEqual(r.phase, "REPLACING")

        # Background tick loop auto-resolves expired SOLVING and REPLACING deadlines
        r.replacement_deadline = time.time() - 1
        time.sleep(0.7)
        r.round_deadline = time.time() - 1
        time.sleep(0.7)

        # Guest abandons during REPLACING + last human leaving deletes room
        r2 = rm.create_room(u1, {"name": "AbandonRep", "max_players": 2})
        rm.join_room(r2.room_id, u2)
        rm.start_game(r2.room_id, u1)
        rm.submit_equation(r2.room_id, u1, [], pass_turn=True)
        rm.submit_equation(r2.room_id, u2, [], pass_turn=True)
        rm.submit_cycle(r2.room_id, u1, [])
        rm.submit_cycle(r2.room_id, u2, [])
        self.assertEqual(r2.phase, "REPLACING")
        # Make host a bot so u2 is last human -> abandoning deletes room
        r2.players[0].is_bot = True
        ab_last = rm.abandon_room(r2.room_id, u2)
        self.assertTrue(ab_last["room_deleted"])

        # Remaining GameRoom edge branches:
        # 1) resolve_round when not SOLVING (no-op), and with user_store hitting GAME_OVER
        gr2 = GameRoom("EDGE2", "Edge2", RoomPlayer(f"u_{u1['id']}", u1["id"], "U1", is_bot=False))
        gr2.players.append(RoomPlayer("bot_x", None, "BotX", is_bot=True, skill="casual"))
        gr2.start_game()
        gr2.phase = "LOBBY"
        gr2.resolve_round(self.server.user_store)  # no-op
        gr2.phase = "SOLVING"
        gr2.players[0].submitted = True
        gr2.players[0].score = gr2.target_score
        gr2.resolve_round(self.server.user_store)
        self.assertEqual(gr2.phase, "GAME_OVER")
        self.assertTrue(gr2.stats_recorded)

        # 2) All-bot CYCLING auto-advances to REPLACING + _advance_bot_replacements _table_eval None fallback
        gr3 = GameRoom("EDGE3", "Edge3", RoomPlayer("b1", None, "B1", is_bot=True, skill="casual"))
        gr3.players.append(RoomPlayer("b2", None, "B2", is_bot=True, skill="casual"))
        gr3.start_game()
        gr3.resolve_round()  # all bots -> skips CYCLING straight into REPLACING -> next round
        # Deterministic bot rem > 1 replacement decrement (line 599)
        gr3.phase = "REPLACING"
        gr3.replacement_queue = [("b1", 2)]
        gr3._advance_bot_replacements()
        gr3.phase = "REPLACING"
        gr3.replacement_queue = []
        gr3.table.stacks[2] = [CardItem("div", "OP", "/")]
        gr3.table.stacks[3] = [CardItem("zero", "N", 0)]
        gr3._advance_bot_replacements()  # _table_eval() is None -> calls _init_table()
        self.assertEqual(gr3.phase, "SOLVING")

        # 3) _bot_cycle_and_refill (deterministic 0 & '/' discard) + _bot_do_one_replacement (unplaceable card)
        gr3.players[0].hand = [CardItem("z0", "N", 0), CardItem("d0", "OP", "/")]
        gr3._bot_cycle_and_refill(gr3.players[0])
        gr3.table.stacks[0] = [CardItem("a", "N", 1)]
        gr3.table.stacks[1] = [CardItem("b", "N", 7)]
        gr3.table.stacks[2] = [CardItem("c", "OP", "/")]
        gr3.table.stacks[3] = [CardItem("d", "N", 0)]
        gr3.op_deck = Deck([CardItem("bad_div", "OP", "/")], random.Random(1))
        gr3.num_deck = Deck([CardItem("bad_n", "N", 0)], random.Random(1))
        gr3._bot_do_one_replacement(gr3.players[0])

        # 4) human_place_replacement with rem > 1 (decrements rem to 1)
        gr4 = GameRoom("EDGE4", "Edge4", RoomPlayer("h1", 1, "H1", is_bot=False))
        gr4.players.append(RoomPlayer("b1", None, "B1", is_bot=True, skill="casual"))
        gr4.start_game()
        gr4.phase = "REPLACING"
        gr4.replacement_queue = [("h1", 2)]
        gr4.pending_draw_card = CardItem("plus", "OP", "+")
        gr4.human_place_replacement("h1", 2)
        self.assertEqual(gr4.replacement_queue[0], ("h1", 1))

        # 5) auto_place_timed_out_replacement with unplaceable NUMBER pending_draw_card & empty/unplaceable decks
        gr4.table.stacks[0] = [CardItem("a", "N", 1)]
        gr4.table.stacks[1] = [CardItem("b", "N", 7)]
        gr4.table.stacks[2] = [CardItem("c", "OP", "/")]
        gr4.table.stacks[3] = [CardItem("d", "N", 0)]
        gr4.pending_draw_card = CardItem("bad_zero", "N", 0)
        gr4.replacement_queue = [("h1", 3)]
        gr4.num_deck = Deck([], random.Random(1))
        gr4.op_deck = Deck([CardItem("bad_div2", "OP", "/")], random.Random(1))
        gr4.auto_place_timed_out_replacement()
        # Second call with truly empty decks and no pending card hits `if c is None: break`
        gr4.pending_draw_card = None
        gr4.num_deck = Deck([], random.Random(1))
        gr4.op_deck = Deck([], random.Random(1))
        gr4.auto_place_timed_out_replacement()

        # 6) Abandon during SOLVING when host has already submitted -> resolves round immediately
        r3 = rm.create_room(u1, {"name": "AbandonSolve", "max_players": 2})
        rm.join_room(r3.room_id, u2)
        rm.start_game(r3.room_id, u1)
        rm.submit_equation(r3.room_id, u1, [], pass_turn=True)
        rm.abandon_room(r3.room_id, u2)
        self.assertEqual(r3.phase, "CYCLING")


if __name__ == "__main__":
    unittest.main()
