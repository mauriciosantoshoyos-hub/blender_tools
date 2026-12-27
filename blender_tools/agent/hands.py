"""What a person does with the mouse, the keyboard and their eyes, as actions an assistant can ask for."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import bpy
from bpy.types import Context, Object

from ..core.animation import AnimationClip
from ..core.caches import CacheSetup
from ..core.calls import Action, Arg, Form, outline
from ..core.cameras import SHOTS, CameraRig
from ..core.character import CharacterRig
from ..core.codec import Json, decode, encode
from ..core.correctives import CorrectiveSet
from ..core.document import Document, Kind, slug
from ..core.edit import CutList
from ..core.effects import Effect
from ..core.expressions import ExpressionLibrary
from ..core.lights import LightSetup
from ..core.links import LINKS, LinkSetup, label_of
from ..core.looks import Look
from ..core.mouth import MouthLibrary
from ..core.poses import Pose
from ..core.prop import PropRig
from ..core.render import RenderPreset
from ..core.result import Err, Ok, Problem, Result
from ..core.scene import SceneView
from ..core.shaders import ShaderRecipe
from ..core.story import TONES, Panel, Storyboard, next_name
from ..core.textures import TextureSet
from ..core.vectors import Vec3
from ..core.vehicle import VehicleRig
from ..core.weights import MeshWeights
from ..shell import arranging, caching, documents, editing, linking, overview, posing, projects, rendering, reporting, storyboard, talking, thumbs
from ..shell.common import Role, now
from ..shell.subject import role_of
from ..ui.base import change_project, home_folder, library_folder, open_project, options, output_folder
from ..ui.pictures import session
from . import history


@dataclass(frozen=True, slots=True)
class Reply:
    """What an action answers with, when a sentence isn't enough.

    `data` is what was asked about. `pictures` are files worth looking at.
    """

    said: str = ""
    data: Json = None
    pictures: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Hand:
    """An action and what does it."""

    action: Action
    run: Callable[[Context, Any], Result[Any]]


@dataclass(frozen=True, slots=True)
class Drawing:
    """The panels to draw, as they're given."""

    panels: tuple[Panel, ...] = field(default=())


# How each kind of thing is stored, for reading and writing it directly.
SHAPES: Mapping[Kind, type] = {
    Kind.WEIGHTS: MeshWeights, Kind.CORRECTIVES: CorrectiveSet, Kind.POSE: Pose, Kind.CHARACTER_RIG: CharacterRig, Kind.VEHICLE_RIG: VehicleRig,
    Kind.PROP_RIG: PropRig, Kind.ANIMATION: AnimationClip, Kind.CONSTRAINTS: LinkSetup, Kind.LIGHT_RIG: LightSetup, Kind.CAMERA_RIG: CameraRig,
    Kind.SHADER: ShaderRecipe, Kind.LOOK: Look, Kind.STORYBOARD: Storyboard, Kind.EDIT: CutList, Kind.RENDER_PRESET: RenderPreset,
    Kind.SCENE_VIEW: SceneView, Kind.EFFECT: Effect, Kind.TEXTURE_SET: TextureSet, Kind.CACHE_SETUP: CacheSetup,
    Kind.MOUTH_SHAPES: MouthLibrary, Kind.EXPRESSIONS: ExpressionLibrary,
}
VIEWS: Mapping[str, tuple[float, float]] = {
    "angle": (32.0, 12.0), "front": (0.0, 6.0), "back": (180.0, 6.0), "left": (90.0, 6.0), "right": (-90.0, 6.0), "top": (0.0, 89.0),
}


def _vec(value: Any) -> Result[Vec3 | None]:
    if value is None:
        return Ok(None)
    if len(value) == 3 and all(isinstance(v, int | float) and not isinstance(v, bool) for v in value):
        return Ok((float(value[0]), float(value[1]), float(value[2])))
    return Err(Problem.INVALID_INPUT, "Places, turns and sizes are lists of 3 numbers, such as [0, 0, 1.5]")


