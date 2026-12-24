"""The pure logic, without Blender: plain values in, plain values out."""

from __future__ import annotations

import itertools
import json
import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from blender_tools.core import (
    bone_match,
    caches,
    cameras,
    codec,
    curves,
    document,
    drive,
    edit,
    effects,
    gaits,
    library,
    lights,
    looks,
    mesh_checks,
    model_recipes,
    places,
    poses,
    prop,
    render,
    scene,
    shaders,
    shapes,
    story,
    textures,
    vectors,
    vehicle,
    weights,
)
from blender_tools.core.character import BODIES, CharacterRig, build_character, place_markers
from blender_tools.core.correctives import Corrective, driver_text, strength
from blender_tools.core.names import flip_side
from blender_tools.core.parts import Part, by_corner, find_wheels
from blender_tools.core.result import Err, Ok, Problem
from blender_tools.core.rig import check

numbers = st.floats(-100, 100, allow_nan=False, allow_subnormal=False).map(lambda v: round(v, 4))
points = st.tuples(numbers, numbers, numbers)
units = st.tuples(*[st.floats(-1, 1, allow_nan=False, allow_subnormal=False)] * 4).filter(lambda q: sum(v * v for v in q) > 0.01).map(vectors.quat_normal)


def nearest_in(known: Sequence[vectors.Vec3]) -> weights.Nearest:
    """A slow but simple "closest points" lookup."""

    def nearest(point: vectors.Vec3, count: int) -> list[tuple[int, float]]:
        return sorted(((i, vectors.distance(point, other)) for i, other in enumerate(known)), key=lambda pair: pair[1])[:count]

    return nearest


# Files


def round_trip(kind: document.Kind, value: object) -> object:
    text = document.to_text(document.make_document(kind, "Thing", "2026-12-24T072800", value))
    read = document.from_text(text)
    assert isinstance(read, Ok)
    opened = document.open_as(read.value, kind, type(value))
    assert isinstance(opened, Ok), opened
    return opened.value


@pytest.mark.parametrize(("kind", "values"), [
    (document.Kind.SHADER, shaders.SHADERS), (document.Kind.LIGHT_RIG, lights.SETUPS), (document.Kind.LOOK, looks.LOOKS),
    (document.Kind.RENDER_PRESET, render.PRESETS), (document.Kind.MODEL_RECIPE, model_recipes.RECIPES), (document.Kind.EFFECT, effects.EFFECTS),
])
def test_every_preset_survives_saving(kind: document.Kind, values: dict[str, object]) -> None:
    for value in values.values():
        once = round_trip(kind, value)
        # Floats are rounded once on saving; after that nothing may change.
        assert round_trip(kind, once) == once


@given(st.dictionaries(st.text(min_size=1, max_size=12), st.tuples(points, units), max_size=6), st.text(max_size=20))
def test_poses_survive_saving(bones: dict[str, tuple[vectors.Vec3, vectors.Quat]], name: str) -> None:
    pose = poses.Pose(name, {n: poses.BonePose(at, turn, settings={"arm_ik.L": 0.5}) for n, (at, turn) in bones.items()}, 1.8)
    once = round_trip(document.Kind.POSE, pose)
    assert round_trip(document.Kind.POSE, once) == once


@given(st.text(max_size=200))
def test_any_text_is_read_without_crashing(text: str) -> None:
    assert isinstance(document.from_text(text), Err | Ok)


@given(st.recursive(st.none() | st.booleans() | st.integers() | st.floats(allow_subnormal=False) | st.text(max_size=5), lambda inner: st.lists(inner, max_size=4) | st.dictionaries(st.sampled_from(["name", "bones", "size", "x"]), inner, max_size=4), max_leaves=12))
def test_damaged_data_gives_an_error_not_a_crash(data: codec.Json) -> None:
    assert isinstance(codec.decode(poses.Pose, data), Err | Ok)


def test_errors_say_which_field_is_wrong() -> None:
    result = codec.decode(poses.Pose, {"name": "a", "bones": {"hips": {"location": [1, 2]}}})
    assert isinstance(result, Err)
    assert "bones.hips.location" in result.message


