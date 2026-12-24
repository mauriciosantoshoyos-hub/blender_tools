"""Find what's wrong with a mesh, from its plain arrays."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum

import numpy as np
from numpy.typing import NDArray

type Ints = NDArray[np.int64]
type Floats = NDArray[np.float64]


class Trouble(StrEnum):
    """A kind of problem a mesh can have."""

    SCALE = "scale"
    MIRRORED = "mirrored"
    DOUBLES = "doubles"
    LOOSE = "loose"
    THIN_FACES = "thin_faces"
    TWIN_FACES = "twin_faces"
    INNER_FACES = "inner_faces"
    HOLES = "holes"
    NORMALS = "normals"
    NGONS = "ngons"
    NO_UVS = "no_uvs"
    NO_MATERIAL = "no_material"
    ORIGIN = "origin"
    NAME = "name"
    HEAVY = "heavy"
    SIZE = "size"


class Weight(StrEnum):
    """How much a problem matters."""

    BREAKS = "breaks"
    WARNS = "warns"
    TIP = "tip"


@dataclass(frozen=True, slots=True)
class About:
    """What to tell the user about a kind of problem, and whether it can be fixed for them."""

    title: str
    why: str
    weight: Weight
    fixable: bool = True


ABOUT: Mapping[Trouble, About] = {
    Trouble.SCALE: About("Scale not applied", "Rigs, bevels and physics go wrong", Weight.BREAKS),
    Trouble.MIRRORED: About("Negative scale", "Faces turn inside out on export", Weight.BREAKS),
    Trouble.DOUBLES: About("Doubled points", "Causes seams and bad shading", Weight.BREAKS),
    Trouble.LOOSE: About("Loose points or edges", "Leftovers that never render", Weight.WARNS),
    Trouble.THIN_FACES: About("Faces with no area", "Causes black spots", Weight.BREAKS),
    Trouble.TWIN_FACES: About("Faces on top of each other", "Causes flicker", Weight.BREAKS),
    Trouble.INNER_FACES: About("Edges with 3 or more faces", "Often a hidden inside wall", Weight.WARNS),
    Trouble.HOLES: About("Open holes", "Not watertight for printing or fluids", Weight.WARNS),
    Trouble.NORMALS: About("Faces pointing the wrong way", "Look black or see-through", Weight.BREAKS),
    Trouble.NGONS: About("Faces with 5 or more sides", "Bend badly on characters", Weight.TIP),
    Trouble.NO_UVS: About("No UV map", "Image textures won't work", Weight.WARNS),
    Trouble.NO_MATERIAL: About("No material", "Shows up plain gray", Weight.TIP),
    Trouble.ORIGIN: About("Origin far away", "Turns and scales around the wrong spot", Weight.WARNS),
    Trouble.NAME: About("Default name", "Hard to find later", Weight.TIP),
    Trouble.HEAVY: About("Very heavy", "Slows down the scene", Weight.TIP, False),
    Trouble.SIZE: About("Unlikely size", "Light and physics expect real sizes", Weight.TIP, False),
}


@dataclass(frozen=True, slots=True)
class MeshData:
    """A mesh as arrays. `corners` lists every face's points, one face after another.

    `starts` and `sizes` say where each face begins in `corners` and how many
    points it has. `edges` has two points per row.
    """

    points: Floats
    edges: Ints
    corners: Ints
    starts: Ints
    sizes: Ints


@dataclass(frozen=True, slots=True)
class ObjectFacts:
    """What the checks need to know about the object around a mesh."""

    name: str
    scale: tuple[float, float, float]
    has_uvs: bool
    has_material: bool


@dataclass(frozen=True, slots=True)
class Finding:
    """One problem and how many places have it. `points` can be shown to the user."""

    trouble: Trouble
    count: int
    points: tuple[int, ...] = ()


HEAVY_FACES = 500_000
_DEFAULT_NAMES = ("cube", "sphere", "icosphere", "cylinder", "cone", "torus", "plane", "circle", "grid", "suzanne", "mesh", "object", "untitled")


def check_mesh(mesh: MeshData, facts: ObjectFacts) -> tuple[Finding, ...]:
    """Return every problem found, the most serious first.

    Args:
        mesh: The mesh's arrays, in the object's own space.
        facts: The object around it.
    """
    found = (*_object_checks(mesh, facts), *_shape_checks(mesh))
    order = list(Weight)
    return tuple(sorted((f for f in found if f.count), key=lambda f: order.index(ABOUT[f.trouble].weight)))


def score(findings: tuple[Finding, ...]) -> int:
    """Return a health score from 0 to 100."""
    cost = {Weight.BREAKS: 18, Weight.WARNS: 9, Weight.TIP: 3}
    return max(0, 100 - sum(cost[ABOUT[f.trouble].weight] for f in findings))


def _object_checks(mesh: MeshData, facts: ObjectFacts) -> tuple[Finding, ...]:
    scale = np.array(facts.scale)
    plain = facts.name.split(".")[0].lower()
    result = [
        Finding(Trouble.SCALE, int(np.any(np.abs(np.abs(scale) - 1.0) > 1e-4))),
        Finding(Trouble.MIRRORED, int(np.prod(np.sign(scale)) < 0)),
        Finding(Trouble.NO_UVS, int(len(mesh.sizes) > 0 and not facts.has_uvs)),
        Finding(Trouble.NO_MATERIAL, int(not facts.has_material)),
        Finding(Trouble.NAME, int(plain in _DEFAULT_NAMES)),
        Finding(Trouble.HEAVY, int(len(mesh.sizes) > HEAVY_FACES)),
    ]
    if len(mesh.points):
        low, high = mesh.points.min(axis=0), mesh.points.max(axis=0)
        reach = float(np.linalg.norm(high - low))
        outside = np.maximum(np.maximum(low, -high), 0.0)
        size = float(np.max((high - low) * np.abs(scale)))
        result.append(Finding(Trouble.ORIGIN, int(np.linalg.norm(outside) > reach)))
        result.append(Finding(Trouble.SIZE, int(size > 0.0 and not 0.001 < size < 2000.0)))
    return tuple(result)


def _shape_checks(mesh: MeshData) -> tuple[Finding, ...]:
    if not len(mesh.points):
        return ()
    size = float(np.linalg.norm(mesh.points.max(axis=0) - mesh.points.min(axis=0)))
    doubles = find_doubles(mesh.points, merge_distance(size))
    loose = np.setdiff1d(np.arange(len(mesh.points)), mesh.corners)
    if not len(mesh.sizes):
        return (_at(Trouble.DOUBLES, doubles), _at(Trouble.LOOSE, loose))
    areas = _face_normals(mesh)
    thin = np.flatnonzero(np.linalg.norm(areas, axis=1) < size * size * 1e-12)
    twins = _twin_faces(mesh)
    pairs, counts, directions = _edge_uses(mesh)
    crowded, open_edges = counts > 2, counts == 1
    normals = _wrong_way(mesh, areas, counts, directions)
    return (
        _at(Trouble.DOUBLES, doubles), _at(Trouble.LOOSE, loose),
        Finding(Trouble.THIN_FACES, len(thin), _points_of(mesh, thin)), Finding(Trouble.TWIN_FACES, len(twins), _points_of(mesh, twins)),
        Finding(Trouble.INNER_FACES, int(crowded.sum()), _unique(pairs[crowded])),
        Finding(Trouble.HOLES, int(open_edges.sum()), _unique(pairs[open_edges])),
        Finding(Trouble.NORMALS, normals), Finding(Trouble.NGONS, int((mesh.sizes > 4).sum()), _points_of(mesh, np.flatnonzero(mesh.sizes > 4))),
    )


def _at(trouble: Trouble, points: Ints) -> Finding:
    return Finding(trouble, len(points), tuple(int(i) for i in points))


def _unique(values: Ints) -> tuple[int, ...]:
    return tuple(int(i) for i in np.unique(values))


def _points_of(mesh: MeshData, faces: Ints) -> tuple[int, ...]:
    spans = [mesh.corners[mesh.starts[f] : mesh.starts[f] + mesh.sizes[f]] for f in faces]
    return _unique(np.concatenate(spans)) if spans else ()


def merge_distance(size: float) -> float:
    """Return how close two points must be to count as doubled, for a mesh this big."""
    return max(size * 1e-5, 1e-7)


def find_doubles(points: Floats, distance: float) -> Ints:
    """Return the points that sit on top of another point.

    Args:
        points: Every point of the mesh.
        distance: How close counts as the same place.
    """
    # Two shifted grids catch pairs that straddle a cell border in one of them.
    doubled = np.zeros(len(points), dtype=bool)
    for shift in (0.0, 0.5):
        cells = np.floor(points / (distance * 2.0) + shift).astype(np.int64)
        _, inverse, counts = np.unique(cells, axis=0, return_inverse=True, return_counts=True)
        doubled |= counts[inverse.ravel()] > 1
    return np.flatnonzero(doubled)


def _face_normals(mesh: MeshData) -> Floats:
    """Each face's normal, as long as twice its area."""
    faces = np.repeat(np.arange(len(mesh.sizes)), mesh.sizes)
    following = np.arange(len(mesh.corners)) + 1
    ends = mesh.starts + mesh.sizes - 1
    following[ends] = mesh.starts
    here, after = mesh.points[mesh.corners], mesh.points[mesh.corners[following]]
    anchor = mesh.points[mesh.corners[mesh.starts]][faces]
    result = np.zeros((len(mesh.sizes), 3))
    np.add.at(result, faces, np.cross(here - anchor, after - anchor))
    return result


