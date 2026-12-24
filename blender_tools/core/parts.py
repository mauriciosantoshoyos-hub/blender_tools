"""Matching separate mesh parts to the bones that should carry them rigidly."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from .vectors import Vec3, add, bounds, distance, scale, sub


@dataclass(frozen=True, slots=True)
class Part:
    """One solid piece of a model: an object, or an unconnected piece of one."""

    name: str
    low: Vec3
    high: Vec3

    @property
    def center(self) -> Vec3:
        """The middle of the part's box."""
        return scale(add(self.low, self.high), 0.5)

    @property
    def size(self) -> Vec3:
        """How wide, long and tall the part's box is."""
        return sub(self.high, self.low)


@dataclass(frozen=True, slots=True)
class Slot:
    """A place on a rig that a part can belong to.

    `reach` is how close a part's middle has to be. `words` are names that
    settle it whatever the distance.
    """

    bone: str
    center: Vec3
    reach: float
    words: tuple[str, ...] = ()


def part_of(name: str, points: Sequence[Vec3]) -> Part:
    """Return the part made of some points.

    Args:
        name: The object the points came from.
        points: At least one point.
    """
    low, high = bounds(points)
    return Part(name, low, high)


def assign(parts: Sequence[Part], slots: Sequence[Slot], rest: str) -> tuple[str, ...]:
    """Choose the bone that carries each part.

    Args:
        parts: The pieces of the model.
        slots: The places they may belong to.
        rest: The bone for parts that don't belong anywhere special.

    Returns:
        One bone name per part, in the same order.
    """
    return tuple(_bone_for(part, slots, rest) for part in parts)


def _bone_for(part: Part, slots: Sequence[Slot], rest: str) -> str:
    lowered = part.name.lower()
    named = [s for s in slots if any(word in lowered for word in s.words)]
    if named:
        return min(named, key=lambda s: distance(s.center, part.center)).bone
    close = [s for s in slots if s.reach > 0.0 and distance(s.center, part.center) <= s.reach]
    fitting = [s for s in close if max(part.size) <= s.reach * 4.0]
    return min(fitting, key=lambda s: distance(s.center, part.center)).bone if fitting else rest


def find_wheels(parts: Sequence[Part]) -> tuple[Part, ...]:
    """Return the parts that look like wheels.

    A wheel is named like one, or is round from the side, thin, and touches
    the ground.

    Args:
        parts: Every piece of the vehicle.
    """
    if not parts:
        return ()
    floor = min(p.low[2] for p in parts)
    height = max(p.high[2] for p in parts) - floor

    def is_wheel(part: Part) -> bool:
        if any(word in part.name.lower() for word in ("wheel", "tire", "tyre")):
            return True
        width, long, tall = part.size
        round_side = tall > 0.0 and abs(long - tall) < tall * 0.1
        return round_side and width < tall and part.low[2] - floor < height * 0.06 and tall < height * 0.75

    return tuple(p for p in parts if is_wheel(p))


def by_corner(wheels: Sequence[Part]) -> Mapping[tuple[int, str], Part]:
    """Sort wheels into axles from the front, each with a left and right.

    Args:
        wheels: Wheels of a vehicle facing -Y.

    Returns:
        Parts by (axle number from the front, side). Side is `.L`, `.R`, or
        empty for a wheel in the middle. Of twin wheels the outer one is kept.
    """
    if not wheels:
        return {}
    gap = max(w.size[1] for w in wheels) * 0.5
    axles: list[list[Part]] = []
    for wheel in sorted(wheels, key=lambda w: w.center[1]):
        if axles and abs(axles[-1][0].center[1] - wheel.center[1]) < gap:
            axles[-1].append(wheel)
        else:
            axles.append([wheel])
    middle = sum(w.center[0] for w in wheels) / len(wheels)
    corners: dict[tuple[int, str], Part] = {}
    for number, axle in enumerate(axles):
        for wheel in sorted(axle, key=lambda w: abs(w.center[0] - middle)):
            across = wheel.center[0] - middle
            side = "" if abs(across) < wheel.size[1] * 0.2 else (".L" if across > 0 else ".R")
            corners[(number, side)] = wheel
    return corners
