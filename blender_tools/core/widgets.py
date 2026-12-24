"""Outlines for rig controls, as wire shapes one bone long.

Each shape sits in its bone's own space: the bone runs from the origin to
(0, 1, 0), X is its hinge and Z its front.
"""

from __future__ import annotations

import math
from collections.abc import Mapping

from .rig import Shape
from .vectors import Vec3

type Wire = tuple[tuple[Vec3, ...], tuple[tuple[int, int], ...]]


def _loop(points: tuple[Vec3, ...]) -> Wire:
    count = len(points)
    return points, tuple((i, (i + 1) % count) for i in range(count))


def _merge(*wires: Wire) -> Wire:
    points: tuple[Vec3, ...] = ()
    edges: tuple[tuple[int, int], ...] = ()
    for more, lines in wires:
        offset = len(points)
        points += more
        edges += tuple((a + offset, b + offset) for a, b in lines)
    return points, edges


def _ring(flat: int, radius: float = 0.5, middle: float = 0.5, count: int = 32) -> Wire:
    """A circle facing axis `flat`, centered `middle` of the way up the bone."""
    first, second = [axis for axis in range(3) if axis != flat]
    points = []
    for step in range(count):
        angle = math.tau * step / count
        point = [0.0, middle, 0.0]
        point[first] += math.cos(angle) * radius
        point[second] += math.sin(angle) * radius
        points.append((point[0], point[1], point[2]))
    return _loop(tuple(points))


def _cube() -> Wire:
    corners = tuple((x, y, z) for x in (-0.3, 0.3) for y in (0.0, 1.0) for z in (-0.3, 0.3))
    edges = tuple(
        (a, b) for a in range(8) for b in range(a + 1, 8)
        if sum(p != q for p, q in zip(corners[a], corners[b], strict=True)) == 1
    )
    return corners, edges


def _square() -> Wire:
    return _loop(((-0.4, -0.15, 0.0), (0.4, -0.15, 0.0), (0.4, 1.1, 0.0), (-0.4, 1.1, 0.0)))


def _plate() -> Wire:
    return _loop(((-0.6, -0.6, 0.0), (0.6, -0.6, 0.0), (0.6, 0.6, 0.0), (-0.6, 0.6, 0.0)))


def _diamond() -> Wire:
    points: tuple[Vec3, ...] = ((0.0, 0.0, 0.6), (0.12, 0.0, 0.75), (0.0, 0.0, 0.9), (-0.12, 0.0, 0.75))
    stem: Wire = (((0.0, 0.0, 0.0), (0.0, 0.0, 0.6)), ((0, 1),))
    return _merge(_loop(points), stem)


def _arrows() -> Wire:
    shaft: Wire = (((0.0, 0.0, 0.0), (0.0, 1.0, 0.0)), ((0, 1),))
    heads = tuple(
        ((side, 1.0 - 0.18, 0.0), (0.0, 1.0, 0.0)) for side in (-0.14, 0.14)
    )
    bar: Wire = (((-0.4, 0.5, 0.0), (0.4, 0.5, 0.0)), ((0, 1),))
    return _merge(shaft, bar, *((head, ((0, 1),)) for head in heads))


def _root() -> Wire:
    nose = _loop(((-0.15, -1.0, 0.0), (0.15, -1.0, 0.0), (0.0, -1.3, 0.0)))
    return _merge(_ring(2, 1.0, 0.0, 48), nose)


WIRES: Mapping[Shape, Wire] = {
    Shape.CIRCLE: _ring(1),
    Shape.SQUARE: _square(),
    Shape.PLATE: _plate(),
    Shape.CUBE: _cube(),
    Shape.SPHERE: _merge(_ring(0), _ring(1), _ring(2)),
    Shape.WHEEL: _ring(0, 0.5, 0.0),
    Shape.ARROWS: _arrows(),
    Shape.DIAMOND: _diamond(),
    Shape.ROOT: _root(),
}
