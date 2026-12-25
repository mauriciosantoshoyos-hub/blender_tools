"""One press is one undo step, and undo puts everything back exactly."""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from pathlib import Path

import bpy
import numpy as np
import pytest


def fingerprint() -> dict[str, str]:
    """Sum up everything in the file, so any difference shows."""
    marks: dict[str, str] = {}
    for obj in bpy.data.objects:
        parts = [obj.type, str([round(v, 5) for row in obj.matrix_basis for v in row]), str(sorted(m.name for m in obj.modifiers)), str(obj.hide_render)]
        parts += [str(sorted(c.name for c in obj.users_collection)), str([c.name for c in obj.constraints]), str(sorted(obj.keys()))]
        if obj.type == "MESH":
            points = np.empty(len(obj.data.vertices) * 3, dtype=np.float32)
            obj.data.vertices.foreach_get("co", points)
            weights = [(g.group, round(g.weight, 5)) for v in list(obj.data.vertices)[::37] for g in v.groups]
            keys = obj.data.shape_keys
            parts += [hashlib.md5(points.tobytes()).hexdigest(), str(weights), str([m.name if m else "" for m in obj.data.materials])]
            parts.append(str([k.name for k in keys.key_blocks]) if keys else "")
        if obj.pose:
            parts += [str([(b.name, [round(v, 4) for v in (*b.location, *b.rotation_quaternion, *b.rotation_euler)], len(b.constraints)) for b in obj.pose.bones])]
            parts += [str(obj.get("bt_source", "")), str([(k, round(v, 4)) for b in obj.pose.bones for k, v in b.items() if isinstance(v, float)])]
        if obj.type == "LIGHT":
            parts.append(f"{obj.data.energy:.4f} {obj.data.temperature:.1f}")
        marks[obj.name] = hashlib.md5("|".join(parts).encode()).hexdigest()
    marks["materials"] = str(sorted(m.name for m in bpy.data.materials))
    marks["scenes"] = str(sorted(s.name for s in bpy.data.scenes))
    marks["actions"] = str(sorted((a.name, len(a.layers)) for a in bpy.data.actions))
    scene = bpy.context.scene
    tree = scene.compositing_node_group
    marks["look"] = str([(n.name, [round(i.default_value, 4) for i in n.inputs if i.type == "VALUE"]) for n in tree.nodes]) if tree else ""
    marks["scene"] = str((scene.camera.name if scene.camera else "", scene.render.engine, len(scene.timeline_markers), scene.bt.render_queue))
    return marks


def press(button: str, /, **settings: object) -> None:
    """Press a button the way the window does, with its undo step."""
    assert getattr(bpy.ops.bt, button)("EXEC_DEFAULT", True, **settings) == {"FINISHED"}


def pick(*names: str) -> None:
    """Select things by name, the last one active."""
    for obj in bpy.context.view_layer.objects:
        obj.select_set(obj.name in names)
    bpy.context.view_layer.objects.active = bpy.data.objects[names[-1]]


def _rigged() -> None:
    bpy.ops.bt.starter(starter="human", height=1.8)
    bpy.ops.bt.markers(role="character", style="human")
    bpy.ops.bt.build_rig()


def _mesh() -> None:
    bpy.ops.bt.starter(starter="crate")


def _car() -> None:
    bpy.ops.bt.starter(starter="car")
    bpy.ops.bt.markers(role="vehicle", style="car")


def _face() -> None:
    _rigged()
    bpy.ops.bt.add_mouth(style="simple")


def _speaking() -> None:
    _face()
    bpy.context.scene.bt.voice_file = str(Path(__file__).parent / "speech.wav")


CASES: list[tuple[str, Callable[[], None], Callable[[], None]]] = [
    ("starter", _mesh, lambda: press("starter", starter="barrel")),
    ("fix everything", _mesh, lambda: press("step", step="fix")),
    ("game job", _mesh, lambda: press("recipe", recipe="game")),
    ("remesh", _mesh, lambda: press("step", step="remesh", amount=30.0)),
    ("shader", _mesh, lambda: press("shader", shader="rust")),
    ("markers", _mesh, lambda: press("markers", role="prop", style="simple")),
    ("vehicle rig", _car, lambda: press("build_rig")),
    ("weights", _rigged, lambda: press("tidy_weights")),
    ("auto joints", _rigged, lambda: press("auto_fix")),
    ("motion", _rigged, lambda: press("motion", motion="walk")),
    ("switch limb", _rigged, lambda: press("switch_limb", limb="leg.L")),
    ("hand", _rigged, lambda: press("hand", hand="fist")),
    ("lights", _mesh, lambda: press("lights", setup="studio")),
    ("camera", _mesh, lambda: press("camera", shot="wide")),
    ("shatter", _mesh, lambda: press("effect", effect="shatter")),
    ("sparks", _mesh, lambda: press("effect", effect="sparks")),
    ("look", _mesh, lambda: press("look", look="noir")),
    ("storyboard", _mesh, lambda: press("board_open")),
    ("add a mouth", _rigged, lambda: press("add_mouth", style="simple")),
    ("speak", _speaking, lambda: press("talk")),
    ("new mouth shape", _face, lambda: press("mouth_add", name="Grin", like="Ee")),
    ("move a sound", _face, lambda: press("mouth_sound", sound="W", shape="Oh")),
    ("key an expression", _face, lambda: press("express", name="Happy")),
    ("new expression", _face, lambda: press("expression_add", name="Grin", like="Happy")),
    ("delete an expression", _face, lambda: press("expression_drop", name="Sad")),
    ("tidy up", _rigged, lambda: press("scene_tidy")),
]


@pytest.mark.parametrize(("prepare", "act"), [case[1:] for case in CASES], ids=[case[0] for case in CASES])
def test_undo_and_redo(context: bpy.types.Context, prepare: Callable[[], None], act: Callable[[], None]) -> None:
    prepare()
    bpy.context.view_layer.update()
    bpy.ops.ed.undo_push(message="Before")
    before = fingerprint()
    act()
    after = fingerprint()
    assert after != before
    bpy.ops.ed.undo()
    assert fingerprint() == before
    bpy.ops.ed.redo()
    assert fingerprint() == after


def test_a_refusal_changes_nothing(context: bpy.types.Context) -> None:
    _mesh()
    bpy.ops.object.select_all(action="DESELECT")
    before = fingerprint()
    for button, settings in (("shader", {"shader": "gold"}), ("markers", {"role": "character", "style": "human"}), ("build_rig", {}), ("motion", {"motion": "walk"}), ("grab", {})):
        assert getattr(bpy.ops.bt, button)(**settings) == {"CANCELLED"}
    assert fingerprint() == before


def test_a_press_forgets_its_settings() -> None:
    from blender_tools import CLASSES

    remembered = [
        f"{cls.bl_idname}.{name}" for cls in CLASSES if hasattr(cls, "bt_button")
        for name, prop in cls.bt_button.props.items() if name not in ("filepath", "directory", "filter_glob", "filter_folder") and "SKIP_SAVE" not in prop.keywords["options"]
    ]
    assert not remembered
