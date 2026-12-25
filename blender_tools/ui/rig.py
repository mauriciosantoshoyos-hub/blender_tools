"""Rig: characters, vehicles, props and constraints."""

from __future__ import annotations

from typing import Any

import bpy
from bpy.props import BoolProperty, EnumProperty, StringProperty
from bpy.types import Context, Object, UILayout

from ..core.character import BODIES
from ..core.document import Kind
from ..core.drive import Feel
from ..core.links import LINKS, End, label_of
from ..core.poses import HAND_POSES, mirror_pose
from ..core.prop import BENDS, PROPS, PropRig
from ..core.result import Err, Ok, Problem, Result
from ..core.rig import HIDDEN_LAYERS, ROOT, Layer
from ..core.vehicle import VEHICLES, VehicleRig
from ..core.weights import mirror, tidy
from ..shell import correcting, linking, motion, posing, rigs, skin
from ..shell.common import Role, find_rig, nearest_in, object_mode, selected, skinned_meshes
from .base import big, gallery, note, operator, save_row, section, shelf_strip
from .express import draw_expressions

KINDS = {Role.CHARACTER: Kind.CHARACTER_RIG, Role.VEHICLE: Kind.VEHICLE_RIG, Role.PROP: Kind.PROP_RIG}
STYLES: dict[Role, Any] = {Role.CHARACTER: BODIES, Role.VEHICLE: VEHICLES, Role.PROP: PROPS}


def _markers(context: Context, op: Any) -> Result[str]:
    role, meshes = Role(op.role), selected(context, "MESH")
    plan = rigs.plan_for(role, op.style, meshes)
    if isinstance(plan, Err):
        return plan
    rigs.show_markers(context, role, plan.value, meshes)
    return Ok("Nudge any marker that's off, then press Build rig")


def _build(context: Context, op: Any) -> Result[str]:
    settings = context.scene.bt
    done = rigs.build_from_markers(context, {"fingers": settings.fingers, "face": settings.face, "count": settings.links})
    return done if isinstance(done, Err) else Ok(f"{done.value.name} is ready")


def _cancel(context: Context, op: Any) -> Result[str]:
    rigs.clear_markers(context)
    return Ok("")


def _edit(context: Context, op: Any) -> Result[str]:
    rig = find_rig(context, Role(op.role))
    done = rig if isinstance(rig, Err) else rigs.edit_rig(context, rig.value)
    return done if isinstance(done, Err) else Ok("Move the markers, then build again. Weights and animation stay")


def _attach(context: Context, op: Any) -> Result[str]:
    rig = find_rig(context, Role(op.role))
    return rig if isinstance(rig, Err) else rigs.attach_more(context, rig.value)


def _on_weights(context: Context, change: Any, done: str) -> Result[str]:
    meshes = _rig_meshes(context)
    if not meshes:
        return Err(Problem.WRONG_SELECTION, "Select a mesh that has weights, or its rig")
    object_mode(context)
    for mesh in meshes:
        weights = skin.read_weights(mesh)
        if isinstance(weights, Err):
            return weights
        changed = change(weights.value)
        skin.write_weights(mesh, changed.groups, changed.vertices)
    return Ok(done)


def _rig_meshes(context: Context) -> tuple[Object, ...]:
    chosen = selected(context, "MESH")
    if chosen:
        return chosen
    rig = find_rig(context)
    return skinned_meshes(context, rig.value) if isinstance(rig, Ok) else ()


def _rigged(context: Context) -> Result[Object]:
    return find_rig(context)


def _reset(context: Context, op: Any) -> Result[str]:
    rig = _rigged(context)
    if isinstance(rig, Err):
        return rig
    posing.reset_pose(rig.value)
    return Ok("")


def _flip(context: Context, op: Any) -> Result[str]:
    rig = _rigged(context)
    if isinstance(rig, Err):
        return rig
    done = posing.set_pose(rig.value, mirror_pose(posing.read_pose(rig.value, "Mirrored")))
    return done if isinstance(done, Err) else Ok("")


def _hand(context: Context, op: Any) -> Result[str]:
    rig = _rigged(context)
    if isinstance(rig, Err):
        return rig
    pose = HAND_POSES[op.hand]
    picked = {b.name[-2:] for b in context.selected_pose_bones or ()} & {".L", ".R"}
    bones = {n: b for n, b in pose.bones.items() if not picked or n[-2:] in picked}
    done = posing.set_pose(rig.value, type(pose)(pose.name, bones), 1.0, context.tool_settings.use_keyframe_insert_auto)
    return done if isinstance(done, Err) else Ok("")


