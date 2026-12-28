"""Finish: caches, rendering, compositing, editing and export."""

from __future__ import annotations

import json
from dataclasses import replace
from functools import partial
from pathlib import Path
from typing import Any

import bpy
from bpy.props import BoolProperty, EnumProperty, IntProperty, StringProperty
from bpy.types import Context, UILayout

from ..core.caches import STATE_LABELS, Cache, CacheState, not_ready, room, summary
from ..core.codec import decode, encode
from ..core.document import Kind
from ..core.exporting import EXPORTS
from ..core.looks import LOOK_DIALS, LOOKS
from ..core.render import PRESETS, Job, QueuedJob, QueueState, Status, clock, frames_of, next_waiting, time_left, with_entry
from ..core.result import Err, Ok, Problem, Result
from ..shell import caching, editing, finishing, rendering, shipping
from ..shell.common import RIG_ROLES, find_rig, get_role, now
from .base import big, gallery, note, operator, output_folder, preferences, project_here, redraw, save_row, section, sidebar_wanted
from .pictures import session

# Caches


def _folder_size(path: Path) -> int:
    if path.is_file():
        return path.stat().st_size
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file()) if path.is_dir() else 0


def _caches(context: Context) -> tuple[Cache, ...]:
    return caching.find_caches(context, _folder_size)


def _bake(context: Context, op: Any) -> Result[str]:
    caches = _caches(context)
    wanted = [c for c in caches if (c.owner, c.slot) == (op.owner, op.slot)] if op.owner else list(not_ready(caches) if op.on else caches)
    if not wanted:
        return Ok("Everything is baked already")
    folder = output_folder(context, "caches") if project_here(context) else None
    for cache in wanted:
        done = caching.bake(context, cache, folder) if op.on else caching.clear(context, cache)
        if isinstance(done, Err):
            return done
    return Ok(f"{len(wanted)} {'baked' if op.on else 'cleared'}")


def _motion_file(context: Context, op: Any) -> Result[str]:
    rig = find_rig(context)
    if isinstance(rig, Err):
        return rig
    if op.live:
        caching.drop_motion(context, rig.value)
        return Ok(f"{rig.value.name} is live again")
    return caching.write_motion(context, rig.value, output_folder(context, "caches") / f"{now()}-{bpy.path.clean_name(rig.value.name)}.abc")


def draw_caches(layout: UILayout, context: Context) -> None:
    """Draw the cache tool."""
    caches = _caches(context)
    note(layout, summary(caches), "DISK_DRIVE")
    if caches:
        row = big(layout)
        everything = row.operator("bt.cache", text="Bake all", icon="PHYSICS")
        everything.owner, everything.on = "", True
        clear = row.operator("bt.cache", text="", icon="TRASH")
        clear.owner, clear.on = "", False
        column = layout.column(align=True)
        icons = {CacheState.BAKED: "CHECKMARK", CacheState.STALE: "ERROR", CacheState.LIVE: "RADIOBUT_OFF", CacheState.MISSING: "CANCEL"}
        for cache in caches[:16]:
            row = column.row(align=True)
            row.label(text=f"{cache.label}: {cache.owner}", icon=icons[cache.state])
            row.label(text=room(cache.size) if cache.size else STATE_LABELS[cache.state])
            ready = cache.state is CacheState.BAKED
            button = row.operator("bt.cache", text="", icon="TRASH" if ready else "PHYSICS", emboss=False)
            button.owner, button.slot, button.on = cache.owner, cache.slot, not ready
    rigged = [o for o in context.scene.objects if get_role(o) in RIG_ROLES and o.type == "ARMATURE"]
    if rigged and (body := section(layout, "motion_files", "Characters, vehicles and props")):
        note(body, "Play heavy rigs from a file, so everything runs fast")
        row = body.row(align=True)
        row.operator("bt.motion_file", text="Cache motion", icon="FILE_CACHE").live = False
        row.operator("bt.motion_file", text="Back to live", icon="LOOP_BACK").live = True
    save_row(layout, Kind.CACHE_SETUP, "ranges")


# Render


def read_queue(scene: Any) -> QueueState:
    """Return the scene's render queue."""
    text = scene.bt.render_queue
    found = decode(QueueState, json.loads(text)) if text else Ok(QueueState())
    return found.value if isinstance(found, Ok) else QueueState()


def write_queue(scene: Any, queue: QueueState) -> None:
    """Store the scene's render queue."""
    scene.bt.render_queue = json.dumps(encode(queue))


