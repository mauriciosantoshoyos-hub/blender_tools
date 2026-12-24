"""Texture sets: recognize what each image is for from its name."""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from enum import StrEnum

from .edit import IMAGES


class Channel(StrEnum):
    """What a texture controls."""

    COLOR = "color"
    ROUGHNESS = "roughness"
    METALLIC = "metallic"
    NORMAL = "normal"
    HEIGHT = "height"
    SHADOW = "shadow"
    OPACITY = "opacity"
    GLOW = "glow"
    GLOSS = "gloss"
    PACKED = "packed"


# Ordered: longer, clearer words are tried before short ones.
WORDS: tuple[tuple[Channel, tuple[str, ...]], ...] = (
    (Channel.PACKED, ("arm", "orm", "occlusionroughnessmetallic", "rma")),
    (Channel.SHADOW, ("ambientocclusion", "occlusion", "ao")),
    (Channel.NORMAL, ("normalgl", "normaldx", "normal", "nrm", "nor", "norm", "n")),
    (Channel.ROUGHNESS, ("roughness", "rough", "rgh", "r")),
    (Channel.GLOSS, ("glossiness", "gloss", "smoothness")),
    (Channel.METALLIC, ("metalness", "metallic", "metal", "mtl", "m")),
    (Channel.HEIGHT, ("displacement", "height", "disp", "bump", "h")),
    (Channel.OPACITY, ("opacity", "alpha", "transparency", "mask")),
    (Channel.GLOW, ("emission", "emissive", "emit", "glow")),
    (Channel.COLOR, ("basecolor", "basecolour", "albedo", "diffuse", "color", "colour", "col", "diff", "bc", "d")),
)
LINEAR = frozenset(set(Channel) - {Channel.COLOR, Channel.GLOW})


@dataclass(frozen=True, slots=True)
class TextureSet:
    """The images that make up one surface.

    `flip_green` marks normal maps made for DirectX, whose green channel runs
    the other way.
    """

    name: str
    folder: str
    images: Mapping[Channel, str]
    flip_green: bool = False


def channel_of(file_name: str) -> tuple[str, Channel | None]:
    """Return a texture's set name and what it controls.

    Args:
        file_name: For example `brick_wall_Roughness_2K.png`.
    """
    stem = re.sub(r"([a-z0-9])([A-Z][a-z])", r"\1_\2", file_name.rsplit(".", 1)[0])
    words = [w for w in re.split(r"[_\-. ]+", stem) if w]
    kept = [w for w in words if not re.fullmatch(r"\d+k|\d{3,5}(x\d{3,5})?|jpg|png|exr", w.lower())]
    for take in (3, 2, 1):
        tail = "".join(kept[-take:]).lower()
        for channel, names in WORDS:
            if len(kept) > take - 1 and tail in names:
                return "_".join(kept[:-take]) or "Texture", channel
    return "_".join(kept) or "Texture", None


def find_sets(folder: str, names: Iterable[str]) -> tuple[TextureSet, ...]:
    """Group a folder's images into texture sets.

    Args:
        folder: The folder they are in.
        names: File names, without the folder.

    Returns:
        Every set with at least one recognized image, by name.
    """
    groups: dict[str, dict[Channel, str]] = {}
    labels: dict[str, str] = {}
    for name in sorted(names):
        if "." + name.rsplit(".", 1)[-1].lower() not in IMAGES:
            continue
        label, channel = channel_of(name)
        if channel is None:
            continue
        labels.setdefault(label.lower(), label)
        images = groups.setdefault(label.lower(), {})
        # When a set has both kinds of normal map, the OpenGL one is right for Blender.
        if channel not in images or (channel is Channel.NORMAL and "gl" in name.lower()):
            images[channel] = name
    return tuple(
        TextureSet(labels[key], folder, images, "dx" in images.get(Channel.NORMAL, "").lower())
        for key, images in sorted(groups.items())
    )


BAKES: Mapping[Channel, str] = {
    Channel.COLOR: "Color", Channel.ROUGHNESS: "Roughness", Channel.METALLIC: "Metallic", Channel.NORMAL: "Normal", Channel.GLOW: "Glow",
}
SIZES: Mapping[str, int] = {"1K": 1024, "2K": 2048, "4K": 4096}


def texel_density(uv_area: float, surface_area: float, pixels: int) -> float:
    """Return how many texture pixels cover one meter.

    Args:
        uv_area: Share of the texture that is used, from 0 to 1.
        surface_area: Size of the surface in square meters.
        pixels: Width of the texture.
    """
    return (uv_area / surface_area) ** 0.5 * pixels if surface_area > 0.0 else 0.0
