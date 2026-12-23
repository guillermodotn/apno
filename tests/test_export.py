"""Tests for JSON/CSV export and v1/v2 backup import utilities."""

import csv
import json
import os

import pytest

from apno.utils import export
from apno.utils.database import (
    SCHEMA_VERSION,
    connection,
    get_contractions_for_session,
    get_custom_tables,
    get_practice_sessions,
    save_contraction,
    save_custom_table,
    save_practice_session,
)
from apno.utils.export import (
    BackupImportError,
    ExportError,
    export_sessions_csv,
    export_sessions_json,
    import_sessions_json,
)


class TestExportJson:
    def test_empty_database(self, tmp_db, monkeypatch):
        monkeypatch.setenv("APNO_DEV", "1")
        assert export_sessions_json() == ""

    def test_exports_file(self, tmp_db, tmp_path, monkeypatch):
        monkeypatch.setenv("APNO_DEV", "1")
        monkeypatch.chdir(tmp_path)

        save_practice_session(training_type="free", duration_seconds=90.0)
        filepath = export_sessions_json()
        assert filepath != ""
        assert os.path.exists(filepath)
        assert filepath.endswith(".json")

    def test_json_structure_v2(self, tmp_db, tmp_path, monkeypatch):
        monkeypatch.setenv("APNO_DEV", "1")
        monkeypatch.chdir(tmp_path)

        save_practice_session(
            training_type="free",
            duration_seconds=90.0,
            rounds_completed=1,
            parameters={"hold_time": 90},
            completed=True,
            notes="Calm morning hold",
            rating=5,
        )

        filepath = export_sessions_json()
        with open(filepath) as f:
            data = json.load(f)

        assert data["app"] == "Apno"
        assert data["schema_version"] == SCHEMA_VERSION
        assert data["total_sessions"] == 1

        session = data["sessions"][0]
        assert session["training_type"] == "Free Hold"
        assert session["training_type_key"] == "free"
        assert session["duration_seconds"] == 90.0
        assert session["duration_formatted"] == "1:30"
        assert session["completed"] is True
        assert session["notes"] == "Calm morning hold"
        assert session["rating"] == 5

    def test_canonical_training_type_names(self, tmp_db, tmp_path, monkeypatch):
        monkeypatch.setenv("APNO_DEV", "1")
        monkeypatch.chdir(tmp_path)

        save_practice_session(training_type="co2", duration_seconds=600.0)
        save_practice_session(training_type="o2", duration_seconds=500.0)
        save_practice_session(training_type="free", duration_seconds=90.0)
        save_practice_session(training_type="wonka", duration_seconds=420.0)
        save_practice_session(training_type="nc", duration_seconds=480.0)

        filepath = export_sessions_json()
        with open(filepath) as f:
            data = json.load(f)

        by_key = {s["training_type_key"]: s["training_type"] for s in data["sessions"]}
        assert by_key == {
            "co2": "CO2 Table",
            "o2": "O2 Table",
            "free": "Free Hold",
            "wonka": "Wonka Table",
            "nc": "No-Contraction",
        }

    def test_includes_contractions_with_round_number(
        self, tmp_db, tmp_path, monkeypatch
    ):
        monkeypatch.setenv("APNO_DEV", "1")
        monkeypatch.chdir(tmp_path)

        sid = save_practice_session(training_type="co2", duration_seconds=600.0)
        save_contraction(sid, 45.2, round_number=3)
        save_contraction(sid, 52.8, round_number=4)

        filepath = export_sessions_json()
        with open(filepath) as f:
            data = json.load(f)

        contractions = data["sessions"][0]["contractions"]
        assert contractions == [
            {"seconds_into_hold": 45.2, "round_number": 3},
            {"seconds_into_hold": 52.8, "round_number": 4},
        ]


class TestExportCsv:
    def test_exports_csv_rows(self, tmp_db, tmp_path, monkeypatch):
        monkeypatch.setenv("APNO_DEV", "1")
        monkeypatch.chdir(tmp_path)

        sid = save_practice_session(
            training_type="free",
            duration_seconds=110.0,
            notes="Smooth",
            rating=4,
        )
        save_contraction(sid, 72.5)

        filepath = export_sessions_csv()
        assert filepath.endswith(".csv")
        with open(filepath, newline="") as f:
            rows = list(csv.DictReader(f))

        assert len(rows) == 1
        assert rows[0]["training_type"] == "Free Hold"
        assert rows[0]["contraction_count"] == "1"
        assert rows[0]["first_contraction_seconds"] == "72.5"
        assert rows[0]["rating"] == "4"
        assert rows[0]["notes"] == "Smooth"


