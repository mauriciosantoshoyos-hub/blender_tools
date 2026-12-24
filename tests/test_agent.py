"""An assistant can use every tool, gets clear answers, and can't break the scene."""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

import bpy
import pytest
from test_undo import fingerprint

from blender_tools.agent import actions, command, describe, do, live, mcp
from blender_tools.agent.hands import HANDS, SHAPES
from blender_tools.core.calls import Action, Arg, Form, check_args, outline, read_step
from blender_tools.core.document import Kind
from blender_tools.core.result import Err, Ok
from blender_tools.core.toolbox import TOOLS
from blender_tools.shell.documents import HANDLERS

HERO = (
    {"do": "starter", "starter": "human", "height": 1.8},
    {"do": "markers", "role": "character", "style": "human"},
    {"do": "build_rig"},
)


def good(*steps: dict[str, object]) -> list[dict[str, object]]:
    """Run steps that should all work."""
    answers = do(*steps)
    assert all(a["ok"] for a in answers), answers[-1]
    assert len(answers) == len(steps)
    return answers


# What there is


def test_every_button_can_be_used() -> None:
    listed = {name for names in actions.TOOL_BUTTONS.values() for name in names}
    assert listed | actions.WINDOW_ONLY == set(actions.buttons())
    assert not listed & actions.WINDOW_ONLY


def test_every_tool_has_actions() -> None:
    tools = describe()["tools"]
    # Props are rigged with the same buttons as characters.
    assert set(TOOLS) - {"prop"} <= set(tools)


def test_every_argument_says_what_it_is() -> None:
    silent = [(a.name, arg.name) for a in actions.actions().values() for arg in a.args if not arg.tip]
    assert not silent


def test_everything_that_can_be_saved_can_be_read_and_written() -> None:
    assert set(SHAPES) == set(HANDLERS)
    for kind, shape in SHAPES.items():
        assert outline(shape), kind


def test_describe_one_thing() -> None:
    assert describe("starter")["args"]["starter"]["enum"][0] == "human"
    assert {a["do"] for a in describe("lights")["actions"]} == {"lights", "drop_lights"}
    assert "did you mean starter" in describe("startr")["error"]
    json.dumps(describe())


# What's asked for is checked


def test_read_step() -> None:
    step = read_step({"do": "place", "select": "Cube", "frame": 3, "at": [0, 0, 1], "set": {"pace": 2.0}})
    assert isinstance(step, Ok) and step.value.select == ("Cube",) and step.value.args == {"at": [0, 0, 1]}
    for wrong in (None, [], {}, {"do": 3}, {"do": "a", "select": 3}, {"do": "a", "frame": 1.5}, {"do": "a", "set": []}):
        assert isinstance(read_step(wrong), Err)


ARGS = (Arg("size", Form.NUMBER, low=0.0, high=2.0, usual=1.0), Arg("mode", Form.TEXT, needed=True, choices=("soft", "hard")), Arg("on", Form.SWITCH, usual=False))


@pytest.mark.parametrize(("given", "words"), [
    ({}, "needs mode: soft, hard"), ({"mode": "sofft"}, "did you mean soft"), ({"mode": "soft", "size": 3}, "between 0 and 2"),
    ({"mode": "soft", "size": True}, "a number"), ({"mode": "soft", "sise": 1}, "did you mean size"), ({"mode": "soft", "on": 1}, "true or false"),
])
def test_wrong_arguments_are_explained(given: dict[str, object], words: str) -> None:
    checked = check_args("shape", ARGS, given)
    assert isinstance(checked, Err) and words in checked.message


def test_usual_values_are_filled_in() -> None:
    assert check_args("shape", ARGS, {"mode": "soft"}) == Ok({"size": 1.0, "mode": "soft", "on": False})
    assert check_args("shape", ARGS, {"size": 2}, fill=False) == Ok({"size": 2.0})
    assert Action("a", "b", "c").changes


# Doing things


def test_a_whole_little_scene(context: bpy.types.Context) -> None:
    good(
        {"do": "frames", "last": 48}, {"do": "shape", "shape": "floor", "size": [10, 10, 1]}, {"do": "shader", "shader": "concrete"}, *HERO,
        {"do": "motion", "motion": "walk", "set": {"travel": True}}, {"do": "lights", "setup": "studio", "select": "Mannequin"},
        {"do": "camera", "shot": "full", "select": "Mannequin Rig"}, {"do": "camera_move", "move": "orbit"}, {"do": "look", "look": "cinematic"},
    )
    report = good({"do": "report"})[0]["data"]
    hero = next(t for t in report["things"] if t["name"] == "Mannequin Rig")
    assert hero["kind"] == "character" and hero["parts"] == ["Mannequin"] and hero["animated"]
    assert report["camera"] and report["light_rig"] and report["frames"] == [1, 48]


