"""The steps of rigging anything: place markers, adjust them, build, attach."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import replace

import bpy
from bpy.types import Context, Object

from ..core.character import CharacterRig, build_character, place_markers
from ..core.document import Document, Kind, open_as
from ..core.lips import FACE_BONES
from ..core.prop import BENDS, PropRig, build_prop, plan_prop
from ..core.prop import slots as prop_slots
from ..core.refit import refit_character, refit_prop, refit_vehicle
from ..core.result import Err, Ok, Problem, Result
from ..core.rig import DEFORM, RigSpec
from ..core.vectors import Vec3, bounds
from ..core.vehicle import VehicleRig, build_vehicle, plan_vehicle
from ..core.vehicle import slots as vehicle_slots
from .common import Role, activate, collection, object_mode, recall, remember, selected, set_role, skinned_meshes, vec, world_points
from .faces import dress_mouth
from .rig_builder import build_rig
from .skin import attach_rigid, attach_soft, pieces

type Plan = CharacterRig | VehicleRig | PropRig

MARKER, MESHES, REBUILD = "bt_marker", "bt_meshes", "bt_rebuild"
KINDS: Mapping[Role, Kind] = {Role.CHARACTER: Kind.CHARACTER_RIG, Role.VEHICLE: Kind.VEHICLE_RIG, Role.PROP: Kind.PROP_RIG}


def plan_for(role: Role, style: str, objects: Sequence[Object]) -> Result[Plan]:
    """Work out where a rig's joints go on some meshes.

    Args:
        role: Character, vehicle or prop.
        style: The type picked in the gallery.
        objects: The meshes to rig.
    """
    if not objects:
        return Err(Problem.WRONG_SELECTION, f"Select the {role.value}'s mesh first")
    if role is Role.CHARACTER:
        return place_markers(style, world_points(objects))
    return plan_vehicle(style, pieces(objects)) if role is Role.VEHICLE else plan_prop(style, pieces(objects))


def marker_root(context: Context) -> Object | None:
    """Return the markers that are waiting to become a rig, or None."""
    return next((o for o in context.scene.objects if o.get(MARKER) == "root"), None)


def show_markers(context: Context, role: Role, plan: Plan, objects: Sequence[Object], rig: Object | None = None) -> Object:
    """Put a marker on every joint, so the user can nudge them.

    Args:
        context: The current context.
        role: Character, vehicle or prop.
        plan: The layout to show.
        objects: The meshes it's for.
        rig: The rig to update when building, if there already is one.

    Returns:
        The root that holds the markers.
    """
    object_mode(context)
    clear_markers(context)
    home = collection(context, "Rig Markers")
    root = bpy.data.objects.new("Rig Markers", None)
    home.objects.link(root)
    root[MARKER], root[MESHES], root["bt_kind"] = "root", [o.name for o in objects], role.value
    if rig:
        root.matrix_world = rig.matrix_world
        root[REBUILD] = rig.name
    root.empty_display_size = 0.001
    remember(root, KINDS[role], plan)
    set_role(root, Role.HELPER)
    size = max(objects[0].dimensions) if objects else 1.0
    for name, (place, radius) in _spots(plan).items():
        marker = bpy.data.objects.new(name, None)
        home.objects.link(marker)
        marker.parent, marker.location = root, place
        marker.empty_display_type = "CIRCLE" if radius else "SPHERE"
        marker.empty_display_size = radius or size * (0.006 if _is_small(name) else 0.013)
        marker.rotation_euler = (0.0, 0.0, 1.5707963) if radius else (0.0, 0.0, 0.0)
        marker.show_in_front, marker.show_name = True, not _is_small(name)
        marker[MARKER] = name
        set_role(marker, Role.HELPER)
    markers = [o for o in root.children if o.get(MARKER)]
    activate(context, markers[0])
    return root


def _is_small(name: str) -> bool:
    return name.split(".")[0].split("_")[0] in {"thumb", "index", "middle", "ring", "pinky", "eye", "ear", "mouth", "lip"}


def _spots(plan: Plan) -> dict[str, tuple[Vec3, float]]:
    if isinstance(plan, CharacterRig):
        return {name: (place, 0.0) for name, place in plan.markers.items()}
    if isinstance(plan, VehicleRig):
        return {w.name: (w.center, w.radius) for w in plan.wheels} | {p.name: (p.pivot, 0.0) for p in plan.moving}
    return {"start": (plan.start, 0.0), "end": (plan.end, 0.0)}


def clear_markers(context: Context) -> None:
    """Remove the markers from the scene."""
    for obj in [o for o in context.scene.objects if o.get(MARKER)]:
        bpy.data.objects.remove(obj)
    home = bpy.data.collections.get("Rig Markers")
    if home and not home.objects:
        bpy.data.collections.remove(home)


def mirror_markers(context: Context) -> Result[str]:
    """Add right-side markers, for characters that aren't the same on both sides."""
    root = marker_root(context)
    if root is None or root["bt_kind"] != Role.CHARACTER.value:
        return Err(Problem.NOT_FOUND, "Place character markers first")
    names = {o[MARKER] for o in root.children if o.get(MARKER)}
    for marker in [o for o in root.children if str(o.get(MARKER, "")).endswith(".L")]:
        name = marker[MARKER][:-2] + ".R"
        if name not in names:
            copy = marker.copy()
            marker.users_collection[0].objects.link(copy)
            copy.name, copy[MARKER] = name, name
            copy.location.x = -marker.location.x
    return Ok("Both sides can be moved on their own now")


