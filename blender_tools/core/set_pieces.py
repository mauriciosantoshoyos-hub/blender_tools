"""Starter models for a small story by the sea: a lighthouse on its island, and what goes with it."""

from __future__ import annotations

import math
import random
from collections.abc import Sequence

from .character import BODIES
from .rig import mirror_points
from .solids import Face, Model, Piece, ball, box, capsule, joined, slab, tube
from .vectors import Vec3, add, lerp


def _turned(name: str, profile: Sequence[tuple[float, float]], sides: int = 40, smooth: bool = True) -> Piece:
    """Return a shape turned on a lathe, from (radius, height) points going up."""
    return tube(name, [(0.0, 0.0, z) for _, z in profile], [max(r, 0.001) for r, _ in profile], sides, smooth)


def _shell(name: str, outside: Sequence[tuple[float, float]], thick: float, sides: int = 40) -> Piece:
    """Return a hollow turned shape that's open at the bottom, such as a coat or a hat.

    Args:
        name: Name of the piece.
        outside: Its outer (radius, height) points, from the rim up to the closed top.
        thick: How thick the material is.
        sides: Corners around it.
    """
    inside = [(max(r - thick, 0.0005), z - thick if i else z) for i, (r, z) in enumerate(outside)]
    # Up the outside, over the closed top, then down the inside back to the rim.
    rows = [*outside, *reversed(inside)]
    points = tuple((math.cos(math.tau * s / sides) * r, math.sin(math.tau * s / sides) * r, z) for r, z in rows for s in range(sides))
    count = len(rows)
    faces = tuple(
        (r * sides + s, r * sides + (s + 1) % sides, ((r + 1) % count) * sides + (s + 1) % sides, ((r + 1) % count) * sides + s)
        for r in range(count) for s in range(sides)
    )
    return Piece(name, points, faces)


