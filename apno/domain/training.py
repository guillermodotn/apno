"""Freediving training domain logic, table builders, and analytics.

Kept free of Kivy imports so every calculation is fast and unit-testable.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date, timedelta
from typing import Any

# Canonical training type metadata (matches freediving terminology).
TRAINING_TYPES: dict[str, dict[str, Any]] = {
    "free": {
        "name": "Free Hold",
        "short_name": "Free",
        "icon": "timer-outline",
        "color": [0.47, 0.38, 0.85, 1.0],
        "description": "Static hold timer with contraction tracking and Blind Mode.",
    },
    "co2": {
        "name": "CO2 Table",
        "short_name": "CO2",
        "icon": "weather-windy",
        "color": [0.95, 0.63, 0.16, 1.0],
        "description": "Fixed hold, decreasing rest. Builds CO2 tolerance.",
    },
    "o2": {
        "name": "O2 Table",
        "short_name": "O2",
        "icon": "lungs",
        "color": [0.22, 0.49, 0.88, 1.0],
        "description": "Increasing hold, fixed rest. Trains low-O2 adaptation.",
    },
    "wonka": {
        "name": "Wonka Table",
        "short_name": "Wonka",
        "icon": "flash",
        "color": [0.89, 0.37, 0.28, 1.0],
        "description": "Hold past first contraction + short rest. Advanced CO2.",
    },
    "nc": {
        "name": "No-Contraction",
        "short_name": "NC",
        "icon": "pulse",
        "color": [0.13, 0.66, 0.62, 1.0],
        "description": "End each hold at first urge. Builds relaxed comfort.",
    },
    "custom": {
        "name": "Custom Table",
        "short_name": "Custom",
        "icon": "playlist-edit",
        "color": [0.30, 0.56, 0.72, 1.0],
        "description": "Presets (Warm-Up, Box, Pyramid) and your own tables.",
    },
}

DIFFICULTY_TIERS = ("easy", "classic", "hard")

MIN_BREATHE_SECONDS = 15
MIN_HOLD_SECONDS = 15
MAX_HOLD_SECONDS = 480  # 8 minutes (supports advanced static divers)
MAX_BREATHE_SECONDS = 300
MIN_SAVEABLE_HOLD_SECONDS = 3.0

# Built-in custom table presets (breathe, hold in seconds per round).
BUILTIN_CUSTOM_PRESETS: list[dict[str, Any]] = [
    {
        "id": "preset_warmup",
        "name": "Warm-Up Table",
        "description": "4 gentle progressive holds to trigger the dive reflex.",
        "builtin": True,
        "rounds": [
            {"breathe": 90, "hold": 30},
            {"breathe": 90, "hold": 45},
            {"breathe": 90, "hold": 60},
            {"breathe": 90, "hold": 60},
        ],
    },
    {
        "id": "preset_box",
        "name": "Box / Square Table",
        "description": "6 equal 1:00 breathe / 1:00 hold rounds for steady rhythm.",
        "builtin": True,
        "rounds": [{"breathe": 60, "hold": 60} for _ in range(6)],
    },
    {
        "id": "preset_pyramid",
        "name": "Pyramid Table",
        "description": "Builds up to a peak hold then tapers back down.",
        "builtin": True,
        "rounds": [
            {"breathe": 90, "hold": 30},
            {"breathe": 90, "hold": 45},
            {"breathe": 90, "hold": 60},
            {"breathe": 90, "hold": 75},
            {"breathe": 90, "hold": 60},
            {"breathe": 90, "hold": 45},
            {"breathe": 90, "hold": 30},
        ],
    },
    {
        "id": "preset_one_breath",
        "name": "One-Breath CO2",
        "description": "8 short holds separated by rapid 15s single-breath rests.",
        "builtin": True,
        "rounds": [{"breathe": 15, "hold": 45} for _ in range(8)],
    },
]


def get_training_info(training_type: str) -> dict[str, Any]:
    """Return display metadata for a training type, with a safe fallback."""
    if training_type in TRAINING_TYPES:
        return TRAINING_TYPES[training_type]
    return {
        "name": training_type.replace("_", " ").title() or "Training",
        "short_name": training_type.title() or "Other",
        "icon": "timer-outline",
        "color": [0.5, 0.5, 0.5, 1.0],
        "description": "",
    }


def round_to_5(seconds: float, minimum: int = 5) -> int:
    """Round seconds to the nearest 5s, enforcing a minimum."""
    return max(minimum, int(round(seconds / 5.0) * 5))


def floor_to_5(seconds: float, minimum: int = 5) -> int:
    """Floor seconds to a multiple of 5s (used to enforce safety caps)."""
    return max(minimum, int(seconds // 5) * 5)


def format_mmss(seconds: float | None) -> str:
    """Format seconds as M:SS (or MM:SS when >= 10 minutes)."""
    if seconds is None:
        return "--:--"
    total = max(0, int(seconds))
    mins, secs = divmod(total, 60)
    return f"{mins}:{secs:02d}"


def format_clock(seconds: float | None) -> str:
    """Format seconds as zero-padded MM:SS for large timer displays."""
    if seconds is None:
        return "--:--"
    total = max(0, int(seconds))
    mins, secs = divmod(total, 60)
    return f"{mins:02d}:{secs:02d}"


def format_duration_human(seconds: float | None) -> str:
    """Format duration cleanly for cards and summaries (e.g. '12m 30s', '1h 15m')."""
    if seconds is None or seconds <= 0:
        return "0s"
    total = int(seconds)
    hours, rem = divmod(total, 3600)
    mins, secs = divmod(rem, 60)
    if hours > 0:
        return f"{hours}h {mins}m" if mins else f"{hours}h"
    if mins > 0:
        return f"{mins}m {secs}s" if secs else f"{mins}m"
    return f"{secs}s"


def generate_co2_params(
    pb_seconds: float, difficulty: str = "classic"
) -> dict[str, int]:
    """Generate safe CO2 table parameters from a personal best hold.

    CO2 tables use a constant sub-maximal hold with shrinking recovery periods:
    - easy:    45% PB, 6 rounds, 120s -> 45s (-15s)
    - classic: 50% PB, 8 rounds, 120s -> 15s (-15s)
    - hard:    60% PB, 8 rounds, 120s -> 15s (-15s)
    """
    tier = difficulty if difficulty in DIFFICULTY_TIERS else "classic"
    factors = {
        "easy": (0.45, 6, 120, 15),
        "classic": (0.50, 8, 120, 15),
        "hard": (0.60, 8, 120, 15),
    }
    pct, rounds, initial_breathe, decrement = factors[tier]
    hold_time = min(MAX_HOLD_SECONDS, round_to_5(pb_seconds * pct, MIN_HOLD_SECONDS))
    return {
        "co2_hold_time": hold_time,
        "co2_initial_breathe": initial_breathe,
        "co2_breathe_decrement": decrement,
        "co2_rounds": rounds,
    }


def generate_o2_params(
    pb_seconds: float, difficulty: str = "classic"
) -> dict[str, int]:
    """Generate safe O2 table parameters from a personal best hold.

    O2 tables use fixed recovery with increasing holds and NEVER exceed 80% PB
    on the final round:
    - easy:    35% -> 70% PB over 6 rounds, 120s breathe
    - classic: 40% -> 80% PB over 8 rounds, 120s breathe
    - hard:    45% -> 80% PB over 8 rounds, 90s breathe
    """
    tier = difficulty if difficulty in DIFFICULTY_TIERS else "classic"
    specs = {
        "easy": (0.35, 0.70, 6, 120),
        "classic": (0.40, 0.80, 8, 120),
        "hard": (0.45, 0.80, 8, 90),
    }
    start_pct, peak_pct, rounds, breathe_time = specs[tier]
    hard_cap = min(MAX_HOLD_SECONDS, floor_to_5(pb_seconds * 0.80, MIN_HOLD_SECONDS))
    peak_target = min(hard_cap, floor_to_5(pb_seconds * peak_pct, MIN_HOLD_SECONDS))
    initial = min(peak_target, round_to_5(pb_seconds * start_pct, MIN_HOLD_SECONDS))

    steps = max(1, rounds - 1)
    raw_inc = max(0.0, (peak_target - initial) / steps)
    increment = floor_to_5(raw_inc, minimum=5) if peak_target > initial else 5

    # Ensure final hold stays <= 80% PB even for beginners with short PBs.
    while initial + steps * increment > hard_cap and increment > 5:
        increment -= 5
    while initial + steps * increment > hard_cap and initial > MIN_HOLD_SECONDS:
        initial = max(MIN_HOLD_SECONDS, initial - 5)
    while initial + (rounds - 1) * increment > hard_cap and rounds > 4:
        rounds -= 1
    if initial + (rounds - 1) * increment > hard_cap:
        increment = max(0, floor_to_5((hard_cap - initial) / max(1, rounds - 1), 0))

    return {
        "o2_initial_hold": initial,
        "o2_hold_increment": increment,
        "o2_breathe_time": breathe_time,
        "o2_rounds": rounds,
    }


def build_co2_schedule(
    hold_time: int,
    initial_breathe: int,
    breathe_decrement: int,
    rounds: int,
) -> list[dict[str, int]]:
    """Build the round-by-round schedule for a CO2 table."""
    schedule: list[dict[str, int]] = []
    for i in range(max(1, int(rounds))):
        breathe = max(
            MIN_BREATHE_SECONDS,
            int(initial_breathe) - i * int(breathe_decrement),
        )
        schedule.append(
            {
                "round": i + 1,
                "breathe": breathe,
                "hold": max(MIN_HOLD_SECONDS, int(hold_time)),
            }
        )
    return schedule


def build_o2_schedule(
    initial_hold: int,
    hold_increment: int,
    breathe_time: int,
    rounds: int,
) -> list[dict[str, int]]:
    """Build the round-by-round schedule for an O2 table."""
    schedule: list[dict[str, int]] = []
    for i in range(max(1, int(rounds))):
        hold = min(
            MAX_HOLD_SECONDS,
            max(MIN_HOLD_SECONDS, int(initial_hold) + i * int(hold_increment)),
        )
        schedule.append(
            {
                "round": i + 1,
                "breathe": max(MIN_BREATHE_SECONDS, int(breathe_time)),
                "hold": hold,
            }
        )
    return schedule


def normalize_custom_rounds(rounds: list[dict[str, Any]]) -> list[dict[str, int]]:
    """Normalize a custom table's round list to valid integer durations."""
    normalized: list[dict[str, int]] = []
    for i, item in enumerate(rounds):
        breathe = max(5, min(MAX_BREATHE_SECONDS, int(item.get("breathe", 60))))
        hold = max(5, min(MAX_HOLD_SECONDS, int(item.get("hold", 60))))
        normalized.append({"round": i + 1, "breathe": breathe, "hold": hold})
    return normalized


