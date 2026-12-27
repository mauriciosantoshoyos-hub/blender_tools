"""The tutorial, inside the panel: a page of chapters, and a card that stays with the reader in every tool."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import bpy
from bpy.props import EnumProperty, IntProperty
from bpy.types import Context, UILayout

from ..core.lessons import BY_KEY, CHAPTERS, FILM, VOICE, Spot, before, lesson_at, progress, turned
from ..core.result import Err, Ok, Result
from ..core.toolbox import TOOLS
from ..shell import learning
from .base import PRESETS, big, home_folder, library_folder, note, operator, paragraph, project_here
from .pictures import icon_for, session

FOLDER_NAME = "Light Delivery"


def _start_folder() -> Path:
    return Path.home() / FOLDER_NAME


def _go(context: Context, spot: Spot) -> Result[Spot]:
    """Move the reader, and open the tool the lesson is about."""
    saved = learning.save_spot(home_folder(), spot)
    if isinstance(saved, Ok) and spot.on:
        lesson = lesson_at(spot)
        context.scene.bt.tool = lesson.tool
        if VOICE in str(lesson.show):
            learning.voice_file(project_here(context))
    return saved


def _chapter(context: Context, op: Any) -> Result[str]:
    spot, chapter = learning.read_spot(home_folder()), BY_KEY[op.chapter]
    earlier = before(op.chapter)
    if earlier:
        # The assistant's side is built on these panels, so it can only be reached once everything is loaded.
        from ..agent.teach import play

        bpy.ops.wm.read_homefile(app_template="", use_empty=True, load_ui=False)
        done = play(earlier, _start_folder(), skip=frozenset({"project_save"}))
        if isinstance(done, Err):
            return done
    moved = _go(bpy.context, replace(spot, chapter=op.chapter, lesson=0, on=True))
    return moved if isinstance(moved, Err) else Ok(f"{chapter.title}. {'Everything before it is made' if earlier else 'Here we go'}")


def _film(context: Context, op: Any) -> Result[str]:
    from ..agent.teach import play

    bpy.ops.wm.read_homefile(app_template="", use_empty=True, load_ui=False)
    # Only the scene is wanted here, so nothing is written to disk.
    done = play((lesson for chapter in CHAPTERS for lesson in chapter.lessons), _start_folder(), skip=frozenset({"project_save", "bake", "ship"}))
    if isinstance(done, Err):
        return done
    bpy.context.scene.frame_set(1)
    # The reader's own place isn't in this file, so the card steps aside.
    learning.save_spot(home_folder(), replace(learning.read_spot(home_folder()), on=False))
    return Ok(f"{FILM} is ready. Press Space to play it")


def _turn(context: Context, op: Any) -> Result[str]:
    spot = turned(learning.read_spot(home_folder()), op.by)
    moved = _go(context, spot)
    if isinstance(moved, Err):
        return moved
    if not spot.on:
        context.scene.bt.tool = "learn"
        return Ok("That's the whole film. Well done!")
    return Ok("")


def _show(context: Context, op: Any) -> Result[str]:
    from ..agent.teach import play

    lesson = lesson_at(learning.read_spot(home_folder()))
    done = play((lesson,), _start_folder())
    session().fresh = False
    if isinstance(done, Err):
        return Err(done.kind, f"{done.message}. Pick this chapter in Learn to start it fresh")
    return Ok(f"Done: {lesson.title}")


def _close(context: Context, op: Any) -> Result[str]:
    saved = learning.save_spot(home_folder(), replace(learning.read_spot(home_folder()), on=False))
    return saved if isinstance(saved, Err) else Ok("Your place is kept. The question mark brings it back")


def _resume(context: Context, op: Any) -> Result[str]:
    spot = learning.read_spot(home_folder())
    moved = _go(context, replace(spot, chapter=spot.chapter or CHAPTERS[0].key, on=True))
    return moved if isinstance(moved, Err) else Ok("")


def draw_card(layout: UILayout, context: Context, tool: str) -> None:
    """Draw the lesson the reader is on, whichever tool is open. Nothing when the tutorial isn't running.

    Args:
        layout: Where to draw.
        context: The current context.
        tool: The tool that's open.
    """
    spot = learning.read_spot(home_folder())
    if not spot.on:
        return
    lesson, chapter, (at, total) = lesson_at(spot), BY_KEY.get(spot.chapter, CHAPTERS[0]), progress(spot)
    place = project_here(context)
    kinds = {e.kind.value for e in session().entries(library_folder(context))} if lesson.done.startswith("kept:") else set()
    done = bool(lesson.done) and learning.is_done(context, lesson.done, place, kinds)
    card = layout.box()
    head = card.row(align=True)
    small = head.row()
    small.active = False
    small.label(text=f"{CHAPTERS.index(chapter) + 1}. {chapter.title}")
    head.operator("bt.lesson_close", text="", icon="X", emboss=False)
    bar = card.row()
    bar.scale_y = 0.35
    bar.progress(factor=at / total, text="")
    card.label(text=lesson.title, icon="CHECKMARK" if done else "RADIOBUT_OFF")
    paragraph(card, lesson.text)
    if tool != lesson.tool:
        card.operator("bt.tool", text=f"Go to {TOOLS[lesson.tool].label}", icon=TOOLS[lesson.tool].icon).tool = lesson.tool
    row = card.row(align=True)
    row.scale_y = 1.3
    back = row.row(align=True)
    back.enabled = at > 0
    back.operator("bt.lesson_turn", text="", icon="TRIA_LEFT").by = -1
    show = row.row(align=True)
    show.enabled = bool(lesson.show)
    show.operator("bt.lesson_show", text="Show me", icon="PLAY")
    row.operator("bt.lesson_turn", text="Next" if at + 1 < total else "Finish", icon="TRIA_RIGHT", depress=done or not lesson.done).by = 1


def draw_learn(layout: UILayout, context: Context) -> None:
    """Draw the page with every chapter."""
    spot = learning.read_spot(home_folder())
    note(layout, f"Make {FILM}, a 15-second film, with every tool here. Each step tells you what to press, or does it for you", "HELP")
    if spot.on or spot.chapter:
        at, total = progress(spot)
        big(layout).operator("bt.lesson_resume", text=f"Continue, step {at + 1} of {total}", icon="PLAY")
    else:
        big(layout).operator("bt.lesson_resume", text="Start" if not spot.finished else "Start again", icon="PLAY")
    region = context.region
    scale = (context.preferences.system.ui_scale if context.preferences else 0.0) or 1.0
    columns = max(2, min(4, int((region.width if region else 300) / (110 * scale))))
    grid = layout.grid_flow(row_major=True, columns=columns, even_columns=True, even_rows=True, align=False)
    for number, chapter in enumerate(CHAPTERS, 1):
        cell = grid.column(align=True)
        picture = icon_for(PRESETS / "lessons" / f"{chapter.key}.png")
        if picture:
            cell.template_icon(icon_value=picture, scale=5.0)
        finished = chapter.key in spot.finished
        cell.operator("bt.lesson_go", text=f"{number}. {chapter.key.capitalize()}", icon="CHECKMARK" if finished else "NONE", depress=spot.on and chapter.key == spot.chapter).chapter = chapter.key
    note(layout, "A chapter opens in a new file, with everything before it already made", "FILE_NEW")
    layout.operator("bt.lesson_film", text="Build the finished film", icon="FILE_MOVIE")


_HIDDEN = {"HIDDEN"}

OPERATORS = (
    operator("lesson_go", "Start chapter", "Start this chapter in a new file, with everything before it already made", _chapter,
             {"chapter": EnumProperty(items=[(c.key, c.title, c.about) for c in CHAPTERS], options=_HIDDEN)}, undo=False,
             confirm="Every chapter but the first opens in a new file. Anything you haven't saved is lost."),
    operator("lesson_film", "Build the film", "Make the whole film in a new file, to play and take apart", _film, undo=False,
             confirm="This opens a new file. Anything you haven't saved is lost."),
    operator("lesson_resume", "Continue", "Go on where you stopped, in the file that's open", _resume, undo=False),
    operator("lesson_turn", "Next step", "Go to the next step, or back to the one before", _turn, {"by": IntProperty(options=_HIDDEN, default=1)}, undo=False),
    operator("lesson_show", "Show me", "Do this step for me. Undo takes it back", _show),
    operator("lesson_close", "Close the tutorial", "Put the tutorial away. Your place is kept", _close, undo=False),
)
DRAWS = {"learn": draw_learn}
