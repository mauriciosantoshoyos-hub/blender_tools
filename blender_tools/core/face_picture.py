"""Draw mouth shapes and expressions as small pictures, so they can be told apart at a glance."""

from __future__ import annotations

from collections.abc import Mapping

import numpy as np
from numpy.typing import NDArray

from .expressions import BROW_IN, BROW_OUT, LID_LOW, LID_TOP, Expression, face_moves
from .lips import CORNER, LOW, TONGUE, TOP
from .mouth import MouthShape, lip_moves
from .names import LEFT, RIGHT
from .vectors import Vec3

type Page = NDArray[np.float32]
type Shades = NDArray[np.floating]

_LIPS, _SHINE, _TEETH, _DARK, _TONGUE = ((0.80, 0.27, 0.25), (0.93, 0.47, 0.43), (0.97, 0.96, 0.92), (0.16, 0.04, 0.05), (0.88, 0.44, 0.46))


def _grid(size: int, width: float, up: float) -> tuple[Shades, Shades, float]:
    """Return where every pixel is, seen from the front, and how big one is. `up` is the height of the picture's middle."""
    scale = width / size
    spots = (np.arange(size) + 0.5 - size / 2.0) * scale
    # The character's left is on the right of the picture.
    x, z = np.meshgrid(spots, spots + up)
    return x, z, scale


def draw_mouth(shape: MouthShape, size: int = 96) -> Page:
    """Return a picture of a mouth from the front, bottom row first, as red, green, blue and how solid it is.

    It's worked out from the same numbers that move the rig, so it's right
    for shapes people made themselves too.

    Args:
        shape: The mouth shape.
        size: Its width and height.
    """
    # The middle of the picture is a little under the lips, since mouths open downward.
    x, z, scale = _grid(size, 3.0, -0.5)
    return _mouth_on(np.zeros((size, size, 4), np.float32), shape, x, z, scale)


def _mouth_on(page: Page, shape: MouthShape, x: Shades, z: Shades, scale: float) -> Page:
    moves = lip_moves(shape)
    left, right = moves[CORNER + LEFT], moves[CORNER + RIGHT]
    ends = 1.0 + left[0], -1.0 + right[0]
    across = np.clip((x - (ends[0] + ends[1]) / 2.0) / max((ends[0] - ends[1]) / 2.0, 0.05), -1.2, 1.2)
    corner = np.abs(across) ** 2.2
    # Corners come down with the jaw, but less.
    sides = np.where(across > 0.0, left[1], right[1]) - shape.drop * 0.4
    top = corner * sides + (1.0 - corner) * moves[TOP][1]
    low = corner * sides + (1.0 - corner) * (moves[LOW][1] - shape.drop)
    round_off = np.sqrt(np.clip(1.0 - np.minimum(np.abs(across), 1.0) ** 2, 0.0, 1.0))
    # Lips that come forward look fuller.
    full = 0.05 + 0.22 * round_off
    upper, lower = full * (1.0 + 0.5 * moves[TOP][2]), full * (1.25 + 0.5 * max(0.0, moves[LOW][2]) - 1.1 * shape.tuck)
    dip = 0.09 * np.exp(-((across / 0.16) ** 2))

    def between(under: Shades, over: Shades) -> Shades:
        inside = np.minimum(over - z, z - under) / scale + 0.5
        edge = (1.03 - np.abs(across)) * (ends[0] - ends[1]) / 2.0 / scale + 0.5
        return np.clip(np.minimum(inside, edge), 0.0, 1.0)

    rise = low + 0.16 * round_off + moves[TONGUE][1] * (1.0 - corner)
    for color, cover in (
        (_LIPS, between(low - lower, top + upper - dip)), (_DARK, between(low, top)), (_TONGUE, between(low, np.minimum(rise, top))),
        (_TEETH, between(np.maximum(top - 0.24 * round_off, low), top)), (_SHINE, between(low - lower * 0.62, low - lower * 0.38) * round_off * 0.8),
    ):
        page = _lay(page, color, cover)
    return page


