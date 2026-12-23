"""Tests for the database layer."""

import sqlite3
from datetime import UTC, datetime, timedelta

import pytest

from apno.utils.database import (
    SCHEMA_VERSION,
    connection,
    get_best_free_duration,
    get_contraction_count_for_session,
    get_contraction_counts,
    get_contractions_by_session,
    get_contractions_for_session,
    get_practice_sessions,
    get_session_by_id,
    get_training_types_by_date,
    init_db,
    load_settings,
    save_contraction,
    save_contractions,
    save_practice_session,
    save_settings,
)


class TestInitDb:
    def test_creates_database_file(self, tmp_db):
        assert tmp_db.exists()

    def test_idempotent(self, tmp_db):
        """Calling init_db twice should not raise."""
        init_db()
        assert tmp_db.exists()


class TestPracticeSessions:
    def test_save_and_retrieve(self, tmp_db):
        save_practice_session(
            training_type="free",
            duration_seconds=90.0,
            rounds_completed=1,
            parameters={"hold_time": 90},
            completed=True,
        )
        sessions = get_practice_sessions(limit=10)
        assert len(sessions) == 1
        assert sessions[0]["training_type"] == "free"
        assert sessions[0]["duration_seconds"] == 90.0
        assert sessions[0]["completed"] == 1

    def test_parameters_stored_as_json(self, tmp_db):
        params = {"hold_time": 60, "contraction_count": 2}
        save_practice_session(
            training_type="free",
            duration_seconds=60.0,
            rounds_completed=1,
            parameters=params,
        )
        sessions = get_practice_sessions(limit=1)
        assert sessions[0]["parameters"]["hold_time"] == 60
        assert sessions[0]["parameters"]["contraction_count"] == 2

    def test_multiple_sessions_ordered_by_date(self, tmp_db):
        save_practice_session(training_type="free", duration_seconds=30.0)
        save_practice_session(training_type="o2", duration_seconds=600.0)
        save_practice_session(training_type="co2", duration_seconds=500.0)
        sessions = get_practice_sessions(limit=10)
        assert len(sessions) == 3
        # Most recent first
        assert sessions[0]["training_type"] == "co2"

    def test_limit(self, tmp_db):
        for i in range(5):
            save_practice_session(training_type="free", duration_seconds=float(i))
        sessions = get_practice_sessions(limit=3)
        assert len(sessions) == 3

    def test_incomplete_session(self, tmp_db):
        save_practice_session(
            training_type="o2",
            duration_seconds=300.0,
            rounds_completed=4,
            completed=False,
        )
        sessions = get_practice_sessions(limit=1)
        assert sessions[0]["completed"] == 0
        assert sessions[0]["rounds_completed"] == 4

    def test_get_by_id(self, tmp_db):
        save_practice_session(training_type="free", duration_seconds=45.0)
        save_practice_session(training_type="o2", duration_seconds=600.0)
        sessions = get_practice_sessions(limit=10)
        session_id = sessions[0]["id"]

        result = get_session_by_id(session_id)
        assert result is not None
        assert result["id"] == session_id

    def test_get_by_id_not_found(self, tmp_db):
        result = get_session_by_id(99999)
        assert result is None


class TestContractions:
    def test_save_and_count(self, tmp_db):
        save_practice_session(training_type="free", duration_seconds=90.0)
        sessions = get_practice_sessions(limit=1)
        session_id = sessions[0]["id"]

        save_contraction(session_id, 45.2)
        save_contraction(session_id, 62.8)
        save_contraction(session_id, 78.1)

        count = get_contraction_count_for_session(session_id)
        assert count == 3

    def test_get_contractions_with_timestamps(self, tmp_db):
        save_practice_session(training_type="free", duration_seconds=90.0)
        sessions = get_practice_sessions(limit=1)
        session_id = sessions[0]["id"]

        save_contraction(session_id, 45.2)
        save_contraction(session_id, 62.8)

        contractions = get_contractions_for_session(session_id)
        assert len(contractions) == 2
        assert contractions[0]["seconds_into_hold"] == 45.2
        assert contractions[1]["seconds_into_hold"] == 62.8

    def test_no_contractions(self, tmp_db):
        save_practice_session(training_type="free", duration_seconds=90.0)
        sessions = get_practice_sessions(limit=1)
        session_id = sessions[0]["id"]

        count = get_contraction_count_for_session(session_id)
        assert count == 0

        contractions = get_contractions_for_session(session_id)
        assert contractions == []


