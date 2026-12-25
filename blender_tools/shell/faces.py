"""Give a character rig a face that can talk and show feelings: its own, or a simple one made for it."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import replace

import bpy
from bpy.types import Context, Material, Object
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from ..core.character import CharacterRig, build_character
from ..core.document import Kind, open_as
from ..core.lips import (
    FACE_BONES,
    FINISHES,
    TONGUE,
    MouthPlace,
    Share,
    Skin,
    SkinPiece,
    blend_shares,
    brow_shares,
    eye_size,
    eye_spots,
    find_line,
    fit_place,
    lip_shares,
    make_brow,
    make_eye,
    make_lids,
    make_mouth,
    place_of,
    seat_depths,
    spots_for,
    steady,
)
from ..core.result import Err, Ok, Problem, Result
from ..core.rig import DEFORM, mirror_points
from ..core.vectors import Vec3
from .common import Role, activate, object_mode, recall, remember, set_role, skinned_meshes, vec
from .rig_builder import build_rig
from .skin import attach_rigid

FACE_KEY = "bt_face"
OWN, SIMPLE = "own", "simple"
SEAT = "Room for the lips"


def has_mouth(rig: Object) -> bool:
    """Whether a rig has sliders for mouth shapes."""
    return rig.type == "ARMATURE" and "mouth" in rig.pose.bones and f"{DEFORM}lip_top" in rig.pose.bones


def add_mouth(context: Context, rig: Object, style: str) -> Result[str]:
    """Add lips and mouth shapes to a character rig. Its weights, pose and animation stay.

    Args:
        context: The current context.
        rig: A rig made with the character tool.
        style: "own" to use the mouth the mesh has, "simple" to make one,
            with eyebrows, eyelids, and eyes if there are none.
    """
    document = recall(rig)
    plan = document if isinstance(document, Err) else open_as(document.value, Kind.CHARACTER_RIG, CharacterRig)
    if isinstance(plan, Err):
        return Err(Problem.WRONG_SELECTION, "This rig wasn't made with the character tool")
    body = _body(context, rig)
    if not body:
        return Err(Problem.WRONG_SELECTION, "This rig has no mesh yet, so there's no face to put a mouth on")
    object_mode(context)
    skin = _skin(rig, body)
    guess = fit_place(plan.value.markers, skin)
    place = find_line(guess, skin) if style == OWN else guess
    markers = {**plan.value.markers, **spots_for(place, skin)}
    if style == SIMPLE and not _eyes(context, rig):
        markers |= _eye_centers(markers, skin)
    ready = replace(plan.value, markers=markers, face=True, mouth=style)
    spec = build_character(ready)
    if isinstance(spec, Err):
        return spec
    build_rig(context, spec.value, rig.name, rig)
    remember(rig, Kind.CHARACTER_RIG, ready)
    dress_mouth(context, rig, ready)
    activate(context, rig)
    return Ok(f"{rig.name} can talk now" if style == SIMPLE else f"{rig.name}'s lips are rigged. Adjust joints moves them if they're a little off")


def dress_mouth(context: Context, rig: Object, plan: CharacterRig) -> None:
    """Make a character's mesh follow its lips, wherever the plan says they are."""
    if not plan.mouth or not plan.face:
        return
    for old in [o for o in rig.children if o.get(FACE_KEY) in ("mouth", "lids", "brow", "eye")]:
        bpy.data.objects.remove(old)
    body, place = _body(context, rig), place_of(plan.markers)
    # A simple mouth lies on the skin, so the skin under it has to move the same way or it would show through.
    apart = plan.mouth == SIMPLE or bool(_eyes(context, rig))
    for mesh in body:
        _weight_face(rig, mesh, place, _around_eyes(plan) if plan.mouth == OWN else None, apart)
    if plan.mouth == OWN:
        attach_rigid(rig, [m for m in body if "tongue" in m.name.lower()], (), DEFORM + TONGUE)
        return
    skin = _skin(rig, body)
    for mesh in body:
        _seat(rig, mesh, place)
    _add(context, rig, f"{rig.name} Mouth", "mouth", make_mouth(place, skin))
    markers = _around_eyes(plan)
    made_eyes = not _eyes(context, rig)
    tone = next((slot.material for mesh in body for slot in mesh.material_slots if slot.material), None)
    for side in (".L", ".R"):
        eye = markers[f"eye{side}"]
        if made_eyes:
            _add(context, rig, f"{rig.name} Eye{side}", "eye", make_eye(eye, eye_size(markers), side))
        _add(context, rig, f"{rig.name} Eyelids{side}", "lids", make_lids(eye, eye_size(markers), side), tone)
        _add(context, rig, f"{rig.name} Eyebrow{side}", "brow", make_brow(markers, skin, side))


def _around_eyes(plan: CharacterRig) -> dict[str, Vec3]:
    return mirror_points({**eye_spots(plan.markers), **plan.markers})


def _body(context: Context, rig: Object) -> tuple[Object, ...]:
    return tuple(m for m in skinned_meshes(context, rig) if FACE_KEY not in m)


def _eyes(context: Context, rig: Object) -> tuple[Object, ...]:
    return tuple(m for m in skinned_meshes(context, rig) if m.get(FACE_KEY) == "eye" or "eye" in m.name.lower())


