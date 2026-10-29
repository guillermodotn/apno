"""Reactive light and Night Dive dark theme tokens for Apno."""

from kivy.event import EventDispatcher
from kivy.properties import ListProperty, StringProperty

LIGHT_PALETTE: dict[str, list[float]] = {
    "bg": [0.96, 0.97, 0.99, 1.0],
    "surface": [1.0, 1.0, 1.0, 1.0],
    "surface_alt": [0.93, 0.95, 0.98, 1.0],
    "surface_pressed": [0.92, 0.94, 0.97, 1.0],
    "card_shadow": [0.0, 0.0, 0.0, 0.07],
    "appbar_bg": [0.12, 0.36, 0.62, 1.0],
    "appbar_text": [1.0, 1.0, 1.0, 1.0],
    "nav_bg": [1.0, 1.0, 1.0, 1.0],
    "nav_border": [0.88, 0.91, 0.95, 1.0],
    "nav_active": [0.12, 0.36, 0.62, 1.0],
    "nav_inactive": [0.48, 0.54, 0.62, 1.0],
    "text_primary": [0.10, 0.14, 0.22, 1.0],
    "text_secondary": [0.38, 0.44, 0.54, 1.0],
    "text_muted": [0.56, 0.61, 0.69, 1.0],
    "divider": [0.89, 0.91, 0.95, 1.0],
    "accent": [0.12, 0.36, 0.62, 1.0],
    "accent_soft": [0.88, 0.93, 0.98, 1.0],
    "success": [0.16, 0.65, 0.42, 1.0],
    "warning": [0.92, 0.60, 0.14, 1.0],
    "danger": [0.84, 0.26, 0.28, 1.0],
    "progress_track": [0.88, 0.91, 0.95, 1.0],
    "heatmap_empty": [0.90, 0.92, 0.95, 1.0],
    "heatmap_future": [0.95, 0.96, 0.98, 1.0],
    "chip_bg": [0.91, 0.94, 0.97, 1.0],
    "chip_text": [0.22, 0.28, 0.38, 1.0],
    "toast_bg": [0.14, 0.18, 0.26, 0.94],
    "toast_text": [1.0, 1.0, 1.0, 1.0],
    "modal_backdrop": [0.0, 0.0, 0.0, 0.45],
}

# Night Dive dark theme: deep ocean slate, low-glare contrast for dim-room training.
DARK_PALETTE: dict[str, list[float]] = {
    "bg": [0.043, 0.071, 0.125, 1.0],
    "surface": [0.075, 0.114, 0.192, 1.0],
    "surface_alt": [0.106, 0.157, 0.255, 1.0],
    "surface_pressed": [0.133, 0.196, 0.310, 1.0],
    "card_shadow": [0.0, 0.0, 0.0, 0.30],
    "appbar_bg": [0.063, 0.098, 0.169, 1.0],
    "appbar_text": [0.90, 0.93, 0.97, 1.0],
    "nav_bg": [0.063, 0.098, 0.169, 1.0],
    "nav_border": [0.14, 0.20, 0.31, 1.0],
    "nav_active": [0.36, 0.67, 0.95, 1.0],
    "nav_inactive": [0.50, 0.58, 0.70, 1.0],
    "text_primary": [0.90, 0.93, 0.97, 1.0],
    "text_secondary": [0.60, 0.68, 0.79, 1.0],
    "text_muted": [0.43, 0.51, 0.63, 1.0],
    "divider": [0.15, 0.21, 0.32, 1.0],
    "accent": [0.36, 0.67, 0.95, 1.0],
    "accent_soft": [0.12, 0.20, 0.33, 1.0],
    "success": [0.24, 0.76, 0.53, 1.0],
    "warning": [0.95, 0.69, 0.25, 1.0],
    "danger": [0.92, 0.40, 0.42, 1.0],
    "progress_track": [0.16, 0.23, 0.35, 1.0],
    "heatmap_empty": [0.13, 0.18, 0.28, 1.0],
    "heatmap_future": [0.08, 0.12, 0.19, 1.0],
    "chip_bg": [0.12, 0.18, 0.29, 1.0],
    "chip_text": [0.78, 0.85, 0.94, 1.0],
    "toast_bg": [0.16, 0.23, 0.35, 0.96],
    "toast_text": [0.94, 0.96, 0.99, 1.0],
    "modal_backdrop": [0.0, 0.0, 0.0, 0.68],
}


class ThemeManager(EventDispatcher):
    """Singleton holding reactive RGBA properties for the active theme."""

    mode = StringProperty("light")

    bg = ListProperty(LIGHT_PALETTE["bg"])
    surface = ListProperty(LIGHT_PALETTE["surface"])
    surface_alt = ListProperty(LIGHT_PALETTE["surface_alt"])
    surface_pressed = ListProperty(LIGHT_PALETTE["surface_pressed"])
    card_shadow = ListProperty(LIGHT_PALETTE["card_shadow"])
    appbar_bg = ListProperty(LIGHT_PALETTE["appbar_bg"])
    appbar_text = ListProperty(LIGHT_PALETTE["appbar_text"])
    nav_bg = ListProperty(LIGHT_PALETTE["nav_bg"])
    nav_border = ListProperty(LIGHT_PALETTE["nav_border"])
    nav_active = ListProperty(LIGHT_PALETTE["nav_active"])
    nav_inactive = ListProperty(LIGHT_PALETTE["nav_inactive"])
    text_primary = ListProperty(LIGHT_PALETTE["text_primary"])
    text_secondary = ListProperty(LIGHT_PALETTE["text_secondary"])
    text_muted = ListProperty(LIGHT_PALETTE["text_muted"])
    divider = ListProperty(LIGHT_PALETTE["divider"])
    accent = ListProperty(LIGHT_PALETTE["accent"])
    accent_soft = ListProperty(LIGHT_PALETTE["accent_soft"])
    success = ListProperty(LIGHT_PALETTE["success"])
    warning = ListProperty(LIGHT_PALETTE["warning"])
    danger = ListProperty(LIGHT_PALETTE["danger"])
    progress_track = ListProperty(LIGHT_PALETTE["progress_track"])
    heatmap_empty = ListProperty(LIGHT_PALETTE["heatmap_empty"])
    heatmap_future = ListProperty(LIGHT_PALETTE["heatmap_future"])
    chip_bg = ListProperty(LIGHT_PALETTE["chip_bg"])
    chip_text = ListProperty(LIGHT_PALETTE["chip_text"])
    toast_bg = ListProperty(LIGHT_PALETTE["toast_bg"])
    toast_text = ListProperty(LIGHT_PALETTE["toast_text"])
    modal_backdrop = ListProperty(LIGHT_PALETTE["modal_backdrop"])

    @property
    def is_dark(self) -> bool:
        return self.mode == "dark"

    def set_mode(self, mode: str) -> None:
        """Switch between 'light' and 'dark' themes and update all tokens."""
        normalized = "dark" if str(mode).lower() == "dark" else "light"
        palette = DARK_PALETTE if normalized == "dark" else LIGHT_PALETTE
        self.mode = normalized
        for key, value in palette.items():
            setattr(self, key, list(value))

        try:
            from kivy.core.window import Window

            Window.clearcolor = tuple(palette["bg"])
        except Exception:
            pass


theme = ThemeManager()
