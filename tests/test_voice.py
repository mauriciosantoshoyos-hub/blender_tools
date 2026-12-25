"""From a recording to a talking face."""

from __future__ import annotations

import struct
from collections import Counter
from itertools import pairwise
from pathlib import Path

import bmesh
import bpy
import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st
from mathutils import Quaternion, Vector

from blender_tools.agent import do
from blender_tools.core import expressions as faces_library
from blender_tools.core import mouth
from blender_tools.core.document import Kind
from blender_tools.core.expressions import EYE_CONTROLS, USUAL_EXPRESSIONS, Expression, ExpressionLibrary
from blender_tools.core.face_picture import draw_face, draw_mouth
from blender_tools.core.lips import MouthPlace, blend_shares, find_line, guess_place, lip_shares
from blender_tools.core.mouth import (
    CONTROLS,
    GLIDES,
    SOUNDS,
    USUAL,
    Beat,
    MouthLibrary,
    MouthShape,
    find_beats,
    find_holds,
    match_keys,
    recipe_for,
    tracks,
)
from blender_tools.core.result import Err, Ok
from blender_tools.core.rig import DEFORM
from blender_tools.core.voice import RATE, SILENCE, Phone, Sound, listen, read_wav, resample
from blender_tools.shell import expressing, faces, posing, rigs, talking
from blender_tools.shell.common import Role, activate
from blender_tools.shell.curve_tools import curves_of

# "He was not an ill disposed young man", from a LibriVox reading of Sense and Sensibility, which is in the public domain.
SPEECH = Path(__file__).parent / "speech.wav"


