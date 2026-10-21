"""SQLite database for persisting app data."""

from __future__ import annotations

import json
import logging
import os
import sqlite3
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from kivy.utils import platform

logger = logging.getLogger(__name__)

# Bump when the schema changes and add a matching step to _migrate().
SCHEMA_VERSION = 2

# Timestamps are stored as local wall-clock time so that date() grouping in SQL
# agrees with datetime.now() comparisons in the UI (heatmap, streaks, history).
_NOW_LOCAL = "strftime('%Y-%m-%d %H:%M:%f', 'now', 'localtime')"

# Keep IN (...) clauses safely below SQLite's variable limit.
_IN_CHUNK_SIZE = 500

# Legacy v0/v1 settings keys had o2/co2 inverted relative to freediving terms.
_V2_SETTINGS_RENAME: dict[str, str] = {
    "o2_hold_time": "co2_hold_time",
    "o2_initial_breathe": "co2_initial_breathe",
    "o2_breathe_decrement": "co2_breathe_decrement",
    "o2_rounds": "co2_rounds",
    "co2_initial_hold": "o2_initial_hold",
    "co2_hold_increment": "o2_hold_increment",
    "co2_breathe_time": "o2_breathe_time",
    "co2_rounds": "o2_rounds",
}


def get_data_dir() -> Path:
    """Get the platform-appropriate data directory.

    In development mode (APNO_DEV=1), uses the project directory.
    Otherwise uses the platform-appropriate location:
    - Linux/Desktop: ~/.local/share/apno (or XDG_DATA_HOME)
    - Android: app storage path
    - iOS: documents directory
    """
    if os.environ.get("APNO_DEV"):
        return Path(__file__).parent.parent.parent

    if platform == "android":
        from android.storage import app_storage_path  # type: ignore

        data_dir = Path(app_storage_path())
    elif platform == "ios":
        data_dir = Path.home() / "Documents"
    else:
        xdg_data = os.environ.get("XDG_DATA_HOME")
        if xdg_data:
            data_dir = Path(xdg_data) / "apno"
        else:
            data_dir = Path.home() / ".local" / "share" / "apno"

    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir


def get_db_path() -> Path:
    """Get the path to the SQLite database file."""
    return get_data_dir() / "apno.db"


def get_connection() -> sqlite3.Connection:
    """Open a configured connection to the database.

    Prefer the connection() context manager, which also closes the handle.
    """
    conn = sqlite3.connect(str(get_db_path()), timeout=5.0)
    conn.row_factory = sqlite3.Row
    # Enforce ON DELETE CASCADE; SQLite disables foreign keys per connection.
    conn.execute("PRAGMA foreign_keys = ON")
    # WAL keeps reads from blocking the UI while a session is being written.
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


@contextmanager
def connection(
    existing: sqlite3.Connection | None = None,
) -> Iterator[sqlite3.Connection]:
    """Yield a database connection, reusing `existing` when one is supplied."""
    if existing is not None:
        yield existing
        return

    conn = get_connection()
    try:
        yield conn
    finally:
        conn.close()


def _table_exists(conn: sqlite3.Connection, name: str) -> bool:
    """Check whether a table is present in the database."""
    cursor = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
        (name,),
    )
    return cursor.fetchone() is not None


def _column_exists(conn: sqlite3.Connection, table: str, column: str) -> bool:
    """Check whether a column exists on the given table."""
    cursor = conn.execute(f"PRAGMA table_info({table})")
    return any(row["name"] == column for row in cursor.fetchall())