class TestBestFreeDuration:
    def test_no_sessions(self, tmp_db):
        assert get_best_free_duration() is None

    def test_single_session(self, tmp_db):
        save_practice_session(
            training_type="free", duration_seconds=90.0, completed=True
        )
        assert get_best_free_duration() == 90.0

    def test_multiple_sessions(self, tmp_db):
        save_practice_session(
            training_type="free", duration_seconds=60.0, completed=True
        )
        save_practice_session(
            training_type="free", duration_seconds=120.0, completed=True
        )
        save_practice_session(
            training_type="free", duration_seconds=90.0, completed=True
        )
        assert get_best_free_duration() == 120.0

    def test_ignores_incomplete(self, tmp_db):
        save_practice_session(
            training_type="free", duration_seconds=200.0, completed=False
        )
        save_practice_session(
            training_type="free", duration_seconds=90.0, completed=True
        )
        assert get_best_free_duration() == 90.0

    def test_ignores_non_free(self, tmp_db):
        save_practice_session(
            training_type="o2", duration_seconds=600.0, completed=True
        )
        assert get_best_free_duration() is None


class TestTrainingTypesByDate:
    def test_returns_types_for_today(self, tmp_db):
        save_practice_session(training_type="free", duration_seconds=90.0)
        save_practice_session(training_type="o2", duration_seconds=600.0)

        today = datetime.now().date().isoformat()
        result = get_training_types_by_date(days=1)
        assert result == {today: {"free", "o2"}}

    def test_free_training_counts_toward_the_streak(self, tmp_db):
        """A day of only free training must not break the user's streak."""
        save_practice_session(training_type="free", duration_seconds=90.0)

        today = datetime.now().date().isoformat()
        result = get_training_types_by_date(days=1)
        assert result == {today: {"free"}}

    def test_ignores_incomplete_sessions(self, tmp_db):
        """An abandoned session must not fill a heatmap cell."""
        save_practice_session(training_type="o2", duration_seconds=3.0, completed=False)

        assert get_training_types_by_date(days=1) == {}

    def test_day_window_includes_today_only(self, tmp_db):
        """days=1 means today, not today plus yesterday."""
        save_practice_session(training_type="free", duration_seconds=90.0)
        with connection() as conn:
            conn.execute(
                """
                INSERT INTO practice_sessions
                (training_type, completed_at, duration_seconds, completed)
                VALUES ('o2', datetime('now', 'localtime', '-1 day'), 600.0, 1)
                """
            )
            conn.commit()

        result = get_training_types_by_date(days=1)
        assert list(result.values()) == [{"free"}]
        assert len(get_training_types_by_date(days=2)) == 2


class TestSettings:
    def test_save_and_load(self, tmp_db):
        save_settings({"key1": "value1", "key2": "value2"})
        loaded = load_settings()
        assert loaded["key1"] == "value1"
        assert loaded["key2"] == "value2"

    def test_overwrite(self, tmp_db):
        save_settings({"key1": "old"})
        save_settings({"key1": "new"})
        loaded = load_settings()
        assert loaded["key1"] == "new"

    def test_empty(self, tmp_db):
        loaded = load_settings()
        assert loaded == {}

    def test_multiple_saves_preserve_other_keys(self, tmp_db):
        save_settings({"a": "1", "b": "2"})
        save_settings({"b": "3", "c": "4"})
        loaded = load_settings()
        assert loaded["a"] == "1"
        assert loaded["b"] == "3"
        assert loaded["c"] == "4"