def test_wrong_kind_and_newer_version_are_refused() -> None:
    saved = document.make_document(document.Kind.POSE, "a", "now", poses.Pose("a", {}))
    opened = document.open_as(saved, document.Kind.LOOK, looks.Look)
    assert isinstance(opened, Err)
    assert opened.kind is Problem.WRONG_KIND
    newer = json.dumps({**json.loads(document.to_text(saved)), "version": 99})
    assert isinstance(document.from_text(newer), Err)


def test_file_names_start_with_the_time_and_are_safe() -> None:
    assert document.file_name(document.Kind.POSE, "Big / wave: hi!", "2026-12-24T072800") == "2026-12-24T072800-Big_wave_hi.pose.json"
    assert document.slug("  ") == "untitled"


# Maths


@given(units, units, st.floats(0, 1, allow_subnormal=False))
def test_blended_turns_stay_turns(a: vectors.Quat, b: vectors.Quat, t: float) -> None:
    assert math.isclose(sum(v * v for v in vectors.slerp(a, b, t)), 1.0, abs_tol=1e-6)


# Weights


def grid_weights() -> weights.MeshWeights:
    spots = tuple((x / 4.0, y / 4.0, 0.0) for x in range(-4, 5) for y in range(5))
    values = tuple(((0, 1.0),) if x > 0 else ((1, 0.5), (2, 0.5)) for x, _, _ in spots)
    return weights.MeshWeights(("arm.L", "arm.R", "spine"), spots, tuple((x, y) for x, y, _ in spots), values)


@pytest.mark.parametrize("match", list(weights.Match))
def test_weights_come_back_the_same_on_the_same_mesh(match: weights.Match) -> None:
    source = grid_weights()
    done = weights.transfer(source, weights.Surface(source.positions, source.uvs), match, nearest_in)
    assert isinstance(done, Ok)
    assert done.value == source.vertices


def test_weights_fit_a_bigger_mesh_somewhere_else() -> None:
    source = grid_weights()
    moved = tuple((x * 3 + 10, y * 3, z) for x, y, z in reversed(source.positions))
    done = weights.transfer(source, weights.Surface(moved), weights.Match.AUTO, nearest_in)
    assert isinstance(done, Ok)
    assert done.value == tuple(reversed(source.vertices))


@given(st.lists(st.tuples(st.integers(0, 9), st.floats(0.001, 5, allow_subnormal=False)), min_size=1, max_size=9, unique_by=lambda p: p[0]), st.integers(1, 6))
def test_clean_weights_add_up_and_stay_within_the_limit(pairs: list[tuple[int, float]], most: int) -> None:
    mesh = weights.MeshWeights(tuple(str(i) for i in range(10)), ((0.0, 0.0, 0.0),), (), (tuple(pairs),))
    clean = weights.tidy(mesh, most).vertices[0]
    assert 1 <= len(clean) <= most
    assert math.isclose(sum(w for _, w in clean), 1.0, abs_tol=1e-6)


def test_mirrored_weights_swap_sides() -> None:
    mesh = weights.mirror(grid_weights(), nearest_in)
    by_place = dict(zip(mesh.positions, mesh.vertices, strict=True))
    assert by_place[(-1.0, 0.0, 0.0)] == ((mesh.groups.index("arm.R"), 1.0),)
    assert by_place[(1.0, 0.0, 0.0)] == ((mesh.groups.index("arm.L"), 1.0),)


# Poses


@given(points, units)
def test_mirroring_a_pose_twice_changes_nothing(at: vectors.Vec3, turn: vectors.Quat) -> None:
    pose = poses.Pose("p", {"hand.L": poses.BonePose(at, turn, settings={"arm_ik.L": 1.0}), "head": poses.BonePose()})
    assert "hand.R" in poses.mirror_pose(pose).bones
    assert poses.mirror_pose(poses.mirror_pose(pose)) == pose


def test_poses_fit_other_sizes() -> None:
    pose = poses.Pose("jump", {"torso": poses.BonePose((0.0, 0.0, 0.5))}, 1.0)
    assert poses.fit_pose(pose, 2.0).bones["torso"].location == (0.0, 0.0, 1.0)


@given(st.text(max_size=10))
def test_flipping_a_name_twice_changes_nothing(name: str) -> None:
    assert flip_side(flip_side(name)) == name


