"""The window: how its parts are placed, what's typed, what search finds, and what a press does."""

from __future__ import annotations

from dataclasses import replace

import bpy
import pytest

from blender_tools.core.canvas import (
    Field,
    FieldKind,
    Group,
    Press,
    Spot,
    Tile,
    Way,
    Words,
    arrange,
    columns_for,
    fitted,
    found_in,
    hit_of,
    lay_page,
    rolled,
    under,
    wrapped,
)
from blender_tools.core.entry import Entry, chosen, erased, opened, stepped, typed
from blender_tools.core.theme import DARK, LIGHT, STEPS, Color, Sizes, Taste, accent, resized, scaled
from blender_tools.core.toolbox import STAGES
from blender_tools.ui.finding import index_of, look_for
from blender_tools.ui.keys import dragged, press_deed
from blender_tools.ui.pages import compose
from blender_tools.ui.pictures import session
from blender_tools.ui.sheet import Book, Fold, Order, Setting, Sheet, plain_number, range_of, read_number
from blender_tools.ui.stand import stand, taste

SIZES = Sizes()


def ruler(text: str, size: float) -> float:
    """Every letter is half as wide as it's high."""
    return len(text) * size * 0.5


# Placing


def test_words_wrap_and_shorten() -> None:
    assert wrapped("one two three", ruler("one two", 10), ruler, 10) == ("one two", "three")
    assert wrapped("", 10, ruler, 10) == ("",)
    assert fitted("lighthouse", ruler("light…", 10), ruler, 10) == "light…"
    assert fitted("car", 100, ruler, 10) == "car"
    assert fitted("car", 1, ruler, 10) == ""


def test_a_row_shares_its_width() -> None:
    spots, high = arrange(Group(Way.ROW, (Press(0, "One"), Press(1, "Two"))), 300, SIZES, ruler)
    assert high == SIZES.control
    assert [hit_of(s.item) for s in spots] == [0, 1]
    assert spots[0].w == pytest.approx(spots[1].w)
    assert spots[1].x + spots[1].w == pytest.approx(300)


def test_pictures_go_side_by_side_as_far_as_they_fit() -> None:
    tiles = tuple(Tile(k, 1, str(k)) for k in range(5))
    narrow, _ = arrange(Group(Way.GRID, tiles), 260, SIZES, ruler)
    wide, _ = arrange(Group(Way.GRID, tiles), 900, SIZES, ruler)
    assert len({s.y for s in narrow}) > len({s.y for s in wide}) == 1
    assert columns_for(10, 116, 8) == 1


def test_a_wide_window_has_two_columns() -> None:
    parts = tuple(Group(Way.SECTION, (Words("Part"), *(Press(k, f"{k}") for k in range(4)))) for _ in range(4))
    _, tall = lay_page(parts, (), 500, SIZES, ruler)
    spots, short = lay_page(parts, (), 1300, SIZES, ruler)
    assert short < tall
    assert len({round(s.x) for s in spots if isinstance(s.item, Press)}) == 2


def test_the_mouse_finds_the_part_it_is_on() -> None:
    spots, _ = arrange(Group(Way.COLUMN, (Press(0, "One"), Words("Read"), Press(1, "Off", enabled=False))), 200, SIZES, ruler)
    first = under(spots, 10, 10, SIZES)
    assert first is not None and hit_of(first.item) == 0
    last = spots[-1]
    assert under(spots, last.x + 5, last.y + 5, SIZES) is None
    assert under(spots, 500, 10, SIZES) is None


def test_scrolling_stops_at_the_ends() -> None:
    assert rolled(0, -50, 1000, 400) == 0
    assert rolled(550, 100, 1000, 400) == 600
    assert rolled(20, 0, 300, 400) == 0


# Looks


@pytest.mark.parametrize("theme", [DARK, LIGHT])
def test_every_stage_can_be_read(theme: object) -> None:
    def light(color: Color) -> float:
        parts = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in color[:3]]
        return 0.2126 * parts[0] + 0.7152 * parts[1] + 0.0722 * parts[2]

    assert isinstance(theme, type(DARK))
    for color, least in [*((accent(stage, theme), 3.0) for stage in (*STAGES, "learn")), (theme.ink, 7.0), (theme.dim, 4.5)]:
        one, two = sorted((light(color), light(theme.back)))
        assert (two + 0.05) / (one + 0.05) >= least


def test_letters_get_bigger_in_steps() -> None:
    assert resized(Taste(), 1).size > 1.0 > resized(Taste(), -1).size
    assert resized(Taste(size=STEPS[-1]), 1).size == STEPS[-1]
    assert scaled(SIZES, 2.0).control == SIZES.control * 2


# Typing


def test_typing_replaces_what_was_there() -> None:
    line = opened("1.00")
    assert chosen(line) == "1.00"
    assert typed(typed(line, "0"), ".5").text == "0.5"


