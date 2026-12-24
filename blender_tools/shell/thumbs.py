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

from ..core.story import TONES, Panel
from ..core.vectors import bounds
from .common import box_points

SIZE = 256


def picture_of(objects: Sequence[Object], path: Path, turn: float = 32.0, rise: float = 12.0) -> bool:
    """Take a picture of some objects on their own, nicely lit.

    Args:
        objects: What to show.
        path: Where to save it, as a PNG.
        turn: Degrees around from the front.
        rise: Degrees up from level.

    Returns:
        Whether a picture was made.
    """
    shown = [o for o in objects if o.type in {"MESH", "CURVE", "SURFACE", "META", "FONT", "GREASEPENCIL"}]
    if not shown:
        return False
    low, high = bounds(box_points(shown))
    center, reach = (Vector(low) + Vector(high)) / 2.0, max((Vector(high) - Vector(low)).length / 2.0, 1e-4)
    scene = _studio(reach, center, turn, rise)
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


def picture_through(scene: Scene, path: Path) -> bool:
    """Take a small picture of a scene through its own camera."""
    if scene.camera is None:
        return False
    render = scene.render
    kept = (render.filepath, render.resolution_x, render.resolution_y, render.resolution_percentage, render.engine, scene.cycles.samples)
    form, media = render.image_settings.file_format, render.image_settings.media_type
    scale = SIZE / max(render.resolution_x, render.resolution_y)
    try:
        render.resolution_x, render.resolution_y = max(4, round(kept[1] * scale)), max(4, round(kept[2] * scale))
        render.resolution_percentage = 100
        _shoot(scene, path)
    finally:
        render.image_settings.media_type = media
        render.image_settings.file_format = form
        (render.filepath, render.resolution_x, render.resolution_y, render.resolution_percentage, render.engine, scene.cycles.samples) = kept
    return path.exists()


def _studio(reach: float, center: Vector, turn: float, rise: float) -> Scene:
    scene = bpy.data.scenes.new("bt_thumb")
    view = Euler((math.radians(90.0 - rise), 0.0, math.radians(turn)), "XYZ")
    camera = bpy.data.objects.new("bt_thumb_camera", bpy.data.cameras.new("bt_thumb_camera"))
    camera.data.lens = 70.0
    camera.rotation_euler = view
    camera.location = center + view.to_matrix() @ Vector((0.0, 0.0, reach * 4.0))
    camera.data.clip_end, camera.data.clip_start = reach * 40.0, reach * 0.01
    scene.collection.objects.link(camera)
    scene.camera = camera
    for angle, lift, size, power in ((-42.0, 40.0, 1.6, 95.0), (55.0, 10.0, 2.4, 30.0), (165.0, 45.0, 1.2, 110.0)):
        lamp = bpy.data.objects.new("bt_thumb_light", bpy.data.lights.new("bt_thumb_light", "AREA"))
        aim = Euler((math.radians(90.0 - lift), 0.0, math.radians(turn + angle)), "XYZ")
        lamp.rotation_euler, lamp.location = aim, center + aim.to_matrix() @ Vector((0.0, 0.0, reach * 3.0))
        lamp.data.energy, lamp.data.size = power * reach * reach, reach * size
        scene.collection.objects.link(lamp)
    scene.world = bpy.data.worlds.new("bt_thumb")
    background = next(n for n in scene.world.node_tree.nodes if n.type == "BACKGROUND")
    background.inputs["Color"].default_value = (0.055, 0.06, 0.07, 1.0)
    scene.render.resolution_x = scene.render.resolution_y = SIZE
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
