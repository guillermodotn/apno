"""Contraction-driven tables: Wonka Table and No-Contraction (NC) Table."""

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

from apno.domain.training import TRAINING_TYPES, format_clock, format_mmss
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

<ContractionTableScreen>:
    BoxLayout:
        orientation: "vertical"
        padding: dp(16)
        spacing: dp(8)

        # Mode switcher before Start (Wonka vs No-Contraction)
        BoxLayout:
            orientation: "horizontal"
            size_hint_y: None
            height: dp(38) if root.phase == "ready" else 0
            opacity: 1 if root.phase == "ready" else 0
            disabled: root.phase != "ready"
            spacing: dp(8)

            Button:
                text: "Wonka Table"
                font_size: sp(13)
                bold: root.mode == "wonka"
                background_normal: ""
                background_color: root.wonka_color if root.mode == "wonka" else theme.surface_alt
                color: (1, 1, 1, 1) if root.mode == "wonka" else theme.text_secondary
                on_release: root.set_mode("wonka")

            Button:
                text: "No-Contraction (NC)"
                font_size: sp(13)
                bold: root.mode == "nc"
                background_normal: ""
                background_color: root.nc_color if root.mode == "nc" else theme.surface_alt
                color: (1, 1, 1, 1) if root.mode == "nc" else theme.text_secondary
                on_release: root.set_mode("nc")

        # Quick parameter strip when ready
        BoxLayout:
            orientation: "horizontal"
            size_hint_y: None
            height: dp(34) if root.phase == "ready" else 0
            opacity: 1 if root.phase == "ready" else 0
            disabled: root.phase != "ready"
            spacing: dp(6)

            Button:
                text: f"Rounds: {root.total_rounds}"
                font_size: sp(12)
                background_normal: ""
                background_color: theme.surface_alt
                color: theme.text_primary
                on_release: root.cycle_rounds()

            Button:
                text: (f"+{root.extra_hold_seconds}s post-1st" if root.mode == "wonka" else f"Rest: {root.rest_seconds}s")
                font_size: sp(12)
                background_normal: ""
                background_color: theme.surface_alt
                color: theme.text_primary
                on_release: root.cycle_primary_param()

            Button:
                text: (f"Rest: {root.rest_seconds}s" if root.mode == "wonka" else "Stop at 1st urge")
                font_size: sp(12)
                background_normal: ""
                background_color: theme.surface_alt
                color: theme.text_secondary if root.mode == "nc" else theme.text_primary
                on_release: root.cycle_wonka_rest() if root.mode == "wonka" else None

        # Top status row: round counter + Sound & Blind Mode toggles
        BoxLayout:
            orientation: "horizontal"
            size_hint_y: None
            height: dp(34)
            spacing: dp(6)

            Label:
                text: f"Round {root.current_round} of {root.total_rounds}"
                font_size: sp(15)
                bold: True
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
                text: f"[font=Icons]{root.blind_icon}[/font]" + (" Blind" if root.blind_mode else "")
                markup: True
                font_size: sp(14)
                size_hint_x: None
                width: dp(82) if root.blind_mode else dp(40)
                background_normal: ""
                background_color: theme.accent_soft if root.blind_mode else theme.surface_alt
                color: theme.accent if root.blind_mode else theme.text_secondary
                on_release: root.toggle_blind_mode()

        Label:
            text: root.phase_text
            font_size: sp(26)
            bold: True
            color: root.phase_color
            size_hint_y: None
            height: dp(34)

        # Center tap circle
        RelativeLayout:
            id: circle_area
            size_hint_y: 1

            ProgressCircle:
                id: progress_circle
                size_hint: None, None
                size: min(self.parent.width, self.parent.height) * 0.78, min(self.parent.width, self.parent.height) * 0.78
                pos: (self.parent.width - self.width) / 2, (self.parent.height - self.height) / 2
                progress_color: root.phase_color

            Label:
                text: root.display_time_text
                font_size: sp(48) if not (root.blind_mode and root.phase in ("hold_open", "hold_extra")) else sp(26)
                bold: True
                color: theme.text_primary
                size_hint: None, None
                size: dp(220), dp(80)
                pos: (self.parent.width - self.width) / 2, (self.parent.height - self.height) / 2

        Label:
            text: root.instruction_text
            font_size: sp(13.5)
            color: theme.text_secondary
            size_hint_y: None
            height: dp(46)
            text_size: self.width, None
            halign: "center"
            valign: "middle"

        # Action buttons
        BoxLayout:
            orientation: "horizontal"
            size_hint_y: None
            height: dp(54)
            spacing: dp(14)
            padding: dp(8), 0

            OutlinedButton:
                text: "Stop"
                size_hint_x: 0.42
                on_release: root.request_stop()

            StyledButton:
                text: root.primary_button_text
                size_hint_x: 0.58
                on_release: root.on_primary_action()