def _things(context: Context, names: Sequence[str]) -> Result[tuple[Object, ...]]:
    """Return the named things, or what's selected when none are named."""
    if names:
        return arranging.find_things(names)
    chosen = tuple(context.selected_objects)
    return Ok(chosen) if chosen else Err(Problem.WRONG_SELECTION, "Name some things, or select them first")


# The file


def _new(context: Context, op: Any) -> Result[Any]:
    bpy.ops.wm.read_homefile(app_template="", use_empty=True, load_ui=False)
    history.forget()
    return Ok("A new, empty scene")


def _open(context: Context, op: Any) -> Result[Any]:
    path = Path(op.path).expanduser()
    if not path.is_file():
        return Err(Problem.NOT_FOUND, f"{path} isn't there")
    bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False)
    history.forget()
    return Ok(f"{path.name} is open")


def _save_file(context: Context, op: Any) -> Result[Any]:
    path = Path(op.path).expanduser() if op.path else Path(bpy.data.filepath)
    if not op.path and not bpy.data.filepath:
        return Err(Problem.INVALID_INPUT, "This file has no name yet; give it a path")
    path = path if path.suffix == ".blend" else path.with_name(f"{path.name}.blend")
    path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(path), compress=True)
    return Ok(Reply(f"Saved {path.name}", {"path": str(path)}))


def _repeat(times: int, once: Callable[[], Result[str]]) -> Result[Any]:
    done: Result[str] = Ok("")
    for _ in range(times):
        done = once()
        if isinstance(done, Err):
            return done
    return done


def _frames(context: Context, op: Any) -> Result[Any]:
    if op.last < op.first:
        return Err(Problem.INVALID_INPUT, "The last frame is before the first one")
    scene = context.scene
    scene.frame_start, scene.frame_end = op.first, op.last
    if op.fps:
        scene.render.fps, scene.render.fps_base = op.fps, 1.0
    return Ok(f"Frames {op.first} to {op.last}")


def _report(context: Context, op: Any) -> Result[Any]:
    return Ok(Reply("", reporting.scene_report(context)))


# Arranging


def _place(context: Context, op: Any) -> Result[Any]:
    things = _things(context, op.things)
    if isinstance(things, Err):
        return things
    places = [_vec(v) for v in (op.at, op.turn, op.size, op.by)]
    for spot in places:
        if isinstance(spot, Err):
            return spot
    at, turn, size, by = (p.value for p in places if isinstance(p, Ok))
    return arranging.place(context, things.value, arranging.Spot(at, turn, size), by, op.ground)


def _key(context: Context, op: Any) -> Result[Any]:
    things, keys = _things(context, op.things), decode(arranging.Keys, {"keys": op.keys})
    if isinstance(things, Err):
        return things
    if isinstance(keys, Err):
        return Err(Problem.INVALID_INPUT, keys.message.replace("data.", ""))
    if not keys.value.keys:
        return Err(Problem.INVALID_INPUT, "Give at least one key")
    return arranging.key_things(things.value, keys.value.keys)


def _copy(context: Context, op: Any) -> Result[Any]:
    things, step, turn = _things(context, op.things), _vec(op.step), _vec(op.turn)
    if isinstance(things, Err):
        return things
    if isinstance(step, Err):
        return step
    if isinstance(turn, Err):
        return turn
    zero = (0.0, 0.0, 0.0)
    made = arranging.copy_things(context, things.value, op.count, step.value or zero, turn.value or zero)
    return Ok(f"{len(made)} copies")


def _remove(context: Context, op: Any) -> Result[Any]:
    things = arranging.find_things(op.things)
    return things if isinstance(things, Err) else Ok(f"{arranging.remove_things(context, things.value)} removed")


def _rename(context: Context, op: Any) -> Result[Any]:
    things = arranging.find_things([op.thing])
    if isinstance(things, Err):
        return things
    things.value[0].name = op.name
    return Ok(Reply(f"It's called {things.value[0].name} now", {"name": things.value[0].name}))


