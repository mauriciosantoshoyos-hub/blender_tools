"""Turn a recording into keyed mouth shapes."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence, Set
from dataclasses import replace
from functools import cache
from pathlib import Path

import bpy
import numpy as np
from bpy.types import Context, Object, Scene, Strip

from ..core.character import CharacterRig, build_character, jaw_reach
from ..core.curves import Sample
from ..core.document import Kind, from_text, make_document, open_as, to_text
from ..core.lips import LIP_BONES, TONGUE, eye_size, place_of
from ..core.mouth import USUAL, MouthLibrary, check_library, find_beats, find_holds, match_keys, recipe_for, tracks
from ..core.result import Err, Ok, Problem, Result
from ..core.rig import DEFORM
from ..core.vectors import Vec3, add, distance
from ..core.voice import Sound, SpeechModel, listen, read_wav
from .common import Role, get_role, now, recall, remember, vec
from .curve_tools import bag_of, curves_of, put_samples
from .faces import has_mouth
from .posing import refresh
from .rig_builder import update_sliders

VOICE_KEY = "bt_voice"
SHAPES_KEY = "bt_mouth_shapes"
HELD_KEY = "bt_held"
LIPS = tuple(name.removeprefix(DEFORM) for name in LIP_BONES)
_MODEL = Path(__file__).resolve().parents[1] / "data" / "speech.npz"


# The model never changes, and reading it takes longer than using it on a short recording.
@cache
def speech_model() -> SpeechModel:
    """Return what these tools know about how speech sounds."""
    with np.load(_MODEL) as file:
        # Shares are stored as steps of this size below zero.
        step = np.float32(-1024.0 * np.log(1.0001))
        return SpeechModel(
            tuple(str(name) for name in file["phones"]), file["means"].astype(np.float32), file["spreads"].astype(np.float32),
            file["shares"].astype(np.float32) * step, file["stay"], file["leave"], file["follows"],
        )


def shape_keys(obj: Object) -> tuple[str, ...]:
    """Return the names of a mesh's shape keys, without the one at rest."""
    keys = obj.data.shape_keys if obj.type == "MESH" else None
    return tuple(k.name for k in keys.key_blocks[1:]) if keys else ()


def is_face(obj: Object) -> bool:
    """Whether something can talk, or could once it has a mouth."""
    return get_role(obj) is Role.CHARACTER or (obj.type == "ARMATURE" and has_mouth(obj)) or match_keys(shape_keys(obj)) is not None


def can_talk(obj: Object) -> bool:
    """Whether something has mouth shapes right now."""
    return has_mouth(obj) if obj.type == "ARMATURE" else match_keys(shape_keys(obj)) is not None


# The shapes a face has


def read_plan(rig: Object) -> Result[CharacterRig]:
    """Return what a character rig was built from."""
    document = recall(rig)
    return document if isinstance(document, Err) else open_as(document.value, Kind.CHARACTER_RIG, CharacterRig)


def read_library(face: Object) -> MouthLibrary:
    """Return a face's mouth shapes. A new face has the usual ones."""
    if face.type == "ARMATURE":
        plan = read_plan(face)
        return MouthLibrary(plan.value.shapes) if isinstance(plan, Ok) and plan.value.shapes else USUAL
    text = face.get(SHAPES_KEY)
    document = from_text(text) if isinstance(text, str) else None
    library = open_as(document.value, Kind.MOUTH_SHAPES, MouthLibrary) if isinstance(document, Ok) else None
    return library.value if isinstance(library, Ok) else USUAL


def write_library(face: Object, library: MouthLibrary, renamed: Mapping[str, str] | None = None) -> Result[str]:
    """Give a face a set of mouth shapes. Animation it already has uses the new shapes right away.

    Args:
        face: A rig with a mouth, or a mesh with mouth shape keys.
        library: The shapes.
        renamed: New names by old name, so keys follow their shape.
    """
    sound = check_library(library)
    if isinstance(sound, Err):
        return sound
    if face.type != "ARMATURE":
        face[SHAPES_KEY] = to_text(make_document(Kind.MOUTH_SHAPES, face.name, now(), library))
        return Ok(f"{len(library.shapes)} mouth shapes are on {face.name}")
    plan = read_plan(face)
    if isinstance(plan, Err) or not has_mouth(face):
        return Err(Problem.WRONG_SELECTION, f"{face.name} has no mouth yet. Give it one first")
    done = replan(face, replace(plan.value, shapes=library.shapes), "mouth", renamed or {})
    return done if isinstance(done, Err) else Ok(f"{len(library.shapes)} mouth shapes are on {face.name}")


