"""The mouse and the keys in the window: pressing, dragging, scrolling and typing."""

from __future__ import annotations

import time
from collections.abc import Mapping
from typing import Any

import bpy
from bpy.props import EnumProperty
from bpy.types import Context, Event, Operator

from ..core.canvas import (
    Field,
    FieldKind,
    Spot,
    rolled,
)
from ..core.entry import Entry, chosen, erased, opened, stepped, typed
from .base import is_ours, main_view, redraw
from .pages import settle
from .pictures import session
from .sheet import Deed, Fold, Order, Setting, plain_number, range_of, read_number
from .stand import (
    deed_at,
    over_at,
    refresh,
    stand,
)


def press_deed(context: Context, deed: Deed) -> None:
    """Do what a button or a field is for.

    Args:
        context: The current context, in our window.
        deed: What to do.
    """
    state = stand()
    if isinstance(deed, Fold):
        state.folds[deed.name] = not deed.open
    elif isinstance(deed, Setting):
        press_setting(context, deed)
    elif deed.choose:
        _choose(context, deed)
    elif isinstance(deed.values.get("setting"), Setting):
        setting = deed.values["setting"]
        setattr(setting.data, setting.name, deed.values["to"])
        _changed(setting)
    else:
        run_order(context, deed.name, deed.values)


def run_order(context: Context, name: str, values: Mapping[str, Any]) -> None:
    """Press a button. Blender's own are pressed in the 3D view, and ours find their way there."""
    group, _, short = name.partition(".")
    button = getattr(getattr(bpy.ops, group), short)
    if group == "bt" and not short.startswith("window"):
        # Everything a tool does is about its page, so that's what shows next.
        stand().home = False
    try:
        made = getattr(getattr(bpy.types, f"BT_OT_{short}", None), "bt_button", None) if group == "bt" else None
        if (made is None and group != "ed") or (made is not None and made.opens):
            # Anything it opens belongs where the mouse is.
            button("INVOKE_DEFAULT", True, **values)
        else:
            # Blender then shows its settings in the corner of the 3D view, as it does for its own.
            with context.temp_override(**main_view(context)):
                button("INVOKE_DEFAULT", True, **values)
    except RuntimeError as error:
        # Blender's own words come after a heading, one line for each thing it said.
        words = str(error).strip().splitlines()[-1].removeprefix("Error: ")
        if "poll() failed" in words:
            words = {"ed.undo": "Nothing to undo", "ed.redo": "Nothing to redo"}.get(name, "That doesn't work here right now")
        session().said = (words, True, time.monotonic())


def _changed(setting: Setting) -> None:
    """Make a change one step to undo. What belongs to the window or to a project isn't part of undo."""
    owner = getattr(setting.data, "id_data", None)
    if isinstance(owner, bpy.types.WindowManager):
        return
    bpy.ops.ed.undo_push(message=setting.data.bl_rna.properties[setting.name].name or "Change")


def press_setting(context: Context, setting: Setting) -> None:
    prop = setting.data.bl_rna.properties[setting.name]
    if prop.type == "BOOLEAN":
        setattr(setting.data, setting.name, not getattr(setting.data, setting.name))
        _changed(setting)
        redraw(context)
    elif prop.type == "ENUM":
        context.window_manager.popup_menu(lambda menu, _: menu.layout.props_enum(setting.data, setting.name), title=prop.name)
    else:
        stand().asked = setting
        bpy.ops.bt.window_type("INVOKE_DEFAULT")


def _choose(context: Context, order: Order) -> None:
    group, _, short = order.name.partition(".")
    prop = getattr(getattr(bpy.ops, group), short).get_rna_type().properties[order.choose]

    def fill(menu: Any, _: Context) -> None:
        # Choices that depend on the scene are only known to Blender itself.
        if not prop.enum_items:
            menu.layout.operator_enum(order.name, order.choose)
        for choice in prop.enum_items:
            button = menu.layout.operator(order.name, text=choice.name)
            for name, value in {**order.values, order.choose: choice.identifier}.items():
                setattr(button, name, value)

    context.window_manager.popup_menu(fill)


