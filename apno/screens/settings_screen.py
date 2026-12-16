"""Settings screen backed by PreferencesStore with safe controls and backup tools."""

from __future__ import annotations

import os

from kivy.app import App
from kivy.lang import Builder
from kivy.properties import BooleanProperty, NumericProperty, StringProperty
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.screenmanager import Screen
from kivy.uix.widget import Widget

from apno.domain.training import MAX_HOLD_SECONDS, format_mmss
from apno.utils.export import (
    BackupImportError,
    ExportError,
    export_sessions_csv,
    export_sessions_json,
    find_latest_export_json,
    import_sessions_json,
    share_file_android,
)
from apno.utils.preferences import prefs
from apno.utils.toast import show_toast
from apno.widgets.dialogs import confirm_dialog, manual_pb_dialog


class ToggleSwitch(ButtonBehavior, Widget):
    """Toggle switch using ButtonBehavior so ScrollView drags never flip it."""

    active = BooleanProperty(False)
    active_color = [0.12, 0.36, 0.62, 1.0]

    def on_release(self):
        self.active = not self.active


Builder.load_string("""
#:import theme apno.theme.theme
#:import StyledCard apno.widgets.styled_card.StyledCard
#:import OutlinedButton apno.widgets.styled_button.OutlinedButton

<SettingStepper@BoxLayout>:
    orientation: "horizontal"
    size_hint_y: None
    height: dp(46)
    padding: 0, dp(4)
    spacing: dp(10)
    setting_label: ""
    setting_value: 60
    step_value: 15
    min_value: 15
    max_value: 480
    accent_color: 0.12, 0.36, 0.62, 1
    locked: False

    Label:
        text: root.setting_label
        font_size: sp(13.5)
        color: theme.text_muted if root.locked else theme.text_primary
        text_size: self.size
        halign: "left"
        valign: "middle"
        size_hint_x: 0.46

    BoxLayout:
        size_hint_x: 0.54
        spacing: dp(8)

        Button:
            text: "-"
            font_size: sp(20)
            bold: True
            size_hint: None, None
            size: dp(36), dp(36)
            pos_hint: {"center_y": 0.5}
            background_normal: ""
            background_color: theme.surface_alt
            color: theme.text_muted if root.locked else theme.text_primary
            disabled: root.locked
            on_release: root.setting_value = max(root.min_value, root.setting_value - root.step_value)

        Label:
            text: f"{int(root.setting_value // 60)}:{int(root.setting_value % 60):02d}"
            font_size: sp(15)
            bold: True
            color: theme.text_muted if root.locked else root.accent_color
            size_hint_x: None
            width: dp(54)
            halign: "center"

        Button:
            text: "+"
            font_size: sp(20)
            bold: True
            size_hint: None, None
            size: dp(36), dp(36)
            pos_hint: {"center_y": 0.5}
            background_normal: ""
            background_color: theme.surface_alt
            color: theme.text_muted if root.locked else theme.text_primary
            disabled: root.locked
            on_release: root.setting_value = min(root.max_value, root.setting_value + root.step_value)


<RoundsStepper@BoxLayout>:
    orientation: "horizontal"
    size_hint_y: None
    height: dp(46)
    padding: 0, dp(4)
    spacing: dp(10)
    rounds_value: 8
    min_rounds: 4
    max_rounds: 12
    accent_color: 0.12, 0.36, 0.62, 1
    locked: False

    Label:
        text: "Rounds"
        font_size: sp(13.5)
        color: theme.text_muted if root.locked else theme.text_primary
        text_size: self.size
        halign: "left"
        valign: "middle"
        size_hint_x: 0.46

    BoxLayout:
        size_hint_x: 0.54
        spacing: dp(8)

        Button:
            text: "-"
            font_size: sp(20)
            bold: True
            size_hint: None, None
            size: dp(36), dp(36)
            pos_hint: {"center_y": 0.5}
            background_normal: ""
            background_color: theme.surface_alt
            color: theme.text_muted if root.locked else theme.text_primary
            disabled: root.locked
            on_release: root.rounds_value = max(root.min_rounds, root.rounds_value - 1)

        Label:
            text: str(int(root.rounds_value))
            font_size: sp(15)
            bold: True
            color: theme.text_muted if root.locked else root.accent_color
            size_hint_x: None
            width: dp(54)
            halign: "center"

        Button:
            text: "+"
            font_size: sp(20)
            bold: True
            size_hint: None, None
            size: dp(36), dp(36)
            pos_hint: {"center_y": 0.5}
            background_normal: ""
            background_color: theme.surface_alt
            color: theme.text_muted if root.locked else theme.text_primary
            disabled: root.locked
            on_release: root.rounds_value = min(root.max_rounds, root.rounds_value + 1)


<SectionHeader@BoxLayout>:
    orientation: "horizontal"
    size_hint_y: None
    height: dp(30)
    spacing: dp(8)
    header_text: ""
    accent_color: 0.12, 0.36, 0.62, 1

    Widget:
        size_hint: None, None
        size: dp(4), dp(18)
        pos_hint: {"center_y": 0.5}
        canvas:
            Color:
                rgba: root.accent_color
            RoundedRectangle:
                pos: self.pos
                size: self.size
                radius: [2]

    Label:
        text: root.header_text
        font_size: sp(15)
        bold: True
        color: root.accent_color
        text_size: self.size
        halign: "left"
        valign: "middle"


<SettingDivider@Widget>:
    size_hint_y: None
    height: dp(1)
    canvas:
        Color:
            rgba: theme.divider
        Rectangle:
            pos: self.x + dp(4), self.y
            size: max(0, self.width - dp(8)), self.height


<ToggleSwitch>:
    size_hint: None, None
    size: dp(48), dp(28)
    canvas:
        Color:
            rgba: theme.accent if self.active else theme.divider
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(14)]
        Color:
            rgba: 1, 1, 1, 1
        Ellipse:
            pos: (self.x + self.width - dp(24)) if self.active else (self.x + dp(4)), self.y + dp(4)
            size: dp(20), dp(20)


<ToggleRow@BoxLayout>:
    orientation: "horizontal"
    size_hint_y: None
    height: dp(46)
    row_label: ""
    row_active: False

    Label:
        text: root.row_label
        font_size: sp(13.5)
        color: theme.text_primary
        text_size: self.size
        halign: "left"
        valign: "middle"

    ToggleSwitch:
        active: root.row_active
        on_active: root.row_active = self.active
        pos_hint: {"center_y": 0.5}


<CycleRow@BoxLayout>:
    orientation: "horizontal"
    size_hint_y: None
    height: dp(46)
    row_label: ""
    row_value: ""

    Label:
        text: root.row_label
        font_size: sp(13.5)
        color: theme.text_primary
        text_size: self.size
        halign: "left"
        valign: "middle"

    Button:
        text: root.row_value
        font_size: sp(13)
        bold: True
        size_hint: None, None
        size: dp(92), dp(34)
        pos_hint: {"center_y": 0.5}
        background_normal: ""
        background_color: theme.accent_soft
        color: theme.accent
        on_release: root.dispatch("on_cycle")


<SettingsScreen>:
    ScrollView:
        do_scroll_x: False
        bar_width: dp(4)

        BoxLayout:
            orientation: "vertical"
            padding: dp(14)
            spacing: dp(12)
            size_hint_y: None
            height: self.minimum_height

            # Training Profile & Auto-Configure
            SectionHeader:
                header_text: "Training Profile"
                accent_color: theme.accent

            StyledCard:
                orientation: "vertical"
                size_hint_y: None
                height: self.minimum_height
                padding: dp(14), dp(10)
                spacing: dp(4)

                BoxLayout:
                    orientation: "horizontal"
                    size_hint_y: None
                    height: dp(48)

                    BoxLayout:
                        orientation: "vertical"

                        Label:
                            text: "Auto-configure tables"
                            font_size: sp(14)
                            color: theme.text_primary
                            text_size: self.size
                            halign: "left"
                            valign: "bottom"

                        Label:
                            text: root.personal_best_text
                            font_size: sp(12)
                            color: theme.text_secondary
                            text_size: self.size
                            halign: "left"
                            valign: "top"

                    ToggleSwitch:
                        active: root.auto_configure
                        on_active: root.set_bool("auto_configure", self.active)
                        pos_hint: {"center_y": 0.5}

                SettingDivider:

                BoxLayout:
                    orientation: "horizontal"
                    size_hint_y: None
                    height: dp(44)
                    spacing: dp(8)

                    Label:
                        text: "Difficulty"
                        font_size: sp(13.5)
                        color: theme.text_primary
                        size_hint_x: 0.34
                        text_size: self.size
                        halign: "left"
                        valign: "middle"

                    BoxLayout:
                        size_hint_x: 0.66
                        spacing: dp(6)
                        padding: 0, dp(5)

                        Button:
                            text: "Easy"
                            font_size: sp(12)
                            bold: root.difficulty == "easy"
                            background_normal: ""
                            background_color: theme.accent if root.difficulty == "easy" else theme.surface_alt
                            color: (1, 1, 1, 1) if root.difficulty == "easy" else theme.text_secondary
                            on_release: root.set_difficulty("easy")

                        Button:
                            text: "Classic"
                            font_size: sp(12)
                            bold: root.difficulty == "classic"
                            background_normal: ""
                            background_color: theme.accent if root.difficulty == "classic" else theme.surface_alt
                            color: (1, 1, 1, 1) if root.difficulty == "classic" else theme.text_secondary
                            on_release: root.set_difficulty("classic")

                        Button:
                            text: "Hard"
                            font_size: sp(12)
                            bold: root.difficulty == "hard"
                            background_normal: ""
                            background_color: theme.accent if root.difficulty == "hard" else theme.surface_alt
                            color: (1, 1, 1, 1) if root.difficulty == "hard" else theme.text_secondary
                            on_release: root.set_difficulty("hard")

                SettingDivider:

                BoxLayout:
                    orientation: "horizontal"
                    size_hint_y: None
                    height: dp(44)

                    Label:
                        text: "Personal Best Override"
                        font_size: sp(13.5)
                        color: theme.text_primary
                        text_size: self.size
                        halign: "left"
                        valign: "middle"

                    Button:
                        text: root.manual_pb_label
                        font_size: sp(12.5)
                        bold: True
                        size_hint: None, None
                        size: dp(96), dp(34)
                        pos_hint: {"center_y": 0.5}
                        background_normal: ""
                        background_color: theme.accent_soft
                        color: theme.accent
                        on_release: root.open_manual_pb_dialog()

            # CO2 Table (Fixed Hold, Decreasing Breathe)
            SectionHeader:
                header_text: "CO2 Table"
                accent_color: 0.95, 0.63, 0.16, 1

            StyledCard:
                orientation: "vertical"
                size_hint_y: None
                height: self.minimum_height
                padding: dp(14), dp(10)
                spacing: 0

                SettingStepper:
                    setting_label: "Hold Time"
                    setting_value: root.co2_hold_time
                    min_value: 15
                    max_value: root.max_hold
                    step_value: 15
                    accent_color: 0.95, 0.63, 0.16, 1
                    locked: root.auto_configure
                    on_setting_value: root.set_int("co2_hold_time", self.setting_value)

                SettingDivider:

                SettingStepper:
                    setting_label: "Initial Breathe"
                    setting_value: root.co2_initial_breathe
                    min_value: 30
                    max_value: 300
                    step_value: 15
                    accent_color: 0.95, 0.63, 0.16, 1
                    locked: root.auto_configure
                    on_setting_value: root.set_int("co2_initial_breathe", self.setting_value)

                SettingDivider:

                SettingStepper:
                    setting_label: "Breathe Decrement"
                    setting_value: root.co2_breathe_decrement
                    min_value: 5
                    max_value: 30
                    step_value: 5
                    accent_color: 0.95, 0.63, 0.16, 1
                    locked: root.auto_configure
                    on_setting_value: root.set_int("co2_breathe_decrement", self.setting_value)

                SettingDivider:

                RoundsStepper:
                    rounds_value: root.co2_rounds
                    accent_color: 0.95, 0.63, 0.16, 1
                    locked: root.auto_configure
                    on_rounds_value: root.set_int("co2_rounds", self.rounds_value)

                SettingDivider:

                Label:
                    text: root.co2_summary
                    font_size: sp(12.5)
                    color: theme.text_secondary
                    size_hint_y: None
                    height: dp(32)
                    text_size: self.size
                    halign: "left"
                    valign: "middle"

            # O2 Table (Increasing Hold, Fixed Breathe)
            SectionHeader:
                header_text: "O2 Table"
                accent_color: 0.22, 0.49, 0.88, 1

            StyledCard:
                orientation: "vertical"
                size_hint_y: None
                height: self.minimum_height
                padding: dp(14), dp(10)
                spacing: 0

                SettingStepper:
                    setting_label: "Initial Hold"
                    setting_value: root.o2_initial_hold
                    min_value: 15
                    max_value: 300
                    step_value: 15
                    accent_color: 0.22, 0.49, 0.88, 1
                    locked: root.auto_configure
                    on_setting_value: root.set_int("o2_initial_hold", self.setting_value)

                SettingDivider:

                SettingStepper:
                    setting_label: "Hold Increment"
                    setting_value: root.o2_hold_increment
                    min_value: 5
                    max_value: 30
                    step_value: 5
                    accent_color: 0.22, 0.49, 0.88, 1
                    locked: root.auto_configure
                    on_setting_value: root.set_int("o2_hold_increment", self.setting_value)

                SettingDivider:

                SettingStepper:
                    setting_label: "Breathe Time"
                    setting_value: root.o2_breathe_time
                    min_value: 60
                    max_value: 300
                    step_value: 15
                    accent_color: 0.22, 0.49, 0.88, 1
                    locked: root.auto_configure
                    on_setting_value: root.set_int("o2_breathe_time", self.setting_value)

                SettingDivider:

                RoundsStepper:
                    rounds_value: root.o2_rounds
                    accent_color: 0.22, 0.49, 0.88, 1
                    locked: root.auto_configure
                    on_rounds_value: root.set_int("o2_rounds", self.rounds_value)

                SettingDivider:

                Label:
                    text: root.o2_summary
                    font_size: sp(12.5)
                    color: theme.text_secondary
                    size_hint_y: None
                    height: dp(32)
                    text_size: self.size
                    halign: "left"
                    valign: "middle"

            # Training Experience
            SectionHeader:
                header_text: "Training Experience"
                accent_color: theme.accent

            StyledCard:
                orientation: "vertical"
                size_hint_y: None
                height: self.minimum_height
                padding: dp(14), dp(8)
                spacing: 0

                BoxLayout:
                    orientation: "horizontal"
                    size_hint_y: None
                    height: dp(46)

                    Label:
                        text: "Night Dive Dark Mode"
                        font_size: sp(13.5)
                        color: theme.text_primary
                        text_size: self.size
                        halign: "left"
                        valign: "middle"

                    ToggleSwitch:
                        active: root.dark_mode
                        on_active: root.set_dark_mode(self.active)
                        pos_hint: {"center_y": 0.5}

                SettingDivider:

                BoxLayout:
                    orientation: "horizontal"
                    size_hint_y: None
                    height: dp(46)

                    Label:
                        text: "Sound Cues"
                        font_size: sp(13.5)
                        color: theme.text_primary
                        text_size: self.size
                        halign: "left"
                        valign: "middle"

                    ToggleSwitch:
                        active: root.sound_enabled
                        on_active: root.set_bool("sound_enabled", self.active)
                        pos_hint: {"center_y": 0.5}

                SettingDivider:

                BoxLayout:
                    orientation: "horizontal"
                    size_hint_y: None
                    height: dp(46)

                    Label:
                        text: "Haptic Vibration"
                        font_size: sp(13.5)
                        color: theme.text_primary
                        text_size: self.size
                        halign: "left"
                        valign: "middle"

                    ToggleSwitch:
                        active: root.haptics_enabled
                        on_active: root.set_bool("haptics_enabled", self.active)
                        pos_hint: {"center_y": 0.5}

                SettingDivider:

                BoxLayout:
                    orientation: "horizontal"
                    size_hint_y: None
                    height: dp(46)

                    Label:
                        text: "Keep Screen On"
                        font_size: sp(13.5)
                        color: theme.text_primary
                        text_size: self.size
                        halign: "left"
                        valign: "middle"

                    ToggleSwitch:
                        active: root.keep_screen_on
                        on_active: root.set_bool("keep_screen_on", self.active)
                        pos_hint: {"center_y": 0.5}

                SettingDivider:

                BoxLayout:
                    orientation: "horizontal"
                    size_hint_y: None
                    height: dp(46)

                    Label:
                        text: "Blind-Hold Mode Default"
                        font_size: sp(13.5)
                        color: theme.text_primary
                        text_size: self.size
                        halign: "left"
                        valign: "middle"

                    ToggleSwitch:
                        active: root.blind_mode_default
                        on_active: root.set_bool("blind_mode_default", self.active)
                        pos_hint: {"center_y": 0.5}

                SettingDivider:

                BoxLayout:
                    orientation: "horizontal"
                    size_hint_y: None
                    height: dp(46)

                    Label:
                        text: "Table 10s-Remaining Cue"
                        font_size: sp(13.5)
                        color: theme.text_primary
                        text_size: self.size
                        halign: "left"
                        valign: "middle"

                    ToggleSwitch:
                        active: root.table_10s_cue
                        on_active: root.set_bool("table_10s_cue", self.active)
                        pos_hint: {"center_y": 0.5}

                SettingDivider:

                BoxLayout:
                    orientation: "horizontal"
                    size_hint_y: None
                    height: dp(46)

                    Label:
                        text: "Free Prep Countdown"
                        font_size: sp(13.5)
                        color: theme.text_primary
                        text_size: self.size
                        halign: "left"
                        valign: "middle"

                    Button:
                        text: root.prep_label
                        font_size: sp(12.5)
                        bold: True
                        size_hint: None, None
                        size: dp(84), dp(34)
                        pos_hint: {"center_y": 0.5}
                        background_normal: ""
                        background_color: theme.accent_soft
                        color: theme.accent
                        on_release: root.cycle_prep()

                SettingDivider:

                BoxLayout:
                    orientation: "horizontal"
                    size_hint_y: None
                    height: dp(46)

                    Label:
                        text: "Recovery Breathing"
                        font_size: sp(13.5)
                        color: theme.text_primary
                        text_size: self.size
                        halign: "left"
                        valign: "middle"

                    Button:
                        text: root.recovery_label
                        font_size: sp(12.5)
                        bold: True
                        size_hint: None, None
                        size: dp(84), dp(34)
                        pos_hint: {"center_y": 0.5}
                        background_normal: ""
                        background_color: theme.accent_soft
                        color: theme.accent
                        on_release: root.cycle_recovery()

                SettingDivider:

                BoxLayout:
                    orientation: "horizontal"
                    size_hint_y: None
                    height: dp(46)

                    Label:
                        text: "Free Hold Milestones"
                        font_size: sp(13.5)
                        color: theme.text_primary
                        text_size: self.size
                        halign: "left"
                        valign: "middle"

                    Button:
                        text: root.milestone_label
                        font_size: sp(12.5)
                        bold: True
                        size_hint: None, None
                        size: dp(84), dp(34)
                        pos_hint: {"center_y": 0.5}
                        background_normal: ""
                        background_color: theme.accent_soft
                        color: theme.accent
                        on_release: root.cycle_milestone()

            # Data & Backup
            SectionHeader:
                header_text: "Data & Backup"
                accent_color: theme.accent

            BoxLayout:
                orientation: "horizontal"
                size_hint_y: None
                height: dp(44)
                spacing: dp(10)

                OutlinedButton:
                    text: "Export JSON"
                    height: dp(44)
                    on_release: root.export_json()

                OutlinedButton:
                    text: "Export CSV"
                    height: dp(44)
                    on_release: root.export_csv()

            OutlinedButton:
                text: "Import Latest JSON Backup"
                size_hint_y: None
                height: dp(44)
                on_release: root.import_backup()

            OutlinedButton:
                text: "Reset Settings to Defaults"
                size_hint_y: None
                height: dp(44)
                on_release: root.confirm_reset()

            # Safety & About
            SectionHeader:
                header_text: "Guide & About"
                accent_color: theme.accent

            BoxLayout:
                orientation: "horizontal"
                size_hint_y: None
                height: dp(44)
                spacing: dp(10)

                OutlinedButton:
                    text: "Safety & Guide"
                    height: dp(44)
                    on_release: app.change_screen("onboarding_screen", "Welcome to Apno")

                OutlinedButton:
                    text: "About Apno"
                    height: dp(44)
                    on_release: app.change_screen("about_screen", "About")

            Widget:
                size_hint_y: None
                height: dp(12)
""")  # noqa: E501


