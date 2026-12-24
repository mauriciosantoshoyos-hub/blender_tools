"""Starter models as plain points and faces: bodies, a car, and everyday parts."""

from __future__ import annotations

import math
import random
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

from .character import BODIES
from .rig import mirror_points
from .vectors import Vec3, X, Y, Z, add, cross, lerp, normal, scale, sub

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


def _body(style: str) -> Model:
    p = mirror_points(BODIES[style].markers)
    thick = {"human": 1.0, "toon": 1.25, "quadruped": 1.15, "bird": 0.85}[style]
    pieces: list[Piece] = []

    def limb(names: Sequence[str], radii: Sequence[float]) -> None:
        for side in (".L", ".R"):
            joints = [p[n + side] for n in names]
            for i in range(len(joints) - 1):
                pieces.append(capsule(f"{names[i]}{side}", joints[i], joints[i + 1], radii[i] * thick, radii[i + 1] * thick))

    if style in ("human", "toon"):
        pieces += _torso(p, thick)
        limb(("shoulder", "upper_arm", "elbow", "hand"), (0.03, 0.034, 0.026, 0.018))
        limb(("hand", "hand_tip"), (0.018, 0.02))
        for finger in BODIES[style].fingers:
            limb((finger, f"{finger}_tip"), (0.0085, 0.007))
        limb(("thigh", "knee", "ankle"), (0.056, 0.038, 0.026))
        limb(("heel", "ball", "toe"), (0.016, 0.02, 0.013))
        limb(("ankle", "ball"), (0.024, 0.018))
    elif style == "quadruped":
        spine = ("hips", "spine", "chest", "neck")
        for a, b, r1, r2 in zip(spine, (*spine[1:], "head"), (0.12, 0.115, 0.135, 0.085), (0.115, 0.135, 0.10, 0.06), strict=True):
            pieces.append(capsule(a, add(p[a], (0, 0, -0.06)), add(p[b], (0, 0, -0.05 if b != "head" else 0.0)), r1, r2))
        pieces += [ball("head", add(p["head"], (0, -0.03, 0)), (0.07, 0.09, 0.075)), capsule("snout", p["head"], p["head_top"], 0.055, 0.032)]
        limb(("upper_arm", "elbow", "wrist", "front_ball", "front_toe"), (0.06, 0.036, 0.024, 0.026, 0.02))
        limb(("thigh", "knee", "ankle", "ball", "toe"), (0.08, 0.044, 0.024, 0.026, 0.02))
        limb(("ear", "ear_tip"), (0.02, 0.008))
        pieces.append(capsule("tail", p["tail"], p["tail_tip"], 0.03, 0.012))
    else:
        pieces += [
            capsule("body", add(p["hips"], (0, 0.02, 0)), add(p["chest"], (0, 0, 0)), 0.09, 0.12),
            capsule("neck", p["chest"], p["head"], 0.075, 0.045), ball("head", add(p["head"], (0, -0.03, 0.01)), (0.055, 0.07, 0.055)),
            capsule("beak", add(p["head"], (0, -0.08, 0.0)), p["head_top"], 0.026, 0.006), capsule("tail", p["tail"], p["tail_tip"], 0.045, 0.02),
        ]
        limb(("shoulder", "upper_arm", "elbow", "hand", "hand_tip"), (0.04, 0.045, 0.036, 0.028, 0.012))
        limb(("thigh", "knee", "ankle", "ball", "toe"), (0.05, 0.028, 0.013, 0.014, 0.01))
    return Model(tuple(pieces), fuse={"human": 0.0065, "toon": 0.008, "quadruped": 0.0105, "bird": 0.0085}[style])


