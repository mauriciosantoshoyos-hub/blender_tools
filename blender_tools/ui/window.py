"""The window: Blender Tools as an editor of its own, drawn by us from edge to edge.

It's registered as one of Blender's editors, so it can float in a window or
be put in any part of the screen. What it shows comes from the same drawing
code as the sidebar. Keys and the mouse arrive through Blender's keymap and
not through something that runs all the time, so saving, undo and opening
files keep working as usual.
"""

from __future__ import annotations

import time
from dataclasses import replace
from typing import Any

import bpy
from bpy.props import StringProperty
from bpy.types import Context, Event, NodeTree, Operator

from ..core.theme import resized
from .base import EDITOR, is_ours, main_view
from .drawing import draw
from .finding import BT_OT_window_found, BT_OT_window_quiet, BT_OT_window_search
from .keys import BT_OT_window_mouse, BT_OT_window_type
from .stand import (
    bare,
    forget_all,
    keep_taste,
    refresh,
    stand,
    start_watch,
    taste,
)


class BT_OT_window_home(Operator):
    """See every tool at once"""

    bl_idname, bl_label, bl_options = "bt.window_home", "Home", {"INTERNAL"}

    def execute(self, context: Context) -> set[str]:
        """Go home."""
        stand().home, stand().turned = True, time.monotonic()
        refresh()
        return {"FINISHED"}


class BT_OT_window_adjust(Operator):
    """Adjust the last thing you did"""

    bl_idname, bl_label, bl_options = "bt.window_adjust", "Adjust", {"INTERNAL"}

    def invoke(self, context: Context, event: Event) -> set[str]:
        """Open its settings here. Changing one does it again with that."""
        bpy.ops.screen.redo_last("INVOKE_DEFAULT")
        return {"FINISHED"}


class BT_OT_window_taste(Operator):
    """How the window looks"""

    bl_idname, bl_label, bl_options = "bt.window_taste", "Look of the window", {"INTERNAL"}
    change: StringProperty(options={"HIDDEN"})  # type: ignore[valid-type]

    @classmethod
    def description(cls, context: Context, properties: Any) -> str:
        """Say what this one does."""
        return {"smaller": "Smaller letters", "bigger": "Bigger letters"}.get(properties.change, "Light or dark")

    def execute(self, context: Context) -> set[str]:
        """Change it, and remember."""
        now = taste()
        keep_taste(replace(now, light=not now.light) if self.change == "light" else resized(now, 1 if self.change == "bigger" else -1))
        refresh()
        return {"FINISHED"}


class BT_OT_window(Operator):
    """Open Blender Tools in a window of its own"""

    bl_idname, bl_label, bl_options = "bt.window", "Blender Tools", {"INTERNAL"}

    @classmethod
    def poll(cls, context: Context) -> bool:
        """There has to be a screen."""
        return context.window is not None

    def execute(self, context: Context) -> set[str]:
        """Open it. One that's open already comes back to the front, which only works by opening it anew."""
        close_windows(context)
        before = {w.as_pointer() for w in context.window_manager.windows}
        main = main_view(context)["window"]
        with context.temp_override(window=main):
            # This one opens small, isn't saved with the scene, and Blender remembers how big it was made.
            bpy.ops.screen.info_log_show()
        made = next((w for w in context.window_manager.windows if w.as_pointer() not in before), None)
        if made is None:
            self.report({"WARNING"}, "Blender couldn't open another window. Choose Blender Tools as the editor of any part of the screen instead")
            return {"CANCELLED"}
        area = made.screen.areas[0]
        area.type = "NODE_EDITOR"
        area.ui_type = EDITOR
        bare(area)
        stand().stale = True
        start_watch()
        return {"FINISHED"}


def close_windows(context: Context) -> None:
    """Close our windows. One that's part of the main screen stays."""
    for window in [w for w in context.window_manager.windows if w.screen.is_temporary and any(is_ours(a) for a in w.screen.areas)]:
        with context.temp_override(window=window):
            bpy.ops.wm.window_close()


@bpy.app.handlers.persistent  # type: ignore[untyped-decorator]  # Blender's way of marking these has no types
def _touched(*_: object) -> None:
    """Something in the scene changed."""
    stand().stale = True


@bpy.app.handlers.persistent  # type: ignore[untyped-decorator]
def _undone(*_: object) -> None:
    """Undo brings back the scene, which also remembers a tool. You stay on the page you're on."""
    state = stand()
    state.stale = True
    if state.tool and any(is_ours(a) for w in bpy.context.window_manager.windows for a in w.screen.areas):
        for scene in bpy.data.scenes:
            scene.bt.tool = state.tool


@bpy.app.handlers.persistent  # type: ignore[untyped-decorator]
def _leaving(*_: object) -> None:
    """Another file is about to open."""
    stand().back = any(w.screen.is_temporary and is_ours(a) for w in bpy.context.window_manager.windows for a in w.screen.areas)


def _come_back() -> None:
    windows = bpy.context.window_manager.windows
    if windows and not any(is_ours(a) for w in windows for a in w.screen.areas):
        with bpy.context.temp_override(window=windows[0]):
            bpy.ops.bt.window()


