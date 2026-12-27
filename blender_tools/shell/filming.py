"""Put camera rigs into the scene, and read them back."""

from __future__ import annotations

import math
from dataclasses import replace

import bpy
from bpy.types import Context, Object
from mathutils import Matrix

from ..core.cameras import CameraKey, CameraRig, camera_keys, sensor_used
from ..core.document import Kind, open_as
from ..core.result import Err, Ok, Problem, Result
from ..core.vectors import Vec3
from .common import Role, collection, get_role, recall, remember, set_role, vec
from .curve_tools import clear_keys, curves_of
from .subject import find_subject


def camera_rigs(context: Context) -> tuple[Object, ...]:
    """Return every camera rig in the scene, by name."""
    rigs = [o for o in context.scene.objects if o.type == "EMPTY" and get_role(o) is Role.CAMERA]
    return tuple(sorted(rigs, key=lambda o: o.name))


def rig_camera(rig: Object) -> Object | None:
    """Return the camera of a camera rig, or None when it was deleted."""
    return next((o for o in rig.children if o.type == "CAMERA"), None)


def current_camera_rig(context: Context) -> Object | None:
    """Return the camera rig that's active, or else the one the scene films with."""
    for obj in (context.view_layer.objects.active, context.scene.camera):
        for candidate in (obj, obj.parent if obj else None):
            if candidate and candidate.type == "EMPTY" and get_role(candidate) is Role.CAMERA:
                return candidate
    return next(iter(camera_rigs(context)), None)


# Shots that aim this high are about a face. A grown-up is about this many heads tall, with room for a hat.
FACE_AIM, HEADS_TALL = 0.8, 6.5


def _face_of(context: Context, name: str) -> tuple[Vec3, float] | None:
    """Return the middle of a character's face and how tall its head is, or None when it has no head."""
    rig = bpy.data.objects.get(name)
    head = rig.pose.bones.get("DEF-head") if rig and rig.pose and get_role(rig) is Role.CHARACTER else None
    if rig is None or head is None:
        return None
    low, high = rig.matrix_world @ head.head, rig.matrix_world @ head.tail
    return vec(low.lerp(high, 0.42)), float((high - low).length)


def add_camera(context: Context, plan: CameraRig, name: str = "", first: int | None = None) -> Result[Object]:
    """Frame the subject with a new camera.

    Args:
        context: The current context.
        plan: The shot, the move and its length.
        name: Name for the camera; the shot's name when left out.
        first: The frame the move starts on; the scene's first when left out.

    Returns:
        The rig: an empty the camera looks at. Turning it swings the camera around.
    """
    subject = find_subject(context)
    if isinstance(subject, Err):
        return subject
    seen = subject.value
    home = collection(context, "Cameras")
    title = name or plan.shot.label
    rig, camera = bpy.data.objects.new(f"{title} Rig", None), bpy.data.objects.new(title, bpy.data.cameras.new(title))
    for obj in (rig, camera):
        home.objects.link(obj)
        set_role(obj, Role.CAMERA)
    camera.parent = rig
    rig.empty_display_type, rig.empty_display_size = "PLAIN_AXES", seen.size * 0.12
    x, y, _ = seen.center
    rig.location = (x, y, seen.low[2] + seen.height * plan.shot.aim)
    rig["bt_height"], rig["bt_width"] = seen.height, seen.width
    face = _face_of(context, seen.rig) if plan.shot.aim >= FACE_AIM else None
    if face:
        rig.location, tall = face
        # Heads differ a lot in size, so a close shot goes by the head and not by the body.
        rig["bt_height"] = min(seen.height * 2.0, tall * HEADS_TALL)
        rig["bt_width"] = 0.0
    apply_plan(context, rig, plan, context.scene.frame_start if first is None else first)
    context.scene.camera = camera
    context.view_layer.objects.active = rig
    return Ok(rig)


def apply_plan(context: Context, rig: Object, plan: CameraRig, first: int) -> None:
    """Set a camera rig to a shot and a move, replacing the ones it had.

    Args:
        context: The current context.
        rig: The camera rig.
        plan: The shot, the move and its length.
        first: The frame the move starts on.
    """
    camera = rig_camera(rig)
    if camera is None:
        return
    remember(rig, Kind.CAMERA_RIG, plan)
    data, render = camera.data, context.scene.render
    data.sensor_fit = "AUTO"
    sensor = sensor_used(data.sensor_width, render.resolution_x, render.resolution_y)
    aspect = render.resolution_x / render.resolution_y
    start, end = camera_keys(plan, float(rig["bt_height"]), float(rig["bt_width"]), sensor, aspect)
    for owner in (rig, camera, data):
        clear_keys(owner)
    base = rig.location.z
    _place(rig, camera, start, base)
    camera.rotation_euler = (math.pi / 2.0, math.radians(plan.shot.tilt), 0.0)
    if replace(end, frame=start.frame) != start:
        _animate(rig, camera, (start, end), base, first, plan.move.even)
    if plan.move.shake > 0.0:
        _shake(camera, plan.move.shake)
    data.dof.use_dof = plan.shot.blur > 0.0
    data.dof.focus_object = rig
    if plan.shot.blur > 0.0:
        data.dof.aperture_fstop = plan.shot.blur
    data.clip_start, data.clip_end = max(start.distance * 0.001, 1e-4), max(start.distance, end.distance) * 200.0
    data.display_size = max(float(rig["bt_height"]) * 0.15, 0.02)


