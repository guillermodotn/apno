"""Sound playback utility for training audio feedback."""

import os

from kivy.core.audio import SoundLoader
from kivy.logger import Logger

_sounds: dict = {}

# Mirrors the "Sound" toggle in settings. SettingsScreen pushes changes here so
# that play() stays a cheap call on the 1 Hz training clock.
_enabled = True

SOUND_DIR = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "assets", "sounds"
)

SOUND_NAMES = [
    "countdown_tick",
    "hold_start",
    "breathe_start",
    "session_complete",
    "contraction_tap",
]


def set_enabled(enabled: bool) -> None:
    """Enable or disable all sound playback."""
    global _enabled
    _enabled = bool(enabled)


def is_enabled() -> bool:
    """Check whether sound playback is currently enabled."""
    return _enabled


def load_sounds() -> None:
    """Preload all sound files. Safe to call more than once."""
    if _sounds:
        return
    for name in SOUND_NAMES:
        path = os.path.join(SOUND_DIR, f"{name}.wav")
        try:
            sound = SoundLoader.load(path)
        except Exception:
            Logger.exception("Audio: failed to load %s", path)
            continue
        if sound is None:
            Logger.warning("Audio: no provider could load %s", path)
            continue
        _sounds[name] = sound


def unload_sounds() -> None:
    """Release every loaded sound. Call on app shutdown."""
    for name, sound in _sounds.items():
        try:
            sound.unload()
        except Exception:
            Logger.exception("Audio: failed to unload %s", name)
    _sounds.clear()


def play(name: str) -> None:
    """Play a sound by name if sound is enabled.

    Args:
        name: One of 'countdown_tick', 'hold_start', 'breathe_start',
              'session_complete', 'contraction_tap'.
    """
    if not _enabled:
        return
    sound = _sounds.get(name)
    if sound is None:
        return
    try:
        sound.stop()
        sound.play()
    except Exception:
        Logger.exception("Audio: failed to play %s", name)
