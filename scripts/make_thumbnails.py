"""Render the gallery pictures from the real presets.

Run with a Python that has Blender's module: `python scripts/make_thumbnails.py [--new] [group ...]`.
"""

from __future__ import annotations

import math
import os
import random
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

import bpy
import numpy as np
from mathutils import Euler, Vector

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from blender_tools.core.cameras import MOVES, SHOTS, CameraRig  # noqa: E402
from blender_tools.core.character import BODIES  # noqa: E402
from blender_tools.core.effects import EFFECTS  # noqa: E402
from blender_tools.core.gaits import GAITS  # noqa: E402
from blender_tools.core.lights import SETUPS  # noqa: E402
from blender_tools.core.looks import LOOKS  # noqa: E402
from blender_tools.core.prop import PROPS  # noqa: E402
from blender_tools.core.shaders import SHADERS  # noqa: E402
from blender_tools.core.shapes import STARTERS  # noqa: E402
from blender_tools.core.vectors import bounds  # noqa: E402
from blender_tools.core.vehicle import VEHICLES  # noqa: E402
from blender_tools.core.widgets import WIRES  # noqa: E402
from blender_tools.shell import effects, filming, finishing, lighting, materials, motion, rigs, shapes  # noqa: E402
from blender_tools.shell.common import Role, activate, box_points  # noqa: E402

OUT = ROOT / "blender_tools" / "thumbnails"
SIZE = 192
CLAY, ACCENT, STEEL = (0.62, 0.60, 0.57), (1.0, 0.32, 0.06), (0.10, 0.45, 0.95)


def fresh() -> bpy.types.Context:
    """Start an empty scene with quick, clean render settings."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine, scene.cycles.samples, scene.cycles.use_denoising = "CYCLES", 48, True
    scene.render.resolution_x = scene.render.resolution_y = SIZE
    scene.render.image_settings.file_format = "PNG"
    return bpy.context


def plain(name: str, color: tuple[float, float, float], glow: float = 0.0, rough: float = 0.55) -> bpy.types.Material:
    """Return a simple one-color material."""
    material = bpy.data.materials.new(name)
    surface = materials.surface_node(material)
    surface.inputs["Base Color"].default_value = (*color, 1.0)
    surface.inputs["Roughness"].default_value = rough
    surface.inputs["Emission Color"].default_value = (*color, 1.0)
    surface.inputs["Emission Strength"].default_value = glow
    return material


def paint(objects: object, color: tuple[float, float, float] = CLAY) -> None:
    """Give meshes a plain color."""
    material = plain("clay", color)
    for obj in objects:
        obj.data.materials.clear()
        obj.data.materials.append(material)


def studio(objects: object, turn: float = 32.0, rise: float = 12.0, room: float = 1.0, floor: bool = False) -> None:
    """Point a camera and three lamps at some objects."""
    bpy.context.view_layer.update()
    low, high = (Vector(p) for p in bounds(box_points(objects)))
    center, reach = (low + high) / 2.0, (high - low).length / 2.0
    scene = bpy.context.scene
    camera = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    camera.data.lens, camera.data.clip_end = 80.0, reach * 100.0
    camera.rotation_euler = (math.radians(90.0 - rise), 0.0, math.radians(turn))
    camera.location = center + camera.rotation_euler.to_matrix() @ Vector((0.0, 0.0, reach * 4.3 * room))
    scene.collection.objects.link(camera)
    scene.camera = camera
    for angle, lift, size, power in ((-42.0, 42.0, 1.4, 75.0), (60.0, 8.0, 2.2, 22.0), (168.0, 45.0, 1.2, 120.0)):
        lamp = bpy.data.objects.new("lamp", bpy.data.lights.new("lamp", "AREA"))
        lamp.rotation_euler = Euler((math.radians(90.0 - lift), 0.0, math.radians(turn + angle)))
        lamp.location = center + lamp.rotation_euler.to_matrix() @ Vector((0.0, 0.0, reach * 3.0))
        lamp.data.energy, lamp.data.size = power * reach * reach, reach * size
        scene.collection.objects.link(lamp)
    backdrop((0.050, 0.056, 0.068))
    if floor:
        add_floor(low.z, reach)


def backdrop(color: tuple[float, float, float]) -> None:
    """Set a flat background color."""
    world = bpy.data.worlds.new("w")
    next(n for n in world.node_tree.nodes if n.type == "BACKGROUND").inputs["Color"].default_value = (*color, 1.0)
    bpy.context.scene.world = world


def add_floor(height: float, reach: float) -> None:
    """Add a floor that melts into the background."""
    mesh = bpy.data.meshes.new("floor")
    s = reach * 30.0
    mesh.from_pydata([(-s, -s, height), (s, -s, height), (s, s, height), (-s, s, height)], (), [(0, 1, 2, 3)])
    mesh.materials.append(plain("floor", (0.12, 0.125, 0.14), rough=0.8))
    bpy.context.scene.collection.objects.link(bpy.data.objects.new("floor", mesh))


def outline(rig: bpy.types.Object, thick: float) -> None:
    """Turn a rig's controls into glowing lines a renderer can see."""
    tones = {"THEME04": STEEL, "THEME01": (1.0, 0.10, 0.12), "THEME09": (1.0, 0.72, 0.05)}
    for bone in rig.pose.bones:
        if bone.custom_shape is None or not any(c.is_visible for c in bone.bone.collections):
            continue
        shape = next(k for k in WIRES if bone.custom_shape.name.startswith(f"BT_{k.value}"))
        points, edges = WIRES[shape]
        curve = bpy.data.curves.new("line", "CURVE")
        curve.dimensions, curve.bevel_depth, curve.bevel_resolution = "3D", thick, 1
        size = bone.bone.length * bone.custom_shape_scale_xyz[0]
        place = rig.matrix_world @ bone.matrix
        for a, b in edges:
            line = curve.splines.new("POLY")
            line.points.add(1)
            for target, index in zip(line.points, (a, b), strict=True):
                target.co = (*(place @ (Vector(points[index]) * size)), 1.0)
        curve.materials.append(plain("line", tones.get(bone.bone.color.palette, STEEL), 1.6))
        bpy.context.scene.collection.objects.link(bpy.data.objects.new("line", curve))


