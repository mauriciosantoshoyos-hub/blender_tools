"""Put things in place, pose them and key them by name, for work that isn't done by hand."""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field

import bpy
from bpy.types import Context, Object, PoseBone
from mathutils import Euler, Matrix, Vector

from ..core.links import End
from ..core.result import Err, Ok, Problem, Result
from ..core.vectors import Vec3, bounds
from .common import activate, box_points, object_mode
from .posing import is_control, key_bone, refresh


@dataclass(frozen=True, slots=True)
class Spot:
    """Where something goes. Turns are in degrees. What's None stays as it is."""

    at: Vec3 | None = None
    turn: Vec3 | None = None
    size: Vec3 | None = None


@dataclass(frozen=True, slots=True)
class Key:
    """Where something is on one frame."""

    frame: int
    at: Vec3 | None = None
    turn: Vec3 | None = None
    size: Vec3 | None = None


@dataclass(frozen=True, slots=True)
class Keys:
    """Several keys, in any order."""

    keys: tuple[Key, ...]


@dataclass(frozen=True, slots=True)
class BoneMove:
    """How a control moves.

    `move` and `turn` are measured from its rest place, in its own space, with
    turns in degrees. `to` puts it at a place in the world instead.
    """

    move: Vec3 | None = None
    turn: Vec3 | None = None
    size: Vec3 | None = None
    to: Vec3 | None = None
    settings: Mapping[str, float] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class BoneMoves:
    """Several controls by name."""

    bones: Mapping[str, BoneMove]


def find_things(names: Iterable[str]) -> Result[tuple[Object, ...]]:
    """Return objects by name, or say which one isn't there."""
    found = []
    for name in names:
        obj = bpy.data.objects.get(name)
        if obj is None:
            return Err(Problem.NOT_FOUND, f"There's nothing called {name}. The report action lists everything")
        found.append(obj)
    return Ok(tuple(found))


def find_end(name: str) -> Result[End]:
    """Return an object, or a bone written as `Rig/bone`."""
    if name in bpy.data.objects:
        return Ok(End(name))
    thing, _, bone = name.rpartition("/")
    rig = bpy.data.objects.get(thing)
    if rig is None or rig.type != "ARMATURE":
        return Err(Problem.NOT_FOUND, f"There's nothing called {name}. Write a control as Rig/control")
    return Ok(End(thing, bone)) if bone in rig.pose.bones else Err(Problem.NOT_FOUND, f"{thing} has no control called {bone}")


def select_ends(context: Context, names: Sequence[str]) -> Result[str]:
    """Select things by name, the last one active. Controls are written as `Rig/control`."""
    object_mode(context)
    ends = []
    for name in names:
        end = find_end(name)
        if isinstance(end, Err):
            return end
        ends.append(end.value)
    if not ends:
        for obj in context.view_layer.objects:
            obj.select_set(False)
        context.view_layer.objects.active = None
        return Ok("")
    things = [bpy.data.objects[e.thing] for e in ends]
    lost = [obj.name for obj in things if obj.name not in context.view_layer.objects]
    if lost:
        return Err(Problem.WRONG_SELECTION, f"{lost[0]} is in another scene")
    for obj in things:
        obj.hide_set(False)
    bones = [e for e in ends if e.bone]
    main = bpy.data.objects[bones[-1].thing] if bones else things[-1]
    activate(context, main, [obj for obj in things if obj != main])
    if bones:
        _select_bones(main, [e.bone for e in bones if e.thing == main.name])
    return Ok("")


def _select_bones(rig: Object, names: Sequence[str]) -> None:
    bpy.ops.object.mode_set(mode="POSE")
    for bone in rig.pose.bones:
        bone.select = bone.name in names
    rig.data.bones.active = rig.data.bones[names[-1]]


def _turned(turn: Vec3) -> Euler:
    return Euler([math.radians(angle) for angle in turn], "XYZ")


def place(context: Context, things: Sequence[Object], spot: Spot, by: Vec3 | None, ground: bool) -> Result[str]:
    """Move, turn and resize things. Several things move together, around the first one.

    Args:
        context: The current context.
        things: What to move.
        spot: Where to put them.
        by: Move this much instead of to a place.
        ground: Rest the lowest point on the floor afterwards.
    """
    context.view_layer.update()
    main, before = things[0], {obj: obj.matrix_world.copy() for obj in things}
    if spot.at is not None:
        main.location = spot.at
    if by is not None:
        main.location = Vector(main.location) + Vector(by)
    if spot.turn is not None:
        _set_turn(main, spot.turn)
    if spot.size is not None:
        main.scale = spot.size
    context.view_layer.update()
    moved = main.matrix_world @ before[main].inverted_safe()
    hanging = {child for obj in things for child in obj.children_recursive}
    for obj in things[1:]:
        # What hangs from something else in the group has moved with it already.
        if obj not in hanging:
            obj.matrix_world = moved @ before[obj]
    context.view_layer.update()
    if ground:
        shapes = {o for thing in things for o in (thing, *thing.children_recursive) if o.type == "MESH"}
        if shapes:
            drop = bounds(box_points(shapes))[0][2]
            for obj in things:
                if obj not in hanging:
                    obj.matrix_world = Matrix.Translation((0.0, 0.0, -drop)) @ obj.matrix_world
            context.view_layer.update()
    return Ok("")