class TestPagination:
    def test_stable_across_pages_with_identical_timestamps(self, tmp_db):
        """Free training writes many rows per second; paging must not repeat.

        Ordering by completed_at alone left ties unordered, so the same
        session could appear on two pages while another was skipped.
        """
        for i in range(30):
            save_practice_session(training_type="free", duration_seconds=float(i))

        first = get_practice_sessions(limit=10, offset=0)
        second = get_practice_sessions(limit=10, offset=10)
        third = get_practice_sessions(limit=10, offset=20)

        seen = [s["id"] for s in first + second + third]
        assert len(seen) == 30
        assert len(set(seen)) == 30, "a session appeared on more than one page"
        assert seen == sorted(seen, reverse=True)

    def test_newest_session_comes_first(self, tmp_db):
        older = save_practice_session(training_type="free", duration_seconds=1.0)
        newer = save_practice_session(training_type="free", duration_seconds=2.0)

        ids = [s["id"] for s in get_practice_sessions(limit=10)]
        assert ids.index(newer) < ids.index(older)


class TestTimestamps:
    def test_sessions_are_stored_in_local_time(self, tmp_db):
        """Stored dates must agree with the local date the UI compares against."""
        save_practice_session(training_type="free", duration_seconds=90.0)

        stored = get_practice_sessions(limit=1)[0]["completed_at"]
        assert stored.startswith(datetime.now().date().isoformat())

    def test_stored_timestamp_is_parseable(self, tmp_db):
        """History and session detail both parse this with fromisoformat."""
        save_practice_session(training_type="free", duration_seconds=90.0)

        stored = get_practice_sessions(limit=1)[0]["completed_at"]
        assert isinstance(datetime.fromisoformat(stored), datetime)


class TestForeignKeys:
    def test_contraction_requires_an_existing_session(self, tmp_db):
        with pytest.raises(sqlite3.IntegrityError):
            save_contraction(99999, 12.0)

    def test_contractions_are_removed_with_their_session(self, tmp_db):
        session_id = save_practice_session(training_type="free", duration_seconds=90.0)
        save_contraction(session_id, 30.0)

        with connection() as conn:
            conn.execute("DELETE FROM practice_sessions WHERE id = ?", (session_id,))
            conn.commit()

        assert get_contractions_for_session(session_id) == []

    def test_rejects_missing_session_id(self, tmp_db):
        with pytest.raises(ValueError):
            save_contraction(None, 12.0)


class TestBulkContractions:
    def test_save_contractions_in_one_call(self, tmp_db):
        session_id = save_practice_session(training_type="free", duration_seconds=90.0)

        assert save_contractions(session_id, [10.0, 20.0, 30.0]) == 3
        assert get_contraction_count_for_session(session_id) == 3

    def test_save_contractions_accepts_an_empty_list(self, tmp_db):
        session_id = save_practice_session(training_type="free", duration_seconds=90.0)

        assert save_contractions(session_id, []) == 0
        assert get_contraction_count_for_session(session_id) == 0

    def test_counts_for_many_sessions(self, tmp_db):
        first = save_practice_session(training_type="free", duration_seconds=90.0)
        second = save_practice_session(training_type="free", duration_seconds=80.0)
        empty = save_practice_session(training_type="free", duration_seconds=70.0)
        save_contractions(first, [10.0, 20.0])
        save_contractions(second, [15.0])

        counts = get_contraction_counts([first, second, empty])
        assert counts == {first: 2, second: 1}

    def test_contractions_grouped_by_session(self, tmp_db):
        first = save_practice_session(training_type="free", duration_seconds=90.0)
        second = save_practice_session(training_type="free", duration_seconds=80.0)
        save_contractions(first, [20.0, 10.0])
        save_contractions(second, [15.0])

        grouped = get_contractions_by_session([first, second])
        assert [c["seconds_into_hold"] for c in grouped[first]] == [10.0, 20.0]
        assert [c["seconds_into_hold"] for c in grouped[second]] == [15.0]

    def test_empty_input_skips_the_query(self, tmp_db):
        assert get_contraction_counts([]) == {}
        assert get_contractions_by_session([]) == {}