def shoot(group: str, key: str) -> None:
    """Render and save a picture with softly rounded corners."""
    scene, path = bpy.context.scene, OUT / group / f"{key}.png"
    path.parent.mkdir(parents=True, exist_ok=True)
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)
    image = bpy.data.images.load(str(path))
    wide, tall = image.size
    pixels = np.empty(wide * tall * 4, dtype=np.float32)
    image.pixels.foreach_get(pixels)
    pixels = pixels.reshape(tall, wide, 4)
    radius = wide * 0.09
    ys, xs = np.mgrid[0:tall, 0:wide] + 0.5
    dx = np.maximum(np.maximum(radius - xs, xs - (wide - radius)), 0.0)
    dy = np.maximum(np.maximum(radius - ys, ys - (tall - radius)), 0.0)
    pixels[..., 3] = np.clip(radius - np.hypot(dx, dy) + 0.5, 0.0, 1.0)
    image.pixels.foreach_set(pixels.ravel())
    image.alpha_mode = "STRAIGHT"
    image.file_format = "PNG"
    image.save(filepath=str(path))


def wanted(group: str, key: str) -> bool:
    """Whether to make a picture. With --new, only the ones that aren't there yet."""
    return "--new" not in sys.argv or not (OUT / group / f"{key}.png").exists()


def starters() -> None:
    """Starter models."""
    for key in STARTERS:
        if not wanted("starters", key):
            continue
        # The lighthouse's beams reach so far that there'd be nothing else to see.
        made = tuple(o for o in shapes.add_starter(fresh(), key) if o.name != "Beam")
        for beam in [o for o in bpy.data.objects if o.name == "Beam"]:
            bpy.data.objects.remove(beam)
        paint(made)
        studio(made, 34.0, 14.0)
        shoot("starters", key)


def rigged(role: Role, style: str, starter: str, height: float = 0.0) -> tuple[bpy.types.Object, tuple[bpy.types.Object, ...]]:
    """Make a starter model and rig it."""
    context = bpy.context
    made = shapes.add_starter(context, starter, height)
    plan = rigs.plan_for(role, style, made)
    rigs.show_markers(context, role, plan.value, made)
    return rigs.build_from_markers(context, {"fingers": False}).value, made


def characters() -> None:
    """Character rigs, with their controls showing."""
    for key in BODIES:
        fresh()
        rig, made = rigged(Role.CHARACTER, key, key, 1.8)
        paint(made, (0.30, 0.31, 0.34))
        studio(made, 28.0, 8.0, 0.92)
        outline(rig, 0.009 if key != "quadruped" else 0.013)
        shoot("characters", key)