def read_markers(context: Context) -> Result[tuple[Role, Plan, Object]]:
    """Return the layout as the markers show it now."""
    root = marker_root(context)
    if root is None:
        return Err(Problem.NOT_FOUND, "Pick a type first to place its markers")
    role = Role(root["bt_kind"])
    document = recall(root)
    if isinstance(document, Err):
        return document
    plan = open_plan(document.value)
    if isinstance(plan, Err):
        return plan
    context.view_layer.update()
    into = root.matrix_world.inverted()
    found = {str(o[MARKER]): o for o in context.scene.objects if o.get(MARKER) and o is not root}
    places = {name: vec(into @ o.matrix_world.translation) for name, o in found.items()}
    return Ok((role, _moved(plan.value, places, {n: o.empty_display_size * max(o.scale) for n, o in found.items()}), root))


def _moved(plan: Plan, places: Mapping[str, Vec3], sizes: Mapping[str, float]) -> Plan:
    if isinstance(plan, CharacterRig):
        return replace(plan, markers=dict(places))
    if isinstance(plan, VehicleRig):
        # A deleted marker means the vehicle doesn't have that part.
        wheels = tuple(replace(w, center=places[w.name], radius=sizes[w.name]) for w in plan.wheels if w.name in places)
        return replace(plan, wheels=wheels, moving=tuple(replace(p, pivot=places[p.name]) for p in plan.moving if p.name in places))
    return replace(plan, start=places.get("start", plan.start), end=places.get("end", plan.end))


def open_plan(document: Document) -> Result[Plan]:
    """Return the layout in a saved rig file."""
    if document.kind is Kind.CHARACTER_RIG:
        return open_as(document, Kind.CHARACTER_RIG, CharacterRig)
    if document.kind is Kind.VEHICLE_RIG:
        return open_as(document, Kind.VEHICLE_RIG, VehicleRig)
    return open_as(document, Kind.PROP_RIG, PropRig)


def _spec(plan: Plan) -> Result[RigSpec]:
    if isinstance(plan, CharacterRig):
        return build_character(plan)
    return build_vehicle(plan) if isinstance(plan, VehicleRig) else build_prop(plan)


def build_from_markers(context: Context, options: Mapping[str, bool | int]) -> Result[Object]:
    """Turn the markers into a rig and attach the meshes to it.

    Args:
        context: The current context.
        options: `fingers` and `face` for characters, `count` for ropes.

    Returns:
        The rig. Rebuilding an existing one keeps its weights and animation.
    """
    found = read_markers(context)
    if isinstance(found, Err):
        return found
    role, plan, root = found.value
    if isinstance(plan, CharacterRig):
        plan = replace(plan, fingers=bool(options.get("fingers", True)), face=bool(options.get("face", True)))
    elif isinstance(plan, PropRig):
        plan = replace(plan, count=int(options.get("count", plan.count)))
    spec = _spec(plan)
    if isinstance(spec, Err):
        return spec
    meshes = [bpy.data.objects[n] for n in root[MESHES] if n in bpy.data.objects]
    existing = bpy.data.objects.get(str(root.get(REBUILD, "")))
    clear_markers(context)
    biggest = max(meshes, key=lambda m: math.prod(m.dimensions)).name if meshes else role.value.capitalize()
    name = existing.name if existing else f"{biggest} Rig"
    rig = build_rig(context, spec.value, name, existing)
    set_role(rig, role)
    remember(rig, KINDS[role], plan)
    if existing is None:
        attach(context, rig, plan, meshes)
    elif isinstance(plan, CharacterRig):
        dress_mouth(context, rig, plan)
    activate(context, rig)
    return Ok(rig)