def wav(body: bytes, form: int = 1, channels: int = 1, rate: int = 16000, bits: int = 16) -> bytes:
    head = struct.pack("<HHIIHH", form, channels, rate, rate * channels * bits // 8, channels * bits // 8, bits)
    parts = b"fmt " + struct.pack("<I", 16) + head + b"LIST" + struct.pack("<I", 3) + b"abc\0" + b"data" + struct.pack("<I", len(body)) + body
    return b"RIFF" + struct.pack("<I", len(parts) + 4) + b"WAVE" + parts


# Reading files


WAVE = np.sin(np.arange(1600) * 0.1) * 0.5


@pytest.mark.parametrize(("body", "form", "bits"), [
    ((WAVE * 127 + 128).astype(np.uint8).tobytes(), 1, 8),
    ((WAVE * 32767).astype("<i2").tobytes(), 1, 16),
    (b"".join(int(v * 8388607).to_bytes(3, "little", signed=True) for v in WAVE), 1, 24),
    ((WAVE * 2147483647).astype("<i4").tobytes(), 1, 32),
    (WAVE.astype("<f4").tobytes(), 3, 32),
    (WAVE.astype("<f8").tobytes(), 3, 64),
])
def test_every_kind_of_wav(body: bytes, form: int, bits: int) -> None:
    sound = read_wav(wav(body, form, bits=bits))
    assert isinstance(sound, Ok)
    assert np.allclose(sound.value.samples, WAVE, atol=0.02)


def test_stereo_is_mixed() -> None:
    both = np.stack([WAVE, -WAVE], axis=1)
    sound = read_wav(wav((both * 32767).astype("<i2").tobytes(), channels=2))
    assert isinstance(sound, Ok)
    assert len(sound.value.samples) == len(WAVE) and abs(sound.value.samples).max() < 0.001


@pytest.mark.parametrize("data", [b"", b"ID3 not a wav at all", wav(b""), wav(b"\1\2\3\4", form=85), wav(b"\0" * 40)[:20], wav(b"\0" * 40, channels=0)])
def test_bad_files_are_refused(data: bytes) -> None:
    assert isinstance(read_wav(data), Err)


@given(st.binary(max_size=200))
def test_any_bytes_are_safe(data: bytes) -> None:
    read_wav(b"RIFF\0\0\0\0WAVE" + data)


@pytest.mark.parametrize("rate", [8000, 11025, 44100, 48000, 96000])
def test_another_rate_keeps_the_tone(rate: int) -> None:
    tone = np.sin(np.arange(rate) / rate * 440 * np.pi * 2).astype(np.float32)
    heard = resample(Sound(tone, rate)).samples
    wanted = np.sin(np.arange(len(heard)) / RATE * 440 * np.pi * 2)
    assert abs(len(heard) - RATE) <= 1
    assert np.abs(heard - wanted)[200:-200].max() < 0.01


# Listening


@pytest.fixture(scope="module")
def heard() -> tuple[Phone, ...]:
    sound = read_wav(SPEECH.read_bytes())
    assert isinstance(sound, Ok)
    phones = listen(sound.value, talking.speech_model())
    assert isinstance(phones, Ok)
    return phones.value


def near(beats: tuple[Beat, ...], shape: str, seconds: float, fps: float = 24.0) -> bool:
    return any(b.shape == shape and b.first / fps - 0.1 < seconds < b.last / fps + 0.1 for b in beats)


def test_real_speech_gets_the_right_shapes(heard: tuple[Phone, ...]) -> None:
    beats = find_beats(heard, USUAL, 24.0)
    # When each sound is said, worked out separately from the known words.
    for shape, seconds in (("Ee", 0.30), ("Oo", 0.37), ("Ah", 0.73), ("L", 1.41), ("Oh", 1.80), ("M", 2.38), ("Ah", 2.53)):
        assert near(beats, shape, seconds), (shape, seconds, beats)
    assert beats[0].shape == "" and beats[-1].shape == ""


def test_sounds_run_on_without_gaps(heard: tuple[Phone, ...]) -> None:
    assert all(a.end == b.start for a, b in pairwise(heard))
    assert heard[0].start == 0.0


def test_a_louder_recording_sounds_the_same(heard: tuple[Phone, ...]) -> None:
    sound = read_wav(SPEECH.read_bytes())
    assert isinstance(sound, Ok)
    quiet = listen(Sound(sound.value.samples * np.float32(0.2), sound.value.rate), talking.speech_model())
    assert isinstance(quiet, Ok)
    pairs = [(mine, theirs) for mine in heard for theirs in quiet.value if mine.name == theirs.name and abs(mine.start - theirs.start) < 0.05]
    assert len(pairs) > 0.8 * len(heard)


def test_silence_and_scraps_are_refused() -> None:
    model = talking.speech_model()
    assert isinstance(listen(Sound(np.zeros(RATE, np.float32), RATE), model), Err)
    assert isinstance(listen(Sound(np.ones(100, np.float32), RATE), model), Err)


# From sounds to keys


_PHONES = st.lists(st.tuples(st.sampled_from([*SOUNDS, *GLIDES, SILENCE]), st.integers(3, 40)), min_size=1, max_size=40)


@given(_PHONES, st.sampled_from([12.0, 24.0, 30.0, 60.0]))
def test_the_mouth_never_chatters(parts: list[tuple[str, int]], fps: float) -> None:
    ends = np.cumsum([length for _, length in parts])
    phones = [Phone(name, (end - length) / 100.0, end / 100.0) for (name, length), end in zip(parts, ends, strict=True)]
    beats = find_beats(phones, USUAL, fps)
    assert beats[0].first == 0 and all(a.last == b.first and a.shape != b.shape for a, b in pairwise(beats))
    shortest = max(1, round(0.07 * fps))
    assert all(b.last - b.first >= shortest or b.firm for b in beats[1:])
    holds = find_holds(beats, fps, 10)
    assert all(a.frame < b.frame for a, b in pairwise(holds)) and holds[0].frame >= 10
    for name, samples in tracks(holds, recipe_for(USUAL, None)).items():
        assert name in USUAL.names and all(0.0 <= value <= 1.0 for _, value in samples)


def test_an_m_is_closed_for_its_whole_sound() -> None:
    phones = (Phone("AA", 0.0, 0.5), Phone("M", 0.5, 0.75), Phone("AA", 0.75, 1.25), Phone(SILENCE, 1.25, 2.0))
    holds = find_holds(find_beats(phones, USUAL, 100.0), 100.0)
    closed = [h.frame for h in holds if "M" in h.shapes]
    assert closed == [46, 71]
    assert not holds[-1].shapes


def test_every_sound_has_a_shape_that_exists() -> None:
    known = {name.strip("+") for name in talking.speech_model().phones} - {"NSN", "SPN"}
    assert known == {*SOUNDS, *GLIDES, SILENCE}
    assert sorted(sound for shape in USUAL.shapes for sound in shape.sounds) == sorted(SOUNDS)
    assert {sound for parts in GLIDES.values() for sound, _ in parts} <= set(SOUNDS)


@pytest.mark.parametrize("names", [
    ("Basis", *USUAL.names), ("viseme_sil", "viseme_PP", "viseme_FF", "viseme_aa", "viseme_E", "viseme_I", "viseme_oh", "viseme_ou"), ("vrc.v_aa", "vrc.v_oh", "vrc.v_ou", "vrc.v_ih"),
    ("Fcl_MTH_A", "Fcl_MTH_I", "Fcl_MTH_U", "Fcl_MTH_E", "Fcl_MTH_O"), ("AI", "E", "O", "U", "MBP", "FV", "L", "etc"), ("あ", "い", "う", "え", "お"),
    ("eyeBlinkLeft", "jawOpen", "mouthFunnel", "mouthPucker", "mouthSmileLeft", "mouthSmileRight"),
])
def test_known_sets_of_shape_keys(names: tuple[str, ...]) -> None:
    found = match_keys(names)
    assert found is not None and {"Ah", "Ee", "Oh", "Oo"} <= set(found)
    assert {key for parts in found.values() for key in parts} <= set(names)


def test_other_shape_keys_are_not_a_mouth() -> None:
    assert match_keys(("Smile", "Blink", "elbow.L 90", "Room for the lips")) is None


# Lips


PLACE = MouthPlace((0.0, -1.0, 0.0), 0.5)


def test_touching_lips_are_told_apart() -> None:
    # Two rows on the same line: one joined to a point above, one to a point below.
    points = [(0.0, -1.0, 0.0), (0.0, -1.0, 0.1), (0.0, -1.0, 0.0), (0.0, -1.0, -0.1)]
    shares = lip_shares(points, [(0, 1), (2, 3)], PLACE)
    assert f"{DEFORM}lip_top" in shares[0] and f"{DEFORM}lip_low" in shares[2]


@given(st.dictionaries(st.sampled_from(["DEF-head", "DEF-jaw", "DEF-lip_top", "DEF-neck"]), st.floats(0.0, 1.0), max_size=4), st.floats(-1.0, 1.0), st.floats(-0.6, 0.6))
def test_weights_always_add_up(old: dict[str, float], x: float, z: float) -> None:
    lips = lip_shares([(x, -1.0, z)], [], PLACE).get(0, {})
    assert sum(blend_shares(old, lips, "DEF-head").values()) == pytest.approx(1.0, abs=2e-3)


def test_the_crease_between_the_lips_is_found() -> None:
    def skin(x: float, z: float) -> float:
        return -1.0 + 0.1 * np.exp(-(((z - 0.12) / 0.03) ** 2))

    assert find_line(PLACE, skin).middle[2] == pytest.approx(0.12, abs=0.03)
    assert find_line(PLACE, lambda x, z: -1.0) == PLACE


# In Blender


def character(context: bpy.types.Context, style: str = "human") -> bpy.types.Object:
    from blender_tools.shell import shapes

    made = shapes.add_starter(context, style)
    plan = rigs.plan_for(Role.CHARACTER, style, made)
    assert isinstance(plan, Ok)
    rigs.show_markers(context, Role.CHARACTER, plan.value, made)
    rig = rigs.build_from_markers(context, {})
    assert isinstance(rig, Ok)
    return rig.value


def opening(rig: bpy.types.Object, **shapes: float) -> float:
    """Return how far apart the lips' bones are, next to rest."""
    bones = rig.pose.bones
    for name in USUAL.names:
        bones["mouth"][name] = shapes.get(name, 0.0)
    posing.refresh(rig)
    gap = (bones["DEF-lip_top"].head - bones["DEF-lip_low"].head).z
    rest = (rig.data.bones["DEF-lip_top"].head_local - rig.data.bones["DEF-lip_low"].head_local).z
    return float(gap - rest) / faces.place_of({n: tuple(rig.data.bones[b].head_local) for n, b in (("mouth.L", "lip_corner.L"), ("lip_top", "lip_top"), ("lip_low", "lip_low"))}).half


@pytest.mark.parametrize("style", ["human", "toon", "quadruped", "bird"])
def test_any_character_gets_a_face(context: bpy.types.Context, style: str) -> None:
    rig = character(context, style)
    assert not talking.can_talk(rig)
    assert isinstance(faces.add_mouth(context, rig, faces.SIMPLE), Ok)
    assert talking.can_talk(rig)
    assert opening(rig, Ah=1.0) > 1.0 > opening(rig, Ee=1.0) > 0.3
    assert abs(opening(rig)) < 1e-4 and opening(rig, M=1.0) < 0.0
    left = rig.pose.bones["DEF-lip_corner.L"].head.x - rig.pose.bones["DEF-lip_corner.R"].head.x
    opening(rig, Oo=1.0)
    assert rig.pose.bones["DEF-lip_corner.L"].head.x - rig.pose.bones["DEF-lip_corner.R"].head.x < left * 0.7


def test_the_lips_follow_the_rig_exactly(context: bpy.types.Context) -> None:
    rig = character(context)
    faces.add_mouth(context, rig, faces.SIMPLE)
    lips = next(o for o in rig.children if o.get(faces.FACE_KEY) == "mouth")
    opening(rig, Ah=1.0)
    shown = lips.evaluated_get(context.evaluated_depsgraph_get()).to_mesh()
    before, after = [v.co.z for v in lips.data.vertices], [v.co.z for v in shown.vertices]
    top = lips.vertex_groups["DEF-lip_top"].index
    low = lips.vertex_groups["DEF-lip_low"].index
    moved = {group: [b - a for a, b, v in zip(before, after, lips.data.vertices, strict=True) if any(g.group == group and g.weight > 0.95 for g in v.groups)] for group in (top, low)}
    assert min(moved[top]) > 0.0 > max(moved[low])


def test_a_face_can_be_moved_and_keeps_its_animation(context: bpy.types.Context) -> None:
    rig = character(context)
    faces.add_mouth(context, rig, faces.SIMPLE)
    assert isinstance(talking.talk(context, rig, str(SPEECH), 1, 1.0), Ok)
    count = len(curves_of(rig))
    assert isinstance(rigs.edit_rig(context, rig), Ok)
    bpy.data.objects["mouth.L"].location.x *= 1.2
    assert isinstance(rigs.build_from_markers(context, {}), Ok)
    assert len(curves_of(rig)) == count
    assert sum(1 for o in rig.children if o.get(faces.FACE_KEY) == "mouth") == 1
    assert sum(1 for o in rig.children if o.get(faces.FACE_KEY) == "eye") == 2
    assert opening(rig, Ah=1.0) > 1.0


def head_with_lips(context: bpy.types.Context) -> bpy.types.Object:
    """A ball with a slit for a mouth, whose two lips touch."""
    built = bmesh.new()
    bmesh.ops.create_uvsphere(built, u_segments=48, v_segments=41, radius=1.0)
    line = [e for e in built.edges if all(abs(v.co.z - e.verts[0].co.z) < 1e-5 and v.co.y < -0.7 and abs(v.co.x) < 0.42 for v in e.verts)]
    height = min({round(e.verts[0].co.z, 4) for e in line}, key=lambda z: abs(z + 0.35))
    bmesh.ops.split_edges(built, edges=[e for e in line if abs(e.verts[0].co.z - height) < 1e-3])
    mesh = bpy.data.meshes.new("Head")
    built.to_mesh(mesh)
    head = bpy.data.objects.new("Head", mesh)
    context.collection.objects.link(head)
    return head


def test_a_mesh_with_its_own_mouth_opens_it(context: bpy.types.Context) -> None:
    rig, head = character(context), head_with_lips(context)
    size = 0.075 * rig["bt_size"] / 1.0
    head.scale = (size,) * 3
    plan = rigs.rig_plan(rig)
    assert isinstance(plan, Ok)
    slit_height = max(z for z, count in Counter(round(v.co.z, 4) for v in head.data.vertices).items() if count > 48)
    head.location = (0.0, 0.02, guess_place(plan.value.markers).middle[2] - slit_height * size)
    body = next(o for o in rig.children if o.type == "MESH")
    bpy.data.objects.remove(body)
    context.view_layer.update()
    activate(context, rig, (head,))
    assert isinstance(rigs.attach_more(context, rig), Ok)
    assert isinstance(faces.add_mouth(context, rig, faces.OWN), Ok)

    def slit() -> float:
        shown = head.evaluated_get(context.evaluated_depsgraph_get()).to_mesh()
        pairs: dict[tuple[float, ...], list[int]] = {}
        for v in head.data.vertices:
            pairs.setdefault(tuple(round(c, 4) for c in v.co), []).append(v.index)
        return max((shown.vertices[p[0]].co - shown.vertices[p[1]].co).length for p in pairs.values() if len(p) == 2)

    opening(rig)
    assert slit() < 1e-3
    opening(rig, Ah=1.0)
    assert slit() > 0.15
    assert not [o for o in rig.children if o.get(faces.FACE_KEY)]


def test_speaking_twice_replaces_only_the_mouth(context: bpy.types.Context) -> None:
    rig = character(context)
    faces.add_mouth(context, rig, faces.SIMPLE)
    rig.pose.bones["head"].keyframe_insert("rotation_quaternion", frame=5)
    rig.pose.bones["jaw"].keyframe_insert("rotation_quaternion", frame=5)
    context.scene.frame_end = 20
    assert isinstance(talking.talk(context, rig, str(SPEECH), 11, 1.0), Ok)
    first = {(c.data_path, c.array_index): [tuple(k.co) for k in c.keyframe_points] for c in curves_of(rig)}
    assert context.scene.frame_end > 70
    assert isinstance(talking.talk(context, rig, str(SPEECH), 11, 1.0), Ok)
    assert first == {(c.data_path, c.array_index): [tuple(k.co) for k in c.keyframe_points] for c in curves_of(rig)}
    assert len(context.scene.sequence_editor.strips) == 1
    assert isinstance(talking.quiet(context, rig), Ok)
    assert {c.data_path.split('"')[1] for c in curves_of(rig)} == {"head", "jaw"}
    assert not context.scene.sequence_editor.strips
    assert isinstance(talking.quiet(context, rig), Err)


def test_a_mesh_with_shape_keys_speaks(context: bpy.types.Context) -> None:
    bpy.ops.mesh.primitive_cube_add()
    cube = context.object
    for name in ("Basis", "jawOpen", "mouthFunnel", "mouthPucker", "mouthSmileLeft", "eyeBlinkLeft"):
        cube.shape_key_add(name=name)
    assert talking.find_faces(context) == (cube,)
    assert isinstance(talking.talk(context, cube, str(SPEECH), 1, 1.0), Ok)
    paths = {c.data_path for c in curves_of(cube.data.shape_keys)}
    assert paths == {f'key_blocks["{n}"].value' for n in ("jawOpen", "mouthFunnel", "mouthPucker", "mouthSmileLeft")}
    assert isinstance(talking.quiet(context, cube), Ok)


def test_an_assistant_can_make_it_talk(context: bpy.types.Context) -> None:
    answers = do(
        {"do": "starter", "starter": "toon"}, {"do": "markers", "role": "character", "style": "toon"}, {"do": "build_rig"},
        {"do": "add_mouth", "style": "simple"}, {"do": "talk", "sound": str(SPEECH), "first": 5}, {"do": "talk", "sound": "nowhere.wav"},
    )
    assert [a["ok"] for a in answers] == [True] * 5 + [False]


def test_a_rest_pose_closes_the_mouth(context: bpy.types.Context) -> None:
    rig = character(context)
    faces.add_mouth(context, rig, faces.SIMPLE)
    opening(rig, Ah=1.0)
    pose = posing.read_pose(rig, "shout")
    posing.reset_pose(rig)
    assert rig.pose.bones["mouth"]["Ah"] == 0.0
    posing.set_pose(rig, pose)
    assert rig.pose.bones["mouth"]["Ah"] == 1.0


def test_nudging_the_mouth_moves_every_lip(context: bpy.types.Context) -> None:
    rig = character(context)
    faces.add_mouth(context, rig, faces.SIMPLE)
    opening(rig, Ah=0.5)
    names = ("DEF-lip_top", "DEF-lip_low", "DEF-lip_corner.L", "DEF-lip_corner.R")
    before = {n: rig.pose.bones[n].head.copy() for n in names}
    rig.pose.bones["mouth"].location = Vector((0.01, 0.0, 0.0))
    posing.refresh(rig)
    assert all((rig.pose.bones[n].head - before[n]).x == pytest.approx(-0.01, abs=1e-4) for n in names)


# The library of shapes


NAMES = st.sampled_from([*USUAL.names, "New", "Grin", ""])
EDITS = st.lists(st.one_of(
    st.tuples(st.just("give"), st.sampled_from([*SOUNDS]), NAMES), st.tuples(st.just("add"), NAMES, NAMES), st.tuples(st.just("drop"), NAMES, NAMES),
    st.tuples(st.just("rename"), NAMES, st.text(max_size=8)),
), max_size=25)


@given(EDITS)
def test_no_edit_can_break_a_library(edits: list[tuple[str, str, str]]) -> None:
    library = USUAL
    acts = {"give": mouth.give_sound, "add": mouth.add_shape, "rename": mouth.rename_shape}
    for act, first, second in edits:
        done = mouth.drop_shape(library, first) if act == "drop" else acts[act](library, first, second)
        library = done.value if isinstance(done, Ok) else library
        assert mouth.check_library(library) == Ok(library)
    recipe_for(library, None)


def test_a_sound_moves_to_another_shape() -> None:
    changed = mouth.give_sound(USUAL, "W", "Oh")
    assert isinstance(changed, Ok)
    phones = (Phone(SILENCE, 0.0, 0.5), Phone("W", 0.5, 1.0), Phone(SILENCE, 1.0, 1.5))
    assert [b.shape for b in find_beats(phones, USUAL, 24.0)] == ["", "Oo", ""]
    assert [b.shape for b in find_beats(phones, changed.value, 24.0)] == ["", "Oh", ""]
    freed = mouth.give_sound(USUAL, "W", "")
    assert isinstance(freed, Ok) and [b.shape for b in find_beats(phones, freed.value, 24.0)] == [""]


@pytest.mark.parametrize("shapes", [(), (MouthShape("A"), MouthShape("a")), (MouthShape('A"]'),), (MouthShape("A", ("ZZ",)),), (MouthShape("A", ("M",)), MouthShape("B", ("M",)))])
def test_a_broken_library_is_refused(shapes: tuple[MouthShape, ...]) -> None:
    assert isinstance(mouth.check_library(MouthLibrary(shapes)), Err)


def test_every_shape_looks_different() -> None:
    pictures = [draw_mouth(shape, 48) for shape in USUAL.shapes]
    assert all(np.abs(a - b).mean() > 0.004 for i, a in enumerate(pictures) for b in pictures[:i])
    assert all(p.shape == (48, 48, 4) and p.min() >= 0.0 and p.max() <= 1.001 for p in pictures)


@given(st.fixed_dictionaries({name: st.floats(c.low * 2 - 0.5, c.high * 2) for name, c in CONTROLS.items()}))
def test_any_shape_can_be_drawn(controls: dict[str, float]) -> None:
    assert np.isfinite(draw_mouth(MouthShape("any", **controls), 24)).all()  # type: ignore[arg-type]


def talker(context: bpy.types.Context) -> bpy.types.Object:
    rig = character(context)
    assert isinstance(faces.add_mouth(context, rig, faces.SIMPLE), Ok)
    assert isinstance(talking.talk(context, rig, str(SPEECH), 1, 1.0), Ok)
    return rig


def test_changing_a_shape_changes_the_animation(context: bpy.types.Context) -> None:
    rig = talker(context)
    # This frame is in the middle of the "o" of "not".
    context.scene.frame_set(18)
    before = rig.pose.bones["DEF-lip_low"].head.z
    keys = len(curves_of(rig))
    context.scene.bt.mouth_shape = "Ah"
    context.scene.bt.mouth_drop = 0.3
    assert context.scene.bt.mouth_drop == pytest.approx(0.3)
    context.scene.frame_set(18)
    assert rig.pose.bones["DEF-lip_low"].head.z > before + 0.005
    assert len(curves_of(rig)) == keys


def test_renaming_a_shape_keeps_its_keys(context: bpy.types.Context) -> None:
    rig = talker(context)
    context.scene.frame_set(18)
    before = rig.pose.bones["DEF-lip_low"].head.copy()
    context.scene.bt.mouth_shape = "Ah"
    context.scene.bt.mouth_name = "Big open"
    assert context.scene.bt.mouth_shape == "Big open" and "Ah" not in rig.pose.bones["mouth"]
    context.scene.frame_set(18)
    assert (rig.pose.bones["DEF-lip_low"].head - before).length < 1e-6


def test_posing_a_new_shape_by_hand(context: bpy.types.Context) -> None:
    rig = talker(context)
    assert do({"do": "mouth_add", "name": "Grin"}, {"do": "mouth_sound", "sound": "IY", "shape": "Grin"})[-1]["ok"]
    assert not do({"do": "mouth_pose", "shape": "Grin"})[0]["ok"]
    rig.animation_data.action = None
    talking.show_shape(rig, "Grin")
    bones = rig.pose.bones
    bones["lip_corner.L"].location = (-0.004, 0.0, 0.003)
    bones["lip_top"].location = (0.0, 0.001, 0.002)
    bones["mouth"].location = (0.001, 0.0, 0.0)
    bones["jaw"].rotation_quaternion = Quaternion((1.0, 0.0, 0.0), -0.1)
    posing.refresh(rig)
    names = ("DEF-lip_top", "DEF-lip_low", "DEF-lip_corner.L", "DEF-lip_corner.R", "DEF-jaw")
    posed = {n: bones[n].head.copy() for n in names}
    assert isinstance(talking.take_pose(rig, "Grin"), Ok)
    assert bones["lip_corner.L"].location.length == 0.0
    for name, place in posed.items():
        assert (bones[name].head - place).length < 4e-4, name


def test_a_saved_set_goes_onto_another_face(context: bpy.types.Context) -> None:
    rig = talker(context)
    do({"do": "mouth_drop", "shape": "S"}, {"do": "mouth_add", "name": "Snarl", "like": "Ee"})
    saved = do({"do": "save", "kind": "mouth_shapes", "name": "Troll"}, {"do": "library", "kind": "mouth_shapes"})
    assert all(a["ok"] for a in saved), saved
    entry = saved[1]["data"][0]
    assert entry["name"] == "Troll"
    other = character(context, "toon")
    faces.add_mouth(context, other, faces.SIMPLE)
    context.scene.bt.voice_face = other
    assert do({"do": "use", "path": entry["path"]})[0]["ok"]
    assert talking.read_library(other) == talking.read_library(rig)
    assert "Snarl" in other.pose.bones["mouth"] and "S" not in other.pose.bones["mouth"]
    # Adjusting the joints later keeps the set.
    rigs.edit_rig(context, other)
    rigs.build_from_markers(context, {})
    assert "Snarl" in talking.read_library(other).names


def test_an_assistant_reads_shapes(context: bpy.types.Context) -> None:
    talker(context)
    text = str(do({"do": "read", "kind": Kind.MOUTH_SHAPES.value})[0]["data"])
    assert "Ah" in text and "AA" in text


# Expressions


def test_every_expression_looks_different() -> None:
    pictures = [draw_face(face, 64) for face in USUAL_EXPRESSIONS.expressions]
    assert all(np.abs(a - b).mean() > 0.004 for i, a in enumerate(pictures) for b in pictures[:i])
    assert all(face.use for face in USUAL_EXPRESSIONS.expressions)


@given(st.lists(st.tuples(st.sampled_from(["add", "drop", "rename"]), st.sampled_from([*USUAL_EXPRESSIONS.names, "New", ""]), st.text(max_size=8)), max_size=30))
def test_no_edit_can_break_the_expressions(edits: list[tuple[str, str, str]]) -> None:
    library = USUAL_EXPRESSIONS
    acts = {"add": lambda a, b: faces_library.add_expression(library, b, a), "drop": lambda a, b: faces_library.drop_expression(library, a), "rename": lambda a, b: faces_library.rename_expression(library, a, b)}
    for act, first, second in edits:
        done = acts[act](first, second)
        library = done.value if isinstance(done, Ok) else library
        assert faces_library.check_expressions(library) == Ok(library)


@pytest.mark.parametrize("faces_in", [(), (Expression("A"), Expression("a")), (Expression("A]"),), tuple(Expression(f"E{i}") for i in range(25))])
def test_a_broken_set_of_expressions_is_refused(faces_in: tuple[Expression, ...]) -> None:
    assert isinstance(faces_library.check_expressions(ExpressionLibrary(faces_in)), Err)


@pytest.mark.parametrize("style", ["human", "toon", "quadruped"])
def test_expressions_move_the_face(context: bpy.types.Context, style: str) -> None:
    rig = character(context, style)
    faces.add_mouth(context, rig, faces.SIMPLE)
    bones, names = rig.pose.bones, [f"DEF-{n}" for n in (*EYE_CONTROLS, "lip_corner.L")]
    place = {n: bones[n].tail.copy() for n in names}

    def moved(face: str, amount: float = 1.0) -> dict[str, float]:
        expressing.show_expression(rig, face, amount)
        return {n: (bones[n].tail - place[n]).z for n in names}

    happy, sad, blink, wink = moved("Happy"), moved("Sad"), moved("Blink"), moved("Wink")
    assert happy["DEF-lip_corner.L"] > 0.0 > sad["DEF-lip_corner.L"]
    assert sad["DEF-brow_in.L"] > 0.0 > sad["DEF-brow_out.L"]
    assert blink["DEF-lid_top.L"] < 0.0 and blink["DEF-lid_top.R"] == pytest.approx(blink["DEF-lid_top.L"], abs=1e-4)
    assert wink["DEF-lid_top.L"] < 0.0 and abs(wink["DEF-lid_top.R"]) < 1e-5
    assert max(map(abs, moved("").values())) < 1e-5


def test_a_closed_eye_covers_the_eyeball(context: bpy.types.Context) -> None:
    rig = character(context)
    faces.add_mouth(context, rig, faces.SIMPLE)
    expressing.show_expression(rig, "Blink")
    eye = rig.data.bones["DEF-eye.L"].head_local
    ahead = rig.matrix_world @ eye + Vector((0.0, -1.0, 0.0))
    hit = context.scene.ray_cast(context.evaluated_depsgraph_get(), ahead, Vector((0.0, 1.0, 0.0)))
    assert hit[0] and hit[4].get(faces.FACE_KEY) == "lids"
    expressing.show_expression(rig, "Surprised")
    hit = context.scene.ray_cast(context.evaluated_depsgraph_get(), ahead, Vector((0.0, 1.0, 0.0)))
    assert hit[0] and hit[4].get(faces.FACE_KEY) == "eye"


def test_talking_with_a_smile(context: bpy.types.Context) -> None:
    rig = talker(context)
    context.scene.frame_set(18)
    corner, lip = rig.pose.bones["DEF-lip_corner.L"].head.copy(), rig.pose.bones["DEF-lip_low"].head.copy()
    speech = {c.data_path: [tuple(k.co) for k in c.keyframe_points] for c in curves_of(rig)}
    assert do({"do": "express", "name": "Happy", "frame": 10})[0]["ok"]
    context.scene.frame_set(18)
    assert rig.pose.bones["DEF-lip_corner.L"].head.z > corner.z + 0.002
    # The mouth is still as open as the sound needs.
    assert abs(rig.pose.bones["DEF-lip_low"].head.z - lip.z) < 0.004
    after = {c.data_path: [tuple(k.co) for k in c.keyframe_points] for c in curves_of(rig)}
    assert all(after[path] == keys for path, keys in speech.items())


def test_changing_from_one_expression_to_another(context: bpy.types.Context) -> None:
    rig = character(context)
    faces.add_mouth(context, rig, faces.SIMPLE)
    good = do({"do": "express", "name": "Happy", "frame": 20, "frames": 5}, {"do": "express", "name": "Angry", "frame": 60, "frames": 5}, {"do": "express", "frame": 90})
    assert all(a["ok"] for a in good), good
    hub = rig.pose.bones["expression"]
    for frame, happy, angry in ((14, 0.0, 0.0), (20, 1.0, 0.0), (54, 1.0, 0.0), (60, 0.0, 1.0), (84, 0.0, 1.0), (90, 0.0, 0.0)):
        context.scene.frame_set(frame)
        assert (hub["Happy"], hub["Angry"]) == (pytest.approx(happy, abs=1e-4), pytest.approx(angry, abs=1e-4)), frame
    # Only what was used has curves.
    assert {c.data_path.split('"')[3] for c in curves_of(rig)} == {"Happy", "Angry"}


def test_posing_an_expression_by_hand(context: bpy.types.Context) -> None:
    rig = character(context)
    faces.add_mouth(context, rig, faces.SIMPLE)
    assert do({"do": "expression_add", "name": "Puzzled", "like": "Thinking"})[0]["ok"]
    assert not do({"do": "expression_pose", "name": "Puzzled"})[0]["ok"]
    expressing.show_expression(rig, "Puzzled")
    bones = rig.pose.bones
    bones["brow_in.R"].location = (0.002, 0.0, 0.006)
    bones["lid_top.R"].location = (0.0, 0.0, -0.005)
    bones["lip_low"].location = (0.0, 0.003, -0.002)
    posing.refresh(rig)
    names = ("DEF-brow_in.R", "DEF-brow_in.L", "DEF-lid_top.R", "DEF-lip_low")
    posed = {n: bones[n].tail.copy() for n in names}
    assert isinstance(expressing.take_expression(rig, "Puzzled"), Ok)
    assert bones["brow_in.R"].location.length == 0.0
    for name, place in posed.items():
        assert (bones[name].tail - place).length < 2e-4, name


def test_editing_an_expression_in_the_panel(context: bpy.types.Context) -> None:
    rig = character(context)
    faces.add_mouth(context, rig, faces.SIMPLE)
    do({"do": "express", "name": "Happy", "frame": 10})
    settings = context.scene.bt
    settings.expression = "Happy"
    settings.expression_name, settings.expression_use, settings.expression_lift = "Glad", "Presents", 0.1
    face = expressing.read_expressions(rig).find("Glad")
    assert face is not None and face.use == "Presents" and face.lift == pytest.approx(0.1)
    assert any('"Glad"' in c.data_path for c in curves_of(rig)) and not any('"Happy"' in c.data_path for c in curves_of(rig))


def test_a_saved_set_of_expressions_goes_onto_another_face(context: bpy.types.Context) -> None:
    rig = character(context)
    faces.add_mouth(context, rig, faces.SIMPLE)
    steps = do({"do": "expression_drop", "name": "Sleepy"}, {"do": "save", "kind": "expressions", "name": "Troll"}, {"do": "library", "kind": "expressions"})
    assert all(a["ok"] for a in steps), steps
    other = character(context, "toon")
    name = other.name
    assert not do({"do": "use", "path": steps[2]["data"][0]["path"]})[0]["ok"]
    # A refused step is undone, and undo makes every object anew.
    other = bpy.data.objects[name]
    faces.add_mouth(context, other, faces.SIMPLE)
    assert do({"do": "use", "path": steps[2]["data"][0]["path"]})[0]["ok"]
    assert "Sleepy" not in other.pose.bones["expression"]


def test_a_full_set_still_moves_the_face(context: bpy.types.Context) -> None:
    rig = character(context)
    faces.add_mouth(context, rig, faces.SIMPLE)
    many = ExpressionLibrary(tuple(Expression(f"Face {i}", drop=0.123456 + i / 97, up=0.12345 + i / 89, inner=-0.123456 - i / 83, lids=0.05) for i in range(24)))
    assert isinstance(expressing.write_expressions(rig, many), Ok)
    before = rig.pose.bones["DEF-brow_in.L"].head.z
    expressing.show_expression(rig, "Face 23")
    assert rig.pose.bones["DEF-brow_in.L"].head.z < before - 0.002
    assert all(d.is_valid and len(d.driver.expression) < 256 for d in rig.animation_data.drivers)


def test_the_open_shape_stays_on_the_face_while_it_changes(context: bpy.types.Context) -> None:
    rig = talker(context)
    context.scene.frame_set(18)
    assert bpy.ops.bt.mouth_pick(shape="Oo") == {"FINISHED"}
    context.scene.bt.mouth_drop = 0.9
    context.scene.bt.mouth_drop = 1.0
    assert (rig.pose.bones["mouth"]["Ah"], rig.pose.bones["mouth"]["Oo"]) == (0.0, 1.0)
    rig.update_tag(refresh={"TIME"})
    context.view_layer.update()
    assert (rig.pose.bones["mouth"]["Ah"], rig.pose.bones["mouth"]["Oo"]) == (0.0, 1.0)
    assert bpy.ops.bt.mouth_pick(shape="Oo") == {"FINISHED"}
    assert rig.pose.bones["mouth"]["Ah"] == pytest.approx(1.0, abs=0.05)


def test_moving_through_time_closes_the_open_shape(context: bpy.types.Context) -> None:
    rig = talker(context)
    context.scene.frame_set(5)
    assert bpy.ops.bt.mouth_pick(shape="Oo") == {"FINISHED"}
    assert bpy.ops.bt.expression_pick(name="Angry") == {"FINISHED"}
    assert any(c.mute for c in curves_of(rig))
    context.scene.frame_set(18)
    assert not any(c.mute for c in curves_of(rig)) and not context.scene.bt.mouth_shape and not context.scene.bt.expression
    hub = rig.pose.bones["mouth"]
    assert hub["Oo"] == pytest.approx(0.0, abs=0.05) and hub["Ah"] == pytest.approx(1.0, abs=0.05) and rig.pose.bones["expression"]["Angry"] == 0.0
