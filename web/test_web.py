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


if __name__ == "__main__":
    unittest.main()
