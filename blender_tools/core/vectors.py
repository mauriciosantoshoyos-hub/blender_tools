"""Small vector and rotation maths on plain tuples.

Angles are in radians. Quaternions are (w, x, y, z), like Blender's.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

type Vec2 = tuple[float, float]
type Vec3 = tuple[float, float, float]
type Quat = tuple[float, float, float, float]

ZERO: Vec3 = (0.0, 0.0, 0.0)
ONE: Vec3 = (1.0, 1.0, 1.0)
X: Vec3 = (1.0, 0.0, 0.0)
Y: Vec3 = (0.0, 1.0, 0.0)
Z: Vec3 = (0.0, 0.0, 1.0)
NO_TURN: Quat = (1.0, 0.0, 0.0, 0.0)
TINY = 1e-9


def add(a: Vec3, b: Vec3) -> Vec3:
    """Return a + b."""
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def sub(a: Vec3, b: Vec3) -> Vec3:
    """Return a - b."""
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def scale(a: Vec3, factor: float) -> Vec3:
    """Return a with its length multiplied by factor."""
    return (a[0] * factor, a[1] * factor, a[2] * factor)


def dot(a: Vec3, b: Vec3) -> float:
    """Return the dot product."""
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a: Vec3, b: Vec3) -> Vec3:
    """Return the cross product a x b."""
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def length(a: Vec3) -> float:
    """Return how long a is."""
    return math.sqrt(dot(a, a))


def distance(a: Vec3, b: Vec3) -> float:
    """Return how far apart two points are."""
    return length(sub(a, b))


def normal(a: Vec3, fallback: Vec3 = Z) -> Vec3:
    """Return a at length 1.

    Args:
        a: Any direction.
        fallback: What to return when a has no length.
    """
    size = length(a)
    return scale(a, 1.0 / size) if size > TINY else fallback


def lerp(a: Vec3, b: Vec3, t: float) -> Vec3:
    """Return the point a fraction t of the way from a to b."""
    return add(a, scale(sub(b, a), t))


def flip_x(a: Vec3) -> Vec3:
    """Return a mirrored to the other side of the character."""
    return (-a[0], a[1], a[2])


def rotate(a: Vec3, axis: Vec3, angle: float) -> Vec3:
    """Return a turned around an axis through the origin.

    Args:
        a: The point or direction to turn.
        axis: The axis to turn around; must have length 1.
        angle: How far to turn, counter-clockwise looking down the axis.
    """
    cos, sin = math.cos(angle), math.sin(angle)
    along = scale(axis, dot(axis, a) * (1.0 - cos))
    return add(add(scale(a, cos), scale(cross(axis, a), sin)), along)


def flatten(a: Vec3, axis: Vec3) -> Vec3:
    """Return a with any part along the axis removed.

    Args:
        a: The direction to flatten.
        axis: Direction to remove; must have length 1.
    """
    return sub(a, scale(axis, dot(a, axis)))


def signed_angle(a: Vec3, b: Vec3, axis: Vec3) -> float:
    """Return the angle that turns a onto b, positive counter-clockwise round axis."""
    first, second = normal(a), normal(b)
    angle = math.acos(max(-1.0, min(1.0, dot(first, second))))
    return -angle if dot(cross(first, second), axis) < 0.0 else angle


def quat_normal(q: Quat) -> Quat:
    """Return q at length 1, or no rotation when q is all zeros."""
    size = math.sqrt(sum(part * part for part in q))
    return (q[0] / size, q[1] / size, q[2] / size, q[3] / size) if size > TINY else NO_TURN


def slerp(a: Quat, b: Quat, t: float) -> Quat:
    """Return the rotation a fraction t of the way from a to b, the short way round."""
    cos = sum(p * q for p, q in zip(a, b, strict=True))
    sign = -1.0 if cos < 0.0 else 1.0
    cos = min(1.0, abs(cos))
    angle = math.acos(cos)
    if angle < 1e-4:
        wa, wb = 1.0 - t, t * sign
    else:
        wa = math.sin((1.0 - t) * angle) / math.sin(angle)
        wb = math.sin(t * angle) / math.sin(angle) * sign
    w, x, y, z = (p * wa + q * wb for p, q in zip(a, b, strict=True))
    return quat_normal((w, x, y, z))


def quat_about(axis: Vec3, angle: float) -> Quat:
    """Return the rotation of an angle around an axis of length 1."""
    half = math.sin(angle / 2.0)
    return (math.cos(angle / 2.0), axis[0] * half, axis[1] * half, axis[2] * half)


def bounds(points: Sequence[Vec3]) -> tuple[Vec3, Vec3]:
    """Return the lowest and highest corner of the box around some points.

    Args:
        points: At least one point.
    """
    xs, ys, zs = zip(*points, strict=True)
    return (min(xs), min(ys), min(zs)), (max(xs), max(ys), max(zs))
