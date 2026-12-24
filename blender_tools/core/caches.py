"""Simulation caches: what state each is in and how much room it takes."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum


class CacheState(StrEnum):
    """How ready a cache is."""

    BAKED = "baked"
    STALE = "stale"
    LIVE = "live"
    MISSING = "missing"


STATE_LABELS = {
    CacheState.BAKED: "Baked", CacheState.STALE: "Out of date", CacheState.LIVE: "Not baked", CacheState.MISSING: "File missing",
}


@dataclass(frozen=True, slots=True)
class Cache:
    """One cache in the scene. `slot` finds it again on its object."""

    owner: str
    label: str
    kind: str
    slot: str
    state: CacheState
    first: int
    last: int
    size: int = 0


@dataclass(frozen=True, slots=True)
class CacheSetup:
    """What gets saved for caches: the frame range each one covers."""

    ranges: tuple[tuple[str, str, int, int], ...]


def room(size: int) -> str:
    """Return a file size as people say it, such as `1.4 GB`."""
    amount, units = float(max(size, 0)), ("B", "KB", "MB", "GB", "TB")
    unit = 0
    while amount >= 1000.0 and unit < len(units) - 1:
        amount /= 1000.0
        unit += 1
    return f"{amount:.0f} {units[unit]}" if unit == 0 or amount >= 100.0 else f"{amount:.1f} {units[unit]}"


def summary(caches: Sequence[Cache]) -> str:
    """Return one line that says how the scene's caches are doing."""
    if not caches:
        return "Nothing here needs a cache"
    waiting = sum(1 for c in caches if c.state is not CacheState.BAKED)
    total = room(sum(c.size for c in caches))
    ready = "all baked" if waiting == 0 else f"{waiting} to bake"
    return f"{len(caches)} cache{'s' if len(caches) != 1 else ''}, {ready}, {total} on disk"


def not_ready(caches: Sequence[Cache]) -> tuple[Cache, ...]:
    """Return the caches that would change or be missing in a render."""
    return tuple(c for c in caches if c.state is not CacheState.BAKED)
