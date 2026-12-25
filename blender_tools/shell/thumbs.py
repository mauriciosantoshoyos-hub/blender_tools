"""Make the pictures that everything is browsed by."""

from __future__ import annotations

import math
from collections.abc import Sequence
from pathlib import Path

import bmesh
import bpy
import numpy as np
from bpy.types import Material, Object, Scene
from mathutils import Euler, Vector

from ..core.expressions import ExpressionLibrary
from ..core.face_picture import draw_face, draw_mouth
from ..core.mouth import MouthLibrary
from ..core.story import TONES, Panel
from ..core.vectors import bounds
from .common import box_points

SIZE = 256


def picture_of(objects: Sequence[Object], path: Path, turn: float = 32.0, rise: float = 12.0, size: int = SIZE) -> bool:
    """Take a picture of some objects on their own, nicely lit.

    Args:
        objects: What to show.
        path: Where to save it, as a PNG.
        turn: Degrees around from the front.
        rise: Degrees up from level.
        size: Its width and height in pixels.

    Returns:
        Whether a picture was made.
    """
    shown = [o for o in objects if o.type in {"MESH", "CURVE", "SURFACE", "META", "FONT", "GREASEPENCIL"}]
    if not shown:
        return False
    low, high = bounds(box_points(shown))
    center, reach = (Vector(low) + Vector(high)) / 2.0, max((Vector(high) - Vector(low)).length / 2.0, 1e-4)
    scene = _studio(reach, center, turn, rise, size)
    for obj in {o.name: o for o in objects}.values():
        scene.collection.objects.link(obj)
    try:
        _shoot(scene, path)
    finally:
        for obj in objects:
            if obj.name in scene.collection.objects:
                scene.collection.objects.unlink(obj)
        _pack_up(scene)
    return path.exists()


def picture_of_material(material: Material, path: Path) -> bool:
    """Take a picture of a material on a ball."""
    mesh = bpy.data.meshes.new("bt_thumb")


    work = bmesh.new()
    bmesh.ops.create_uvsphere(work, u_segments=64, v_segments=32, radius=max(float(material.get("bt_size", 1.0)) * 0.6, 0.01))
    work.to_mesh(mesh)
    work.free()
    mesh.shade_smooth()
    mesh.materials.append(material)
    ball = bpy.data.objects.new("bt_thumb", mesh)
    bpy.context.scene.collection.objects.link(ball)
    bpy.context.view_layer.update()
    try:
        return picture_of([ball], path, 0.0, 8.0)
    finally:
        bpy.data.objects.remove(ball)
        bpy.data.meshes.remove(mesh)


def picture_through(scene: Scene, path: Path, size: int = SIZE) -> bool:
    """Take a small picture of a scene through its own camera.

    Args:
        scene: The scene.
        path: Where to save it, as a PNG.
        size: How long its longest side is, in pixels.
    """
    if scene.camera is None:
        return False
    render = scene.render
    kept = (render.filepath, render.resolution_x, render.resolution_y, render.resolution_percentage, render.engine, scene.cycles.samples)
    form, media = render.image_settings.file_format, render.image_settings.media_type
    scale = size / max(render.resolution_x, render.resolution_y)
    try:
        render.resolution_x, render.resolution_y = max(4, round(kept[1] * scale)), max(4, round(kept[2] * scale))
        render.resolution_percentage = 100
        _shoot(scene, path)
    finally:
        render.image_settings.media_type = media
        render.image_settings.file_format = form
        (render.filepath, render.resolution_x, render.resolution_y, render.resolution_percentage, render.engine, scene.cycles.samples) = kept
    return path.exists()


