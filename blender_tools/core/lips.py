"""Where a mouth is on a face, how its lips move the skin, and a simple mouth for faces without one."""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

from .names import LEFT, RIGHT
from .rig import DEFORM
from .vectors import Vec3, add, distance, lerp

type Skin = Callable[[float, float], float | None]
type Share = Mapping[str, float]

TOP, LOW, CORNER, TONGUE = "lip_top", "lip_low", "lip_corner", "tongue"
_AROUND_EYES = tuple(name + side for name in ("brow_in", "brow_out", "lid_top", "lid_low") for side in (LEFT, RIGHT))
LIP_BONES = tuple(DEFORM + name for name in (TOP, LOW, CORNER + LEFT, CORNER + RIGHT, TONGUE))
FACE_BONES = (*LIP_BONES, *(DEFORM + name for name in _AROUND_EYES))
"""Every bone that automatic weights can't handle."""
SPOTS = (f"mouth{LEFT}", TOP, LOW)
"""The markers that say where the mouth is."""


@dataclass(frozen=True, slots=True)
class MouthPlace:
    """Where a mouth is: its middle, half its width, and how much higher the corners are than the middle."""

    middle: Vec3
    half: float
    rise: float = 0.0


def guess_place(markers: Mapping[str, Vec3]) -> MouthPlace:
    """Guess where the mouth is from the eyes and the jaw.

    Args:
        markers: A character's markers.
    """
    eye, chin = markers[f"eye{LEFT}"], markers["chin"]
    middle = lerp((markers["jaw"][0], chin[1], chin[2]), (markers["jaw"][0], eye[1], eye[2]), 0.42)
    # A wide-eyed cartoon still needs a mouth that fits under its eyes.
    return MouthPlace(middle, min(abs(eye[0] - middle[0]) * 0.86, distance(chin, eye) * 0.34))


def eye_size(markers: Mapping[str, Vec3]) -> float:
    """Return a radius for a character's eyes."""
    return abs(markers[f"eye{LEFT}"][0] - markers["jaw"][0]) * 0.72


# Where the edges of the eyelids are at rest, in degrees above and below straight ahead.
_LID_EDGES = {"lid_top": 38.0, "lid_low": -46.0}


def eye_spots(markers: Mapping[str, Vec3]) -> dict[str, Vec3]:
    """Return where the left eyebrow and eyelids go.

    Args:
        markers: A character's markers.
    """
    eye, size = markers[f"eye{LEFT}"], eye_size(markers)
    way = 1.0 if eye[0] > markers["jaw"][0] else -1.0
    spots: dict[str, Vec3] = {
        f"brow_in{LEFT}": add(eye, (-way * size * 0.75, -size * 0.95, size * 1.45)), f"brow_out{LEFT}": add(eye, (way * size * 0.95, -size * 0.70, size * 1.45)),
    }
    for name, angle in _LID_EDGES.items():
        turn = math.radians(angle)
        spots[f"{name}{LEFT}"] = add(eye, (0.0, -math.cos(turn) * size, math.sin(turn) * size))
    return spots


def place_of(markers: Mapping[str, Vec3]) -> MouthPlace:
    """Return where the mouth's own markers say it is, or a guess when there are none."""
    if not all(name in markers for name in SPOTS):
        return guess_place(markers)
    corner, middle = markers[SPOTS[0]], lerp(markers[TOP], markers[LOW], 0.5)
    return MouthPlace(middle, max(abs(corner[0] - middle[0]), 1e-4), corner[2] - middle[2])


def spots_for(place: MouthPlace, skin: Skin) -> dict[str, Vec3]:
    """Return the mouth's markers, resting on the skin.

    Args:
        place: Where the mouth is.
        skin: Returns how far forward the face reaches at an x and z, or None beside it.
    """
    front, (x, _, z) = _front_of(place, skin), place.middle

    def on_skin(across: float, height: float) -> Vec3:
        return (across, front(across, height), height)

    gap = place.half * 0.12
    return {SPOTS[0]: on_skin(x + place.half, z + place.rise), TOP: on_skin(x, z + gap), LOW: on_skin(x, z - gap)}


