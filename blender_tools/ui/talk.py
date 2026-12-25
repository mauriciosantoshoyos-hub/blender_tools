"""Voice to mouth shapes: open a recording, pick a face, and it speaks."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from bpy.props import StringProperty
from bpy.types import Context, Object, UILayout

from ..core.document import Kind
from ..core.face_picture import draw_mouth
from ..core.mouth import CONTROLS, SOUNDS, USUAL, MouthLibrary, MouthShape, add_shape, drop_shape, give_sound, words_for
from ..core.result import Err, Ok, Problem, Result
from ..shell import talking
from .base import big, note, operator, save_row, section, shelf_strip
from .express import draw_no_face
from .pictures import session

_NO_FACE = Err(Problem.WRONG_SELECTION, "Pick a face first. Any rig from the Character tool works")


def _face(context: Context) -> Object | None:
    return talking.face_for(context, context.scene.bt.voice_face)


def _open(context: Context, op: Any) -> Result[str]:
    sound = talking.open_sound(op.filepath)
    if isinstance(sound, Err):
        return sound
    context.scene.bt.voice_file = op.filepath
    return Ok(f"{Path(op.filepath).name}: {sound.value.seconds:.1f} seconds")


def _talk(context: Context, op: Any) -> Result[str]:
    face, settings = _face(context), context.scene.bt
    if face is None:
        return _NO_FACE
    if not settings.voice_file:
        return Err(Problem.NOT_FOUND, "Open a WAV file first")
    return talking.talk(context, face, settings.voice_file, settings.voice_start, settings.voice_strength)


def _clear(context: Context, op: Any) -> Result[str]:
    face = _face(context)
    return talking.quiet(context, face) if face else _NO_FACE


def _talker(context: Context) -> Result[Object]:
    face = _face(context)
    if face is None:
        return _NO_FACE
    return Ok(face) if talking.can_talk(face) else Err(Problem.WRONG_SELECTION, f"{face.name} has no mouth yet. Give it one first")


def _change(context: Context, change: Any, show: Any = None) -> Result[str]:
    """Change a face's mouth shapes, then show one of them."""
    face = _talker(context)
    if isinstance(face, Err):
        return face
    library = change(talking.read_library(face.value))
    done = library if isinstance(library, Err) else talking.write_library(face.value, library.value)
    if isinstance(done, Err):
        return done
    if show:
        context.scene.bt.mouth_shape = show(library.value)
        talking.show_shape(face.value, context.scene.bt.mouth_shape)
    return Ok("")


def _pick(context: Context, op: Any) -> Result[str]:
    face, settings = _talker(context), context.scene.bt
    if isinstance(face, Err):
        return face
    # Pressing the open shape again closes it, and gives the face back to its animation.
    settings.mouth_shape = "" if settings.mouth_shape == op.shape else op.shape
    talking.show_shape(face.value, settings.mouth_shape)
    if not settings.mouth_shape:
        talking.let_go(context.scene)
        context.scene.frame_set(context.scene.frame_current)
    return Ok("")


def _add(context: Context, op: Any) -> Result[str]:
    return _change(context, lambda library: add_shape(library, op.name, op.like), lambda library: library.names[-1])


def _drop(context: Context, op: Any) -> Result[str]:
    return _change(context, lambda library: drop_shape(library, op.shape), lambda library: "")


def _sound(context: Context, op: Any) -> Result[str]:
    done = _change(context, lambda library: give_sound(library, op.sound, op.shape))
    if isinstance(done, Err):
        return done
    said = f"{SOUNDS[op.sound].letters} as in {SOUNDS[op.sound].word}"
    return Ok(f"{said} uses {op.shape or 'the mouth at rest'} now. Press Speak again to use it")


def _pose(context: Context, op: Any) -> Result[str]:
    face = _talker(context)
    return face if isinstance(face, Err) else talking.take_pose(face.value, op.shape)


def _usual(context: Context, op: Any) -> Result[str]:
    done = _change(context, lambda library: Ok(USUAL), lambda library: "")
    return done if isinstance(done, Err) else Ok("The usual eight shapes are back")


def _key(context: Context, op: Any) -> Result[str]:
    face = _talker(context)
    if isinstance(face, Err):
        return face
    context.scene.bt.mouth_shape = ""
    return talking.key_shape(context, face.value, op.shape)


