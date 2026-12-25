"""Character rigs: body types, marker fitting, and the rig made from the markers."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace

from .expressions import BROW_IN, BROW_OUT, EYE_CONTROLS, LID_LOW, LID_TOP, USUAL_EXPRESSIONS, Expression, face_moves
from .lips import CORNER, LOW, TONGUE, TOP, eye_size, eye_spots, place_of
from .mouth import USUAL, MouthShape, lip_moves, words_for
from .names import LEFT, RIGHT
from .result import Err, Ok, Problem, Result
from .rig import (
    DEFORM,
    MECHANISM,
    ROOT,
    Bone,
    Constraint,
    Drive,
    Layer,
    Limb,
    Link,
    RigSpec,
    Shape,
    Switch,
    bend_slightly,
    chain,
    check,
    deform_for,
    degrees,
    join,
    mirror_points,
    points_between,
    pole_angle,
    pole_position,
    root_bone,
)
from .vectors import (
    ZERO,
    Vec3,
    Y,
    Z,
    add,
    bounds,
    cross,
    distance,
    flip_x,
    lerp,
    normal,
    rotate,
    scale,
    signed_angle,
    sub,
)

FORWARD: Vec3 = (0.0, -1.0, 0.0)


@dataclass(frozen=True, slots=True)
class LimbPlan:
    """An arm or leg. `joints` are its markers from top to tip, without a side.

    `folds` is the way the middle joint points. `heel` is the marker the foot
    rocks back on; empty for hands. `anchor` is the control it hangs from.
    """

    name: str
    bones: tuple[str, ...]
    joints: tuple[str, ...]
    folds: Vec3
    anchor: str
    use_ik: bool
    heel: str = ""
    collar: str = ""


@dataclass(frozen=True, slots=True)
class ChainPlan:
    """A tail, ear or similar: a run of bones between two markers."""

    name: str
    start: str
    end: str
    count: int
    anchor: str
    sided: bool = False


@dataclass(frozen=True, slots=True)
class BodyPlan:
    """A body type. Marker positions are for a character 1 unit tall facing -Y.

    `extent` is the usual width and length next to the height; zero means the
    body only scales with height.
    """

    label: str
    markers: Mapping[str, Vec3]
    spine: tuple[tuple[str, str], ...]
    spine_end: str
    limbs: tuple[LimbPlan, ...]
    chains: tuple[ChainPlan, ...] = ()
    fingers: tuple[str, ...] = ()
    extent: tuple[float, float] = (0.0, 0.0)


@dataclass(frozen=True, slots=True)
class CharacterRig:
    """What gets saved for a character: its body type and where the markers are."""

    body: str
    markers: Mapping[str, Vec3]
    fingers: bool = True
    face: bool = True
    # Kept in the file so a rig fits a character of another height.
    height: float = 1.0
    notes: str = field(default="")
    # Empty for no lips, "own" for a mouth that's part of the mesh, "simple" for one these tools made.
    mouth: str = ""
    # Its mouth shapes; the usual ones when there are none.
    shapes: tuple[MouthShape, ...] = ()
    # And its expressions.
    expressions: tuple[Expression, ...] = ()


_ARM = LimbPlan(
    "arm", ("upper_arm", "forearm", "hand"), ("upper_arm", "elbow", "hand", "hand_tip"),
    Y, "chest", False, collar="shoulder",
)
_LEG = LimbPlan(
    "leg", ("thigh", "shin", "foot", "toe"), ("thigh", "knee", "ankle", "ball", "toe"),
    FORWARD, "hips", True, heel="heel",
)
_SPINE = (("hips", "hips"), ("spine", "spine"), ("chest", "chest"), ("neck", "neck"), ("head", "head"))

_HUMAN_CORE: Mapping[str, Vec3] = {
    "hips": (0.0, 0.0, 0.53), "spine": (0.0, -0.005, 0.60), "chest": (0.0, 0.0, 0.70),
    "neck": (0.0, 0.015, 0.83), "head": (0.0, 0.0, 0.875), "head_top": (0.0, 0.0, 1.0),
    "thigh.L": (0.052, 0.0, 0.51), "knee.L": (0.056, -0.008, 0.28), "ankle.L": (0.06, 0.012, 0.055),
    "ball.L": (0.062, -0.055, 0.014), "toe.L": (0.062, -0.095, 0.012), "heel.L": (0.06, 0.035, 0.0),
    "eye.L": (0.018, -0.048, 0.93), "jaw": (0.0, -0.01, 0.905), "chin": (0.0, -0.055, 0.882),
}


def _human_arm(tip_drop: float) -> dict[str, Vec3]:
    """Arm and finger markers, turned down from a T-pose by an angle in radians."""
    pivot: Vec3 = (0.10, 0.005, 0.805)
    straight: dict[str, Vec3] = {
        "shoulder.L": (0.018, 0.0, 0.80), "elbow.L": (0.265, 0.012, 0.805),
        "hand.L": (0.415, 0.005, 0.805), "hand_tip.L": (0.465, 0.005, 0.805),
        "thumb.L": (0.435, -0.018, 0.80), "thumb_tip.L": (0.478, -0.048, 0.795),
        "index.L": (0.468, -0.018, 0.807), "index_tip.L": (0.52, -0.022, 0.805),
        "middle.L": (0.47, -0.004, 0.809), "middle_tip.L": (0.528, -0.004, 0.806),
        "ring.L": (0.467, 0.010, 0.807), "ring_tip.L": (0.518, 0.012, 0.804),
        "pinky.L": (0.462, 0.022, 0.803), "pinky_tip.L": (0.502, 0.026, 0.801),
    }
    turned = {n: add(pivot, rotate(sub(p, pivot), Y, tip_drop)) for n, p in straight.items()}
    return {**turned, "shoulder.L": straight["shoulder.L"], "upper_arm.L": pivot}


_FINGERS = ("thumb", "index", "middle", "ring", "pinky")

BODIES: Mapping[str, BodyPlan] = {
    "human": BodyPlan("Human", {**_HUMAN_CORE, **_human_arm(0.75)}, _SPINE, "head_top", (_ARM, _LEG), (), _FINGERS),
    "toon": BodyPlan(
        "Toon",
        {
            **{n: (p[0] * 1.25, p[1] * 1.3, p[2] * 0.72) for n, p in {**_HUMAN_CORE, **_human_arm(0.6)}.items()},
            "head": (0.0, 0.0, 0.62), "head_top": (0.0, 0.0, 1.0), "jaw": (0.0, -0.03, 0.68),
            "chin": (0.0, -0.13, 0.65), "eye.L": (0.07, -0.13, 0.78),
        },
        _SPINE, "head_top", (_ARM, _LEG), (), _FINGERS,
    ),
    "quadruped": BodyPlan(
        "Four legs",
        {
            "hips": (0.0, 0.45, 0.74), "spine": (0.0, 0.20, 0.76), "chest": (0.0, -0.12, 0.74),
            "neck": (0.0, -0.40, 0.78), "head": (0.0, -0.60, 0.95), "head_top": (0.0, -0.86, 0.90),
            "upper_arm.L": (0.09, -0.32, 0.62), "elbow.L": (0.10, -0.22, 0.42), "wrist.L": (0.10, -0.27, 0.20),
            "front_ball.L": (0.10, -0.29, 0.045), "front_toe.L": (0.10, -0.37, 0.02), "front_heel.L": (0.10, -0.27, 0.0),
            "thigh.L": (0.09, 0.42, 0.66), "knee.L": (0.10, 0.28, 0.44), "ankle.L": (0.10, 0.50, 0.23),
            "ball.L": (0.10, 0.45, 0.045), "toe.L": (0.10, 0.36, 0.02), "heel.L": (0.10, 0.47, 0.0),
            "tail": (0.0, 0.52, 0.74), "tail_tip": (0.0, 0.92, 0.48),
            "ear.L": (0.04, -0.60, 1.0), "ear_tip.L": (0.06, -0.58, 1.10),
            "eye.L": (0.045, -0.70, 0.96), "jaw": (0.0, -0.66, 0.90), "chin": (0.0, -0.84, 0.86),
        },
        _SPINE, "head_top",
        (
            LimbPlan("front_leg", ("upper_arm", "forearm", "front_foot", "front_toe"),
                     ("upper_arm", "elbow", "wrist", "front_ball", "front_toe"), Y, "chest", True, heel="front_heel"),
            _LEG,
        ),
        (ChainPlan("tail", "tail", "tail_tip", 5, "hips"), ChainPlan("ear", "ear", "ear_tip", 2, "head", True)),
        extent=(0.32, 1.78),
    ),
    "bird": BodyPlan(
        "Bird",
        {
            "hips": (0.0, 0.10, 0.50), "spine": (0.0, 0.0, 0.54), "chest": (0.0, -0.12, 0.60),
            "neck": (0.0, -0.22, 0.70), "head": (0.0, -0.26, 0.86), "head_top": (0.0, -0.44, 0.88),
            "shoulder.L": (0.02, -0.14, 0.66), "upper_arm.L": (0.09, -0.12, 0.67), "elbow.L": (0.34, 0.03, 0.67),
            "hand.L": (0.62, -0.06, 0.67), "hand_tip.L": (0.98, 0.04, 0.66),
            "thigh.L": (0.06, 0.06, 0.44), "knee.L": (0.07, -0.05, 0.32), "ankle.L": (0.07, 0.07, 0.17),
            "ball.L": (0.07, 0.02, 0.02), "toe.L": (0.07, -0.09, 0.01), "heel.L": (0.07, 0.05, 0.0),
            "tail": (0.0, 0.18, 0.50), "tail_tip": (0.0, 0.46, 0.45),
            "eye.L": (0.03, -0.32, 0.90), "jaw": (0.0, -0.30, 0.845), "chin": (0.0, -0.43, 0.85),
        },
        _SPINE, "head_top", (_ARM, _LEG), (ChainPlan("tail", "tail", "tail_tip", 2, "hips"),),
        extent=(1.96, 0.9),
    ),
}


def place_markers(body: str, vertices: Sequence[Vec3]) -> Result[CharacterRig]:
    """Fit a body type's markers to a character mesh.

    Args:
        body: A key of `BODIES`.
        vertices: The mesh's points, with Z up and the character facing -Y.

    Returns:
        A character ready for small marker corrections, or an error when the
        body type is unknown or the mesh is empty or flat.
    """
    plan = BODIES.get(body)
    if plan is None:
        return Err(Problem.NOT_FOUND, f"There is no body type called {body}")
    if not vertices:
        return Err(Problem.WRONG_SELECTION, "Select the character's mesh first")
    low, high = bounds(vertices)
    height = high[2] - low[2]
    if height < 1e-4:
        return Err(Problem.INVALID_INPUT, "This mesh is flat; a character needs some height")
    center = ((low[0] + high[0]) / 2.0, (low[1] + high[1]) / 2.0)
    wide = (high[0] - low[0]) / plan.extent[0] if plan.extent[0] else height
    deep = (high[1] - low[1]) / plan.extent[1] if plan.extent[1] else height
    markers = {n: (center[0] + p[0] * wide, center[1] + p[1] * deep, low[2] + p[2] * height) for n, p in plan.markers.items()}
    if not plan.extent[0]:
        markers = _aim_arm(markers, vertices, center[0])
    return Ok(CharacterRig(body, markers, height=height))


def _aim_arm(markers: Mapping[str, Vec3], vertices: Sequence[Vec3], middle: float) -> dict[str, Vec3]:
    """Turn and stretch the arm markers so the fingertips meet the mesh's own."""
    pivot = markers["upper_arm.L"]
    reach = max(point[0] for point in vertices)
    if reach - middle < (pivot[0] - middle) * 1.5:
        return dict(markers)
    edge = reach - (reach - middle) * 0.02
    ends = [p for p in vertices if p[0] >= edge]
    tip = scale(tuple_sum(ends), 1.0 / len(ends))
    old, new = sub(markers["middle_tip.L"], pivot), sub(tip, pivot)
    # Only the angle seen from the front changes; the markers keep their own depth.
    turn = signed_angle((old[0], 0.0, old[2]), (new[0], 0.0, new[2]), Y)
    stretch = distance(ZERO, (new[0], 0.0, new[2])) / distance(ZERO, (old[0], 0.0, old[2]))
    names = ("elbow", "hand", "hand_tip", *_FINGERS, *(f"{finger}_tip" for finger in _FINGERS))
    moved = {f"{n}.L": add(pivot, scale(rotate(sub(markers[f"{n}.L"], pivot), Y, turn), stretch)) for n in names}
    return {**markers, **moved}