# Rigs


@pytest.mark.parametrize("body", BODIES)
@pytest.mark.parametrize(("fingers", "face"), [(True, True), (False, False)])
def test_every_body_makes_a_sound_rig(body: str, fingers: bool, face: bool) -> None:
    built = build_character(CharacterRig(body, BODIES[body].markers, fingers, face))
    assert isinstance(built, Ok)
    assert check(built.value) == ()
    names = {bone.name for bone in built.value.bones}
    assert {flip_side(name) for name in names} == names


def test_missing_and_stacked_markers_are_explained() -> None:
    markers = dict(BODIES["human"].markers)
    del markers["elbow.L"]
    built = build_character(CharacterRig("human", markers))
    assert isinstance(built, Err)
    assert "elbow.L" in built.message
    stacked = {**BODIES["human"].markers, "neck": BODIES["human"].markers["head"]}
    assert isinstance(build_character(CharacterRig("human", stacked)), Err)


def test_arms_are_found_whatever_way_they_point() -> None:
    body = [p for piece in shapes.STARTERS["human"][1]().pieces for p in piece.points]
    level = [vectors.add((0.1, 0.005, 0.805), vectors.rotate(vectors.sub(p, (0.1, 0.005, 0.805)), vectors.Y, -0.75)) if p[0] > 0.11 and p[2] > 0.5 else p for p in body]
    placed = place_markers("human", level)
    assert isinstance(placed, Ok)
    shoulder, tip = placed.value.markers["upper_arm.L"], placed.value.markers["middle_tip.L"]
    assert abs(tip[2] - shoulder[2]) < 0.06


@pytest.mark.parametrize("style", vehicle.VEHICLES)
def test_every_vehicle_makes_a_sound_rig(style: str) -> None:
    plan = vehicle.plan_vehicle(style, (Part("Body", (-1.0, -2.0, 0.0), (1.0, 2.0, 1.5)),))
    assert isinstance(plan, Ok)
    assert isinstance(vehicle.build_vehicle(plan.value), Ok)


@pytest.mark.parametrize("style", prop.PROPS)
def test_every_prop_makes_a_sound_rig(style: str) -> None:
    plan = prop.plan_prop(style, (Part("A", (-1.0, -1.0, 0.0), (1.0, 1.0, 1.0)), Part("B", (-0.5, -0.5, 1.0), (0.5, 0.5, 3.0))))
    assert isinstance(plan, Ok)
    assert isinstance(prop.build_prop(plan.value), Ok)


def test_wheels_are_found_by_shape_and_sorted() -> None:
    wheels = [Part(f"part{i}", (x - 0.1, y - 0.3, 0.0), (x + 0.1, y + 0.3, 0.6)) for i, (x, y) in enumerate(((1, -2), (-1, -2), (1, 2), (-1, 2)))]
    found = find_wheels([Part("shell", (-1.2, -3.0, 0.2), (1.2, 3.0, 1.8)), *wheels])
    assert len(found) == 4
    assert by_corner(found)[(0, ".L")].name == "part0"


# Driving


def test_wheels_roll_exactly_as_far_as_the_road() -> None:
    wheel = vehicle.Wheel("w", (0.0, 0.0, 0.5), 0.5)
    motion = drive.drive(drive.follow_path([(0.0, 0.0, 0.0), (0.0, -10.0, 0.0)], 50), (wheel, vehicle.Wheel("b", (0.0, 2.0, 0.5), 0.5)), 24.0, drive.Feel())
    assert math.isclose(motion.wheels["w"][-1], 10.0 / 0.5, rel_tol=1e-6)
    assert max(map(abs, motion.steering)) < 1e-6


def test_the_outside_wheel_turns_more_in_a_corner() -> None:
    corner = [(10 - 10 * math.cos(a / 20), -10 * math.sin(a / 20), 0.0) for a in range(32)]
    pair = (vehicle.Wheel("left", (1.0, 0.0, 0.5), 0.5), vehicle.Wheel("right", (-1.0, 0.0, 0.5), 0.5), vehicle.Wheel("rear", (0.0, 2.0, 0.5), 0.5))
    motion = drive.drive(drive.follow_path(corner, 60), pair, 24.0, drive.Feel())
    assert motion.wheels["right"][-1] > motion.wheels["left"][-1] > 0