def _studio(reach: float, center: Vector, turn: float, rise: float, size: int) -> Scene:
    scene = bpy.data.scenes.new("bt_thumb")
    # Rendering plays the scene's own frame, so this one has to be on the same frame.
    scene.frame_start, scene.frame_end = bpy.context.scene.frame_start, bpy.context.scene.frame_end
    scene.frame_set(bpy.context.scene.frame_current)
    view = Euler((math.radians(90.0 - rise), 0.0, math.radians(turn)), "XYZ")
    camera = bpy.data.objects.new("bt_thumb_camera", bpy.data.cameras.new("bt_thumb_camera"))
    camera.data.lens = 70.0
    camera.rotation_euler = view
    camera.location = center + view.to_matrix() @ Vector((0.0, 0.0, reach * 4.0))
    camera.data.clip_end, camera.data.clip_start = reach * 40.0, reach * 0.01
    scene.collection.objects.link(camera)
    scene.camera = camera
    for angle, lift, spread, power in ((-42.0, 40.0, 1.6, 95.0), (55.0, 10.0, 2.4, 30.0), (165.0, 45.0, 1.2, 110.0)):
        lamp = bpy.data.objects.new("bt_thumb_light", bpy.data.lights.new("bt_thumb_light", "AREA"))
        aim = Euler((math.radians(90.0 - lift), 0.0, math.radians(turn + angle)), "XYZ")
        lamp.rotation_euler, lamp.location = aim, center + aim.to_matrix() @ Vector((0.0, 0.0, reach * 3.0))
        lamp.data.energy, lamp.data.size = power * reach * reach, reach * spread
        scene.collection.objects.link(lamp)
    scene.world = bpy.data.worlds.new("bt_thumb")
    background = next(n for n in scene.world.node_tree.nodes if n.type == "BACKGROUND")
    background.inputs["Color"].default_value = (0.055, 0.06, 0.07, 1.0)
    scene.render.resolution_x = scene.render.resolution_y = size
    return scene


