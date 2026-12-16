"""3-step first-run onboarding & interactive profile setup screen."""

from __future__ import annotations

from kivy.app import App
from kivy.lang import Builder
from kivy.properties import NumericProperty, StringProperty
from kivy.uix.screenmanager import Screen

from apno.utils.icons import icon
from apno.utils.preferences import prefs

Builder.load_string("""
#:import theme apno.theme.theme
#:import StyledCard apno.widgets.styled_card.StyledCard
#:import StyledButton apno.widgets.styled_button.StyledButton
#:import OutlinedButton apno.widgets.styled_button.OutlinedButton

<OnboardingScreen>:
    BoxLayout:
        orientation: "vertical"
        padding: dp(20)
        spacing: dp(14)

        Label:
            text: f"Step {root.step + 1} of 3"
            font_size: sp(13)
            bold: True
            color: theme.accent
            size_hint_y: None
            height: dp(22)

        StyledCard:
            orientation: "vertical"
            padding: dp(18)
            spacing: dp(12)

            Label:
                text: root.step_icon
                font_name: "Icons"
                font_size: sp(52)
                color: theme.danger if root.step == 0 else theme.accent
                size_hint_y: None
                height: dp(64)

            Label:
                text: root.step_title
                font_size: sp(21)
                bold: True
                color: theme.text_primary
                size_hint_y: None
                height: dp(34)
                text_size: self.width, None
                halign: "center"

            ScrollView:
                do_scroll_x: False

                Label:
                    text: root.step_body
                    font_size: sp(14)
                    color: theme.text_secondary
                    size_hint_y: None
                    height: self.texture_size[1]
                    text_size: self.width, None
                    halign: "left"
                    valign: "top"
                    line_height: 1.32

            # Interactive quick setup shown on Step 3 (optional PB + Difficulty)
            BoxLayout:
                orientation: "vertical"
                size_hint_y: None
                height: dp(138) if root.step == 2 else 0
                opacity: 1 if root.step == 2 else 0
                disabled: root.step != 2
                spacing: dp(8)

                Label:
                    text: "Optional: Personal Best (M:SS or seconds)"
                    font_size: sp(12.5)
                    bold: True
                    color: theme.text_primary
                    size_hint_y: None
                    height: dp(20)
                    text_size: self.size
                    halign: "left"
                    valign: "middle"

                TextInput:
                    id: pb_input
                    hint_text: "e.g. 2:00 (leave blank for beginner defaults)"
                    multiline: False
                    font_size: sp(14)
                    size_hint_y: None
                    height: dp(40)
                    background_normal: ""
                    background_active: ""
                    background_color: theme.surface_alt
                    foreground_color: theme.text_primary
                    hint_text_color: theme.text_muted
                    cursor_color: theme.accent
                    padding: dp(10), dp(9)

                Label:
                    text: "Starting Table Difficulty"
                    font_size: sp(12.5)
                    bold: True
                    color: theme.text_primary
                    size_hint_y: None
                    height: dp(20)
                    text_size: self.size
                    halign: "left"
                    valign: "middle"

                BoxLayout:
                    orientation: "horizontal"
                    size_hint_y: None
                    height: dp(36)
                    spacing: dp(8)

                    Button:
                        text: "Easy"
                        font_size: sp(13)
                        bold: root.selected_difficulty == "easy"
                        background_normal: ""
                        background_color: theme.accent if root.selected_difficulty == "easy" else theme.surface_alt
                        color: (1, 1, 1, 1) if root.selected_difficulty == "easy" else theme.text_secondary
                        on_release: root.selected_difficulty = "easy"

                    Button:
                        text: "Classic"
                        font_size: sp(13)
                        bold: root.selected_difficulty == "classic"
                        background_normal: ""
                        background_color: theme.accent if root.selected_difficulty == "classic" else theme.surface_alt
                        color: (1, 1, 1, 1) if root.selected_difficulty == "classic" else theme.text_secondary
                        on_release: root.selected_difficulty = "classic"

                    Button:
                        text: "Hard"
                        font_size: sp(13)
                        bold: root.selected_difficulty == "hard"
                        background_normal: ""
                        background_color: theme.accent if root.selected_difficulty == "hard" else theme.surface_alt
                        color: (1, 1, 1, 1) if root.selected_difficulty == "hard" else theme.text_secondary
                        on_release: root.selected_difficulty = "hard"

        BoxLayout:
            orientation: "horizontal"
            size_hint_y: None
            height: dp(50)
            spacing: dp(12)

            OutlinedButton:
                text: "Back" if root.step > 0 else "Skip"
                size_hint_x: 0.4
                on_release: root.on_back_step()

            StyledButton:
                text: root.next_label
                size_hint_x: 0.6
                on_release: root.on_next_step()
""")  # noqa: E501

