"""Material Design Icons mapping for the app."""

# Icon codes from Material Design Icons
# Full list: https://pictogrammers.com/library/mdi/
ICONS = {
    # Navigation
    "menu": "\U000f035c",
    "home": "\U000f02dc",
    "cog": "\U000f0493",
    "information": "\U000f02fd",
    "close": "\U000f0156",
    "arrow-left": "\U000f004d",
    "chevron-right": "\U000f0142",
    "chevron-down": "\U000f0140",
    "chevron-up": "\U000f0143",
    # Training
    "lungs": "\U000f1084",
    "weather-windy": "\U000f059d",
    "timer": "\U000f13ab",
    "timer-outline": "\U000f051b",
    "play": "\U000f040a",
    "pause": "\U000f03e4",
    "stop": "\U000f04db",
    "skip-next": "\U000f04ad",
    "flash": "\U000f0241",
    "pulse": "\U000f0436",
    "meditation": "\U000f0f1c",
    "playlist-edit": "\U000f0900",
    "playlist-play": "\U000f0411",
    "water": "\U000f058c",
    # Controls & Toggles
    "plus": "\U000f0415",
    "minus": "\U000f0374",
    "check": "\U000f012c",
    "eye": "\U000f0208",
    "eye-off": "\U000f0209",
    "volume-high": "\U000f057e",
    "volume-off": "\U000f0581",
    "vibrate": "\U000f0566",
    "theme-light-dark": "\U000f050e",
    "weather-night": "\U000f0594",
    "white-balance-sunny": "\U000f05a8",
    "tune": "\U000f062e",
    "refresh": "\U000f0450",
    # Actions & Data
    "delete": "\U000f01b4",
    "pencil": "\U000f03eb",
    "share-variant": "\U000f0497",
    "download": "\U000f01da",
    "upload": "\U000f0552",
    "backup-restore": "\U000f006f",
    "file-delimited": "\U000f0218",
    "note-text": "\U000f039e",
    "format-list-bulleted": "\U000f0279",
    # Links
    "web": "\U000f059f",
    "github": "\U000f02a4",
    # History & Progress
    "history": "\U000f02da",
    "chart-line": "\U000f012a",
    "chart-bar": "\U000f0128",
    "chart-timeline": "\U000f066c",
    "trophy": "\U000f0538",
    "fire": "\U000f0238",
    "clock-outline": "\U000f0150",
    "calendar": "\U000f00ed",
    "star": "\U000f04ce",
    "star-outline": "\U000f04d2",
    # Status & Safety
    "alert": "\U000f0026",
    "alert-circle": "\U000f0028",
    "check-circle": "\U000f05e0",
    "shield-check": "\U000f0565",
    "school": "\U000f0474",
    "heart-pulse": "\U000f5f6c",
}


def icon(name: str) -> str:
    """Get the unicode character for an icon name."""
    return ICONS.get(name, "?")
