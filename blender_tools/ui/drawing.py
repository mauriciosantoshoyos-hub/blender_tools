"""Drawing the window from edge to edge."""

from __future__ import annotations

import time
from dataclasses import replace
from typing import Any

import bpy
from bpy.types import Context

from ..core.canvas import (
    Field,
    Lines,
    Press,
    Spot,
    Surface,
    Tile,
    fitted,
)
from ..core.lessons import CHAPTERS, FILM
from ..core.theme import Color, Sizes, accent, faded, mix
from ..core.toolbox import STAGES, TOOLS
from .base import is_ours, project_here
from .dress import Style, draw_entry, draw_spot, line_of
from .pages import compose
from .pictures import session
from .sheet import tip_of
from .stand import (
    GLOW,
    SETTLE,
    TOAST,
    Layer,
    deed_at,
    measure,
    open_tool,
    over_at,
    refresh,
    says,
    short_name,
    stand,
    start_watch,
    style_of,
)


def draw() -> None:
    """Draw the window. Blender calls this for every node editor, and it only answers for ours."""
    context = bpy.context
    if not is_ours(context.area):
        return
    from ..shell.paint import Painter

    start_watch()
    state, region = stand(), context.region
    if state.painter is None:
        state.painter = Painter()
    w, h = region.width, region.height
    if not (state.lit_only and not state.stale and state.size == (w, h) and state.layers):
        state.layers, state.size = compose(context, w, h), (w, h)
        state.over = over_at(*state.hover[1:]) if state.hover[0] else None
    state.lit_only = state.stale = False
    now = time.monotonic()
    paint, tool = state.painter, open_tool(context)
    stage = "" if state.home else TOOLS[tool].stage
    style = style_of(context, stage)
    theme = style.theme
    paint.begin(h)
    paint.shape(0, 0, w, h, theme.back)
    # A page settles in instead of jumping in, which shows that something new is there.
    since = min((now - state.turned) / SETTLE, 1.0)
    eased = 1.0 - (1.0 - since) ** 3
    for layer in state.layers:
        paint.clip(layer.x, layer.y, layer.w, layer.h)
        lift = (1.0 - eased) * 14.0 if layer.name in ("page", "home") else 0.0
        paint.solid = 0.5 + eased * 0.5 if lift else 1.0
        _LOOKS[layer.name](context, paint, layer, style, layer.shift - lift, now)
        paint.flush()
        paint.solid = 1.0
    paint.open()
    if since < 1.0 or now - state.point[1] < GLOW:
        _soon()


def _soon() -> None:
    if not bpy.app.timers.is_registered(_again):
        bpy.app.timers.register(_again, first_interval=1 / 60)


def _again() -> None:
    stand().lit_only = True
    refresh()


def _is_over(layer: Layer, spot: Spot) -> bool:
    over = stand().over
    return over is not None and over[0] == layer.name and over[1] is spot


def _draw_page(context: Context, paint: Any, layer: Layer, style: Style, shift: float, now: float) -> None:
    s, theme, tool = style.sizes, style.theme, open_tool(context)
    about = TOOLS[tool]
    x, y = layer.x + s.pad * 2, layer.y - shift + s.gap
    # The title starts where the page does.
    first = min((p.x for p in layer.spots), default=x)
    x = max(x, first)
    size = s.title * 1.5
    paint.shape(x, y, size, size, faded(style.accent, 0.16), s.round * 1.3)
    paint.icon(about.icon, x + size * 0.22, y + size * 0.22, size * 0.56, style.accent)
    line_of(paint, about.label, x + size + s.pad, y + size * 0.30, s.title * 0.86, theme.ink, True)
    room = layer.x + layer.w - x - size - s.pad * 2
    line_of(paint, fitted(about.tip, room, measure, s.text), x + size + s.pad, y + size * 0.80, s.text, theme.dim)
    entry, (text, when) = stand().entry, stand().point
    glow = max(0.0, 1.0 - (now - when) / GLOW) if text else 0.0
    for spot in layer.spots:
        there = replace(spot, y=spot.y - shift)
        if there.y > layer.y + layer.h or there.y + there.h < layer.y:
            continue
        if entry and isinstance(spot.item, Field) and layer.deeds[spot.item.hit] == stand().asked:
            draw_entry(paint, there, spot.item, entry, style, now)
            continue
        draw_spot(paint, there, style, _is_over(layer, spot), glow if text and says(spot.item) == text else 0.0)
    _scroll_mark(paint, layer, style)


