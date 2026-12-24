"""Move saved layouts onto things of another size and place."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace

from .character import CharacterRig
from .parts import Part
from .prop import PropRig
from .vectors import Vec3, sub
from .vehicle import VehicleRig

type Box = tuple[Vec3, Vec3]


def between_boxes(old: Box, new: Box) -> Callable[[Vec3], Vec3]:
    """Return a function that moves a point from its place in one box to the same place in another."""
    size, goal = sub(old[1], old[0]), sub(new[1], new[0])
    ratio = tuple(g / s if s > 1e-9 else 1.0 for g, s in zip(goal, size, strict=True))

    def move(point: Vec3) -> Vec3:
        x, y, z = (new[0][i] + (point[i] - old[0][i]) * ratio[i] for i in range(3))
        return (x, y, z)

    return move


def refit_character(rig: CharacterRig, new: Box) -> CharacterRig:
    """Fit saved character markers to a body of another height, standing somewhere else.

    Args:
        rig: The saved character.
        new: The box around the new body.
    """
    height = new[1][2] - new[0][2]
    ratio = height / rig.height if rig.height > 0.0 else 1.0
    floor = min(p[2] for p in rig.markers.values())
    x, y = (new[0][0] + new[1][0]) / 2.0, (new[0][1] + new[1][1]) / 2.0
    middle = rig.markers["hips"]
    markers = {
        name: (x + (p[0] - middle[0]) * ratio, y + (p[1] - middle[1]) * ratio, new[0][2] + (p[2] - floor) * ratio)
        for name, p in rig.markers.items()
    }
    return replace(rig, markers=markers, height=height)


def refit_vehicle(rig: VehicleRig, new: Box) -> VehicleRig:
    """Fit a saved vehicle layout to a vehicle with another box."""
    move, tall = between_boxes((rig.low, rig.high), new), (new[1][2] - new[0][2]) / max(rig.high[2] - rig.low[2], 1e-9)
    wheels = tuple(replace(w, center=move(w.center), radius=w.radius * tall) for w in rig.wheels)
    return replace(rig, wheels=wheels, moving=tuple(replace(p, pivot=move(p.pivot)) for p in rig.moving), low=new[0], high=new[1])


def refit_prop(rig: PropRig, new: Box, parts: tuple[Part, ...]) -> PropRig:
    """Fit a saved prop layout to a prop with another box and its own pieces."""
    move = between_boxes((rig.low, rig.high), new)
    return replace(rig, start=move(rig.start), end=move(rig.end), low=new[0], high=new[1], parts=parts)
