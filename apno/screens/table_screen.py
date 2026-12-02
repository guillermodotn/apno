"""Unified Table Training screen powering CO2, O2, and Custom apnea tables."""

from __future__ import annotations

import math
import time
from typing import Any

from kivy.clock import Clock
from kivy.lang import Builder
from kivy.logger import Logger
from kivy.metrics import dp, sp
from kivy.properties import (
    BooleanProperty,
    ListProperty,
    NumericProperty,
    StringProperty,
)
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.screenmanager import Screen

from apno.domain.training import (
    TRAINING_TYPES,
    build_co2_schedule,
    build_o2_schedule,
    format_clock,
    format_duration_human,
    format_mmss,
    normalize_custom_rounds,
    summarize_schedule,
)
from apno.theme import theme
from apno.utils import audio, haptics
from apno.utils.database import connection, save_contractions, save_practice_session
from apno.utils.icons import icon
from apno.utils.preferences import prefs
from apno.utils.screen import apply_keep_screen_on, release_keep_screen_on
from apno.utils.toast import show_toast
from apno.widgets.dialogs import confirm_dialog

Builder.load_string("""
#:import theme apno.theme.theme
#:import ProgressCircle apno.widgets.progress_circle.ProgressCircle
#:import StyledButton apno.widgets.styled_button.StyledButton
#:import OutlinedButton apno.widgets.styled_button.OutlinedButton

<TableTrainingScreen>:
    BoxLayout:
        orientation: "vertical"
        padding: dp(16)
        spacing: dp(8)

        # Top status row: round counter, preview toggle, blind toggle
        BoxLayout:
            orientation: "horizontal"
            size_hint_y: None
            height: dp(36)
            spacing: dp(8)

            Label:
                text: f"Round {root.current_round} of {root.total_rounds}"
                font_size: sp(15)
                bold: True
                color: theme.text_secondary
                text_size: self.size
                halign: "left"
                valign: "middle"

            Button:
                text: ("Hide" if root.preview_open else "Schedule")
                font_size: sp(12)
                size_hint_x: None
                width: dp(80) if root.phase == "ready" else dp(0)
                opacity: 1 if root.phase == "ready" else 0
                disabled: root.phase != "ready"
                background_normal: ""
                background_color: theme.surface_alt
                color: theme.accent
                on_release: root.toggle_preview()

            Button:
                text: root.sound_icon
                font_name: "Icons"
                font_size: sp(18)
                size_hint_x: None
                width: dp(40)
                background_normal: ""
                background_color: theme.surface_alt
                color: theme.accent if root.sound_on else theme.text_muted
                on_release: root.toggle_sound()

            Button:
                text: f"[font=Icons]{root.blind_icon}[/font]" + (" Blind" if root.blind_mode else "")
                markup: True
                font_size: sp(14)
                size_hint_x: None
                width: dp(82) if root.blind_mode else dp(40)
                background_normal: ""
                background_color: theme.accent_soft if root.blind_mode else theme.surface_alt
                color: theme.accent if root.blind_mode else theme.text_secondary
                on_release: root.toggle_blind_mode()

        # Collapsible round-by-round schedule preview (visible before Start)
        ScrollView:
            id: preview_scroll
            size_hint_y: None
            height: dp(136) if (root.preview_open and root.phase == "ready") else 0
            opacity: 1 if (root.preview_open and root.phase == "ready") else 0
            disabled: not (root.preview_open and root.phase == "ready")
            do_scroll_x: False

            BoxLayout:
                id: preview_container
                orientation: "vertical"
                size_hint_y: None
                height: self.minimum_height
                spacing: dp(4)
                padding: dp(8), dp(4)

        # Phase indicator
        Label:
            text: root.phase_text
            font_size: sp(26)
            bold: True
            color: root.phase_color
            size_hint_y: None
            height: dp(36)

        # Up next / summary subtitle
        Label:
            text: root.up_next_text
            font_size: sp(13)
            bold: True
            color: theme.text_secondary
            size_hint_y: None
            height: dp(20)

        # Center timer & contraction tap target
        RelativeLayout:
            id: timer_area
            size_hint_y: 1

            ProgressCircle:
                id: progress_circle
                size_hint: None, None
                size: min(self.parent.width, self.parent.height) * 0.78, min(self.parent.width, self.parent.height) * 0.78
                pos: (self.parent.width - self.width) / 2, (self.parent.height - self.height) / 2
                progress_color: root.phase_color

            Label:
                text: root.display_time_text
                font_size: sp(50) if not (root.blind_mode and root.phase == "hold") else sp(26)
                bold: True
                color: theme.text_primary
                size_hint: None, None
                size: dp(220), dp(80)
                pos: (self.parent.width - self.width) / 2, (self.parent.height - self.height) / 2

        # Contraction badge during holds OR quick breathe adjustments during rests
        BoxLayout:
            orientation: "horizontal"
            size_hint_y: None
            height: dp(34)
            spacing: dp(10)
            padding: dp(16), 0

            Button:
                text: "+15s Rest"
                font_size: sp(13)
                background_normal: ""
                background_color: theme.surface_alt
                color: theme.accent
                opacity: 1 if root.phase == "breathe" else 0
                disabled: root.phase != "breathe"
                size_hint_x: 0.5 if root.phase == "breathe" else 0.001
                on_release: root.extend_breathe(15)

            Button:
                text: "Skip Breathe"
                font_size: sp(13)
                background_normal: ""
                background_color: theme.surface_alt
                color: theme.accent
                opacity: 1 if root.phase == "breathe" else 0
                disabled: root.phase != "breathe"
                size_hint_x: 0.5 if root.phase == "breathe" else 0.001
                on_release: root.skip_breathe()

            Label:
                text: f"Contractions this hold: {root.round_contractions}" if root.phase == "hold" else ""
                font_size: sp(14)
                bold: True
                color: 0.93, 0.56, 0.18, 1
                opacity: 1 if root.phase == "hold" else 0
                size_hint_x: 1 if root.phase == "hold" else 0.001

        # Instruction text
        Label:
            text: root.instruction_text
            font_size: sp(14)
            color: theme.text_secondary
            size_hint_y: None
            height: dp(34)
            text_size: self.width, None
            halign: "center"
            valign: "middle"

        # Primary controls
        BoxLayout:
            orientation: "horizontal"
            size_hint_y: None
            height: dp(54)
            spacing: dp(14)
            padding: dp(8), 0

            OutlinedButton:
                text: "Stop"
                size_hint_x: 0.45
                on_release: root.request_stop()

            StyledButton:
                text: "Pause" if root.is_running else ("Restart" if root.phase == "complete" else "Start")
                size_hint_x: 0.55
                on_release: root.toggle_pause()
""")  # noqa: E501