def vehicle_model(key: str) -> tuple[bpy.types.Object, ...]:
    """A simple model of each vehicle, for its picture."""
    if key == "car":
        return shapes.add_starter(bpy.context, "car")
    make = bpy.ops.mesh
    made = []

    def box(low: tuple[float, float, float], high: tuple[float, float, float], name: str) -> None:
        make.primitive_cube_add(size=1.0, location=[(a + b) / 2 for a, b in zip(low, high, strict=True)])
        obj = bpy.context.object
        obj.scale = [b - a for a, b in zip(low, high, strict=True)]
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        bevel = obj.modifiers.new("b", "BEVEL")
        bevel.width, bevel.segments, obj.name = 0.06, 3, name
        made.append(obj)

    def wheel(x: float, y: float, r: float, w: float, name: str) -> None:
        make.primitive_cylinder_add(radius=r, depth=w, location=(x, y, r), rotation=(0, math.pi / 2, 0), vertices=40)
        bpy.ops.object.transform_apply(rotation=True)
        bpy.context.object.name = name
        made.append(bpy.context.object)

    if key == "truck":
        box((-1.1, -3.4, 0.6), (1.1, -1.7, 2.6), "Cab")
        box((-1.2, -1.5, 0.9), (1.2, 3.5, 3.0), "Cargo")
        for y in (-2.6, 1.9, 2.9):
            for x in (-1.0, 1.0):
                wheel(x, y, 0.45, 0.3, f"Wheel {x} {y}")
    elif key == "motorcycle":
        wheel(0, -0.75, 0.33, 0.12, "Wheel F")
        wheel(0, 0.75, 0.33, 0.16, "Wheel R")
        box((-0.16, -0.35, 0.4), (0.16, 0.45, 0.8), "Body")
        box((-0.14, 0.0, 0.8), (0.14, 0.85, 0.92), "Seat")
        box((-0.36, -0.55, 1.0), (0.36, -0.45, 1.08), "Handlebar")
        box((-0.05, -0.62, 0.4), (0.05, -0.5, 1.02), "Fork")
    else:
        box((-0.35, -2.6, 0.8), (0.35, 2.4, 1.6), "Hull")
        box((-3.4, -0.7, 1.15), (3.4, 0.35, 1.27), "Wing")
        box((-1.1, 2.0, 1.4), (1.1, 2.5, 1.48), "Tail")
        box((-0.05, 1.9, 1.5), (0.05, 2.5, 2.4), "Fin")
        box((-0.75, -2.75, 1.12), (0.75, -2.7, 1.28), "Propeller")
        for x, y in ((0, -1.6), (-0.9, 0.1), (0.9, 0.1)):
            wheel(x, y, 0.22, 0.14, f"Wheel {x}")
    return tuple(made)


def vehicles() -> None:
    """Vehicle rigs."""
    for key in VEHICLES:
        context = fresh()
        made = vehicle_model(key)
        plan = rigs.plan_for(Role.VEHICLE, key, made)
        rigs.show_markers(context, Role.VEHICLE, plan.value, made)
        rig = rigs.build_from_markers(context, {}).value
        paint(made, (0.30, 0.31, 0.34))
        studio(made, 38.0, 16.0, 0.98)
        outline(rig, max(max(o.dimensions) for o in made) * 0.006)
        shoot("vehicles", key)


def block(name: str, low: tuple[float, float, float], high: tuple[float, float, float], bevel: float = 0.02) -> bpy.types.Object:
    """Add a rounded block."""
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=[(a + b) / 2 for a, b in zip(low, high, strict=True)])
    obj = bpy.context.object
    obj.scale, obj.name = [b - a for a, b in zip(low, high, strict=True)], name
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    rounded = obj.modifiers.new("b", "BEVEL")
    rounded.width, rounded.segments = bevel, 3
    return obj


def rod(name: str, low: float, high: float, radius: float) -> bpy.types.Object:
    """Add an upright cylinder."""
    bpy.ops.mesh.primitive_cylinder_add(radius=radius, depth=high - low, location=(0, 0, (low + high) / 2), vertices=40)
    obj = bpy.context.object
    obj.name = name
    obj.data.shade_smooth()
    obj.data.set_sharp_from_angle(angle=0.7)
    return obj