class TestCorruptData:
    def test_unreadable_parameters_do_not_break_listing(self, tmp_db):
        """One bad row must not take down the whole history screen."""
        save_practice_session(training_type="free", duration_seconds=90.0)
        with connection() as conn:
            conn.execute("UPDATE practice_sessions SET parameters = 'not json'")
            conn.commit()

        sessions = get_practice_sessions(limit=10)
        assert sessions[0]["parameters"] == {}

    def test_unreadable_parameters_do_not_break_detail(self, tmp_db):
        session_id = save_practice_session(training_type="free", duration_seconds=90.0)
        with connection() as conn:
            conn.execute("UPDATE practice_sessions SET parameters = '{oops'")
            conn.commit()

        assert get_session_by_id(session_id)["parameters"] == {}


def _create_legacy_database(path, utc_timestamp):
    """Build a 0.3.1-era database: UTC timestamps, scores table, no version."""
    conn = sqlite3.connect(str(path))
    conn.executescript("""
        CREATE TABLE scores (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            training_type TEXT NOT NULL,
            score REAL NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        CREATE INDEX idx_scores_training_type ON scores (training_type);
        CREATE TABLE practice_sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            training_type TEXT NOT NULL,
            completed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            duration_seconds REAL,
            rounds_completed INTEGER,
            parameters TEXT,
            completed INTEGER DEFAULT 1
        );
        CREATE INDEX idx_practice_sessions_training_type
            ON practice_sessions (training_type);
        CREATE TABLE contractions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id INTEGER NOT NULL,
            seconds_into_hold REAL NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (session_id) REFERENCES practice_sessions (id)
                ON DELETE CASCADE
        );
        CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
    """)
    conn.execute(
        """
        INSERT INTO practice_sessions
        (training_type, completed_at, duration_seconds, rounds_completed, completed)
        VALUES ('free', ?, 95.0, 1, 1)
        """,
        (utc_timestamp,),
    )
    conn.execute(
        "INSERT INTO contractions (session_id, seconds_into_hold, created_at) "
        "VALUES (1, 30.0, ?)",
        (utc_timestamp,),
    )
    conn.commit()
    conn.close()


