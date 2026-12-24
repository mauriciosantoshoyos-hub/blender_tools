"""Check meshes, fix them, and run modeling jobs."""

from __future__ import annotations

from collections.abc import Callable, Sequence

import bmesh
import bpy
import numpy as np
from bpy.types import Context, Mesh, Modifier, Object
from mathutils import Vector

from ..core.mesh_checks import ABOUT, Finding, MeshData, ObjectFacts, Trouble, check_mesh, merge_distance
from ..core.model_recipes import STEPS, ModelRecipe, Step, lod_ratios
from ..core.result import Err, Ok, Problem, Result
from .common import Role, activate, collection, object_mode, set_role

# Below this, taking faces away destroys a shape and saves nothing.
FEWEST_FACES = 80


def read_mesh(mesh: Mesh) -> MeshData:
    """Return a mesh as plain arrays."""
    points = np.empty(len(mesh.vertices) * 3, dtype=np.float32)
    edges = np.empty(len(mesh.edges) * 2, dtype=np.int32)
    corners = np.empty(len(mesh.loops), dtype=np.int32)
    starts, sizes = np.empty(len(mesh.polygons), dtype=np.int32), np.empty(len(mesh.polygons), dtype=np.int32)
    mesh.vertices.foreach_get("co", points)
    mesh.edges.foreach_get("vertices", edges)
    mesh.loops.foreach_get("vertex_index", corners)
    mesh.polygons.foreach_get("loop_start", starts)
    mesh.polygons.foreach_get("loop_total", sizes)
    return MeshData(
        points.reshape(-1, 3).astype(np.float64), edges.reshape(-1, 2).astype(np.int64),
        corners.astype(np.int64), starts.astype(np.int64), sizes.astype(np.int64),
    )


def check_object(obj: Object) -> tuple[Finding, ...]:
    """Return everything wrong with a mesh object, the most serious first."""
    x, y, z = (float(part) for part in obj.scale)
    facts = ObjectFacts(obj.name, (x, y, z), bool(obj.data.uv_layers), any(slot.material for slot in obj.material_slots))
    return check_mesh(read_mesh(obj.data), facts)


def fix_object(context: Context, obj: Object, troubles: Sequence[Trouble]) -> tuple[Trouble, ...]:
    """Repair problems on a mesh object.

    Args:
        context: The current context.
        obj: The mesh object.
        troubles: What to fix. Ones that need a person's eye are left alone.

    Returns:
        The problems that were worked on.
    """
    object_mode(context)
    wanted = [t for t in Trouble if t in troubles and ABOUT[t].fixable]
    if obj.data.users > 1:
        obj.data = obj.data.copy()
    if Trouble.SCALE in wanted or Trouble.MIRRORED in wanted:
        apply_scale(context, obj)
    _fix_surface(obj.data, wanted)
    if Trouble.NO_UVS in wanted:
        unwrap(context, obj)
    if Trouble.NO_MATERIAL in wanted:
        material = bpy.data.materials.get("Clay") or bpy.data.materials.new("Clay")
        obj.data.materials.append(material)
    if Trouble.ORIGIN in wanted:
        move_origin(obj, to_base=False)
    if Trouble.NAME in wanted:
        obj.name = _better_name(obj)
    return tuple(wanted)


def _fix_surface(mesh: Mesh, wanted: Sequence[Trouble]) -> None:
    """Fix points and faces, in the order that keeps one fix from undoing another."""
    work = bmesh.new()
    work.from_mesh(mesh)
    if work.verts:
        corners = [vert.co for vert in work.verts]
        size = sum((max(c[i] for c in corners) - min(c[i] for c in corners)) ** 2 for i in range(3)) ** 0.5
        if Trouble.DOUBLES in wanted:
            bmesh.ops.remove_doubles(work, verts=work.verts, dist=merge_distance(size) * 2.0)
        if Trouble.THIN_FACES in wanted:
            bmesh.ops.dissolve_degenerate(work, edges=work.edges, dist=merge_distance(size))
        if Trouble.TWIN_FACES in wanted:
            _drop_twins(work)
        if Trouble.INNER_FACES in wanted:
            _drop_inner(work)
        if Trouble.LOOSE in wanted:
            bmesh.ops.delete(work, geom=[e for e in work.edges if not e.link_faces], context="EDGES")
            bmesh.ops.delete(work, geom=[v for v in work.verts if not v.link_faces], context="VERTS")
        if Trouble.HOLES in wanted:
            bmesh.ops.holes_fill(work, edges=[e for e in work.edges if e.is_boundary], sides=0)
        if Trouble.NGONS in wanted:
            _split_ngons(work)
        if Trouble.NORMALS in wanted or Trouble.HOLES in wanted or Trouble.MIRRORED in wanted:
            bmesh.ops.recalc_face_normals(work, faces=work.faces)
    work.to_mesh(mesh)
    work.free()
    mesh.update()


