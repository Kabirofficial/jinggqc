import sqlite3
from pathlib import Path
from datetime import datetime

DB_PATH = Path("artifacts/inspections.db")
VALID_SOURCES = {"upload", "webcam", "video"}


def _connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    return sqlite3.connect(DB_PATH)


def _normalize_source(source: str | None) -> str:
    if source and source in VALID_SOURCES:
        return source
    return "upload"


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
                    lighting_warning INTEGER DEFAULT 0,
                    source TEXT DEFAULT 'upload',
                    video_ts_sec REAL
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
            if "source" not in cols:
                conn.execute(
                    "ALTER TABLE logs ADD COLUMN source TEXT DEFAULT 'upload'"
                )
                conn.execute(
                    "UPDATE logs SET source = 'upload' WHERE source IS NULL"
                )
            if "video_ts_sec" not in cols:
                conn.execute(
                    "ALTER TABLE logs ADD COLUMN video_ts_sec REAL"
                )
    finally:
        conn.close()


def check_db_health() -> bool:
    conn = None
    try:
        conn = _connect()
        conn.execute("SELECT 1").fetchone()
        return True
    except sqlite3.Error:
        return False
    finally:
        if conn is not None:
            conn.close()


def log_inspection(
    verdict: str,
    score: float,
    threshold: float,
    category: str = "tile",
    lighting_warning: bool = False,
    source: str = "upload",
    video_ts_sec: float | None = None,
) -> int:
    norm_source = _normalize_source(source)
    ts_val = None if video_ts_sec is None else float(video_ts_sec)
    conn = _connect()
    try:
        with conn:
            cur = conn.execute(
                """
                INSERT INTO logs (
                    ts, verdict, score, threshold, category, lighting_warning, source, video_ts_sec
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    datetime.now().isoformat(timespec="seconds"),
                    verdict,
                    score,
                    threshold,
                    category,
                    int(bool(lighting_warning)),
                    norm_source,
                    ts_val,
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


def get_stats(category: str | None = None, source: str | None = None) -> dict:
    clauses = []
    params: list = []
    if category:
        clauses.append("category = ?")
        params.append(category)
    if source and source in VALID_SOURCES:
        clauses.append("source = ?")
        params.append(source)
    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""

    conn = _connect()
    try:
        row = conn.execute(
            f"""
            SELECT
                COUNT(*),
                COALESCE(SUM(CASE WHEN verdict = 'PASS' THEN 1 ELSE 0 END), 0),
                COALESCE(SUM(CASE WHEN verdict = 'FAIL' THEN 1 ELSE 0 END), 0),
                COALESCE(SUM(CASE WHEN false_alarm = 1 THEN 1 ELSE 0 END), 0),
                COALESCE(SUM(CASE WHEN lighting_warning = 1 THEN 1 ELSE 0 END), 0)
            FROM logs
            {where_sql}
            """,
            tuple(params),
        ).fetchone()
        total, pass_count, fail_count, false_alarm_count, glare_warnings = row
        defect_rate_pct = round((fail_count / total) * 100.0, 2) if total > 0 else 0.0
        return {
            "total": int(total),
            "pass_count": int(pass_count),
            "fail_count": int(fail_count),
            "defect_rate_pct": defect_rate_pct,
            "false_alarm_count": int(false_alarm_count),
            "glare_warnings": int(glare_warnings),
            "by_verdict": {
                "PASS": int(pass_count),
                "FAIL": int(fail_count),
            },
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


def get_recent_logs(
    limit: int = 20, category: str | None = None, source: str | None = None
) -> list[dict]:
    safe_limit = max(1, min(int(limit), 500))
    clauses = []
    params: list = []
    if category:
        clauses.append("category = ?")
        params.append(category)
    if source and source in VALID_SOURCES:
        clauses.append("source = ?")
        params.append(source)
    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.append(safe_limit)

    conn = _connect()
    try:
        rows = conn.execute(
            f"""
            SELECT id, ts, category, verdict, score, threshold, false_alarm, lighting_warning, source, video_ts_sec
            FROM logs
            {where_sql}
            ORDER BY id DESC
            LIMIT ?
            """,
            tuple(params),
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
                "source": r[8] or "upload",
                "video_ts_sec": None if r[9] is None else round(float(r[9]), 2),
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
            SELECT id, ts, category, source, video_ts_sec, verdict, score, threshold, false_alarm, lighting_warning
            FROM logs
            ORDER BY id ASC
            """
        ).fetchall()
    finally:
        conn.close()
