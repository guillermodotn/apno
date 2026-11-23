"""Reusable themed modal dialogs for confirmations, notes, PB, and custom tables."""

from __future__ import annotations

from collections.abc import Callable

from kivy.graphics import Color, RoundedRectangle
from kivy.metrics import dp, sp
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.modalview import ModalView
from kivy.uix.textinput import TextInput

from apno.theme import theme
from apno.utils.icons import icon
from apno.widgets.styled_button import OutlinedButton, StyledButton


def _make_card_modal(height: float) -> tuple[ModalView, BoxLayout]:
    """Build a themed centered ModalView with a rounded card container."""
    modal = ModalView(
        size_hint=(0.88, None),
        height=height,
        background="",
        background_color=(0, 0, 0, 0),
        overlay_color=list(theme.modal_backdrop),
        auto_dismiss=True,
    )

    card = BoxLayout(
        orientation="vertical",
        padding=dp(18),
        spacing=dp(12),
    )

    def _redraw(*_args):
        card.canvas.before.clear()
        with card.canvas.before:
            Color(*theme.surface)
            RoundedRectangle(pos=card.pos, size=card.size, radius=[dp(16)])

    card.bind(pos=_redraw, size=_redraw)
    _redraw()
    modal.add_widget(card)
    return modal, card


def confirm_dialog(
    title: str,
    message: str,
    confirm_text: str = "Confirm",
    cancel_text: str = "Cancel",
    destructive: bool = False,
    on_confirm: Callable[[], None] | None = None,
) -> ModalView:
    """Display a themed confirmation modal dialog."""
    modal, card = _make_card_modal(dp(205))

    title_lbl = Label(
        text=title,
        font_size=sp(18),
        bold=True,
        color=list(theme.text_primary),
        size_hint_y=None,
        height=dp(28),
        halign="left",
        valign="middle",
    )
    title_lbl.bind(size=lambda w, s: setattr(w, "text_size", s))
    card.add_widget(title_lbl)

    msg_lbl = Label(
        text=message,
        font_size=sp(14),
        color=list(theme.text_secondary),
        halign="left",
        valign="top",
    )
    msg_lbl.bind(size=lambda w, s: setattr(w, "text_size", s))
    card.add_widget(msg_lbl)

    btn_row = BoxLayout(
        orientation="horizontal",
        size_hint_y=None,
        height=dp(44),
        spacing=dp(10),
    )

    cancel_btn = OutlinedButton(text=cancel_text, height=dp(44))
    cancel_btn.bind(on_release=lambda *_: modal.dismiss())

    ok_btn = StyledButton(
        text=confirm_text,
        height=dp(44),
        bg_color=list(theme.danger) if destructive else list(theme.accent),
        use_theme_accent=not destructive,
    )

    def _confirm(*_args):
        modal.dismiss()
        if on_confirm:
            on_confirm()

    ok_btn.bind(on_release=_confirm)
    btn_row.add_widget(cancel_btn)
    btn_row.add_widget(ok_btn)
    card.add_widget(btn_row)

    modal.open()
    return modal


class _StarButton(ButtonBehavior, Label):
    pass


