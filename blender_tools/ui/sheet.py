"""Lets the tools draw themselves in our own window.

Every tool draws with Blender's layout. This takes the same requests and
keeps them as plain parts, so the window can show them in its own design and
no tool has to be written twice.
"""

from __future__ import annotations

from collections.abc import Mapping, MutableMapping
from dataclasses import dataclass, field, replace
from typing import Any

import bpy

from ..core.canvas import Bar, Field, FieldKind, Gap, Group, Item, Look, Press, Tile, Voice, Way, Words
from ..core.theme import Color

SWITCHES = frozenset({"BOOLEAN"})
NUMBERS = frozenset({"INT", "FLOAT"})


@dataclass(slots=True)
class Order:
    """What pressing a button runs. The tools set its settings after drawing it, which is how Blender works too."""

    name: str
    values: dict[str, Any] = field(default_factory=dict)
    choose: str = ""


@dataclass(frozen=True, slots=True)
class Setting:
    """A setting that a field shows and changes."""

    data: Any
    name: str
    index: int = -1


@dataclass(frozen=True, slots=True)
class Fold:
    """A section that folds."""

    name: str
    open: bool


type Deed = Order | Setting | Fold


class Settings:
    """What a drawn button gives back, to put its settings in."""

    _order: Order

    def __init__(self, order: Order) -> None:
        object.__setattr__(self, "_order", order)

    def __setattr__(self, name: str, value: Any) -> None:
        self._order.values[name] = value


class Book:
    """The deeds behind everything on a page, by number, and which sections are open."""

    def __init__(self, folds: MutableMapping[str, bool], everything: bool = False) -> None:
        self.deeds: list[Deed] = []
        self.folds, self.everything = folds, everything

    def add(self, deed: Deed) -> int:
        """Keep a deed and return its number."""
        self.deeds.append(deed)
        return len(self.deeds) - 1


