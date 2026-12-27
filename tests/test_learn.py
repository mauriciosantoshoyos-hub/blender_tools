"""The tutorial can be followed from the first step to the last, and never talks about a button that isn't there."""

from __future__ import annotations

import ast
import json
import re
from pathlib import Path

import bpy
import pytest
from fake_layout import OPEN_ALL, Layout

import blender_tools
from blender_tools.agent import do
from blender_tools.core.lessons import CHAPTERS, Spot, before, filled, lesson_at, progress, turned
from blender_tools.core.toolbox import TOOLS
from blender_tools.shell import learning
from blender_tools.ui import learn
from blender_tools.ui.base import home_folder, library_folder, project_here
from blender_tools.ui.pictures import session

LESSONS = [(c.key, lesson) for c in CHAPTERS for lesson in c.lessons]


def words_on_screen() -> set[str]:
    """Everything the panels' code can say, piece by piece."""
    found: set[str] = set()
    for path in Path(blender_tools.__file__).parent.rglob("*.py"):
        if path.name != "lessons.py":
            found |= {n.value for n in ast.walk(ast.parse(path.read_text(encoding="utf-8"))) if isinstance(n, ast.Constant) and isinstance(n.value, str)}
    return found


def test_every_button_that_is_named_is_real() -> None:
    known = words_on_screen()
    named = {(lesson.title, name) for _, lesson in LESSONS for name in re.findall("“(.+?)”", lesson.text)}
    # These are put together from parts, or are layers of a material the reader has just made.
    composed = {"Save shader": "shader", "Save rig": "rig", "Arm right: FK": " right: "}
    lost = sorted((t, n) for t, n in named if n not in known and n not in composed)
    assert not lost


def test_lessons_are_short_and_complete() -> None:
    for _, lesson in LESSONS:
        assert lesson.tool in TOOLS and lesson.title and 40 < len(lesson.text) <= 260, (lesson.title, len(lesson.text))
        assert lesson.text.count("“") == lesson.text.count("”") and '"' not in lesson.text
        kind = lesson.done.partition(":")[0]
        assert not kind or kind in learning.CHECKS or kind in {"project", "fits", "own_library", "saved", "folder", "kept"}, lesson.done


def test_every_tool_is_taught() -> None:
    assert {lesson.tool for _, lesson in LESSONS} == set(TOOLS) - {"learn"}


def test_turning_pages_reaches_everything_once() -> None:
    spot, seen = Spot(CHAPTERS[0].key, on=True), []
    while spot.on:
        seen.append((spot.chapter, lesson_at(spot)))
        assert progress(spot) == (len(seen) - 1, len(LESSONS))
        spot = turned(spot, 1)
    assert seen == LESSONS and spot.finished == tuple(c.key for c in CHAPTERS) and not spot.chapter
    assert turned(Spot(CHAPTERS[0].key), -1).lesson == 0
    assert turned(Spot(CHAPTERS[1].key), -1) == Spot(CHAPTERS[0].key, len(CHAPTERS[0].lessons) - 1)
    assert len(before(CHAPTERS[2].key)) == len(CHAPTERS[0].lessons) + len(CHAPTERS[1].lessons)
    assert filled({"a": ["@x", 1, {"b": "@y"}]}, {"@x": [1, 2]}) == {"a": [[1, 2], 1, {"b": "@y"}]}


def press(button: str, /, **settings: object) -> None:
    """Press a button that should work."""
    assert getattr(bpy.ops.bt, button)(**settings) == {"FINISHED"}, f"{button} {settings}"


def words_in(item: object) -> str:
    if isinstance(item, Layout):
        return " ".join(words_in(i) for i in item.items)
    return str(item[1].get("text", "")) if isinstance(item, tuple) else ""


def card(context: bpy.types.Context) -> Layout:
    """Draw the lesson card."""
    OPEN_ALL[0] = True
    layout = Layout()
    learn.draw_card(layout, context, context.scene.bt.tool)
    return layout


