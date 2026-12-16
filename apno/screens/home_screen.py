"""Train (Home) screen with KPI strip, interactive heatmap, and training modes."""

from __future__ import annotations

from kivy.lang import Builder
from kivy.properties import StringProperty
from kivy.uix.screenmanager import Screen

from apno.domain.training import format_mmss
from apno.utils.database import get_stats_summary
from apno.utils.icons import icon
from apno.utils.preferences import prefs

Builder.load_string("""
#:import theme apno.theme.theme
#:import ClickableCard apno.widgets.styled_card.ClickableCard
#:import MonthlyHeatmap apno.widgets.monthly_heatmap.MonthlyHeatmap

<KpiTile@BoxLayout>:
    orientation: "vertical"
    spacing: dp(2)
    kpi_value: "--"
    kpi_label: ""
    kpi_color: 0.12, 0.36, 0.62, 1

    Label:
        text: root.kpi_value
        font_size: sp(18)
        bold: True
        color: root.kpi_color
        size_hint_y: 0.6

    Label:
        text: root.kpi_label
        font_size: sp(11)
        color: theme.text_muted
        size_hint_y: 0.4


<TrainingCard@ClickableCard>:
    orientation: "horizontal"
    size_hint_y: None
    height: dp(86)
    spacing: dp(14)
    padding: dp(14), dp(10)
    training_title: ""
    training_desc: ""
    training_icon: ""
    training_color: 0.2, 0.6, 0.9, 1

    Label:
        text: root.training_icon
        font_name: "Icons"
        font_size: sp(34)
        size_hint: None, None
        size: dp(46), dp(46)
        pos_hint: {"center_y": 0.5}
        color: root.training_color

    BoxLayout:
        orientation: "vertical"
        spacing: dp(3)

        Label:
            text: root.training_title
            font_size: sp(16)
            bold: True
            color: theme.text_primary
            text_size: self.size
            halign: "left"
            valign: "bottom"
            size_hint_y: 0.45

        Label:
            text: root.training_desc
            font_size: sp(12.5)
            color: theme.text_secondary
            text_size: self.size
            halign: "left"
            valign: "top"
            size_hint_y: 0.55


<HomeScreen>:
    ScrollView:
        do_scroll_x: False
        bar_width: dp(4)

        BoxLayout:
            orientation: "vertical"
            padding: dp(14)
            spacing: dp(10)
            size_hint_y: None
            height: self.minimum_height

            # Top KPI Summary Strip (taps through to Progress)
            ClickableCard:
                orientation: "horizontal"
                size_hint_y: None
                height: dp(64)
                padding: dp(10), dp(8)
                spacing: dp(8)
                on_release: app.change_screen("stats_screen", "Progress")

                KpiTile:
                    kpi_value: root.kpi_streak
                    kpi_label: "Streak"
                    kpi_color: 0.95, 0.63, 0.16, 1

                KpiTile:
                    kpi_value: root.kpi_pb
                    kpi_label: "Free PB"
                    kpi_color: 0.47, 0.38, 0.85, 1

                KpiTile:
                    kpi_value: root.kpi_week
                    kpi_label: "7d Sessions"
                    kpi_color: 0.16, 0.66, 0.45, 1

            MonthlyHeatmap:
                id: heatmap

            Label:
                text: "Start Training"
                font_size: sp(15)
                bold: True
                color: theme.text_primary
                size_hint_y: None
                height: dp(26)
                text_size: self.size
                halign: "left"
                valign: "middle"

            TrainingCard:
                training_title: "Free Hold"
                training_desc: root.free_subtitle
                training_icon: root.icon_timer
                training_color: 0.47, 0.38, 0.85, 1
                on_release: app.change_screen("free_screen", "Free Hold")

            TrainingCard:
                training_title: "CO2 Table"
                training_desc: root.co2_subtitle
                training_icon: root.icon_wind
                training_color: 0.95, 0.63, 0.16, 1
                on_release: app.change_screen("co2_table", "CO2 Table")

            TrainingCard:
                training_title: "O2 Table"
                training_desc: root.o2_subtitle
                training_icon: root.icon_lungs
                training_color: 0.22, 0.49, 0.88, 1
                on_release: app.change_screen("o2_table", "O2 Table")

            TrainingCard:
                training_title: "Contraction Tables"
                training_desc: "Wonka & No-Contraction — train from body cues."
                training_icon: root.icon_flash
                training_color: 0.89, 0.37, 0.28, 1
                on_release: app.change_screen("contraction_table", "Contraction Tables")

            TrainingCard:
                training_title: "Breathe-Up Pacer"
                training_desc: "Guided 4:8 Relax, Box & Tidal orb to calm your HR."
                training_icon: root.icon_meditation
                training_color: 0.16, 0.66, 0.45, 1
                on_release: app.change_screen("breathe_screen", "Breathe-Up")

            TrainingCard:
                training_title: "Custom Tables & Presets"
                training_desc: "Warm-Up, Box, Pyramid, One-Breath & your saved tables."
                training_icon: root.icon_custom
                training_color: 0.30, 0.56, 0.72, 1
                on_release: app.change_screen("custom_tables", "Custom Tables")

            Label:
                text: "Dry land only. Never hold your breath alone in water."
                font_size: sp(12)
                color: theme.text_muted
                size_hint_y: None
                height: dp(28)
                text_size: self.width, None
                halign: "center"
                valign: "middle"
""")