def _drop_twins(work: bmesh.types.BMesh) -> None:
    seen: set[frozenset[int]] = set()
    extra = []
    for face in work.faces:
        key = frozenset(vert.index for vert in face.verts)
        if key in seen:
            extra.append(face)
        seen.add(key)
    bmesh.ops.delete(work, geom=extra, context="FACES_ONLY")


def _drop_inner(work: bmesh.types.BMesh) -> None:
    """Remove hidden inside walls: faces whose every edge has more than two faces."""
    inner = [f for f in work.faces if all(len(edge.link_faces) > 2 for edge in f.edges)]
    bmesh.ops.delete(work, geom=inner, context="FACES")


def _split_ngons(work: bmesh.types.BMesh) -> None:
    ngons = [face for face in work.faces if len(face.verts) > 4]
    made = bmesh.ops.triangulate(work, faces=ngons)["faces"] if ngons else []
    if made:
        bmesh.ops.join_triangles(work, faces=made, angle_face_threshold=0.7, angle_shape_threshold=1.2)


def _better_name(obj: Object) -> str:
    """Name an object after its material or its collection."""
    material = next((s.material.name for s in obj.material_slots if s.material and s.material.name != "Clay"), "")
    home = next((c.name for c in obj.users_collection if c.name not in ("Collection", "Scene Collection")), "")
    base = material or home or "Model"
    return f"{base} part" if home and not material else base


def apply_scale(context: Context, obj: Object) -> None:
    """Make an object's scale 1 without changing how it looks."""
    activate(context, obj)
    flipped = obj.scale.x * obj.scale.y * obj.scale.z < 0.0
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if flipped:
        obj.data.flip_normals()


def move_origin(obj: Object, to_base: bool) -> None:
    """Move an object's origin without moving the object.

    Args:
        obj: The object.
        to_base: Put it in the middle of the base; otherwise in the middle of everything.
    """
    points = np.empty(len(obj.data.vertices) * 3, dtype=np.float32)
    if not len(points):
        return
    obj.data.vertices.foreach_get("co", points)
    spots = points.reshape(-1, 3)
    low, high = spots.min(axis=0), spots.max(axis=0)
    middle = (low + high) / 2.0
    if to_base:
        middle[2] = low[2]
    obj.data.vertices.foreach_set("co", (spots - middle).ravel())
    obj.data.update()
    kept = {child: child.matrix_world.copy() for child in obj.children}
    obj.matrix_world.translation = obj.matrix_world @ Vector([float(v) for v in middle])
    for child, place in kept.items():
        child.matrix_world = place



def unwrap(context: Context, obj: Object) -> None:
    """Give a mesh a packed UV map that works for textures and baking."""
    activate(context, obj)
    if not obj.data.uv_layers:
        obj.data.uv_layers.new(name="UVMap")
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=1.15, island_margin=0.004, area_weight=0.0, correct_aspect=True, scale_to_bounds=False)
    bpy.ops.object.mode_set(mode="OBJECT")


def _apply_modifier(context: Context, obj: Object, name: str) -> None:
    with context.temp_override(object=obj, active_object=obj, selected_objects=[obj]):
        bpy.ops.object.modifier_apply(modifier=name)


type Doer = Callable[[Context, Object, float], None]


