"""Circular progress indicator with non-overlapping animations and tap pulse."""

from kivy.animation import Animation
from kivy.clock import Clock
from kivy.graphics import Color, Ellipse, Line
from kivy.properties import ListProperty, NumericProperty
from kivy.uix.widget import Widget

from apno.theme import theme


class ProgressCircle(Widget):
    """A circular progress indicator with smooth, race-free animations."""

    progress = NumericProperty(0)  # Progress percentage (0 to 100)
    progress_color = ListProperty([0.12, 0.36, 0.62, 1])
    line_width = NumericProperty(8)
    overlay_progress = NumericProperty(0)  # Second ring progress (0 to 100)
    overlay_color = ListProperty([0.85, 0.65, 0.1, 1])  # Gold
    pulse_alpha = NumericProperty(0.0)
    pulse_scale = NumericProperty(0.75)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.bind(progress=self.update_canvas)
        self.bind(progress_color=self.update_canvas)
        self.bind(overlay_progress=self.update_canvas)
        self.bind(overlay_color=self.update_canvas)
        self.bind(pulse_alpha=self.update_canvas, pulse_scale=self.update_canvas)
        self.bind(pos=self.update_canvas, size=self.update_canvas)
        theme.bind(progress_track=self.update_canvas)
        Clock.schedule_once(self._initial_draw, 0)

    def _initial_draw(self, dt):
        self.update_canvas()

    def update_canvas(self, *args):
        """Redraw the progress circle and optional contraction tap ripple."""
        if self.width <= 1 or self.height <= 1:
            return

        self.canvas.clear()

        radius = min(self.width, self.height) / 2 - self.line_width - 5
        if radius <= 0:
            return

        with self.canvas:
            # Subtle expanding ripple on contraction tap
            if self.pulse_alpha > 0.01:
                r_pulse = radius * float(self.pulse_scale)
                c = self.progress_color
                Color(c[0], c[1], c[2], float(self.pulse_alpha))
                Ellipse(
                    pos=(self.center_x - r_pulse, self.center_y - r_pulse),
                    size=(r_pulse * 2, r_pulse * 2),
                )

            # Background track
            Color(*theme.progress_track)
            Line(
                circle=(self.center_x, self.center_y, radius),
                width=self.line_width / 2,
            )

            # Primary progress arc
            if self.progress > 0:
                Color(*self.progress_color)
                angle = 360 * self.progress / 100
                Line(
                    circle=(self.center_x, self.center_y, radius, 90, 90 - angle),
                    width=self.line_width,
                    cap="round",
                )

            # Overlay arc (overtime / PB ring)
            if self.overlay_progress > 0:
                Color(*self.overlay_color)
                overlay_angle = 360 * self.overlay_progress / 100
                Line(
                    circle=(
                        self.center_x,
                        self.center_y,
                        radius,
                        90,
                        90 - overlay_angle,
                    ),
                    width=self.line_width,
                    cap="round",
                )

    def on_size(self, *args):
        self.update_canvas()

    def pulse_feedback(self) -> None:
        """Emit a soft visual ripple inside the circle (e.g. contraction tap)."""
        Animation.cancel_all(self, "pulse_alpha", "pulse_scale")
        self.pulse_scale = 0.62
        self.pulse_alpha = 0.28
        Animation(
            pulse_scale=0.98, pulse_alpha=0.0, duration=0.38, t="out_cubic"
        ).start(self)

    def set_progress(self, value: float, duration: float = 0.25) -> None:
        """Set or smoothly animate progress without stacking animations."""
        value = max(0.0, min(100.0, float(value)))
        Animation.cancel_all(self, "progress")
        if duration <= 0:
            self.progress = value
        else:
            Animation(progress=value, duration=duration, t="out_quad").start(self)

    def set_overlay(self, value: float, duration: float = 0.25) -> None:
        """Set or smoothly animate overlay progress without stacking animations."""
        value = max(0.0, min(100.0, float(value)))
        Animation.cancel_all(self, "overlay_progress")
        if duration <= 0:
            self.overlay_progress = value
        else:
            Animation(overlay_progress=value, duration=duration, t="out_quad").start(
                self
            )

    def reset(self) -> None:
        """Reset both progress rings to zero."""
        self.set_progress(0, duration=0.2)
        self.set_overlay(0, duration=0.2)
