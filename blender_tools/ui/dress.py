"""How each part of the window looks."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from ..core.canvas import Bar, Field, FieldKind, Lines, Look, Press, Spot, Surface, Tile, Voice, Words, fitted
from ..core.entry import Entry
from ..core.theme import Color, Sizes, Theme, faded, hexed, mix
from ..shell.paint import Painter, width_of

CLEAR: Color = (0.0, 0.0, 0.0, 0.0)


@dataclass(frozen=True, slots=True)
class Style:
    """What a part needs to know to draw itself. `load` returns the pixels of a picture by its number, and `version` how often it was drawn."""

    theme: Theme
    accent: Color
    sizes: Sizes
    load: Callable[[int], np.ndarray | None]
    version: Callable[[int], int]


def _under(size: float) -> float:
    """How far below the middle of a line its words stand."""
    return size * 0.36


def line_of(paint: Painter, text: str, x: float, middle: float, size: float, color: Color, strong: bool = False) -> None:
    """Write words so that their middle is at a height."""
    paint.words(text, x, middle + _under(size), size, color, strong)


def draw_spot(paint: Painter, spot: Spot, style: Style, hover: bool, glow: float) -> None:
    """Draw one part.

    Args:
        paint: The brush.
        spot: The part, in its place on the window.
        style: Colors and sizes.
        hover: Whether the mouse is on it.
        glow: 0 to 1, how strongly to point it out.
    """
    if glow > 0.0:
        reach = 4.0
        paint.shape(spot.x - reach, spot.y - reach, spot.w + reach * 2, spot.h + reach * 2, faded(style.accent, 0.22 * glow), style.sizes.round + reach, faded(style.accent, glow), 2.0)
    match spot.item:
        case Words():
            _words(paint, spot, spot.item, style)
        case Lines():
            _lines(paint, spot, spot.item, style)
        case Press():
            _press(paint, spot, spot.item, style, hover)
        case Field():
            _field(paint, spot, spot.item, style, hover)
        case Tile():
            _tile(paint, spot, spot.item, style, hover)
        case Bar():
            _bar(paint, spot, spot.item, style)
        case Surface():
            _surface(paint, spot, spot.item, style, hover)


def _words(paint: Painter, spot: Spot, item: Words, style: Style) -> None:
    sizes, theme = style.sizes, style.theme
    x, middle = spot.x, spot.y + spot.h / 2
    if item.icon:
        paint.icon(item.icon, x, middle - sizes.icon / 2, sizes.icon, style.accent if item.icon == "CHECKMARK" else theme.dim)
        x += sizes.icon + sizes.gap
    size = sizes.small if item.voice is Voice.SMALL else sizes.text
    line_of(paint, fitted(item.text, spot.x + spot.w - x, width_of, size), x, middle, size, theme.dim if item.voice is Voice.SMALL else theme.ink)


def _lines(paint: Painter, spot: Spot, item: Lines, style: Style) -> None:
    sizes, theme = style.sizes, style.theme
    color = theme.ink if item.voice is Voice.READ else theme.dim
    if item.icon:
        paint.icon(item.icon, spot.x, spot.y + 2 + (sizes.line - sizes.icon) / 2, sizes.icon, color)
    left = spot.x + (sizes.icon + sizes.gap if item.icon else 0.0)
    for index, line in enumerate(item.lines):
        line_of(paint, line, left, spot.y + 2 + sizes.line * (index + 0.5), sizes.text, color)


def _press(paint: Painter, spot: Spot, item: Press, style: Style, hover: bool) -> None:
    sizes, theme, accent = style.sizes, style.theme, style.accent
    faint = 1.0 if item.enabled else 0.38
    ink, fill, edge = theme.ink, theme.hover if hover else theme.control, CLEAR
    if item.look is Look.MAIN and item.enabled:
        ink, fill = theme.onto, mix(accent, hexed("FFFFFF") if not theme.light else hexed("000000"), 0.14 if hover else 0.0)
    elif item.look is Look.ON:
        ink, fill, edge = mix(theme.ink, accent, 0.35), mix(theme.card, accent, 0.34 if hover else 0.24), faded(accent, 0.7)
    elif item.look is Look.BARE:
        fill = theme.hover if hover else CLEAR
    if fill[3] > 0.0:
        paint.shape(spot.x, spot.y, spot.w, spot.h, faded(fill, max(faint, 0.55)), sizes.round, edge, 1.0 if edge[3] else 0.0)
    ink = faded(ink, faint)
    middle, size = spot.y + spot.h / 2, sizes.icon
    if not item.text:
        paint.icon(item.icon, spot.x + (spot.w - size) / 2, middle - size / 2, size, ink)
        return
    room = spot.w - sizes.gap * 2 - (size + sizes.gap * 0.8 if item.icon else 0.0) - (size * 0.8 if item.menu else 0.0)
    text = fitted(item.text, room, width_of, sizes.text)
    wide = width_of(text, sizes.text) + (size + sizes.gap * 0.8 if item.icon else 0.0)
    # A row that opens reads like a line in a list, so it starts at the left.
    listed = item.menu or item.listed or item.icon in ("RIGHTARROW", "DOWNARROW_HLT")
    x = spot.x + sizes.gap * 1.25 if listed else spot.x + (spot.w - wide) / 2
    if item.icon:
        paint.icon(item.icon, x, middle - size / 2, size, ink)
        x += size + sizes.gap * 0.8
    line_of(paint, text, x, middle, sizes.text, ink, item.look is Look.MAIN)
    if item.menu:
        paint.icon("DOWNARROW_HLT", spot.x + spot.w - size - 4, middle - size / 2, size, faded(theme.dim, faint))


def _field(paint: Painter, spot: Spot, item: Field, style: Style, hover: bool) -> None:
    sizes, theme, accent = style.sizes, style.theme, style.accent
    faint = 1.0 if item.enabled else 0.38
    middle, x = spot.y + spot.h / 2, spot.x + sizes.gap * 1.25
    right = spot.x + spot.w - sizes.gap * 1.25
    if item.kind is FieldKind.SWITCH:
        _switch(paint, spot, item, style, hover)
        return
    if item.kind is FieldKind.COLOR:
        chip = 0.0 if not item.name else width_of(item.name, sizes.text) + sizes.gap * 1.5
        if item.name:
            line_of(paint, item.name, spot.x, middle, sizes.text, theme.dim)
        paint.shape(spot.x + chip, spot.y + 2, spot.w - chip, spot.h - 4, item.color, sizes.round, theme.ink if hover else theme.edge, 1.5)
        return
    paint.shape(spot.x, spot.y, spot.w, spot.h, faded(theme.hover if hover else theme.control, max(faint, 0.55)), sizes.round)
    if item.share >= 0.0 and item.share != item.zero:
        # A number that can go below zero fills from the middle.
        low, high = min(item.share, item.zero), max(item.share, item.zero)
        left = min(spot.w * low, spot.w - sizes.round * 1.6)
        paint.shape(spot.x + left, spot.y, max(spot.w * (high - low), sizes.round * 1.6), spot.h, faded(accent, (0.46 if hover else 0.36) * faint), sizes.round)
    if item.icon:
        paint.icon(item.icon, x, middle - sizes.icon / 2, sizes.icon, faded(theme.dim, faint))
        x += sizes.icon + sizes.gap
    if item.kind is FieldKind.CHOICE:
        right -= sizes.icon * 0.9
        paint.icon("DOWNARROW_HLT", right + 2, middle - sizes.icon / 2, sizes.icon, faded(theme.dim, faint))
    if item.kind is FieldKind.WORDS and not item.name:
        line_of(paint, fitted(item.value, right - x, width_of, sizes.text), x, middle, sizes.text, faded(theme.ink if item.on else theme.dim, faint))
        return
    value = fitted(item.value, (right - x) * (0.62 if item.name else 1.0), width_of, sizes.text)
    wide = width_of(value, sizes.text)
    if item.name:
        # The name is quiet and the value isn't, since the value is what's looked for.
        line_of(paint, fitted(item.name, right - x - wide - sizes.gap, width_of, sizes.text), x, middle, sizes.text, faded(mix(theme.dim, theme.ink, 0.6), faint))
        x = right - wide
    line_of(paint, value, x, middle, sizes.text, faded(theme.dim if item.kind is FieldKind.WORDS and not item.on else theme.ink, faint))


def draw_entry(paint: Painter, spot: Spot, item: Field, entry: Entry, style: Style, now: float) -> None:
    """Draw a setting that's being typed.

    Args:
        paint: The brush.
        spot: The field, in its place on the window.
        item: The setting. Its name stays in sight.
        entry: What's typed so far.
        style: Colors and sizes.
        now: The time, for the blinking cursor.
    """
    sizes, theme = style.sizes, style.theme
    middle, x = spot.y + spot.h / 2, spot.x + sizes.gap * 1.25
    paint.shape(spot.x, spot.y, spot.w, spot.h, theme.back, sizes.round, style.accent, 1.5)
    if item.name:
        name = fitted(item.name, spot.w * 0.45, width_of, sizes.text)
        line_of(paint, name, x, middle, sizes.text, theme.dim)
        x += width_of(name, sizes.text) + sizes.gap * 1.5
    room = spot.x + spot.w - sizes.gap * 1.25 - x
    # Long words slide along, so the cursor is always in sight.
    first = 0
    while first < entry.at and width_of(entry.text[first : entry.at], sizes.text) > room:
        first += 1
    shown = entry.text[first:]
    while shown and width_of(shown, sizes.text) > room:
        shown = shown[:-1]
    if item.kind is FieldKind.NUMBER:
        x += room - width_of(shown, sizes.text)
    low, high = (max(min(p, len(shown)), 0) for p in sorted((entry.at - first, entry.held - first)))
    if low != high:
        start = width_of(shown[:low], sizes.text)
        paint.shape(x + start - 1, spot.y + 4, width_of(shown[:high], sizes.text) - start + 2, spot.h - 8, faded(style.accent, 0.45), 3)
    line_of(paint, shown, x, middle, sizes.text, theme.ink)
    if int(now * 1.8) % 2 == 0:
        paint.shape(x + width_of(shown[: entry.at - first], sizes.text), middle - sizes.text * 0.62, 1.5, sizes.text * 1.24, theme.ink)


def _switch(paint: Painter, spot: Spot, item: Field, style: Style, hover: bool) -> None:
    sizes, theme = style.sizes, style.theme
    faint, middle = 1.0 if item.enabled else 0.38, spot.y + spot.h / 2
    line_of(paint, fitted(item.name, spot.w - sizes.control * 1.6, width_of, sizes.text), spot.x, middle, sizes.text, faded(theme.ink, faint))
    high, wide = sizes.control * 0.58, sizes.control * 1.04
    left = spot.x + spot.w - wide
    paint.shape(left, middle - high / 2, wide, high, faded(style.accent if item.on else theme.hover if hover else theme.control, faint), high / 2)
    knob = high - 6
    paint.shape(left + (wide - knob - 3 if item.on else 3), middle - knob / 2, knob, knob, faded(theme.onto if item.on else theme.dim, faint), knob / 2)


def _tile(paint: Painter, spot: Spot, item: Tile, style: Style, hover: bool) -> None:
    sizes, theme, accent = style.sizes, style.theme, style.accent
    faint = 1.0 if item.enabled else 0.4
    live = item.hit >= 0 and item.enabled
    if hover and live:
        paint.shape(spot.x, spot.y + 4, spot.w, spot.h, theme.shade, sizes.round * 1.4, soft=14.0)
    paint.shape(spot.x, spot.y, spot.w, spot.h, theme.hover if hover and live else mix(theme.card, accent, 0.20) if item.on else theme.control, sizes.round * 1.3,
                accent if item.on else CLEAR, 1.5 if item.on else 0.0)
    inside = 5.0
    side = spot.w - inside * 2
    number = item.picture
    paint.solid *= faint
    paint.picture(("tile", number), style.version(number), lambda: style.load(number), spot.x + inside, spot.y + inside, side, side, sizes.round)
    paint.flush()
    paint.solid /= faint
    middle = spot.y + spot.w + (spot.h - spot.w) / 2 - 2
    extra = sizes.icon + 3 if item.icon else 0.0
    text = fitted(item.text, spot.w - inside * 2 - extra, width_of, sizes.small)
    x = spot.x + (spot.w - width_of(text, sizes.small) - extra) / 2
    if item.icon:
        paint.icon(item.icon, x - 2, middle - sizes.icon / 2, sizes.icon, accent)
        x += extra
    line_of(paint, text, x, middle, sizes.small, faded(theme.ink, faint))


def _bar(paint: Painter, spot: Spot, item: Bar, style: Style) -> None:
    high = 6.0
    top = spot.y + (spot.h - high) / 2 if not item.text else spot.y + spot.h - high
    paint.shape(spot.x, top, spot.w, high, style.theme.control, high / 2)
    if item.share > 0:
        paint.shape(spot.x, top, max(spot.w * item.share, high), high, style.accent, high / 2)
    if item.text:
        line_of(paint, item.text, spot.x, spot.y + (spot.h - high) / 2, style.sizes.small, style.theme.dim)


def _surface(paint: Painter, spot: Spot, item: Surface, style: Style, hover: bool) -> None:
    sizes, theme = style.sizes, style.theme
    paint.shape(spot.x, spot.y, spot.w, spot.h, theme.card, sizes.round * 1.5, theme.edge, 1.0)
    if item.hit < 0:
        return
    head = sizes.control + sizes.gap
    middle, size = spot.y + head / 2, sizes.icon
    ink = theme.ink if hover or item.open else mix(theme.dim, theme.ink, 0.45)
    line_of(paint, fitted(item.title, spot.w - sizes.pad * 2 - size, width_of, sizes.text), spot.x + sizes.pad, middle, sizes.text, ink, item.open)
    paint.icon("DOWNARROW_HLT" if item.open else "RIGHTARROW", spot.x + spot.w - sizes.pad - size + 3, middle - size / 2, size, ink if hover else theme.dim)
