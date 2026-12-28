"""Pictures for the galleries, and what the window remembers while Blender runs."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import bpy.utils.previews
import numpy as np

from ..core.document import Kind
from ..core.library import Entry, search
from ..shell.projects import Read
from ..shell.rendering import Worker
from ..shell.shelf import Known, scan


class Session:
    """What lasts while Blender is open: loaded pictures, the library's contents, running renders."""

    def __init__(self) -> None:
        self.pictures = bpy.utils.previews.new()
        self.looks: dict[str, object] = {}
        self.known: Known = {}
        self.fresh = False
        self.folder = Path()
        # Projects that were read, and what was wrong with the last thing typed into one.
        self.projects: Read = {}
        self.complaint = ""
        self.workers: dict[int, Worker] = {}
        self.points = -1
        # How often each picture was drawn anew, so the window knows when to load it again.
        self.versions: dict[int, int] = {}
        # What was said last, whether it was a problem, and when.
        self.said: tuple[str, bool, float] = ("", False, 0.0)
        # Steps an assistant took with no window: True for a step, False for the state before one.
        self.marks: list[bool] = []
        self.undone: list[int] = []

    def entries(self, folder: Path, words: str = "", kind: Kind | None = None) -> tuple[Entry, ...]:
        """Return what's in the library. The folder is only read again after something changed."""
        if not self.fresh or folder != self.folder:
            self.known, self.fresh, self.folder = scan(folder, self.known), True, folder
        return search((entry for _, entry in self.known.values()), words, kind)

    def picture(self, path: Path) -> int:
        """Return the number Blender shows a picture by, or 0 when there's no such file."""
        key = str(path)
        if key not in self.pictures:
            if not path.exists():
                return 0
            self.pictures.load(key, key, "IMAGE")
            number = int(self.pictures[key].icon_id)
            self.versions[number] = self.versions.get(number, 0) + 1
        return int(self.pictures[key].icon_id)

    def drawing(self, key: str, look: object, draw: Callable[[], np.ndarray]) -> int:
        """Return the number Blender shows a drawing by. It's drawn again only when what it shows has changed.

        Args:
            key: Which drawing.
            look: What it shows.
            draw: Returns its pixels.
        """
        if key not in self.pictures:
            self.pictures.new(key)
        if self.looks.get(key) != look:
            pixels, shown = draw(), self.pictures[key]
            size = (pixels.shape[1], pixels.shape[0])
            shown.icon_size = shown.image_size = size
            flat = pixels.ravel()
            shown.icon_pixels_float.foreach_set(flat)
            shown.image_pixels_float.foreach_set(flat)
            self.looks[key] = look
            number = int(shown.icon_id)
            self.versions[number] = self.versions.get(number, 0) + 1
        return int(self.pictures[key].icon_id)

    def pixels(self, number: int) -> np.ndarray | None:
        """Return a picture's colors by the number Blender shows it by, top row first, or None when it isn't one of ours."""
        shown = next((p for p in self.pictures.values() if p.icon_id == number), None)
        if shown is None:
            return None
        wide, tall = shown.image_size
        if not wide or not tall:
            return None
        flat = np.empty(wide * tall * 4, dtype=np.float32)
        shown.image_pixels_float.foreach_get(flat)
        return flat.reshape(tall, wide, 4)[::-1]

    def forget_picture(self, path: Path) -> None:
        """Load a picture again next time, because it changed."""
        if str(path) in self.pictures:
            del self.pictures[str(path)]

    def close(self) -> None:
        """Let go of the pictures."""
        bpy.utils.previews.remove(self.pictures)


# Blender calls panels without a way to hand them anything, so the one live
# session has to be reachable from here. It's made and closed by `register`.
_OPEN: list[Session] = []


def session() -> Session:
    """Return the live session, opening one if needed."""
    if not _OPEN:
        _OPEN.append(Session())
    return _OPEN[0]


def close_session() -> None:
    """Close the live session."""
    while _OPEN:
        _OPEN.pop().close()


def icon_for(path: Path) -> int:
    """Return the number Blender shows a picture by, or 0."""
    return session().picture(path)
