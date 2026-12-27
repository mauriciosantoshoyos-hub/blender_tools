"""Projects on disk: finding, reading and saving them, and fitting a scene to one."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import bpy
from bpy.types import Context, Scene

from ..core.project import FILE_NAME, NO_PROJECT, Desk, Project, desk_from, desk_text, frame_rate, from_text, same_format, to_text, which
from ..core.result import Err, Ok, Problem, Result

DESK_NAME = "projects.json"
# What was read, by file, and when that file last changed.
type Read = dict[Path, tuple[int, Result[Project]]]


@dataclass(frozen=True, slots=True)
class Place:
    """An open project: its folder and its settings."""

    folder: Path
    project: Project

    def path(self, part: str) -> Path:
        """Return one of the project's folders. A part it has no setting for is a folder of that name."""
        return self.folder / Path(getattr(self.project.folders, part, part)).expanduser()


def find_around(path: Path) -> Path | None:
    """Return the folder of the project that something is in, looking outward, or None."""
    return next((folder for folder in (path, *path.parents) if (folder / FILE_NAME).is_file()), None)


def read(folder: Path, known: Read) -> Result[Project]:
    """Read a project's settings.

    Args:
        folder: The project's folder.
        known: What was read before. The file is only read again after it changed.
    """
    path = folder / FILE_NAME
    try:
        changed = path.stat().st_mtime_ns
        if path not in known or known[path][0] != changed:
            known[path] = (changed, from_text(path.read_text(encoding="utf-8")))
    except (OSError, UnicodeDecodeError):
        return Err(Problem.NOT_FOUND, f"There's no readable project in {folder}")
    return known[path][1]


def _write(path: Path, text: str) -> Result[Path]:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        # A finished file replaces the old one in a single step, so a crash can't leave half of one.
        partial = path.with_name(f".{path.name}.part")
        partial.write_text(text, encoding="utf-8")
        partial.replace(path)
    except OSError as error:
        return Err(Problem.UNAVAILABLE, f"Couldn't save in {path.parent}: {error.strerror or error}")
    return Ok(path)


def save(place: Place, known: Read) -> Result[Place]:
    """Save a project's settings in its folder.

    Args:
        place: The project.
        known: What was read before; the new settings are remembered there.
    """
    done = _write(place.folder / FILE_NAME, to_text(place.project))
    # Two changes can land in the same tick of the disk's clock, so what's remembered is dropped.
    known.pop(place.folder / FILE_NAME, None)
    return done if isinstance(done, Err) else Ok(place)


def read_desk(home: Path) -> Desk:
    """Return which projects were open, from our own folder."""
    try:
        return desk_from((home / DESK_NAME).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError):
        return Desk()


def save_desk(home: Path, desk: Desk) -> Result[Path]:
    """Remember which projects were open."""
    return _write(home / DESK_NAME, desk_text(desk))


def current(context: Context, desk: Desk, known: Read) -> Result[Place | None]:
    """Return the project the open file belongs to, or None.

    Args:
        context: The current context.
        desk: Which project was open last.
        known: What was read before.
    """
    # Scenes added later, such as the storyboard's, don't carry the choice themselves.
    settings = next((s.bt for s in (context.scene, *bpy.data.scenes) if s.bt.project), context.scene.bt)
    file = bpy.data.filepath
    around = find_around(Path(file).parent) if file else None
    # A project that isn't on this computer counts as none.
    chosen, last = (f if f == NO_PROJECT or (f and (Path(f) / FILE_NAME).is_file()) else "" for f in (settings.project, desk.open))
    folder = which(chosen, settings.project_for, file, str(around) if around else "", last)
    if not folder:
        return Ok(None)
    project = read(Path(folder), known)
    return project if isinstance(project, Err) else Ok(Place(Path(folder), project.value))


def choose(folder: str) -> None:
    """Have the open file, with all its scenes, belong to a project."""
    for scene in bpy.data.scenes:
        scene.bt.project, scene.bt.project_for = folder, bpy.data.filepath


def make_portable(folder: Path) -> int:
    """Write paths to the project's own files relative to the saved scene. Returns how many changed.

    Args:
        folder: The project's folder. Files from outside keep their whole path.
    """
    changed: list[str] = []

    def shorten(block: object, path: str, about: object) -> str | None:
        if path.startswith("//") or not Path(path).is_relative_to(folder):
            return None
        changed.append(path)
        return str(bpy.path.relpath(path))

    bpy.data.file_path_foreach(shorten)
    return len(changed)


def scene_rate(scene: Scene) -> float:
    """Return a scene's real frames per second."""
    return float(scene.render.fps / scene.render.fps_base)


def fits(scene: Scene, project: Project) -> bool:
    """Whether a scene has the project's picture size and frame rate."""
    return same_format(project, scene.render.resolution_x, scene.render.resolution_y, scene_rate(scene))


def fit(scene: Scene, project: Project) -> None:
    """Give a scene the project's picture size and frame rate."""
    scene.render.resolution_x, scene.render.resolution_y = project.width, project.height
    scene.render.fps, scene.render.fps_base = frame_rate(project.fps)


def scene_files(place: Place) -> tuple[Path, ...]:
    """Return the project's .blend files, the last saved first."""
    try:
        found = [(p.stat().st_mtime_ns, p) for p in place.path("scenes").glob("*.blend") if p.is_file()]
    except OSError:
        return ()
    return tuple(path for _, path in sorted(found, reverse=True))