def note_rating_dialog(
    current_notes: str | None,
    current_rating: int | None,
    on_save: Callable[[str, int | None], None],
) -> ModalView:
    """Modal editor for a session's 1-5 relaxation/effort rating and notes."""
    modal, card = _make_card_modal(dp(300))

    title_lbl = Label(
        text="Session Notes & Feeling",
        font_size=sp(17),
        bold=True,
        color=list(theme.text_primary),
        size_hint_y=None,
        height=dp(26),
        halign="left",
        valign="middle",
    )
    title_lbl.bind(size=lambda w, s: setattr(w, "text_size", s))
    card.add_widget(title_lbl)

    state = {"rating": current_rating}

    star_row = BoxLayout(
        orientation="horizontal",
        size_hint_y=None,
        height=dp(40),
        spacing=dp(6),
    )
    rating_hint = Label(
        text="Relaxation:",
        font_size=sp(13),
        color=list(theme.text_secondary),
        size_hint_x=None,
        width=dp(76),
        halign="left",
        valign="middle",
    )
    rating_hint.bind(size=lambda w, s: setattr(w, "text_size", s))
    star_row.add_widget(rating_hint)

    star_buttons: list[_StarButton] = []

    def _refresh_stars():
        r = state["rating"] or 0
        for idx, btn in enumerate(star_buttons, start=1):
            filled = idx <= r
            btn.text = icon("star" if filled else "star-outline")
            btn.color = [0.95, 0.72, 0.18, 1.0] if filled else list(theme.text_muted)

    for star_idx in range(1, 6):
        sb = _StarButton(
            font_name="Icons",
            font_size=sp(26),
            size_hint=(None, None),
            size=(dp(36), dp(36)),
        )

        def _tap(_btn, val=star_idx):
            state["rating"] = None if state["rating"] == val else val
            _refresh_stars()

        sb.bind(on_release=_tap)
        star_buttons.append(sb)
        star_row.add_widget(sb)

    _refresh_stars()
    card.add_widget(star_row)

    notes_input = TextInput(
        text=current_notes or "",
        hint_text="How did this hold feel? (empty stomach, dry, relaxed...)",
        multiline=True,
        font_size=sp(14),
        background_normal="",
        background_active="",
        background_color=list(theme.surface_alt),
        foreground_color=list(theme.text_primary),
        hint_text_color=list(theme.text_muted),
        cursor_color=list(theme.accent),
        padding=(dp(10), dp(8)),
    )
    card.add_widget(notes_input)

    btn_row = BoxLayout(
        orientation="horizontal",
        size_hint_y=None,
        height=dp(44),
        spacing=dp(10),
    )
    cancel_btn = OutlinedButton(text="Cancel", height=dp(44))
    cancel_btn.bind(on_release=lambda *_: modal.dismiss())

    save_btn = StyledButton(text="Save", height=dp(44))

    def _save(*_args):
        modal.dismiss()
        on_save(notes_input.text, state["rating"])

    save_btn.bind(on_release=_save)
    btn_row.add_widget(cancel_btn)
    btn_row.add_widget(save_btn)
    card.add_widget(btn_row)

    modal.open()
    return modal


def manual_pb_dialog(
    current_pb_seconds: int,
    on_save: Callable[[int], None],
) -> ModalView:
    """Modal dialog to enter a manual Personal Best (M:SS or seconds) or clear it."""
    modal, card = _make_card_modal(dp(235))

    title_lbl = Label(
        text="Personal Best Override",
        font_size=sp(17),
        bold=True,
        color=list(theme.text_primary),
        size_hint_y=None,
        height=dp(26),
        halign="left",
        valign="middle",
    )
    title_lbl.bind(size=lambda w, s: setattr(w, "text_size", s))
    card.add_widget(title_lbl)

    hint_lbl = Label(
        text=(
            "Enter M:SS (e.g. 2:30) or seconds. Leave blank to use your best Free Hold."
        ),
        font_size=sp(12),
        color=list(theme.text_secondary),
        size_hint_y=None,
        height=dp(36),
        halign="left",
        valign="middle",
    )
    hint_lbl.bind(size=lambda w, s: setattr(w, "text_size", s))
    card.add_widget(hint_lbl)

    initial = ""
    if current_pb_seconds > 0:
        m, s = divmod(int(current_pb_seconds), 60)
        initial = f"{m}:{s:02d}"

    field = TextInput(
        text=initial,
        hint_text="e.g. 2:30 or 150",
        multiline=False,
        font_size=sp(16),
        size_hint_y=None,
        height=dp(44),
        background_normal="",
        background_active="",
        background_color=list(theme.surface_alt),
        foreground_color=list(theme.text_primary),
        hint_text_color=list(theme.text_muted),
        cursor_color=list(theme.accent),
        padding=(dp(12), dp(10)),
    )
    card.add_widget(field)

    btn_row = BoxLayout(
        orientation="horizontal",
        size_hint_y=None,
        height=dp(44),
        spacing=dp(10),
    )

    clear_btn = OutlinedButton(text="Auto (Clear)", height=dp(44))

    def _clear(*_args):
        modal.dismiss()
        on_save(0)

    clear_btn.bind(on_release=_clear)

    save_btn = StyledButton(text="Save", height=dp(44))

    def _parse_and_save(*_args):
        raw = field.text.strip()
        if not raw:
            modal.dismiss()
            on_save(0)
            return
        seconds = 0
        try:
            if ":" in raw:
                parts = raw.split(":")
                seconds = int(parts[0]) * 60 + int(parts[1])
            else:
                seconds = int(float(raw))
        except ValueError:
            return
        seconds = max(20, min(600, seconds))
        modal.dismiss()
        on_save(seconds)

    save_btn.bind(on_release=_parse_and_save)
    btn_row.add_widget(clear_btn)
    btn_row.add_widget(save_btn)
    card.add_widget(btn_row)

    modal.open()
    return modal