class TestMigration:
    UTC_TIMESTAMP = "2026-01-15 23:30:00"

    def _expected_local(self):
        utc = datetime.fromisoformat(self.UTC_TIMESTAMP).replace(tzinfo=UTC)
        return utc.astimezone().replace(tzinfo=None)

    def test_converts_existing_timestamps_to_local_time(self, data_dir):
        _create_legacy_database(data_dir / "apno.db", self.UTC_TIMESTAMP)

        init_db()

        stored = get_practice_sessions(limit=1)[0]["completed_at"]
        assert datetime.fromisoformat(stored) == self._expected_local()

    def test_preserves_session_data(self, data_dir):
        _create_legacy_database(data_dir / "apno.db", self.UTC_TIMESTAMP)

        init_db()

        session = get_practice_sessions(limit=1)[0]
        assert session["training_type"] == "free"
        assert session["duration_seconds"] == 95.0
        assert session["rounds_completed"] == 1
        assert get_contraction_count_for_session(session["id"]) == 1

    def test_new_rows_use_local_time_after_migration(self, data_dir):
        _create_legacy_database(data_dir / "apno.db", self.UTC_TIMESTAMP)
        init_db()

        # Insert without completed_at to exercise the rebuilt column default.
        with connection() as conn:
            conn.execute(
                "INSERT INTO practice_sessions (training_type, duration_seconds) "
                "VALUES ('free', 10.0)"
            )
            conn.commit()

        newest = get_practice_sessions(limit=1)[0]
        assert newest["completed_at"].startswith(datetime.now().date().isoformat())

    def test_drops_the_unused_scores_table(self, data_dir):
        _create_legacy_database(data_dir / "apno.db", self.UTC_TIMESTAMP)

        init_db()

        with connection() as conn:
            tables = {
                row[0]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'"
                )
            }
        assert "scores" not in tables
        assert {"practice_sessions", "contractions", "settings"} <= tables

    def test_records_the_schema_version(self, data_dir):
        _create_legacy_database(data_dir / "apno.db", self.UTC_TIMESTAMP)

        init_db()

        with connection() as conn:
            assert conn.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION

    def test_is_not_repeated_on_the_next_launch(self, data_dir):
        """Running the migration twice would shift timestamps a second time."""
        _create_legacy_database(data_dir / "apno.db", self.UTC_TIMESTAMP)

        init_db()
        init_db()

        stored = get_practice_sessions(limit=1)[0]["completed_at"]
        assert datetime.fromisoformat(stored) == self._expected_local()

    def test_foreign_keys_still_cascade_after_rebuild(self, data_dir):
        _create_legacy_database(data_dir / "apno.db", self.UTC_TIMESTAMP)
        init_db()

        session = get_practice_sessions(limit=1)[0]
        with connection() as conn:
            conn.execute("DELETE FROM practice_sessions WHERE id = ?", (session["id"],))
            conn.commit()

        assert get_contractions_for_session(session["id"]) == []

    def test_indexes_survive_the_table_rebuild(self, data_dir):
        """Renaming a table moves its indexes, so they must be recreated."""
        _create_legacy_database(data_dir / "apno.db", self.UTC_TIMESTAMP)

        init_db()

        with connection() as conn:
            indexes = {
                row[0]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'index'"
                )
            }
            leftovers = [
                row[0]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE name LIKE '%_old'"
                )
            ]

        assert "idx_practice_sessions_type_completed_at" in indexes
        assert "idx_practice_sessions_completed_at" in indexes
        assert "idx_contractions_session_id" in indexes
        assert leftovers == []

    def test_history_query_uses_the_composite_index(self, tmp_db):
        with connection() as conn:
            plan = conn.execute(
                """
                EXPLAIN QUERY PLAN
                SELECT id FROM practice_sessions WHERE training_type = 'free'
                ORDER BY completed_at DESC, id DESC LIMIT 20
                """
            ).fetchall()

        detail = " ".join(row["detail"] for row in plan)
        assert "idx_practice_sessions_type_completed_at" in detail

    def test_fresh_database_is_marked_current(self, tmp_db):
        with connection() as conn:
            assert conn.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION


class TestStreakData:
    """The heatmap builds streaks from get_training_types_by_date."""

    def _record(self, training_type, days_ago, completed=True):
        with connection() as conn:
            conn.execute(
                """
                INSERT INTO practice_sessions
                (training_type, completed_at, duration_seconds, completed)
                VALUES (?, datetime('now', 'localtime', ?), 90.0, ?)
                """,
                (training_type, f"-{days_ago} days", 1 if completed else 0),
            )
            conn.commit()

    def test_consecutive_free_training_days_are_all_present(self, tmp_db):
        for days_ago in range(4):
            self._record("free", days_ago)

        assert len(get_training_types_by_date(days=70)) == 4

    def test_a_gap_is_visible_to_the_streak_calculation(self, tmp_db):
        self._record("o2", 0)
        self._record("o2", 2)

        result = get_training_types_by_date(days=70)
        today = datetime.now().date()
        assert (today.isoformat()) in result
        assert (today - timedelta(days=1)).isoformat() not in result
        assert (today - timedelta(days=2)).isoformat() in result

    def test_window_covers_two_full_months(self, tmp_db):
        self._record("o2", 61)

        assert len(get_training_types_by_date(days=70)) == 1
        assert get_training_types_by_date(days=30) == {}


