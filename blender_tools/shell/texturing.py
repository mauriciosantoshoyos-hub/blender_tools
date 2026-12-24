"""Textures: build materials from image sets, bake shaders to images, and keep images in order."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import bpy
import numpy as np
from bpy.types import Context, Image, Material, Node, NodeSocket, NodeTree, Object

from ..core.document import slug
from ..core.result import Err, Ok, Problem, Result
from ..core.textures import BAKES, LINEAR, Channel, TextureSet, find_sets, texel_density
from .common import activate, object_mode
from .materials import surface_node
from .modeling import unwrap


def sets_in(folder: Path) -> tuple[TextureSet, ...]:
    """Return the texture sets in a folder."""
    return find_sets(str(folder), (p.name for p in folder.iterdir() if p.is_file())) if folder.is_dir() else ()


def material_from_set(found: TextureSet, box: bool, scale: float) -> Material:
    """Make a material from a set of images.

    Args:
        found: The images.
        box: Wrap the images around from all sides, so no UV map is needed.
        scale: How many times the images repeat.
    """
    material = bpy.data.materials.new(found.name)
    material["bt_texture_set"] = found.name
    tree = material.node_tree
    surface = surface_node(material)
    if surface is None:
        return material
    place, mapping = tree.nodes.new("ShaderNodeTexCoord"), tree.nodes.new("ShaderNodeMapping")
    place.location, mapping.location = (-1200, 0), (-1000, 0)
    tree.links.new(place.outputs["Object" if box else "UV"], mapping.inputs["Vector"])
    mapping.inputs["Scale"].default_value = (scale,) * 3
    nodes = {}
    for row, (channel, name) in enumerate(found.images.items()):
        node = tree.nodes.new("ShaderNodeTexImage")
        node.image = bpy.data.images.load(str(Path(found.folder) / name), check_existing=True)
        node.image.colorspace_settings.name = "Non-Color" if channel in LINEAR else "sRGB"
        node.projection, node.projection_blend = ("BOX", 0.25) if box else ("FLAT", 0.0)
        node.location, node.label = (-760, 520 - row * 290), channel.value.capitalize()
        tree.links.new(mapping.outputs[0], node.inputs["Vector"])
        nodes[channel] = node.outputs["Color"]
    _wire(tree, surface, nodes, found.flip_green)
    return material


def _wire(tree: NodeTree, surface: Node, nodes: dict[Channel, NodeSocket], flip_green: bool) -> None:
    link, make = tree.links.new, tree.nodes.new
    if Channel.PACKED in nodes:
        split = make("ShaderNodeSeparateColor")
        split.location = (-440, 100)
        link(nodes[Channel.PACKED], split.inputs[0])
        nodes = {Channel.SHADOW: split.outputs[0], Channel.ROUGHNESS: split.outputs[1], Channel.METALLIC: split.outputs[2]} | nodes
    if Channel.GLOSS in nodes and Channel.ROUGHNESS not in nodes:
        flip = make("ShaderNodeInvert")
        flip.location = (-440, 260)
        link(nodes[Channel.GLOSS], flip.inputs["Color"])
        nodes = nodes | {Channel.ROUGHNESS: flip.outputs[0]}
    if Channel.COLOR in nodes:
        color = nodes[Channel.COLOR]
        if Channel.SHADOW in nodes:
            shade = make("ShaderNodeMix")
            shade.data_type, shade.blend_type, shade.location = "RGBA", "MULTIPLY", (-300, 420)
            shade.inputs[0].default_value = 0.6
            link(color, shade.inputs[6])
            link(nodes[Channel.SHADOW], shade.inputs[7])
            color = shade.outputs[2]
        link(color, surface.inputs["Base Color"])
    for channel, socket in ((Channel.ROUGHNESS, "Roughness"), (Channel.METALLIC, "Metallic"), (Channel.OPACITY, "Alpha")):
        if channel in nodes:
            link(nodes[channel], surface.inputs[socket])
    if Channel.GLOW in nodes:
        link(nodes[Channel.GLOW], surface.inputs["Emission Color"])
        surface.inputs["Emission Strength"].default_value = 1.0
    _wire_relief(tree, surface, nodes, flip_green)


def _wire_relief(tree: NodeTree, surface: Node, nodes: dict[Channel, NodeSocket], flip_green: bool) -> None:
    normal = None
    if Channel.NORMAL in nodes:
        node = tree.nodes.new("ShaderNodeNormalMap")
        node.location = (-260, -300)
        if flip_green:
            node.convention = "DIRECTX"
        tree.links.new(nodes[Channel.NORMAL], node.inputs["Color"])
        normal = node.outputs[0]
    if Channel.HEIGHT in nodes:
        bump = tree.nodes.new("ShaderNodeBump")
        bump.location = (-60, -300)
        bump.inputs["Strength"].default_value, bump.inputs["Distance"].default_value = 0.35, 0.02
        tree.links.new(nodes[Channel.HEIGHT], bump.inputs["Height"])
        if normal:
            tree.links.new(normal, bump.inputs["Normal"])
        normal = bump.outputs[0]
    if normal:
        tree.links.new(normal, surface.inputs["Normal"])


def set_of(material: Material) -> Result[TextureSet]:
    """Return the texture set a material uses, so it can be saved."""
    images: dict[Channel, str] = {}
    folder = ""
    for node in material.node_tree.nodes if material.node_tree else ():
        channel = node.label.lower() if node.type == "TEX_IMAGE" else ""
        if node.type == "TEX_IMAGE" and node.image and channel in {c.value for c in Channel}:
            path = Path(bpy.path.abspath(node.image.filepath))
            images[Channel(channel)], folder = path.name, str(path.parent)
    if not images:
        return Err(Problem.NOT_FOUND, f"{material.name} doesn't use a texture set")
    flipped = any(n.type == "NORMAL_MAP" and n.convention == "DIRECTX" for n in material.node_tree.nodes)
    return Ok(TextureSet(material.name, folder, images, flipped))


def bake_textures(context: Context, obj: Object, folder: Path, size: int, samples: int = 16) -> Result[TextureSet]:
    """Turn an object's procedural materials into images any program can use.

    Args:
        context: The current context.
        obj: The mesh. It gets a UV map if it has none.
        folder: Where to save the images.
        size: Width and height in pixels.
        samples: More gives cleaner edges and wear.
    """
    object_mode(context)
    materials = [s.material for s in obj.material_slots if s.material]
    if not materials or any(surface_node(m) is None for m in materials):
        return Err(Problem.WRONG_SELECTION, "Give the object a shader first")
    if not obj.data.uv_layers:
        unwrap(context, obj)
    folder.mkdir(parents=True, exist_ok=True)
    scene = context.scene
    kept = (scene.render.engine, scene.cycles.samples, scene.render.bake.use_selected_to_active, obj.hide_render)
    scene.render.engine, scene.cycles.samples, scene.render.bake.use_selected_to_active, obj.hide_render = "CYCLES", samples, False, False
    activate(context, obj)
    name, images = slug(obj.name), {}
    try:
        for channel, label in BAKES.items():
            image = _bake_one(materials, channel, f"{name}_{label}", size)
            if channel is Channel.GLOW and not _has_light(image):
                bpy.data.images.remove(image)
                continue
            path = folder / f"{name}_{label}.png"
            image.filepath_raw, image.file_format = str(path), "PNG"
            image.save()
            images[channel] = path.name
    finally:
        scene.render.engine, scene.cycles.samples, scene.render.bake.use_selected_to_active, obj.hide_render = kept
    return Ok(TextureSet(obj.name, str(folder), images))


def _has_light(image: Image) -> bool:
    pixels = np.empty(len(image.pixels), dtype=np.float32)
    image.pixels.foreach_get(pixels)
    return bool(pixels.reshape(-1, 4)[:, :3].max() > 0.01)


def _bake_one(materials: Sequence[Material], channel: Channel, name: str, size: int) -> Image:
    """Bake one channel by sending it out as plain light, which bakes exactly as it is."""
    image = bpy.data.images.new(name, size, size, alpha=False, float_buffer=False)
    image.colorspace_settings.name = "Non-Color" if channel in LINEAR else "sRGB"
    undo = []
    for material in {m.name: m for m in materials}.values():
        tree = material.node_tree
        target = tree.nodes.new("ShaderNodeTexImage")
        target.image = image
        tree.nodes.active = target
        if channel is Channel.NORMAL:
            undo.append((tree, [target], None, None))
            continue
        surface, end = next(n for n in tree.nodes if n.type == "BSDF_PRINCIPLED"), next(n for n in tree.nodes if n.type == "OUTPUT_MATERIAL" and n.is_active_output)
        lamp = tree.nodes.new("ShaderNodeEmission")
        socket = surface.inputs[{Channel.COLOR: "Base Color", Channel.ROUGHNESS: "Roughness", Channel.METALLIC: "Metallic", Channel.GLOW: "Emission Color"}[channel]]
        if socket.links:
            tree.links.new(socket.links[0].from_socket, lamp.inputs["Color"])
        else:
            value = socket.default_value
            lamp.inputs["Color"].default_value = tuple(value) if hasattr(value, "__len__") else (value, value, value, 1.0)
        if channel is Channel.GLOW:
            strength = surface.inputs["Emission Strength"].default_value
            lamp.inputs["Strength"].default_value = min(strength, 1.0)
        before = end.inputs["Surface"].links[0].from_socket if end.inputs["Surface"].links else None
        tree.links.new(lamp.outputs[0], end.inputs["Surface"])
        undo.append((tree, [target, lamp], before, end))
    bpy.ops.object.bake(type="NORMAL" if channel is Channel.NORMAL else "EMIT", margin=max(4, size // 128), use_clear=True)
    for tree, extra, before, end in undo:
        for node in extra:
            tree.nodes.remove(node)
        if before is not None and end is not None:
            tree.links.new(before, end.inputs["Surface"])
    return image


def image_size(image: Image) -> int:
    """Return how much memory an image takes, in bytes."""
    return image.size[0] * image.size[1] * image.channels * (4 if image.is_float else 1)


def missing(image: Image) -> bool:
    """Whether an image's file can't be found."""
    return image.source == "FILE" and bool(image.filepath) and not image.packed_file and not Path(bpy.path.abspath(image.filepath)).exists()


def scene_images() -> tuple[Image, ...]:
    """Return the images in use, the biggest first."""
    images = [i for i in bpy.data.images if i.source in {"FILE", "GENERATED", "TILED"} and i.users and i.type == "IMAGE"]
    return tuple(sorted(images, key=lambda i: (-image_size(i), i.name)))


def shrink(images: Sequence[Image], most: int) -> int:
    """Scale images down so none is wider or taller than a limit. Returns how many changed.

    The files on disk stay as they are; the smaller versions are kept inside the .blend file.
    """
    changed = 0
    for image in images:
        big = max(image.size)
        if big > most and not missing(image):
            image.scale(max(1, round(image.size[0] * most / big)), max(1, round(image.size[1] * most / big)))
            image.pack()
            changed += 1
    return changed


def find_missing(folder: Path) -> int:
    """Look for missing images in a folder and everything inside it. Returns how many were found."""
    files = {p.name.lower(): p for p in folder.rglob("*") if p.is_file()}
    found = 0
    for image in [i for i in bpy.data.images if missing(i)]:
        match = files.get(Path(bpy.path.abspath(image.filepath)).name.lower())
        if match:
            image.filepath = str(match)
            image.reload()
            found += 1
    return found


def pixels_per_meter(obj: Object, pixels: int) -> float:
    """Return how sharp a texture of this width would look on an object."""
    mesh, layer = obj.data, obj.data.uv_layers.active
    if layer is None:
        return 0.0
    mesh.calc_loop_triangles()
    uvs = np.array([tuple(u.vector) for u in layer.uv])
    corners = np.array([tuple(t.loops) for t in mesh.loop_triangles])
    a, b, c = (uvs[corners[:, i]] for i in range(3))
    used = float(np.abs((b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (c[:, 0] - a[:, 0]) * (b[:, 1] - a[:, 1])).sum() / 2.0)
    scale = obj.matrix_world.to_scale()
    surface = sum(p.area for p in mesh.polygons) * (abs(scale.x * scale.y * scale.z) ** (2.0 / 3.0))
    return texel_density(used, surface, pixels)


def start_painting(context: Context, obj: Object, size: int) -> Result[Image]:
    """Get an object ready to paint on: a UV map, a blank image, and paint mode."""
    object_mode(context)
    if not obj.data.uv_layers:
        unwrap(context, obj)
    material = obj.active_material
    if material is None:
        material = bpy.data.materials.new(f"{obj.name} paint")
        obj.data.materials.append(material)
    surface = surface_node(material)
    if surface is None:
        return Err(Problem.INVALID_INPUT, "This material can't be painted; give the object a new one")
    tree, socket = material.node_tree, surface.inputs["Base Color"]
    known = socket.links[0].from_node if socket.links else None
    if known and known.type == "TEX_IMAGE" and known.image:
        node = known
    else:
        node = tree.nodes.new("ShaderNodeTexImage")
        node.image = bpy.data.images.new(f"{obj.name} paint", size, size, alpha=False)
        node.image.generated_color = tuple(socket.default_value)
        node.image.pack()
        node.location = (surface.location.x - 320, surface.location.y)
        tree.links.new(node.outputs["Color"], socket)
    tree.nodes.active = node
    activate(context, obj)
    bpy.ops.object.mode_set(mode="TEXTURE_PAINT")
    return Ok(node.image)
