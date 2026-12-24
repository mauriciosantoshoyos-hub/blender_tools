"""Describe the open file as plain data, for an assistant that can't see the window."""

from __future__ import annotations

import bpy
from bpy.types import Context, Object, Scene

from ..core.codec import Json
from ..core.result import Err, Ok, Problem, Result
from ..core.story import total_seconds
from . import editing, filming, lighting, overview, storyboard
from .common import RIG_ROLES, find_rig, get_role
from .subject import role_of

MOST = 200


def _round(values: object, places: int = 3) -> list[Json]:
    return [round(float(v), places) for v in values]  # type: ignore[attr-defined]


def _frames(obj: Object) -> list[Json] | None:
    action = obj.animation_data.action if obj.animation_data else None
    return _round(action.frame_range, 1) if action else None


def thing_report(context: Context, obj: Object) -> dict[str, Json]:
    """Describe one thing: what it is, where it is, and what's on it."""
    members = overview.family(context, obj)
    meshes = [o for o in members if o.type == "MESH"]
    body: dict[str, Json] = {
        "name": obj.name, "kind": role_of(obj).value, "at": _round(obj.matrix_world.translation), "size": _round((meshes[0] if meshes else obj).dimensions),
    }
    parts = [o.name for o in members if o != obj]
    if parts:
        body["parts"] = parts
    materials = list(dict.fromkeys(m.name for o in meshes for m in o.data.materials if m))
    if materials:
        body["materials"] = materials
    if get_role(obj) in RIG_ROLES and obj.type == "ARMATURE":
        body["rig"] = True
    if _frames(obj):
        body["animated"] = _frames(obj)
    if obj.hide_get() or obj.hide_render:
        body["hidden"] = [word for word, on in (("view", obj.hide_get()), ("render", obj.hide_render)) if on]
    return body


def scene_report(context: Context) -> dict[str, Json]:
    """Describe the open scene: its things, its settings, and what's selected."""
    scene: Scene = context.scene
    things = [bpy.data.objects[item.name] for item in overview.read_scene(context)]
    board, cut, light = storyboard.board_scene(), editing.edit_scene(), lighting.find_light_rig(context)
    body: dict[str, Json] = {
        "file": bpy.data.filepath or "not saved yet", "scene": scene.name, "frame": scene.frame_current,
        "frames": [scene.frame_start, scene.frame_end], "fps": scene.render.fps, "engine": scene.render.engine,
        "resolution": [scene.render.resolution_x, scene.render.resolution_y], "camera": scene.camera.name if scene.camera else None,
        "camera_rigs": [rig.name for rig in filming.camera_rigs(context)], "light_rig": light.name if light else None,
        "selected": [o.name for o in context.selected_objects], "things": [thing_report(context, o) for o in things[:MOST]],
    }
    if len(things) > MOST:
        body["more_things"] = len(things) - MOST
    if board:
        read = storyboard.read_board(board)
        body["storyboard"] = {"panels": [p.name for p in read.panels], "seconds": round(total_seconds(read), 2)}
    if cut:
        body["edit"] = [{"name": s.name, "start": round(s.left_handle), "end": round(s.right_handle)} for s in editing.pictures(cut)]
    return body



def rig_named(context: Context, name: str) -> Result[Object]:
    """Return the rig with this name, or the one being worked on when there's no name."""
    if not name:
        return find_rig(context)
    obj = bpy.data.objects.get(name)
    if obj is None or obj.type != "ARMATURE":
        return Err(Problem.NOT_FOUND, f"There's no rig called {name}")
    return Ok(obj)
