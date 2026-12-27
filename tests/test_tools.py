"""The tools at work in Blender, on their own and together."""

from __future__ import annotations

import itertools
import math
import sys
import time
from dataclasses import replace
from pathlib import Path

import bpy
import numpy as np
import pytest
from mathutils import Quaternion, Vector

from blender_tools.core import effects, exporting, lights, links, looks, render, shaders, story
from blender_tools.core.cameras import MOVES, SHOTS, CameraRig
from blender_tools.core.document import Kind
from blender_tools.core.drive import Feel
from blender_tools.core.model_recipes import RECIPES
from blender_tools.core.result import Err, Ok
from blender_tools.core.weights import Match
from blender_tools.shell import (
    caching,
    correcting,
    documents,
    editing,
    filming,
    finishing,
    lighting,
    linking,
    materials,
    modeling,
    motion,
    overview,
    posing,
    rendering,
    rigs,
    shapes,
    shelf,
    shipping,
    skin,
    storyboard,
    texturing,
    thumbs,
)
from blender_tools.shell import effects as fx
from blender_tools.shell.common import Role, activate, world_points

type Objects = tuple[bpy.types.Object, ...]


def rigged(context: bpy.types.Context, role: Role, starter: str, style: str, height: float = 0.0) -> tuple[bpy.types.Object, Objects]:
    """Add a starter model and rig it."""
    made = shapes.add_starter(context, starter, height)
    plan = rigs.plan_for(role, style, made)
    assert isinstance(plan, Ok), plan
    rigs.show_markers(context, role, plan.value, made)
    rig = rigs.build_from_markers(context, {})
    assert isinstance(rig, Ok), rig
    return rig.value, made


def hero(context: bpy.types.Context) -> tuple[bpy.types.Object, bpy.types.Object]:
    rig, made = rigged(context, Role.CHARACTER, "human", "human", 1.8)
    return rig, made[0]


def shown_points(obj: bpy.types.Object) -> np.ndarray:
    """A mesh's points as they look right now, in world space."""
    seen = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    return np.array([seen.matrix_world @ v.co for v in seen.data.vertices])


@pytest.mark.parametrize("body", ["human", "toon", "quadruped", "bird"])
def test_a_new_rig_leaves_the_mesh_exactly_where_it_was(context: bpy.types.Context, body: str) -> None:
    made = shapes.add_starter(context, body, 1.8)
    before = np.array(world_points(made))
    plan = rigs.plan_for(Role.CHARACTER, body, made)
    rigs.show_markers(context, Role.CHARACTER, plan.value, made)
    rig = rigs.build_from_markers(context, {}).value
    for value in (0.0, 1.0):
        for _, slider in posing.limb_names(rig):
            rig.pose.bones["root"][slider] = value
        posing.refresh(rig)
        assert np.abs(shown_points(made[0]) - before).max() < 1e-4


def test_ik_and_fk_switch_without_a_jump(context: bpy.types.Context) -> None:
    rig, body = hero(context)
    for _, slider in posing.limb_names(rig):
        rig.pose.bones["root"][slider] = 0.0
    for bone in rig.pose.bones:
        if "_fk" in bone.name:
            bone.rotation_quaternion = Quaternion((1, 0, 0), 0.6 if bone.name.startswith(("forearm", "shin")) else -0.2)
    posing.refresh(rig)
    for _ in range(2):
        before = shown_points(body)
        for name, _ in posing.limb_names(rig):
            assert isinstance(posing.switch_limb(rig, name), Ok)
        assert np.abs(shown_points(body) - before).max() < 2e-3


