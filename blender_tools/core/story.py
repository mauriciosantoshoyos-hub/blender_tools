"""Storyboards: panels with a length and a note, laid out along the timeline."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from itertools import accumulate

from .result import Err, Ok, Problem, Result


@dataclass(frozen=True, slots=True)
class Stroke:
    """One drawn line: its points across the page, their thickness, and its tone."""

    points: tuple[tuple[float, float], ...]
    widths: tuple[float, ...]
    tone: str
    filled: bool = False


@dataclass(frozen=True, slots=True)
class Panel:
    """One drawing in the storyboard. `shot` is a camera shot to use for the real thing."""

    name: str
    seconds: float
    note: str = ""
    shot: str = "medium"
    strokes: tuple[Stroke, ...] = ()


@dataclass(frozen=True, slots=True)
class Storyboard:
    """Every panel, in order."""

    panels: tuple[Panel, ...]


# Just enough to sketch with. Colors are linear, darkest first, plus one accent.
TONES: Mapping[str, tuple[str, tuple[float, float, float]]] = {
    "ink": ("Ink", (0.012, 0.012, 0.016)),
    "shade": ("Shade", (0.19, 0.20, 0.22)),
    "light": ("Light", (0.60, 0.61, 0.63)),
    "accent": ("Accent", (0.80, 0.06, 0.03)),
}
SHORTEST = 0.1


def starts(seconds: Sequence[float], fps: float) -> tuple[int, ...]:
    """Return the frame each panel starts on, then the frame after the last one.

    Args:
        seconds: How long each panel lasts.
        fps: Frames per second.
    """
    frames = [max(1, round(max(s, SHORTEST) * fps)) for s in seconds]
    return tuple(accumulate(frames, initial=1))


def panel_at(frame: int, begins: Sequence[int]) -> int:
    """Return which panel is showing on a frame."""
    return max(0, sum(1 for start in begins[:-1] if start <= frame) - 1)


def next_name(names: Sequence[str]) -> str:
    """Return a name for a new shot, numbered in tens to leave room between shots."""
    numbers = [int(name[2:5]) for name in names if name[:2].lower() == "sh" and name[2:5].isdigit()]
    return f"sh{(max(numbers, default=0) // 10 + 1) * 10:03d}"


def moved(board: Storyboard, index: int, by: int) -> Storyboard:
    """Return the storyboard with one panel moved earlier or later."""
    panels = list(board.panels)
    target = min(max(index + by, 0), len(panels) - 1)
    panels.insert(target, panels.pop(index))
    return replace(board, panels=tuple(panels))


def without(board: Storyboard, index: int) -> Result[Storyboard]:
    """Return the storyboard without one panel. The last one can't be removed."""
    if len(board.panels) < 2:
        return Err(Problem.INVALID_INPUT, "A storyboard needs at least one panel")
    return Ok(replace(board, panels=board.panels[:index] + board.panels[index + 1 :]))


def inserted(board: Storyboard, index: int, panel: Panel) -> Storyboard:
    """Return the storyboard with a panel added at a position."""
    return replace(board, panels=(*board.panels[:index], panel, *board.panels[index:]))


def total_seconds(board: Storyboard) -> float:
    """Return how long the whole storyboard lasts."""
    return sum(max(panel.seconds, SHORTEST) for panel in board.panels)
