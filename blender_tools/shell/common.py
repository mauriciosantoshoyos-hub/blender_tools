"""Small helpers every part of the Blender layer uses."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from datetime import datetime
from enum import StrEnum

import bpy
from bpy.types import Collection, Context, Object
from mathutils import kdtree

from ..core.document import Document, Kind, from_text, make_document, to_text
from ..core.result import Err, Ok, Problem, Result
from ..core.vectors import Vec3
from ..core.weights import Nearest

ROLE_KEY = "bt_role"
SOURCE_KEY = "bt_source"


class Role(StrEnum):
    """What something is in the scene. Every tool marks what it makes, so the others know."""

    CHARACTER = "character"
    VEHICLE = "vehicle"
    PROP = "prop"
    GEOMETRY = "geometry"
    EFFECT = "effect"
    LIGHT = "light"
    CAMERA = "camera"
    HELPER = "helper"


RIG_ROLES = frozenset({Role.CHARACTER, Role.VEHICLE, Role.PROP})


def now() -> str:
    """Return the local time in the form file names start with."""
    return datetime.now().strftime("%Y-%m-%dT%H%M%S")


def can(feature: str) -> bool:
    """Whether this Blender was built with an optional part, such as `usd` or `alembic`."""
    return bool(getattr(bpy.app.build_options, feature, True))


def set_role(obj: Object, role: Role) -> None:
    """Mark what an object is, for the scene manager and the other tools."""
    obj[ROLE_KEY] = role.value


def get_role(obj: Object) -> Role | None:
    """Return what an object was marked as, or None when no tool made it."""
    value = obj.get(ROLE_KEY)
    return Role(value) if value in {role.value for role in Role} else None


def remember(obj: Object, kind: Kind, value: object) -> None:
    """Store the settings something was made from on the object itself.

    Args:
        obj: The object to store them on.
        kind: What the settings are.
        value: The dataclass to store.
    """
    obj[SOURCE_KEY] = to_text(make_document(kind, obj.name, now(), value))


def recall(obj: Object) -> Result[Document]:
    """Return the settings something was made from."""
    text = obj.get(SOURCE_KEY)
    if not isinstance(text, str):
        return Err(Problem.NOT_FOUND, f"{obj.name} wasn't made with these tools")
    return from_text(text)


def vec(value: Iterable[float]) -> Vec3:
    """Return a Blender vector as a plain tuple."""
    x, y, z = value
    return (float(x), float(y), float(z))


def selected(context: Context, kind: str) -> tuple[Object, ...]:
    """Return the selected objects of one Blender type, the active one first.

    Args:
        context: The current context.
        kind: A Blender object type, such as "MESH".
    """
    found = [obj for obj in context.selected_objects if obj.type == kind]
    active = context.view_layer.objects.active
    return tuple(sorted(found, key=lambda obj: obj != active))


def world_points(objects: Iterable[Object]) -> tuple[Vec3, ...]:
    """Return every vertex of some meshes in world space, as they look before modifiers."""
    return tuple(vec(obj.matrix_world @ v.co) for obj in objects for v in obj.data.vertices)


def box_points(objects: Iterable[Object]) -> tuple[Vec3, ...]:
    """Return the box corners of some objects in world space, as they look right now."""
    depsgraph = bpy.context.evaluated_depsgraph_get()
    points: list[Vec3] = []
    for obj in objects:
        shown = obj.evaluated_get(depsgraph)
        points.extend(vec(shown.matrix_world @ _corner(corner)) for corner in shown.bound_box)
    return tuple(points)


def _corner(corner: Iterable[float]) -> object:
    from mathutils import Vector

    return Vector(corner)


def nearest_in(points: Iterable[Vec3]) -> Nearest:
    """Build a fast "closest points" lookup."""
    known = tuple(points)
    tree = kdtree.KDTree(len(known))
    for index, point in enumerate(known):
        tree.insert(point, index)
    tree.balance()

    def nearest(point: Vec3, count: int) -> tuple[tuple[int, float], ...]:
        return tuple((index, gap) for _, index, gap in tree.find_n(point, count))

    return nearest


def collection(context: Context, name: str, parent: Collection | None = None) -> Collection:
    """Return a collection in the scene, making it when it isn't there.

    Args:
        context: The current context.
        name: The collection's name.
        parent: Where to put a new one; the scene's top level when left out.
    """
    top = parent or context.scene.collection
    for child in top.children:
        if child.name == name or child.name.startswith(f"{name}."):
            return child
    made = bpy.data.collections.new(name)
    top.children.link(made)
    return made


def activate(context: Context, obj: Object, also: Iterable[Object] = ()) -> None:
    """Select one object, and maybe others, and make it the active one.

    Args:
        context: The current context.
        obj: The object to make active.
        also: Others to select with it.
    """
    # Things that were just added or removed only show up in the view layer after this.
    context.view_layer.update()
    for other in context.view_layer.objects:
        if other:
            other.select_set(False)
    for item in (*also, obj):
        item.select_set(True)
    context.view_layer.objects.active = obj


@contextmanager
def in_mode(context: Context, obj: Object, mode: str) -> Iterator[None]:
    """Work on an object in another mode, then put everything back.

    Args:
        context: The current context.
        obj: The object to switch; it becomes active for the duration.
        mode: A Blender mode name, such as "EDIT".
    """
    layer = context.view_layer
    before, was_hidden = layer.objects.active, obj.hide_get()
    old_mode = before.mode if before else "OBJECT"
    if before and before.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    obj.hide_set(False)
    layer.objects.active = obj
    bpy.ops.object.mode_set(mode=mode)
    try:
        yield
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")
        obj.hide_set(was_hidden)
        layer.objects.active = before
        if before and before.mode != old_mode:
            bpy.ops.object.mode_set(mode=old_mode)


def object_mode(context: Context) -> None:
    """Leave edit, pose or paint mode, so objects can be changed safely."""
    active = context.view_layer.objects.active
    if active and active.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")


def find_rig(context: Context, role: Role | None = None) -> Result[Object]:
    """Return the rig the user is working on.

    Looks at the active object, then at the rig that moves the active mesh,
    then for the only rig of that kind in the scene.

    Args:
        context: The current context.
        role: Accept only this kind of rig, or any armature when left out.
    """

    def fits(obj: Object | None) -> bool:
        return obj is not None and obj.type == "ARMATURE" and (role is None or get_role(obj) is role)

    active = context.view_layer.objects.active
    if active and fits(active):
        return Ok(active)
    if active and active.type == "MESH":
        rig = active.find_armature()
        if rig and fits(rig):
            return Ok(rig)
    everywhere = [obj for obj in context.scene.objects if fits(obj)]
    if len(everywhere) == 1:
        return Ok(everywhere[0])
    wanted = f"{role.value} rig" if role else "rig"
    if everywhere:
        return Err(Problem.WRONG_SELECTION, f"There are several rigs; select the {wanted} you mean")
    return Err(Problem.WRONG_SELECTION, f"There is no {wanted} in this scene yet")


def skinned_meshes(context: Context, rig: Object) -> tuple[Object, ...]:
    """Return the meshes a rig moves."""
    return tuple(
        obj for obj in context.scene.objects
        if obj.type == "MESH" and any(m.type == "ARMATURE" and m.object == rig for m in obj.modifiers)
    )
