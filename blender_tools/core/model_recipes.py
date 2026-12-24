"""Modeling jobs as lists of steps, so one button can do all of them."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class StepInfo:
    """What a modeling step is called and what its amount means."""

    label: str
    tip: str
    icon: str
    usual: float = 0.0


STEPS: Mapping[str, StepInfo] = {
    "fix": StepInfo("Fix everything", "Repair every problem the check can find", "CHECKMARK"),
    "scale": StepInfo("Apply scale", "Make the object's real size its scale", "CON_SIZELIMIT"),
    "ground": StepInfo("Stand on floor", "Put the origin at the base and the base on the floor", "TRIA_DOWN_BAR"),
    "round": StepInfo("Round edges", "Soften hard edges so they catch light", "MOD_BEVEL", 0.01),
    "shade": StepInfo("Smooth shading", "Smooth curves and keep hard edges crisp", "SHADING_RENDERED", 40.0),
    "subdivide": StepInfo("Subdivide", "Make the surface smoother", "MOD_SUBSURF", 2.0),
    "quads": StepInfo("Triangles to quads", "Join triangles into clean four-sided faces", "MESH_GRID"),
    "retopo": StepInfo("Auto retopo", "Rebuild the surface with even four-sided faces", "MOD_REMESH", 5000.0),
    "remesh": StepInfo("Fuse and remesh", "Melt overlapping parts into one skin", "META_BALL", 80.0),
    "reduce": StepInfo("Reduce", "Lower the face count but keep the shape", "MOD_DECIM", 0.5),
    "mirror": StepInfo("Mirror", "Copy the left half to the right", "MOD_MIRROR"),
    "thicken": StepInfo("Thicken", "Turn a thin surface into a solid", "MOD_SOLIDIFY", 0.02),
    "unwrap": StepInfo("Auto UV", "Unwrap and pack for textures", "UV"),
    "lods": StepInfo("Make LODs", "Add lighter copies for far away", "OUTLINER_OB_POINTCLOUD", 3.0),
    "collider": StepInfo("Make collider", "Add a simple shell for game physics", "MESH_ICOSPHERE"),
    "separate": StepInfo("Split parts", "Give each separate piece its own object", "MOD_EXPLODE"),
    "join": StepInfo("Join", "Merge the selected objects into one", "AUTOMERGE_ON"),
}


@dataclass(frozen=True, slots=True)
class Step:
    """One step and its amount. The amount means something different for each step."""

    name: str
    amount: float = 0.0


@dataclass(frozen=True, slots=True)
class ModelRecipe:
    """A named list of steps."""

    label: str
    steps: tuple[Step, ...]


RECIPES: Mapping[str, ModelRecipe] = {
    "clean": ModelRecipe("Clean up", (Step("scale"), Step("fix"), Step("quads"), Step("shade", 40.0))),
    "game": ModelRecipe("Game ready", (Step("scale"), Step("fix"), Step("ground"), Step("shade", 40.0), Step("unwrap"), Step("lods", 3.0), Step("collider"))),
    "film": ModelRecipe("Film smooth", (Step("scale"), Step("fix"), Step("quads"), Step("round", 0.01), Step("subdivide", 2.0))),
    "print": ModelRecipe("3D print", (Step("scale"), Step("remesh", 160.0), Step("fix"), Step("ground"))),
    "low_poly": ModelRecipe("Low poly", (Step("scale"), Step("fix"), Step("reduce", 0.12), Step("shade", 0.0))),
    "sculpt": ModelRecipe("Sculpt base", (Step("scale"), Step("remesh", 120.0), Step("retopo", 6000.0))),
}


def lod_ratios(count: int) -> tuple[float, ...]:
    """Return how much of the detail each lighter copy keeps.

    Args:
        count: How many lighter copies to make.
    """
    return tuple(0.5 ** (i + 1) for i in range(max(count, 0)))
