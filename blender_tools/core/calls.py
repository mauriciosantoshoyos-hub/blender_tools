"""What an assistant can ask for, described as data and checked before anything runs."""

from __future__ import annotations

import dataclasses
import types
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from difflib import get_close_matches
from enum import StrEnum
from typing import Any, TypeAliasType, Union, get_args, get_origin, get_type_hints

from .codec import Json
from .result import Err, Ok, Problem, Result


class Form(StrEnum):
    """What kind of value something takes. The values are the names JSON Schema uses."""

    TEXT = "string"
    NUMBER = "number"
    WHOLE = "integer"
    SWITCH = "boolean"
    LIST = "array"
    DATA = "object"


@dataclass(frozen=True, slots=True)
class Arg:
    """One thing an action can be told.

    `usual` is used when it's left out, unless it's `needed`. `choices` is empty
    when anything goes. `low` and `high` only matter for numbers.
    """

    name: str
    form: Form
    tip: str = ""
    usual: Json = None
    needed: bool = False
    choices: tuple[str, ...] = ()
    low: float | None = None
    high: float | None = None


@dataclass(frozen=True, slots=True)
class Action:
    """One thing that can be done: its name, the tool it belongs to, and what it takes."""

    name: str
    tool: str
    tip: str
    args: tuple[Arg, ...] = ()
    changes: bool = True


@dataclass(frozen=True, slots=True)
class Step:
    """One request: an action, what it's done to, and with which settings.

    `select` is None when the selection should stay as the last step left it.
    `active` is the last thing in `select`, which some actions treat as the main one.
    """

    do: str
    args: Mapping[str, Json]
    select: tuple[str, ...] | None = None
    frame: int | None = None
    settings: Mapping[str, Json] = dataclasses.field(default_factory=dict)


RESERVED = ("do", "select", "frame", "set")


def _guess(word: str, known: Sequence[str]) -> str:
    close = get_close_matches(word, known, n=1, cutoff=0.5)
    return f"; did you mean {close[0]}" if close else ""


def read_step(data: Json) -> Result[Step]:
    """Turn one request into a step.

    Args:
        data: A mapping with `do`, and optionally `select`, `frame` and `set`.
            Everything else in it is for the action.
    """
    if not isinstance(data, Mapping) or not isinstance(data.get("do"), str):
        return Err(Problem.INVALID_INPUT, 'Each step needs a "do" with the name of an action')
    select, frame, settings = data.get("select"), data.get("frame"), data.get("set", {})
    names = (select,) if isinstance(select, str) else select
    if names is not None and (not isinstance(names, Sequence) or not all(isinstance(n, str) for n in names)):
        return Err(Problem.INVALID_INPUT, "select should be a name or a list of names")
    if frame is not None and (not isinstance(frame, int) or isinstance(frame, bool)):
        return Err(Problem.INVALID_INPUT, "frame should be a whole number")
    if not isinstance(settings, Mapping):
        return Err(Problem.INVALID_INPUT, "set should be a set of named settings")
    chosen = None if names is None else tuple(str(n) for n in names)
    return Ok(Step(str(data["do"]), {k: v for k, v in data.items() if k not in RESERVED}, chosen, frame, settings))


def find_action(name: str, actions: Mapping[str, Action]) -> Result[Action]:
    """Look an action up, suggesting the closest one when it doesn't exist."""
    found = actions.get(name)
    return Ok(found) if found else Err(Problem.NOT_FOUND, f"There's no action called {name}{_guess(name, tuple(actions))}")


def _fits(form: Form, value: Json) -> bool:
    if form is Form.SWITCH:
        return isinstance(value, bool)
    if isinstance(value, bool) or value is None:
        return False
    if form is Form.WHOLE:
        return isinstance(value, int) or (isinstance(value, float) and value.is_integer())
    if form is Form.NUMBER:
        return isinstance(value, int | float)
    if form is Form.TEXT:
        return isinstance(value, str)
    if form is Form.LIST:
        return isinstance(value, Sequence) and not isinstance(value, str)
    return isinstance(value, Mapping)


_FORM_WORDS = {
    Form.TEXT: "text", Form.NUMBER: "a number", Form.WHOLE: "a whole number",
    Form.SWITCH: "true or false", Form.LIST: "a list", Form.DATA: "a set of named values",
}