def prop_model(key: str) -> tuple[tuple[bpy.types.Object, ...], str, tuple[float, float, float], tuple[float, float, float]]:
    """A model that explains a prop type, with the control to move and how far."""
    still = (0.0, 0.0, 0.0)
    if key == "hinge":
        return (block("Door", (-0.45, -0.04, 0.0), (0.45, 0.04, 1.9)),), "hinge", still, (0.0, -48.0, 0.0)
    if key == "slider":
        frame = [block("Frame top", (-0.5, -0.4, 0.62), (0.5, 0.45, 0.7)), block("Frame base", (-0.5, -0.4, 0.0), (0.5, 0.45, 0.08)),
                 block("Frame left", (-0.5, -0.4, 0.05), (-0.42, 0.45, 0.65)), block("Frame right", (0.42, -0.4, 0.05), (0.5, 0.45, 0.65))]
        return (block("Drawer", (-0.4, -0.42, 0.12), (0.4, 0.4, 0.58)), *frame), "slider", (0.0, 0.42, 0.0), still
    if key == "chain":
        return (rod("Rope", 0.0, 2.0, 0.055),), "", still, still
    if key == "piston":
        return (rod("Cylinder", 0.0, 0.9, 0.2), rod("Rod", 0.75, 1.6, 0.09)), "", still, still
    if key == "parts":
        return tuple(block(f"Block {i}", (x, 0.0, z), (x + 0.42, 0.42, z + 0.42), 0.04) for i, (x, z) in enumerate(((-0.7, 0.0), (0.05, 0.0), (-0.32, 0.6)))), "", still, still
    if key == "bouncy":
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.5, location=(0, 0, 0.5), segments=64, ring_count=32)
        bpy.context.object.data.shade_smooth()
        return (bpy.context.object,), "squash", (0.0, -0.42, 0.0), still
    return shapes.add_starter(bpy.context, "gear" if key == "spinner" else "crate"), "", still, still


def props() -> None:
    """Prop rigs, each caught in the middle of what it does."""
    for key in PROPS:
        context = fresh()
        made, control, move, turn = prop_model(key)
        plan = rigs.plan_for(Role.PROP, key, made)
        rigs.show_markers(context, Role.PROP, plan.value, made)
        rig = rigs.build_from_markers(context, {"count": 7}).value
        paint(made, (0.36, 0.37, 0.40))
        size = max(max(o.dimensions) for o in made)
        studio(made, 34.0, 18.0, 1.12)
        if key == "chain":
            for index in range(1, 8):
                rig.pose.bones[f"link_{index}"].rotation_quaternion = Euler((0.0, 0.0, 0.42 * math.sin(index * 1.1))).to_quaternion()
        elif control:
            bone = rig.pose.bones[control]
            bone.rotation_mode = "XYZ"
            bone.location, bone.rotation_euler = move, [math.radians(a) for a in turn]
        context.view_layer.update()
        outline(rig, size * 0.008)
        shoot("props", key)


def shader_balls() -> None:
    """Materials on a ball, or on a block for things that come in blocks."""
    for key, recipe in SHADERS.items():
        # A beam of light only shows in the dark, so its picture comes from the film.
        if key == "beam" or not wanted("shaders", key):
            continue
        fresh()
        if key in ("brick", "oak", "concrete", "stone"):
            bpy.ops.mesh.primitive_cube_add(size=1.25)
            obj = bpy.context.object
            bevel = obj.modifiers.new("b", "BEVEL")
            bevel.width, bevel.segments = 0.06, 4
            obj.data.shade_smooth()
        else:
            bpy.ops.mesh.primitive_uv_sphere_add(radius=0.8, segments=96, ring_count=48)
            obj = bpy.context.object
            obj.data.shade_smooth()
        materials.give_material((obj,), recipe)
        studio((obj,), 30.0, 16.0, 0.72 if len(obj.modifiers) == 0 else 0.84)
        shoot("shaders", key)


def hero(context: bpy.types.Context) -> tuple[bpy.types.Object, bpy.types.Object]:
    """The mannequin in a relaxed stance."""
    rig, made = rigged(Role.CHARACTER, "human", "human", 1.8)
    motion.add_motion(context, rig, "idle", False, 1.0)
    context.scene.frame_set(1)
    paint(made, (0.34, 0.33, 0.31))
    return rig, made[0]


def light_setups() -> None:
    """The mannequin's head and shoulders under every light setup."""
    for key, setup in SETUPS.items():
        context = fresh()
        rig, _ = hero(context)
        add_floor(0.0, 1.0)
        activate(context, rig)
        lighting.add_setup(context, setup)
        activate(context, rig)
        filming.add_camera(context, CameraRig(SHOTS["portrait"], MOVES["still"], 10))
        shoot("lights", key)


def shots() -> None:
    """The mannequin through every camera shot."""
    for key, shot in SHOTS.items():
        context = fresh()
        rig, _ = hero(context)
        add_floor(0.0, 1.0)
        activate(context, rig)
        lighting.add_setup(context, SETUPS["studio"])
        activate(context, rig)
        filming.add_camera(context, CameraRig(shot, MOVES["still"], 10))
        shoot("cameras", key)


