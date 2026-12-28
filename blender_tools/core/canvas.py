"""Where everything goes in the window. A tool says what it shows; this decides places and sizes."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from enum import StrEnum

from .theme import Color, Sizes

# Returns how wide some words are, at a letter size.
type Measure = Callable[[str, float], float]


class Look(StrEnum):
    """How a button presents itself."""

    PLAIN = "plain"
    MAIN = "main"
    ON = "on"
    BARE = "bare"


class Voice(StrEnum):
    """How words are spoken."""

    BODY = "body"
    HEAD = "head"
    QUIET = "quiet"
    SMALL = "small"
    READ = "read"


class FieldKind(StrEnum):
    """What a setting is."""

    SWITCH = "switch"
    NUMBER = "number"
    WORDS = "words"
    CHOICE = "choice"
    COLOR = "color"


class Way(StrEnum):
    """How a group puts its parts together."""

    ROW = "row"
    COLUMN = "column"
    GRID = "grid"
    CARD = "card"
    SECTION = "section"


@dataclass(frozen=True, slots=True)
class Words:
    """Something to read. Quiet and read words run over as many lines as they need."""

    text: str
    icon: str = ""
    voice: Voice = Voice.BODY


@dataclass(frozen=True, slots=True)
class Press:
    """A button. `hit` is the number of what it does. A listed one is a line in a list, so its words start at the left."""

    hit: int
    text: str = ""
    icon: str = ""
    look: Look = Look.PLAIN
    enabled: bool = True
    menu: bool = False
    listed: bool = False


@dataclass(frozen=True, slots=True)
class Field:
    """A setting. `share` is how far along its range a number is, or -1 when it has none worth showing, and `zero` is where its zero is."""

    hit: int
    kind: FieldKind
    name: str = ""
    value: str = ""
    icon: str = ""
    share: float = -1.0
    zero: float = 0.0
    on: bool = False
    color: Color = (0.0, 0.0, 0.0, 1.0)
    enabled: bool = True


@dataclass(frozen=True, slots=True)
class Tile:
    """A picture that's a button."""

    hit: int
    picture: int
    text: str
    icon: str = ""
    on: bool = False
    enabled: bool = True


@dataclass(frozen=True, slots=True)
class Bar:
    """How far something has got."""

    share: float
    text: str = ""


@dataclass(frozen=True, slots=True)
class Gap:
    """Some air."""

    size: float = 1.0


@dataclass(frozen=True, slots=True)
class Group:
    """Parts that belong together.

    `wide` is a fixed width in units, 0 for as much as there is. A section
    has a title that folds it, and `hit` is what pressing that does.
    """

    way: Way
    items: tuple[Item, ...] = ()
    close: bool = False
    tall: float = 1.0
    wide: float = 0.0
    title: str = ""
    icon: str = ""
    hit: int = -1
    open: bool = True


type Item = Words | Press | Field | Tile | Bar | Gap | Group


@dataclass(frozen=True, slots=True)
class Surface:
    """What a card or a section stands on. Only a section has a title."""

    title: str = ""
    icon: str = ""
    hit: int = -1
    open: bool = True


@dataclass(frozen=True, slots=True)
class Lines:
    """Words that have been cut into lines."""

    lines: tuple[str, ...]
    icon: str
    voice: Voice


type Shown = Words | Press | Field | Tile | Bar | Surface | Lines


@dataclass(frozen=True, slots=True)
class Spot:
    """Something in its place: left, top, width and height, with top counted downward."""

    item: Shown
    x: float
    y: float
    w: float
    h: float


type Placed = tuple[tuple[Spot, ...], float]


def moved(spots: Sequence[Spot], x: float, y: float) -> tuple[Spot, ...]:
    """Return the spots, somewhere else."""
    return tuple(replace(s, x=s.x + x, y=s.y + y) for s in spots)


def wrapped(text: str, width: float, measure: Measure, size: float) -> tuple[str, ...]:
    """Cut words into lines that fit.

    Args:
        text: The words.
        width: How much room there is.
        measure: Measures words.
        size: Their letter size.
    """
    lines: list[str] = []
    for word in text.split():
        longer = f"{lines[-1]} {word}" if lines else word
        if lines and measure(longer, size) <= width:
            lines[-1] = longer
        else:
            lines.append(word)
    return tuple(lines) or ("",)


