"""Run what an assistant asks for, one step at a time, and say what happened."""

from __future__ import annotations

import traceback
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from typing import Any

import bpy
from bpy.types import Context

from ..core.calls import Action, Step, check_args, describe_action, describe_arg, find_action, index, read_step
from ..core.codec import Json
from ..core.result import Err, Ok, Problem, Result
from ..shell.arranging import select_ends
from ..ui.base import Button, redraw
from . import actions, history
from .hands import Reply

# These replace the open file or walk through its history, so they don't add a step of their own.
_OWN_HISTORY = frozenset({"new", "open", "undo", "redo", "save_file"})

HOW = (
    'Each step is {"do": action, ...its arguments}. Any step can also have "select" (names; the last one is the main one), '
    '"frame" (go there first) and "set" (panel settings). Steps share the scene, and what a step makes is selected for the next one. '
    "Things stand on z = 0, face -y, and are measured in meters. Turns are in degrees. Take a picture to check your work."
)


def describe(name: str = "") -> dict[str, Json]:
    """Say what can be done.

    Args:
        name: A tool or an action to hear everything about. Leave it out for a
            short list of everything.
    """
    known = actions.actions()
    # Some tools share their name with one of their actions; the tool's answer has both.
    of_tool = [describe_action(a) for a in known.values() if a.tool == name]
    if of_tool:
        return {"tool": name, "actions": of_tool}  # type: ignore[dict-item]
    if name in known:
        return describe_action(known[name])
    if name:
        missing = find_action(name, known)
        return {"error": missing.message} if isinstance(missing, Err) else {}
    return {"how": HOW, "tools": index(known), "settings": {arg.name: describe_arg(arg) for arg in actions.panel_settings()}}


def do(*steps: Mapping[str, Json], keep_going: bool = False) -> list[dict[str, Json]]:
    """Run some steps in order, each as one undo step.

    Args:
        steps: The requests. `describe` says what they look like.
        keep_going: Carry on after a step that couldn't be done.

    Returns:
        One answer for each step that ran. `ok` says whether it worked. When it
        didn't, `why` and `message` say what was wrong and nothing was changed.
    """
    answers = []
    for given in steps:
        answer = _run(given)
        answers.append(answer)
        if not answer["ok"] and not keep_going:
            break
    return answers


def _failed(name: str, problem: Err) -> dict[str, Json]:
    return {"do": name, "ok": False, "why": problem.kind.value, "message": problem.message}


def act(step: Mapping[str, Json]) -> dict[str, Json]:
    """Run one step as part of something bigger, without an undo step of its own.

    Args:
        step: The request, as `do` takes it.
    """
    return _run(step, alone=False)


def _run(given: Json, alone: bool = True) -> dict[str, Json]:
    step = read_step(given)
    if isinstance(step, Err):
        return _failed("", step)
    known = actions.actions()
    action = find_action(step.value.do, known)
    if isinstance(action, Err):
        return _failed(step.value.do, action)
    ready = _check(action.value, step.value)
    if isinstance(ready, Err):
        return _failed(step.value.do, ready)
    with _window() as context:
        return _perform(context, action.value, step.value, ready.value, alone)


def _check(action: Action, step: Step) -> Result[tuple[Mapping[str, Json], Mapping[str, Json]]]:
    args = check_args(action.name, action.args, step.args)
    chosen = check_args("set", actions.panel_settings(), step.settings, fill=False)
    if isinstance(args, Err):
        return args
    return chosen if isinstance(chosen, Err) else Ok((args.value, chosen.value))


def _perform(context: Context, action: Action, step: Step, ready: tuple[Mapping[str, Json], Mapping[str, Json]], alone: bool) -> dict[str, Json]:
    before = _tops()
    # Selecting things or going to another frame is a change too, as it is for a person.
    kept = alone and action.name not in _OWN_HISTORY and (action.changes or step.select is not None or step.frame is not None or bool(ready[1]))
    if kept:
        history.before()
    try:
        done = _prepare(context, step, ready[1])
        if isinstance(done, Ok):
            done = actions.runner(action.name)(context, actions.told(ready[0]))
            if isinstance(done, Ok) and action.name == "queue_start":
                _finish_queue()
    except Exception as error:
        traceback.print_exc()
        if kept:
            history.discard()
        return _failed(action.name, Err(Problem.UNAVAILABLE, f"Something went wrong inside {action.name}, and it was undone: {type(error).__name__}: {error}"))
    if isinstance(done, Err):
        if kept:
            history.discard()
        return _failed(action.name, done)
    if kept:
        history.after(_label(action.name))
    context = bpy.context
    redraw(context)
    return _answer(action, done.value, before, before if action.name in _OWN_HISTORY else _tops())


def _label(name: str) -> str:
    button: Button | None = actions.buttons().get(name)
    return button.label if button else name.replace("_", " ").capitalize()


def _prepare(context: Context, step: Step, chosen: Mapping[str, Json]) -> Result[str]:
    if step.frame is not None:
        context.scene.frame_set(step.frame)
    if step.select is not None:
        picked = select_ends(context, step.select)
        if isinstance(picked, Err):
            return picked
    for name, value in chosen.items():
        setattr(context.scene.bt, name, value)
    return Ok("")


def _tops() -> tuple[str, ...]:
    """Return the names worth telling: not the parts of things, nor the shapes that rig controls are drawn with."""
    return tuple(o.name for o in bpy.data.objects if o.parent is None and not o.name.startswith("BT_"))


def _answer(action: Action, value: object, before: Sequence[str], after: Sequence[str]) -> dict[str, Json]:
    reply = value if isinstance(value, Reply) else Reply(str(value or ""))
    body: dict[str, Json] = {"do": action.name, "ok": True}
    if reply.said:
        body["said"] = reply.said
    if reply.data is not None:
        body["data"] = reply.data
    made = [name for name in after if name not in before]
    if made:
        body["made"] = made
    gone = [name for name in before if name not in after]
    if gone:
        body["gone"] = gone
    if reply.pictures:
        body["pictures"] = list(reply.pictures)
    return body


def _finish_queue() -> None:
    """Without a window nothing keeps the render queue going, so wait for it here."""
    if not bpy.app.background:
        return
    import time

    from ..ui.finish import watch_queue

    while watch_queue() is not None:
        time.sleep(0.2)


@contextmanager
def _window() -> Iterator[Any]:
    """Work as if the mouse was over the 3D view, since a request can arrive with no window around it."""
    windows = bpy.context.window_manager.windows if not bpy.app.background else ()
    window = bpy.context.window or next(iter(windows), None)
    if window is None:
        yield bpy.context
        return
    area = next((a for a in window.screen.areas if a.type == "VIEW_3D"), None)
    region = next((r for r in area.regions if r.type == "WINDOW"), None) if area else None
    around = {"window": window} | ({"area": area, "region": region} if area and region else {})
    with bpy.context.temp_override(**around):
        yield bpy.context
