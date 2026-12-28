"""Working out what's where in the window. Nothing is drawn here."""

from __future__ import annotations

import time
import traceback

import bpy
from bpy.types import Context

from ..core.canvas import (
    Field,
    FieldKind,
    Group,
    Lines,
    Look,
    Press,
    Spot,
    Surface,
    Tile,
    Voice,
    arrange,
    lay_page,
    moved,
    rolled,
)
from ..core.lessons import progress
from ..core.toolbox import ABOUT, STAGES, TOOLS, tools_in
from ..shell import learning
from . import learn
from .base import home_folder
from .dress import Style
from .panels import DRAWS
from .sheet import Book, Fold, Order, Sheet
from .stand import (
    GLOW,
    Layer,
    measure,
    open_tool,
    over_at,
    says,
    short_name,
    stand,
    style_of,
)


def _rail(h: float, style: Style, stage: str) -> Layer:
    """The stages, down the left side."""
    state, s = stand(), style.sizes
    wide, book = s.unit * 4.3, Book({})
    spots: list[Spot] = []

    def add(y: float, tall: float, text: str, icon: str, order: Order, on: bool) -> float:
        spots.append(Spot(Press(book.add(order), text, icon, enabled=True, menu=on), s.gap, y, wide - s.gap * 2, tall))
        return y + tall + 2

    tall = min(s.control * 1.95, (h - s.control * 4.6) / 7)
    y = add(s.gap * 1.5, tall, "Home", "HOME", Order("bt.window_home"), state.home) + s.gap
    for key, label in STAGES.items():
        first = state.last.get(key, tools_in(key)[0][0])
        y = add(y, tall, label, ABOUT[key][0], Order("bt.tool", {"tool": first}), key == stage)
    small = s.control * 0.86
    low = h - small - s.gap
    add(low - tall - s.gap, tall, "Learn", "HELP", Order("bt.tool", {"tool": "learn"}), stage == "learn")
    each = (wide - s.gap * 2) / 3
    for k, (icon, order) in enumerate((("SMALLER", Order("bt.window_taste", {"change": "smaller"})), ("BIGGER", Order("bt.window_taste", {"change": "bigger"})), ("LIGHT", Order("bt.window_taste", {"change": "light"})))):
        spots.append(Spot(Press(book.add(order), "", icon), s.gap + k * each, low, each, small))
    return Layer("rail", 0, 0, wide, h, tuple(spots), tuple(book.deeds))


def _adjustable() -> bool:
    """Whether the last thing that was done has settings to change afterwards."""
    done = bpy.context.window_manager.operators
    made = getattr(getattr(bpy.types, done[-1].bl_idname, None), "bt_button", None) if done else None
    return made is not None and "REGISTER" in done[-1].bl_options


def _top(x: float, w: float, style: Style, tool: str) -> Layer:
    """The stage's tools, and undo, redo and search."""
    s, book = style.sizes, Book({})
    high, spots = s.control + s.gap * 2.4, list[Spot]()
    right = x + w - s.pad
    size = s.control
    marks = [("VIEWZOOM", Order("bt.window_search")), ("LOOP_FORWARDS", Order("ed.redo")), ("LOOP_BACK", Order("ed.undo"))]
    if _adjustable():
        marks.append(("OPTIONS", Order("bt.window_adjust")))
    for icon, order in marks:
        right -= size
        spots.append(Spot(Press(book.add(order), "", icon), right, (high - size) / 2, size, size))
        right -= 2
    if not stand().home:
        choices = tools_in(TOOLS[tool].stage)
        widths = {key: measure(short_name(key), s.text) + s.icon + s.gap * 3.2 for key, _ in choices}
        named = sum(widths.values()) + 2 * len(widths) <= right - x - s.pad * 1.5
        left = x + s.pad
        for key, about in choices:
            # When they don't all fit, only the open one keeps its name.
            text = short_name(key) if named or key == tool else ""
            wide = widths[key] if text else size * 1.2
            spots.append(Spot(Press(book.add(Order("bt.tool", {"tool": key})), text, about.icon, menu=key == tool), left, (high - size) / 2, wide, size))
            left += wide + 2
    return Layer("top", x, 0, w, high, tuple(spots), tuple(book.deeds))


