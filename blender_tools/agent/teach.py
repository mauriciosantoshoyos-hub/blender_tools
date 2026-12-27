"""Do the tutorial's steps, for "Show me" and for starting in the middle."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from pathlib import Path

import bpy

from ..core.codec import Json
from ..core.lessons import Do, Lesson, filled
from ..core.result import Err, Ok, Problem, Result
from ..shell.learning import words
from ..shell.projects import Place
from ..ui.base import open_project
from . import run


def play(lessons: Iterable[Lesson], folder: Path, skip: frozenset[str] = frozenset()) -> Result[int]:
    """Do what some lessons ask for, in order.

    Args:
        lessons: The lessons.
        folder: Where to start a project when none is open.
        skip: Actions to leave out.

    Returns:
        How many steps were done, or the first problem.
    """
    count = 0
    for lesson in lessons:
        for step in lesson.show:
            if step["do"] in skip:
                continue
            done = _step(step, folder)
            if isinstance(done, Err):
                return Err(done.kind, f"{lesson.title}: {done.message}")
            count += 1
    return Ok(count)


def _step(step: Do, folder: Path) -> Result[str]:
    # The words mean something new after every step: opening a project, for example, changes where files go.
    ready = filled(step, words(_place(), folder))
    assert isinstance(ready, Mapping)
    things: Json = ready.get("things")
    if ready["do"] == "remove" and not things:
        return Ok("")
    answer = run.act(ready)
    return Ok("") if answer["ok"] else Err(Problem(str(answer["why"])), str(answer["message"]))


def _place() -> Place | None:
    found = open_project(bpy.context)
    return found.value if isinstance(found, Ok) else None