def test_what_was_made_is_told_without_clutter(context: bpy.types.Context) -> None:
    answers = good(*HERO)
    assert answers[0]["made"] == ["Mannequin"] and answers[1]["made"] == ["Rig Markers"]
    assert answers[2]["made"] == ["Mannequin Rig"] and "Rig Markers" in answers[2]["gone"]


def test_pick_up_and_put_down(context: bpy.types.Context) -> None:
    good(*HERO, {"do": "shape", "shape": "ball", "size": [0.2, 0.2, 0.2], "at": [-0.5, -0.4, 1.0], "name": "Ball"})
    good(
        {"do": "pose", "rig": "Mannequin Rig", "frame": 1, "key": True, "bones": {"root": {"settings": {"arm_ik.R": 1.0}}, "hand_ik.R": {"to": [-0.5, -0.4, 1.0]}}},
        {"do": "grab", "thing": "Ball", "to": "Mannequin Rig/hand_ik.R", "frame": 1},
        {"do": "pose", "rig": "Mannequin Rig", "frame": 20, "key": True, "bones": {"hand_ik.R": {"to": [-0.5, -0.4, 1.5]}}},
        {"do": "release", "thing": "Ball", "frame": 25},
        {"do": "pose", "rig": "Mannequin Rig", "frame": 40, "key": True, "bones": {"hand_ik.R": {"to": [-0.4, -0.2, 0.9]}}},
    )
    heights = []
    for frame in (1, 20, 40):
        context.scene.frame_set(frame)
        heights.append(bpy.data.objects["Ball"].matrix_world.translation.z)
    assert heights[1] - heights[0] == pytest.approx(0.5, abs=0.01)
    assert heights[2] == pytest.approx(heights[1], abs=0.01)
    link = good({"do": "links"})[0]["data"][0]
    assert link["to"] == "Mannequin Rig/hand_ik.R" and not link["problem"]


def test_a_new_pose_survives_on_something_animated(context: bpy.types.Context) -> None:
    good(*HERO, {"do": "pose", "frame": 1, "key": True, "bones": {"torso": {"turn": [40, 0, 0]}}})
    good({"do": "pose", "frame": 30, "key": True, "bones": {"torso": {"turn": [0, 0, 0]}}})
    rig, leans = bpy.data.objects["Mannequin Rig"], []
    for frame in (1, 30):
        context.scene.frame_set(frame)
        leans.append(rig.pose.bones["head"].head.y)
    assert abs(leans[0] - leans[1]) > 0.2


def test_things_move_together(context: bpy.types.Context) -> None:
    good({"do": "shape", "shape": "box", "name": "A"}, {"do": "shape", "shape": "box", "name": "B", "at": [1, 0, 0]})
    good({"do": "place", "things": ["A", "B"], "at": [0, 5, 0], "turn": [0, 0, 90]})
    assert tuple(round(v, 4) for v in bpy.data.objects["B"].matrix_world.translation) == (0.0, 6.0, 0.0)
    good({"do": "place", "things": ["A", "B"], "by": [0, 0, 3], "ground": True})
    assert bpy.data.objects["A"].matrix_world.translation.z == pytest.approx(0.0, abs=1e-5)


def test_copy_makes_a_working_twin(context: bpy.types.Context) -> None:
    good(*HERO)
    made = good({"do": "copy", "things": ["Mannequin Rig"], "count": 2, "step": [2, 0, 0]})[0]["made"]
    assert len(made) == 2
    twin = bpy.data.objects[made[0]]
    body = next(o for o in twin.children_recursive if o.type == "MESH")
    assert body.find_armature() == twin and twin.data != bpy.data.objects["Mannequin Rig"].data


def test_drive(context: bpy.types.Context) -> None:
    parts = good({"do": "starter", "starter": "car"})[0]["made"]
    rig = good({"do": "markers", "role": "vehicle", "style": "car", "select": parts}, {"do": "build_rig"})[1]["made"][0]
    good({"do": "path", "name": "Road", "points": [[0, 0, 0], [0, -20, 0]]}, {"do": "drive", "select": ["Road", rig], "set": {"path_frames": 60}})
    assert rig == "Body Rig"


def test_storyboard_drawing(context: bpy.types.Context) -> None:
    line = {"points": [[-0.2, 0.0], [0.2, 0.1]]}
    good({"do": "draw", "panels": [{"seconds": 1.5, "note": "Hero enters", "strokes": [line, {**line, "tone": "accent", "width": 0.01}]}, {"shot": "close_up"}]})
    board = good({"do": "read", "kind": "storyboard"})[0]["data"]["data"]
    assert [p["name"] for p in board["panels"]] == ["sh010", "sh020"] and len(board["panels"][0]["strokes"]) == 2
    good({"do": "shape", "shape": "box"}, {"do": "draw", "panels": [{}]}, {"do": "board_picture"}, {"do": "board_film"})
    assert not do({"do": "draw", "panels": [{"strokes": [{**line, "tone": "puce"}]}]})[0]["ok"]