def _fix(context: Context, obj: Object, amount: float) -> None:
    # One repair can uncover the next, such as a hole left by a removed wall.
    for _ in range(3):
        found = [f.trouble for f in check_object(obj) if ABOUT[f.trouble].fixable]
        if not found:
            return
        fix_object(context, obj, found)


def _scale(context: Context, obj: Object, amount: float) -> None:
    apply_scale(context, obj)


def _ground(context: Context, obj: Object, amount: float) -> None:
    move_origin(obj, to_base=True)
    obj.matrix_world.translation.z = 0.0


def _round(context: Context, obj: Object, amount: float) -> None:
    bevel = _modifier(obj, "Rounded edges", "BEVEL")
    size = max(obj.dimensions) or 1.0
    bevel.width, bevel.segments, bevel.limit_method = amount * size, 3, "ANGLE"
    bevel.harden_normals = True
    obj.data.shade_smooth()


def _shade(context: Context, obj: Object, amount: float) -> None:
    if amount <= 0.0:
        obj.data.shade_flat()
        return
    obj.data.shade_smooth()
    obj.data.set_sharp_from_angle(angle=np.radians(amount))


def _subdivide(context: Context, obj: Object, amount: float) -> None:
    subdivision = _modifier(obj, "Subdivision", "SUBSURF")
    subdivision.levels, subdivision.render_levels = min(round(amount), 2), round(amount)
    obj.data.shade_smooth()


def _quads(context: Context, obj: Object, amount: float) -> None:
    work = bmesh.new()
    work.from_mesh(obj.data)
    bmesh.ops.join_triangles(work, faces=work.faces, angle_face_threshold=0.7, angle_shape_threshold=0.7)
    work.to_mesh(obj.data)
    work.free()
    obj.data.update()


def _retopo(context: Context, obj: Object, amount: float) -> None:
    activate(context, obj)
    bpy.ops.object.quadriflow_remesh(mode="FACES", target_faces=max(round(amount), 50), use_mesh_symmetry=False)
    obj.data.shade_smooth()


def _remesh(context: Context, obj: Object, amount: float) -> None:
    activate(context, obj)
    obj.data.remesh_voxel_size = max(max(obj.dimensions) / max(amount, 4.0), 1e-5)
    obj.data.use_remesh_preserve_volume = True
    bpy.ops.object.voxel_remesh()
    obj.data.shade_smooth()


def _reduce(context: Context, obj: Object, amount: float) -> None:
    triangles = sum(len(face.vertices) - 2 for face in obj.data.polygons)
    ratio = min(max(amount, 0.01, FEWEST_FACES / max(triangles, 1)), 1.0)
    if ratio >= 1.0:
        return
    decimate = obj.modifiers.new("Reduce", "DECIMATE")
    decimate.ratio = ratio
    _apply_modifier(context, obj, decimate.name)


def _mirror(context: Context, obj: Object, amount: float) -> None:
    work = bmesh.new()
    work.from_mesh(obj.data)
    whole = [*work.verts, *work.edges, *work.faces]
    bmesh.ops.symmetrize(work, input=whole, direction="X", dist=1e-4)
    work.to_mesh(obj.data)
    work.free()
    obj.data.update()


def _thicken(context: Context, obj: Object, amount: float) -> None:
    solid = _modifier(obj, "Thickness", "SOLIDIFY")
    solid.thickness, solid.offset, solid.use_even_offset = amount * (max(obj.dimensions) or 1.0), 0.0, True


def _unwrap(context: Context, obj: Object, amount: float) -> None:
    unwrap(context, obj)


def _modifier(obj: Object, name: str, kind: str) -> Modifier:
    known = obj.modifiers.get(name)
    return known if known and known.type == kind else obj.modifiers.new(name, kind)


def _lods(context: Context, obj: Object, amount: float) -> None:
    home = collection(context, "LODs")
    for old in [o for o in home.objects if o.get("bt_lod_of") == obj.name]:
        bpy.data.objects.remove(old)
    for level, ratio in enumerate(lod_ratios(round(amount)), 1):
        copy = obj.copy()
        copy.data = obj.data.copy()
        copy.name = f"{obj.name}_LOD{level}"
        home.objects.link(copy)
        copy["bt_lod_of"] = obj.name
        decimate = copy.modifiers.new("Reduce", "DECIMATE")
        copy.modifiers.move(len(copy.modifiers) - 1, 0)
        decimate.ratio = ratio
        copy.hide_render = True
        copy.hide_set(True)