def _front_of(place: MouthPlace, skin: Skin) -> Callable[[float, float], float]:
    """Return how far forward a mouth reaches, staying together where the face ends or falls away, as beside a beak."""
    middle = skin(place.middle[0], place.middle[2])
    near = place.middle[1] if middle is None else middle

    def front(x: float, z: float) -> float:
        found = skin(x, z)
        return near + place.half * 0.7 if found is None else min(max(found, near - place.half * 0.7), near + place.half * 0.7)

    return front


def fit_place(markers: Mapping[str, Vec3], skin: Skin) -> MouthPlace:
    """Return the guess for a mouth, moved to the tip of the snout or beak on faces that have one.

    Args:
        markers: A character's markers.
        skin: Returns how far forward the face reaches at an x and z, or None beside it.
    """
    guess, eye, chin = guess_place(markers), markers[f"eye{LEFT}"], markers["chin"]
    x, y, _ = guess.middle
    if eye[1] - chin[1] < abs(eye[0] - x) * 1.5:
        return guess
    low, high = chin[2] - guess.half, eye[2]
    reached = [(found, height) for height in (low + (high - low) * i / 40.0 for i in range(41)) if (found := skin(x, height)) is not None]
    if not reached:
        return guess
    tip = min(reached)[1]
    # A mouth wider than the beak it's on would hang in the air.
    half = next((h for h in (guess.half * 0.85**i for i in range(12)) if skin(x + h, tip) is not None), guess.half * 0.2)
    return MouthPlace((x, y, tip), half)


def find_line(place: MouthPlace, skin: Skin) -> MouthPlace:
    """Move a guess onto the crease between the lips, when the face has one.

    Args:
        place: The guess.
        skin: Returns how far forward the face reaches at an x and z.
    """
    x, _, z = place.middle
    heights = [z + place.half * (i / 20.0 - 0.9) for i in range(37)]
    depths = [skin(x, height) for height in heights]
    creases: list[tuple[float, float]] = []
    for i in range(3, len(heights) - 3):
        here, below, above = depths[i], [d for d in depths[max(0, i - 8):i] if d is not None], [d for d in depths[i + 1:i + 9] if d is not None]
        if here is not None and below and above:
            # A crease lies further back than the lips on both sides of it. Forward is -Y.
            creases.append((min(here - min(below), here - min(above)) - abs(heights[i] - z) * 0.02, heights[i]))
    depth, height = max(creases, default=(0.0, z))
    return MouthPlace((x, place.middle[1], height), place.half, place.rise) if depth > place.half * 0.02 else place


def _across(place: MouthPlace, x: float) -> float:
    return (x - place.middle[0]) / place.half


def _line(place: MouthPlace, across: float) -> float:
    """The height of the line between the lips."""
    return place.middle[2] + place.rise * min(1.0, across * across)


def _to_corner(across: float) -> float:
    return math.pow(min(1.0, abs(across)), 2.4)


def _smooth(value: float) -> float:
    t = min(1.0, max(0.0, value))
    return t * t * (3.0 - 2.0 * t)


def lip_shares(points: Sequence[Vec3], edges: Sequence[tuple[int, int]], place: MouthPlace) -> dict[int, Share]:
    """Return how much each lip moves each point near a mouth.

    Upper and lower lips touch when a mouth is closed, so a point on the line
    between them can't be told apart by where it is. The points it's joined to
    give it away: an upper lip's are above it.

    Args:
        points: The face's points at rest.
        edges: Which points are joined.
        place: Where the mouth is.

    Returns:
        For each point the lips reach, the shares of the lips' bones. They add
        up to less than 1 where the lips let go and the rest of the face takes over.
    """
    y = place.middle[1]
    near: dict[int, tuple[float, float, float]] = {}
    for index, point in enumerate(points):
        across, high = _across(place, point[0]), (point[2] - _line(place, _across(place, point[0]))) / place.half
        reach = _smooth((1.0 - math.sqrt((across / 1.7) ** 2 + (high / 1.05) ** 2 + ((point[1] - y) / place.half / 2.6) ** 2)) / 0.55)
        if reach > 0.002:
            near[index] = (across, high, reach)
    joined: dict[int, list[float]] = {}
    for a, b in edges:
        for one, other in ((a, b), (b, a)):
            if one in near and other in near:
                joined.setdefault(one, []).append(near[other][1])
    found: dict[int, Share] = {}
    for index, (across, high, reach) in near.items():
        around = joined.get(index, [high])
        upper = high + sum(around) / len(around) > 0.0
        found[index] = _shares(across, DEFORM + (TOP if upper else LOW), reach)
    return found