def _torso(p: Mapping[str, Vec3], thick: float) -> list[Piece]:
    top = p["head_top"][2]
    head_low = p["chin"][2]
    middle: Vec3 = (0.0, p["chin"][1] * 0.35, (top + head_low) / 2.0)
    tall = (top - head_low) / 2.0
    chest = lerp(p["chest"], p["neck"], 0.35)
    collar = lerp(p["chest"], p["neck"], 0.86)
    traps = [capsule(f"trap{side}", add(p["neck"], (0, 0, 0.012)), p[f"upper_arm{side}"], 0.026 * thick, 0.032 * thick) for side in (".L", ".R")]
    return [
        *traps,
        ball("pelvis", add(p["hips"], (0, 0, 0.004)), (0.082 * thick, 0.058 * thick, 0.058)),
        capsule("waist", p["hips"], p["chest"], 0.064 * thick, 0.068 * thick),
        ball("ribs", chest, (0.084 * thick, 0.060 * thick, 0.092)),
        ball("collar", collar, (0.085 * thick, 0.042 * thick, 0.04)),
        capsule("neck", p["neck"], p["head"], 0.030 * thick, 0.027 * thick),
        ball("head", add(middle, (0, 0, tall * 0.1)), (tall * 0.74, tall * 0.86, tall * 0.9)),
        ball("jaw", add(middle, (0, -tall * 0.2, -tall * 0.5)), (tall * 0.5, tall * 0.56, tall * 0.48)),
    ]


def _car() -> Model:
    lower = ((-2.15, 0.34), (2.1, 0.34), (2.16, 0.62), (2.1, 0.95), (0.95, 1.0), (-0.95, 0.95), (-2.05, 0.78), (-2.2, 0.55))
    cabin = ((-0.8, 0.93), (1.55, 0.95), (1.05, 1.42), (-0.05, 1.45))
    pieces = [slab("Body", lower, -0.9, 0.9, 0.07), slab("Cabin", cabin, -0.72, 0.72, 0.08)]
    for name, x, y in (("FL", 0.82, -1.35), ("FR", -0.82, -1.35), ("RL", 0.82, 1.3), ("RR", -0.82, 1.3)):
        across = 0.12
        path = [(x + s * across, y, 0.34) for s in (-1.0, -0.8, 0.8, 1.0)]
        pieces.append(tube(f"Wheel {name}", path, (0.29, 0.34, 0.34, 0.29), 32))
    return Model(tuple(pieces))


def _joined(name: str, pieces: Sequence[Piece]) -> Piece:
    """Return pieces as one, for things that never come apart. The first one's finish is used for all."""
    points: list[Vec3] = []
    faces: list[Face] = []
    for piece in pieces:
        faces += [tuple(i + len(points) for i in face) for face in piece.faces]
        points += piece.points
    return Piece(name, tuple(points), tuple(faces), pieces[0].smooth, pieces[0].bevel)


def _crate() -> Model:
    pieces = [box("Crate", (-0.46, -0.46, 0.04), (0.46, 0.46, 0.96), 0.01)]
    for axis in range(3):
        others = [a for a in range(3) if a != axis]
        for a in (0, 1):
            for b in (0, 1):
                low, high = [0.0, 0.0, 0.0], [0.0, 0.0, 0.0]
                # Only one direction of beam reaches the corners; the others end inside it.
                low[axis], high[axis] = (-0.5, 0.5) if axis == 0 else (-0.42, 0.42)
                for other, flag in zip(others, (a, b), strict=True):
                    inside, outside = 0.38, 0.5 if axis == 0 else 0.494 - 0.004 * axis
                    low[other], high[other] = (inside, outside) if flag else (-outside, -inside)
                pieces.append(box(f"Edge {len(pieces)}", (low[0], low[1], low[2] + 0.5), (high[0], high[1], high[2] + 0.5), 0.012))
    return Model((_joined("Crate", pieces),))


def _barrel() -> Model:
    heights = [i / 12 for i in range(13)]
    radii = [0.27 + 0.07 * math.sin(math.pi * h) for h in heights]
    pieces = [tube("Barrel", [(0.0, 0.0, h) for h in heights], radii, 40)]
    for i, h in enumerate((0.12, 0.34, 0.66, 0.88)):
        radius = 0.27 + 0.07 * math.sin(math.pi * h) + 0.008
        pieces.append(tube(f"Hoop {i + 1}", [(0, 0, h - 0.025), (0, 0, h + 0.025)], (radius, radius), 40))
    return Model((_joined("Barrel", pieces),))


def _stairs() -> Model:
    steps = 8
    outline = [(0.0, 0.0)]
    for i in range(steps):
        outline += [(i * 0.28, (i + 1) * 0.18), ((i + 1) * 0.28, (i + 1) * 0.18)]
    outline.append((steps * 0.28, 0.0))
    return Model((slab("Stairs", tuple(reversed(outline)), -0.6, 0.6, 0.012),))


