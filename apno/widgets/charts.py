"""Native Kivy Canvas charts for hold progression and contraction phase analysis."""

from __future__ import annotations

from typing import Any

from kivy.graphics import Color, Ellipse, Line, RoundedRectangle
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.widget import Widget

from apno.domain.training import TRAINING_TYPES, format_mmss
from apno.theme import theme


def compute_rolling_average(values: list[float], window: int = 3) -> list[float]:
    """Compute a trailing rolling average for trend-line rendering."""
    if not values:
        return []
    w = max(1, int(window))
    result: list[float] = []
    for i in range(len(values)):
        start = max(0, i - w + 1)
        slice_vals = values[start : i + 1]
        result.append(sum(slice_vals) / len(slice_vals))
    return result


class LineProgressionChart(BoxLayout):
    """Line chart with Y-axis time labels and a 3-session rolling trend line."""

    def __init__(self, **kwargs):
        super().__init__(orientation="vertical", spacing=dp(6), **kwargs)
        self.size_hint_y = None
        self.height = dp(185)
        self._points: list[dict[str, Any]] = []

        plot_row = BoxLayout(orientation="horizontal", size_hint_y=1, spacing=dp(4))

        # Left Y-axis column (max / mid / min)
        y_col = BoxLayout(orientation="vertical", size_hint_x=None, width=dp(36))
        self._y_top = Label(text="", font_size=sp(10), halign="right", valign="top")
        self._y_mid = Label(text="", font_size=sp(10), halign="right", valign="middle")
        self._y_bot = Label(text="", font_size=sp(10), halign="right", valign="bottom")
        for lbl in (self._y_top, self._y_mid, self._y_bot):
            lbl.bind(size=lambda w, s: setattr(w, "text_size", s))
            y_col.add_widget(lbl)
        plot_row.add_widget(y_col)

        self._canvas_widget = Widget(size_hint_y=1)
        self._canvas_widget.bind(pos=self._draw, size=self._draw)
        plot_row.add_widget(self._canvas_widget)
        self.add_widget(plot_row)

        self._footer = BoxLayout(size_hint_y=None, height=dp(18))
        self._left_lbl = Label(
            text="", font_size=sp(11), halign="left", valign="middle"
        )
        self._left_lbl.bind(size=lambda w, s: setattr(w, "text_size", s))
        self._mid_lbl = Label(
            text="", font_size=sp(11), halign="center", valign="middle"
        )
        self._mid_lbl.bind(size=lambda w, s: setattr(w, "text_size", s))
        self._right_lbl = Label(
            text="", font_size=sp(11), halign="right", valign="middle"
        )
        self._right_lbl.bind(size=lambda w, s: setattr(w, "text_size", s))
        self._footer.add_widget(self._left_lbl)
        self._footer.add_widget(self._mid_lbl)
        self._footer.add_widget(self._right_lbl)
        self.add_widget(self._footer)

        theme.bind(
            divider=self._draw,
            text_muted=self._sync_colors,
            accent=self._draw,
        )
        self._sync_colors()

    def _sync_colors(self, *_args):
        for lbl in (
            self._left_lbl,
            self._mid_lbl,
            self._right_lbl,
            self._y_top,
            self._y_mid,
            self._y_bot,
        ):
            lbl.color = list(theme.text_muted)

    def _bounds(self) -> tuple[float, float]:
        durations = [float(p["duration"]) for p in self._points]
        max_val = max(durations) * 1.08
        min_val = max(0.0, min(durations) * 0.82) if len(durations) > 1 else 0.0
        if max_val - min_val < 10.0:
            max_val = min_val + 10.0
        return min_val, max_val

    def set_data(self, points: list[dict[str, Any]]) -> None:
        """Supply chronological points with 'date' and 'duration' keys."""
        self._points = points
        if points:
            best = max(p["duration"] for p in points)
            min_v, max_v = self._bounds()
            self._y_top.text = format_mmss(max_v)
            self._y_mid.text = format_mmss((min_v + max_v) / 2.0)
            self._y_bot.text = format_mmss(min_v)
            self._left_lbl.text = points[0]["date"][5:]
            self._mid_lbl.text = f"Peak: {format_mmss(best)} ({len(points)} holds)"
            self._right_lbl.text = points[-1]["date"][5:]
        else:
            self._y_top.text = ""
            self._y_mid.text = ""
            self._y_bot.text = ""
            self._left_lbl.text = ""
            self._mid_lbl.text = "Complete Free holds to see your progression"
            self._right_lbl.text = ""
        self._draw()

    def _draw(self, *_args):
        w = self._canvas_widget
        w.canvas.clear()
        if w.width <= dp(20) or w.height <= dp(20):
            return

        pad_x = dp(10)
        pad_y = dp(10)
        plot_x = w.x + pad_x
        plot_y = w.y + pad_y
        plot_w = w.width - pad_x * 2
        plot_h = w.height - pad_y * 2

        with w.canvas:
            # Subtle horizontal grid lines
            Color(*theme.divider)
            for frac in (0.0, 0.5, 1.0):
                y = plot_y + frac * plot_h
                Line(points=[plot_x, y, plot_x + plot_w, y], width=1)

            if not self._points:
                return

            durations = [float(p["duration"]) for p in self._points]
            min_val, max_val = self._bounds()
            span = max(10.0, max_val - min_val)

            n = len(durations)
            coords: list[float] = []
            for idx, val in enumerate(durations):
                x = plot_x + plot_w / 2 if n == 1 else plot_x + (idx / (n - 1)) * plot_w
                y = plot_y + ((val - min_val) / span) * plot_h
                coords.extend([x, y])

            # 3-session rolling trend line (soft teal behind the main line)
            if n >= 3:
                trend = compute_rolling_average(durations, window=3)
                trend_coords: list[float] = []
                for idx, tval in enumerate(trend):
                    x = plot_x + (idx / (n - 1)) * plot_w
                    y = plot_y + ((tval - min_val) / span) * plot_h
                    trend_coords.extend([x, y])
                Color(0.16, 0.66, 0.45, 0.55)
                Line(points=trend_coords, width=dp(1.6))

            # Main progression line
            line_color = TRAINING_TYPES["free"]["color"]
            if n >= 2:
                Color(*line_color)
                Line(points=coords, width=dp(2))

            # Data points
            dot_r = dp(3.8)
            Color(*line_color)
            for i in range(0, len(coords), 2):
                Ellipse(
                    pos=(coords[i] - dot_r, coords[i + 1] - dot_r),
                    size=(dot_r * 2, dot_r * 2),
                )