# Animation


@settings(max_examples=40)
@given(st.floats(0.02, 0.2, allow_subnormal=False), st.floats(0.5, 20, allow_subnormal=False), st.floats(0.005, 0.2, allow_subnormal=False))
def test_cleaned_curves_stay_within_the_limit(speed: float, size: float, tolerance: float) -> None:
    samples = [(float(f), math.sin(f * speed) * size) for f in range(150)]
    keys = curves.simplify(samples, tolerance)
    assert len(keys) <= len(samples)
    for frame, value in samples:
        left = max((k for k in keys if k.frame <= frame), key=lambda k: k.frame)
        right = min((k for k in keys if k.frame >= frame), key=lambda k: k.frame)
        assert abs(curves.value_at(left, right, frame) - value) <= tolerance + 1e-9


def test_cleanup_really_saves_keys() -> None:
    samples = [(float(f), math.sin(f / 12) * 2) for f in range(240)]
    assert len(curves.simplify(samples, 0.01)) < 40


def test_spikes_go_and_real_motion_stays() -> None:
    samples = [(float(f), float(f)) for f in range(20)]
    broken = [(f, 90.0 if f == 9 else v) for f, v in samples]
    assert curves.remove_spikes(broken, 3.0) == tuple(samples)


def test_loops_close() -> None:
    closed = curves.close_loop([(float(f), f * 0.1) for f in range(30)], 8)
    assert math.isclose(closed[0][1], closed[-1][1])


@pytest.mark.parametrize("name", gaits.GAITS)
@pytest.mark.parametrize("four_legs", [False, True])
def test_motions_loop_without_a_seam(name: str, four_legs: bool) -> None:
    cycle = gaits.make_cycle(gaits.GAITS[name], four_legs, 40.0)
    for beats in cycle.beats.values():
        for first, last in zip((*beats[0].move, *beats[0].turn), (*beats[-1].move, *beats[-1].turn), strict=True):
            assert math.isclose(first, last, abs_tol=1e-9)


def test_planted_feet_move_back_as_fast_as_the_body_moves_forward() -> None:
    gait = gaits.GAITS["walk"]
    cycle = gaits.make_cycle(gait, False, 40.0)
    first, second = cycle.beats["foot_ik.L"][2], cycle.beats["foot_ik.L"][6]
    foot = (second.move[1] - first.move[1]) / (second.frame - first.frame)
    assert math.isclose(foot, cycle.travel / cycle.frames, rel_tol=0.1)


@pytest.mark.parametrize("names", [
    ["mixamorig:Hips", "mixamorig:LeftArm", "mixamorig:LeftForeArm", "mixamorig:RightUpLeg", "mixamorig:RightLeg"],
    ["pelvis", "upperarm_l", "lowerarm_l", "thigh_r", "calf_r"], ["hips", "upper_arm.L", "forearm.L", "thigh.R", "shin.R"],
])
def test_other_skeletons_are_recognized(names: list[str]) -> None:
    found = bone_match.match_bones(names)
    assert [found.get(k) for k in ("hips", "upper_arm_fk.L", "forearm_fk.L", "thigh_fk.R", "shin_fk.R")] == names


# Corrective shapes


@given(units, units)
def test_the_driver_says_the_same_as_the_sum(goal: vectors.Quat, now: vectors.Quat) -> None:
    shape = Corrective("s", "b", goal, (0.0, 0.0, 0.0), ())
    if not driver_text(shape).startswith("max"):
        return
    w, x, y, z = now
    value = eval(driver_text(shape), {"max": max, "min": min, "acos": math.acos, "fabs": abs, "w": w, "x": x, "y": y, "z": z})
    assert math.isclose(value, strength(shape, now, (0.0, 0.0, 0.0)), abs_tol=1e-2)


