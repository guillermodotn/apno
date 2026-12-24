"""Free Hold screen with Blind Mode, prep countdown, milestones, and recovery."""

from __future__ import annotations

import math
import time

from kivy.clock import Clock
from kivy.lang import Builder
from kivy.logger import Logger
from kivy.properties import (
    BooleanProperty,
    ListProperty,
    NumericProperty,
    StringProperty,
)
from kivy.uix.screenmanager import Screen

from apno.domain.training import MIN_SAVEABLE_HOLD_SECONDS, format_mmss
from apno.utils import audio, haptics
from apno.utils.database import (
    connection,
    get_best_free_duration,
    save_contractions,
    save_practice_session,
)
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

<FreeScreen>:
    BoxLayout:
        orientation: "vertical"
        padding: dp(16)
        spacing: dp(8)

        # Top row: session hold count + Sound & Blind Mode toggles
        BoxLayout:
            orientation: "horizontal"
            size_hint_y: None
            height: dp(36)
            spacing: dp(6)

            Label:
                text: f"Hold #{root.hold_count}" if root.hold_count > 0 else "Free Hold"
                font_size: sp(15)
                color: theme.text_secondary
                text_size: self.size
                halign: "left"
                valign: "middle"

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
                text: f"[font=Icons]{root.blind_icon}[/font]" + (" Blind" if root.blind_mode else " Visible")
                markup: True
                font_size: sp(14)
                size_hint_x: None
                width: dp(104)
                background_normal: ""
                background_color: theme.accent_soft if root.blind_mode else theme.surface_alt
                color: theme.accent if root.blind_mode else theme.text_secondary
                on_release: root.toggle_blind_mode()

        # Phase indicator
        Label:
            text: root.phase_text
            font_size: sp(22) if len(root.phase_text) > 14 else sp(26)
            bold: True
            color: root.phase_color
            size_hint_y: None
            height: dp(40)
            text_size: self.width, None
            halign: "center"
            valign: "middle"
            shorten: True
            shorten_from: "right"

        RelativeLayout:
            id: chrono_area
            size_hint_y: 1

            ProgressCircle:
                id: progress_circle
                size_hint: None, None
                size: min(self.parent.width, self.parent.height) * 0.76, min(self.parent.width, self.parent.height) * 0.76
                pos: (self.parent.width - self.width) / 2, (self.parent.height - self.height) / 2
                progress_color: root.phase_color

            Label:
                text: root.display_time_text
                font_size: sp(50) if not (root.blind_mode and root.is_holding) else sp(26)
                bold: True
                color: theme.text_primary
                size_hint: None, None
                size: dp(220), dp(80)
                pos: (self.parent.width - self.width) / 2, (self.parent.height - self.height) / 2

        # Contraction counter
        Label:
            text: f"Contractions: {root.contraction_count}" if root.is_holding else ""
            font_size: sp(16)
            bold: True
            color: 0.93, 0.56, 0.18, 1
            size_hint_y: None
            height: dp(28)
            opacity: 1 if root.is_holding else 0

        # Best time display
        BoxLayout:
            orientation: "horizontal"
            size_hint_y: None
            height: dp(24)
            spacing: dp(16)
            padding: dp(8), 0

            Label:
                text: root.best_time_text
                font_size: sp(14)
                bold: True
                color: theme.text_secondary

            Label:
                text: root.alltime_best_text
                font_size: sp(14)
                bold: True
                color: theme.success

        # Instruction text
        Label:
            text: root.instruction_text
            font_size: sp(14)
            color: theme.text_secondary
            size_hint_y: None
            height: dp(38)
            text_size: self.width, None
            halign: "center"
            valign: "middle"

        # Control buttons
        BoxLayout:
            orientation: "horizontal"
            size_hint_y: None
            height: dp(54)
            spacing: dp(14)
            padding: dp(8), 0

            OutlinedButton:
                text: "Skip Recovery" if root.phase == "recovery" else "Reset"
                size_hint_x: 0.45
                on_release: root.on_secondary_action()

            StyledButton:
                text: root.button_text
                size_hint_x: 0.55
                on_release: root.toggle_hold()