class BT_OT_window_mouse(Operator):
    """The mouse in our window."""

    bl_idname, bl_label, bl_options = "bt.window_mouse", "Blender Tools", {"INTERNAL"}

    what: EnumProperty(items=[(n, n, "") for n in ("MOVE", "PRESS", "UP", "DOWN", "NOTHING", "PAN")], options={"HIDDEN"})  # type: ignore[valid-type]

    @classmethod
    def poll(cls, context: Context) -> bool:
        """Only in our window."""
        return is_ours(context.area)

    def invoke(self, context: Context, event: Event) -> set[str]:
        """Take one thing the mouse did."""
        state = stand()
        x, y = event.mouse_x - context.region.x, context.region.height - (event.mouse_y - context.region.y)
        before, state.hover = state.over, (context.area.type, x, y)
        state.over = over_at(x, y)
        if self.what == "MOVE":
            if (before and before[1]) is not (state.over and state.over[1]):
                context.window.cursor_set("HAND" if state.over else "DEFAULT")
                state.lit_only = not state.stale
                context.area.tag_redraw()
            return {"FINISHED"}
        if self.what in ("UP", "DOWN", "PAN"):
            state.stale = True
            by = {"UP": -70.0, "DOWN": 70.0}.get(self.what, float(event.mouse_y - event.mouse_prev_y))
            self._roll(by)
        elif self.what == "PRESS":
            return self._press(context, event, x)
        context.area.tag_redraw()
        return {"FINISHED"}

    def _roll(self, by: float) -> None:
        state = stand()
        page = next((la for la in state.layers if la.name in ("page", "home")), None)
        if page and state.search is None:
            place = "home" if page.name == "home" else state.tool
            # Several turns of the wheel can come before the next drawing.
            state.scroll[place] = rolled(state.scroll.get(place, 0.0), by, page.high, page.h)

    def _press(self, context: Context, event: Event, x: float) -> set[str]:
        state = stand()
        settle(context)
        deed = deed_at(state.over) if state.over else None
        if deed is None or state.over is None:
            return {"FINISHED"}
        spot = state.over[1]
        if isinstance(deed, Setting) and isinstance(spot.item, Field) and spot.item.kind is FieldKind.NUMBER:
            self.number, self.drags = deed, True
            self.spot, self.start, self.moved = spot, x, False
            self.first = _number(deed)
            context.window_manager.modal_handler_add(self)
            return {"RUNNING_MODAL"}
        # A button works when it's let go, so sliding off it is a way out, and a menu it opens doesn't get that click too.
        self.held, self.drags = deed, False
        context.window_manager.modal_handler_add(self)
        return {"RUNNING_MODAL"}

    def _release(self, context: Context, event: Event) -> set[str]:
        """Wait for a button to be let go."""
        state = stand()
        if event.type == "ESC":
            return {"CANCELLED"}
        if event.type != "LEFTMOUSE" or event.value != "RELEASE":
            return {"RUNNING_MODAL"}
        x, y = event.mouse_x - context.region.x, context.region.height - (event.mouse_y - context.region.y)
        settle(context)
        over = over_at(x, y)
        if over and deed_at(over) == self.held:
            press_deed(context, self.held)
            state.stale = True
            refresh()
        return {"FINISHED"}

    def modal(self, context: Context, event: Event) -> set[str]:
        """Drag a number, or let go of a button. A number that isn't dragged is typed."""
        if not self.drags:
            return self._release(context, event)
        x = event.mouse_x - context.region.x
        if event.type == "MOUSEMOVE":
            if abs(x - self.start) > 3:
                self.moved = True
            if self.moved:
                fine = 0.1 if event.shift else 1.0
                _set_number(self.number, dragged(self.number, self.spot, self.first, (x - self.start) * fine))
                redraw(context)
            return {"RUNNING_MODAL"}
        if event.type in {"ESC", "RIGHTMOUSE"}:
            _set_number(self.number, self.first)
            redraw(context)
            return {"CANCELLED"}
        if event.type == "LEFTMOUSE" and event.value == "RELEASE":
            if self.moved:
                _changed(self.number)
            else:
                press_setting(context, self.number)
            refresh()
            return {"FINISHED"}
        return {"RUNNING_MODAL"}


def _number(setting: Setting) -> float:
    value = getattr(setting.data, setting.name)
    return float(value[setting.index] if setting.index >= 0 else value)


def _set_number(setting: Setting, value: float) -> None:
    whole = setting.data.bl_rna.properties[setting.name].type == "INT"
    new = round(value) if whole else value
    if setting.index >= 0:
        getattr(setting.data, setting.name)[setting.index] = new
    else:
        setattr(setting.data, setting.name, new)


def dragged(setting: Setting, spot: Spot, first: float, by: float) -> float:
    """Return a number after dragging it.

    Args:
        setting: Which number.
        spot: Its field. One that shows its range follows the mouse exactly.
        first: What it was.
        by: How far the mouse moved.
    """
    prop = setting.data.bl_rna.properties[setting.name]
    low, high = range_of(setting.data, setting.name)
    if isinstance(spot.item, Field) and spot.item.share >= 0.0:
        return min(max(first + by / spot.w * (high - low), low), high)
    # Without a range to go by, big numbers move faster than small ones.
    pace = 0.2 if prop.type == "INT" else max(abs(first), 1.0) * 0.005
    return min(max(first + by * pace, float(prop.hard_min)), float(prop.hard_max))


