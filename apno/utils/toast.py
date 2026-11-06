"""Toast notification utility for showing brief, wrapping messages."""

from __future__ import annotations

from kivy.animation import Animation
from kivy.app import App
from kivy.clock import Clock
from kivy.graphics import Color, RoundedRectangle
from kivy.metrics import dp, sp
from kivy.uix.label import Label
from kivy.uix.widget import Widget

from apno.theme import theme

_active_toast: Widget | None = None


def _dismiss(toast: Widget) -> None:
    """Remove a toast, cancel pending callbacks, and release bindings."""
    global _active_toast

    Animation.cancel_all(toast)

    pos_ev = getattr(toast, "toast_pos_event", None)
    if pos_ev is not None:
        pos_ev.cancel()

    root = getattr(toast, "toast_root", None)
    reposition = getattr(toast, "toast_reposition", None)
    if root is not None:
        if reposition is not None:
            root.unbind(size=reposition)
        root.remove_widget(toast)

    if _active_toast is toast:
        _active_toast = None


def show_toast(message: str, duration: int = 3) -> None:
    """Show a responsive, wrapping toast pill near the bottom of the screen."""
    global _active_toast

    app = App.get_running_app()
    root = app.root if app else None
    if not root:
        return

    if _active_toast is not None:
        _dismiss(_active_toast)

    max_w = max(dp(200), min(root.width - dp(32), dp(360)))
    pad_x = dp(18)
    pad_y = dp(10)

    label = Label(
        text=message,
        font_size=sp(13),
        color=list(theme.toast_text),
        halign="center",
        valign="middle",
        text_size=(max_w - pad_x * 2, None),
    )
    label.texture_update()
    text_w, text_h = label.texture_size
    pill_w = max(dp(160), min(max_w, text_w + pad_x * 2))
    pill_h = max(dp(42), text_h + pad_y * 2)

    toast = Widget(
        size_hint=(None, None),
        size=(pill_w, pill_h),
        opacity=0,
    )

    with toast.canvas:
        Color(*theme.toast_bg)
        bg_rect = RoundedRectangle(
            pos=toast.pos, size=toast.size, radius=[min(dp(21), pill_h / 2)]
        )

    toast.bind(
        pos=lambda w, p: setattr(bg_rect, "pos", p),
        size=lambda w, s: setattr(bg_rect, "size", s),
    )

    label.size = toast.size
    label.pos = toast.pos
    label.text_size = (pill_w - pad_x * 2, pill_h)
    toast.bind(
        pos=lambda w, p: setattr(label, "pos", p),
        size=lambda w, s: setattr(label, "size", s),
    )
    toast.add_widget(label)

    root.add_widget(toast)
    _active_toast = toast

    def position(*_args):
        toast.x = (root.width - toast.width) / 2
        # Sit comfortably above the bottom navigation bar when visible.
        bottom_nav = root.ids.get("bottom_nav") if hasattr(root, "ids") else None
        nav_h = bottom_nav.height if bottom_nav is not None else 0
        toast.y = nav_h + dp(16)

    position()
    toast.toast_pos_event = Clock.schedule_once(position, 0)
    root.bind(size=position)
    toast.toast_root = root
    toast.toast_reposition = position

    def finish(*_args):
        _dismiss(toast)

    anim = (
        Animation(opacity=1, duration=0.2)
        + Animation(duration=duration)
        + Animation(opacity=0, duration=0.3)
    )
    anim.bind(on_complete=finish)
    anim.start(toast)
