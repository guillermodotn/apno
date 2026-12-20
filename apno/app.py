"""Main Apno Kivy application shell."""

from __future__ import annotations

import os

import kivy
from kivy.utils import platform

from apno.utils.audio import load_sounds, unload_sounds

# On Linux/desktop, Kivy's audio_sdl2 deadlocks inside PulseAudio/PipeWire if
# SDL2_mixer opens the audio device *after* kivy.core.window.Window creates its
# SDL2/OpenGL context. Preload sounds before importing Window.
if platform not in ("android", "ios"):
    load_sounds()

from kivy.app import App  # noqa: E402
from kivy.clock import Clock  # noqa: E402
from kivy.core.text import LabelBase  # noqa: E402
from kivy.core.window import Window  # noqa: E402
from kivy.logger import Logger  # noqa: E402

from apno.theme import theme  # noqa: E402
from apno.utils.database import init_db  # noqa: E402
from apno.utils.preferences import prefs  # noqa: E402

kivy.require("2.3.0")

# Set a reasonable default window size for desktop only.
if platform not in ("android", "ios"):
    Window.size = (400, 740)

# Register Material Design Icons font.
FONTS_DIR = os.path.join(os.path.dirname(__file__), "assets", "fonts")
try:
    LabelBase.register(
        name="Icons",
        fn_regular=os.path.join(FONTS_DIR, "materialdesignicons-webfont.ttf"),
    )
except Exception:
    Logger.exception("Apno: could not register the Icons font")

# Keycode 27 is ESC on desktop and the hardware back button on Android.
_BACK_KEYS = (27,)

# Primary 4 tabs that display the BottomNavBar (no back arrow in AppBar).
_PRIMARY_TABS = {
    "home": "Apno",
    "stats_screen": "Progress",
    "history_screen": "History",
    "settings_screen": "Settings",
}

# Parent route when pressing Back from a sub-screen.
_BACK_PARENTS = {
    "session_detail": ("history_screen", "History"),
    "custom_table": ("custom_tables", "Custom Tables"),
    "about_screen": ("settings_screen", "Settings"),
    "onboarding_screen": ("home", "Apno"),
}


class Apno(App):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        # run() loads apno.kv — constructing every screen — before build()
        # runs, so DB schema and preferences must be loaded first.
        try:
            init_db()
            prefs.load()
        except Exception:
            Logger.exception("Apno: initialisation failed")

    def build(self):
        Window.clearcolor = tuple(theme.bg)
        Window.bind(on_keyboard=self._on_keyboard)
        load_sounds()
        Clock.schedule_once(self._post_build, 0)

    def _post_build(self, _dt):
        """Show first-run onboarding once when the user hasn't completed it."""
        if not prefs.get("onboarding_done", False) and not os.environ.get(
            "APNO_SKIP_ONBOARDING"
        ):
            self.change_screen("onboarding_screen", "Welcome to Apno")
        else:
            self._sync_chrome("home", "Apno")

    def on_stop(self):
        """Release resources held for the lifetime of the app."""
        Window.unbind(on_keyboard=self._on_keyboard)
        unload_sounds()

    def on_pause(self):
        """Let the current screen suspend its timer before we're backgrounded."""
        self._notify_screen("on_app_pause")
        return True

    def on_resume(self):
        """Let the current screen account for time spent backgrounded."""
        self._notify_screen("on_app_resume")

    def _notify_screen(self, method_name: str):
        screen = self._current_screen()
        if screen is None:
            return
        hook = getattr(screen, method_name, None)
        if callable(hook):
            try:
                hook()
            except Exception:
                Logger.exception("Apno: %s failed on %s", method_name, screen.name)

    def _screen_manager(self):
        if not self.root:
            return None
        return self.root.ids.get("screen_manager")

    def _current_screen(self):
        sm = self._screen_manager()
        if sm is None or not sm.current:
            return None
        return sm.current_screen

    def _on_keyboard(self, window, key, scancode, codepoint, modifier):
        if key in _BACK_KEYS:
            return self._handle_back_button()
        return False

    def _handle_back_button(self) -> bool:
        """Handle hardware Back / ESC / AppBar back arrow with active-hold guard."""
        sm = self._screen_manager()
        if sm is None:
            return False

        current_name = sm.current
        if current_name == "home":
            return False

        # Secondary tabs return to Train (home).
        if current_name in _PRIMARY_TABS:
            self.change_screen("home", "Apno")
            return True

        target_name, target_title = _BACK_PARENTS.get(current_name, ("home", "Apno"))
        screen = sm.current_screen
        confirm = getattr(screen, "confirm_exit", None)
        if callable(confirm) and confirm(
            lambda: self.change_screen(target_name, target_title)
        ):
            return True

        self.change_screen(target_name, target_title)
        return True

    def _sync_chrome(self, screen_name: str, title: str) -> None:
        """Keep AppBar and BottomNavBar synchronized with the active screen."""
        if not self.root:
            return
        is_primary = screen_name in _PRIMARY_TABS

        appbar = self.root.ids.get("appbar")
        if appbar is not None:
            appbar.title = title
            appbar.show_back = not is_primary and screen_name != "onboarding_screen"
            appbar.set_action("", None)

        bottom_nav = self.root.ids.get("bottom_nav")
        if bottom_nav is not None:
            bottom_nav.visible = is_primary
            if is_primary:
                bottom_nav.active_tab = screen_name

    def open_history_for_date(self, date_str: str) -> None:
        """Jump to the History tab filtered to a specific YYYY-MM-DD date."""
        sm = self._screen_manager()
        if sm is None:
            return
        history = sm.get_screen("history_screen")
        history.filter_by_date(date_str)
        self.change_screen("history_screen", "History")

    def change_screen(self, screen_name: str, title: str) -> None:
        """Navigate to a different screen and update AppBar / BottomNav."""
        sm = self._screen_manager()
        if sm is None:
            Logger.warning("Apno: cannot switch to %s, UI is not ready", screen_name)
            return
        if not sm.has_screen(screen_name):
            Logger.error("Apno: no such screen %r", screen_name)
            return

        self._sync_chrome(screen_name, title)
        sm.current = screen_name


def main():
    """Entry point for the application."""
    Apno().run()