def _set_turn(obj: Object, turn: Vec3) -> None:
    if obj.rotation_mode == "QUATERNION":
        obj.rotation_quaternion = _turned(turn).to_quaternion()
    elif obj.rotation_mode == "AXIS_ANGLE":
        axis, angle = _turned(turn).to_quaternion().to_axis_angle()
        obj.rotation_axis_angle = (angle, *axis)
    else:
        obj.rotation_euler = _turned(turn) if obj.rotation_mode == "XYZ" else _turned(turn).to_quaternion().to_euler(obj.rotation_mode)


def key_things(things: Sequence[Object], keys: Sequence[Key]) -> Result[str]:
    """Animate where things are.

    Args:
        things: What moves. They all get the same keys.
        keys: Where they are, and when.
    """
    paths = {"QUATERNION": "rotation_quaternion", "AXIS_ANGLE": "rotation_axis_angle"}
    for obj in things:
        for key in sorted(keys, key=lambda k: k.frame):
            if key.at is not None:
                obj.location = key.at
                obj.keyframe_insert("location", frame=key.frame)
            if key.turn is not None:
                _set_turn(obj, key.turn)
                obj.keyframe_insert(paths.get(obj.rotation_mode, "rotation_euler"), frame=key.frame)
            if key.size is not None:
                obj.scale = key.size
                obj.keyframe_insert("scale", frame=key.frame)
    return Ok(f"{len(keys)} keys on {len(things)} thing{'s' if len(things) != 1 else ''}")


def pose_bones(rig: Object, moves: Mapping[str, BoneMove], key: bool) -> Result[str]:
    """Pose some of a rig's controls and leave the rest alone.

    Args:
        rig: The rig.
        moves: What each control does.
        key: Also set keyframes on the current frame.
    """
    lost = [name for name in moves if name not in rig.pose.bones]
    if lost:
        return Err(Problem.NOT_FOUND, f"{rig.name} has no control called {lost[0]}. The controls action lists them")
    fixed = [name for name in moves if not is_control(rig.pose.bones[name])]
    if fixed:
        return Err(Problem.INVALID_INPUT, f"{fixed[0]} moves by itself; use the controls action to find one you can move")
    for name, move in moves.items():
        unknown = [s for s in move.settings if s not in rig.pose.bones[name]]
        if unknown:
            return Err(Problem.NOT_FOUND, f"{name} has no setting called {unknown[0]}")
    # Keys go in right away: recalculating plays the animation, which would put unkeyed controls back.
    for name, move in moves.items():
        _move_bone(rig.pose.bones[name], move)
        if key:
            key_bone(rig.pose.bones[name])
    for name, move in moves.items():
        if move.to is not None:
            refresh(rig)
            _reach(rig, rig.pose.bones[name], move.to)
            if key:
                key_bone(rig.pose.bones[name])
    refresh(rig)
    return Ok(f"{len(moves)} controls {'keyed' if key else 'posed'}")


def _reach(rig: Object, bone: PoseBone, to: Vec3) -> None:
    """Put a control at a place in the world, turned the way it is."""
    place = bone.matrix.copy()
    place.translation = rig.matrix_world.inverted() @ Vector(to)
    bone.matrix = place


def _move_bone(bone: PoseBone, move: BoneMove) -> None:
    if move.move is not None:
        bone.location = move.move
    if move.size is not None:
        bone.scale = move.size
    if move.turn is not None:
        turn = _turned(move.turn)
        if bone.rotation_mode == "QUATERNION":
            bone.rotation_quaternion = turn.to_quaternion()
        else:
            bone.rotation_euler = turn.to_quaternion().to_euler(bone.rotation_mode) if bone.rotation_mode != "XYZ" else turn
    for setting, value in move.settings.items():
        bone[setting] = value


def controls(rig: Object) -> list[dict[str, object]]:
    """Return what an animator can move on a rig, and where each one is now."""
    return [
        {
            "name": bone.name,
            "at": [round(v, 3) for v in rig.matrix_world @ bone.head],
            "moves": not all(bone.lock_location), "turns": not all(bone.lock_rotation),
            "settings": {k: round(float(v), 3) for k, v in bone.items() if isinstance(v, float) and not k.startswith("bt_")},
        }
        for bone in rig.pose.bones if is_control(bone)
    ]


