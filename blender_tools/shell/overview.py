"""Read the whole scene for the scene manager, and act on it."""

from __future__ import annotations

from collections.abc import Iterable

import bpy
from bpy.types import Collection, Context, Object

from ..core.scene import GROUPS, Item, SceneView
from .common import RIG_ROLES, Role, activate, object_mode, skinned_meshes
from .subject import role_of

_FOLDERS = {role: label for role, (label, _) in GROUPS.items()}


def family(context: Context, obj: Object) -> tuple[Object, ...]:
    """Return everything that belongs to one row: a rig with its meshes, a light rig with its lights."""
    if role_of(obj) in RIG_ROLES and obj.type == "ARMATURE":
        return (obj, *skinned_meshes(context, obj))
    if obj.type == "EMPTY" and role_of(obj) in {Role.LIGHT, Role.CAMERA}:
        return (obj, *(c for c in obj.children if c.type in {"LIGHT", "CAMERA"}))
    return (obj,)


def read_scene(context: Context) -> tuple[Item, ...]:
    """Return one row for each thing a person would count, not for each object."""
    owned: set[str] = set()
    heads: list[tuple[Object, tuple[Object, ...]]] = []
    ordered = sorted(context.scene.objects, key=lambda o: o.type not in {"ARMATURE", "EMPTY"})
    for obj in ordered:
        if obj.name in owned:
            continue
        members = tuple(o for o in family(context, obj) if o.name not in owned)
        owned |= {o.name for o in members}
        heads.append((obj, members))
    return tuple(_item(obj, members) for obj, members in heads)


def _item(obj: Object, members: tuple[Object, ...]) -> Item:
    shapes = [o for o in members if o.type == "MESH"]
    size = max((max(o.dimensions) for o in (shapes or [obj])), default=0.0)
    hidden = all(o.hide_get() or o.hide_viewport for o in members)
    renders = not all(o.hide_render for o in members)
    note = ""
    if hidden and renders and role_of(obj) is not Role.HELPER:
        note = "Hidden, but will still render"
    elif not hidden and not renders and role_of(obj) in {Role.CHARACTER, Role.VEHICLE, Role.PROP}:
        note = "Visible, but won't render"
    return Item(
        obj.name, role_of(obj).value, float(size), sum(len(o.data.polygons) for o in shapes), len(members), hidden,
        renders, obj.hide_select, any(o.select_get() for o in members), note,
    )


def _members(context: Context, names: Iterable[str]) -> list[Object]:
    found = [bpy.data.objects[n] for n in names if n in bpy.data.objects]
    return [member for obj in found for member in family(context, obj)]


def set_hidden(context: Context, names: Iterable[str], hidden: bool) -> None:
    """Show or hide things in the viewport, together with their parts."""
    for obj in _members(context, names):
        obj.hide_viewport = False
        obj.hide_set(hidden)


def set_renders(context: Context, names: Iterable[str], renders: bool) -> None:
    """Choose whether things show up in renders, together with their parts."""
    for obj in _members(context, names):
        obj.hide_render = not renders


def set_locked(context: Context, names: Iterable[str], locked: bool) -> None:
    """Choose whether things can be selected in the viewport."""
    for obj in _members(context, names):
        obj.hide_select = locked


def select(context: Context, names: Iterable[str], add: bool) -> None:
    """Select things by name.

    Args:
        context: The current context.
        names: The things to select.
        add: Keep what's already selected.
    """
    object_mode(context)
    found = [bpy.data.objects[n] for n in names if n in bpy.data.objects]
    if not found:
        return
    also = [*found[1:], *(context.selected_objects if add else ())]
    for obj in found:
        obj.hide_select = False
        obj.hide_set(False)
    activate(context, found[0], also)


def isolate(context: Context, names: Iterable[str]) -> bool:
    """Show only some things, or bring everything back when they already are alone.

    Returns:
        True when the things are now alone.
    """
    keep = {o.name for o in _members(context, names)}
    others = [o for o in context.scene.objects if o.name not in keep and role_of(o) not in {Role.LIGHT, Role.CAMERA}]
    alone = all(o.hide_get() for o in others)
    for obj in others:
        obj.hide_set(not alone)
    return not alone


def tidy(context: Context) -> int:
    """Sort everything into one collection per kind. Returns how many things moved.

    Collections the user made stay as they are, inside the right one when
    everything in them is of one kind.
    """
    top, moved = context.scene.collection, 0
    for obj in tuple(context.scene.objects):
        role = role_of(_head(obj)).value
        home = _folder(top, _FOLDERS[role])
        places = [c for c in obj.users_collection if c.name != "RigidBodyWorld"]
        own = [c for c in places if c not in (top, home) and c.name not in _DEFAULTS]
        if own or home in places:
            continue
        home.objects.link(obj)
        for place in places:
            place.objects.unlink(obj)
        moved += 1
    for name in _DEFAULTS:
        empty = top.children.get(name)
        if empty and not empty.all_objects:
            top.children.unlink(empty)
    _sort_folders(top)
    return moved


_DEFAULTS = frozenset({"Collection", "Collection 1"})


def _head(obj: Object) -> Object:
    """The rig an object belongs to, or the object itself."""
    rig = next((m.object for m in obj.modifiers if m.type == "ARMATURE" and m.object), None)
    return rig or obj


def _folder(top: Collection, label: str) -> Collection:
    known = top.children.get(label)
    if known is None:
        known = bpy.data.collections.new(label)
        top.children.link(known)
    return known


def _sort_folders(top: Collection) -> None:
    """Put the collections in the same order as the scene manager's groups."""
    order = list(_FOLDERS.values())
    ours = sorted((c for c in top.children if c.name in order), key=lambda c: order.index(c.name))
    others = [c for c in top.children if c.name not in order]
    for child in (*ours, *others):
        top.children.unlink(child)
        top.children.link(child)


def read_view(context: Context) -> SceneView:
    """Return which things are visible right now."""
    things = tuple(context.scene.objects)
    return SceneView(tuple(o.name for o in things if o.hide_get()), tuple(o.name for o in things if o.hide_render))


def apply_view(context: Context, view: SceneView) -> None:
    """Bring back which things are visible. Things added since are left alone."""
    known = set(view.hidden) | set(view.not_rendered)
    for obj in context.scene.objects:
        obj.hide_set(obj.name in view.hidden)
        obj.hide_render = obj.name in view.not_rendered if obj.name in known or not obj.hide_render else obj.hide_render
