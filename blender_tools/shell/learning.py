"""Where the reader of the tutorial is, and whether what a lesson asks for has been done."""

from __future__ import annotations

import json
import shutil
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path

import bpy
from bpy.types import Context, Object

from ..core.codec import Json, decode, encode
from ..core.document import slug
from ..core.lessons import EVERYTHING, FOLDER, SCENE, SKETCH, VOICE, Spot
from ..core.result import Err, Ok, Problem, Result
from . import caching, editing, lighting, storyboard
from .common import Role, get_role
from .correcting import shape_names
from .curve_tools import curves_of
from .effects import EFFECT_KEY
from .faces import has_mouth
from .overview import FOLDERS
from .projects import Place, fits

SPOT_NAME = "learn.json"
DATA = Path(__file__).resolve().parents[1] / "data"
VOICE_NAME = "keeper.wav"


def read_spot(home: Path) -> Spot:
    """Return where the reader is, from our own folder. Nothing readable means the start."""
    try:
        found = decode(Spot, json.loads((home / SPOT_NAME).read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return Spot()
    return found.value if isinstance(found, Ok) else Spot()


def save_spot(home: Path, spot: Spot) -> Result[Spot]:
    """Remember where the reader is."""
    try:
        home.mkdir(parents=True, exist_ok=True)
        (home / SPOT_NAME).write_text(json.dumps(encode(spot)) + "\n", encoding="utf-8")
    except OSError as error:
        return Err(Problem.UNAVAILABLE, f"Couldn't save your place: {error.strerror or error}")
    return Ok(spot)


def voice_file(place: Place | None) -> Path:
    """Return the recording for the tutorial, put in the project's sounds folder when there is one."""
    if place is None:
        return DATA / VOICE_NAME
    copy = place.path("sounds") / VOICE_NAME
    if not copy.exists():
        try:
            copy.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(DATA / VOICE_NAME, copy)
        except OSError:
            # The original does just as well; it only isn't part of the project then.
            return DATA / VOICE_NAME
    return copy


def words(place: Place | None, folder: Path) -> Mapping[str, Json]:
    """Return what the lessons' stand-in words mean right now.

    Args:
        place: The open project, if any.
        folder: Where to start one when there isn't.
    """
    return {
        FOLDER: str(place.folder if place else folder), VOICE: str(voice_file(place)), EVERYTHING: [o.name for o in bpy.context.scene.objects],
        SKETCH: json.loads((DATA / "storyboard.json").read_text(encoding="utf-8")), SCENE: _scene_name(place),
    }


def _scene_name(place: Place | None) -> str:
    """Return a name for the scene's file: its own once it's in the project, or else one that isn't taken."""
    if place is None:
        return "light delivery"
    file, scenes = Path(bpy.data.filepath), place.path("scenes")
    if bpy.data.filepath and file.parent == scenes:
        return file.stem
    names = ("light delivery", *(f"light delivery {n}" for n in range(2, 1000)))
    return next(name for name in names if not (scenes / f"{slug(name)}.blend").exists())


# Whether things are done. Each check gets the rest of its lesson's `done`, after the kind.


def is_done(context: Context, done: str, place: Place | None, kept: Iterable[str]) -> bool:
    """Say whether a lesson has been done.

    Args:
        context: The current context.
        done: The lesson's own check, such as `material:Grass`.
        place: The open project, if any.
        kept: The kinds of things that are in the library.
    """
    kind, _, about = done.partition(":")
    if kind == "project":
        return place is not None
    if kind == "fits":
        return place is not None and fits(context.scene, place.project) and place.project.width == 2048 and context.scene.frame_end == 360
    if kind == "own_library":
        return place is not None and place.project.own_library
    if kind == "saved":
        return place is not None and Path(bpy.data.filepath).parent == place.path("scenes")
    if kind == "folder":
        return place is not None and place.path(about).is_dir() and any(place.path(about).iterdir())
    if kind == "kept":
        return about in kept
    return CHECKS[kind](context, about) if kind in CHECKS else False


def _named(name: str) -> tuple[Object, ...]:
    """The things with a name, and their copies."""
    return tuple(o for o in bpy.context.scene.objects if o.name == name or (o.name.startswith(f"{name}.") and o.name[len(name) + 1 :].isdigit()))


def _role(context: Context, role: str) -> tuple[Object, ...]:
    return tuple(o for o in context.scene.objects if get_role(o) == role)


def _labels(objects: Iterable[Object]) -> set[str]:
    return {str(s.material["bt_label"]) for o in objects for s in o.material_slots if s.material and "bt_label" in s.material}


def _several(context: Context, about: str) -> bool:
    name, _, count = about.partition(":")
    return len(_named(name)) >= int(count)


def _keyed(context: Context, about: str) -> bool:
    """Whether a thing has keys of its own, or a rig has at least some number of them on the control with this name."""
    name, _, count = about.partition(":")
    # Being picked up leaves keys too, on the constraint. Those don't count as moving it.
    own = any(c.data_path.startswith(("location", "rotation", "scale")) for o in _named(name) for c in curves_of(o))
    rigs = (o for o in context.scene.objects if o.type == "ARMATURE")
    return own or any(f'"{name}"' in c.data_path and len(c.keyframe_points) >= int(count or 2) for o in rigs for c in curves_of(o))


def _reaches(context: Context, slider: str) -> bool:
    return any(f'["{slider}"]' in c.data_path and any(k.co.y > 0.5 for k in c.keyframe_points) for o in _role(context, Role.CHARACTER) for c in curves_of(o))


def _speaks(context: Context) -> bool:
    strips = context.scene.sequence_editor.strips_all if context.scene.sequence_editor else ()
    return any(s.type == "SOUND" for s in strips)


def _cuts(context: Context, count: str) -> bool:
    return sum(1 for m in context.scene.timeline_markers if m.camera) >= int(count)


def _queued(context: Context, count: str) -> bool:
    return len(json.loads(context.scene.bt.render_queue or "{}").get("entries", ())) >= int(count)


def _clips(context: Context, count: str) -> bool:
    scene = editing.edit_scene()
    return bool(scene and scene.sequence_editor and len(scene.sequence_editor.strips_all) >= int(count))


def _panels(context: Context, count: str) -> bool:
    scene = storyboard.board_scene()
    return scene is not None and len(scene.get("bt_panels", ())) >= int(count)


def _baked(context: Context, about: str) -> bool:
    found = caching.find_caches(context, lambda path: 0)
    return bool(found) and all(c.state.value == "baked" for c in found)


def _attached(name: str) -> bool:
    return any(m.type == "ARMATURE" and m.object for o in _named(name) for m in o.modifiers)


CHECKS: Mapping[str, Callable[[Context, str], bool]] = {
    "empty": lambda c, a: not c.scene.objects,
    "board": lambda c, a: storyboard.board_scene() is not None,
    "no_board": lambda c, a: storyboard.board_scene() is not None and c.scene != storyboard.board_scene(),
    "panels": _panels,
    "thing": lambda c, a: bool(_named(a)),
    "things": _several,
    "checked": lambda c, a: bool(c.scene.bt.findings),
    "tidy": lambda c, a: any(name in c.scene.collection.children for name in FOLDERS.values()),
    "material": lambda c, a: a in _labels(c.scene.objects),
    "painted": lambda c, a: bool(_labels(_named(a))),
    "markers": lambda c, a: bool(_named("Rig Markers")),
    "role": lambda c, a: bool([o for o in c.scene.objects if EFFECT_KEY in o] if a == "effect" else _role(c, a)),
    "curve": lambda c, a: any(o.type == "CURVE" for o in c.scene.objects),
    "moves": lambda c, a: any(curves_of(o) for o in _role(c, a)),
    "worn": lambda c, a: _attached(a),
    "face": lambda c, a: any(has_mouth(o) for o in _role(c, Role.CHARACTER)),
    "fixes": lambda c, a: any(shape_names(o) for o in c.scene.objects if o.type == "MESH"),
    "moved": lambda c, a: any(o.location.length > 0.1 for o in _named(a)),
    "tied": lambda c, a: any(o.constraints for o in _named(a)),
    "held": lambda c, a: any(get_role(k.target) == Role.CHARACTER for o in _named(a) for k in o.constraints if getattr(k, "target", None)),
    "keys": _keyed,
    "limb": _reaches,
    "voice": lambda c, a: _speaks(c),
    "lights": lambda c, a: lighting.find_light_rig(c) is not None,
    "baked": _baked,
    "cuts": _cuts,
    "look": lambda c, a: c.scene.compositing_node_group is not None,
    "queued": _queued,
    "edit": lambda c, a: editing.edit_scene() is not None,
    "clips": _clips,
    "no_edit": lambda c, a: editing.edit_scene() is not None and c.scene != editing.edit_scene(),
    "clean": lambda c, a: bool(bpy.data.filepath) and not bpy.data.is_dirty,
}
