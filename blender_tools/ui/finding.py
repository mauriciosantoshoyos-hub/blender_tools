"""Search: every tool, button and preset by its name."""

from __future__ import annotations

import time
from collections.abc import Sequence

import bpy
from bpy.props import IntProperty
from bpy.types import Context, Event, Operator

from ..core.canvas import (
    found_in,
)
from ..core.character import BODIES
from ..core.prop import PROPS
from ..core.toolbox import TOOLS
from ..core.vehicle import VEHICLES
from .base import is_ours
from .keys import BT_OT_window_mouse, run_order
from .sheet import Order
from .stand import (
    Found,
    deed_at,
    over_at,
    refresh,
    short_name,
    stand,
)


def index_of() -> tuple[Found, ...]:
    """Return everything there is to find: tools, their buttons, and every preset."""
    from ..agent.actions import TOOL_BUTTONS

    found: dict[tuple[str, str], Found] = {}
    for tool, about in TOOLS.items():
        found[tool, about.label] = Found(tool, about.label, about.tip)
        for name in TOOL_BUTTONS.get(tool, ()):
            if name.startswith("lesson_") or not hasattr(bpy.types, f"BT_OT_{name}"):
                continue
            kind = getattr(bpy.ops.bt, name).get_rna_type()
            found.setdefault((tool, kind.name), Found(tool, kind.name, kind.description))
            for prop in kind.properties:
                for choice in prop.enum_items if prop.type == "ENUM" and not prop.is_enum_flag else ():
                    if len(choice.name) > 2:
                        found.setdefault((tool, choice.name), Found(tool, choice.name, choice.description or kind.name))
    for tool, kinds in (("character", BODIES), ("vehicle", VEHICLES), ("prop", PROPS)):
        for made in kinds.values():
            found.setdefault((tool, made.label), Found(tool, made.label, "Rig one of these"))
    return tuple(found.values())


def look_for(words: str, index: Sequence[Found]) -> tuple[Found, ...]:
    """Return what matches a search, best first."""
    ranked = [(found_in(words, (f.text, short_name(f.tool), f.about)), f) for f in index]
    # Next to something with just that name, what only comes close is in the way.
    enough = max((s for s, _ in ranked), default=0) / 4
    return tuple(f for score, f in sorted(((s, f) for s, f in ranked if s and s >= enough), key=lambda pair: (-pair[0], len(pair[1].text))))


class BT_OT_window_search(Operator):
    """Find any tool, button or preset"""

    bl_idname, bl_label, bl_options = "bt.window_search", "Search", {"INTERNAL"}

    @classmethod
    def poll(cls, context: Context) -> bool:
        """Only in our window."""
        return is_ours(context.area)

    def invoke(self, context: Context, event: Event) -> set[str]:
        """Start typing."""
        state = stand()
        state.search, state.found, state.pick = "", (), 0
        state.index = state.index or index_of()
        self.timer = context.window_manager.event_timer_add(0.25, window=context.window)
        context.window_manager.modal_handler_add(self)
        context.area.tag_redraw()
        return {"RUNNING_MODAL"}

    def modal(self, context: Context, event: Event) -> set[str]:
        """Take a key."""
        state = stand()
        if state.search is None or not is_ours(context.area):
            return self._end(context)
        if event.type == "TIMER":
            state.lit_only = not state.stale
            context.area.tag_redraw()
            return {"PASS_THROUGH"}
        if event.type in {"MOUSEMOVE", "INBETWEEN_MOUSEMOVE"} or (event.type == "LEFTMOUSE" and event.value != "PRESS"):
            return {"PASS_THROUGH"}
        if event.type == "LEFTMOUSE":
            BT_OT_window_mouse.poll(context)
            x, y = event.mouse_x - context.region.x, context.region.height - (event.mouse_y - context.region.y)
            over = over_at(x, y)
            deed = deed_at(over) if over else None
            if isinstance(deed, Order) and deed.name == "bt.window_found":
                go_to(context, state.found[deed.values["index"]])
                return self._end(context)
            inside = state.layers[-1].spots[1]
            return {"RUNNING_MODAL"} if inside.x <= x < inside.x + inside.w and inside.y <= y < inside.y + inside.h else self._end(context)
        if event.value != "PRESS":
            return {"RUNNING_MODAL"}
        if event.type == "ESC":
            return self._end(context)
        if event.type in {"RET", "NUMPAD_ENTER"}:
            if state.found:
                go_to(context, state.found[min(state.pick, len(state.found) - 1)])
            return self._end(context)
        if event.type in {"DOWN_ARROW", "UP_ARROW"}:
            state.pick = max(0, min(state.pick + (1 if event.type == "DOWN_ARROW" else -1), min(len(state.found), 8) - 1))
        elif event.type == "BACK_SPACE":
            state.search = "" if event.ctrl else state.search[:-1]
            self._seek()
        elif event.unicode and event.unicode.isprintable() and not event.ctrl:
            state.search += event.unicode
            self._seek()
        state.stale = True
        context.area.tag_redraw()
        return {"RUNNING_MODAL"}

    def _seek(self) -> None:
        state = stand()
        state.found, state.pick = look_for(state.search or "", state.index), 0

    def _end(self, context: Context) -> set[str]:
        stand().search = None
        context.window_manager.event_timer_remove(self.timer)
        refresh()
        return {"FINISHED"}


def go_to(context: Context, found: Found) -> None:
    """Open the tool that something is in, and point at it."""
    state = stand()
    run_order(context, "bt.tool", {"tool": found.tool})
    state.home = False
    state.point = (found.text, time.monotonic())


class BT_OT_window_found(Operator):
    """Go to this"""

    bl_idname, bl_label, bl_options = "bt.window_found", "Go to this", {"INTERNAL"}
    index: IntProperty(options={"HIDDEN"})  # type: ignore[valid-type]

    def execute(self, context: Context) -> set[str]:
        """Go there."""
        found = stand().found
        if self.index < len(found):
            go_to(context, found[self.index])
        return {"FINISHED"}


class BT_OT_window_quiet(Operator):
    """Close the search"""

    bl_idname, bl_label, bl_options = "bt.window_quiet", "Close", {"INTERNAL"}

    def execute(self, context: Context) -> set[str]:
        """Close it."""
        stand().search = None
        return {"FINISHED"}
