"""Top AppBar with theme reactivity and dynamic back navigation."""

from kivy.app import App
from kivy.graphics import Color, Rectangle
from kivy.lang import Builder
from kivy.metrics import dp
from kivy.properties import BooleanProperty, StringProperty
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label

from apno.theme import theme
from apno.utils.icons import icon


class AppBarIconButton(ButtonBehavior, Label):
    """Icon action button inside the AppBar."""

    icon_name = StringProperty("")

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.font_name = "Icons"
        self.font_size = "24sp"
        self.size_hint = (None, None)
        self.size = (dp(44), dp(44))
        self.bind(icon_name=self._sync_icon)
        theme.bind(appbar_text=self._sync_color)
        self._sync_icon()
        self._sync_color()

    def _sync_icon(self, *_args):
        self.text = icon(self.icon_name) if self.icon_name else ""

    def _sync_color(self, *_args):
        self.color = list(theme.appbar_text)


Builder.load_string("""
#:import theme apno.theme.theme

<AppBar>:
    size_hint_y: None
    height: dp(54)
    padding: dp(8), 0
    spacing: dp(4)

    AppBarIconButton:
        id: nav_button
        icon_name: "arrow-left" if root.show_back else ""
        opacity: 1 if root.show_back else 0
        disabled: not root.show_back
        width: dp(44) if root.show_back else dp(8)
        pos_hint: {"center_y": 0.5}
        on_release: root.on_back_press()

    Label:
        id: title
        text: root.title
        font_size: sp(20)
        bold: True
        color: theme.appbar_text
        text_size: self.size
        halign: "left"
        valign: "center"
        padding: dp(4), 0

    AppBarIconButton:
        id: action_button
        icon_name: root.action_icon
        opacity: 1 if root.action_icon else 0
        disabled: not bool(root.action_icon)
        width: dp(44) if root.action_icon else dp(0)
        pos_hint: {"center_y": 0.5}
        on_release: root.on_action_press()
""")


class AppBar(BoxLayout):
    """Top app bar with optional back arrow and right-side action button."""

    title = StringProperty("Apno")
    show_back = BooleanProperty(False)
    action_icon = StringProperty("")

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._action_callback = None
        self.bind(pos=self._update_canvas, size=self._update_canvas)
        theme.bind(appbar_bg=self._update_canvas)
        self._update_canvas()

    def _update_canvas(self, *args):
        self.canvas.before.clear()
        with self.canvas.before:
            Color(*theme.appbar_bg)
            Rectangle(pos=self.pos, size=self.size)

    def set_action(self, icon_name: str = "", callback=None) -> None:
        """Configure or clear the right-side action button."""
        self.action_icon = icon_name
        self._action_callback = callback

    def on_back_press(self) -> None:
        app = App.get_running_app()
        if app is not None:
            app._handle_back_button()

    def on_action_press(self) -> None:
        if callable(self._action_callback):
            self._action_callback()
