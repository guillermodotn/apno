"""Theme-aware card widgets with rounded corners and subtle shadows."""

from kivy.graphics import Color, RoundedRectangle
from kivy.lang import Builder
from kivy.metrics import dp
from kivy.properties import BooleanProperty, ColorProperty, ListProperty
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout

from apno.theme import theme

Builder.load_string("""
<StyledCard>:
    padding: dp(14)
    spacing: dp(8)
""")


class StyledCard(BoxLayout):
    """A card widget with rounded corners and subtle shadow."""

    bg_color = ColorProperty([1, 1, 1, 1])
    use_theme_bg = BooleanProperty(True)
    radius = ListProperty([14])

    def __init__(self, **kwargs):
        if "bg_color" in kwargs:
            kwargs.setdefault("use_theme_bg", False)
        super().__init__(**kwargs)
        self._pressed = False
        self.bind(pos=self._update_canvas, size=self._update_canvas)
        self.bind(bg_color=self._update_canvas, radius=self._update_canvas)
        theme.bind(
            surface=self._update_canvas,
            surface_pressed=self._update_canvas,
            card_shadow=self._update_canvas,
        )
        self._update_canvas()

    def _active_bg(self):
        if self._pressed:
            return theme.surface_pressed
        if self.use_theme_bg:
            return theme.surface
        return self.bg_color

    def _update_canvas(self, *args):
        self.canvas.before.clear()
        with self.canvas.before:
            Color(*theme.card_shadow)
            RoundedRectangle(
                pos=(self.x + dp(1), self.y - dp(2)),
                size=self.size,
                radius=self.radius,
            )
            Color(*self._active_bg())
            RoundedRectangle(pos=self.pos, size=self.size, radius=self.radius)


class ClickableCard(ButtonBehavior, StyledCard):
    """A card that responds cleanly to taps in both light and dark modes."""

    def on_press(self):
        self._pressed = True
        self._update_canvas()

    def on_release(self):
        self._pressed = False
        self._update_canvas()