def _scroll_mark(paint: Any, layer: Layer, style: Style) -> None:
    """A thin line at the side that shows there's more, and where you are."""
    if layer.high <= layer.h:
        return
    tall = max(layer.h * layer.h / layer.high, 32.0)
    top = layer.y + (layer.h - tall) * layer.shift / (layer.high - layer.h)
    paint.shape(layer.x + layer.w - 8, top, 4, tall, faded(style.theme.dim, 0.45), 2)


def _draw_home(context: Context, paint: Any, layer: Layer, style: Style, shift: float, now: float) -> None:
    s, theme = style.sizes, style.theme
    left = layer.spots[0].x
    place = project_here(context)
    title = place.project.name if place else "What do you want to make?"
    line_of(paint, fitted(title, layer.w - s.pad * 4, measure, s.title), left, layer.y - shift + s.title * 0.95, s.title, theme.ink, True)
    stage = ""
    for spot in layer.spots:
        there = replace(spot, y=spot.y - shift)
        over = _is_over(layer, spot)
        match spot.item:
            case Lines(lines=lines, icon=key):
                stage = key
                line_of(paint, lines[0], there.x + s.pad * 1.1, there.y + there.h / 2, s.text, theme.ink, True)
                high = s.icon
                paint.shape(there.x, there.y + (there.h - high) / 2, 4, high, accent(key, theme), 2)
            case Tile():
                _tool_tile(paint, there, spot.item, style, accent(stage, theme), over)
            case Surface():
                _banner(paint, there, style)
            case Press():
                draw_spot(paint, there, replace(style, accent=accent("learn", theme)), over, 0.0)
            case _:
                draw_spot(paint, there, style, over, 0.0)
    _scroll_mark(paint, layer, style)


def _tool_tile(paint: Any, spot: Spot, item: Tile, style: Style, color: Color, over: bool) -> None:
    s, theme = style.sizes, style.theme
    if over:
        paint.shape(spot.x, spot.y + 3, spot.w, spot.h, theme.shade, s.round * 1.4, soft=14.0)
    paint.shape(spot.x, spot.y, spot.w, spot.h, mix(theme.card, color, 0.20) if over else theme.card, s.round * 1.3, faded(color, 0.75) if over else theme.edge, 1.0)
    size, room = s.icon * 1.25, spot.w - s.gap * 2
    text = measure(item.text, s.text)
    middle = spot.y + spot.h / 2
    if size + s.gap + text <= room and spot.h < s.control * 1.7:
        x = spot.x + (spot.w - size - s.gap - text) / 2
        paint.icon(item.icon, x, middle - size / 2, size, color)
        line_of(paint, item.text, x + size + s.gap, middle, s.text, theme.ink)
        return
    both = size + s.gap * 0.5 + s.text
    top = middle - both / 2
    paint.icon(item.icon, spot.x + (spot.w - size) / 2, top, size, color)
    small = s.small if text > room else s.text
    line = fitted(item.text, spot.w - s.gap, measure, small)
    line_of(paint, line, spot.x + (spot.w - measure(line, small)) / 2, top + size + s.gap * 0.5 + s.text / 2, small, theme.ink)


def _banner(paint: Any, spot: Spot, style: Style) -> None:
    """The way into the tutorial, with a frame of the film it makes."""
    from ..shell.paint import still

    s, theme = style.sizes, style.theme
    paint.shape(spot.x, spot.y, spot.w, spot.h, theme.card, s.round * 1.6, theme.edge, 1.0)
    wide = min(spot.h * 2.2, spot.w * 0.5)
    paint.picture("still", 0, still, spot.x + spot.w - wide - 5, spot.y + 5, wide, spot.h - 10, s.round * 1.3)
    x, room = spot.x + s.pad * 1.3, spot.w - wide - s.pad * 3
    line_of(paint, fitted("Learn by making a film", room, measure, s.text * 1.2), x, spot.y + s.pad * 1.35, s.text * 1.2, theme.ink, True)
    line_of(paint, fitted(f"{FILM}, in {len(CHAPTERS)} short chapters", room, measure, s.text), x, spot.y + s.pad * 1.35 + s.line * 1.1, s.text, theme.dim)


