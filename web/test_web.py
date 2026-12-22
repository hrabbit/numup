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
            {"name": "Relaxed Table", "max_players": 2, "round_seconds": 0},
            token=token,
        )
        self.assertEqual(st, 201)
        rid = room["room_id"]
        self.assertEqual(room["settings"]["round_seconds"], 0)
        self._req(f"/api/rooms/{rid}/add-bot", "POST", {"skill": "casual"}, token=token)
        st, room = self._req(f"/api/rooms/{rid}/start", "POST", {}, token=token)
        self.assertEqual(st, 200)
        self.assertEqual(room["phase"], "SOLVING")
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
                    self.assertLessEqual(room["time_left"], 15.0)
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


if __name__ == "__main__":
    unittest.main()
