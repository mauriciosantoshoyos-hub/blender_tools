"""Left and right naming, shared by rigs, weights and poses."""

from __future__ import annotations

LEFT, RIGHT = ".L", ".R"


def flip_side(name: str) -> str:
    """Return the matching name on the other side of the body.

    Args:
        name: A bone or group name. Names that don't end in `.L` or `.R` are
            in the middle and come back unchanged.
    """
    if name.endswith(LEFT):
        return name[: -len(LEFT)] + RIGHT
    if name.endswith(RIGHT):
        return name[: -len(RIGHT)] + LEFT
    return name


def side_of(name: str) -> str:
    """Return `.L`, `.R`, or an empty text for names in the middle."""
    return name[-2:] if name.endswith((LEFT, RIGHT)) else ""