def test_moving_selecting_and_erasing() -> None:
    line = stepped(opened("gold"), 1, False)
    assert line == Entry("gold", 4, 4)
    assert chosen(stepped(line, -2, True)) == "ld"
    assert erased(line, -1).text == "gol"
    assert erased(line, 1).text == "gold"
    assert erased(Entry("gold", 1, 3), -1) == Entry("gd", 1, 1)
    assert stepped(line, -100, False).at == 0
    assert typed(Entry("", 0, 0), "a\nb").text == "ab"


# Search


def test_search_prefers_the_name_itself() -> None:
    assert found_in("walk", ("Walk", "Animation")) > found_in("walk", ("Walk forward", "Animation")) > found_in("walk", ("Sleepwalk",)) > 0
    assert found_in("walk run", ("Walk", "Animation")) == 0


@pytest.mark.parametrize(("words", "tool", "name"), [
    ("walk", "animation", "Walk"), ("copper", "shaders", "Old copper"), ("rain", "effects", "Rain"), ("unreal", "export", "Unreal"),
    ("hinge", "prop", "Hinge"), ("truck", "vehicle", "Truck"), ("cinematic", "compositing", "Cinematic"), ("storyboard", "storyboard", "Storyboard"),
])
def test_everything_can_be_found(words: str, tool: str, name: str) -> None:
    first = look_for(words, index_of())[0]
    assert (first.tool, first.text) == (tool, name)


def test_search_leaves_out_what_only_comes_close() -> None:
    assert all("onstrain" not in found.text for found in look_for("rain", index_of()))


# Settings and buttons


def test_numbers_can_be_typed_with_sums_and_units(context: bpy.types.Context) -> None:
    cube = bpy.data.objects.new("Cube", None)
    place, turn = cube.bl_rna.properties["location"], cube.bl_rna.properties["rotation_euler"]
    assert read_number(place, "20cm") == pytest.approx(0.2)
    assert read_number(place, "1/4") == pytest.approx(0.25)
    assert read_number(turn, "90°") == pytest.approx(1.5708, abs=1e-3)
    assert plain_number(turn, 1.5707963) == "90"
    assert read_number(place, "abc") is None
    assert read_number(place, "") in (None, 0.0)


def test_dragging_follows_the_range(context: bpy.types.Context) -> None:
    setting = Setting(context.scene.bt, "brightness", -1)
    low, high = range_of(setting.data, setting.name)
    shown = Spot(Field(0, FieldKind.NUMBER, share=0.5), 0, 0, 200, 30)
    assert dragged(setting, shown, low, 100) == pytest.approx((low + high) / 2)
    assert dragged(setting, shown, low, 10_000) == high
    free = replace(shown, item=Field(0, FieldKind.NUMBER))
    assert low - 1 <= dragged(setting, free, 1.0, 1) != 1.0


def test_a_sheet_records_what_a_tool_draws(context: bpy.types.Context) -> None:
    book = Book({})
    sheet = Sheet(book)
    sheet.row().operator("bt.starter", text="Car").starter = "car"
    header, body = sheet.panel("BT_more", default_closed=True)
    header.label(text="More")
    assert body is None
    sheet.prop(context.scene.bt, "brightness")
    page = sheet.done()
    assert len(page.items) == 3
    assert Order("bt.starter", {"starter": "car"}) in book.deeds
    assert Fold("BT_more", False) in book.deeds
    assert any(isinstance(deed, Setting) and deed.name == "brightness" for deed in book.deeds)


def test_pressing_folds_switches_and_runs(context: bpy.types.Context) -> None:
    press_deed(context, Fold("BT_more", False))
    assert stand().folds["BT_more"] is True
    settings = context.scene.bt
    before = settings.onion
    press_deed(context, Setting(settings, "onion", -1))
    assert settings.onion is not before
    press_deed(context, Order("bt.check"))
    words, wrong, _ = session().said
    assert words and isinstance(wrong, bool)


def test_a_tool_that_breaks_leaves_the_window_standing(context: bpy.types.Context, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    from blender_tools.ui import pages

    def broken(layout: object, context: object) -> None:
        raise RuntimeError("Broken on purpose")

    monkeypatch.setitem(pages.DRAWS, "modeling", broken)
    context.scene.bt.tool, stand().home = "modeling", False
    layers = compose(context, 900, 600)
    assert {la.name for la in layers} == {"page", "top", "rail", "foot"}
    assert "Broken on purpose" in capsys.readouterr().out
    stand().failed = ""


def test_home_shows_every_tool(context: bpy.types.Context) -> None:
    from blender_tools.core.toolbox import TOOLS

    stand().home = True
    home = next(la for la in compose(context, 940, 600) if la.name == "home")
    opens = {deed.values["tool"] for deed in home.deeds if isinstance(deed, Order) and deed.name == "bt.tool"}
    assert opens >= {name for name in TOOLS if name != "learn"}
    stand().home = False


def test_the_look_is_remembered(context: bpy.types.Context, tmp_path: object) -> None:
    stand().taste = None
    assert taste() == Taste()
    bpy.ops.bt.window_taste(change="light")
    bpy.ops.bt.window_taste(change="bigger")
    stand().taste = None
    assert taste() == Taste(light=True, size=1.1)
    stand().taste = Taste()
