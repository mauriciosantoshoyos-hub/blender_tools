"""Effects as presets with a few sliders each."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from enum import StrEnum

from .lights import Color


class Engine(StrEnum):
    """Which part of Blender runs an effect."""

    GAS = "gas"
    LIQUID = "liquid"
    PARTICLES = "particles"
    SHATTER = "shatter"
    CLOTH = "cloth"
    SOFT = "soft"
    RIGID = "rigid"


@dataclass(frozen=True, slots=True)
class Effect:
    """An effect.

    `amount`, `speed`, `size` and `life` are the four sliders. What they do
    depends on the engine: for particles they are the count in hundreds,
    meters per second, size in centimeters, and seconds on screen.
    """

    label: str
    engine: Engine
    amount: float = 1.0
    speed: float = 1.0
    size: float = 1.0
    life: float = 2.0
    gravity: float = 1.0
    color: Color = (1.0, 1.0, 1.0)
    glow: float = 0.0
    falls: bool = False
    burst: bool = False
    fire: float = 0.0
    smoke: float = 0.0


EFFECTS: Mapping[str, Effect] = {
    "fire": Effect("Fire", Engine.GAS, fire=1.0, smoke=0.25, glow=6.0, color=(1.0, 0.35, 0.06)),
    "smoke": Effect("Smoke", Engine.GAS, smoke=1.0, color=(0.35, 0.35, 0.37)),
    "explosion": Effect("Explosion", Engine.GAS, speed=4.0, fire=1.6, smoke=1.0, burst=True, glow=12.0, color=(1.0, 0.42, 0.10)),
    "water": Effect("Water", Engine.LIQUID, color=(0.55, 0.80, 0.92)),
    "sparks": Effect("Sparks", Engine.PARTICLES, 8, 5.0, 1.2, 0.8, 1.0, (1.0, 0.45, 0.10), 40.0, burst=False),
    "rain": Effect("Rain", Engine.PARTICLES, 40, 9.0, 0.8, 1.2, 1.0, (0.75, 0.85, 1.0), falls=True),
    "snow": Effect("Snow", Engine.PARTICLES, 30, 0.8, 2.0, 7.0, 0.02, (1.0, 1.0, 1.0), falls=True),
    "embers": Effect("Embers", Engine.PARTICLES, 4, 0.7, 1.4, 4.0, -0.06, (1.0, 0.28, 0.04), 25.0),
    "dust": Effect("Dust", Engine.PARTICLES, 10, 0.12, 0.6, 8.0, 0.0, (0.95, 0.88, 0.75), 0.6),
    "magic": Effect("Magic", Engine.PARTICLES, 12, 0.9, 1.6, 2.4, -0.12, (0.35, 0.55, 1.0), 30.0),
    "confetti": Effect("Confetti", Engine.PARTICLES, 10, 6.0, 3.0, 5.0, 0.16, (1.0, 0.25, 0.45), burst=True),
    "shatter": Effect("Shatter", Engine.SHATTER, 40.0, 2.0),
    "cloth": Effect("Cloth", Engine.CLOTH),
    "jelly": Effect("Jelly", Engine.SOFT),
    "drop": Effect("Drop and tumble", Engine.RIGID),
}


def with_dials(effect: Effect, amount: float, speed: float, size: float) -> Effect:
    """Return an effect with its strength changed.

    Args:
        effect: The effect to change.
        amount: 1 keeps the usual amount, 2 doubles it.
        speed: 1 keeps the usual speed.
        size: 1 keeps the usual size.
    """
    return replace(effect, amount=effect.amount * amount, speed=effect.speed * speed, size=effect.size * size)
