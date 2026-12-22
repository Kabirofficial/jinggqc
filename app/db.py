import sqlite3
from pathlib import Path
from datetime import datetime

DB_PATH = Path("artifacts/inspections.db")


def _connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    return sqlite3.connect(DB_PATH)


def init_db():
    conn = _connect()
    try:
        with conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts TEXT,
                    verdict TEXT,
                    score REAL,
                    threshold REAL,
                    false_alarm INTEGER DEFAULT 0,
                    category TEXT DEFAULT 'tile',
                    lighting_warning INTEGER DEFAULT 0
                )
            """)
            cols = {
                row[1]
                for row in conn.execute("PRAGMA table_info(logs)").fetchall()
            }
            if "category" not in cols:
                conn.execute(
                    "ALTER TABLE logs ADD COLUMN category TEXT DEFAULT 'tile'"
                )
                conn.execute(
                    "UPDATE logs SET category = 'tile' WHERE category IS NULL"
                )
            if "lighting_warning" not in cols:
                conn.execute(
                    "ALTER TABLE logs ADD COLUMN lighting_warning INTEGER DEFAULT 0"
                )
                conn.execute(
                    "UPDATE logs SET lighting_warning = 0 WHERE lighting_warning IS NULL"
                )
    finally:
        conn.close()


def log_inspection(
    verdict: str,
    score: float,
    threshold: float,
    category: str = "tile",
    lighting_warning: bool = False,
) -> int:
    conn = _connect()
    try:
        with conn:
            cur = conn.execute(
                """
                INSERT INTO logs (ts, verdict, score, threshold, category, lighting_warning)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    datetime.now().isoformat(timespec="seconds"),
                    verdict,
                    score,
                    threshold,
                    category,
                    int(bool(lighting_warning)),
                ),
            )
            return cur.lastrowid
    finally:
        conn.close()


def mark_false_alarm(log_id: int) -> bool:
    conn = _connect()
    try:
        with conn:
            cur = conn.execute(
                "UPDATE logs SET false_alarm = 1 WHERE id = ?", (log_id,)
            )
            return cur.rowcount > 0
    finally:
        conn.close()


def get_stats(category: str | None = None) -> dict:
    conn = _connect()
    try:
        if category:
            row = conn.execute(
                """
                SELECT
                    COUNT(*),
                    COALESCE(SUM(CASE WHEN verdict = 'PASS' THEN 1 ELSE 0 END), 0),
                    COALESCE(SUM(CASE WHEN verdict = 'FAIL' THEN 1 ELSE 0 END), 0),
                    COALESCE(SUM(CASE WHEN false_alarm = 1 THEN 1 ELSE 0 END), 0)
                FROM logs
                WHERE category = ?
                """,
                (category,),
            ).fetchone()
        else:
            row = conn.execute(
                """
                SELECT
                    COUNT(*),
                    COALESCE(SUM(CASE WHEN verdict = 'PASS' THEN 1 ELSE 0 END), 0),
                    COALESCE(SUM(CASE WHEN verdict = 'FAIL' THEN 1 ELSE 0 END), 0),
                    COALESCE(SUM(CASE WHEN false_alarm = 1 THEN 1 ELSE 0 END), 0)
                FROM logs
                """
            ).fetchone()
        total, pass_count, fail_count, false_alarm_count = row
        defect_rate_pct = round((fail_count / total) * 100.0, 2) if total > 0 else 0.0
        return {
            "total": int(total),
            "pass_count": int(pass_count),
            "fail_count": int(fail_count),
            "defect_rate_pct": defect_rate_pct,
            "false_alarm_count": int(false_alarm_count),
        }
    finally:
        conn.close()


def get_false_alarm_scores(category: str | None = None) -> list[float]:
    conn = _connect()
    try:
        if category:
            rows = conn.execute(
                "SELECT score FROM logs WHERE false_alarm = 1 AND category = ? AND score IS NOT NULL",
                (category,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT score FROM logs WHERE false_alarm = 1 AND score IS NOT NULL"
            ).fetchall()
        return [float(r[0]) for r in rows]
    finally:
        conn.close()


def get_recent_logs(limit: int = 20, category: str | None = None) -> list[dict]:
    safe_limit = max(1, min(int(limit), 500))
    conn = _connect()
    try:
        if category:
            rows = conn.execute(
                """
                SELECT id, ts, category, verdict, score, threshold, false_alarm, lighting_warning
                FROM logs
                WHERE category = ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (category, safe_limit),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT id, ts, category, verdict, score, threshold, false_alarm, lighting_warning
                FROM logs
                ORDER BY id DESC
                LIMIT ?
                """,
                (safe_limit,),
            ).fetchall()
        return [
            {
                "id": int(r[0]),
                "ts": r[1],
                "category": r[2],
                "verdict": r[3],
                "score": r[4],
                "threshold": r[5],
                "false_alarm": bool(r[6]),
                "lighting_warning": bool(r[7]),
            }
            for r in rows
        ]
    finally:
        conn.close()


def get_all_logs() -> list[tuple]:
    conn = _connect()
    try:
        return conn.execute(
            """
            SELECT id, ts, category, verdict, score, threshold, false_alarm, lighting_warning
            FROM logs
            ORDER BY id ASC
            """
        ).fetchall()
    finally:
        conn.close()
