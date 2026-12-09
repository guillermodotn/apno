"""Guided Breathe-Up / Relaxation Pacer with animated breathing orb."""

from __future__ import annotations

import time

from kivy.clock import Clock
from kivy.graphics import Color, Ellipse
from kivy.lang import Builder
from kivy.properties import BooleanProperty, NumericProperty, StringProperty
from kivy.uix.screenmanager import Screen
from kivy.uix.widget import Widget

from apno.domain.training import format_clock
from apno.theme import theme
from apno.utils import audio, haptics
from apno.utils.screen import apply_keep_screen_on, release_keep_screen_on

BREATHE_PATTERNS: dict[str, dict] = {
    "relax": {
        "label": "4:8 Relax",
        "desc": "Slow exhale activates parasympathetic calm before static holds.",
        "steps": [("Inhale", 4.0, "grow"), ("Exhale", 8.0, "shrink")],
    },
    "box": {
        "label": "4-4-4-4 Box",
        "desc": "Balanced square rhythm for focus and nervous-system steadiness.",
        "steps": [
            ("Inhale", 4.0, "grow"),
            ("Hold Full", 4.0, "high"),
            ("Exhale", 4.0, "shrink"),
            ("Hold Empty", 4.0, "low"),
        ],
    },
    "coherent": {
        "label": "5:5 Coherent",
        "desc": "Resonant 6 breaths/min pacing to lower heart rate.",
        "steps": [("Inhale", 5.0, "grow"), ("Exhale", 5.0, "shrink")],
    },
    "tidal": {
        "label": "Tidal 4:6",
        "desc": "Gentle natural tidal breathing — classic pre-dive breathe-up.",
        "steps": [("Inhale", 4.0, "grow"), ("Exhale", 6.0, "shrink")],
    },
}


class BreathingOrb(Widget):
    """Smooth concentric orb that expands on inhale and contracts on exhale."""

    scale = NumericProperty(0.35)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.bind(pos=self._draw, size=self._draw, scale=self._draw)
        theme.bind(accent=self._draw)
        Clock.schedule_once(lambda *_: self._draw(), 0)

    def _draw(self, *_args):
        self.canvas.clear()
        if self.width <= 2 or self.height <= 2:
            return
        max_r = min(self.width, self.height) * 0.44
        min_r = max_r * 0.34
        r = min_r + (max_r - min_r) * max(0.0, min(1.0, float(self.scale)))
        cx, cy = self.center_x, self.center_y
        accent = list(theme.accent)

        with self.canvas:
            # Outer calm halo
            Color(accent[0], accent[1], accent[2], 0.14)
            halo = r * 1.24
            Ellipse(pos=(cx - halo, cy - halo), size=(halo * 2, halo * 2))
            # Mid ring
            Color(accent[0], accent[1], accent[2], 0.28)
            mid = r * 1.10
            Ellipse(pos=(cx - mid, cy - mid), size=(mid * 2, mid * 2))
            # Inner core
            Color(accent[0], accent[1], accent[2], 0.72)
            Ellipse(pos=(cx - r, cy - r), size=(r * 2, r * 2))


Builder.load_string("""
#:import theme apno.theme.theme
#:import StyledButton apno.widgets.styled_button.StyledButton
#:import OutlinedButton apno.widgets.styled_button.OutlinedButton

<BreatheScreen>:
    BoxLayout:
        orientation: "vertical"
        padding: dp(16)
        spacing: dp(10)

        # Pattern presets
        BoxLayout:
            orientation: "horizontal"
            size_hint_y: None
            height: dp(36)
            spacing: dp(6)

            Button:
                text: "4:8 Relax"
                font_size: sp(12)
                bold: root.pattern_key == "relax"
                background_normal: ""
                background_color: theme.accent if root.pattern_key == "relax" else theme.surface_alt
                color: (1, 1, 1, 1) if root.pattern_key == "relax" else theme.text_secondary
                on_release: root.select_pattern("relax")

            Button:
                text: "Box 4s"
                font_size: sp(12)
                bold: root.pattern_key == "box"
                background_normal: ""
                background_color: theme.accent if root.pattern_key == "box" else theme.surface_alt
                color: (1, 1, 1, 1) if root.pattern_key == "box" else theme.text_secondary
                on_release: root.select_pattern("box")

            Button:
                text: "5:5 Calm"
                font_size: sp(12)
                bold: root.pattern_key == "coherent"
                background_normal: ""
                background_color: theme.accent if root.pattern_key == "coherent" else theme.surface_alt
                color: (1, 1, 1, 1) if root.pattern_key == "coherent" else theme.text_secondary
                on_release: root.select_pattern("coherent")

            Button:
                text: "Tidal"
                font_size: sp(12)
                bold: root.pattern_key == "tidal"
                background_normal: ""
                background_color: theme.accent if root.pattern_key == "tidal" else theme.surface_alt
                color: (1, 1, 1, 1) if root.pattern_key == "tidal" else theme.text_secondary
                on_release: root.select_pattern("tidal")

        Label:
            text: root.step_label
            font_size: sp(28)
            bold: True
            color: theme.accent
            size_hint_y: None
            height: dp(40)

        Label:
            text: f"Elapsed: {root.elapsed_text}   |   Cycles: {root.cycle_count}"
            font_size: sp(13)
            color: theme.text_secondary
            size_hint_y: None
            height: dp(20)

        RelativeLayout:
            size_hint_y: 1

            BreathingOrb:
                id: orb
                pos: 0, 0
                size: self.parent.size

            Label:
                text: root.step_countdown
                font_size: sp(36)
                bold: True
                color: 1, 1, 1, 1
                size_hint: None, None
                size: dp(140), dp(60)
                pos: (self.parent.width - self.width) / 2, (self.parent.height - self.height) / 2

        Label:
            text: root.pattern_desc + "\\nSlow, quiet breaths — never hyperventilate before a hold."
            font_size: sp(12)
            color: theme.text_secondary
            size_hint_y: None
            height: dp(46)
            text_size: self.width, None
            halign: "center"
            valign: "middle"

        BoxLayout:
            orientation: "horizontal"
            size_hint_y: None
            height: dp(54)
            spacing: dp(14)
            padding: dp(8), 0

            OutlinedButton:
                text: "Reset"
                size_hint_x: 0.42
                on_release: root.reset_pacer()

            StyledButton:
                text: "Pause" if root.is_running else "Start Breathe-Up"
                size_hint_x: 0.58
                on_release: root.toggle_running()
""")  # noqa: E501


