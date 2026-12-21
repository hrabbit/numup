#!/usr/bin/env python3
"""SQLite user registration, authentication, and session store for NumUp Web UI."""

import hashlib
import hmac
from pathlib import Path
import secrets
import sqlite3
import threading
import time
from typing import Dict, Optional


class UserStore:
    """Thread-safe SQLite store for player accounts and session tokens."""

    def __init__(self, db_path: str = "web/numup.db"):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self):
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT UNIQUE NOT NULL,
                    display_name TEXT NOT NULL,
                    password_hash TEXT NOT NULL,
                    salt TEXT NOT NULL,
                    games_played INTEGER DEFAULT 0,
                    games_won INTEGER DEFAULT 0,
                    created_at REAL NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS sessions (
                    token TEXT PRIMARY KEY,
                    user_id INTEGER NOT NULL,
                    created_at REAL NOT NULL,
                    FOREIGN KEY (user_id) REFERENCES users (id)
                )
                """
            )

    @staticmethod
    def _hash_password(password: str, salt: str) -> str:
        dk = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000
        )
        return dk.hex()

    def register(self, username: str, display_name: str, password: str) -> Dict:
        username_clean = username.strip().lower()
        display_clean = (display_name or username).strip()
        if len(username_clean) < 2 or len(username_clean) > 24:
            raise ValueError("Username must be 2–24 characters.")
        if not all(c.isalnum() or c in "_-" for c in username_clean):
            raise ValueError("Username may only contain letters, numbers, _ and -.")
        if len(password) < 4:
            raise ValueError("Password must be at least 4 characters.")

        salt = secrets.token_hex(16)
        pw_hash = self._hash_password(password, salt)
        now = time.time()

        with self._lock, self._connect() as conn:
            try:
                cur = conn.execute(
                    """
                    INSERT INTO users (username, display_name, password_hash, salt, created_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (username_clean, display_clean, pw_hash, salt, now),
                )
                user_id = cur.lastrowid
            except sqlite3.IntegrityError:
                raise ValueError("That username is already registered.")

            token = secrets.token_urlsafe(32)
            conn.execute(
                "INSERT INTO sessions (token, user_id, created_at) VALUES (?, ?, ?)",
                (token, user_id, now),
            )

        return {
            "token": token,
            "user": {
                "id": user_id,
                "username": username_clean,
                "display_name": display_clean,
                "games_played": 0,
                "games_won": 0,
            },
        }

    def login(self, username: str, password: str) -> Dict:
        username_clean = username.strip().lower()
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM users WHERE username = ?", (username_clean,)
            ).fetchone()
            if row is None:
                raise ValueError("Invalid username or password.")

            expected = self._hash_password(password, row["salt"])
            if not hmac.compare_digest(expected, row["password_hash"]):
                raise ValueError("Invalid username or password.")

            token = secrets.token_urlsafe(32)
            conn.execute(
                "INSERT INTO sessions (token, user_id, created_at) VALUES (?, ?, ?)",
                (token, row["id"], time.time()),
            )

            return {
                "token": token,
                "user": {
                    "id": row["id"],
                    "username": row["username"],
                    "display_name": row["display_name"],
                    "games_played": row["games_played"],
                    "games_won": row["games_won"],
                },
            }

    def get_user_by_token(self, token: Optional[str]) -> Optional[Dict]:
        if not token:
            return None
        with self._lock, self._connect() as conn:
            row = conn.execute(
                """
                SELECT u.id, u.username, u.display_name, u.games_played, u.games_won
                FROM sessions s
                JOIN users u ON u.id = s.user_id
                WHERE s.token = ?
                """,
                (token,),
            ).fetchone()
            return dict(row) if row else None

    def record_game_result(self, user_id: int, won: bool):
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                UPDATE users
                SET games_played = games_played + 1,
                    games_won = games_won + ?
                WHERE id = ?
                """,
                (1 if won else 0, user_id),
            )
