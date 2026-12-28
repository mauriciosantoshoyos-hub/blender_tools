"""The one panel. It shows a single tool at a time."""

from __future__ import annotations

from typing import Any

from bpy.props import StringProperty
from bpy.types import Context, Panel, UILayout

from ..core.result import Ok, Result
from ..core.toolbox import STAGES, TOOLS, tools_in
from . import animate, build, finish, learn, plan, project, rig, talk
from .base import operator, sidebar_wanted

DRAWS = {**learn.DRAWS, **project.DRAWS, **plan.DRAWS, **build.DRAWS, **rig.DRAWS, **animate.DRAWS, **talk.DRAWS, **finish.DRAWS}


def _tool(context: Context, op: Any) -> Result[str]:
    context.scene.bt.tool = op.tool
    return Ok("")


def _header(layout: UILayout, context: Context) -> str:
    """Draw the stages, the stage's tools, and undo. Returns the open tool."""
    current = context.scene.bt.tool if context.scene.bt.tool in TOOLS else "modeling"
    stage = TOOLS[current].stage
    row = layout.row(align=True)
    row.scale_y = 1.25
    for key, label in STAGES.items():
        cell = row.row(align=True)
        # Longer names get more room, so none is cut off in a narrow sidebar.
        cell.ui_units_x = 1.0 + 0.42 * len(label)
        cell.operator("bt.tool", text=label, depress=key == stage).tool = current if key == stage else tools_in(key)[0][0]
    row = layout.row(align=True)
    row.scale_y = 1.4
    for key, tool in tools_in(stage):
        # Only the open tool shows its name, so the row never gets crowded.
        row.operator("bt.tool", text=tool.label if key == current else "", icon=tool.icon, depress=key == current).tool = key
    row.separator()
    row.operator("ed.undo", text="", icon="LOOP_BACK")
    row.operator("ed.redo", text="", icon="LOOP_FORWARDS")
    return current


class BT_PT_tools(Panel):
    """The whole toolbox, in the 3D view's sidebar."""

    bl_idname = "BT_PT_tools"
    bl_label = "Blender Tools"
    bl_space_type, bl_region_type, bl_category = "VIEW_3D", "UI", "Tools"

    @classmethod
    def poll(cls, context: Context) -> bool:
        """Only when it's wanted, since the window has everything."""
        return sidebar_wanted(context)

    def draw_header_preset(self, context: Context) -> None:
        """Draw the way to the tutorial, out of the way in the title."""
        self.layout.operator("bt.tool", text="", icon="HELP", emboss=False).tool = "learn"
        self.layout.separator()

    def draw(self, context: Context) -> None:
        """Draw the open tool."""
        current = _header(self.layout, context)
        if current != "learn":
            learn.draw_card(self.layout, context, current)
        self.layout.separator(type="LINE")
        DRAWS[current](self.layout, context)


class _Here:
    """One tool on its own, in the editor where it's needed."""

    bl_region_type, bl_category, bl_label = "UI", "Tools", "Blender Tools"
    tool = "animation"

    @classmethod
    def poll(cls, context: Context) -> bool:
        """Only when it's wanted, since the window has everything."""
        return sidebar_wanted(context)

    def draw(self, context: Context) -> None:
        """Draw this editor's tool."""
        layout = self.layout  # type: ignore[attr-defined]  # comes from Panel
        row = layout.row(align=True)
        row.label(text=TOOLS[self.tool].label, icon=TOOLS[self.tool].icon)
        row.operator("ed.undo", text="", icon="LOOP_BACK")
        row.operator("ed.redo", text="", icon="LOOP_FORWARDS")
        learn.draw_card(layout, context, self.tool)
        DRAWS[self.tool](layout, context)


class BT_PT_graph(_Here, Panel):
    """Animation, next to the curves."""

    bl_idname, bl_space_type = "BT_PT_graph", "GRAPH_EDITOR"


class BT_PT_keys(_Here, Panel):
    """Animation, next to the keys."""

    bl_idname, bl_space_type = "BT_PT_keys", "DOPESHEET_EDITOR"


class BT_PT_edit(_Here, Panel):
    """The editor, next to its timeline."""

    bl_idname, bl_space_type, tool = "BT_PT_edit", "SEQUENCE_EDITOR", "editor"


OPERATORS = (operator("tool", "Open tool", "Go to this tool", _tool, {"tool": StringProperty(options={"HIDDEN"})}, undo=False),)


def _describe(cls: Any, context: Context, properties: Any) -> str:
    tool = TOOLS.get(properties.tool)
    return tool.tip if tool else ""


OPERATORS[0].description = classmethod(_describe)
PANELS = (BT_PT_tools, BT_PT_graph, BT_PT_keys, BT_PT_edit)
