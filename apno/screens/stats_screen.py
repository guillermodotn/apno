"""Progress & Analytics screen with PBs, streaks, progression & phase charts."""

from __future__ import annotations

from kivy.lang import Builder
from kivy.properties import StringProperty
from kivy.uix.screenmanager import Screen

from apno.domain.training import (
    compute_progression_hint,
    format_duration_human,
    format_mmss,
)
from apno.utils.database import (
    connection,
    get_free_progression,
    get_practice_sessions,
    get_stats_summary,
)

Builder.load_string("""
#:import theme apno.theme.theme
#:import StyledCard apno.widgets.styled_card.StyledCard
#:import LineProgressionChart apno.widgets.charts.LineProgressionChart
#:import PhaseBreakdownChart apno.widgets.charts.PhaseBreakdownChart

<StatTile@BoxLayout>:
    orientation: "vertical"
    spacing: dp(2)
    tile_value: "--"
    tile_label: ""
    tile_color: 0.10, 0.14, 0.22, 1

    Label:
        text: root.tile_value
        font_size: sp(20)
        bold: True
        color: root.tile_color
        size_hint_y: 0.62

    Label:
        text: root.tile_label
        font_size: sp(11)
        color: theme.text_muted
        size_hint_y: 0.38


<StatsScreen>:
    ScrollView:
        do_scroll_x: False
        bar_width: dp(4)

        BoxLayout:
            orientation: "vertical"
            padding: dp(14)
            spacing: dp(12)
            size_hint_y: None
            height: self.minimum_height

            # Progression Hint Banner (hidden when no hint)
            StyledCard:
                orientation: "vertical"
                size_hint_y: None
                height: dp(72) if root.hint_text else 0
                opacity: 1 if root.hint_text else 0
                padding: dp(14), dp(10)

                Label:
                    text: "Progression Hint"
                    font_size: sp(12)
                    bold: True
                    color: theme.accent
                    size_hint_y: None
                    height: dp(18)
                    text_size: self.size
                    halign: "left"
                    valign: "middle"

                Label:
                    text: root.hint_text
                    font_size: sp(13)
                    color: theme.text_primary
                    text_size: self.size
                    halign: "left"
                    valign: "top"

            # Personal Bests across all modes
            Label:
                text: "Personal Bests"
                font_size: sp(14)
                bold: True
                color: theme.text_secondary
                size_hint_y: None
                height: dp(22)
                text_size: self.size
                halign: "left"
                valign: "middle"

            StyledCard:
                orientation: "horizontal"
                size_hint_y: None
                height: dp(78)
                spacing: dp(8)

                StatTile:
                    tile_value: root.pb_free
                    tile_label: "Free Hold"
                    tile_color: 0.47, 0.38, 0.85, 1

                StatTile:
                    tile_value: root.pb_co2
                    tile_label: "CO2 Hold"
                    tile_color: 0.95, 0.63, 0.16, 1

                StatTile:
                    tile_value: root.pb_o2
                    tile_label: "O2 Peak"
                    tile_color: 0.22, 0.49, 0.88, 1

            # Streaks & Apnea Volume
            Label:
                text: "Consistency & Apnea Volume"
                font_size: sp(14)
                bold: True
                color: theme.text_secondary
                size_hint_y: None
                height: dp(22)
                text_size: self.size
                halign: "left"
                valign: "middle"

            StyledCard:
                orientation: "vertical"
                size_hint_y: None
                height: dp(146)
                spacing: dp(10)

                BoxLayout:
                    orientation: "horizontal"
                    spacing: dp(8)

                    StatTile:
                        tile_value: root.current_streak
                        tile_label: "Current Streak"
                        tile_color: theme.accent

                    StatTile:
                        tile_value: root.longest_streak
                        tile_label: "Longest Streak"
                        tile_color: theme.success

                    StatTile:
                        tile_value: root.total_sessions
                        tile_label: "Completed"
                        tile_color: theme.text_primary

                BoxLayout:
                    orientation: "horizontal"
                    spacing: dp(8)

                    StatTile:
                        tile_value: root.apnea_7d
                        tile_label: "7d Apnea"
                        tile_color: theme.text_primary

                    StatTile:
                        tile_value: root.apnea_30d
                        tile_label: "30d Apnea"
                        tile_color: theme.text_primary

                    StatTile:
                        tile_value: root.apnea_all
                        tile_label: "All-Time Apnea"
                        tile_color: theme.text_primary

            # Free Hold Progression Chart
            Label:
                text: "Free Hold Progression"
                font_size: sp(14)
                bold: True
                color: theme.text_secondary
                size_hint_y: None
                height: dp(22)
                text_size: self.size
                halign: "left"
                valign: "middle"

            StyledCard:
                orientation: "vertical"
                size_hint_y: None
                height: dp(212)
                padding: dp(12)

                LineProgressionChart:
                    id: progression_chart

            # Easy vs Struggle Phase Chart
            Label:
                text: "Easy Phase vs Struggle Phase"
                font_size: sp(14)
                bold: True
                color: theme.text_secondary
                size_hint_y: None
                height: dp(22)
                text_size: self.size
                halign: "left"
                valign: "middle"

            StyledCard:
                orientation: "vertical"
                size_hint_y: None
                height: dp(222)
                padding: dp(12)
                spacing: dp(6)

                BoxLayout:
                    orientation: "horizontal"
                    size_hint_y: None
                    height: dp(18)
                    spacing: dp(6)

                    Widget:
                        size_hint: None, None
                        size: dp(10), dp(10)
                        pos_hint: {"center_y": 0.5}
                        canvas:
                            Color:
                                rgba: 0.16, 0.66, 0.45, 1
                            RoundedRectangle:
                                pos: self.pos
                                size: self.size
                                radius: [dp(2)]

                    Label:
                        text: "Easy (pre-contraction)"
                        font_size: sp(11)
                        color: theme.text_muted
                        size_hint_x: None
                        width: dp(132)
                        text_size: self.size
                        halign: "left"
                        valign: "middle"

                    Widget:
                        size_hint: None, None
                        size: dp(10), dp(10)
                        pos_hint: {"center_y": 0.5}
                        canvas:
                            Color:
                                rgba: 0.93, 0.56, 0.18, 1
                            RoundedRectangle:
                                pos: self.pos
                                size: self.size
                                radius: [dp(2)]

                    Label:
                        text: "Struggle (post-contraction)"
                        font_size: sp(11)
                        color: theme.text_muted
                        text_size: self.size
                        halign: "left"
                        valign: "middle"

                PhaseBreakdownChart:
                    id: phase_chart

            Widget:
                size_hint_y: None
                height: dp(12)
""")  # noqa: E501


