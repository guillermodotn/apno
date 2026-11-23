"""Interactive GitHub-style monthly practice heatmap supporting all training modes."""

from __future__ import annotations

from calendar import monthrange
from datetime import datetime

from kivy.app import App
from kivy.graphics import Color, Mesh, Rectangle, RoundedRectangle
from kivy.lang import Builder
from kivy.metrics import dp
from kivy.properties import (
    BooleanProperty,
    ListProperty,
    NumericProperty,
    StringProperty,
)
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.widget import Widget

from apno.domain.training import TRAINING_TYPES, calculate_streaks
from apno.theme import theme
from apno.utils.database import get_training_types_by_date

# Group individual training types into 4 clear physiological families for the
# heatmap so the 4-chip legend matches every rendered color.
# Wonka is an advanced CO2 table, so it shares CO2's amber family here while
# remaining distinct in History and Session Details.
HEATMAP_FAMILY: dict[str, str] = {
    "co2": "co2",
    "wonka": "co2",
    "o2": "o2",
    "free": "free",
    "nc": "other",
    "custom": "other",
}

HEATMAP_FAMILY_ORDER = ("co2", "o2", "free", "other")

HEATMAP_FAMILY_COLORS: dict[str, list[float]] = {
    "co2": list(TRAINING_TYPES["co2"]["color"]),
    "o2": list(TRAINING_TYPES["o2"]["color"]),
    "free": list(TRAINING_TYPES["free"]["color"]),
    "other": list(TRAINING_TYPES["nc"]["color"]),
}


def resolve_heatmap_families(training_types: set[str]) -> list[str]:
    """Map a day's training types into ordered, deduplicated heatmap families."""
    families = {HEATMAP_FAMILY.get(t, "other") for t in training_types}
    return [f for f in HEATMAP_FAMILY_ORDER if f in families]


Builder.load_string("""
#:import theme apno.theme.theme

<DaySquare>:
    size_hint: 1, None
    height: self.width if self.width > 0 else dp(20)

<MonthGrid>:
    orientation: "vertical"
    spacing: dp(2)
    size_hint_y: None
    height: self.minimum_height

    Label:
        text: root.month_title
        font_size: sp(13)
        bold: True
        color: theme.text_secondary
        size_hint_y: None
        height: dp(20)
        halign: "center"
        text_size: self.size
        valign: "middle"

    GridLayout:
        id: weekday_headers
        cols: 7
        size_hint_y: None
        height: dp(14)
        spacing: dp(2)

    GridLayout:
        id: days_grid
        cols: 7
        spacing: dp(2)
        size_hint_y: None
        height: self.minimum_height

<LegendDot@BoxLayout>:
    orientation: "horizontal"
    size_hint_x: None
    width: dp(62)
    spacing: dp(4)
    dot_color: 0.5, 0.5, 0.5, 1
    dot_label: ""

    Widget:
        size_hint: None, None
        size: dp(9), dp(9)
        pos_hint: {"center_y": 0.5}
        canvas:
            Color:
                rgba: root.dot_color
            RoundedRectangle:
                pos: self.pos
                size: self.size
                radius: [dp(2)]

    Label:
        text: root.dot_label
        font_size: sp(11)
        color: theme.text_muted
        text_size: self.size
        halign: "left"
        valign: "middle"

<MonthlyHeatmap>:
    orientation: "vertical"
    size_hint_y: None
    height: self.minimum_height
    padding: dp(12)
    spacing: dp(8)

    BoxLayout:
        orientation: "horizontal"
        size_hint_y: None
        height: dp(24)

        Label:
            text: "Practice Activity"
            font_size: sp(15)
            bold: True
            color: theme.text_primary
            halign: "left"
            text_size: self.size
            valign: "middle"

        Label:
            text: root.activity_summary
            font_size: sp(12.5)
            bold: True
            color: theme.text_secondary
            halign: "right"
            text_size: self.size
            valign: "middle"

    BoxLayout:
        id: months_container
        orientation: "horizontal"
        spacing: dp(14)
        size_hint_y: None
        height: max(prev_month_grid.height, curr_month_grid.height) if prev_month_grid.height > 0 else dp(150)

        MonthGrid:
            id: prev_month_grid
            size_hint_x: 0.5
            pos_hint: {"top": 1}

        MonthGrid:
            id: curr_month_grid
            size_hint_x: 0.5
            pos_hint: {"top": 1}

    BoxLayout:
        orientation: "horizontal"
        size_hint_y: None
        height: dp(18)
        spacing: dp(4)

        LegendDot:
            dot_color: 0.95, 0.63, 0.16, 1
            dot_label: "CO2"

        LegendDot:
            dot_color: 0.22, 0.49, 0.88, 1
            dot_label: "O2"

        LegendDot:
            dot_color: 0.47, 0.38, 0.85, 1
            dot_label: "Free"

        LegendDot:
            dot_color: 0.13, 0.66, 0.62, 1
            dot_label: "NC/Other"
            width: dp(78)

        Widget:
""")  # noqa: E501