def test_fixes_are_off_at_rest_and_full_in_the_pose() -> None:
    bend = vectors.quat_about(vectors.X, 1.5)
    shape = Corrective("s", "b", bend, (0.0, 0.0, 0.0), ())
    assert strength(shape, vectors.NO_TURN, vectors.ZERO) == 0.0
    assert math.isclose(strength(shape, bend, vectors.ZERO), 1.0, abs_tol=1e-6)
    slide = Corrective("s", "b", vectors.NO_TURN, (0.0, 2.0, 0.0), ())
    assert strength(slide, vectors.NO_TURN, (0.0, 1.0, 0.0)) == 0.5


# Everything else


def test_a_camera_frames_what_it_should() -> None:
    assert math.isclose(cameras.fit_distance(2.0, 50.0, 25.0), 4.0)
    rig = cameras.CameraRig(cameras.SHOTS["full"], cameras.MOVES["vertigo"], 50)
    start, end = cameras.camera_keys(rig, 1.8, 0.5, 20.25, 16 / 9)
    # In a vertigo shot the subject stays the same size while the camera pulls away.
    assert math.isclose(start.distance / start.lens, end.distance / end.lens)
    assert end.distance > start.distance * 2


def test_lights_go_where_they_say() -> None:
    front = lights.light_position(lights.Light("a", "AREA", 0, 0, 2, 1, 1))
    assert front == pytest.approx((0.0, -2.0, 0.0))
    assert lights.warmer(6500, 0.5) < 6500 < lights.warmer(6500, -0.5)


@dataclass(frozen=True)
class Shape:
    """A cube's arrays, to break in different ways."""

    points: list[tuple[float, float, float]]
    faces: list[tuple[int, ...]]


CUBE = Shape([(x, y, z) for x in (0.0, 1.0) for y in (0.0, 1.0) for z in (0.0, 1.0)], [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)])
FACTS = mesh_checks.ObjectFacts("Box", (1.0, 1.0, 1.0), True, True)


def problems(shape: Shape, facts: mesh_checks.ObjectFacts = FACTS) -> set[mesh_checks.Trouble]:
    sizes = np.array([len(f) for f in shape.faces], dtype=np.int64)
    edges = {tuple(sorted((f[i], f[(i + 1) % len(f)]))) for f in shape.faces for i in range(len(f))}
    mesh = mesh_checks.MeshData(np.array(shape.points), np.array(sorted(edges)), np.array([i for f in shape.faces for i in f]), np.cumsum(sizes) - sizes, sizes)
    return {f.trouble for f in mesh_checks.check_mesh(mesh, facts)}


@pytest.mark.parametrize(("shape", "expected"), [
    (CUBE, set()),
    (Shape(CUBE.points, CUBE.faces[1:]), {mesh_checks.Trouble.HOLES}),
    (Shape(CUBE.points, [CUBE.faces[0][::-1], *CUBE.faces[1:]]), {mesh_checks.Trouble.NORMALS}),
    (Shape(CUBE.points, [f[::-1] for f in CUBE.faces]), {mesh_checks.Trouble.NORMALS}),
    (Shape([*CUBE.points, (0.5, 0.5, 3.0)], CUBE.faces), {mesh_checks.Trouble.LOOSE}),
    (Shape([*CUBE.points, (0.0, 0.0, 0.0)], CUBE.faces), {mesh_checks.Trouble.LOOSE, mesh_checks.Trouble.DOUBLES}),
])
def test_mesh_problems_are_found_and_healthy_meshes_pass(shape: Shape, expected: set[mesh_checks.Trouble]) -> None:
    assert problems(shape) == expected


def test_object_problems_are_found() -> None:
    facts = mesh_checks.ObjectFacts("Cube.003", (2.0, -1.0, 1.0), False, False)
    trouble = mesh_checks.Trouble
    assert problems(CUBE, facts) == {trouble.SCALE, trouble.MIRRORED, trouble.NAME, trouble.NO_UVS, trouble.NO_MATERIAL}


@pytest.mark.parametrize("key", shapes.STARTERS)
def test_starter_pieces_are_closed_and_face_outward(key: str) -> None:
    for piece in shapes.STARTERS[key][1]().pieces:
        assert problems(Shape(list(piece.points), list(piece.faces))) <= {mesh_checks.Trouble.NGONS, mesh_checks.Trouble.ORIGIN}


