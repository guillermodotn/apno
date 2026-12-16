"""About & Safety screen with theme reactivity and dynamic text sizing."""

from __future__ import annotations

import os
import webbrowser

from kivy.lang import Builder
from kivy.logger import Logger
from kivy.properties import StringProperty
from kivy.uix.screenmanager import Screen

from apno import __version__
from apno.utils.icons import icon
from apno.utils.toast import show_toast

WEBSITE_URL = "https://guillermodotn.github.io/apno/"
GITHUB_URL = "https://github.com/guillermodotn/apno"
LOGO_PATH = os.path.normpath(
    os.path.join(os.path.dirname(__file__), "..", "assets", "images", "logo.png")
)

Builder.load_string("""
#:import theme apno.theme.theme
#:import ClickableCard apno.widgets.styled_card.ClickableCard
#:import OutlinedButton apno.widgets.styled_button.OutlinedButton

<AboutScreen>:
    ScrollView:
        do_scroll_x: False

        BoxLayout:
            orientation: "vertical"
            padding: dp(20)
            spacing: dp(14)
            size_hint_y: None
            height: self.minimum_height

            Image:
                source: root.logo_path
                size_hint_y: None
                height: dp(104)

            Label:
                text: "Apno"
                font_size: sp(26)
                bold: True
                color: theme.accent
                size_hint_y: None
                height: dp(36)

            Label:
                text: root.version_text
                font_size: sp(13.5)
                color: theme.text_muted
                size_hint_y: None
                height: dp(20)

            Label:
                text: root.description_text
                font_size: sp(14)
                color: theme.text_secondary
                size_hint_y: None
                height: self.texture_size[1]
                text_size: self.width, None
                halign: "center"

            ClickableCard:
                orientation: "horizontal"
                size_hint_y: None
                height: dp(68)
                spacing: dp(12)
                on_release: root.open_website()

                Label:
                    text: root.icon_web
                    font_name: "Icons"
                    font_size: sp(26)
                    color: theme.accent
                    size_hint_x: None
                    width: dp(32)

                BoxLayout:
                    orientation: "vertical"
                    spacing: dp(2)

                    Label:
                        text: "Website"
                        font_size: sp(15)
                        bold: True
                        color: theme.text_primary
                        text_size: self.size
                        halign: "left"
                        valign: "bottom"

                    Label:
                        text: "guillermodotn.github.io/apno"
                        font_size: sp(12)
                        color: theme.text_muted
                        text_size: self.size
                        halign: "left"
                        valign: "top"

            ClickableCard:
                orientation: "horizontal"
                size_hint_y: None
                height: dp(68)
                spacing: dp(12)
                on_release: root.open_github()

                Label:
                    text: root.icon_github
                    font_name: "Icons"
                    font_size: sp(26)
                    color: theme.text_primary
                    size_hint_x: None
                    width: dp(32)

                BoxLayout:
                    orientation: "vertical"
                    spacing: dp(2)

                    Label:
                        text: "Source Code (Open Source · MIT)"
                        font_size: sp(15)
                        bold: True
                        color: theme.text_primary
                        text_size: self.size
                        halign: "left"
                        valign: "bottom"

                    Label:
                        text: "github.com/guillermodotn/apno"
                        font_size: sp(12)
                        color: theme.text_muted
                        text_size: self.size
                        halign: "left"
                        valign: "top"

            BoxLayout:
                size_hint_y: None
                height: dp(30)
                spacing: dp(8)

                Label:
                    text: root.icon_alert
                    font_name: "Icons"
                    font_size: sp(22)
                    color: theme.danger
                    size_hint_x: None
                    width: dp(28)

                Label:
                    text: "Safety Guidelines"
                    font_size: sp(17)
                    bold: True
                    color: theme.danger
                    text_size: self.size
                    halign: "left"
                    valign: "middle"

            Label:
                text: root.safety_text
                font_size: sp(14)
                color: theme.text_secondary
                size_hint_y: None
                height: self.texture_size[1] + dp(8)
                text_size: self.width, None
                halign: "left"
                line_height: 1.3

            OutlinedButton:
                text: "Replay Onboarding Guide"
                size_hint_y: None
                height: dp(44)
                on_release: app.change_screen("onboarding_screen", "Welcome to Apno")

            Widget:
                size_hint_y: None
                height: dp(16)
""")


class AboutScreen(Screen):
    logo_path = StringProperty(LOGO_PATH)
    version_text = StringProperty(f"Version {__version__}")
    description_text = StringProperty(
        "Free, open-source apnea training & tracking for freedivers, "
        "spearfishers, and anyone building calm breath-hold capacity."
    )
    icon_web = StringProperty(icon("web"))
    icon_github = StringProperty(icon("github"))
    icon_alert = StringProperty(icon("alert"))
    safety_text = StringProperty(
        "- Never practice breath holds in or near water alone\n"
        "- Always train dry while lying down or seated safely\n"
        "- Never hyperventilate before a breath hold\n"
        "- Finish holds with 3-4 calm recovery hook breaths\n"
        "- Stop immediately if dizzy, faint, or unwell\n"
        "- Progress gradually and consult a physician if needed"
    )

    def _open_url(self, url: str) -> None:
        try:
            webbrowser.open(url)
        except Exception:
            Logger.exception("AboutScreen: could not open %s", url)
            show_toast(f"Visit {url}")

    def open_website(self):
        self._open_url(WEBSITE_URL)

    def open_github(self):
        self._open_url(GITHUB_URL)