def custom_table_dialog(
    on_save: Callable[[str, str, list[dict[str, int]]], None],
    initial_table: dict | None = None,
) -> ModalView:
    """Modal builder to create or edit a custom apnea table."""
    modal, card = _make_card_modal(dp(390))

    title_lbl = Label(
        text="Edit Custom Table" if initial_table else "New Custom Table",
        font_size=sp(17),
        bold=True,
        color=list(theme.text_primary),
        size_hint_y=None,
        height=dp(26),
        halign="left",
        valign="middle",
    )
    title_lbl.bind(size=lambda w, s: setattr(w, "text_size", s))
    card.add_widget(title_lbl)

    def _make_input(text: str, hint: str, height: float = dp(40)) -> TextInput:
        return TextInput(
            text=text,
            hint_text=hint,
            multiline=False,
            font_size=sp(14),
            size_hint_y=None,
            height=height,
            background_normal="",
            background_active="",
            background_color=list(theme.surface_alt),
            foreground_color=list(theme.text_primary),
            hint_text_color=list(theme.text_muted),
            cursor_color=list(theme.accent),
            padding=(dp(10), dp(8)),
        )

    name_in = _make_input(
        initial_table["name"] if initial_table else "", "Table name (e.g. Morning Ramp)"
    )
    card.add_widget(name_in)

    desc_in = _make_input(
        initial_table.get("description", "") if initial_table else "",
        "Short description (optional)",
    )
    card.add_widget(desc_in)

    # Default rounds serialized as "breathe/hold" pairs per line for full flexibility.
    if initial_table and initial_table.get("rounds"):
        rounds_text = ", ".join(
            f"{int(r['breathe'])}/{int(r['hold'])}" for r in initial_table["rounds"]
        )
    else:
        rounds_text = "90/45, 75/45, 60/60, 45/60, 30/75"

    help_lbl = Label(
        text="Rounds as breathe/hold seconds, comma-separated (e.g. 90/45, 60/60):",
        font_size=sp(12),
        color=list(theme.text_secondary),
        size_hint_y=None,
        height=dp(32),
        halign="left",
        valign="middle",
    )
    help_lbl.bind(size=lambda w, s: setattr(w, "text_size", s))
    card.add_widget(help_lbl)

    rounds_in = TextInput(
        text=rounds_text,
        multiline=True,
        font_size=sp(14),
        background_normal="",
        background_active="",
        background_color=list(theme.surface_alt),
        foreground_color=list(theme.text_primary),
        hint_text_color=list(theme.text_muted),
        cursor_color=list(theme.accent),
        padding=(dp(10), dp(8)),
    )
    card.add_widget(rounds_in)

    err_lbl = Label(
        text="",
        font_size=sp(12),
        color=list(theme.danger),
        size_hint_y=None,
        height=dp(20),
        halign="left",
        valign="middle",
    )
    err_lbl.bind(size=lambda w, s: setattr(w, "text_size", s))
    card.add_widget(err_lbl)

    btn_row = BoxLayout(
        orientation="horizontal",
        size_hint_y=None,
        height=dp(44),
        spacing=dp(10),
    )
    cancel_btn = OutlinedButton(text="Cancel", height=dp(44))
    cancel_btn.bind(on_release=lambda *_: modal.dismiss())

    save_btn = StyledButton(text="Save Table", height=dp(44))

    def _save(*_args):
        parsed: list[dict[str, int]] = []
        for token in rounds_in.text.replace("\n", ",").split(","):
            token = token.strip()
            if not token:
                continue
            if "/" not in token:
                err_lbl.text = (
                    f"Invalid round '{token}' — use breathe/hold (e.g. 60/45)"
                )
                return
            b_str, h_str = token.split("/", 1)
            try:
                b = max(5, min(300, int(b_str.strip())))
                h = max(5, min(480, int(h_str.strip())))
            except ValueError:
                err_lbl.text = f"Invalid numbers in '{token}'"
                return
            parsed.append({"breathe": b, "hold": h})

        if not parsed:
            err_lbl.text = "Add at least one breathe/hold round"
            return

        modal.dismiss()
        on_save(name_in.text.strip() or "Custom Table", desc_in.text.strip(), parsed)

    save_btn.bind(on_release=_save)
    btn_row.add_widget(cancel_btn)
    btn_row.add_widget(save_btn)
    card.add_widget(btn_row)

    modal.open()
    return modal
