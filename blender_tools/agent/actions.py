"""Everything an assistant can do: every button, and what a person would do by hand instead."""

from __future__ import annotations

import inspect
from collections.abc import Callable, Mapping
from types import SimpleNamespace
from typing import Any

import bpy
from bpy.types import Context

from ..core.calls import Action, Arg, Form
from ..core.character import BODIES
from ..core.codec import Json
from ..core.expressions import EXPRESSION_CONTROLS, USUAL_EXPRESSIONS
from ..core.lessons import CHAPTERS
from ..core.mesh_checks import ABOUT
from ..core.mouth import CONTROLS, SOUNDS
from ..core.poses import HAND_POSES
from ..core.prop import PROPS
from ..core.result import Result
from ..core.rig import Layer
from ..core.toolbox import TOOLS
from ..core.vehicle import VEHICLES
from ..ui import animate, build, express, finish, learn, plan, project, rig, settings, talk
from ..ui.base import Button
from .hands import HANDS

type Runner = Callable[[Context, Any], Result[Any]]

# Which tool each button belongs to, in the order a person would use them.
TOOL_BUTTONS: Mapping[str, tuple[str, ...]] = {
    "project": ("project_open", "project_move", "project_save", "project_fit", "project_close"),
    "learn": ("lesson_go", "lesson_turn", "lesson_show", "lesson_film", "lesson_close"),
    "storyboard": ("board_open", "board_close", "board_add", "board_copy", "board_earlier", "board_later", "board_delete", "board_go", "board_shot", "board_film"),
    "scene": ("scene_flag", "scene_isolate", "scene_tidy"),
    "library": ("save", "use", "forget", "export_file", "load_file"),
    "modeling": ("starter", "check", "fix", "recipe", "step"),
    "shaders": ("shader", "layer_add", "layer_remove", "layer_move", "shuffle", "shader_copy"),
    "textures": ("texture_folder", "bake", "find_missing", "shrink"),
    "character": (
        "markers", "both_sides", "build_rig", "cancel_markers", "edit_rig", "attach", "reset_pose", "flip_pose", "key_pose", "hand", "switch_limb",
        "rig_layer", "tidy_weights", "mirror_weights", "auto_fix", "sculpt_fix", "sculpt_done", "sculpt_cancel", "mirror_fixes", "drop_fix",
        "add_mouth", "express", "expression_add", "expression_drop", "expression_pose", "expression_usual",
    ),
    "vehicle": ("drive",),
    "constraints": ("link", "unlink", "grab", "release", "bake_links"),
    "animation": ("motion", "capture", "clean_curves", "calm_curves", "tangent", "between", "time", "hold", "snap_keys", "loop"),
    "voice": ("talk", "mouth_add", "mouth_drop", "mouth_sound", "mouth_pose", "mouth_usual", "mouth_key", "voice_clear"),
    "effects": ("effect", "solid", "pin", "drop_effect"),
    "lights": ("lights", "drop_lights"),
    "cameras": ("camera", "camera_move", "camera_follow", "film_with"),
    "caches": ("cache", "motion_file"),
    "render": ("render_preset", "queue_add", "queue_change", "queue_start"),
    "compositing": ("look",),
    "editor": (
        "edit_open", "edit_close", "edit_folder", "edit_scene", "edit_storyboard", "edit_line_up", "edit_move", "edit_swap", "edit_title", "edit_fades",
    ),
    "export": ("ship_check", "ship"),
}

# Buttons that only turn pages or open windows. An assistant has other ways to do what they're for.
WINDOW_ONLY = frozenset({
    "project_recent", "project_track", "lesson_resume", "scene_select", "scene_group", "scene_page", "library_page", "library_kind", "library_folder", "open_folder", "board_pen", "layer_open", "show", "paint", "voice_open", "mouth_pick", "expression_pick",
})