def tuple_sum(points: Sequence[Vec3]) -> Vec3:
    """Return the sum of some points."""
    return (sum(p[0] for p in points), sum(p[1] for p in points), sum(p[2] for p in points))


def build_character(rig: CharacterRig) -> Result[RigSpec]:
    """Turn a character's markers into a full animation rig.

    Args:
        rig: The body type and marker positions. Right-side markers that are
            missing mirror the left ones.

    Returns:
        The rig, or an error naming the markers that are missing or on top of
        each other.
    """
    plan = BODIES.get(rig.body)
    if plan is None:
        return Err(Problem.NOT_FOUND, f"There is no body type called {rig.body}")
    points = mirror_points(rig.markers)
    missing = sorted(set(mirror_points(plan.markers)) - set(points))
    if missing:
        return Err(Problem.INVALID_INPUT, f"These markers are missing: {', '.join(missing)}")
    height = max(p[2] for p in points.values()) - min(p[2] for p in points.values())
    floor = min(points["heel.L"][2], points["heel.R"][2])
    parts = [_body(plan, points, height, floor)]
    for limb in plan.limbs:
        parts += [_limb(limb, side, points, height) for side in (LEFT, RIGHT)]
    parts += [_tail(item, side, points) for item in plan.chains for side in ((LEFT, RIGHT) if item.sided else ("",))]
    if rig.fingers and plan.fingers:
        limbs = join(height, *parts)
        parts += [_hand_follow(side, limbs) for side in (LEFT, RIGHT)]
        parts += [_finger(name, side, points) for name in plan.fingers for side in (LEFT, RIGHT)]
    if rig.face:
        parts.append(_face(points, height))
        if rig.mouth:
            around = mirror_points({**eye_spots(points), **points})
            parts = [*parts[:-1], _talking_face(parts[-1], around, height, rig)]
    spec = join(height, *parts)
    mistakes = check(spec)
    if mistakes:
        return Err(Problem.INVALID_INPUT, f"Some markers are in the same place. {mistakes[0]}")
    return Ok(spec)