def test_rebuilding_keeps_weights_animation_and_own_bones(context: bpy.types.Context) -> None:
    rig, body = hero(context)
    motion.add_motion(context, rig, "walk", False, 1.0)
    action, weights = rig.animation_data.action, skin.read_weights(body).value.vertices
    activate(context, rig)
    bpy.ops.object.mode_set(mode="EDIT")
    mine = rig.data.edit_bones.new("my_bone")
    mine.head, mine.tail, mine.parent = (0, 0, 2), (0, 0, 2.2), rig.data.edit_bones["head"]
    bpy.ops.object.mode_set(mode="OBJECT")
    rigs.edit_rig(context, rig)
    bpy.data.objects["elbow.L"].location.y += 0.03
    again = rigs.build_from_markers(context, {}).value
    assert again == rig
    assert rig.animation_data.action == action
    assert rig.data.bones["my_bone"].parent.name == "head"
    assert skin.read_weights(body).value.vertices == weights


def test_poses_and_weights_move_between_characters(context: bpy.types.Context, tmp_path: Path) -> None:
    rig, body = hero(context)
    rig.pose.bones["torso"].location = (0.0, 0.0, -0.2)
    posing.set_pose(rig, posing.read_pose(rig, "p"))
    pose = posing.read_pose(rig, "Crouch")
    weights = skin.read_weights(body).value
    toon, made = rigged(context, Role.CHARACTER, "toon", "toon", 0.9)
    assert posing.set_pose(toon, pose) == Ok(len(pose.bones))
    assert toon.pose.bones["torso"].location.z == pytest.approx(-0.1, rel=0.05)
    done = skin.load_weights(made[0], weights, Match.SHAPE)
    assert done == Ok(len(made[0].data.vertices))


def test_joint_fixes_keep_volume_and_rest_when_idle(context: bpy.types.Context) -> None:
    rig, body = hero(context)
    assert isinstance(correcting.auto_correct(context, rig), Ok)
    posing.refresh(rig)
    keys = body.data.shape_keys.key_blocks
    assert len(keys) == 21
    assert max(k.value for k in keys[1:]) < 1e-3
    rig.pose.bones["root"]["arm_ik.L"] = 0.0
    rig.pose.bones["forearm_fk.L"].rotation_quaternion = Quaternion((1, 0, 0), math.radians(120))
    posing.refresh(rig)
    seen = body.evaluated_get(context.evaluated_depsgraph_get()).data.shape_keys
    assert (seen or body.data.shape_keys).key_blocks["Fix: Elbow bend.L"].value > 0.99


@pytest.mark.parametrize(("role", "starter", "style", "control"), [
    (Role.CHARACTER, "human", "human", "forearm_fk.L"), (Role.VEHICLE, "car", "car", "body"), (Role.PROP, "gear", "spinner", "spinner"),
])
def test_a_sculpted_fix_shows_exactly_what_was_sculpted(context: bpy.types.Context, role: Role, starter: str, style: str, control: str) -> None:
    rig, made = rigged(context, role, starter, style)
    if role is Role.CHARACTER:
        rig.pose.bones["root"]["arm_ik.L"] = 0.0
    bone = rig.pose.bones[control]
    bone.rotation_mode = "QUATERNION"
    bone.rotation_quaternion = Quaternion((1, 0, 0), 0.7)
    posing.refresh(rig)
    copy = correcting.start_sculpt(context, rig, made[0])
    assert isinstance(copy, Ok), copy
    bpy.ops.object.mode_set(mode="OBJECT")
    # Any vertex the bone moves will do.
    group = made[0].vertex_groups[str(copy.value[correcting.JOINT])].index
    index = next(v.index for v in made[0].data.vertices if any(g.group == group and g.weight > 0.9 for g in v.groups))
    goal = copy.value.data.vertices[index].co + Vector((0.01, 0.02, 0.03))
    copy.value.data.vertices[index].co = goal
    assert isinstance(correcting.finish_sculpt(context, rig), Ok)
    posing.refresh(rig)
    assert (Vector(correcting._deformed(context, made[0], rig)[index]) - goal).length < 5e-4