def _switch(context: Context, op: Any) -> Result[str]:
    rig = _rigged(context)
    if isinstance(rig, Err):
        return rig
    done = posing.switch_limb(rig.value, op.limb, context.tool_settings.use_keyframe_insert_auto)
    return done if isinstance(done, Err) else Ok(f"{op.limb[:-2].replace('_', ' ').capitalize()} uses {done.value} now")


def _key_all(context: Context, op: Any) -> Result[str]:
    rig = _rigged(context)
    if isinstance(rig, Err):
        return rig
    picked = {b.name for b in context.selected_pose_bones or ()}
    bones = [b for b in rig.value.pose.bones if posing.is_control(b) and (not picked or b.name in picked)]
    for bone in bones:
        posing.key_bone(bone)
    return Ok(f"{len(bones)} controls keyed")


def _layer(context: Context, op: Any) -> Result[str]:
    rig = _rigged(context)
    if isinstance(rig, Err):
        return rig
    shown = rig.value.data.collections_all.get(op.layer)
    if shown:
        shown.is_visible = not shown.is_visible
    return Ok("")


# Corrective shapes


def _fix_target(context: Context) -> Result[tuple[Object, Object]]:
    rig = _rigged(context)
    if isinstance(rig, Err):
        return rig
    known = skinned_meshes(context, rig.value)
    mesh = next((m for m in selected(context, "MESH") if m in known), known[0] if known else None)
    return Ok((rig.value, mesh)) if mesh else Err(Problem.WRONG_SELECTION, f"{rig.value.name} doesn't move any meshes yet")


def _sculpt(context: Context, op: Any) -> Result[str]:
    found = _fix_target(context)
    if isinstance(found, Err):
        return found
    bone = context.active_pose_bone if context.mode == "POSE" else None
    joint = f"DEF-{bone.name}" if bone and f"DEF-{bone.name}" in found.value[0].pose.bones else ""
    done = correcting.start_sculpt(context, *found.value, joint)
    return done if isinstance(done, Err) else Ok("Sculpt the shape you want, then press Done")


def _sculpt_done(context: Context, op: Any) -> Result[str]:
    copy = correcting.sculpt_copy()
    mesh = bpy.data.objects.get(str(copy[correcting.OWNER])) if copy else None
    rig = mesh.find_armature() if mesh else None
    return correcting.finish_sculpt(context, rig) if rig else Err(Problem.NOT_FOUND, "There's no sculpt to finish")


def _sculpt_cancel(context: Context, op: Any) -> Result[str]:
    correcting.cancel_sculpt(context)
    return Ok("")


def _auto_fix(context: Context, op: Any) -> Result[str]:
    rig = _rigged(context)
    return rig if isinstance(rig, Err) else correcting.auto_correct(context, rig.value)


def _mirror_fixes(context: Context, op: Any) -> Result[str]:
    found = _fix_target(context)
    if isinstance(found, Err):
        return found
    done = correcting.mirror_shapes(found.value[1], found.value[0])
    return done if isinstance(done, Err) else Ok(f"{done.value} shapes copied to the other side")


def _drop_fix(context: Context, op: Any) -> Result[str]:
    found = _fix_target(context)
    if isinstance(found, Err):
        return found
    correcting.remove_shape(found.value[1], op.shape)
    return Ok("")


# Driving


def _feel(context: Context) -> Feel:
    soft = context.scene.bt.softness
    return Feel(stiffness=110.0 - 80.0 * soft, damping=13.0 - 8.0 * soft, lean=0.022 * soft)


def _drive(context: Context, op: Any) -> Result[str]:
    rig = find_rig(context, Role.VEHICLE)
    if isinstance(rig, Err):
        return rig
    plan = rigs.rig_plan(rig.value)
    if isinstance(plan, Err) or not isinstance(plan.value, VehicleRig):
        return Err(Problem.NOT_FOUND, "Build this vehicle with the vehicle tool first")
    path = next((o for o in context.selected_objects if o.type == "CURVE"), None)
    if path:
        return motion.drive_along(context, rig.value, plan.value, path, context.scene.bt.path_frames, _feel(context))
    return motion.drive_from_keys(context, rig.value, plan.value, _feel(context))


