"""Export presets for game engines, and what to check first."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum

from .mesh_checks import ABOUT, Finding, Trouble, Weight


class Format(StrEnum):
    """The kind of file to write."""

    FBX = "fbx"
    GLB = "glb"
    USD = "usdc"
    STL = "stl"


@dataclass(frozen=True, slots=True)
class ExportPreset:
    """How to export for one destination. `most_bones` is the limit per vertex."""

    label: str
    file_format: Format
    scale: float = 1.0
    forward: str = "-Z"
    up: str = "Y"
    animations: bool = True
    triangles: bool = False
    most_bones: int = 4


EXPORTS: Mapping[str, ExportPreset] = {
    "unreal": ExportPreset("Unreal", Format.FBX, 1.0, "-Y", "Z", True, True, 8),
    "unity": ExportPreset("Unity", Format.FBX, 1.0, "-Z", "Y"),
    "godot": ExportPreset("Godot", Format.GLB),
    "web": ExportPreset("Web", Format.GLB),
    "usd": ExportPreset("USD", Format.USD),
    "print": ExportPreset("3D print", Format.STL, 1000.0, "Y", "Z", False, True),
}


@dataclass(frozen=True, slots=True)
class Concern:
    """Something to know before exporting. Serious ones will look wrong in the engine."""

    thing: str
    message: str
    serious: bool


_MATTERS = {
    Format.FBX: {Trouble.SCALE, Trouble.MIRRORED, Trouble.NORMALS, Trouble.THIN_FACES, Trouble.TWIN_FACES, Trouble.NO_UVS, Trouble.HEAVY},
    Format.GLB: {Trouble.SCALE, Trouble.MIRRORED, Trouble.NORMALS, Trouble.THIN_FACES, Trouble.TWIN_FACES, Trouble.NO_UVS, Trouble.HEAVY},
    Format.USD: {Trouble.NORMALS, Trouble.THIN_FACES, Trouble.TWIN_FACES},
    Format.STL: {Trouble.SCALE, Trouble.NORMALS, Trouble.HOLES, Trouble.INNER_FACES, Trouble.THIN_FACES, Trouble.DOUBLES},
}


def concerns(name: str, findings: Sequence[Finding], file_format: Format) -> tuple[Concern, ...]:
    """Return the mesh problems that matter for a kind of file.

    Args:
        name: The object.
        findings: What the mesh check found.
        file_format: The kind of file to write.
    """
    wanted = _MATTERS[file_format]
    return tuple(
        Concern(name, ABOUT[f.trouble].title, ABOUT[f.trouble].weight is Weight.BREAKS or file_format is Format.STL)
        for f in findings if f.trouble in wanted
    )