@pytest.fixture
def reader(context: bpy.types.Context, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> bpy.types.Context:
    """Someone with a home folder of their own, and Blender the way it opens."""
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    (tmp_path / "home").mkdir()
    bpy.ops.wm.read_factory_settings()
    session().fresh = False
    return bpy.context


def finished(lesson_done: str) -> bool:
    """Whether a lesson's own check says it's done."""
    kept = {e.kind.value for e in session().entries(library_folder(bpy.context))}
    return learning.is_done(bpy.context, lesson_done, project_here(bpy.context), kept)


# There's nothing new to notice in the first two. Without a window Blender doesn't count changes, so everything looks saved.
ALREADY = {"Time them", "Watch it", "Save, and take a bow"}


def test_following_it_from_start_to_end(reader: bpy.types.Context, tmp_path: Path) -> None:
    """Press Show me and Next all the way through. Every step ticks itself, and only once it's been done."""
    press("lesson_resume")
    for key, lesson in LESSONS:
        assert lesson_at(learning.read_spot(home_folder())) is lesson
        assert bpy.context.scene.bt.tool == lesson.tool or lesson.title in {"Draw four shots"}, lesson.title
        if lesson.done:
            assert finished(lesson.done) == (lesson.title in ALREADY), f"{key}: {lesson.title} before"
        words = words_in(card(bpy.context))
        assert lesson.title in words and lesson.text[:20] in words
        press("lesson_show")
        if lesson.done:
            assert finished(lesson.done), f"{key}: {lesson.title} after"
        press("lesson_turn", by=1)
    assert bpy.context.scene.bt.tool == "learn" and not card(bpy.context).items
    project = tmp_path / "home" / learn.FOLDER_NAME
    assert (project / "scenes" / "light_delivery.blend").exists() and (project / "sounds" / "keeper.wav").exists()
    assert list((project / "exports").iterdir()) and list((project / "textures").rglob("*.png"))
    # The film can be moved: nothing in it points at this computer's folders.
    outside: list[str] = []
    bpy.data.file_path_foreach(lambda block, path, about: outside.append(path) if str(project) in path else None)
    assert not outside


def test_starting_in_the_middle(reader: bpy.types.Context) -> None:
    press("lesson_go", chapter="acting")
    names = {o.name for o in bpy.context.scene.objects}
    assert {"Keeper Rig", "Car Rig", "Lid Rig", "Lantern", "Tower"} <= names
    assert bpy.context.scene.bt.tool == "animation" and project_here(bpy.context) is not None
    press("lesson_show")
    press("lesson_turn", by=1)
    press("lesson_close")
    assert not card(bpy.context).items
    press("lesson_resume")
    assert "The chest on the ground" in words_in(card(bpy.context))


def test_building_the_whole_film(reader: bpy.types.Context, tmp_path: Path) -> None:
    press("lesson_film")
    scene = bpy.context.scene
    assert sum(1 for m in scene.timeline_markers if m.camera) == 4 and scene.frame_end == 360
    assert not list((tmp_path / "home" / learn.FOLDER_NAME).rglob("*.blend"))


def test_show_me_is_one_undo_step(reader: bpy.types.Context) -> None:
    press("lesson_go", chapter="car")
    bpy.ops.ed.undo_push(message="Before")
    before_it = {o.name for o in bpy.data.objects}
    assert bpy.ops.bt.lesson_show("EXEC_DEFAULT", True) == {"FINISHED"}
    assert "Cabin" in bpy.data.objects
    bpy.ops.ed.undo()
    assert {o.name for o in bpy.data.objects} == before_it


def test_a_step_that_cannot_be_shown_says_what_to_do(reader: bpy.types.Context) -> None:
    learning.save_spot(home_folder(), Spot("car", 5, on=True))
    assert bpy.ops.bt.lesson_show() == {"CANCELLED"}


def test_a_damaged_place_starts_over(reader: bpy.types.Context) -> None:
    home_folder().mkdir(parents=True, exist_ok=True)
    (home_folder() / learning.SPOT_NAME).write_text('{"lesson": "x"}')
    assert learning.read_spot(home_folder()) == Spot()


def test_an_assistant_can_teach_too(reader: bpy.types.Context) -> None:
    answers = do({"do": "lesson_go", "chapter": "story"}, {"do": "lesson_show"}, {"do": "lesson_turn"})
    assert all(a["ok"] for a in answers), answers[-1]


def test_the_storyboard_that_comes_with_it() -> None:
    panels = json.loads((learning.DATA / "storyboard.json").read_text())
    assert [p["seconds"] for p in panels] == [4, 3, 4, 4]
