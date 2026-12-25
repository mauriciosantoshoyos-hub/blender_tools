"""A rig as plain data. Every rigging tool makes one of these; one builder reads it."""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum

from .names import LEFT, RIGHT, flip_side
from .vectors import (
    ZERO,
    Vec3,
    Y,
    Z,
    add,
    cross,
    flatten,
    flip_x,
    length,
    lerp,
    normal,
    scale,
    signed_angle,
    sub,
)

DEFORM = "DEF-"
MECHANISM = "MCH-"
ROOT = "root"


class Layer(StrEnum):
    """The bone collection a bone goes in."""

    MAIN = "Main"
    FK = "FK"
    IK = "IK"
    FINGERS = "Fingers"
    FACE = "Face"
    PARTS = "Parts"
    DEFORM = "Deform"
    MECHANISM = "Mechanism"


HIDDEN_LAYERS = frozenset({Layer.DEFORM, Layer.MECHANISM})


class Shape(StrEnum):
    """The outline drawn for a control."""

    NONE = "none"
    CIRCLE = "circle"
    SQUARE = "square"
    CUBE = "cube"
    SPHERE = "sphere"
    ARROWS = "arrows"
    DIAMOND = "diamond"
    ROOT = "root"
    PLATE = "plate"
    WHEEL = "wheel"


class Link(StrEnum):
    """What a rig constraint does. Values are Blender's constraint names."""

    COPY_ALL = "COPY_TRANSFORMS"
    COPY_ROTATION = "COPY_ROTATION"
    COPY_LOCATION = "COPY_LOCATION"
    IK = "IK"
    LIMIT_ROTATION = "LIMIT_ROTATION"
    AIM = "DAMPED_TRACK"
    STRETCH = "STRETCH_TO"
    KEEP_VOLUME = "MAINTAIN_VOLUME"


@dataclass(frozen=True, slots=True)
class Bone:
    """One bone at rest.

    `front` is the direction its Z axis faces. `free` says which parts of the
    transform an animator may change: any of "location", "rotation" and "scale".
    """

    name: str
    head: Vec3
    tail: Vec3
    front: Vec3
    parent: str = ""
    layer: Layer = Layer.MECHANISM
    shape: Shape = Shape.NONE
    size: float = 1.0
    free: tuple[str, ...] = ()
    inherit_scale: bool = True

    @property
    def deforms(self) -> bool:
        """Whether this bone moves the mesh."""
        return self.layer is Layer.DEFORM


@dataclass(frozen=True, slots=True)
class Constraint:
    """A constraint on a bone, pointing at another bone of the same rig.

    `switch` names a slider on the root control that sets the influence;
    `inverted` makes it count down instead of up. `low` and `high` are only
    for rotation limits, `chain`, `pole` and `pole_angle` only for IK.
    """

    bone: str
    link: Link
    target: str = ""
    influence: float = 1.0
    switch: str = ""
    inverted: bool = False
    local: bool = False
    additive: bool = False
    axes: str = "XYZ"
    chain: int = 0
    pole: str = ""
    pole_angle: float = 0.0
    low: Vec3 = ZERO
    high: Vec3 = ZERO


@dataclass(frozen=True, slots=True)
class Switch:
    """A slider from 0 to 1 on a control."""

    name: str
    default: float
    label: str
    owner: str = ROOT


@dataclass(frozen=True, slots=True)
class Drive:
    """A bone moved by sliders.

    `path` is "location" or "rotation_euler" and `axis` counts from 0, both in
    the bone's own space. `parts` says how far each slider takes it. The
    sliders are on the control `owner`.
    """

    bone: str
    path: str
    axis: int
    parts: tuple[tuple[str, float], ...]
    owner: str