def replan(rig: Object, plan: CharacterRig, owner: str, renamed: Mapping[str, str]) -> Result[None]:
    """Change what a control's sliders do. Its pose and keys stay; keys of sliders that are gone go too.

    Args:
        rig: The rig.
        plan: Its layout, with the new shapes or expressions.
        owner: The control the sliders are on.
        renamed: New slider names by old name.
    """
    spec = build_character(plan)
    if isinstance(spec, Err):
        return spec
    control, old = rig.pose.bones[owner], sliders(rig, owner)
    values = {renamed.get(name, name): float(control[name]) for name in old}
    curves = {curve.data_path: curve for curve in curves_of(rig)}
    moved = [(curves[slider_path(owner, a)], slider_path(owner, b)) for a, b in renamed.items() if slider_path(owner, a) in curves]
    remember(rig, Kind.CHARACTER_RIG, plan)
    update_sliders(rig, spec.value, owner)
    for curve, path in moved:
        curve.data_path = path
    drop_curves(rig, {slider_path(owner, name) for name in values if name not in control})
    # New drivers make Blender play this frame's animation again, which would hide the shape being worked on.
    refresh(rig)
    for name, value in values.items():
        if name in control:
            control[name] = value
    refresh(rig)
    return Ok(None)


def slider_path(owner: str, slider: str) -> str:
    """Return the animation path of a slider."""
    return f'pose.bones["{owner}"]["{slider}"]'


def sliders(rig: Object, owner: str) -> tuple[str, ...]:
    """Return the names of a control's sliders."""
    return tuple(name for name, value in rig.pose.bones[owner].items() if isinstance(value, float) and not name.startswith("bt_"))


def drop_curves(owner: object, paths: Set[str]) -> int:
    """Remove some curves, and return how many there were."""
    bag = bag_of(owner)
    found = [curve for curve in bag.fcurves if curve.data_path in paths] if bag else []
    for curve in found:
        bag.fcurves.remove(curve)  # type: ignore[union-attr]  # nothing is found without a bag
    return len(found)


def hold(face: Object, on: bool) -> None:
    """Pause the animation of a face's sliders, so a shape can be looked at and changed, or let it go on.

    Args:
        face: A face that can talk.
        on: Whether to pause it.
    """
    rig = face.type == "ARMATURE"
    keys = () if rig else {key for parts in recipe_for(read_library(face), shape_keys(face)).values() for key in parts}
    paths = {f'key_blocks["{key}"].value' for key in keys}
    for curve in curves_of(face if rig else face.data.shape_keys):
        if curve.data_path.startswith(('pose.bones["mouth"]["', 'pose.bones["expression"]["')) or curve.data_path in paths:
            curve.mute = on
    if on:
        face[HELD_KEY] = bpy.context.scene.frame_current
    elif HELD_KEY in face:
        del face[HELD_KEY]


def let_go(scene: Scene) -> None:
    """Close any open mouth shape or expression and give the faces back to their animation."""
    settings = scene.bt
    if not settings.mouth_shape and not settings.expression:
        return
    settings.mouth_shape = settings.expression = ""
    for face in [obj for obj in scene.objects if HELD_KEY in obj]:
        hold(face, False)
        for hub in ("mouth", "expression") if face.type == "ARMATURE" else ():
            for slider in sliders(face, hub):
                face.pose.bones[hub][slider] = 0.0


def time_moved(scene: Scene) -> None:
    """Let go of faces when the frame changes, so a paused one never spoils the playback."""
    # Blender also says so when it plays the same frame again, which happens while a shape is being changed.
    if any(obj.get(HELD_KEY, scene.frame_current) != scene.frame_current for obj in scene.objects):
        let_go(scene)


def show_shape(face: Object, name: str) -> None:
    """Hold one mouth shape on a face and let go of the others.

    Args:
        face: A face that can talk.
        name: The shape, or nothing for the mouth at rest.
    """
    hold(face, bool(name))
    if face.type == "ARMATURE":
        control = face.pose.bones["mouth"]
        for slider in sliders(face, "mouth"):
            control[slider] = float(slider == name)
        refresh(face)
        return
    recipe = recipe_for(read_library(face), shape_keys(face))
    for key in {key for parts in recipe.values() for key in parts}:
        face.data.shape_keys.key_blocks[key].value = recipe.get(name, {}).get(key, 0.0)