def summarize_schedule(rounds: list[dict[str, int]]) -> dict[str, int]:
    """Compute aggregate totals for a list of {breathe, hold} rounds."""
    if not rounds:
        return {
            "total_rounds": 0,
            "total_seconds": 0,
            "total_apnea_seconds": 0,
            "total_breathe_seconds": 0,
            "max_hold": 0,
        }
    total_apnea = sum(int(r["hold"]) for r in rounds)
    total_breathe = sum(int(r["breathe"]) for r in rounds)
    return {
        "total_rounds": len(rounds),
        "total_seconds": total_apnea + total_breathe,
        "total_apnea_seconds": total_apnea,
        "total_breathe_seconds": total_breathe,
        "max_hold": max(int(r["hold"]) for r in rounds),
    }


def calculate_streaks(
    practice_dates: Iterable[str],
    today: date | None = None,
) -> tuple[int, int]:
    """Calculate (current_streak, longest_streak) from ISO YYYY-MM-DD strings.

    Uses the streak-from-yesterday rule: not having trained yet today does not
    break an active streak that ran through yesterday.
    """
    parsed: set[date] = set()
    for raw in practice_dates:
        try:
            parsed.add(date.fromisoformat(raw[:10]))
        except (TypeError, ValueError):
            continue

    if not parsed:
        return 0, 0

    ref_today = today or date.today()

    # Current streak: start at today if practiced today, else yesterday.
    check = ref_today if ref_today in parsed else ref_today - timedelta(days=1)
    current = 0
    while check in parsed:
        current += 1
        check -= timedelta(days=1)

    # Longest streak across all history.
    ordered = sorted(parsed)
    longest = 1
    run = 1
    for prev, curr in zip(ordered, ordered[1:], strict=False):
        if (curr - prev).days == 1:
            run += 1
            if run > longest:
                longest = run
        else:
            run = 1

    return current, max(longest, current)