def test_read_change_write(context: bpy.types.Context) -> None:
    good({"do": "shape", "shape": "ball"}, {"do": "shader", "shader": "plastic"})
    found = good({"do": "read", "kind": "shader"})[0]["data"]["data"]
    found["layers"][0]["color"] = [0.0, 1.0, 0.0]
    good({"do": "write", "kind": "shader", "name": "Green", "data": found})
    assert good({"do": "read", "kind": "shader"})[0]["data"]["data"]["layers"][0]["color"] == [0.0, 1.0, 0.0]
    broken = do({"do": "write", "kind": "shader", "data": {"label": "x", "layers": [{"name": 3}]}})[0]
    assert not broken["ok"] and "layers[0].name" in broken["message"]


def test_library_round_trip(context: bpy.types.Context) -> None:
    good({"do": "shape", "shape": "box"}, {"do": "shader", "shader": "gold"}, {"do": "save", "kind": "shader", "name": "My gold"})
    entry = good({"do": "library", "words": "gold"})[0]["data"][0]
    good({"do": "shape", "shape": "ball"}, {"do": "use", "path": entry["path"]})
    assert context.active_object.active_material.name.startswith("My gold")


def test_pictures(context: bpy.types.Context) -> None:
    good({"do": "shape", "shape": "box"}, {"do": "key", "keys": [{"frame": 1, "at": [0, 0, 0]}, {"frame": 9, "at": [0, 0, 2]}]})
    one, many = good({"do": "picture", "size": 64}, {"do": "picture", "size": 64, "view": "front", "frames": [1, 5, 9]})
    sizes = []
    for answer in (one, many):
        image = bpy.data.images.load(answer["pictures"][0])
        sizes.append(tuple(image.size))
        bpy.data.images.remove(image)
    assert sizes == [(64, 64), (128, 128)]


# Nothing breaks


@pytest.mark.parametrize("step", [
    {"do": "pose", "bones": {"nose": {}}}, {"do": "place", "things": ["Nobody"]}, {"do": "place", "at": [1, 2]}, {"do": "link", "link": "attach", "things": ["Mannequin"]},
    {"do": "shader", "shader": "gold", "select": []}, {"do": "mesh", "name": "x", "points": [[0, 0, 0]], "faces": [[0, 1, 2]]}, {"do": "path", "points": [[0, 0, 0]]},
    {"do": "motion", "motion": "walk", "set": {"pace": 99}}, {"do": "board_film", "frame": 30}, {"do": "build_rig", "select": ["Mannequin"]},
])
def test_what_cannot_be_done_changes_nothing(context: bpy.types.Context, step: dict[str, object]) -> None:
    good(*HERO)
    before = fingerprint()
    answer = do(step)[0]
    assert not answer["ok"] and answer["message"]
    assert fingerprint() == before and bpy.context.scene.frame_current == 1


def test_one_step_is_one_undo(context: bpy.types.Context) -> None:
    good(*HERO)
    before = fingerprint()
    good({"do": "motion", "motion": "run"}, {"do": "undo"})
    assert fingerprint() == before
    good({"do": "redo"})
    assert fingerprint() != before


def test_looking_is_not_a_step_to_undo(context: bpy.types.Context) -> None:
    good({"do": "shape", "shape": "box", "name": "One"}, {"do": "shape", "shape": "box", "name": "Two"}, {"do": "picture", "size": 64}, {"do": "report"})
    good({"do": "undo"})
    assert "Two" not in bpy.data.objects and "One" in bpy.data.objects
    good({"do": "undo"})
    assert "One" not in bpy.data.objects
    assert not do({"do": "undo"})[0]["ok"]
    good({"do": "redo", "steps": 2})
    assert {"One", "Two"} <= set(bpy.data.objects.keys())
    good({"do": "undo", "steps": 2}, {"do": "redo"})
    assert "Two" not in bpy.data.objects and "One" in bpy.data.objects


def test_going_back_keeps_what_a_script_did(context: bpy.types.Context) -> None:
    good({"do": "shape", "shape": "box", "name": "One"})
    bpy.data.objects["One"].location.x = 5.0
    assert not do({"do": "link", "link": "attach", "things": ["One"], "to": "Nobody"})[0]["ok"]
    assert bpy.data.objects["One"].location.x == 5.0


