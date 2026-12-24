"""Typed results, so expected failures are values and not exceptions."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class Problem(StrEnum):
    """Machine-readable reason for an expected failure."""

    INVALID_FILE = "invalid_file"
    WRONG_KIND = "wrong_kind"
    NOT_FOUND = "not_found"
    WRONG_SELECTION = "wrong_selection"
    INVALID_INPUT = "invalid_input"
    UNAVAILABLE = "unavailable"


@dataclass(frozen=True, slots=True)
class Ok[T]:
    """A success, holding the value that was asked for."""

    value: T


@dataclass(frozen=True, slots=True)
class Err:
    """An expected failure: why it happened, and a sentence to show the user."""

    kind: Problem
    message: str


type Result[T] = Ok[T] | Err
