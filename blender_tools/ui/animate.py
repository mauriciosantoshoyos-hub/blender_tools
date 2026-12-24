"""Animate: curves and motion, effects, lights and cameras."""

from __future__ import annotations

from typing import Any

from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty, StringProperty
from bpy.types import Context, UILayout

from ..core.cameras import MOVES, SHOTS, CameraRig
from ..core.curves import TANGENTS
from ..core.document import Kind
from ..core.effects import EFFECTS, Engine, with_dials
from ..core.gaits import GAITS
from ..core.lights import SETUPS
from ..core.result import Err, Ok, Problem, Result
from ..core.rig import ROOT
from ..shell import effects, filming, lighting, motion
from ..shell.common import Role, find_rig, selected
from .base import gallery, note, operator, save_row, section, shelf_strip

NO_CURVES = Err(Problem.WRONG_SELECTION, "Select something that's animated")

# Animation


def _curves(context: Context, change: Any) -> Result[str]:
    curves = motion.working_curves(context)
    if not curves:
        return NO_CURVES
    done = change(curves)
    return Ok(str(done)) if done else Ok("")


def _on_curves(context: Context, change: Any, done: str = "") -> Result[str]:
    """Do something to the curves being worked on, then say so."""

    def act(curves: Any) -> str:
        change(curves)
        return done

    return _curves(context, act)


def _clean(context: Context, op: Any) -> Result[str]:
    def change(curves: Any) -> str:
        motion.fix_flips(curves)
        before, after = motion.clean(curves, context.scene.bt.clean)
        return f"{before} keys down to {after}"

    return _curves(context, change)


def _calm(context: Context, op: Any) -> Result[str]:
    return _on_curves(context, lambda curves: motion.smooth_out(curves, op.strength), "Jitter ironed out")


def _tangent(context: Context, op: Any) -> Result[str]:
    return _curves(context, lambda curves: f"{motion.set_tangents(curves, op.style)} keys are {TANGENTS[op.style].label.lower()}")


def _between(context: Context, op: Any) -> Result[str]:
    curves = motion.working_curves(context)
    added = motion.in_between(curves, context.scene.frame_current, op.amount)
    return Ok("") if added else Err(Problem.INVALID_INPUT, "Go to a frame between two keys first")


def _time(context: Context, op: Any) -> Result[str]:
    return _on_curves(context, lambda curves: motion.change_time(curves, context.scene.frame_current, op.factor, op.shift))


def _hold(context: Context, op: Any) -> Result[str]:
    return _on_curves(context, lambda curves: motion.animate_on(curves, op.step), f"Holding every {op.step} frames")


def _snap(context: Context, op: Any) -> Result[str]:
    return _on_curves(context, lambda curves: motion.snap_to_frames(curves), "Every key is on a whole frame")


def _loop(context: Context, op: Any) -> Result[str]:
    return _on_curves(context, lambda curves: motion.make_loop(curves, lambda c: c.data_path.startswith(f'pose.bones["{ROOT}"].location')), "This loops now")


def _motion(context: Context, op: Any) -> Result[str]:
    rig, settings = find_rig(context, Role.CHARACTER), context.scene.bt
    return rig if isinstance(rig, Err) else motion.add_motion(context, rig.value, op.motion, settings.travel, settings.pace)


def _capture(context: Context, op: Any) -> Result[str]:
    rigs = selected(context, "ARMATURE")
    if len(rigs) != 2:
        return Err(Problem.WRONG_SELECTION, "Select the captured skeleton, then Shift-select the character")
    return motion.copy_capture(context, rigs[1], rigs[0])


def draw_animation(layout: UILayout, context: Context) -> None:
    """Draw the animation tool."""
    settings, curves = context.scene.bt, motion.working_curves(context)
    if curves:
        _draw_curves(layout, context, curves)
    else:
        note(layout, "Select something animated, or start with a ready-made motion")
    if body := section(layout, "motions", "Ready-made motion", bool(curves)):
        gallery(body, context, [(k, g.label) for k, g in GAITS.items()], "motions", "motion", "motion")
        row = body.row(align=True)
        row.prop(settings, "travel", toggle=True)
        row.prop(settings, "pace")
        body.operator("bt.capture", text="Copy motion capture", icon="ARMATURE_DATA")
    if body := section(layout, "clips", "Your animations", True):
        shelf_strip(body, context, Kind.ANIMATION, "Animations you save show up here")
    save_row(layout, Kind.ANIMATION, "animation")


