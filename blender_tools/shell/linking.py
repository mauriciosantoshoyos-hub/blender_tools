"""Constrain anything to anything: rigs, single bones, and plain objects."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import bpy
from bpy.types import Constraint, Context, Object, PoseBone
from mathutils import Matrix, Vector

from ..core.links import LINKS, End, LinkSetup, SavedLink, label_of
from ..core.result import Err, Ok, Problem, Result
from .curve_tools import bag_of, curves_of
from .posing import key_bone, rotation_path

type Holder = Object | PoseBone

PREFIX = "BT_"


@dataclass(frozen=True, slots=True)
class LinkRow:
    """One constraint, ready to show in a list. `problem` is empty when it works."""

    owner: End
    name: str
    kind: str
    target: str
    problem: str


def picked(context: Context) -> tuple[End, ...]:
    """Return what's selected, the active thing last. In pose mode that's bones."""
    active = context.active_object
    bone = context.active_pose_bone if context.mode == "POSE" else None
    ends: list[End] = []
    if context.mode == "POSE":
        ends += [End(b.id_data.name, b.name) for b in context.selected_pose_bones or ()]
        ends += [End(o.name) for o in context.selected_objects if o.type != "ARMATURE"]
        last = End(bone.id_data.name, bone.name) if bone else None
    else:
        ends += [End(o.name) for o in context.selected_objects]
        last = End(active.name) if active else None
    return (*(e for e in ends if e != last), last) if last and last in ends else tuple(ends)


def holder(end: End) -> Holder | None:
    """Return the object or bone behind an end, or None when it's gone."""
    obj = bpy.data.objects.get(end.thing)
    if obj is None or not end.bone:
        return obj
    return obj.pose.bones.get(end.bone) if obj.pose else None


def place_of(end: End) -> Matrix:
    """Return where an end is in the world right now."""
    found = holder(end)
    if isinstance(found, PoseBone):
        return found.id_data.matrix_world @ found.matrix
    return found.matrix_world.copy() if found else Matrix()


def _aim(item: Constraint, target: End) -> None:
    item.target = bpy.data.objects[target.thing]
    if hasattr(item, "subtarget"):
        item.subtarget = target.bone


def add_link(context: Context, owner: End, kind: str, target: End | None) -> Result[Constraint]:
    """Constrain one thing to another. Attached things stay where they are.

    Args:
        context: The current context.
        owner: What gets the constraint.
        kind: A key of `LINKS`.
        target: What it's constrained to, when that kind needs something.
    """
    info, held = LINKS[kind], holder(owner)
    if held is None:
        return Err(Problem.WRONG_SELECTION, "Select what should be constrained")
    if info.needs_target and (target is None or holder(target) is None):
        return Err(Problem.WRONG_SELECTION, "Select two things: what follows, then what it follows")
    wrong = _wrong_target(kind, owner, target)
    if wrong:
        return Err(Problem.WRONG_SELECTION, wrong)
    before = place_of(owner)
    item = held.constraints.new(info.blender)
    item.name = PREFIX + kind
    if target and info.needs_target:
        _aim(item, target)
    _settle(context, item, kind, owner, target, before)
    context.view_layer.update()
    return Ok(item)


def _wrong_target(kind: str, owner: End, target: End | None) -> str:
    if target is None or not LINKS[kind].needs_target:
        return ""
    if target == owner or (target.thing == owner.thing and not owner.bone):
        return "Something can't be constrained to itself"
    thing = bpy.data.objects[target.thing]
    if kind == "path" and thing.type != "CURVE":
        return "Select a curve last to follow it"
    if kind == "surface" and thing.type != "MESH":
        return "Select a mesh last to stick to it"
    if _leans_on(target, owner, frozenset()):
        return f"{label_of(target)} already follows {label_of(owner)}, so this would go in a circle"
    return ""


def _leans_on(end: End, on: End, seen: frozenset[End]) -> bool:
    """Whether one end already moves because of another, however indirectly."""
    if end == on:
        return True
    if end in seen:
        return False
    return any(_leans_on(cause, on, seen | {end}) for cause in _causes(end))


def _causes(end: End) -> tuple[End, ...]:
    """What directly moves an end: its parents, its constraints, and the rig that bends it."""
    held = holder(end)
    if held is None:
        return ()
    found = [
        End(c.target.name, getattr(c, "subtarget", "") or "") for c in held.constraints if getattr(c, "target", None)
    ]
    found += [End(c.pole_target.name, c.pole_subtarget) for c in held.constraints if getattr(c, "pole_target", None)]
    if isinstance(held, PoseBone):
        found.append(End(end.thing, held.parent.name) if held.parent else End(end.thing))
        return tuple(found)
    if held.parent:
        found.append(End(held.parent.name, held.parent_bone if held.parent_type == "BONE" else ""))
    for rig in [m.object for m in held.modifiers if m.type == "ARMATURE" and m.object]:
        found += [End(rig.name, b.name) for b in rig.data.bones if b.use_deform]
    return tuple(found)


