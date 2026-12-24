"""Put light setups into the scene, and read them back."""

from __future__ import annotations

import math

import bpy
from bpy.types import Collection, Context, Object
from bpy.types import Light as BlenderLight
from mathutils import Vector

from ..core.document import Kind
from ..core.lights import Light, LightSetup, light_position, light_power, warmer
from ..core.result import Err, Ok, Problem, Result
from .common import Role, collection, get_role, remember, set_role, vec
from .subject import Subject, find_subject

RIG_NAME = "Light Rig"


def find_light_rig(context: Context) -> Object | None:
    """Return the scene's light rig, or None."""
    return next((o for o in context.scene.objects if o.type == "EMPTY" and get_role(o) is Role.LIGHT), None)


def rig_lights(rig: Object) -> tuple[Object, ...]:
    """Return a light rig's lights, in a steady order."""
    return tuple(sorted((o for o in rig.children if o.type == "LIGHT"), key=lambda o: o.get("bt_order", 0)))


def add_setup(context: Context, setup: LightSetup) -> Result[Object]:
    """Light the subject with a setup, replacing the light rig that's there.

    Args:
        context: The current context.
        setup: The lights to add.

    Returns:
        The rig: an empty in the middle of the subject. Moving, turning or
        scaling it does the same to every light.
    """
    subject = find_subject(context)
    if isinstance(subject, Err):
        return subject
    old = find_light_rig(context)
    if old:
        remove_rig(old)
    home = collection(context, "Lights")
    rig = bpy.data.objects.new(RIG_NAME, None)
    home.objects.link(rig)
    rig.empty_display_type, rig.empty_display_size = "CIRCLE", subject.value.size * 0.6
    rig.rotation_euler = (0.0, 0.0, 0.0)
    rig.location = subject.value.center
    set_role(rig, Role.LIGHT)
    remember(rig, Kind.LIGHT_RIG, setup)
    rig["bt_size"] = subject.value.size
    for order, light in enumerate(setup.lights):
        _add_light(home, rig, light, subject.value, order)
    _set_world(context, setup)
    rig["bt_brightness"], rig["bt_warmth"] = 1.0, 0.0
    context.view_layer.objects.active = rig
    return Ok(rig)


def remove_rig(rig: Object) -> None:
    """Delete a light or camera rig and everything in it."""
    for child in rig.children:
        data = child.data
        bpy.data.objects.remove(child)
        if data and data.users == 0:
            (bpy.data.lights if isinstance(data, BlenderLight) else bpy.data.cameras).remove(data)
    bpy.data.objects.remove(rig)


def _add_light(home: Collection, rig: Object, light: Light, subject: Subject, order: int) -> None:
    size = subject.size
    data = bpy.data.lights.new(light.name, light.kind)
    data.energy = light_power(light, size)
    data.color = light.color
    data.use_temperature, data.temperature = True, light.warmth
    if light.kind == "AREA":
        data.shape = "RECTANGLE" if light.tall > 0.0 else "DISK"
        data.size = light.size * size
        if light.tall > 0.0:
            data.size_y = light.tall * size
    elif light.kind == "SUN":
        data.angle = math.radians(light.size)
    else:
        data.shadow_soft_size = light.size * size
    obj = bpy.data.objects.new(light.name, data)
    home.objects.link(obj)
    obj.parent = rig
    obj.location = Vector(light_position(light)) * size
    obj["bt_order"] = order
    set_role(obj, Role.LIGHT)
    aim = obj.constraints.new("TRACK_TO")
    aim.name, aim.target, aim.track_axis, aim.up_axis = "Aim at subject", rig, "TRACK_NEGATIVE_Z", "UP_Y"


def _set_world(context: Context, setup: LightSetup) -> None:
    world = context.scene.world or bpy.data.worlds.new("World")
    context.scene.world = world
    background = next((n for n in world.node_tree.nodes if n.type == "BACKGROUND"), None)
    if background:
        background.inputs["Color"].default_value = (*setup.world, 1.0)
        background.inputs["Strength"].default_value = setup.world_strength


def read_setup(context: Context) -> Result[LightSetup]:
    """Return the scene's lights as a setup that fits a subject of any size.

    With a light rig in the scene it's that rig; otherwise every light,
    measured around the subject.
    """
    rig = find_light_rig(context)
    lights = rig_lights(rig) if rig else tuple(o for o in context.scene.objects if o.type == "LIGHT")
    if not lights:
        return Err(Problem.NOT_FOUND, "There are no lights to save")
    if rig:
        center, size = rig.matrix_world.translation, float(rig.get("bt_size", 1.0)) * max(rig.scale)
    else:
        subject = find_subject(context)
        if isinstance(subject, Err):
            return subject
        center, size = Vector(subject.value.center), subject.value.size
    world = context.scene.world
    background = next((n for n in world.node_tree.nodes if n.type == "BACKGROUND"), None) if world else None
    color = tuple(background.inputs["Color"].default_value)[:3] if background else (0.0, 0.0, 0.0)
    strength = float(background.inputs["Strength"].default_value) if background else 0.0
    found = tuple(_read_light(obj, center, size) for obj in lights)
    return Ok(LightSetup(rig.name if rig else "My lights", found, (color[0], color[1], color[2]), strength))


def _read_light(obj: Object, center: Vector, size: float) -> Light:
    data, away = obj.data, obj.matrix_world.translation - center
    distance = max(away.length, 1e-6)
    x, y, z = vec(away / distance)
    if data.type == "AREA":
        wide, tall = data.size / size, data.size_y / size if data.shape in ("RECTANGLE", "ELLIPSE") else 0.0
    else:
        wide, tall = (math.degrees(data.angle) if data.type == "SUN" else data.shadow_soft_size / size), 0.0
    power = float(data.energy) if data.type == "SUN" else float(data.energy) / (size * size)
    warmth = float(data.temperature) if data.use_temperature else 6500.0
    color = (float(data.color[0]), float(data.color[1]), float(data.color[2]))
    around, up = math.degrees(math.atan2(x, -y)), math.degrees(math.asin(max(-1.0, min(1.0, z))))
    return Light(obj.name, data.type, around, up, distance / size, float(wide), power, warmth, color, float(tall))


def set_brightness(rig: Object, value: float) -> None:
    """Set how bright a whole rig is, keeping the balance between its lights.

    Args:
        rig: The light rig.
        value: 1 is the setup's own brightness, 2 is twice as bright.
    """
    factor = value / float(rig.get("bt_brightness", 1.0))
    for obj in rig_lights(rig):
        obj.data.energy *= factor
    rig["bt_brightness"] = value


def set_warmth(rig: Object, value: float) -> None:
    """Set how warm a whole rig is.

    Args:
        rig: The light rig.
        value: 0 is the setup's own color; toward 1 is warmer, toward -1 cooler.
    """
    step = value - float(rig.get("bt_warmth", 0.0))
    for obj in rig_lights(rig):
        obj.data.temperature = warmer(obj.data.temperature, step)
    rig["bt_warmth"] = value