def attach(context: Context, rig: Object, plan: Plan, meshes: Sequence[Object]) -> None:
    """Attach meshes to a rig the way that suits it: soft for bodies, rigid for machines."""
    if not meshes:
        return
    rig.data.pose_position = "REST"
    context.view_layer.update()
    if isinstance(plan, CharacterRig):
        eyes = [m for m in meshes if "eye" in m.name.lower() and f"{DEFORM}eye.L" in rig.data.bones]
        jaws = [m for m in meshes if any(w in m.name.lower() for w in ("teeth", "tongue")) and f"{DEFORM}jaw" in rig.data.bones]
        # Automatic weights can't tell two touching lips apart, so faces get their own treatment below.
        lips = [bone for bone in rig.data.bones if bone.name in FACE_BONES]
        for bone in lips:
            bone.use_deform = False
        attach_soft(context, rig, [m for m in meshes if m not in eyes and m not in jaws])
        for bone in lips:
            bone.use_deform = True
        attach_rigid(rig, jaws, (), f"{DEFORM}jaw")
        for eye in eyes:
            side = ".L" if sum(p[0] for p in world_points([eye])) > 0.0 else ".R"
            attach_rigid(rig, [eye], (), f"{DEFORM}eye{side}")
        dress_mouth(context, rig, plan)
    elif isinstance(plan, VehicleRig):
        attach_rigid(rig, meshes, vehicle_slots(plan), f"{DEFORM}body")
    elif plan.style in BENDS:
        attach_soft(context, rig, meshes)
    else:
        places, rest = prop_slots(plan)
        attach_rigid(rig, meshes, places, rest)
    rig.data.pose_position = "POSE"
    context.view_layer.update()


def edit_rig(context: Context, rig: Object) -> Result[Object]:
    """Bring a rig's markers back so its joints can be moved."""
    plan = rig_plan(rig)
    if isinstance(plan, Err):
        return plan
    return Ok(show_markers(context, Role(rig["bt_role"]), plan.value, skinned_meshes(context, rig), rig))


def rig_plan(rig: Object) -> Result[Plan]:
    """Return the layout a rig was built from."""
    document = recall(rig)
    return document if isinstance(document, Err) else open_plan(document.value)


def attach_more(context: Context, rig: Object) -> Result[str]:
    """Attach the selected meshes to a rig, such as new clothes."""
    meshes, plan = selected(context, "MESH"), rig_plan(rig)
    if not meshes:
        return Err(Problem.WRONG_SELECTION, "Select the meshes to attach, then the rig")
    if isinstance(plan, Err):
        attach_soft(context, rig, meshes)
    else:
        attach(context, rig, plan.value, meshes)
    activate(context, rig)
    return Ok(f"{len(meshes)} mesh{'es' if len(meshes) > 1 else ''} attached to {rig.name}")


def apply_saved(context: Context, role: Role, document: Document) -> Result[Object]:
    """Put a saved rig's markers on the selected meshes, resized to fit them."""
    plan, meshes = open_plan(document), selected(context, "MESH")
    if isinstance(plan, Err):
        return plan
    if not meshes:
        return Err(Problem.WRONG_SELECTION, "Select the mesh this rig should fit first")
    box = bounds(world_points(meshes))
    saved = plan.value
    if isinstance(saved, CharacterRig):
        fitted: Plan = refit_character(saved, box)
    else:
        fitted = refit_vehicle(saved, box) if isinstance(saved, VehicleRig) else refit_prop(saved, box, pieces(meshes))
    return Ok(show_markers(context, role, fitted, meshes))


