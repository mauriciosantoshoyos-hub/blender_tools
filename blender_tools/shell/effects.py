"""Set up effects: fire, smoke, water, particles, shattering, cloth and tumbling things."""

from __future__ import annotations

import random
from collections.abc import Sequence

import bmesh
import bpy
from bpy.types import Context, FluidFlowSettings, Material, Object, PointCache
from mathutils import Vector

from ..core.document import Kind
from ..core.effects import Effect, Engine
from ..core.result import Err, Ok, Problem, Result
from ..core.vectors import Vec3, bounds, lerp
from .common import Role, activate, box_points, collection, object_mode, remember, set_role

EFFECT_KEY = "bt_effect"


def add_effect(context: Context, effect: Effect, objects: Sequence[Object]) -> Result[tuple[Object, ...]]:
    """Add an effect to some objects.

    Args:
        context: The current context.
        effect: The effect and its sliders.
        objects: What burns, breaks, falls or gives off particles.

    Returns:
        The objects the effect made or changed.
    """
    meshes = [o for o in objects if o.type == "MESH" and o.data.polygons]
    if not meshes:
        return Err(Problem.WRONG_SELECTION, "Select the mesh the effect should come from")
    object_mode(context)
    makers = {
        Engine.GAS: _gas, Engine.LIQUID: _liquid, Engine.PARTICLES: _particles, Engine.SHATTER: _shatter,
        Engine.CLOTH: _cloth, Engine.SOFT: _soft, Engine.RIGID: _rigid,
    }
    made = makers[effect.engine](context, effect, meshes)
    for obj in made:
        obj[EFFECT_KEY] = effect.label
        remember(obj, Kind.EFFECT, effect)
    context.view_layer.update()
    return Ok(tuple(made))


def _box(objects: Sequence[Object]) -> tuple[Vec3, Vec3, float]:
    low, high = bounds(box_points(objects))
    return low, high, max(high[i] - low[i] for i in range(3)) or 1.0


def _domain(context: Context, name: str, low: Vec3, high: Vec3, kind: str) -> Object:
    """Make the box a simulation happens in."""
    mesh = bpy.data.meshes.new(name)
    work = bmesh.new()
    bmesh.ops.create_cube(work, size=1.0)
    work.to_mesh(mesh)
    work.free()
    obj = bpy.data.objects.new(name, mesh)
    collection(context, "Effects").objects.link(obj)
    obj.location, obj.scale = lerp(low, high, 0.5), tuple(high[i] - low[i] for i in range(3))
    obj.display_type = "BOUNDS"
    set_role(obj, Role.EFFECT)
    fluid = obj.modifiers.new("Fluid", "FLUID")
    fluid.fluid_type = "DOMAIN"
    settings = fluid.domain_settings
    settings.domain_type = kind
    settings.resolution_max = 64
    settings.cache_type = "ALL"
    settings.cache_frame_start, settings.cache_frame_end = context.scene.frame_start, min(context.scene.frame_end, context.scene.frame_start + 149)
    return obj


def _source(obj: Object, kind: str, behavior: str) -> FluidFlowSettings:
    fluid = next((m for m in obj.modifiers if m.type == "FLUID"), None) or obj.modifiers.new("Fluid", "FLUID")
    fluid.fluid_type = "FLOW"
    flow = fluid.flow_settings
    flow.flow_type, flow.flow_behavior = kind, behavior
    return flow