def _body(plan: BodyPlan, points: Mapping[str, Vec3], height: float, floor: float) -> RigSpec:
    """Root, torso and spine. Hips and spine both hang from the torso control."""
    hips = points["hips"]
    root = root_bone((hips[0], hips[1], floor), height * 0.3)
    everything = ("location", "rotation")
    torso = Bone("torso", hips, add(hips, (0.0, height * 0.12, 0.0)), Z, ROOT, Layer.MAIN, Shape.PLATE, 2.2, everything)
    joints = (*tuple(points[marker] for _, marker in plan.spine), points[plan.spine_end])
    bones, ties = [root, torso], []
    upright = abs(joints[-1][2] - joints[0][2]) > abs(joints[-1][1] - joints[0][1])
    front = FORWARD if upright else Z
    above, deform_above = "torso", ""
    for index, (name, _) in enumerate(plan.spine):
        free = everything if name in ("hips", "head") else ("rotation",)
        control = Bone(name, joints[index], joints[index + 1], front, above, Layer.MAIN, Shape.CIRCLE, 1.0, free)
        deform, tie = deform_for(control, deform_above)
        bones += [control, deform]
        ties.append(tie)
        # The hips turn on their own, so the spine starts again from the torso.
        above, deform_above = ("torso" if name == "hips" else name), deform.name
    return RigSpec(tuple(bones), tuple(ties))