def _primitive(context: Context, op: Any) -> Result[Any]:
    size = _vec(op.size)
    if isinstance(size, Err):
        return size
    if size.value and min(size.value) <= 0.0:
        return Err(Problem.INVALID_INPUT, "Every size has to be more than 0")
    made = arranging.make_primitive(context, op.name or op.shape.capitalize(), op.shape, size.value or (1.0, 1.0, 1.0))
    at = _vec(op.at)
    if isinstance(at, Err):
        return at
    return arranging.place(context, [made], arranging.Spot(at.value), None, False)


@dataclass(frozen=True, slots=True)
class _Mesh:
    points: tuple[Vec3, ...]
    faces: tuple[tuple[int, ...], ...]


def _mesh(context: Context, op: Any) -> Result[Any]:
    given = decode(_Mesh, {"points": op.points, "faces": op.faces})
    if isinstance(given, Err):
        return Err(Problem.INVALID_INPUT, given.message.replace("data.", ""))
    done = arranging.make_shape(context, op.name, given.value.points, given.value.faces)
    return done if isinstance(done, Err) else Ok("")


@dataclass(frozen=True, slots=True)
class _Path:
    points: tuple[Vec3, ...]


def _path(context: Context, op: Any) -> Result[Any]:
    given = decode(_Path, {"points": op.points})
    if isinstance(given, Err):
        return Err(Problem.INVALID_INPUT, given.message.replace("data.", ""))
    done = arranging.make_path(context, op.name, given.value.points, op.closed)
    return done if isinstance(done, Err) else Ok("")


# Looking


def _seen(context: Context, names: Sequence[str]) -> Result[tuple[Object, ...]]:
    if names:
        found = arranging.find_things(names)
        return found if isinstance(found, Err) else Ok(tuple({m.name: m for o in found.value for m in overview.family(context, o)}.values()))
    return Ok(tuple(o for o in context.visible_objects if role_of(o) not in {Role.HELPER, Role.LIGHT, Role.CAMERA} and not o.hide_render))


def _picture(context: Context, op: Any) -> Result[Any]:
    things = _seen(context, op.of)
    if isinstance(things, Err):
        return things
    if op.view == "camera" and context.scene.camera is None:
        return Err(Problem.NOT_FOUND, "There's no camera yet. Add one, or look from another side")
    wrong = [f for f in op.frames if not isinstance(f, int) or isinstance(f, bool)]
    if wrong:
        return Err(Problem.INVALID_INPUT, "frames should be whole numbers")
    folder, scene = output_folder(context, "pictures"), context.scene
    here, taken = scene.frame_current, []
    try:
        for frame in op.frames or [here]:
            if frame != scene.frame_current:
                scene.frame_set(frame)
            path = folder / f"{now()}-{slug(op.view)}-{frame:04d}.png"
            done = (
                thumbs.picture_through(scene, path, op.size) if op.view == "camera"
                else thumbs.picture_of(things.value, path, *VIEWS[op.view], size=op.size)
            )
            if not done:
                return Err(Problem.NOT_FOUND, "There's nothing to take a picture of")
            taken.append(path)
    finally:
        if scene.frame_current != here:
            scene.frame_set(here)
    if len(taken) > 1:
        whole = folder / f"{now()}-{slug(op.view)}-frames.png"
        thumbs.sheet(taken, whole)
        for path in taken:
            path.unlink(missing_ok=True)
        taken = [whole]
    return Ok(Reply("", {"path": str(taken[0])}, (str(taken[0]),)))


