"""Constraints between anything and anything: rigs, parts of rigs, and plain objects."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class LinkType:
    """A kind of constraint, in plain words. `blender` is Blender's name for it."""

    label: str
    tip: str
    blender: str
    icon: str
    needs_target: bool = True


LINKS: Mapping[str, LinkType] = {
    "attach": LinkType("Attach", "Hold on without jumping, like a sword in a hand", "CHILD_OF", "LINKED"),
    "look_at": LinkType("Look at", "Always point toward the target", "TRACK_TO", "HIDE_OFF"),
    "follow": LinkType("Copy place", "Go wherever the target goes", "COPY_LOCATION", "ORIENTATION_GLOBAL"),
    "copy_turn": LinkType("Copy turn", "Turn the way the target turns", "COPY_ROTATION", "ORIENTATION_GIMBAL"),
    "mimic": LinkType("Copy everything", "Match place, turn and size", "COPY_TRANSFORMS", "DUPLICATE"),
    "surface": LinkType("Stick to surface", "Slide along the target's surface", "SHRINKWRAP", "MOD_SHRINKWRAP"),
    "path": LinkType("Follow path", "Travel along a curve", "FOLLOW_PATH", "CURVE_PATH"),
    "distance": LinkType("Keep distance", "Stay near the target, like a leash", "LIMIT_DISTANCE", "DRIVER_DISTANCE"),
    "stretch": LinkType("Stretch to", "Reach all the way to the target", "STRETCH_TO", "MOD_SIMPLEDEFORM"),
    "floor": LinkType("Stay above floor", "Never sink below the ground", "LIMIT_LOCATION", "TRIA_UP_BAR", False),
}


@dataclass(frozen=True, slots=True)
class End:
    """One end of a constraint: an object, or a bone of a rig."""

    thing: str
    bone: str = ""


@dataclass(frozen=True, slots=True)
class SavedLink:
    """One constraint, ready to be made again. `offset` keeps an attached thing in place."""

    owner: End
    kind: str
    name: str
    target: End | None = None
    influence: float = 1.0
    offset: tuple[float, ...] = ()


@dataclass(frozen=True, slots=True)
class LinkSetup:
    """A set of constraints that travel together."""

    links: tuple[SavedLink, ...] = field(default=())


def label_of(end: End) -> str:
    """Return how to show an end of a constraint, such as `Hero > hand.L`."""
    return f"{end.thing} \u203a {end.bone}" if end.bone else end.thing