def _limb(plan: LimbPlan, side: str, points: Mapping[str, Vec3], height: float) -> RigSpec:
    """An arm or leg with FK controls, an IK handle and a slider between them."""
    joints = [points[name + side] for name in plan.joints]
    joints[1] = bend_slightly(joints[0], joints[1], joints[2], plan.folds)
    # The bend axis is the bones' X axis, so every joint folds around X.
    bend = normal(cross(sub(joints[1], joints[0]), sub(joints[2], joints[1])))
    names = [name + side for name in plan.bones]
    fronts = _limb_fronts(joints, bend, bool(plan.heel))
    collar = _collar(plan, side, points, joints[0], height) if plan.collar else RigSpec(())
    anchor = plan.collar + side if plan.collar else plan.anchor
    fk = _limb_fk(names, joints, fronts, anchor)
    ik, handle, _target = _limb_ik(plan, side, names, joints, fronts, anchor, points, height)
    switch = f"{plan.name}_ik{side}"
    ties: list[Constraint] = []
    deforms: list[Bone] = []
    for index, name in enumerate(names):
        above = DEFORM + (names[index - 1] if index else anchor)
        deforms.append(Bone(DEFORM + name, joints[index], joints[index + 1], fronts[index], above, Layer.DEFORM))
        ties.append(Constraint(DEFORM + name, Link.COPY_ALL, f"{name[:-2]}_fk{side}"))
        ties.append(Constraint(DEFORM + name, Link.COPY_ALL, f"{MECHANISM}{name[:-2]}_ik{side}", switch=switch))
    label = f"{plan.name.replace('_', ' ').capitalize()} {'left' if side == LEFT else 'right'}"
    resets = (f"{plan.name}_roll{side}", f"{plan.bones[-1]}_ik{side}") if plan.heel else ()
    limb = Limb(
        plan.name + side, switch, tuple(f"{n[:-2]}_fk{side}" for n in names),
        tuple(f"{MECHANISM}{n[:-2]}_ik{side}" for n in names), handle, f"{plan.name}_pole{side}", resets,
    )
    own = RigSpec(fk.bones + ik.bones + tuple(deforms), fk.constraints + ik.constraints + tuple(ties),
                  (Switch(switch, 1.0 if plan.use_ik else 0.0, label),), (limb,))
    return join(height, collar, own)