def take_pose(face: Object, name: str) -> Result[str]:
    """Make a mouth shape look the way the lips and jaw have been moved by hand, then put those controls back.

    Args:
        face: A rig with a mouth, showing the shape.
        name: The shape to change.
    """
    library, plan = read_library(face), read_plan(face)
    shape = library.find(name)
    if face.type != "ARMATURE" or isinstance(plan, Err):
        return Err(Problem.WRONG_SELECTION, "Only rigs from the Character tool have lips to pose. Sculpt this mesh's shape keys instead")
    if shape is None:
        return Err(Problem.NOT_FOUND, "Pick a mouth shape first")
    nudges, drop = posed(face, plan.value, LIPS, "mouth", shape.nudges, shape.drop)
    if not moved_by_hand(shape.nudges, nudges, shape.drop, drop):
        return Err(Problem.INVALID_INPUT, "Move the lips or the jaw first. They're the small controls around the mouth")
    done = write_library(face, MouthLibrary(tuple(replace(s, drop=drop, nudges=nudges) if s.name == name else s for s in library.shapes)))
    if isinstance(done, Err):
        return done
    rest(face, (*LIPS, "mouth", "jaw"))
    return Ok(f"{name} looks like this now")


def posed(rig: Object, plan: CharacterRig, controls: Sequence[str], hub: str, nudges: Mapping[str, Vec3], drop: float) -> tuple[dict[str, Vec3], float]:
    """Return a shape's nudges and jaw with what was moved by hand added.

    Args:
        rig: The rig.
        plan: Its layout.
        controls: The controls that count.
        hub: The control whose own place moves them all.
        nudges: The shape's nudges so far.
        drop: How far the shape opens the jaw so far.
    """
    none: Vec3 = (0.0, 0.0, 0.0)
    half, eye, bones, reach = place_of(plan.markers).half, eye_size(plan.markers), rig.pose.bones, jaw_reach(plan.markers)
    found: dict[str, Vec3] = {}
    for name in controls:
        # The jaw's hinge doesn't move the tongue's rest place, and the hub only carries what lies on the skin.
        whole = none if name == TONGUE else vec(bones["mouth" if hub == "mouth" or name in LIPS else hub].location)
        moved, unit = add(vec(bones[name].location), whole), half if name in LIPS else eye
        # These bones face forward, so left, up and forward are -X, Z and Y.
        total = add(nudges.get(name, none), (-moved[0] / unit, moved[2] / unit, moved[1] / unit))
        if max(map(abs, total)) > 1e-4:
            found[name] = total
    turned = bones["jaw"].rotation_quaternion.to_euler("XYZ").x
    return found, max(0.0, math.tan(math.atan2(drop, reach) - turned) * reach) if abs(turned) > 1e-5 else drop


def moved_by_hand(old: Mapping[str, Vec3], new: Mapping[str, Vec3], drop: float, dropped: float) -> bool:
    """Whether posing by hand changed anything."""
    none: Vec3 = (0.0, 0.0, 0.0)
    return abs(drop - dropped) > 1e-4 or any(distance(old.get(n, none), new.get(n, none)) > 1e-4 for n in {*old, *new})


def rest(rig: Object, controls: Sequence[str]) -> None:
    """Put some controls back where they rest."""
    for name in controls:
        rig.pose.bones[name].location = (0.0, 0.0, 0.0)
        rig.pose.bones[name].rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
    refresh(rig)


def key_shape(context: Context, face: Object, name: str) -> Result[str]:
    """Key one mouth shape on the current frame, for fixing or doing lip sync by hand."""
    library = read_library(face)
    if library.find(name) is None:
        return Err(Problem.NOT_FOUND, "Pick a mouth shape first")
    show_shape(face, name)
    hold(face, False)
    if face.type == "ARMATURE":
        for slider in library.names:
            face.pose.bones["mouth"].keyframe_insert(f'["{slider}"]', group="Mouth")
    else:
        for key in {key for parts in recipe_for(library, shape_keys(face)).values() for key in parts}:
            face.data.shape_keys.key_blocks[key].keyframe_insert("value", group="Mouth")
    return Ok(f"{name} on frame {context.scene.frame_current}")


# Speaking

def find_faces(context: Context) -> tuple[Object, ...]:
    """Return everything in the scene with a face, the ones that can talk first."""
    return tuple(sorted((o for o in context.scene.objects if is_face(o)), key=lambda o: (not can_talk(o), o.name)))


