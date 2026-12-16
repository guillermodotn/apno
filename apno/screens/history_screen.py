"""History screen with filter chips, date filter, and preserved scroll state."""

from __future__ import annotations

from datetime import datetime

from kivy.app import App
from kivy.factory import Factory
from kivy.lang import Builder
from kivy.metrics import dp, sp
from kivy.properties import StringProperty
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.screenmanager import Screen

from apno.domain.training import format_duration_human, get_training_info
from apno.theme import theme
from apno.utils.database import (
    connection,
    get_best_free_duration,
    get_contraction_counts,
    get_practice_sessions,
)
from apno.utils.icons import icon

Builder.load_string("""
#:import theme apno.theme.theme
#:import ClickableCard apno.widgets.styled_card.ClickableCard

<HistoryEntry@ClickableCard>:
    orientation: "horizontal"
    size_hint_y: None
    height: dp(82)
    spacing: dp(12)
    padding: dp(14), dp(10)
    session_id: 0
    training_type: ""
    completed_at: ""
    duration_text: ""
    rounds_text: ""
    icon_color: 0.5, 0.5, 0.5, 1
    icon_name: ""

    Label:
        text: root.icon_name
        font_name: "Icons"
        font_size: sp(30)
        color: root.icon_color
        size_hint: None, None
        size: dp(42), dp(42)
        pos_hint: {"center_y": 0.5}

    BoxLayout:
        orientation: "vertical"
        spacing: dp(3)

        Label:
            text: root.training_type
            markup: True
            font_size: sp(15)
            bold: True
            color: theme.text_primary
            text_size: self.size
            halign: "left"
            valign: "bottom"
            size_hint_y: 0.5

        Label:
            text: root.completed_at
            font_size: sp(12)
            color: theme.text_secondary
            text_size: self.size
            halign: "left"
            valign: "top"
            size_hint_y: 0.5

    BoxLayout:
        orientation: "vertical"
        size_hint_x: None
        width: dp(108)
        spacing: dp(2)

        Label:
            text: root.duration_text
            font_size: sp(14)
            bold: True
            color: theme.text_primary
            text_size: self.size
            halign: "right"
            valign: "bottom"
            size_hint_y: 0.5

        Label:
            text: root.rounds_text
            font_size: sp(11.5)
            color: theme.text_muted
            text_size: self.size
            halign: "right"
            valign: "top"
            size_hint_y: 0.5


<HistoryScreen>:
    BoxLayout:
        orientation: "vertical"

        # Filter chips row
        ScrollView:
            size_hint_y: None
            height: dp(46)
            do_scroll_y: False
            bar_width: 0

            BoxLayout:
                id: chips_row
                orientation: "horizontal"
                size_hint_x: None
                width: self.minimum_width
                padding: dp(12), dp(6)
                spacing: dp(8)

        # Optional active date filter banner (from heatmap tap)
        BoxLayout:
            orientation: "horizontal"
            size_hint_y: None
            height: dp(34) if root.active_date else 0
            opacity: 1 if root.active_date else 0
            disabled: not bool(root.active_date)
            padding: dp(14), 0
            spacing: dp(8)

            Label:
                text: f"Filtered to {root.active_date}" if root.active_date else ""
                font_size: sp(12.5)
                bold: True
                color: theme.accent
                text_size: self.size
                halign: "left"
                valign: "middle"

            Button:
                text: "Clear"
                font_size: sp(12)
                size_hint_x: None
                width: dp(64)
                background_normal: ""
                background_color: theme.accent_soft
                color: theme.accent
                on_release: root.clear_date_filter()

        ScrollView:
            id: scroll_view
            do_scroll_x: False
            bar_width: dp(4)

            BoxLayout:
                id: history_container
                orientation: "vertical"
                padding: dp(14)
                spacing: dp(10)
                size_hint_y: None
                height: self.minimum_height
""")

_PAGE_SIZE = 20

_FILTERS: list[tuple[str | None, str]] = [
    (None, "All"),
    ("free", "Free"),
    ("co2", "CO2"),
    ("o2", "O2"),
    ("wonka", "Wonka"),
    ("nc", "NC"),
    ("custom", "Custom"),
]


