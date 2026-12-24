"""Finishing looks for renders, as plain slider values."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

from .lights import Color


@dataclass(frozen=True, slots=True)
class LookDial:
    """A slider on the finishing stage: what it does, its rest value and range."""

    name: str
    rest: float
    low: float
    high: float
    tip: str


LOOK_DIALS: tuple[LookDial, ...] = (
    LookDial("Exposure", 0.0, -5.0, 5.0, "Brighter or darker"),
    LookDial("Contrast", 0.0, -1.0, 1.0, "Push light and dark apart"),
    LookDial("Saturation", 1.0, 0.0, 2.0, "How colorful it is"),
    LookDial("Warmth", 0.0, -1.0, 1.0, "Toward orange, or toward blue below zero"),
    LookDial("Tint strength", 0.0, 0.0, 1.0, "How much the shadow and highlight colors show"),
    LookDial("Glow", 0.0, 0.0, 1.0, "Bright areas bleed light"),
    LookDial("Sharpen", 0.0, 0.0, 1.0, "Crisper detail"),
    LookDial("Vignette", 0.0, 0.0, 1.0, "Darker corners"),
    LookDial("Grain", 0.0, 0.0, 1.0, "Film grain"),
    LookDial("Fringe", 0.0, 0.0, 1.0, "Color fringes toward the edges, like an old lens"),
)
NEUTRAL: Color = (0.5, 0.5, 0.5)


@dataclass(frozen=True, slots=True)
class Look:
    """A finishing look. `dials` only lists sliders that aren't at rest."""

    label: str
    dials: Mapping[str, float] = field(default_factory=dict)
    shadows: Color = NEUTRAL
    highlights: Color = NEUTRAL


LOOKS: Mapping[str, Look] = {
    "clean": Look("Clean"),
    "cinematic": Look("Cinematic", {"Contrast": 0.18, "Saturation": 0.92, "Tint strength": 0.55, "Vignette": 0.35, "Glow": 0.12, "Grain": 0.12}, (0.20, 0.42, 0.52), (0.82, 0.55, 0.32)),
    "punchy": Look("Punchy", {"Contrast": 0.26, "Saturation": 1.28, "Sharpen": 0.25, "Exposure": 0.1}),
    "dreamy": Look("Dreamy", {"Contrast": -0.12, "Glow": 0.6, "Warmth": 0.2, "Saturation": 0.95, "Tint strength": 0.3, "Exposure": 0.15}, (0.58, 0.45, 0.62), (0.75, 0.62, 0.55)),
    "noir": Look("Noir", {"Saturation": 0.0, "Contrast": 0.42, "Vignette": 0.6, "Grain": 0.35}),
    "vintage": Look("Vintage", {"Contrast": -0.08, "Saturation": 0.72, "Warmth": 0.35, "Tint strength": 0.45, "Vignette": 0.45, "Grain": 0.4, "Fringe": 0.25}, (0.42, 0.40, 0.55), (0.80, 0.66, 0.40)),
    "cold": Look("Cold", {"Warmth": -0.45, "Saturation": 0.8, "Contrast": 0.12, "Vignette": 0.25}),
    "golden": Look("Golden hour", {"Warmth": 0.5, "Glow": 0.28, "Saturation": 1.1, "Vignette": 0.2}),
    "neon": Look("Neon night", {"Contrast": 0.22, "Saturation": 1.3, "Glow": 0.55, "Tint strength": 0.4, "Fringe": 0.35, "Vignette": 0.4}, (0.32, 0.25, 0.68), (0.80, 0.35, 0.65)),
    "bleach": Look("Bleach bypass", {"Contrast": 0.36, "Saturation": 0.45, "Sharpen": 0.2, "Grain": 0.22}),
}


def dial_value(look: Look, name: str) -> float:
    """Return a slider's value in a look, at rest when the look doesn't set it."""
    rest = next(dial.rest for dial in LOOK_DIALS if dial.name == name)
    return look.dials.get(name, rest)