def _render(context: Context, op: Any) -> Result[Any]:
    scene = context.scene
    if op.what == "edit":
        cut = editing.edit_scene()
        if cut is None:
            return Err(Problem.NOT_FOUND, "There's no edit yet")
        scene = cut
    elif scene.camera is None:
        return Err(Problem.NOT_FOUND, "There's no camera yet")
    frames = None if op.what == "picture" else (op.first or scene.frame_start, op.last or scene.frame_end)
    if frames and frames[1] < frames[0]:
        return Err(Problem.INVALID_INPUT, "The last frame is before the first one")
    chosen = Path(op.path).expanduser() if op.path else output_folder(context, "renders") / f"{now()}-{slug(scene.name)}"
    done = rendering.render_now(scene, chosen.with_suffix("") if chosen.suffix in {".png", ".mp4"} else chosen, frames)
    if isinstance(done, Err):
        return done
    file, remark = done.value
    return Ok(Reply(remark, {"path": str(file)}, () if frames else (str(file),)))


# Rigs


def _controls(context: Context, op: Any) -> Result[Any]:
    rig = reporting.rig_named(context, op.rig)
    if isinstance(rig, Err):
        return rig
    limbs = [limb for limb, _ in posing.limb_names(rig.value)]
    return Ok(Reply("", {"rig": rig.value.name, "limbs": limbs, "controls": arranging.controls(rig.value)}))  # type: ignore[dict-item]


def _pose(context: Context, op: Any) -> Result[Any]:
    rig, moves = reporting.rig_named(context, op.rig), decode(arranging.BoneMoves, {"bones": op.bones})
    if isinstance(rig, Err):
        return rig
    if isinstance(moves, Err):
        return Err(Problem.INVALID_INPUT, moves.message.replace("data.", ""))
    return arranging.pose_bones(rig.value, moves.value.bones, op.key)


# Constraints


def _ends(names: Sequence[str]) -> Result[tuple[Any, ...]]:
    found = []
    for name in names:
        end = arranging.find_end(name)
        if isinstance(end, Err):
            return end
        found.append(end.value)
    return Ok(tuple(found))


def _link(context: Context, op: Any) -> Result[Any]:
    owners, target = _ends(op.things), _ends([op.to] if op.to else [])
    if isinstance(owners, Err):
        return owners
    if isinstance(target, Err):
        return target
    if not owners.value:
        return Err(Problem.INVALID_INPUT, "Say which things should follow")
    if LINKS[op.link].needs_target and not target.value:
        return Err(Problem.INVALID_INPUT, "Say what they should follow, with to")
    for owner in owners.value:
        done = linking.add_link(context, owner, op.link, target.value[0] if target.value else None)
        if isinstance(done, Err):
            return done
    return Ok(f"{LINKS[op.link].label}: {', '.join(label_of(o) for o in owners.value)}")


def _grab(context: Context, op: Any) -> Result[Any]:
    ends = _ends([op.thing, op.to])
    return ends if isinstance(ends, Err) else linking.grab(context, ends.value[0], ends.value[1])


def _release(context: Context, op: Any) -> Result[Any]:
    ends = _ends([op.thing])
    return ends if isinstance(ends, Err) else linking.release(context, ends.value[0])


def _links(context: Context, op: Any) -> Result[Any]:
    rows: list[Json] = [
        {"on": f"{r.owner.thing}/{r.owner.bone}" if r.owner.bone else r.owner.thing, "name": r.name, "link": r.kind, "to": r.target.replace(" \u203a ", "/"), "problem": r.problem}
        for r in linking.all_links(context)
    ]
    return Ok(Reply("", rows))


def _unlink(context: Context, op: Any) -> Result[Any]:
    ends = _ends([op.thing])
    return ends if isinstance(ends, Err) else linking.remove_link(context, ends.value[0], op.name, op.keep)


def _bake_links(context: Context, op: Any) -> Result[Any]:
    ends = _ends(op.things)
    return ends if isinstance(ends, Err) else linking.bake_links(context, ends.value)


# Drawing