def _settle(context: Context, item: Constraint, kind: str, owner: End, target: End | None, before: Matrix) -> None:
    """Give each kind of constraint sensible settings, so nothing jumps or spins."""
    if kind == "attach" and target:
        item.inverse_matrix = place_of(target).inverted()
    elif kind == "look_at":
        bone = bool(owner.bone)
        camera = not bone and bpy.data.objects[owner.thing].type in {"CAMERA", "LIGHT"}
        item.track_axis, item.up_axis = ("TRACK_NEGATIVE_Z", "UP_Y") if camera else ("TRACK_Y" if bone else "TRACK_NEGATIVE_Y", "UP_Z")
    elif kind == "surface":
        item.shrinkwrap_type, item.wrap_mode = "NEAREST_SURFACE", "ON_SURFACE"
        item.use_track_normal, item.track_axis = True, "TRACK_Z"
    elif kind == "path":
        item.use_curve_follow, item.use_fixed_location = True, True
        item.forward_axis, item.up_axis = "FORWARD_Y" if owner.bone else "TRACK_NEGATIVE_Y", "UP_Z"
        first, last = context.scene.frame_start, context.scene.frame_end
        for frame, along in ((first, 0.0), (last, 1.0)):
            item.offset_factor = along
            item.keyframe_insert("offset_factor", frame=frame)
        held = holder(owner)
        if held:
            held.location = (0.0, 0.0, 0.0)
    elif kind == "distance" and target:
        item.distance = max((before.translation - place_of(target).translation).length, 1e-4)
        item.limit_mode = "LIMITDIST_INSIDE"
    elif kind == "floor":
        item.use_min_z, item.min_z = True, 0.0
        item.use_transform_limit = True


def grab(context: Context, owner: End, target: End) -> Result[str]:
    """Make something get picked up on this frame, without a jump.

    Args:
        context: The current context.
        owner: What gets picked up, such as a cup.
        target: What picks it up, such as a hand.
    """
    released = release(context, owner) if _held_by(context, owner) else None
    if isinstance(released, Err):
        return released
    frame = context.scene.frame_current
    made = add_link(context, owner, "attach", target)
    if isinstance(made, Err):
        return made
    item = made.value
    item.name = f"{PREFIX}attach_{frame}"
    _key_influence(item, frame, 0.0, 1.0)
    return Ok(f"{label_of(owner)} is held by {label_of(target)} from frame {frame}")


def release(context: Context, owner: End) -> Result[str]:
    """Let go of something on this frame. It stays where it was let go."""
    item, frame, held = _held_by(context, owner), context.scene.frame_current, holder(owner)
    if item is None or held is None:
        return Err(Problem.NOT_FOUND, f"Nothing is holding {label_of(owner)} on this frame")
    place = place_of(owner)
    _key_place(held, frame - 1)
    _key_influence(item, frame, 1.0, 0.0)
    context.view_layer.update()
    if isinstance(held, PoseBone):
        held.matrix = held.id_data.matrix_world.inverted() @ place
    else:
        held.matrix_world = place
    context.view_layer.update()
    _key_place(held, frame)
    _hold_steps(held, (frame - 1,))
    return Ok(f"{label_of(owner)} is let go on frame {frame}")


def _held_by(context: Context, owner: End) -> Constraint | None:
    held = holder(owner)
    links = [c for c in held.constraints if c.name.startswith(f"{PREFIX}attach") and c.influence > 0.5] if held else []
    return links[-1] if links else None


def _key_influence(item: Constraint, frame: int, before: float, after: float) -> None:
    for at, value in ((frame - 1, before), (frame, after)):
        item.influence = value
        item.keyframe_insert("influence", frame=at)
    path = item.path_from_id("influence")
    for curve in curves_of(item.id_data):
        if curve.data_path == path:
            for point in curve.keyframe_points:
                point.interpolation = "CONSTANT"


def _key_place(held: Holder, frame: int) -> None:
    if isinstance(held, PoseBone):
        key_bone(held, frame)
        return
    held.keyframe_insert("location", frame=frame)
    held.keyframe_insert(rotation_path(held), frame=frame)
    held.keyframe_insert("scale", frame=frame)


def _hold_steps(held: Holder, frames: Sequence[int]) -> None:
    """Stop a thing from drifting between the frame before it's let go and that frame."""
    start = held.path_from_id() if isinstance(held, PoseBone) else ""
    for curve in curves_of(held.id_data):
        if curve.data_path.startswith(start) and not curve.data_path.endswith("influence"):
            for point in curve.keyframe_points:
                if round(point.co.x) in frames:
                    point.interpolation = "CONSTANT"


def links_on(ends: Sequence[End]) -> tuple[LinkRow, ...]:
    """Return the constraints on some things, leaving out a rig's inner workings."""
    return tuple(_row(end, item) for end in ends if (held := holder(end)) for item in held.constraints if not item.name.startswith("BT "))