def check_value(arg: Arg, value: Json) -> Result[Json]:
    """Check one value, returning it ready to use."""
    if not _fits(arg.form, value):
        return Err(Problem.INVALID_INPUT, f"{arg.name} should be {_FORM_WORDS[arg.form]}")
    if arg.choices and value not in arg.choices:
        return Err(Problem.INVALID_INPUT, f"{arg.name} can't be {value!r}{_guess(str(value), arg.choices)}. It can be: {', '.join(arg.choices)}")
    if isinstance(value, int | float) and not isinstance(value, bool):
        if (arg.low is not None and value < arg.low) or (arg.high is not None and value > arg.high):
            return Err(Problem.INVALID_INPUT, f"{arg.name} should be between {_plain(arg.low)} and {_plain(arg.high)}")
        return Ok(int(value) if arg.form is Form.WHOLE else float(value))
    return Ok(value)


def _plain(limit: float | None) -> str:
    return "anything" if limit is None else f"{limit:g}"


def check_args(owner: str, args: Sequence[Arg], given: Mapping[str, Json], fill: bool = True) -> Result[Mapping[str, Json]]:
    """Check everything an action was told, and fill in what was left out.

    Args:
        owner: What the values are for, used in messages.
        args: What it takes.
        given: What it was told.
        fill: Whether to add the usual value of everything left out.
    """
    known = {arg.name: arg for arg in args}
    for name in given:
        if name not in known:
            takes = f". It takes: {', '.join(known)}" if known else ". It takes nothing"
            return Err(Problem.INVALID_INPUT, f"{owner} doesn't take {name}{_guess(name, tuple(known))}{takes}")
    ready: dict[str, Json] = {}
    for arg in args:
        if arg.name in given:
            checked = check_value(arg, given[arg.name])
            if isinstance(checked, Err):
                return checked
            ready[arg.name] = checked.value
        elif arg.needed and fill:
            options = f": {', '.join(arg.choices)}" if arg.choices else ""
            return Err(Problem.INVALID_INPUT, f"{owner} needs {arg.name}{options}")
        elif fill:
            ready[arg.name] = arg.usual
    return Ok(ready)


def describe_arg(arg: Arg) -> dict[str, Json]:
    """Return an argument as JSON Schema."""
    body: dict[str, Json] = {"type": arg.form.value}
    if arg.tip:
        body["description"] = arg.tip
    if arg.choices:
        body["enum"] = list(arg.choices)
    if arg.low is not None:
        body["minimum"] = arg.low
    if arg.high is not None:
        body["maximum"] = arg.high
    if not arg.needed and arg.usual not in (None, ""):
        body["default"] = arg.usual
    return body


def describe_action(action: Action) -> dict[str, Json]:
    """Return an action as data an assistant can read."""
    body: dict[str, Json] = {"do": action.name, "tool": action.tool, "tip": action.tip}
    if action.args:
        body["args"] = {arg.name: describe_arg(arg) for arg in action.args}
        body["needs"] = [arg.name for arg in action.args if arg.needed]
    return body


def index(actions: Mapping[str, Action]) -> dict[str, dict[str, str]]:
    """Return a short list of everything: each tool, its actions, and what they do."""
    tools: dict[str, dict[str, str]] = {}
    for action in actions.values():
        needs = ", ".join(arg.name if arg.needed else f"{arg.name}?" for arg in action.args)
        tools.setdefault(action.tool, {})[action.name] = f"{action.tip}. ({needs})" if needs else f"{action.tip}."
    return tools


# `Any` is needed for type hints, which have no common static type.
def outline(hint: Any) -> Json:
    """Return what a saved thing looks like, as an example with a word for each kind of value.

    Args:
        hint: The dataclass it's stored as, or any type inside one.
    """
    if isinstance(hint, TypeAliasType):
        return outline(hint.__value__)
    origin, args = get_origin(hint), get_args(hint)
    if origin is tuple:
        return [outline(args[0]), "..."] if len(args) == 2 and args[1] is Ellipsis else [outline(a) for a in args]
    if origin in (Union, types.UnionType):
        return outline(next(a for a in args if a is not type(None)))
    if origin is not None:
        return {str(outline(args[0])): outline(args[1])}
    if dataclasses.is_dataclass(hint):
        hints = get_type_hints(hint)
        return {f.name + ("" if _is_needed(f) else "?"): outline(hints[f.name]) for f in dataclasses.fields(hint)}
    if isinstance(hint, type) and issubclass(hint, StrEnum):
        return " | ".join(member.value for member in hint)
    return {float: "number", int: "whole number", str: "text", bool: "true or false"}.get(hint, "anything")


def _is_needed(field: dataclasses.Field[Any]) -> bool:
    return field.default is dataclasses.MISSING and field.default_factory is dataclasses.MISSING