def _draw(context: Context, op: Any) -> Result[Any]:
    given = [{"seconds": 2.0, **p, "strokes": [_stroke(s) for s in p.get("strokes", ())]} if isinstance(p, Mapping) else p for p in op.panels]
    for panel in given:
        if isinstance(panel, dict):
            panel.setdefault("name", "")
    drawing = decode(Drawing, {"panels": given})
    if isinstance(drawing, Err):
        return Err(Problem.INVALID_INPUT, drawing.message.replace("data.", ""))
    if not drawing.value.panels:
        return Err(Problem.INVALID_INPUT, "Give at least one panel")
    unknown = [s.tone for p in drawing.value.panels for s in p.strokes if s.tone not in TONES] + [p.shot for p in drawing.value.panels if p.shot not in SHOTS]
    if unknown:
        return Err(Problem.INVALID_INPUT, f"There's no tone or shot called {unknown[0]}. Tones: {', '.join(TONES)}. Shots: {', '.join(SHOTS)}")
    board = storyboard.board_scene()
    before = storyboard.read_board(board).panels if board and op.add else ()
    panels = list(before)
    for panel in drawing.value.panels:
        panels.append(panel if panel.name else replace(panel, name=next_name([p.name for p in panels])))
    storyboard.write_board(board or storyboard.make_board(context.scene), Storyboard(tuple(panels)))
    return Ok(f"{len(panels)} panels on the storyboard")


def _stroke(given: Any) -> Any:
    """Fill in what's left out of a stroke, so a line can be just its points."""
    if not isinstance(given, Mapping):
        return given
    points = given.get("points") or ()
    width = given.get("width", 0.004)
    rest = {k: v for k, v in given.items() if k != "width"}
    return {"tone": "ink", "widths": [width] * len(points), **rest}


def _look_at_board(context: Context, op: Any) -> Result[Any]:
    scene = storyboard.board_scene()
    if scene is None:
        return Err(Problem.NOT_FOUND, "There's no storyboard yet")
    folder, aspect, paths = output_folder(context, "pictures"), scene.render.resolution_x / scene.render.resolution_y, []
    for index, panel in enumerate(storyboard.read_board(scene).panels):
        path = folder / f"{now()}-panel-{index:03d}.png"
        thumbs.picture_of_panel(panel, path, aspect)
        paths.append(path)
    whole = folder / f"{now()}-storyboard.png"
    thumbs.sheet(paths, whole)
    for path in paths:
        path.unlink(missing_ok=True)
    return Ok(Reply("", {"path": str(whole)}, (str(whole),)))


# The project


def _project(context: Context, op: Any) -> Result[Any]:
    found = open_project(context)
    if isinstance(found, Err):
        return found
    recent: list[Json] = list(projects.read_desk(home_folder()).recent)
    place = found.value
    if place is None:
        return Ok(Reply("No project is open", {"recent": recent}))
    return Ok(Reply("", {
        "folder": str(place.folder), "settings": encode(place.project), "fits": projects.fits(context.scene, place.project),
        "scenes": [str(p) for p in projects.scene_files(place)], "library": str(library_folder(context)), "recent": recent,
    }))


def _project_set(context: Context, op: Any) -> Result[Any]:
    given = {name: getattr(op, name) for name in ("name", "tracker", "fps", "width", "height", "own_library", "folders")}
    changes = {name: value for name, value in given.items() if value is not None}
    if not changes:
        return Err(Problem.INVALID_INPUT, "Say what to change")
    done = change_project(context, changes)
    return done if isinstance(done, Err) else Ok(Reply(f"{done.value.project.name} is saved", encode(done.value.project)))


# Reading and writing anything


def _read(context: Context, op: Any) -> Result[Any]:
    found = documents.capture(context, Kind(op.kind))
    return found if isinstance(found, Err) else Ok(Reply("", {"name": found.value.name, "data": encode(found.value.value)}))


def _write(context: Context, op: Any) -> Result[Any]:
    return documents.apply(context, Document(Kind(op.kind), op.name or op.kind, now(), op.data), options(context), Path())


def _outline(context: Context, op: Any) -> Result[Any]:
    return Ok(Reply("Names ending in ? can be left out", outline(SHAPES[Kind(op.kind)])))


