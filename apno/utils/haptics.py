"""Haptic feedback utility for eyes-closed dry static apnea training."""

from __future__ import annotations

from kivy.logger import Logger
from kivy.utils import platform

_enabled = True

# Durations in milliseconds for Android Vibrator.
_PATTERNS: dict[str, list[int]] = {
    "tap": [0, 35],
    "tick": [0, 25],
    "phase": [0, 120],
    "milestone": [0, 60, 70, 60],
    "complete": [0, 120, 90, 120, 90, 220],
}


def set_enabled(enabled: bool) -> None:
    """Enable or disable haptic vibration feedback."""
    global _enabled
    _enabled = bool(enabled)


def is_enabled() -> bool:
    """Return whether haptics are currently enabled."""
    return _enabled


def vibrate(pattern: str = "tap") -> None:
    """Trigger a subtle haptic pattern on Android (no-op on desktop)."""
    if not _enabled or platform != "android":
        return

    timings = _PATTERNS.get(pattern, _PATTERNS["tap"])
    try:
        from jnius import autoclass  # type: ignore

        python_activity = autoclass("org.kivy.android.PythonActivity")
        context = python_activity.mActivity
        service = context.getSystemService(context.VIBRATOR_SERVICE)
        if service is None or not service.hasVibrator():
            return

        build_version = autoclass("android.os.Build$VERSION")
        if build_version.SDK_INT >= 26:
            vibration_effect = autoclass("android.os.VibrationEffect")
            if len(timings) == 2:
                effect = vibration_effect.createOneShot(
                    timings[1], vibration_effect.DEFAULT_AMPLITUDE
                )
            else:
                effect = vibration_effect.createWaveform(timings, -1)
            service.vibrate(effect)
        else:
            if len(timings) == 2:
                service.vibrate(timings[1])
            else:
                service.vibrate(timings, -1)
    except Exception:
        Logger.debug("Haptics: vibrate(%s) unavailable", pattern)
