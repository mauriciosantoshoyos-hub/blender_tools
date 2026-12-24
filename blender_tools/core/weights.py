"""Skin weights as plain data: transfer, mirror and clean up."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from enum import StrEnum

from .names import flip_side
from .result import Err, Ok, Problem, Result
from .vectors import Vec2, Vec3, bounds, distance, flip_x

type Influences = tuple[tuple[int, float], ...]
type Nearest = Callable[[Vec3, int], Sequence[tuple[int, float]]]
type NearestIn = Callable[[Sequence[Vec3]], Nearest]

NEIGHBOURS = 4
SAME_PLACE = 1e-4


class Match(StrEnum):
    """How saved weights are matched to a mesh."""

    AUTO = "auto"
    ORDER = "order"
    POSITION = "position"
    SHAPE = "shape"
    UV = "uv"


@dataclass(frozen=True, slots=True)
class MeshWeights:
    """The weights of one mesh, with what's needed to match them to another.

    `vertices` holds, for every vertex, pairs of a position in `groups` and a
    weight. `uvs` is empty when the mesh has no UV map.
    """

    groups: tuple[str, ...]
    positions: tuple[Vec3, ...]
    uvs: tuple[Vec2, ...]
    vertices: tuple[Influences, ...]


@dataclass(frozen=True, slots=True)
class Surface:
    """The points of a mesh that is about to receive weights."""

    positions: tuple[Vec3, ...]
    uvs: tuple[Vec2, ...] = ()


@dataclass(frozen=True, slots=True)
class WeightReport:
    """What's wrong with a mesh's weights, as counts of vertices."""

    unweighted: int
    not_normalized: int
    over_limit: int
    most_influences: int


def choose_match(source: MeshWeights, target: Surface) -> Match:
    """Return the most reliable way to match saved weights to a mesh.

    Args:
        source: The saved weights.
        target: The mesh that will receive them.
    """
    low, high = bounds(source.positions)
    size = max(distance(low, high), 1e-9)
    if len(source.positions) == len(target.positions):
        pairs = zip(source.positions, target.positions, strict=True)
        if max(distance(a, b) for a, b in pairs) < size * 0.05:
            return Match.ORDER
    target_low, target_high = bounds(target.positions)
    if distance(low, target_low) + distance(high, target_high) < size * 0.1:
        return Match.POSITION
    return Match.SHAPE


def transfer(
    source: MeshWeights, target: Surface, match: Match, nearest_in: NearestIn
) -> Result[tuple[Influences, ...]]:
    """Work out the weights for a mesh from saved weights.

    Args:
        source: The saved weights.
        target: The mesh that will receive them.
        match: How to match vertices. `AUTO` picks the most reliable way.
        nearest_in: Builds a fast "closest points" lookup for a set of points.

    Returns:
        Influences for each target vertex, indexed into `source.groups`. An
        `INVALID_INPUT` error when the two meshes can't be matched that way.
    """
    if not source.positions or not target.positions:
        return Err(Problem.INVALID_INPUT, "One of the meshes has no vertices")
    method = choose_match(source, target) if match is Match.AUTO else match
    if method is Match.ORDER:
        if len(source.vertices) != len(target.positions):
            message = "Vertex order needs the same mesh; try Position or Shape"
            return Err(Problem.INVALID_INPUT, message)
        return Ok(source.vertices)
    if method is Match.UV:
        if not source.uvs or not target.uvs:
            return Err(Problem.INVALID_INPUT, "Both meshes need a UV map to match by UV")
        points = tuple((u, v, 0.0) for u, v in source.uvs)
        wanted = tuple((u, v, 0.0) for u, v in target.uvs)
    elif method is Match.SHAPE:
        points, wanted = _to_unit_box(source.positions), _to_unit_box(target.positions)
    else:
        points, wanted = source.positions, target.positions
    nearest = nearest_in(points)
    return Ok(tuple(_blend(source.vertices, nearest(point, NEIGHBOURS)) for point in wanted))


def _to_unit_box(points: tuple[Vec3, ...]) -> tuple[Vec3, ...]:
    low, high = bounds(points)
    sizes = tuple(max(high[i] - low[i], 1e-9) for i in range(3))
    return tuple(
        ((p[0] - low[0]) / sizes[0], (p[1] - low[1]) / sizes[1], (p[2] - low[2]) / sizes[2])
        for p in points
    )


def _blend(vertices: Sequence[Influences], found: Sequence[tuple[int, float]]) -> Influences:
    """Mix the weights of the closest vertices, the closest counting most."""
    if not found:
        return ()
    if found[0][1] < SAME_PLACE:
        return vertices[found[0][0]]
    shares = [(index, 1.0 / (gap * gap)) for index, gap in found]
    total = sum(share for _, share in shares)
    mixed: dict[int, float] = {}
    for index, share in shares:
        for group, weight in vertices[index]:
            mixed[group] = mixed.get(group, 0.0) + weight * share / total
    return tuple(sorted(mixed.items()))


def normalize(influences: Influences) -> Influences:
    """Return the same influences adding up to 1. No influences stays empty."""
    total = sum(weight for _, weight in influences)
    return tuple((g, w / total) for g, w in influences) if total > 0.0 else ()


def limit(influences: Influences, most: int) -> Influences:
    """Keep only the strongest influences, still adding up to the same total.

    Args:
        influences: The influences on one vertex.
        most: How many to keep. Game engines usually allow 4.
    """
    if len(influences) <= most:
        return influences
    total = sum(weight for _, weight in influences)
    kept = sorted(influences, key=lambda pair: -pair[1])[:most]
    return tuple(sorted((g, w * total) for g, w in normalize(tuple(kept))))


def tidy(weights: MeshWeights, most: int = 4, smallest: float = 0.01) -> MeshWeights:
    """Return weights that are normalized, limited and free of tiny leftovers.

    Args:
        weights: The weights to clean.
        most: The largest number of bones allowed on one vertex.
        smallest: Weights below this are dropped, unless it's all a vertex has.
    """

    def clean(influences: Influences) -> Influences:
        strong = tuple(pair for pair in normalize(influences) if pair[1] >= smallest)
        return normalize(limit(strong or influences, most))

    return replace(weights, vertices=tuple(clean(v) for v in weights.vertices))


def mirror(weights: MeshWeights, nearest_in: NearestIn, from_left: bool = True) -> MeshWeights:
    """Copy one side's weights to the other, swapping `.L` and `.R` groups.

    Args:
        weights: The weights to mirror.
        nearest_in: Builds a fast "closest points" lookup for a set of points.
        from_left: True copies the character's left (+X) onto its right.

    Returns:
        Weights with one side replaced. Groups that only existed on the source
        side get a partner on the other side.
    """
    flipped = tuple(flip_side(name) for name in weights.groups)
    groups = weights.groups + tuple(n for n in flipped if n not in weights.groups)
    partner = {i: groups.index(name) for i, name in enumerate(flipped)}
    nearest = nearest_in(weights.positions)
    sign = 1.0 if from_left else -1.0

    def mirrored(index: int) -> Influences:
        point = weights.positions[index]
        if point[0] * sign > -SAME_PLACE:
            return weights.vertices[index]
        found = _blend(weights.vertices, nearest(flip_x(point), NEIGHBOURS))
        return tuple(sorted((partner[g], w) for g, w in found))

    vertices = tuple(mirrored(i) for i in range(len(weights.positions)))
    return replace(weights, groups=groups, vertices=vertices)


def rename_groups(weights: MeshWeights, new_names: Mapping[str, str]) -> MeshWeights:
    """Return the weights with some groups renamed, for rigs with other bone names.

    Args:
        weights: The weights to change.
        new_names: Old name to new name. Names that aren't listed stay.
    """
    return replace(weights, groups=tuple(new_names.get(g, g) for g in weights.groups))


def inspect(weights: MeshWeights, most: int = 4) -> WeightReport:
    """Count the problems in a mesh's weights.

    Args:
        weights: The weights to look at.
        most: The largest number of bones allowed on one vertex.
    """
    totals = [sum(w for _, w in v) for v in weights.vertices]
    counts = [sum(1 for _, w in v if w > 0.0) for v in weights.vertices]
    return WeightReport(
        unweighted=sum(1 for total in totals if total <= 0.0),
        not_normalized=sum(1 for total in totals if total > 0.0 and abs(total - 1.0) > 0.01),
        over_limit=sum(1 for count in counts if count > most),
        most_influences=max(counts, default=0),
    )
