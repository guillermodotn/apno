"""Screen utilities for wake-lock and settings access."""

from kivy.core.window import Window

# Mirrors the "Keep screen on" toggle in settings. SettingsScreen pushes
# changes here so training screens don't have to reach across the widget tree.
_preference = True


def set_keep_screen_on_preference(enabled: bool) -> None:
    """Record whether the user wants the screen kept on during training."""
    global _preference
    _preference = bool(enabled)


def is_keep_screen_on() -> bool:
    """Check if the keep_screen_on setting is enabled."""
    return _preference


def set_keep_screen_on(enabled: bool) -> None:
    """Enable or disable the screen wake-lock.

    When enabled, prevents the device screen from turning off.
    Uses Kivy's Window.allow_screensaver which maps to
    FLAG_KEEP_SCREEN_ON on Android.

    Args:
        enabled: True to keep screen on, False to allow screen sleep.
    """
    Window.allow_screensaver = not enabled


def apply_keep_screen_on() -> None:
    """Apply the wake-lock according to the user's preference."""
    set_keep_screen_on(_preference)


def release_keep_screen_on() -> None:
    """Release the wake-lock when leaving a training screen."""
    set_keep_screen_on(False)