def pine() -> Model:
    """Return a pine tree, its trunk and its branches apart."""
    trunk = _turned("Trunk", [(0.13, 0.0), (0.09, 0.5), (0.07, 0.9)], 12)
    chance, tiers = random.Random(3), []
    for i, (radius, low, high) in enumerate(((0.82, 0.55, 1.5), (0.66, 1.1, 2.0), (0.48, 1.62, 2.45), (0.30, 2.1, 3.0))):
        tier = _turned(f"Tier {i}", [(radius * 0.5, low + 0.08), (radius, low), (radius * 0.62, low + (high - low) * 0.36), (0.02, high)], 22)
        spread = [chance.uniform(0.80, 1.08) for _ in range(22)]
        # Every other corner reaches further out and hangs lower, so the edge looks like branches.
        points = tuple(
            (p[0] * k, p[1] * k, p[2] - (0.07 if s % 2 and s // 22 == 0 and n < 44 else 0.0))
            for n, p in enumerate(tier.points) for s in (n % 22,) for k in (spread[s] * (1.0 if s % 2 else 0.86) if 22 <= n < 66 else 1.0,)
        )
        tiers.append(Piece(tier.name, points, tier.faces, False))
    return Model((trunk, joined("Branches", tiers)))


def island() -> Model:
    """Return a small island with a flat top to build on. Its top is at zero, and the sea would be at -0.9."""
    around, chance = 96, random.Random(11)
    waves = [(n, chance.uniform(0, math.tau), chance.uniform(0.4, 1.0) / n) for n in range(2, 9)]

    def reach(step: int, rough: float) -> float:
        angle = math.tau * step / around
        return 1.0 + rough * sum(size * math.sin(n * angle + shift) for n, shift, size in waves)

    # Each ring: how far out, how high, and how ragged. The top stays level to where the rocks begin.
    rings = ((2.0, 0.0, 0.0), (5.0, 0.0, 0.02), (7.6, 0.0, 0.05), (8.6, -0.05, 0.08), (9.3, -0.34, 0.12), (9.9, -0.8, 0.15), (10.8, -1.2, 0.16), (11.6, -2.2, 0.14))
    points: list[Vec3] = [(0.0, 0.0, 0.0)]
    for level, (radius, height, rough) in enumerate(rings):
        for step in range(around):
            angle, far = math.tau * step / around, radius * reach(step, rough)
            chip = chance.uniform(-0.13, 0.13) if level > 3 else 0.0
            points.append((math.cos(angle) * (far + chip), math.sin(angle) * (far + chip), height + chip * 0.8))
    faces: list[Face] = [(0, 1 + s, 1 + (s + 1) % around) for s in range(around)]
    for r in range(len(rings) - 1):
        near, out = 1 + r * around, 1 + (r + 1) * around
        faces += [(near + s, out + s, out + (s + 1) % around, near + (s + 1) % around) for s in range(around)]
    last = 1 + (len(rings) - 1) * around
    faces.append(tuple(last + s for s in reversed(range(around))))
    return Model((Piece("Island", tuple(points), tuple(faces)),))


def lighthouse() -> Model:
    """Return a lighthouse in parts, with two beams of light that turn around the tower's middle."""
    base = _turned("Base", [(1.55, 0.0), (1.55, 0.22), (1.42, 0.30), (1.42, 0.42)], 48)
    tower = _turned("Tower", [(1.22, 0.36), (1.12, 1.2), (1.02, 2.2), (0.92, 3.3), (0.84, 4.4), (0.80, 5.15)], 48)
    deck = _turned("Deck", [(0.86, 5.05), (1.16, 5.22), (1.2, 5.24), (1.2, 5.34), (0.4, 5.34)], 48)
    posts = [tube(f"Post {i}", [(math.cos(a) * 1.12, math.sin(a) * 1.12, z) for z in (5.32, 5.78)], (0.022, 0.022), 8) for i in range(14) for a in (math.tau * i / 14,)]
    rails = [_ring(f"Rail {i}", 1.12, z, 0.026) for i, z in enumerate((5.55, 5.78))]
    bars = [tube(f"Bar {i}", [(math.cos(a) * 0.62, math.sin(a) * 0.62, z) for z in (5.32, 6.42)], (0.028, 0.028), 8) for i in range(8) for a in (math.tau * i / 8,)]
    lamp = _turned("Lamp", [(0.10, 5.36), (0.24, 5.50), (0.33, 5.80), (0.30, 6.10), (0.14, 6.30)], 32)
    roof = joined("Roof", [_turned("Roof", [(0.70, 6.36), (0.86, 6.36), (0.80, 6.46), (0.46, 6.80), (0.16, 7.06), (0.05, 7.14)], 48), ball("Knob", (0, 0, 7.2), (0.12, 0.12, 0.12)),
                            tube("Rod", [(0, 0, 7.2), (0, 0, 7.62)], (0.02, 0.012), 8)])
    door = slab("Door", [(-1.32, 0.40), (-1.05, 0.40), (-1.05, 1.62), (-1.24, 1.62)], -0.34, 0.34, 0.03)
    windows = [box(f"Window {i}", (-0.17, -r, z), (0.17, -r + 0.3, z + 0.46), 0.02) for i, (r, z) in enumerate(((1.045, 2.5), (0.945, 3.75)))]
    beams = [_beam(side) for side in (1.0, -1.0)]
    return Model((tower, base, joined("Gallery", [deck, *rails, *posts, *bars]), lamp, roof, door, joined("Windows", windows), joined("Beam", beams)))


def _ring(name: str, radius: float, height: float, thick: float, sides: int = 48, corners: int = 8) -> Piece:
    points = tuple(
        (math.cos(a) * (radius + math.cos(c) * thick), math.sin(a) * (radius + math.cos(c) * thick), height + math.sin(c) * thick)
        for a in (math.tau * s / sides for s in range(sides)) for c in (math.tau * k / corners for k in range(corners))
    )
    faces = tuple(
        (s * corners + k, ((s + 1) % sides) * corners + k, ((s + 1) % sides) * corners + (k + 1) % corners, s * corners + (k + 1) % corners)
        for s in range(sides) for k in range(corners)
    )
    return Piece(name, points, faces)


def _beam(side: float) -> Piece:
    return tube("Beam", [(side * x, 0.0, 5.86) for x in (0.5, 4.0, 14.0, 26.0)], (0.20, 0.55, 1.7, 3.1), 32)


def chest() -> Model:
    """Return a treasure chest whose lid is a part of its own, ready for a hinge along its back."""
    wall, half, deep, tall = 0.05, 0.42, 0.28, 0.40
    corners = ((-1, -1), (1, -1), (1, 1), (-1, 1))
    rings = ((0.0, 0.0), (0.0, tall), (wall, tall), (wall, wall))
    points = tuple((x * (half - thin), y * (deep - thin), z) for thin, z in rings for x, y in corners)
    walls = [(r * 4 + s, r * 4 + (s + 1) % 4, r * 4 + 4 + (s + 1) % 4, r * 4 + 4 + s) for r in range(3) for s in range(4)]
    body = Piece("Chest", points, ((3, 2, 1, 0), *walls, (12, 13, 14, 15)), False, 0.006)
    arc = [(math.cos(math.pi * i / 14) * deep, tall + 0.012 + math.sin(math.pi * i / 14) * 0.22) for i in range(15)]
    lid = slab("Lid", arc, -half, half, 0.006)
    band = [(y * 1.05, tall + 0.012 + (z - tall - 0.012) * 1.06) for y, z in arc]
    bands = [slab(f"Band {i}", [*band, *reversed(arc)], x - 0.045, x + 0.045) for i, x in enumerate((-0.27, 0.27))]
    straps = [box(f"Strap {i}", (x - 0.045, -deep - 0.014, 0.0), (x + 0.045, -deep, tall)) for i, x in enumerate((-0.27, 0.27))]
    lock = box("Lock", (-0.06, -deep - 0.035, tall - 0.12), (0.06, -deep, tall + 0.0))
    return Model((body, lid, joined("Lid bands", bands), joined("Chest bands", [*straps, lock])))


def lantern() -> Model:
    """Return a lantern to carry, with its light inside."""
    base = _turned("Base", [(0.075, 0.0), (0.085, 0.015), (0.085, 0.035), (0.06, 0.05)], 24)
    top = _turned("Top", [(0.06, 0.20), (0.085, 0.215), (0.05, 0.25), (0.02, 0.275)], 24)
    bars = [tube(f"Bar {i}", [(math.cos(a) * 0.07, math.sin(a) * 0.07, z) for z in (0.04, 0.215)], (0.006, 0.006), 8) for i in range(6) for a in (math.tau * i / 6,)]
    handle = tube("Handle", [(0.0, 0.0, float(i)) for i in range(17)], [0.006] * 17, 8)
    # A straight tube, laid along half a circle.
    arched = tuple(
        (math.cos(a) * (0.062 + x), y, 0.222 + math.sin(a) * (0.085 + x)) for x, y, z in handle.points for a in (math.pi * z / 16,)
    )
    return Model((joined("Lantern", [base, top, *bars, Piece("Handle", arched, tuple(tuple(reversed(f)) for f in handle.faces))]), ball("Light", (0, 0, 0.125), (0.045, 0.045, 0.065))))


def fisher() -> Model:
    """Return a hat, a raincoat and boots that fit the toon body."""
    hat = _shell("Hat", [(0.250, 0.850), (0.205, 0.872), (0.165, 0.895), (0.158, 0.94), (0.136, 1.0), (0.082, 1.046), (0.004, 1.060)], 0.010)
    # It sits on a head that leans forward. The brim is longer behind, so rain runs off past the collar.
    brim = tuple(
        (p[0], p[1] * (1.24 if p[1] > 0 else 0.98) - 0.042, p[2] + (0.022 - max(p[1], 0.0) * 0.34 if p[2] < 0.90 else 0.008)) for p in hat.points
    )
    skirt = _shell("Coat", [(0.205, 0.20), (0.182, 0.30), (0.160, 0.40), (0.156, 0.50), (0.140, 0.565), (0.094, 0.612), (0.062, 0.640), (0.040, 0.650)], 0.012)
    coat = Piece("Coat", tuple((p[0], p[1] * 0.86, p[2]) for p in skirt.points), skirt.faces)
    joints = mirror_points(BODIES["toon"].markers)
    sleeves, boots = [], []
    for side in (".L", ".R"):
        shoulder, elbow, hand = (joints[n + side] for n in ("upper_arm", "elbow", "hand"))
        sleeves += [capsule("Sleeve", shoulder, elbow, 0.062, 0.050), capsule("Cuff", lerp(elbow, hand, 0.02), lerp(elbow, hand, 0.80), 0.049, 0.045)]
        knee, ankle, toe = (joints[n + side] for n in ("knee", "ankle", "toe"))
        boots += [capsule("Boot", lerp(knee, ankle, 0.15), add(ankle, (0, 0, 0.012)), 0.062, 0.050), capsule("Toe cap", add(ankle, (0, -0.004, 0.002)), add(toe, (0, 0.012, 0.022)), 0.042, 0.036)]
    return Model((Piece("Hat", brim, hat.faces), joined("Coat", [coat, *sleeves]), joined("Boots", boots)))