def fitted(text: str, width: float, measure: Measure, size: float) -> str:
    """Return words that fit in one line, ending in … when some had to go."""
    if measure(text, size) <= width:
        return text
    low, high = 0, len(text)
    while low < high:
        middle = (low + high + 1) // 2
        low, high = (middle, high) if measure(text[:middle].rstrip() + "…", size) <= width else (low, middle - 1)
    return text[:low].rstrip() + "…" if low else ""


def arrange(item: Item, width: float, sizes: Sizes, measure: Measure, tall: float = 1.0) -> Placed:
    """Put something and all its parts in place, from the left top corner down.

    Args:
        item: What to place.
        width: How wide it can be.
        sizes: The window's measures.
        measure: Measures words.
        tall: How much taller than usual its buttons are.

    Returns:
        Everything in its place, and the height it takes.
    """
    match item:
        case Words(voice=Voice.QUIET | Voice.READ):
            left = sizes.icon + sizes.gap if item.icon else 0.0
            lines = wrapped(item.text, width - left, measure, sizes.text)
            high = len(lines) * sizes.line + 4
            return (Spot(Lines(lines, item.icon, item.voice), 0, 0, width, high),), high
        case Words():
            high = sizes.control * 0.9
            return (Spot(item, 0, 0, width, high),), high
        case Press():
            high = sizes.main if tall >= 1.4 else sizes.control
            return (Spot(replace(item, look=Look.MAIN) if tall >= 1.4 and item.look is Look.PLAIN and item.text else item, 0, 0, width, high),), high
        case Field():
            return (Spot(item, 0, 0, width, sizes.control),), sizes.control
        case Tile():
            high = width + sizes.control * 0.86
            return (Spot(item, 0, 0, width, high),), high
        case Bar():
            high = sizes.control * 0.8 if item.text else 6.0
            return (Spot(item, 0, 0, width, high),), high
        case Gap():
            return (), sizes.gap * item.size
        case Group(way=Way.ROW):
            return _row(item, width, sizes, measure, tall)
        case Group(way=Way.GRID):
            return _grid(item, width, sizes, measure)
        case Group(way=Way.CARD):
            inside, high = _column(item, width - sizes.pad * 2, sizes, measure, tall)
            return (Spot(Surface(), 0, 0, width, high + sizes.pad * 2), *moved(inside, sizes.pad, sizes.pad)), high + sizes.pad * 2
        case Group(way=Way.SECTION):
            return _section(item, width, sizes, measure)
        case Group():
            return _column(item, width, sizes, measure, tall)


def _tall(group: Group, tall: float) -> float:
    return max(group.tall, tall)


def _column(group: Group, width: float, sizes: Sizes, measure: Measure, tall: float) -> Placed:
    spots: list[Spot] = []
    y, gap = 0.0, sizes.tight if group.close else sizes.gap
    for item in group.items:
        inside, high = arrange(item, width, sizes, measure, _tall(group, tall))
        if not high:
            continue
        # Air is instead of the usual gap, not on top of it.
        y += gap if y and not isinstance(item, Gap) else 0.0
        spots += moved(inside, 0, y)
        y += high
    return tuple(spots), y


def _section(group: Group, width: float, sizes: Sizes, measure: Measure) -> Placed:
    head = sizes.control + sizes.gap
    surface = Surface(group.title, group.icon, group.hit, group.open)
    if not group.open:
        return (Spot(surface, 0, 0, width, head),), head
    inside, high = _column(group, width - sizes.pad * 2, sizes, measure, 1.0)
    total = head + high + sizes.pad
    return (Spot(surface, 0, 0, width, total), *moved(inside, sizes.pad, head)), total