def _library(context: Context, op: Any) -> Result[Any]:
    session().fresh = False
    found = session().entries(library_folder(context), op.words, Kind(op.kind) if op.kind else None)
    rows: list[Json] = [{"name": e.name, "kind": e.kind.value, "path": e.path, "picture": e.picture} for e in found]
    return Ok(Reply("", rows))


def _caches(context: Context, op: Any) -> Result[Any]:
    rows: list[Json] = [
        {"owner": c.owner, "slot": c.slot, "label": c.label, "kind": c.kind, "state": c.state.value} for c in caching.find_caches(context, lambda path: 0)
    ]
    return Ok(Reply("", rows))


_KINDS = tuple(kind.value for kind in SHAPES)
_PLACE = "[x, y, z] in meters; z is up and the front of things faces -y"
_THINGS = Arg("things", Form.LIST, "Names; leave out to use the selection", [])
_NAMED = Arg("things", Form.LIST, "Names of things, or of controls written as Rig/control", needed=True)


def _talk(context: Context, op: Any) -> Result[Any]:
    chosen = context.scene.objects.get(op.face)
    if op.face and chosen is None:
        return Err(Problem.NOT_FOUND, f"There's nothing called {op.face}")
    face = talking.face_for(context, chosen)
    if face is None or (chosen and face != chosen):
        return Err(Problem.WRONG_SELECTION, "Name a character rig, or a mesh with mouth shape keys")
    return talking.talk(context, face, op.sound, op.first, op.strength)


def _hand(name: str, tool: str, tip: str, run: Callable[[Context, Any], Result[Any]], *args: Arg, changes: bool = True) -> tuple[str, Hand]:
    return name, Hand(Action(name, tool, tip, args, changes), run)


