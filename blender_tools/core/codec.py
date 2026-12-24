"""Turn frozen dataclasses into plain JSON data and back, checking every value.

Every saved file goes through here, so a damaged or hand-edited file gives a
clear message that names the bad field.
"""

from __future__ import annotations

import dataclasses
import math
import types
from collections.abc import Mapping, Sequence
from enum import StrEnum
from typing import Any, TypeAliasType, Union, cast, get_args, get_origin, get_type_hints

from .result import Err, Ok, Problem, Result

type Json = bool | int | float | str | Sequence[Json] | Mapping[str, Json] | None

DECIMALS = 6


class _BadValue(Exception):
    """Internal signal for a value that doesn't fit; never leaves this module."""


def encode(value: object) -> Json:
    """Return JSON-ready data for a value made of dataclasses, tuples and mappings.

    Args:
        value: The value to convert. Floats are rounded so files stay small
            and saving the same thing twice gives the same text.

    Returns:
        Plain data that `json.dumps` accepts.
    """
    if isinstance(value, StrEnum):
        return value.value
    if value is None or isinstance(value, bool | int | str):
        return value
    if isinstance(value, float):
        return round(value, DECIMALS) + 0.0
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {f.name: encode(getattr(value, f.name)) for f in dataclasses.fields(value)}
    if isinstance(value, Mapping):
        return {str(key): encode(item) for key, item in value.items()}
    if isinstance(value, Sequence):
        return [encode(item) for item in value]
    raise TypeError(f"Cannot save a {type(value).__name__}")


def decode[T](target: type[T], data: Json) -> Result[T]:
    """Rebuild a typed value from JSON data.

    Args:
        target: The dataclass the data should describe.
        data: What `json.loads` returned.

    Returns:
        The typed value. An `INVALID_FILE` error names the first field that is
        missing or has the wrong type.
    """
    try:
        return Ok(cast(T, _read(target, data, "data")))
    except _BadValue as error:
        return Err(Problem.INVALID_FILE, str(error))


# `Any` is needed for type hints, which have no common static type.
def _read(hint: Any, data: Json, path: str) -> object:
    if isinstance(hint, TypeAliasType):
        return _read(hint.__value__, data, path)
    origin = get_origin(hint)
    if origin is tuple:
        return _read_tuple(get_args(hint), data, path)
    if origin in (Union, types.UnionType):
        return _read_optional(get_args(hint), data, path)
    if origin is not None and issubclass(origin, Mapping):
        return _read_mapping(get_args(hint), data, path)
    if dataclasses.is_dataclass(hint):
        return _read_dataclass(cast(type, hint), data, path)
    return _read_scalar(hint, data, path)


def _read_tuple(args: tuple[Any, ...], data: Json, path: str) -> tuple[object, ...]:
    if isinstance(data, str) or not isinstance(data, Sequence):
        raise _BadValue(f"{path} should be a list")
    if len(args) == 2 and args[1] is Ellipsis:
        return tuple(_read(args[0], item, f"{path}[{i}]") for i, item in enumerate(data))
    if len(args) != len(data):
        raise _BadValue(f"{path} should have {len(args)} values, not {len(data)}")
    pairs = zip(args, data, strict=True)
    return tuple(_read(arg, item, f"{path}[{i}]") for i, (arg, item) in enumerate(pairs))


def _read_optional(args: tuple[Any, ...], data: Json, path: str) -> object:
    if data is None and type(None) in args:
        return None
    inner = next(arg for arg in args if arg is not type(None))
    return _read(inner, data, path)


def _read_mapping(args: tuple[Any, ...], data: Json, path: str) -> dict[object, object]:
    if not isinstance(data, Mapping):
        raise _BadValue(f"{path} should be a set of named values")
    return {_read(args[0], key, path): _read(args[1], item, f"{path}.{key}") for key, item in data.items()}


def _read_dataclass(target: type, data: Json, path: str) -> object:
    if not isinstance(data, Mapping):
        raise _BadValue(f"{path} should be a set of named values")
    hints = get_type_hints(target)
    values: dict[str, object] = {}
    for field in dataclasses.fields(target):
        if field.name in data:
            values[field.name] = _read(hints[field.name], data[field.name], f"{path}.{field.name}")
        elif field.default is dataclasses.MISSING and field.default_factory is dataclasses.MISSING:
            raise _BadValue(f"{path}.{field.name} is missing")
    return target(**values)


def _read_scalar(hint: Any, data: Json, path: str) -> object:
    if isinstance(hint, type) and issubclass(hint, StrEnum):
        if data in {member.value for member in hint}:
            return hint(data)
        raise _BadValue(f"{path} has an unknown value: {data!r}")
    if hint is float and isinstance(data, int | float) and not isinstance(data, bool):
        if math.isfinite(data):
            return float(data)
    elif (hint is int and isinstance(data, int) and not isinstance(data, bool)) or (hint in (str, bool) and isinstance(data, hint)):
        return data
    raise _BadValue(f"{path} should be a {getattr(hint, '__name__', hint)}")