def _create_schema(conn: sqlite3.Connection) -> None:
    """Create the current (v2) schema if it is not already present."""
    conn.execute(f"""
        CREATE TABLE IF NOT EXISTS practice_sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            training_type TEXT NOT NULL,
            completed_at TIMESTAMP DEFAULT ({_NOW_LOCAL}),
            duration_seconds REAL,
            rounds_completed INTEGER,
            parameters TEXT,
            completed INTEGER DEFAULT 1,
            notes TEXT,
            rating INTEGER,
            table_name TEXT
        )
    """)
    conn.execute(f"""
        CREATE TABLE IF NOT EXISTS contractions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id INTEGER NOT NULL,
            seconds_into_hold REAL NOT NULL,
            round_number INTEGER NOT NULL DEFAULT 1,
            created_at TIMESTAMP DEFAULT ({_NOW_LOCAL}),
            FOREIGN KEY (session_id) REFERENCES practice_sessions (id)
                ON DELETE CASCADE
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        )
    """)
    conn.execute(f"""
        CREATE TABLE IF NOT EXISTS custom_tables (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            description TEXT DEFAULT '',
            rounds_json TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT ({_NOW_LOCAL})
        )
    """)
    _create_indexes(conn)


def _create_indexes(conn: sqlite3.Connection) -> None:
    """Create the indexes backing the app's queries."""
    conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_practice_sessions_completed_at
        ON practice_sessions (completed_at DESC, id DESC)
    """)
    conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_practice_sessions_type_completed_at
        ON practice_sessions (training_type, completed_at DESC, id DESC)
    """)
    conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_contractions_session_id
        ON contractions (session_id)
    """)


def _rebuild_table(conn: sqlite3.Connection, name: str, columns: str) -> None:
    """Recreate a table with the current schema, preserving its rows."""
    conn.execute(f"ALTER TABLE {name} RENAME TO {name}_old")
    _create_schema(conn)
    conn.execute(f"INSERT INTO {name} ({columns}) SELECT {columns} FROM {name}_old")
    conn.execute(f"DROP TABLE {name}_old")


def _migrate_to_v1(conn: sqlite3.Connection) -> None:
    """Convert UTC timestamps to local time and drop the unused scores table."""
    conn.execute("""
        UPDATE practice_sessions
        SET completed_at = datetime(completed_at, 'localtime')
        WHERE completed_at IS NOT NULL
    """)
    if _table_exists(conn, "contractions"):
        conn.execute("""
            UPDATE contractions
            SET created_at = datetime(created_at, 'localtime')
            WHERE created_at IS NOT NULL
        """)

    _rebuild_table(
        conn,
        name="practice_sessions",
        columns=(
            "id, training_type, completed_at, duration_seconds, "
            "rounds_completed, parameters, completed"
        ),
    )
    if _table_exists(conn, "contractions"):
        _rebuild_table(
            conn,
            name="contractions",
            columns="id, session_id, seconds_into_hold, created_at",
        )

    conn.execute("DROP INDEX IF EXISTS idx_scores_training_type")
    conn.execute("DROP TABLE IF EXISTS scores")
    conn.execute("DROP INDEX IF EXISTS idx_practice_sessions_training_type")
    _create_indexes(conn)


def _migrate_to_v2(conn: sqlite3.Connection) -> None:
    """Fix inverted o2/co2 keys and add v2 columns and custom_tables."""
    # 1. Swap legacy inverted 'o2' <-> 'co2' session types so internal keys
    # match freediving terminology everywhere.
    conn.execute(
        "UPDATE practice_sessions SET training_type = '__v2_swap__' "
        "WHERE training_type = 'o2'"
    )
    conn.execute(
        "UPDATE practice_sessions SET training_type = 'o2' WHERE training_type = 'co2'"
    )
    conn.execute(
        "UPDATE practice_sessions SET training_type = 'co2' "
        "WHERE training_type = '__v2_swap__'"
    )

    # 2. Rename legacy inverted settings keys atomically in memory.
    if _table_exists(conn, "settings"):
        old_rows = {
            row["key"]: row["value"]
            for row in conn.execute("SELECT key, value FROM settings").fetchall()
            if row["key"] in _V2_SETTINGS_RENAME
        }
        if old_rows:
            conn.executemany(
                "DELETE FROM settings WHERE key = ?",
                [(k,) for k in old_rows],
            )
            conn.executemany(
                "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
                [(_V2_SETTINGS_RENAME[k], v) for k, v in old_rows.items()],
            )

    # 3. Add v2 columns when upgrading from an existing v1 database.
    if not _column_exists(conn, "practice_sessions", "notes"):
        conn.execute("ALTER TABLE practice_sessions ADD COLUMN notes TEXT")
    if not _column_exists(conn, "practice_sessions", "rating"):
        conn.execute("ALTER TABLE practice_sessions ADD COLUMN rating INTEGER")
    if not _column_exists(conn, "practice_sessions", "table_name"):
        conn.execute("ALTER TABLE practice_sessions ADD COLUMN table_name TEXT")
    if _table_exists(conn, "contractions") and not _column_exists(
        conn, "contractions", "round_number"
    ):
        conn.execute(
            "ALTER TABLE contractions "
            "ADD COLUMN round_number INTEGER NOT NULL DEFAULT 1"
        )

    # 4. Ensure custom_tables and all indexes exist.
    _create_schema(conn)


def _migrate(conn: sqlite3.Connection) -> None:
    """Apply pending schema migrations to an existing database."""
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    if version >= SCHEMA_VERSION:
        return

    logger.info("Migrating database from version %s to %s", version, SCHEMA_VERSION)
    if version < 1:
        _migrate_to_v1(conn)
    if version < 2:
        _migrate_to_v2(conn)

    conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")


def init_db() -> None:
    """Create the schema and run any pending migrations.

    Called once at app startup. Raises on failure so the caller can decide how
    to surface the error.
    """
    with connection() as conn:
        is_new_database = not _table_exists(conn, "practice_sessions")
        try:
            conn.execute("PRAGMA foreign_keys = OFF")
            conn.execute("PRAGMA legacy_alter_table = ON")
            with conn:
                _create_schema(conn)
                if is_new_database:
                    conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
                else:
                    _migrate(conn)
        finally:
            conn.execute("PRAGMA legacy_alter_table = OFF")
            conn.execute("PRAGMA foreign_keys = ON")


def _parse_parameters(raw: str | None) -> dict | None:
    """Decode a session's stored JSON parameters, tolerating corrupt rows."""
    if not raw:
        return None
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {}
    except (TypeError, ValueError):
        logger.warning("Discarding unreadable session parameters: %r", raw)
        return {}