HANDS: Mapping[str, Hand] = dict((
    _hand("new", "file", "Start over with an empty scene. Anything not saved is lost", _new, changes=False),
    _hand("open", "file", "Open a .blend file. Anything not saved is lost", _open, Arg("path", Form.TEXT, "The file", needed=True), changes=False),
    _hand("save_file", "file", "Save the .blend file", _save_file, Arg("path", Form.TEXT, "Where; leave out to save it where it is", ""), changes=False),
    _hand("undo", "file", "Take back the last steps", lambda c, o: _repeat(o.steps, history.undo), Arg("steps", Form.WHOLE, "How many", 1, low=1, high=50), changes=False),
    _hand("redo", "file", "Do undone steps again", lambda c, o: _repeat(o.steps, history.redo), Arg("steps", Form.WHOLE, "How many", 1, low=1, high=50), changes=False),
    _hand("project", "project", "Say which project is open: its folder, tracking page, settings and scenes, and the ones opened before", _project, changes=False),
    _hand("project_set", "project", "Change the open project's settings. Leave out what stays the same", _project_set,
          Arg("name", Form.TEXT, "What it's called"), Arg("tracker", Form.TEXT, "The web page where the work is tracked; empty for none"),
          Arg("fps", Form.NUMBER, "Frames per second", low=1, high=240), Arg("width", Form.WHOLE, "The picture's width in pixels", low=4, high=65536),
          Arg("height", Form.WHOLE, "The picture's height in pixels", low=4, high=65536),
          Arg("own_library", Form.SWITCH, "Keep what's saved in the project instead of in the shared library"),
          Arg("folders", Form.DATA, 'Where files go, such as {"renders": "/mnt/big/renders"}. A name alone is inside the project. '
              "The folders are scenes, renders, exports, textures and caches"), changes=False),
    _hand("report", "scene", "Say what's in the scene: names, places, sizes, materials, rigs, cameras and what's selected", _report, changes=False),
    _hand("picture", "scene", "Take a quick picture to look at. Check your work with this", _picture,
          Arg("view", Form.TEXT, "From where; camera shows the real shot with its own lights", "angle", choices=(*VIEWS, "camera")),
          Arg("of", Form.LIST, "Only these things; leave out for everything", []),
          Arg("frames", Form.LIST, "Several frames, side by side in one picture, to check motion", []),
          Arg("size", Form.WHOLE, "Pixels on the longest side of each picture", 512, low=64, high=2048), changes=False),
    _hand("frames", "scene", "Set how long the scene is", _frames, Arg("first", Form.WHOLE, "First frame", 1), Arg("last", Form.WHOLE, "Last frame", needed=True),
          Arg("fps", Form.WHOLE, "Frames per second; 0 keeps it", 0, low=0, high=240)),
    _hand("place", "scene", "Move, turn or resize things. Several move together, around the first one", _place, _THINGS, Arg("at", Form.LIST, _PLACE), Arg("turn", Form.LIST, "[x, y, z] in degrees"),
          Arg("size", Form.LIST, "[x, y, z] scale; 1 is its own size"), Arg("by", Form.LIST, "Move this far instead of to a place"),
          Arg("ground", Form.SWITCH, "Rest it on the floor", False)),
    _hand("key", "animation", "Animate things by where they are on some frames", _key, _THINGS,
          Arg("keys", Form.LIST, 'Such as [{"frame": 1, "at": [0,0,0]}, {"frame": 48, "at": [2,0,0], "turn": [0,0,90]}]. turn is in degrees; size is scale', needed=True)),
    _hand("talk", "voice", "Make a face say what's in a recording: it hears the mouth shapes, keys them and adds the sound. Again on the same face replaces them", _talk,
          Arg("sound", Form.TEXT, "The WAV file", needed=True), Arg("face", Form.TEXT, "A character rig, or a mesh with mouth shape keys; leave out for the selected or only one", ""),
          Arg("first", Form.WHOLE, "The frame it starts on", 1), Arg("strength", Form.NUMBER, "1 is normal speech; lower mumbles, higher overdoes it", 1.0, low=0.1, high=2.0)),
    _hand("copy", "scene", "Copy things, in a row if you like", _copy, _THINGS, Arg("count", Form.WHOLE, "How many", 1, low=1, high=500),
          Arg("step", Form.LIST, "How far each copy is from the last"), Arg("turn", Form.LIST, "Degrees each copy turns further")),
    _hand("remove", "scene", "Delete things and what hangs from them", _remove, Arg("things", Form.LIST, "Names", needed=True)),
    _hand("rename", "scene", "Give something another name", _rename, Arg("thing", Form.TEXT, "Its name now", needed=True), Arg("name", Form.TEXT, "Its new name", needed=True)),
    _hand("shape", "modeling", "Add a simple shape, standing on the floor", _primitive,
          Arg("shape", Form.TEXT, "Which one", needed=True, choices=("box", "ball", "cylinder", "cone", "floor")),
          Arg("size", Form.LIST, "[width, depth, height] in meters"), Arg("at", Form.LIST, "Where the middle of its base goes, [x, y, z]"), Arg("name", Form.TEXT, "What to call it", "")),
    _hand("mesh", "modeling", "Make any mesh from points and faces", _mesh, Arg("name", Form.TEXT, "What to call it", needed=True),
          Arg("points", Form.LIST, "[[x, y, z], ...] in meters", needed=True), Arg("faces", Form.LIST, "[[0, 1, 2, 3], ...], points counted from 0, anticlockwise from outside", needed=True)),
    _hand("path", "scene", "Make a smooth path, for a vehicle to drive or a thing to follow", _path, Arg("name", Form.TEXT, "What to call it", "Path"),
          Arg("points", Form.LIST, "[[x, y, z], ...]", needed=True), Arg("closed", Form.SWITCH, "Join the end to the start", False)),
    _hand("draw", "storyboard", "Draw storyboard panels. It starts a storyboard if there isn't one", _draw,
          Arg("panels", Form.LIST, 'Each has seconds, note, shot, name and strokes. A stroke has points as [x, y] with the middle of the page at 0, x from -0.5 to 0.5; y up, '
              'on the same scale, so a 16:9 page ends at 0.28; tone (ink, shade, light, accent); width (0.004 is a pen); and filled', needed=True),
          Arg("add", Form.SWITCH, "Add to the panels that are there; false replaces them all", True)),
    _hand("board_picture", "storyboard", "Take a picture of the whole storyboard", _look_at_board, changes=False),
    _hand("controls", "character", "List a rig's controls, where they are, and its limbs. It works for any rig", _controls, Arg("rig", Form.TEXT, "The rig; leave out for the one you're on", ""), changes=False),
    _hand("pose", "character", "Pose some controls of any rig by name", _pose, Arg("rig", Form.TEXT, "The rig; leave out for the one you're on", ""),
          Arg("bones", Form.DATA, 'Such as {"head": {"turn": [20, 0, 0]}, "hand_ik.L": {"to": [0.4, -0.3, 1.2]}}. move and turn (degrees) are from rest; to is a place in the world; '
              "settings changes sliders", needed=True),
          Arg("key", Form.SWITCH, "Also set keyframes on this frame", False)),
    _hand("link", "constraints", "Tie things to something else", _link, Arg("link", Form.TEXT, "; ".join(f"{k}: {v.tip}" for k, v in LINKS.items()), needed=True, choices=tuple(LINKS)),
          _NAMED, Arg("to", Form.TEXT, "What they follow: a thing, or Rig/control", "")),
    _hand("grab", "constraints", "Have something picked up on this frame, without a jump", _grab, Arg("thing", Form.TEXT, "What's picked up", needed=True),
          Arg("to", Form.TEXT, "What holds it, such as Hero Rig/hand_ik.L", needed=True)),
    _hand("release", "constraints", "Put something down on this frame. It stays where it is", _release, Arg("thing", Form.TEXT, "What's let go", needed=True)),
    _hand("links", "constraints", "List every constraint, and what's wrong with any that are broken", _links, changes=False),
    _hand("unlink", "constraints", "Take a constraint away", _unlink, Arg("thing", Form.TEXT, "What it's on", needed=True), Arg("name", Form.TEXT, "The constraint's name; the links action lists them", needed=True),
          Arg("keep", Form.SWITCH, "Stay in place", True)),
    _hand("bake_links", "constraints", "Keep the motion as plain keys and drop the constraints", _bake_links, _NAMED),
    _hand("library", "library", "List what's saved", _library, Arg("words", Form.TEXT, "Only names with these words", ""), Arg("kind", Form.TEXT, "Only this kind", "", choices=("", *(k.value for k in Kind))), changes=False),
    _hand("caches", "caches", "List every simulation and whether it's baked", _caches, changes=False),
    _hand("read", "data", "Read the exact settings of anything as data: a shader's layers, a light rig, a pose, a cut", _read,
          Arg("kind", Form.TEXT, "What to read; which one comes from the selection", needed=True, choices=_KINDS), changes=False),
    _hand("write", "data", "Put exact settings into the scene. Read first, change what you want, then write it back", _write,
          Arg("kind", Form.TEXT, "What it is", needed=True, choices=_KINDS), Arg("name", Form.TEXT, "What to call it", ""), Arg("data", Form.DATA, "The settings; the outline action shows what they look like", needed=True)),
    _hand("outline", "data", "Show what the settings of something look like", _outline, Arg("kind", Form.TEXT, "What", needed=True, choices=_KINDS), changes=False),
    _hand("render", "render", "Render now and wait for it. For long jobs use the queue instead", _render,
          Arg("what", Form.TEXT, "One picture of this frame, a movie of the scene, or the final cut", "picture", choices=("picture", "movie", "edit")),
          Arg("first", Form.WHOLE, "First frame of a movie; 0 for the scene's own", 0), Arg("last", Form.WHOLE, "Last frame; 0 for the scene's own", 0),
          Arg("path", Form.TEXT, "The file to write; leave out for a dated name in the renders folder", ""), changes=False),
))
