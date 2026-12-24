"""Stands in for Blender's layout, and fails on anything that isn't real.

Blender only draws panels in a window. This records what a panel asks for and
checks each button, setting and icon against the running Blender.
"""

from __future__ import annotations

from typing import Any

import bpy

ICONS = frozenset(bpy.types.UILayout.bl_rna.functions["prop"].parameters["icon"].enum_items.keys())


class Button:
    """The settings of a drawn button. Only the button's real settings can be set."""

    def __init__(self, name: str) -> None:
        group, _, short = name.partition(".")
        object.__setattr__(self, "name", name)
        object.__setattr__(self, "kind", getattr(getattr(bpy.ops, group), short).get_rna_type())
        object.__setattr__(self, "values", {})

    def __setattr__(self, name: str, value: Any) -> None:
        prop = self.kind.properties.get(name)
        assert prop is not None, f"{self.name} has no setting called {name}"
        if prop.type == "ENUM" and prop.enum_items:
            assert value in prop.enum_items, f"{self.name}.{name} can't be {value!r}"
        self.values[name] = value


class Layout:
    """Records everything drawn, as a tree of (kind, details) items."""

    def __init__(self, kind: str = "column", **details: Any) -> None:
        self.kind, self.details, self.items = kind, details, []
        self.scale_x = self.scale_y = 1.0
        self.active = self.enabled = self.use_property_split = True

    def _child(self, kind: str, **details: Any) -> Layout:
        child = Layout(kind, **details)
        self.items.append(child)
        return child

    def _icon(self, icon: str) -> str:
        assert icon in ICONS, f"There is no icon called {icon}"
        return icon

    def row(self, align: bool = False, **more: Any) -> Layout:
        return self._child("row", align=align)

    def column(self, align: bool = False, **more: Any) -> Layout:
        return self._child("column", align=align)

    def split(self, factor: float = 0.5, align: bool = False) -> Layout:
        return self._child("split", factor=factor, align=align)

    def box(self) -> Layout:
        return self._child("box", align=False)

    def grid_flow(self, columns: int = 0, align: bool = False, **more: Any) -> Layout:
        return self._child("grid", columns=columns, align=align)

    def panel(self, name: str, default_closed: bool = False) -> tuple[Layout, Layout | None]:
        holder = self._child("panel", name=name, closed=default_closed and not OPEN_ALL[0])
        header, body = Layout("row"), Layout("column")
        holder.header, holder.body = header, body
        holder.items = [header, body]
        return header, None if default_closed and not OPEN_ALL[0] else body

    def label(self, text: str = "", icon: str = "NONE", **more: Any) -> None:
        assert isinstance(text, str)
        self.items.append(("label", {"text": text, "icon": self._icon(icon)}))

    def separator(self, **more: Any) -> None:
        self.items.append(("separator", more))

    def progress(self, factor: float = 0.0, text: str = "", **more: Any) -> None:
        assert 0.0 <= factor <= 1.0
        self.items.append(("progress", {"factor": factor, "text": text}))

    def template_icon(self, icon_value: int, scale: float = 1.0) -> None:
        assert icon_value > 0
        self.items.append(("picture", {"value": icon_value, "scale": scale}))

    def operator(self, name: str, text: str | None = None, icon: str = "NONE", depress: bool = False, emboss: bool = True) -> Button:
        button = Button(name)
        label = button.kind.name if text is None else text
        self.items.append(("operator", {"button": button, "text": label, "icon": self._icon(icon), "depress": depress, "emboss": emboss}))
        return button

    def operator_menu_enum(self, name: str, prop: str, text: str = "", icon: str = "NONE") -> Button:
        button = Button(name)
        assert button.kind.properties[prop].type == "ENUM"
        self.items.append(("menu", {"button": button, "text": text, "icon": self._icon(icon)}))
        return button

    def prop(self, data: Any, name: str, text: str | None = None, icon: str = "NONE", index: int = -1, **more: Any) -> None:
        prop = data.bl_rna.properties.get(name)
        assert prop is not None, f"{data!r} has no setting called {name}"
        value = getattr(data, name)
        if index >= 0:
            value = value[index]
        label = prop.name if text is None else text
        self.items.append(("prop", {"text": label, "value": value, "icon": self._icon(icon), "prop": prop, **more}))


# Whether folded sections are opened too, so a test can look inside every one.
OPEN_ALL = [True]