def _foot(x: float, y: float, w: float, h: float) -> Layer:
    return Layer("foot", x, y, w, h, (), ())


def _drawn(context: Context, tool: str, everything: bool) -> tuple[Group, Group, Book]:
    """Have a tool draw itself. Returns its page, the tutorial's card, and what everything does."""
    state = stand()
    book = Book(state.folds, everything)
    sheet, card = Sheet(book), Sheet(book)
    if tool != "learn":
        learn.draw_card(card, context, tool)
    try:
        DRAWS[tool](sheet, context)
    except Exception:
        # The other tools still work, so the window stays up and says so. The console gets it once.
        said = traceback.format_exc()
        if said != state.failed:
            state.failed = said
            print(said)
        sheet.words("This tool couldn't draw itself. Undo may help; the details are in the console.", "ERROR")
    return sheet.done(), card.done(), book


def _page(context: Context, x: float, y: float, w: float, h: float, style: Style, tool: str) -> Layer:
    """The open tool."""
    state, s = stand(), style.sizes
    room = w - s.pad * 4
    head = s.title * 1.35 + s.line + s.pad * 1.2

    def lay(everything: bool) -> tuple[tuple[Spot, ...], float, Book]:
        page, card, book = _drawn(context, tool, everything)
        spots, high = lay_page(page.items, card.items, room, s, measure)
        return moved(spots, x + s.pad * 2, y + head), high + head + s.pad * 2, book

    spots, high, book = lay(False)
    text, since = state.point
    if text and time.monotonic() - since < GLOW and not any(says(p.item) == text for p in spots):
        # What was searched for is folded away, so its section opens.
        wide, _, whole = lay(True)
        for spot in wide:
            if isinstance(spot.item, Surface) and spot.item.hit >= 0 and any(says(p.item) == text and _inside(p, spot) for p in wide):
                deed = whole.deeds[spot.item.hit]
                state.folds[deed.name if isinstance(deed, Fold) else ""] = True
        spots, high, book = lay(False)
    shift = rolled(state.scroll.get(tool, 0.0), 0.0, high, h)
    target = next((p for p in spots if text and says(p.item) == text), None) if time.monotonic() - since < 0.1 else None
    if target and not y <= target.y - shift <= y + h - target.h:
        shift = rolled(0.0, target.y - y - h / 3, high, h)
    state.scroll[tool] = shift
    return Layer("page", x, y, w, h, spots, tuple(book.deeds), shift, high)


def _inside(small: Spot, big: Spot) -> bool:
    return big.x <= small.x and small.x + small.w <= big.x + big.w + 1 and big.y < small.y < big.y + big.h