class TestImportRestore:
    def test_round_trip_v2_backup_and_deduplicates_on_merge(
        self, tmp_db, tmp_path, monkeypatch
    ):
        monkeypatch.setenv("APNO_DEV", "1")
        monkeypatch.chdir(tmp_path)

        sid = save_practice_session(
            training_type="free",
            duration_seconds=135.0,
            notes="Great session",
            rating=5,
        )
        save_contraction(sid, 88.0)
        save_custom_table(
            "My Table",
            [{"breathe": 60, "hold": 60}, {"breathe": 45, "hold": 60}],
            description="Quick",
        )

        backup_path = export_sessions_json()

        # Merging into the same DB skips duplicates cleanly.
        merge_same = import_sessions_json(backup_path, mode="merge")
        assert merge_same["imported"] == 0
        assert merge_same["skipped"] == 1

        # Replacing restores sessions, contractions, and custom tables.
        with connection() as conn:
            conn.execute("DELETE FROM practice_sessions")
            conn.execute("DELETE FROM custom_tables")
            conn.commit()

        restored = import_sessions_json(backup_path, mode="merge")
        assert restored["imported"] == 1
        assert restored["custom_tables"] == 1

        sessions = get_practice_sessions()
        assert len(sessions) == 1
        assert sessions[0]["notes"] == "Great session"
        assert sessions[0]["rating"] == 5
        assert len(get_contractions_for_session(sessions[0]["id"])) == 1
        assert len(get_custom_tables()) == 1

    def test_imports_legacy_v1_backup_and_unswaps_o2_co2(self, tmp_db, tmp_path):
        legacy_file = tmp_path / "legacy.json"
        legacy_file.write_text(
            json.dumps(
                {
                    "app": "Apno",
                    "version": "0.3.1",
                    "sessions": [
                        {
                            "training_type": "CO2 Table",
                            "training_type_key": "o2",
                            "date": "2026-04-01 09:00:00",
                            "duration_seconds": 600.0,
                            "rounds_completed": 8,
                            "completed": True,
                            "parameters": {"hold_time": 60},
                            "contractions": [],
                        },
                        {
                            "training_type": "O2 Table",
                            "training_type_key": "co2",
                            "date": "2026-04-02 09:00:00",
                            "duration_seconds": 700.0,
                            "rounds_completed": 6,
                            "completed": True,
                            "parameters": {"initial_hold_time": 30},
                            "contractions": [],
                        },
                    ],
                }
            )
        )

        res = import_sessions_json(str(legacy_file), mode="merge")
        assert res["imported"] == 2
        sessions = get_practice_sessions()
        by_dur = {s["duration_seconds"]: s["training_type"] for s in sessions}
        assert by_dur[600.0] == "co2"
        assert by_dur[700.0] == "o2"

    def test_rejects_invalid_backup_file(self, tmp_db, tmp_path):
        bad = tmp_path / "bad.json"
        bad.write_text("{not json")
        with pytest.raises(BackupImportError):
            import_sessions_json(str(bad))


class TestExportRobustness:
    def test_exports_more_than_one_page(self, tmp_db, tmp_path, monkeypatch):
        monkeypatch.setenv("APNO_DEV", "1")
        monkeypatch.chdir(tmp_path)
        monkeypatch.setattr(export, "_PAGE_SIZE", 10)

        for i in range(25):
            save_practice_session(training_type="free", duration_seconds=float(i + 1))

        filepath = export_sessions_json()
        with open(filepath) as f:
            data = json.load(f)

        assert data["total_sessions"] == 25
        assert len({s["id"] for s in data["sessions"]}) == 25

    def test_leaves_no_temporary_file(self, tmp_db, tmp_path, monkeypatch):
        monkeypatch.setenv("APNO_DEV", "1")
        monkeypatch.chdir(tmp_path)
        save_practice_session(training_type="free", duration_seconds=90.0)
        export_sessions_json()
        assert list(tmp_path.glob("*.tmp")) == []

    def test_a_failed_write_leaves_nothing_behind(self, tmp_db, tmp_path, monkeypatch):
        monkeypatch.setenv("APNO_DEV", "1")
        monkeypatch.chdir(tmp_path)
        save_practice_session(training_type="free", duration_seconds=90.0)

        def explode(*_args, **_kwargs):
            raise OSError("no space left on device")

        monkeypatch.setattr(export.json, "dump", explode)

        with pytest.raises(ExportError):
            export_sessions_json()

        assert list(tmp_path.glob("apno_export_*")) == []

    def test_does_not_overwrite_an_existing_export(self, tmp_db, tmp_path, monkeypatch):
        monkeypatch.setenv("APNO_DEV", "1")
        monkeypatch.chdir(tmp_path)
        save_practice_session(training_type="free", duration_seconds=90.0)

        first = export_sessions_json()
        second = export_sessions_json()

        assert first != second
        assert os.path.exists(first)
        assert os.path.exists(second)

    def test_null_columns_fall_back_to_schema_defaults(
        self, tmp_db, tmp_path, monkeypatch
    ):
        monkeypatch.setenv("APNO_DEV", "1")
        monkeypatch.chdir(tmp_path)
        with connection() as conn:
            conn.execute(
                "INSERT INTO practice_sessions (training_type, duration_seconds) "
                "VALUES ('free', 90.0)"
            )
            conn.commit()

        filepath = export_sessions_json()
        with open(filepath) as f:
            session = json.load(f)["sessions"][0]

        assert session["rounds_completed"] == 0
        assert session["parameters"] == {}
        assert session["completed"] is True