def _shares(across: float, lip: str, reach: float = 1.0) -> dict[str, float]:
    corner = _to_corner(across)
    side = DEFORM + CORNER + (LEFT if across > 0.0 else RIGHT)
    return {name: share * reach for name, share in ((lip, 1.0 - corner), (side, corner)) if share * reach > 1e-4}


def steady(old: Share, height: float, place: MouthPlace, eyes_apart: bool) -> dict[str, float]:
    """Return a point's weights without a pull from the jaw above the mouth.

    Automatic weights go by distance alone, so they let the jaw drag the
    cheeks and nose along. A real jaw only carries what's below the lips.

    Args:
        old: The point's weights now.
        height: How high the point is.
        place: Where the mouth is.
        eyes_apart: Whether the eyes are meshes of their own. Then the skin shouldn't turn with them.
    """
    keep = {f"{DEFORM}jaw": 1.0 - _smooth((height - place.middle[2]) / place.half / 0.9)}
    if eyes_apart:
        keep |= {f"{DEFORM}eye{side}": 0.0 for side in (LEFT, RIGHT)}
    kept = {name: weight * keep.get(name, 1.0) for name, weight in old.items()}
    lost = sum(old.values()) - sum(kept.values())
    head = f"{DEFORM}head"
    return {name: weight for name, weight in {**kept, head: kept.get(head, 0.0) + lost}.items() if weight > 1e-5}


def seat_depths(points: Sequence[Vec3], place: MouthPlace) -> dict[int, float]:
    """Return how far back the skin behind a simple mouth has to go, so it never shows between the lips.

    Args:
        points: The face's points at rest.
        place: Where the mouth is.
    """
    found: dict[int, float] = {}
    for index, point in enumerate(points):
        across = _across(place, point[0])
        high = (point[2] - _line(place, across)) / place.half
        if point[1] - place.middle[1] < place.half * 1.5:
            deep = _smooth((1.02 - abs(across)) / 0.25) * _smooth((0.37 - abs(high)) / 0.17)
            if deep > 0.0:
                found[index] = deep * place.half * 0.32
    return found


def blend_shares(old: Share, lips: Share, rest: str) -> dict[str, float]:
    """Mix the lips into the weights a point already has.

    Args:
        old: The point's weights now. Shares of any lips in them are replaced.
        lips: What `lip_shares` returned for it, or nothing.
        rest: The bone for a point that would be left with none.
    """
    kept = {name: weight for name, weight in old.items() if name not in FACE_BONES and weight > 0.0}
    total, left = sum(kept.values()), max(0.0, 1.0 - sum(lips.values()))
    others = {name: weight / total * left for name, weight in kept.items()} if total > 0.0 else {rest: left}
    return {name: share for name, share in {**others, **lips}.items() if share > 1e-4}


# A simple face


@dataclass(frozen=True, slots=True)
class SkinPiece:
    """A mesh with a finish for each face and weights for each point."""

    points: tuple[Vec3, ...]
    faces: tuple[tuple[int, ...], ...]
    finishes: tuple[str, ...]
    shares: tuple[Share, ...]


