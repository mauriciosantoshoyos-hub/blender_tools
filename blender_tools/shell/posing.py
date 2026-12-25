"""Read and set poses, and match IK and FK without a jump."""

from __future__ import annotations

from collections.abc import Callable

import bpy
from bpy.types import Object, PoseBone
from mathutils import Matrix, Quaternion, Vector

from ..core.poses import BonePose, Pose, blend_poses, fit_pose
from ..core.result import Err, Ok, Problem, Result
from ..core.rig import DEFORM, MECHANISM, ROOT, pole_position
from .common import vec
from .rig_builder import LIMBS


def is_control(bone: PoseBone) -> bool:
    """Whether an animator is meant to move this bone."""
    if bone.name.startswith((DEFORM, MECHANISM)):
        return False
    return not (all(bone.lock_location) and all(bone.lock_rotation) and all(bone.lock_scale))


def rig_size(rig: Object) -> float:
    """Return a rig's height, from our own note or its rest bones."""
    known = rig.get("bt_size")
    if isinstance(known, float) and known > 0.0:
        return known
    heights = [z for b in rig.data.bones for z in (b.head_local.z, b.tail_local.z)]
    return max(max(heights) - min(heights), 1e-6) if heights else 1.0


def read_pose(rig: Object, name: str, keep: Callable[[PoseBone], bool] = is_control) -> Pose:
    """Return a rig's current pose.

    Args:
        rig: Any armature, ours or not.
        name: Name for the pose.
        keep: Says which bones to include.
    """
    bones = {b.name: _read_bone(b) for b in rig.pose.bones if keep(b)}
    return Pose(name, bones, rig_size(rig), str(rig.get("bt_role", "")))


def _rotation(bone: PoseBone) -> Quaternion:
    if bone.rotation_mode == "QUATERNION":
        return bone.rotation_quaternion.normalized()
    if bone.rotation_mode == "AXIS_ANGLE":
        angle, *axis = bone.rotation_axis_angle
        return Quaternion(axis, angle)
    return bone.rotation_euler.to_quaternion()


def _read_bone(bone: PoseBone) -> BonePose:
    w, x, y, z = _rotation(bone)
    settings = {k: float(v) for k, v in bone.items() if isinstance(v, float) and not k.startswith("bt_")}
    return BonePose(vec(bone.location), (w, x, y, z), vec(bone.scale), settings)


def set_pose(rig: Object, pose: Pose, amount: float = 1.0, key: bool = False) -> Result[int]:
    """Put a rig in a pose, or part of the way there.

    Args:
        rig: The rig. Moves are resized to fit it.
        pose: The pose. Controls the rig doesn't have are skipped.
        amount: 0 leaves the rig alone, 1 gives the full pose.
        key: Also set keyframes on the current frame.

    Returns:
        How many controls moved, or an error when the rig has none of them.
    """
    known = {n: b for n, b in pose.bones.items() if n in rig.pose.bones}
    if not known:
        return Err(Problem.INVALID_INPUT, f"The pose {pose.name} is for a different kind of rig")
    fitted = fit_pose(Pose(pose.name, known, pose.size), rig_size(rig))
    names = set(known)
    mixed = blend_poses(read_pose(rig, "now", lambda b: b.name in names), fitted, amount)
    for name, bone in mixed.bones.items():
        _write_bone(rig.pose.bones[name], bone)
        if key:
            key_bone(rig.pose.bones[name])
    refresh(rig)
    return Ok(len(known))


def _write_bone(bone: PoseBone, value: BonePose) -> None:
    bone.location, bone.scale = value.location, value.scale
    turn = Quaternion(value.rotation)
    if bone.rotation_mode == "QUATERNION":
        bone.rotation_quaternion = turn
    elif bone.rotation_mode == "AXIS_ANGLE":
        axis, angle = turn.to_axis_angle()
        bone.rotation_axis_angle = (angle, *axis)
    else:
        bone.rotation_euler = turn.to_euler(bone.rotation_mode, bone.rotation_euler)
    for name, setting in value.settings.items():
        if name in bone:
            bone[name] = setting


def rotation_path(bone: PoseBone) -> str:
    """Return the property that holds a bone's rotation."""
    return {"QUATERNION": "rotation_quaternion", "AXIS_ANGLE": "rotation_axis_angle"}.get(bone.rotation_mode, "rotation_euler")