def _limb_fronts(joints: Sequence[Vec3], bend: Vec3, foot: bool) -> list[Vec3]:
    fronts = []
    for index in range(len(joints) - 1):
        along = normal(sub(joints[index + 1], joints[index]))
        fronts.append(Z if foot and index >= 2 else normal(cross(bend, along)))
    return fronts


def _collar(plan: LimbPlan, side: str, points: Mapping[str, Vec3], end: Vec3, height: float) -> RigSpec:
    name = plan.collar + side
    control = Bone(name, points[name], end, Z, plan.anchor, Layer.MAIN, Shape.ARROWS, 0.8, ("rotation", "location"))
    deform, tie = deform_for(control, DEFORM + plan.anchor)
    return RigSpec((control, deform), (tie,))


def _limb_fk(names: Sequence[str], joints: Sequence[Vec3], fronts: Sequence[Vec3], anchor: str) -> RigSpec:
    bones = []
    for index, name in enumerate(names):
        control = f"{name[:-2]}_fk{name[-2:]}"
        above = f"{names[index - 1][:-2]}_fk{name[-2:]}" if index else anchor
        bones.append(Bone(control, joints[index], joints[index + 1], fronts[index], above, Layer.FK, Shape.CIRCLE, 0.7, ("rotation",)))
    return RigSpec(tuple(bones))


def _limb_ik(
    plan: LimbPlan, side: str, names: Sequence[str], joints: Sequence[Vec3], fronts: Sequence[Vec3],
    anchor: str, points: Mapping[str, Vec3], height: float,
) -> tuple[RigSpec, str, str]:
    """The IK half of a limb, with the names of its handle and its real target."""
    ik = [f"{MECHANISM}{name[:-2]}_ik{side}" for name in names]
    handle = f"{plan.bones[2]}_ik{side}"
    end = 2
    reach = distance(joints[0], joints[2]) * 0.6
    pole_at = pole_position(joints[0], joints[1], joints[2], reach, plan.folds)
    pole = f"{plan.name}_pole{side}"
    moves = ("location", "rotation")
    foot = _foot(plan, side, joints, points, handle) if plan.heel else RigSpec(())
    if plan.heel:
        ground = min(points[plan.heel + side][2], joints[-1][2])
        base = (joints[end][0], points[plan.heel + side][1], ground)
        length = max(abs(joints[-1][1] - base[1]), height * 0.03)
        grip = Bone(handle, base, add(base, (0.0, -length, 0.0)), Z, ROOT, Layer.IK, Shape.SQUARE, 1.0, moves)
        target = f"{MECHANISM}{plan.bones[2]}_target{side}"
    else:
        grip = Bone(handle, joints[end], joints[end + 1], fronts[end], ROOT, Layer.IK, Shape.CUBE, 1.1, moves)
        target = handle
    pole_parent = handle if plan.heel else "torso"
    pole_bone = Bone(pole, pole_at, add(pole_at, (0.0, 0.0, height * 0.03)), FORWARD, pole_parent, Layer.IK, Shape.SPHERE, 1.0, ("location",))
    links = [
        Bone(name, joints[i], joints[i + 1], fronts[i], ik[i - 1] if i else anchor)
        for i, name in enumerate(ik)
    ]
    angle = pole_angle(joints[0], joints[1], joints[2], fronts[0], pole_at)
    ties = [
        Constraint(ik[1], Link.IK, target, chain=2, pole=pole, pole_angle=angle),
        Constraint(ik[2], Link.COPY_ROTATION, target),
    ]
    if plan.heel:
        ties.append(Constraint(ik[3], Link.COPY_ROTATION, f"{plan.bones[3]}_ik{side}"))
    return RigSpec((grip, *foot.bones, pole_bone, *links), (*foot.constraints, *ties)), handle, target