def motions() -> None:
    """A telling frame of every ready-made motion."""
    for key, (share, turn) in {"walk": (0.0, 62.0), "run": (0.94, 62.0), "sneak": (0.02, 58.0), "strut": (0.0, 48.0), "idle": (0.0, 28.0)}.items():
        context = fresh()
        rig, made = rigged(Role.CHARACTER, "human", "human", 1.8)
        motion.add_motion(context, rig, key, False, 1.0)
        context.scene.frame_set(1 + round(GAITS[key].frames * share))
        paint(made)
        studio(made, turn, 6.0, 1.0, floor=True)
        shoot("motions", key)


def looks() -> None:
    """One colorful scene with every look."""
    for key, look in LOOKS.items():
        context = fresh()
        for index, (starter, shader, x) in enumerate((("barrel", "copper", -0.62), ("crate", "oak", 0.35))):
            made = shapes.add_starter(context, starter)
            for obj in made:
                obj.location.x += x
                obj.location.y += 0.3 * index
            materials.give_material(made, SHADERS[shader])
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.2, location=(-0.1, -0.62, 0.2), segments=48, ring_count=24)
        bpy.context.object.data.shade_smooth()
        ball = bpy.context.object
        ball.data.materials.append(plain("hot", (1.0, 0.30, 0.08), 5.0))
        activate(context, ball, [o for o in context.scene.objects if o.type == "MESH"])
        lighting.add_setup(context, SETUPS["sunset"])
        add_floor(0.0, 1.0)
        camera = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
        camera.location, camera.rotation_euler = (1.7, -4.2, 1.35), (math.radians(80), 0.0, math.radians(22))
        camera.data.lens = 58.0
        context.scene.collection.objects.link(camera)
        context.scene.camera = camera
        finishing.apply_look(context.scene, look)
        shoot("looks", key)


def fumes(name: str, color: tuple[float, float, float], heat: float, low: float, high: float, wide: float) -> bpy.types.Object:
    """A plume drawn with a noisy volume, standing in for a simulated one."""
    bpy.ops.mesh.primitive_uv_sphere_add(radius=1.0, segments=32, ring_count=16, location=(0, 0, (low + high) / 2))
    obj = bpy.context.object
    obj.scale = (wide, wide, (high - low) / 2)
    material = bpy.data.materials.new(name)
    tree = material.node_tree
    tree.nodes.clear()
    end, volume = tree.nodes.new("ShaderNodeOutputMaterial"), tree.nodes.new("ShaderNodeVolumePrincipled")
    place, noise, away, shape = (tree.nodes.new(f"ShaderNode{n}") for n in ("TexCoord", "TexNoise", "VectorMath", "Math"))
    ramp = tree.nodes.new("ShaderNodeMapRange")
    away.operation, shape.operation = "LENGTH", "SUBTRACT"
    noise.inputs["Scale"].default_value, noise.inputs["Detail"].default_value, noise.inputs["Distortion"].default_value = 2.2, 9.0, 1.1
    tree.links.new(place.outputs["Object"], noise.inputs["Vector"])
    tree.links.new(place.outputs["Object"], away.inputs[0])
    tree.links.new(noise.outputs[0], shape.inputs[0])
    half = tree.nodes.new("ShaderNodeMath")
    half.operation = "MULTIPLY"
    half.inputs[1].default_value = 0.62
    tree.links.new(away.outputs["Value"], half.inputs[0])
    tree.links.new(half.outputs[0], shape.inputs[1])
    ramp.inputs["From Min"].default_value, ramp.inputs["From Max"].default_value, ramp.inputs["To Max"].default_value = 0.08, 0.36, 14.0
    tree.links.new(shape.outputs[0], ramp.inputs["Value"])
    tree.links.new(ramp.outputs[0], volume.inputs["Density"])
    volume.inputs["Color"].default_value = (*((0.25, 0.23, 0.22) if heat else color), 1.0)
    if heat:
        fire = tree.nodes.new("ShaderNodeMapRange")
        fire.inputs["From Min"].default_value, fire.inputs["From Max"].default_value, fire.inputs["To Max"].default_value = 0.14, 0.42, heat
        tree.links.new(shape.outputs[0], fire.inputs["Value"])
        tree.links.new(fire.outputs[0], volume.inputs["Emission Strength"])
        tint = tree.nodes.new("ShaderNodeValToRGB")
        tint.color_ramp.elements[0].position, tint.color_ramp.elements[1].position = 0.16, 0.46
        tint.color_ramp.elements[0].color, tint.color_ramp.elements[1].color = (*color, 1.0), (1.0, 0.62, 0.14, 1.0)
        tree.links.new(shape.outputs[0], tint.inputs[0])
        tree.links.new(tint.outputs[0], volume.inputs["Emission Color"])
    tree.links.new(volume.outputs[0], end.inputs["Volume"])
    obj.data.materials.append(material)
    return obj


