"""One undo per step, with or without a window.

In a window Blender keeps the history of what the person does. Without one it
keeps nothing, so changes a script made between steps would be lost by going
back. There, the state before each step is kept too, and going back skips it.
"""

from __future__ import annotations

import bpy

from ..core.result import Err, Ok, Problem, Result
from ..ui.pictures import session


def before() -> None:
    """Keep the state before a step, where Blender wouldn't."""
    if bpy.app.background:
        bpy.ops.ed.undo_push(message="Before")
        session().marks.append(False)


def after(label: str) -> None:
    """Make a step out of what changed."""
    bpy.ops.ed.undo_push(message=label)
    session().marks.append(True)
    session().undone.clear()


def discard() -> None:
    """Take back a step that didn't work out."""
    bpy.ops.ed.undo_push(message="Didn't work")
    bpy.ops.ed.undo()


def forget() -> None:
    """Start over, because another file was opened."""
    session().marks.clear()
    session().undone.clear()


def undo() -> Result[str]:
    """Take back the last step."""
    marks, count = session().marks, 1
    if bpy.app.background:
        if True not in marks:
            return Err(Problem.UNAVAILABLE, "There's nothing to undo")
        while not marks.pop():
            count += 1
        session().undone.append(count)
    elif not bpy.ops.ed.undo.poll():
        return Err(Problem.UNAVAILABLE, "There's nothing to undo")
    for _ in range(count):
        bpy.ops.ed.undo()
    return Ok("Undone")


def redo() -> Result[str]:
    """Do an undone step again."""
    count = 1
    if bpy.app.background:
        if not session().undone:
            return Err(Problem.UNAVAILABLE, "There's nothing to redo")
        count = session().undone.pop()
        session().marks.extend([*[False] * (count - 1), True])
    elif not bpy.ops.ed.redo.poll():
        return Err(Problem.UNAVAILABLE, "There's nothing to redo")
    for _ in range(count):
        bpy.ops.ed.redo()
    return Ok("Done again")