_SKIN, _LID, _WHITE, _IRIS, _BROW = (0.93, 0.74, 0.60), (0.83, 0.61, 0.48), (0.99, 0.99, 0.98), (0.16, 0.42, 0.56), (0.27, 0.16, 0.11)
_EYE, _EYE_X, _EYE_Z = 0.62, 1.12, 1.75


def draw_face(face: Expression, size: int = 96) -> Page:
    """Return a picture of an expression, bottom row first, as red, green, blue and how solid it is.

    Args:
        face: The expression.
        size: Its width and height.
    """
    x, z, scale = _grid(size, 5.7, 1.05)
    head = np.clip((1.0 - np.sqrt((x / 2.62) ** 2 + ((z - 1.05) / 2.78) ** 2)) * 2.6 / scale + 0.5, 0.0, 1.0)
    page = _lay(np.zeros((size, size, 4), np.float32), _SKIN, head)
    moves = face_moves(face)
    for side, way in ((LEFT, 1.0), (RIGHT, -1.0)):
        page = _eye_on(page, moves, side, way, x, z, scale)
    # A small nose keeps the eyes and mouth from floating.
    page = _lay(page, _LID, _line(x, z, (-0.16, 0.82), (0.16, 0.82), 0.07, scale))
    mouth = MouthShape(face.name, drop=face.drop, up=face.up, down=face.down, wide=face.wide, lift=face.lift, push=face.push, nudges=face.nudges)
    return _mouth_on(page, mouth, x, z, scale)


def _eye_on(page: Page, moves: Mapping[str, Vec3], side: str, way: float, x: Shades, z: Shades, scale: float) -> Page:
    across, high = (x - way * _EYE_X) / _EYE, (z - _EYE_Z) / _EYE
    away = np.hypot(across, high)
    ball = np.clip((1.0 - away) * _EYE / scale + 0.5, 0.0, 1.0)
    page = _lay(page, _WHITE, ball)
    page = _lay(page, _IRIS, ball * np.clip((0.50 - away) * _EYE / scale + 0.5, 0.0, 1.0))
    page = _lay(page, _DARK, ball * np.clip((0.24 - away) * _EYE / scale + 0.5, 0.0, 1.0))
    bend = np.sqrt(np.clip(1.0 - across**2, 0.0, 1.0))
    # The lids' edges at rest, as on the rig. They curve with the ball they lie on.
    top, low = (0.62 + moves[LID_TOP + side][1]) * bend, (-0.72 + moves[LID_LOW + side][1]) * bend
    page = _lay(page, _LID, ball * np.clip(np.maximum(high - top, low - high) * _EYE / scale + 0.5, 0.0, 1.0))
    # Lashes, so a closed eye still reads as an eye.
    page = _lay(page, _BROW, ball * np.clip((0.09 - np.abs(high - np.maximum(top, low))) * _EYE / scale + 0.5, 0.0, 1.0))
    inner, outer = moves[BROW_IN + side], moves[BROW_OUT + side]
    ends = [(way * _EYE_X + (way * place + move[0]) * _EYE, _EYE_Z + (1.42 + move[1]) * _EYE) for place, move in ((-0.75, inner), (0.95, outer))]
    return _lay(page, _BROW, _line(x, z, ends[0], ends[1], 0.13, scale))


def _line(x: Shades, z: Shades, start: tuple[float, float], end: tuple[float, float], thick: float, scale: float) -> Shades:
    """Return how much of each pixel a line with round ends covers."""
    dx, dz = end[0] - start[0], end[1] - start[1]
    along = np.clip(((x - start[0]) * dx + (z - start[1]) * dz) / max(dx * dx + dz * dz, 1e-9), 0.0, 1.0)
    return np.asarray(np.clip((thick - np.hypot(x - start[0] - along * dx, z - start[1] - along * dz)) / scale + 0.5, 0.0, 1.0))


def _lay(page: Page, color: tuple[float, float, float], cover: Shades) -> Page:
    """Put a color over a picture."""
    share = cover[..., None]
    solid = share + page[..., 3:] * (1.0 - share)
    mixed = (np.array(color, np.float32) * share + page[..., :3] * page[..., 3:] * (1.0 - share)) / np.maximum(solid, 1e-6)
    return np.concatenate([mixed, solid], axis=2).astype(np.float32)