class Sheet:
    """Takes the place of Blender's layout.

    It has the parts of `UILayout` that the tools use, plus `words`, which
    keeps a hint in one piece instead of cut into lines for a sidebar.
    """

    def __init__(self, book: Book, way: Way = Way.COLUMN, close: bool = False) -> None:
        self.book, self.way, self.close = book, way, close
        self.scale_x = self.scale_y = 1.0
        self.ui_units_x = self.ui_units_y = 0.0
        self.active = self.enabled = True
        self.alert = self.use_property_split = self.use_property_decorate = False
        self.alignment, self.operator_context = "EXPAND", "INVOKE_DEFAULT"
        self.parts: list[Item | Sheet] = []
        self.title, self.icon, self.fold, self.open = "", "", -1, True

    def _group(self, way: Way, close: bool = False) -> Sheet:
        made = Sheet(self.book, way, close)
        self.parts.append(made)
        return made

    def row(self, align: bool = False, **more: Any) -> Sheet:
        """Start a row."""
        return self._group(Way.ROW, align)

    def column(self, align: bool = False, **more: Any) -> Sheet:
        """Start a column."""
        return self._group(Way.COLUMN, align)

    def split(self, factor: float = 0.0, align: bool = False) -> Sheet:
        """Start a row; its parts share the width by what they need."""
        return self._group(Way.ROW, align)

    def box(self) -> Sheet:
        """Start a card."""
        return self._group(Way.CARD)

    def grid_flow(self, **more: Any) -> Sheet:
        """Start a grid. How many columns fit is up to the window."""
        return self._group(Way.GRID)

    def panel(self, name: str, default_closed: bool = False) -> tuple[Sheet, Sheet | None]:
        """Start a section that folds. Returns its title's row, and its inside when it's open."""
        made = self._group(Way.SECTION)
        made.open = self.book.everything or self.book.folds.get(name, not default_closed)
        made.fold = self.book.add(Fold(name, made.open))
        return Sheet(self.book).titling(made), made if made.open else None

    def titling(self, section: Sheet) -> Sheet:
        """Have this sheet's label become a section's title."""
        self.title_for = section
        return self

    title_for: Sheet | None = None

    def label(self, text: str = "", icon: str = "NONE", **more: Any) -> None:
        """Show some words."""
        if self.title_for:
            self.title_for.title, self.title_for.icon = text, _icon(icon)
        elif text or _icon(icon):
            self.parts.append(Words(text, _icon(icon), Voice.BODY if self.active else Voice.QUIET))

    def words(self, text: str, icon: str = "NONE", quiet: bool = True) -> None:
        """Show words that may run over several lines."""
        self.parts.append(Words(text, _icon(icon), Voice.QUIET if quiet else Voice.READ))

    def separator(self, factor: float = 1.0, **more: Any) -> None:
        """Leave some air."""
        self.parts.append(Gap(min(factor, 2.0) if more.get("type") != "LINE" else 0.6))

    def progress(self, factor: float = 0.0, text: str = "", **more: Any) -> None:
        """Show how far something has got."""
        self.parts.append(Bar(factor, text))

    def template_icon(self, icon_value: int, scale: float = 1.0) -> None:
        """Show a picture. A button right after it becomes one with it."""
        self.parts.append(Tile(-1, icon_value, ""))

    def operator(self, name: str, text: str | None = None, icon: str = "NONE", depress: bool = False, emboss: bool = True, **more: Any) -> Settings:
        """Show a button."""
        order = Order(name)
        kind, ready = _button(name)
        look = Look.ON if depress else Look.PLAIN if emboss else Look.BARE
        self.parts.append(Press(self.book.add(order), kind.name if text is None else text, _icon(icon), look, ready))
        return Settings(order)

    def operator_menu_enum(self, name: str, prop: str, text: str = "", icon: str = "NONE") -> Settings:
        """Show a button that first asks for one of its settings."""
        order = Order(name, choose=prop)
        self.parts.append(Press(self.book.add(order), text, _icon(icon), Look.PLAIN, _button(name)[1], menu=True))
        return Settings(order)

    def prop(self, data: Any, name: str, text: str | None = None, icon: str = "NONE", index: int = -1, **more: Any) -> None:
        """Show a setting."""
        prop = data.bl_rna.properties[name]
        if prop.type == "ENUM" and more.get("expand"):
            row = self.row(align=True)
            now = getattr(data, name)
            for choice in prop.enum_items:
                deed = Order("", {"to": choice.identifier, "setting": Setting(data, name)})
                row.parts.append(Press(self.book.add(deed), choice.name, "", Look.ON if choice.identifier == now else Look.PLAIN))
            return
        self.parts.append(_field(self.book.add(Setting(data, name, index)), data, prop, prop.name if text is None else text, _icon(icon), index, more))

    def done(self, enabled: bool = True, quiet: bool = False) -> Group:
        """Return everything as plain parts.

        Args:
            enabled: Whether the group this is in can be used.
            quiet: Whether it's dimmed.
        """
        usable = enabled and self.enabled
        items = [p.done(usable, quiet or not self.active) if isinstance(p, Sheet) else _able(p, usable) for p in self.parts]
        if self.way is Way.GRID:
            # Pictures stand on their own, so they don't need a card around them.
            items = [replace(i, way=Way.COLUMN) if isinstance(i, Group) and i.way is Way.CARD and _pictured(i) else i for i in items]
        whole = Group(self.way, tuple(_joined(items)), self.close, self.scale_y if self.scale_y >= 1.0 else 1.0, self.ui_units_x)
        return replace(whole, title=self.title, icon=self.icon, hit=self.fold, open=self.open)


def _pictured(item: Item) -> bool:
    return isinstance(item, Tile) or (isinstance(item, Group) and any(_pictured(i) for i in item.items))


