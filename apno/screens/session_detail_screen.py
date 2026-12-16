"""Session detail screen with phase breakdown, notes, ratings, and deletion."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime

from kivy.app import App
from kivy.factory import Factory
from kivy.graphics import Color, Ellipse, Line, Rectangle, RoundedRectangle
from kivy.lang import Builder
from kivy.metrics import dp, sp
from kivy.properties import NumericProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.screenmanager import Screen
from kivy.uix.widget import Widget

from apno.domain.training import (
    compute_contraction_phases,
    format_mmss,
    get_training_info,
)
from apno.theme import theme
from apno.utils.database import (
    connection,
    delete_practice_session,
    get_best_free_duration,
    get_contractions_for_session,
    get_session_by_id,
    update_session_metadata,
)
from apno.utils.icons import icon
from apno.utils.toast import show_toast
from apno.widgets.dialogs import confirm_dialog, note_rating_dialog
from apno.widgets.styled_button import OutlinedButton
from apno.widgets.styled_card import StyledCard

Builder.load_string("""
#:import theme apno.theme.theme

<StatItem@BoxLayout>:
    orientation: "horizontal"
    size_hint_y: None
    height: dp(36)
    icon_text: ""
    icon_color: 0.4, 0.4, 0.4, 1
    stat_label: ""
    stat_value: ""

    Label:
        text: root.icon_text
        font_name: "Icons"
        font_size: sp(18)
        color: root.icon_color
        size_hint_x: None
        width: dp(32)

    Label:
        text: root.stat_label
        font_size: sp(14)
        color: theme.text_secondary
        text_size: self.size
        halign: "left"
        valign: "middle"

    Label:
        text: root.stat_value
        font_size: sp(14)
        bold: True
        color: theme.text_primary
        text_size: self.size
        halign: "right"
        valign: "middle"
        size_hint_x: None
        width: dp(175)


<SessionDetailScreen>:
    ScrollView:
        do_scroll_x: False
        bar_width: dp(4)

        BoxLayout:
            id: content
            orientation: "vertical"
            padding: dp(16)
            spacing: dp(12)
            size_hint_y: None
            height: self.minimum_height