def draw_rig(role: Role) -> Any:
    """Return the function that draws one of the three rig tools."""

    def draw(layout: UILayout, context: Context) -> None:
        settings, root = context.scene.bt, rigs.marker_root(context)
        if root and root["bt_kind"] == role.value:
            _draw_markers(layout, context, role)
            return
        found = find_rig(context, role)
        rig = found.value if isinstance(found, Ok) else None
        if body := section(layout, f"{role.value}_new", "Pick a type", rig is not None):
            if not selected(context, "MESH"):
                note(body, f"Select the {role.value}'s mesh, then pick its type")
            items = [(k, p.label) for k, p in STYLES[role].items()]
            gallery(body, context, items, f"{role.value}s", "markers", "style", role=role.value)
        if rig is None:
            shelf = section(layout, f"{role.value}_saved", "Your rigs", True)
            if shelf:
                shelf_strip(shelf, context, KINDS[role], "Rigs you save show up here")
            return
        layout.label(text=rig.name, icon="ARMATURE_DATA")
        row = layout.row(align=True)
        row.operator("bt.edit_rig", text="Adjust joints", icon="EMPTY_AXIS").role = role.value
        row.operator("bt.attach", text="Attach mesh", icon="LINKED").role = role.value
        if role is Role.VEHICLE:
            _draw_driving(layout, settings)
        _draw_poses(layout, context, rig, role)
        if role is Role.CHARACTER and (body := section(layout, "character_expressions", "Expressions")):
            draw_expressions(body, context, rig)
        _draw_weights(layout, context, role)
        _draw_correctives(layout, context, rig, role)
        save_row(layout, KINDS[role], "rig")

    return draw


def _draw_markers(layout: UILayout, context: Context, role: Role) -> None:
    settings, plan = context.scene.bt, rigs.read_markers(context)
    note(layout, "Nudge any marker that's off", "EMPTY_AXIS")
    if role is Role.CHARACTER:
        row = layout.row(align=True)
        row.prop(settings, "fingers", toggle=True)
        row.prop(settings, "face", toggle=True)
        row.operator("bt.both_sides", text="Both sides", icon="MOD_MIRROR")
    elif isinstance(plan, Ok) and isinstance(plan.value[1], PropRig) and plan.value[1].style in BENDS:
        layout.prop(settings, "links")
    row = big(layout)
    row.operator("bt.build_rig", text="Build rig", icon="CHECKMARK")
    row.operator("bt.cancel_markers", text="", icon="X")


def _draw_driving(layout: UILayout, settings: Any) -> None:
    if body := section(layout, "driving", "Drive"):
        row = body.row(align=True)
        row.prop(settings, "path_frames")
        row.prop(settings, "softness")
        big(body).operator("bt.drive", text="Drive", icon="PLAY")
        note(body, "Select a curve to follow, or animate the root yourself")


def _draw_poses(layout: UILayout, context: Context, rig: Object, role: Role) -> None:
    body = section(layout, f"{role.value}_poses", "Poses")
    if not body:
        return
    row = body.row(align=True)
    for name, text, icon in (("reset_pose", "Rest", "LOOP_BACK"), ("flip_pose", "Mirror", "MOD_MIRROR"), ("key_pose", "Key", "KEY_HLT")):
        row.operator(f"bt.{name}", text=text, icon=icon)
    limbs = posing.limb_names(rig)
    if limbs:
        grid = body.grid_flow(row_major=True, columns=2, even_columns=True, align=True)
        for limb, slider in limbs:
            on = float(rig.pose.bones[ROOT].get(slider, 0.0)) > 0.5
            side = "left" if limb.endswith(".L") else "right"
            grid.operator("bt.switch_limb", text=f"{limb[:-2].replace('_', ' ').capitalize()} {side}: {'IK' if on else 'FK'}").limb = limb
    if role is Role.CHARACTER and "index_curl.L" in rig.pose.bones:
        row = body.row(align=True)
        for key, pose in HAND_POSES.items():
            row.operator("bt.hand", text=pose.name).hand = key
    layers = [c for c in rig.data.collections_all if c.name in {x.value for x in Layer} and c.name not in {x.value for x in HIDDEN_LAYERS}]
    if len(layers) > 1:
        row = body.row(align=True)
        for shown in layers:
            row.operator("bt.rig_layer", text=shown.name, depress=shown.is_visible).layer = shown.name
    body.prop(context.scene.bt, "pose_amount")
    shelf_strip(body, context, Kind.POSE, "Poses you save show up here", role.value)
    save_row(body, Kind.POSE, "pose")


def _draw_weights(layout: UILayout, context: Context, role: Role) -> None:
    if body := section(layout, f"{role.value}_weights", "Weights", True):
        row = body.row(align=True)
        row.operator("bt.tidy_weights", text="Clean", icon="BRUSH_DATA")
        row.operator("bt.mirror_weights", text="Mirror", icon="MOD_MIRROR").to_left = False
        body.prop(context.scene.bt, "weight_match")
        save_row(body, Kind.WEIGHTS, "weights")