class SettingsScreen(Screen):
    """Settings tab synchronized with PreferencesStore."""

    max_hold = NumericProperty(MAX_HOLD_SECONDS)

    co2_hold_time = NumericProperty(60)
    co2_initial_breathe = NumericProperty(120)
    co2_breathe_decrement = NumericProperty(15)
    co2_rounds = NumericProperty(8)

    o2_initial_hold = NumericProperty(30)
    o2_hold_increment = NumericProperty(10)
    o2_breathe_time = NumericProperty(120)
    o2_rounds = NumericProperty(6)

    auto_configure = BooleanProperty(False)
    difficulty = StringProperty("classic")
    dark_mode = BooleanProperty(False)
    keep_screen_on = BooleanProperty(True)
    sound_enabled = BooleanProperty(True)
    haptics_enabled = BooleanProperty(True)
    blind_mode_default = BooleanProperty(False)
    table_10s_cue = BooleanProperty(True)

    personal_best_text = StringProperty("No personal best yet")
    manual_pb_label = StringProperty("Auto")
    prep_label = StringProperty("Off")
    recovery_label = StringProperty("15s")
    milestone_label = StringProperty("Off")
    co2_summary = StringProperty("")
    o2_summary = StringProperty("")

    def __init__(self, **kwargs):
        self._syncing = True
        super().__init__(**kwargs)
        self._sync_from_prefs()
        self._syncing = False
        prefs.add_listener(self._sync_from_prefs)

    def on_enter(self):
        self._sync_from_prefs()

    def _sync_from_prefs(self) -> None:
        self._syncing = True
        try:
            snap = prefs.snapshot()
            self.co2_hold_time = int(snap["co2_hold_time"])
            self.co2_initial_breathe = int(snap["co2_initial_breathe"])
            self.co2_breathe_decrement = int(snap["co2_breathe_decrement"])
            self.co2_rounds = int(snap["co2_rounds"])

            self.o2_initial_hold = int(snap["o2_initial_hold"])
            self.o2_hold_increment = int(snap["o2_hold_increment"])
            self.o2_breathe_time = int(snap["o2_breathe_time"])
            self.o2_rounds = int(snap["o2_rounds"])

            self.auto_configure = bool(snap["auto_configure"])
            self.difficulty = str(snap["difficulty"])
            self.dark_mode = str(snap["theme_mode"]) == "dark"
            self.keep_screen_on = bool(snap["keep_screen_on"])
            self.sound_enabled = bool(snap["sound_enabled"])
            self.haptics_enabled = bool(snap["haptics_enabled"])
            self.blind_mode_default = bool(snap["blind_mode_default"])
            self.table_10s_cue = bool(snap["table_10s_cue"])

            manual_pb = int(snap.get("manual_pb", 0) or 0)
            self.manual_pb_label = format_mmss(manual_pb) if manual_pb > 0 else "Auto"

            pb = prefs.effective_pb()
            if pb and pb > 0:
                src = "manual" if manual_pb > 0 else "best hold"
                self.personal_best_text = (
                    f"Based on {src}: {format_mmss(pb)} (O2 capped at 80%)"
                )
            else:
                self.personal_best_text = "No personal best yet"

            prep = int(snap.get("prep_countdown", 0) or 0)
            self.prep_label = f"{prep}s" if prep > 0 else "Off"

            rec = int(snap.get("recovery_duration", 0) or 0)
            self.recovery_label = f"{rec}s" if rec > 0 else "Off"

            ms = int(snap.get("milestone_interval", 0) or 0)
            self.milestone_label = f"Every {ms}s" if ms > 0 else "Off"

            self._update_summaries()
        finally:
            self._syncing = False

    def _update_summaries(self) -> None:
        final_b = max(
            15,
            int(self.co2_initial_breathe)
            - (int(self.co2_rounds) - 1) * int(self.co2_breathe_decrement),
        )
        self.co2_summary = (
            f"{int(self.co2_rounds)} rounds · {format_mmss(self.co2_hold_time)} hold · "
            f"breathe {format_mmss(self.co2_initial_breathe)} -> {format_mmss(final_b)}"
        )

        final_h = int(self.o2_initial_hold) + (int(self.o2_rounds) - 1) * int(
            self.o2_hold_increment
        )
        self.o2_summary = (
            f"{int(self.o2_rounds)} rounds · hold {format_mmss(self.o2_initial_hold)} "
            f"-> {format_mmss(final_h)} · {format_mmss(self.o2_breathe_time)} breathe"
        )

    def set_int(self, key: str, value) -> None:
        if self._syncing:
            return
        if int(prefs.get(key, 0)) == int(value):
            return
        prefs.update(**{key: int(value)})

    def set_bool(self, key: str, value: bool) -> None:
        if self._syncing:
            return
        if bool(prefs.get(key, False)) == bool(value):
            return
        prefs.update(**{key: bool(value)})

    def set_difficulty(self, tier: str) -> None:
        if self._syncing or tier == self.difficulty:
            return
        prefs.update(difficulty=tier)

    def set_dark_mode(self, enabled: bool) -> None:
        if self._syncing:
            return
        mode = "dark" if enabled else "light"
        if prefs.get("theme_mode") == mode:
            return
        prefs.update(theme_mode=mode)

    def cycle_prep(self) -> None:
        opts = [0, 5, 10]
        cur = int(prefs.get("prep_countdown", 0))
        nxt = opts[(opts.index(cur) + 1) % len(opts)] if cur in opts else 5
        prefs.update(prep_countdown=nxt)

    def cycle_recovery(self) -> None:
        opts = [0, 15, 30]
        cur = int(prefs.get("recovery_duration", 15))
        nxt = opts[(opts.index(cur) + 1) % len(opts)] if cur in opts else 15
        prefs.update(recovery_duration=nxt)

    def cycle_milestone(self) -> None:
        opts = [0, 30, 60]
        cur = int(prefs.get("milestone_interval", 0))
        nxt = opts[(opts.index(cur) + 1) % len(opts)] if cur in opts else 30
        prefs.update(milestone_interval=nxt)

    def open_manual_pb_dialog(self) -> None:
        current = int(prefs.get("manual_pb", 0) or 0)
        manual_pb_dialog(
            current_pb_seconds=current,
            on_save=lambda sec: prefs.update(manual_pb=sec),
        )

    def export_json(self) -> None:
        try:
            filepath = export_sessions_json()
        except ExportError:
            show_toast("Export failed: could not write file")
            return
        if not filepath:
            show_toast("No training sessions to export")
            return
        if not share_file_android(filepath, "application/json"):
            show_toast(f"Exported {os.path.basename(filepath)}")

    def export_csv(self) -> None:
        try:
            filepath = export_sessions_csv()
        except ExportError:
            show_toast("CSV export failed")
            return
        if not filepath:
            show_toast("No training sessions to export")
            return
        if not share_file_android(filepath, "text/csv"):
            show_toast(f"Exported {os.path.basename(filepath)}")

    def import_backup(self) -> None:
        latest = find_latest_export_json()
        if not latest:
            show_toast("No apno_export_*.json file found in export folder")
            return

        def _do_import():
            try:
                res = import_sessions_json(latest, mode="merge")
            except BackupImportError as exc:
                show_toast(str(exc))
                return
            app = App.get_running_app()
            if app and app._screen_manager():
                app._screen_manager().get_screen("history_screen").mark_dirty()
            show_toast(
                f"Imported {res['imported']} sessions "
                f"({res['skipped']} duplicates skipped)"
            )

        confirm_dialog(
            title="Import Backup?",
            message=(
                f"Merge sessions from {os.path.basename(latest)}? "
                "Existing sessions are preserved."
            ),
            confirm_text="Import",
            on_confirm=_do_import,
        )

    def confirm_reset(self) -> None:
        confirm_dialog(
            title="Reset Settings?",
            message=(
                "Restore all training table parameters and preferences to defaults?"
            ),
            confirm_text="Reset",
            destructive=True,
            on_confirm=self.reset_defaults,
        )

    def reset_defaults(self) -> None:
        prefs.reset_defaults()
        show_toast("Settings reset to defaults")