def test_a_bug_is_told_and_undone(context: bpy.types.Context, monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(context: bpy.types.Context, op: object) -> None:
        bpy.data.objects.new("Junk", None)
        bpy.data.objects["Box"].location.x = 9.0
        raise ValueError("oh no")

    good({"do": "shape", "shape": "box"})
    monkeypatch.setitem(HANDS, "place", type(HANDS["place"])(HANDS["place"].action, broken))
    answer = do({"do": "place"})[0]
    assert not answer["ok"] and "oh no" in answer["message"]
    assert "Junk" not in bpy.data.objects and bpy.data.objects["Box"].location.x == 0.0


def test_steps_stop_at_the_first_problem(context: bpy.types.Context) -> None:
    steps = ({"do": "shape", "shape": "box"}, {"do": "nothing"}, {"do": "shape", "shape": "ball"})
    assert [a["ok"] for a in do(*steps)] == [True, False]
    assert [a["ok"] for a in do(*steps, keep_going=True)] == [True, False, True]


# Ways in


def test_terminal(context: bpy.types.Context, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    steps, scene = tmp_path / "steps.json", tmp_path / "scene.blend"
    steps.write_text(json.dumps([{"do": "shape", "shape": "box", "name": "Hello"}]))
    assert command.main(["do", str(steps), "--save", str(scene)]) == 0
    assert scene.is_file()
    capsys.readouterr()
    assert command.main(["do", str(steps), "--open", str(scene)]) == 0
    assert command.main(["list", "shape"]) == 0
    assert command.main(["do", str(tmp_path / "missing.json")]) == 2


def test_the_terminal_prints_nothing_but_answers(tmp_path: Path) -> None:
    program = [bpy.app.binary_path, "--background", "--python-expr"] if bpy.app.binary_path else [sys.executable, "-c"]
    code = (
        f"import sys; sys.path.insert(0, {str(Path(command.__file__).parents[2])!r}); import blender_tools; blender_tools.register(); "
        "from blender_tools.agent.command import main; main(['do', 'steps.json', '--save', 'out.blend'])"
    )
    (tmp_path / "steps.json").write_text('[{"do": "shape", "shape": "box"}, {"do": "picture", "size": 64}]')
    done = subprocess.run([*program, code], cwd=tmp_path, capture_output=True, text=True, timeout=120, env={**os.environ, "XDG_DATA_HOME": str(tmp_path)})
    # The Blender program greets and says goodbye by itself, outside of ours.
    printed = done.stdout[done.stdout.index("[\n") : done.stdout.rindex("]") + 1]
    assert [a["ok"] for a in json.loads(printed)] == [True, True, True]


def test_the_window_only_answers_with_the_key(context: bpy.types.Context, tmp_path: Path) -> None:
    listener = live.Listener(tmp_path)
    try:
        file = tmp_path / live.KEY_FILE
        assert file.stat().st_mode & 0o077 == 0
        ask, answers = mcp.ask_window(file), []
        assert ask is not None
        asking = threading.Thread(target=lambda: answers.append(ask({"steps": [{"do": "shape", "shape": "box", "name": "Remote"}]})))
        asking.start()
        while asking.is_alive():
            listener.work()
            time.sleep(0.01)
        assert answers[0][0]["ok"] and "Remote" in bpy.data.objects
        with socket.create_connection(("127.0.0.1", json.loads(file.read_text())["port"])) as line:
            line.sendall(b'{"key": "guess", "steps": [{"do": "new"}]}\n')
            assert b"key is wrong" in line.recv(1000)
        assert "Remote" in bpy.data.objects
    finally:
        listener.close()
    assert not (tmp_path / live.KEY_FILE).exists()
    assert mcp.ask_window(tmp_path / live.KEY_FILE) is None


def test_mcp(context: bpy.types.Context) -> None:
    def call(method: str, **params: object) -> dict[str, object]:
        answer = mcp.reply({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, live.answer)
        assert answer is not None
        return answer

    assert call("initialize", protocolVersion="2025-06-18")["result"]["protocolVersion"] == "2025-06-18"
    assert {t["name"] for t in call("tools/list")["result"]["tools"]} == {"blender_tools_list", "blender_tools_do"}
    done = call("tools/call", name="blender_tools_do", arguments={"steps": [{"do": "shape", "shape": "box"}, {"do": "picture", "size": 64}]})["result"]
    assert [part["type"] for part in done["content"]] == ["text", "image"] and not done["isError"]
    assert call("tools/call", name="blender_tools_do", arguments={})["result"]["isError"]
    assert "error" in call("nonsense")
    assert mcp.reply({"jsonrpc": "2.0", "method": "notifications/initialized"}, live.answer) is None


def test_kinds_that_cannot_be_data_are_not_offered() -> None:
    assert Kind.MODEL not in SHAPES
