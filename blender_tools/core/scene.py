"""The scene at a glance: grouped by what things are, sorted, and never too long."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from enum import StrEnum

from .edit import natural


class Sort(StrEnum):
    """How things are ordered within their group."""

    NAME = "name"
    SIZE = "size"
    HEAVY = "heavy"


@dataclass(frozen=True, slots=True)
class Item:
    """One thing in the scene.

    `role` says what it is. `faces` counts everything that moves with it, so a
    character includes its body and clothes. `parts` is how many objects that is.
    """

    name: str
    role: str
    size: float = 0.0
    faces: int = 0
    parts: int = 1
    hidden: bool = False
    renders: bool = True
    locked: bool = False
    selected: bool = False
    note: str = ""


# The order a person thinks about a shot in: who, what, where, then the crew.
GROUPS: Mapping[str, tuple[str, str]] = {
    "character": ("Characters", "ARMATURE_DATA"),
    "vehicle": ("Vehicles", "AUTO"),
    "prop": ("Props", "PACKAGE"),
    "geometry": ("Set and geometry", "MESH_CUBE"),
    "effect": ("Effects", "PARTICLES"),
    "light": ("Lights", "LIGHT"),
    "camera": ("Cameras", "CAMERA_DATA"),
    "helper": ("Helpers", "EMPTY_AXIS"),
}


@dataclass(frozen=True, slots=True)
class Group:
    """Everything of one kind, already sorted."""

    role: str
    label: str
    icon: str
    items: tuple[Item, ...]

    @property
    def faces(self) -> int:
        """How many faces the whole group has."""
        return sum(item.faces for item in self.items)


def arrange(items: Iterable[Item], sort: Sort, words: str = "") -> tuple[Group, ...]:
    """Group and sort the scene.

    Args:
        items: Everything in the scene.
        sort: How to order each group. Names sort naturally, so `rock2` comes
            before `rock10`; the others put the biggest first.
        words: Only show things whose name has all of these words.

    Returns:
        The groups that have something in them, in a fixed order.
    """
    wanted = words.lower().split()
    shown = [item for item in items if all(word in item.name.lower() for word in wanted)]

    def order(item: Item) -> tuple[float, object]:
        first = {Sort.NAME: 0.0, Sort.SIZE: -item.size, Sort.HEAVY: float(-item.faces)}[sort]
        return first, natural(item.name)

    return tuple(
        Group(role, label, icon, tuple(sorted((i for i in shown if i.role == role), key=order)))
        for role, (label, icon) in GROUPS.items() if any(i.role == role for i in shown)
    )


def count(number: int) -> str:
    """Return a count that's quick to read, such as `12.4k`."""
    if number < 1000:
        return str(number)
    if number < 1_000_000:
        return f"{number / 1000:.1f}k" if number < 100_000 else f"{number / 1000:.0f}k"
    return f"{number / 1_000_000:.1f}M"


def headline(items: Iterable[Item]) -> str:
    """Return one line that sums up the scene."""
    known = tuple(items)
    faces = sum(item.faces for item in known)
    hidden = sum(1 for item in known if item.hidden)
    parts = [f"{len(known)} things", f"{count(faces)} faces"] + ([f"{hidden} hidden"] if hidden else [])
    return "  \u00b7  ".join(parts)


@dataclass(frozen=True, slots=True)
class SceneView:
    """Which things are visible, so a view can be saved and brought back."""

    hidden: tuple[str, ...]
    not_rendered: tuple[str, ...]