class StatsScreen(Screen):
    """Analytics & Progress tab."""

    pb_free = StringProperty("--:--")
    pb_co2 = StringProperty("--:--")
    pb_o2 = StringProperty("--:--")
    current_streak = StringProperty("0d")
    longest_streak = StringProperty("0d")
    total_sessions = StringProperty("0")
    apnea_7d = StringProperty("0s")
    apnea_30d = StringProperty("0s")
    apnea_all = StringProperty("0s")
    hint_text = StringProperty("")

    def on_enter(self):
        self.refresh()

    def refresh(self) -> None:
        with connection() as conn:
            stats = get_stats_summary(conn=conn)
            progression = get_free_progression(limit=30, conn=conn)
            recent = get_practice_sessions(limit=25, conn=conn)

        self.pb_free = (
            format_mmss(stats["best_free"]) if stats["best_free"] else "--:--"
        )
        self.pb_co2 = (
            format_mmss(stats["best_co2_hold"]) if stats["best_co2_hold"] else "--:--"
        )
        self.pb_o2 = (
            format_mmss(stats["best_o2_peak"]) if stats["best_o2_peak"] else "--:--"
        )
        self.current_streak = f"{stats['current_streak']}d"
        self.longest_streak = f"{stats['longest_streak']}d"
        self.total_sessions = str(stats["total_sessions"])
        self.apnea_7d = format_duration_human(stats["apnea_7d"])
        self.apnea_30d = format_duration_human(stats["apnea_30d"])
        self.apnea_all = format_duration_human(stats["apnea_all"])

        self.hint_text = compute_progression_hint(recent) or ""

        if hasattr(self, "ids"):
            if "progression_chart" in self.ids:
                self.ids.progression_chart.set_data(progression)
            if "phase_chart" in self.ids:
                self.ids.phase_chart.set_data(progression)