class PhaseBreakdownChart(BoxLayout):
    """Stacked bar chart comparing Easy Phase vs Struggle Phase per Free hold."""

    def __init__(self, **kwargs):
        super().__init__(orientation="vertical", spacing=dp(6), **kwargs)
        self.size_hint_y = None
        self.height = dp(175)
        self._points: list[dict[str, Any]] = []

        self._canvas_widget = Widget(size_hint_y=1)
        self._canvas_widget.bind(pos=self._draw, size=self._draw)
        self.add_widget(self._canvas_widget)

        self._summary_lbl = Label(
            text="",
            font_size=sp(11),
            size_hint_y=None,
            height=dp(18),
            halign="center",
            valign="middle",
        )
        self._summary_lbl.bind(size=lambda w, s: setattr(w, "text_size", s))
        self.add_widget(self._summary_lbl)

        theme.bind(divider=self._draw, text_muted=self._sync_colors)
        self._sync_colors()

    def _sync_colors(self, *_args):
        self._summary_lbl.color = list(theme.text_muted)

    def set_data(self, points: list[dict[str, Any]]) -> None:
        """Supply points with easy_phase, struggle_phase, first_contraction."""
        with_c = [p for p in points if p.get("first_contraction") is not None]
        self._points = with_c[-14:]
        if self._points:
            avg_easy = sum(p["easy_phase"] for p in self._points) / len(self._points)
            avg_struggle = sum(p["struggle_phase"] for p in self._points) / len(
                self._points
            )
            self._summary_lbl.text = (
                f"Avg Easy: {format_mmss(avg_easy)}  |  "
                f"Avg Struggle: {format_mmss(avg_struggle)}"
            )
        else:
            self._summary_lbl.text = (
                "Tap the timer on contractions during Free holds to unlock phase data"
            )
        self._draw()

    def _draw(self, *_args):
        w = self._canvas_widget
        w.canvas.clear()
        if w.width <= dp(20) or w.height <= dp(20):
            return

        pad_x = dp(10)
        pad_y = dp(10)
        plot_x = w.x + pad_x
        plot_y = w.y + pad_y
        plot_w = w.width - pad_x * 2
        plot_h = w.height - pad_y * 2

        with w.canvas:
            Color(*theme.divider)
            Line(points=[plot_x, plot_y, plot_x + plot_w, plot_y], width=1)

            if not self._points:
                return

            max_dur = max(
                float(p["easy_phase"]) + float(p["struggle_phase"])
                for p in self._points
            )
            max_dur = max(10.0, max_dur * 1.1)

            n = len(self._points)
            slot_w = plot_w / max(1, n)
            bar_w = max(dp(6), min(dp(22), slot_w * 0.62))

            easy_color = [0.16, 0.66, 0.45, 1.0]
            struggle_color = [0.93, 0.56, 0.18, 1.0]

            for idx, p in enumerate(self._points):
                bx = plot_x + idx * slot_w + (slot_w - bar_w) / 2
                easy_h = (float(p["easy_phase"]) / max_dur) * plot_h
                struggle_h = (float(p["struggle_phase"]) / max_dur) * plot_h

                if easy_h > 1:
                    Color(*easy_color)
                    RoundedRectangle(
                        pos=(bx, plot_y),
                        size=(bar_w, easy_h),
                        radius=[dp(3), dp(3), 0, 0] if struggle_h <= 1 else [0],
                    )
                if struggle_h > 1:
                    Color(*struggle_color)
                    RoundedRectangle(
                        pos=(bx, plot_y + easy_h),
                        size=(bar_w, struggle_h),
                        radius=[dp(3), dp(3), 0, 0],
                    )
