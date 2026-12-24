"""Attach meshes to rigs, and read or write their weights."""

from __future__ import annotations

from collections.abc import Sequence

import bpy
import numpy as np
from bpy.types import Context, Object
from mathutils import Matrix

from ..core.parts import Part, Slot, assign, part_of
from ..core.result import Err, Ok, Problem, Result
from ..core.rig import DEFORM
from ..core.vectors import Vec3, distance, dot, lerp, sub
from ..core.weights import Influences, Match, MeshWeights, Surface, normalize, tidy, transfer
from .common import activate, nearest_in, vec


def pieces(objects: Sequence[Object]) -> tuple[Part, ...]:
    """Return every unconnected piece of some meshes, in world space.

    An object made of several loose pieces gives one part for each, so a car
    that is a single mesh still has wheels.
    """
    return tuple(part for obj in objects for part, _ in _islands(obj))


def _islands(obj: Object, rig: Object | None = None) -> list[tuple[Part, tuple[int, ...]]]:
    """The unconnected pieces of one mesh, in a rig's space or the world's, with their vertex numbers."""
    mesh = obj.data
    count = len(mesh.vertices)
    if count == 0:
        return []
    edges = np.empty(len(mesh.edges) * 2, dtype=np.int64)
    mesh.edges.foreach_get("vertices", edges)
    owner = _connected(count, edges.reshape(-1, 2))
    order = np.argsort(owner, kind="stable")
    starts = np.flatnonzero(np.diff(owner[order], prepend=-1))
    groups = np.split(order, starts[1:])
    placed = (rig.matrix_world.inverted() if rig else Matrix()) @ obj.matrix_world
    points = [vec(placed @ v.co) for v in mesh.vertices]
    if len(groups) > 200:
        # Thousands of loose bits, like leaves, are one part and not a rigging puzzle.
        return [(part_of(obj.name, points), tuple(range(count)))]
    return [(part_of(obj.name, [points[i] for i in group]), tuple(int(i) for i in group)) for group in groups]


def _connected(count: int, edges: np.ndarray) -> np.ndarray:
    """Give connected vertices the same number, by passing the lowest one along."""
    owner = np.arange(count)
    while len(edges):
        low = np.minimum(owner[edges[:, 0]], owner[edges[:, 1]])
        fresh = owner.copy()
        np.minimum.at(fresh, edges[:, 0], low)
        np.minimum.at(fresh, edges[:, 1], low)
        fresh = fresh[fresh]
        if np.array_equal(fresh, owner):
            break
        owner = fresh
    return owner


def attach_rigid(rig: Object, objects: Sequence[Object], slots: Sequence[Slot], rest: str) -> None:
    """Fix every piece of some meshes to the bone it belongs to.

    Args:
        rig: The rig.
        objects: The meshes.
        slots: Where pieces can belong.
        rest: The bone for everything else.
    """
    for obj in objects:
        found = _islands(obj, rig)
        bones = assign([part for part, _ in found], slots, rest)
        obj.vertex_groups.clear()
        for (_, vertices), bone in zip(found, bones, strict=True):
            group = obj.vertex_groups.get(bone) or obj.vertex_groups.new(name=bone)
            group.add(vertices, 1.0, "REPLACE")
        _follow(obj, rig)


def attach_soft(context: Context, rig: Object, objects: Sequence[Object]) -> int:
    """Bind meshes to a rig with smooth, automatic weights.

    Args:
        context: The current context.
        rig: The rig.
        objects: The meshes, such as a body and its clothes.

    Returns:
        How many vertices Blender's own method missed and a second method
        filled in.
    """
    filled = 0
    for obj in objects:
        obj.vertex_groups.clear()
        for modifier in [m for m in obj.modifiers if m.type == "ARMATURE"]:
            obj.modifiers.remove(modifier)
        activate(context, rig, (obj,))
        bpy.ops.object.parent_set(type="ARMATURE_AUTO")
        filled += fill_gaps(obj, rig)
        _follow(obj, rig)
        weights = read_weights(obj)
        if isinstance(weights, Ok):
            clean = tidy(weights.value)
            write_weights(obj, clean.groups, clean.vertices)
    return filled


def _follow(obj: Object, rig: Object) -> None:
    """Parent a mesh to a rig without moving it, with one armature modifier."""
    placed = obj.matrix_world.copy()
    obj.parent = rig
    obj.matrix_world = placed
    modifier = next((m for m in obj.modifiers if m.type == "ARMATURE"), None)
    if modifier is None:
        modifier = obj.modifiers.new("Rig", "ARMATURE")
        # Rounding and subdivision look better when they run after the rig.
        obj.modifiers.move(len(obj.modifiers) - 1, 0)
    modifier.object = rig


