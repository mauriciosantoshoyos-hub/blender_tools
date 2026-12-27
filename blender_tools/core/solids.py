"""Solid pieces that models are put together from."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

from .vectors import Vec3, X, Y, add, cross, normal, scale, sub

type Face = tuple[int, ...]


@dataclass(frozen=True, slots=True)
class Piece:
    """One closed mesh. `bevel` rounds its hard edges; zero leaves them sharp."""

    name: str
    points: tuple[Vec3, ...]
    faces: tuple[Face, ...]
    smooth: bool = True
    bevel: float = 0.0


@dataclass(frozen=True, slots=True)
class Model:
    """A starter model. With `fuse` above zero its pieces melt into one skin."""

    pieces: tuple[Piece, ...]
    fuse: float = 0.0


def tube(name: str, path: Sequence[Vec3], radii: Sequence[float], sides: int = 16, smooth: bool = True) -> Piece:
    """Return a closed tube along a path.

    Args:
        name: Name of the piece.
        path: Points along the middle; at least two.
        radii: How thick it is at each point.
        sides: Corners around the tube.
        smooth: Whether its sides look round.
    """
    along = normal(sub(path[-1], path[0]))
    side = normal(cross(along, X if abs(along[0]) < 0.9 else Y))
    other = cross(along, side)
    points: list[Vec3] = []
    for center, radius in zip(path, radii, strict=True):
        for step in range(sides):
            angle = math.tau * step / sides
            offset = add(scale(side, math.cos(angle) * radius), scale(other, math.sin(angle) * radius))
            points.append(add(center, offset))
    faces = [
        (r * sides + i, r * sides + (i + 1) % sides, (r + 1) * sides + (i + 1) % sides, (r + 1) * sides + i)
        for r in range(len(path) - 1) for i in range(sides)
    ]
    last = (len(path) - 1) * sides
    caps = (tuple(reversed(range(sides))), tuple(range(last, last + sides)))
    return Piece(name, tuple(points), (*faces, *caps), smooth)


def ball(name: str, center: Vec3, radii: Vec3, rings: int = 12, sides: int = 20) -> Piece:
    """Return an egg shape.

    Args:
        name: Name of the piece.
        center: Its middle.
        radii: Its reach along X, Y and Z.
        rings: Bands from pole to pole.
        sides: Corners around it.
    """
    points: list[Vec3] = [add(center, (0.0, 0.0, -radii[2]))]
    for ring in range(1, rings):
        down = math.pi * ring / rings - math.pi / 2.0
        for step in range(sides):
            turn = math.tau * step / sides
            flat = math.cos(down)
            points.append(add(center, (math.cos(turn) * flat * radii[0], math.sin(turn) * flat * radii[1], math.sin(down) * radii[2])))
    points.append(add(center, (0.0, 0.0, radii[2])))
    top = len(points) - 1
    faces: list[Face] = [(0, 1 + (i + 1) % sides, 1 + i) for i in range(sides)]
    for ring in range(rings - 2):
        low, high = 1 + ring * sides, 1 + (ring + 1) * sides
        faces += [(low + i, low + (i + 1) % sides, high + (i + 1) % sides, high + i) for i in range(sides)]
    base = 1 + (rings - 2) * sides
    faces += [(base + i, base + (i + 1) % sides, top) for i in range(sides)]
    return Piece(name, tuple(points), tuple(faces))


def capsule(name: str, start: Vec3, end: Vec3, r1: float, r2: float) -> Piece:
    """Return a limb with rounded ends that gets thinner or thicker along the way."""
    along = normal(sub(end, start))
    path: list[Vec3] = []
    radii: list[float] = []
    for angle in (80.0, 55.0, 30.0, 0.0):
        turn = math.radians(angle)
        path.append(add(start, scale(along, -math.sin(turn) * r1)))
        radii.append(math.cos(turn) * r1)
    for angle in (0.0, 30.0, 55.0, 80.0):
        turn = math.radians(angle)
        path.append(add(end, scale(along, math.sin(turn) * r2)))
        radii.append(math.cos(turn) * r2)
    return tube(name, path, radii)


def slab(name: str, outline: Sequence[tuple[float, float]], low: float, high: float, bevel: float = 0.0) -> Piece:
    """Return a side-view outline pushed out sideways into a solid.

    Args:
        name: Name of the piece.
        outline: Corners as (front-back, up), counter-clockwise seen from +X.
        low: Where it starts along X.
        high: Where it ends along X.
        bevel: How much to round its edges.
    """
    count = len(outline)
    points = tuple((x, y, z) for x in (low, high) for y, z in outline)
    sides = tuple((i, (i + 1) % count, count + (i + 1) % count, count + i) for i in range(count))
    caps = (tuple(range(count, 2 * count)), tuple(reversed(range(count))))
    return Piece(name, points, (*sides, *caps), False, bevel)


def box(name: str, low: Vec3, high: Vec3, bevel: float = 0.0) -> Piece:
    """Return a box between two corners."""
    outline = ((low[1], low[2]), (high[1], low[2]), (high[1], high[2]), (low[1], high[2]))
    return slab(name, outline, low[0], high[0], bevel)


def joined(name: str, pieces: Sequence[Piece]) -> Piece:
    """Return pieces as one, for things that never come apart. The first one's finish is used for all."""
    points: list[Vec3] = []
    faces: list[Face] = []
    for piece in pieces:
        faces += [tuple(i + len(points) for i in face) for face in piece.faces]
        points += piece.points
    return Piece(name, tuple(points), tuple(faces), pieces[0].smooth, pieces[0].bevel)
