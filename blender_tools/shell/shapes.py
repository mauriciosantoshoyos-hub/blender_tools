"""Put starter models into the scene."""

from __future__ import annotations

import bpy
import numpy as np
from bpy.types import Context, Mesh, Object

from ..core.shapes import STARTERS
from ..core.solids import Model, Piece
from .common import Role, activate, set_role


def add_starter(context: Context, key: str, height: float = 0.0) -> tuple[Object, ...]:
    """Add a starter model at the 3D cursor.

    Args:
        context: The current context.
        key: A key of `STARTERS`.
        height: How tall to make it, in meters. Zero keeps its own size.

    Returns:
        The new objects, selected. Bodies are one mesh; other models keep
        their parts separate so they're ready to rig.
    """
    label, make = STARTERS[key]
    model = make()
    made = (_fused(context, label, model),) if model.fuse else tuple(_piece(context, piece) for piece in model.pieces)
    if height > 0.0:
        _resize(made, height)
    at = context.scene.cursor.location
    for obj in made:
        obj.location = obj.location + at
    activate(context, made[0], made[1:])
    context.view_layer.update()
    return made


def make_mesh(piece: Piece) -> Mesh:
    """Return a mesh with a piece's points and faces."""
    mesh = bpy.data.meshes.new(piece.name)
    mesh.from_pydata(piece.points, (), piece.faces)
    mesh.update()
    if piece.smooth:
        # Flat end caps stay crisp because only edges under 40 degrees blend.
        mesh.shade_smooth()
        mesh.set_sharp_from_angle(angle=0.7)
    return mesh


def _piece(context: Context, piece: Piece) -> Object:
    obj = bpy.data.objects.new(piece.name, make_mesh(piece))
    context.collection.objects.link(obj)
    set_role(obj, Role.GEOMETRY)
    if piece.bevel > 0.0:
        bevel = obj.modifiers.new("Rounded edges", "BEVEL")
        bevel.width, bevel.segments, bevel.limit_method = piece.bevel, 3, "ANGLE"
        bevel.harden_normals = True
        obj.data.shade_smooth()
    return obj


def _fused(context: Context, label: str, model: Model) -> Object:
    """Melt overlapping pieces into one clean, even skin."""
    points: list[tuple[float, float, float]] = []
    faces: list[tuple[int, ...]] = []
    for piece in model.pieces:
        offset = len(points)
        points += piece.points
        faces += [tuple(i + offset for i in face) for face in piece.faces]
    mesh = bpy.data.meshes.new(label)
    mesh.from_pydata(points, (), faces)
    obj = bpy.data.objects.new(label, mesh)
    context.collection.objects.link(obj)
    remesh = obj.modifiers.new("Fuse", "REMESH")
    remesh.mode, remesh.voxel_size = "VOXEL", model.fuse
    smooth = obj.modifiers.new("Soften", "SMOOTH")
    smooth.factor, smooth.iterations = 0.5, 9
    obj.data = bpy.data.meshes.new_from_object(obj.evaluated_get(context.evaluated_depsgraph_get()))
    obj.modifiers.clear()
    bpy.data.meshes.remove(mesh)
    obj.data.name = label
    obj.data.shade_smooth()
    _even_out(obj.data)
    set_role(obj, Role.GEOMETRY)
    return obj


def _even_out(mesh: Mesh) -> None:
    """Make the skin exactly the same on both sides, so mirroring works."""
    count = len(mesh.vertices)
    points = np.empty(count * 3, dtype=np.float32)
    mesh.vertices.foreach_get("co", points)
    spots = points.reshape(-1, 3)
    spots[:, 0] -= (spots[:, 0].max() + spots[:, 0].min()) / 2.0
    mesh.vertices.foreach_set("co", spots.ravel())
    mesh.update()


def _resize(made: tuple[Object, ...], height: float) -> None:
    top = max(v.co.z for obj in made for v in obj.data.vertices)
    for obj in made:
        points = np.empty(len(obj.data.vertices) * 3, dtype=np.float32)
        obj.data.vertices.foreach_get("co", points)
        obj.data.vertices.foreach_set("co", points * (height / top))
        obj.data.update()
        for modifier in obj.modifiers:
            if modifier.type == "BEVEL":
                modifier.width *= height / top
