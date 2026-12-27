"""Procedural materials as stacks of layers.

Every layer is a color and surface laid over the ones below it. Its *pattern*
says what it looks like, and its *place* says where it shows.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from enum import StrEnum

from .lights import Color
from .result import Err, Ok, Problem, Result


class Pattern(StrEnum):
    """What a layer looks like."""

    PLAIN = "plain"
    CLOUDS = "clouds"
    CELLS = "cells"
    CRACKS = "cracks"
    VEINS = "veins"
    WOOD = "wood"
    STRIPES = "stripes"
    BRICKS = "bricks"
    CHECKS = "checks"
    SCRATCHES = "scratches"
    SPECKLES = "speckles"
    WEAVE = "weave"


class Place(StrEnum):
    """Where a layer shows."""

    ALL = "all"
    PATTERN = "pattern"
    EDGES = "edges"
    CAVITIES = "cavities"
    TOP = "top"
    RIM = "rim"
    OUTER = "outer"


PATTERN_LABELS: Mapping[Pattern, str] = {p: p.value.capitalize() for p in Pattern}
PLACE_LABELS: Mapping[Place, str] = {
    Place.ALL: "Everywhere", Place.PATTERN: "In its pattern", Place.EDGES: "Worn edges",
    Place.CAVITIES: "In the cracks", Place.TOP: "On top", Place.RIM: "Around the rim", Place.OUTER: "Away from the middle",
}


@dataclass(frozen=True, slots=True)
class Dial:
    """A slider on every layer: its usual value and its range."""

    name: str
    usual: float
    low: float
    high: float
    tip: str


DIALS: tuple[Dial, ...] = (
    Dial("Amount", 1.0, 0.0, 1.0, "How strongly this layer covers the ones below"),
    Dial("Metal", 0.0, 0.0, 1.0, "How metallic it is"),
    Dial("Rough", 0.5, 0.0, 1.0, "From mirror-like to matte"),
    Dial("Scale", 5.0, 0.01, 200.0, "How small the pattern is"),
    Dial("Detail", 6.0, 0.0, 15.0, "How much fine detail the pattern has"),
    Dial("Warp", 0.0, 0.0, 10.0, "How much the pattern swirls"),
    Dial("Spread", 0.5, 0.0, 1.0, "How far it reaches"),
    Dial("Soft", 0.2, 0.0, 1.0, "How soft its border is"),
    Dial("Bump", 0.0, -1.0, 1.0, "How much it stands out, or sinks in below zero"),
    Dial("Glow", 0.0, 0.0, 100.0, "How much light it gives off"),
    Dial("Seed", 0.0, 0.0, 1000.0, "Changes the pattern without changing its look"),
)
FINISH: Mapping[str, str] = {
    "Transmission Weight": "Glass", "IOR": "Bending of light", "Coat Weight": "Clear coat",
    "Coat Roughness": "Coat roughness", "Subsurface Weight": "Skin glow", "Sheen Weight": "Fabric sheen",
    "Specular IOR Level": "Shine", "Alpha": "Solidness",
}
BUILT_IN_DIALS = frozenset(dial.name for dial in DIALS)


@dataclass(frozen=True, slots=True)
class ShaderLayer:
    """One layer. `dials` only lists sliders that differ from their usual value."""

    name: str
    pattern: Pattern
    place: Place
    color: Color
    second: Color
    dials: Mapping[str, float] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class ShaderRecipe:
    """A whole material: its layers from the bottom up, and its finish."""

    label: str
    layers: tuple[ShaderLayer, ...]
    finish: Mapping[str, float] = field(default_factory=dict)


def _hex(code: str) -> Color:
    """Turn a screen color into the linear light values Blender works in."""
    parts = [int(code[i : i + 2], 16) / 255.0 for i in (0, 2, 4)]
    r, g, b = (p / 12.92 if p <= 0.04045 else ((p + 0.055) / 1.055) ** 2.4 for p in parts)
    return (r, g, b)


def _layer(name: str, pattern: str, place: str, color: str, second: str, **dials: float) -> ShaderLayer:
    named = {key.capitalize(): float(value) for key, value in dials.items()}
    return ShaderLayer(name, Pattern(pattern), Place(place), _hex(color), _hex(second), named)


SHADERS: Mapping[str, ShaderRecipe] = {
    "gold": ShaderRecipe("Gold", (
        _layer("Gold", "clouds", "all", "FFC95C", "E8A43A", metal=1, rough=0.18, scale=3, detail=3),
        _layer("Fine scratches", "scratches", "pattern", "FFD98A", "E0A040", metal=1, rough=0.38, scale=18, spread=0.35, amount=0.5, bump=-0.03),
    )),
    "brushed_steel": ShaderRecipe("Brushed steel", (
        _layer("Steel", "scratches", "all", "C9CDD2", "8E949B", metal=1, rough=0.3, scale=30, detail=8, bump=0.03),
        _layer("Smudges", "clouds", "pattern", "B4B9BF", "9AA0A6", metal=1, rough=0.46, scale=2.5, spread=0.42, soft=0.6, amount=0.7),
    )),
    "rust": ShaderRecipe("Rusty metal", (
        _layer("Painted metal", "clouds", "all", "3E6E73", "2F5A60", metal=0.1, rough=0.42, scale=4),
        _layer("Bare edges", "clouds", "edges", "B7BCC0", "8D9296", metal=1, rough=0.34, spread=0.42, soft=0.2, scale=9, bump=-0.05),
        _layer("Rust", "clouds", "pattern", "8A3B12", "3F1C0E", rough=0.92, scale=2.6, detail=12, warp=0.6, spread=0.5, soft=0.12, bump=0.22),
    )),
    "copper": ShaderRecipe("Old copper", (
        _layer("Copper", "clouds", "all", "D9794A", "A6532F", metal=1, rough=0.3, scale=4),
        _layer("Patina", "clouds", "pattern", "5FA893", "2F7F74", rough=0.85, scale=3, detail=12, spread=0.48, soft=0.25, bump=0.1),
    )),
    "car_paint": ShaderRecipe("Car paint", (
        _layer("Paint", "plain", "all", "B00E16", "B00E16", metal=0.55, rough=0.34),
        _layer("Flakes", "speckles", "pattern", "FF7A6B", "FF4A4A", metal=1, rough=0.22, scale=120, spread=0.4, amount=0.6),
        _layer("Dark rim", "plain", "rim", "3A0206", "3A0206", metal=0.6, rough=0.3, spread=0.45, soft=0.6),
    ), {"Coat Weight": 1.0, "Coat Roughness": 0.02}),
    "plastic": ShaderRecipe("Plastic", (
        _layer("Plastic", "speckles", "all", "2F7DE1", "2A72D2", rough=0.34, scale=70, bump=0.02),
    )),
    "rubber": ShaderRecipe("Rubber", (
        _layer("Rubber", "clouds", "all", "1C1D1F", "28292C", rough=0.78, scale=12, bump=0.02),
        _layer("Dust", "clouds", "top", "8D857A", "A39A8D", rough=0.95, spread=0.4, soft=0.7, amount=0.35, scale=4),
    )),
    "glass": ShaderRecipe("Glass", (_layer("Glass", "plain", "all", "FFFFFF", "FFFFFF", rough=0.0),), {"Transmission Weight": 1.0, "IOR": 1.45}),
    "ice": ShaderRecipe("Ice", (
        _layer("Ice", "clouds", "all", "DDF3FF", "B8E2F8", rough=0.12, scale=3, bump=0.06),
        _layer("Cracks", "cracks", "pattern", "FFFFFF", "EAF8FF", rough=0.6, scale=2.4, warp=0.8, spread=0.18, soft=0.3, amount=0.75),
        _layer("Frost", "clouds", "top", "FFFFFF", "F0FAFF", rough=0.9, spread=0.35, soft=0.6, scale=8, amount=0.7),
    ), {"Transmission Weight": 0.8, "IOR": 1.31}),
    "oak": ShaderRecipe("Oak", (
        _layer("Oak", "wood", "all", "B98350", "7D4E28", rough=0.46, scale=2.4, detail=2, warp=0.7, bump=0.04),
        _layer("Grain", "scratches", "pattern", "5E3719", "6E4422", rough=0.62, scale=22, spread=0.42, soft=0.4, amount=0.5, bump=-0.05),
    ), {"Coat Weight": 0.25, "Coat Roughness": 0.25}),
    "marble": ShaderRecipe("Marble", (
        _layer("Stone", "clouds", "all", "F4F2EE", "DEDBD6", rough=0.14, scale=2),
        _layer("Veins", "veins", "pattern", "6F7178", "9A9CA2", rough=0.2, scale=1.7, detail=10, warp=1.6, spread=0.32, soft=0.5, amount=0.85),
        _layer("Gold veins", "veins", "pattern", "C79A4A", "A87C32", metal=0.8, rough=0.28, scale=1.1, detail=8, warp=2.2, spread=0.12, soft=0.2, seed=40, amount=0.8),
    ), {"Coat Weight": 0.4, "Coat Roughness": 0.05}),
    "concrete": ShaderRecipe("Concrete", (
        _layer("Concrete", "clouds", "all", "9C9A95", "807E79", rough=0.86, scale=5, detail=14, bump=0.08),
        _layer("Pits", "speckles", "pattern", "5C5A56", "4B4946", rough=0.95, scale=16, spread=0.32, bump=-0.25),
        _layer("Stains", "clouds", "pattern", "6E6B65", "5C5953", rough=0.8, scale=1.3, spread=0.42, soft=0.8, amount=0.5),
    )),
    "brick": ShaderRecipe("Brick wall", (
        _layer("Mortar", "clouds", "all", "B7AFA3", "978F84", rough=0.95, scale=14, bump=0.05),
        _layer("Bricks", "bricks", "pattern", "9C4631", "74301F", rough=0.85, scale=3.2, spread=0.5, bump=0.35),
        _layer("Soot", "clouds", "pattern", "2E2420", "3A2E28", rough=0.95, scale=1.6, spread=0.4, soft=0.8, amount=0.45),
    )),
    "stone": ShaderRecipe("Mossy stone", (
        _layer("Stone", "cells", "all", "7F7D78", "54534F", rough=0.88, scale=4, bump=0.3),
        _layer("Cracks", "cracks", "pattern", "2C2B29", "383633", rough=0.95, scale=2.2, warp=1.2, spread=0.16, soft=0.2, bump=-0.4),
        _layer("Moss", "clouds", "top", "4F6B22", "2F4715", rough=0.98, scale=7, detail=12, spread=0.52, soft=0.25, bump=0.3),
    )),
    "grass": ShaderRecipe("Grass", (
        _layer("Grass", "clouds", "all", "5E8A34", "2F5420", rough=0.95, scale=5, detail=12, bump=0.35),
        _layer("Blades", "speckles", "pattern", "8DB24A", "3C6424", rough=0.9, scale=70, spread=0.45, amount=0.6, bump=0.12),
    )),
    "water": ShaderRecipe("Sea water", (
        _layer("Deep", "clouds", "all", "0A3346", "041A2B", rough=0.10, scale=1.4, detail=6, bump=0.35),
        _layer("Ripples", "clouds", "pattern", "1B5A70", "0C3A50", rough=0.14, scale=7, detail=4, warp=0.8, spread=0.42, soft=0.6, amount=0.6, bump=0.2),
    ), {"IOR": 1.33, "Coat Weight": 0.4, "Coat Roughness": 0.05}),
    "sand": ShaderRecipe("Sand", (
        _layer("Sand", "stripes", "all", "D9B583", "C49A66", rough=0.92, scale=2.2, warp=3.0, bump=0.12),
        _layer("Grains", "speckles", "pattern", "F0D9B0", "8E6C45", rough=0.9, scale=90, spread=0.5, amount=0.6, bump=0.05),
    )),
    "snow": ShaderRecipe("Snow", (
        _layer("Snow", "clouds", "all", "FAFCFF", "E4EDFA", rough=0.72, scale=3, detail=10, bump=0.12),
        _layer("Sparkle", "speckles", "pattern", "FFFFFF", "FFFFFF", metal=0.6, rough=0.1, scale=110, spread=0.24, amount=0.8),
    ), {"Subsurface Weight": 0.25}),
    "leather": ShaderRecipe("Leather", (
        _layer("Hide", "cells", "all", "6B3A1E", "4A2511", rough=0.52, scale=26, warp=0.4, bump=0.22),
        _layer("Worn edges", "clouds", "edges", "A9693C", "8F5630", rough=0.62, spread=0.4, soft=0.5, scale=8, amount=0.8),
    )),
    "fabric": ShaderRecipe("Woven fabric", (
        _layer("Threads", "weave", "all", "3F5F9E", "24396A", rough=0.92, scale=26, bump=0.35),
    ), {"Sheen Weight": 0.6}),
    "skin": ShaderRecipe("Skin", (
        _layer("Skin", "clouds", "all", "D79A7C", "C27F62", rough=0.48, scale=5, bump=0.02),
        _layer("Pores", "cells", "pattern", "B86F55", "C98468", rough=0.56, scale=60, spread=0.35, soft=0.5, amount=0.35, bump=-0.05),
        _layer("Blush", "clouds", "pattern", "C9604E", "D07560", rough=0.44, scale=1.6, spread=0.4, soft=0.9, amount=0.35),
    ), {"Subsurface Weight": 0.3}),
    "scales": ShaderRecipe("Dragon scales", (
        _layer("Scales", "cells", "all", "1F6B52", "0B2F2A", metal=0.35, rough=0.32, scale=9, bump=0.6),
        _layer("Gold gaps", "cracks", "pattern", "C8922E", "7A5215", metal=0.9, rough=0.4, scale=9, spread=0.14, soft=0.2, amount=0.9),
        _layer("Sheen", "plain", "rim", "3BE0B0", "3BE0B0", metal=0.8, rough=0.24, spread=0.35, soft=0.7, amount=0.55),
    )),
    "lava": ShaderRecipe("Lava", (
        _layer("Crust", "clouds", "all", "1B1413", "2B1F1C", rough=0.9, scale=5, detail=12, bump=0.3),
        _layer("Molten cracks", "cracks", "pattern", "FF5A0A", "FFC23A", rough=0.4, scale=2.3, warp=1.2, spread=0.16, soft=0.42, glow=5, bump=-0.5),
    )),
    "hologram": ShaderRecipe("Hologram", (
        _layer("Lines", "stripes", "all", "0B6EA8", "03243C", rough=0.3, scale=14, glow=0.5),
        _layer("Rim light", "plain", "rim", "5FE9FF", "5FE9FF", rough=0.3, spread=0.4, soft=0.7, glow=1.6),
    ), {"Transmission Weight": 0.5}),
    "neon": ShaderRecipe("Neon glow", (
        _layer("Tube", "plain", "all", "FF2E88", "FF2E88", rough=0.3, glow=2.2),
        _layer("Hot core", "plain", "rim", "7A0F4A", "7A0F4A", rough=0.3, spread=0.5, soft=0.8, glow=1),
    )),
    "lamp": ShaderRecipe("Warm light", (
        _layer("Glow", "plain", "all", "FFD48A", "FFD48A", rough=0.4, glow=12.0),
    )),
    "beam": ShaderRecipe("Light beam", (
        _layer("Light", "plain", "all", "FFE3A8", "FFE3A8", rough=1.0, glow=7.0),
        _layer("Soft edge", "plain", "rim", "000000", "000000", rough=1.0, spread=0.62, soft=1.0),
        _layer("Fade", "plain", "outer", "000000", "000000", rough=1.0, spread=0.62, soft=1.0),
    ), {"Alpha": 0.035, "Specular IOR Level": 0.0}),
    "candy": ShaderRecipe("Candy stripe", (
        _layer("Sugar", "plain", "all", "FFF6F2", "FFF6F2", rough=0.16),
        _layer("Stripes", "stripes", "pattern", "E3142E", "C40C24", rough=0.14, scale=2.6, spread=0.5, soft=0.03),
    ), {"Coat Weight": 1.0, "Coat Roughness": 0.03}),
}


def new_layer(pattern: Pattern, place: Place, count: int) -> ShaderLayer:
    """Return a fresh layer with settings that show up well.

    Args:
        pattern: What it looks like.
        place: Where it shows.
        count: How many layers there are already; used to vary its pattern.
    """
    dials = {"Rough": 0.6, "Seed": float(count * 7)} | ({"Soft": 0.4} if place is not Place.PATTERN else {})
    return ShaderLayer(PATTERN_LABELS[pattern], pattern, place, _hex("C98A4B"), _hex("6E3F1C"), dials)


def move_layer(recipe: ShaderRecipe, index: int, by: int) -> ShaderRecipe:
    """Return the recipe with one layer moved up or down the stack."""
    layers = list(recipe.layers)
    target = min(max(index + by, 0), len(layers) - 1)
    layers.insert(target, layers.pop(index))
    return replace(recipe, layers=tuple(layers))


def without_layer(recipe: ShaderRecipe, index: int) -> Result[ShaderRecipe]:
    """Return the recipe without one layer. The last one can't be removed."""
    if len(recipe.layers) < 2:
        return Err(Problem.INVALID_INPUT, "A material needs at least one layer")
    return Ok(replace(recipe, layers=recipe.layers[:index] + recipe.layers[index + 1 :]))


def with_layer(recipe: ShaderRecipe, layer: ShaderLayer) -> ShaderRecipe:
    """Return the recipe with a layer added on top."""
    return replace(recipe, layers=(*recipe.layers, layer))


def shuffled(recipe: ShaderRecipe, seeds: tuple[float, ...]) -> ShaderRecipe:
    """Return the same material with new patterns.

    Args:
        recipe: The material.
        seeds: One new seed per layer.
    """
    layers = tuple(replace(layer, dials={**layer.dials, "Seed": seed}) for layer, seed in zip(recipe.layers, seeds, strict=True))
    return replace(recipe, layers=layers)