def _gear() -> Model:
    teeth, outline = 14, []
    for tooth in range(teeth):
        for share, radius in ((0.0, 0.40), (0.22, 0.40), (0.32, 0.5), (0.68, 0.5), (0.78, 0.40)):
            angle = math.tau * (tooth + share) / teeth
            outline.append((math.cos(angle) * radius, math.sin(angle) * radius + 0.5))
    hub = tube("Hub", [(-0.14, 0.0, 0.5), (0.14, 0.0, 0.5)], (0.16, 0.16), 32)
    return Model((slab("Gear", outline, -0.08, 0.08, 0.008), hub))


def _arch() -> Model:
    outline = [(0.6, 0.0), (1.0, 0.0), (1.0, 2.6), (-1.0, 2.6), (-1.0, 0.0), (-0.6, 0.0)]
    outline += [(-math.cos(math.pi * i / 16) * 0.6, 1.4 + math.sin(math.pi * i / 16) * 0.6) for i in range(17)]
    return Model((slab("Arch", outline, -0.25, 0.25, 0.015),))


def _rock(seed: int = 7) -> Model:
    base = ball("Rock", (0.0, 0.0, 0.45), (0.62, 0.5, 0.45), 24, 36)
    chance = random.Random(seed)
    cuts = [normal((chance.uniform(-1, 1), chance.uniform(-1, 1), chance.uniform(-0.6, 1))) for _ in range(16)]
    depths = [chance.uniform(0.36, 0.48) for _ in cuts]

    def chip(point: Vec3) -> Vec3:
        # Flattening the ball against random planes gives it chipped, natural faces.
        local = sub(point, (0.0, 0.0, 0.45))
        for cut, depth in zip(cuts, depths, strict=True):
            over = local[0] * cut[0] + local[1] * cut[1] + local[2] * cut[2] - depth
            if over > 0.0:
                local = sub(local, scale(cut, over * 0.92))
        return add(local, (0.0, 0.0, 0.45))

    return Model((Piece("Rock", tuple(chip(p) for p in base.points), base.faces, False),))


def _pipe() -> Model:
    path: list[Vec3] = [(0.0, 0.0, 0.0), (0.0, 0.0, 0.7)]
    path += [(0.3 - 0.3 * math.cos(a), 0.0, 0.7 + 0.3 * math.sin(a)) for a in [math.pi / 2 * i / 12 for i in range(1, 13)]]
    path.append((1.0, 0.0, 1.0))
    pieces = [_bent("Pipe", path, 0.09), tube("Flange 1", [(0, 0, 0), (0, 0, 0.05)], (0.15, 0.15), 32), tube("Flange 2", [(0.95, 0, 1.0), (1.0, 0, 1.0)], (0.15, 0.15), 32)]
    return Model(tuple(pieces))


def _bent(name: str, path: Sequence[Vec3], radius: float, sides: int = 24) -> Piece:
    """A tube that keeps its thickness round a bend in the XZ plane."""
    points: list[Vec3] = []
    for i, center in enumerate(path):
        along = normal(sub(path[min(i + 1, len(path) - 1)], path[max(i - 1, 0)]))
        side = normal(cross(Y, along))
        for step in range(sides):
            angle = math.tau * step / sides
            points.append(add(center, add(scale(side, math.cos(angle) * radius), scale(Y, math.sin(angle) * radius))))
    template = tube(name, [scale(Z, float(i)) for i in range(len(path))], [radius] * len(path), sides)
    return Piece(name, tuple(points), template.faces)


STARTERS: Mapping[str, tuple[str, Callable[[], Model]]] = {
    "human": ("Mannequin", lambda: _body("human")),
    "toon": ("Toon body", lambda: _body("toon")),
    "quadruped": ("Four legs", lambda: _body("quadruped")),
    "bird": ("Bird", lambda: _body("bird")),
    "car": ("Car", _car),
    "crate": ("Crate", _crate),
    "barrel": ("Barrel", _barrel),
    "gear": ("Gear", _gear),
    "stairs": ("Stairs", _stairs),
    "arch": ("Arch", _arch),
    "pipe": ("Pipe", _pipe),
    "rock": ("Rock", _rock),
}
