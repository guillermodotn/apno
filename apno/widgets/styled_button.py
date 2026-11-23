"""Theme-aware filled, outlined, and icon button widgets."""

from kivy.graphics import Color, Line, RoundedRectangle
from kivy.lang import Builder
from kivy.metrics import dp
from kivy.properties import (
    BooleanProperty,
    ColorProperty,
    NumericProperty,
    StringProperty,
)
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.label import Label

from apno.theme import theme
from apno.utils.icons import icon

Builder.load_string("""
<StyledButton>:
    size_hint_y: None
    height: dp(48)
    font_size: sp(16)
    bold: True
    color: root.text_color

<OutlinedButton>:
    size_hint_y: None
    height: dp(48)
    font_size: sp(16)
    bold: True

<IconButton>:
    font_name: "Icons"
    font_size: root.icon_size
    color: root.icon_color
    size_hint: None, None
    size: dp(44), dp(44)
""")


class StyledButton(ButtonBehavior, Label):
    """A styled filled primary button."""

    bg_color = ColorProperty([0.12, 0.36, 0.62, 1])
    text_color = ColorProperty([1, 1, 1, 1])
    use_theme_accent = BooleanProperty(True)
    radius = [10]

    def __init__(self, **kwargs):
        if "bg_color" in kwargs:
            kwargs.setdefault("use_theme_accent", False)
        super().__init__(**kwargs)
        self._pressed = False
        self.bind(pos=self._update_canvas, size=self._update_canvas)
        self.bind(bg_color=self._update_canvas)
        theme.bind(accent=self._update_canvas)
        self._update_canvas()

    def _effective_bg(self):
        base = list(theme.accent) if self.use_theme_accent else list(self.bg_color)
        if self._pressed:
            return [c * 0.82 for c in base[:3]] + [base[3]]
        return base

    def _update_canvas(self, *args):
        self.canvas.before.clear()
        with self.canvas.before:
            Color(*self._effective_bg())
            RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(self.radius[0])])

    def on_press(self):
        self._pressed = True
        self._update_canvas()

    def on_release(self):
        self._pressed = False
        self._update_canvas()


class OutlinedButton(ButtonBehavior, Label):
    """A styled outlined secondary button."""

    border_color = ColorProperty([0.12, 0.36, 0.62, 1])
    use_theme_accent = BooleanProperty(True)
    radius = [10]

    def __init__(self, **kwargs):
        if "border_color" in kwargs:
            kwargs.setdefault("use_theme_accent", False)
        super().__init__(**kwargs)
        self._pressed = False
        self.bind(pos=self._update_canvas, size=self._update_canvas)
        self.bind(border_color=self._update_canvas)
        theme.bind(
            accent=self._update_canvas,
            surface=self._update_canvas,
            surface_pressed=self._update_canvas,
        )
        self._update_canvas()

    def _effective_border(self):
        return list(theme.accent) if self.use_theme_accent else list(self.border_color)

    def _update_canvas(self, *args):
        border = self._effective_border()
        self.color = border
        bg = theme.surface_pressed if self._pressed else theme.surface
        self.canvas.before.clear()
        with self.canvas.before:
            Color(*bg)
            RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(self.radius[0])])
            Color(*border)
            Line(
                rounded_rectangle=(
                    self.x,
                    self.y,
                    self.width,
                    self.height,
                    dp(self.radius[0]),
                ),
                width=1.2,
            )

    def on_press(self):
        self._pressed = True
        self._update_canvas()

    def on_release(self):
        self._pressed = False
        self._update_canvas()


class IconButton(ButtonBehavior, Label):
    """A button that displays a Material Design Icon."""

    icon_name = StringProperty("home")
    icon_size = NumericProperty(24)
    icon_color = ColorProperty([0.3, 0.3, 0.3, 1])

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._pressed = False
        self.bind(icon_name=self._update_icon)
        self.bind(icon_color=self._sync_color)
        self._update_icon()

    def _update_icon(self, *args):
        self.text = icon(self.icon_name)

    def _sync_color(self, *args):
        if not self._pressed:
            self.color = self.icon_color

    def on_press(self):
        self._pressed = True
        self.color = [c * 0.7 for c in self.icon_color[:3]] + [self.icon_color[3]]

    def on_release(self):
        self._pressed = False
        self.color = self.icon_color
