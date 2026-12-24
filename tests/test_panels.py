"""Every panel draws in every situation, and every button in it is real."""

from __future__ import annotations

import bpy
import pytest
from fake_layout import OPEN_ALL, Layout

from blender_tools.core.toolbox import TOOLS
from blender_tools.ui.panels import DRAWS, _header


def draw_all(context: bpy.types.Context) -> None:
    """Draw every tool, with sections folded and then open."""
    for opened in (False, True):
        OPEN_ALL[0] = opened
        for name in TOOLS:
            context.scene.bt.tool = name
            layout = Layout()
            assert _header(layout, context) == name
            DRAWS[name](layout, context)
            assert layout.items


def press(button: str, /, **settings: object) -> None:
    """Press a button, and fail if it reports a problem."""
    result = getattr(bpy.ops.bt, button)(**settings)
    assert result == {"FINISHED"}, f"{button} {settings}"


def test_empty_scene(context: bpy.types.Context) -> None:
    draw_all(context)


@pytest.mark.parametrize(("role", "starter", "style"), [
    ("character", "human", "human"), ("character", "toon", "toon"), ("character", "quadruped", "quadruped"), ("character", "bird", "bird"),
    ("vehicle", "car", "car"), ("prop", "gear", "spinner"), ("prop", "pipe", "chain"),
])
def test_rigging_with_buttons(context: bpy.types.Context, role: str, starter: str, style: str) -> None:
    press("starter", starter=starter)
    draw_all(context)
    press("markers", role=role, style=style)
    draw_all(context)
    press("build_rig")
    draw_all(context)
    press("key_pose")
    press("reset_pose")
    press("edit_rig", role=role)
    press("cancel_markers")
    draw_all(context)


def test_whole_production(context: bpy.types.Context) -> None:
    """Go through every stage the way a person would, drawing every panel along the way."""
    press("starter", starter="human", height=1.8)
    press("check")
    press("step", step="shade", amount=40.0)
    press("recipe", recipe="clean")
    press("shader", shader="copper")
    press("layer_add", pattern="cracks")
    press("layer_move", index=2, by=-1)
    press("layer_remove", index=0)
    press("shuffle")
    draw_all(context)
    press("markers", role="character", style="human")
    press("build_rig")
    press("auto_fix")
    press("mirror_weights")
    press("tidy_weights")
    press("motion", motion="walk")
    press("switch_limb", limb="arm.L")
    press("hand", hand="fist")
    press("clean_curves")
    press("tangent", style="flat")
    context.scene.frame_set(4)
    press("between", amount=0.5)
    press("lights", setup="neon")
    context.scene.bt.brightness = 2.0
    context.scene.bt.warmth = 0.5
    assert context.scene.bt.brightness == pytest.approx(2.0)
    bpy.context.view_layer.objects.active = bpy.data.objects["Mannequin Rig"]
    press("camera", shot="hero")
    press("camera_move", move="orbit")
    press("camera_follow")
    press("look", look="cinematic")
    press("render_preset", preset="preview")
    press("queue_add")
    press("queue_add", every=True)
    press("queue_change", index=0, change="remove")
    draw_all(context)
    press("board_open")
    press("board_add")
    press("board_copy")
    press("board_earlier")
    press("board_delete")
    context.scene.bt.panel_seconds = 3.0
    context.scene.bt.panel_note = "Hero walks in"
    press("board_shot", shot="wide")
    draw_all(context)
    press("board_film")
    press("edit_storyboard")
    press("edit_line_up")
    press("queue_add", edit=True)
    press("scene_tidy")
    press("scene_group", role="light")
    draw_all(context)
    for kind in ("pose", "animation", "shader", "light_rig", "camera_rig", "storyboard", "edit", "look", "weights", "correctives", "character_rig"):
        bpy.context.view_layer.objects.active = bpy.data.objects["Mannequin Rig"]
        press("save", kind=kind, name=f"My {kind}")
    draw_all(context)


@pytest.mark.parametrize("effect", ["sparks", "rain", "shatter", "cloth", "jelly", "drop", "confetti"])
def test_effects_with_buttons(context: bpy.types.Context, effect: str) -> None:
    press("starter", starter="barrel")
    press("effect", effect=effect)
    draw_all(context)