def _draw_correctives(layout: UILayout, context: Context, rig: Object, role: Role) -> None:
    if correcting.sculpt_copy():
        row = big(layout)
        row.operator("bt.sculpt_done", text="Done sculpting", icon="CHECKMARK")
        row.operator("bt.sculpt_cancel", text="", icon="X")
        return
    if body := section(layout, f"{role.value}_fixes", "Corrective shapes", True):
        row = body.row(align=True)
        row.scale_y = 1.2
        row.operator("bt.sculpt_fix", text="Sculpt this pose", icon="SCULPTMODE_HLT")
        if role is Role.CHARACTER:
            row.operator("bt.auto_fix", text="Auto joints", icon="SHADERFX")
        for mesh in skinned_meshes(context, rig)[:4]:
            for name in correcting.shape_names(mesh):
                row, key = body.row(align=True), correcting.shape_key(mesh, name)
                if key:
                    row.prop(key, "mute", text="", icon="HIDE_ON" if key.mute else "HIDE_OFF", emboss=False)
                    row.label(text=name)
                    row.label(text=f"{key.value * 100:.0f}%")
                    row.operator("bt.drop_fix", text="", icon="TRASH", emboss=False).shape = name
        if role is Role.CHARACTER:
            body.operator("bt.mirror_fixes", text="Copy to other side", icon="MOD_MIRROR")
        save_row(body, Kind.CORRECTIVES, "shapes")


# Constraints


def _link(context: Context, op: Any) -> Result[str]:
    ends = linking.picked(context)
    needs = LINKS[op.link].needs_target
    if not ends or (needs and len(ends) < 2):
        return Err(Problem.WRONG_SELECTION, "Select what should follow, then Shift-select what it follows")
    target = ends[-1] if needs else None
    for owner in ends[:-1] if needs else ends:
        done = linking.add_link(context, owner, op.link, target)
        if isinstance(done, Err):
            return done
    return Ok(f"{LINKS[op.link].label}: {label_of(ends[0])}" + (f" to {label_of(target)}" if target else ""))


def _grab(context: Context, op: Any) -> Result[str]:
    ends = linking.picked(context)
    if len(ends) < 2:
        return Err(Problem.WRONG_SELECTION, "Select the thing, then Shift-select the hand that picks it up")
    return linking.grab(context, ends[0], ends[-1])


def _release(context: Context, op: Any) -> Result[str]:
    ends = linking.picked(context)
    held = [e for e in ends if isinstance(linking.release(context, e), Ok)]
    return Ok(f"{label_of(held[0])} is let go") if held else Err(Problem.NOT_FOUND, "Nothing you selected is being held")


def _unlink(context: Context, op: Any) -> Result[str]:
    return linking.remove_link(context, End(op.thing, op.bone), op.link, op.keep)


def _bake_links(context: Context, op: Any) -> Result[str]:
    return linking.bake_links(context, linking.picked(context))


def draw_constraints(layout: UILayout, context: Context) -> None:
    """Draw the constraint tool."""
    ends = linking.picked(context)
    if len(ends) >= 2:
        note(layout, f"{label_of(ends[0])}  \u2192  {label_of(ends[-1])}", "LINKED")
    else:
        note(layout, "Select what follows, then Shift-select what it follows")
    grid = layout.grid_flow(row_major=True, columns=2, even_columns=True, align=True)
    grid.scale_y = 1.25
    for key, link in LINKS.items():
        grid.operator("bt.link", text=link.label, icon=link.icon).link = key
    if body := section(layout, "handing", "Pick up and put down"):
        row = body.row(align=True)
        row.scale_y = 1.3
        row.operator("bt.grab", text="Pick up here", icon="VIEW_PAN")
        row.operator("bt.release", text="Let go here", icon="UNLINKED")
    rows = linking.links_on(ends) if ends else linking.all_links(context)
    broken = [r for r in linking.all_links(context) if r.problem]
    if rows and (body := section(layout, "links", f"{'On the selection' if ends else 'In the scene'} ({len(rows)})")):
        for row in rows[:10]:
            _draw_link(body, row)
        if len(rows) > 10:
            note(body, f"and {len(rows) - 10} more")
        body.operator("bt.bake_links", text="Turn into keyframes", icon="KEYFRAME")
    if broken and (body := section(layout, "broken", f"Broken ({len(broken)})", icon="ERROR")):
        for row in broken[:10]:
            line = body.row(align=True)
            line.label(text=f"{label_of(row.owner)}: {row.problem.lower()}")
            button = line.operator("bt.unlink", text="", icon="TRASH")
            button.thing, button.bone, button.link, button.keep = row.owner.thing, row.owner.bone, row.name, True
    save_row(layout, Kind.CONSTRAINTS, "constraints")


