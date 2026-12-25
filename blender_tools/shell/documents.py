"""Save and load every kind of thing the same way, whichever tool it belongs to."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

import bpy
from bpy.types import Context, Object

from ..core.animation import AnimationClip
from ..core.caches import CacheSetup
from ..core.cameras import CameraRig
from ..core.correctives import CorrectiveSet
from ..core.document import Document, Kind, file_name, from_text, make_document, open_as, to_text
from ..core.edit import CutList
from ..core.effects import Effect
from ..core.expressions import ExpressionLibrary
from ..core.lights import LightSetup
from ..core.links import LinkSetup
from ..core.looks import Look
from ..core.mouth import MouthLibrary
from ..core.poses import Pose
from ..core.render import RenderPreset
from ..core.result import Err, Ok, Problem, Result
from ..core.scene import SceneView
from ..core.shaders import ShaderRecipe
from ..core.story import Storyboard
from ..core.textures import TextureSet
from ..core.weights import Match, MeshWeights
from . import (
    caching,
    correcting,
    editing,
    effects,
    expressing,
    filming,
    finishing,
    lighting,
    linking,
    materials,
    motion,
    overview,
    posing,
    rendering,
    rigs,
    skin,
    storyboard,
    talking,
    texturing,
    thumbs,
)
from .common import RIG_ROLES, Role, activate, find_rig, get_role, now, recall, selected, skinned_meshes

type Picture = Callable[[Path], bool]


@dataclass(frozen=True, slots=True)
class Captured:
    """Something ready to save: a suggested name, its data, and how to take its picture."""

    name: str
    value: object
    picture: Picture


@dataclass(frozen=True, slots=True)
class SavedModel:
    """A model saved as a .blend file next to its document."""

    file: str
    objects: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Options:
    """Choices that affect how things load. `first` is the frame animation starts on."""

    match: Match = Match.AUTO
    pose_amount: float = 1.0
    key_poses: bool = False
    first: int = 1


def _no_picture(path: Path) -> bool:
    return False


def _of_things(objects: Sequence[Object]) -> Picture:
    names = tuple(o.name for o in objects)

    def take(path: Path) -> bool:
        return thumbs.picture_of([bpy.data.objects[n] for n in names if n in bpy.data.objects], path)

    return take


def _through_camera(context: Context) -> Picture:
    scene = context.scene

    def take(path: Path) -> bool:
        return thumbs.picture_through(scene, path)

    return take


def _rig_picture(context: Context, rig: Object) -> Picture:
    return _of_things((rig, *skinned_meshes(context, rig)))


def _mesh(context: Context) -> Result[Object]:
    found = selected(context, "MESH")
    if found:
        return Ok(found[0])
    rig = find_rig(context)
    meshes = skinned_meshes(context, rig.value) if isinstance(rig, Ok) else ()
    return Ok(meshes[0]) if meshes else Err(Problem.WRONG_SELECTION, "Select a mesh first")


def _get_weights(context: Context) -> Result[Captured]:
    mesh = _mesh(context)
    if isinstance(mesh, Err):
        return mesh
    weights = skin.read_weights(mesh.value)
    return weights if isinstance(weights, Err) else Ok(Captured(mesh.value.name, weights.value, _of_things([mesh.value])))


def _put_weights(context: Context, document: Document, options: Options) -> Result[str]:
    mesh, weights = _mesh(context), open_as(document, Kind.WEIGHTS, MeshWeights)
    if isinstance(mesh, Err):
        return mesh
    if isinstance(weights, Err):
        return weights
    done = skin.load_weights(mesh.value, weights.value, options.match)
    return done if isinstance(done, Err) else Ok(f"{document.name} weights are on {mesh.value.name}")


def _get_shapes(context: Context) -> Result[Captured]:
    mesh = _mesh(context)
    if isinstance(mesh, Err):
        return mesh
    shapes = correcting.read_shapes(mesh.value)
    return shapes if isinstance(shapes, Err) else Ok(Captured(f"{mesh.value.name} fixes", shapes.value, _of_things([mesh.value])))


def _put_shapes(context: Context, document: Document, options: Options) -> Result[str]:
    mesh, shapes, rig = _mesh(context), open_as(document, Kind.CORRECTIVES, CorrectiveSet), find_rig(context)
    if isinstance(mesh, Err):
        return mesh
    if isinstance(shapes, Err):
        return shapes
    if isinstance(rig, Err):
        return rig
    done = correcting.write_shapes(mesh.value, rig.value, shapes.value)
    return done if isinstance(done, Err) else Ok(f"{done.value} corrective shapes are on {mesh.value.name}")


def _get_pose(context: Context) -> Result[Captured]:
    rig = find_rig(context)
    if isinstance(rig, Err):
        return rig
    picked = {b.name for b in context.selected_pose_bones or ()} if context.mode == "POSE" else set()
    whole = len(picked) < 2 or len(picked) > len(rig.value.pose.bones) * 0.8
    pose = posing.read_pose(rig.value, "Pose", posing.is_control if whole else lambda b: b.name in picked)
    return Ok(Captured("Pose", pose, _rig_picture(context, rig.value)))


def _put_pose(context: Context, document: Document, options: Options) -> Result[str]:
    rig, pose = find_rig(context), open_as(document, Kind.POSE, Pose)
    if isinstance(rig, Err):
        return rig
    if isinstance(pose, Err):
        return pose
    done = posing.set_pose(rig.value, pose.value, options.pose_amount, options.key_poses)
    return done if isinstance(done, Err) else Ok(f"{rig.value.name} is in {document.name}")


def _get_rig(role: Role) -> Callable[[Context], Result[Captured]]:
    def capture(context: Context) -> Result[Captured]:
        waiting = rigs.read_markers(context)
        if isinstance(waiting, Ok) and waiting.value[0] is role:
            return Ok(Captured(f"{role.value.capitalize()} markers", waiting.value[1], _no_picture))
        rig = find_rig(context, role)
        if isinstance(rig, Err):
            return rig
        plan = rigs.rig_plan(rig.value)
        return plan if isinstance(plan, Err) else Ok(Captured(rig.value.name, plan.value, _rig_picture(context, rig.value)))

    return capture


def _put_rig(role: Role) -> Callable[[Context, Document, Options], Result[str]]:
    def apply(context: Context, document: Document, options: Options) -> Result[str]:
        done = rigs.apply_saved(context, role, document)
        return done if isinstance(done, Err) else Ok("Markers placed; adjust them, then press Build rig")

    return apply


def _get_animation(context: Context) -> Result[Captured]:
    active = context.active_object
    rig = find_rig(context) if active is None or (active.type == "MESH" and active.animation_data is None) else Ok(active)
    if isinstance(rig, Err):
        return Err(Problem.WRONG_SELECTION, "Select something that's animated")
    clip = motion.read_clip(rig.value)
    if isinstance(clip, Err):
        return clip
    action = rig.value.animation_data.action
    return Ok(Captured(action.name if action else rig.value.name, clip.value, _rig_picture(context, rig.value) if rig.value.type == "ARMATURE" else _of_things([rig.value])))


def _put_animation(context: Context, document: Document, options: Options) -> Result[str]:
    clip = open_as(document, Kind.ANIMATION, AnimationClip)
    if isinstance(clip, Err):
        return clip
    active, for_rig = context.active_object, any(c.bone for c in clip.value.channels)
    rig = find_rig(context) if for_rig else (Ok(active) if active else Err(Problem.WRONG_SELECTION, "Select what should move"))
    if isinstance(rig, Err):
        return rig
    done = motion.write_clip(rig.value, clip.value, options.first)
    return done if isinstance(done, Err) else Ok(f"{rig.value.name} plays {document.name}")


def _get_links(context: Context) -> Result[Captured]:
    setup = linking.read_links(linking.picked(context))
    if not setup.links:
        return Err(Problem.WRONG_SELECTION, "Select something that has constraints")
    return Ok(Captured("Constraints", setup, _no_picture))


def _put_links(context: Context, document: Document, options: Options) -> Result[str]:
    setup = open_as(document, Kind.CONSTRAINTS, LinkSetup)
    return setup if isinstance(setup, Err) else linking.write_links(context, setup.value)


def _get_lights(context: Context) -> Result[Captured]:
    setup = lighting.read_setup(context)
    return setup if isinstance(setup, Err) else Ok(Captured("Lights", setup.value, _through_camera(context)))


def _put_lights(context: Context, document: Document, options: Options) -> Result[str]:
    setup = open_as(document, Kind.LIGHT_RIG, LightSetup)
    if isinstance(setup, Err):
        return setup
    done = lighting.add_setup(context, setup.value)
    return done if isinstance(done, Err) else Ok(f"Lit with {document.name}")


def _get_camera(context: Context) -> Result[Captured]:
    rig = filming.current_camera_rig(context)
    if rig is None:
        return Err(Problem.NOT_FOUND, "Add a camera with the camera tool first")
    plan = filming.read_plan(rig)
    return plan if isinstance(plan, Err) else Ok(Captured(rig.name.removesuffix(" Rig"), plan.value, _through_camera(context)))


def _put_camera(context: Context, document: Document, options: Options) -> Result[str]:
    plan = open_as(document, Kind.CAMERA_RIG, CameraRig)
    if isinstance(plan, Err):
        return plan
    done = filming.add_camera(context, plan.value, document.name)
    return done if isinstance(done, Err) else Ok(f"Filming with {document.name}")


def _get_shader(context: Context) -> Result[Captured]:
    mesh = _mesh(context)
    if isinstance(mesh, Err):
        return mesh
    material = mesh.value.active_material
    recipe = materials.read_material(material)
    if isinstance(recipe, Err) or material is None:
        return Err(Problem.NOT_FOUND, "Give this mesh a shader from the shader tool first")
    name = material.name

    def take(path: Path) -> bool:
        known = bpy.data.materials.get(name)
        return known is not None and thumbs.picture_of_material(known, path)

    return Ok(Captured(name, recipe.value, take))


def _put_shader(context: Context, document: Document, options: Options) -> Result[str]:
    recipe, meshes = open_as(document, Kind.SHADER, ShaderRecipe), selected(context, "MESH")
    if isinstance(recipe, Err):
        return recipe
    if not meshes:
        return Err(Problem.WRONG_SELECTION, "Select the meshes to put this shader on")
    materials.give_material(meshes, replace(recipe.value, label=document.name))
    return Ok(f"{document.name} is on {len(meshes)} mesh{'es' if len(meshes) > 1 else ''}")


def _get_look(context: Context) -> Result[Captured]:
    look = finishing.read_look(context.scene)
    return look if isinstance(look, Err) else Ok(Captured("My look", look.value, _through_camera(context)))


def _put_look(context: Context, document: Document, options: Options) -> Result[str]:
    look = open_as(document, Kind.LOOK, Look)
    if isinstance(look, Err):
        return look
    done = finishing.apply_look(context.scene, look.value)
    return done if isinstance(done, Err) else Ok(f"{document.name} is on the whole picture")


def _get_board(context: Context) -> Result[Captured]:
    scene = storyboard.board_scene()
    if scene is None:
        return Err(Problem.NOT_FOUND, "There's no storyboard yet")
    board, aspect = storyboard.read_board(scene), scene.render.resolution_x / scene.render.resolution_y
    return Ok(Captured("Storyboard", board, lambda path: thumbs.picture_of_panel(board.panels[0], path, aspect)))


def _put_board(context: Context, document: Document, options: Options) -> Result[str]:
    board = open_as(document, Kind.STORYBOARD, Storyboard)
    if isinstance(board, Err):
        return board
    if not board.value.panels:
        return Err(Problem.INVALID_FILE, "This storyboard is empty")
    scene = storyboard.make_board(context.scene)
    storyboard.write_board(scene, board.value)
    return Ok(f"{len(board.value.panels)} panels loaded")


def _get_edit(context: Context) -> Result[Captured]:
    scene = editing.edit_scene()
    cuts = editing.read_cuts(scene) if scene else None
    return Ok(Captured("Edit", cuts, _no_picture)) if cuts and cuts.clips else Err(Problem.NOT_FOUND, "There's nothing in the edit yet")


def _put_edit(context: Context, document: Document, options: Options) -> Result[str]:
    cuts = open_as(document, Kind.EDIT, CutList)
    return cuts if isinstance(cuts, Err) else editing.write_cuts(editing.make_edit(context.scene), cuts.value)


def _get_render(context: Context) -> Result[Captured]:
    return Ok(Captured("Render settings", rendering.read_preset(context.scene, "Render settings"), _through_camera(context)))


def _put_render(context: Context, document: Document, options: Options) -> Result[str]:
    preset = open_as(document, Kind.RENDER_PRESET, RenderPreset)
    if isinstance(preset, Err):
        return preset
    rendering.apply_preset(context.scene, preset.value)
    return Ok(f"Rendering with {document.name}")


def _get_view(context: Context) -> Result[Captured]:
    return Ok(Captured("Scene view", overview.read_view(context), _through_camera(context)))


def _put_view(context: Context, document: Document, options: Options) -> Result[str]:
    view = open_as(document, Kind.SCENE_VIEW, SceneView)
    if isinstance(view, Err):
        return view
    overview.apply_view(context, view.value)
    return Ok(f"Showing {document.name}")


def _get_effect(context: Context) -> Result[Captured]:
    marked = [o for o in (context.active_object, *context.selected_objects) if o and effects.EFFECT_KEY in o]
    if not marked:
        return Err(Problem.WRONG_SELECTION, "Select an effect first")
    document = recall(marked[0])
    effect = document if isinstance(document, Err) else open_as(document.value, Kind.EFFECT, Effect)
    return effect if isinstance(effect, Err) else Ok(Captured(effect.value.label, effect.value, _of_things([marked[0]])))


def _put_effect(context: Context, document: Document, options: Options) -> Result[str]:
    effect = open_as(document, Kind.EFFECT, Effect)
    if isinstance(effect, Err):
        return effect
    done = effects.add_effect(context, effect.value, selected(context, "MESH"))
    return done if isinstance(done, Err) else Ok(f"{document.name} added")


def _get_textures(context: Context) -> Result[Captured]:
    mesh = _mesh(context)
    if isinstance(mesh, Err):
        return mesh
    material = mesh.value.active_material
    found = texturing.set_of(material) if material else Err(Problem.NOT_FOUND, "This mesh has no material")
    return found if isinstance(found, Err) else Ok(Captured(found.value.name, found.value, _of_things([mesh.value])))


def _put_textures(context: Context, document: Document, options: Options) -> Result[str]:
    found, meshes = open_as(document, Kind.TEXTURE_SET, TextureSet), selected(context, "MESH")
    if isinstance(found, Err):
        return found
    if not meshes:
        return Err(Problem.WRONG_SELECTION, "Select the meshes to put these textures on")
    lost = [name for name in found.value.images.values() if not (Path(found.value.folder) / name).exists()]
    if lost:
        return Err(Problem.NOT_FOUND, f"{lost[0]} isn't in {found.value.folder} any more")
    material = texturing.material_from_set(found.value, any(not m.data.uv_layers for m in meshes), 1.0)
    for mesh in meshes:
        mesh.data.materials.clear()
        mesh.data.materials.append(material)
    return Ok(f"{document.name} is on {len(meshes)} mesh{'es' if len(meshes) > 1 else ''}")


def _get_caches(context: Context) -> Result[Captured]:
    setup = caching.read_ranges(caching.find_caches(context, lambda path: 0))
    return Ok(Captured("Cache ranges", setup, _no_picture)) if setup.ranges else Err(Problem.NOT_FOUND, "There are no caches in this scene")


def _put_caches(context: Context, document: Document, options: Options) -> Result[str]:
    setup = open_as(document, Kind.CACHE_SETUP, CacheSetup)
    if isinstance(setup, Err):
        return setup
    known = {(c.owner, c.slot): c for c in caching.find_caches(context, lambda path: 0)}
    used = [(known[(owner, slot)], first, last) for owner, slot, first, last in setup.value.ranges if (owner, slot) in known]
    for cache, first, last in used:
        caching.set_range(context, cache, first, last)
    return Ok(f"{len(used)} cache ranges set") if used else Err(Problem.INVALID_INPUT, "None of these caches are in this scene")


def _get_mouth(context: Context) -> Result[Captured]:
    face = talking.face_for(context, context.scene.bt.voice_face)
    if face is None or not talking.can_talk(face):
        return Err(Problem.WRONG_SELECTION, "Select a face that has a mouth first")
    library = talking.read_library(face)

    def draw(path: Path) -> bool:
        return thumbs.picture_of_mouths(library, path)

    return Ok(Captured(f"{face.name} mouth", library, draw))


def _put_mouth(context: Context, document: Document, options: Options) -> Result[str]:
    face, library = talking.face_for(context, context.scene.bt.voice_face), open_as(document, Kind.MOUTH_SHAPES, MouthLibrary)
    if face is None:
        return Err(Problem.WRONG_SELECTION, "Select a face first")
    return library if isinstance(library, Err) else talking.write_library(face, library.value)


def _face_rig(context: Context) -> Result[Object]:
    rig = find_rig(context, Role.CHARACTER)
    if isinstance(rig, Err) or expressing.has_expressions(rig.value):
        return rig
    return Err(Problem.WRONG_SELECTION, f"{rig.value.name} has no face to show expressions with yet. Give it one first")


def _get_expressions(context: Context) -> Result[Captured]:
    rig = _face_rig(context)
    if isinstance(rig, Err):
        return rig
    library = expressing.read_expressions(rig.value)

    def draw(path: Path) -> bool:
        return thumbs.picture_of_faces(library, path)

    return Ok(Captured(f"{rig.value.name} expressions", library, draw))


def _put_expressions(context: Context, document: Document, options: Options) -> Result[str]:
    rig, library = _face_rig(context), open_as(document, Kind.EXPRESSIONS, ExpressionLibrary)
    if isinstance(rig, Err):
        return rig
    return library if isinstance(library, Err) else expressing.write_expressions(rig.value, library.value)


def model_things(context: Context) -> tuple[Object, ...]:
    """Return the selected things with everything they need: rigs, meshes and parts."""
    found: dict[str, Object] = {}
    for obj in context.selected_objects:
        rig = next((m.object for m in obj.modifiers if m.type == "ARMATURE" and m.object), None)
        head = rig or obj
        found |= {o.name: o for o in overview.family(context, head)}
        found |= {c.name: c for c in head.children_recursive if get_role(head) not in RIG_ROLES}
    return tuple(found.values())


def _get_model(context: Context) -> Result[Captured]:
    things = model_things(context)
    if not things:
        return Err(Problem.WRONG_SELECTION, "Select what to save first")
    active = context.active_object
    name = active.name if active and active in things else things[0].name
    return Ok(Captured(name, SavedModel("", tuple(o.name for o in things)), _of_things(things)))


type Getter = Callable[[Context], Result[Captured]]
type Putter = Callable[[Context, Document, Options], Result[str]]

HANDLERS: Mapping[Kind, tuple[Getter, Putter]] = {
    Kind.WEIGHTS: (_get_weights, _put_weights),
    Kind.CORRECTIVES: (_get_shapes, _put_shapes),
    Kind.POSE: (_get_pose, _put_pose),
    Kind.CHARACTER_RIG: (_get_rig(Role.CHARACTER), _put_rig(Role.CHARACTER)),
    Kind.VEHICLE_RIG: (_get_rig(Role.VEHICLE), _put_rig(Role.VEHICLE)),
    Kind.PROP_RIG: (_get_rig(Role.PROP), _put_rig(Role.PROP)),
    Kind.ANIMATION: (_get_animation, _put_animation),
    Kind.CONSTRAINTS: (_get_links, _put_links),
    Kind.LIGHT_RIG: (_get_lights, _put_lights),
    Kind.CAMERA_RIG: (_get_camera, _put_camera),
    Kind.SHADER: (_get_shader, _put_shader),
    Kind.LOOK: (_get_look, _put_look),
    Kind.STORYBOARD: (_get_board, _put_board),
    Kind.EDIT: (_get_edit, _put_edit),
    Kind.RENDER_PRESET: (_get_render, _put_render),
    Kind.SCENE_VIEW: (_get_view, _put_view),
    Kind.EFFECT: (_get_effect, _put_effect),
    Kind.TEXTURE_SET: (_get_textures, _put_textures),
    Kind.CACHE_SETUP: (_get_caches, _put_caches),
    Kind.MOUTH_SHAPES: (_get_mouth, _put_mouth),
    Kind.EXPRESSIONS: (_get_expressions, _put_expressions),
}


def capture(context: Context, kind: Kind) -> Result[Captured]:
    """Read something from the scene, ready to save.

    Args:
        context: The current context.
        kind: What to read. Which one is meant comes from the selection.
    """
    if kind is Kind.MODEL:
        return _get_model(context)
    handler = HANDLERS.get(kind)
    return handler[0](context) if handler else Err(Problem.WRONG_KIND, f"Nothing in the scene can be saved as {kind.value}")


def apply(context: Context, document: Document, options: Options, folder: Path) -> Result[str]:
    """Put a saved thing into the scene.

    Args:
        context: The current context.
        document: What was saved.
        options: How to load it.
        folder: The folder the document came from, where a model's .blend file is.
    """
    if document.kind is Kind.MODEL:
        return _add_model(context, document, folder)
    handler = HANDLERS.get(document.kind)
    if handler is None:
        return Err(Problem.WRONG_KIND, f"{document.name} can't be loaded from here")
    return handler[1](context, document, options)


def _add_model(context: Context, document: Document, folder: Path) -> Result[str]:
    model = open_as(document, Kind.MODEL, SavedModel)
    if isinstance(model, Err):
        return model
    path = folder / model.value.file
    if not path.exists():
        return Err(Problem.NOT_FOUND, f"{path.name} should be next to this file, but it isn't")
    wanted = set(model.value.objects)
    with bpy.data.libraries.load(str(path), link=False) as (inside, into):
        into.objects = [name for name in inside.objects if name in wanted]
    added = [obj for obj in into.objects if obj]
    if not added:
        return Err(Problem.INVALID_FILE, f"{document.name} is empty")
    for obj in added:
        context.collection.objects.link(obj)
    heads = [obj for obj in added if obj.parent not in added]
    for obj in heads:
        obj.location = obj.location + context.scene.cursor.location
    activate(context, heads[0], heads[1:])
    return Ok(f"{document.name} added")


def write(captured: Captured, kind: Kind, name: str, folder: Path, target: Path | None = None) -> Result[Path]:
    """Save something to a file.

    Args:
        captured: What to save.
        kind: What it is.
        name: The name to give it.
        folder: Where to save it, under a name that starts with the date.
        target: An exact file to write instead.
    """
    created = now()
    path = target or folder / file_name(kind, name, created)
    value = captured.value
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(value, SavedModel):
            blend = path.with_name(path.name.removesuffix(".json") + ".blend")
            things = {bpy.data.objects[n] for n in value.objects if n in bpy.data.objects}
            bpy.data.libraries.write(str(blend), things, path_remap="ABSOLUTE", fake_user=False, compress=True)
            value = replace(value, file=blend.name)
        # A finished file replaces the old one in a single step, so a crash can't leave half of one.
        partial = path.with_name(f".{path.name}.part")
        partial.write_text(to_text(make_document(kind, name, created, value)), encoding="utf-8")
        partial.replace(path)
    except OSError as error:
        return Err(Problem.UNAVAILABLE, f"Couldn't save: {error.strerror or error}")
    return Ok(path)


def read(path: Path) -> Result[Document]:
    """Read a saved file."""
    try:
        return from_text(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError):
        return Err(Problem.NOT_FOUND, f"{path.name} can't be read")

