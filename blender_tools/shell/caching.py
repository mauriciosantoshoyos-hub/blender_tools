"""Find every simulation cache in the scene, bake it, clear it, or write it to a file."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import bpy
from bpy.types import CacheFile, Context, Modifier, NodeTree, Object, PointCache

from ..core.caches import Cache, CacheSetup, CacheState
from ..core.result import Err, Ok, Problem, Result
from .common import activate, can, object_mode, skinned_meshes

FILE_MODIFIER = "Cached motion"


def find_caches(context: Context, folder_size: Callable[[Path], int]) -> tuple[Cache, ...]:
    """Return every cache in the scene.

    Args:
        context: The current context.
        folder_size: Measures how much room a file or folder takes.
    """
    found: list[Cache] = []
    for obj in context.scene.objects:
        for modifier in obj.modifiers:
            cache = _from_modifier(obj, modifier, folder_size)
            if cache:
                found.append(cache)
    world = context.scene.rigidbody_world
    if world and world.collection and world.collection.objects:
        found.append(_point("Scene", "Tumbling things", "rigid", "rigid", world.point_cache))
    return tuple(found)


def _from_modifier(obj: Object, modifier: Modifier, folder_size: Callable[[Path], int]) -> Cache | None:
    if modifier.type in {"CLOTH", "SOFT_BODY"}:
        return _point(obj.name, "Cloth" if modifier.type == "CLOTH" else "Jelly", modifier.type.lower(), modifier.name, modifier.point_cache)
    if modifier.type == "PARTICLE_SYSTEM" and modifier.particle_system.settings.type == "EMITTER":
        return _point(obj.name, modifier.particle_system.settings.name, "particles", modifier.name, modifier.particle_system.point_cache)
    if modifier.type == "FLUID" and modifier.fluid_type == "DOMAIN":
        settings = modifier.domain_settings
        path = Path(bpy.path.abspath(settings.cache_directory))
        baked = settings.has_cache_baked_data or settings.has_cache_baked_mesh or settings.has_cache_baked_any
        state = CacheState.BAKED if baked else CacheState.LIVE
        label = "Smoke and fire" if settings.domain_type == "GAS" else "Water"
        return Cache(obj.name, label, "fluid", modifier.name, state, settings.cache_frame_start, settings.cache_frame_end, folder_size(path))
    if modifier.type == "MESH_SEQUENCE_CACHE" and modifier.cache_file:
        path = Path(bpy.path.abspath(modifier.cache_file.filepath))
        there = path.exists()
        frames = obj.get("bt_cache_range", (0, 0))
        return Cache(obj.name, "Motion file", "file", modifier.name, CacheState.BAKED if there else CacheState.MISSING, int(frames[0]), int(frames[1]), folder_size(path))
    if modifier.type == "NODES" and modifier.node_group and _simulates(modifier.node_group):
        directory = Path(bpy.path.abspath(modifier.bake_directory)) if modifier.bake_directory else None
        size = folder_size(directory) if directory else 0
        scene = bpy.context.scene
        return Cache(obj.name, modifier.node_group.name, "nodes", modifier.name, CacheState.BAKED if size else CacheState.LIVE, scene.frame_start, scene.frame_end, size)
    return None


def _simulates(tree: NodeTree) -> bool:
    return any(n.type in {"SIMULATION_OUTPUT", "BAKE"} for n in tree.nodes)


def _point(owner: str, label: str, kind: str, slot: str, cache: PointCache) -> Cache:
    state = CacheState.LIVE
    if cache.is_baked:
        state = CacheState.STALE if cache.is_outdated else CacheState.BAKED
    return Cache(owner, label, kind, slot, state, cache.frame_start, cache.frame_end)


def _point_cache(context: Context, cache: Cache) -> PointCache | None:
    if cache.kind == "rigid":
        world = context.scene.rigidbody_world
        return world.point_cache if world else None
    obj = bpy.data.objects.get(cache.owner)
    modifier = obj.modifiers.get(cache.slot) if obj else None
    if modifier is None:
        return None
    return modifier.particle_system.point_cache if cache.kind == "particles" else modifier.point_cache


def bake(context: Context, cache: Cache, folder: Path | None = None) -> Result[str]:
    """Work a cache out now, so it plays and renders the same every time.

    Args:
        context: The current context.
        cache: The one to bake.
        folder: Where big files go, or None for Blender's own place next to the saved file.
    """
    return _run(context, cache, True, folder)


def clear(context: Context, cache: Cache) -> Result[str]:
    """Throw a cache away, so the simulation can change again."""
    return _run(context, cache, False, None)


def _run(context: Context, cache: Cache, on: bool, folder: Path | None) -> Result[str]:
    object_mode(context)
    done = f"{cache.label} on {cache.owner} is {'baked' if on else 'cleared'}"
    if cache.kind in {"cloth", "soft_body", "particles", "rigid"}:
        point_cache = _point_cache(context, cache)
        if point_cache is None:
            return Err(Problem.NOT_FOUND, "That simulation is gone")
        with context.temp_override(scene=context.scene, active_object=bpy.data.objects.get(cache.owner), point_cache=point_cache):
            if point_cache.is_baked:
                bpy.ops.ptcache.free_bake()
            if on:
                bpy.ops.ptcache.bake(bake=True)
        return Ok(done)
    obj = bpy.data.objects.get(cache.owner)
    if obj is None:
        return Err(Problem.NOT_FOUND, "That simulation is gone")
    if cache.kind == "file":
        return Ok(done) if on else _drop_file(obj)
    activate(context, obj)
    if cache.kind == "fluid":
        settings = obj.modifiers[cache.slot].domain_settings
        if on and not folder and not bpy.data.filepath:
            settings.cache_directory = str(Path(bpy.app.tempdir) / f"cache_{obj.name}")
        bpy.ops.fluid.free_all()
        usual = Path(bpy.path.abspath(settings.cache_directory)).name
        # Only Blender's own name for it is moved; a folder that someone picked stays.
        if on and folder and usual.startswith("cache_"):
            settings.cache_directory = str(folder / usual)
        if on:
            bpy.ops.fluid.bake_all()
        return Ok(done)
    if on:
        bpy.ops.object.simulation_nodes_cache_bake(selected=True)
    else:
        bpy.ops.object.simulation_nodes_cache_delete(selected=True)
    return Ok(done)


def write_motion(context: Context, rig: Object, path: Path) -> Result[str]:
    """Save how a rig's meshes move to a file, and play them from it.

    The rig stops being calculated, so heavy characters play back quickly and
    look the same on every computer.

    Args:
        context: The current context.
        rig: The rig whose meshes to save.
        path: Where to write the Alembic file.
    """
    meshes = skinned_meshes(context, rig)
    if not meshes:
        return Err(Problem.WRONG_SELECTION, f"{rig.name} doesn't move any meshes")
    if not can("alembic"):
        return Err(Problem.UNAVAILABLE, "This Blender was built without Alembic")
    drop_motion(context, rig)
    path.parent.mkdir(parents=True, exist_ok=True)
    activate(context, meshes[0], meshes[1:])
    first, last = context.scene.frame_start, context.scene.frame_end
    bpy.ops.wm.alembic_export(
        filepath=str(path), start=first, end=last, selected=True, flatten=True, uvs=True, face_sets=True, export_hair=False,
        export_particles=False, as_background_job=False, evaluation_mode="RENDER",
    )
    bpy.ops.cachefile.open(filepath=str(path))
    file = next(c for c in bpy.data.cache_files if Path(bpy.path.abspath(c.filepath)) == path)
    for mesh in meshes:
        _play(mesh, file, (first, last))
    activate(context, rig)
    return Ok(f"{rig.name} now plays from a file")


def _play(mesh: Object, file: CacheFile, frames: tuple[int, int]) -> None:
    for modifier in mesh.modifiers:
        mesh[f"bt_was_{modifier.name}"] = [modifier.show_viewport, modifier.show_render]
        modifier.show_viewport = modifier.show_render = False
    player = mesh.modifiers.new(FILE_MODIFIER, "MESH_SEQUENCE_CACHE")
    player.cache_file = file
    bpy.context.view_layer.update()
    wanted = bpy.path.clean_name(mesh.name).replace(".", "_")
    paths = [p.path for p in file.object_paths]
    # Alembic changes some characters in names, so the closest path is the right one.
    match = [p for p in paths if p.split("/")[-1].replace("Shape", "").startswith(wanted)] or [p for p in paths if wanted in p]
    player.object_path = match[0] if match else f"/{wanted}/{bpy.path.clean_name(mesh.data.name)}"
    player.read_data = {"VERT"}
    mesh["bt_cache_range"] = list(frames)
    # The rig's own transform is already in the file's points or its parent, so only shape is read.


def _drop_file(mesh: Object) -> Result[str]:
    player = mesh.modifiers.get(FILE_MODIFIER)
    if player is None:
        return Err(Problem.NOT_FOUND, f"{mesh.name} doesn't play from a file")
    file = player.cache_file
    mesh.modifiers.remove(player)
    for modifier in mesh.modifiers:
        was = mesh.get(f"bt_was_{modifier.name}")
        if was is not None:
            modifier.show_viewport, modifier.show_render = bool(was[0]), bool(was[1])
            del mesh[f"bt_was_{modifier.name}"]
    if file and file.users == 0:
        bpy.data.cache_files.remove(file)
    return Ok(f"{mesh.name} is live again")


def drop_motion(context: Context, rig: Object) -> int:
    """Go back to calculating a rig live. Returns how many meshes changed."""
    return sum(isinstance(_drop_file(mesh), Ok) for mesh in skinned_meshes(context, rig))


def read_ranges(caches: tuple[Cache, ...]) -> CacheSetup:
    """Return which frames each cache covers, so it can be saved."""
    return CacheSetup(tuple((c.owner, c.slot, c.first, c.last) for c in caches))


def set_range(context: Context, cache: Cache, first: int, last: int) -> None:
    """Change which frames a cache covers."""
    obj = bpy.data.objects.get(cache.owner)
    if cache.kind == "fluid" and obj:
        settings = obj.modifiers[cache.slot].domain_settings
        settings.cache_frame_start, settings.cache_frame_end = first, last
    elif cache.kind in {"cloth", "soft_body", "particles", "rigid"}:
        point_cache = _point_cache(context, cache)
        if point_cache:
            point_cache.frame_start, point_cache.frame_end = first, last
