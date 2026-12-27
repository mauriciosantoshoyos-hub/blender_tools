"""A project keeps its files together, whichever .blend is open."""

from __future__ import annotations

import json
from pathlib import Path

import bpy
import pytest
from fake_layout import OPEN_ALL, Layout
from hypothesis import given
from hypothesis import strategies as st

from blender_tools.agent import do
from blender_tools.core.project import (
    FILE_NAME,
    NO_PROJECT,
    RECENT,
    Desk,
    Folders,
    Project,
    changed,
    check,
    clean_address,
    closed,
    desk_from,
    desk_text,
    frame_rate,
    from_text,
    opened,
    to_text,
    which,
)
from blender_tools.core.result import Err, Ok
from blender_tools.ui import project as panel
from blender_tools.ui.base import library_folder, output_folder, project_here
from blender_tools.ui.finish import _render_folder
from blender_tools.ui.pictures import session

# The thinking


@pytest.mark.parametrize(("typed", "full"), [
    ("", ""), ("  ", ""), ("example.com/board?id=3#a", "https://example.com/board?id=3#a"), ("http://tracker/show/12", "http://tracker/show/12"),
    ("localhost:3000", "https://localhost:3000"), ("https://github.com/me/film/issues", "https://github.com/me/film/issues"),
])
def test_web_addresses_are_completed(typed: str, full: str) -> None:
    assert clean_address(typed) == Ok(full)


@pytest.mark.parametrize("typed", ["javascript:alert(1)", "file:///etc/passwd", "mailto:me@x.com", "board", "https://", "a b.com", "http://x:99999999", "https://[bad"])
def test_only_web_pages_can_be_tracking_pages(typed: str) -> None:
    assert isinstance(clean_address(typed), Err)


NAMES = st.text(min_size=1, max_size=40).filter(lambda s: s.split())


@given(NAMES, st.floats(1, 240), st.integers(4, 65536), st.booleans(), NAMES)
def test_a_project_reads_back_the_same(name: str, fps: float, width: int, own: bool, renders: str) -> None:
    project = check(Project(name, "example.com", fps, width, 1080, Folders(renders=renders), own))
    assert isinstance(project, Ok)
    again = from_text(to_text(project.value))
    assert isinstance(again, Ok) and to_text(again.value) == to_text(project.value)


@pytest.mark.parametrize("text", ["", "[]", "{", '{"format": "other"}', '{"format": "blender_tools_project", "version": 99, "project": {"name": "x"}}',
                                  '{"format": "blender_tools_project", "version": 1, "project": {"name": "x", "tracker": "file:///x"}}'])
def test_a_bad_project_file_is_explained(text: str) -> None:
    assert isinstance(from_text(text), Err)


def test_changing_some_settings_keeps_the_rest() -> None:
    project = Project("Film", "https://example.com", 25.0)
    done = changed(project, {"folders": {"renders": "/big/disk"}, "width": 2048})
    assert isinstance(done, Ok)
    assert done.value == Project("Film", "https://example.com", 25.0, 2048, folders=Folders(renders="/big/disk"))
    assert isinstance(changed(project, {"folders": {"redners": "x"}}), Err)
    assert isinstance(changed(project, {"fps": 0}), Err)
    assert isinstance(changed(project, {"name": "  "}), Err)


def test_recent_projects() -> None:
    desk = Desk()
    for number in range(12):
        desk = opened(desk, f"/p{number}")
    desk = opened(desk, "/p9")
    assert desk.open == "/p9" and desk.recent[:3] == ("/p9", "/p11", "/p10") and len(desk.recent) == RECENT
    assert desk_from(desk_text(closed(desk))) == Desk("", desk.recent)
    assert desk_from("nonsense") == Desk()


@pytest.mark.parametrize(("chosen", "chosen_for", "file", "around", "last", "answer"), [
    ("", "", "", "", "/last", "/last"),  # a new file goes with what was open
    ("", "", "/x/a.blend", "", "/last", ""),  # a file saved elsewhere doesn't
    ("", "", "/p/a.blend", "/p", "/last", "/p"),
    ("/q", "/p/a.blend", "/p/a.blend", "/p", "", "/q"),  # picked by hand for this file
    ("/p", "/x/a.blend", "/copy/a.blend", "/copy", "", "/copy"),  # a copied project keeps to itself
    ("/p", "", "/x/a.blend", "", "", "/p"),
    (NO_PROJECT, "/p/a.blend", "/p/a.blend", "/p", "/last", ""),
    (NO_PROJECT, "", "", "", "/last", ""),
])
def test_which_project_a_file_is_in(chosen: str, chosen_for: str, file: str, around: str, last: str, answer: str) -> None:
    assert which(chosen, chosen_for, file, around, last) == answer


