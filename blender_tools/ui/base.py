"""What every button and panel is made with, so they all look and undo the same way."""

from __future__ import annotations

import sys
import time
import traceback
from collections.abc import Callable, Iterable, Mapping
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass
from pathlib import Path
from textwrap import wrap
from typing import Any

import bpy
from bpy.props import StringProperty
from bpy.types import Context, Operator, UILayout

from ..core.codec import Json
from ..core.document import Kind
from ..core.places import data_folder
from ..core.project import changed
from ..core.result import Err, Ok, Problem, Result
from ..shell import projects
from ..shell.documents import Options
from .pictures import icon_for, session
from .sheet import Sheet

type Action = Callable[[Context, Any], Result[str]]


@dataclass(frozen=True, slots=True)
class Button:
    """How a button was made, so an assistant can use it without a window."""

    name: str
    label: str
    tip: str
    run: Action
    props: Mapping[str, Any]
    undo: bool
    # Whether it first opens something: its settings, a question or a file picker.
    opens: bool = False


PRESETS = Path(__file__).resolve().parents[1] / "thumbnails"


def operator(
    name: str,
    label: str,
    tip: str,
    run: Action,
    props: Mapping[str, object] | None = None,
    undo: bool = True,
    ask: bool = False,
    confirm: str = "",
    pick: str = "",
    ready: Callable[[Context], bool] | None = None,
) -> type[Operator]:
    """Make a button.

    One press is one undo step. When an action says it can't be done, nothing
    has changed and no undo step is made.

    Args:
        name: Short name, unique among our buttons.
        label: What it says.
        tip: What it does, shown when hovering.
        run: Does the work and returns a sentence about it, or why it couldn't.
        props: Its settings, as Blender properties.
        undo: Whether it changes the scene.
        ask: Show the settings in a small window first.
        confirm: Ask this before doing something that can't be undone.
        pick: Open the file browser first; a file filter, or "folder".
        ready: Says when the button can be pressed.
    """

    def execute(self: Any, context: Context) -> set[str]:
        try:
            with working_view(context):
                result = run(context, self)
        except Exception:
            # A bug, not an expected failure. The step is still kept, so undo brings everything back.
            traceback.print_exc()
            said = f"{label} hit a problem. Press Undo to go back; details are in the console"
            self.report({"ERROR"}, said)
            session().said = (said, True, time.monotonic())
            return {"FINISHED"}
        if isinstance(result, Err):
            self.report({"WARNING"}, result.message)
            session().said = (result.message, True, time.monotonic())
            redraw(context)
            return {"CANCELLED"}
        if result.value:
            self.report({"INFO"}, result.value)
            session().said = (result.value, False, time.monotonic())
        redraw(context)
        return {"FINISHED"}

    def invoke(self: Any, context: Context, event: object) -> set[str]:
        if pick:
            context.window_manager.fileselect_add(self)
            return {"RUNNING_MODAL"}
        if ask:
            return set(context.window_manager.invoke_props_dialog(self, width=320, confirm_text=label))
        if confirm:
            return set(context.window_manager.invoke_confirm(self, event, title=label, message=confirm, confirm_text=label))
        return execute(self, context)

    fields: dict[str, object] = {name: _forgetful(prop) for name, prop in (props or {}).items()}
    if pick == "folder":
        fields |= {"directory": StringProperty(subtype="DIR_PATH"), "filter_folder": bpy.props.BoolProperty(default=True, options={"HIDDEN"})}
    elif pick:
        fields |= {"filepath": StringProperty(subtype="FILE_PATH"), "filter_glob": StringProperty(default=pick, options={"HIDDEN"})}
    body: dict[str, object] = {
        "bl_idname": f"bt.{name}", "bl_label": label, "bl_description": tip,
        # The corner of the view only gets a box for settings when there are some to change.
        "bl_options": {"UNDO", *(("REGISTER",) if _shown(fields) else ())} if undo else {"INTERNAL"},
        "__annotations__": fields, "execute": execute, "invoke": invoke, "__module__": __name__,
        "bt_button": Button(name, label, tip, run, fields, undo, bool(ask or pick or confirm)),
    }
    words = next((key for key, prop in fields.items() if ask and prop.function is StringProperty and "HIDDEN" not in prop.keywords.get("options", ())), "")  # type: ignore[attr-defined]  # Blender has no types for its properties
    if words:
        # The box is ready to type in when the small window opens.
        body["bl_property"] = words
    if ready:
        body["poll"] = classmethod(lambda cls, context: ready(context))
    return type(f"BT_OT_{name}", (Operator,), body)