def _draw_top(context: Context, paint: Any, layer: Layer, style: Style, shift: float, now: float) -> None:
    s, theme = style.sizes, style.theme
    paint.shape(layer.x, layer.y, layer.w, layer.h, theme.back)
    for spot in layer.spots:
        item, over = spot.item, _is_over(layer, spot)
        if not isinstance(item, Press):
            continue
        if item.menu:
            paint.shape(spot.x, spot.y, spot.w, spot.h, faded(style.accent, 0.18), spot.h / 2)
        elif over:
            paint.shape(spot.x, spot.y, spot.w, spot.h, theme.control, spot.h / 2)
        ink = style.accent if item.menu else theme.ink if over else theme.dim
        middle, size = spot.y + spot.h / 2, s.icon
        wide = measure(item.text, s.text) + s.gap * 0.8 if item.text else 0.0
        x = spot.x + (spot.w - size - wide) / 2
        paint.icon(item.icon, x, middle - size / 2, size, ink)
        line_of(paint, item.text, x + size + s.gap * 0.8, middle, s.text, theme.ink if item.menu or over else theme.dim, item.menu)


def _draw_rail(context: Context, paint: Any, layer: Layer, style: Style, shift: float, now: float) -> None:
    s, theme = style.sizes, style.theme
    paint.shape(layer.x, layer.y, layer.w, layer.h, theme.rail)
    paint.shape(layer.w - 1, 0, 1, layer.h, theme.edge)
    for spot in layer.spots:
        item, over = spot.item, _is_over(layer, spot)
        if not isinstance(item, Press):
            continue
        middle = spot.x + spot.w / 2
        if not item.text:
            _taste_button(paint, spot, item, theme.ink if over else theme.dim, s)
            continue
        key = next((k for k, label in STAGES.items() if label == item.text), "learn" if item.text == "Learn" else "")
        color = accent(key, theme) if key else theme.ink
        if item.menu or over:
            paint.shape(spot.x, spot.y, spot.w, spot.h, faded(color, 0.16 if key else 0.08) if item.menu else theme.control, s.round * 1.3)
        size = s.icon * 1.3
        both = size + s.gap * 0.6 + s.small
        top = spot.y + (spot.h - both) / 2
        paint.icon(item.icon, middle - size / 2, top, size, color if item.menu or key else theme.dim)
        wide = measure(item.text, s.small)
        line_of(paint, item.text, middle - wide / 2, top + both - s.small / 2, s.small, theme.ink if item.menu or over else theme.dim, item.menu)


def _taste_button(paint: Any, spot: Spot, item: Press, ink: Color, s: Sizes) -> None:
    middle_x, middle_y = spot.x + spot.w / 2, spot.y + spot.h / 2
    if item.icon in ("SMALLER", "BIGGER"):
        size = s.small if item.icon == "SMALLER" else s.text * 1.2
        line_of(paint, "A", middle_x - measure("A", size) / 2, middle_y, size, ink)
        return
    paint.icon(item.icon, middle_x - s.icon / 2, middle_y - s.icon / 2, s.icon, ink)


def _draw_foot(context: Context, paint: Any, layer: Layer, style: Style, shift: float, now: float) -> None:
    """One line that explains what the mouse is on, or what just happened."""
    s, theme = style.sizes, style.theme
    paint.shape(layer.x, layer.y, layer.w, layer.h, theme.back)
    paint.shape(layer.x + s.pad, layer.y, layer.w - s.pad * 2, 1, theme.edge)
    middle, x = layer.y + layer.h / 2, layer.x + s.pad
    about = selection_words(context)
    right = layer.x + layer.w - s.pad - measure(about, s.small)
    line_of(paint, about, right, middle, s.small, theme.dim)
    said, wrong, when = session().said
    fresh = said and now - when < TOAST
    tip = _tip()
    if fresh and (not tip or now - when < 1.5):
        paint.icon("ERROR" if wrong else "CHECKMARK", x, middle - s.icon / 2, s.icon, accent("plan", theme) if wrong else accent("animate", theme))
        line_of(paint, fitted(said, right - x - s.icon - s.pad * 2, measure, s.small), x + s.icon + s.gap, middle, s.small, theme.ink)
    elif tip:
        line_of(paint, fitted(tip, right - x - s.pad, measure, s.small), x, middle, s.small, theme.dim)