""")  # noqa: E501


class ContractionTableScreen(Screen):
    """Contraction-driven Wonka and No-Contraction (NC) apnea tables."""

    mode = StringProperty("wonka")  # "wonka" or "nc"
    wonka_color = ListProperty(list(TRAINING_TYPES["wonka"]["color"]))
    nc_color = ListProperty(list(TRAINING_TYPES["nc"]["color"]))

    phase = StringProperty("ready")  # ready, breathe, hold_open, hold_extra, complete
    phase_text = StringProperty("Ready")
    time_text = StringProperty("00:00")
    display_time_text = StringProperty("00:00")
    instruction_text = StringProperty("")
    primary_button_text = StringProperty("Start Table")
    phase_color = ListProperty(list(TRAINING_TYPES["wonka"]["color"]))

    blind_mode = BooleanProperty(False)
    blind_icon = StringProperty(icon("eye"))
    sound_on = BooleanProperty(True)
    sound_icon = StringProperty(icon("volume-high"))

    current_round = NumericProperty(1)
    total_rounds = NumericProperty(6)
    extra_hold_seconds = NumericProperty(30)  # Wonka post-contraction hold
    rest_seconds = NumericProperty(15)  # 15s (1-breath) for Wonka, 60s for NC
    is_running = BooleanProperty(False)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.timer_event = None
        self.session_start_time: float | None = None
        self._phase_started_at: float | None = None
        self._phase_deadline: float | None = None
        self._paused_remaining: float | None = None
        self._paused_at: float | None = None
        self._paused_total: float = 0.0
        self._phase_duration: float = 0.0
        self._last_sec: int = -1
        self._round_holds: list[float] = []
        self._contractions: list[tuple[float, int]] = []
        self._round_first_contraction: float | None = None
        self._refresh_ready_copy()

    @property
    def is_session_active(self) -> bool:
        return self.phase in ("breathe", "hold_open", "hold_extra")

    def on_enter(self):
        self.blind_mode = bool(prefs.get("blind_mode_default", False))
        self._sync_blind_icon()
        self._sync_sound_icon()
        self.reset_training(save_incomplete=False)
        apply_keep_screen_on()

    def on_leave(self):
        self.stop_training()
        release_keep_screen_on()

    def on_app_pause(self):
        """Suspend countdown phases if backgrounded so cues don't fire unheard."""
        if not self.is_running:
            return
        if self.phase in ("breathe", "hold_extra") and self._phase_deadline is not None:
            self._paused_remaining = max(0.0, self._phase_deadline - time.monotonic())
            self._phase_deadline = None
            self._paused_at = time.monotonic()
            self._stop_timer()

    def on_app_resume(self):
        """Resume countdown or catch open-hold display up after returning."""
        if not self.is_running:
            return
        if self._paused_remaining is not None and self.phase in (
            "breathe",
            "hold_extra",
        ):
            if self._paused_at is not None:
                self._paused_total += max(0.0, time.monotonic() - self._paused_at)
                self._paused_at = None
            self._phase_deadline = time.monotonic() + self._paused_remaining
            self._paused_remaining = None
            if self.timer_event is None:
                self.timer_event = Clock.schedule_interval(self._tick_countdown, 0.1)
        elif self.phase == "hold_open":
            self._tick_open_hold(0)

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
        if self.blind_mode and self.phase in ("hold_open", "hold_extra"):
            self.display_time_text = "Holding..."
        else:
            self.display_time_text = self.time_text

    def confirm_exit(self, proceed_callback) -> bool:
        if not self.is_session_active:
            return False
        confirm_dialog(
            title="Stop Contraction Table?",
            message="Leaving now will save completed rounds as incomplete.",
            confirm_text="Stop & Leave",
            cancel_text="Stay",
            destructive=True,
            on_confirm=proceed_callback,
        )
        return True

    def set_mode(self, mode: str) -> None:
        if self.phase != "ready":
            return
        self.mode = "nc" if mode == "nc" else "wonka"
        self.rest_seconds = 60 if self.mode == "nc" else 15
        self.total_rounds = 8 if self.mode == "nc" else 6
        self._refresh_ready_copy()

    def cycle_rounds(self) -> None:
        options = [4, 6, 8, 10]
        cur = int(self.total_rounds)
        nxt = options[(options.index(cur) + 1) % len(options)] if cur in options else 6
        self.total_rounds = nxt
        self._refresh_ready_copy()

    def cycle_primary_param(self) -> None:
        if self.mode == "wonka":
            options = [15, 20, 30, 45, 60]
            cur = int(self.extra_hold_seconds)
            self.extra_hold_seconds = (
                options[(options.index(cur) + 1) % len(options)]
                if cur in options
                else 30
            )
        else:
            options = [30, 45, 60, 90, 120]
            cur = int(self.rest_seconds)
            self.rest_seconds = (
                options[(options.index(cur) + 1) % len(options)]
                if cur in options
                else 60
            )
        self._refresh_ready_copy()

    def cycle_wonka_rest(self) -> None:
        options = [10, 15, 20, 30]
        cur = int(self.rest_seconds)
        self.rest_seconds = (
            options[(options.index(cur) + 1) % len(options)] if cur in options else 15
        )
        self._refresh_ready_copy()

    def _accent(self) -> list[float]:
        return list(TRAINING_TYPES[self.mode]["color"])

    def _refresh_ready_copy(self) -> None:
        self.phase_color = self._accent()
        self.phase_text = "Wonka Table" if self.mode == "wonka" else "No-Contraction"
        if self.mode == "wonka":
            self.instruction_text = (
                f"Hold to 1st contraction -> +{int(self.extra_hold_seconds)}s -> "
                f"{int(self.rest_seconds)}s rest. Intense CO2: avoid stacking with "
                "a full CO2 table same day."
            )
        else:
            self.instruction_text = (
                "Hold comfortably until first urge/contraction, tap to finish "
                f"the round, then {int(self.rest_seconds)}s relaxed recovery."
            )
        self.primary_button_text = "Start Table"

    def on_touch_down(self, touch):
        area = self.ids.get("circle_area")
        if (
            self.phase == "hold_open"
            and area is not None
            and area.collide_point(*touch.pos)
        ):
            self.mark_first_contraction()
            return True
        return super().on_touch_down(touch)

    def on_primary_action(self) -> None:
        if self.phase == "ready":
            self._start_session()
        elif self.phase == "hold_open":
            self.mark_first_contraction()
        elif self.phase == "breathe":
            self._start_open_hold()
        elif self.phase == "complete":
            self.reset_training(save_incomplete=False)

    def _start_session(self) -> None:
        self.session_start_time = time.monotonic()
        self._paused_total = 0.0
        self._paused_at = None
        self._paused_remaining = None
        self._round_holds = []
        self._contractions = []
        self.current_round = 1
        self.is_running = True
        self._start_open_hold()

    def _start_open_hold(self) -> None:
        """Hold phase counting UP until the user taps on first contraction/urge."""
        self._stop_timer()
        audio.play("hold_start")
        haptics.vibrate("phase")
        self.phase = "hold_open"
        self._phase_started_at = time.monotonic()
        self._phase_deadline = None
        self._round_first_contraction = None
        self.phase_text = "Hold"
        self.phase_color = self._accent()
        if self.mode == "wonka":
            self.instruction_text = "Tap the circle on your FIRST contraction"
            self.primary_button_text = "1st Contraction!"
        else:
            self.instruction_text = "Tap the circle at your first urge to end hold"
            self.primary_button_text = "End Hold (1st Urge)"
        self._sync_display_time()
        if hasattr(self, "ids") and "progress_circle" in self.ids:
            self.ids.progress_circle.set_progress(0, duration=0)
        self.timer_event = Clock.schedule_interval(self._tick_open_hold, 0.1)

    def mark_first_contraction(self) -> None:
        """Handle the diver tapping at their first contraction/urge."""
        if self.phase != "hold_open" or self._phase_started_at is None:
            return
        elapsed = time.monotonic() - self._phase_started_at
        audio.play("contraction_tap")
        haptics.vibrate("tap")
        if hasattr(self, "ids") and "progress_circle" in self.ids:
            self.ids.progress_circle.pulse_feedback()
        self._round_first_contraction = elapsed
        self._contractions.append((round(elapsed, 2), int(self.current_round)))

        if self.mode == "wonka":
            self._start_wonka_extra(int(self.extra_hold_seconds))
        else:
            self._round_holds.append(round(elapsed, 2))
            self._finish_round()

    def _start_wonka_extra(self, seconds: int) -> None:
        self._stop_timer()
        self.phase = "hold_extra"
        self._phase_duration = float(seconds)
        self._phase_deadline = time.monotonic() + seconds
        self._last_sec = seconds + 1
        self.phase_text = f"Hold +{seconds}s"
        self.phase_color = [0.89, 0.30, 0.25, 1.0]
        self.instruction_text = "Relax through contractions — countdown running"
        self.primary_button_text = "Holding..."
        self._tick_countdown(0)
        self.timer_event = Clock.schedule_interval(self._tick_countdown, 0.1)

    def _start_breathe(self) -> None:
        self._stop_timer()
        audio.play("breathe_start")
        haptics.vibrate("phase")
        secs = int(self.rest_seconds)
        self.phase = "breathe"
        self._phase_duration = float(secs)
        self._phase_deadline = time.monotonic() + secs
        self._last_sec = secs + 1
        self.phase_text = "Breathe"
        self.phase_color = [0.16, 0.66, 0.45, 1.0]
        self.instruction_text = (
            "One deep recovery breath — next hold soon"
            if self.mode == "wonka"
            else "Slow, calm recovery breathing"
        )
        self.primary_button_text = "Start Next Hold"
        self._tick_countdown(0)
        self.timer_event = Clock.schedule_interval(self._tick_countdown, 0.1)

    def _finish_round(self) -> None:
        if int(self.current_round) >= int(self.total_rounds):
            self._complete_training()
        else:
            self.current_round += 1
            self._start_breathe()

    def _tick_open_hold(self, dt) -> None:
        if self._phase_started_at is None:
            return
        elapsed = time.monotonic() - self._phase_started_at
        self.time_text = format_clock(elapsed)
        self._sync_display_time()
        if hasattr(self, "ids") and "progress_circle" in self.ids:
            self.ids.progress_circle.set_progress(
                min(100.0, (elapsed % 60.0) / 60.0 * 100.0), duration=0
            )

    def _tick_countdown(self, dt) -> None:
        if self._phase_deadline is None:
            return
        remaining = max(0, math.ceil(self._phase_deadline - time.monotonic()))
        if remaining == self._last_sec:
            return
        self._last_sec = remaining
        self.time_text = format_clock(remaining)
        self._sync_display_time()

        if (
            self._phase_duration > 0
            and hasattr(self, "ids")
            and "progress_circle" in self.ids
        ):
            pct = ((self._phase_duration - remaining) / self._phase_duration) * 100
            self.ids.progress_circle.set_progress(pct, duration=0.2)

        if remaining == 0:
            if self.phase == "hold_extra":
                total_hold = (self._round_first_contraction or 0.0) + float(
                    self.extra_hold_seconds
                )
                self._round_holds.append(round(total_hold, 2))
                self._finish_round()
            elif self.phase == "breathe":
                self._start_open_hold()
        elif self.phase == "breathe" and remaining <= 3:
            audio.play("countdown_tick")
            haptics.vibrate("tick")

    def _active_elapsed(self) -> float:
        if self.session_start_time is None:
            return 0.0
        now = self._paused_at if self._paused_at is not None else time.monotonic()
        return max(0.0, now - self.session_start_time - self._paused_total)

    def _complete_training(self) -> None:
        self._stop_timer()
        audio.play("session_complete")
        haptics.vibrate("complete")
        self.phase = "complete"
        self.is_running = False
        self.phase_text = "Complete!"
        self.phase_color = self._accent()
        avg_h = (
            sum(self._round_holds) / len(self._round_holds) if self._round_holds else 0
        )
        self.time_text = format_mmss(avg_h)
        self.display_time_text = self.time_text
        self.instruction_text = (
            f"Avg hold {format_mmss(avg_h)} across {len(self._round_holds)} rounds. "
            "Take 3-4 recovery hook breaths."
        )
        self.primary_button_text = "New Table"
        if hasattr(self, "ids") and "progress_circle" in self.ids:
            self.ids.progress_circle.set_progress(100, duration=0.3)

        if self.session_start_time is not None:
            self._save_session(
                duration=self._active_elapsed(),
                rounds_completed=len(self._round_holds),
                completed=True,
            )
            self.session_start_time = None

    def request_stop(self) -> None:
        if not self.is_session_active:
            self.stop_training()
            return
        confirm_dialog(
            title="Stop Contraction Table?",
            message="Completed rounds will be saved as an incomplete session.",
            confirm_text="Stop",
            cancel_text="Keep Going",
            destructive=True,
            on_confirm=self.stop_training,
        )

    def stop_training(self) -> None:
        self._stop_timer()
        self.reset_training(save_incomplete=True)

    def reset_training(self, save_incomplete: bool = False) -> None:
        if (
            save_incomplete
            and self.session_start_time is not None
            and self.phase not in ("ready", "complete")
            and self._round_holds
        ):
            self._save_session(
                duration=self._active_elapsed(),
                rounds_completed=len(self._round_holds),
                completed=False,
            )

        self._stop_timer()
        self.phase = "ready"
        self.is_running = False
        self.current_round = 1
        self.time_text = "00:00"
        self.display_time_text = "00:00"
        self.session_start_time = None
        self._phase_started_at = None
        self._phase_deadline = None
        self._paused_remaining = None
        self._paused_at = None
        self._paused_total = 0.0
        self._round_holds = []
        self._contractions = []
        self._refresh_ready_copy()
        if hasattr(self, "ids") and "progress_circle" in self.ids:
            self.ids.progress_circle.reset()

    def _save_session(
        self, duration: float, rounds_completed: int, completed: bool
    ) -> None:
        try:
            with connection() as conn:
                sid = save_practice_session(
                    training_type=self.mode,
                    duration_seconds=duration,
                    rounds_completed=rounds_completed,
                    parameters={
                        "total_rounds": int(self.total_rounds),
                        "extra_hold_seconds": int(self.extra_hold_seconds),
                        "rest_seconds": int(self.rest_seconds),
                        "round_holds": self._round_holds,
                        "total_apnea_seconds": sum(self._round_holds),
                    },
                    completed=completed,
                    table_name=(
                        "Wonka Table" if self.mode == "wonka" else "No-Contraction"
                    ),
                    conn=conn,
                )
                if self._contractions:
                    save_contractions(sid, self._contractions, conn=conn)
        except Exception:
            Logger.exception("ContractionTableScreen: could not save session")
            show_toast("Could not save session")

    def _stop_timer(self) -> None:
        if self.timer_event:
            Clock.unschedule(self.timer_event)
            self.timer_event = None
