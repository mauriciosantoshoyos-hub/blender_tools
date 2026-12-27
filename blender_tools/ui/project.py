"""The project tool: one place for a production's files, settings and tracking page."""

from __future__ import annotations

import os
from dataclasses import replace
from pathlib import Path
from typing import Any

import bpy
from bpy.props import StringProperty
from bpy.types import Context, UILayout

from ..core.document import slug
from ..core.project import NO_PROJECT, Desk, Folders, Project, closed, opened
from ..core.result import Err, Ok, Problem, Result
from ..shell import projects
from ..shell.projects import Place
from .base import big, home_folder, note, open_project, operator, section
from .pictures import session

SHOWN = 12


def _folder(text: str) -> Path:
    return Path(os.path.abspath(Path(bpy.path.abspath(text)).expanduser()))


def _own_folder(text: str) -> Result[Path]:
    """Return a folder that a project can have to itself."""
    if not text.strip():
        return Err(Problem.INVALID_INPUT, "Pick the project's folder")
    folder = _folder(text)
    # Everything inside a project's folder belongs to it, so these would take in all of someone's files.
    if folder in (folder.parent, Path.home()):
        return Err(Problem.INVALID_INPUT, "Give the project a folder of its own")
    return Err(Problem.INVALID_INPUT, f"{folder.name} is a file") if folder.is_file() else Ok(folder)


def _switch(folder: Path) -> Result[Path]:
    """Go to a project, and remember it for next time."""
    home = home_folder()
    done = projects.save_desk(home, opened(projects.read_desk(home), str(folder)))
    if isinstance(done, Ok):
        projects.choose(str(folder))
        session().complaint = ""
    return done


def _open(context: Context, op: Any) -> Result[str]:
    folder = _own_folder(op.directory)
    if isinstance(folder, Err):
        return folder
    around = projects.find_around(folder.value)
    if around:
        found = projects.read(around, session().projects)
    else:
        render = context.scene.render
        project = Project(folder.value.name, fps=round(projects.scene_rate(context.scene), 3), width=render.resolution_x, height=render.resolution_y)
        made = projects.save(Place(folder.value, project), session().projects)
        found = made if isinstance(made, Err) else Ok(made.value.project)
    if isinstance(found, Err):
        return found
    done = _switch(around or folder.value)
    return done if isinstance(done, Err) else Ok(f"{found.value.name} is {'open' if around else 'ready'}")


def _recent(context: Context, op: Any) -> Result[str]:
    found = projects.read(Path(op.folder), session().projects)
    if isinstance(found, Err):
        return found
    done = _switch(Path(op.folder))
    return done if isinstance(done, Err) else Ok(f"{found.value.name} is open")


def _here(context: Context) -> Result[Place]:
    found = open_project(context)
    if isinstance(found, Err):
        return found
    return Ok(found.value) if found.value else Err(Problem.NOT_FOUND, "Open a project first")


def _move(context: Context, op: Any) -> Result[str]:
    here, folder = _here(context), _own_folder(op.directory)
    if isinstance(here, Err):
        return here
    if isinstance(folder, Err):
        return folder
    if projects.find_around(folder.value) == folder.value:
        return Err(Problem.INVALID_INPUT, f"There's already a project in {folder.value.name}. Open it instead")
    saved = projects.save(replace(here.value, folder=folder.value), session().projects)
    done = saved if isinstance(saved, Err) else _switch(folder.value)
    return done if isinstance(done, Err) else Ok(f"New files go to {folder.value}. The old ones stay where they are")


def _close(context: Context, op: Any) -> Result[str]:
    home = home_folder()
    done = projects.save_desk(home, closed(projects.read_desk(home)))
    if isinstance(done, Err):
        return done
    projects.choose(NO_PROJECT)
    return Ok("This file isn't in a project now")


def _save(context: Context, op: Any) -> Result[str]:
    here = _here(context)
    if isinstance(here, Err):
        return here
    name = op.name.strip() or Path(bpy.data.filepath).stem or context.scene.name
    path = here.value.path("scenes") / f"{slug(name.removesuffix('.blend'))}.blend"
    if path.exists() and str(path) != bpy.data.filepath:
        return Err(Problem.INVALID_INPUT, f"There's already a scene called {path.stem}. Pick another name")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=str(path), compress=True)
        # The project can only be moved or shared when its files find each other without its old address.
        if projects.make_portable(here.value.folder):
            bpy.ops.wm.save_mainfile(compress=True)
    except (OSError, RuntimeError) as error:
        return Err(Problem.UNAVAILABLE, f"Couldn't save: {error}")
    return Ok(f"{path.stem} is in {here.value.project.name}")


def _fit(context: Context, op: Any) -> Result[str]:
    here = _here(context)
    if isinstance(here, Err):
        return here
    projects.fit(context.scene, here.value.project)
    return Ok(f"{context.scene.name} has the project's size and speed")


def _track(context: Context, op: Any) -> Result[str]:
    here = _here(context)
    if isinstance(here, Err):
        return here
    if not here.value.project.tracker:
        return Err(Problem.NOT_FOUND, "Fill in the tracking page first")
    bpy.ops.wm.url_open(url=here.value.project.tracker)
    return Ok("")


