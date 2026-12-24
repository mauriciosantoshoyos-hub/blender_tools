"""Driving: turn a path into body movement, rolling wheels, steering and lean."""

from __future__ import annotations

import math
from bisect import bisect_right
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from itertools import accumulate, pairwise

from .vectors import Vec3, distance, lerp
from .vehicle import Wheel


@dataclass(frozen=True, slots=True)
class Track:
    """Where a vehicle is on every frame. Heading 0 faces -Y; it grows counter-clockwise."""

    positions: tuple[Vec3, ...]
    headings: tuple[float, ...]


@dataclass(frozen=True, slots=True)
class Feel:
    """How a vehicle's body reacts: how soft, how damped, and how far it leans."""

    stiffness: float = 60.0
    damping: float = 9.0
    lean: float = 0.012


@dataclass(frozen=True, slots=True)
class Drive:
    """Animation for each frame. Angles are in radians."""

    track: Track
    steering: tuple[float, ...]
    wheels: Mapping[str, tuple[float, ...]]
    pitch: tuple[float, ...]
    roll: tuple[float, ...]


def follow_path(points: Sequence[Vec3], frames: int, ease: float = 0.2) -> Track:
    """Return a drive along a path at a steady speed.

    Args:
        points: The path, as at least two points.
        frames: How many frames the drive takes; at least 2.
        ease: Share of the drive spent speeding up, and again slowing down.
    """
    lengths = tuple(accumulate((distance(a, b) for a, b in pairwise(points)), initial=0.0))
    total = max(lengths[-1], 1e-9)

    def at(along: float) -> Vec3:
        index = min(max(bisect_right(lengths, along) - 1, 0), len(points) - 2)
        span = max(lengths[index + 1] - lengths[index], 1e-12)
        return lerp(points[index], points[index + 1], (along - lengths[index]) / span)

    shares = [_eased(i / (frames - 1), ease) * total for i in range(frames)]
    # Looking a little ahead and behind keeps the heading smooth over corners in the path.
    reach = total * 0.01
    headings = [_heading(at(max(s - reach, 0.0)), at(min(s + reach, total))) for s in shares]
    return Track(tuple(at(s) for s in shares), unwrap(headings))


def _eased(t: float, ease: float) -> float:
    """Distance covered at time t when speed ramps up, holds, and ramps down."""
    ramp = min(max(ease, 0.0), 0.5)
    if ramp == 0.0:
        return t
    top = 1.0 / (1.0 - ramp)
    if t < ramp:
        return top * t * t / (2.0 * ramp)
    if t > 1.0 - ramp:
        return 1.0 - top * (1.0 - t) ** 2 / (2.0 * ramp)
    return top * (t - ramp / 2.0)


def _heading(start: Vec3, end: Vec3) -> float:
    return math.atan2(end[0] - start[0], -(end[1] - start[1]))


def unwrap(angles: Sequence[float]) -> tuple[float, ...]:
    """Return the angles without jumps of a full turn between neighbours."""
    result: list[float] = []
    for angle in angles:
        last = result[-1] if result else angle
        result.append(angle - math.tau * round((angle - last) / math.tau))
    return tuple(result)


def drive(track: Track, wheels: Sequence[Wheel], fps: float, feel: Feel) -> Drive:
    """Work out everything that moves on a vehicle as it follows a track.

    Args:
        track: Where the vehicle is on every frame.
        wheels: Its wheels, at rest, facing -Y around the world origin.
        fps: Frames per second.
        feel: How the body reacts to speed changes and corners.
    """
    middle = _middle(wheels)
    steering = _steering(track, _wheelbase(wheels))
    speeds = _speeds(track)
    turning = [_at(track.headings, i + 1) - _at(track.headings, i - 1) for i in range(len(track.headings))]
    forward = [(_at(speeds, i + 1) - _at(speeds, i - 1)) * 0.5 * fps * fps for i in range(len(speeds))]
    sideways = [speed * turn * 0.5 * fps * fps for speed, turn in zip(speeds, turning, strict=True)]
    return Drive(
        track,
        steering,
        {w.name: roll_wheel(track, w, middle, steering) for w in wheels},
        _spring([-a * feel.lean for a in forward], fps, feel),
        _spring([a * feel.lean for a in sideways], fps, feel),
    )


def _at(values: Sequence[float], index: int) -> float:
    return values[min(max(index, 0), len(values) - 1)]


def _middle(wheels: Sequence[Wheel]) -> tuple[float, float]:
    count = max(len(wheels), 1)
    return sum(w.center[0] for w in wheels) / count, sum(w.center[1] for w in wheels) / count


def _wheelbase(wheels: Sequence[Wheel]) -> float:
    along = [w.center[1] for w in wheels]
    return max(max(along) - min(along), 1e-3) if along else 1.0


def _speeds(track: Track) -> list[float]:
    steps = [
        (b[0] - a[0]) * math.sin(h) - (b[1] - a[1]) * math.cos(h)
        for (a, b), h in zip(pairwise(track.positions), track.headings, strict=False)
    ]
    return [*steps, steps[-1]] if steps else [0.0]


def _steering(track: Track, wheelbase: float) -> tuple[float, ...]:
    """The front wheel angle that makes each turn, kept under 40 degrees."""
    most = math.radians(40.0)
    angles: list[float] = []
    for i, speed in enumerate(_speeds(track)):
        turn = (_at(track.headings, i + 1) - _at(track.headings, i - 1)) * 0.5
        angle = math.atan(wheelbase * turn / speed) if abs(speed) > 1e-6 else (angles[-1] if angles else 0.0)
        angles.append(min(max(angle, -most), most))
    return tuple(angles)


def roll_wheel(track: Track, wheel: Wheel, middle: tuple[float, float], steering: Sequence[float]) -> tuple[float, ...]:
    """Return how far a wheel has rolled by each frame.

    Each wheel is measured where it touches the ground, so the outside wheels
    turn faster in a corner, and reversing rolls them backward.

    Args:
        track: Where the vehicle is on every frame.
        wheel: The wheel at rest.
        middle: The vehicle's turning center at rest, as x and y.
        steering: The front wheel angle on every frame.
    """
    offset = (wheel.center[0] - middle[0], wheel.center[1] - middle[1])

    def ground(i: int) -> tuple[float, float]:
        cos, sin = math.cos(track.headings[i]), math.sin(track.headings[i])
        x, y, _ = track.positions[i]
        return x + offset[0] * cos - offset[1] * sin, y + offset[0] * sin + offset[1] * cos

    total, angles = 0.0, [0.0]
    for i in range(1, len(track.positions)):
        (ax, ay), (bx, by) = ground(i - 1), ground(i)
        facing = (track.headings[i] + track.headings[i - 1]) / 2.0 + steering[i] * wheel.steers
        total += ((bx - ax) * math.sin(facing) - (by - ay) * math.cos(facing)) / wheel.radius
        angles.append(total)
    return tuple(angles)


def _spring(goals: Sequence[float], fps: float, feel: Feel) -> tuple[float, ...]:
    """Follow the goals the way a sprung body would, with a little overshoot."""
    steps = 4
    dt = 1.0 / (max(fps, 1.0) * steps)
    value, speed, result = 0.0, 0.0, []
    for goal in goals:
        for _ in range(steps):
            speed += ((goal - value) * feel.stiffness - speed * feel.damping) * dt
            value += speed * dt
        result.append(max(-0.35, min(0.35, value)))
    return tuple(result)
