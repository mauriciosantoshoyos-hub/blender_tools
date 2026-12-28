"""The window's colors and sizes."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace

type Color = tuple[float, float, float, float]


def hexed(code: str, solid: float = 1.0) -> Color:
    """Return a color from its web code.

    Args:
        code: Six digits, such as "5AA9FF".
        solid: 0 for see-through, 1 for solid.
    """
    r, g, b = (int(code[i : i + 2], 16) / 255.0 for i in (0, 2, 4))
    return (r, g, b, solid)


def mix(a: Color, b: Color, share: float) -> Color:
    """Return a color between two others; `share` is how much of the second."""
    k = min(max(share, 0.0), 1.0)
    return (a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k, a[2] + (b[2] - a[2]) * k, a[3] + (b[3] - a[3]) * k)


def faded(color: Color, solid: float) -> Color:
    """Return a color with its solidity multiplied."""
    return (*color[:3], color[3] * solid)


@dataclass(frozen=True, slots=True)
class Theme:
    """Every color that isn't an accent. `ink` is for words, `onto` for words on top of an accent."""

    back: Color
    rail: Color
    card: Color
    control: Color
    hover: Color
    edge: Color
    ink: Color
    dim: Color
    onto: Color
    shade: Color
    light: bool = False


DARK = Theme(
    back=hexed("15161A"), rail=hexed("1A1C21"), card=hexed("1E2026"), control=hexed("2A2D35"), hover=hexed("393D48"), edge=hexed("FFFFFF", 0.07),
    ink=hexed("ECEEF3"), dim=hexed("8F96A6"), onto=hexed("121317"), shade=hexed("000000", 0.45),
)
LIGHT = Theme(
    back=hexed("F3F4F7"), rail=hexed("FBFBFD"), card=hexed("FFFFFF"), control=hexed("E9EBF0"), hover=hexed("DBDFE7"), edge=hexed("10131A", 0.09),
    ink=hexed("1B1E25"), dim=hexed("666D7D"), onto=hexed("FFFFFF"), shade=hexed("1B1E25", 0.16), light=True,
)

# Each stage has its own color, so it's clear at a glance where you are.
_ACCENTS: Mapping[str, tuple[str, str]] = {
    "plan": ("F5B942", "B87503"), "build": ("62AEFF", "1F6FD0"), "rig": ("B794FF", "7547D6"), "animate": ("45D6A5", "0B8A63"),
    "finish": ("FF8573", "CC4431"), "learn": ("FF9ECB", "BE3F80"),
}


def accent(stage: str, theme: Theme) -> Color:
    """Return a stage's color, darker on a light window so it stays readable."""
    bright, deep = _ACCENTS.get(stage, _ACCENTS["build"])
    return hexed(deep if theme.light else bright)


@dataclass(frozen=True, slots=True)
class Sizes:
    """Every measure of the window, in pixels."""

    text: float = 13.0
    small: float = 11.5
    title: float = 25.0
    control: float = 30.0
    main: float = 40.0
    icon: float = 17.0
    gap: float = 8.0
    tight: float = 3.0
    pad: float = 14.0
    round: float = 8.0
    line: float = 19.0
    tile: float = 116.0
    unit: float = 20.0


def scaled(sizes: Sizes, by: float) -> Sizes:
    """Return the sizes for a sharper screen or bigger letters."""
    return replace(sizes, **{name: getattr(sizes, name) * by for name in Sizes.__slots__})


STEPS = (0.8, 0.9, 1.0, 1.1, 1.25, 1.4, 1.6)


@dataclass(frozen=True, slots=True)
class Taste:
    """How someone likes their window."""

    light: bool = False
    size: float = 1.0


def resized(taste: Taste, by: int) -> Taste:
    """Return the taste with letters one step bigger or smaller."""
    nearest = min(range(len(STEPS)), key=lambda i: abs(STEPS[i] - taste.size))
    return replace(taste, size=STEPS[min(max(nearest + by, 0), len(STEPS) - 1)])