def _foot(plan: LimbPlan, side: str, joints: Sequence[Vec3], points: Mapping[str, Vec3], handle: str) -> RigSpec:
    """Foot roll: lean back onto the heel, or forward over the ball of the foot."""
    ankle, ball, toe = joints[2], joints[3], joints[4]
    heel = points[plan.heel + side]
    size = max(distance(ball, toe), distance(ankle, ball) * 0.3)
    roll = f"{plan.name}_roll{side}"
    heel_pivot = f"{MECHANISM}{plan.name}_heel{side}"
    ball_pivot = f"{MECHANISM}{plan.name}_ball{side}"
    behind = add(heel, (0.0, size * 1.2, 0.0))

    def flat(name: str, at: Vec3, parent: str) -> Bone:
        # All pivots point the same way as the roll control, so one X turn drives them all.
        return Bone(name, at, add(at, (0.0, -size, 0.0)), Z, parent)

    toe_name = f"{plan.bones[3]}_ik{side}"
    bones = (
        Bone(roll, behind, add(behind, (0.0, -size, 0.0)), Z, handle, Layer.IK, Shape.DIAMOND, 0.7, ("rotation",)),
        flat(heel_pivot, heel, handle),
        flat(ball_pivot, ball, heel_pivot),
        Bone(toe_name, ball, toe, Z, heel_pivot, Layer.IK, Shape.CIRCLE, 0.7, ("rotation",)),
        Bone(f"{MECHANISM}{plan.bones[2]}_target{side}", ankle, ball, Z, ball_pivot),
    )
    ties = (
        Constraint(heel_pivot, Link.COPY_ROTATION, roll, local=True, axes="X"),
        Constraint(heel_pivot, Link.LIMIT_ROTATION, local=True, low=degrees(0), high=degrees(120)),
        Constraint(ball_pivot, Link.COPY_ROTATION, roll, local=True, axes="X"),
        Constraint(ball_pivot, Link.LIMIT_ROTATION, local=True, low=degrees(-120), high=degrees(0)),
    )
    return RigSpec(bones, ties)


def _tail(plan: ChainPlan, side: str, points: Mapping[str, Vec3]) -> RigSpec:
    joints = points_between(points[plan.start + side], points[plan.end + side], plan.count)
    names = tuple(f"{plan.name}_{i + 1}{side}" for i in range(plan.count))
    along = normal(sub(joints[-1], joints[0]))
    front = FORWARD if abs(along[2]) > 0.8 else Z
    return chain(names, joints, front, plan.anchor, DEFORM + plan.anchor, Layer.MAIN, size=0.7)


def _finger(name: str, side: str, points: Mapping[str, Vec3]) -> RigSpec:
    """Three finger joints and one curl control that bends all of them."""
    start, end = points[name + side], points[f"{name}_tip{side}"]
    joints = (start, lerp(start, end, 0.42), lerp(start, end, 0.74), end)
    along = normal(sub(end, start))
    palm = normal(cross(sub(points["index" + side], points["pinky" + side]), along))
    back = palm if palm[2] > 0.0 or (abs(palm[2]) < 0.2 and palm[0] * points["hand" + side][0] > 0.0) else scale(palm, -1.0)
    front = normal(add(back, FORWARD)) if name == "thumb" else back
    parent = f"{MECHANISM}hand_follow{side}"
    curl = Bone(f"{name}_curl{side}", start, joints[1], front, parent, Layer.FINGERS, Shape.DIAMOND, 1.2, ("rotation",))
    names = tuple(f"{name}_{i + 1}{side}" for i in range(3))
    own = chain(names, joints, front, parent, f"{DEFORM}hand{side}", Layer.FINGERS, size=0.5)
    curls = tuple(Constraint(n, Link.COPY_ROTATION, curl.name, local=True, additive=True, axes="X") for n in names)
    return RigSpec((curl, *own.bones), (*own.constraints, *curls))


