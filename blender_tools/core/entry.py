"""Words being typed: what's there, where the cursor is, and what's selected."""

from __future__ import annotations

from dataclasses import dataclass, replace


@dataclass(frozen=True, slots=True)
class Entry:
    """A line being typed. The cursor is at `at`, and what lies between it and `held` is selected."""

    text: str
    at: int = 0
    held: int = 0


def opened(text: str) -> Entry:
    """Return a line ready to be typed over: all of it is selected.

    Args:
        text: What's there so far.
    """
    return Entry(text, len(text), 0)


def chosen(entry: Entry) -> str:
    """Return the selected part.

    Args:
        entry: The line.
    """
    return entry.text[min(entry.at, entry.held) : max(entry.at, entry.held)]


def typed(entry: Entry, words: str) -> Entry:
    """Return the line after typing something, in place of what's selected.

    Args:
        entry: The line.
        words: What's typed or pasted. Only what fits on a line is kept.
    """
    low, high = min(entry.at, entry.held), max(entry.at, entry.held)
    kept = "".join(c for c in words if c.isprintable())
    return Entry(entry.text[:low] + kept + entry.text[high:], low + len(kept), low + len(kept))


def erased(entry: Entry, by: int) -> Entry:
    """Return the line after erasing.

    Args:
        entry: The line.
        by: -1 for the letter before the cursor, 1 for the one after. A selection goes as a whole.
    """
    return typed(entry if entry.at != entry.held else replace(entry, held=_within(entry, entry.at + by)), "")


def stepped(entry: Entry, by: int, keep: bool) -> Entry:
    """Return the line with the cursor somewhere else.

    Args:
        entry: The line.
        by: How many letters to move, to the right when it's above zero.
        keep: Whether to select what's passed.
    """
    if not keep and entry.at != entry.held:
        # Leaving a selection goes to its end on that side.
        side = min(entry.at, entry.held) if by < 0 else max(entry.at, entry.held)
        return Entry(entry.text, side, side)
    at = _within(entry, entry.at + by)
    return Entry(entry.text, at, entry.held if keep else at)


def _within(entry: Entry, at: int) -> int:
    return min(max(at, 0), len(entry.text))