_STEPS = [
    (
        "shield-check",
        "Train Safely — Dry Land Only",
        "Breath-hold training can cause blackout without warning, even on land.\n\n"
        "- Always train dry, lying down or seated safely.\n"
        "- NEVER hold your breath alone in or near water.\n"
        "- NEVER hyperventilate before a hold.\n"
        "- Finish every hold with 3-4 calm recovery hook breaths.\n"
        "- Stop immediately if you feel dizzy, tingly, or unwell.\n\n"
        "Apno is a training timer and logbook — never a substitute "
        "for a trained buddy.",
        "I Understand",
    ),
    (
        "lungs",
        "Choose the Right Protocol",
        "- Free Hold: Measure your max hold, tap on contractions, and try Blind Mode "
        "to avoid clock-watching.\n\n"
        "- CO2 Tables: Fixed hold with shrinking rest. Builds comfort with rising "
        "CO2.\n\n"
        "- O2 Tables: Rising holds (safely capped at 80% PB) with fixed rest.\n\n"
        "- Wonka & No-Contraction: Modern tables driven directly by your body's "
        "first contraction.\n\n"
        "- Breathe-Up Pacer: Calm 4:8 or Box breathing before every session.",
        "Next",
    ),
    (
        "chart-line",
        "Personalize Your Tables",
        "If you already know your comfortable dry max hold, enter it below and Apno "
        "will auto-build safe CO2 & O2 tables (O2 capped at 80% PB). Otherwise leave "
        "it blank to start with beginner defaults and test a Free Hold later.",
        "Start Training",
    ),
]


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


class OnboardingScreen(Screen):
    """Three-step welcome, safety acknowledgment, and quick profile setup."""

    step = NumericProperty(0)
    step_icon = StringProperty(icon("shield-check"))
    step_title = StringProperty("")
    step_body = StringProperty("")
    next_label = StringProperty("I Understand")
    selected_difficulty = StringProperty("classic")

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._apply_step(0)

    def on_enter(self):
        self.selected_difficulty = str(prefs.get("difficulty", "classic"))
        self._apply_step(0)

    def _apply_step(self, index: int) -> None:
        self.step = max(0, min(len(_STEPS) - 1, index))
        ic, title, body, btn = _STEPS[self.step]
        self.step_icon = icon(ic)
        self.step_title = title
        self.step_body = body
        self.next_label = btn

    def on_back_step(self) -> None:
        if self.step > 0:
            self._apply_step(self.step - 1)
        else:
            self._finish(apply_profile=False)

    def on_next_step(self) -> None:
        if self.step < len(_STEPS) - 1:
            self._apply_step(self.step + 1)
        else:
            self._finish(apply_profile=True)

    def _finish(self, apply_profile: bool = True) -> None:
        updates: dict = {"onboarding_done": True}
        if apply_profile:
            updates["difficulty"] = self.selected_difficulty
            raw_pb = ""
            if hasattr(self, "ids") and "pb_input" in self.ids:
                raw_pb = self.ids.pb_input.text
            pb_sec = parse_pb_text(raw_pb)
            if pb_sec > 0:
                updates["manual_pb"] = pb_sec
                updates["auto_configure"] = True
        prefs.update(**updates)
        app = App.get_running_app()
        if app is not None:
            app.change_screen("home", "Apno")