_ROLES = ("character", "vehicle", "prop")
_STYLES = (*BODIES, *VEHICLES, *PROPS)
# What the buttons' hidden settings mean. The panels fill these in, so Blender itself has no words for them.
MEANING: Mapping[tuple[str, str], tuple[str, tuple[str, ...]]] = {
    ("markers", "role"): ("What kind of rig", _ROLES),
    ("markers", "style"): (f"For a character: {', '.join(BODIES)}. For a vehicle: {', '.join(VEHICLES)}. For a prop: {', '.join(PROPS)}", _STYLES),
    ("edit_rig", "role"): ("What kind of rig", _ROLES),
    ("attach", "role"): ("What kind of rig", _ROLES),
    ("hand", "hand"): ("The hand pose", tuple(HAND_POSES)),
    ("switch_limb", "limb"): ("A limb and its side, such as arm.L; the controls action lists them", ()),
    ("rig_layer", "layer"): ("A group of controls to show or hide", tuple(layer.value for layer in Layer)),
    ("drop_fix", "shape"): ("The corrective shape's name", ()),
    ("fix", "thing"): ("The mesh to fix. Leave out to fix everything the last check found", ()),
    ("fix", "trouble"): ("The one problem to fix on that mesh", tuple(t.value for t in ABOUT)),
    ("scene_flag", "role"): ("Change everything of this kind", ("character", "vehicle", "prop", "geometry", "effect", "light", "camera", "helper")),
    ("scene_flag", "thing"): ("Or change just this one thing", ()),
    ("scene_flag", "flag"): ("What to change: hide it, whether it renders, or lock it", ("hide", "render", "lock")),
    ("scene_flag", "on"): ("True to hide, to render, or to lock", ()),
    ("project_open", "directory"): ("The project's folder. It's made if it isn't there", ()),
    ("project_move", "directory"): ("The new folder", ()),
    ("lesson_go", "chapter"): ("The chapter to start. Everything before it is made for you, in a new file", tuple(c.key for c in CHAPTERS)),
    ("lesson_turn", "by"): ("1 for the next step, -1 for the one before", ()),
    ("board_go", "index"): ("The panel, counted from 0", ()),
    ("use", "path"): ("The saved file; the library action lists them", ()),
    ("forget", "path"): ("The saved file to delete for good", ()),
    ("save", "kind"): ("What to save, from the selection or the scene", ()),
    ("export_file", "kind"): ("What to save, from the selection or the scene", ()),
    ("export_file", "filepath"): ("The file to write", ()),
    ("load_file", "filepath"): ("The file to load", ()),
    ("texture_folder", "directory"): ("The folder with the images", ()),
    ("find_missing", "directory"): ("The folder to look in", ()),
    ("edit_folder", "directory"): ("The folder with image sequences, movies and sounds", ()),
    ("edit_swap", "directory"): ("The folder with the rendered frames", ()),
    ("edit_move", "by"): ("-1 for earlier, 1 for later", ()),
    ("bake", "swap"): ("Also use the baked images in place of the shader", ()),
    ("step", "amount"): ("How much, in the step's own terms; -1 for the usual", ()),
    ("layer_remove", "index"): ("The layer, counted from the bottom, from 0", ()),
    ("layer_move", "index"): ("The layer, counted from the bottom, from 0", ()),
    ("layer_move", "by"): ("-1 for down, 1 for up", ()),
    ("film_with", "rig"): ("The camera rig's name", ()),
    ("film_with", "cut"): ("Cut to it on the current frame instead of only looking through it", ()),
    ("cache", "owner"): ("The thing it belongs to. Leave out for every cache", ()),
    ("cache", "slot"): ("Which of its caches; the caches action lists them", ()),
    ("cache", "on"): ("True to bake, false to clear", ()),
    ("motion_file", "live"): ("True to go back to the live rig", ()),
    ("queue_add", "still"): ("Only the current frame", ()),
    ("queue_add", "every"): ("One job for each camera", ()),
    ("queue_add", "edit"): ("The final cut", ()),
    ("queue_change", "index"): ("The job, counted from 0", ()),
    ("queue_change", "change"): ("What to do with it", ("stop", "again", "remove")),
    ("add_mouth", "style"): ("simple makes lips, teeth, a tongue and eyes, for a face without a mouth. own rigs the mouth the mesh already has", ("simple", "own")),
    **{(button, "shape"): ("The mouth shape's name; read the kind mouth_shapes to see them all", ()) for button in ("mouth_drop", "mouth_pose", "mouth_key")},
    **{(button, "name"): ("The expression's name; read the kind expressions to see them all", ()) for button in ("expression_drop", "expression_pose")},
    ("express", "name"): (f"Usually one of {', '.join(USUAL_EXPRESSIONS.names)}. Leave out to go back to rest", ()),
    ("expression_add", "name"): ("What to call it", ()),
    ("expression_add", "like"): ("One to start from. Leave out to start from the face at rest", ()),
    ("mouth_add", "name"): ("What to call it", ()),
    ("mouth_add", "like"): ("A shape to start from. Leave out to start from the mouth at rest", ()),
    ("mouth_sound", "sound"): ("; ".join(f"{key}: {sound.letters} as in {sound.word}" for key, sound in SOUNDS.items()), tuple(SOUNDS)),
    ("mouth_sound", "shape"): ("The mouth shape that should be used for it. Leave out to have the mouth rest", ()),
    ("time", "shift"): ("Frames to move keys by", ()),
}
_CAN_SKIP = frozenset({
    ("fix", "thing"), ("fix", "trouble"), ("scene_flag", "role"), ("scene_flag", "thing"), ("cache", "owner"), ("cache", "slot"),
    ("queue_change", "index"), ("mouth_add", "like"), ("mouth_sound", "shape"), ("express", "name"), ("expression_add", "like"),
})
_FORMS: Mapping[str, Form] = {
    "BoolProperty": Form.SWITCH, "IntProperty": Form.WHOLE, "FloatProperty": Form.NUMBER, "StringProperty": Form.TEXT, "EnumProperty": Form.TEXT,
}
_PLUMBING = frozenset({"filter_glob", "filter_folder", "tip"})
_EMPTY: Mapping[Form, Json] = {Form.SWITCH: False, Form.WHOLE: 0, Form.NUMBER: 0.0, Form.TEXT: ""}