class TestV2FeaturesAndMigration:
    def test_v0_to_v2_swaps_legacy_o2_co2_types_and_settings(self, data_dir):
        import sqlite3

        from apno.utils.database import load_settings

        db_path = data_dir / "apno.db"
        _create_legacy_database(db_path, "2026-01-15 23:30:00")
        conn = sqlite3.connect(str(db_path))
        conn.execute(
            "INSERT INTO practice_sessions "
            "(training_type, duration_seconds, completed) VALUES ('o2', 600.0, 1)"
        )
        conn.execute(
            "INSERT INTO practice_sessions "
            "(training_type, duration_seconds, completed) VALUES ('co2', 700.0, 1)"
        )
        conn.executemany(
            "INSERT INTO settings (key, value) VALUES (?, ?)",
            [
                ("o2_hold_time", "75"),
                ("o2_rounds", "8"),
                ("co2_initial_hold", "40"),
                ("co2_rounds", "6"),
            ],
        )
        conn.commit()
        conn.close()

        init_db()

        by_dur = {
            s["duration_seconds"]: s["training_type"]
            for s in get_practice_sessions(limit=10)
        }
        assert by_dur[600.0] == "co2"
        assert by_dur[700.0] == "o2"
        assert by_dur[95.0] == "free"

        settings = load_settings()
        assert settings["co2_hold_time"] == "75"
        assert settings["co2_rounds"] == "8"
        assert settings["o2_initial_hold"] == "40"
        assert settings["o2_rounds"] == "6"
        assert "o2_hold_time" not in settings
        assert "co2_initial_hold" not in settings

    def test_notes_rating_and_delete_cascade(self, tmp_db):
        from apno.utils.database import (
            delete_practice_session,
            get_session_by_id,
            save_contractions,
            save_practice_session,
            update_session_metadata,
        )

        sid = save_practice_session(training_type="free", duration_seconds=120.0)
        save_contractions(sid, [(70.0, 1), (95.0, 1)])
        assert update_session_metadata(sid, notes="Very calm", rating=5) is True

        session = get_session_by_id(sid)
        assert session is not None
        assert session["notes"] == "Very calm"
        assert session["rating"] == 5

        assert delete_practice_session(sid) is True
        assert get_session_by_id(sid) is None
        assert get_contractions_for_session(sid) == []

    def test_chunked_in_queries_handle_large_id_lists(self, tmp_db):
        from apno.utils.database import (
            get_contraction_counts,
            get_contractions_by_session,
            save_contraction,
            save_practice_session,
        )

        sid = save_practice_session(training_type="free", duration_seconds=90.0)
        save_contraction(sid, 50.0)
        big_ids = [sid] + list(range(10000, 11200))

        counts = get_contraction_counts(big_ids)
        grouped = get_contractions_by_session(big_ids)
        assert counts == {sid: 1}
        assert len(grouped[sid]) == 1

    def test_custom_tables_crud(self, tmp_db):
        from apno.utils.database import (
            delete_custom_table,
            get_custom_tables,
            save_custom_table,
        )

        tid = save_custom_table(
            "Ramp", [{"breathe": 60, "hold": 45}, {"breathe": 60, "hold": 60}]
        )
        tables = get_custom_tables()
        assert len(tables) == 1
        assert tables[0]["name"] == "Ramp"

        save_custom_table(
            "Ramp v2",
            [{"breathe": 45, "hold": 60}],
            description="Updated",
            table_id=tid,
        )
        tables = get_custom_tables()
        assert tables[0]["name"] == "Ramp v2"
        assert tables[0]["description"] == "Updated"

        assert delete_custom_table(tid) is True
        assert get_custom_tables() == []

    def test_stats_summary_and_free_progression(self, tmp_db):
        from apno.utils.database import (
            get_free_progression,
            get_stats_summary,
            save_contraction,
            save_practice_session,
        )

        sid = save_practice_session(training_type="free", duration_seconds=140.0)
        save_contraction(sid, 90.0)
        save_practice_session(
            training_type="co2",
            duration_seconds=800.0,
            rounds_completed=8,
            parameters={"hold_time": 75, "total_rounds": 8},
        )
        save_practice_session(
            training_type="o2",
            duration_seconds=900.0,
            rounds_completed=6,
            parameters={
                "initial_hold_time": 40,
                "hold_increment": 15,
                "total_rounds": 6,
            },
        )

        stats = get_stats_summary()
        assert stats["best_free"] == 140.0
        assert stats["best_co2_hold"] == 75
        assert stats["best_o2_peak"] == 115
        assert stats["total_sessions"] == 3
        assert stats["current_streak"] >= 1

        prog = get_free_progression()
        assert len(prog) == 1
        assert prog[0]["easy_phase"] == 90.0
        assert prog[0]["struggle_phase"] == 50.0