class TableTrainingScreen(Screen):
    """Base screen for round-based breathe/hold apnea tables."""

    training_type = StringProperty("co2")
    table_title = StringProperty("CO2 Table")
    accent_color = ListProperty(list(TRAINING_TYPES["co2"]["color"]))

    time_text = StringProperty("00:00")
    display_time_text = StringProperty("00:00")
    phase = StringProperty("ready")  # ready, breathe, hold, complete
    phase_text = StringProperty("Ready")
    up_next_text = StringProperty("")
    instruction_text = StringProperty("Press Start to begin training")
    phase_color = ListProperty([0.5, 0.5, 0.5, 1.0])

    current_round = NumericProperty(1)
    total_rounds = NumericProperty(8)
    is_running = BooleanProperty(False)
    blind_mode = BooleanProperty(False)
    blind_icon = StringProperty(icon("eye"))
    sound_on = BooleanProperty(True)
    sound_icon = StringProperty(icon("volume-high"))
    preview_open = BooleanProperty(False)
    round_contractions = NumericProperty(0)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.schedule: list[dict[str, int]] = []
        self.time_left: int = 0
        self.current_phase_duration: int = 0
        self.timer_event = None
        self.session_start_time: float | None = None
        self._paused_at: float | None = None
        self._paused_total: float = 0.0
        self._phase_deadline: float | None = None
        self._paused_remaining: float | None = None
        self._hold_started_at: float | None = None
        self._contractions: list[tuple[float, int]] = []
        self._completed_apnea_seconds: float = 0.0
        self._update_phase_color()

    @property
    def is_session_active(self) -> bool:
        return self.phase in ("breathe", "hold")

    def _build_schedule(self) -> list[dict[str, int]]:
        raise NotImplementedError

    def _session_parameters(self) -> dict[str, Any]:
        return {
            "total_rounds": len(self.schedule),
            "total_apnea_seconds": self._completed_apnea_seconds,
            "contraction_count": len(self._contractions),
        }

    def on_enter(self):
        self.blind_mode = bool(prefs.get("blind_mode_default", False))
        self._sync_blind_icon()
        self._sync_sound_icon()
        self.reload_schedule()
        self.reset_training(save_incomplete=False)
        apply_keep_screen_on()

    def on_leave(self):
        self.stop_training()
        release_keep_screen_on()

    def on_app_pause(self):
        if self.is_running:
            self.pause_training()

    def confirm_exit(self, proceed_callback) -> bool:
        if not self.is_session_active:
            return False
        confirm_dialog(
            title=f"Stop {self.table_title}?",
            message=(
                f"You are on Round {self.current_round} of {self.total_rounds}. "
                "Stopping will save progress as incomplete."
            ),
            confirm_text="Stop & Leave",
            cancel_text="Keep Going",
            destructive=True,
            on_confirm=proceed_callback,
        )
        return True

    def reload_schedule(self) -> None:
        self.schedule = self._build_schedule()
        self.total_rounds = max(1, len(self.schedule))
        self._render_preview()

    def toggle_preview(self) -> None:
        self.preview_open = not self.preview_open
        if self.preview_open:
            self._render_preview()

    def _render_preview(self) -> None:
        if not hasattr(self, "ids") or "preview_container" not in self.ids:
            return
        box = self.ids.preview_container
        box.clear_widgets()
        summary = summarize_schedule(self.schedule)
        header = Label(
            text=(
                f"Total {format_duration_human(summary['total_seconds'])}  |  "
                f"Apnea {format_duration_human(summary['total_apnea_seconds'])}"
            ),
            font_size=sp(12),
            bold=True,
            color=list(theme.accent),
            size_hint_y=None,
            height=dp(20),
            halign="left",
            valign="middle",
        )
        header.bind(size=lambda w, s: setattr(w, "text_size", s))
        box.add_widget(header)

        for r in self.schedule:
            row = BoxLayout(size_hint_y=None, height=dp(20))
            lbl = Label(
                text=(
                    f"Round {r['round']}:   "
                    f"Breathe {format_mmss(r['breathe'])}   ->   "
                    f"Hold {format_mmss(r['hold'])}"
                ),
                font_size=sp(12),
                color=list(theme.text_secondary),
                halign="left",
                valign="middle",
            )
            lbl.bind(size=lambda w, s: setattr(w, "text_size", s))
            row.add_widget(lbl)
            box.add_widget(row)

    def toggle_sound(self) -> None:
        prefs.update(sound_enabled=not bool(prefs.get("sound_enabled", True)))
        self._sync_sound_icon()

    def _sync_sound_icon(self) -> None:
        self.sound_on = bool(prefs.get("sound_enabled", True))
        self.sound_icon = icon("volume-high" if self.sound_on else "volume-off")

    def toggle_blind_mode(self) -> None:
        self.blind_mode = not self.blind_mode
        self._sync_blind_icon()
        self._sync_display_time()

    def _sync_blind_icon(self) -> None:
        self.blind_icon = icon("eye-off" if self.blind_mode else "eye")

    def _sync_display_time(self) -> None:
        if self.blind_mode and self.phase == "hold":
            self.display_time_text = "Holding..."
        else:
            self.display_time_text = self.time_text

    def on_touch_down(self, touch):
        """Log a contraction when tapping the timer circle during a hold."""
        area = self.ids.get("timer_area")
        if (
            self.phase == "hold"
            and self.is_running
            and area is not None
            and area.collide_point(*touch.pos)
        ):
            self.record_contraction()
            return True
        return super().on_touch_down(touch)

    def record_contraction(self) -> None:
        if self.phase != "hold" or not self.is_running:
            return
        elapsed = (
            max(
                0.0,
                self.current_phase_duration - (self._phase_deadline - time.monotonic()),
            )
            if self._phase_deadline is not None
            else 0.0
        )
        audio.play("contraction_tap")
        haptics.vibrate("tap")
        self._contractions.append((round(elapsed, 2), int(self.current_round)))
        self.round_contractions += 1
        if hasattr(self, "ids") and "progress_circle" in self.ids:
            self.ids.progress_circle.pulse_feedback()

    def extend_breathe(self, extra_seconds: int = 15) -> None:
        """Add extra recovery seconds to the current breathe phase."""
        if self.phase != "breathe":
            return
        self.current_phase_duration += extra_seconds
        if self._phase_deadline is not None:
            self._phase_deadline += extra_seconds
            self.time_left = max(0, math.ceil(self._phase_deadline - time.monotonic()))
        elif self._paused_remaining is not None:
            self._paused_remaining += extra_seconds
            self.time_left = max(0, math.ceil(self._paused_remaining))
        self._update_display(animate=False)

    def skip_breathe(self) -> None:
        """Skip remaining breathe time and move straight into the hold."""
        if self.phase != "breathe":
            return
        audio.play("hold_start")
        haptics.vibrate("phase")
        self._start_hold_phase()

    def _active_elapsed(self) -> float:
        """Compute active session duration excluding paused intervals."""
        if self.session_start_time is None:
            return 0.0
        now = self._paused_at if self._paused_at is not None else time.monotonic()
        return max(0.0, now - self.session_start_time - self._paused_total)

    def request_stop(self) -> None:
        """Confirm before stopping an active table."""
        if not self.is_session_active:
            self.stop_training()
            return
        confirm_dialog(
            title=f"Stop {self.table_title}?",
            message="Your completed rounds will be saved as an incomplete session.",
            confirm_text="Stop",
            cancel_text="Resume",
            destructive=True,
            on_confirm=self.stop_training,
        )

    def reset_training(self, save_incomplete: bool = False) -> None:
        if (
            save_incomplete
            and self.session_start_time is not None
            and self.phase not in ("ready", "complete")
        ):
            self._save_session(
                duration=self._active_elapsed(),
                rounds_completed=max(0, int(self.current_round) - 1),
                completed=False,
            )

        self.current_round = 1
        self.phase = "ready"
        self.is_running = False
        self._phase_deadline = None
        self._paused_remaining = None
        self._paused_at = None
        self._paused_total = 0.0
        self._hold_started_at = None
        self._contractions = []
        self.round_contractions = 0
        self._completed_apnea_seconds = 0.0
        self.time_left = 0
        self.time_text = "00:00"
        self.display_time_text = "00:00"
        self.phase_text = "Ready"
        self.instruction_text = f"Press Start to begin {self.table_title}"
        self.session_start_time = None
        self._update_up_next()
        self._update_phase_color()
        if hasattr(self, "ids") and "progress_circle" in self.ids:
            self.ids.progress_circle.reset()

    def toggle_pause(self) -> None:
        if self.phase == "complete":
            self.reset_training()
            return
        if self.is_running:
            self.pause_training()
        else:
            self.start_training()

    def start_training(self) -> None:
        if not self.schedule:
            self.reload_schedule()
        self.preview_open = False
        self.is_running = True
        if self.phase == "ready":
            self.session_start_time = time.monotonic()
            self._paused_total = 0.0
            self._paused_at = None
            self._start_breathe_phase()
        elif self._paused_remaining is not None:
            if self._paused_at is not None:
                self._paused_total += max(0.0, time.monotonic() - self._paused_at)
                self._paused_at = None
            self._phase_deadline = time.monotonic() + self._paused_remaining
            self._paused_remaining = None
        if self.timer_event is None:
            self.timer_event = Clock.schedule_interval(self._update_timer, 0.1)

    def pause_training(self) -> None:
        self.is_running = False
        if self._paused_at is None and self.session_start_time is not None:
            self._paused_at = time.monotonic()
        if self._phase_deadline is not None:
            self._paused_remaining = max(0.0, self._phase_deadline - time.monotonic())
            self._phase_deadline = None
        if self.timer_event:
            Clock.unschedule(self.timer_event)
            self.timer_event = None

    def stop_training(self) -> None:
        if self.timer_event:
            Clock.unschedule(self.timer_event)
            self.timer_event = None
        self.reset_training(save_incomplete=True)

    def _current_round_spec(self) -> dict[str, int]:
        idx = max(0, min(len(self.schedule) - 1, int(self.current_round) - 1))
        return self.schedule[idx]

    def _start_breathe_phase(self) -> None:
        self.phase = "breathe"
        self.round_contractions = 0
        spec = self._current_round_spec()
        self._begin_phase(spec["breathe"])
        self.phase_text = "Breathe"
        self.instruction_text = "Slow, relaxed breaths — do not hyperventilate"
        self._update_up_next()
        self._update_phase_color()
        self._update_display(animate=False)

    def _start_hold_phase(self) -> None:
        self.phase = "hold"
        self.round_contractions = 0
        spec = self._current_round_spec()
        self._begin_phase(spec["hold"])
        self.phase_text = "Hold"
        self.instruction_text = "Stay relaxed — tap the circle on contractions"
        self._update_up_next()
        self._update_phase_color()
        self._update_display(animate=False)

    def _update_up_next(self) -> None:
        if not self.schedule:
            self.up_next_text = ""
            return
        if self.phase == "ready":
            summary = summarize_schedule(self.schedule)
            self.up_next_text = (
                f"{summary['total_rounds']} rounds  |  "
                f"Total {format_duration_human(summary['total_seconds'])}  |  "
                f"Apnea {format_duration_human(summary['total_apnea_seconds'])}"
            )
        elif self.phase == "breathe":
            spec = self._current_round_spec()
            self.up_next_text = f"Up next: Hold {format_mmss(spec['hold'])}"
        elif self.phase == "hold":
            if int(self.current_round) < len(self.schedule):
                nxt = self.schedule[int(self.current_round)]
                self.up_next_text = f"Up next: Breathe {format_mmss(nxt['breathe'])}"
            else:
                self.up_next_text = "Final hold — finish strong & relaxed"
        else:
            self.up_next_text = "Take 3-4 recovery hook breaths"

    def _complete_training(self) -> None:
        self.phase = "complete"
        self.is_running = False
        self._phase_deadline = None
        self._paused_remaining = None
        self.phase_text = "Complete!"
        self.instruction_text = f"Excellent work! {self.table_title} finished."
        self.time_text = "--:--"
        self.display_time_text = "--:--"
        self._update_up_next()
        self._update_phase_color()
        if self.timer_event:
            Clock.unschedule(self.timer_event)
            self.timer_event = None
        if hasattr(self, "ids") and "progress_circle" in self.ids:
            self.ids.progress_circle.set_progress(100, duration=0.3)

        if self.session_start_time is not None:
            self._save_session(
                duration=self._active_elapsed(),
                rounds_completed=len(self.schedule),
                completed=True,
            )
            self.session_start_time = None

    def _save_session(
        self, duration: float, rounds_completed: int, completed: bool
    ) -> None:
        try:
            with connection() as conn:
                sid = save_practice_session(
                    training_type=self.training_type,
                    duration_seconds=duration,
                    rounds_completed=rounds_completed,
                    parameters=self._session_parameters(),
                    completed=completed,
                    table_name=self.table_title,
                    conn=conn,
                )
                if self._contractions:
                    save_contractions(sid, self._contractions, conn=conn)
        except Exception:
            Logger.exception("%s: could not save session", self.__class__.__name__)
            show_toast("Could not save session")

    def _begin_phase(self, duration: int) -> None:
        self.time_left = int(duration)
        self.current_phase_duration = int(duration)
        if self.is_running:
            self._phase_deadline = time.monotonic() + duration
            self._paused_remaining = None
        else:
            self._phase_deadline = None
            self._paused_remaining = float(duration)

    def _update_timer(self, dt) -> None:
        if not self.is_running or self._phase_deadline is None:
            return

        time_left = max(0, math.ceil(self._phase_deadline - time.monotonic()))
        if time_left == self.time_left:
            return

        self.time_left = time_left

        if time_left == 0:
            self._next_phase()
            return

        self._update_display(animate=True)

        if self.phase == "breathe" and time_left <= 5:
            audio.play("countdown_tick")
            haptics.vibrate("tick")
        elif (
            self.phase == "hold"
            and time_left == 10
            and bool(prefs.get("table_10s_cue", True))
            and self.current_phase_duration >= 20
        ):
            audio.play("countdown_tick")
            haptics.vibrate("milestone")

    def _next_phase(self) -> None:
        if self.phase == "breathe":
            audio.play("hold_start")
            haptics.vibrate("phase")
            self._start_hold_phase()
        elif self.phase == "hold":
            self._completed_apnea_seconds += float(self.current_phase_duration)
            if int(self.current_round) >= len(self.schedule):
                audio.play("session_complete")
                haptics.vibrate("complete")
                self._complete_training()
            else:
                self.current_round += 1
                audio.play("breathe_start")
                haptics.vibrate("phase")
                self._start_breathe_phase()

    def _update_display(self, animate: bool = True) -> None:
        self.time_text = format_clock(self.time_left)
        self._sync_display_time()
        if (
            self.current_phase_duration > 0
            and hasattr(self, "ids")
            and "progress_circle" in self.ids
        ):
            progress = (
                (self.current_phase_duration - self.time_left)
                / self.current_phase_duration
                * 100
            )
            self.ids.progress_circle.set_progress(
                progress, duration=0.2 if animate else 0
            )

    def _update_phase_color(self) -> None:
        colors = {
            "ready": list(theme.text_muted),
            "breathe": [0.16, 0.66, 0.45, 1.0],
            "hold": list(self.accent_color),
            "complete": list(self.accent_color),
        }
        self.phase_color = colors.get(self.phase, list(theme.text_muted))


