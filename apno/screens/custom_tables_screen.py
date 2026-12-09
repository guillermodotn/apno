"""Custom Tables & Built-in Presets management screen."""

from __future__ import annotations

from kivy.app import App
from kivy.lang import Builder
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.screenmanager import Screen

from apno.domain.training import (
    BUILTIN_CUSTOM_PRESETS,
    TRAINING_TYPES,
    format_duration_human,
    summarize_schedule,
)
from apno.theme import theme
from apno.utils.database import (
    delete_custom_table,
    get_custom_tables,
    save_custom_table,
)
from apno.utils.toast import show_toast
from apno.widgets.dialogs import confirm_dialog, custom_table_dialog
from apno.widgets.styled_button import IconButton, OutlinedButton
from apno.widgets.styled_card import StyledCard

Builder.load_string("""
#:import theme apno.theme.theme
#:import StyledButton apno.widgets.styled_button.StyledButton

<CustomTablesScreen>:
    BoxLayout:
        orientation: "vertical"
        padding: dp(16)
        spacing: dp(12)

        StyledButton:
            text: "+ Create Custom Table"
            height: dp(46)
            on_release: root.open_creator()

        ScrollView:
            do_scroll_x: False
            bar_width: dp(4)

            BoxLayout:
                id: tables_container
                orientation: "vertical"
                size_hint_y: None
                height: self.minimum_height
                spacing: dp(12)
""")


class CustomTablesScreen(Screen):
    """Browse built-in presets (Warm-Up, Box, Pyramid) and manage custom tables."""

    def on_enter(self):
        self._refresh()

    def _refresh(self) -> None:
        container = self.ids.tables_container
        container.clear_widgets()

        user_tables = get_custom_tables()
        if user_tables:
            container.add_widget(self._section_label("Your Custom Tables"))
            for table in user_tables:
                container.add_widget(self._build_table_card(table))

        container.add_widget(self._section_label("Built-In Presets"))
        for preset in BUILTIN_CUSTOM_PRESETS:
            container.add_widget(self._build_table_card(preset))

    def _section_label(self, text: str) -> Label:
        lbl = Label(
            text=text,
            font_size=sp(13),
            bold=True,
            color=list(theme.text_muted),
            size_hint_y=None,
            height=dp(24),
            halign="left",
            valign="middle",
        )
        lbl.bind(size=lambda w, s: setattr(w, "text_size", s))
        return lbl

    def _build_table_card(self, table: dict) -> StyledCard:
        card = StyledCard(
            orientation="vertical",
            size_hint_y=None,
            spacing=dp(6),
            padding=dp(14),
        )
        card.bind(minimum_height=card.setter("height"))

        header = BoxLayout(size_hint_y=None, height=dp(28), spacing=dp(6))
        title = Label(
            text=table["name"],
            font_size=sp(16),
            bold=True,
            color=list(theme.text_primary),
            halign="left",
            valign="middle",
        )
        title.bind(size=lambda w, s: setattr(w, "text_size", s))
        header.add_widget(title)

        if not table.get("builtin"):
            edit_btn = IconButton(
                icon_name="pencil",
                icon_size=sp(20),
                icon_color=list(theme.text_secondary),
                size=(dp(34), dp(34)),
            )
            edit_btn.bind(on_release=lambda *_, t=table: self.open_editor(t))
            header.add_widget(edit_btn)

            del_btn = IconButton(
                icon_name="delete",
                icon_size=sp(20),
                icon_color=list(theme.danger),
                size=(dp(34), dp(34)),
            )
            del_btn.bind(on_release=lambda *_, t=table: self.request_delete(t))
            header.add_widget(del_btn)

        card.add_widget(header)

        if table.get("description"):
            desc = Label(
                text=table["description"],
                font_size=sp(13),
                color=list(theme.text_secondary),
                size_hint_y=None,
                height=dp(32),
                halign="left",
                valign="top",
            )
            desc.bind(size=lambda w, s: setattr(w, "text_size", s))
            card.add_widget(desc)

        summary = summarize_schedule(table.get("rounds") or [])
        meta = Label(
            text=(
                f"{summary['total_rounds']} rounds  |  "
                f"Total {format_duration_human(summary['total_seconds'])}  |  "
                f"Apnea {format_duration_human(summary['total_apnea_seconds'])}"
            ),
            font_size=sp(12),
            bold=True,
            color=list(TRAINING_TYPES["custom"]["color"]),
            size_hint_y=None,
            height=dp(20),
            halign="left",
            valign="middle",
        )
        meta.bind(size=lambda w, s: setattr(w, "text_size", s))
        card.add_widget(meta)

        launch = OutlinedButton(
            text="Start Table",
            height=dp(40),
            border_color=list(TRAINING_TYPES["custom"]["color"]),
            use_theme_accent=False,
        )
        launch.bind(on_release=lambda *_, t=table: self.launch_table(t))
        card.add_widget(launch)

        return card

    def launch_table(self, table: dict) -> None:
        app = App.get_running_app()
        if not app:
            return
        sm = app._screen_manager()
        if sm is None:
            return
        screen = sm.get_screen("custom_table")
        screen.load_table(table["name"], table.get("rounds") or [])
        app.change_screen("custom_table", table["name"])

    def open_creator(self) -> None:
        def _on_save(name, desc, rounds):
            save_custom_table(name=name, description=desc, rounds=rounds)
            show_toast(f"Saved '{name}'")
            self._refresh()

        custom_table_dialog(on_save=_on_save)

    def open_editor(self, table: dict) -> None:
        def _on_save(name, desc, rounds):
            save_custom_table(
                name=name, description=desc, rounds=rounds, table_id=table["id"]
            )
            show_toast(f"Updated '{name}'")
            self._refresh()

        custom_table_dialog(on_save=_on_save, initial_table=table)

    def request_delete(self, table: dict) -> None:
        def _do_delete():
            delete_custom_table(table["id"])
            show_toast(f"Deleted '{table['name']}'")
            self._refresh()

        confirm_dialog(
            title="Delete Custom Table?",
            message=f"Remove '{table['name']}' permanently?",
            confirm_text="Delete",
            destructive=True,
            on_confirm=_do_delete,
        )