def _forgetful(prop: Any) -> object:
    """Keep Blender from filling in a setting with its value from last time, which would carry one press over into the next."""
    return prop.function(**{**prop.keywords, "options": {*prop.keywords.get("options", {"ANIMATABLE"}), "SKIP_SAVE"}})


def _shown(fields: Mapping[str, Any]) -> bool:
    return any("HIDDEN" not in prop.keywords.get("options", ()) for prop in fields.values())


def sidebar_wanted(context: Context) -> bool:
    """Whether the tools should be in the sidebars as well. Without preferences they are, so they can't be lost."""
    chosen = preferences(context)
    return bool(chosen.sidebar) if chosen else True


# The editor that our own window is, by the name Blender knows it by.
EDITOR = "BlenderToolsTree"


def is_ours(area: Any) -> bool:
    """Whether an area of the screen is our own window."""
    return bool(area) and area.type == "NODE_EDITOR" and area.ui_type == EDITOR


def main_view(context: Context) -> dict[str, Any]:
    """Return where the scene is being worked on: the main window, and its biggest 3D view or whatever is there instead."""
    windows = [w for w in context.window_manager.windows if not w.screen.is_temporary] or list(context.window_manager.windows)
    chosen = context.window if context.window in windows else context.window.parent if context.window and context.window.parent in windows else windows[0]
    ranks = {"VIEW_3D": 2, "SEQUENCE_EDITOR": 1}
    area = max((a for a in chosen.screen.areas if not is_ours(a)), key=lambda a: (ranks.get(a.type, 0), a.width * a.height), default=None)
    if area is None:
        return {"window": chosen}
    return {"window": chosen, "area": area, "region": next((r for r in area.regions if r.type == "WINDOW"), None)}


def working_view(context: Context) -> AbstractContextManager[Any]:
    """Return a way to act as if a button had been pressed in the 3D view, when it was pressed in our own window."""
    return context.temp_override(**main_view(context)) if is_ours(context.area) else nullcontext()


def redraw(context: Context) -> None:
    """Refresh every window, since one action can matter to several panels."""
    for window in context.window_manager.windows:
        for area in window.screen.areas:
            area.tag_redraw()


def preferences(context: Context) -> Any:
    """Return the user's preferences for these tools, or None when they aren't loaded."""
    package = __package__.rsplit(".", 1)[0] if __package__ else ""
    addon = context.preferences.addons.get(package)
    return addon.preferences if addon else None


def home_folder() -> Path:
    """Return the folder these tools keep their files in."""
    import os

    return Path(data_folder(sys.platform, os.environ, str(Path.home())))


def open_project(context: Context) -> Result[projects.Place | None]:
    """Return the project the open file belongs to, None when there isn't one, or what's wrong with it."""
    return projects.current(context, projects.read_desk(home_folder()), session().projects)


def project_here(context: Context) -> projects.Place | None:
    """Return the open project, or None when there isn't one that can be read."""
    found = open_project(context)
    return found.value if isinstance(found, Ok) else None


def change_project(context: Context, changes: Mapping[str, Json]) -> Result[projects.Place]:
    """Change some of the open project's settings, and save them.

    Args:
        context: The current context.
        changes: New values by name; `folders` can name just some of the folders.
    """
    found = open_project(context)
    if isinstance(found, Err):
        return found
    if found.value is None:
        return Err(Problem.NOT_FOUND, "No project is open")
    project = changed(found.value.project, changes)
    return project if isinstance(project, Err) else projects.save(projects.Place(found.value.folder, project.value), session().projects)


def library_folder(context: Context) -> Path:
    """Return the library's folder: the project's own when it has one, or the one that everything shares."""
    place = project_here(context)
    if place and place.project.own_library:
        return place.path("library")
    chosen = getattr(preferences(context), "library", "")
    return Path(bpy.path.abspath(chosen)) if chosen else home_folder() / "library"


def output_folder(context: Context, name: str) -> Path:
    """Return where files go: in the project, or next to the saved file, or in our own folder before it's saved.

    Args:
        context: The current context.
        name: Which files, such as "renders".
    """
    place = project_here(context)
    if place:
        return place.path(name)
    base = Path(bpy.data.filepath).parent if bpy.data.filepath else home_folder()
    return base / name


