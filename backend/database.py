"""
SQLite storage layer for Auto-Tutor.
Fully offline - single file DB at backend/data/autotutor.db
"""
import sqlite3
import os
import json
from contextlib import contextmanager
from datetime import datetime

DB_DIR = os.path.join(os.path.dirname(__file__), "data")
os.makedirs(DB_DIR, exist_ok=True)
DB_PATH = os.path.join(DB_DIR, "autotutor.db")


@contextmanager
def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db():
    with get_db() as db:
        db.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL,
                login_count INTEGER NOT NULL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS quiz_attempts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                language TEXT NOT NULL,
                difficulty TEXT NOT NULL,
                question_type TEXT NOT NULL,
                question TEXT NOT NULL,
                correct_answer TEXT NOT NULL,
                user_answer TEXT,
                is_correct INTEGER,
                explanation TEXT,
                topic TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id)
            );

            CREATE TABLE IF NOT EXISTS practice_attempts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                language TEXT NOT NULL,
                difficulty TEXT NOT NULL,
                problem_title TEXT NOT NULL,
                problem_statement TEXT NOT NULL,
                constraints TEXT,
                test_cases TEXT,
                starter_code TEXT,
                function_spec TEXT,
                submitted_code TEXT,
                score INTEGER,
                correctness_notes TEXT,
                errors_notes TEXT,
                improvement_notes TEXT,
                topic TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id)
            );

            CREATE TABLE IF NOT EXISTS debug_attempts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                language TEXT NOT NULL,
                buggy_code TEXT NOT NULL,
                errors_found TEXT,
                fixed_code TEXT,
                explanation TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id)
            );

            CREATE TABLE IF NOT EXISTS code_explanations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                language TEXT NOT NULL,
                code TEXT NOT NULL,
                explanation TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id)
            );

            CREATE TABLE IF NOT EXISTS topic_stats (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                topic TEXT NOT NULL,
                attempts INTEGER DEFAULT 0,
                correct INTEGER DEFAULT 0,
                UNIQUE(user_id, topic),
                FOREIGN KEY (user_id) REFERENCES users(id)
            );

            CREATE TABLE IF NOT EXISTS core_attempts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                subject TEXT NOT NULL,
                difficulty TEXT NOT NULL,
                question_type TEXT NOT NULL,
                question TEXT NOT NULL,
                options TEXT,
                correct_answer TEXT NOT NULL,
                user_answer TEXT,
                is_correct INTEGER,
                explanation TEXT,
                topic TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id)
            );

            CREATE TABLE IF NOT EXISTS doubt_queries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                subject TEXT NOT NULL,
                question TEXT NOT NULL,
                answer TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id)
            );
            """
        )
        # Migration: older DBs created before login_count existed won't have
        # the column added by CREATE TABLE IF NOT EXISTS above.
        existing_cols = {row["name"] for row in db.execute("PRAGMA table_info(users)").fetchall()}
        if "login_count" not in existing_cols:
            db.execute("ALTER TABLE users ADD COLUMN login_count INTEGER NOT NULL DEFAULT 0")

        # Migration: older DBs predate the constraints/test_cases columns used
        # for structured examples + executable test cases in Practice.
        practice_cols = {row["name"] for row in db.execute("PRAGMA table_info(practice_attempts)").fetchall()}
        if "constraints" not in practice_cols:
            db.execute("ALTER TABLE practice_attempts ADD COLUMN constraints TEXT")
        if "test_cases" not in practice_cols:
            db.execute("ALTER TABLE practice_attempts ADD COLUMN test_cases TEXT")
        # Migration: older DBs predate the per-problem starter code (LeetCode-
        # style stub) shown in the Practice editor.
        if "starter_code" not in practice_cols:
            db.execute("ALTER TABLE practice_attempts ADD COLUMN starter_code TEXT")
        # Migration: draft_code holds the learner's in-progress (not yet
        # submitted) code for a problem, autosaved so it survives navigating
        # away, closing the tab, or logging out before submitting.
        if "draft_code" not in practice_cols:
            db.execute("ALTER TABLE practice_attempts ADD COLUMN draft_code TEXT")

        # Migration: function_spec holds the LeetCode-style function signature
        # ({"function_name", "params", "return_type"}, JSON) that starter_code
        # and the judge's hidden driver are both built from - see judge.py.
        # test_cases (above) now stores {"args", "output", "explanation"}
        # instead of the older {"input", "output", "explanation"} stdin/stdout
        # shape.
        if "function_spec" not in practice_cols:
            db.execute("ALTER TABLE practice_attempts ADD COLUMN function_spec TEXT")

        # Migration: tracks which practice problem a user was last working on,
        # so the Practice page can restore it (and its draft_code) on load.
        if "last_active_attempt_id" not in existing_cols:
            db.execute("ALTER TABLE users ADD COLUMN last_active_attempt_id INTEGER")


def now():
    return datetime.utcnow().isoformat()


def increment_login_count(user_id: int) -> int:
    """Bump the user's login counter and return the new value."""
    with get_db() as db:
        db.execute("UPDATE users SET login_count = login_count + 1 WHERE id=?", (user_id,))
        row = db.execute("SELECT login_count FROM users WHERE id=?", (user_id,)).fetchone()
        return row["login_count"] if row else 0


def update_topic_stats(user_id: int, topic: str, correct: bool):
    if not topic:
        topic = "general"
    with get_db() as db:
        row = db.execute(
            "SELECT * FROM topic_stats WHERE user_id=? AND topic=?", (user_id, topic)
        ).fetchone()
        if row:
            db.execute(
                "UPDATE topic_stats SET attempts=attempts+1, correct=correct+? WHERE id=?",
                (1 if correct else 0, row["id"]),
            )
        else:
            db.execute(
                "INSERT INTO topic_stats (user_id, topic, attempts, correct) VALUES (?,?,1,?)",
                (user_id, topic, 1 if correct else 0),
            )
