"""Data export, import, and sharing utilities for training sessions."""

from __future__ import annotations

import csv
import json
import os
from datetime import datetime
from typing import Any

from kivy.logger import Logger
from kivy.utils import platform

from apno import __version__
from apno.domain.training import get_training_info
from apno.utils.database import (
    SCHEMA_VERSION,
    connection,
    get_contractions_by_session,
    get_custom_tables,
    get_practice_sessions,
    import_sessions,
    save_custom_table,
)

# Sessions are read in batches so that a large history is exported in full
# without holding one huge query open.
_PAGE_SIZE = 500

# Reverse mapping for importing older exports that only carried display names.
_DISPLAY_TO_KEY: dict[str, str] = {
    "CO2 Table": "co2",
    "O2 Table": "o2",
    "Free Training": "free",
    "Free Hold": "free",
    "Wonka Table": "wonka",
    "No-Contraction": "nc",
    "Custom Table": "custom",
}


class ExportError(Exception):
    """Raised when training data could not be written to disk."""


class BackupImportError(Exception):
    """Raised when an import file cannot be read or parsed."""


def _android_export_dir() -> str:
    """Get the app-specific external directory on Android.

    getExternalFilesDir() needs no runtime permission and is unaffected by
    scoped storage, unlike the shared Downloads folder.
    """
    try:
        from jnius import autoclass  # type: ignore

        python_activity = autoclass("org.kivy.android.PythonActivity")
        external_dir = python_activity.mActivity.getExternalFilesDir(None)
        if external_dir is not None:
            return external_dir.getAbsolutePath()
        Logger.warning("Export: external files dir unavailable, using app storage")
    except Exception:
        Logger.exception("Export: could not resolve the external files dir")

    from android.storage import app_storage_path  # type: ignore

    return app_storage_path()


def _get_export_dir() -> str:
    """Get the directory for exported files."""
    if os.environ.get("APNO_DEV"):
        return os.getcwd()

    if platform == "android":
        export_dir = _android_export_dir()
    else:
        export_dir = os.path.expanduser("~/Downloads")

    os.makedirs(export_dir, exist_ok=True)
    return export_dir


def _unique_path(export_dir: str, stem: str, ext: str) -> str:
    """Build an export path that does not overwrite an existing file."""
    candidate = os.path.join(export_dir, f"{stem}.{ext}")
    counter = 1
    while os.path.exists(candidate):
        candidate = os.path.join(export_dir, f"{stem}_{counter}.{ext}")
        counter += 1
    return candidate


def _iter_all_sessions(conn) -> list[dict[str, Any]]:
    """Read every practice session, a page at a time."""
    sessions: list[dict[str, Any]] = []
    offset = 0
    while True:
        page = get_practice_sessions(limit=_PAGE_SIZE, offset=offset, conn=conn)
        sessions.extend(page)
        if len(page) < _PAGE_SIZE:
            return sessions
        offset += len(page)


def _build_session(
    session: dict[str, Any], contractions: list[dict[str, Any]]
) -> dict[str, Any]:
    """Convert a stored session into its exported JSON representation."""
    duration = session.get("duration_seconds") or 0
    mins, secs = divmod(int(duration), 60)
    training_type = session.get("training_type", "")
    completed = session.get("completed")
    info = get_training_info(training_type)

    return {
        "id": session["id"],
        "training_type": info["name"],
        "training_type_key": training_type,
        "table_name": session.get("table_name"),
        "date": session.get("completed_at", ""),
        "duration_seconds": duration,
        "duration_formatted": f"{mins}:{secs:02d}",
        "rounds_completed": session.get("rounds_completed") or 0,
        "completed": True if completed is None else bool(completed),
        "notes": session.get("notes"),
        "rating": session.get("rating"),
        "parameters": session.get("parameters") or {},
        "contractions": [
            {
                "seconds_into_hold": c["seconds_into_hold"],
                "round_number": c.get("round_number", 1),
            }
            for c in contractions
        ],
    }


