#!/usr/bin/env python3
"""Populate the database with realistic v2 sample training sessions.

Usage:
    uv run --env-file .env.development python scripts/seed_database.py
    uv run --env-file .env.development python scripts/seed_database.py --days 60
    uv run --env-file .env.development python scripts/seed_database.py --clear
"""

import argparse
import json
import os
import random
import sys
from datetime import datetime, timedelta
from pathlib import Path

os.environ["KIVY_NO_ARGS"] = "1"

PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from apno.utils.database import get_connection, init_db, save_settings  # noqa: E402


def seed_database(days: int = 30, seed: int = 42, clear: bool = False):
    """Insert sample v2 training sessions across Free, CO2, O2, Wonka, and NC."""
    init_db()
    conn = get_connection()

    if clear:
        conn.execute("DELETE FROM practice_sessions")
        conn.execute("DELETE FROM contractions")
        conn.commit()

    random.seed(seed)
    today = datetime.now()

    num_training_days = int(days * 2 / 3)
    training_days = sorted(
        random.sample(range(1, days + 1), min(num_training_days, days)),
        reverse=True,
    )

    sample_notes = [
        None,
        None,
        "Morning empty stomach, very relaxed.",
        "Felt calm through the first contraction.",
        "Slightly tense shoulders on round 6, focused on softening jaw.",
        "Great breathe-up beforehand — easy phase felt longer.",
    ]

    sessions = []
    # Mild upward progression over time so charts look realistic.
    for idx_day, days_ago in enumerate(training_days):
        day = today - timedelta(days=days_ago)
        progress_bonus = int((idx_day / max(1, len(training_days))) * 35)

        day_types = random.choice(
            [
                ["co2"],
                ["o2"],
                ["co2", "free"],
                ["o2", "free"],
                ["wonka"],
                ["nc", "free"],
                ["co2", "o2"],
                ["co2", "o2", "free"],
                ["wonka", "free", "nc"],
                ["co2", "o2", "free", "nc"],
            ]
        )

        for i, training_type in enumerate(day_types):
            hour = random.choice([7, 8, 9, 17, 18, 19])
            minute = random.randint(0, 45)
            ts = day.replace(hour=min(23, hour + i), minute=minute, second=0)
            completed_at = ts.strftime("%Y-%m-%d %H:%M:%S")
            note = random.choice(sample_notes)
            rating = random.choice([None, 3, 4, 4, 5])

            if training_type == "free":
                hold_time = random.randint(75, 115) + progress_bonus
                contraction_count = random.randint(1, 5)
                first_c = hold_time * random.uniform(0.52, 0.72)
                contraction_times = sorted(
                    [first_c]
                    + [
                        random.uniform(first_c + 2, hold_time - 2)
                        for _ in range(contraction_count - 1)
                    ]
                )
                sessions.append(
                    (
                        "free",
                        float(hold_time),
                        1,
                        json.dumps(
                            {
                                "hold_time": hold_time,
                                "total_apnea_seconds": hold_time,
                                "contraction_count": contraction_count,
                            }
                        ),
                        1,
                        completed_at,
                        note,
                        rating,
                        None,
                        [(round(t, 1), 1) for t in contraction_times],
                    )
                )
            elif training_type == "co2":
                hold = random.randint(55, 75) + (progress_bonus // 3)
                total = hold * 8 + sum(max(15, 120 - r * 15) for r in range(8))
                sessions.append(
                    (
                        "co2",
                        float(total),
                        8,
                        json.dumps(
                            {
                                "total_rounds": 8,
                                "hold_time": hold,
                                "initial_breathe_time": 120,
                                "breathe_decrement": 15,
                                "total_apnea_seconds": hold * 8,
                            }
                        ),
                        1,
                        completed_at,
                        note,
                        rating,
                        "CO2 Table",
                        [],
                    )
                )
            elif training_type == "o2":
                init_h = 40 + (progress_bonus // 4)
                inc = 10
                total_apnea = sum(init_h + r * inc for r in range(8))
                total = total_apnea + 120 * 8
                sessions.append(
                    (
                        "o2",
                        float(total),
                        8,
                        json.dumps(
                            {
                                "total_rounds": 8,
                                "initial_hold_time": init_h,
                                "hold_increment": inc,
                                "breathe_time": 120,
                                "total_apnea_seconds": total_apnea,
                            }
                        ),
                        1,
                        completed_at,
                        note,
                        rating,
                        "O2 Table",
                        [],
                    )
                )
            elif training_type == "wonka":
                holds = [round(random.uniform(75, 105), 1) for _ in range(6)]
                sessions.append(
                    (
                        "wonka",
                        float(sum(holds) + 15 * 5),
                        6,
                        json.dumps(
                            {
                                "total_rounds": 6,
                                "extra_hold_seconds": 30,
                                "rest_seconds": 15,
                                "round_holds": holds,
                                "total_apnea_seconds": sum(holds),
                            }
                        ),
                        1,
                        completed_at,
                        note,
                        rating,
                        "Wonka Table",
                        [(round(h - 30, 1), r + 1) for r, h in enumerate(holds)],
                    )
                )
            else:  # nc
                holds = [round(random.uniform(55, 85), 1) for _ in range(8)]
                sessions.append(
                    (
                        "nc",
                        float(sum(holds) + 60 * 7),
                        8,
                        json.dumps(
                            {
                                "total_rounds": 8,
                                "rest_seconds": 60,
                                "round_holds": holds,
                                "total_apnea_seconds": sum(holds),
                            }
                        ),
                        1,
                        completed_at,
                        note,
                        rating,
                        "No-Contraction",
                        [(h, r + 1) for r, h in enumerate(holds)],
                    )
                )

    # Add sessions for today so heatmap & streak light up immediately.
    today_ts = today.replace(hour=8, minute=30, second=0).strftime("%Y-%m-%d %H:%M:%S")
    sessions.append(
        (
            "co2",
            1020.0,
            8,
            json.dumps(
                {
                    "total_rounds": 8,
                    "hold_time": 65,
                    "initial_breathe_time": 120,
                    "breathe_decrement": 15,
                    "total_apnea_seconds": 520,
                }
            ),
            1,
            today_ts,
            "Solid morning CO2 table.",
            5,
            "CO2 Table",
            [],
        )
    )

    try:
        contraction_count = 0
        for row in sessions:
            c_pairs = row[9]
            cursor = conn.execute(
                """
                INSERT INTO practice_sessions
                (training_type, duration_seconds, rounds_completed,
                 parameters, completed, completed_at, notes, rating, table_name)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                row[:9],
            )
            if c_pairs:
                sid = cursor.lastrowid
                conn.executemany(
                    """
                    INSERT INTO contractions
                    (session_id, seconds_into_hold, round_number)
                    VALUES (?, ?, ?)
                    """,
                    [(sid, sec, rnd) for sec, rnd in c_pairs],
                )
                contraction_count += len(c_pairs)

        conn.commit()
        save_settings({"onboarding_done": "True"}, conn=conn)
        print(
            f"Inserted {len(sessions)} sessions "
            f"and {contraction_count} contractions over {days} days"
        )
    finally:
        conn.close()


def main():
    parser = argparse.ArgumentParser(
        description="Populate the Apno database with sample training data"
    )
    parser.add_argument("--days", type=int, default=30)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--clear", action="store_true")
    args = parser.parse_args()
    seed_database(days=args.days, seed=args.seed, clear=args.clear)


if __name__ == "__main__":
    main()