class CO2TableScreen(TableTrainingScreen):
    """CO2 Table: Fixed hold time with decreasing breathe intervals."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.training_type = "co2"
        self.table_title = "CO2 Table"
        self.accent_color = list(TRAINING_TYPES["co2"]["color"])

    def _build_schedule(self) -> list[dict[str, int]]:
        return build_co2_schedule(
            hold_time=int(prefs.get("co2_hold_time", 60)),
            initial_breathe=int(prefs.get("co2_initial_breathe", 120)),
            breathe_decrement=int(prefs.get("co2_breathe_decrement", 15)),
            rounds=int(prefs.get("co2_rounds", 8)),
        )

    def _session_parameters(self) -> dict[str, Any]:
        base = super()._session_parameters()
        base.update(
            {
                "hold_time": int(prefs.get("co2_hold_time", 60)),
                "initial_breathe_time": int(prefs.get("co2_initial_breathe", 120)),
                "breathe_decrement": int(prefs.get("co2_breathe_decrement", 15)),
            }
        )
        return base


class O2TableScreen(TableTrainingScreen):
    """O2 Table: Increasing hold time with fixed breathe intervals."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.training_type = "o2"
        self.table_title = "O2 Table"
        self.accent_color = list(TRAINING_TYPES["o2"]["color"])

    def _build_schedule(self) -> list[dict[str, int]]:
        return build_o2_schedule(
            initial_hold=int(prefs.get("o2_initial_hold", 30)),
            hold_increment=int(prefs.get("o2_hold_increment", 10)),
            breathe_time=int(prefs.get("o2_breathe_time", 120)),
            rounds=int(prefs.get("o2_rounds", 6)),
        )

    def _session_parameters(self) -> dict[str, Any]:
        base = super()._session_parameters()
        base.update(
            {
                "initial_hold_time": int(prefs.get("o2_initial_hold", 30)),
                "hold_increment": int(prefs.get("o2_hold_increment", 10)),
                "breathe_time": int(prefs.get("o2_breathe_time", 120)),
            }
        )
        return base


class CustomTableScreen(TableTrainingScreen):
    """Custom Table runner for built-in presets and user-defined tables."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.training_type = "custom"
        self.table_title = "Custom Table"
        self.accent_color = list(TRAINING_TYPES["custom"]["color"])
        self._custom_rounds: list[dict[str, int]] = [
            {"round": i + 1, "breathe": 60, "hold": 60} for i in range(6)
        ]

    def load_table(self, name: str, rounds: list[dict[str, Any]]) -> None:
        self.table_title = name or "Custom Table"
        self._custom_rounds = normalize_custom_rounds(rounds)
        self.reload_schedule()

    def _build_schedule(self) -> list[dict[str, int]]:
        return list(self._custom_rounds)

    def _session_parameters(self) -> dict[str, Any]:
        base = super()._session_parameters()
        base["rounds"] = self._custom_rounds
        return base