def _row_to_session(row: sqlite3.Row) -> dict[str, Any]:
    """Convert a practice_sessions row into a plain dict."""
    session = dict(row)
    session["parameters"] = _parse_parameters(session["parameters"])
    return session


def get_best_free_duration(conn: sqlite3.Connection | None = None) -> float | None:
    """Get the longest completed free training hold duration in seconds."""
    with connection(conn) as db:
        cursor = db.execute(
            "SELECT MAX(duration_seconds) as best FROM practice_sessions "
            "WHERE training_type = 'free' AND completed = 1"
        )
        row = cursor.fetchone()
        return row["best"] if row and row["best"] is not None else None


def save_practice_session(
    training_type: str,
    duration_seconds: float | None = None,
    rounds_completed: int | None = None,
    parameters: dict | None = None,
    completed: bool = True,
    notes: str | None = None,
    rating: int | None = None,
    table_name: str | None = None,
    completed_at: str | None = None,
    conn: sqlite3.Connection | None = None,
) -> int:
    """Save a practice session to the database and return its row ID."""
    with connection(conn) as db:
        params_json = json.dumps(parameters) if parameters else None
        if completed_at is not None:
            cursor = db.execute(
                """
                INSERT INTO practice_sessions
                (training_type, completed_at, duration_seconds, rounds_completed,
                 parameters, completed, notes, rating, table_name)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    training_type,
                    completed_at,
                    duration_seconds,
                    rounds_completed,
                    params_json,
                    1 if completed else 0,
                    notes,
                    rating,
                    table_name,
                ),
            )
        else:
            cursor = db.execute(
                f"""
                INSERT INTO practice_sessions
                (training_type, completed_at, duration_seconds, rounds_completed,
                 parameters, completed, notes, rating, table_name)
                VALUES (?, {_NOW_LOCAL}, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    training_type,
                    duration_seconds,
                    rounds_completed,
                    params_json,
                    1 if completed else 0,
                    notes,
                    rating,
                    table_name,
                ),
            )
        db.commit()
        session_id = cursor.lastrowid
        if session_id is None:
            raise sqlite3.DatabaseError("Insert did not return a session id")
        return session_id