@pytest.mark.parametrize(("fps", "whole", "base"), [(24.0, 24, 1.0), (23.976, 24, 1.001001), (29.97, 30, 1.001001), (12.5, 13, 1.04)])
def test_frame_rates(fps: float, whole: int, base: float) -> None:
    assert frame_rate(fps) == (whole, pytest.approx(base, abs=1e-5))


# In Blender


def press(button: str, /, **settings: object) -> None:
    """Press a button that should work."""
    assert getattr(bpy.ops.bt, button)(**settings) == {"FINISHED"}, f"{button} {settings}"


def drawn(context: bpy.types.Context) -> str:
    """Draw the panel with everything unfolded, and return its words."""
    OPEN_ALL[0] = True
    layout = Layout()
    panel.draw(layout, context)

    def words(item: object) -> str:
        return " | ".join(words(i) for i in item.items) if isinstance(item, Layout) else str(item[1].get("text", ""))  # type: ignore[index]

    return words(layout)


@pytest.fixture
def film(context: bpy.types.Context, tmp_path: Path) -> Path:
    """A project called Film that's open."""
    folder = tmp_path / "Film"
    press("project_open", directory=str(folder))
    return folder


def test_starting_and_going_back(context: bpy.types.Context, film: Path, tmp_path: Path) -> None:
    here = project_here(context)
    assert here and here.folder == film and here.project.name == "Film" and (here.project.width, here.project.fps) == (192, 24.0)
    press("project_open", directory=str(tmp_path / "Other"))
    assert project_here(context).project.name == "Other"
    press("project_recent", folder=str(film))
    assert project_here(context).folder == film
    press("project_close")
    assert project_here(context) is None and "Film" in drawn(context) and "Other" in drawn(context)
    # Picking a folder inside a project opens the project, not another one in it.
    (film / "scenes").mkdir()
    press("project_open", directory=str(film / "scenes"))
    assert project_here(context).folder == film and not (film / "scenes" / FILE_NAME).exists()


def test_everything_goes_in_the_project(context: bpy.types.Context, film: Path, tmp_path: Path) -> None:
    for part in ("renders", "exports", "textures", "caches", "pictures"):
        assert output_folder(context, part) == film / part
    assert _render_folder(context) == film / "renders"
    shared = library_folder(context)
    assert not shared.is_relative_to(film)
    context.window_manager.bt_project.own_library = True
    context.window_manager.bt_project.renders = str(tmp_path / "big disk")
    assert library_folder(context) == film / "library" and output_folder(context, "renders") == tmp_path / "big disk"
    press("starter", starter="crate")
    press("shader", shader="oak")
    press("save", kind="shader", name="Film oak")
    assert list((film / "library").glob("*.json"))
    assert [e.name for e in session().entries(library_folder(context))] == ["Film oak"]
    press("project_close")
    assert not session().entries(library_folder(context))


def test_a_bake_and_an_export_really_land_there(context: bpy.types.Context, film: Path) -> None:
    press("starter", starter="crate")
    press("ship", target=next(iter(bpy.ops.bt.ship.get_rna_type().properties["target"].enum_items)).identifier)
    assert list((film / "exports").iterdir())


def test_fields_save_to_the_project_file(context: bpy.types.Context, film: Path) -> None:
    fields = context.window_manager.bt_project
    fields.name, fields.tracker, fields.fps, fields.width = "The Film", "example.com/board", 25.0, 2048
    saved = json.loads((film / FILE_NAME).read_text())["project"]
    assert (saved["name"], saved["tracker"], saved["fps"], saved["width"]) == ("The Film", "https://example.com/board", 25.0, 2048)
    fields.tracker = "file:///etc/passwd"
    assert fields.tracker == "https://example.com/board" and "isn't a web address" in drawn(context)
    fields.tracker = ""
    assert fields.tracker == "" and "isn't a web address" not in drawn(context)


def test_someone_elses_change_is_noticed(context: bpy.types.Context, film: Path) -> None:
    assert project_here(context).project.name == "Film"
    (film / FILE_NAME).write_text(to_text(Project("Renamed by a teammate")))
    assert project_here(context).project.name == "Renamed by a teammate"


def test_scenes_remember_their_project(context: bpy.types.Context, film: Path, tmp_path: Path) -> None:
    assert "Save this scene in the project" in drawn(context)
    press("project_save", name="Shot 10")
    assert Path(bpy.data.filepath) == film / "scenes" / "Shot_10.blend"
    assert "Save this scene in the project" not in drawn(context) and "Shot_10" in drawn(context)
    press("project_open", directory=str(tmp_path / "Other"))
    assert project_here(context).project.name == "Other"
    # Opening the saved file goes back to its own project, wherever the last one was.
    bpy.ops.wm.open_mainfile(filepath=str(film / "scenes" / "Shot_10.blend"))
    assert project_here(bpy.context).folder == film
    # A new scene, such as the storyboard's, is still in the project.
    press("board_open")
    assert project_here(bpy.context).folder == film