def key_bone(bone: PoseBone, frame: float | None = None) -> None:
    """Set keyframes on everything about a control that can move.

    Args:
        bone: The control.
        frame: Where to key it; the current frame when left out.
    """
    at = bpy.context.scene.frame_current if frame is None else frame
    group = bone.name
    if not all(bone.lock_location):
        bone.keyframe_insert("location", frame=at, group=group)
    if not all(bone.lock_rotation):
        bone.keyframe_insert(rotation_path(bone), frame=at, group=group)
    if not all(bone.lock_scale):
        bone.keyframe_insert("scale", frame=at, group=group)
    for name, value in bone.items():
        if isinstance(value, float) and not name.startswith("bt_"):
            bone.keyframe_insert(f'["{name}"]', frame=at, group=group)


def refresh(rig: Object) -> None:
    """Recalculate a rig right away, so what's read next is up to date.

    Its animation isn't played again, because that would undo a pose that has no keys yet.
    """
    rig.update_tag(refresh={"OBJECT", "DATA"})
    bpy.context.view_layer.update()


def reset_pose(rig: Object) -> None:
    """Put every control back to rest, leaving IK/FK sliders where they are."""
    for bone in rig.pose.bones:
        if is_control(bone):
            _write_bone(bone, BonePose(settings={k: 0.0 for k, v in bone.items() if isinstance(v, float)} if bone.name in ("mouth", "expression") else {}))
    refresh(rig)


def _limb(rig: Object, name: str) -> dict[str, str] | None:
    return next((dict(item) for item in rig.get(LIMBS, ()) if item["name"] == name), None)


def limb_names(rig: Object) -> tuple[tuple[str, str], ...]:
    """Return the name and slider of every limb that has IK and FK."""
    return tuple((item["name"], item["switch"]) for item in rig.get(LIMBS, ()))


def switch_limb(rig: Object, name: str, key: bool = False) -> Result[str]:
    """Flip a limb between IK and FK while it stays exactly where it is.

    Args:
        rig: The rig.
        name: The limb, such as "leg.L".
        key: Also set keyframes, so the switch happens on this frame.

    Returns:
        "IK" or "FK", whichever is now in charge.
    """
    limb = _limb(rig, name)
    if limb is None:
        return Err(Problem.NOT_FOUND, f"This rig has no limb called {name}")
    root = rig.pose.bones[ROOT]
    to_ik = root[limb["switch"]] < 0.5
    fk, ik = limb["fk"].split(","), limb["ik"].split(",")
    touched = _match_ik(rig, limb, fk) if to_ik else _match_fk(rig, fk, ik)
    root[limb["switch"]] = 1.0 if to_ik else 0.0
    refresh(rig)
    if key:
        for bone in (root, *touched):
            key_bone(bone)
    return Ok("IK" if to_ik else "FK")


def _match_fk(rig: Object, fk: list[str], ik: list[str]) -> list[PoseBone]:
    goals = [rig.pose.bones[name].matrix.copy() for name in ik]
    for name, goal in zip(fk, goals, strict=True):
        rig.pose.bones[name].matrix = goal
        refresh(rig)
    return [rig.pose.bones[name] for name in fk]


def _match_ik(rig: Object, limb: dict[str, str], fk: list[str]) -> list[PoseBone]:
    bones = rig.pose.bones
    resets = [bones[name] for name in limb["reset"].split(",") if name]
    goals = [bones[name].matrix.copy() for name in fk]
    handle, pole = bones[limb["handle"]], bones[limb["pole"]]
    for bone in resets:
        _write_bone(bone, BonePose())
    rest_tip = rig.data.bones[fk[2]].matrix_local
    offset = rest_tip.inverted() @ rig.data.bones[handle.name].matrix_local
    handle.matrix = goals[2] @ offset
    refresh(rig)
    root, joint, tip = (vec(goal.translation) for goal in goals[:3])
    reach = (Vector(tip) - Vector(root)).length * 0.6
    fallback = vec((pole.matrix.translation - Vector(joint)).normalized())
    pole.matrix = Matrix.Translation(pole_position(root, joint, tip, reach, fallback))
    refresh(rig)
    if len(goals) > 3 and resets:
        resets[-1].matrix = goals[3]
        refresh(rig)
    return [handle, pole, *resets]