def specks(count: int, place: Callable[[random.Random], Vector], size: float, material: bpy.types.Material, stretch: tuple[float, float, float] = (1, 1, 1)) -> list[bpy.types.Object]:
    """Scatter little shapes."""
    chance, made = random.Random(4), []
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=1.0)
    first = bpy.context.object
    first.data.materials.append(material)
    for _ in range(count):
        copy = bpy.data.objects.new("speck", first.data)
        copy.location = place(chance)
        copy.scale = [size * s * chance.uniform(0.5, 1.4) for s in stretch]
        bpy.context.scene.collection.objects.link(copy)
        made.append(copy)
    bpy.data.objects.remove(first)
    return made


def effect_pictures() -> None:
    """What every effect looks like. Smoke, fire and water are drawn by hand; the rest are the real thing or close to it."""
    frame_low, frame_high = Vector((-0.7, -0.7, -0.1)), Vector((0.7, 0.7, 1.4))

    def aim(rise: float = 8.0) -> None:
        bpy.ops.object.empty_add()
        mesh = bpy.data.meshes.new("frame")
        mesh.from_pydata([frame_low, frame_high], (), ())
        frame = bpy.data.objects.new("frame", mesh)
        bpy.context.scene.collection.objects.link(frame)
        studio((frame,), 25.0, rise, 0.78)

    def fan(chance: random.Random) -> Vector:
        angle, far = chance.uniform(0, math.tau), chance.uniform(0.05, 1.0)
        return Vector((math.cos(angle) * far * 0.75, math.sin(angle) * far * 0.6, 0.1 + 1.5 * far * (1.15 - far * 0.75) * chance.uniform(0.6, 1.2)))

    def anywhere(chance: random.Random) -> Vector:
        return Vector((chance.uniform(-0.8, 0.8), chance.uniform(-0.8, 0.8), chance.uniform(-0.1, 1.5)))

    def swirl(chance: random.Random) -> Vector:
        t = chance.random()
        angle = t * 11.0 + chance.uniform(-0.25, 0.25)
        return Vector((math.cos(angle) * (0.15 + 0.5 * t), math.sin(angle) * (0.15 + 0.5 * t), t * 1.35))

    pictures: dict[str, Callable[[], object]] = {
        "fire": lambda: fumes("fire", (1.0, 0.07, 0.005), 7.0, -0.15, 1.5, 0.55),
        "smoke": lambda: fumes("smoke", (0.62, 0.63, 0.66), 0.0, -0.1, 1.6, 0.7),
        "explosion": lambda: fumes("explosion", (1.0, 0.08, 0.008), 5.0, -0.15, 1.45, 0.95),
        "water": _splash,
        "sparks": lambda: specks(150, fan, 0.011, plain("s", (1.0, 0.30, 0.04), 1.5), (0.8, 0.8, 2.6)),
        "rain": lambda: specks(170, anywhere, 0.007, plain("r", (0.50, 0.72, 1.0), 0.8), (0.7, 0.7, 11.0)),
        "snow": lambda: specks(140, anywhere, 0.021, plain("n", (0.95, 0.97, 1.0), 0.5)),
        "embers": lambda: specks(70, anywhere, 0.014, plain("e", (1.0, 0.14, 0.015), 1.6)),
        "dust": lambda: specks(200, anywhere, 0.008, plain("d", (0.95, 0.78, 0.50), 0.7)),
        "magic": lambda: specks(210, swirl, 0.016, plain("m", (0.18, 0.36, 1.0), 1.5)),
        "confetti": _confetti,
        "shatter": _shatter, "cloth": _cloth, "jelly": _jelly, "drop": _drop,
    }
    for key in EFFECTS:
        fresh()
        # The film curve would bleach these small bright colors.
        bpy.context.scene.view_settings.view_transform = "Standard"
        pictures[key]()
        aim(14.0 if key in ("shatter", "drop", "jelly", "cloth") else 6.0)
        if key in ("shatter", "drop", "jelly", "cloth"):
            add_floor(-0.05, 1.0)
        shoot("effects", key)