def _place(rig: Object, camera: Object, key: CameraKey, base: float) -> None:
    rig.rotation_euler = (-key.up, 0.0, key.around)
    rig.location.z = base + key.lift
    camera.location = (key.slide, -key.distance, 0.0)
    camera.data.lens = key.lens


def _animate(rig: Object, camera: Object, keys: tuple[CameraKey, CameraKey], base: float, first: int, even: bool) -> None:
    for key in keys:
        _place(rig, camera, key, base)
        frame = first + key.frame - keys[0].frame
        rig.keyframe_insert("rotation_euler", frame=frame)
        rig.keyframe_insert("location", index=2, frame=frame)
        camera.keyframe_insert("location", frame=frame)
        camera.data.keyframe_insert("lens", frame=frame)
    for owner in (rig, camera, camera.data):
        for curve in curves_of(owner):
            for point in curve.keyframe_points:
                point.interpolation = "LINEAR" if even else "BEZIER"
    _place(rig, camera, keys[0], base)


def _shake(camera: Object, strength: float) -> None:
    """Add the small, uneven movement of a camera held by hand."""
    for path, count, size, pace in (("delta_location", 3, 0.012, 22.0), ("delta_rotation_euler", 3, 0.010, 26.0)):
        reach = abs(camera.location.y) * size if path == "delta_location" else size
        camera.keyframe_insert(path, frame=1)
        for index in range(count):
            curve = next(c for c in curves_of(camera) if c.data_path == path and c.array_index == index)
            for scale, share, phase in ((pace, 1.0, 11.0), (pace * 0.3, 0.3, 47.0)):
                noise = curve.modifiers.new("NOISE")
                noise.scale, noise.strength, noise.phase = scale, reach * strength * share * 2.0, phase + index * 31.0
                noise.blend_type = "ADD"


def follow_subject(context: Context, rig: Object, on: bool) -> Result[str]:
    """Make a camera rig travel with the character or vehicle it films, or stop.

    Args:
        context: The current context.
        rig: The camera rig.
        on: Whether to follow.
    """
    for item in [c for c in rig.constraints if c.name == "Follow subject"]:
        rig.constraints.remove(item)
    if not on:
        return Ok("The camera stays put")
    subject = find_subject(context)
    if isinstance(subject, Err):
        return subject
    target = bpy.data.objects.get(subject.value.rig)
    if target is None:
        return Err(Problem.WRONG_SELECTION, "Select a rigged character, vehicle or prop to follow")
    follow = rig.constraints.new("CHILD_OF")
    follow.name, follow.target = "Follow subject", target
    follow.subtarget = next((n for n in ("torso", "body", "main", "root") if n in target.pose.bones), "")
    # Only the travel is copied, so a bouncing walk doesn't shake or spin the shot.
    for part in ("use_location_z", "use_rotation_x", "use_rotation_y", "use_rotation_z", "use_scale_x", "use_scale_y", "use_scale_z"):
        setattr(follow, part, False)
    anchor = target.matrix_world @ target.pose.bones[follow.subtarget].matrix if follow.subtarget else target.matrix_world
    x, y, _ = anchor.translation
    follow.inverse_matrix = Matrix.Translation((-x, -y, 0.0))
    return Ok(f"The camera follows {target.name}")


def read_plan(rig: Object) -> Result[CameraRig]:
    """Return a camera rig's shot and move, with the lens and blur it has now."""
    document = recall(rig)
    if isinstance(document, Err):
        return document
    plan = open_as(document.value, Kind.CAMERA_RIG, CameraRig)
    camera = rig_camera(rig)
    if isinstance(plan, Err) or camera is None:
        return plan
    data = camera.data
    blur = float(data.dof.aperture_fstop) if data.dof.use_dof else 0.0
    lens = plan.value.shot.lens if plan.value.move.keep_size else float(data.lens)
    return Ok(replace(plan.value, shot=replace(plan.value.shot, lens=lens, blur=blur)))


def bind_shot(context: Context, camera: Object, frame: int) -> None:
    """Cut to a camera at a frame, with a marker on the timeline."""
    markers = context.scene.timeline_markers
    for old in [m for m in markers if m.frame == frame and m.camera]:
        markers.remove(old)
    marker = markers.new(camera.name, frame=frame)
    marker.camera = camera