class HistoryScreen(Screen):
    """Training logbook with type/date filtering and scroll-position preservation."""

    active_date = StringProperty("")

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._active_type: str | None = None
        self._offset: int = 0
        self._has_more: bool = True
        self._best_free: float | None = None
        self._dirty: bool = True
        self._returning_from_detail: bool = False
        self._saved_scroll_y: float = 1.0
        theme.bind(mode=lambda *_: self._rebuild_chips())

    def mark_dirty(self) -> None:
        self._dirty = True

    def filter_by_date(self, date_str: str) -> None:
        self.active_date = date_str
        self._dirty = True
        self._returning_from_detail = False

    def clear_date_filter(self) -> None:
        self.active_date = ""
        self._reload_from_top()

    def select_type(self, training_type: str | None) -> None:
        if self._active_type == training_type:
            return
        self._active_type = training_type
        self._rebuild_chips()
        self._reload_from_top()

    def on_enter(self):
        self._rebuild_chips()
        if self._returning_from_detail and not self._dirty:
            self._returning_from_detail = False
            self.ids.scroll_view.scroll_y = self._saved_scroll_y
        else:
            self._returning_from_detail = False
            self._reload_from_top()
        self.ids.scroll_view.bind(on_scroll_stop=self._on_scroll_stop)

    def on_leave(self):
        self.ids.scroll_view.unbind(on_scroll_stop=self._on_scroll_stop)

    def _rebuild_chips(self) -> None:
        if not hasattr(self, "ids") or "chips_row" not in self.ids:
            return
        row = self.ids.chips_row
        row.clear_widgets()
        for tkey, label in _FILTERS:
            selected = tkey == self._active_type
            btn = Button(
                text=label,
                font_size=sp(12.5),
                bold=selected,
                size_hint=(None, None),
                size=(dp(66), dp(32)),
                background_normal="",
                background_color=(
                    list(theme.accent) if selected else list(theme.chip_bg)
                ),
                color=[1, 1, 1, 1] if selected else list(theme.chip_text),
            )
            btn.bind(on_release=lambda *_, k=tkey: self.select_type(k))
            row.add_widget(btn)

    def _reload_from_top(self) -> None:
        self._offset = 0
        self._has_more = True
        self._dirty = False
        self._best_free = get_best_free_duration()
        self.ids.history_container.clear_widgets()
        self.ids.scroll_view.scroll_y = 1.0
        self._load_page()

    def _on_scroll_stop(self, sv, *_args):
        if sv.scroll_y <= 0.02 and self._has_more:
            self._load_page()

    def _on_entry_tap(self, entry):
        self._saved_scroll_y = self.ids.scroll_view.scroll_y
        self._returning_from_detail = True
        app = App.get_running_app()
        detail = app.root.ids.screen_manager.get_screen("session_detail")
        detail.session_id = entry.session_id
        app.change_screen("session_detail", "Session Details")

    def _load_page(self) -> None:
        with connection() as conn:
            sessions = get_practice_sessions(
                training_type=self._active_type,
                date_str=self.active_date or None,
                limit=_PAGE_SIZE,
                offset=self._offset,
                conn=conn,
            )
            contraction_counts = get_contraction_counts(
                [s["id"] for s in sessions], conn=conn
            )

        container = self.ids.history_container
        if not sessions and self._offset == 0:
            empty_msg = (
                "No matching training sessions yet.\nStart a session on the Train tab!"
            )
            container.add_widget(
                Label(
                    text=empty_msg,
                    font_size=sp(15),
                    color=list(theme.text_muted),
                    size_hint_y=None,
                    height=dp(110),
                    halign="center",
                    valign="middle",
                )
            )
            self._has_more = False
            return

        for session in sessions:
            count = contraction_counts.get(session["id"], 0)
            container.add_widget(self._build_entry(session, count))

        self._offset += len(sessions)
        self._has_more = len(sessions) == _PAGE_SIZE

    def _build_entry(self, session: dict, contraction_count: int = 0):
        training_type = session.get("training_type", "")
        info = get_training_info(training_type)
        color = list(info["color"])

        completed_at = session.get("completed_at", "")
        if completed_at:
            try:
                dt = datetime.fromisoformat(completed_at.replace("Z", "+00:00"))
                date_str = dt.strftime("%b %d, %Y · %I:%M %p")
            except ValueError:
                date_str = str(completed_at)
        else:
            date_str = "Unknown date"

        duration = session.get("duration_seconds")
        duration_str = format_duration_human(duration) if duration else ""

        rounds = session.get("rounds_completed") or 0
        if training_type == "free":
            details_str = (
                f"{contraction_count} contraction"
                f"{'' if contraction_count == 1 else 's'}"
                if contraction_count > 0
                else "No contractions"
            )
        else:
            r_label = f"{rounds} round{'' if rounds == 1 else 's'}" if rounds else ""
            c_label = f"{contraction_count}c" if contraction_count > 0 else ""
            details_str = (
                f"{r_label} · {c_label}"
                if (r_label and c_label)
                else (r_label or c_label)
            )

        completed = bool(session.get("completed", 1))
        if not completed:
            date_str += " (incomplete)"
            color = [c * 0.55 for c in color[:3]] + [0.6]

        display_name = (
            session.get("table_name")
            if training_type == "custom" and session.get("table_name")
            else info["name"]
        )

        is_best = (
            completed
            and training_type == "free"
            and self._best_free is not None
            and duration is not None
            and abs(duration - self._best_free) < 0.1
        )
        if is_best:
            display_name += (
                f" [color=d9a622][font=Icons]{icon('trophy')}[/font][/color]"
            )

        if session.get("rating"):
            star = icon("star")
            display_name += (
                f" [color=e8b52e]{int(session['rating'])}"
                f"[font=Icons]{star}[/font][/color]"
            )
        if session.get("notes"):
            display_name += (
                f" [color=7890a8][font=Icons]{icon('note-text')}[/font][/color]"
            )

        entry = Factory.HistoryEntry()
        entry.session_id = session["id"]
        entry.training_type = display_name
        entry.completed_at = date_str
        entry.duration_text = duration_str
        entry.rounds_text = details_str
        entry.icon_color = color
        entry.icon_name = icon(info["icon"])
        entry.bind(on_release=self._on_entry_tap)
        return entry