def test_planted_feet_dont_slide(context: bpy.types.Context) -> None:
    rig, _ = hero(context)
    for name in ("walk", "run", "sneak", "strut"):
        motion.add_motion(context, rig, name, True, 1.0)
        spots = []
        for frame in range(1, 60):
            context.scene.frame_set(frame)
            spots.append(rig.pose.bones["foot_ik.L"].matrix.translation.copy())
        floor = min(s.z for s in spots) + 1e-4
        slides = [abs(a.y - b.y) for a, b in itertools.pairwise(spots) if a.z < floor and b.z < floor]
        assert slides
        assert max(slides) < 1e-3


def test_switches_still_work_after_animating(context: bpy.types.Context) -> None:
    rig, body = hero(context)
    drivers = len(rig.animation_data.drivers)
    motion.add_motion(context, rig, "walk", False, 1.0)
    clip = motion.read_clip(rig).value
    motion.write_clip(rig, clip, 1)
    assert len(rig.animation_data.drivers) == drivers
    context.scene.frame_set(5)
    walking = shown_points(body)
    # Turning the leg's IK off has to move it, or the switch does nothing.
    for curve in [c for c in motion.curves_of(rig) if c.data_path.endswith('"leg_ik.L"]')]:
        for point in curve.keyframe_points:
            point.co.y = 0.0
        curve.update()
    context.scene.frame_set(5)
    assert np.abs(shown_points(body) - walking).max() > 0.05


def test_motion_capture_lands_on_our_character(context: bpy.types.Context) -> None:
    rig, _ = hero(context)
    motion.add_motion(context, rig, "walk", False, 1.0)
    names = {"DEF-hips": "mixamorig:Hips", "DEF-spine": "mixamorig:Spine", "DEF-chest": "mixamorig:Spine2", "DEF-head": "mixamorig:Head"}
    for side, word in ((".L", "Left"), (".R", "Right")):
        names |= {f"DEF-{ours}{side}": f"mixamorig:{word}{theirs}" for ours, theirs in (("upper_arm", "Arm"), ("forearm", "ForeArm"), ("thigh", "UpLeg"), ("shin", "Leg"), ("foot", "Foot"))}
    data = bpy.data.armatures.new("capture")
    capture = bpy.data.objects.new("capture", data)
    context.scene.collection.objects.link(capture)
    activate(context, capture)
    bpy.ops.object.mode_set(mode="EDIT")
    for ours, theirs in names.items():
        bone, source = data.edit_bones.new(theirs), rig.data.bones[ours]
        bone.head, bone.tail = source.head_local, source.tail_local
        bone.align_roll(source.matrix_local.to_3x3().col[2])
    bpy.ops.object.mode_set(mode="OBJECT")
    for frame in range(1, 13):
        context.scene.frame_set(frame)
        for ours, theirs in names.items():
            bone = capture.pose.bones[theirs]
            bone.matrix = rig.pose.bones[ours].matrix
            context.view_layer.update()
            bone.keyframe_insert("rotation_quaternion", frame=frame)
            bone.keyframe_insert("location", frame=frame)
    other, _ = hero(context)
    assert isinstance(motion.copy_capture(context, capture, other), Ok)
    for frame in (2, 7, 12):
        context.scene.frame_set(frame)
        for ours in names:
            a, b = capture.pose.bones[names[ours]].matrix.to_quaternion(), other.pose.bones[ours].matrix.to_quaternion()
            angle = math.degrees(a.rotation_difference(b).angle)
            assert min(angle, 360 - angle) < 3, (ours, frame)


def test_a_car_drives_to_the_end_of_the_road(context: bpy.types.Context) -> None:
    rig, _ = rigged(context, Role.VEHICLE, "car", "car")
    curve = bpy.data.curves.new("road", "CURVE")
    curve.dimensions = "3D"
    line = curve.splines.new("POLY")
    line.points.add(1)
    line.points[1].co = (0, -30, 0, 1)
    road = bpy.data.objects.new("road", curve)
    context.scene.collection.objects.link(road)
    assert isinstance(motion.drive_along(context, rig, rigs.rig_plan(rig).value, road, 100, Feel()), Ok)
    context.scene.frame_set(100)
    assert rig.pose.bones["root"].matrix.translation.y == pytest.approx(-30, abs=0.01)
    assert rig.pose.bones["wheel_front.L"].rotation_euler.x == pytest.approx(30 / 0.34, rel=0.01)


