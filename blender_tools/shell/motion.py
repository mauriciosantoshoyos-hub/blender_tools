"""Animation: clean curves, set tangents, add in-betweens, loops and ready-made motion."""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence

import bpy
from bpy.types import Context, FCurve, Object, PoseBone
from mathutils import Euler, Matrix, Quaternion, Vector

from ..core.animation import AnimationClip, Channel
from ..core.bone_match import match_bones
from ..core.curves import (
    TANGENTS,
    Key,
    between,
    close_loop,
    count_problems,
    hold,
    on_frames,
    redundant,
    remove_spikes,
    retime,
    simplify,
    smooth,
    unwrap_turns,
)
from ..core.drive import Drive, Feel, Track, drive, follow_path, unwrap
from ..core.gaits import GAITS, Beat, make_cycle
from ..core.result import Err, Ok, Problem, Result
from ..core.rig import ROOT
from ..core.vectors import Vec3
from ..core.vehicle import VehicleRig
from .common import vec
from .curve_tools import animated, clear_keys, curves_of, keys, put_keys, put_samples, samples
from .posing import is_control, refresh, rig_size, rotation_path


def working_curves(context: Context) -> tuple[FCurve, ...]:
    """Return the curves the user is working on.

    That's the curves with selected keys. Without any, it's the curves of the
    selected bones in pose mode, or of the selected objects.
    """
    chosen = context.selected_objects or ([context.active_object] if context.active_object else [])
    curves = animated(chosen)
    with_keys = tuple(c for c in curves if any(p.select_control_point for p in c.keyframe_points))
    if with_keys and len(with_keys) < len(curves):
        return with_keys
    bones = context.selected_pose_bones or ()
    if bones:
        starts = tuple(f'pose.bones["{b.name}"]' for b in bones)
        of_bones = tuple(c for c in curves if c.data_path.startswith(starts))
        return of_bones or curves
    return curves


def is_angle(curve: FCurve) -> bool:
    """Whether a curve holds an angle in radians."""
    return curve.data_path.endswith("rotation_euler")


def look_over(curves: Sequence[FCurve]) -> dict[str, int]:
    """Count what a cleanup would fix on some curves."""
    return dict(count_problems([keys(c) for c in curves], [is_angle(c) for c in curves]))


def clean(curves: Sequence[FCurve], strength: float) -> tuple[int, int]:
    """Reduce curves to the fewest keys that keep their motion.

    Args:
        curves: The curves to clean.
        strength: From 0 for only what does nothing, to 1 for bold smoothing.

    Returns:
        How many keys there were, and how many are left.
    """
    before = after = 0
    for curve in curves:
        found = samples(curve)
        before += len(curve.keyframe_points)
        if len(found) < 3 or any(p.interpolation == "CONSTANT" for p in curve.keyframe_points):
            after += len(curve.keyframe_points)
            continue
        values = [value for _, value in found]
        if is_angle(curve):
            values = list(unwrap_turns(values))
            found = tuple((frame, value) for (frame, _), value in zip(found, values, strict=True))
        reach = max(values) - min(values)
        tolerance = max(reach * (0.002 + strength * 0.03), 1e-5)
        if len(curve.keyframe_points) > 2:
            put_keys(curve, simplify(found, tolerance))
        after += len(curve.keyframe_points)
    return before, after


def smooth_out(curves: Sequence[FCurve], strength: float) -> None:
    """Iron out jitter and single-frame pops, then keep only the keys that matter.

    Args:
        curves: The curves, often from motion capture.
        strength: How many frames to average over.
    """
    for curve in curves:
        found = samples(curve)
        if len(found) < 3:
            continue
        reach = max(v for _, v in found) - min(v for _, v in found)
        calm = smooth(remove_spikes(found, reach * 0.15), strength)
        put_keys(curve, simplify(calm, max(reach * 0.004, 1e-5)))


def drop_extra_keys(curves: Sequence[FCurve]) -> int:
    """Remove keys that change nothing. Returns how many went."""
    dropped = 0
    for curve in curves:
        for index in reversed(redundant(keys(curve), 1e-6)):
            curve.keyframe_points.remove(curve.keyframe_points[index], fast=True)
            dropped += 1
        curve.update()
    return dropped


