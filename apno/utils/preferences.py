"""Centralized runtime preferences synced with the settings table."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from apno.domain.training import generate_co2_params, generate_o2_params

# Default values for every persisted setting.
DEFAULTS: dict[str, Any] = {
    # CO2 Table (fixed hold, decreasing breathe)
    "co2_hold_time": 60,
    "co2_initial_breathe": 120,
    "co2_breathe_decrement": 15,
    "co2_rounds": 8,
    # O2 Table (increasing hold, fixed breathe)
    "o2_initial_hold": 30,
    "o2_hold_increment": 10,
    "o2_breathe_time": 120,
    "o2_rounds": 6,
    # Manual backup so toggling auto_configure off restores manual values.
    "manual_co2_hold_time": 60,
    "manual_co2_initial_breathe": 120,
    "manual_co2_breathe_decrement": 15,
    "manual_co2_rounds": 8,
    "manual_o2_initial_hold": 30,
    "manual_o2_hold_increment": 10,
    "manual_o2_breathe_time": 120,
    "manual_o2_rounds": 6,
    # Profile & auto-configure
    "auto_configure": False,
    "difficulty": "classic",
    "manual_pb": 0,  # 0 means use best recorded Free hold automatically
    # Training experience
    "theme_mode": "light",
    "keep_screen_on": True,
    "sound_enabled": True,
    "haptics_enabled": True,
    "blind_mode_default": False,
    "prep_countdown": 0,  # 0, 5, or 10 seconds
    "recovery_duration": 15,  # 0, 15, or 30 seconds
    "milestone_interval": 0,  # 0 (off), 30, or 60 seconds
    "table_10s_cue": True,
    # Onboarding
    "onboarding_done": False,
}

_INT_KEYS = {
    "co2_hold_time",
    "co2_initial_breathe",
    "co2_breathe_decrement",
    "co2_rounds",
    "o2_initial_hold",
    "o2_hold_increment",
    "o2_breathe_time",
    "o2_rounds",
    "manual_co2_hold_time",
    "manual_co2_initial_breathe",
    "manual_co2_breathe_decrement",
    "manual_co2_rounds",
    "manual_o2_initial_hold",
    "manual_o2_hold_increment",
    "manual_o2_breathe_time",
    "manual_o2_rounds",
    "manual_pb",
    "prep_countdown",
    "recovery_duration",
    "milestone_interval",
}

_BOOL_KEYS = {
    "auto_configure",
    "keep_screen_on",
    "sound_enabled",
    "haptics_enabled",
    "blind_mode_default",
    "table_10s_cue",
    "onboarding_done",
}

_STR_KEYS = {
    "difficulty",
    "theme_mode",
}

_MANUAL_MAP = {
    "co2_hold_time": "manual_co2_hold_time",
    "co2_initial_breathe": "manual_co2_initial_breathe",
    "co2_breathe_decrement": "manual_co2_breathe_decrement",
    "co2_rounds": "manual_co2_rounds",
    "o2_initial_hold": "manual_o2_initial_hold",
    "o2_hold_increment": "manual_o2_hold_increment",
    "o2_breathe_time": "manual_o2_breathe_time",
    "o2_rounds": "manual_o2_rounds",
}


class PreferencesStore:
    """In-memory cache of settings backed by SQLite."""

    def __init__(self) -> None:
        self._values: dict[str, Any] = dict(DEFAULTS)
        self._listeners: list[Callable[[], None]] = []

    def add_listener(self, callback: Callable[[], None]) -> None:
        if callback not in self._listeners:
            self._listeners.append(callback)

    def remove_listener(self, callback: Callable[[], None]) -> None:
        if callback in self._listeners:
            self._listeners.remove(callback)

    def _notify(self) -> None:
        for cb in list(self._listeners):
            cb()

    def get(self, key: str, default: Any = None) -> Any:
        return self._values.get(key, DEFAULTS.get(key, default))

    def snapshot(self) -> dict[str, Any]:
        return dict(self._values)

    def effective_pb(self) -> float | None:
        """Return manual PB if set, otherwise best recorded Free hold."""
        manual = int(self._values.get("manual_pb", 0) or 0)
        if manual > 0:
            return float(manual)
        from apno.utils.database import get_best_free_duration

        return get_best_free_duration()

    def load(self) -> None:
        """Load persisted settings from SQLite and push runtime hooks."""
        from apno.utils.database import load_settings

        raw = load_settings()
        merged = dict(DEFAULTS)
        for key, value in raw.items():
            if key in _INT_KEYS:
                try:
                    merged[key] = int(float(value))
                except (TypeError, ValueError):
                    pass
            elif key in _BOOL_KEYS:
                merged[key] = str(value).lower() == "true"
            elif key in _STR_KEYS:
                merged[key] = str(value)

        # Backfill manual_* keys on upgrade if absent in DB.
        for active_key, manual_key in _MANUAL_MAP.items():
            if manual_key not in raw and active_key in raw:
                merged[manual_key] = merged[active_key]

        self._values = merged
        if self._values.get("auto_configure"):
            self._recalculate_auto_values()
        self._push_runtime_hooks()
        self._notify()

    def save(self) -> None:
        """Persist all current settings to SQLite in a single transaction."""
        from apno.utils.database import save_settings

        serialized = {k: str(v) for k, v in self._values.items()}
        save_settings(serialized)

    def update(self, persist: bool = True, **changes: Any) -> None:
        """Apply one or more setting updates cleanly."""
        was_auto = bool(self._values.get("auto_configure"))
        for key, value in changes.items():
            if key in _INT_KEYS:
                self._values[key] = int(value)
            elif key in _BOOL_KEYS:
                self._values[key] = bool(value)
            else:
                self._values[key] = value

            # Keep manual backup in sync when editing table values manually.
            if not self._values.get("auto_configure") and key in _MANUAL_MAP:
                self._values[_MANUAL_MAP[key]] = self._values[key]

        is_auto = bool(self._values.get("auto_configure"))
        if is_auto and (
            not was_auto
            or "difficulty" in changes
            or "manual_pb" in changes
            or "auto_configure" in changes
        ):
            self._recalculate_auto_values()
        elif was_auto and not is_auto:
            # Restore the user's saved manual table values!
            for active_key, manual_key in _MANUAL_MAP.items():
                self._values[active_key] = self._values[manual_key]

        self._push_runtime_hooks()
        if persist:
            self.save()
        self._notify()

    def refresh_from_new_pb(self) -> None:
        """Re-apply auto-configured tables immediately after a new Free PB."""
        if self._values.get("auto_configure") and not int(
            self._values.get("manual_pb", 0) or 0
        ):
            self._recalculate_auto_values()
            self.save()
            self._notify()

    def reset_defaults(self) -> None:
        """Reset every setting (except onboarding_done) in one DB write."""
        onboarding_done = self._values.get("onboarding_done", False)
        self._values = dict(DEFAULTS)
        self._values["onboarding_done"] = onboarding_done
        self._push_runtime_hooks()
        self.save()
        self._notify()

    def _recalculate_auto_values(self) -> None:
        pb = self.effective_pb()
        if not pb or pb <= 0:
            return
        difficulty = str(self._values.get("difficulty", "classic"))
        co2 = generate_co2_params(pb, difficulty)
        o2 = generate_o2_params(pb, difficulty)
        self._values.update(co2)
        self._values.update(o2)

    def _push_runtime_hooks(self) -> None:
        from apno.theme import theme
        from apno.utils import audio, haptics, screen

        audio.set_enabled(bool(self._values.get("sound_enabled", True)))
        haptics.set_enabled(bool(self._values.get("haptics_enabled", True)))
        screen.set_keep_screen_on_preference(
            bool(self._values.get("keep_screen_on", True))
        )
        theme.set_mode(str(self._values.get("theme_mode", "light")))


prefs = PreferencesStore()
