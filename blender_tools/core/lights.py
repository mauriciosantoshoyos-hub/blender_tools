"""Light setups, described around a subject of any size."""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass

from .vectors import Vec3

type Color = tuple[float, float, float]
WHITE: Color = (1.0, 1.0, 1.0)


@dataclass(frozen=True, slots=True)
class Light:
    """One light around the subject.

    `around` is degrees from the front toward the subject's left, `up` degrees
    above level. `distance` and `size` are in subject sizes. `power` is watts
    for a subject 1 meter across, or strength for a sun.
    """

    name: str
    kind: str
    around: float
    up: float
    distance: float
    size: float
    power: float
    warmth: float = 6500.0
    color: Color = WHITE
    tall: float = 0.0


@dataclass(frozen=True, slots=True)
class LightSetup:
    """A named set of lights and the glow of the world around them."""

    label: str
    lights: tuple[Light, ...]
    world: Color = (0.05, 0.05, 0.06)
    world_strength: float = 0.4


def _area(name: str, around: float, up: float, size: float, power: float, warmth: float = 6500.0, color: Color = WHITE, distance: float = 1.8, tall: float = 0.0) -> Light:
    return Light(name, "AREA", around, up, distance, size, power * 0.62, warmth, color, tall)


SETUPS: Mapping[str, LightSetup] = {
    "studio": LightSetup("Studio", (
        _area("Key", 42, 38, 0.9, 130, 5600), _area("Fill", -50, 12, 1.4, 34, 6500), _area("Rim", 158, 42, 0.6, 120, 7200),
    ), (0.09, 0.09, 0.10), 0.5),
    "rembrandt": LightSetup("Rembrandt", (
        _area("Key", 52, 46, 0.4, 135, 4300), _area("Fill", -65, 5, 1.2, 9, 6000), _area("Hair", -150, 55, 0.4, 45, 5000),
    ), (0.02, 0.018, 0.016), 0.3),
    "beauty": LightSetup("Beauty", (
        _area("Butterfly", 0, 48, 1.0, 125, 5800), _area("Under fill", 0, -28, 1.0, 40, 6000), _area("Rim left", 140, 25, 0.5, 65), _area("Rim right", -140, 25, 0.5, 65),
    ), (0.16, 0.15, 0.16), 0.6),
    "noir": LightSetup("Noir", (
        _area("Slash", 88, 22, 0.25, 180, 5200), _area("Edge", -155, 30, 0.2, 50, 7500),
    ), (0.0, 0.0, 0.0), 0.0),
    "product": LightSetup("Product", (
        _area("Overhead", 0, 85, 2.0, 120, 6200), _area("Strip left", 78, 12, 0.35, 80, 6500, tall=1.8), _area("Strip right", -78, 12, 0.35, 80, 6500, tall=1.8), _area("Front", 0, 18, 1.6, 26),
    ), (0.35, 0.35, 0.37), 0.7),
    "neon": LightSetup("Neon", (
        _area("Magenta", 68, 14, 0.5, 130, color=(1.0, 0.06, 0.55), tall=1.6), _area("Cyan", -72, 14, 0.5, 130, color=(0.03, 0.62, 1.0), tall=1.6), _area("Violet rim", 175, 40, 0.5, 80, color=(0.45, 0.15, 1.0)),
    ), (0.012, 0.008, 0.03), 0.5),
    "sunset": LightSetup("Sunset", (
        Light("Sun", "SUN", 62, 10, 3.0, 2.0, 4.2, 2900), _area("Sky", -110, 50, 3.0, 60, 9500), _area("Bounce", -20, -20, 1.5, 12, 3400),
    ), (0.28, 0.16, 0.20), 0.6),
    "daylight": LightSetup("Daylight", (
        Light("Sun", "SUN", 38, 52, 3.0, 0.6, 3.6, 5400), _area("Sky", 0, 88, 4.0, 90, 11000),
    ), (0.30, 0.44, 0.66), 0.6),
    "overcast": LightSetup("Overcast", (
        _area("Clouds", 0, 88, 5.0, 210, 7400, distance=2.4),
    ), (0.42, 0.46, 0.52), 0.8),
    "moonlight": LightSetup("Moonlight", (
        Light("Moon", "SUN", 140, 48, 3.0, 0.6, 1.5, 11000, (0.55, 0.70, 1.0)), _area("Night fill", -40, 20, 2.0, 7, 10000, (0.4, 0.55, 1.0)), _area("Window", -95, 2, 0.4, 22, 2400),
    ), (0.010, 0.018, 0.045), 0.6),
    "campfire": LightSetup("Campfire", (
        Light("Fire", "POINT", 12, -32, 1.0, 0.18, 85, 1900), _area("Night", 170, 45, 0.8, 34, 10500, (0.5, 0.65, 1.0)),
    ), (0.008, 0.010, 0.020), 0.5),
    "sci_fi": LightSetup("Sci-fi", (
        _area("Top bar", 0, 80, 0.25, 90, 8800, tall=2.0), _area("Teal wall", 98, 5, 1.0, 75, color=(0.08, 0.85, 0.80)), _area("Orange wall", -98, 5, 1.0, 75, color=(1.0, 0.32, 0.05)),
    ), (0.015, 0.022, 0.028), 0.5),
}


def light_position(light: Light) -> Vec3:
    """Return where a light sits around a subject at the origin, in subject sizes."""
    turn, lift = math.radians(light.around), math.radians(light.up)
    flat = math.cos(lift) * light.distance
    return (math.sin(turn) * flat, -math.cos(turn) * flat, math.sin(lift) * light.distance)


def light_power(light: Light, size: float) -> float:
    """Return the power that lights a subject of this size the same way.

    Args:
        light: The light. A sun is equally strong at any distance.
        size: How big the subject is, in meters.
    """
    return light.power if light.kind == "SUN" else light.power * size * size


def warmer(kelvin: float, amount: float) -> float:
    """Return a color temperature made warmer or cooler.

    Args:
        kelvin: The temperature to change.
        amount: From -1 for much cooler to 1 for much warmer.
    """
    # Equal steps in 1/kelvin look equal to the eye.
    mired = 1.0e6 / max(kelvin, 1.0) + amount * 120.0
    return min(max(1.0e6 / max(mired, 50.0), 1500.0), 20000.0)