def _draw_link(layout: UILayout, row: Any) -> None:
    item = linking.find_link(row.owner, row.name)
    if item is None:
        return
    line = layout.row(align=True)
    label = LINKS[row.kind].label if row.kind else item.type.replace("_", " ").capitalize()
    line.prop(item, "mute", text="", icon="HIDE_ON" if item.mute else "HIDE_OFF", emboss=False)
    line.label(text=f"{label}  {row.target}" if row.target else label)
    line.prop(item, "influence", text="", slider=True)
    button = line.operator("bt.unlink", text="", icon="TRASH", emboss=False)
    button.thing, button.bone, button.link, button.keep = row.owner.thing, row.owner.bone, row.name, True


_HIDDEN = {"HIDDEN"}


def _hidden(name: str) -> dict[str, Any]:
    return {name: StringProperty(options=_HIDDEN)}


OPERATORS = (
    operator("markers", "Place markers", "Put markers on the joints of the selected mesh", _markers, {**_hidden("role"), **_hidden("style")}),
    operator("build_rig", "Build rig", "Make the rig and attach the mesh to it", _build),
    operator("cancel_markers", "Cancel", "Take the markers away", _cancel),
    operator("both_sides", "Both sides", "Get right-side markers too, for characters that aren't the same on both sides", lambda c, o: rigs.mirror_markers(c)),
    operator("edit_rig", "Adjust", "Bring the markers back to move joints. Weights, animation and your own bones stay", _edit, _hidden("role")),
    operator("attach", "Attach", "Attach the selected meshes, such as new clothes", _attach, _hidden("role")),
    operator("tidy_weights", "Clean weights", "Remove tiny weights, keep the 4 strongest, and make them add up", lambda c, o: _on_weights(c, tidy, "Weights are clean")),
    operator("mirror_weights", "Mirror weights", "Copy the left side's weights to the right. Change the side in the corner of the view",
             lambda c, o: _on_weights(c, lambda w: mirror(w, nearest_in, not o.to_left), "Weights are the same on both sides"),
             {"to_left": BoolProperty(name="Right to left", description="Copy the other way round")}),
    operator("reset_pose", "Rest pose", "Put every control back", _reset),
    operator("flip_pose", "Mirror pose", "Swap left and right", _flip),
    operator("key_pose", "Key pose", "Set keyframes on the selected controls, or on all of them", _key_all),
    operator("hand", "Hand", "Pose the hands. Select a control on one side to pose only that hand", _hand, _hidden("hand")),
    operator("switch_limb", "IK / FK", "Switch this limb over. It stays exactly where it is", _switch, _hidden("limb")),
    operator("rig_layer", "Show controls", "Show or hide these controls", _layer, _hidden("layer")),
    operator("sculpt_fix", "Sculpt this pose", "Pose the rig so it looks wrong, then sculpt it right. The fix blends in whenever the joint gets there", _sculpt),
    operator("sculpt_done", "Done", "Turn the sculpt into a corrective shape", _sculpt_done),
    operator("sculpt_cancel", "Cancel", "Throw the sculpt away", _sculpt_cancel),
    operator("auto_fix", "Auto joints", "Keep elbows, knees, shoulders and hips from collapsing when they bend", _auto_fix),
    operator("mirror_fixes", "Mirror shapes", "Copy each shape to the other side of the body", _mirror_fixes),
    operator("drop_fix", "Remove shape", "Take this corrective shape away", _drop_fix, _hidden("shape")),
    operator("drive", "Drive", "Roll the wheels, steer and lean along the selected curve, or along the keys on the root", _drive),
    operator("link", "Constrain", "Tie the selection to the last thing you selected", _link, {"link": EnumProperty(items=[(k, i.label, i.tip) for k, i in LINKS.items()], options=_HIDDEN)}),
    operator("grab", "Pick up", "The first thing gets held by the last one from this frame on, without a jump", _grab),
    operator("release", "Let go", "Put it down on this frame. It stays where it is", _release),
    operator("unlink", "Remove", "Take this constraint away and stay in place", _unlink, {**_hidden("thing"), **_hidden("bone"), **_hidden("link"), "keep": BoolProperty(default=True, options=_HIDDEN)}),
    operator("bake_links", "Turn into keyframes", "Keep the motion as plain keys and drop the constraints", _bake_links),
)
DRAWS = {"character": draw_rig(Role.CHARACTER), "vehicle": draw_rig(Role.VEHICLE), "prop": draw_rig(Role.PROP), "constraints": draw_constraints}