def options(context: Context) -> Options:
    """Return how saved things should load, from the panel's settings."""
    from ..core.weights import Match

    settings = context.scene.bt
    return Options(Match(settings.weight_match), settings.pose_amount, context.tool_settings.use_keyframe_insert_auto, context.scene.frame_current)


def gallery(layout: UILayout, context: Context, items: Iterable[tuple[str, str]], group: str, action: str, setting: str, **more: object) -> None:
    """Draw a grid of pictures, each with its button underneath.

    Args:
        layout: Where to draw.
        context: The current context.
        items: The key and label of each preset.
        group: The folder of pictures under `thumbnails`.
        action: The button's name.
        setting: The button's property that receives the key.
        more: Other properties to set on every button.
    """
    region = context.region
    scale = (context.preferences.system.ui_scale if context.preferences else 0.0) or 1.0
    columns = max(2, min(5, int((region.width if region else 300) / (96 * scale))))
    grid = layout.grid_flow(row_major=True, columns=columns, even_columns=True, even_rows=True, align=False)
    for key, label in items:
        cell = grid.column(align=True)
        picture = icon_for(PRESETS / group / f"{key}.png")
        if picture:
            cell.template_icon(icon_value=picture, scale=4.4)
        button = cell.operator(f"bt.{action}", text=label)
        setattr(button, setting, key)
        for name, value in more.items():
            setattr(button, name, value)


def section(layout: UILayout, name: str, label: str, closed: bool = False, icon: str = "NONE") -> UILayout | None:
    """Draw a part of a panel that folds away. Returns where to draw, or None when it's folded."""
    header, body = layout.panel(f"BT_{name}", default_closed=closed)
    header.label(text=label, icon=icon)
    return body


def big(layout: UILayout) -> UILayout:
    """Return a row for a panel's main button."""
    row = layout.row()
    row.scale_y = 1.5
    return row


def save_row(layout: UILayout, kind: Kind, what: str) -> None:
    """Draw the row that's the same in every tool: save to the library, import, export."""
    layout.separator()
    row = layout.row(align=True)
    row.operator("bt.save", text=f"Save {what}", icon="FILE_TICK").kind = kind.value
    row.operator("bt.load_file", text="", icon="IMPORT")
    row.operator("bt.export_file", text="", icon="EXPORT").kind = kind.value


def shelf_strip(layout: UILayout, context: Context, kind: Kind, empty: str, rig: str = "") -> None:
    """Draw the newest saved things of one kind, ready to use; for poses, only those for one kind of rig."""
    entries = tuple(e for e in session().entries(library_folder(context), kind=kind) if not rig or e.rig in ("", rig))
    if not entries:
        note(layout, empty)
        return
    grid = layout.grid_flow(row_major=True, columns=4, even_columns=True, even_rows=True, align=False)
    for entry in entries[:8]:
        cell = grid.column(align=True)
        picture = icon_for(Path(entry.picture)) if entry.picture else 0
        if picture:
            cell.template_icon(icon_value=picture, scale=3.2)
        cell.operator("bt.use", text=entry.name).path = entry.path
    if len(entries) > 8:
        layout.operator("bt.tool", text=f"See all {len(entries)}", icon="ASSET_MANAGER").tool = "library"


def note(layout: UILayout, text: str, icon: str = "INFO") -> None:
    """Draw a quiet hint, on more than one line when the sidebar is narrow."""
    if isinstance(layout, Sheet):
        layout.words(text, icon)
        return
    column = layout.column(align=True)
    column.active = False
    for index, line in enumerate(wrap(text, _letters())):
        row = column.row()
        row.scale_y = 1.0 if index == 0 else 0.75
        row.label(text=line, icon=icon if index == 0 else "BLANK1")


def paragraph(layout: UILayout, text: str) -> None:
    """Draw some lines to read, as wide as the sidebar allows."""
    if isinstance(layout, Sheet):
        layout.words(text, quiet=False)
        return
    column = layout.column(align=True)
    column.scale_y = 0.8
    # There's no icon beside these, so a few more letters fit.
    for line in wrap(text, _letters() + 1):
        column.label(text=line)


def _letters() -> int:
    """Return about how many letters fit on a line, beside an icon."""
    region, chosen = bpy.context.region, bpy.context.preferences
    scale = (chosen.system.ui_scale if chosen else 0.0) or 1.0
    return max(16, int((region.width - 100 * scale) / (6.1 * scale))) if region and region.width > 1 else 200