def _splash() -> None:
    chance = random.Random(3)
    bpy.ops.mesh.primitive_cylinder_add(radius=0.8, depth=0.14, location=(0, 0, 0.0), vertices=64)
    parts = [bpy.context.object]
    for index in range(26):
        angle, lift = math.tau * index / 26 + chance.uniform(-0.08, 0.08), chance.uniform(0.35, 1.0)
        for step in range(7):
            t = step / 6
            bpy.ops.mesh.primitive_uv_sphere_add(radius=0.085 * (1 - t * 0.55), segments=16, ring_count=8,
                                                 location=(math.cos(angle) * (0.30 + 0.32 * t), math.sin(angle) * (0.30 + 0.32 * t), lift * t * (1.3 - 0.4 * t)))
            parts.append(bpy.context.object)
    activate(bpy.context, parts[0], parts[1:])
    bpy.ops.object.join()
    obj = bpy.context.object
    obj.data.remesh_voxel_size = 0.022
    bpy.ops.object.voxel_remesh()
    obj.data.shade_smooth()
    smooth = obj.modifiers.new("s", "SMOOTH")
    smooth.iterations = 8
    water = plain("w", (0.45, 0.78, 0.95), rough=0.02)
    surface = materials.surface_node(water)
    surface.inputs["Transmission Weight"].default_value, surface.inputs["IOR"].default_value = 0.85, 1.33
    obj.data.materials.append(water)


def _confetti() -> None:
    chance = random.Random(6)
    tones = [plain(f"c{i}", c, 0.35) for i, c in enumerate(((1.0, 0.10, 0.25), (1.0, 0.70, 0.05), (0.06, 0.65, 0.95), (0.20, 0.85, 0.35), (0.62, 0.25, 0.95)))]
    for index in range(130):
        bpy.ops.mesh.primitive_plane_add(size=0.055, rotation=[chance.uniform(0, 6.28) for _ in range(3)],
                                         location=(chance.uniform(-0.75, 0.75), chance.uniform(-0.6, 0.6), chance.uniform(0.0, 1.45)))
        bpy.context.object.data.materials.append(tones[index % 5])


def _shatter() -> None:
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.5, location=(0, 0, 0.6), segments=48, ring_count=24)
    whole = bpy.context.object
    clay, inside = plain("c", CLAY), plain("i", ACCENT)
    for index, mesh in enumerate(effects.shatter_mesh(whole, 26)):
        shard = bpy.data.objects.new("shard", mesh)
        middle = sum((v.co for v in mesh.vertices), Vector()) / len(mesh.vertices)
        shard.location = (middle - Vector((0, 0, 0.6))) * 0.42
        mesh.materials.clear()
        mesh.materials.append(clay if index % 5 else inside)
        bpy.context.scene.collection.objects.link(shard)
    bpy.data.objects.remove(whole)


def _cloth() -> None:
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.42, location=(0, 0, 0.55), segments=48, ring_count=24)
    ball = bpy.context.object
    ball.modifiers.new("c", "COLLISION")
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=60, y_subdivisions=60, size=1.7, location=(0, 0, 1.05))
    sheet = bpy.context.object
    effects.add_effect(bpy.context, EFFECTS["cloth"], (sheet,))
    for frame in range(1, 46):
        bpy.context.scene.frame_set(frame)
    sheet.data.materials.append(plain("cloth", ACCENT, rough=0.8))


def _jelly() -> None:
    bpy.ops.mesh.primitive_cube_add(size=0.95, location=(0, 0, 0.44))
    obj = bpy.context.object
    bevel = obj.modifiers.new("b", "BEVEL")
    bevel.width, bevel.segments = 0.2, 6
    bend = obj.modifiers.new("d", "SIMPLE_DEFORM")
    bend.deform_method, bend.factor, bend.deform_axis = "TAPER", -0.35, "Z"
    obj.data.shade_smooth()
    jelly = plain("j", (1.0, 0.10, 0.22), rough=0.08)
    surface = materials.surface_node(jelly)
    surface.inputs["Transmission Weight"].default_value, surface.inputs["Subsurface Weight"].default_value = 0.6, 0.4
    obj.data.materials.append(jelly)


def _drop() -> None:
    chance = random.Random(12)
    for index, (x, y, z) in enumerate(((-0.42, 0.1, 0.2), (0.05, -0.15, 0.2), (0.48, 0.12, 0.2), (-0.18, 0.05, 0.62), (0.3, 0.0, 0.63), (0.05, 0.05, 1.12))):
        turn = [chance.uniform(-0.25, 0.25) * (z > 0.3), chance.uniform(-0.3, 0.3) * (z > 0.3), chance.uniform(-0.7, 0.7)]
        bpy.ops.mesh.primitive_cube_add(size=0.4, location=(x, y, z), rotation=turn)
        bevel = bpy.context.object.modifiers.new("b", "BEVEL")
        bevel.width, bevel.segments = 0.03, 3
        bpy.context.object.data.materials.append(plain(f"b{index}", ACCENT if index == 5 else CLAY))


