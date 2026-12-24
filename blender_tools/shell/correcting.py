"""Corrective shapes in Blender: sculpt a fix in a pose, or work out common ones."""

from __future__ import annotations

import math
from collections.abc import Sequence

import bpy
import numpy as np
from bpy.types import Context, Key, Mesh, Object, PoseBone, ShapeKey
from mathutils import Euler, Quaternion

from ..core.correctives import COMMON_JOINTS, SMALLEST_TURN, Corrective, CorrectiveSet, driver_text, mirrored, moved_to
from ..core.names import flip_side, side_of
from ..core.result import Err, Ok, Problem, Result
from ..core.rig import DEFORM
from ..core.vectors import NO_TURN, Quat, Vec3
from .common import activate, nearest_in, object_mode, skinned_meshes, vec
from .posing import refresh

PREFIX = "Fix: "
SCULPT, OWNER, JOINT = "bt_sculpt", "bt_sculpt_of", "bt_sculpt_joint"


def sculpt_copy() -> Object | None:
    """Return the copy that's being sculpted, or None."""
    return next((o for o in bpy.data.objects if o.get(SCULPT)), None)


def _positions(mesh: Mesh) -> np.ndarray:
    points = np.empty(len(mesh.vertices) * 3, dtype=np.float64)
    mesh.vertices.foreach_get("co", points)
    return points.reshape(-1, 3)


def _deformed(context: Context, obj: Object, rig: Object) -> np.ndarray:
    """A mesh's points after its shapes and its rig, but before anything that adds points."""
    shown = [(m, m.show_viewport) for m in obj.modifiers]
    for modifier, _ in shown:
        modifier.show_viewport = modifier.type == "ARMATURE" and modifier.object == rig
    context.view_layer.update()
    result = _positions(obj.evaluated_get(context.evaluated_depsgraph_get()).data)
    for modifier, was in shown:
        modifier.show_viewport = was
    context.view_layer.update()
    return result


def _skin_matrices(obj: Object, rig: Object) -> np.ndarray:
    """How the rig moves each vertex right now, as one 3 by 3 matrix per vertex."""
    into = np.array((obj.matrix_world.inverted() @ rig.matrix_world).to_3x3())
    back = np.linalg.inv(into)
    turns = {b.name: into @ np.array((b.matrix @ b.bone.matrix_local.inverted()).to_3x3()) @ back for b in rig.pose.bones if b.bone.use_deform}
    by_group = {g.index: turns[g.name] for g in obj.vertex_groups if g.name in turns}
    result = np.zeros((len(obj.data.vertices), 3, 3))
    totals = np.zeros(len(obj.data.vertices))
    for vertex in obj.data.vertices:
        for group in vertex.groups:
            if group.group in by_group:
                result[vertex.index] += by_group[group.group] * group.weight
                totals[vertex.index] += group.weight
    loose = totals < 1e-6
    result[loose], totals[loose] = np.eye(3), 1.0
    return result / totals[:, None, None]


def to_rest(obj: Object, rig: Object, moved: np.ndarray) -> np.ndarray:
    """Turn movements seen in the current pose into movements at rest.

    Args:
        obj: The mesh.
        rig: The rig that poses it.
        moved: How far each vertex should move, as seen in the pose.
    """
    matrices = _skin_matrices(obj, rig)
    # A joint folded flat can't be undone exactly; the closest answer is used there.
    return np.einsum("ijk,ik->ij", np.linalg.pinv(matrices, rcond=0.05), moved)


def busiest_joint(rig: Object) -> str:
    """Return the deform bone that's furthest from rest, or empty when none is."""

    def amount(bone: PoseBone) -> float:
        turn, move = _state(bone)
        size = max(bone.bone.length, 1e-6)
        return Quaternion(turn).angle + (sum(m * m for m in move) ** 0.5) / size

    moved = [(amount(b), b.name) for b in rig.pose.bones if b.bone.use_deform and b.name != f"{DEFORM}hips"]
    best = max(moved, default=(0.0, ""))
    return best[1] if best[0] > SMALLEST_TURN else ""