def _eye_centers(markers: Mapping[str, Vec3], skin: Skin) -> dict[str, Vec3]:
    """Return where eyeballs go so about a quarter of each shows."""
    size = eye_size(markers)
    x, y, z = markers["eye.L"]
    x, z = x - size * 0.2, z + size * 0.3
    front = skin(x, z)
    return {"eye.L": (x, (y if front is None else front) + size * 0.55, z)}


def _skin(rig: Object, meshes: Sequence[Object]) -> Skin:
    """Return a function that finds the front of some meshes, in the rig's space and at rest."""
    points: list[Vector] = []
    faces: list[tuple[int, ...]] = []
    into = rig.matrix_world.inverted()
    for mesh in meshes:
        placed = into @ mesh.matrix_world
        faces += [tuple(i + len(points) for i in face.vertices) for face in mesh.data.polygons]
        points += [placed @ v.co for v in mesh.data.vertices]
    tree = BVHTree.FromPolygons(points, faces)
    start = min((p.y for p in points), default=0.0) - 1.0

    def front(x: float, z: float) -> float | None:
        hit = tree.ray_cast(Vector((x, start, z)), Vector((0.0, 1.0, 0.0)))[0]
        return None if hit is None else float(hit.y)

    return front


def _joined(first: Mapping[int, Share], second: Mapping[int, Share]) -> dict[int, Share]:
    """Put two sets of shares together. Where they meet, neither gets more than there is."""
    both: dict[int, Share] = {}
    for index in {*first, *second}:
        mixed = {**first.get(index, {}), **second.get(index, {})}
        total = max(1.0, sum(mixed.values()))
        both[index] = {name: share / total for name, share in mixed.items()}
    return both


def _weight_face(rig: Object, mesh: Object, place: MouthPlace, markers: Mapping[str, Vec3] | None, eyes_apart: bool) -> None:
    placed = rig.matrix_world.inverted() @ mesh.matrix_world
    points = [vec(placed @ v.co) for v in mesh.data.vertices]
    around = brow_shares(points, markers) if markers else {}
    shares = _joined(lip_shares(points, [(e.vertices[0], e.vertices[1]) for e in mesh.data.edges], place), around)
    names = {g.index: g.name for g in mesh.vertex_groups if g.name.startswith(DEFORM)}
    for vertex in mesh.data.vertices:
        old = {names[g.group]: g.weight for g in vertex.groups if g.group in names}
        lips, calm = shares.get(vertex.index, {}), steady(old, points[vertex.index][2], place, eyes_apart)
        if lips or any(name in FACE_BONES for name in old):
            _set_weights(mesh, vertex.index, old, blend_shares(calm, lips, f"{DEFORM}head"))
        elif calm.keys() != old.keys() or any(abs(calm[name] - old[name]) > 1e-4 for name in old):
            _set_weights(mesh, vertex.index, old, calm)


def _seat(rig: Object, mesh: Object, place: MouthPlace) -> None:
    """Press the skin behind the lips in a little, as a shape key so the mesh itself stays as it was."""
    placed = rig.matrix_world.inverted() @ mesh.matrix_world
    depths = seat_depths([vec(placed @ v.co) for v in mesh.data.vertices], place)
    if not depths:
        return
    if mesh.data.shape_keys is None:
        mesh.shape_key_add(name="Basis", from_mix=False)
    keys = mesh.data.shape_keys.key_blocks
    if SEAT in keys:
        mesh.shape_key_remove(keys[SEAT])
    seat = mesh.shape_key_add(name=SEAT, from_mix=False)
    seat.value = 1.0
    back = placed.inverted().to_3x3() @ Vector((0.0, 1.0, 0.0))
    for index, depth in depths.items():
        seat.data[index].co = seat.data[index].co + back * depth


def _set_weights(mesh: Object, index: int, old: Mapping[str, float], new: Mapping[str, float]) -> None:
    for name in old:
        if name not in new:
            mesh.vertex_groups[name].remove((index,))
    for name, share in new.items():
        group = mesh.vertex_groups.get(name) or mesh.vertex_groups.new(name=name)
        group.add((index,), share, "REPLACE")


def _add(context: Context, rig: Object, name: str, part: str, piece: SkinPiece, tone: Material | None = None) -> Object:
    """Put a piece of a simple face in the scene, already moving with the rig."""
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(piece.points, (), piece.faces)
    finishes = tuple(dict.fromkeys(piece.finishes))
    # Eyelids are skin, so they get the body's material, or none when it has none.
    for finish in finishes if tone or part != "lids" else ():
        mesh.materials.append(tone or _material(finish))
    mesh.polygons.foreach_set("material_index", [finishes.index(f) for f in piece.finishes])
    mesh.shade_smooth()
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    for home in rig.users_collection:
        home.objects.link(obj)
    obj.parent = rig
    modifier = obj.modifiers.new("Rig", "ARMATURE")
    modifier.object = rig
    for index, shares in enumerate(piece.shares):
        _set_weights(obj, index, {}, shares)
    obj[FACE_KEY] = part
    set_role(obj, Role.GEOMETRY)
    return obj


def _material(finish: str) -> Material:
    """Return one of a simple face's materials. A second face shares them."""
    known = bpy.data.materials.get(finish)
    if known and FACE_KEY in known:
        return known
    color, rough = FINISHES[finish]
    made = bpy.data.materials.new(finish)
    made[FACE_KEY] = finish
    made.diffuse_color = (*color, 1.0)
    made.roughness = rough
    shader = made.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = (*color, 1.0)
    shader.inputs["Roughness"].default_value = rough
    return made
