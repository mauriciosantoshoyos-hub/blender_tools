"""Animation as plain data, so it can be saved and used on another character."""

from __future__ import annotations

import re
from dataclasses import dataclass

_BONE = re.compile(r'^pose\.bones\["(.+?)"\]')


@dataclass(frozen=True, slots=True)
class Channel:
    """One animated value.

    `points` holds, for each key, its frame and value and then the frame and
    value of its left and right handles. `loops` is empty, or how it repeats.
    """

    path: str
    index: int
    points: tuple[tuple[float, float, float, float, float, float], ...]
    joins: tuple[str, ...]
    handles: tuple[str, ...]
    loops: str = ""

    @property
    def bone(self) -> str:
        """The bone this channel moves, or empty for the object itself."""
        found = _BONE.match(self.path)
        return found[1] if found else ""


@dataclass(frozen=True, slots=True)
class AnimationClip:
    """A whole animation. `size` is the rig's height, used to fit other characters."""

    fps: float
    size: float
    channels: tuple[Channel, ...]
