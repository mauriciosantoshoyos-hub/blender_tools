"""Export to game engines, the web and 3D printers, after checking what would go wrong."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import bpy
from bpy.types import Context, Object

from ..core.exporting import Concern, ExportPreset, Format, concerns
from ..core.result import Err, Ok, Problem, Result
from ..core.weights import inspect
from .common import activate, can, object_mode, selected, skinned_meshes
from .materials import layer_nodes
from .modeling import check_object
from .skin import read_weights
from .subject import rig_of


def things_to_export(context: Context) -> tuple[Object, ...]:
    """Return what would be exported: the selection, with every rig's meshes and every mesh's rig."""
    chosen: dict[str, Object] = {}
    for obj in context.selected_objects or context.visible_objects:
        rig = obj if obj.type == "ARMATURE" else rig_of(obj)
        family = (rig, *skinned_meshes(context, rig)) if rig else (obj,)
        chosen |= {o.name: o for o in family if o.type in {"MESH", "ARMATURE"} and not o.name.startswith("BT_")}
    if context.selected_objects:
        extras = [o for o in context.scene.objects if o.get("bt_lod_of") in chosen or o.name.removeprefix("UCX_") in chosen]
        chosen |= {o.name: o for o in extras}
    return tuple(chosen.values())


def look_over(objects: Sequence[Object], preset: ExportPreset) -> tuple[Concern, ...]:
    """Return everything worth knowing before exporting some objects."""
    found: list[Concern] = []
    for obj in [o for o in objects if o.type == "MESH"]:
        found += concerns(obj.name, check_object(obj), preset.file_format)
        weights = read_weights(obj) if rig_of(obj) else None
        if isinstance(weights, Ok):
            report = inspect(weights.value, preset.most_bones)
            if report.over_limit:
                found.append(Concern(obj.name, f"{report.over_limit} points follow more than {preset.most_bones} bones", False))
            if report.unweighted:
                found.append(Concern(obj.name, f"{report.unweighted} points follow no bone", True))
        if any(layer_nodes(s.material) for s in obj.material_slots) and preset.file_format is not Format.STL:
            found.append(Concern(obj.name, "Its shader needs baking to textures", False))
    return tuple(found)


def export(context: Context, preset: ExportPreset, path: Path) -> Result[str]:
    """Write the selection, or everything visible, to a file.

    Args:
        context: The current context.
        preset: Where it's going.
        path: The file to write. Its ending is changed to fit the preset.
    """
    objects = things_to_export(context)
    if not any(o.type == "MESH" for o in objects):
        return Err(Problem.WRONG_SELECTION, "There's nothing to export; select a mesh or a rig")
    if preset.file_format is Format.USD and not can("usd"):
        return Err(Problem.UNAVAILABLE, "This Blender was built without USD")
    object_mode(context)
    target = path.with_suffix(f".{preset.file_format.value}")
    target.parent.mkdir(parents=True, exist_ok=True)
    before = tuple(context.selected_objects)
    hidden = [o for o in objects if o.hide_get()]
    for obj in hidden:
        obj.hide_set(False)
    activate(context, objects[0], objects[1:])
    _WRITERS[preset.file_format](target, preset)
    for obj in hidden:
        obj.hide_set(True)
    if before:
        activate(context, before[0], before[1:])
    if not target.exists():
        return Err(Problem.UNAVAILABLE, "Blender didn't write the file")
    return Ok(f"{len(objects)} thing{'s' if len(objects) > 1 else ''} exported to {target.name}")


def _fbx(path: Path, preset: ExportPreset) -> None:
    bpy.ops.export_scene.fbx(
        filepath=str(path), use_selection=True, global_scale=preset.scale, axis_forward=preset.forward, axis_up=preset.up,
        apply_scale_options="FBX_SCALE_NONE" if preset.up == "Z" else "FBX_SCALE_ALL", object_types={"ARMATURE", "MESH"}, use_mesh_modifiers=True, mesh_smooth_type="FACE",
        use_tspace=True, use_triangles=preset.triangles, add_leaf_bones=False, use_armature_deform_only=True, bake_anim=preset.animations,
        bake_anim_use_nla_strips=False, bake_anim_use_all_actions=False, path_mode="COPY", embed_textures=True,
    )


def _glb(path: Path, preset: ExportPreset) -> None:
    bpy.ops.export_scene.gltf(
        filepath=str(path), export_format="GLB", use_selection=True, export_def_bones=True, export_apply=False,
        export_animations=preset.animations, export_animation_mode="ACTIVE_ACTIONS", export_force_sampling=True, export_influence_nb=preset.most_bones,
    )


def _usd(path: Path, preset: ExportPreset) -> None:
    bpy.ops.wm.usd_export(filepath=str(path), selected_objects_only=True, export_animation=preset.animations, only_deform_bones=True)


def _stl(path: Path, preset: ExportPreset) -> None:
    bpy.ops.wm.stl_export(filepath=str(path), export_selected_objects=True, global_scale=preset.scale, apply_modifiers=True)


_WRITERS = {Format.FBX: _fbx, Format.GLB: _glb, Format.USD: _usd, Format.STL: _stl}


def rigs_in(context: Context) -> tuple[Object, ...]:
    """Return the selected rigs."""
    return selected(context, "ARMATURE")