def update_session_metadata(
    session_id: int,
    notes: str | None = None,
    rating: int | None = None,
    conn: sqlite3.Connection | None = None,
) -> bool:
    """Update a session's notes and/or 1-5 rating."""
    clean_rating = None if rating is None else max(1, min(5, int(rating)))
    clean_notes = notes.strip() if isinstance(notes, str) else None
    if clean_notes == "":
        clean_notes = None

    with connection(conn) as db:
        cursor = db.execute(
            "UPDATE practice_sessions SET notes = ?, rating = ? WHERE id = ?",
            (clean_notes, clean_rating, session_id),
        )
        db.commit()
        return cursor.rowcount > 0


def delete_practice_session(
    session_id: int, conn: sqlite3.Connection | None = None
) -> bool:
    """Delete a practice session (cascading to its contractions)."""
    with connection(conn) as db:
        cursor = db.execute("DELETE FROM practice_sessions WHERE id = ?", (session_id,))
        db.commit()
        return cursor.rowcount > 0


def get_practice_sessions(
    training_type: str | None = None,
    limit: int = 50,
    offset: int = 0,
    date_str: str | None = None,
    conn: sqlite3.Connection | None = None,
) -> list[dict[str, Any]]:
    """Get practice sessions from the database, newest first."""
    clauses: list[str] = []
    params: list[Any] = []
    if training_type:
        clauses.append("training_type = ?")
        params.append(training_type)
    if date_str:
        clauses.append("date(completed_at) = ?")
        params.append(date_str[:10])

    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.extend([limit, offset])

    query = f"""
        SELECT id, training_type, completed_at, duration_seconds,
               rounds_completed, parameters, completed, notes, rating, table_name
        FROM practice_sessions
        {where}
        ORDER BY completed_at DESC, id DESC
        LIMIT ? OFFSET ?
    """
    with connection(conn) as db:
        cursor = db.execute(query, params)
        return [_row_to_session(row) for row in cursor.fetchall()]


def get_session_by_id(
    session_id: int, conn: sqlite3.Connection | None = None
) -> dict[str, Any] | None:
    """Get a single practice session by its ID."""
    with connection(conn) as db:
        cursor = db.execute(
            """
            SELECT id, training_type, completed_at, duration_seconds,
                   rounds_completed, parameters, completed, notes, rating, table_name
            FROM practice_sessions
            WHERE id = ?
            """,
            (session_id,),
        )
        row = cursor.fetchone()
        return _row_to_session(row) if row else None


def get_training_types_by_date(
    days: int = 30, conn: sqlite3.Connection | None = None
) -> dict[str, set[str]]:
    """Get completed training types per local date for the last N days."""
    with connection(conn) as db:
        cursor = db.execute(
            """
            SELECT date(completed_at) as session_date, training_type
            FROM practice_sessions
            WHERE completed_at >= date('now', 'localtime', ?)
              AND completed = 1
            GROUP BY date(completed_at), training_type
            ORDER BY session_date DESC
            """,
            (f"-{days - 1} days",),
        )
        result: dict[str, set[str]] = {}
        for row in cursor.fetchall():
            result.setdefault(row["session_date"], set()).add(row["training_type"])
        return result


def get_all_practice_dates(conn: sqlite3.Connection | None = None) -> list[str]:
    """Return every distinct local date (YYYY-MM-DD) with a completed session."""
    with connection(conn) as db:
        cursor = db.execute(
            """
            SELECT DISTINCT date(completed_at) as session_date
            FROM practice_sessions
            WHERE completed = 1 AND completed_at IS NOT NULL
            ORDER BY session_date ASC
            """
        )
        return [row["session_date"] for row in cursor.fetchall() if row["session_date"]]


