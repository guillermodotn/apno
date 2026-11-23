"""4-tab bottom navigation bar for one-handed ergonomics."""

from kivy.app import App
from kivy.graphics import Color, Rectangle
from kivy.lang import Builder
from kivy.metrics import dp
from kivy.properties import BooleanProperty, StringProperty
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout

from apno.theme import theme
from apno.utils.icons import icon

Builder.load_string("""
#:import theme apno.theme.theme

<BottomNavItem>:
    orientation: "vertical"
    padding: 0, dp(6)
    spacing: dp(2)

    Label:
        text: root.icon_char
        font_name: "Icons"
        font_size: sp(22)
        color: theme.nav_active if root.active else theme.nav_inactive
        size_hint_y: 0.6

    Label:
        text: root.label
        font_size: sp(11)
        bold: root.active
        color: theme.nav_active if root.active else theme.nav_inactive
        size_hint_y: 0.4


<BottomNavBar>:
    orientation: "horizontal"
    size_hint_y: None
    height: dp(58) if root.visible else 0
    opacity: 1 if root.visible else 0
    disabled: not root.visible

    BottomNavItem:
        tab_name: "home"
        tab_title: "Apno"
        icon_name: "lungs"
        label: "Train"
        active: root.active_tab == "home"

    BottomNavItem:
        tab_name: "stats_screen"
        tab_title: "Progress"
        icon_name: "chart-line"
        label: "Progress"
        active: root.active_tab == "stats_screen"

    BottomNavItem:
        tab_name: "history_screen"
        tab_title: "History"
        icon_name: "history"
        label: "History"
        active: root.active_tab == "history_screen"

    BottomNavItem:
        tab_name: "settings_screen"
        tab_title: "Settings"
        icon_name: "cog"
        label: "Settings"
        active: root.active_tab == "settings_screen"
""")


class BottomNavItem(ButtonBehavior, BoxLayout):
    """Single tab button inside BottomNavBar."""

    tab_name = StringProperty("")
    tab_title = StringProperty("")
    icon_name = StringProperty("")
    icon_char = StringProperty("")
    label = StringProperty("")
    active = BooleanProperty(False)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.bind(icon_name=self._sync_icon)
        self._sync_icon()

    def _sync_icon(self, *_args):
        self.icon_char = icon(self.icon_name) if self.icon_name else ""

    def on_release(self):
        app = App.get_running_app()
        if app is not None and self.tab_name:
            app.change_screen(self.tab_name, self.tab_title)


class BottomNavBar(BoxLayout):
    """Persistent bottom navigation bar for the four primary tabs."""

    active_tab = StringProperty("home")
    visible = BooleanProperty(True)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.bind(pos=self._update_canvas, size=self._update_canvas)
        self.bind(visible=self._update_canvas)
        theme.bind(nav_bg=self._update_canvas, nav_border=self._update_canvas)
        self._update_canvas()

    def _update_canvas(self, *_args):
        self.canvas.before.clear()
        if not self.visible or self.height <= 0:
            return
        with self.canvas.before:
            Color(*theme.nav_bg)
            Rectangle(pos=self.pos, size=self.size)
            Color(*theme.nav_border)
            Rectangle(pos=(self.x, self.top - dp(1)), size=(self.width, dp(1)))