def _arg(owner: str, name: str, prop: Any) -> Arg:
    """Describe one of a button's settings from the way it was declared."""
    words, form = prop.keywords, _FORMS[prop.function.__name__]
    tip, choices = MEANING.get((owner, name), ("", ()))
    items = words.get("items")
    if items:
        choices = tuple(item[0] for item in (items(None, bpy.context) if callable(items) else items))
        labels = [f"{key}: {hint or label}" for key, label, hint in (items(None, bpy.context) if callable(items) else items) if hint]
        tip = tip or words.get("description") or words.get("name", "")
        tip = f"{tip}. {'; '.join(labels)}".strip(". ") if labels else tip
    usual = words.get("default", choices[0] if items and choices and not callable(items) else _EMPTY[form])
    needed = form is Form.TEXT and "default" not in words and (owner, name) not in _CAN_SKIP and (owner, name) != ("save", "name")
    said = tip or words.get("description") or words.get("name") or ("Which one" if choices else "")
    return Arg(name, form, said, usual, needed, choices, words.get("min"), words.get("max"))


def _button_action(tool: str, button: Button) -> Action:
    args = tuple(_arg(button.name, name, prop) for name, prop in button.props.items() if name not in _PLUMBING)
    return Action(button.name, tool, button.tip, args, button.undo)


def buttons() -> dict[str, Button]:
    """Return every button of every panel, by name."""
    return {cls.bt_button.name: cls.bt_button for part in (learn, project, plan, build, rig, express, animate, talk, finish) for cls in part.OPERATORS}


def actions() -> dict[str, Action]:
    """Return everything an assistant can do, tool by tool.

    It's worked out again each time, because some choices, such as the names of
    scenes, depend on the open file.
    """
    known, found = buttons(), {hand.action.name: hand.action for hand in HANDS.values() if hand.action.tool not in TOOLS}
    for tool in TOOLS:
        for name in TOOL_BUTTONS.get(tool, ()):
            if name not in HANDS:
                found[name] = _button_action(tool, known[name])
        found |= {hand.action.name: hand.action for hand in HANDS.values() if hand.action.tool == tool}
    return found


def runner(name: str) -> Runner:
    """Return what does an action's work."""
    return HANDS[name].run if name in HANDS else buttons()[name].run


def told(args: Mapping[str, Json]) -> SimpleNamespace:
    """Return an action's arguments the way buttons read them."""
    return SimpleNamespace(**args)


# Settings of the panels that are really notes the panels keep for themselves.
_NOTES = frozenset({
    "tool", "project", "project_for", "findings", "concerns", "render_queue", "scene_group", "scene_page", "scene_sort", "scene_words", "library_words", "library_kind", "library_page", "shader_layer",
    "onion", "tone", "pen", "voice_file", "voice_face", "voice_start", "voice_strength", "mouth_shape", "mouth_name", *(f"mouth_{name}" for name in CONTROLS),
    "expression", "expression_name", "expression_use", "expression_amount", "expression_frames", *(f"expression_{name}" for name in EXPRESSION_CONTROLS),
})


def panel_settings() -> tuple[Arg, ...]:
    """Return the panels' settings that change what actions do. A step sets them with `set`."""
    found = []
    for name, prop in inspect.get_annotations(settings.BT_Settings, eval_str=True).items():
        if name not in _NOTES:
            found.append(_arg("set", name, prop))
    return tuple(found)