def _gas(context: Context, effect: Effect, objects: Sequence[Object]) -> list[Object]:
    low, high, size = _box(objects)
    reach = size * (2.4 if effect.burst else 1.1)
    top = high[2] + size * (6.0 if effect.burst else 4.5)
    floor = low[2] - size * (0.6 if effect.burst else 0.15)
    domain = _domain(context, effect.label, (low[0] - reach, low[1] - reach, floor), (high[0] + reach, high[1] + reach, top), "GAS")
    settings = domain.modifiers["Fluid"].domain_settings
    settings.use_adaptive_domain, settings.use_noise = True, True
    settings.noise_scale, settings.vorticity = 2, 0.12 if effect.burst else 0.06
    settings.use_dissolve_smoke, settings.dissolve_speed = True, 70 if effect.burst else 45
    settings.flame_smoke = effect.smoke
    kind = "BOTH" if effect.fire and effect.smoke > 0.5 else ("FIRE" if effect.fire else "SMOKE")
    for obj in objects:
        flow = _source(obj, kind, "INFLOW")
        flow.fuel_amount, flow.density = max(effect.fire, 0.01) * effect.amount, effect.smoke or 1.0
        flow.surface_distance = 1.0
        flow.use_initial_velocity, flow.velocity_normal = effect.burst, effect.speed if effect.burst else 0.0
        if effect.burst:
            _short_burst(flow, context.scene.frame_current)
    domain.data.materials.append(_gas_material(effect))
    return [domain]


def _short_burst(flow: FluidFlowSettings, frame: int) -> None:
    for at, on in ((frame - 1, False), (frame, True), (frame + 5, False)):
        flow.use_inflow = on
        flow.keyframe_insert("use_inflow", frame=at)


def _gas_material(effect: Effect) -> Material:
    material = bpy.data.materials.new(effect.label)
    tree = material.node_tree
    tree.nodes.clear()
    end, volume = tree.nodes.new("ShaderNodeOutputMaterial"), tree.nodes.new("ShaderNodeVolumePrincipled")
    end.location = (320, 0)
    volume.inputs["Color"].default_value = (*(effect.color if not effect.fire else (0.12, 0.11, 0.10)), 1.0)
    volume.inputs["Density"].default_value = 8.0
    volume.inputs["Blackbody Intensity"].default_value = effect.glow / 4.0
    volume.inputs["Temperature"].default_value = 1500.0
    tree.links.new(volume.outputs[0], end.inputs["Volume"])
    return material