def _render_folder(context: Context) -> Path:
    chosen = getattr(preferences(context), "renders", "")
    # A project says where its own renders go; the preference is for everything else.
    return Path(bpy.path.abspath(chosen)) if chosen and not project_here(context) else output_folder(context, "renders")


def _preset(context: Context, op: Any) -> Result[str]:
    rendering.apply_preset(context.scene, PRESETS[op.preset])
    return Ok(f"{PRESETS[op.preset].label} settings are on")


def _queue_add(context: Context, op: Any) -> Result[str]:
    scene, queue = context.scene, read_queue(context.scene)
    preset = rendering.read_preset(scene, "Scene settings")
    if op.edit:
        cut = editing.edit_scene()
        if cut is None:
            return Err(Problem.NOT_FOUND, "There's no edit yet")
        jobs = [Job("Final cut", cut.name, "", preset, cut.frame_start, cut.frame_end)]
    elif op.every:
        cameras = [o for o in scene.objects if o.type == "CAMERA" and not o.hide_render]
        jobs = [Job(c.name, scene.name, c.name, preset, scene.frame_start, scene.frame_end, scene.frame_step) for c in cameras]
    else:
        first, last = (scene.frame_current,) * 2 if op.still else (scene.frame_start, scene.frame_end)
        jobs = [Job(f"{scene.name} still" if op.still else scene.name, scene.name, "", preset, first, last, scene.frame_step)]
    if not jobs:
        return Err(Problem.NOT_FOUND, "There are no cameras to render")
    problems = [p for job in jobs for p in rendering.concerns(job)]
    if problems:
        return Err(Problem.UNAVAILABLE, problems[0])
    write_queue(scene, QueueState((*queue.entries, *(QueuedJob(job) for job in jobs))))
    return Ok(f"{len(jobs)} added to the queue")


def _queue_change(context: Context, op: Any) -> Result[str]:
    scene, entries = context.scene, list(read_queue(context.scene).entries)
    if not 0 <= op.index < len(entries):
        return Err(Problem.NOT_FOUND, "That job is gone")
    entry = entries[op.index]
    if op.change == "remove":
        _halt(op.index)
        entries.pop(op.index)
        # Running renders are known by their place in the queue, so the ones after move up.
        live = session()
        live.workers = {i - (i > op.index): w for i, w in live.workers.items()}
    elif op.change == "stop":
        _halt(op.index)
        entries[op.index] = replace(entry, status=Status.STOPPED, note="Stopped")
    elif op.change == "again":
        entries[op.index] = replace(entry, status=Status.WAITING, note="")
    write_queue(scene, QueueState(tuple(entries)))
    return Ok("")


def _halt(index: int) -> None:
    worker = session().workers.pop(index, None)
    if worker:
        rendering.stop(worker)


def _queue_start(context: Context, op: Any) -> Result[str]:
    queue = read_queue(context.scene)
    if not queue.entries:
        return Err(Problem.NOT_FOUND, "Add something to the queue first")
    if next_waiting(queue) is None and not session().workers:
        return Err(Problem.INVALID_INPUT, "Everything in the queue is finished")
    name = context.scene.name
    if not bpy.app.timers.is_registered(watch_queue):
        bpy.app.driver_namespace["bt_queue_scene"] = name
        bpy.app.timers.register(watch_queue, first_interval=0.1)
    return Ok("Rendering in the background. Keep working")


def watch_queue() -> float | None:
    """Look after the queue twice a second: note progress, and start the next job."""
    scene = bpy.data.scenes.get(str(bpy.app.driver_namespace.get("bt_queue_scene", "")))
    if scene is None:
        return None
    live = session()
    queue = read_queue(scene)
    for index, worker in tuple(live.workers.items()):
        if index < len(queue.entries):
            queue = with_entry(queue, index, _progress(queue.entries[index], worker))
            if queue.entries[index].status is not Status.RUNNING:
                live.workers.pop(index)
    waiting = next_waiting(queue)
    if waiting is not None:
        queue = with_entry(queue, waiting, _launch(scene, waiting, queue.entries[waiting]))
    write_queue(scene, queue)
    redraw(bpy.context)
    return 0.5 if live.workers or next_waiting(queue) is not None else None