def _draw_curves(layout: UILayout, context: Context, curves: Any) -> None:
    keys = sum(len(c.keyframe_points) for c in curves)
    note(layout, f"{len(curves)} curves, {keys} keys", "FCURVE")
    if body := section(layout, "cleanup", "Clean up"):
        row = body.row(align=True)
        row.scale_y = 1.3
        row.operator("bt.clean_curves", text="Clean", icon="BRUSH_DATA")
        row.operator("bt.calm_curves", text="Smooth jitter", icon="SMOOTHCURVE")
        body.prop(context.scene.bt, "clean", slider=True)
    if body := section(layout, "tangents", "Tangents"):
        grid = body.grid_flow(row_major=True, columns=3, even_columns=True, align=True)
        for key, style in TANGENTS.items():
            grid.operator("bt.tangent", text=style.label).style = key
        note(body, "Changes the selected keys, or all of them")
    if body := section(layout, "between", "In-between"):
        row = body.row(align=True)
        for amount in (-0.15, 0.0, 0.25, 0.5, 0.75, 1.0, 1.15):
            row.operator("bt.between", text=f"{amount * 100:.0f}").amount = amount
    if body := section(layout, "timing", "Timing", True):
        row = body.row(align=True)
        for factor, text in ((0.5, "Twice as fast"), (2.0, "Half speed")):
            button = row.operator("bt.time", text=text)
            button.factor, button.shift = factor, 0.0
        row = body.row(align=True)
        for shift in (-10, -1, 1, 10):
            button = row.operator("bt.time", text=f"{shift:+d}")
            button.factor, button.shift = 1.0, float(shift)
        row = body.row(align=True)
        row.operator("bt.loop", text="Loop", icon="FILE_REFRESH")
        row.operator("bt.hold", text="On twos").step = 2
        row.operator("bt.snap_keys", text="Whole frames")


# Effects


def _effect(context: Context, op: Any) -> Result[str]:
    settings = context.scene.bt
    effect = with_dials(EFFECTS[op.effect], settings.effect_amount, settings.effect_speed, settings.effect_size)
    done = effects.add_effect(context, effect, selected(context, "MESH"))
    if isinstance(done, Err):
        return done
    bake = effect.engine in {Engine.GAS, Engine.LIQUID}
    return Ok(f"{effect.label} is ready. " + ("Bake it in the cache tool to see it" if bake else "Press play to see it"))


def _pin(context: Context, op: Any) -> Result[str]:
    meshes = selected(context, "MESH")
    if not meshes:
        return Err(Problem.WRONG_SELECTION, "Select the cloth first")
    return Ok(f"{sum(effects.pin_top(m) for m in meshes)} points are held in place")


def _drop_effect(context: Context, op: Any) -> Result[str]:
    marked = [o for o in context.selected_objects if effects.EFFECT_KEY in o]
    if not marked:
        return Err(Problem.WRONG_SELECTION, "Select an effect first")
    labels = {effects.remove_effect(o) for o in marked}
    return Ok(f"{', '.join(sorted(labels))} removed")


def draw_effects(layout: UILayout, context: Context) -> None:
    """Draw the effects tool."""
    settings = context.scene.bt
    if not selected(context, "MESH"):
        note(layout, "Select what burns, breaks or falls")
    gallery(layout, context, [(k, e.label) for k, e in EFFECTS.items()], "effects", "effect", "effect")
    column = layout.column(align=True)
    for name in ("effect_amount", "effect_speed", "effect_size"):
        column.prop(settings, name, slider=True)
    row = layout.row(align=True)
    row.operator("bt.solid", text="Make solid", icon="MOD_PHYSICS")
    row.operator("bt.pin", text="Pin the top", icon="PINNED")
    if any(effects.EFFECT_KEY in o for o in context.selected_objects):
        row.operator("bt.drop_effect", text="", icon="TRASH")
    save_row(layout, Kind.EFFECT, "effect")


# Lights


