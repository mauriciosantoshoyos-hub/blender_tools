"""The asset library on disk: one folder of saved files with their pictures."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path

from bpy.types import Context

from ..core.document import Kind, open_as
from ..core.library import Entry, entry_for
from ..core.poses import Pose, PoseLibrary
from ..core.result import Err, Ok, Problem, Result
from .documents import Captured, capture, read, write

PICTURE = ".png"
type Known = Mapping[str, tuple[int, Entry]]


def picture_for(path: Path) -> Path:
    """Return where a saved file's picture is kept."""
    return path.with_name(path.name.removesuffix(".json") + PICTURE)


def scan(folder: Path, known: Known) -> Known:
    """Read the library, reusing what hasn't changed.

    Args:
        folder: The library's folder.
        known: The last scan: each path with when it changed, and its entry.

    Returns:
        The new scan. Files that can't be read are left out.
    """
    found: dict[str, tuple[int, Entry]] = {}
    for path in folder.glob("*.json") if folder.is_dir() else ():
        if path.name.startswith("."):
            continue
        changed = path.stat().st_mtime_ns
        before = known.get(str(path))
        if before and before[0] == changed:
            found[str(path)] = before
            continue
        document = read(path)
        if isinstance(document, Ok):
            picture = picture_for(path)
            found[str(path)] = (changed, entry_for(str(path), document.value, str(picture) if picture.exists() else ""))
    return found


def keep(context: Context, kind: Kind, name: str, folder: Path) -> Result[Path]:
    """Save something from the scene to the library, with its picture.

    Args:
        context: The current context.
        kind: What to save.
        name: Its name; a sensible one is used when empty.
        folder: The library's folder.
    """
    captured = capture(context, kind)
    if isinstance(captured, Err):
        return captured
    saved = write(captured.value, kind, name or captured.value.name, folder)
    if isinstance(saved, Ok):
        captured.value.picture(picture_for(saved.value))
    return saved


def forget(path: Path) -> Result[str]:
    """Delete a saved thing and its picture from the library."""
    document = read(path)
    name = document.value.name if isinstance(document, Ok) else path.name
    try:
        for file in (path, picture_for(path), path.with_name(path.name.removesuffix(".json") + ".blend")):
            file.unlink(missing_ok=True)
    except OSError as error:
        return Err(Problem.UNAVAILABLE, f"Couldn't delete {name}: {error.strerror}")
    return Ok(f"{name} deleted")


def pack_poses(entries: tuple[Entry, ...], name: str, target: Path) -> Result[int]:
    """Write every pose in the library to one file that's easy to share."""
    poses = []
    for entry in entries:
        document = read(Path(entry.path)) if entry.kind is Kind.POSE else None
        pose = open_as(document.value, Kind.POSE, Pose) if isinstance(document, Ok) else None
        if isinstance(pose, Ok):
            poses.append(replace(pose.value, name=entry.name))
    if not poses:
        return Err(Problem.NOT_FOUND, "There are no poses in the library yet")
    done = write(Captured(name, PoseLibrary(name, tuple(poses)), lambda path: False), Kind.POSE_LIBRARY, name, target.parent, target)
    return done if isinstance(done, Err) else Ok(len(poses))


def unpack_poses(source: Path, folder: Path) -> Result[int]:
    """Add every pose in a shared file to the library."""
    document = read(source)
    if isinstance(document, Err):
        return document
    library = open_as(document.value, Kind.POSE_LIBRARY, PoseLibrary)
    if isinstance(library, Err):
        return library
    for pose in library.value.poses:
        done = write(Captured(pose.name, pose, lambda path: False), Kind.POSE, pose.name, folder)
        if isinstance(done, Err):
            return done
    return Ok(len(library.value.poses))