def _progress(entry: QueuedJob, worker: rendering.Worker) -> QueuedJob:
    status = rendering.check(worker)
    left = len(rendering.frames_left(worker.job))
    done = len(frames_of(worker.job)) - left
    if status is Status.RUNNING:
        guess = time_left(worker.seconds, left)
        return replace(entry, job=worker.job, status=status, done=done, note=f"{clock(guess)} left" if guess else "Starting")
    if status is Status.DONE:
        rendering.clean_up(worker.job)
        return replace(entry, job=worker.job, status=status, done=done, note=f"Took {clock(sum(worker.seconds))}")
    return replace(entry, job=worker.job, status=status, done=done, note=rendering.why_failed(worker))


def _launch(scene: Any, index: int, entry: QueuedJob) -> QueuedJob:
    started = rendering.launch(bpy.context, entry.job, _render_folder(bpy.context), bpy.app.binary_path)
    if isinstance(started, Err):
        return replace(entry, status=Status.FAILED, note=started.message)
    session().workers[index] = started.value
    return replace(entry, job=started.value.job, status=Status.RUNNING, note="Starting")


def _open_folder(context: Context, op: Any) -> Result[str]:
    path = Path(op.path) if op.path else _render_folder(context)
    path.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.path_open(filepath=str(path))
    return Ok("")


def draw_render(layout: UILayout, context: Context) -> None:
    """Draw the render manager."""
    render, queue = context.scene.render, read_queue(context.scene)
    grid = layout.grid_flow(row_major=True, columns=2, even_columns=True, align=True)
    for key, preset in PRESETS.items():
        grid.operator("bt.render_preset", text=preset.label).preset = key
    size = f"{render.resolution_x * render.resolution_percentage // 100} x {render.resolution_y * render.resolution_percentage // 100}"
    note(layout, f"{size}, {rendering.read_preset(context.scene, '').samples} samples, frames {context.scene.frame_start} to {context.scene.frame_end}", "RENDER_STILL")
    row = layout.row(align=True)
    for text, icon, still, every in (("This shot", "RENDER_ANIMATION", False, False), ("Still", "RENDER_STILL", True, False), ("Cameras", "CAMERA_DATA", False, True)):
        button = row.operator("bt.queue_add", text=text, icon=icon)
        button.still, button.every, button.edit = still, every, False
    if queue.entries:
        for index, entry in enumerate(queue.entries):
            _draw_job(layout, index, entry)
        row = big(layout)
        row.operator("bt.queue_start", text="Render queue", icon="PLAY")
        row.operator("bt.open_folder", text="", icon="FILE_FOLDER").path = ""
    save_row(layout, Kind.RENDER_PRESET, "settings")


def _draw_job(layout: UILayout, index: int, entry: QueuedJob) -> None:
    total = len(frames_of(entry.job))
    icons = {Status.WAITING: "TIME", Status.RUNNING: "PLAY", Status.DONE: "CHECKMARK", Status.FAILED: "ERROR", Status.STOPPED: "PAUSE"}
    box = layout.box().column(align=True)
    row = box.row(align=True)
    row.label(text=entry.job.name, icon=icons[entry.status])
    if entry.status is Status.RUNNING:
        change, icon = "stop", "PAUSE"
    elif entry.status in {Status.FAILED, Status.STOPPED}:
        change, icon = "again", "FILE_REFRESH"
    else:
        change, icon = "", ""
    if change:
        button = row.operator("bt.queue_change", text="", icon=icon, emboss=False)
        button.index, button.change = index, change
    if entry.job.folder:
        row.operator("bt.open_folder", text="", icon="FILE_FOLDER", emboss=False).path = entry.job.folder
    button = row.operator("bt.queue_change", text="", icon="X", emboss=False)
    button.index, button.change = index, "remove"
    if entry.status is Status.WAITING:
        note(box, f"{entry.job.preset.label}, {total} frame{'s' if total != 1 else ''}", "BLANK1")
    else:
        box.progress(factor=entry.done / max(total, 1), text=f"{entry.done} of {total}   {entry.note}", type="BAR")


# Compositing


def _look(context: Context, op: Any) -> Result[str]:
    done = finishing.apply_look(context.scene, LOOKS[op.look])
    return done if isinstance(done, Err) else Ok("")