def _lights(context: Context, op: Any) -> Result[str]:
    done = lighting.add_setup(context, SETUPS[op.setup])
    return done if isinstance(done, Err) else Ok("")


def _drop_lights(context: Context, op: Any) -> Result[str]:
    rig = lighting.find_light_rig(context)
    if rig is None:
        return Err(Problem.NOT_FOUND, "There's no light rig")
    lighting.remove_rig(rig)
    return Ok("")


def draw_lights(layout: UILayout, context: Context) -> None:
    """Draw the light tool."""
    settings, rig = context.scene.bt, lighting.find_light_rig(context)
    if rig:
        column = layout.column(align=True)
        column.prop(settings, "brightness", slider=True)
        column.prop(settings, "warmth", slider=True)
        column.prop(rig, "rotation_euler", index=2, text="Turn")
        if body := section(layout, "each_light", "Each light", True):
            _draw_each_light(body, rig)
    if body := section(layout, "light_setups", "Setups", False):
        gallery(body, context, [(k, s.label) for k, s in SETUPS.items()], "lights", "lights", "setup")
    if body := section(layout, "light_saved", "Your setups", True):
        shelf_strip(body, context, Kind.LIGHT_RIG, "Setups you save show up here")
    save_row(layout, Kind.LIGHT_RIG, "lights")


def _draw_each_light(layout: UILayout, rig: Any) -> None:
    box = layout.column(align=True)
    for light in lighting.rig_lights(rig):
        row = box.row(align=True)
        row.prop(light, "hide_render", text="", icon="HIDE_ON" if light.hide_render else "HIDE_OFF", emboss=False)
        row.label(text=light.name)
        # The color shown is what the light really gives off, warmth included.
        row.prop(light.data, "temperature_color", text="")
        row.prop(light.data, "temperature", text="")
        row.prop(light.data, "energy", text="")
    layout.operator("bt.drop_lights", text="Remove light rig", icon="TRASH")


# Cameras


def _camera(context: Context, op: Any) -> Result[str]:
    done = filming.add_camera(context, CameraRig(SHOTS[op.shot], MOVES["still"], context.scene.bt.move_frames))
    return done if isinstance(done, Err) else Ok("")


def _move(context: Context, op: Any) -> Result[str]:
    rig = filming.current_camera_rig(context)
    if rig is None:
        return Err(Problem.NOT_FOUND, "Add a camera first")
    plan = filming.read_plan(rig)
    if isinstance(plan, Err):
        return plan
    filming.apply_plan(context, rig, CameraRig(plan.value.shot, MOVES[op.move], context.scene.bt.move_frames), context.scene.frame_current)
    return Ok(f"{MOVES[op.move].label} from frame {context.scene.frame_current}")


def _follow(context: Context, op: Any) -> Result[str]:
    rig = filming.current_camera_rig(context)
    if rig is None:
        return Err(Problem.NOT_FOUND, "Add a camera first")
    return filming.follow_subject(context, rig, not any(c.name == "Follow subject" for c in rig.constraints))


def _film_with(context: Context, op: Any) -> Result[str]:
    rig = context.scene.objects.get(op.rig)
    camera = filming.rig_camera(rig) if rig else None
    if camera is None:
        return Err(Problem.NOT_FOUND, "That camera is gone")
    if op.cut:
        filming.bind_shot(context, camera, context.scene.frame_current)
    context.scene.camera = camera
    for area in context.screen.areas if context.screen else ():
        if area.type == "VIEW_3D":
            area.spaces.active.region_3d.view_perspective = "CAMERA"
    return Ok(f"Cut to {camera.name} on frame {context.scene.frame_current}" if op.cut else "")