""")  # noqa: E501


class FreeScreen(Screen):
    """Free Hold: Practice breath holds with contractions, Blind Mode & recovery."""

    time_text = StringProperty("00:00")
    display_time_text = StringProperty("00:00")
    phase = StringProperty("ready")  # ready, prep, hold, recovery
    phase_text = StringProperty("Ready")
    instruction_text = StringProperty("Tap Start when you're ready to hold")
    best_time_text = StringProperty("Session: --:--")
    alltime_best_text = StringProperty("All-time: --:--")
    button_text = StringProperty("Start Hold")
    phase_color = ListProperty([0.47, 0.38, 0.85, 1.0])

    blind_mode = BooleanProperty(False)
    blind_icon = StringProperty(icon("eye"))
    sound_on = BooleanProperty(True)
    sound_icon = StringProperty(icon("volume-high"))

    hold_count = NumericProperty(0)
    is_holding = BooleanProperty(False)
    elapsed_time = NumericProperty(0)
    best_time = NumericProperty(0)
    alltime_best = NumericProperty(0)
    contraction_count = NumericProperty(0)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.timer_event = None
        self._hold_started_at: float | None = None
        self._countdown_deadline: float | None = None
        self._countdown_duration: float = 0.0
        self._last_countdown_sec: int = -1
        self._last_milestone: int = 0
        self.contractions: list[float] = []
        self.session_id: int | None = None
        self._update_phase_color()

    @property
    def is_session_active(self) -> bool:
        """True while a prep countdown or hold is actively running."""
        return self.is_holding or self.phase == "prep"

    def on_enter(self):
        self.blind_mode = bool(prefs.get("blind_mode_default", False))
        self._sync_blind_icon()
        self._sync_sound_icon()
        self._load_alltime_best()
        self._reset_display()
        apply_keep_screen_on()

    def on_leave(self):
        if self.is_holding:
            self._end_hold(silent=True, start_recovery=False)
        else:
            self._stop_timer()
            if self.phase in ("prep", "recovery"):
                self._reset_display()
        release_keep_screen_on()

    def on_app_pause(self):
        """Hold runs against the monotonic clock; nothing to suspend."""

    def on_app_resume(self):
        if self.is_holding:
            self._tick()

    def confirm_exit(self, proceed_callback) -> bool:
        """Ask before leaving mid-hold; returns True if confirmation modal opened."""
        if not self.is_session_active:
            return False
        confirm_dialog(
            title="End current hold?",
            message="Leaving now will finish and save your active breath hold.",
            confirm_text="End & Leave",
            cancel_text="Stay",
            on_confirm=proceed_callback,
        )
        return True

    def toggle_sound(self):
        prefs.update(sound_enabled=not bool(prefs.get("sound_enabled", True)))
        self._sync_sound_icon()

    def _sync_sound_icon(self):
        self.sound_on = bool(prefs.get("sound_enabled", True))
        self.sound_icon = icon("volume-high" if self.sound_on else "volume-off")

    def toggle_blind_mode(self):
        self.blind_mode = not self.blind_mode
        self._sync_blind_icon()
        self._sync_display_time()

    def _sync_blind_icon(self):
        self.blind_icon = icon("eye-off" if self.blind_mode else "eye")

    def _sync_display_time(self):
        if self.blind_mode and self.is_holding:
            self.display_time_text = "Holding..."
        else:
            self.display_time_text = self.time_text

    def on_touch_down(self, touch):
        """Record a contraction when tapping the timer circle during a hold."""
        chrono_area = self.ids.get("chrono_area")
        if (
            self.is_holding
            and chrono_area is not None
            and chrono_area.collide_point(*touch.pos)
        ):
            self.record_contraction()
            return True
        return super().on_touch_down(touch)

    def _reset_display(self):
        self._stop_timer()
        self.phase = "ready"
        self.is_holding = False
        self._hold_started_at = None
        self._countdown_deadline = None
        self.elapsed_time = 0
        self.time_text = "00:00"
        self.display_time_text = "00:00"
        self.phase_text = "Ready"
        self.instruction_text = "Tap Start when you're ready to hold"
        self.button_text = "Start Hold"
        self._update_phase_color()
        if hasattr(self, "ids") and "progress_circle" in self.ids:
            self.ids.progress_circle.reset()

    def on_secondary_action(self):
        if self.phase == "recovery":
            self._reset_display()
        elif self.is_holding:
            confirm_dialog(
                title="Reset session?",
                message=(
                    "This will stop your active hold and clear the session counter."
                ),
                confirm_text="Reset",
                destructive=True,
                on_confirm=self.reset_session,
            )
        else:
            self.reset_session()

    def reset_session(self):
        """Full reset including hold count and session best time."""
        self._stop_timer()
        self.hold_count = 0
        self.best_time = 0
        self.best_time_text = "Session: --:--"
        self.contractions = []
        self.contraction_count = 0
        self.session_id = None
        self._reset_display()

    def _load_alltime_best(self):
        best = get_best_free_duration()
        if best is not None:
            self.alltime_best = best
            self._update_alltime_best_display()
        else:
            self.alltime_best = 0
            self.alltime_best_text = "All-time: --:--"

    def toggle_hold(self):
        """Start, cancel prep, stop hold, or start next hold from recovery."""
        if self.is_holding:
            self._end_hold()
        elif self.phase == "prep":
            self._reset_display()
        else:
            prep = int(prefs.get("prep_countdown", 0) or 0)
            if prep > 0 and self.phase != "recovery":
                self._start_prep(prep)
            else:
                self._start_hold()

    def _start_prep(self, seconds: int):
        """Run an optional pre-hold breathing lead-in countdown."""
        self._stop_timer()
        self.phase = "prep"
        self.is_holding = False
        self._countdown_duration = float(seconds)
        self._countdown_deadline = time.monotonic() + seconds
        self._last_countdown_sec = seconds + 1
        self.phase_text = "Prepare"
        self.instruction_text = "Take a calm, full final breath..."
        self.button_text = "Cancel"
        self._update_phase_color()
        self._tick_countdown(0)
        self.timer_event = Clock.schedule_interval(self._tick_countdown, 0.1)

    def _start_hold(self):
        """Begin a breath hold."""
        if self.is_holding:
            return
        audio.play("hold_start")
        haptics.vibrate("phase")
        self.phase = "hold"
        self.is_holding = True
        self.elapsed_time = 0
        self.hold_count += 1
        self.contractions = []
        self.contraction_count = 0
        self.session_id = None
        self._last_milestone = 0
        self.phase_text = "Holding..."
        self.instruction_text = "Tap the circle whenever you feel a contraction"
        self.button_text = "Stop Hold"
        self._update_phase_color()
        self._hold_started_at = time.monotonic()
        self._sync_display_time()
        self._stop_timer()
        self.timer_event = Clock.schedule_interval(self._update_timer, 0.1)

    def record_contraction(self):
        """Record a contraction during the current hold."""
        if not self.is_holding:
            return
        audio.play("contraction_tap")
        haptics.vibrate("tap")
        self.contractions.append(self._measure_elapsed())
        self.contraction_count = len(self.contractions)
        if hasattr(self, "ids") and "progress_circle" in self.ids:
            self.ids.progress_circle.pulse_feedback()

    def _end_hold(self, silent: bool = False, start_recovery: bool = True):
        """End the current breath hold and optionally enter Recovery Breathing."""
        if not silent:
            audio.play("breathe_start")
            haptics.vibrate("phase")
        self.elapsed_time = self._measure_elapsed()
        self._stop_timer()
        self._hold_started_at = None
        self.is_holding = False
        self._update_time_display()
        self._sync_display_time()

        # Guard against accidental start/stop taps under 3 seconds.
        if self.elapsed_time < MIN_SAVEABLE_HOLD_SECONDS:
            self.hold_count = max(0, self.hold_count - 1)
            self.phase = "ready"
            self.phase_text = "Ready"
            self.button_text = "Start Hold"
            self.instruction_text = "Tap Start when you're ready to hold"
            self._update_phase_color()
            if not silent:
                show_toast("Hold under 3s not saved")
            return

        is_new_session_best = self.elapsed_time > self.best_time
        is_new_alltime_best = self.elapsed_time > self.alltime_best

        self._save_hold(is_new_session_best, is_new_alltime_best)

        if is_new_session_best:
            self.best_time = self.elapsed_time
            self._update_best_time_display()

        if is_new_alltime_best:
            self.alltime_best = self.elapsed_time
            self._update_alltime_best_display()
            prefs.refresh_from_new_pb()
            summary_phase = "New Personal Best!"
            summary_inst = f"Personal record: {format_mmss(self.elapsed_time)}!"
        elif is_new_session_best:
            summary_phase = "New Session Best!"
            summary_inst = "Great hold! Take 3-4 calm recovery hook breaths."
        else:
            summary_phase = "Hold Complete"
            c_txt = (
                f" ({len(self.contractions)} contractions)" if self.contractions else ""
            )
            summary_inst = (
                f"{format_mmss(self.elapsed_time)}{c_txt} — recover smoothly."
            )

        recovery_sec = int(prefs.get("recovery_duration", 0) or 0)
        if start_recovery and recovery_sec > 0 and not silent:
            recovery_headline = (
                summary_phase
                if (is_new_alltime_best or is_new_session_best)
                else "Recover"
            )
            self._start_recovery(recovery_sec, recovery_headline)
        else:
            self.phase = "ready"
            self.phase_text = summary_phase
            self.instruction_text = summary_inst
            self.button_text = "Start Hold"
            self._update_phase_color()
            if hasattr(self, "ids") and "progress_circle" in self.ids:
                self.ids.progress_circle.set_progress(100, duration=0.25)

    def _start_recovery(self, seconds: int, headline: str):
        """Run a short guided hook-breath recovery countdown after a hold."""
        self.phase = "recovery"
        self._countdown_duration = float(seconds)
        self._countdown_deadline = time.monotonic() + seconds
        self._last_countdown_sec = seconds + 1
        self.phase_text = headline
        self.instruction_text = (
            f"Held {format_mmss(self.elapsed_time)} — take 3-4 slow hook breaths"
        )
        self.button_text = "Hold Again"
        self._update_phase_color()
        self._tick_countdown(0)
        self.timer_event = Clock.schedule_interval(self._tick_countdown, 0.1)

    def _tick_countdown(self, dt):
        """Update prep or recovery countdowns from the monotonic clock."""
        if self._countdown_deadline is None:
            return
        remaining = max(0, math.ceil(self._countdown_deadline - time.monotonic()))
        if remaining == self._last_countdown_sec:
            return
        self._last_countdown_sec = remaining
        mins, secs = divmod(remaining, 60)
        self.time_text = f"{mins:02}:{secs:02}"
        self.display_time_text = self.time_text

        if (
            self._countdown_duration > 0
            and hasattr(self, "ids")
            and "progress_circle" in self.ids
        ):
            pct = (
                (self._countdown_duration - remaining) / self._countdown_duration
            ) * 100
            self.ids.progress_circle.set_progress(pct, duration=0.2)

        if remaining == 0:
            self._stop_timer()
            self._countdown_deadline = None
            if self.phase == "prep":
                self._start_hold()
            elif self.phase == "recovery":
                self.phase = "ready"
                self.phase_text = "Recovered"
                self.instruction_text = "Ready for your next breath hold"
                self.button_text = "Start Hold"
                self._update_phase_color()
                if hasattr(self, "ids") and "progress_circle" in self.ids:
                    self.ids.progress_circle.set_progress(100, duration=0.2)
        elif self.phase == "prep" and remaining <= 3:
            audio.play("countdown_tick")
            haptics.vibrate("tick")

    def _save_hold(self, is_new_session_best: bool, is_new_alltime_best: bool) -> None:
        """Persist the finished hold and its contractions."""
        try:
            with connection() as conn:
                self.session_id = save_practice_session(
                    training_type="free",
                    duration_seconds=self.elapsed_time,
                    rounds_completed=1,
                    parameters={
                        "hold_number": self.hold_count,
                        "hold_time": self.elapsed_time,
                        "total_apnea_seconds": self.elapsed_time,
                        "is_session_best": is_new_session_best,
                        "is_alltime_best": is_new_alltime_best,
                        "contraction_count": len(self.contractions),
                        "blind_mode": self.blind_mode,
                    },
                    completed=True,
                    conn=conn,
                )
                save_contractions(self.session_id, self.contractions, conn=conn)
        except Exception:
            Logger.exception("FreeScreen: could not save the hold")
            self.session_id = None
            show_toast("Could not save this hold")

    def _stop_timer(self):
        if self.timer_event:
            Clock.unschedule(self.timer_event)
            self.timer_event = None

    def _measure_elapsed(self) -> float:
        if self._hold_started_at is None:
            return float(self.elapsed_time)
        return time.monotonic() - self._hold_started_at

    def _tick(self):
        self.elapsed_time = self._measure_elapsed()
        self._update_time_display()
        self._sync_display_time()
        self._update_progress()
        self._update_phase_color()
        self._check_milestone()

    def _check_milestone(self):
        interval = int(prefs.get("milestone_interval", 0) or 0)
        if interval <= 0:
            return
        bucket = int(self.elapsed_time) // interval
        if bucket > self._last_milestone:
            self._last_milestone = bucket
            audio.play("countdown_tick")
            haptics.vibrate("milestone")

    def _update_timer(self, dt):
        self._tick()

    def _update_time_display(self):
        total_seconds = int(self.elapsed_time)
        mins, secs = divmod(total_seconds, 60)
        tenths = int((self.elapsed_time - total_seconds) * 10)
        if mins > 0:
            self.time_text = f"{mins:02}:{secs:02}"
        else:
            self.time_text = f"{secs:02}.{tenths}"

    def _update_best_time_display(self):
        self.best_time_text = f"Session: {format_mmss(self.best_time)}"

    def _update_alltime_best_display(self):
        self.alltime_best_text = f"All-time: {format_mmss(self.alltime_best)}"

    def _update_progress(self):
        if not hasattr(self, "ids") or "progress_circle" not in self.ids:
            return

        target_time = self.alltime_best if self.alltime_best > 0 else 60
        circle = self.ids.progress_circle

        if self.elapsed_time <= target_time:
            progress = (self.elapsed_time / target_time) * 100
            circle.set_progress(min(100, progress), duration=0)
            circle.set_overlay(0, duration=0)
        else:
            circle.set_progress(100, duration=0)
            overtime = self.elapsed_time - target_time
            overlay = (overtime % target_time) / target_time * 100
            circle.set_overlay(overlay, duration=0)

    def _update_phase_color(self):
        if self.phase == "hold":
            if self.elapsed_time < 30:
                self.phase_color = [0.16, 0.66, 0.45, 1.0]
            elif self.elapsed_time < 60:
                self.phase_color = [0.92, 0.68, 0.18, 1.0]
            elif self.elapsed_time < 90:
                self.phase_color = [0.93, 0.50, 0.18, 1.0]
            else:
                self.phase_color = [0.88, 0.30, 0.30, 1.0]
        elif self.phase in ("prep", "recovery"):
            self.phase_color = [0.16, 0.66, 0.45, 1.0]
        else:
            self.phase_color = [0.47, 0.38, 0.85, 1.0]