def draw_compositing(layout: UILayout, context: Context) -> None:
    """Draw the compositing tool."""
    if body := section(layout, "looks", "Looks"):
        gallery(body, context, [(k, look.label) for k, look in LOOKS.items()], "looks", "look", "look")
    node = finishing.look_node(context.scene)
    if node is None:
        note(layout, "Pick a look, then fine-tune it")
    else:
        layout.prop(node, "mute", text="Show without the look", toggle=True)
        if body := section(layout, "look_dials", "Fine-tune", True):
            column = body.column(align=True)
            for dial in LOOK_DIALS:
                column.prop(node.inputs[dial.name], "default_value", text=dial.name, slider=True)
            row = body.row(align=True)
            row.prop(node.inputs["Shadows"], "default_value", text="Shadows")
            row.prop(node.inputs["Highlights"], "default_value", text="Lights")
    save_row(layout, Kind.LOOK, "look")


# Editor


def _edit_open(context: Context, op: Any) -> Result[str]:
    scene = editing.make_edit(context.scene)
    if context.window:
        if context.scene != scene:
            scene["bt_from"] = context.scene.name
        context.window.scene = scene
        # The video editor shows whichever scene its workspace names, not the one that's open.
        context.window.workspace.sequencer_scene = scene
        scene.bt.tool = "editor"
        area = next((a for a in context.screen.areas if a.type == "SEQUENCE_EDITOR"), None) or context.area
        if area and area.type != "SEQUENCE_EDITOR":
            area.type = "SEQUENCE_EDITOR"
            scene["bt_took_view"] = True
            area.spaces.active.view_type = "SEQUENCER_PREVIEW"
            area.spaces.active.show_region_ui = sidebar_wanted(context)
            # Its regions only get their size once it has been drawn. A slow computer needs a second try.
            for wait in (0.2, 1.0):
                bpy.app.timers.register(partial(_frame_the_cut), first_interval=wait)
    return Ok("")


def _frame_the_cut() -> None:
    """Show our tools beside the edit, and fit every clip in view."""
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type != "SEQUENCE_EDITOR":
                continue
            for region in area.regions:
                if region.type == "UI" and sidebar_wanted(bpy.context) and not region.is_property_readonly("active_panel_category"):
                    region.active_panel_category = "Tools"
                if region.type == "WINDOW" and editing.pictures(window.scene):
                    with bpy.context.temp_override(window=window, area=area, region=region):
                        bpy.ops.sequencer.view_all()


def _edit_close(context: Context, op: Any) -> Result[str]:
    back = bpy.data.scenes.get(str(context.scene.get("bt_from", ""))) or next((s for s in bpy.data.scenes if not s.get("bt_edit")), None)
    if back is None or not context.window:
        return Err(Problem.NOT_FOUND, "There's no other scene to go back to")
    scene, context.window.scene = context.scene, back
    # Only a view that the edit took over goes back; an editor that was there already stays.
    if scene.get("bt_took_view"):
        area = next((a for a in context.window.screen.areas if a.type == "SEQUENCE_EDITOR"), None)
        if area:
            area.type = "VIEW_3D"
        del scene["bt_took_view"]
    return Ok("")


def _edit(context: Context) -> Any:
    return editing.make_edit(context.scene)


def _fit_soon() -> None:
    """Fit new clips in view, once Blender has drawn them."""
    if not bpy.app.background:
        bpy.app.timers.register(_frame_the_cut, first_interval=0.1)


def _edit_folder(context: Context, op: Any) -> Result[str]:
    folder = Path(op.directory)
    found = editing.look_in(folder)
    if not found:
        return Err(Problem.NOT_FOUND, "There's no footage in that folder")
    for media in found:
        editing.add_media(_edit(context), folder, media)
    _fit_soon()
    gaps = sum(len(m.missing) for m in found)
    return Ok(f"{len(found)} clips added" + (f"; {gaps} frames are missing" if gaps else ""))


def _edit_scene(context: Context, op: Any) -> Result[str]:
    source = bpy.data.scenes.get(op.scene)
    done = editing.add_scene(_edit(context), source) if source else Err(Problem.NOT_FOUND, "That scene is gone")
    _fit_soon()
    return done if isinstance(done, Err) else Ok(f"{op.scene} is in the edit, live")


def _scene_items(self: Any, context: Context | None) -> list[tuple[str, str, str]]:
    return [(s.name, s.name, "") for s in bpy.data.scenes if not s.get("bt_edit") and not s.get("bt_storyboard")]


def _edit_storyboard(context: Context, op: Any) -> Result[str]:
    done = editing.add_storyboard(_edit(context))
    if isinstance(done, Err):
        return done
    _fit_soon()
    return Ok(f"{done.value} panels are in the edit, live")