def fill_gaps(obj: Object, rig: Object) -> int:
    """Weight any vertex that has none to its closest bones. Returns how many there were."""
    deform = {b.name for b in rig.data.bones if b.use_deform}
    known = {g.index for g in obj.vertex_groups if g.name in deform}
    empty = [v.index for v in obj.data.vertices if not any(g.group in known and g.weight > 0.0 for g in v.groups)]
    if not empty:
        return 0
    segments = [(b.name, vec(rig.matrix_world @ b.head_local), vec(rig.matrix_world @ b.tail_local)) for b in rig.data.bones if b.use_deform]
    for index in empty:
        point = vec(obj.matrix_world @ obj.data.vertices[index].co)
        gaps = sorted((_to_segment(point, head, tail), name) for name, head, tail in segments)[:3]
        shares = normalize(tuple((i, 1.0 / max(gap, 1e-6) ** 4) for i, (gap, _) in enumerate(gaps)))
        for (_, name), (_, weight) in zip(gaps, shares, strict=True):
            group = obj.vertex_groups.get(name) or obj.vertex_groups.new(name=name)
            group.add((index,), weight, "REPLACE")
    return len(empty)


def _to_segment(point: Vec3, head: Vec3, tail: Vec3) -> float:
    along = sub(tail, head)
    share = dot(sub(point, head), along) / max(dot(along, along), 1e-12)
    return distance(point, lerp(head, tail, min(max(share, 0.0), 1.0)))


def surface(obj: Object) -> Surface:
    """Return a mesh's points and UVs, ready to receive weights."""
    mesh = obj.data
    points = np.empty(len(mesh.vertices) * 3, dtype=np.float32)
    mesh.vertices.foreach_get("co", points)
    positions = tuple((float(x), float(y), float(z)) for x, y, z in points.reshape(-1, 3))
    layer = mesh.uv_layers.active
    if layer is None:
        return Surface(positions)
    uvs = [(0.0, 0.0)] * len(mesh.vertices)
    for loop, uv in zip(mesh.loops, layer.uv, strict=True):
        uvs[loop.vertex_index] = (float(uv.vector[0]), float(uv.vector[1]))
    return Surface(positions, tuple(uvs))


def read_weights(obj: Object) -> Result[MeshWeights]:
    """Return a mesh's weights, or an error when it has none."""
    if not obj.vertex_groups:
        return Err(Problem.NOT_FOUND, f"{obj.name} has no weights yet")
    shape = surface(obj)
    used = sorted({g.group for v in obj.data.vertices for g in v.groups if g.weight > 0.0})
    position = {group: i for i, group in enumerate(used)}
    names = tuple(obj.vertex_groups[i].name for i in used)
    vertices = tuple(
        tuple((position[g.group], round(float(g.weight), 5)) for g in v.groups if g.weight > 0.0) for v in obj.data.vertices
    )
    return Ok(MeshWeights(names, shape.positions, shape.uvs, vertices))


def write_weights(obj: Object, groups: Sequence[str], vertices: Sequence[Influences]) -> None:
    """Replace a mesh's weights.

    Args:
        obj: The mesh.
        groups: Bone names.
        vertices: For each vertex, pairs of a position in `groups` and a weight.
    """
    for name in groups:
        if known := obj.vertex_groups.get(name):
            obj.vertex_groups.remove(known)
    made = [obj.vertex_groups.new(name=name) for name in groups]
    for index, influences in enumerate(vertices):
        for group, weight in influences:
            made[group].add((index,), weight, "REPLACE")
    # Groups that aren't in the new weights would still pull the mesh, so rig groups go.
    for group in [g for g in obj.vertex_groups if g.name.startswith(DEFORM) and g.name not in set(groups)]:
        obj.vertex_groups.remove(group)


def load_weights(obj: Object, weights: MeshWeights, match: Match) -> Result[int]:
    """Put saved weights on a mesh, even one with different vertices.

    Args:
        obj: The mesh that receives them.
        weights: The saved weights.
        match: How to match vertices.

    Returns:
        How many vertices got weights, or why the meshes can't be matched.
        Nothing changes on an error.
    """
    found = transfer(weights, surface(obj), match, nearest_in)
    if isinstance(found, Err):
        return found
    write_weights(obj, weights.groups, found.value)
    return Ok(sum(1 for influences in found.value if influences))
