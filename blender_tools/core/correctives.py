"""Corrective shapes: fixes to a mesh that fade in as a joint reaches a pose."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace

from .names import flip_side
from .vectors import NO_TURN, ZERO, Quat, Vec3, add, distance, dot, flip_x, length, scale
from .weights import NearestIn


@dataclass(frozen=True, slots=True)
class Corrective:
    """One fix.

    `bone` is the joint that brings it in. It's fully on when that bone has
    turned by `turn`, or for parts that slide, moved by `move`. `offsets` has
    pairs of a vertex number and how far that vertex moves at rest.
    """

    name: str
    bone: str
    turn: Quat
    move: Vec3
    offsets: tuple[tuple[int, Vec3], ...]


@dataclass(frozen=True, slots=True)
class CorrectiveSet:
    """The fixes on one mesh, with its points so they fit other meshes too."""

    points: tuple[Vec3, ...]
    shapes: tuple[Corrective, ...]


SMALLEST_TURN = math.radians(2.0)


def turned(a: Quat, b: Quat) -> float:
    """Return the angle between two rotations, in radians."""
    cos = min(1.0, abs(sum(p * q for p, q in zip(a, b, strict=True))))
    return 2.0 * math.acos(cos)


def slides(shape: Corrective) -> bool:
    """Whether a fix follows how far its bone has moved, and not how it has turned."""
    return turned(NO_TURN, shape.turn) < SMALLEST_TURN and length(shape.move) > 1e-6


def strength(shape: Corrective, turn: Quat, move: Vec3) -> float:
    """Return how strongly a fix shows, from 0 to 1.

    Args:
        shape: The fix.
        turn: How the bone has turned from rest.
        move: How the bone has moved from rest.
    """
    if slides(shape):
        return min(1.0, max(0.0, dot(move, shape.move) / dot(shape.move, shape.move)))
    return max(0.0, 1.0 - turned(turn, shape.turn) / max(turned(NO_TURN, shape.turn), SMALLEST_TURN))


def driver_text(shape: Corrective) -> str:
    """Return the same sum as `strength`, as a driver Blender can run without scripts turned on.

    The driver's variables are `w x y z` for a turn, or `x y z` for a move.
    """
    if slides(shape):
        size = dot(shape.move, shape.move)
        x, y, z = (part / size for part in shape.move)
        return f"min(1,max(0,x*{x:.6g}+y*{y:.6g}+z*{z:.6g}))"
    w, x, y, z = shape.turn
    full = max(turned(NO_TURN, shape.turn), SMALLEST_TURN)
    return f"max(0,1-2*acos(min(1,fabs(w*{w:.10f}+x*{x:.10f}+y*{y:.10f}+z*{z:.10f})))/{full:.6f})"


def mirrored(shape: Corrective, points: tuple[Vec3, ...], nearest_in: NearestIn) -> Corrective:
    """Return a fix for the same joint on the other side.

    Args:
        shape: The fix to copy.
        points: Every vertex of the mesh at rest.
        nearest_in: Builds a fast "closest points" lookup.
    """
    known = dict(shape.offsets)
    nearest = nearest_in(points)
    reach = _spacing(points, nearest_in) * 2.0
    offsets: list[tuple[int, Vec3]] = []
    for index, point in enumerate(points):
        partner, gap = nearest(flip_x(point), 1)[0]
        if partner in known and gap < reach:
            offsets.append((index, flip_x(known[partner])))
    w, x, y, z = shape.turn
    return Corrective(flip_side(shape.name), flip_side(shape.bone), (w, x, -y, -z), flip_x(shape.move), tuple(offsets))


def _spacing(points: tuple[Vec3, ...], nearest_in: NearestIn) -> float:
    """About how far apart neighbouring vertices are."""
    nearest = nearest_in(points)
    some = points[:: max(1, len(points) // 200)]
    gaps = [found[1][1] for p in some if len(found := nearest(p, 2)) > 1]
    return sum(gaps) / len(gaps) if gaps else 1e-3


def moved_to(saved: CorrectiveSet, points: tuple[Vec3, ...], nearest_in: NearestIn) -> tuple[Corrective, ...]:
    """Fit saved fixes to a mesh, even one with different vertices.

    Args:
        saved: The fixes and the points they were made on.
        points: The new mesh's vertices at rest.
        nearest_in: Builds a fast "closest points" lookup.
    """
    if len(points) == len(saved.points) and all(distance(a, b) < 1e-4 for a, b in zip(points, saved.points, strict=True)):
        return saved.shapes
    nearest = nearest_in(saved.points)
    found = [nearest(point, 4) for point in points]

    def refit(shape: Corrective) -> Corrective:
        known = dict(shape.offsets)
        offsets = tuple((i, moved) for i, near in enumerate(found) if length(moved := _mixed(near, known)) > 1e-7)
        return replace(shape, offsets=offsets)

    return tuple(refit(shape) for shape in saved.shapes)


def _mixed(pairs: Sequence[tuple[int, float]], known: Mapping[int, Vec3]) -> Vec3:
    shares = [1.0 / max(gap, 1e-6) ** 2 for _, gap in pairs]
    total, result = sum(shares), ZERO
    for (index, _), share in zip(pairs, shares, strict=True):
        result = add(result, scale(known.get(index, ZERO), share / total))
    return result


# Joints that lose their volume when they bend: the bone, how it turns around
# its own X, Y and Z in degrees, and what to call the fix.
COMMON_JOINTS: tuple[tuple[str, Vec3, str], ...] = (
    ("forearm", (120.0, 0.0, 0.0), "Elbow bend"),
    ("shin", (120.0, 0.0, 0.0), "Knee bend"),
    ("hand", (70.0, 0.0, 0.0), "Wrist bend"),
    ("hand", (-70.0, 0.0, 0.0), "Wrist back"),
    ("upper_arm", (0.0, 0.0, 65.0), "Shoulder one way"),
    ("upper_arm", (0.0, 0.0, -65.0), "Shoulder other way"),
    ("upper_arm", (80.0, 0.0, 0.0), "Shoulder forward"),
    ("thigh", (90.0, 0.0, 0.0), "Hip forward"),
    ("thigh", (-90.0, 0.0, 0.0), "Hip back"),
    ("foot", (50.0, 0.0, 0.0), "Ankle bend"),
)