class DaySquare(ButtonBehavior, Widget):
    """A single tappable day square supporting 1, 2, 3, or 4 distinct families."""

    colors = ListProperty([])
    bg_color = ListProperty([0.9, 0.9, 0.9, 1])
    day_num = NumericProperty(0)
    date_str = StringProperty("")
    has_practice = BooleanProperty(False)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.bind(pos=self._update_canvas, size=self._update_canvas)
        self.bind(bg_color=self._update_canvas, colors=self._update_canvas)
        self._update_canvas()

    def _update_canvas(self, *args):
        self.canvas.clear()
        palette = list(self.colors) if self.colors else [self.bg_color]
        n = len(palette)
        with self.canvas:
            if n == 1:
                Color(*palette[0])
                RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(3)])
            elif n == 2:
                # Diagonal split for 2 families
                Color(*palette[0])
                Mesh(
                    vertices=[
                        self.x,
                        self.y,
                        0,
                        0,
                        self.x + self.width,
                        self.y,
                        0,
                        0,
                        self.x,
                        self.y + self.height,
                        0,
                        0,
                    ],
                    indices=[0, 1, 2],
                    mode="triangles",
                )
                Color(*palette[1])
                Mesh(
                    vertices=[
                        self.x + self.width,
                        self.y,
                        0,
                        0,
                        self.x + self.width,
                        self.y + self.height,
                        0,
                        0,
                        self.x,
                        self.y + self.height,
                        0,
                        0,
                    ],
                    indices=[0, 1, 2],
                    mode="triangles",
                )
            elif n == 3:
                # Three crisp vertical bands when 3 families occur on one day
                band_w = self.width / 3.0
                for idx, col in enumerate(palette[:3]):
                    Color(*col)
                    Rectangle(
                        pos=(self.x + idx * band_w, self.y),
                        size=(band_w, self.height),
                    )
            else:
                # 2x2 quadrants when all 4 families occur on one day
                hw = self.width / 2.0
                hh = self.height / 2.0
                quads = [
                    (self.x, self.y + hh),
                    (self.x + hw, self.y + hh),
                    (self.x, self.y),
                    (self.x + hw, self.y),
                ]
                for (qx, qy), col in zip(quads, palette[:4], strict=False):
                    Color(*col)
                    Rectangle(pos=(qx, qy), size=(hw, hh))

    def on_release(self):
        if self.has_practice and self.date_str:
            app = App.get_running_app()
            if app is not None:
                app.open_history_for_date(self.date_str)