""")


class _Divider(Widget):
    """Horizontal divider that properly redraws its Rectangle on layout changes."""

    def __init__(self, **kwargs):
        super().__init__(size_hint_y=None, height=dp(1), **kwargs)
        self.bind(pos=self._draw, size=self._draw)
        theme.bind(divider=self._draw)
        self._draw()

    def _draw(self, *_args):
        self.canvas.clear()
        with self.canvas:
            Color(*theme.divider)
            Rectangle(
                pos=(self.x + dp(32), self.y),
                size=(max(0, self.width - dp(40)), self.height),
            )


def _build_stat_item(icon_text: str, icon_color, stat_label: str, stat_value: str):
    item = Factory.StatItem()
    item.icon_text = icon_text
    item.icon_color = icon_color
    item.stat_label = stat_label
    item.stat_value = stat_value
    return item


def _make_card(padding=dp(14), spacing=dp(4), fixed_height: float | None = None):
    card = StyledCard(
        orientation="vertical",
        size_hint_y=None,
        padding=padding,
        spacing=spacing,
    )
    if fixed_height is not None:
        card.height = fixed_height
    else:
        card.bind(minimum_height=card.setter("height"))
    return card


class ContractionTimeline(Widget):
    """Visual timeline showing Easy Phase vs Struggle Phase and contraction dots."""

    def __init__(self, hold_duration, contractions, accent_color, **kwargs):
        super().__init__(**kwargs)
        self.hold_duration = float(hold_duration or 0)
        self.contractions = contractions
        self.accent_color = accent_color
        self.size_hint_y = None
        self.height = dp(52)
        self.bind(pos=self._draw, size=self._draw)
        theme.bind(divider=self._draw)

    def _draw(self, *_args):
        self.canvas.clear()
        if self.hold_duration <= 0 or self.width <= dp(32):
            return

        pad_x = dp(14)
        bar_y = self.y + self.height * 0.55
        bar_w = self.width - pad_x * 2
        bar_h = dp(6)
        dot_r = dp(5.5)

        first_frac = 1.0
        if self.contractions:
            first_t = float(self.contractions[0]["seconds_into_hold"])
            first_frac = max(0.0, min(1.0, first_t / self.hold_duration))

        with self.canvas:
            # Easy phase segment (calm green)
            Color(0.16, 0.66, 0.45, 0.85)
            RoundedRectangle(
                pos=(self.x + pad_x, bar_y - bar_h / 2),
                size=(bar_w * first_frac, bar_h),
                radius=[dp(3)],
            )
            # Struggle phase segment (warm amber)
            if first_frac < 1.0:
                Color(0.93, 0.56, 0.18, 0.85)
                RoundedRectangle(
                    pos=(self.x + pad_x + bar_w * first_frac, bar_y - bar_h / 2),
                    size=(bar_w * (1.0 - first_frac), bar_h),
                    radius=[dp(3)],
                )

            # Clamped contraction markers
            Color(*self.accent_color)
            for c in self.contractions:
                frac = max(
                    0.0, min(1.0, float(c["seconds_into_hold"]) / self.hold_duration)
                )
                x = self.x + pad_x + frac * bar_w
                Ellipse(pos=(x - dot_r, bar_y - dot_r), size=(dot_r * 2, dot_r * 2))

            # Start/end ticks
            Color(*theme.text_muted)
            Line(
                points=[self.x + pad_x, bar_y - dp(8), self.x + pad_x, bar_y + dp(8)],
                width=1,
            )
            Line(
                points=[
                    self.x + pad_x + bar_w,
                    bar_y - dp(8),
                    self.x + pad_x + bar_w,
                    bar_y + dp(8),
                ],
                width=1,
            )


class SessionDetailScreen(Screen):
    """Detail view for a single training session."""

    session_id = NumericProperty(0)

    def on_enter(self):
        self._load_session()

    def _load_session(self) -> None:
        content = self.ids.content
        content.clear_widgets()

        with connection() as conn:
            session = get_session_by_id(int(self.session_id), conn=conn)
            if not session:
                content.add_widget(
                    Label(
                        text="Session not found",
                        font_size=sp(16),
                        color=list(theme.text_muted),
                        size_hint_y=None,
                        height=dp(100),
                    )
                )
                return
            contractions = get_contractions_for_session(session["id"], conn=conn)
            best_free = (
                get_best_free_duration(conn=conn)
                if session["training_type"] == "free"
                else None
            )

        self._session = session
        ttype = session["training_type"]
        if ttype == "free":
            self._build_free_detail(content, session, contractions, best_free)
        else:
            self._build_table_detail(content, session, contractions)

        # Notes & Relaxation rating card
        self._build_notes_card(content, session)

        # Delete Session button
        del_btn = OutlinedButton(
            text="Delete Session",
            height=dp(44),
            border_color=list(theme.danger),
            use_theme_accent=False,
        )
        del_btn.bind(on_release=lambda *_: self._request_delete(session["id"]))
        content.add_widget(del_btn)
        content.add_widget(Widget(size_hint_y=None, height=dp(12)))

    def _section_label(self, text: str) -> Label:
        lbl = Label(
            text=text,
            font_size=sp(13),
            bold=True,
            color=list(theme.text_secondary),
            size_hint_y=None,
            height=dp(28),
            halign="left",
            valign="middle",
        )
        lbl.bind(size=lambda w, s: setattr(w, "text_size", s))
        return lbl

    def _format_datetime(self, dt_str: str | None) -> str:
        try:
            return datetime.fromisoformat(dt_str or "").strftime("%b %d, %Y · %I:%M %p")
        except (ValueError, TypeError):
            return dt_str or "Unknown"

    def _build_hero_card(
        self, content, value_text: str, label_text: str, color, is_best: bool = False
    ) -> None:
        card = _make_card(
            padding=dp(16), spacing=dp(4), fixed_height=dp(165) if is_best else dp(132)
        )
        card.add_widget(
            Label(
                text=value_text,
                font_size=sp(46),
                bold=True,
                color=color,
                size_hint_y=None,
                height=dp(58),
            )
        )
        card.add_widget(
            Label(
                text=label_text,
                font_size=sp(14),
                color=list(theme.text_secondary),
                size_hint_y=None,
                height=dp(22),
            )
        )
        if is_best:
            badge = BoxLayout(
                orientation="horizontal",
                size_hint=(None, None),
                size=(dp(145), dp(28)),
                pos_hint={"center_x": 0.5},
                spacing=dp(6),
            )
            badge.add_widget(
                Label(
                    text=icon("trophy"),
                    font_name="Icons",
                    font_size=sp(18),
                    color=(0.85, 0.65, 0.13, 1),
                    size_hint_x=None,
                    width=dp(24),
                )
            )
            badge.add_widget(
                Label(
                    text="Personal Best",
                    font_size=sp(14),
                    bold=True,
                    color=(0.85, 0.65, 0.13, 1),
                )
            )
            card.add_widget(badge)
        content.add_widget(card)

    def _build_info_card(self, content, items) -> None:
        card = _make_card(padding=(dp(14), dp(8)), spacing=0)
        for i, (icon_name, icon_color, label, value) in enumerate(items):
            card.add_widget(_build_stat_item(icon(icon_name), icon_color, label, value))
            if i < len(items) - 1:
                card.add_widget(_Divider())
        content.add_widget(card)

    def _build_free_detail(
        self, content, session: dict, contractions: list[dict], best_free: float | None
    ) -> None:
        duration = float(session.get("duration_seconds") or 0)
        completed = bool(session.get("completed", 1))
        accent = list(get_training_info("free")["color"])

        is_best = (
            completed and best_free is not None and abs(duration - best_free) < 0.1
        )
        self._build_hero_card(
            content, format_mmss(duration), "Free Hold", accent, is_best=is_best
        )

        status_icon = "check-circle" if completed else "alert-circle"
        status_color = list(theme.success if completed else theme.danger)
        self._build_info_card(
            content,
            [
                (
                    "calendar",
                    list(theme.text_secondary),
                    "Date",
                    self._format_datetime(session.get("completed_at")),
                ),
                (
                    status_icon,
                    status_color,
                    "Status",
                    "Completed" if completed else "Incomplete",
                ),
            ],
        )

        # Contraction & Phase Analysis
        content.add_widget(
            self._section_label(f"Contractions & Phases ({len(contractions)})")
        )
        if contractions and duration > 0:
            phases = compute_contraction_phases(
                duration, [c["seconds_into_hold"] for c in contractions]
            )
            card = _make_card(padding=(dp(10), dp(10)), spacing=dp(4))
            card.add_widget(ContractionTimeline(duration, contractions, accent))

            labels_row = BoxLayout(size_hint_y=None, height=dp(18), padding=(dp(14), 0))
            left = Label(
                text="0:00",
                font_size=sp(11),
                color=list(theme.text_muted),
                halign="left",
                text_size=(dp(44), None),
            )
            right = Label(
                text=format_mmss(duration),
                font_size=sp(11),
                color=list(theme.text_muted),
                halign="right",
                text_size=(dp(44), None),
                size_hint_x=None,
                width=dp(44),
            )
            labels_row.add_widget(left)
            labels_row.add_widget(Widget())
            labels_row.add_widget(right)
            card.add_widget(labels_row)

            stats = [
                (
                    "check-circle",
                    [0.16, 0.66, 0.45, 1],
                    "Easy Phase",
                    format_mmss(phases["easy_phase"]),
                ),
                (
                    "fire",
                    [0.93, 0.56, 0.18, 1],
                    "Struggle Phase",
                    format_mmss(phases["struggle_phase"]),
                ),
                (
                    "chart-timeline",
                    accent,
                    "First Contraction",
                    format_mmss(phases["first_contraction"]),
                ),
            ]
            if phases["avg_interval"] is not None:
                stats.append(
                    (
                        "timer-outline",
                        accent,
                        "Avg Interval",
                        f"{phases['avg_interval']:.0f}s",
                    )
                )
            for s_icon, s_col, s_lbl, s_val in stats:
                card.add_widget(_build_stat_item(icon(s_icon), s_col, s_lbl, s_val))
            content.add_widget(card)
        else:
            card = _make_card(padding=dp(14), fixed_height=dp(56))
            card.add_widget(
                Label(
                    text="No contractions recorded (100% Easy Phase)",
                    font_size=sp(13),
                    color=list(theme.text_muted),
                )
            )
            content.add_widget(card)

    def _build_table_detail(
        self, content, session: dict, contractions: list[dict]
    ) -> None:
        ttype = session["training_type"]
        info = get_training_info(ttype)
        accent = list(info["color"])
        params = session.get("parameters") or {}
        duration = float(session.get("duration_seconds") or 0)
        completed = bool(session.get("completed", 1))
        rounds = int(session.get("rounds_completed") or 0)
        total_rounds = int(params.get("total_rounds") or rounds or 1)
        label = session.get("table_name") or info["name"]

        self._build_hero_card(content, format_mmss(duration), label, accent)

        status_icon = "check-circle" if completed else "alert-circle"
        status_color = list(theme.success if completed else theme.danger)
        self._build_info_card(
            content,
            [
                (
                    "calendar",
                    list(theme.text_secondary),
                    "Date",
                    self._format_datetime(session.get("completed_at")),
                ),
                (
                    status_icon,
                    status_color,
                    "Status",
                    "Completed" if completed else "Incomplete",
                ),
                ("timer-outline", accent, "Rounds", f"{rounds}/{total_rounds}"),
            ],
        )

        # Training Parameters
        param_items = []
        if ttype == "co2":
            hold = params.get("hold_time", 60)
            init_b = params.get("initial_breathe_time", 120)
            dec = params.get("breathe_decrement", 15)
            final_b = max(15, int(init_b) - max(0, total_rounds - 1) * int(dec))
            param_items = [
                ("timer", accent, "Hold Time", format_mmss(hold)),
                (
                    "lungs",
                    [0.16, 0.66, 0.45, 1],
                    "Breathe",
                    f"{format_mmss(init_b)} -> {format_mmss(final_b)}",
                ),
                (
                    "minus",
                    list(theme.text_secondary),
                    "Decrement",
                    f"{int(dec)}s/round",
                ),
            ]
        elif ttype == "o2":
            init_h = params.get("initial_hold_time", 30)
            inc = params.get("hold_increment", 10)
            breathe = params.get("breathe_time", 120)
            final_h = int(init_h) + max(0, total_rounds - 1) * int(inc)
            param_items = [
                (
                    "timer",
                    accent,
                    "Hold",
                    f"{format_mmss(init_h)} -> {format_mmss(final_h)}",
                ),
                (
                    "plus",
                    list(theme.text_secondary),
                    "Increment",
                    f"+{int(inc)}s/round",
                ),
                ("lungs", [0.16, 0.66, 0.45, 1], "Breathe Time", format_mmss(breathe)),
            ]
        elif ttype in ("wonka", "nc"):
            holds = params.get("round_holds") or []
            if holds:
                avg_h = sum(holds) / len(holds)
                best_h = max(holds)
                param_items.append(("timer", accent, "Avg Hold", format_mmss(avg_h)))
                param_items.append(
                    ("trophy", accent, "Longest Hold", format_mmss(best_h))
                )
            if ttype == "wonka":
                param_items.append(
                    (
                        "flash",
                        accent,
                        "Post-1st Hold",
                        f"+{int(params.get('extra_hold_seconds', 30))}s",
                    )
                )
            param_items.append(
                (
                    "lungs",
                    [0.16, 0.66, 0.45, 1],
                    "Recovery",
                    format_mmss(params.get("rest_seconds", 60)),
                )
            )
        elif params.get("total_apnea_seconds"):
            param_items.append(
                (
                    "timer",
                    accent,
                    "Total Apnea",
                    format_mmss(params["total_apnea_seconds"]),
                )
            )

        if param_items:
            content.add_widget(self._section_label("Training Parameters"))
            self._build_info_card(content, param_items)

        # Per-round contractions (if logged during table holds)
        if contractions:
            by_round: dict[int, list[float]] = defaultdict(list)
            for c in contractions:
                by_round[int(c.get("round_number", 1))].append(
                    float(c["seconds_into_hold"])
                )
            content.add_widget(
                self._section_label(f"Contractions ({len(contractions)})")
            )
            round_items = [
                (
                    "chart-timeline",
                    accent,
                    f"Round {rnd}",
                    ", ".join(format_mmss(t) for t in times[:4])
                    + ("..." if len(times) > 4 else ""),
                )
                for rnd, times in sorted(by_round.items())
            ]
            self._build_info_card(content, round_items)

    def _build_notes_card(self, content, session: dict) -> None:
        content.add_widget(self._section_label("Notes & Feeling"))
        card = _make_card(padding=dp(14), spacing=dp(8))

        rating = session.get("rating")
        if rating:
            filled = icon("star") * int(rating)
            empty = icon("star-outline") * (5 - int(rating))
            stars_text = f"Relaxation: [font=Icons]{filled}{empty}[/font]"
        else:
            stars_text = "Relaxation: Not rated yet"
        notes = session.get("notes") or "No notes yet — tap Edit to add context."

        rating_lbl = Label(
            text=stars_text,
            markup=True,
            font_size=sp(14),
            bold=True,
            color=[0.95, 0.72, 0.18, 1.0] if rating else list(theme.text_muted),
            size_hint_y=None,
            height=dp(24),
            halign="left",
            valign="middle",
        )
        rating_lbl.bind(size=lambda w, s: setattr(w, "text_size", s))
        card.add_widget(rating_lbl)

        notes_lbl = Label(
            text=notes,
            font_size=sp(13.5),
            color=list(
                theme.text_primary if session.get("notes") else theme.text_muted
            ),
            size_hint_y=None,
            halign="left",
            valign="top",
        )
        notes_lbl.bind(
            width=lambda w, val: setattr(w, "text_size", (val, None)),
            texture_size=lambda w, ts: setattr(w, "height", max(dp(24), ts[1] + dp(4))),
        )
        card.add_widget(notes_lbl)

        edit_btn = OutlinedButton(text="Edit Notes & Rating", height=dp(40))
        edit_btn.bind(on_release=lambda *_: self._open_notes_editor(session))
        card.add_widget(edit_btn)

        content.add_widget(card)

    def _open_notes_editor(self, session: dict) -> None:
        def _on_save(notes_text: str, rating_val: int | None):
            update_session_metadata(session["id"], notes=notes_text, rating=rating_val)
            app = App.get_running_app()
            if app and app._screen_manager():
                app._screen_manager().get_screen("history_screen").mark_dirty()
            show_toast("Notes saved")
            self._load_session()

        note_rating_dialog(
            current_notes=session.get("notes"),
            current_rating=session.get("rating"),
            on_save=_on_save,
        )

    def _request_delete(self, session_id: int) -> None:
        def _do_delete():
            delete_practice_session(session_id)
            show_toast("Session deleted")
            app = App.get_running_app()
            if app and app._screen_manager():
                app._screen_manager().get_screen("history_screen").mark_dirty()
                app.change_screen("history_screen", "History")

        confirm_dialog(
            title="Delete Session?",
            message="This permanently removes the session and its contraction log.",
            confirm_text="Delete",
            destructive=True,
            on_confirm=_do_delete,
        )
