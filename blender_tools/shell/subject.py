"""Work out what lights, cameras and exports are about."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from bpy.types import Context, Object

from ..core.result import Err, Ok, Problem, Result
from ..core.vectors import Vec3, bounds, lerp, sub
from .common import RIG_ROLES, Role, box_points, get_role, skinned_meshes

SHOWN = frozenset({"MESH", "CURVE", "SURFACE", "META", "FONT", "CURVES"})


@dataclass(frozen=True, slots=True)
class Subject:
    """What a shot is about: its box, and the rig that moves it, if any."""

    low: Vec3
    high: Vec3
    rig: str

    @property
    def center(self) -> Vec3:
        """The middle of the box."""
        return lerp(self.low, self.high, 0.5)

    @property
    def height(self) -> float:
        """How tall it is, never quite zero."""
        return max(self.high[2] - self.low[2], self.width * 0.1, 1e-3)

    @property
    def width(self) -> float:
        """Its widest side seen from the front or the side."""
        x, y, _ = sub(self.high, self.low)
        return max(x, y)

    @property
    def size(self) -> float:
        """One number for how big it is."""
        return max(self.height, self.width, 1e-3)


def find_subject(context: Context) -> Result[Subject]:
    """Return what the user most likely means.

    That's the selection. With nothing useful selected it's the characters,
    vehicles and props, and without those, all geometry.
    """
    selected = _things(context, context.selected_objects)
    stars = [obj for obj in context.scene.objects if get_role(obj) in RIG_ROLES]
    chosen = selected or _things(context, stars) or _things(context, context.visible_objects)
    if not chosen:
        return Err(Problem.WRONG_SELECTION, "There's nothing to look at yet; add or select an object")
    low, high = bounds(box_points(chosen))
    rig = next((r for r in map(rig_of, chosen) if r), None)
    return Ok(Subject(low, high, rig.name if rig else ""))


def _things(context: Context, objects: Iterable[Object]) -> tuple[Object, ...]:
    """The visible shapes among some objects, counting a rig as the meshes it moves."""
    found: dict[str, Object] = {}
    for obj in objects:
        parts = skinned_meshes(context, obj) if obj.type == "ARMATURE" else (obj,)
        found |= {part.name: part for part in parts if part.type in SHOWN and part.visible_get()}
    return tuple(found.values())


def rig_of(obj: Object) -> Object | None:
    """Return the rig that moves an object, or None."""
    return next((m.object for m in obj.modifiers if m.type == "ARMATURE" and m.object), None)


def role_of(obj: Object) -> Role:
    """Return what an object is: what a tool marked it as, or a sensible guess."""
    marked = get_role(obj)
    if marked:
        return marked
    if obj.type == "ARMATURE":
        return Role.CHARACTER
    if obj.type in SHOWN or obj.type in {"VOLUME", "POINTCLOUD", "GREASEPENCIL"}:
        return Role.GEOMETRY
    return {"LIGHT": Role.LIGHT, "LIGHT_PROBE": Role.LIGHT, "CAMERA": Role.CAMERA}.get(obj.type, Role.HELPER)