def fix_flips(curves: Sequence[FCurve]) -> None:
    """Take out sudden full turns, which make a rotation spin the long way round."""
    for curve in curves:
        if is_angle(curve):
            steady = unwrap_turns([p.co.y for p in curve.keyframe_points])
            for point, value in zip(curve.keyframe_points, steady, strict=True):
                change = value - point.co.y
                point.co.y, point.handle_left.y, point.handle_right.y = value, point.handle_left.y + change, point.handle_right.y + change
            curve.update()


def snap_to_frames(curves: Sequence[FCurve]) -> None:
    """Move keys that sit between frames onto whole frames."""
    for curve in curves:
        found = keys(curve)
        if any(abs(frame - round(frame)) > 1e-4 for frame, _ in found):
            put_samples(curve, on_frames(found))


def set_tangents(curves: Sequence[FCurve], name: str) -> int:
    """Change how keys join their neighbours.

    Args:
        curves: The curves. If any of their keys are selected, only those change.
        name: A key of `TANGENTS`.

    Returns:
        How many keys changed.
    """
    style, changed = TANGENTS[name], 0
    chosen = any(p.select_control_point for c in curves for p in c.keyframe_points)
    for curve in curves:
        # Updating a curve can move its keys in memory, so they're found by number each time.
        picked = [i for i, p in enumerate(curve.keyframe_points) if p.select_control_point or not chosen]
        for index in picked:
            point = curve.keyframe_points[index]
            point.interpolation, point.easing = style.interpolation, style.easing
            point.handle_left_type = point.handle_right_type = style.handles
        curve.update()
        if style.flat:
            for index in picked:
                point = curve.keyframe_points[index]
                point.handle_left.y = point.handle_right.y = point.co.y
            curve.update()
        changed += len(picked)
    return changed


def change_time(curves: Sequence[FCurve], pivot: float, factor: float, shift: float) -> None:
    """Stretch or move keys in time.

    Args:
        curves: The curves.
        pivot: The frame that stays put.
        factor: 2 takes twice as long, 0.5 half as long.
        shift: Frames to move everything by.
    """
    for curve in curves:
        for point in curve.keyframe_points:
            for spot in (point.co, point.handle_left, point.handle_right):
                spot.x = retime(spot.x, pivot, factor, shift)
        curve.update()


def animate_on(curves: Sequence[FCurve], step: int) -> None:
    """Hold each drawing for a few frames, for the look of hand-drawn animation."""
    for curve in curves:
        found = samples(curve)
        if len(found) > 1:
            put_samples(curve, hold(found, step), "CONSTANT")


def in_between(curves: Sequence[FCurve], frame: float, amount: float) -> int:
    """Add a key between the ones on either side.

    Args:
        curves: The curves.
        frame: Where to add it.
        amount: 0 copies the key before, 1 the key after. Beyond that overshoots.

    Returns:
        How many curves had a key on both sides.
    """
    added = 0
    for curve in curves:
        found = [k for k in keys(curve) if abs(k[0] - frame) > 0.01]
        before = [v for f, v in found if f < frame]
        after = [v for f, v in found if f > frame]
        if before and after:
            curve.keyframe_points.insert(frame, between(before[-1], after[0], amount))
            curve.update()
            added += 1
    return added


