"""Build a rig in Blender from its plain description, or update one in place."""

from __future__ import annotations

import bpy
from bpy.types import Armature, Context, Object, PoseBone
from bpy.types import Constraint as BlenderConstraint
from mathutils import Vector

from ..core.names import LEFT, RIGHT, side_of
from ..core.rig import HIDDEN_LAYERS, ROOT, Bone, Constraint, Drive, Layer, Link, RigSpec, Shape
from ..core.widgets import WIRES
from .common import activate, in_mode

MADE = "bt_made"
LIMBS = "bt_limbs"
PALETTES = {LEFT: "THEME04", RIGHT: "THEME01", "": "THEME09"}


def build_rig(context: Context, spec: RigSpec, name: str, existing: Object | None = None) -> Object:
    """Make a rig, or update one without losing what was added to it.

    Positions in the description are in the rig's own space. Updating keeps the object, its animation, its pose, and any bones or
    constraints the user added by hand.

    Args:
        context: The current context.
        spec: The rig to build. It must already have passed `core.rig.check`.
        name: Name for a new rig.
        existing: The rig to update, when there is one.

    Returns:
        The armature object, selected and active.
    """
    rig = existing or _new_armature(context, name)
    with in_mode(context, rig, "EDIT"):
        _shape_bones(rig.data, spec)
    _organize(rig.data, spec)
    for pose_bone in rig.pose.bones:
        _forget_constraints(pose_bone)
    for bone in spec.bones:
        _dress(rig.pose.bones[bone.name], bone)
    _add_switches(rig, spec)
    for item in spec.constraints:
        _constrain(rig, item)
    for drive in spec.drives:
        _move_by_sliders(rig, drive)
    rig["bt_size"] = spec.size
    rig[LIMBS] = [
        {"name": limb.name, "switch": limb.switch, "fk": ",".join(limb.fk), "ik": ",".join(limb.ik),
         "handle": limb.handle, "pole": limb.pole, "reset": ",".join(limb.reset)}
        for limb in spec.limbs
    ]
    activate(context, rig)
    context.view_layer.update()
    return rig


def update_sliders(rig: Object, spec: RigSpec, owner: str) -> None:
    """Change a control's sliders, and what they move, without touching the rest of the rig.

    Args:
        rig: The rig, already built.
        spec: Its new description. Its bones are the same.
        owner: The control. Sliders it has that aren't in the description go away.
    """
    wanted = {switch.name for switch in spec.switches if switch.owner == owner}
    control = rig.pose.bones[owner]
    for name in [name for name, value in control.items() if isinstance(value, float) and not name.startswith("bt_") and name not in wanted]:
        del control[name]
    _add_switches(rig, spec)
    for drive in spec.drives:
        if drive.owner == owner:
            _move_by_sliders(rig, drive)
    # A bone that no shape moves any more goes back to where it belongs.
    driven = {(drive.bone, drive.path, drive.axis) for drive in spec.drives}
    for bone in {drive.bone for drive in spec.drives}:
        for axis in range(3):
            if (bone, "location", axis) not in driven:
                rig.pose.bones[bone].driver_remove("location", axis)
                rig.pose.bones[bone].location[axis] = 0.0


def _new_armature(context: Context, name: str) -> Object:
    rig = bpy.data.objects.new(name, bpy.data.armatures.new(name))
    context.collection.objects.link(rig)
    rig.show_in_front = True
    return rig


def _shape_bones(armature: Armature, spec: RigSpec) -> None:
    edit = armature.edit_bones
    wanted = {bone.name for bone in spec.bones}
    for old in [b for b in edit if b.get(MADE) and b.name not in wanted]:
        edit.remove(old)
    for bone in spec.bones:
        target = edit.get(bone.name) or edit.new(bone.name)
        target.use_connect = False
        target.head, target.tail = Vector(bone.head), Vector(bone.tail)
        target.align_roll(Vector(bone.front))
        target.use_deform = bone.deforms
        target[MADE] = True
    for bone in spec.bones:
        edit[bone.name].parent = edit[bone.parent] if bone.parent else None


def _organize(armature: Armature, spec: RigSpec) -> None:
    """Sort bones into named collections, with the inner workings hidden."""
    used = {bone.layer for bone in spec.bones}
    for layer in Layer:
        known = armature.collections_all.get(layer.value)
        if layer in used and known is None:
            known = armature.collections.new(layer.value)
            known.is_visible = layer not in HIDDEN_LAYERS
    for bone in spec.bones:
        target = armature.bones[bone.name]
        for old in tuple(target.collections):
            old.unassign(target)
        armature.collections_all[bone.layer.value].assign(target)


def _forget_constraints(pose_bone: PoseBone) -> None:
    for item in [c for c in pose_bone.constraints if c.name.startswith("BT ")]:
        item.driver_remove("influence")
        pose_bone.constraints.remove(item)