def _set_width(item: Item, sizes: Sizes, tall: float) -> float:
    """Return the width something always has, or 0 when it takes what it gets."""
    match item:
        case Press(text=""):
            return (sizes.main if tall >= 1.4 else sizes.control) * 1.12
        case Field(kind=FieldKind.SWITCH, name="") | Field(kind=FieldKind.COLOR, name=""):
            return sizes.control * 1.5 if item.kind is FieldKind.COLOR else sizes.control * 1.12
        case Gap():
            return sizes.gap * item.size
        case Group(way=Way.ROW):
            if item.wide:
                return item.wide * sizes.unit
            parts = [_set_width(i, sizes, _tall(item, tall)) for i in item.items]
            return sum(parts) + (sizes.tight if item.close else sizes.gap) * max(len(parts) - 1, 0) if parts and all(parts) else 0.0
        case Group():
            return item.wide * sizes.unit
        case _:
            return 0.0


def _reads(item: Item) -> bool:
    """Whether something is only words, however they're packed."""
    return isinstance(item, Words) or (isinstance(item, Group) and item.way is Way.ROW and bool(item.items) and all(_reads(i) for i in item.items))


def _only_button(item: Item) -> Press | None:
    """Return the button something is, even when it's wrapped in rows of its own."""
    while isinstance(item, Group) and item.way is Way.ROW and len(item.items) == 1:
        item = item.items[0]
    return item if isinstance(item, Press) and item.text else None


def _said(item: Item, sizes: Sizes, measure: Measure) -> float:
    """Return how much room words need."""
    if isinstance(item, Words):
        return measure(item.text, sizes.text) + (sizes.icon + sizes.gap if item.icon else 0.0) + 4
    return sum(_said(i, sizes, measure) for i in item.items) + sizes.gap if isinstance(item, Group) else 0.0


def _row(group: Group, width: float, sizes: Sizes, measure: Measure, tall: float) -> Placed:
    if not group.items:
        return (), 0.0
    # Small plain icons after a button mean it's a line in a list, with switches at its end.
    marks = any(isinstance(i, Press) and i.look is Look.BARE and not i.text for i in group.items)
    items = tuple(replace(i, listed=True) if marks and isinstance(i, Press) and i.text else i for i in group.items)
    gap, height = sizes.tight if group.close else sizes.gap, _tall(group, tall)
    widths = [_set_width(i, sizes, height) for i in items]
    room = width - gap * (len(items) - 1) - sum(widths)
    open_ends = [k for k, w in enumerate(widths) if not w]
    reading = [k for k in open_ends if _reads(items[k])]
    buttons = {k: _only_button(items[k]) for k in open_ends}
    acting = [k for k in open_ends if buttons[k]]
    if reading and acting and len(reading) + len(acting) == len(open_ends):
        # A sentence with a button at its end: the button is as wide as its words.
        for k in acting:
            button = buttons[k]
            assert button is not None
            widths[k] = min(measure(button.text, sizes.text) + (sizes.icon + sizes.gap if button.icon else 0.0) + sizes.pad * 2, room * 0.6)
            room -= widths[k]
        open_ends = reading
    elif len(reading) < len(open_ends):
        # Next to something that can stretch, words only take what they need.
        for k in reading:
            widths[k] = min(_said(items[k], sizes, measure), room * 0.5)
            room -= widths[k]
        open_ends = [k for k in open_ends if k not in reading]
    for k in open_ends:
        widths[k] = max(room, 0.0) / len(open_ends)
    placed = [arrange(i, w, sizes, measure, height) for i, w in zip(items, widths, strict=True)]
    high, x, spots = max(h for _, h in placed), 0.0, list[Spot]()
    for (inside, own), w in zip(placed, widths, strict=True):
        spots += moved(inside, x, (high - own) / 2)
        x += w + gap
    return tuple(spots), high


def _pictured(item: Item) -> bool:
    return isinstance(item, Tile) or (isinstance(item, Group) and any(_pictured(i) for i in item.items))


def columns_for(width: float, wish: float, gap: float) -> int:
    """Return how many columns of about a wished width fit next to each other."""
    return max(1, int((width + gap) / (wish + gap)))