def _joined(items: list[Item]) -> list[Item]:
    """Make a picture and the button under it into one."""
    joined: list[Item] = []
    for item in items:
        last = joined[-1] if joined else None
        named = len(joined) > 1 and isinstance(joined[-2], Tile) and joined[-2].hit < 0 and isinstance(last, Words)
        if named and isinstance(item, Group) and item.way is Way.ROW and item.items and isinstance(item.items[0], Press) and item.items[0].text:
            # A picture, its name, and then what to do with it: the picture itself does the first of those.
            tile, words, use = joined[-2], joined.pop(), item.items[0]
            assert isinstance(tile, Tile) and isinstance(words, Words)
            joined[-1] = replace(tile, hit=use.hit, text=words.text, enabled=use.enabled)
            joined.append(replace(item, items=(Words(use.text, "", Voice.SMALL), *item.items[1:])))
            continue
        if isinstance(last, Tile) and last.hit < 0 and isinstance(item, Press) and item.text:
            joined[-1] = replace(last, hit=item.hit, text=item.text, icon=item.icon, on=item.look is Look.ON, enabled=item.enabled)
        elif isinstance(last, Tile) and isinstance(item, Words):
            joined.append(replace(item, voice=Voice.SMALL))
        else:
            joined.append(item)
    return joined


def _able(item: Item, enabled: bool) -> Item:
    return item if enabled or not isinstance(item, Press | Field | Tile) else replace(item, enabled=False)


def _icon(name: str) -> str:
    return "" if name in ("NONE", "BLANK1") else name


def _button(name: str) -> tuple[Any, bool]:
    """Return what a button is, and whether it can be pressed now."""
    group, _, short = name.partition(".")
    button = getattr(getattr(bpy.ops, group), short)
    try:
        return button.get_rna_type(), bool(button.poll())
    except RuntimeError:
        return button.get_rna_type(), False


def tip_of(deed: Deed) -> str:
    """Return a sentence about what something does."""
    if isinstance(deed, Fold):
        return "Fold this away" if deed.open else "Open this"
    if isinstance(deed, Setting):
        return str(deed.data.bl_rna.properties[deed.name].description)
    if isinstance(deed.values.get("setting"), Setting):
        return tip_of(deed.values["setting"])
    kind, _ = _button(deed.name)
    maker = getattr(bpy.types, kind.identifier, None)
    tell = getattr(maker, "description", None)
    said = tell(bpy.context, _Asked(deed.values)) if callable(tell) else ""
    return str(said or kind.description)


class _Asked:
    """A button's settings, for asking what it does with them."""

    def __init__(self, values: Mapping[str, Any]) -> None:
        self.__dict__.update(values)

    def __getattr__(self, name: str) -> str:
        return ""


def _field(hit: int, data: Any, prop: Any, name: str, icon: str, index: int, more: Mapping[str, Any]) -> Item:
    value = getattr(data, prop.identifier)
    if prop.type in NUMBERS and getattr(prop, "is_array", False) and index < 0:
        return Field(hit, FieldKind.COLOR, name, color=_shown_color(value, prop.subtype))
    if index >= 0:
        value = value[index]
    if prop.type in SWITCHES:
        # Next to words this is a switch; an icon by itself or something to hold down is a button.
        if more.get("toggle") or not name:
            return Press(hit, name, icon, Look.ON if value and name else Look.PLAIN if more.get("emboss", True) else Look.BARE)
        return Field(hit, FieldKind.SWITCH, name, icon=icon, on=bool(value))
    if prop.type in NUMBERS:
        span, slider = range_of(data, prop.identifier), bool(more.get("slider"))
        return Field(hit, FieldKind.NUMBER, name, number_words(prop, float(value)), icon, _share(prop, span, float(value), slider), max(_share(prop, span, 0.0, slider), 0.0))
    if prop.type == "ENUM":
        return Field(hit, FieldKind.CHOICE, name, str(bpy.types.UILayout.enum_item_name(data, prop.identifier, value)) or str(value), icon)
    # An empty box says what belongs in it.
    return Field(hit, FieldKind.WORDS, name, str(value or more.get("placeholder") or prop.name), icon, on=bool(value))


