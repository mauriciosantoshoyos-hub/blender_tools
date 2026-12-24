"""Prop rigs: hinges, drawers, chains, pistons, spinners and bouncy things."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from .parts import Part, Slot
from .result import Err, Ok, Problem, Result
from .rig import (
    DEFORM,
    ROOT,
    Bone,
    Constraint,
    Layer,
    Link,
    RigSpec,
    Shape,
    chain,
    check,
    deform_for,
    join,
    points_between,
    root_bone,
)
from .vectors import Vec3, X, Y, Z, add, distance, lerp, normal, scale, sub


@dataclass(frozen=True, slots=True)
class PropPlan:
    """A prop type. `needs_parts` is the fewest separate pieces it works on."""

    label: str
    hint: str
    needs_parts: int = 1


PROPS: Mapping[str, PropPlan] = {
    "simple": PropPlan("Simple", "One control that moves, turns and scales it"),
    "parts": PropPlan("Every part", "A control for each separate piece", 2),
    "hinge": PropPlan("Hinge", "Doors, lids and laptops"),
    "slider": PropPlan("Slider", "Drawers and sliding doors"),
    "spinner": PropPlan("Spinner", "Fans, gears and wheels"),
    "chain": PropPlan("Rope or chain", "A bendy run of controls"),
    "piston": PropPlan("Piston", "Two halves that stay lined up", 2),
    "bouncy": PropPlan("Bouncy", "Squash and stretch that keeps its volume"),
}


@dataclass(frozen=True, slots=True)
class PropRig:
    """What gets saved for a prop: its type, a start and an end point, and its parts."""

    style: str
    start: Vec3
    end: Vec3
    low: Vec3
    high: Vec3
    parts: tuple[Part, ...] = ()
    count: int = 8


def plan_prop(style: str, parts: Sequence[Part]) -> Result[PropRig]:
    """Work out where a prop's hinge, ends or center should be.

    Args:
        style: A key of `PROPS`.
        parts: The prop's separate pieces.

    Returns:
        The layout, or an error when the type is unknown or needs more pieces.
    """
    plan = PROPS.get(style)
    if plan is None:
        return Err(Problem.NOT_FOUND, f"There is no prop type called {style}")
    if not parts:
        return Err(Problem.WRONG_SELECTION, "Select the prop's mesh first")
    if len(parts) < plan.needs_parts:
        return Err(Problem.WRONG_SELECTION, f"{plan.label} needs at least {plan.needs_parts} separate parts")
    low = (min(p.low[0] for p in parts), min(p.low[1] for p in parts), min(p.low[2] for p in parts))
    high = (max(p.high[0] for p in parts), max(p.high[1] for p in parts), max(p.high[2] for p in parts))
    start, end = _ends(style, parts, low, high)
    if distance(start, end) < 1e-6:
        return Err(Problem.INVALID_INPUT, "This prop has no size")
    return Ok(PropRig(style, start, end, low, high, tuple(parts)))


def _ends(style: str, parts: Sequence[Part], low: Vec3, high: Vec3) -> tuple[Vec3, Vec3]:
    size, middle = sub(high, low), lerp(low, high, 0.5)
    if style == "hinge":
        # Tall things hinge like a door, on an upright edge; flat ones like a lid, along the back.
        if size[2] >= max(size[0], size[1]) * 0.8:
            return (low[0], middle[1], low[2]), (low[0], middle[1], high[2])
        return (low[0], high[1], low[2]), (high[0], high[1], low[2])
    if style == "slider":
        return middle, add(middle, (0.0, -max(size[1], max(size) * 0.2), 0.0))
    if style == "spinner":
        thin = min(range(3), key=lambda i: size[i])
        return middle, add(middle, scale((X, Y, Z)[thin], max(size) * 0.5))
    if style == "piston":
        first, second = _two_biggest(parts)
        return first.center, second.center
    if style == "chain":
        long = max(range(3), key=lambda i: size[i])
        top, bottom = [middle[0], middle[1], middle[2]], [middle[0], middle[1], middle[2]]
        top[long], bottom[long] = high[long], low[long]
        return (top[0], top[1], top[2]), (bottom[0], bottom[1], bottom[2])
    return (middle[0], middle[1], low[2]), (middle[0], middle[1], max(high[2], low[2] + max(size) * 0.1))


def _two_biggest(parts: Sequence[Part]) -> tuple[Part, Part]:
    ordered = sorted(parts, key=lambda p: -(p.size[0] + p.size[1] + p.size[2]))
    return ordered[0], ordered[1]


def build_prop(rig: PropRig) -> Result[RigSpec]:
    """Turn a prop's layout into a rig.

    Args:
        rig: The prop's type, points and pieces.

    Returns:
        The rig, or an error when the type is unknown or two points coincide.
    """
    if rig.style not in PROPS:
        return Err(Problem.NOT_FOUND, f"There is no prop type called {rig.style}")
    size = max(sub(rig.high, rig.low))
    middle = lerp(rig.low, rig.high, 0.5)
    root = RigSpec((root_bone((middle[0], middle[1], rig.low[2]), size * 0.4),))
    spec = join(size, root, _moving(rig, size))
    mistakes = check(spec)
    return Err(Problem.INVALID_INPUT, mistakes[0]) if mistakes else Ok(spec)


def _single(name: str, head: Vec3, tail: Vec3, shape: Shape, size: float, free: tuple[str, ...], parent: str = ROOT) -> RigSpec:
    along = normal(sub(tail, head))
    front = Z if abs(along[2]) < 0.9 else (0.0, -1.0, 0.0)
    control = Bone(name, head, tail, front, parent, Layer.MAIN, shape, size, free)
    deform, tie = deform_for(control, "")
    return RigSpec((control, deform), (tie,))


def _moving(rig: PropRig, size: float) -> RigSpec:
    base = _single("base", rig.start, add(rig.start, (0.0, size * 0.2, 0.0)), Shape.NONE, 1.0, ())
    if rig.style == "hinge":
        return join(size, base, _single("hinge", rig.start, rig.end, Shape.CIRCLE, 0.5, ("rotation",)))
    if rig.style == "slider":
        return join(size, base, _single("slider", rig.start, rig.end, Shape.ARROWS, 1.0, ("location",)))
    if rig.style == "spinner":
        return join(size, base, _single("spinner", rig.start, rig.end, Shape.CIRCLE, 1.4, ("rotation",)))
    if rig.style == "chain":
        return _rope(rig)
    if rig.style == "piston":
        return _piston(rig, size)
    if rig.style == "bouncy":
        return _bouncy(rig)
    if rig.style == "parts":
        names = part_names(rig.parts)
        return join(size, *(_part(p, n, size) for p, n in zip(rig.parts, names, strict=True)))
    return _single("main", rig.start, rig.end, Shape.CUBE, 1.0, ("location", "rotation", "scale"))


def part_names(parts: Sequence[Part]) -> tuple[str, ...]:
    """Return a control name for each part, numbered where names repeat."""
    names: list[str] = []
    for part in parts:
        base = part.name.replace(".", "_") or "part"
        tries = (f"{base}_{i}" if i else base for i in range(len(parts) + 1))
        names.append(next(n for n in tries if n not in names and n != ROOT))
    return tuple(names)


def _part(part: Part, name: str, size: float) -> RigSpec:
    tall = max(max(part.size) * 0.6, size * 0.02)
    return _single(name, part.center, add(part.center, (0.0, tall, 0.0)), Shape.CUBE, 0.6, ("location", "rotation", "scale"))


def _rope(rig: PropRig) -> RigSpec:
    names = tuple(f"link_{i + 1}" for i in range(rig.count))
    along = normal(sub(rig.end, rig.start))
    front = (0.0, -1.0, 0.0) if abs(along[2]) > 0.8 else Z
    return chain(names, points_between(rig.start, rig.end, rig.count), front, ROOT, "", Layer.MAIN)


def _piston(rig: PropRig, size: float) -> RigSpec:
    """Two halves that always point at each other, however their ends move."""
    middle = lerp(rig.start, rig.end, 0.5)
    front = Z if abs(normal(sub(rig.end, rig.start))[2]) < 0.9 else Y
    small = (0.0, size * 0.12, 0.0)
    bones: list[Bone] = []
    ties: list[Constraint] = []
    ends = (("bottom", rig.start), ("top", rig.end))
    for name, at in ends:
        bones.append(Bone(f"{name}_end", at, add(at, small), Z, ROOT, Layer.MAIN, Shape.CUBE, 1.0, ("location",)))
    for (name, at), other in zip(ends, ("top", "bottom"), strict=True):
        bones.append(Bone(f"{DEFORM}{name}", at, middle, front, f"{name}_end", Layer.DEFORM))
        ties.append(Constraint(f"{DEFORM}{name}", Link.AIM, f"{other}_end"))
    return RigSpec(tuple(bones), tuple(ties))


def _bouncy(rig: PropRig) -> RigSpec:
    height = distance(rig.start, rig.end)
    over = add(rig.end, (0.0, 0.0, height * 0.05))
    front: Vec3 = (0.0, -1.0, 0.0)
    main = Bone("main", rig.start, add(rig.start, (0.0, height * 0.4, 0.0)), Z, ROOT, Layer.MAIN, Shape.CIRCLE, 1.5, ("location", "rotation"))
    top = Bone("squash", rig.end, over, front, "main", Layer.MAIN, Shape.SPHERE, 3.0, ("location",))
    body = Bone(f"{DEFORM}body", rig.start, rig.end, front, "main", Layer.DEFORM)
    return RigSpec((main, top, body), (Constraint(body.name, Link.STRETCH, "squash"),))


def slots(rig: PropRig) -> tuple[tuple[Slot, ...], str]:
    """Return where the prop's pieces can attach, and the bone for the rest.

    Args:
        rig: The prop's layout. Ropes and bouncy props bend, so their pieces
            aren't rigid and this isn't used for them.
    """
    if rig.style == "parts":
        names = part_names(rig.parts)
        pairs = zip(rig.parts, names, strict=True)
        return tuple(Slot(DEFORM + name, part.center, 1e-3 + max(part.size)) for part, name in pairs), DEFORM + names[0]
    if rig.style == "piston":
        first, second = _two_biggest(rig.parts)
        reach = distance(first.center, second.center) * 0.5
        return (Slot(f"{DEFORM}bottom", first.center, reach), Slot(f"{DEFORM}top", second.center, reach)), f"{DEFORM}bottom"
    moving = {"hinge": "hinge", "slider": "slider", "spinner": "spinner"}.get(rig.style)
    if moving is None:
        return (), f"{DEFORM}main"
    fixed = Slot(f"{DEFORM}base", rig.start, 0.0, ("frame", "base", "fixed", "stand", "cabinet"))
    return (fixed,), DEFORM + moving


BENDS = frozenset({"chain", "bouncy"})
