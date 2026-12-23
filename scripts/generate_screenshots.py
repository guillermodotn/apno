#!/usr/bin/env python3
"""Generate store listing screenshots by rendering the actual Kivy app."""

import argparse
import os
import subprocess
import sys
from pathlib import Path

os.environ.setdefault("KIVY_LOG_MODE", "PYTHON")
os.environ.setdefault("KIVY_NO_ARGS", "1")
os.environ.setdefault("KIVY_LOG_LEVEL", "warning")
os.environ.setdefault("APNO_SKIP_ONBOARDING", "1")

SCRIPT_DIR = Path(__file__).parent
PROJECT_ROOT = SCRIPT_DIR.parent


def main():
    parser = argparse.ArgumentParser(
        description="Generate Apno store listing screenshots"
    )
    parser.add_argument(
        "--device",
        choices=["phone", "tablet", "all"],
        default="all",
        help="Device to generate screenshots for (default: all)",
    )
    parser.add_argument(
        "--_run-device",
        dest="run_device",
        help=argparse.SUPPRESS,
    )
    args = parser.parse_args()

    if args.run_device:
        parts = args.run_device.split(",")
        name, w, h, density = parts[0], int(parts[1]), int(parts[2]), parts[3]
        output_dir = PROJECT_ROOT / "screenshots" / name
        _generate_device(name, w, h, density, output_dir)
        return 0

    from seed_database import seed_database

    seed_database(days=45, clear=True)

    devices = {
        "phone": [("phone", 1080, 1920, "3")],
        "tablet": [("tablet", 1920, 2560, "2")],
        "all": [("phone", 1080, 1920, "3"), ("tablet", 1920, 2560, "2")],
    }

    base_dir = PROJECT_ROOT / "screenshots"
    for device_name, width, height, density in devices[args.device]:
        print(f"\nGenerating screenshots for {device_name} ({width}x{height})")
        env = os.environ.copy()
        env["KIVY_LOG_MODE"] = "PYTHON"
        env["KIVY_NO_ARGS"] = "1"
        env["KIVY_LOG_LEVEL"] = "warning"
        env["APNO_SKIP_ONBOARDING"] = "1"
        env["KIVY_METRICS_DENSITY"] = density
        env["KIVY_DPI"] = str(int(density) * 160)

        result = subprocess.run(
            [
                sys.executable,
                __file__,
                "--_run-device",
                f"{device_name},{width},{height},{density}",
            ],
            env=env,
            cwd=str(PROJECT_ROOT),
        )
        if result.returncode != 0:
            print(f"  ERROR: Failed for {device_name}")
            return 1
        print(f"  Saved to: {base_dir / device_name}")

    return 0


def _capture(window, filepath):
    actual = window.screenshot(name=filepath)
    if actual and actual != filepath:
        actual_path = Path(actual)
        target_path = Path(filepath)
        if actual_path.exists():
            if target_path.exists():
                target_path.unlink()
            actual_path.rename(target_path)


def _generate_device(device_name, width, height, density, output_dir):
    from kivy.config import Config

    Config.set("graphics", "width", str(width))
    Config.set("graphics", "height", str(height))
    Config.set("graphics", "resizable", "0")

    from kivy.animation import Animation
    from kivy.base import EventLoop
    from kivy.clock import Clock
    from kivy.core.window import Window

    Window.size = (width, height)

    sys.path.insert(0, str(PROJECT_ROOT))
    from apno.app import Apno
    from apno.theme import theme

    app = Apno()
    app._run_prepare()

    Window.size = (width, height)
    sm = app.root.ids.screen_manager
    sm.transition.duration = 0

    def tick(n=10):
        for _ in range(n):
            EventLoop.idle()
            Clock.tick()
            Animation.cancel_all(sm)

    tick(20)
    output_dir.mkdir(parents=True, exist_ok=True)
    for f in output_dir.glob("*.png"):
        f.unlink()

    def take(filename, screen_name, title, setup_fn=None):
        app.change_screen(screen_name, title)
        tick(15)
        if setup_fn:
            setup_fn(sm.get_screen(screen_name))
            tick(15)
        _capture(Window, str(output_dir / filename))
        print(f"  {filename}")

    theme.set_mode("light")
    take("home_1.png", "home", "Apno")
    take("co2_1.png", "co2_table", "CO2 Table", _setup_co2_running)
    sm.get_screen("co2_table").reset_training(save_incomplete=False)
    take("o2_1.png", "o2_table", "O2 Table", _setup_o2_running)
    sm.get_screen("o2_table").reset_training(save_incomplete=False)
    take("free_1.png", "free_screen", "Free Hold", _setup_free_running)
    sm.get_screen("free_screen").reset_session()
    take("stats_1.png", "stats_screen", "Progress")
    take("history_1.png", "history_screen", "History")

    # Night Dive dark mode showcase
    theme.set_mode("dark")
    tick(10)
    take("home_dark.png", "home", "Apno")
    take("free_dark.png", "free_screen", "Free Hold", _setup_free_running)
    sm.get_screen("free_screen").reset_session()

    app.stop()


def _setup_co2_running(screen):
    screen.current_round = 5
    screen.phase = "hold"
    screen.phase_text = "Hold"
    screen.phase_color = [0.95, 0.63, 0.16, 1.0]
    screen.time_text = "00:42"
    screen.display_time_text = "00:42"
    screen.up_next_text = "Up next: Breathe 0:45"
    screen.instruction_text = "Stay relaxed — tap the circle on contractions"
    screen.is_running = True
    pc = screen.ids.progress_circle
    pc.progress_color = [0.95, 0.63, 0.16, 1.0]
    pc.set_progress(55, duration=0)


def _setup_o2_running(screen):
    screen.current_round = 4
    screen.phase = "hold"
    screen.phase_text = "Hold"
    screen.phase_color = [0.22, 0.49, 0.88, 1.0]
    screen.time_text = "01:12"
    screen.display_time_text = "01:12"
    screen.up_next_text = "Up next: Breathe 2:00"
    screen.instruction_text = "Stay relaxed — tap the circle on contractions"
    screen.is_running = True
    pc = screen.ids.progress_circle
    pc.progress_color = [0.22, 0.49, 0.88, 1.0]
    pc.set_progress(40, duration=0)


def _setup_free_running(screen):
    screen.hold_count = 2
    screen.phase = "hold"
    screen.phase_text = "Holding..."
    screen.phase_color = [0.88, 0.30, 0.30, 1.0]
    screen.time_text = "01:34"
    screen.display_time_text = "01:34"
    screen.instruction_text = "Tap the circle whenever you feel a contraction"
    screen.button_text = "Stop Hold"
    screen.is_holding = True
    screen.contraction_count = 2
    screen.best_time_text = "Session: 2:15"
    screen.alltime_best_text = "All-time: 3:22"
    pc = screen.ids.progress_circle
    pc.progress_color = [0.88, 0.30, 0.30, 1.0]
    pc.set_progress(52, duration=0)


if __name__ == "__main__":
    sys.exit(main())