def all_links(context: Context) -> tuple[LinkRow, ...]:
    """Return every constraint in the scene that a person added."""
    ends = [End(o.name) for o in context.scene.objects]
    ends += [End(o.name, b.name) for o in context.scene.objects if o.pose for b in o.pose.bones if b.constraints]
    return links_on(ends)


def _row(owner: End, item: Constraint) -> LinkRow:
    target = getattr(item, "target", None)
    bone = getattr(item, "subtarget", "") if target else ""
    kind = next((k for k, info in LINKS.items() if info.blender == item.type), "")
    problem = ""
    if hasattr(item, "target") and target is None:
        problem = "Its target is missing"
    elif bone and target and target.pose and bone not in target.pose.bones:
        problem = f"There is no bone called {bone}"
    return LinkRow(owner, item.name, kind, label_of(End(target.name, bone)) if target else "", problem)


def find_link(owner: End, name: str) -> Constraint | None:
    """Return a constraint by its name, or None."""
    held = holder(owner)
    return held.constraints.get(name) if held else None


def remove_link(context: Context, owner: End, name: str, keep_place: bool) -> Result[str]:
    """Remove a constraint.

    Args:
        context: The current context.
        owner: What has the constraint.
        name: The constraint.
        keep_place: Leave the thing where the constraint had put it.
    """
    held, item = holder(owner), find_link(owner, name)
    if held is None or item is None:
        return Err(Problem.NOT_FOUND, "That constraint is already gone")
    place = place_of(owner)
    held.constraints.remove(item)
    if keep_place:
        context.view_layer.update()
        if isinstance(held, PoseBone):
            held.matrix = held.id_data.matrix_world.inverted() @ place
        else:
            held.matrix_world = place
    return Ok(f"{label_of(owner)} is free")


def bake_links(context: Context, ends: Sequence[End]) -> Result[str]:
    """Turn constrained motion into plain keyframes and drop the constraints."""
    first, last, before = context.scene.frame_start, context.scene.frame_end, context.scene.frame_current
    held = [(end, item) for end in ends if (item := holder(end)) and any(not c.name.startswith("BT ") for c in item.constraints)]
    if not held:
        return Err(Problem.WRONG_SELECTION, "Select something that has constraints")
    places: dict[End, list[Matrix]] = {end: [] for end, _ in held}
    for frame in range(first, last + 1):
        context.scene.frame_set(frame)
        for end, _ in held:
            places[end].append(place_of(end))
    for _, item in held:
        for link in [c for c in item.constraints if not c.name.startswith("BT ")]:
            path, bag = link.path_from_id("influence").rsplit(".", 1)[0], bag_of(item.id_data)
            if bag:
                for curve in [c for c in curves_of(item.id_data) if c.data_path.startswith(path)]:
                    bag.fcurves.remove(curve)
            item.constraints.remove(link)
    for index, frame in enumerate(range(first, last + 1)):
        context.scene.frame_set(frame)
        for end, item in held:
            if isinstance(item, PoseBone):
                item.matrix = item.id_data.matrix_world.inverted() @ places[end][index]
            else:
                item.matrix_world = places[end][index]
            _key_place(item, frame)
    context.scene.frame_set(before)
    return Ok(f"Baked {last - first + 1} frames for {len(held)} thing{'s' if len(held) > 1 else ''}")


def read_links(ends: Sequence[End]) -> LinkSetup:
    """Return the constraints on some things as plain data."""
    saved = []
    for row in links_on(ends):
        item = find_link(row.owner, row.name)
        if item is None or not row.kind or row.problem:
            continue
        target = End(item.target.name, getattr(item, "subtarget", "")) if getattr(item, "target", None) else None
        offset = tuple(float(v) for line in item.inverse_matrix for v in line) if row.kind == "attach" else ()
        saved.append(SavedLink(row.owner, row.kind, row.name, target, float(item.influence), offset))
    return LinkSetup(tuple(saved))


def write_links(context: Context, setup: LinkSetup) -> Result[str]:
    """Make saved constraints again on the things that are in this scene."""
    made = 0
    for link in setup.links:
        if link.kind not in LINKS or holder(link.owner) is None or (link.target and holder(link.target) is None):
            continue
        done = add_link(context, link.owner, link.kind, link.target)
        if isinstance(done, Err):
            continue
        done.value.influence = link.influence
        if len(link.offset) == 16 and link.kind == "attach":
            done.value.inverse_matrix = Matrix([Vector(link.offset[i : i + 4]) for i in range(0, 16, 4)])
        made += 1
    if not made:
        return Err(Problem.INVALID_INPUT, "Nothing in this scene has the names this setup uses")
    skipped = len(setup.links) - made
    return Ok(f"{made} constraints added" + (f", {skipped} skipped because something is missing" if skipped else ""))