def compute_contraction_phases(
    hold_duration: float,
    contraction_times: Iterable[float],
) -> dict[str, float | int | None]:
    """Split a hold into Easy Phase (pre-contraction) and Struggle Phase.

    Returns easy_phase, struggle_phase, first_contraction, avg_interval, count.
    """
    duration = max(0.0, float(hold_duration or 0.0))
    times = sorted(max(0.0, min(duration, float(t))) for t in contraction_times)
    count = len(times)
    if count == 0:
        return {
            "easy_phase": duration,
            "struggle_phase": 0.0,
            "first_contraction": None,
            "avg_interval": None,
            "count": 0,
        }

    first = times[0]
    struggle = max(0.0, duration - first)
    avg_interval = (times[-1] - first) / (count - 1) if count > 1 else None
    return {
        "easy_phase": first,
        "struggle_phase": struggle,
        "first_contraction": first,
        "avg_interval": avg_interval,
        "count": count,
    }


def compute_progression_hint(recent_sessions: list[dict[str, Any]]) -> str | None:
    """Return a gentle progression suggestion if the diver is ready to level up.

    Looks for 3 consecutive completed CO2 or O2 table sessions using the same
    parameters and suggests a small, safe step forward.
    """
    for ttype in ("co2", "o2"):
        matching = [
            s
            for s in recent_sessions
            if s.get("training_type") == ttype and s.get("completed")
        ][:3]
        if len(matching) < 3:
            continue

        params_list = [s.get("parameters") or {} for s in matching]
        if ttype == "co2":
            holds = {p.get("hold_time") for p in params_list}
            if len(holds) == 1 and next(iter(holds)):
                h = int(next(iter(holds)))
                return (
                    f"You completed 3 CO2 tables at {format_mmss(h)} holds. "
                    "Consider +5s hold or trying Hard difficulty."
                )
        else:
            initials = {p.get("initial_hold_time") for p in params_list}
            incs = {p.get("hold_increment") for p in params_list}
            if len(initials) == 1 and len(incs) == 1 and next(iter(initials)):
                return (
                    "You completed 3 O2 tables in a row at this level. "
                    "Retest your Free PB or bump your starting hold by +5s."
                )

    return None