# What each chapter's picture shows: things on their own, or the real shot; then the frame, and where to crop it.
CHAPTER_PICTURES: dict[str, tuple[tuple[str, ...], str, int, float]] = {
    "project": ((), "camera", 330, 0.56),
    "color": (("Tower", "Roof", "Gallery", "Base", "Lamp", "Door", "Windows"), "angle", 1, 0.5), "car": (("Body", "Cabin", "Wheel*"), "angle", 60, 0.5),
    "keeper": (("Keeper*", "Hat", "Coat", "Boots"), "front", 1, 0.5), "chest": (("Chest*", "Lid*", "Lantern", "Light"), "angle", 134, 0.5),
    "acting": ((), "camera", 205, 0.52), "light": ((), "camera", 40, 0.42), "camera": ((), "camera", 136, 0.42), "render": ((), "camera", 300, 0.44),
    "set": (("Island", "Tower", "Roof", "Gallery", "Base", "Lamp", "Door", "Windows", "Branches*", "Trunk*"), "angle", 1, 0.5),
}


def lessons() -> None:
    """The tutorial's chapters, from the film itself."""
    from fnmatch import fnmatch

    import blender_tools
    from blender_tools.agent import do
    from blender_tools.agent.teach import play
    from blender_tools.core.lessons import CHAPTERS

    os.environ["XDG_DATA_HOME"] = home = tempfile.mkdtemp()
    blender_tools.register()
    bpy.ops.wm.read_factory_settings()
    play((lesson for c in CHAPTERS for lesson in c.lessons), Path(home) / "film", skip=frozenset({"project_save", "bake", "ship", "edit_open", "edit_scene", "edit_title", "edit_fades", "edit_close"}))

    def picture(**request: object) -> np.ndarray:
        answer = do({"do": "picture", "size": 640, **request} if request else {"do": "board_picture"})[0]
        return pixels_of(Path(answer["pictures"][0]))

    for key, (names, view, frame, middle) in CHAPTER_PICTURES.items():
        bpy.context.scene.frame_set(frame)
        for marker in bpy.context.scene.timeline_markers:
            if marker.camera and marker.frame <= frame:
                bpy.context.scene.camera = marker.camera
        things = [o.name for o in bpy.context.scene.objects if o.type == "MESH" and any(fnmatch(o.name, n) for n in names)]
        if key == "set":
            # At that point nothing has a color yet.
            paint(bpy.data.objects[n] for n in things)
        keep(picture(view=view, of=things), "lessons", key, middle, 0.80 if names else 1.0)
    bpy.context.scene.frame_set(330)
    beam = picture(view="camera")
    keep(beam[beam.shape[0] // 2 - 20 :], "shaders", "beam", 0.68, 1.0)
    board = picture()
    keep(board[board.shape[0] // 2 :, : board.shape[1] // 2], "lessons", "story", 0.60, 1.0)
    strip = [pixels_of(OUT / "lessons" / f"{key}.png")[50:142] for key in ("light", "camera", "render")]
    gap = np.zeros((4, strip[0].shape[1], 4), dtype=np.float32)
    keep(np.concatenate([strip[2][:60], gap, strip[1][:64], gap, strip[0][:60]]), "lessons", "cut", 0.5, 1.0)


def pixels_of(path: Path) -> np.ndarray:
    """Return an image's pixels, bottom row first."""
    image = bpy.data.images.load(str(path))
    pixels = np.empty(image.size[0] * image.size[1] * 4, dtype=np.float32)
    image.pixels.foreach_get(pixels)
    return pixels.reshape(image.size[1], image.size[0], 4)


def keep(pixels: np.ndarray, group: str, key: str, middle: float, zoom: float) -> None:
    """Save the square part of a picture that matters.

    Args:
        pixels: The picture, bottom row first.
        group: The gallery it's for.
        key: Its name.
        middle: How far across the middle of the square is.
        zoom: How much of the shortest side to use.
    """
    tall, wide = pixels.shape[:2]
    side = int(min(tall, wide) * zoom)
    left = min(max(int(wide * middle - side / 2), 0), wide - side)
    low = (tall - side) // 2
    image = bpy.data.images.new(key, side, side)
    image.pixels.foreach_set(pixels[low : low + side, left : left + side].copy().ravel())
    image.scale(SIZE, SIZE)
    path = OUT / group / f"{key}.png"
    path.parent.mkdir(exist_ok=True)
    image.filepath_raw, image.file_format = str(path), "PNG"
    image.save()


GROUPS: dict[str, Callable[[], None]] = {
    "starters": starters, "characters": characters, "vehicles": vehicles, "props": props, "shaders": shader_balls, "lights": light_setups,
    "cameras": shots, "motions": motions, "looks": looks, "effects": effect_pictures, "lessons": lessons,
}

if __name__ == "__main__":
    for name in [a for a in sys.argv[1:] if a != "--new"] or GROUPS:
        GROUPS[name]()