def _collider(context: Context, obj: Object, amount: float) -> None:
    home = collection(context, "Colliders")
    name = f"UCX_{obj.name}"
    if old := bpy.data.objects.get(name):
        bpy.data.objects.remove(old)
    work = bmesh.new()
    work.from_mesh(obj.data)
    hull = bmesh.ops.convex_hull(work, input=work.verts)
    unused = [*hull["geom_interior"], *hull["geom_unused"], *hull["geom_holes"]]
    bmesh.ops.delete(work, geom=[e for e in unused if isinstance(e, bmesh.types.BMVert)], context="VERTS")
    bmesh.ops.dissolve_limit(work, angle_limit=0.2, verts=work.verts, edges=work.edges)
    mesh = bpy.data.meshes.new(name)
    work.to_mesh(mesh)
    work.free()
    shell = bpy.data.objects.new(name, mesh)
    home.objects.link(shell)
    shell.matrix_world = obj.matrix_world
    shell.display_type, shell.hide_render = "WIRE", True
    set_role(shell, Role.HELPER)


_DOERS: dict[str, Doer] = {
    "fix": _fix, "scale": _scale, "ground": _ground, "round": _round, "shade": _shade, "subdivide": _subdivide,
    "quads": _quads, "retopo": _retopo, "remesh": _remesh, "reduce": _reduce, "mirror": _mirror,
    "thicken": _thicken, "unwrap": _unwrap, "lods": _lods, "collider": _collider,
}


def run_step(context: Context, objects: Sequence[Object], step: Step) -> Result[tuple[Object, ...]]:
    """Run one modeling step on some meshes.

    Args:
        context: The current context.
        objects: The meshes.
        step: What to do, and how much.

    Returns:
        The meshes to carry on with; splitting and joining change which those are.
    """
    if step.name not in STEPS:
        return Err(Problem.NOT_FOUND, f"There is no step called {step.name}")
    object_mode(context)
    if step.name == "join":
        activate(context, objects[0], objects[1:])
        bpy.ops.object.join()
        return Ok((objects[0],))
    if step.name == "separate":
        before = set(bpy.data.objects)
        activate(context, objects[0], objects[1:])
        bpy.ops.mesh.separate(type="LOOSE")
        return Ok((*objects, *(o for o in bpy.data.objects if o not in before)))
    for obj in objects:
        if obj.data.users > 1:
            obj.data = obj.data.copy()
        _DOERS[step.name](context, obj, step.amount or STEPS[step.name].usual if step.name != "shade" else step.amount)
    context.view_layer.update()
    return Ok(tuple(objects))


def run_recipe(context: Context, objects: Sequence[Object], recipe: ModelRecipe) -> Result[tuple[Object, ...]]:
    """Run every step of a recipe on some meshes."""
    if not objects:
        return Err(Problem.WRONG_SELECTION, "Select at least one mesh first")
    unknown = [step.name for step in recipe.steps if step.name not in STEPS]
    if unknown:
        return Err(Problem.NOT_FOUND, f"There is no step called {unknown[0]}")
    current = tuple(objects)
    for step in recipe.steps:
        done = run_step(context, current, step)
        if isinstance(done, Err):
            return done
        current = done.value
    activate(context, current[0], current[1:])
    return Ok(current)


def show_places(context: Context, obj: Object, points: Sequence[int]) -> None:
    """Open a mesh for editing with the trouble spots selected."""
    object_mode(context)
    activate(context, obj)
    chosen = set(points)
    for edge in obj.data.edges:
        edge.select = False
    for face in obj.data.polygons:
        face.select = False
    for vertex in obj.data.vertices:
        vertex.select = vertex.index in chosen
    bpy.ops.object.mode_set(mode="EDIT")
    context.tool_settings.mesh_select_mode = (True, False, False)