def _twin_faces(mesh: MeshData) -> Ints:
    found: list[int] = []
    for size in np.unique(mesh.sizes):
        faces = np.flatnonzero(mesh.sizes == size)
        rows = np.sort(mesh.corners[mesh.starts[faces][:, None] + np.arange(size)], axis=1)
        _, first = np.unique(rows, axis=0, return_index=True)
        found += [int(f) for f in np.setdiff1d(faces, faces[first])]
    return np.array(found, dtype=np.int64)


def _edge_uses(mesh: MeshData) -> tuple[Ints, Ints, Ints]:
    """Every edge that has faces, how many it has, and whether they agree on direction."""
    following = np.arange(len(mesh.corners)) + 1
    following[mesh.starts + mesh.sizes - 1] = mesh.starts
    ends = np.stack((mesh.corners, mesh.corners[following]), axis=1)
    pairs, inverse, counts = np.unique(np.sort(ends, axis=1), axis=0, return_inverse=True, return_counts=True)
    direction = np.where(ends[:, 0] < ends[:, 1], 1, -1)
    balance = np.zeros(len(pairs), dtype=np.int64)
    np.add.at(balance, inverse.ravel(), direction)
    return pairs, counts, balance


def _wrong_way(mesh: MeshData, normals: Floats, counts: Ints, balance: Ints) -> int:
    """Count edges whose two faces disagree, or every face of an inside-out solid."""
    clashes = int(((counts == 2) & (balance != 0)).sum())
    if clashes or np.any(counts != 2):
        return clashes
    anchors = mesh.points[mesh.corners[mesh.starts]] - mesh.points.mean(axis=0)
    volume = float(np.einsum("ij,ij->", anchors, normals))
    return len(mesh.sizes) if volume < 0.0 else 0