class BT_OT_window_type(Operator):
    """Type words or a number right where it stands, or pick a color with Blender's own wheel."""

    bl_idname, bl_label, bl_options = "bt.window_type", "Type", {"INTERNAL"}

    def invoke(self, context: Context, event: Event) -> set[str]:
        """Start typing, or open the wheel where the mouse is."""
        state, asked = stand(), stand().asked
        if asked is None:
            return {"CANCELLED"}
        prop = asked.data.bl_rna.properties[asked.name]
        if (getattr(prop, "is_array", False) and asked.index < 0) or prop.subtype in {"DIR_PATH", "FILE_PATH"}:
            return set(context.window_manager.invoke_popup(self, width=300))
        state.entry = opened(str(getattr(asked.data, asked.name)) if prop.type == "STRING" else plain_number(prop, _number(asked)))
        self.timer = context.window_manager.event_timer_add(0.25, window=context.window)
        context.window_manager.modal_handler_add(self)
        refresh()
        return {"RUNNING_MODAL"}

    def modal(self, context: Context, event: Event) -> set[str]:
        """Take a key. Enter or a click elsewhere keeps what's typed, and Escape doesn't."""
        state = stand()
        entry = state.entry
        if entry is None or not is_ours(context.area):
            return self._end(context, False)
        if event.type == "TIMER":
            context.area.tag_redraw()
            return {"PASS_THROUGH"}
        if event.type in {"MOUSEMOVE", "INBETWEEN_MOUSEMOVE"} or event.value != "PRESS":
            return {"PASS_THROUGH"} if "MOUSE" in event.type else {"RUNNING_MODAL"}
        if "MOUSE" in event.type:
            return self._end(context, True) | {"PASS_THROUGH"}
        if event.type in {"RET", "NUMPAD_ENTER", "ESC"}:
            return self._end(context, event.type != "ESC")
        if event.type == "TAB":
            return self._next(context, -1 if event.shift else 1)
        state.entry = _keyed(context, entry, event)
        context.area.tag_redraw()
        return {"RUNNING_MODAL"}

    def _next(self, context: Context, by: int) -> set[str]:
        """Keep this one and go on to the field after it."""
        state = stand()
        done = self._end(context, True)
        page = next((la for la in state.layers if la.name == "page"), None)
        fields = [page.deeds[s.item.hit] for s in page.spots if isinstance(s.item, Field) and s.item.kind in (FieldKind.NUMBER, FieldKind.WORDS)] if page else []
        if state.asked in fields:
            following = fields[(fields.index(state.asked) + by) % len(fields)]
            if isinstance(following, Setting):
                press_setting(context, following)
        return done

    def _end(self, context: Context, keep: bool) -> set[str]:
        state = stand()
        entry, asked, state.entry, state.stale = state.entry, state.asked, None, True
        context.window_manager.event_timer_remove(self.timer)
        if keep and entry and asked:
            _write(asked, entry.text)
        refresh()
        return {"FINISHED"}

    def draw(self, context: Context) -> None:
        """Draw a color or a folder, which Blender's own fields are best at."""
        asked, layout = stand().asked, self.layout
        if asked is None:
            return
        prop = asked.data.bl_rna.properties[asked.name]
        # The inputs of a material all have the same description, but each has a name.
        layout.label(text=asked.data.name if isinstance(asked.data, bpy.types.NodeSocket) else prop.name)
        if getattr(prop, "is_array", False):
            layout.template_color_picker(asked.data, asked.name, value_slider=True)
        layout.prop(asked.data, asked.name, text="")

    def execute(self, context: Context) -> set[str]:
        """Close it. The field has changed the setting already."""
        stand().stale = True
        refresh()
        return {"FINISHED"}


def _keyed(context: Context, entry: Entry, event: Event) -> Entry:
    """Return the line after a key."""
    everything = len(entry.text)
    if event.ctrl or event.oskey:
        if event.type in {"C", "X"} and chosen(entry):
            context.window_manager.clipboard = chosen(entry)
        if event.type == "X":
            return typed(entry, "")
        return typed(entry, context.window_manager.clipboard) if event.type == "V" else opened(entry.text) if event.type == "A" else entry
    steps = {"LEFT_ARROW": -1, "RIGHT_ARROW": 1, "HOME": -everything, "END": everything}
    if event.type in steps:
        return stepped(entry, steps[event.type], event.shift)
    if event.type in {"BACK_SPACE", "DEL"}:
        return erased(entry, -1 if event.type == "BACK_SPACE" else 1)
    return typed(entry, event.unicode) if event.unicode else entry


def _write(setting: Setting, words: str) -> None:
    """Put what was typed into a setting."""
    prop = setting.data.bl_rna.properties[setting.name]
    if prop.type == "STRING":
        if words == getattr(setting.data, setting.name):
            return
        setattr(setting.data, setting.name, words)
    else:
        number = read_number(prop, words)
        if number is None:
            session().said = (f"{words or 'Nothing'} isn't a number", True, time.monotonic())
            return
        if plain_number(prop, _number(setting)) == plain_number(prop, number):
            return
        _set_number(setting, number)
    _changed(setting)