def _short(folder: Path) -> str:
    """Return a path the way people write it, with ~ for the home folder."""
    return f"~{os.sep}{folder.relative_to(Path.home())}" if folder.is_relative_to(Path.home()) else str(folder)


def _narrow(row: UILayout) -> UILayout:
    """Return room for a short button at the end of a row."""
    cell = row.row(align=True)
    cell.ui_units_x = 2.8
    return cell


def _draw_start(layout: UILayout, desk: Desk) -> None:
    note(layout, "Keep a production's scenes, renders and settings together", "FILE_FOLDER")
    big(layout).operator("bt.project_open", text="Choose a folder", icon="FILE_FOLDER")
    learn = layout.operator("bt.tool", text="Learn by making a film", icon="HELP")
    learn.tool = "learn"
    there = [(Path(f), projects.read(Path(f), session().projects)) for f in desk.recent]
    known = [(folder, found.value.name) for folder, found in there if isinstance(found, Ok)]
    if known and (body := section(layout, "projects_recent", "Recent")):
        column = body.column(align=True)
        for folder, name in known:
            column.operator("bt.project_recent", text=name, icon="FILE_FOLDER").folder = str(folder)


def _draw_scenes(layout: UILayout, place: Place) -> None:
    files, now = projects.scene_files(place), Path(bpy.data.filepath)
    if not files or not (body := section(layout, "project_scenes", "Scenes")):
        return
    column = body.column(align=True)
    for path in files[:SHOWN]:
        # Blender's own button, because it asks about unsaved work first.
        button = column.operator("wm.open_mainfile", text=path.stem, icon="FILE_BLEND", depress=path == now)
        button.filepath, button.display_file_selector = str(path), False
    if len(files) > SHOWN:
        layout.operator("bt.open_folder", text=f"See all {len(files)}", icon="FILE_FOLDER").path = str(place.path("scenes"))


def _draw_format(layout: UILayout, context: Context, place: Place) -> None:
    body = section(layout, "project_format", "Picture")
    if body is None:
        return
    settings = context.window_manager.bt_project
    row = body.row(align=True)
    row.prop(settings, "width", text="")
    row.prop(settings, "height", text="")
    row.prop(settings, "fps", text="fps")
    if projects.fits(context.scene, place.project):
        note(body, "This scene matches", "CHECKMARK")
    else:
        body.operator("bt.project_fit", text="Use in this scene", icon="SCENE_DATA")


def _draw_folders(layout: UILayout, context: Context) -> None:
    body = section(layout, "project_folders", "Folders", True)
    if body is None:
        return
    settings, column = context.window_manager.bt_project, body.column(align=True)
    column.use_property_split, column.use_property_decorate = True, False
    for part in Folders.__slots__:
        column.prop(settings, part)
    body.prop(settings, "own_library")


def draw(layout: UILayout, context: Context) -> None:
    """Draw the open project, or how to start one."""
    found = open_project(context)
    if isinstance(found, Err):
        note(layout, found.message, "ERROR")
    if isinstance(found, Err) or found.value is None:
        _draw_start(layout, projects.read_desk(home_folder()))
        return
    place, settings = found.value, context.window_manager.bt_project
    row = layout.row(align=True)
    row.scale_y = 1.3
    row.prop(settings, "name", text="")
    row.operator("bt.project_close", text="", icon="X")
    column = layout.column(align=True)
    row = column.row(align=True)
    row.operator("bt.project_move", text=_short(place.folder), icon="FILE_FOLDER")
    _narrow(row).operator("bt.open_folder", text="Open").path = str(place.folder)
    row = column.row(align=True)
    row.prop(settings, "tracker", text="", icon="URL", placeholder="Tracking page")
    link = _narrow(row)
    link.enabled = bool(place.project.tracker)
    link.operator("bt.project_track", text="Open")
    if session().complaint:
        note(layout, session().complaint, "ERROR")
    file = Path(bpy.data.filepath)
    if not bpy.data.filepath or not any(file.is_relative_to(f) for f in (place.folder, place.path("scenes"))):
        big(layout).operator("bt.project_save", text="Save this scene in the project", icon="FILE_TICK").name = file.stem
    _draw_scenes(layout, place)
    _draw_format(layout, context, place)
    _draw_folders(layout, context)


OPERATORS = (
    operator("project_open", "Choose a project folder", "Open the project in a folder, or start one there", _open, pick="folder"),
    operator("project_recent", "Open project", "Go back to this project", _recent, {"folder": StringProperty(options={"HIDDEN"})}),
    operator("project_move", "Change folder", "Use another folder for this project from now on. Files that are there already stay where they are", _move, pick="folder"),
    operator("project_close", "Leave project", "Take this file out of the project. Nothing is deleted", _close),
    operator("project_save", "Save in project", "Save this file with the project's scenes", _save,
             {"name": StringProperty(name="Name", description="What to call the scene. Leave empty to keep its name", default="")}, undo=False, ask=True),
    operator("project_fit", "Use the project's picture", "Give this scene the project's picture size and frame rate", _fit),
    operator("project_track", "Open tracking page", "Open this project's tracking page in your browser", _track, undo=False),
)
DRAWS = {"project": draw}
