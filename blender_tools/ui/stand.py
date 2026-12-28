"""What the window remembers, and noticing when it has to be drawn again."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Any

import bpy
from bpy.types import Context

from ..core.canvas import (
    Field,
    Press,
    Spot,
    Surface,
    Tile,
    hit_of,
    under,
)
from ..core.codec import decode, encode
from ..core.entry import Entry
from ..core.result import Ok
from ..core.theme import DARK, LIGHT, Sizes, Taste, accent, scaled
from ..core.toolbox import TOOLS
from .base import home_folder, is_ours
from .dress import Style
from .pictures import session
from .sheet import Deed, Setting

TASTE_NAME = "window.json"
SETTLE, TOAST, GLOW = 0.16, 6.0, 1.8


@dataclass(frozen=True, slots=True)
class Layer:
    """One part of the window with its own place, such as the rail or the page. `shift` is how far it's scrolled."""

    name: str
    x: float
    y: float
    w: float
    h: float
    spots: tuple[Spot, ...]
    deeds: tuple[Deed, ...]
    shift: float = 0.0
    high: float = 0.0


@dataclass(frozen=True, slots=True)
class Found:
    """Something a search can lead to."""

    tool: str
    text: str
    about: str


class Stand:
    """What the window remembers: where you are, what the mouse is on, and what's typed. It lives as long as Blender does."""

    def __init__(self) -> None:
        self.home = True
        self.tool = ""
        self.last: dict[str, str] = {}
        self.scroll: dict[str, float] = {}
        self.folds: dict[str, bool] = {}
        self.layers: tuple[Layer, ...] = ()
        self.size = (0, 0)
        self.hover: tuple[str, float, float] = ("", 0.0, 0.0)
        self.over: tuple[str, Spot] | None = None
        # Moving the mouse only changes what's lit, so the page isn't worked out again.
        self.lit_only = False
        self.turned = 0.0
        self.asked: Setting | None = None
        self.entry: Entry | None = None
        self.search: str | None = None
        self.found: tuple[Found, ...] = ()
        self.pick = 0
        self.index: tuple[Found, ...] = ()
        self.point = ("", 0.0)
        self.taste: Taste | None = None
        self.stale = True
        self.seen: tuple[object, ...] = ()
        self.failed = ""
        self.painter: Any = None
        # Opening another file closes our window, so it has to be opened again.
        self.back = False


_STAND: list[Stand] = []


def stand() -> Stand:
    """Return what the window remembers."""
    if not _STAND:
        _STAND.append(Stand())
    return _STAND[0]


def taste() -> Taste:
    """Return how the window should look, from our own folder the first time."""
    state = stand()
    if state.taste is None:
        try:
            found = decode(Taste, json.loads((home_folder() / TASTE_NAME).read_text(encoding="utf-8")))
            state.taste = found.value if isinstance(found, Ok) else Taste()
        except (OSError, ValueError):
            state.taste = Taste()
    return state.taste


def keep_taste(new: Taste) -> None:
    """Remember how the window should look.

    Args:
        new: The colors and the size of the letters that were chosen.
    """
    stand().taste = new
    try:
        home_folder().mkdir(parents=True, exist_ok=True)
        (home_folder() / TASTE_NAME).write_text(json.dumps(encode(new)) + "\n", encoding="utf-8")
    except OSError as error:
        session().said = (f"Couldn't remember that for next time: {error.strerror or error}", True, time.monotonic())


def style_of(context: Context, stage: str) -> Style:
    """Return the colors and sizes to draw with.

    Args:
        context: The current context, for the size of the screen's dots.
        stage: The stage whose color stands out. Empty at home.
    """
    liked = taste()
    scale = (context.preferences.system.ui_scale if context.preferences else 1.0) or 1.0
    theme = LIGHT if liked.light else DARK
    return Style(theme, accent(stage, theme), scaled(Sizes(), scale * liked.size), session().pixels, lambda number: session().versions.get(number, 0))


def measure(text: str, size: float) -> float:
    """Return how wide some words are.

    Args:
        text: The words.
        size: How big the letters are.
    """
    from ..shell.paint import width_of

    return width_of(text, size)


def open_tool(context: Context) -> str:
    """Return which tool is open.

    Args:
        context: The current context. Each scene remembers its own tool.
    """
    tool = context.scene.bt.tool
    return tool if tool in TOOLS else "modeling"


def short_name(tool: str) -> str:
    """Return a tool's name for where there isn't much room.

    Args:
        tool: Which tool.
    """
    return TOOLS[tool].short or TOOLS[tool].label


def says(item: object) -> str:
    """Return the words on a part, or nothing when it has none.

    Args:
        item: Any part of a page.
    """
    return item.text if isinstance(item, Press | Tile) else item.name if isinstance(item, Field) else item.title if isinstance(item, Surface) else ""


def over_at(x: float, y: float) -> tuple[str, Spot] | None:
    """Return what's at a place and which layer it's on, from the topmost layer that covers it.

    Args:
        x: How far from the window's left side.
        y: How far from its top.
    """
    sizes = style_of(bpy.context, "").sizes
    for layer in reversed(stand().layers):
        if layer.x <= x < layer.x + layer.w and layer.y <= y < layer.y + layer.h:
            spot = under(layer.spots, x, y + layer.shift, sizes)
            return (layer.name, spot) if spot else None
    return None


def deed_at(over: tuple[str, Spot]) -> Deed | None:
    """Return what a part does when it's pressed.

    Args:
        over: The part, and the layer it's on.
    """
    layer, hit = next((la for la in stand().layers if la.name == over[0]), None), hit_of(over[1].item)
    return layer.deeds[hit] if layer and 0 <= hit < len(layer.deeds) else None


def refresh() -> None:
    """Draw our window again, wherever it is."""
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if is_ours(area):
                area.tag_redraw()


def bare(area: Any) -> None:
    """Hide everything of Blender's own around our window.

    Args:
        area: The part of the screen that's ours. When it's all there is, the header goes too.
    """
    space = area.spaces.active
    alone = len(area.id_data.areas) == 1
    for name in ("show_region_toolbar", "show_region_ui", *(("show_region_header",) if alone else ())):
        if getattr(space, name):
            setattr(space, name, False)


def _look() -> tuple[object, ...]:
    """What the window depends on, cheaply. Everything else tells us through Blender's handlers."""
    context = bpy.context
    # Right after a file opens there's no window yet, and Blender knows less.
    active = context.view_layer.objects.active if context.view_layer else None
    return (context.scene.name, context.scene.bt.tool, active.name if active else "", len(getattr(context, "selected_objects", None) or ()), getattr(context, "mode", ""), context.scene.frame_current, len(session().workers))


def _watch() -> float | None:
    """Draw again when something changed that the window shows. Stops by itself when no window is open."""
    ours = [a for w in bpy.context.window_manager.windows for a in w.screen.areas if is_ours(a)]
    if not ours:
        return None
    for area in ours:
        bare(area)
    state, look = stand(), _look()
    said = session().said[2]
    fading = 0 < time.monotonic() - said - TOAST < 1.0
    if state.stale or look != state.seen or fading or session().workers:
        state.seen, state.stale = look, True
        refresh()
    return 0.2


def start_watch() -> None:
    """Start noticing changes."""
    if not bpy.app.timers.is_registered(_watch):
        bpy.app.timers.register(_watch, first_interval=0.2, persistent=True)


def forget_all() -> None:
    """Stop noticing changes, and forget everything the window remembered."""
    if bpy.app.timers.is_registered(_watch):
        bpy.app.timers.unregister(_watch)
    _STAND.clear()