FINISHES: Mapping[str, tuple[Vec3, float]] = {
    "Lips": ((0.50, 0.135, 0.115), 0.45), "Teeth": ((0.90, 0.88, 0.82), 0.25), "Mouth inside": ((0.045, 0.008, 0.010), 0.7),
    "Tongue": ((0.58, 0.16, 0.17), 0.4), "Eye": ((0.92, 0.91, 0.89), 0.12), "Iris": ((0.045, 0.16, 0.24), 0.15), "Pupil": ((0.004, 0.004, 0.005), 0.1),
    "Eyelid": ((0.8, 0.8, 0.8), 0.5), "Eyebrow": ((0.045, 0.022, 0.012), 0.8),
}
"""The color and roughness of everything on a simple face."""

_AROUND, _TUBE, _COLUMNS = 56, 10, 28
_LIP = 0.17


def _join(*pieces: SkinPiece) -> SkinPiece:
    points: tuple[Vec3, ...] = ()
    faces: tuple[tuple[int, ...], ...] = ()
    for piece in pieces:
        faces += tuple(tuple(i + len(points) for i in face) for face in piece.faces)
        points += piece.points
    return SkinPiece(points, faces, tuple(f for p in pieces for f in p.finishes), tuple(s for p in pieces for s in p.shares))


def make_mouth(place: MouthPlace, skin: Skin) -> SkinPiece:
    """Make lips, teeth and a tongue that lie on the skin and open with the rig.

    Args:
        place: Where the mouth goes.
        skin: Returns how far forward the face reaches at an x and z.
    """
    front = _front_of(place, skin)
    return _join(_inside(place, front), _lips(place, front))


def _lips(place: MouthPlace, front: Callable[[float, float], float]) -> SkinPiece:
    """One soft ring. At rest its upper and lower halves touch."""
    points: list[Vec3] = []
    shares: list[Share] = []
    for i in range(_AROUND):
        turn = math.tau * (i + 0.5) / _AROUND
        across, upper = math.cos(turn), math.sin(turn) > 0.0
        thick = _LIP * place.half * (0.42 + 0.58 * abs(math.sin(turn)) ** 0.7) * (0.92 if upper else 1.12)
        dip = 0.20 * thick * math.exp(-((across / 0.13) ** 2)) if upper else 0.0
        x = place.middle[0] + across * place.half * (1.0 + 0.3 * _LIP)
        side = abs(math.sin(turn)) ** 0.35 * (1.0 if upper else -1.0)
        z = _line(place, across) + side * (thick * 0.93 - dip)
        y = front(x, z) - thick * 0.25
        for j in range(_TUBE):
            angle = math.tau * j / _TUBE
            points.append((x + across * math.cos(angle) * thick * 0.35 * _to_corner(across), y - math.sin(angle) * thick * 0.95, z + side * math.cos(angle) * (thick - dip)))
            shares.append(_shares(across, DEFORM + (TOP if upper else LOW)))
    faces = tuple(
        (i * _TUBE + j, i * _TUBE + (j + 1) % _TUBE, (i + 1) % _AROUND * _TUBE + (j + 1) % _TUBE, (i + 1) % _AROUND * _TUBE + j)
        for i in range(_AROUND) for j in range(_TUBE)
    )
    return SkinPiece(tuple(points), faces, ("Lips",) * len(faces), tuple(shares))


def _inside(place: MouthPlace, front: Callable[[float, float], float]) -> SkinPiece:
    """What shows between the lips. Its edges are fixed to them, so it always fills the opening exactly."""
    half = place.half
    rows: tuple[tuple[str, float, float, str], ...] = (
        # What each row hangs from, its height and how far it's in front of the skin, and what's below it.
        (TOP, 0.10, 0.06, "Teeth"), (TOP, -0.20, 0.06, "Mouth inside"), (TOP, -0.195, 0.03, "Mouth inside"),
        (LOW, 0.02, 0.03, "Mouth inside"), (LOW, -0.13, 0.03, ""),
    )
    tongue: tuple[tuple[str, float, float, str], ...] = ((TONGUE, 0.10, 0.045, "Tongue"), (LOW, -0.13, 0.045, ""))
    return _join(*(_sheet(place, front, half, set_of_rows) for set_of_rows in (rows, tongue)))