def _state(bone: PoseBone) -> tuple[Quat, Vec3]:
    """How far a bone is from rest next to its parent, constraints included."""
    rig = bone.id_data
    local = rig.convert_space(pose_bone=bone, matrix=bone.matrix, from_space="POSE", to_space="LOCAL")
    turn = local.to_quaternion()
    if turn.w < 0.0:
        turn.negate()
    return (turn.w, turn.x, turn.y, turn.z), vec(local.translation)


def start_sculpt(context: Context, rig: Object, obj: Object, joint: str = "") -> Result[Object]:
    """Make a copy of a posed mesh to sculpt a fix on.

    Args:
        context: The current context.
        rig: The rig, already in the pose that looks wrong.
        obj: The mesh to fix.
        joint: The deform bone that should bring the fix in; the one that has
            moved most when left out.
    """
    object_mode(context)
    if sculpt_copy():
        return Err(Problem.INVALID_INPUT, "Finish or cancel the shape you're sculpting first")
    bone = joint or busiest_joint(rig)
    if not bone:
        return Err(Problem.INVALID_INPUT, "Pose the rig first, so there's something to fix")
    mesh = obj.data.copy()
    mesh.name = f"{obj.name} fix"
    copy = bpy.data.objects.new(mesh.name, mesh)
    obj.users_collection[0].objects.link(copy)
    copy.shape_key_clear()
    points = _deformed(context, obj, rig)
    mesh.vertices.foreach_set("co", points.ravel().astype(np.float32))
    mesh.update()
    copy.matrix_world = obj.matrix_world
    copy[SCULPT], copy[OWNER], copy[JOINT] = True, obj.name, bone
    obj.hide_set(True)
    activate(context, copy)
    bpy.ops.object.mode_set(mode="SCULPT")
    return Ok(copy)


def finish_sculpt(context: Context, rig: Object) -> Result[str]:
    """Turn the sculpted copy into a corrective shape and put it away."""
    copy = sculpt_copy()
    obj = bpy.data.objects.get(str(copy[OWNER])) if copy else None
    if copy is None or obj is None:
        return Err(Problem.NOT_FOUND, "There's no sculpt to finish")
    object_mode(context)
    if len(copy.data.vertices) != len(obj.data.vertices):
        return Err(Problem.INVALID_INPUT, "The sculpt has different vertices now; turn off Dyntopo and Remesh, then try again")
    joint = str(copy[JOINT])
    obj.hide_set(False)
    moved = _positions(copy.data) - _deformed(context, obj, rig)
    cancel_sculpt(context)
    offsets = _sparse(to_rest(obj, rig, moved))
    if not offsets:
        return Err(Problem.INVALID_INPUT, "Nothing was changed, so there's no shape to add")
    turn, move = _state(rig.pose.bones[joint])
    base = f"{joint.removeprefix(DEFORM)[:-2]} fix" if side_of(joint) else f"{joint.removeprefix(DEFORM)} fix"
    taken = {key.name for key in _shapes(obj)}
    names = (f"{base}{f' {n}' if n else ''}{side_of(joint)}" for n in range(len(taken) + 1))
    name = next(n for n in names if PREFIX + n not in taken)
    add_shape(obj, rig, Corrective(name, joint, turn, move, offsets))
    return Ok(f"{name} blends in when {joint.removeprefix(DEFORM)} reaches this pose")


def cancel_sculpt(context: Context) -> None:
    """Throw the sculpted copy away and show the real mesh again."""
    copy = sculpt_copy()
    if copy is None:
        return
    object_mode(context)
    obj = bpy.data.objects.get(str(copy[OWNER]))
    mesh = copy.data
    bpy.data.objects.remove(copy)
    bpy.data.meshes.remove(mesh)
    if obj:
        obj.hide_set(False)
        activate(context, obj)


def _sparse(moved: np.ndarray, smallest: float = 1e-6) -> tuple[tuple[int, Vec3], ...]:
    """Keep only the vertices that really move."""
    size = np.linalg.norm(moved, axis=1)
    line = max(float(size.max(initial=0.0)) * 1e-3, smallest)
    return tuple((int(i), vec(moved[i])) for i in np.flatnonzero(size > line))