@pytest.mark.parametrize("starter", ["crate", "human"])
@pytest.mark.parametrize("recipe", ["clean", "game", "film", "low_poly"])
def test_modeling_jobs_leave_healthy_meshes(context: bpy.types.Context, recipe: str, starter: str) -> None:
    made = shapes.add_starter(context, starter)[:1]
    made[0].scale = (1.5, -1.0, 1.0)
    done = modeling.run_recipe(context, made, RECIPES[recipe])
    assert isinstance(done, Ok)
    left = {f.trouble.value for f in modeling.check_object(done.value[0])}
    assert left <= {"ngons", "holes", "inner_faces"} if recipe == "low_poly" else left <= set()


def test_a_badly_broken_mesh_is_fixed(context: bpy.types.Context) -> None:
    mesh = bpy.data.meshes.new("Cube")
    corners = [(x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
    faces = [(0, 1, 3, 2), (4, 5, 7, 6), (0, 4, 5, 1), (2, 6, 7, 3), (0, 2, 6, 4), (8, 9, 10, 11)]
    mesh.from_pydata([*corners, *(corners[i] for i in (1, 5, 7, 3)), (9, 9, 9)], (), faces)
    obj = bpy.data.objects.new("Cube", mesh)
    context.scene.collection.objects.link(obj)
    obj.scale = (3, 3, -3)
    assert len(modeling.check_object(obj)) >= 5
    modeling.run_step(context, (obj,), RECIPES["clean"].steps[1])
    assert modeling.check_object(obj) == ()
    assert tuple(obj.dimensions) == pytest.approx((6, 6, 6))


def test_picking_up_and_putting_down_never_jumps(context: bpy.types.Context) -> None:
    rig, _ = hero(context)
    motion.add_motion(context, rig, "walk", True, 1.0)
    cup = shapes.add_starter(context, "gear", 0.1)[0]
    held, hand, scene = links.End(cup.name), links.End(rig.name, "DEF-hand.L"), context.scene

    def place(frame: int) -> Vector:
        scene.frame_set(frame)
        return linking.place_of(held).translation.copy()

    start = place(10)
    assert isinstance(linking.grab(context, held, hand), Ok)
    assert (place(10) - start).length < 1e-5
    assert (place(9) - start).length < 1e-5
    carried = place(30)
    assert (carried - start).length > 0.2
    assert isinstance(linking.release(context, held), Ok)
    assert (place(30) - carried).length < 1e-5
    assert (place(60) - carried).length < 1e-5
    assert isinstance(linking.bake_links(context, [held]), Ok)
    assert (place(30) - carried).length < 1e-4
    assert not cup.constraints


def test_constraints_that_go_in_a_circle_are_refused(context: bpy.types.Context) -> None:
    rig, body = hero(context)
    other = shapes.add_starter(context, "gear")[0]
    assert isinstance(linking.add_link(context, links.End(other.name), "attach", links.End(rig.name, "head")), Ok)
    refused = linking.add_link(context, links.End(rig.name, "head"), "look_at", links.End(other.name))
    assert isinstance(refused, Err)
    assert "circle" in refused.message
    assert body.name


def test_materials_read_back_the_way_they_were_made(context: bpy.types.Context) -> None:
    made = shapes.add_starter(context, "barrel")[:1]
    for recipe in shaders.SHADERS.values():
        material = materials.give_material(made, recipe)
        read = materials.read_material(material).value
        assert [(layer.name, layer.pattern, layer.place) for layer in read.layers] == [(layer.name, layer.pattern, layer.place) for layer in recipe.layers]
        for wanted, found in zip(recipe.layers, read.layers, strict=True):
            assert all(found.dials[name] == pytest.approx(value, abs=1e-5) for name, value in wanted.dials.items())


def test_shaders_bake_to_images_that_build_the_same_surface(context: bpy.types.Context, tmp_path: Path) -> None:
    made = shapes.add_starter(context, "barrel")[:1]
    material = materials.give_material(made, shaders.SHADERS["plastic"])
    before = len(material.node_tree.nodes)
    baked = texturing.bake_textures(context, made[0], tmp_path / "bake", 64, 1)
    assert isinstance(baked, Ok)
    assert len(material.node_tree.nodes) == before
    image = bpy.data.images.load(str(tmp_path / "bake" / "Barrel_Roughness.png"))
    middle = np.array(image.pixels[:]).reshape(-1, 4)[:, 0]
    assert np.median(middle[middle > 0]) == pytest.approx(0.34, abs=0.03)
    assert texturing.sets_in(tmp_path / "bake") == (baked.value,) or texturing.sets_in(tmp_path / "bake")[0].images == baked.value.images


def test_storyboard_to_cameras_to_edit(context: bpy.types.Context) -> None:
    hero(context)
    main = context.scene
    board = storyboard.make_board(main)
    line = story.Stroke(((-0.2, 0.0), (0.2, 0.1)), (0.004, 0.006), "accent")
    panels = (story.Panel("sh010", 1.0, "Wide on the hero", "wide", (line,)), story.Panel("sh020", 2.0, "", "close_up"))
    storyboard.write_board(board, story.Storyboard(panels))
    read = storyboard.read_board(board)
    assert read.panels[0].strokes[0].tone == "accent"
    assert read.panels[0].note == "Wide on the hero"
    storyboard.write_board(board, story.moved(read, 1, -1))
    assert [len(p.strokes) for p in storyboard.read_board(board).panels] == [0, 1]
    assert isinstance(storyboard.make_shots(context, board, main), Ok)
    assert [m.name for m in sorted(main.timeline_markers, key=lambda m: m.frame)] == ["sh020", "sh010"]
    cut = editing.make_edit(main)
    assert editing.add_storyboard(cut) == Ok(2)
    assert isinstance(editing.add_scene(cut, main), Ok)
    assert editing.close_gaps(cut, 8) == Ok(3)
    saved = editing.read_cuts(cut)
    assert isinstance(editing.write_cuts(cut, saved), Ok)
    assert editing.read_cuts(cut) == saved


def test_the_edit_takes_sequences_with_any_name(context: bpy.types.Context, tmp_path: Path) -> None:
    page = np.ones((4, 4, 3), dtype=np.float32)
    for frame in range(1, 6):
        thumbs.save_picture(page, tmp_path / f"take one_{frame:03d}.png")
    cut = editing.make_edit(context.scene)
    strip = editing.add_media(cut, tmp_path, editing.look_in(tmp_path)[0])
    assert strip.right_handle - strip.left_handle == 5
    assert strip.elements[4].filename == "take one_005.png"


def fake_blender(folder: Path) -> str:
    """A stand-in for the Blender program, made from the Blender module."""
    if bpy.app.binary_path:
        return bpy.app.binary_path
    script = folder / "blender"
    script.write_text(
        f"#!{sys.executable}\nimport sys, bpy, runpy\na = sys.argv\nbpy.ops.wm.open_mainfile(filepath=a[2])\n"
        "s = a[a.index('--python') + 1]\nsys.argv = [s, *a[a.index('--'):]]\nrunpy.run_path(s, run_name='__main__')\n", encoding="utf-8")
    script.chmod(0o755)
    return str(script)


def test_background_renders_resume_where_they_stopped(context: bpy.types.Context, tmp_path: Path) -> None:
    rig, _ = hero(context)
    activate(context, rig)
    lighting.add_setup(context, lights.SETUPS["studio"])
    activate(context, rig)
    filming.add_camera(context, CameraRig(SHOTS["full"], MOVES["still"], 10))
    preset = replace(render.PRESETS["draft"], samples=2, scale=25)
    job = render.Job("Test shot", context.scene.name, "", preset, 1, 4)
    worker = rendering.launch(context, job, tmp_path / "out", fake_blender(tmp_path)).value
    for expected in (4, 2):
        while rendering.check(worker) is render.Status.RUNNING:
            time.sleep(0.2)
        assert rendering.check(worker) is render.Status.DONE, rendering.why_failed(worker)
        assert len(worker.seconds) == expected
        folder = Path(worker.job.folder)
        if expected == 4:
            (folder / "Test_shot_0002.png").unlink()
            (folder / "Test_shot_0003.png").unlink()
            worker = rendering.launch(context, worker.job, tmp_path / "out", fake_blender(tmp_path)).value
    assert isinstance(rendering.launch(context, worker.job, tmp_path / "out", "unused"), Err)


def test_a_cached_character_moves_exactly_like_the_live_one(context: bpy.types.Context, tmp_path: Path) -> None:
    rig, body = hero(context)
    motion.add_motion(context, rig, "run", True, 1.0)
    context.scene.frame_end = 12
    context.scene.frame_set(9)
    live = shown_points(body)
    assert isinstance(caching.write_motion(context, rig, tmp_path / "run.abc"), Ok)
    context.scene.frame_set(9)
    assert np.abs(shown_points(body) - live).max() < 1e-4
    assert caching.drop_motion(context, rig) == 1
    assert np.abs(shown_points(body) - live).max() < 1e-4


@pytest.mark.parametrize("target", exporting.EXPORTS)
def test_every_export_writes_a_file(context: bpy.types.Context, tmp_path: Path, target: str) -> None:
    if target == "usd" and not bpy.app.build_options.usd:
        pytest.skip("this Blender was built without USD")
    rig, body = hero(context)
    motion.add_motion(context, rig, "walk", False, 1.0)
    context.scene.frame_end = 5
    activate(context, rig)
    assert isinstance(shipping.export(context, exporting.EXPORTS[target], tmp_path / "2026.hero"), Ok)
    file = next(tmp_path.glob("2026*"))
    assert file.stat().st_size > 10_000
    if target != "godot":
        return
    faces = len(body.data.polygons)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(file))
    skeleton = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    assert not any(b.name.startswith(("MCH-", "foot_ik")) for b in skeleton.data.bones)
    assert faces > 1000


def test_the_scene_manager_counts_things_not_objects(context: bpy.types.Context) -> None:
    rig, body = hero(context)
    activate(context, rig)
    lighting.add_setup(context, lights.SETUPS["studio"])
    shapes.add_starter(context, "rock")
    items = {i.role: i for i in overview.read_scene(context)}
    assert set(items) == {"character", "light", "geometry"}
    assert items["character"].faces == len(body.data.polygons)
    assert items["light"].parts == 4
    overview.set_hidden(context, [rig.name], True)
    assert body.hide_get()
    overview.tidy(context)
    assert [c.name for c in context.scene.collection.children][:2] == ["Characters", "Set and geometry"]


def test_everything_works_together(context: bpy.types.Context, tmp_path: Path) -> None:
    """One character goes through every tool, and each one recognizes it."""
    library = tmp_path / "library"
    rig, body = hero(context)
    materials.give_material((body,), shaders.SHADERS["rust"])
    assert isinstance(correcting.auto_correct(context, rig), Ok)
    motion.add_motion(context, rig, "walk", True, 1.0)
    prop, _ = rigged(context, Role.PROP, "crate", "simple")
    assert isinstance(linking.grab(context, links.End(prop.name), links.End(rig.name, "DEF-hand.R")), Ok)
    activate(context, rig)
    assert isinstance(lighting.add_setup(context, lights.SETUPS["sunset"]), Ok)
    activate(context, rig)
    camera = filming.add_camera(context, CameraRig(SHOTS["medium"], MOVES["push_in"], 40))
    assert isinstance(filming.follow_subject(context, camera.value, True), Ok)
    before = (camera.value.matrix_world.translation - rig.pose.bones["torso"].matrix.translation).copy()
    context.scene.frame_set(40)
    after = camera.value.matrix_world.translation - rig.pose.bones["torso"].matrix.translation
    assert abs(after.y - before.y) < 0.1
    assert isinstance(finishing.apply_look(context.scene, looks.LOOKS["cinematic"]), Ok)
    activate(context, body)
    assert isinstance(fx.add_effect(context, effects.EFFECTS["embers"], (body,)), Ok)
    roles = {i.role for i in overview.read_scene(context)}
    assert {"character", "prop", "light", "camera", "effect"} <= roles
    activate(context, rig)
    saved = shelf.keep(context, Kind.MODEL, "Hero", library)
    assert isinstance(saved, Ok)
    assert shelf.picture_for(saved.value).exists()
    context.scene.frame_end = 3
    assert isinstance(caching.write_motion(context, rig, tmp_path / "hero.abc"), Ok)
    assert any(c.kind == "file" for c in caching.find_caches(context, lambda path: 0))
    assert rendering.concerns(render.Job("a", context.scene.name, "", render.PRESETS["preview"], 1, 2)) == ()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    document = documents.read(saved.value).value
    assert isinstance(documents.apply(bpy.context, document, documents.Options(), library), Ok)
    copy = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    assert isinstance(rigs.rig_plan(copy), Ok)
    assert isinstance(posing.switch_limb(copy, "arm.L"), Ok)


def test_pose_libraries_are_shared_as_one_file(context: bpy.types.Context, tmp_path: Path) -> None:
    rig, _ = hero(context)
    activate(context, rig)
    for name in ("Wave", "Sit"):
        assert isinstance(shelf.keep(context, Kind.POSE, name, tmp_path / "a"), Ok)
    entries = tuple(entry for _, entry in shelf.scan(tmp_path / "a", {}).values())
    assert shelf.pack_poses(entries, "Mine", tmp_path / "mine.json") == Ok(2)
    assert shelf.unpack_poses(tmp_path / "mine.json", tmp_path / "b") == Ok(2)
    assert {entry.name for _, entry in shelf.scan(tmp_path / "b", {}).values()} == {"Wave", "Sit"}


def test_poses_are_only_offered_to_the_right_kind_of_rig(context: bpy.types.Context, tmp_path: Path) -> None:
    rig, _ = hero(context)
    activate(context, rig)
    shelf.keep(context, Kind.POSE, "Wave", tmp_path)
    car, _ = rigged(context, Role.VEHICLE, "car", "car")
    activate(context, car)
    shelf.keep(context, Kind.POSE, "Doors open", tmp_path)
    assert {e.name: e.rig for _, e in shelf.scan(tmp_path, {}).values()} == {"Wave": "character", "Doors open": "vehicle"}


def test_a_render_keeps_the_fades_and_the_sound(context: bpy.types.Context, tmp_path: Path) -> None:
    from blender_tools.shell import editing

    source = context.scene
    source.camera = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    source.collection.objects.link(source.camera)
    source.frame_end = 40
    sound = source.sequence_editor_create().strips.new_sound("line", str(Path(__file__).parent / "speech.wav"), 1, 11)
    cut = editing.make_edit(source)
    live = editing.add_scene(cut, source, 21).value
    editing.fade_ends(cut, 12)
    picture = bpy.data.images.new("frame", 8, 8)
    for number in range(1, 41):
        picture.filepath_raw, picture.file_format = str(tmp_path / f"shot_{number:04d}.png"), "PNG"
        picture.save()
    new = editing.swap_in_render(cut, live, tmp_path).value
    assert (new.type, new.left_handle, new.right_handle) == ("IMAGE", 21, 61)
    assert editing._fade_keys(cut, new) == ((21, 0.0), (33, 1.0), (49, 1.0), (61, 0.0))
    heard = [s for s in cut.sequence_editor.strips if s.type == "SOUND"]
    assert [(s.left_handle, s.right_handle) for s in heard] == [(31, 61)] and sound.right_handle > 41