@bpy.app.handlers.persistent  # type: ignore[untyped-decorator]
def _loaded(*_: object) -> None:
    """Another file was opened, so everything that was drawn is about things that are gone."""
    state = stand()
    state.layers, state.over, state.asked, state.entry, state.stale = (), None, None, None, True
    if state.back:
        state.back = False
        bpy.app.timers.register(_come_back, first_interval=0.05)
    start_watch()


class BlenderToolsTree(NodeTree):
    """Makes Blender Tools one of the editors to choose from."""

    bl_idname, bl_label, bl_icon = EDITOR, "Blender Tools", "TOOL_SETTINGS"


def _open_button(self: Any, context: Context) -> None:
    if context.region.alignment != "RIGHT":
        self.layout.operator("bt.window", text="Tools", icon="TOOL_SETTINGS")


def _open_line(self: Any, context: Context) -> None:
    self.layout.separator()
    self.layout.operator("bt.window", icon="TOOL_SETTINGS")


OPERATORS = (BT_OT_window, BT_OT_window_mouse, BT_OT_window_type, BT_OT_window_search, BT_OT_window_found, BT_OT_window_quiet, BT_OT_window_home, BT_OT_window_adjust, BT_OT_window_taste)


CLASSES = (BlenderToolsTree, *OPERATORS)


_KEYS = (
    ("LEFTMOUSE", "PRESS", "PRESS"), ("LEFTMOUSE", "DOUBLE_CLICK", "PRESS"), ("MOUSEMOVE", "ANY", "MOVE"), ("WHEELUPMOUSE", "PRESS", "UP"), ("WHEELDOWNMOUSE", "PRESS", "DOWN"),
    ("TRACKPADPAN", "ANY", "PAN"), ("RIGHTMOUSE", "PRESS", "NOTHING"), ("MIDDLEMOUSE", "PRESS", "NOTHING"),
    # These would show parts of Blender's node editor.
    ("N", "PRESS", "NOTHING"), ("T", "PRESS", "NOTHING"), ("A", "PRESS", "NOTHING"), ("TAB", "PRESS", "NOTHING"), ("X", "PRESS", "NOTHING"),
)


class Wiring:
    """What has to be taken away again when the add-on is switched off."""

    def __init__(self) -> None:
        self.handler: Any = None
        self.keys: list[tuple[Any, Any]] = []


_WIRING = Wiring()


_HANDLERS = (("depsgraph_update_post", _touched), ("undo_post", _undone), ("redo_post", _undone), ("load_pre", _leaving), ("load_post", _loaded))


def connect() -> None:
    """Have Blender draw the window, send it the mouse, and show the ways to open it."""
    _WIRING.handler = bpy.types.SpaceNodeEditor.draw_handler_add(draw, (), "WINDOW", "POST_PIXEL")
    for name, handler in _HANDLERS:
        getattr(bpy.app.handlers, name).append(handler)
    bpy.types.TOPBAR_HT_upper_bar.append(_open_button)
    bpy.types.TOPBAR_MT_window.append(_open_line)
    keys = bpy.context.window_manager.keyconfigs.addon
    if keys is None:
        # There's no keyboard without a window.
        return
    # The scroll wheel is taken by the view before the editor gets to see it, so ours has to be there too.
    for place, space in (("Node Editor", "NODE_EDITOR"), ("View2D", "EMPTY")):
        keymap = keys.keymaps.new(name=place, space_type=space)
        for kind, value, what in _KEYS:
            if place == "View2D" and not kind.startswith(("WHEEL", "TRACK", "MIDDLE")):
                continue
            item = keymap.keymap_items.new("bt.window_mouse", kind, value, any=True)
            item.properties.what = what
            _WIRING.keys.append((keymap, item))
    nodes = keys.keymaps.new(name="Node Editor", space_type="NODE_EDITOR")
    for kind, ctrl in (("F", True), ("SLASH", False)):
        _WIRING.keys.append((nodes, nodes.keymap_items.new("bt.window_search", kind, "PRESS", ctrl=ctrl)))
    window = keys.keymaps.new(name="Window", space_type="EMPTY")
    _WIRING.keys.append((window, window.keymap_items.new("bt.window", "T", "PRESS", ctrl=True, shift=True)))


def disconnect() -> None:
    """Take it all away again."""
    if not bpy.app.background:
        close_windows(bpy.context)
    for keymap, item in _WIRING.keys:
        keymap.keymap_items.remove(item)
    _WIRING.keys.clear()
    bpy.types.TOPBAR_MT_window.remove(_open_line)
    bpy.types.TOPBAR_HT_upper_bar.remove(_open_button)
    for name, handler in _HANDLERS:
        handlers = getattr(bpy.app.handlers, name)
        if handler in handlers:
            handlers.remove(handler)
    if _WIRING.handler:
        bpy.types.SpaceNodeEditor.draw_handler_remove(_WIRING.handler, "WINDOW")
        _WIRING.handler = None
    forget_all()