def draw_voice(layout: UILayout, context: Context) -> None:
    """Draw the voice tool."""
    settings, face = context.scene.bt, _face(context)
    row = layout.row(align=True)
    row.scale_y = 1.3
    row.operator("bt.voice_open", text=Path(settings.voice_file).name or "Open a WAV", icon="FILE_SOUND")
    layout.prop(settings, "voice_face", text="", icon="USER")
    if face is None:
        note(layout, "Pick who speaks. Rig them with the Character tool first" if not talking.find_faces(context) else "Pick who speaks")
        return
    if settings.voice_face is None:
        note(layout, f"{face.name} will speak")
    if not talking.can_talk(face):
        draw_no_face(layout, face)
        return
    big(layout).operator("bt.talk", text="Speak", icon="PLAY_SOUND")
    if body := section(layout, "voice_timing", "Timing and strength", True):
        body.prop(settings, "voice_start")
        body.prop(settings, "voice_strength", slider=True)
        body.operator("bt.voice_clear", text="Remove mouth keys", icon="TRASH")
    if body := section(layout, "voice_shapes", "Mouth shapes"):
        library = talking.read_library(face)
        _draw_shapes(body, library, settings.mouth_shape)
        shape = library.find(settings.mouth_shape)
        if shape:
            _draw_shape(body.box(), face, library, shape, settings)
    if body := section(layout, "voice_sets", "Your sets", True):
        shelf_strip(body, context, Kind.MOUTH_SHAPES, "Sets of mouth shapes you save show up here")
        body.operator("bt.mouth_usual", text="Back to the usual eight", icon="LOOP_BACK")
    save_row(layout, Kind.MOUTH_SHAPES, "mouth shapes")


def _picture(shape: MouthShape) -> int:
    # Its name and sounds don't change what it looks like, so they're left out.
    look = tuple(getattr(shape, name) for name in CONTROLS), tuple(sorted(shape.nudges.items()))
    return session().drawing(f"mouth {shape.name}", look, lambda: draw_mouth(shape))


def _draw_shapes(layout: UILayout, library: MouthLibrary, current: str) -> None:
    """Every shape as a picture, its name, and words that need it."""
    grid = layout.grid_flow(row_major=True, columns=3, even_columns=True, even_rows=True, align=False)
    for shape in library.shapes:
        cell = grid.column(align=True)
        cell.template_icon(icon_value=_picture(shape), scale=3.4)
        cell.operator("bt.mouth_pick", text=shape.name, depress=shape.name == current).shape = shape.name
        words = cell.column()
        words.alignment, words.active, words.scale_y = "CENTER", False, 0.8
        words.label(text=words_for(shape, 2))
    add = layout.operator("bt.mouth_add", text="New shape", icon="ADD")
    add.name, add.like = "New", current


def _draw_shape(layout: UILayout, face: Object, library: MouthLibrary, shape: MouthShape, settings: Any) -> None:
    """The open shape: its name, its sounds, and what it looks like."""
    row = layout.row(align=True)
    row.prop(settings, "mouth_name", text="")
    row.operator("bt.mouth_key", text="", icon="KEY_HLT").shape = shape.name
    row.operator("bt.mouth_drop", text="", icon="TRASH").shape = shape.name
    row.operator("bt.mouth_pick", text="", icon="X").shape = shape.name
    layout.label(text="Used for these sounds")
    _draw_sounds(layout, shape.sounds, "", True)
    if body := section(layout, "voice_other_sounds", "Give it another sound", True):
        _draw_sounds(body, tuple(s for s in SOUNDS if s not in shape.sounds), shape.name, False)
    if face.type != "ARMATURE":
        note(layout, "This face's shapes are its shape keys. Sculpt them to change how they look")
        return
    column = layout.column(align=True)
    for name in CONTROLS:
        column.prop(settings, f"mouth_{name}", slider=True)
    layout.operator("bt.mouth_pose", text="Use the lips as I posed them", icon="POSE_HLT").shape = shape.name


def _draw_sounds(layout: UILayout, sounds: tuple[str, ...], give_to: str, on: bool) -> None:
    grid = layout.grid_flow(row_major=True, columns=3, even_columns=True, align=True)
    for key in sounds:
        button = grid.operator("bt.mouth_sound", text=f"{SOUNDS[key].letters}  ({SOUNDS[key].word})", depress=on)
        button.sound, button.shape = key, give_to


def _hidden(name: str) -> dict[str, Any]:
    return {name: StringProperty(options={"HIDDEN"})}


OPERATORS = (
    operator("voice_open", "Open a WAV", "Pick the recording to speak", _open, pick="*.wav"),
    operator("talk", "Speak", "Hear the mouth shapes in the recording and key them. It replaces the mouth keys this face had, and nothing else", _talk),
    operator("voice_clear", "Remove mouth keys", "Take this face's mouth keys and its recording away", _clear),
    operator("mouth_pick", "Mouth shape", "Show this shape on the face, and change it. Press it again when you're done", _pick, _hidden("shape")),
    operator("mouth_add", "New shape", "Add a mouth shape, starting from the open one", _add, {**_hidden("name"), **_hidden("like")}),
    operator("mouth_drop", "Delete shape", "Delete this mouth shape and its keys. Its sounds leave the mouth at rest", _drop, _hidden("shape")),
    operator("mouth_sound", "Sound", "Choose which mouth shape this sound uses. Pressing one of the open shape's own sounds takes it away", _sound, {**_hidden("sound"), **_hidden("shape")}),
    operator("mouth_pose", "Use my pose", "Move the lip and jaw controls by hand first. This makes the shape look like that, and puts the controls back", _pose, _hidden("shape")),
    operator("mouth_usual", "Usual shapes", "Go back to the eight shapes every face starts with", _usual),
    operator("mouth_key", "Key here", "Key this mouth shape on the current frame", _key, _hidden("shape")),
)
DRAWS = {"voice": draw_voice}