def _write_text_atomically(filepath: str, write_fn) -> None:
    """Write via a temporary file and atomically replace the target path."""
    temp_path = f"{filepath}.tmp"
    try:
        with open(temp_path, "w", encoding="utf-8", newline="") as f:
            write_fn(f)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp_path, filepath)
    except OSError:
        try:
            os.remove(temp_path)
        except OSError:
            pass
        raise


def export_sessions_json() -> str:
    """Export all training sessions and custom tables to a JSON file."""
    with connection() as conn:
        sessions = _iter_all_sessions(conn)
        if not sessions:
            return ""

        contractions_by_session = get_contractions_by_session(
            [session["id"] for session in sessions], conn=conn
        )
        custom_tables = get_custom_tables(conn=conn)

    export_sessions = [
        _build_session(session, contractions_by_session.get(session["id"], []))
        for session in sessions
    ]

    now = datetime.now()
    export_data = {
        "app": "Apno",
        "version": __version__,
        "schema_version": SCHEMA_VERSION,
        "exported_at": now.isoformat(),
        "total_sessions": len(export_sessions),
        "sessions": export_sessions,
        "custom_tables": [
            {
                "name": t["name"],
                "description": t["description"],
                "rounds": t["rounds"],
            }
            for t in custom_tables
        ],
    }

    try:
        export_dir = _get_export_dir()
        stem = f"apno_export_{now.strftime('%Y%m%d_%H%M%S')}"
        filepath = _unique_path(export_dir, stem, "json")
        _write_text_atomically(
            filepath,
            lambda f: json.dump(export_data, f, indent=2, ensure_ascii=False),
        )
    except OSError as error:
        Logger.exception("Export: failed to write training data")
        raise ExportError(str(error)) from error

    return filepath


def export_sessions_csv() -> str:
    """Export all training sessions to a flat CSV file for spreadsheets."""
    with connection() as conn:
        sessions = _iter_all_sessions(conn)
        if not sessions:
            return ""
        contractions_by_session = get_contractions_by_session(
            [session["id"] for session in sessions], conn=conn
        )

    now = datetime.now()
    fieldnames = [
        "id",
        "date",
        "training_type",
        "table_name",
        "duration_seconds",
        "rounds_completed",
        "completed",
        "contraction_count",
        "first_contraction_seconds",
        "rating",
        "notes",
    ]

    def _write_csv(handle) -> None:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for s in sessions:
            c_list = contractions_by_session.get(s["id"], [])
            first_c = c_list[0]["seconds_into_hold"] if c_list else ""
            info = get_training_info(s.get("training_type", ""))
            writer.writerow(
                {
                    "id": s["id"],
                    "date": s.get("completed_at", ""),
                    "training_type": info["name"],
                    "table_name": s.get("table_name") or "",
                    "duration_seconds": round(float(s.get("duration_seconds") or 0), 2),
                    "rounds_completed": s.get("rounds_completed") or 0,
                    "completed": bool(s.get("completed", 1)),
                    "contraction_count": len(c_list),
                    "first_contraction_seconds": first_c,
                    "rating": s.get("rating") or "",
                    "notes": s.get("notes") or "",
                }
            )

    try:
        export_dir = _get_export_dir()
        stem = f"apno_export_{now.strftime('%Y%m%d_%H%M%S')}"
        filepath = _unique_path(export_dir, stem, "csv")
        _write_text_atomically(filepath, _write_csv)
    except OSError as error:
        Logger.exception("Export: failed to write CSV")
        raise ExportError(str(error)) from error

    return filepath