def _shapes(obj: Object) -> tuple[ShapeKey, ...]:
    keys = obj.data.shape_keys
    return tuple(k for k in keys.key_blocks if k.name.startswith(PREFIX)) if keys else ()


def shape_names(obj: Object) -> tuple[str, ...]:
    """Return the names of a mesh's corrective shapes."""
    return tuple(key.name.removeprefix(PREFIX) for key in _shapes(obj))


def shape_key(obj: Object, name: str) -> ShapeKey | None:
    """Return the shape key behind a corrective shape."""
    keys = obj.data.shape_keys
    return keys.key_blocks.get(PREFIX + name) if keys else None


def add_shape(obj: Object, rig: Object, shape: Corrective) -> None:
    """Add a corrective shape to a mesh, replacing one with the same name.

    Args:
        obj: The mesh.
        rig: The rig whose bone brings the shape in.
        shape: The fix.
    """
    remove_shape(obj, shape.name)
    if obj.data.shape_keys is None:
        obj.shape_key_add(name="Basis", from_mix=False)
    key = obj.shape_key_add(name=PREFIX + shape.name, from_mix=False)
    points = np.empty(len(key.data) * 3, dtype=np.float32)
    obj.data.shape_keys.reference_key.data.foreach_get("co", points)
    spots = points.reshape(-1, 3)
    for index, offset in shape.offsets:
        spots[index] += offset
    key.data.foreach_set("co", spots.ravel())
    key.slider_max = 1.0
    _drive(key, rig, shape)
    obj.data.shape_keys[f"bt_{shape.name}"] = [shape.bone, *(str(v) for v in (*shape.turn, *shape.move))]
    obj.data.update()


def _drive(key: ShapeKey, rig: Object, shape: Corrective) -> None:
    curve = key.driver_add("value")
    driver = curve.driver
    driver.type = "SCRIPTED"
    text = driver_text(shape)
    turning = text.startswith("max")
    for name in ("w", "x", "y", "z") if turning else ("x", "y", "z"):
        variable = driver.variables.new()
        variable.name, variable.type = name, "TRANSFORMS"
        target = variable.targets[0]
        target.id, target.bone_target = rig, shape.bone
        target.transform_space = "LOCAL_SPACE"
        target.rotation_mode = "QUATERNION"
        target.transform_type = f"ROT_{name.upper()}" if turning else f"LOC_{name.upper()}"
    driver.expression = text


def remove_shape(obj: Object, name: str) -> bool:
    """Remove a corrective shape. Returns whether there was one."""
    key = shape_key(obj, name)
    if key is None:
        return False
    key.driver_remove("value")
    keys = obj.data.shape_keys
    if f"bt_{name}" in keys:
        del keys[f"bt_{name}"]
    obj.shape_key_remove(key)
    if keys and len(obj.data.shape_keys.key_blocks) == 1:
        obj.shape_key_clear()
    return True


def read_shapes(obj: Object) -> Result[CorrectiveSet]:
    """Return a mesh's corrective shapes as plain data."""
    keys = obj.data.shape_keys
    if not _shapes(obj) or keys is None:
        return Err(Problem.NOT_FOUND, f"{obj.name} has no corrective shapes yet")
    base = np.empty(len(obj.data.vertices) * 3, dtype=np.float32)
    keys.reference_key.data.foreach_get("co", base)
    found = tuple(shape for key in _shapes(obj) if (shape := _read_shape(keys, key, base)))
    return Ok(CorrectiveSet(tuple(vec(p) for p in base.reshape(-1, 3)), found))


def _read_shape(keys: Key, key: ShapeKey, base: np.ndarray) -> Corrective | None:
    name = key.name.removeprefix(PREFIX)
    note = keys.get(f"bt_{name}")
    if note is None:
        return None
    points = np.empty_like(base)
    key.data.foreach_get("co", points)
    w, x, y, z, a, b, c = (float(v) for v in note[1:])
    offsets = _sparse((points - base).reshape(-1, 3).astype(np.float64))
    return Corrective(name, str(note[0]), (w, x, y, z), (a, b, c), offsets)


