"""Editing: find image sequences, and lay clips out on a timeline."""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from enum import StrEnum
from itertools import pairwise

IMAGES = frozenset({".png", ".jpg", ".jpeg", ".exr", ".tif", ".tiff", ".webp", ".tga", ".bmp", ".dpx", ".hdr"})
MOVIES = frozenset({".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v", ".mpg", ".mpeg"})
SOUNDS = frozenset({".wav", ".mp3", ".flac", ".ogg", ".aac", ".m4a", ".opus"})
_NUMBER = re.compile(r"^(.*?)(\d+)(\.[A-Za-z0-9]+)$")


class Source(StrEnum):
    """What a clip plays."""

    SEQUENCE = "sequence"
    IMAGE = "image"
    MOVIE = "movie"
    SOUND = "sound"
    SCENE = "scene"


@dataclass(frozen=True, slots=True)
class Media:
    """Something that can go on the timeline. `files` has every image of a sequence."""

    name: str
    source: Source
    files: tuple[str, ...]
    missing: tuple[int, ...] = ()


def _extension(name: str) -> str:
    return "." + name.rsplit(".", 1)[-1].lower() if "." in name else ""


def group_files(names: Iterable[str]) -> tuple[Media, ...]:
    """Sort a folder's files into sequences, stills, movies and sounds.

    Numbered images with the same name become one sequence. Files that aren't
    media are ignored.

    Args:
        names: File names, without their folder.

    Returns:
        The media in natural order, with any missing frame numbers noted.
    """
    runs: dict[tuple[str, str], dict[int, str]] = {}
    media: list[Media] = []
    for name in names:
        kind, found = _extension(name), _NUMBER.match(name)
        if kind in IMAGES and found:
            runs.setdefault((found[1], found[3].lower()), {})[int(found[2])] = name
        elif kind in IMAGES:
            media.append(Media(name.rsplit(".", 1)[0], Source.IMAGE, (name,)))
        elif kind in MOVIES or kind in SOUNDS:
            media.append(Media(name.rsplit(".", 1)[0], Source.MOVIE if kind in MOVIES else Source.SOUND, (name,)))
    for (prefix, _), frames in runs.items():
        numbers = sorted(frames)
        files = tuple(frames[n] for n in numbers)
        if len(files) == 1:
            media.append(Media(files[0].rsplit(".", 1)[0], Source.IMAGE, files))
            continue
        gaps = tuple(n for a, b in pairwise(numbers) if b - a < 1000 for n in range(a + 1, b))
        media.append(Media(prefix.rstrip("_-. ") or "Sequence", Source.SEQUENCE, files, gaps))
    return tuple(sorted(media, key=lambda m: natural(m.name)))


def natural(name: str) -> tuple[tuple[int, int, str], ...]:
    """Return a sorting key that puts `shot2` before `shot10`."""
    return tuple((0, int(p), "") if p.isdigit() else (1, 0, p.lower()) for p in re.split(r"(\d+)", name) if p)


@dataclass(frozen=True, slots=True)
class Clip:
    """A clip on the timeline. It shows from `start` up to, but not on, `end`.

    `offset` is how many frames are trimmed from its beginning. `track` keeps
    clips that overlap apart. `path` is a file, a folder of images, or a scene.
    """

    name: str
    source: Source
    path: str
    start: int
    end: int
    offset: int = 0
    track: int = 1
    files: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class CutList:
    """A whole edit, which can be saved and rebuilt."""

    fps: float
    clips: tuple[Clip, ...]
    fade: int = 0


def end_to_end(clips: Sequence[Clip], first: int, overlap: int) -> tuple[Clip, ...]:
    """Lay clips out one after another with no gaps.

    Args:
        clips: The clips, in order.
        first: The frame the first one starts on.
        overlap: How many frames each shares with the one before, for a
            crossfade. A clip never overlaps by more than half its length.

    Returns:
        The clips moved in time, on alternating tracks when they overlap.
    """
    placed: list[Clip] = []
    at = first
    for index, clip in enumerate(clips):
        length = clip.end - clip.start
        shared = min(overlap, length // 2, (placed[-1].end - placed[-1].start) // 2) if placed else 0
        start = at - shared
        placed.append(replace(clip, start=start, end=start + length, track=1 + (index % 2 if overlap else 0)))
        at = start + length
    return tuple(placed)


def overlaps(clips: Sequence[Clip]) -> tuple[tuple[int, int, int, int], ...]:
    """Return each pair of neighbouring clips that overlap, with the frames they share.

    Args:
        clips: Clips in time order.

    Returns:
        (first clip, second clip, start frame, end frame) for each overlap.
    """
    pairs = zip(range(len(clips) - 1), clips, clips[1:], strict=False)
    return tuple((i, i + 1, b.start, a.end) for i, a, b in pairs if b.start < a.end)