# Heatmap physiological families: Wonka is an advanced CO2 table, so it shares
# CO2's amber family in the 4-chip heatmap while remaining distinct in History.
HEATMAP_FAMILY: dict[str, str] = {
    "co2": "co2",
    "wonka": "co2",
    "o2": "o2",
    "free": "free",
    "nc": "other",
    "custom": "other",
}

HEATMAP_FAMILY_ORDER = ("co2", "o2", "free", "other")


def resolve_heatmap_families(training_types: set[str]) -> list[str]:
    """Map a day's training types into ordered, deduplicated heatmap families."""
    families = {HEATMAP_FAMILY.get(t, "other") for t in training_types}
    return [f for f in HEATMAP_FAMILY_ORDER if f in families]


def compute_rolling_average(values: list[float], window: int = 3) -> list[float]:
    """Compute a trailing rolling average for trend-line rendering."""
    if not values:
        return []
    w = max(1, int(window))
    result: list[float] = []
    for i in range(len(values)):
        start = max(0, i - w + 1)
        slice_vals = values[start : i + 1]
        result.append(sum(slice_vals) / len(slice_vals))
    return result


def parse_pb_text(raw: str) -> int:
    """Parse 'M:SS' or seconds text into clamped seconds, or 0 if blank/invalid."""
    text = (raw or "").strip()
    if not text:
        return 0
    try:
        if ":" in text:
            mins, secs = text.split(":", 1)
            total = int(mins) * 60 + int(secs)
        else:
            total = int(float(text))
    except ValueError:
        return 0
    return max(20, min(600, total))
