"""Draws the window on the graphics card: smooth shapes, pictures, icons and words."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import blf
import gpu
import numpy as np
from gpu_extras.batch import batch_for_shader

from ..core.theme import Color

FONT = 0
DATA = Path(__file__).resolve().parents[1] / "data"

_SHAPE_VERTEX = """
void main() {
  at = local; size = extent; how = form; inside = fill; outline = edge;
  gl_Position = ModelViewProjectionMatrix * vec4(pos, 0.0, 1.0);
}
"""
# Blender's window expects light and not screen colors, or everything comes out pale.
_LIGHT = """
vec4 to_light(vec4 c) {
  vec3 low = c.rgb / 12.92, high = pow((max(c.rgb, vec3(0.0)) + vec3(0.055)) / 1.055, vec3(2.4));
  return vec4(mix(low, high, step(vec3(0.04045), c.rgb)), c.a);
}
"""
# The distance to a rounded rectangle, which gives edges that are smooth at any size.
_SHAPE_PIXEL = """
void main() {
  float r = min(how.x, min(size.x, size.y));
  vec2 q = abs(at) - size + vec2(r);
  float d = length(max(q, vec2(0.0))) + min(max(q.x, q.y), 0.0) - r;
  float soft = max(how.z, 1.0);
  float solid = clamp(0.5 - d / soft, 0.0, 1.0);
  if (how.z > 1.0) { solid = solid * solid; }
  float line = how.y > 0.0 ? clamp(d + how.y + 0.5, 0.0, 1.0) : 0.0;
  float a = inside.a * (1.0 - line * outline.a) + outline.a * line;
  vec3 c = a > 0.0 ? (inside.rgb * inside.a * (1.0 - line * outline.a) + outline.rgb * outline.a * line) / a : inside.rgb;
  result = to_light(vec4(c, a * solid));
}
"""
_PICTURE_VERTEX = """
void main() { at = local; size = extent; how = form; where = uv; tint = fill; gl_Position = ModelViewProjectionMatrix * vec4(pos, 0.0, 1.0); }
"""
_PICTURE_PIXEL = """
void main() {
  float r = min(how.x, min(size.x, size.y));
  vec2 q = abs(at) - size + vec2(r);
  float d = length(max(q, vec2(0.0))) + min(max(q.x, q.y), 0.0) - r;
  float solid = clamp(0.5 - d, 0.0, 1.0);
  vec4 c = texture(image, where);
  if (how.y > 0.5) { c = vec4(1.0, 1.0, 1.0, c.r); }
  result = to_light(vec4(c.rgb * tint.rgb, c.a * tint.a * solid));
}
"""


def _shader(vertex: str, pixel: str, picture: bool) -> Any:
    info, passed = gpu.types.GPUShaderCreateInfo(), gpu.types.GPUStageInterfaceInfo("bt_picture" if picture else "bt_shape")
    parts = [("VEC2", "at"), ("VEC2", "size"), ("VEC4", "how"), *((("VEC2", "where"), ("VEC4", "tint")) if picture else (("VEC4", "inside"), ("VEC4", "outline")))]
    for kind, name in parts:
        passed.smooth(kind, name)
    wanted = [("VEC2", "pos"), ("VEC2", "local"), ("VEC2", "extent"), ("VEC4", "form"), ("VEC4", "fill"), ("VEC2", "uv") if picture else ("VEC4", "edge")]
    for place, (kind, name) in enumerate(wanted):
        info.vertex_in(place, kind, name)
    info.push_constant("MAT4", "ModelViewProjectionMatrix")
    if picture:
        info.sampler(0, "FLOAT_2D", "image")
    info.vertex_out(passed)
    info.fragment_out(0, "VEC4", "result")
    info.vertex_source(vertex)
    info.fragment_source(_LIGHT + pixel)
    return gpu.shader.create_from_info(info)


def texture_of(pixels: np.ndarray) -> Any:
    """Return an image for the graphics card.

    Args:
        pixels: Its colors from 0 to 1, top row first, with four channels.
    """
    tall, wide = pixels.shape[:2]
    flat = np.ascontiguousarray(pixels[::-1], dtype=np.float32).ravel()
    made = gpu.types.GPUTexture((wide, tall), format="RGBA8", data=gpu.types.Buffer("FLOAT", flat.size, flat))
    return made


type _Quad = tuple[float, float, float, float, tuple[float, float, float, float], Color, Color]


class Painter:
    """A brush for one window. Shapes are collected and drawn together, and always under the icons and words of the same layer."""

    def __init__(self) -> None:
        self.shapes = _shader(_SHAPE_VERTEX, _SHAPE_PIXEL, False)
        self.pictures = _shader(_PICTURE_VERTEX, _PICTURE_PIXEL, True)
        with np.load(DATA / "icons.npz") as kept:
            sheet, self.places = kept["shapes"], {str(n): i for i, n in enumerate(kept["names"])}
        self.across = 12
        rows, size = -(-len(sheet) // self.across), sheet.shape[1]
        board = np.zeros((rows * size, self.across * size, 4), dtype=np.float32)
        for i, shape in enumerate(sheet):
            y, x = (i // self.across) * size, (i % self.across) * size
            board[y : y + size, x : x + size] = (shape.astype(np.float32) / 255.0)[..., None]
        self.rows, self.icons = rows, texture_of(board)
        self.textures: dict[object, Any] = {}
        self.high = 0.0
        self.solid = 1.0
        self.quads: list[_Quad] = []
        self.signs: list[tuple[str, float, float, float, Color]] = []
        self.later: list[Callable[[], None]] = []

    def begin(self, high: float) -> None:
        """Start drawing. `high` is the height of the window, since everything else counts from the top."""
        self.high, self.solid = high, 1.0
        self.quads, self.signs, self.later = [], [], []

    def shape(self, x: float, y: float, w: float, h: float, fill: Color, round: float = 0.0, edge: Color = (0.0, 0.0, 0.0, 0.0), line: float = 0.0, soft: float = 0.0) -> None:
        """Draw a rounded rectangle.

        Args:
            x: Its left side.
            y: Its top.
            w: How wide it is.
            h: How high it is.
            fill: Its color.
            round: How round its corners are.
            edge: The color of its outline.
            line: How thick the outline is.
            soft: How far it fades out, for shadows.
        """
        self.quads.append((x, y, w, h, (round, line, soft, 0.0), fill, edge))

    def icon(self, name: str, x: float, y: float, size: float, color: Color) -> None:
        """Draw an icon, from its left top corner."""
        if name in self.places:
            self.signs.append((name, x, y, size, color))

    def words(self, text: str, x: float, y: float, size: float, color: Color, strong: bool = False) -> None:
        """Write a line. `y` is the line it stands on."""
        solid, high = self.solid, self.high

        def write() -> None:
            blf.size(FONT, size)
            blf.color(FONT, *color[:3], color[3] * solid)
            # Blender only has one weight, so a second pass a hair to the side makes a bolder one.
            for shift in (0.0, size * 0.028) if strong else (0.0,):
                blf.position(FONT, x + shift, high - y, 0.0)
                blf.draw(FONT, text)

        self.later.append(write)

    def picture(self, key: object, version: int, load: Callable[[], np.ndarray | None], x: float, y: float, w: float, h: float, round: float) -> None:
        """Draw a picture that fills its place, keeping its shape.

        Args:
            key: What it's known by.
            version: How often it was made. It's only loaded again when that changes.
            load: Returns its pixels.
            x: Its left side.
            y: Its top.
            w: How wide it is.
            h: How high it is.
            round: How round its corners are.
        """
        self.flush()
        if key not in self.textures or self.textures[key][0] != version:
            pixels = load()
            self.textures[key] = (version, None if pixels is None else (texture_of(pixels), pixels.shape[1] / pixels.shape[0]))
        known = self.textures[key][1]
        if known is None or w <= 0 or h <= 0:
            return
        texture, wide = known
        # Only the middle is used when the picture has another shape than its place.
        cut_x, cut_y = max(0.0, (1.0 - (w / h) / wide) / 2), max(0.0, (1.0 - wide / (w / h)) / 2)
        self._textured(texture, [(x, y, w, h, (round, 0.0, 0.0, 0.0), (1.0, 1.0, 1.0, self.solid), (cut_x, cut_y, 1 - cut_x, 1 - cut_y))])

    def forget(self) -> None:
        """Let go of every picture, so they load again."""
        self.textures.clear()

    def clip(self, x: float, y: float, w: float, h: float) -> None:
        """Only draw inside a part of the window from now on."""
        self.flush()
        gpu.state.scissor_test_set(True)
        gpu.state.scissor_set(int(x), int(self.high - y - h), max(int(w), 1), max(int(h), 1))

    def open(self) -> None:
        """Draw everywhere again."""
        self.flush()
        gpu.state.scissor_test_set(False)

    def flush(self) -> None:
        """Draw what was collected: shapes, then icons, then words."""
        if self.quads:
            quads, self.quads = self.quads, []
            self._shaped(quads)
        if self.signs:
            signs, self.signs = self.signs, []
            step_x, step_y = 1.0 / self.across, 1.0 / self.rows
            placed = []
            for name, x, y, size, color in signs:
                i = self.places[name]
                left, top = (i % self.across) * step_x, 1.0 - (i // self.across) * step_y
                placed.append((x, y, size, size, (0.0, 1.0, 0.0, 0.0), (*color[:3], color[3] * self.solid), (left, top - step_y, left + step_x, top)))
            self._textured(self.icons, placed)
        later, self.later = self.later, []
        for write in later:
            write()

    def _corners(self, x: float, y: float, w: float, h: float, more: float) -> tuple[np.ndarray, np.ndarray]:
        """Two triangles for a rectangle, and where each corner is from its middle."""
        half, middle = np.array([w / 2, h / 2]), np.array([x + w / 2, self.high - y - h / 2])
        around = np.array([(-1, -1), (1, -1), (1, 1), (-1, -1), (1, 1), (-1, 1)], dtype=np.float32) * (half + more)
        return around + middle, around

    def _shaped(self, quads: list[_Quad]) -> None:
        spots, locals_ = zip(*(self._corners(x, y, w, h, form[2] + 1.0) for x, y, w, h, form, _, _ in quads), strict=True)
        faint = np.array([1.0, 1.0, 1.0, self.solid])
        batch = batch_for_shader(self.shapes, "TRIS", {
            "pos": np.concatenate(spots).astype(np.float32), "local": np.concatenate(locals_).astype(np.float32),
            "extent": np.repeat(np.array([(w / 2, h / 2) for _, _, w, h, *_ in quads], dtype=np.float32), 6, axis=0),
            "form": np.repeat(np.array([q[4] for q in quads], dtype=np.float32), 6, axis=0),
            "fill": np.repeat((np.array([q[5] for q in quads]) * faint).astype(np.float32), 6, axis=0),
            "edge": np.repeat((np.array([q[6] for q in quads]) * faint).astype(np.float32), 6, axis=0),
        })
        self._draw(self.shapes, batch)

    def _textured(self, texture: Any, quads: list[tuple[float, float, float, float, tuple[float, float, float, float], Color, Color]]) -> None:
        spots, locals_ = zip(*(self._corners(x, y, w, h, 0.0) for x, y, w, h, *_ in quads), strict=True)
        uvs = [np.array([(a, b), (c, b), (c, d), (a, b), (c, d), (a, d)], dtype=np.float32) for *_, (a, b, c, d) in quads]
        batch = batch_for_shader(self.pictures, "TRIS", {
            "pos": np.concatenate(spots).astype(np.float32), "local": np.concatenate(locals_).astype(np.float32), "uv": np.concatenate(uvs),
            "extent": np.repeat(np.array([(w / 2, h / 2) for _, _, w, h, *_ in quads], dtype=np.float32), 6, axis=0),
            "form": np.repeat(np.array([q[4] for q in quads], dtype=np.float32), 6, axis=0),
            "fill": np.repeat(np.array([q[5] for q in quads], dtype=np.float32), 6, axis=0),
        })
        self.pictures.bind()
        self.pictures.uniform_sampler("image", texture)
        self._draw(self.pictures, batch)

    def _draw(self, shader: Any, batch: Any) -> None:
        # Writing words switches this off, so it's set each time.
        gpu.state.blend_set("ALPHA")
        shader.bind()
        shader.uniform_float("ModelViewProjectionMatrix", gpu.matrix.get_projection_matrix() @ gpu.matrix.get_model_view_matrix())
        batch.draw(shader)


def width_of(text: str, size: float) -> float:
    """Return how wide some words are."""
    blf.size(FONT, size)
    return float(blf.dimensions(FONT, text)[0])


def still() -> np.ndarray:
    """Return the frame of the example film."""
    with np.load(DATA / "still.npz") as kept:
        colors = kept["pixels"].astype(np.float32) / 255.0
    return np.dstack([colors, np.ones(colors.shape[:2], dtype=np.float32)])