def _edit_line_up(context: Context, op: Any) -> Result[str]:
    done = editing.close_gaps(_edit(context), context.scene.bt.crossfade)
    return done if isinstance(done, Err) else Ok("")


def _picked_clip(context: Context) -> Any:
    clips = editing.pictures(_edit(context))
    return next((c for c in clips if c.select), None)


def _edit_move(context: Context, op: Any) -> Result[str]:
    clip = _picked_clip(context)
    if clip is None:
        return Err(Problem.WRONG_SELECTION, "Select a clip first")
    done = editing.move_clip(_edit(context), clip, op.by, context.scene.bt.crossfade)
    return done if isinstance(done, Err) else Ok("")


def _edit_swap(context: Context, op: Any) -> Result[str]:
    clip = _picked_clip(context)
    done = editing.swap_in_render(_edit(context), clip, Path(op.directory)) if clip else Err(Problem.WRONG_SELECTION, "Select the clip to replace first")
    return done if isinstance(done, Err) else Ok("The render is in its place")


def _edit_title(context: Context, op: Any) -> Result[str]:
    scene = _edit(context)
    editing.add_title(scene, op.text, scene.frame_current, round(scene.render.fps * op.seconds))
    return Ok("")


def draw_editor(layout: UILayout, context: Context) -> None:
    """Draw the editor."""
    scene = editing.edit_scene()
    if scene is None:
        note(layout, "Cut footage, renders and live scenes together")
        big(layout).operator("bt.edit_open", text="Start an edit", icon="SEQUENCE")
        layout.operator("bt.load_file", text="Open a saved one", icon="IMPORT")
        return
    if context.scene != scene:
        big(layout).operator("bt.edit_open", text="Open the edit", icon="SEQUENCE")
    row = layout.row(align=True)
    row.scale_y = 1.3
    row.operator("bt.edit_folder", text="Footage", icon="FILE_FOLDER")
    row.operator_menu_enum("bt.edit_scene", "scene", text="Scene", icon="SCENE_DATA")
    row.operator("bt.edit_storyboard", text="Storyboard", icon="GREASEPENCIL")
    clips = editing.pictures(scene)
    if clips:
        length = (scene.frame_end - scene.frame_start + 1) / (scene.render.fps / scene.render.fps_base)
        note(layout, f"{len(clips)} clips, {clock(length)}", "TIME")
        row = layout.row(align=True)
        row.operator("bt.edit_move", text="", icon="TRIA_LEFT").by = -1
        row.operator("bt.edit_swap", text="Swap in render", icon="FILE_REFRESH")
        row.operator("bt.edit_move", text="", icon="TRIA_RIGHT").by = 1
        row = layout.row(align=True)
        row.prop(context.scene.bt, "crossfade")
        row.operator("bt.edit_line_up", text="Line up", icon="ALIGN_JUSTIFY")
        row = layout.row(align=True)
        row.operator("bt.edit_title", text="Title", icon="FONT_DATA")
        row.operator("bt.edit_fades", text="Fade in and out", icon="IPO_EASE_IN_OUT")
        button = big(layout).operator("bt.queue_add", text="Queue the final cut", icon="RENDER_ANIMATION")
        button.edit, button.still, button.every = True, False, False
    save_row(layout, Kind.EDIT, "edit")
    if context.scene == scene:
        layout.operator("bt.edit_close", text="Back to the scene", icon="LOOP_BACK")


# Export


def _export_check(context: Context, op: Any) -> Result[str]:
    found = shipping.look_over(shipping.things_to_export(context), EXPORTS[op.target])
    context.scene.bt.concerns = json.dumps([[c.thing, c.message, c.serious] for c in found])
    return Ok(f"{len(found)} thing{'s' if len(found) != 1 else ''} to look at" if found else "Ready to export")


def _export(context: Context, op: Any) -> Result[str]:
    active = context.active_object
    name = bpy.path.clean_name(active.name if active and active.select_get() else context.scene.name)
    folder = output_folder(context, "exports")
    done = shipping.export(context, EXPORTS[op.target], folder / f"{now()}-{name}")
    return done if isinstance(done, Err) else Ok(f"{done.value} in {folder}")