def _liquid(context: Context, effect: Effect, objects: Sequence[Object]) -> list[Object]:
    low, high, size = _box(objects)
    reach = size * 1.2
    corners = ((low[0] - reach, low[1] - reach, low[2] - size * 1.6), (high[0] + reach, high[1] + reach, high[2] + size * 0.4))
    domain = _domain(context, effect.label, *corners, "LIQUID")
    settings = domain.modifiers["Fluid"].domain_settings
    settings.use_mesh, settings.mesh_scale, settings.resolution_max = True, 2, 72
    for obj in objects:
        flow = _source(obj, "LIQUID", "GEOMETRY")
        flow.use_initial_velocity = effect.speed > 1.0
        obj.hide_render, obj.display_type = True, "WIRE"
    water = bpy.data.materials.new("Water")
    surface = next(n for n in water.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    surface.inputs["Base Color"].default_value = (*effect.color, 1.0)
    surface.inputs["Transmission Weight"].default_value, surface.inputs["Roughness"].default_value = 1.0, 0.02
    surface.inputs["IOR"].default_value = 1.33
    domain.data.materials.append(water)
    domain.data.shade_smooth()
    return [domain]


def _particles(context: Context, effect: Effect, objects: Sequence[Object]) -> list[Object]:
    low, high, size = _box(objects)
    source = _sky(context, effect, low, high, size) if effect.falls else objects[0]
    system = source.modifiers.new(effect.label, "PARTICLE_SYSTEM").particle_system
    settings = system.settings
    fps, scene = context.scene.render.fps, context.scene
    settings.name = effect.label
    settings.count = max(1, round(effect.amount * 100))
    settings.frame_start = scene.frame_current if effect.burst else scene.frame_start - (effect.life * fps if effect.falls else 0)
    settings.frame_end = settings.frame_start + 3 if effect.burst else scene.frame_end
    settings.lifetime, settings.lifetime_random = effect.life * fps, 0.4
    settings.normal_factor = effect.speed * (0.0 if effect.falls else 0.8)
    settings.factor_random = effect.speed * (0.05 if effect.falls else 0.5)
    settings.object_align_factor = (0.0, 0.0, -effect.speed) if effect.falls else (0.0, 0.0, effect.speed * 0.25)
    settings.effector_weights.gravity = effect.gravity
    settings.brownian_factor = 0.4 if abs(effect.gravity) < 0.2 else 0.05
    settings.render_type, settings.instance_object = "OBJECT", _speck(context, effect)
    settings.particle_size, settings.size_random = effect.size * 0.01, 0.6
    settings.use_rotations, settings.rotation_factor_random = True, 1.0
    settings.angular_velocity_mode, settings.angular_velocity_factor = "VELOCITY", 3.0
    source.show_instancer_for_render = not effect.falls
    return [source] if effect.falls else [_marker(context, effect, source)]


def _nothing() -> Material:
    """Return a material that light and eyes go straight through."""
    name = "BT Unseen"
    known = bpy.data.materials.get(name)
    if known:
        return known
    material = bpy.data.materials.new(name)
    tree = material.node_tree
    tree.nodes.clear()
    clear, output = tree.nodes.new("ShaderNodeBsdfTransparent"), tree.nodes.new("ShaderNodeOutputMaterial")
    tree.links.new(clear.outputs[0], output.inputs["Surface"])
    return material


def _marker(context: Context, effect: Effect, source: Object) -> Object:
    """A small handle that stands for an effect that lives on another object."""
    handle = bpy.data.objects.new(f"{effect.label} on {source.name}", None)
    collection(context, "Effects").objects.link(handle)
    handle.empty_display_type, handle.empty_display_size = "SPHERE", max(source.dimensions) * 0.1
    handle.parent = source
    set_role(handle, Role.EFFECT)
    return handle


def _sky(context: Context, effect: Effect, low: Vec3, high: Vec3, size: float) -> Object:
    """A sheet overhead that rain or snow falls from."""
    reach = size * 2.5
    mesh = bpy.data.meshes.new(effect.label)
    x1, y1, x2, y2 = low[0] - reach, low[1] - reach, high[0] + reach, high[1] + reach
    mesh.from_pydata([(x1, y1, 0), (x2, y1, 0), (x2, y2, 0), (x1, y2, 0)], (), [(0, 1, 2, 3)])
    sheet = bpy.data.objects.new(effect.label, mesh)
    collection(context, "Effects").objects.link(sheet)
    sheet.location.z = high[2] + size * 1.5
    sheet.display_type, sheet.show_instancer_for_render = "WIRE", False
    # In a rendered view it would still show up as a ceiling, and keep the moon out.
    sheet.data.materials.append(_nothing())
    set_role(sheet, Role.EFFECT)
    return sheet


def _speck(context: Context, effect: Effect) -> Object:
    """The little shape each particle is drawn as."""
    mesh = bpy.data.meshes.new(f"{effect.label} bit")
    work = bmesh.new()
    if effect.label == "Confetti":
        bmesh.ops.create_grid(work, x_segments=1, y_segments=1, size=1.0)
    else:
        bmesh.ops.create_icosphere(work, subdivisions=1, radius=1.0)
        if effect.label in ("Rain", "Sparks"):
            bmesh.ops.scale(work, vec=(6.0, 0.35, 0.35), verts=work.verts)
    work.to_mesh(mesh)
    work.free()
    bit = bpy.data.objects.new(f"{effect.label} bit", mesh)
    collection(context, "Effects").objects.link(bit)
    # Particles copy this object, so the original waits out of sight.
    bit.hide_render, bit.location = True, (0.0, 0.0, -1000.0)
    bit.hide_set(True)
    set_role(bit, Role.EFFECT)
    material = bpy.data.materials.new(f"{effect.label} bit")
    surface = next(n for n in material.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    surface.inputs["Base Color"].default_value = (*effect.color, 1.0)
    surface.inputs["Emission Color"].default_value = (*effect.color, 1.0)
    surface.inputs["Emission Strength"].default_value = effect.glow
    mesh.materials.append(material)
    return bit


def _shatter(context: Context, effect: Effect, objects: Sequence[Object]) -> list[Object]:
    home, made = collection(context, "Effects"), []
    for obj in objects:
        shards = shatter_mesh(obj, max(3, min(round(effect.amount), 400)))
        for index, mesh in enumerate(shards):
            shard = bpy.data.objects.new(f"{obj.name} shard {index + 1}", mesh)
            home.objects.link(shard)
            middle = sum((v.co for v in mesh.vertices), Vector()) / len(mesh.vertices)
            for vertex in mesh.vertices:
                vertex.co -= middle
            shard.location = middle
            set_role(shard, Role.EFFECT)
            made.append(shard)
        obj.hide_render = True
        obj.hide_set(True)
    context.view_layer.update()
    _make_rigid(context, made, True)
    frame = context.scene.frame_current
    for shard in made:
        # Held in place until this frame, then let go.
        for at, still in ((frame - 1, True), (frame, False)):
            shard.rigid_body.kinematic = still
            shard.rigid_body.keyframe_insert("kinematic", frame=at)
    if effect.speed > 0.0:
        made.append(_blast(context, effect, objects, frame))
    return made


def _blast(context: Context, effect: Effect, objects: Sequence[Object], frame: int) -> Object:
    low, high, size = _box(objects)
    blast = bpy.data.objects.new("Blast", None)
    collection(context, "Effects").objects.link(blast)
    blast.location, blast.empty_display_size = lerp(low, high, 0.45), size * 0.2
    set_role(blast, Role.EFFECT)
    activate(context, blast)
    bpy.ops.object.forcefield_toggle()
    blast.field.type = "FORCE"
    for at, strength in ((frame - 1, 0.0), (frame, effect.speed * 120.0 * size), (frame + 4, 0.0)):
        blast.field.strength = strength
        blast.field.keyframe_insert("strength", frame=at)
    return blast


def shatter_mesh(obj: Object, count: int, seed: int = 1) -> list[bpy.types.Mesh]:
    """Cut a solid mesh into irregular pieces that fit back together.

    Args:
        obj: The mesh object. The pieces come back in world space.
        count: About how many pieces to make.
        seed: Changes where the cuts fall.
    """
    whole = bmesh.new()
    whole.from_mesh(obj.data)
    whole.transform(obj.matrix_world)
    corners = [v.co for v in whole.verts]
    low = Vector([min(c[i] for c in corners) for i in range(3)])
    high = Vector([max(c[i] for c in corners) for i in range(3)])
    chance = random.Random(seed)
    seeds = [Vector([chance.uniform(low[i], high[i]) for i in range(3)]) for _ in range(count)]
    shards = []
    for center in seeds:
        piece = whole.copy()
        # Far seeds can't shape this piece, so only the nearest ones cut it.
        for other in sorted(seeds, key=lambda s: (s - center).length)[1:25]:
            if not piece.verts:
                break
            geometry = [*piece.verts, *piece.edges, *piece.faces]
            cut = bmesh.ops.bisect_plane(piece, geom=geometry, plane_co=(center + other) / 2.0, plane_no=other - center, clear_outer=True)
            rim = [e for e in cut["geom_cut"] if isinstance(e, bmesh.types.BMEdge)]
            if rim:
                bmesh.ops.holes_fill(piece, edges=rim, sides=0)
        if len(piece.verts) >= 4 and piece.faces:
            bmesh.ops.recalc_face_normals(piece, faces=piece.faces)
            mesh = bpy.data.meshes.new(f"{obj.name} shard")
            piece.to_mesh(mesh)
            for slot in obj.material_slots:
                mesh.materials.append(slot.material)
            shards.append(mesh)
        piece.free()
    whole.free()
    return shards


def _make_rigid(context: Context, objects: Sequence[Object], active: bool) -> None:
    if context.scene.rigidbody_world is None:
        bpy.ops.rigidbody.world_add()
    world = context.scene.rigidbody_world
    world.point_cache.frame_start, world.point_cache.frame_end = context.scene.frame_start, context.scene.frame_end
    world.substeps_per_frame = 12
    activate(context, objects[0], objects[1:])
    bpy.ops.rigidbody.objects_add(type="ACTIVE" if active else "PASSIVE")
    for obj in objects:
        obj.rigid_body.collision_shape = "CONVEX_HULL" if active else "MESH"
        obj.rigid_body.use_margin, obj.rigid_body.collision_margin = True, 0.001
        obj.rigid_body.friction, obj.rigid_body.restitution = 0.7, 0.15


def _rigid(context: Context, effect: Effect, objects: Sequence[Object]) -> list[Object]:
    _make_rigid(context, objects, True)
    return list(objects)


def make_solid(context: Context, objects: Sequence[Object]) -> Result[str]:
    """Make things solid, so everything else lands on them or drapes over them."""
    meshes = [o for o in objects if o.type == "MESH"]
    if not meshes:
        return Err(Problem.WRONG_SELECTION, "Select the floor, walls or other solid things")
    object_mode(context)
    _make_rigid(context, [m for m in meshes if m.rigid_body is None] or meshes, False)
    for mesh in meshes:
        if not any(m.type == "COLLISION" for m in mesh.modifiers):
            mesh.modifiers.new("Solid", "COLLISION")
    return Ok(f"{len(meshes)} thing{'s are' if len(meshes) > 1 else ' is'} solid now")


def _cloth(context: Context, effect: Effect, objects: Sequence[Object]) -> list[Object]:
    for obj in objects:
        modifier = obj.modifiers.get("Cloth") or obj.modifiers.new("Cloth", "CLOTH")
        modifier.settings.quality, modifier.collision_settings.use_self_collision = 8, True
        modifier.settings.bending_stiffness = 0.2
        pins = next((g.name for g in obj.vertex_groups if g.name.lower() in ("pin", "pins", "pinned")), "")
        modifier.settings.vertex_group_mass = pins
        _cache_range(context, modifier.point_cache)
        obj.data.shade_smooth()
    return list(objects)


def _soft(context: Context, effect: Effect, objects: Sequence[Object]) -> list[Object]:
    for obj in objects:
        modifier = obj.modifiers.get("Jelly") or obj.modifiers.new("Jelly", "SOFT_BODY")
        settings = obj.soft_body
        settings.use_goal, settings.use_edges, settings.use_stiff_quads = False, True, True
        settings.pull, settings.push, settings.bend, settings.shear = 0.6, 0.6, 2.0, 1.0
        settings.damping = 4.0
        _cache_range(context, modifier.point_cache)
    return list(objects)


def _cache_range(context: Context, cache: PointCache) -> None:
    cache.frame_start, cache.frame_end = context.scene.frame_start, context.scene.frame_end


def pin_top(obj: Object, share: float = 0.06) -> int:
    """Pin the top of a cloth so it hangs. Returns how many points are held."""
    heights = [(obj.matrix_world @ v.co).z for v in obj.data.vertices]
    line = max(heights) - (max(heights) - min(heights)) * share
    held = [i for i, z in enumerate(heights) if z >= line]
    group = obj.vertex_groups.get("Pin") or obj.vertex_groups.new(name="Pin")
    group.add(held, 1.0, "REPLACE")
    for modifier in obj.modifiers:
        if modifier.type == "CLOTH":
            modifier.settings.vertex_group_mass = group.name
    return len(held)


def remove_effect(obj: Object) -> str:
    """Take an effect off again, along with whatever it added."""
    label = str(obj.get(EFFECT_KEY, "Effect"))
    owner = obj.parent if obj.type == "EMPTY" and obj.parent else obj
    for modifier in [m for m in owner.modifiers if m.type in {"FLUID", "PARTICLE_SYSTEM", "CLOTH", "SOFT_BODY"}]:
        owner.modifiers.remove(modifier)
    if EFFECT_KEY in obj:
        del obj[EFFECT_KEY]
    if obj.get("bt_role") == Role.EFFECT.value:
        bpy.data.objects.remove(obj)
    return label