def _draw_search(context: Context, paint: Any, layer: Layer, style: Style, shift: float, now: float) -> None:
    state, s, theme = stand(), style.sizes, style.theme
    paint.shape(0, 0, layer.w, layer.h, faded(theme.shade, 1.35))
    box = layer.spots[1]
    paint.shape(box.x, box.y + 8, box.w, box.h, theme.shade, s.round * 2, soft=36.0)
    paint.shape(box.x, box.y, box.w, box.h, theme.card, s.round * 1.8, theme.edge, 1.0)
    middle, x, size = box.y + s.main / 2 + s.pad * 0.7, box.x + s.pad * 1.2, s.text * 1.3
    paint.icon("VIEWZOOM", x, middle - s.icon * 0.65, s.icon * 1.3, theme.dim)
    x += s.icon * 1.3 + s.gap * 1.5
    typed = state.search or ""
    line_of(paint, typed or "Walk, copper, rain, export…", x, middle, size, theme.ink if typed else faded(theme.dim, 0.7))
    if int(now * 1.8) % 2 == 0:
        paint.shape(x + (measure(typed, size) if typed else 0.0) + 1, middle - size * 0.62, 2, size * 1.24, theme.ink)
    if typed and not state.found:
        line_of(paint, "Nothing by that name", x, box.y + s.main + s.pad * 1.2 + s.control * 0.65, s.text, theme.dim)
    for spot, found in zip(layer.spots[2:], state.found, strict=False):
        item = spot.item
        if not isinstance(item, Press):
            continue
        color = accent(TOOLS[found.tool].stage, theme)
        if item.menu or _is_over(layer, spot):
            paint.shape(spot.x, spot.y, spot.w, spot.h, faded(color, 0.18), s.round * 1.2)
        line = spot.y + spot.h / 2
        paint.icon(item.icon, spot.x + s.gap * 1.2, line - s.icon / 2, s.icon, color)
        where = short_name(found.tool)
        end = spot.x + spot.w - s.gap * 1.5 - measure(where, s.small)
        line_of(paint, where, end, line, s.small, theme.dim)
        at = spot.x + s.gap * 2.6 + s.icon
        name = fitted(found.text, end - at, measure, s.text)
        line_of(paint, name, at, line, s.text, theme.ink)
        at += measure(name, s.text) + s.gap * 1.5
        if end - at > s.unit * 4:
            line_of(paint, fitted(found.about, end - at - s.gap, measure, s.small), at, line, s.small, faded(theme.dim, 0.85))


_LOOKS = {"page": _draw_page, "home": _draw_home, "top": _draw_top, "rail": _draw_rail, "foot": _draw_foot, "search": _draw_search}


def selection_words(context: Context) -> str:
    """Return what's selected, since most buttons work on that.

    Args:
        context: The current context.
    """
    chosen, active = getattr(context, "selected_objects", None) or (), context.view_layer.objects.active if context.view_layer else None
    mode = "" if context.mode == "OBJECT" else f"  ·  {context.mode.replace('_', ' ').capitalize()}"
    name = "Nothing selected" if not chosen and not mode else active.name if active and len(chosen) <= 1 else f"{len(chosen)} selected"
    return f"{name}{mode}  ·  Frame {context.scene.frame_current}"


def _tip() -> str:
    state = stand()
    deed = deed_at(state.over) if state.over else None
    if deed is None:
        return ""
    try:
        return tip_of(deed)
    except (AttributeError, KeyError, ReferenceError):
        # The scene changed since this was drawn. The next drawing knows better.
        return ""