def _shoot(scene: Scene, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    render = scene.render
    # EEVEE is quick but needs a graphics card; without a window there may be none.
    render.engine = "CYCLES" if bpy.app.background else "BLENDER_EEVEE"
    scene.cycles.samples, scene.cycles.use_denoising = 24, True
    scene.eevee.taa_render_samples = 16
    render.image_settings.media_type = "IMAGE"
    render.image_settings.file_format = "PNG"
    render.filepath = str(path)
    bpy.ops.render.render(write_still=True, scene=scene.name)


def _pack_up(scene: Scene) -> None:
    for obj in tuple(scene.collection.objects):
        data = obj.data
        bpy.data.objects.remove(obj)
        (bpy.data.cameras if isinstance(data, bpy.types.Camera) else bpy.data.lights).remove(data)
    world = scene.world
    bpy.data.scenes.remove(scene)
    bpy.data.worlds.remove(world)


def picture_of_panel(panel: Panel, path: Path, aspect: float) -> bool:
    """Draw a storyboard panel straight from its strokes, without rendering.

    Args:
        panel: The panel.
        path: Where to save it, as a PNG.
        aspect: The page's width divided by its height.
    """
    wide, tall = 384, max(16, round(384 / aspect))
    page = np.ones((tall, wide, 3), dtype=np.float32) * np.array((0.96, 0.955, 0.94), dtype=np.float32)
    for stroke in panel.strokes:
        color = np.array([c ** (1 / 2.2) for c in TONES.get(stroke.tone, TONES["ink"])[1]], dtype=np.float32)
        spots = [((x + 0.5) * wide, (y * aspect + 0.5) * tall) for x, y in stroke.points]
        if stroke.filled and len(spots) > 2:
            _fill(page, spots, color)
        else:
            _draw(page, spots, [max(w * wide, 0.6) for w in stroke.widths], color)
    path.parent.mkdir(parents=True, exist_ok=True)
    return save_picture(page, path)


def picture_of_mouths(library: MouthLibrary, path: Path) -> bool:
    """Draw up to nine shapes of a mouth library."""
    return _nine([draw_mouth(shape, SIZE // 3) for shape in library.shapes[:9]], path)


def picture_of_faces(library: ExpressionLibrary, path: Path) -> bool:
    """Draw up to nine expressions of a library."""
    return _nine([draw_face(face, SIZE // 3) for face in library.expressions[:9]], path)


def _nine(pages: Sequence[np.ndarray], path: Path) -> bool:
    side, across = SIZE // 3, 3
    whole = np.full((side * across, side * across, 3), 0.16, dtype=np.float32)
    for index, page in enumerate(pages):
        row, column = across - 1 - index // across, index % across
        spot = whole[row * side : (row + 1) * side, column * side : (column + 1) * side]
        spot[:] = page[..., :3] * page[..., 3:] + spot * (1.0 - page[..., 3:])
    path.parent.mkdir(parents=True, exist_ok=True)
    return save_picture(whole, path)


def save_picture(page: np.ndarray, path: Path) -> bool:
    """Write an array of colors, bottom row first, as a PNG."""
    tall, wide, _ = page.shape
    image = bpy.data.images.new("bt_thumb", wide, tall)
    pixels = np.ones((tall, wide, 4), dtype=np.float32)
    pixels[..., :3] = page
    image.pixels.foreach_set(pixels.ravel())
    image.filepath_raw, image.file_format = str(path), "PNG"
    image.save()
    bpy.data.images.remove(image)
    return path.exists()


def sheet(sources: Sequence[Path], path: Path) -> bool:
    """Put several pictures of the same size next to each other in one, in reading order."""
    pages = [load_picture(source) for source in sources]
    tall, wide, _ = pages[0].shape
    across = math.ceil(math.sqrt(len(pages)))
    down = math.ceil(len(pages) / across)
    whole = np.zeros((tall * down, wide * across, 3), dtype=np.float32)
    for index, page in enumerate(pages):
        # Pictures start at the bottom, but reading starts at the top.
        row, column = down - 1 - index // across, index % across
        whole[row * tall : (row + 1) * tall, column * wide : (column + 1) * wide] = page
    return save_picture(whole, path)


def load_picture(path: Path) -> np.ndarray:
    """Read a picture as an array of colors, bottom row first."""
    image = bpy.data.images.load(str(path))
    pixels = np.empty(image.size[0] * image.size[1] * 4, dtype=np.float32)
    image.pixels.foreach_get(pixels)
    page = pixels.reshape(image.size[1], image.size[0], 4)[..., :3].copy()
    bpy.data.images.remove(image)
    return page


def _draw(page: np.ndarray, spots: Sequence[tuple[float, float]], widths: Sequence[float], color: np.ndarray) -> None:
    tall, wide, _ = page.shape
    ends = list(zip(spots, spots[1:], widths, widths[1:], strict=False)) or [(spots[0], spots[0], widths[0], widths[0])]
    for (ax, ay), (bx, by), wa, wb in ends:
        reach = max(wa, wb) + 1.0
        x1, x2 = max(int(min(ax, bx) - reach), 0), min(int(max(ax, bx) + reach) + 1, wide)
        y1, y2 = max(int(min(ay, by) - reach), 0), min(int(max(ay, by) + reach) + 1, tall)
        if x1 >= x2 or y1 >= y2:
            continue
        ys, xs = np.mgrid[y1:y2, x1:x2]
        dx, dy = bx - ax, by - ay
        along = np.clip(((xs - ax) * dx + (ys - ay) * dy) / max(dx * dx + dy * dy, 1e-9), 0.0, 1.0)
        gap = np.hypot(xs - ax - along * dx, ys - ay - along * dy)
        cover = np.clip(wa + (wb - wa) * along - gap + 0.5, 0.0, 1.0)[..., None]
        page[y1:y2, x1:x2] = page[y1:y2, x1:x2] * (1.0 - cover) + color * cover


def _fill(page: np.ndarray, spots: Sequence[tuple[float, float]], color: np.ndarray) -> None:
    tall, wide, _ = page.shape
    xs = np.arange(wide)
    for y in range(max(int(min(s[1] for s in spots)), 0), min(int(max(s[1] for s in spots)) + 1, tall)):
        crossings = sorted(
            ax + (y - ay) * (bx - ax) / (by - ay)
            for (ax, ay), (bx, by) in zip(spots, [*spots[1:], spots[0]], strict=True) if (ay <= y) != (by <= y)
        )
        for left, right in zip(crossings[::2], crossings[1::2], strict=False):
            page[y, (xs >= left) & (xs <= right)] = color