def write_shapes(obj: Object, rig: Object, saved: CorrectiveSet) -> Result[int]:
    """Put saved corrective shapes on a mesh, fitted to its own vertices."""
    points = tuple(vec(v.co) for v in obj.data.vertices)
    known = [s for s in moved_to(saved, points, nearest_in) if s.bone in rig.pose.bones and s.offsets]
    if not known:
        return Err(Problem.INVALID_INPUT, "These shapes are for a different kind of rig")
    for shape in known:
        add_shape(obj, rig, shape)
    return Ok(len(known))


def mirror_shapes(obj: Object, rig: Object) -> Result[int]:
    """Copy every one-sided corrective shape to the other side."""
    saved = read_shapes(obj)
    if isinstance(saved, Err):
        return saved
    names = {shape.name for shape in saved.value.shapes}
    wanted = [s for s in saved.value.shapes if side_of(s.bone) and flip_side(s.name) not in names and flip_side(s.bone) in rig.pose.bones]
    for shape in wanted:
        add_shape(obj, rig, mirrored(shape, saved.value.points, nearest_in))
    return Ok(len(wanted))


def auto_correct(context: Context, rig: Object, objects: Sequence[Object] = ()) -> Result[str]:
    """Give a character shapes that keep its joints from collapsing when they bend.

    Each joint is bent for a moment to compare plain skinning with a method
    that keeps volume. The difference becomes the shape, so it also works in
    game engines that only know plain skinning.

    Args:
        context: The current context.
        rig: A character rig.
        objects: The meshes to fix; everything the rig moves when left out.
    """
    object_mode(context)
    meshes = [o for o in (objects or skinned_meshes(context, rig)) if o.vertex_groups]
    if not meshes:
        return Err(Problem.WRONG_SELECTION, f"{rig.name} doesn't move any meshes yet")
    # The deform bones are bent directly, so every constraint is paused meanwhile.
    paused = [(b, c, c.mute) for b in rig.pose.bones for c in b.constraints]
    kept = {b.name: (b.matrix_basis.copy(), b.rotation_mode) for b in rig.pose.bones}
    for _, item, _ in paused:
        item.mute = True
    made = 0
    try:
        for bone in rig.pose.bones:
            bone.matrix_basis.identity()
        for name, turn, label in COMMON_JOINTS:
            for side in (".L", ".R"):
                if f"{DEFORM}{name}{side}" in rig.pose.bones:
                    made += _auto_joint(context, rig, meshes, f"{DEFORM}{name}{side}", turn, f"{label}{side}")
    finally:
        for bone in rig.pose.bones:
            bone.matrix_basis, bone.rotation_mode = kept[bone.name]
        for _, item, was in paused:
            item.mute = was
        refresh(rig)
    return Ok(f"{made} joint shapes added to {rig.name}")


def _auto_joint(context: Context, rig: Object, meshes: Sequence[Object], joint: str, turn: Vec3, name: str) -> int:
    bone, made = rig.pose.bones[joint], 0
    bone.rotation_mode = "QUATERNION"
    bone.rotation_quaternion = Euler([math.radians(a) for a in turn], "XYZ").to_quaternion()
    refresh(rig)
    for obj in meshes:
        if joint not in obj.vertex_groups:
            continue
        remove_shape(obj, name)
        modifier = next(m for m in obj.modifiers if m.type == "ARMATURE" and m.object == rig)
        was = modifier.use_deform_preserve_volume
        modifier.use_deform_preserve_volume = False
        plain = _deformed(context, obj, rig)
        modifier.use_deform_preserve_volume = True
        full = _deformed(context, obj, rig)
        modifier.use_deform_preserve_volume = was
        offsets = _sparse(to_rest(obj, rig, full - plain))
        if offsets:
            q = bone.rotation_quaternion
            add_shape(obj, rig, Corrective(name, joint, (q.w, q.x, q.y, q.z), (0.0, 0.0, 0.0), offsets))
            made += 1
    bone.rotation_quaternion = NO_TURN
    refresh(rig)
    return made