def copy_things(context: Context, things: Sequence[Object], count: int, step: Vec3, turn: Vec3) -> tuple[Object, ...]:
    """Copy things, with everything that hangs from them.

    Args:
        context: The current context.
        things: What to copy.
        count: How many copies to make.
        step: How far each copy is from the one before.
        turn: How much further each copy is turned, in degrees.
    """
    made = []
    for number in range(1, count + 1):
        for thing in things:
            whole = (thing, *thing.children_recursive)
            copies = {obj: _copy(obj) for obj in whole}
            for obj, twin in copies.items():
                for home in obj.users_collection:
                    home.objects.link(twin)
                if obj.parent in copies:
                    twin.parent = copies[obj.parent]
                for modifier in twin.modifiers:
                    if getattr(modifier, "object", None) in copies:
                        modifier.object = copies[modifier.object]
            top = copies[thing]
            top.location = Vector(top.location) + Vector(step) * number
            now = [math.degrees(angle) for angle in top.rotation_euler]
            _set_turn(top, (now[0] + turn[0] * number, now[1] + turn[1] * number, now[2] + turn[2] * number))
            made.append(top)
    context.view_layer.update()
    return tuple(made)


def _copy(obj: Object) -> Object:
    twin = obj.copy()
    if obj.data and obj.type == "ARMATURE":
        twin.data = obj.data.copy()
    return twin


def make_shape(context: Context, name: str, points: Sequence[Vec3], faces: Sequence[Sequence[int]]) -> Result[Object]:
    """Make a mesh from points and the faces between them."""
    wrong = [i for face in faces for i in face if not 0 <= i < len(points)]
    if wrong:
        return Err(Problem.INVALID_INPUT, f"A face uses point {wrong[0]}, but there are only {len(points)}, counted from 0")
    if any(len(set(face)) < 3 for face in faces):
        return Err(Problem.INVALID_INPUT, "Every face needs at least 3 different points")
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([tuple(p) for p in points], [], [tuple(f) for f in faces])
    mesh.validate()
    mesh.update()
    return Ok(_add(context, bpy.data.objects.new(name, mesh)))


def make_primitive(context: Context, name: str, shape: str, size: Vec3) -> Object:
    """Make a simple shape that stands on the floor under the 3D cursor.

    Args:
        context: The current context.
        name: What to call it.
        shape: `box`, `ball`, `cylinder`, `cone` or `floor`.
        size: Its width, depth and height.
    """
    import bmesh

    work = bmesh.new()
    work.loops.layers.uv.new("UVMap")
    if shape == "box":
        bmesh.ops.create_cube(work, size=1.0, calc_uvs=True)
    elif shape == "ball":
        bmesh.ops.create_uvsphere(work, u_segments=48, v_segments=24, radius=0.5, calc_uvs=True)
    elif shape == "floor":
        bmesh.ops.create_grid(work, x_segments=1, y_segments=1, size=0.5, calc_uvs=True)
    else:
        top = 0.5 if shape == "cylinder" else 0.0
        bmesh.ops.create_cone(work, cap_ends=True, segments=48, radius1=0.5, radius2=top, depth=1.0, calc_uvs=True)
    lift = 0.0 if shape == "floor" else 0.5
    grow = Matrix.Diagonal((*size, 1.0)) @ Matrix.Translation((0.0, 0.0, lift))
    bmesh.ops.transform(work, matrix=grow, verts=work.verts)
    mesh = bpy.data.meshes.new(name)
    work.to_mesh(mesh)
    work.free()
    if shape in {"ball", "cylinder", "cone"}:
        mesh.shade_smooth()
        if shape != "ball":
            mesh.set_sharp_from_angle(angle=math.radians(35.0))
    made = _add(context, bpy.data.objects.new(name, mesh))
    made.location = context.scene.cursor.location
    context.view_layer.update()
    return made


def make_path(context: Context, name: str, points: Sequence[Vec3], closed: bool) -> Result[Object]:
    """Make a smooth path through some places, to drive or travel along."""
    if len(points) < 2:
        return Err(Problem.INVALID_INPUT, "A path needs at least 2 points")
    curve = bpy.data.curves.new(name, "CURVE")
    curve.dimensions, curve.resolution_u = "3D", 24
    line = curve.splines.new("BEZIER")
    line.bezier_points.add(len(points) - 1)
    for knot, point in zip(line.bezier_points, points, strict=True):
        knot.co = point
        knot.handle_left_type = knot.handle_right_type = "AUTO"
    line.use_cyclic_u = closed
    return Ok(_add(context, bpy.data.objects.new(name, curve)))


def _add(context: Context, obj: Object) -> Object:
    object_mode(context)
    context.collection.objects.link(obj)
    activate(context, obj)
    return obj


def remove_things(context: Context, things: Sequence[Object]) -> int:
    """Delete things and everything that hangs from them."""
    object_mode(context)
    gone = {o.name for thing in things for o in (thing, *thing.children_recursive)}
    for name in gone:
        if name in bpy.data.objects:
            bpy.data.objects.remove(bpy.data.objects[name])
    return len(gone)