def _dress(target: PoseBone, bone: Bone) -> None:
    """Give a control its outline, color, and locks on what shouldn't move."""
    target.rotation_mode = "XYZ" if bone.layer in (Layer.FINGERS, Layer.PARTS) else "QUATERNION"
    if bone.name.endswith(("_roll.L", "_roll.R")):
        target.rotation_mode = "XYZ"
    target.lock_location = ("location" not in bone.free,) * 3
    target.lock_rotation = ("rotation" not in bone.free,) * 3
    target.lock_rotation_w = "rotation" not in bone.free
    target.lock_scale = ("scale" not in bone.free,) * 3
    if bone.shape is Shape.NONE:
        return
    target.custom_shape = _widget(bone.shape)
    target.custom_shape_scale_xyz = (bone.size,) * 3
    target.custom_shape_wire_width = 2.0
    target.bone.show_wire = True
    target.bone.color.palette = PALETTES[side_of(bone.name)]


def _widget(shape: Shape) -> Object:
    name = f"BT_{shape.value}"
    known = bpy.data.objects.get(name)
    if known and known.library is None:
        return known
    points, edges = WIRES[shape]
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(points, edges, ())
    return bpy.data.objects.new(name, mesh)


def _add_switches(rig: Object, spec: RigSpec) -> None:
    for switch in spec.switches:
        owner = rig.pose.bones[switch.owner]
        if switch.name not in owner:
            owner[switch.name] = switch.default
        owner.id_properties_ui(switch.name).update(
            min=0.0, max=1.0, soft_min=0.0, soft_max=1.0, default=switch.default, description=switch.label
        )


def _move_by_sliders(rig: Object, drive: Drive) -> None:
    pose_bone = rig.pose.bones[drive.bone]
    pose_bone.rotation_mode = "XYZ"
    pose_bone.driver_remove(drive.path, drive.axis)
    curve = pose_bone.driver_add(drive.path, drive.axis)
    curve.driver.type = "SCRIPTED"
    terms = []
    for index, (slider, amount) in enumerate(drive.parts):
        variable = curve.driver.variables.new()
        # One letter each, because Blender only allows 256 characters.
        variable.name = "abcdfghijklmnopqrstuvwxyz"[index]
        variable.targets[0].id = rig
        variable.targets[0].data_path = f'pose.bones["{drive.owner}"]["{slider}"]'
        terms.append(f"{'-' if amount < 0.0 else '+'}{variable.name}*{f'{abs(amount):.4g}'.removeprefix('0')}")
    # Plain sums like this run without Python, so they're fast and need no permission.
    curve.driver.expression = "".join(terms).removeprefix("+")


def _constrain(rig: Object, item: Constraint) -> None:
    pose_bone = rig.pose.bones[item.bone]
    made = pose_bone.constraints.new(item.link.value)
    made.name = f"BT {made.name}"
    if item.target:
        made.target, made.subtarget = rig, item.target
    if item.local:
        made.owner_space = "LOCAL"
        if item.target:
            made.target_space = "LOCAL"
    _details(made, rig, item)
    made.influence = item.influence
    if item.switch:
        _drive(rig, made, item)


def _details(made: BlenderConstraint, rig: Object, item: Constraint) -> None:
    if item.link is Link.IK:
        made.chain_count = item.chain
        made.use_stretch = False
        if item.pole:
            made.pole_target, made.pole_subtarget = rig, item.pole
            made.pole_angle = item.pole_angle
    elif item.link is Link.COPY_ROTATION:
        made.use_x, made.use_y, made.use_z = ("X" in item.axes, "Y" in item.axes, "Z" in item.axes)
        made.mix_mode = "ADD" if item.additive else "REPLACE"
    elif item.link is Link.COPY_LOCATION:
        made.use_offset = item.additive
    elif item.link is Link.LIMIT_ROTATION:
        made.use_limit_x = made.use_limit_y = made.use_limit_z = True
        made.min_x, made.min_y, made.min_z = item.low
        made.max_x, made.max_y, made.max_z = item.high
    elif item.link is Link.AIM:
        made.track_axis = "TRACK_Y"
    elif item.link is Link.STRETCH:
        made.rest_length = pose_length(rig, item.bone)
        made.volume = "VOLUME_XZX"


def pose_length(rig: Object, bone: str) -> float:
    """Return how long a bone is at rest."""
    return float(rig.data.bones[bone].length)


def _drive(rig: Object, made: BlenderConstraint, item: Constraint) -> None:
    curve = made.driver_add("influence")
    curve.driver.type = "SCRIPTED" if item.inverted else "AVERAGE"
    variable = curve.driver.variables.new()
    variable.name = "slider"
    variable.targets[0].id = rig
    variable.targets[0].data_path = f'pose.bones["{ROOT}"]["{item.switch}"]'
    if item.inverted:
        curve.driver.expression = "1 - slider"