def make_loop(curves: Sequence[FCurve], travels: Callable[[FCurve], bool]) -> None:
    """Make curves repeat forever without a seam.

    Args:
        curves: The curves to loop.
        travels: Says which curves carry on from where they ended, such as the
            forward movement of a walk, and shouldn't be bent back to the start.
    """
    for curve in curves:
        found = samples(curve)
        if len(found) < 3:
            continue
        onward = travels(curve)
        if not onward and abs(found[0][1] - found[-1][1]) > 1e-5:
            closed = close_loop(found, len(found) // 4)
            put_keys(curve, simplify(closed, max(abs(found[0][1]) * 1e-4, 1e-4)))
        if not any(m.type == "CYCLES" for m in curve.modifiers):
            cycle = curve.modifiers.new("CYCLES")
            cycle.mode_before = cycle.mode_after = "REPEAT_OFFSET" if onward else "REPEAT"


def add_motion(context: Context, rig: Object, name: str, travel: bool, speed: float) -> Result[str]:
    """Give a character a ready-made looping motion.

    Args:
        context: The current context.
        rig: A character rig.
        name: A key of `GAITS`.
        travel: Move forward through the scene; otherwise stay on the spot.
        speed: 1 is the usual speed, 2 twice as fast.
    """
    if "torso" not in rig.pose.bones:
        return Err(Problem.WRONG_SELECTION, "Ready-made motion needs a character rig from the Character tool")
    gait, size, first = GAITS[name], rig_size(rig), context.scene.frame_start
    cycle = make_cycle(gait, "front_foot_ik.L" in rig.pose.bones, _arm_rest(rig))
    pace = 1.0 / max(speed, 0.05)
    clear_keys(rig)
    for bone in rig.pose.bones:
        if is_control(bone):
            bone.location, bone.scale = (0.0, 0.0, 0.0), (1.0, 1.0, 1.0)
            bone.rotation_quaternion, bone.rotation_euler = (1.0, 0.0, 0.0, 0.0), (0.0, 0.0, 0.0)
    _set_switches(rig, first)
    for control, beats in cycle.beats.items():
        if control in rig.pose.bones:
            _key_beats(rig, control, beats, size, first, pace)
    if travel and cycle.travel > 0.0:
        root = rig.pose.bones[ROOT]
        for beat, along in ((0, 0.0), (cycle.frames, cycle.travel * size)):
            root.location = _to_bone(rig, ROOT) @ Vector((0.0, -along, 0.0))
            root.keyframe_insert("location", frame=first + beat * pace, group=ROOT)
        root.location = (0.0, 0.0, 0.0)
    curves = curves_of(rig)
    for curve in curves:
        if curve.data_path == f'pose.bones["{ROOT}"].location':
            for point in curve.keyframe_points:
                point.interpolation = "LINEAR"
    for control, beats in cycle.beats.items():
        _plant(curves, control, {round(first + b.frame * pace, 3) for b in beats if b.planted})
    for curve in curves:
        cycler = curve.modifiers.new("CYCLES")
        onward = curve.data_path.startswith(f'pose.bones["{ROOT}"].location')
        cycler.mode_before = cycler.mode_after = "REPEAT_OFFSET" if onward else "REPEAT"
    rig.animation_data.action.name = f"{rig.name} {gait.label}"
    refresh(rig)
    return Ok(f"{rig.name} can {gait.label.lower()}" if name != "idle" else f"{rig.name} is breathing")


def _plant(curves: Sequence[FCurve], control: str, frames: set[float]) -> None:
    """Keep a foot moving evenly while it's on the ground, so it doesn't slide."""
    for curve in curves:
        if frames and curve.data_path == f'pose.bones["{control}"].location':
            for point in curve.keyframe_points:
                if round(point.co.x, 3) in frames:
                    point.interpolation = "LINEAR"


def _arm_rest(rig: Object) -> float:
    """How far below level the arms point at rest, in degrees."""
    bone = rig.data.bones.get("upper_arm_fk.L")
    if bone is None:
        return 0.0
    along = (bone.tail_local - bone.head_local).normalized()
    return math.degrees(math.atan2(-along.z, abs(along.x)))


def _set_switches(rig: Object, frame: int) -> None:
    """Walk on IK feet with FK arms."""
    root = rig.pose.bones[ROOT]
    for name in [k for k, v in root.items() if "_ik" in k and isinstance(v, float)]:
        root[name] = 0.0 if name.startswith("arm") else 1.0
        root.keyframe_insert(f'["{name}"]', frame=frame, group=ROOT)


def _to_bone(rig: Object, name: str) -> Matrix:
    """Turn a direction of the character into a direction of a bone at rest."""
    return rig.data.bones[name].matrix_local.to_3x3().inverted()


def _key_beats(rig: Object, control: str, beats: Sequence[Beat], size: float, first: int, pace: float) -> None:
    bone = rig.pose.bones[control]
    rest = rig.data.bones[control].matrix_local.to_quaternion()
    moves = any(any(beat.move) for beat in beats) and not all(bone.lock_location)
    for beat in beats:
        frame = first + beat.frame * pace
        if moves:
            bone.location = _to_bone(rig, control) @ (Vector(beat.move) * size)
            bone.keyframe_insert("location", frame=frame, group=control)
        turn = Euler([math.radians(a) for a in beat.turn], "XYZ").to_quaternion()
        local = rest.inverted() @ turn @ rest
        if bone.rotation_mode == "QUATERNION":
            local.make_compatible(bone.rotation_quaternion)
            bone.rotation_quaternion = local
        else:
            bone.rotation_euler = local.to_euler(bone.rotation_mode, bone.rotation_euler)
        bone.keyframe_insert(rotation_path(bone), frame=frame, group=control)


def read_clip(owner: Object) -> Result[AnimationClip]:
    """Return an object's or rig's animation as plain data."""
    curves = curves_of(owner)
    if not curves:
        return Err(Problem.NOT_FOUND, f"{owner.name} isn't animated")
    channels = tuple(_read_channel(curve) for curve in curves if curve.keyframe_points)
    size = rig_size(owner) if owner.type == "ARMATURE" else 1.0
    return Ok(AnimationClip(float(bpy.context.scene.render.fps), size, channels))


def _read_channel(curve: FCurve) -> Channel:
    loops = next((m.mode_after for m in curve.modifiers if m.type == "CYCLES"), "")
    points = tuple(
        (float(p.co.x), float(p.co.y), float(p.handle_left.x), float(p.handle_left.y), float(p.handle_right.x), float(p.handle_right.y))
        for p in curve.keyframe_points
    )
    joins = tuple(p.interpolation for p in curve.keyframe_points)
    handles = tuple(p.handle_left_type for p in curve.keyframe_points)
    return Channel(curve.data_path, curve.array_index, points, joins, handles, loops)


def write_clip(owner: Object, clip: AnimationClip, first: float) -> Result[int]:
    """Give an object or rig a saved animation, replacing the one it has.

    Args:
        owner: The object or rig.
        clip: The animation.
        first: The frame its first key lands on.

    Returns:
        How many channels fit, or an error when none of its bones are there.
    """

    def fits(channel: Channel) -> bool:
        bone = channel.bone
        return bone in owner.pose.bones if bone and owner.type == "ARMATURE" else not bone

    channels = [c for c in clip.channels if fits(c) and c.points]
    if not channels:
        return Err(Problem.INVALID_INPUT, f"This animation is for a different kind of rig than {owner.name}")
    ratio = rig_size(owner) / clip.size if owner.type == "ARMATURE" and clip.size > 0.0 else 1.0
    begin = min(c.points[0][0] for c in channels)
    clear_keys(owner)
    animation = owner.animation_data_create()
    action = bpy.data.actions.new(f"{owner.name} animation")
    animation.action = action
    animation.action_slot = action.slots.new("OBJECT", owner.name)
    for channel in channels:
        curve = action.fcurve_ensure_for_datablock(owner, channel.path, index=channel.index, group_name=channel.bone or "Object")
        _write_channel(curve, channel, first - begin, ratio if channel.bone and channel.path.endswith("location") else 1.0)
    return Ok(len(channels))


def _write_channel(curve: FCurve, channel: Channel, shift: float, ratio: float) -> None:
    points = curve.keyframe_points
    points.clear()
    points.add(len(channel.points))
    for point, spot, join, handle in zip(points, channel.points, channel.joins, channel.handles, strict=True):
        point.co = (spot[0] + shift, spot[1] * ratio)
        point.interpolation = join
        point.handle_left_type = point.handle_right_type = handle
        point.handle_left = (spot[2] + shift, spot[3] * ratio)
        point.handle_right = (spot[4] + shift, spot[5] * ratio)
    if channel.loops:
        cycle = curve.modifiers.new("CYCLES")
        cycle.mode_before = cycle.mode_after = channel.loops
    curve.update()


def copy_capture(context: Context, source: Object, target: Object) -> Result[str]:
    """Move an animation from any skeleton, such as motion capture, onto one of our characters.

    Args:
        context: The current context.
        source: The animated skeleton.
        target: The character rig that receives the motion, on its FK controls.
    """
    if "torso" not in target.pose.bones:
        return Err(Problem.WRONG_SELECTION, "Select the skeleton first, then a character rig last")
    pairs = {ours: theirs for ours, theirs in match_bones([b.name for b in source.pose.bones]).items() if ours in target.pose.bones}
    if len(pairs) < 5:
        return Err(Problem.INVALID_INPUT, f"Too few of the bones in {source.name} have names we know")
    curves = curves_of(source)
    if not curves:
        return Err(Problem.NOT_FOUND, f"{source.name} isn't animated")
    first, last = round(min(c.range()[0] for c in curves)), round(max(c.range()[1] for c in curves))
    order = [b.name for b in target.pose.bones if b.name in pairs]
    root, before = target.pose.bones[ROOT], context.scene.frame_current
    clear_keys(target)
    for name in [k for k, v in root.items() if "_ik" in k and isinstance(v, float)]:
        root[name] = 0.0
        root.keyframe_insert(f'["{name}"]', frame=first, group=ROOT)
    scale = _hip_height(target, "hips") / max(_hip_height(source, pairs.get("hips", order[0])), 1e-6)
    for frame in range(first, last + 1):
        context.scene.frame_set(frame)
        _copy_frame(source, target, pairs, order, scale, frame)
    context.scene.frame_set(before)
    clean([c for c in curves_of(target) if not c.data_path.endswith('"]')], 0.1)
    return Ok(f"Copied {last - first + 1} frames onto {target.name}, using {len(pairs)} bones")


def _hip_height(rig: Object, bone: str) -> float:
    lows = [min(b.head_local.z, b.tail_local.z) for b in rig.data.bones]
    return float((rig.data.bones[bone].head_local.z - min(lows)) * rig.matrix_world.to_scale().z)


def _copy_frame(source: Object, target: Object, pairs: dict[str, str], order: Sequence[str], scale: float, frame: int) -> None:
    turn_source, turn_target = source.matrix_world.to_quaternion(), target.matrix_world.to_quaternion()
    done: dict[str, Quaternion] = {}
    for name in order:
        theirs = source.pose.bones[pairs[name]]
        change = turn_source @ theirs.matrix.to_quaternion() @ (turn_source @ theirs.bone.matrix_local.to_quaternion()).inverted()
        bone = target.pose.bones[name]
        rest = bone.bone.matrix_local.to_quaternion()
        goal = turn_target.inverted() @ change @ turn_target @ rest
        above = _above(bone, done)
        local = rest.inverted() @ above.inverted() @ goal
        done[name] = goal @ rest.inverted()
        if name == "hips":
            _copy_travel(source, theirs, target, scale, frame)
        _key_turn(bone, local, frame)


def _above(bone: PoseBone, done: dict[str, Quaternion]) -> Quaternion:
    """How far the nearest copied bone above has turned from its rest."""
    parent = bone.parent
    while parent:
        if parent.name in done:
            return done[parent.name]
        parent = parent.parent
    return Quaternion()


def _copy_travel(source: Object, theirs: PoseBone, target: Object, scale: float, frame: int) -> None:
    moved = (source.matrix_world @ theirs.matrix).translation - (source.matrix_world @ theirs.bone.matrix_local).translation
    torso = target.pose.bones["torso"]
    torso.location = _to_bone(target, "torso") @ (target.matrix_world.to_3x3().inverted() @ (moved * scale))
    torso.keyframe_insert("location", frame=frame, group="torso")


def _key_turn(bone: PoseBone, turn: Quaternion, frame: int) -> None:
    if bone.rotation_mode == "QUATERNION":
        turn.make_compatible(bone.rotation_quaternion)
        bone.rotation_quaternion = turn
    else:
        bone.rotation_euler = turn.to_euler(bone.rotation_mode, bone.rotation_euler)
    bone.keyframe_insert(rotation_path(bone), frame=frame, group=bone.name)


def path_points(obj: Object, context: Context) -> tuple[Vec3, ...]:
    """Return points along a curve object, in world space."""
    shown = obj.evaluated_get(context.evaluated_depsgraph_get())
    mesh = shown.to_mesh()
    points = tuple(vec(obj.matrix_world @ v.co) for v in mesh.vertices)
    shown.to_mesh_clear()
    return points


def drive_along(context: Context, rig: Object, plan: VehicleRig, path: Object, frames: int, feel: Feel) -> Result[str]:
    """Drive a vehicle along a curve, with rolling wheels, steering and lean.

    Args:
        context: The current context.
        rig: The vehicle rig.
        plan: Its wheels.
        path: The curve to follow.
        frames: How long the drive takes.
        feel: How the body reacts.
    """
    points = path_points(path, context)
    if len(points) < 2:
        return Err(Problem.WRONG_SELECTION, "The path needs at least two points")
    track = follow_path(points, max(frames, 2))
    _key_drive(rig, drive(track, plan.wheels, context.scene.render.fps, feel), context.scene.frame_start, move=True)
    return Ok(f"{rig.name} drives along {path.name} in {frames} frames")


def drive_from_keys(context: Context, rig: Object, plan: VehicleRig, feel: Feel) -> Result[str]:
    """Add rolling wheels, steering and lean to a vehicle that's already animated.

    Args:
        context: The current context.
        rig: The vehicle rig, with keys on its root control.
        plan: Its wheels.
        feel: How the body reacts.
    """
    moving = [c for c in curves_of(rig) if c.data_path.startswith((f'pose.bones["{ROOT}"]', "location", "rotation"))]
    if not moving:
        return Err(Problem.NOT_FOUND, "Animate the vehicle's root control first, or select a path to drive along")
    first, last = round(min(c.range()[0] for c in moving)), round(max(c.range()[1] for c in moving))
    before, places, turns = context.scene.frame_current, [], []
    for frame in range(first, last + 1):
        context.scene.frame_set(frame)
        place = rig.matrix_world @ rig.pose.bones[ROOT].matrix
        places.append(vec(place.translation))
        forward = place.to_3x3() @ Vector((0.0, -1.0, 0.0))
        turns.append(math.atan2(forward.x, -forward.y))
    context.scene.frame_set(before)
    _key_drive(rig, drive(Track(tuple(places), unwrap(turns)), plan.wheels, context.scene.render.fps, feel), first, move=False)
    return Ok(f"Wheels, steering and lean added to {last - first + 1} frames")


def _key_drive(rig: Object, motion: Drive, first: int, move: bool) -> None:
    bones = rig.pose.bones
    channels: list[tuple[str, str, int, Sequence[float]]] = [("steering", "rotation_euler", 2, motion.steering)]
    bones["steering"].rotation_mode = bones["body"].rotation_mode = "XYZ"
    channels += [("body", "rotation_euler", 0, motion.pitch), ("body", "rotation_euler", 1, motion.roll)]
    channels += [(name, "rotation_euler", 0, turns) for name, turns in motion.wheels.items() if name in bones]
    if move:
        root = bones[ROOT]
        root.rotation_mode = "XYZ"
        rest = (rig.matrix_world @ root.bone.matrix_local).inverted()
        places = [rest @ Vector(p) for p in motion.track.positions]
        channels += [(ROOT, "location", axis, [p[axis] for p in places]) for axis in range(3)]
        channels.append((ROOT, "rotation_euler", 2, motion.track.headings))
    for bone, path, index, values in channels:
        _key_channel(rig, bone, path, index, values, first)
    refresh(rig)


def _key_channel(rig: Object, bone: str, path: str, index: int, values: Sequence[float], first: int) -> None:
    full = f'pose.bones["{bone}"].{path}'
    rig.pose.bones[bone].keyframe_insert(path, index=index, frame=first, group=bone)
    curve = next(c for c in curves_of(rig) if c.data_path == full and c.array_index == index)
    found = tuple((float(first + i), float(value)) for i, value in enumerate(values))
    reach = max(values) - min(values)
    put_keys(curve, simplify(found, max(reach * 0.001, 1e-5)) or (Key(float(first), 0.0),))