@dataclass(frozen=True, slots=True)
class Limb:
    """What IK/FK matching needs to know about one arm or leg.

    `fk` and `ik` run from the top of the limb down. `reset` are controls that
    must go back to zero before matching IK to FK.
    """

    name: str
    switch: str
    fk: tuple[str, ...]
    ik: tuple[str, ...]
    handle: str
    pole: str
    reset: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class RigSpec:
    """Everything needed to build a rig. Parents come before their children."""

    bones: tuple[Bone, ...]
    constraints: tuple[Constraint, ...] = ()
    switches: tuple[Switch, ...] = ()
    limbs: tuple[Limb, ...] = ()
    size: float = 1.0
    drives: tuple[Drive, ...] = ()


def join(size: float, *parts: RigSpec) -> RigSpec:
    """Put several pieces of a rig together.

    Args:
        size: The height or length of the whole thing.
        parts: The pieces, in an order that keeps parents before children.
    """
    return RigSpec(
        bones=tuple(b for part in parts for b in part.bones),
        constraints=tuple(c for part in parts for c in part.constraints),
        switches=tuple(s for part in parts for s in part.switches),
        limbs=tuple(limb for part in parts for limb in part.limbs),
        size=size,
        drives=tuple(d for part in parts for d in part.drives),
    )


def check(spec: RigSpec) -> tuple[str, ...]:
    """Return a sentence for every mistake in a rig, or nothing when it's sound.

    Args:
        spec: The rig to check for repeated names, missing parents or targets,
            and bones too short to exist.
    """
    seen: set[str] = set()
    found: list[str] = []
    for bone in spec.bones:
        if bone.name in seen:
            found.append(f"Two bones are called {bone.name}")
        if bone.parent and bone.parent not in seen:
            found.append(f"{bone.name} comes before its parent {bone.parent}")
        if length(sub(bone.tail, bone.head)) < 1e-5:
            found.append(f"{bone.name} has no length")
        seen.add(bone.name)
    switches = {switch.name for switch in spec.switches}
    for item in spec.constraints:
        missing = [n for n in (item.bone, item.target, item.pole) if n and n not in seen]
        found.extend(f"{item.bone} points at missing bone {name}" for name in missing)
        if item.switch and item.switch not in switches:
            found.append(f"{item.bone} uses missing slider {item.switch}")
    for drive in spec.drives:
        found.extend(f"{drive.bone} uses missing slider {name}" for name, _ in drive.parts if name not in switches)
        found.extend(f"{drive.bone} points at missing bone {name}" for name in (drive.bone, drive.owner) if name not in seen)
    return tuple(found)


def x_axis(head: Vec3, tail: Vec3, front: Vec3) -> Vec3:
    """Return the X axis of a bone whose Z axis faces front."""
    along = normal(sub(tail, head))
    return normal(cross(along, normal(flatten(front, along), fallback=_any_side(along))))


def _any_side(along: Vec3) -> Vec3:
    return normal(flatten(Y if abs(along[2]) > 0.9 else Z, along))


def pole_angle(root: Vec3, joint: Vec3, tip: Vec3, front: Vec3, pole: Vec3) -> float:
    """Return the IK pole angle that keeps a limb exactly where it rests.

    Args:
        root: Top of the first bone.
        joint: The elbow or knee.
        tip: The wrist or ankle.
        front: The direction the first bone's Z axis faces.
        pole: Where the pole control sits.
    """
    along = normal(sub(joint, root))
    side = cross(sub(tip, root), sub(pole, root))
    # Blender counts this angle the other way round from the usual convention.
    return -signed_angle(x_axis(root, joint, front), cross(side, sub(joint, root)), along)


def pole_position(root: Vec3, joint: Vec3, tip: Vec3, reach: float, fallback: Vec3) -> Vec3:
    """Return where a pole control goes for a bent limb.

    Args:
        root: Top of the limb.
        joint: The elbow or knee.
        tip: The wrist or ankle.
        reach: How far the pole sits from the joint.
        fallback: The way a perfectly straight limb should bend.
    """
    along = normal(sub(tip, root))
    bend = flatten(sub(joint, root), along)
    direction = normal(bend) if length(bend) > length(sub(tip, root)) * 1e-3 else fallback
    return add(joint, scale(direction, reach))


