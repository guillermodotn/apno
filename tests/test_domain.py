"""Unit tests for pure-Python freediving training domain logic."""

from datetime import date

import pytest

from apno.domain.training import (
    BUILTIN_CUSTOM_PRESETS,
    build_co2_schedule,
    build_o2_schedule,
    calculate_streaks,
    compute_contraction_phases,
    compute_progression_hint,
    format_duration_human,
    format_mmss,
    generate_co2_params,
    generate_o2_params,
    summarize_schedule,
)


class TestAutoConfigureSafety:
    @pytest.mark.parametrize("pb", [45, 90, 120, 180, 240, 360, 480])
    @pytest.mark.parametrize("tier", ["easy", "classic", "hard"])
    def test_o2_table_never_exceeds_80_percent_pb(self, pb, tier):
        params = generate_o2_params(pb, difficulty=tier)
        schedule = build_o2_schedule(
            initial_hold=params["o2_initial_hold"],
            hold_increment=params["o2_hold_increment"],
            breathe_time=params["o2_breathe_time"],
            rounds=params["o2_rounds"],
        )
        peak = max(r["hold"] for r in schedule)
        assert peak <= pb * 0.80 + 0.01 or peak == 15
        assert schedule[0]["hold"] <= peak

    @pytest.mark.parametrize("pb", [60, 120, 180, 300])
    def test_co2_difficulty_tiers_increase_load(self, pb):
        easy = generate_co2_params(pb, "easy")
        classic = generate_co2_params(pb, "classic")
        hard = generate_co2_params(pb, "hard")
        assert (
            easy["co2_hold_time"] <= classic["co2_hold_time"] <= hard["co2_hold_time"]
        )
        assert easy["co2_rounds"] <= classic["co2_rounds"]


class TestSchedules:
    def test_co2_schedule_floors_breathe_at_15s(self):
        sched = build_co2_schedule(60, 60, 15, 8)
        assert len(sched) == 8
        assert [r["breathe"] for r in sched] == [60, 45, 30, 15, 15, 15, 15, 15]
        assert all(r["hold"] == 60 for r in sched)

    def test_o2_schedule_increases_hold_each_round(self):
        sched = build_o2_schedule(30, 15, 120, 5)
        assert [r["hold"] for r in sched] == [30, 45, 60, 75, 90]
        assert all(r["breathe"] == 120 for r in sched)

    def test_builtin_presets_summarize_cleanly(self):
        for preset in BUILTIN_CUSTOM_PRESETS:
            summary = summarize_schedule(preset["rounds"])
            assert summary["total_rounds"] >= 4
            assert summary["total_apnea_seconds"] > 0
            assert summary["total_seconds"] > summary["total_apnea_seconds"]


class TestStreaksAndPhases:
    def test_streak_from_yesterday_stays_alive(self):
        today = date(2026, 5, 10)
        curr, longest = calculate_streaks(
            ["2026-05-07", "2026-05-08", "2026-05-09"], today=today
        )
        assert curr == 3
        assert longest == 3

    def test_gap_breaks_current_but_keeps_longest(self):
        today = date(2026, 5, 10)
        dates = [
            "2026-05-01",
            "2026-05-02",
            "2026-05-03",
            "2026-05-04",
            "2026-05-05",
            "2026-05-10",
        ]
        curr, longest = calculate_streaks(dates, today=today)
        assert curr == 1
        assert longest == 5

    def test_contraction_phases_split_easy_and_struggle(self):
        phases = compute_contraction_phases(150.0, [95.0, 115.0, 135.0])
        assert phases["easy_phase"] == 95.0
        assert phases["struggle_phase"] == 55.0
        assert phases["first_contraction"] == 95.0
        assert phases["avg_interval"] == 20.0
        assert phases["count"] == 3

    def test_no_contractions_means_all_easy_phase(self):
        phases = compute_contraction_phases(120.0, [])
        assert phases["easy_phase"] == 120.0
        assert phases["struggle_phase"] == 0.0
        assert phases["first_contraction"] is None

    def test_progression_hint_triggers_after_three_identical_co2_tables(self):
        sessions = [
            {"training_type": "co2", "completed": 1, "parameters": {"hold_time": 60}}
            for _ in range(3)
        ]
        hint = compute_progression_hint(sessions)
        assert hint is not None
        assert "1:00" in hint

    def test_formatting_helpers(self):
        assert format_mmss(125) == "2:05"
        assert format_mmss(None) == "--:--"
        assert format_duration_human(45) == "45s"
        assert format_duration_human(125) == "2m 5s"
        assert format_duration_human(3720) == "1h 2m"


class TestPolishHelpers:
    def test_heatmap_groups_wonka_with_co2_and_preserves_multi_family_days(self):
        from apno.widgets.monthly_heatmap import resolve_heatmap_families

        assert resolve_heatmap_families({"wonka"}) == ["co2"]
        assert resolve_heatmap_families({"co2", "wonka"}) == ["co2"]
        assert resolve_heatmap_families({"co2", "o2", "free"}) == ["co2", "o2", "free"]
        assert resolve_heatmap_families({"wonka", "o2", "free", "nc"}) == [
            "co2",
            "o2",
            "free",
            "other",
        ]

    def test_rolling_average_trend_line(self):
        from apno.widgets.charts import compute_rolling_average

        assert compute_rolling_average([]) == []
        assert compute_rolling_average([60.0, 90.0, 120.0, 150.0], window=3) == [
            60.0,
            75.0,
            90.0,
            120.0,
        ]

    def test_onboarding_pb_parser(self):
        from apno.screens.onboarding_screen import parse_pb_text

        assert parse_pb_text("") == 0
        assert parse_pb_text("invalid") == 0
        assert parse_pb_text("2:30") == 150
        assert parse_pb_text("180") == 180
        assert parse_pb_text("5") == 20
        assert parse_pb_text("999") == 600