def _shown_color(value: Any, subtype: str) -> Color:
    """Return a color the way a screen shows it; scenes keep them linear."""
    channels = [float(v) for v in value][:3]
    if subtype != "COLOR_GAMMA":
        channels = [12.92 * c if c <= 0.0031308 else 1.055 * min(c, 1.0) ** (1 / 2.4) - 0.055 for c in channels]
    r, g, b = (min(max(c, 0.0), 1.0) for c in channels)
    return (r, g, b, 1.0)


def _share(prop: Any, span: tuple[float, float], value: float, slider: bool) -> float:
    if not (slider or prop.subtype in {"FACTOR", "PERCENTAGE"}):
        return -1.0
    low, high = span
    # A range without real ends isn't worth showing.
    return min(max((value - low) / (high - low), 0.0), 1.0) if 0.0 < high - low <= 1000.0 else -1.0


def range_of(data: Any, name: str) -> tuple[float, float]:
    """Return how low and high a number usually goes.

    A node's inputs all share one description, so theirs comes from where
    the node was made, or from the kind of input.

    Args:
        data: What the setting belongs to.
        name: The setting.
    """
    prop = data.bl_rna.properties[name]
    if isinstance(data, bpy.types.NodeSocket):
        tree = getattr(data.node, "node_tree", None)
        made = next((i for i in tree.interface.items_tree if getattr(i, "identifier", "") == data.identifier), None) if tree else None
        if made is not None and hasattr(made, "min_value"):
            return float(made.min_value), float(made.max_value)
        if "Factor" in data.bl_idname:
            return 0.0, 1.0
    return float(prop.soft_min), float(prop.soft_max)


def plain_number(prop: Any, value: float) -> str:
    """Return a number the way it's typed: in the unit that's shown, without the unit."""
    if prop.type == "INT":
        return str(int(value))
    shown = value * 57.29577951308232 if _turns(prop) else value
    return f"{shown:.4f}".rstrip("0").rstrip(".")


def read_number(prop: Any, words: str) -> float | None:
    """Return a typed number, or None when it isn't one. Sums and units work too, such as 2*3 or 20cm."""
    if any(w not in {"m", "cm", "mm", "km", "in", "ft", "pi"} for w in "".join(c if c.isalpha() else " " for c in words).split()):
        # Blender would also say so, but loudly, in the terminal.
        return None
    unit = "LENGTH" if getattr(prop, "unit", "") == "LENGTH" else "NONE"
    try:
        value = bpy.utils.units.to_value("METRIC", unit, words.strip().rstrip("°%"))
    except ValueError:
        return None
    return float(value) / 57.29577951308232 if _turns(prop) else float(value)


def _turns(prop: Any) -> bool:
    return bool(prop.subtype == "ANGLE" or getattr(prop, "unit", "") == "ROTATION")


def number_words(prop: Any, value: float) -> str:
    """Return a number the way people read it, with its unit."""
    if prop.type == "INT":
        return f"{int(value)} px" if prop.subtype == "PIXEL" else f"{int(value)}{'%' if prop.subtype == 'PERCENTAGE' else ''}"
    if _turns(prop):
        return f"{value * 57.29577951308232:.1f}°"
    if getattr(prop, "unit", "") == "LENGTH":
        return f"{value:.2f} m"
    if getattr(prop, "unit", "") == "CAMERA":
        return f"{value:.0f} mm"
    if prop.subtype == "PERCENTAGE":
        return f"{value:.0f}%"
    if prop.subtype in {"TEMPERATURE", "COLOR_TEMPERATURE"}:
        return f"{value:.0f} K"
    # Whole numbers don't need zeros after them, except on a scale from 0 to 1.
    places = 4 if 0.0 < abs(value) < 0.01 else 2 if abs(value) < 100 else 1
    words = f"{value:.{places}f}"
    return words.rstrip("0").rstrip(".") if float(prop.soft_max) > 10 or places == 4 else words