def bend_slightly(root: Vec3, joint: Vec3, tip: Vec3, toward: Vec3) -> Vec3:
    """Return a joint position that isn't perfectly straight.

    IK can't tell which way a dead-straight limb should fold, so a straight one
    gets a bend too small to see.

    Args:
        root: Top of the limb.
        joint: The elbow or knee.
        tip: The wrist or ankle.
        toward: The way it should fold.
    """
    span = sub(tip, root)
    along = normal(span)
    needed = length(span) * 0.01
    bend = flatten(sub(joint, root), along)
    direction = normal(flatten(toward, along))
    if length(bend) >= needed and (bend[0] * direction[0] + bend[1] * direction[1] + bend[2] * direction[2]) > 0:
        return joint
    return add(sub(joint, bend), scale(direction, needed))


def mirror_points(points: Mapping[str, Vec3]) -> dict[str, Vec3]:
    """Fill in missing right-side points by mirroring the left ones.

    Args:
        points: Marker positions by name. A `.R` marker that's already there wins.
    """
    mirrored = {flip_side(n): flip_x(p) for n, p in points.items() if n.endswith(LEFT)}
    return {**mirrored, **points}


def deform_for(control: Bone, parent: str) -> tuple[Bone, Constraint]:
    """Return a mesh-moving bone that follows a control, and what ties it there.

    Args:
        control: The control to follow.
        parent: The deform bone above it, so the exported skeleton is a clean tree.
    """
    name = DEFORM + control.name
    bone = Bone(name, control.head, control.tail, control.front, parent, Layer.DEFORM)
    return bone, Constraint(name, Link.COPY_ALL, control.name)


def chain(
    names: tuple[str, ...],
    points: tuple[Vec3, ...],
    front: Vec3,
    parent: str,
    deform_parent: str,
    layer: Layer,
    shape: Shape = Shape.CIRCLE,
    size: float = 1.0,
) -> RigSpec:
    """Return a simple chain of controls, each moving its piece of the mesh.

    Args:
        names: One name per bone.
        points: One more point than names: every joint, then the end.
        front: The way the bones' Z axes face.
        parent: Control the chain hangs from.
        deform_parent: Deform bone the chain hangs from.
        layer: Bone collection for the controls.
        shape: Outline for the controls.
        size: Outline size next to the bone's length.
    """
    bones: list[Bone] = []
    ties: list[Constraint] = []
    for index, name in enumerate(names):
        above = names[index - 1] if index else parent
        deform_above = DEFORM + names[index - 1] if index else deform_parent
        head, tail = points[index], points[index + 1]
        free = ("location", "rotation", "scale") if index == 0 else ("rotation", "scale")
        control = Bone(name, head, tail, front, above, layer, shape, size, free)
        deform, tie = deform_for(control, deform_above)
        bones.extend((control, deform))
        ties.append(tie)
    return RigSpec(tuple(bones), tuple(ties))


def root_bone(at: Vec3, size: float) -> Bone:
    """Return the control that moves the whole rig.

    Args:
        at: Where it sits, normally on the ground under the middle.
        size: Its length, which also sets how big its outline is.
    """
    free = ("location", "rotation", "scale")
    # Pointing backward puts +Y behind the rig, the way Blender characters face -Y.
    return Bone(ROOT, at, add(at, (0.0, size, 0.0)), Z, "", Layer.MAIN, Shape.ROOT, 1.0, free)


def points_between(start: Vec3, end: Vec3, count: int) -> tuple[Vec3, ...]:
    """Return evenly spaced points from start to end, count + 1 of them."""
    return tuple(lerp(start, end, i / count) for i in range(count + 1))


def degrees(x: float, y: float = 0.0, z: float = 0.0) -> Vec3:
    """Return three angles in radians from degrees."""
    return (math.radians(x), math.radians(y), math.radians(z))


def both_sides(name: str) -> tuple[str, str]:
    """Return the left and right version of a name."""
    return name + LEFT, name + RIGHT