class MonthGrid(BoxLayout):
    """A single month grid with title, weekday headers, and day squares."""

    month_title = StringProperty("")

    def on_kv_post(self, base_widget):
        self._build_weekday_headers()
        theme.bind(text_muted=lambda *_: self._build_weekday_headers())

    def _build_weekday_headers(self):
        weekdays = ["M", "T", "W", "T", "F", "S", "S"]
        grid = self.ids.weekday_headers
        grid.clear_widgets()
        for day in weekdays:
            lbl = Label(
                text=day,
                font_size="10sp",
                color=list(theme.text_muted),
                size_hint=(1, 1),
                halign="center",
                valign="middle",
            )
            lbl.bind(size=lbl.setter("text_size"))
            grid.add_widget(lbl)

    def build_month(
        self,
        year: int,
        month: int,
        practice_data: dict[str, set[str]],
        today_year: int,
        today_month: int,
        today_day: int,
    ):
        """Build the calendar grid for a specific month."""
        self.month_title = datetime(year, month, 1).strftime("%b %Y")

        grid = self.ids.days_grid
        grid.clear_widgets()

        first_weekday, num_days = monthrange(year, month)

        for _ in range(first_weekday):
            grid.add_widget(DaySquare(bg_color=[0, 0, 0, 0]))

        for day in range(1, num_days + 1):
            date_str = f"{year}-{month:02d}-{day:02d}"
            types_today = practice_data.get(date_str, set())

            is_future = (
                year > today_year
                or (year == today_year and month > today_month)
                or (year == today_year and month == today_month and day > today_day)
            )

            if is_future:
                square = DaySquare(bg_color=list(theme.heatmap_future), day_num=day)
            elif types_today:
                families = resolve_heatmap_families(types_today)
                day_colors = [HEATMAP_FAMILY_COLORS[f] for f in families]
                square = DaySquare(
                    colors=day_colors,
                    bg_color=day_colors[0],
                    day_num=day,
                    date_str=date_str,
                    has_practice=True,
                )
            else:
                square = DaySquare(bg_color=list(theme.heatmap_empty), day_num=day)

            grid.add_widget(square)

        remaining = (7 - ((first_weekday + num_days) % 7)) % 7
        for _ in range(remaining):
            grid.add_widget(DaySquare(bg_color=[0, 0, 0, 0]))


class MonthlyHeatmap(BoxLayout):
    """A GitHub-style monthly heatmap showing two months of practice."""

    activity_summary = StringProperty("")
    streak_text = StringProperty("")

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.bind(pos=self._update_bg, size=self._update_bg)
        theme.bind(
            surface=self._update_bg,
            card_shadow=self._update_bg,
            heatmap_empty=lambda *_: self.refresh(),
        )
        self._update_bg()

    def _update_bg(self, *args):
        self.canvas.before.clear()
        with self.canvas.before:
            Color(*theme.card_shadow)
            RoundedRectangle(
                pos=(self.x + dp(1), self.y - dp(2)), size=self.size, radius=[dp(14)]
            )
            Color(*theme.surface)
            RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(14)])

    def on_kv_post(self, base_widget):
        self.refresh()

    def refresh(self):
        """Refresh the heatmap grids and 2-month active-day count."""
        if not hasattr(self, "ids") or "curr_month_grid" not in self.ids:
            return

        now = datetime.now()
        curr_year, curr_month, today_day = now.year, now.month, now.day
        if curr_month == 1:
            prev_year, prev_month = curr_year - 1, 12
        else:
            prev_year, prev_month = curr_year, curr_month - 1

        practice_data = get_training_types_by_date(days=70)
        streak = self._calculate_streak(practice_data)
        self.streak_text = f"{streak} day streak" if streak > 0 else "No streak"

        # Count active days strictly within the two displayed months.
        shown_prefixes = (
            f"{prev_year}-{prev_month:02d}-",
            f"{curr_year}-{curr_month:02d}-",
        )
        active_days = sum(
            1
            for d, types in practice_data.items()
            if types and d.startswith(shown_prefixes)
        )
        self.activity_summary = (
            f"{active_days} active day{'' if active_days == 1 else 's'}"
            if active_days > 0
            else "No sessions yet"
        )

        self.ids.prev_month_grid.build_month(
            prev_year, prev_month, practice_data, curr_year, curr_month, today_day
        )
        self.ids.curr_month_grid.build_month(
            curr_year, curr_month, practice_data, curr_year, curr_month, today_day
        )

    def _calculate_streak(self, practice_data: dict[str, set[str]]) -> int:
        """Calculate the current consecutive-day streak (streak-from-yesterday)."""
        active_dates = [d for d, types in practice_data.items() if types]
        current, _ = calculate_streaks(active_dates, today=datetime.now().date())
        return current