def _sheet(place: MouthPlace, front: Callable[[float, float], float], half: float, rows: Sequence[tuple[str, float, float, str]]) -> SkinPiece:
    points: list[Vec3] = []
    shares: list[Share] = []
    for bone, high, ahead, _ in rows:
        for column in range(_COLUMNS + 1):
            across = -0.95 + 1.9 * column / _COLUMNS
            # Teeth and tongue get shorter toward the corners, where the lips meet.
            full = 1.0 - abs(across) ** 4
            x, z = place.middle[0] + across * half, _line(place, across) + high * half * full
            points.append((x, front(x, z) - ahead * half, z))
            shares.append(_shares(across, DEFORM + bone))
    wide = _COLUMNS + 1
    faces = [
        (row * wide + c, (row + 1) * wide + c, (row + 1) * wide + c + 1, row * wide + c + 1)
        for row in range(len(rows) - 1) for c in range(_COLUMNS)
    ]
    return SkinPiece(tuple(points), tuple(faces), tuple(rows[i // _COLUMNS][3] for i in range(len(faces))), tuple(shares))


def make_eye(center: Vec3, radius: float, side: str) -> SkinPiece:
    """Make an eyeball that looks forward.

    Args:
        center: Its middle, where the eye's bone turns it.
        radius: Its size.
        side: `.L` or `.R`.
    """
    # Rings from the pupil back, closest where the finish changes, so the edges are crisp.
    angles = (0.0, 0.10, 0.20, 0.215, 0.32, 0.44, 0.455, 0.6, 0.85, 1.15, 1.5, 1.9, 2.3, 2.7, math.pi)
    count = 32
    points = [(center[0] + radius * math.sin(a) * math.cos(t), center[1] - radius * math.cos(a), center[2] + radius * math.sin(a) * math.sin(t))
              for a in angles[1:-1] for t in (math.tau * i / count for i in range(count))]
    tip, back = len(points), len(points) + 1
    points += [(center[0], center[1] - radius, center[2]), (center[0], center[1] + radius, center[2])]
    rings = len(angles) - 2
    faces: list[tuple[int, ...]] = [(tip, i, (i + 1) % count) for i in range(count)]
    faces += [(r * count + i, (r + 1) * count + i, (r + 1) * count + (i + 1) % count, r * count + (i + 1) % count) for r in range(rings - 1) for i in range(count)]
    faces += [(back, (rings - 1) * count + (i + 1) % count, (rings - 1) * count + i) for i in range(count)]
    ends = [0.0, *(angles[r + 1] for r in range(rings - 1)), 3.0]
    finishes = tuple("Pupil" if ends[i // count] < 0.19 else "Iris" if ends[i // count] < 0.43 else "Eye" for i in range(len(faces)))
    return SkinPiece(tuple(points), tuple(faces), finishes, ({f"{DEFORM}eye{side}": 1.0},) * len(points))


def make_lids(center: Vec3, radius: float, side: str) -> SkinPiece:
    """Make eyelids: two shells just over the eyeball that turn around its middle.

    Args:
        center: The middle of the eye.
        radius: The eye's size.
        side: `.L` or `.R`.
    """
    shell, across, along = radius * 1.05, 20, 12
    pieces: list[SkinPiece] = []
    for name, edge in _LID_EDGES.items():
        sign = 1.0 if edge > 0.0 else -1.0
        points: list[Vec3] = []
        # The first row curls in to the eye, so the lid has a thick edge.
        rows = ((abs(edge) + 1.0, 0.955), *((abs(edge) + (172.0 - abs(edge)) * i / along, 1.0 + (0.035 if i == 0 else 0.0)) for i in range(along + 1)))
        for angle, size in rows:
            turn = math.radians(angle) * sign
            for i in range(across + 1):
                wide = math.radians(-90.0 + 180.0 * i / across)
                points.append((center[0] + shell * size * math.sin(wide), center[1] - shell * size * math.cos(wide) * math.cos(turn), center[2] + shell * size * math.cos(wide) * math.sin(turn)))
        step = across + 1
        faces = tuple(
            (a, a + 1, a + step + 1, a + step) if sign < 0.0 else (a, a + step, a + step + 1, a + 1)
            for row in range(len(rows) - 1) for a in range(row * step, row * step + across)
        )
        pieces.append(SkinPiece(tuple(points), faces, ("Eyelid",) * len(faces), ({f"{DEFORM}{name}{side}": 1.0},) * len(points)))
    return _join(*pieces)


def make_brow(markers: Mapping[str, Vec3], skin: Skin, side: str) -> SkinPiece:
    """Make an eyebrow that lies on the skin and bends between its two controls.

    Args:
        markers: The face's markers, with the eyebrows' controls on both sides.
        skin: Returns how far forward the face reaches at an x and z.
        side: `.L` or `.R`.
    """
    inner, outer, size = markers[f"brow_in{side}"], markers[f"brow_out{side}"], eye_size(markers)
    count, ring = 14, 8
    points: list[Vec3] = []
    shares: list[Share] = []
    for i in range(count + 1):
        t = i / count
        middle = lerp(inner, outer, -0.12 + 1.24 * t)
        x, z = middle[0], middle[2] + size * 0.20 * math.sin(math.pi * t)
        found = skin(x, z)
        y = middle[1] if found is None else found
        # Fuller by the nose and thin at the end, like a real one.
        thick = size * 0.17 * (math.sin(math.pi * min(1.0, (t + 0.06) * 1.6)) if t < 0.27 else 1.0 - 0.75 * ((t - 0.27) / 0.73) ** 1.6)
        for j in range(ring):
            angle = math.tau * j / ring
            points.append((x, y - thick * 0.35 - math.sin(angle) * thick * 0.6, z + math.cos(angle) * thick))
            shares.append({name: share for name, share in ((f"{DEFORM}brow_in{side}", 1.0 - t), (f"{DEFORM}brow_out{side}", t)) if share > 1e-4})
    faces: list[tuple[int, ...]] = [(i * ring + j, i * ring + (j + 1) % ring, (i + 1) * ring + (j + 1) % ring, (i + 1) * ring + j) for i in range(count) for j in range(ring)]
    faces += [tuple(range(ring))[::-1], tuple(count * ring + j for j in range(ring))]
    return SkinPiece(tuple(points), tuple(faces), ("Eyebrow",) * len(faces), tuple(shares))


def brow_shares(points: Sequence[Vec3], markers: Mapping[str, Vec3]) -> dict[int, Share]:
    """Return how much the eyebrows and eyelids move each point of a face that has its own.

    Args:
        points: The face's points at rest.
        markers: The face's markers, with the controls around both eyes.
    """
    size = eye_size(markers)
    found: dict[int, Share] = {}
    for index, point in enumerate(points):
        shares: dict[str, float] = {}
        for side in (LEFT, RIGHT):
            eye = markers[f"eye{side}"]
            if distance(point, eye) > size * 3.2 or point[1] > eye[1] + size * 0.6:
                continue
            out = (point[0] - eye[0]) / size * (1.0 if eye[0] > markers["jaw"][0] else -1.0)
            high, away = (point[2] - eye[2]) / size, distance(point, eye) / size
            brow = _smooth((1.0 - math.sqrt((out / 1.9) ** 2 + ((high - 1.6) / 0.85) ** 2)) / 0.6)
            toward = min(1.0, max(0.0, (out + 0.75) / 1.7))
            lid = _smooth((1.55 - away) / 0.5) * _smooth((1.15 - abs(out)) / 0.6) * (1.0 - brow)
            shares |= {f"{DEFORM}brow_in{side}": brow * (1.0 - toward), f"{DEFORM}brow_out{side}": brow * toward}
            shares[f"{DEFORM}lid_{'top' if high > 0.0 else 'low'}{side}"] = lid
        kept = {name: share for name, share in shares.items() if share > 1e-3}
        if kept:
            found[index] = kept
    return found