def test_footage_is_sorted_into_sequences() -> None:
    names = ["shot2_0001.png", "shot2_0002.png", "shot2_0004.png", "shot10_1.exr", "shot10_2.exr", "clip.mp4", "music.wav", "poster.jpg", "notes.txt"]
    found = {m.name: m for m in edit.group_files(names)}
    assert found["shot2"].missing == (3,)
    assert found["shot10"].source is edit.Source.SEQUENCE
    assert [m.name for m in edit.group_files(names)] == ["clip", "music", "poster", "shot2", "shot10"]


@given(st.lists(st.integers(2, 200), min_size=1, max_size=8), st.integers(0, 60))
def test_lined_up_clips_leave_no_gaps(lengths: list[int], overlap: int) -> None:
    clips = [edit.Clip(str(i), edit.Source.MOVIE, "", i * 999, i * 999 + n) for i, n in enumerate(lengths)]
    placed = edit.end_to_end(clips, 1, overlap)
    assert [c.end - c.start for c in placed] == lengths
    for before, after in itertools.pairwise(placed):
        assert after.start <= before.end
        assert before.track != after.track or after.start == before.end


def test_renders_pick_up_where_they_stopped() -> None:
    job = render.Job("Shot 1", "Scene", "", render.PRESETS["hd"], 1, 5, 2)
    assert render.frame_file(job, 3) == "Shot_1_0003.png"
    assert render.missing_frames(job, frozenset({"Shot_1_0001.png"})) == (3, 5)
    assert render.read_progress("BT_FRAME 12 3.40") == (12, 3.4)
    assert render.read_progress("Fra:12 Mem:3M") is None
    assert render.clock(render.time_left([10.0] * 20, 400)) == "1h 06m"


def test_textures_are_recognized_by_name() -> None:
    names = ["Wood_Wall_BaseColor_2K.png", "Wood_Wall_Roughness_2K.png", "Wood_Wall_NormalDX_2K.png", "Wood_Wall_NormalGL_2K.png", "metal-plate_ao.jpg", "metal-plate_arm.jpg", "readme.txt"]
    metal, wood = textures.find_sets("/t", names)
    assert wood.name == "Wood_Wall"
    assert wood.images[textures.Channel.NORMAL] == "Wood_Wall_NormalGL_2K.png"
    assert not wood.flip_green
    assert set(metal.images) == {textures.Channel.SHADOW, textures.Channel.PACKED}


def test_the_scene_reads_in_a_sensible_order() -> None:
    items = [scene.Item("rock10", "geometry"), scene.Item("rock2", "geometry"), scene.Item("Hero", "character", faces=12400), scene.Item("Key", "light")]
    groups = scene.arrange(items, scene.Sort.NAME)
    assert [g.role for g in groups] == ["character", "geometry", "light"]
    assert [i.name for i in groups[1].items] == ["rock2", "rock10"]
    assert scene.count(12400) == "12.4k"
    assert scene.arrange(items, scene.Sort.NAME, "ROCK 2")[0].items[0].name == "rock2"


def test_storyboards_lay_out_in_time() -> None:
    assert story.starts([1.0, 2.0, 0.5], 24) == (1, 25, 73, 85)
    assert [story.panel_at(f, (1, 25, 73, 85)) for f in (1, 24, 25, 84, 999)] == [0, 0, 1, 2, 2]
    assert story.next_name(["sh010", "sh025"]) == "sh030"
    assert isinstance(story.without(story.Storyboard((story.Panel("a", 1.0),)), 0), Err)


def test_the_library_finds_things() -> None:
    entries = [library.Entry(str(i), kind, name, f"2026-01-0{i}") for i, (kind, name) in enumerate(((document.Kind.POSE, "Wave"), (document.Kind.SHADER, "Rust")), 1)]
    assert [e.name for e in library.search(entries, "")] == ["Rust", "Wave"]
    assert [e.name for e in library.search(entries, "wave pose")] == ["Wave"]
    assert library.page_of(tuple(entries * 10), 99, 12)[1] == 2
    assert places.data_folder("linux", {}, "/home/me") == "/home/me/.local/share/blender_tools"


def test_sizes_read_well() -> None:
    assert [caches.room(n) for n in (0, 999, 1500, 7_900_000, 250_000_000)] == ["0 B", "999 B", "1.5 KB", "7.9 MB", "250 MB"]