def _extract_apnea_seconds(session: dict[str, Any]) -> float:
    """Estimate actual breath-hold (apnea) seconds from a session record."""
    ttype = session.get("training_type")
    params = session.get("parameters") or {}
    if ttype == "free":
        return float(session.get("duration_seconds") or 0.0)
    if "total_apnea_seconds" in params:
        return float(params["total_apnea_seconds"] or 0.0)

    rounds = int(session.get("rounds_completed") or 0)
    if rounds <= 0:
        return 0.0
    if ttype == "co2":
        return float(rounds * int(params.get("hold_time", 60)))
    if ttype == "o2":
        init_h = int(params.get("initial_hold_time", 30))
        inc_h = int(params.get("hold_increment", 10))
        return float(sum(init_h + i * inc_h for i in range(rounds)))
    if "round_holds" in params and isinstance(params["round_holds"], list):
        return float(sum(float(x) for x in params["round_holds"]))
    return float(session.get("duration_seconds") or 0.0) * 0.4


def get_stats_summary(conn: sqlite3.Connection | None = None) -> dict[str, Any]:
    """Compute all-mode personal bests, streaks, and apnea volume metrics."""
    from apno.domain.training import calculate_streaks

    with connection(conn) as db:
        dates = get_all_practice_dates(conn=db)
        current_streak, longest_streak = calculate_streaks(dates)

        rows = db.execute(
            """
            SELECT id, training_type, completed_at, duration_seconds,
                   rounds_completed, parameters, completed, notes, rating, table_name
            FROM practice_sessions
            WHERE completed = 1
            ORDER BY completed_at DESC, id DESC
            """
        ).fetchall()
        sessions = [_row_to_session(row) for row in rows]

        week_cutoff = db.execute(
            "SELECT date('now', 'localtime', '-6 days')"
        ).fetchone()[0]
        month_cutoff = db.execute(
            "SELECT date('now', 'localtime', '-29 days')"
        ).fetchone()[0]

    total_sessions = len(sessions)
    sessions_7d = 0
    apnea_7d = 0.0
    apnea_30d = 0.0
    apnea_all = 0.0

    best_free: float | None = None
    best_co2_hold: int | None = None
    best_o2_peak: int | None = None

    for s in sessions:
        apnea = _extract_apnea_seconds(s)
        apnea_all += apnea
        dstr = (s.get("completed_at") or "")[:10]
        if dstr >= week_cutoff:
            sessions_7d += 1
            apnea_7d += apnea
        if dstr >= month_cutoff:
            apnea_30d += apnea

        ttype = s.get("training_type")
        params = s.get("parameters") or {}
        if ttype == "free" and s.get("duration_seconds"):
            dur = float(s["duration_seconds"])
            if best_free is None or dur > best_free:
                best_free = dur
        elif ttype == "co2":
            hold = params.get("hold_time")
            if hold is not None:
                hold_i = int(hold)
                if best_co2_hold is None or hold_i > best_co2_hold:
                    best_co2_hold = hold_i
        elif ttype == "o2":
            init_h = params.get("initial_hold_time")
            inc_h = params.get("hold_increment", 0)
            total_r = params.get("total_rounds") or s.get("rounds_completed") or 1
            if init_h is not None:
                peak = int(init_h) + max(0, int(total_r) - 1) * int(inc_h)
                if best_o2_peak is None or peak > best_o2_peak:
                    best_o2_peak = peak

    return {
        "total_sessions": total_sessions,
        "sessions_7d": sessions_7d,
        "current_streak": current_streak,
        "longest_streak": longest_streak,
        "apnea_7d": apnea_7d,
        "apnea_30d": apnea_30d,
        "apnea_all": apnea_all,
        "best_free": best_free,
        "best_co2_hold": best_co2_hold,
        "best_o2_peak": best_o2_peak,
    }