def draw_export(layout: UILayout, context: Context) -> None:
    """Draw the export tool."""
    things = shipping.things_to_export(context)
    label = f"{len(things)} selected" if context.selected_objects else f"Everything visible, {len(things)} things"
    note(layout, label, "RESTRICT_SELECT_OFF")
    column = layout.column(align=True)
    for key, preset in EXPORTS.items():
        row = column.row(align=True)
        row.scale_y = 1.35
        row.operator("bt.ship", text=preset.label, icon="EXPORT").target = key
        row.operator("bt.ship_check", text="", icon="VIEWZOOM").target = key
    found = json.loads(context.scene.bt.concerns or "null")
    if found == []:
        note(layout, "Ready to export", "CHECKMARK")
    elif found:
        box = layout.box().column(align=True)
        for thing, message, serious in found[:12]:
            box.label(text=f"{thing}: {message}", icon="ERROR" if serious else "INFO")
        row = layout.row(align=True)
        row.operator("bt.tool", text="Fix in Modeling", icon="MESH_DATA").tool = "modeling"
        row.operator("bt.tool", text="Bake in Textures", icon="TEXTURE").tool = "textures"
    layout.operator("bt.open_folder", text="Open folder", icon="FILE_FOLDER").path = str(output_folder(context, "exports"))


_HIDDEN = {"HIDDEN"}


def _choice(name: str, items: Any) -> dict[str, Any]:
    return {name: EnumProperty(items=[(k, i.label, "") for k, i in items.items()], options=_HIDDEN)}


OPERATORS = (
    operator("cache", "Cache", "Work this out now so it plays the same every time, or throw it away", _bake, {
        "owner": StringProperty(options=_HIDDEN), "slot": StringProperty(options=_HIDDEN), "on": BoolProperty(default=True, options=_HIDDEN)}),
    operator("motion_file", "Cache motion", "Save how the rig's meshes move to a file and play them from it, or go back", _motion_file, {"live": BoolProperty(options=_HIDDEN)}),
    operator("render_preset", "Render settings", "Set the scene up this way", _preset, _choice("preset", PRESETS)),
    operator("queue_add", "Add to queue", "Add this to the render queue with the settings the scene has now", _queue_add, {
        "still": BoolProperty(options=_HIDDEN), "every": BoolProperty(options=_HIDDEN), "edit": BoolProperty(options=_HIDDEN)}),
    operator("queue_change", "Change job", "Stop, restart or remove this job. Finished frames are kept", _queue_change, {
        "index": IntProperty(options=_HIDDEN), "change": StringProperty(options=_HIDDEN)}, undo=False),
    operator("queue_start", "Render queue", "Render everything in the background, so you can keep working", _queue_start, undo=False),
    operator("open_folder", "Open folder", "Open this folder", _open_folder, {"path": StringProperty(options=_HIDDEN)}, undo=False),
    operator("look", "Look", "Give the whole picture this look", _look, _choice("look", LOOKS)),
    operator("edit_open", "Open the edit", "Go to the edit", _edit_open),
    operator("edit_close", "Back to the scene", "Leave the edit", _edit_close),
    operator("edit_folder", "Add footage", "Add every image sequence, movie and sound in a folder", _edit_folder, pick="folder"),
    operator("edit_scene", "Add a scene", "Add a Blender scene, live. Changes to it show up in the edit", _edit_scene, {"scene": EnumProperty(name="Scene", items=_scene_items)}),
    operator("edit_storyboard", "Add the storyboard", "Add every panel as its own clip, for an instant animatic", _edit_storyboard),
    operator("edit_line_up", "Line up", "Close every gap, with a crossfade between clips if you set one", _edit_line_up),
    operator("edit_move", "Move clip", "Swap the selected clip with its neighbour", _edit_move, {"by": IntProperty(options=_HIDDEN)}),
    operator("edit_swap", "Swap in render", "Replace the selected clip with rendered frames. Its place and length stay", _edit_swap, pick="folder"),
    operator("edit_title", "Title", "Add a title on the current frame", _edit_title, {
        "text": StringProperty(name="Text", default="Title"), "seconds": bpy.props.FloatProperty(name="Seconds", default=3.0, min=0.2)}, ask=True),
    operator("edit_fades", "Fade in and out", "Fade in from black at the start and out at the end", lambda c, o: editing.fade_ends(_edit(c), round(c.scene.render.fps * 0.75))),
    operator("ship", "Export", "Export the selection, ready for this destination", _export, _choice("target", EXPORTS), undo=False),
    operator("ship_check", "Check first", "See what would go wrong before exporting", _export_check, _choice("target", EXPORTS), undo=False),
)
DRAWS = {"caches": draw_caches, "render": draw_render, "compositing": draw_compositing, "editor": draw_editor, "export": draw_export}