def _normalize_imported_session(raw: dict[str, Any], legacy_v1: bool) -> dict[str, Any]:
    """Normalize a v1 or v2 exported session dict to canonical v2 keys."""
    key = raw.get("training_type_key")
    display = raw.get("training_type", "")

    if key:
        ttype = str(key)
        if legacy_v1:
            if ttype == "o2":
                ttype = "co2"
            elif ttype == "co2":
                ttype = "o2"
    else:
        ttype = _DISPLAY_TO_KEY.get(str(display), str(display).lower())

    return {
        "training_type": ttype,
        "table_name": raw.get("table_name"),
        "date": raw.get("date") or raw.get("completed_at"),
        "duration_seconds": raw.get("duration_seconds"),
        "rounds_completed": raw.get("rounds_completed"),
        "completed": raw.get("completed", True),
        "notes": raw.get("notes"),
        "rating": raw.get("rating"),
        "parameters": raw.get("parameters") or {},
        "contractions": raw.get("contractions") or [],
    }


def import_sessions_json(filepath: str, mode: str = "merge") -> dict[str, int]:
    """Import sessions (and custom tables) from a v1 or v2 Apno JSON export."""
    try:
        with open(filepath, encoding="utf-8") as f:
            payload = json.load(f)
    except (OSError, ValueError) as error:
        raise BackupImportError(f"Could not read backup file: {error}") from error

    if not isinstance(payload, dict) or not isinstance(payload.get("sessions"), list):
        raise BackupImportError("File is not a valid Apno backup")

    schema_ver = int(payload.get("schema_version", 1))
    legacy_v1 = schema_ver < 2

    normalized = [
        _normalize_imported_session(item, legacy_v1=legacy_v1)
        for item in payload["sessions"]
        if isinstance(item, dict)
    ]

    with connection() as conn:
        result = import_sessions(normalized, mode=mode, conn=conn)
        existing_names = {t["name"] for t in get_custom_tables(conn=conn)}
        tables_imported = 0
        for table in payload.get("custom_tables") or []:
            if not isinstance(table, dict):
                continue
            name = str(table.get("name") or "").strip()
            rounds = table.get("rounds")
            if name and isinstance(rounds, list) and rounds:
                if mode == "replace" or name not in existing_names:
                    save_custom_table(
                        name=name,
                        rounds=rounds,
                        description=str(table.get("description") or ""),
                        conn=conn,
                    )
                    existing_names.add(name)
                    tables_imported += 1

    result["custom_tables"] = tables_imported
    return result


def find_latest_export_json() -> str | None:
    """Locate the newest apno_export_*.json file in the export directory."""
    try:
        export_dir = _get_export_dir()
        candidates = [
            os.path.join(export_dir, name)
            for name in os.listdir(export_dir)
            if name.startswith("apno_export_") and name.endswith(".json")
        ]
    except OSError:
        return None
    if not candidates:
        return None
    return max(candidates, key=os.path.getmtime)


def share_file_android(filepath: str, mime_type: str = "application/json") -> bool:
    """Open Android's native share sheet for an exported file (best-effort)."""
    if platform != "android":
        return False
    try:
        from jnius import autoclass, cast  # type: ignore

        python_activity = autoclass("org.kivy.android.PythonActivity")
        activity = python_activity.mActivity
        intent_cls = autoclass("android.content.Intent")
        jstring = autoclass("java.lang.String")

        with open(filepath, encoding="utf-8") as f:
            content = f.read()

        send_intent = intent_cls(intent_cls.ACTION_SEND)
        send_intent.setType(
            mime_type if mime_type.startswith("text/") else "text/plain"
        )
        send_intent.putExtra(
            intent_cls.EXTRA_SUBJECT, jstring(os.path.basename(filepath))
        )
        send_intent.putExtra(intent_cls.EXTRA_TEXT, jstring(content))
        chooser = intent_cls.createChooser(send_intent, jstring("Share Apno Backup"))
        activity.startActivity(cast("android.content.Intent", chooser))
        return True
    except Exception:
        Logger.debug("Export: Android share intent unavailable")
        return False