class BreatheScreen(Screen):
    """Guided relaxation breathing pacer for pre-session breathe-up."""

    pattern_key = StringProperty("relax")
    pattern_desc = StringProperty(BREATHE_PATTERNS["relax"]["desc"])
    step_label = StringProperty("Ready")
    step_countdown = StringProperty("")
    elapsed_text = StringProperty("00:00")
    cycle_count = NumericProperty(0)
    is_running = BooleanProperty(False)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._event = None
        self._started_at: float | None = None
        self._elapsed_before_pause: float = 0.0
        self._step_idx: int = 0
        self._step_started_at: float = 0.0

    def on_enter(self):
        apply_keep_screen_on()

    def on_leave(self):
        self.reset_pacer()
        release_keep_screen_on()

    def on_app_pause(self):
        if self.is_running:
            self.toggle_running()

    def select_pattern(self, key: str) -> None:
        if key not in BREATHE_PATTERNS:
            return
        self.pattern_key = key
        self.pattern_desc = BREATHE_PATTERNS[key]["desc"]
        self.reset_pacer()

    def toggle_running(self) -> None:
        if self.is_running:
            self.is_running = False
            if self._started_at is not None:
                self._elapsed_before_pause += time.monotonic() - self._started_at
                self._started_at = None
            if self._event:
                Clock.unschedule(self._event)
                self._event = None
            self.step_label = "Paused"
        else:
            self.is_running = True
            now = time.monotonic()
            self._started_at = now
            self._step_started_at = now
            steps = BREATHE_PATTERNS[self.pattern_key]["steps"]
            self.step_label = steps[self._step_idx][0]
            if self._event is None:
                self._event = Clock.schedule_interval(self._tick, 1 / 30.0)

    def reset_pacer(self) -> None:
        self.is_running = False
        if self._event:
            Clock.unschedule(self._event)
            self._event = None
        self._started_at = None
        self._elapsed_before_pause = 0.0
        self._step_idx = 0
        self.cycle_count = 0
        self.step_label = "Ready"
        self.step_countdown = ""
        self.elapsed_text = "00:00"
        if hasattr(self, "ids") and "orb" in self.ids:
            self.ids.orb.scale = 0.35

    def _tick(self, dt) -> None:
        if not self.is_running or self._started_at is None:
            return
        now = time.monotonic()
        total = self._elapsed_before_pause + (now - self._started_at)
        self.elapsed_text = format_clock(total)

        steps = BREATHE_PATTERNS[self.pattern_key]["steps"]
        label, duration, motion = steps[self._step_idx]
        step_elapsed = now - self._step_started_at

        if step_elapsed >= duration:
            self._step_idx = (self._step_idx + 1) % len(steps)
            if self._step_idx == 0:
                self.cycle_count += 1
            self._step_started_at = now
            label, duration, motion = steps[self._step_idx]
            step_elapsed = 0.0
            audio.play("countdown_tick")
            haptics.vibrate("tick")

        self.step_label = label
        rem = max(1, int(duration - step_elapsed) + 1)
        self.step_countdown = str(min(int(duration), rem))

        frac = max(0.0, min(1.0, step_elapsed / duration))
        if motion == "grow":
            scale = frac
        elif motion == "shrink":
            scale = 1.0 - frac
        elif motion == "high":
            scale = 1.0
        else:
            scale = 0.0

        if hasattr(self, "ids") and "orb" in self.ids:
            self.ids.orb.scale = scale