def _grid(group: Group, width: float, sizes: Sizes, measure: Measure) -> Placed:
    if not group.items:
        return (), 0.0
    wish = sizes.tile if any(_pictured(i) for i in group.items) else sizes.tile * 1.15
    count = columns_for(width, wish, sizes.gap)
    each = (width - sizes.gap * (count - 1)) / count
    spots: list[Spot] = []
    y = 0.0
    for start in range(0, len(group.items), count):
        placed = [arrange(i, each, sizes, measure) for i in group.items[start : start + count]]
        for k, (inside, _) in enumerate(placed):
            spots += moved(inside, k * (each + sizes.gap), y)
        y += max(h for _, h in placed) + sizes.gap
    return tuple(spots), y - sizes.gap


def lay_page(items: Sequence[Item], aside: Sequence[Item], width: float, sizes: Sizes, measure: Measure) -> Placed:
    """Place a whole page: one column in a narrow window, and two in a wide one.

    What a tool is mainly for stays on the left. Its sections go wherever
    there's room, so there's less to scroll.

    Args:
        items: The page.
        aside: What always goes first on the side, such as the tutorial's step.
        width: How wide the page can be.
        sizes: The window's measures.
        measure: Measures words.
    """
    single, gap = sizes.tile * 5.3, sizes.pad * 1.3
    sections = [i for i in items if isinstance(i, Group) and i.way is Way.SECTION]
    if width < single * 1.32 or not (sections or aside):
        wide = min(width, single * 1.25)
        spots, high = _column(Group(Way.COLUMN, (*aside, *items)), wide, sizes, measure, 1.0)
        return moved(spots, (width - wide) / 2, 0), high
    each = min((width - gap) / 2, single)
    left = (width - each * 2 - gap) / 2
    main, tops = _column(Group(Way.COLUMN, tuple(i for i in items if i not in sections)), each, sizes, measure, 1.0)
    side, side_high = _column(Group(Way.COLUMN, tuple(aside)), each, sizes, measure, 1.0)
    highs, spots_all = [tops, side_high], [*moved(main, left, 0), *moved(side, left + each + gap, 0)]
    for section in sections:
        column = 0 if highs[0] < highs[1] else 1
        inside, high = arrange(section, each, sizes, measure)
        top = highs[column] + (sizes.gap * 1.5 if highs[column] else 0.0)
        spots_all += moved(inside, left + column * (each + gap), top)
        highs[column] = top + high
    return tuple(spots_all), max(highs)


def hit_of(item: Shown) -> int:
    """Return the number of what something does, or -1 when it's only there to look at."""
    return item.hit if isinstance(item, Press | Field | Tile | Surface) and getattr(item, "enabled", True) else -1


def under(spots: Sequence[Spot], x: float, y: float, sizes: Sizes) -> Spot | None:
    """Return what the mouse is on, the topmost first, or None.

    Args:
        spots: Everything, in the order it's drawn.
        x: Where the mouse is.
        y: The same, counted downward.
        sizes: The window's measures.
    """
    for spot in reversed(spots):
        if hit_of(spot.item) < 0:
            continue
        # Only the title of a section folds it.
        high = sizes.control + sizes.gap if isinstance(spot.item, Surface) else spot.h
        if spot.x <= x < spot.x + spot.w and spot.y <= y < spot.y + high:
            return spot
    return None


def rolled(scroll: float, by: float, content: float, view: float) -> float:
    """Return how far a page is scrolled after moving it, never past its ends."""
    return min(max(scroll + by, 0.0), max(content - view, 0.0))


def found_in(words: str, texts: Sequence[str]) -> int:
    """Return how well a search matches: 0 for not at all, higher for better.

    Args:
        words: What was typed.
        texts: What it can match, the most telling first.
    """
    wanted, score = words.casefold().split(), 0
    for word in wanted:
        best = 0
        for rank, text in enumerate(texts):
            plain = text.casefold()
            weight = 10 // (rank + 1)
            if plain == word:
                best = max(best, weight * 5)
            elif plain.startswith(word) or f" {word}" in plain:
                best = max(best, weight * 3)
            elif rank == 0 and word in plain and len(word) > 2:
                best = max(best, weight)
        if not best:
            return 0
        score += best
    return score