class HomeScreen(Screen):
    """Primary Train tab."""

    icon_lungs = StringProperty(icon("lungs"))
    icon_wind = StringProperty(icon("weather-windy"))
    icon_timer = StringProperty(icon("timer-outline"))
    icon_flash = StringProperty(icon("flash"))
    icon_meditation = StringProperty(icon("meditation"))
    icon_custom = StringProperty(icon("playlist-edit"))

    kpi_streak = StringProperty("0d")
    kpi_pb = StringProperty("--:--")
    kpi_week = StringProperty("0")

    free_subtitle = StringProperty("Static timer with contractions & Blind Mode.")
    co2_subtitle = StringProperty("Fixed hold, decreasing rest. Builds CO2 tolerance.")
    o2_subtitle = StringProperty(
        "Increasing hold, fixed rest. Trains low-O2 tolerance."
    )

    def on_enter(self):
        self.refresh()

    def refresh(self) -> None:
        if hasattr(self, "ids") and "heatmap" in self.ids:
            self.ids.heatmap.refresh()

        stats = get_stats_summary()
        self.kpi_streak = f"{stats['current_streak']}d"
        self.kpi_pb = format_mmss(stats["best_free"]) if stats["best_free"] else "--:--"
        self.kpi_week = str(stats["sessions_7d"])

        pb_str = format_mmss(stats["best_free"]) if stats["best_free"] else None
        self.free_subtitle = (
            f"Best: {pb_str} · Contractions, Blind Mode & recovery."
            if pb_str
            else "Static timer with contractions, Blind Mode & recovery."
        )

        co2_r = int(prefs.get("co2_rounds", 8))
        co2_h = int(prefs.get("co2_hold_time", 60))
        co2_b = int(prefs.get("co2_initial_breathe", 120))
        co2_d = int(prefs.get("co2_breathe_decrement", 15))
        co2_end = max(15, co2_b - (co2_r - 1) * co2_d)
        self.co2_subtitle = (
            f"{co2_r} rounds · {format_mmss(co2_h)} hold · "
            f"{format_mmss(co2_b)} -> {format_mmss(co2_end)} rest"
        )

        o2_r = int(prefs.get("o2_rounds", 6))
        o2_init = int(prefs.get("o2_initial_hold", 30))
        o2_inc = int(prefs.get("o2_hold_increment", 10))
        o2_b = int(prefs.get("o2_breathe_time", 120))
        o2_peak = o2_init + (o2_r - 1) * o2_inc
        self.o2_subtitle = (
            f"{o2_r} rounds · {format_mmss(o2_init)} -> {format_mmss(o2_peak)} hold · "
            f"{format_mmss(o2_b)} rest"
        )
