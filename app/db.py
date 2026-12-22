import sqlite3
from pathlib import Path
from datetime import datetime

DB_PATH = Path("artifacts/inspections.db")


def init_db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ts TEXT,
                verdict TEXT,
                score REAL,
                threshold REAL,
                false_alarm INTEGER DEFAULT 0
            )
        """)


def log_inspection(verdict: str, score: float, threshold: float) -> int:
    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.execute(
            "INSERT INTO logs (ts, verdict, score, threshold) VALUES (?, ?, ?, ?)",
            (datetime.now().isoformat(timespec="seconds"), verdict, score, threshold),
        )
        return cur.lastrowid


def mark_false_alarm(log_id: int):
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("UPDATE logs SET false_alarm = 1 WHERE id = ?", (log_id,))