def _home(context: Context, x: float, y: float, w: float, h: float, style: Style) -> Layer:
    """Everything there is, in one look."""
    s, book = style.sizes, Book({})
    spots: list[Spot] = []
    room = min(w - s.pad * 4, s.tile * 8.6)
    left = x + (w - room) / 2
    top = y + s.title * 2.0
    find = book.add(Order("bt.window_search"))
    spots.append(Spot(Field(find, FieldKind.WORDS, "", "Search every tool and preset", "VIEWZOOM"), left, top, room, s.main))
    top += s.main + s.pad * 1.3
    names = max(measure(label, s.text) for label in STAGES.values()) + s.pad * 2.2
    most = max(len(tools_in(key)) for key in STAGES)
    each = (room - names - s.gap * (most - 1)) / most
    # The rows share the height that's left, between comfortable limits, so a small window shows them all too.
    banner = s.control * 3.4
    tall = min(max((h - (top - y) - banner - s.pad * 2.2) / len(STAGES) - s.gap, s.control * 1.45), s.control * 2.2)
    for key, label in STAGES.items():
        spots.append(Spot(Lines((label,), key, Voice.HEAD), left, top, names, tall))
        for k, (tool, about) in enumerate(tools_in(key)):
            spots.append(Spot(Tile(book.add(Order("bt.tool", {"tool": tool})), -1, short_name(tool), about.icon), left + names + k * (each + s.gap), top, each, tall))
        top += tall + s.gap
    top += s.pad * 0.5
    spots.append(Spot(Surface(), left, top, room, banner))
    spot = learning.read_spot(home_folder())
    at, total = progress(spot)
    going = bool(spot.on or spot.chapter)
    words = f"Go on, step {at + 1} of {total}" if going else "Start"
    press = Press(book.add(Order("bt.lesson_resume")), words, "PLAY", Look.MAIN)
    placed, high = arrange(press, max(measure(words, s.text) + s.icon + s.pad * 3, s.unit * 6), s, measure)
    spots += moved(placed, left + s.pad * 1.3, top + banner - high - s.pad)
    total_high = top + banner + s.pad * 1.5 - y
    shift = rolled(stand().scroll.get("home", 0.0), 0.0, total_high, h)
    stand().scroll["home"] = shift
    return Layer("home", x, y, w, h, tuple(spots), tuple(book.deeds), shift, total_high)


def _searching(w: float, h: float, style: Style) -> Layer:
    """The search, on top of everything."""
    state, s = stand(), style.sizes
    book, wide = Book({}), min(w - s.pad * 4, s.tile * 4.6)
    left, top = (w - wide) / 2, max(h * 0.12, s.pad)
    spots = [Spot(Surface("", "", book.add(Order("bt.window_quiet"))), 0, 0, w, h)]
    row = s.control * 1.35
    shown = state.found[: max(1, int((h - top - s.main - s.pad * 3) / row))][:8]
    spots.append(Spot(Surface(), left, top, wide, s.main + s.pad * 1.4 + (row * max(len(shown), 1) + s.gap if state.search else 0)))
    for k, found in enumerate(shown):
        order = Order("bt.window_found", {"index": k})
        spots.append(Spot(Press(book.add(order), found.text, TOOLS[found.tool].icon, menu=k == state.pick), left + s.gap, top + s.main + s.pad * 1.2 + row * k, wide - s.gap * 2, row - 2))
    return Layer("search", 0, 0, w, h, tuple(spots), tuple(book.deeds))


def compose(context: Context, w: float, h: float) -> tuple[Layer, ...]:
    """Work out the whole window.

    Args:
        context: The current context, in our window.
        w: How wide the window is.
        h: How high it is.
    """
    state, tool = stand(), open_tool(context)
    if tool != state.tool:
        state.home, state.tool, state.turned = state.home and not state.tool, tool, time.monotonic()
        if TOOLS[tool].stage in STAGES:
            state.last[TOOLS[tool].stage] = tool
    stage = "" if state.home else TOOLS[tool].stage
    style = style_of(context, stage)
    rail = _rail(h, style, stage)
    x, foot = rail.w, style.sizes.control * 1.05
    top = _top(x, w - x, style, tool)
    under_top = h - top.h - foot
    page = _home(context, x, top.h, w - x, under_top, style) if state.home else _page(context, x, top.h, w - x, under_top, style, tool)
    layers = (page, top, _foot(x, h - foot, w - x, foot), rail)
    return (*layers, _searching(w, h, style)) if state.search is not None else layers


def settle(context: Context) -> None:
    """Work the window out again if something changed since it was drawn.

    What was drawn can be about things an undo just replaced, which mustn't be touched.

    Args:
        context: The current context, in our window.
    """
    state = stand()
    if state.stale:
        state.layers = compose(context, context.region.width, context.region.height)
        state.over = over_at(*state.hover[1:])