def test_a_scene_is_never_overwritten_by_another(context: bpy.types.Context, film: Path) -> None:
    press("project_save", name="shot")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    assert project_here(bpy.context).folder == film
    assert bpy.ops.bt.project_save(name="shot") == {"CANCELLED"}
    press("project_save", name="shot two")


def test_a_copied_project_keeps_to_itself(context: bpy.types.Context, film: Path, tmp_path: Path) -> None:
    import shutil

    press("project_save", name="shot")
    copy = tmp_path / "Sequel"
    shutil.copytree(film, copy)
    bpy.ops.wm.open_mainfile(filepath=str(copy / "scenes" / "shot.blend"))
    assert output_folder(bpy.context, "renders") == copy / "renders"


def test_changing_the_folder(context: bpy.types.Context, film: Path, tmp_path: Path) -> None:
    context.window_manager.bt_project.tracker = "example.com"
    press("project_save", name="shot")
    press("project_move", directory=str(tmp_path / "New place"))
    here = project_here(context)
    assert here.folder == tmp_path / "New place" and (here.project.name, here.project.tracker) == ("Film", "https://example.com")
    assert (film / "scenes" / "shot.blend").exists() and (film / FILE_NAME).exists()
    assert bpy.ops.bt.project_move(directory=str(film)) == {"CANCELLED"}


@pytest.mark.parametrize("folder", ["", "/", "~"])
def test_a_project_needs_its_own_folder(context: bpy.types.Context, folder: str) -> None:
    assert bpy.ops.bt.project_open(directory=folder) == {"CANCELLED"}
    assert project_here(context) is None


def test_a_damaged_project_is_told_and_left_alone(context: bpy.types.Context, film: Path) -> None:
    (film / FILE_NAME).write_text("{broken")
    assert "may be damaged" in drawn(context)
    assert bpy.ops.bt.project_open(directory=str(film)) == {"CANCELLED"}
    assert (film / FILE_NAME).read_text() == "{broken"
    assert output_folder(context, "renders").name == "renders"


def test_a_project_that_is_gone_is_not_missed(context: bpy.types.Context, film: Path) -> None:
    (film / FILE_NAME).unlink()
    assert project_here(context) is None and "Choose a folder" in drawn(context) and "Film" not in drawn(context)


def test_the_picture_can_match(context: bpy.types.Context, film: Path) -> None:
    fields = context.window_manager.bt_project
    fields.width, fields.height, fields.fps = 1998, 1080, 23.976
    assert "Use in this scene" in drawn(context)
    press("project_fit")
    render = context.scene.render
    assert (render.resolution_x, render.resolution_y, render.fps) == (1998, 1080, 24) and render.fps / render.fps_base == pytest.approx(23.976, abs=1e-3)
    assert "This scene matches" in drawn(context)


def test_choosing_a_project_is_one_undo_step(context: bpy.types.Context, film: Path, tmp_path: Path) -> None:
    bpy.ops.ed.undo_push(message="Before")
    bpy.ops.bt.project_open("EXEC_DEFAULT", True, directory=str(tmp_path / "Other"))
    assert project_here(bpy.context).project.name == "Other"
    bpy.ops.ed.undo()
    assert project_here(bpy.context).project.name == "Film"
    bpy.ops.ed.redo()
    assert project_here(bpy.context).project.name == "Other"


def test_an_assistant_can_run_a_project(context: bpy.types.Context, tmp_path: Path) -> None:
    folder = tmp_path / "Film"
    answers = do(
        {"do": "project"},
        {"do": "project_open", "directory": str(folder)},
        {"do": "project_set", "tracker": "example.com/film", "width": 320, "height": 180, "folders": {"renders": "out"}},
        {"do": "project_fit"}, {"do": "starter", "starter": "crate"},
        {"do": "project_save", "name": "shot"}, {"do": "project"},
    )
    assert all(a["ok"] for a in answers), answers[-1]
    told = answers[-1]["data"]
    assert told["folder"] == str(folder) and told["fits"] and told["scenes"] == [str(folder / "scenes" / "shot.blend")]
    assert told["settings"]["tracker"] == "https://example.com/film" and told["settings"]["folders"]["renders"] == "out"
    for wrong in ({"tracker": "file:///x"}, {"fps": 1000}, {"folders": {"nope": "x"}}, {}):
        assert not do({"do": "project_set", **wrong})[0]["ok"]
