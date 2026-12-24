"""The asset library: what's in it, and how it's searched."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from .document import KIND_LABELS, Document, Kind


@dataclass(frozen=True, slots=True)
class Entry:
    """One saved thing. `picture` is empty when it has no thumbnail.

    `rig` is the kind of rig a pose is for, and empty for everything else.
    """

    path: str
    kind: Kind
    name: str
    created: str
    picture: str = ""
    rig: str = ""


def entry_for(path: str, document: Document, picture: str) -> Entry:
    """Return the library entry for a saved file."""
    data = document.data
    rig = data.get("rig", "") if document.kind is Kind.POSE and isinstance(data, Mapping) else ""
    return Entry(path, document.kind, document.name, document.created, picture, str(rig))


def search(entries: Iterable[Entry], words: str, kind: Kind | None = None) -> tuple[Entry, ...]:
    """Return the entries that match, newest first.

    Args:
        entries: Everything in the library.
        words: Words that must all appear in the name or the kind.
        kind: Only this kind, or every kind when left out.
    """
    wanted = words.lower().split()

    def fits(entry: Entry) -> bool:
        text = f"{entry.name} {KIND_LABELS[entry.kind]}".lower()
        return (kind is None or entry.kind is kind) and all(word in text for word in wanted)

    return tuple(sorted((e for e in entries if fits(e)), key=lambda e: (e.created, e.name), reverse=True))


def page_of(entries: tuple[Entry, ...], page: int, size: int) -> tuple[tuple[Entry, ...], int]:
    """Return one page of entries and how many pages there are.

    Args:
        entries: Everything that matched.
        page: Which page, from 0. Too high gives the last one.
        size: How many fit on a page.
    """
    pages = max(1, -(-len(entries) // size))
    at = min(max(page, 0), pages - 1)
    return entries[at * size : (at + 1) * size], pages


def data_folder(platform: str, environment: Mapping[str, str], home: str) -> str:
    """Return where this computer keeps an app's data, so every Blender version shares one library.

    Args:
        platform: `sys.platform`.
        environment: The environment variables.
        home: The user's home folder.
    """
    if platform == "win32":
        base = environment.get("APPDATA") or f"{home}/AppData/Roaming"
    elif platform == "darwin":
        base = f"{home}/Library/Application Support"
    else:
        base = environment.get("XDG_DATA_HOME") or f"{home}/.local/share"
    return f"{base}/blender_tools"
