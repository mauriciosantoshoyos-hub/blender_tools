"""A project: what a production's files have in common, kept in one small file in the project's folder."""

from __future__ import annotations

import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from urllib.parse import urlsplit

from .codec import Json, decode, encode
from .result import Err, Ok, Problem, Result

# The folder that holds this file is the project's folder, so a project can be moved or shared as it is.
FILE_NAME = "blender_tools_project.json"
FORMAT, VERSION = "blender_tools_project", 1
RECENT = 8


@dataclass(frozen=True, slots=True)
class Folders:
    """Where a project's files go: inside the project's folder, or anywhere when it's a whole path."""

    scenes: str = "scenes"
    renders: str = "renders"
    exports: str = "exports"
    textures: str = "textures"
    caches: str = "caches"


@dataclass(frozen=True, slots=True)
class Project:
    """A project's settings.

    `tracker` is the web page where the work is tracked, or empty. With
    `own_library`, what's saved from the tools stays in the project instead of
    in the library that every project shares.
    """

    name: str
    tracker: str = ""
    fps: float = 24.0
    width: int = 1920
    height: int = 1080
    folders: Folders = Folders()
    own_library: bool = False


@dataclass(frozen=True, slots=True)
class Desk:
    """Which project was open last, and the ones before it, newest first. These are folders."""

    open: str = ""
    recent: tuple[str, ...] = ()


def clean_address(text: str) -> Result[str]:
    """Return a web address in full, or empty when there's none.

    Args:
        text: What was typed. `https://` is added when it's left out.
    """
    typed = text.strip()
    if not typed:
        return Ok("")
    full = typed if "://" in typed else f"https://{typed}"
    wrong = Err(Problem.INVALID_INPUT, f"{typed[:60]} isn't a web address")
    try:
        parts = urlsplit(full)
        host, port = parts.hostname or "", parts.port
    except ValueError:
        return wrong
    # Opening the page hands this to the computer, so nothing but a web page may get through.
    # Names and passwords don't belong in a file that a whole team reads.
    fits = parts.scheme in ("http", "https") and host and "@" not in parts.netloc and not any(c.isspace() or not c.isprintable() for c in full)
    # A single word is only taken for a computer's name when it's clearly meant as one.
    return Ok(full) if fits and ("." in host or typed is full or host == "localhost" or port) else wrong


def check(project: Project) -> Result[Project]:
    """Return a project with its settings tidied, or say which one is wrong."""
    address = clean_address(project.tracker)
    if isinstance(address, Err):
        return address
    if not (math.isfinite(project.fps) and 1.0 <= project.fps <= 240.0):
        return Err(Problem.INVALID_INPUT, "Frames per second goes from 1 to 240")
    if not (4 <= project.width <= 65536 and 4 <= project.height <= 65536):
        return Err(Problem.INVALID_INPUT, "The picture's width and height go from 4 to 65536")
    name = " ".join(project.name.split())[:80]
    if not name:
        return Err(Problem.INVALID_INPUT, "Give the project a name")
    usual, given = Folders(), project.folders
    folders = Folders(*(getattr(given, part).strip() or getattr(usual, part) for part in Folders.__slots__))
    return Ok(replace(project, name=name, tracker=address.value, folders=folders))


def to_text(project: Project) -> str:
    """Return what goes in the project's file. It's easy to read and compare, since teams keep it with their work."""
    return json.dumps({"format": FORMAT, "version": VERSION, "project": encode(project)}, indent=2, ensure_ascii=False) + "\n"


def from_text(text: str) -> Result[Project]:
    """Read a project's file.

    Args:
        text: Everything in the file.
    """
    try:
        body = json.loads(text)
    except (ValueError, RecursionError):
        return Err(Problem.INVALID_FILE, "The project's file isn't readable; it may be damaged")
    if not isinstance(body, dict) or body.get("format") != FORMAT:
        return Err(Problem.INVALID_FILE, "The project's file wasn't saved by Blender Tools")
    version = body.get("version")
    if not isinstance(version, int) or version > VERSION:
        return Err(Problem.INVALID_FILE, "This project needs a newer version of Blender Tools")
    found = decode(Project, body.get("project"))
    return found if isinstance(found, Err) else check(found.value)


def desk_from(text: str) -> Desk:
    """Read which projects were open. Anything unreadable counts as none, since it's only a convenience."""
    try:
        found = decode(Desk, json.loads(text))
    except (ValueError, RecursionError):
        return Desk()
    return found.value if isinstance(found, Ok) else Desk()


def desk_text(desk: Desk) -> str:
    """Return what to keep about which projects were open."""
    return json.dumps(encode(desk), indent=2, ensure_ascii=False) + "\n"


def opened(desk: Desk, folder: str) -> Desk:
    """Return the desk after opening a project, which also puts it first among the recent ones."""
    return Desk(folder, (folder, *(f for f in desk.recent if f != folder))[:RECENT])


def closed(desk: Desk) -> Desk:
    """Return the desk with no project open."""
    return replace(desk, open="")


# What a file remembers when it was taken out of every project.
NO_PROJECT = "-"


def which(chosen: str, chosen_for: str, file: str, around: str, last: str) -> str:
    """Return the folder of the project a .blend file belongs to, or empty.

    A choice made for this very file wins. Otherwise it belongs to the project
    whose folder it's in, so a copied or moved project keeps to itself. A file
    that isn't saved yet goes with the project that was open last.

    Args:
        chosen: The project's folder that was picked while the file was open, `NO_PROJECT`, or empty.
        chosen_for: Where the file was saved at that moment.
        file: Where it's saved now, or empty.
        around: The project whose folder the file is in, or empty.
        last: The project that was open last, or empty.
    """
    if chosen and (chosen_for == file or not around):
        return "" if chosen == NO_PROJECT else chosen
    return around or ("" if file else last)


def frame_rate(fps: float) -> tuple[int, float]:
    """Return a frame rate as Blender keeps it: a whole number, and what to divide it by. 23.976 gives 24 and 1.001."""
    whole = max(1, round(fps) if abs(fps - round(fps)) < 1e-4 else math.ceil(fps))
    return whole, whole / fps


def same_format(project: Project, width: int, height: int, fps: float) -> bool:
    """Whether a scene has the project's picture size and frame rate."""
    return (project.width, project.height) == (width, height) and abs(project.fps - fps) < 0.005


def changed(project: Project, changes: Mapping[str, Json]) -> Result[Project]:
    """Return the project with some settings changed.

    Args:
        project: The project as it is.
        changes: New values by name. `folders` can name just some of the folders.
    """
    now = encode(project)
    assert isinstance(now, dict)
    folders = changes.get("folders", {})
    if not isinstance(folders, Mapping):
        return Err(Problem.INVALID_INPUT, 'folders looks like {"renders": "renders"}')
    unknown: Sequence[str] = [k for k in folders if k not in Folders.__slots__]
    if unknown:
        return Err(Problem.INVALID_INPUT, f"There's no folder called {unknown[0]}. They are {', '.join(Folders.__slots__)}")
    found = decode(Project, {**now, **changes, "folders": {**now["folders"], **folders}})
    return Err(Problem.INVALID_INPUT, found.message) if isinstance(found, Err) else check(found.value)