def _hand_follow(side: str, spec: RigSpec) -> RigSpec:
    """A bone that rides on the final hand, whether IK or FK is driving it."""
    hand = next(bone for bone in spec.bones if bone.name == f"{DEFORM}hand{side}")
    follow = Bone(f"{MECHANISM}hand_follow{side}", hand.head, hand.tail, hand.front, ROOT)
    return RigSpec((follow,), (Constraint(follow.name, Link.COPY_ALL, hand.name),))


def _face(points: Mapping[str, Vec3], height: float) -> RigSpec:
    """Jaw, eyes, and one target both eyes look at."""
    jaw = Bone("jaw", points["jaw"], points["chin"], Z, "head", Layer.FACE, Shape.ARROWS, 0.8, ("rotation", "location"))
    jaw_deform, jaw_tie = deform_for(jaw, f"{DEFORM}head")
    middle = lerp(points["eye.L"], points["eye.R"], 0.5)
    ahead = add(middle, (0.0, -height * 0.35, 0.0))
    look = Bone("look", ahead, add(ahead, (0.0, -height * 0.05, 0.0)), Z, "head", Layer.FACE, Shape.CIRCLE, 1.0, ("location",))
    bones, ties = [jaw, jaw_deform, look], [jaw_tie]
    for side in (LEFT, RIGHT):
        eye = points["eye" + side]
        aim = add(eye, (0.0, -height * 0.35, 0.0))
        target = Bone(f"look{side}", aim, add(aim, (0.0, -height * 0.03, 0.0)), Z, "look", Layer.FACE, Shape.CIRCLE, 0.6, ("location",))
        deform = Bone(f"{DEFORM}eye{side}", eye, add(eye, (0.0, -height * 0.03, 0.0)), Z, f"{DEFORM}head", Layer.DEFORM)
        bones += [target, deform]
        ties.append(Constraint(deform.name, Link.AIM, target.name))
    return RigSpec(tuple(bones), tuple(ties))


@dataclass(frozen=True, slots=True)
class _Sliders:
    """A control with one slider for each shape in a library. `opens` turns the jaw, in radians; `moves` shifts the other controls."""

    hub: str
    suffix: str
    tips: Mapping[str, str]
    opens: Mapping[str, float]
    moves: Mapping[str, Mapping[str, Vec3]]