def draw_cameras(layout: UILayout, context: Context) -> None:
    """Draw the camera tool."""
    rigs, current = filming.camera_rigs(context), filming.current_camera_rig(context)
    if rigs:
        column = layout.column(align=True)
        for rig in rigs[:12]:
            camera = filming.rig_camera(rig)
            if camera is None:
                continue
            row = column.row(align=True)
            view = row.operator("bt.film_with", text=camera.name, icon="VIEW_CAMERA" if camera == context.scene.camera else "CAMERA_DATA", depress=rig == current)
            view.rig, view.cut = rig.name, False
            cut = row.operator("bt.film_with", text="", icon="MARKER_HLT")
            cut.rig, cut.cut = rig.name, True
    camera = filming.rig_camera(current) if current else None
    if current and camera and (body := section(layout, "camera_moves", "Move")):
        grid = body.grid_flow(row_major=True, columns=3, even_columns=True, align=True)
        for key, move in MOVES.items():
            grid.operator("bt.camera_move", text=move.label).move = key
        row = body.row(align=True)
        row.prop(context.scene.bt, "move_frames")
        on = any(c.name == "Follow subject" for c in current.constraints)
        row.operator("bt.camera_follow", text="Follow subject", icon="CON_FOLLOWTRACK", depress=on)
        column = body.column(align=True)
        column.prop(camera.data, "lens", text="Lens")
        row = column.row(align=True)
        row.prop(camera.data.dof, "use_dof", text="Blur", toggle=True)
        row.prop(camera.data.dof, "aperture_fstop", text="f")
    if body := section(layout, "camera_shots", "Shots", bool(rigs)):
        gallery(body, context, [(k, s.label) for k, s in SHOTS.items()], "cameras", "camera", "shot")
    save_row(layout, Kind.CAMERA_RIG, "camera")


_HIDDEN = {"HIDDEN"}


def _choice(name: str, items: Any) -> dict[str, Any]:
    return {name: EnumProperty(items=[(k, i.label, "") for k, i in items.items()], options=_HIDDEN)}


OPERATORS = (
    operator("clean_curves", "Clean curves", "Keep the motion with as few keys as possible, and fix sudden spins", _clean),
    operator("calm_curves", "Smooth jitter", "Iron out shaking and single-frame pops, as in motion capture", _calm, {"strength": FloatProperty(name="Strength", default=2.0, min=0.1, max=30.0)}),
    operator("tangent", "Tangents", "Set how the selected keys join up", _tangent, _choice("style", TANGENTS)),
    operator("between", "In-between", "Add a key here, this far from the last key toward the next. Outside 0 to 100 it overshoots", _between, {"amount": FloatProperty(name="Amount", default=0.5, min=-1.0, max=2.0)}),
    operator("time", "Timing", "Stretch time around the current frame, or move keys", _time, {"factor": FloatProperty(name="Stretch", default=1.0, min=0.01), "shift": FloatProperty(name="Move")}),
    operator("hold", "Hold frames", "Hold each drawing for a few frames, like hand-drawn animation", _hold, {"step": IntProperty(name="Frames", default=2, min=1, max=24)}),
    operator("snap_keys", "Whole frames", "Move keys that sit between frames onto the nearest one", _snap),
    operator("loop", "Loop", "Repeat forever without a seam", _loop),
    operator("motion", "Motion", "Give the character this motion. It replaces the animation it has", _motion, _choice("motion", GAITS)),
    operator("capture", "Copy motion capture", "Move the animation of any skeleton onto one of your characters", _capture),
    operator("effect", "Effect", "Add this to the selection", _effect, _choice("effect", EFFECTS)),
    operator("solid", "Make solid", "Let other things land on this or drape over it", lambda c, o: effects.make_solid(c, c.selected_objects)),
    operator("pin", "Pin the top", "Hold the top of a cloth, so it hangs", _pin),
    operator("drop_effect", "Remove effect", "Take the selected effect away", _drop_effect),
    operator("lights", "Lights", "Light the selection this way", _lights, _choice("setup", SETUPS)),
    operator("drop_lights", "Remove light rig", "Take the lights away", _drop_lights),
    operator("camera", "Camera", "Add a camera that frames the selection this way", _camera, _choice("shot", SHOTS)),
    operator("camera_move", "Camera move", "Move the camera this way, starting on the current frame", _move, _choice("move", MOVES)),
    operator("camera_follow", "Follow subject", "Travel along with the character or vehicle", _follow),
    operator("film_with", "Look through", "Film with this camera", _film_with, {"rig": StringProperty(options=_HIDDEN), "cut": BoolProperty(options=_HIDDEN)}),
)
DRAWS = {"animation": draw_animation, "effects": draw_effects, "lights": draw_lights, "cameras": draw_cameras}