def face_for(context: Context, chosen: Object | None) -> Object | None:
    """Return the face to work on: the chosen one, the selected one, or the only one."""
    if chosen and chosen.name in context.scene.objects and is_face(chosen):
        return chosen
    faces, active = find_faces(context), context.view_layer.objects.active
    if active in faces:
        return active
    if active and active.type == "MESH" and active.find_armature() in faces:
        return active.find_armature()
    return faces[0] if len(faces) == 1 else None


def open_sound(path: str) -> Result[Sound]:
    """Read a WAV file from disk."""
    file = Path(bpy.path.abspath(path))
    if not file.is_file():
        return Err(Problem.NOT_FOUND, f"{file.name or 'The recording'} isn't there. Open a WAV file first")
    return read_wav(file.read_bytes())


def talk(context: Context, face: Object, path: str, first: int, strength: float) -> Result[str]:
    """Key a face's mouth to a recording, and put the recording on the timeline.

    Doing it again for the same face replaces the mouth keys it had, and
    nothing else.

    Args:
        context: The current context.
        face: A rig with a mouth, or a mesh with mouth shape keys.
        path: The WAV file.
        first: The frame the recording starts on.
        strength: 1 for normal speech, less to mumble, more to overdo it.
    """
    if not can_talk(face):
        return Err(Problem.WRONG_SELECTION, f"{face.name} has no mouth yet. Give it one first")
    sound = open_sound(path)
    if isinstance(sound, Err):
        return sound
    phones = listen(sound.value, speech_model())
    if isinstance(phones, Err):
        return phones
    render = context.scene.render
    fps = render.fps / render.fps_base
    library = read_library(face)
    let_go(context.scene)
    beats = find_beats(phones.value, library, fps, strength)
    holds = find_holds(beats, fps, first)
    if not any(beat.shape for beat in beats):
        return Err(Problem.NOT_FOUND, "There's no speech in this recording")
    _key(face, tracks(holds, recipe_for(library, None if face.type == "ARMATURE" else shape_keys(face))))
    strip = _play(context, face, path, first)
    context.scene.frame_end = max(context.scene.frame_end, int(strip.right_handle) - 1)
    refresh(face)
    count = sum(1 for beat in beats if beat.shape)
    return Ok(f"{face.name} speaks: {count} mouth shapes over {sound.value.seconds:.1f} seconds")


def _key(face: Object, keys: Mapping[str, Sequence[Sample]]) -> None:
    rig = face.type == "ARMATURE"
    owner = face if rig else face.data.shape_keys
    for name, samples in keys.items():
        if rig:
            target, path, full = face.pose.bones["mouth"], f'["{name}"]', slider_path("mouth", name)
        else:
            target = owner.key_blocks[name]
            path, full = "value", target.path_from_id("value")
            # A strong voice may ask for more than a full shape key.
            target.slider_max = max(target.slider_max, *(value for _, value in samples))
        target.keyframe_insert(path, frame=samples[0][0], group="Mouth")
        put_samples(next(c for c in curves_of(owner) if c.data_path == full), samples)


def _play(context: Context, face: Object, path: str, first: int) -> Strip:
    """Put the recording on the timeline, in place of the one this face had."""
    scene = context.scene
    strips = (scene.sequence_editor or scene.sequence_editor_create()).strips
    for old in [s for s in strips if s.get(VOICE_KEY) == face.name]:
        strips.remove(old)
    taken = {s.channel for s in strips}
    channel = next(i for i in range(1, len(taken) + 2) if i not in taken)
    strip = strips.new_sound(Path(path).stem, path, channel, first)
    strip[VOICE_KEY] = face.name
    # Without this, slow playback drifts away from the sound and good lip sync looks wrong.
    scene.sync_mode = "AUDIO_SYNC"
    return strip


def quiet(context: Context, face: Object) -> Result[str]:
    """Take a face's mouth keys and its recording away."""
    rig = face.type == "ARMATURE"
    owner = face if rig else face.data.shape_keys
    keys = {key for parts in recipe_for(read_library(face), None if rig else shape_keys(face)).values() for key in parts}
    if not drop_curves(owner, {slider_path("mouth", key) if rig else owner.key_blocks[key].path_from_id("value") for key in keys}):
        return Err(Problem.NOT_FOUND, f"{face.name} has no mouth keys")
    show_shape(face, "")
    editor = context.scene.sequence_editor
    for strip in [s for s in editor.strips if s.get(VOICE_KEY) == face.name] if editor else ():
        editor.strips.remove(strip)
    refresh(face)
    return Ok("Mouth keys removed")