def _talking_face(face: RigSpec, points: Mapping[str, Vec3], height: float, rig: CharacterRig) -> RigSpec:
    """Add lips, a tongue, eyebrows and eyelids to a face, with sliders for mouth shapes and for expressions.

    The sliders move hidden bones that the visible controls hang from, one
    after the other. So a character can talk with a smile, and an animator can
    still nudge anything on top of both.
    """
    place, eye = place_of(points), eye_size(points)
    half, (x, y, z), reach = place.half, place.middle, jaw_reach(points)
    shapes, expressions = rig.shapes or USUAL.shapes, rig.expressions or USUAL_EXPRESSIONS.expressions
    sets = (
        _Sliders("mouth", "", {s.name: words_for(s) for s in shapes}, {s.name: -math.atan2(s.drop, reach) for s in shapes}, {s.name: lip_moves(s) for s in shapes}),
        _Sliders("expression", "_face", {e.name: e.use for e in expressions}, {e.name: -math.atan2(e.drop, reach) for e in expressions}, {e.name: face_moves(e) for e in expressions}),
    )
    jaw = next(bone for bone in face.bones if bone.name == "jaw")
    openers = tuple(replace(jaw, name=f"{MECHANISM}jaw{s.suffix}", parent=f"{MECHANISM}jaw{sets[i - 1].suffix}" if i else jaw.parent, layer=Layer.MECHANISM, shape=Shape.NONE, free=())
                    for i, s in enumerate(sets))
    # The corners of a mouth go down with the jaw, but not all the way.
    halfway = replace(openers[0], name=f"{MECHANISM}cheek")
    # Every control here points forward with Z up, so X is to the character's right.
    ahead: Vec3 = (0.0, -half * 0.5, 0.0)
    out: Vec3 = (x, y - half * 1.3, z - half * 0.05)
    brow = max(points[f"{BROW_OUT}{LEFT}"][2], points[f"{BROW_IN}{LEFT}"][2])
    over: Vec3 = (x, min(points["eye.L"][1], y) - eye * 1.2, brow + eye * 1.6)
    hubs = (Bone("mouth", out, add(out, ahead), Z, "head", Layer.FACE, Shape.DIAMOND, 1.2, ("location",)),
            Bone("expression", over, add(over, ahead), Z, "head", Layer.FACE, Shape.DIAMOND, 1.2, ("location",)))
    bones = [*openers, *(replace(b, parent=openers[-1].name) if b.name == "jaw" else b for b in face.bones), halfway, *hubs]
    ties = [*face.constraints, Constraint(halfway.name, Link.COPY_ALL, "jaw", influence=0.4)]
    drives = [Drive(o.name, "rotation_euler", 0, _parts(s.opens), s.hub) for o, s in zip(openers, sets, strict=True)]
    corner: Vec3 = (half, 0.0, place.rise)
    # Each control: where it is, what carries it, and how far 1 moves it.
    lips: tuple[tuple[str, Vec3, str, float], ...] = (
        (TOP, points.get(TOP, place.middle), "head", half), (LOW, points.get(LOW, place.middle), "jaw", half),
        (CORNER + LEFT, add(place.middle, corner), halfway.name, half), (CORNER + RIGHT, add(place.middle, flip_x(corner)), halfway.name, half),
        (TONGUE, add(place.middle, (0.0, half * 0.6, 0.0)), "jaw", half),
    )
    around_eyes = tuple((name, points[name], "head", eye) for name in EYE_CONTROLS)
    for name, at, above, unit in (*lips, *around_eyes):
        used = sets if name not in EYE_CONTROLS else sets[1:]
        carriers = [Bone(f"{MECHANISM}{name}{s.suffix}", at, add(at, ahead), Z, f"{MECHANISM}{name}{used[i - 1].suffix}" if i else above) for i, s in enumerate(used)]
        lid = name.startswith((LID_TOP, LID_LOW))
        control = Bone(name, at, add(at, ahead), Z, carriers[-1].name, Layer.FACE, Shape.SPHERE, 0.45 if unit == half else 0.6, ("location",) if lid else ("location", "rotation", "scale"))
        bones += [*carriers, control]
        if lid:
            # Eyelids turn around the middle of the eye, so they slide over it instead of through it.
            center = points["eye" + name[-2:]]
            bones.append(Bone(f"{DEFORM}{name}", center, at, Z, f"{DEFORM}head", Layer.DEFORM))
            ties.append(Constraint(f"{DEFORM}{name}", Link.AIM, name))
        else:
            deform, tie = deform_for(control, f"{DEFORM}jaw" if above == "jaw" else f"{DEFORM}head")
            bones.append(deform)
            ties.append(tie)
        if name != TONGUE:
            ties.append(Constraint(carriers[0].name, Link.COPY_LOCATION, used[0].hub, local=True, additive=True))
        for carrier, group in zip(carriers, used, strict=True):
            # Left, forward and up are the bone's -X, Y and Z.
            for axis, (part, way) in enumerate(((0, -unit), (2, unit), (1, unit))):
                if parts := _parts({key: move[name][part] * way for key, move in group.moves.items()}):
                    drives.append(Drive(carrier.name, "location", axis, parts, group.hub))
    sliders = tuple(Switch(name, 0.0, tip, s.hub) for s in sets for name, tip in s.tips.items())
    return RigSpec(tuple(bones), tuple(ties), sliders, size=height, drives=tuple(drives))


def jaw_reach(markers: Mapping[str, Vec3]) -> float:
    """Return how far the lips are from the jaw's hinge, next to half the mouth's width."""
    place = place_of(markers)
    return max(distance(markers["jaw"], place.middle) / place.half, 1.0)


def _parts(amounts: Mapping[str, float]) -> tuple[tuple[str, float], ...]:
    return tuple((name, amount) for name, amount in amounts.items() if amount != 0.0)