def get_free_progression(
    limit: int = 30, conn: sqlite3.Connection | None = None
) -> list[dict[str, Any]]:
    """Return chronological completed Free holds with easy/struggle breakdown."""
    with connection(conn) as db:
        rows = db.execute(
            """
            SELECT id, completed_at, duration_seconds
            FROM practice_sessions
            WHERE training_type = 'free'
              AND completed = 1
              AND duration_seconds IS NOT NULL
              AND duration_seconds > 0
            ORDER BY completed_at DESC, id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()

        if not rows:
            return []

        ids = [row["id"] for row in rows]
        contractions = get_contractions_by_session(ids, conn=db)

    points: list[dict[str, Any]] = []
    for row in reversed(rows):
        dur = float(row["duration_seconds"])
        c_list = contractions.get(row["id"], [])
        first_c = float(c_list[0]["seconds_into_hold"]) if c_list else None
        easy = min(dur, first_c) if first_c is not None else dur
        struggle = max(0.0, dur - easy) if first_c is not None else 0.0
        points.append(
            {
                "id": row["id"],
                "date": (row["completed_at"] or "")[:10],
                "duration": dur,
                "first_contraction": first_c,
                "easy_phase": easy,
                "struggle_phase": struggle,
                "contraction_count": len(c_list),
            }
        )
    return points


def save_contraction(
    session_id: int,
    seconds_into_hold: float,
    round_number: int = 1,
    conn: sqlite3.Connection | None = None,
) -> int:
    """Record a single contraction during a breath hold."""
    if session_id is None:
        raise ValueError("session_id is required to save a contraction")

    with connection(conn) as db:
        cursor = db.execute(
            f"""
            INSERT INTO contractions
            (session_id, seconds_into_hold, round_number, created_at)
            VALUES (?, ?, ?, {_NOW_LOCAL})
            """,
            (session_id, float(seconds_into_hold), int(round_number)),
        )
        db.commit()
        contraction_id = cursor.lastrowid
        if contraction_id is None:
            raise sqlite3.DatabaseError("Insert did not return a contraction id")
        return contraction_id


def save_contractions(
    session_id: int,
    times: Iterable[float | tuple[float, int] | dict[str, Any]],
    conn: sqlite3.Connection | None = None,
) -> int:
    """Record multiple contractions for a session in one transaction.

    Accepts floats (seconds_into_hold, round 1), (seconds, round_number) tuples,
    or dicts with 'seconds_into_hold' and optional 'round_number'.
    """
    if session_id is None:
        raise ValueError("session_id is required to save contractions")

    rows: list[tuple[int, float, int]] = []
    for item in times:
        if isinstance(item, dict):
            sec = float(item["seconds_into_hold"])
            rnd = int(item.get("round_number", 1))
        elif isinstance(item, tuple | list):
            sec = float(item[0])
            rnd = int(item[1]) if len(item) > 1 else 1
        else:
            sec = float(item)
            rnd = 1
        rows.append((session_id, sec, rnd))

    if not rows:
        return 0

    with connection(conn) as db:
        db.executemany(
            f"""
            INSERT INTO contractions
            (session_id, seconds_into_hold, round_number, created_at)
            VALUES (?, ?, ?, {_NOW_LOCAL})
            """,
            rows,
        )
        db.commit()
        return len(rows)


def get_contractions_for_session(
    session_id: int, conn: sqlite3.Connection | None = None
) -> list[dict[str, Any]]:
    """Get all contractions for a specific session sorted by round & time."""
    with connection(conn) as db:
        cursor = db.execute(
            """
            SELECT id, seconds_into_hold, round_number, created_at
            FROM contractions
            WHERE session_id = ?
            ORDER BY round_number ASC, seconds_into_hold ASC
            """,
            (session_id,),
        )
        return [dict(row) for row in cursor.fetchall()]


def _iter_chunks(items: list[int], size: int = _IN_CHUNK_SIZE) -> Iterator[list[int]]:
    for i in range(0, len(items), size):
        yield items[i : i + size]


def get_contractions_by_session(
    session_ids: Iterable[int], conn: sqlite3.Connection | None = None
) -> dict[int, list[dict[str, Any]]]:
    """Get contractions for many sessions in chunked queries."""
    ids = list(session_ids)
    if not ids:
        return {}

    result: dict[int, list[dict[str, Any]]] = {}
    with connection(conn) as db:
        for chunk in _iter_chunks(ids):
            placeholders = ",".join("?" * len(chunk))
            cursor = db.execute(
                f"""
                SELECT id, session_id, seconds_into_hold, round_number, created_at
                FROM contractions
                WHERE session_id IN ({placeholders})
                ORDER BY session_id ASC, round_number ASC, seconds_into_hold ASC
                """,
                chunk,
            )
            for row in cursor.fetchall():
                contraction = dict(row)
                result.setdefault(contraction.pop("session_id"), []).append(contraction)
    return result


def get_contraction_count_for_session(
    session_id: int, conn: sqlite3.Connection | None = None
) -> int:
    """Get the count of contractions for a session."""
    with connection(conn) as db:
        cursor = db.execute(
            "SELECT COUNT(*) as count FROM contractions WHERE session_id = ?",
            (session_id,),
        )
        row = cursor.fetchone()
        return row["count"] if row else 0


def get_contraction_counts(
    session_ids: Iterable[int], conn: sqlite3.Connection | None = None
) -> dict[int, int]:
    """Get contraction counts for many sessions in chunked queries."""
    ids = list(session_ids)
    if not ids:
        return {}

    counts: dict[int, int] = {}
    with connection(conn) as db:
        for chunk in _iter_chunks(ids):
            placeholders = ",".join("?" * len(chunk))
            cursor = db.execute(
                f"""
                SELECT session_id, COUNT(*) as count
                FROM contractions
                WHERE session_id IN ({placeholders})
                GROUP BY session_id
                """,
                chunk,
            )
            for row in cursor.fetchall():
                counts[row["session_id"]] = row["count"]
    return counts


# ---------------------------------------------------------------------------
# Custom Tables CRUD
# ---------------------------------------------------------------------------


def get_custom_tables(conn: sqlite3.Connection | None = None) -> list[dict[str, Any]]:
    """Return all user-created custom tables, newest first."""
    with connection(conn) as db:
        cursor = db.execute(
            """
            SELECT id, name, description, rounds_json, created_at
            FROM custom_tables
            ORDER BY id DESC
            """
        )
        tables: list[dict[str, Any]] = []
        for row in cursor.fetchall():
            try:
                rounds = json.loads(row["rounds_json"])
            except (TypeError, ValueError):
                rounds = []
            tables.append(
                {
                    "id": row["id"],
                    "name": row["name"],
                    "description": row["description"] or "",
                    "rounds": rounds,
                    "created_at": row["created_at"],
                    "builtin": False,
                }
            )
        return tables


def save_custom_table(
    name: str,
    rounds: list[dict[str, int]],
    description: str = "",
    table_id: int | None = None,
    conn: sqlite3.Connection | None = None,
) -> int:
    """Create or update a user-defined custom table."""
    clean_name = name.strip() or "Custom Table"
    rounds_json = json.dumps(rounds)
    with connection(conn) as db:
        if table_id is not None:
            db.execute(
                """
                UPDATE custom_tables
                SET name = ?, description = ?, rounds_json = ?
                WHERE id = ?
                """,
                (clean_name, description.strip(), rounds_json, table_id),
            )
            db.commit()
            return table_id

        cursor = db.execute(
            f"""
            INSERT INTO custom_tables (name, description, rounds_json, created_at)
            VALUES (?, ?, ?, {_NOW_LOCAL})
            """,
            (clean_name, description.strip(), rounds_json),
        )
        db.commit()
        new_id = cursor.lastrowid
        if new_id is None:
            raise sqlite3.DatabaseError("Insert did not return a custom table id")
        return new_id


def delete_custom_table(table_id: int, conn: sqlite3.Connection | None = None) -> bool:
    """Delete a user-created custom table by ID."""
    with connection(conn) as db:
        cursor = db.execute("DELETE FROM custom_tables WHERE id = ?", (table_id,))
        db.commit()
        return cursor.rowcount > 0


# ---------------------------------------------------------------------------
# Import / Restore
# ---------------------------------------------------------------------------


def import_sessions(
    sessions: list[dict[str, Any]],
    mode: str = "merge",
    conn: sqlite3.Connection | None = None,
) -> dict[str, int]:
    """Import session dicts into the database (duplicate-safe in merge mode).

    Args:
        sessions: Normalized session dicts with training_type, date,
            duration_seconds, rounds_completed, completed, parameters,
            notes, rating, table_name, and contractions.
        mode: 'merge' skips matching existing rows; 'replace' clears first.

    Returns:
        Dict with {'imported': int, 'skipped': int}.
    """
    imported = 0
    skipped = 0

    with connection(conn) as db:
        with db:
            if mode == "replace":
                db.execute("DELETE FROM practice_sessions")

            existing_keys: set[tuple[str, str, int]] = set()
            if mode == "merge":
                for row in db.execute(
                    "SELECT completed_at, training_type, duration_seconds "
                    "FROM practice_sessions"
                ):
                    dur_key = round(float(row["duration_seconds"] or 0.0) * 10)
                    existing_keys.add(
                        (str(row["completed_at"] or ""), row["training_type"], dur_key)
                    )

            for item in sessions:
                ttype = str(item.get("training_type") or "").strip()
                if not ttype:
                    skipped += 1
                    continue

                completed_at = item.get("date") or item.get("completed_at") or None
                duration = item.get("duration_seconds")
                dur_key = round(float(duration or 0.0) * 10)
                dedup_key = (str(completed_at or ""), ttype, dur_key)

                if mode == "merge" and completed_at and dedup_key in existing_keys:
                    skipped += 1
                    continue

                params = item.get("parameters") or None
                params_json = json.dumps(params) if params else None
                completed_flag = 1 if item.get("completed", True) else 0
                rounds = item.get("rounds_completed")
                notes = item.get("notes")
                rating = item.get("rating")
                table_name = item.get("table_name")

                if completed_at:
                    cursor = db.execute(
                        """
                        INSERT INTO practice_sessions
                        (training_type, completed_at, duration_seconds,
                         rounds_completed, parameters, completed, notes, rating,
                         table_name)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            ttype,
                            completed_at,
                            duration,
                            rounds,
                            params_json,
                            completed_flag,
                            notes,
                            rating,
                            table_name,
                        ),
                    )
                else:
                    cursor = db.execute(
                        f"""
                        INSERT INTO practice_sessions
                        (training_type, completed_at, duration_seconds,
                         rounds_completed, parameters, completed, notes, rating,
                         table_name)
                        VALUES (?, {_NOW_LOCAL}, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            ttype,
                            duration,
                            rounds,
                            params_json,
                            completed_flag,
                            notes,
                            rating,
                            table_name,
                        ),
                    )

                sid = cursor.lastrowid
                contractions = item.get("contractions") or []
                if sid is not None and contractions:
                    c_rows = [
                        (
                            sid,
                            float(c["seconds_into_hold"]),
                            int(c.get("round_number", 1)),
                        )
                        for c in contractions
                        if isinstance(c, dict) and "seconds_into_hold" in c
                    ]
                    if c_rows:
                        db.executemany(
                            f"""
                            INSERT INTO contractions
                            (session_id, seconds_into_hold, round_number, created_at)
                            VALUES (?, ?, ?, {_NOW_LOCAL})
                            """,
                            c_rows,
                        )

                existing_keys.add(dedup_key)
                imported += 1

    return {"imported": imported, "skipped": skipped}


# ---------------------------------------------------------------------------
# Settings CRUD
# ---------------------------------------------------------------------------


def save_settings(
    settings: dict[str, str], conn: sqlite3.Connection | None = None
) -> None:
    """Save multiple settings to the database."""
    with connection(conn) as db:
        db.executemany(
            "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
            [(key, str(value)) for key, value in settings.items()],
        )
        db.commit()


def load_settings(conn: sqlite3.Connection | None = None) -> dict[str, str]:
    """Load all settings from the database."""
    with connection(conn) as db:
        cursor = db.execute("SELECT key, value FROM settings")
        return {row["key"]: row["value"] for row in cursor.fetchall()}
