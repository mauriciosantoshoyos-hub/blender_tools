"""Plan: storyboard, scene manager and library."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import bpy
from bpy.props import BoolProperty, EnumProperty, IntProperty, StringProperty
from bpy.types import Context, UILayout

from ..core.cameras import SHOTS
from ..core.document import KIND_LABELS, Kind
from ..core.library import page_of
from ..core.result import Err, Ok, Problem, Result
from ..core.scene import Item, Sort, arrange, count, headline
from ..core.story import TONES, Panel, inserted, moved, next_name, total_seconds, without
from ..shell import documents, overview, shelf, storyboard, thumbs
from .base import big, library_folder, note, operator, options, redraw, save_row, section
from .pictures import icon_for, session

# Storyboard


def _board() -> Result[Any]:
    scene = storyboard.board_scene()
    return Ok(scene) if scene else Err(Problem.NOT_FOUND, "Start a storyboard first")


def _panel_picture(index: int) -> Path:
    return Path(bpy.app.tempdir) / "bt_storyboard" / f"{index}.png"


def _refresh_pictures(scene: Any) -> None:
    aspect = scene.render.resolution_x / scene.render.resolution_y
    for index, panel in enumerate(storyboard.read_board(scene).panels):
        path = _panel_picture(index)
        thumbs.picture_of_panel(panel, path, aspect)
        session().forget_picture(path)


def _show_scene(context: Context, scene: Any) -> None:
    if context.object and context.object.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    if context.window:
        tool = context.scene.bt.tool
        context.window.scene = scene
        scene.bt.tool = tool


def _look_through(context: Context) -> None:
    for area in context.screen.areas if context.screen else ():
        if area.type == "VIEW_3D":
            space = area.spaces.active
            if "bt_look" not in context.scene:
                context.scene["bt_look"] = [space.shading.type, space.region_3d.view_perspective]
            space.region_3d.view_perspective = "CAMERA"
            space.shading.type = "MATERIAL"
            space.shading.use_scene_world = True
            space.overlay.show_floor = space.overlay.show_axis_x = space.overlay.show_axis_y = False


def _look_back(context: Context, board: Any) -> None:
    """Show the 3D view the way it was before the storyboard took it. Paper is lit by its own world, and a scene isn't."""
    shading, perspective = board.get("bt_look", ("SOLID", "PERSP"))
    for area in context.screen.areas if context.screen else ():
        if area.type == "VIEW_3D":
            space = area.spaces.active
            space.region_3d.view_perspective = perspective if perspective != "CAMERA" or context.scene.camera else "PERSP"
            space.shading.type, space.shading.use_scene_world = shading, False
            space.overlay.show_floor = space.overlay.show_axis_x = space.overlay.show_axis_y = True
    if "bt_look" in board:
        del board["bt_look"]


def _board_open(context: Context, op: Any) -> Result[str]:
    main = context.scene
    scene = storyboard.make_board(main)
    if scene != main:
        scene["bt_from"] = main.name
    _show_scene(context, scene)
    _look_through(context)
    _refresh_pictures(scene)
    storyboard.pick_tone(context, scene, scene.bt.tone, False, scene.bt.pen)
    return Ok("Draw right on the page")


def _board_close(context: Context, op: Any) -> Result[str]:
    scene = context.scene
    back = bpy.data.scenes.get(str(scene.get("bt_from", ""))) or next((s for s in bpy.data.scenes if s != scene and not s.get("bt_edit")), None)
    if back is None:
        return Err(Problem.NOT_FOUND, "There's no other scene to go back to")
    _refresh_pictures(scene)
    _show_scene(context, back)
    _look_back(context, scene)
    return Ok("")


def _change_board(context: Context, change: str) -> Result[str]:
    found = _board()
    if isinstance(found, Err):
        return found
    scene, drawing = found.value, bool(context.object and context.object.mode == "PAINT_GREASE_PENCIL")
    if drawing:
        bpy.ops.object.mode_set(mode="OBJECT")
    board, index = storyboard.read_board(scene), storyboard.current_panel(scene)
    here = board.panels[index]
    name = next_name([p.name for p in board.panels])
    if change == "add":
        board, index = inserted(board, index + 1, Panel(name, here.seconds, "", here.shot)), index + 1
    elif change == "copy":
        board, index = inserted(board, index + 1, replace(here, name=name)), index + 1
    elif change == "delete":
        fewer = without(board, index)
        if isinstance(fewer, Err):
            return fewer
        board, index = fewer.value, max(0, index - 1)
    else:
        step = -1 if change == "earlier" else 1
        board, index = moved(board, index, step), min(max(index + step, 0), len(board.panels) - 1)
    storyboard.write_board(scene, board)
    storyboard.go_to(scene, index)
    _refresh_pictures(scene)
    if drawing:
        storyboard.pick_tone(context, scene, scene.bt.tone, False, scene.bt.pen)
    return Ok("")


def _board_go(context: Context, op: Any) -> Result[str]:
    found = _board()
    if isinstance(found, Ok):
        storyboard.go_to(found.value, op.index)
        _refresh_pictures(found.value)
        return Ok("")
    return found


def _board_pen(context: Context, op: Any) -> Result[str]:
    found = _board()
    if isinstance(found, Err):
        return found
    scene = found.value
    if op.erase:
        storyboard.pick_tone(context, scene, scene.bt.tone, False, scene.bt.pen)
        _brush("Eraser Soft")
        return Ok("")
    scene.bt.tone = op.tone
    storyboard.pick_tone(context, scene, op.tone, op.fill, scene.bt.pen)
    _brush("Fill" if op.fill else "Ink Pen")
    storyboard.pick_tone(context, scene, op.tone, op.fill, scene.bt.pen)
    return Ok("")


def _brush(name: str) -> None:
    if not bpy.app.background:
        bpy.ops.brush.asset_activate(asset_library_type="ESSENTIALS", relative_asset_identifier=f"brushes/essentials_brushes-gp_draw.blend/Brush/{name}")


def _board_shot(context: Context, op: Any) -> Result[str]:
    found = _board()
    if isinstance(found, Ok):
        storyboard.set_info(found.value, storyboard.current_panel(found.value), shot=op.shot)
        return Ok("")
    return found


def _board_film(context: Context, op: Any) -> Result[str]:
    found = _board()
    if isinstance(found, Err):
        return found
    board = found.value
    if context.scene == board:
        closed = _board_close(context, op)
        if isinstance(closed, Err):
            return closed
    return storyboard.make_shots(context, board, context.scene)


def _notice_drawing(scene: Any) -> None:
    """Take the panels' pictures again soon after something new is drawn."""
    page, live = storyboard.page_of(scene), session()
    # Counting points is quick, and changes with every line, undo and erasure.
    points = sum(len(f.drawing.attributes["position"].data) for layer in page.data.layers for f in layer.frames if "position" in f.drawing.attributes) if page else 0
    if points == live.points or bpy.app.background:
        return
    live.points = points
    if not bpy.app.timers.is_registered(_picture_soon):
        bpy.app.timers.register(_picture_soon, first_interval=0.3)


def _picture_soon() -> None:
    scene = storyboard.board_scene()
    if scene:
        index = storyboard.current_panel(scene)
        path, panels = _panel_picture(index), storyboard.read_board(scene).panels
        thumbs.picture_of_panel(panels[index], path, scene.render.resolution_x / scene.render.resolution_y)
        session().forget_picture(path)
        redraw(bpy.context)


def draw_storyboard(layout: UILayout, context: Context) -> None:
    """Draw the storyboard tool."""
    scene = storyboard.board_scene()
    if scene is None:
        note(layout, "Sketch your film, one panel per shot")
        big(layout).operator("bt.board_open", text="Start a storyboard", icon="GREASEPENCIL")
        layout.operator("bt.load_file", text="Open a saved one", icon="IMPORT")
        return
    if context.scene != scene:
        big(layout).operator("bt.board_open", text="Open the storyboard", icon="GREASEPENCIL")
        _board_actions(layout)
        return
    _pens(layout, context)
    _notice_drawing(scene)
    current, infos = storyboard.current_panel(scene), scene["bt_panels"]
    settings = context.scene.bt
    box = layout.column()
    row = box.row(align=True)
    row.prop(settings, "panel_name", text="")
    row.prop(settings, "panel_seconds", text="Seconds")
    box.prop(settings, "panel_note", text="", icon="TEXT", placeholder="What happens in this shot?")
    shot = str(infos[current]["shot"])
    box.operator_menu_enum("bt.board_shot", "shot", text=f"Camera: {SHOTS[shot].label if shot in SHOTS else shot}", icon="CAMERA_DATA")
    row = layout.row(align=True)
    row.scale_y = 1.2
    row.operator("bt.board_add", text="New panel", icon="ADD")
    for name, icon in (("copy", "DUPLICATE"), ("earlier", "TRIA_LEFT"), ("later", "TRIA_RIGHT"), ("delete", "TRASH")):
        row.operator(f"bt.board_{name}", text="", icon=icon)
    grid = layout.grid_flow(row_major=True, columns=3, even_columns=True, align=False)
    for index, info in enumerate(infos):
        cell = grid.column(align=True)
        picture = icon_for(_panel_picture(index))
        if picture:
            cell.template_icon(icon_value=picture, scale=4.0)
        cell.operator("bt.board_go", text=f"{info['name']}  {float(info['seconds']):.1f}s", depress=index == current).index = index
    note(layout, f"{len(infos)} panel{'s' if len(infos) != 1 else ''}, {total_seconds(storyboard.read_board(scene)):.1f} seconds", "TIME")
    _board_actions(layout)
    layout.operator("bt.board_close", text="Back to the scene", icon="LOOP_BACK")


def _pens(layout: UILayout, context: Context) -> None:
    settings = context.scene.bt
    row = layout.row(align=True)
    row.scale_y = 1.3
    for key, (label, _) in TONES.items():
        button = row.operator("bt.board_pen", text=label, depress=settings.tone == key)
        button.tone, button.fill, button.erase = key, False, False
    row = layout.row(align=True)
    fill = row.operator("bt.board_pen", text="Fill", icon="SNAP_FACE")
    fill.tone, fill.fill, fill.erase = settings.tone, True, False
    row.operator("bt.board_pen", text="Erase", icon="X").erase = True
    row.prop(settings, "onion", text="Ghost", icon="ONIONSKIN_ON", toggle=True)
    layout.prop(settings, "pen", slider=True)


def _board_actions(layout: UILayout) -> None:
    row = layout.row(align=True)
    row.operator("bt.board_film", text="Make cameras", icon="CAMERA_DATA")
    row.operator("bt.edit_storyboard", text="Send to editor", icon="SEQUENCE")
    save_row(layout, Kind.STORYBOARD, "storyboard")


# Scene manager


def _scene_select(context: Context, op: Any) -> Result[str]:
    overview.select(context, [op.thing], op.add)
    return Ok("")


def _scene_flag(context: Context, op: Any) -> Result[str]:
    names = [i.name for i in overview.read_scene(context) if i.role == op.role] if op.role else [op.thing]
    {"hide": overview.set_hidden, "render": overview.set_renders, "lock": overview.set_locked}[op.flag](context, names, op.on)
    return Ok("")


def _scene_group(context: Context, op: Any) -> Result[str]:
    settings = context.scene.bt
    settings.scene_group, settings.scene_page = ("" if settings.scene_group == op.role else op.role), 0
    return Ok("")


def _scene_page(context: Context, op: Any) -> Result[str]:
    context.scene.bt.scene_page = max(0, context.scene.bt.scene_page + op.by)
    return Ok("")


def _scene_isolate(context: Context, op: Any) -> Result[str]:
    names = [o.name for o in context.selected_objects]
    if not names and not any(o.hide_get() for o in context.scene.objects):
        return Err(Problem.WRONG_SELECTION, "Select what you want to see on its own")
    return Ok("Showing only the selection" if overview.isolate(context, names) else "Showing everything")


def _scene_tidy(context: Context, op: Any) -> Result[str]:
    return Ok(f"{overview.tidy(context)} things sorted into collections")


ROWS = 10


def draw_scene(layout: UILayout, context: Context) -> None:
    """Draw the scene manager: every group on one line, and one group open at a time."""
    settings, items = context.scene.bt, overview.read_scene(context)
    if not items:
        note(layout, "This scene is empty")
        return
    note(layout, headline(items), "SCENE_DATA")
    row = layout.row(align=True)
    row.prop(settings, "scene_words", text="", icon="VIEWZOOM", placeholder="Find")
    row.prop(settings, "scene_sort", text="")
    groups = arrange(items, Sort(settings.scene_sort), settings.scene_words)
    column = layout.column(align=True)
    for group in groups:
        # While searching, every match shows, so nobody has to open groups to look.
        opened = settings.scene_group == group.role or bool(settings.scene_words)
        head = column.row(align=True)
        head.scale_y = 1.15
        faces = f"   {count(group.faces)}" if group.faces else ""
        head.operator("bt.scene_group", text=f"{group.label}  ({len(group.items)}){faces}", icon=group.icon, depress=opened).role = group.role
        _flags(head, group.role, "", all(i.hidden for i in group.items), any(i.renders for i in group.items), False)
        if opened:
            _rows(column, settings, group.items)
    row = layout.row(align=True)
    row.operator("bt.scene_isolate", text="Isolate", icon="ZOOM_SELECTED")
    row.operator("bt.scene_tidy", text="Tidy up", icon="SORTALPHA")
    save_row(layout, Kind.SCENE_VIEW, "view")


def _rows(column: UILayout, settings: Any, items: tuple[Item, ...]) -> None:
    pages = max(1, -(-len(items) // ROWS))
    page = min(settings.scene_page, pages - 1)
    for item in items[page * ROWS : (page + 1) * ROWS]:
        row = column.row(align=True)
        row.active = not item.hidden
        extra = f"   {count(item.faces)}" if item.faces else ""
        button = row.operator("bt.scene_select", text=item.name + extra, emboss=item.selected, icon="ERROR" if item.note else "BLANK1")
        button.thing, button.add, button.tip = item.name, False, item.note
        _flags(row, "", item.name, item.hidden, item.renders, item.locked)
    if pages > 1:
        row = column.row(align=True)
        row.operator("bt.scene_page", text="", icon="TRIA_LEFT").by = -1
        row.label(text=f"{page + 1} of {pages}")
        row.operator("bt.scene_page", text="", icon="TRIA_RIGHT").by = 1


def _flags(row: UILayout, role: str, thing: str, hidden: bool, renders: bool, locked: bool) -> None:
    for flag, icon, on in (
        ("hide", "HIDE_ON" if hidden else "HIDE_OFF", not hidden),
        ("render", "RESTRICT_RENDER_OFF" if renders else "RESTRICT_RENDER_ON", not renders),
        ("lock", "LOCKED" if locked else "UNLOCKED", not locked),
    ):
        button = row.operator("bt.scene_flag", text="", icon=icon, emboss=False)
        button.role, button.thing, button.flag, button.on = role, thing, flag, on


# Library, and saving and loading for every tool

_KIND_ITEMS = [(k.value, label, "") for k, label in KIND_LABELS.items()]


def _save(context: Context, op: Any) -> Result[str]:
    saved = shelf.keep(context, Kind(op.kind), op.name.strip(), library_folder(context))
    session().fresh = False
    return saved if isinstance(saved, Err) else Ok("Saved to your library")


def _export_file(context: Context, op: Any) -> Result[str]:
    kind, path = Kind(op.kind), Path(op.filepath)
    path = path.with_name(path.name if path.name.endswith(".json") else f"{path.name}.{kind.value}.json")
    if kind is Kind.POSE_LIBRARY:
        packed = shelf.pack_poses(session().entries(library_folder(context), kind=Kind.POSE), path.name.split(".")[0], path)
        return packed if isinstance(packed, Err) else Ok(f"{packed.value} poses saved to {path.name}")
    captured = documents.capture(context, kind)
    if isinstance(captured, Err):
        return captured
    done = documents.write(captured.value, kind, captured.value.name, path.parent, path)
    return done if isinstance(done, Err) else Ok(f"Saved {path.name}")


def _load_file(context: Context, op: Any) -> Result[str]:
    path = Path(op.filepath)
    document = documents.read(path)
    if isinstance(document, Err):
        return document
    if document.value.kind is Kind.POSE_LIBRARY:
        added = shelf.unpack_poses(path, library_folder(context))
        session().fresh = False
        return added if isinstance(added, Err) else Ok(f"{added.value} poses added to your library")
    return documents.apply(context, document.value, options(context), path.parent)


def _use(context: Context, op: Any) -> Result[str]:
    path = Path(op.path)
    document = documents.read(path)
    return document if isinstance(document, Err) else documents.apply(context, document.value, options(context), path.parent)


def _forget(context: Context, op: Any) -> Result[str]:
    done = shelf.forget(Path(op.path))
    session().forget_picture(shelf.picture_for(Path(op.path)))
    session().fresh = False
    return done


def _library_page(context: Context, op: Any) -> Result[str]:
    context.scene.bt.library_page = max(0, context.scene.bt.library_page + op.by)
    return Ok("")


def _library_kind(context: Context, op: Any) -> Result[str]:
    context.scene.bt.library_kind, context.scene.bt.library_page = ("" if op.kind == "all" else op.kind), 0
    return Ok("")


def _library_folder(context: Context, op: Any) -> Result[str]:
    folder = library_folder(context)
    folder.mkdir(parents=True, exist_ok=True)
    session().fresh = False
    bpy.ops.wm.path_open(filepath=str(folder))
    return Ok("")


def draw_library(layout: UILayout, context: Context) -> None:
    """Draw the library: search, filter, and pictures."""
    settings, folder = context.scene.bt, library_folder(context)
    kind = Kind(settings.library_kind) if settings.library_kind else None
    row = layout.row(align=True)
    row.prop(settings, "library_words", text="", icon="VIEWZOOM", placeholder="Find")
    row.operator_menu_enum("bt.library_kind", "kind", text=KIND_LABELS[kind] if kind else "Everything")
    row.operator("bt.library_folder", text="", icon="FILE_FOLDER")
    big(layout).operator("bt.save", text="Save selection", icon="FILE_TICK").kind = Kind.MODEL.value
    entries, pages = page_of(session().entries(folder, settings.library_words, kind), settings.library_page, 12)
    if not entries:
        note(layout, "Nothing matches" if settings.library_words or kind else "What you save from any tool shows up here")
        return
    grid = layout.grid_flow(row_major=True, columns=3, even_columns=True, even_rows=True, align=False)
    for entry in entries:
        cell = grid.box().column(align=True)
        picture = icon_for(Path(entry.picture)) if entry.picture else 0
        if picture:
            cell.template_icon(icon_value=picture, scale=4.4)
        cell.label(text=entry.name)
        line = cell.row(align=True)
        line.operator("bt.use", text=KIND_LABELS[entry.kind]).path = entry.path
        line.operator("bt.forget", text="", icon="TRASH").path = entry.path
    if pages > 1:
        row = layout.row(align=True)
        row.operator("bt.library_page", text="", icon="TRIA_LEFT").by = -1
        row.label(text=f"{min(settings.library_page, pages - 1) + 1} of {pages}")
        row.operator("bt.library_page", text="", icon="TRIA_RIGHT").by = 1
    if folds := section(layout, "poses_pack", "Share poses", True):
        row = folds.row(align=True)
        row.operator("bt.export_file", text="Export all poses", icon="EXPORT").kind = Kind.POSE_LIBRARY.value
        row.operator("bt.load_file", text="Import poses", icon="IMPORT")


_TEXT, _HIDDEN = StringProperty, {"HIDDEN"}

OPERATORS = (
    operator("board_open", "Open storyboard", "Go to the storyboard page and start drawing", _board_open),
    operator("board_close", "Back to the scene", "Leave the storyboard", _board_close),
    operator("board_add", "New panel", "Add an empty panel after this one", lambda c, o: _change_board(c, "add")),
    operator("board_copy", "Copy panel", "Add a copy of this panel to draw changes on", lambda c, o: _change_board(c, "copy")),
    operator("board_earlier", "Move earlier", "Swap this panel with the one before", lambda c, o: _change_board(c, "earlier")),
    operator("board_later", "Move later", "Swap this panel with the one after", lambda c, o: _change_board(c, "later")),
    operator("board_delete", "Delete panel", "Remove this panel and its drawing", lambda c, o: _change_board(c, "delete")),
    operator("board_go", "Show panel", "Jump to this panel", _board_go, {"index": IntProperty(options=_HIDDEN)}, undo=False),
    operator("board_pen", "Pen", "Draw with this tone", _board_pen, {
        "tone": _TEXT(default="ink", options=_HIDDEN), "fill": BoolProperty(options=_HIDDEN), "erase": BoolProperty(options=_HIDDEN)}, undo=False),
    operator("board_shot", "Camera", "The camera shot to use when this panel is filmed", _board_shot,
             {"shot": EnumProperty(name="Shot", items=[(k, s.label, "") for k, s in SHOTS.items()])}),
    operator("board_film", "Make cameras", "Turn every panel into a real camera, cut together on the timeline", _board_film),
    operator("scene_select", "Select", "Select this and everything that belongs to it", _scene_select, {
        "thing": _TEXT(options=_HIDDEN), "add": BoolProperty(options=_HIDDEN), "tip": _TEXT(options=_HIDDEN)}),
    operator("scene_flag", "Switch", "Show, render or lock this", _scene_flag, {
        "role": _TEXT(options=_HIDDEN), "thing": _TEXT(options=_HIDDEN), "flag": _TEXT(options=_HIDDEN), "on": BoolProperty(options=_HIDDEN)}),
    operator("scene_group", "Open group", "Show what's in this group", _scene_group, {"role": _TEXT(options=_HIDDEN)}, undo=False),
    operator("scene_page", "Turn page", "Show more of this group", _scene_page, {"by": IntProperty(options=_HIDDEN)}, undo=False),
    operator("scene_isolate", "Isolate", "Show only the selection, or bring everything back", _scene_isolate),
    operator("scene_tidy", "Tidy up", "Sort everything into one collection per kind. Collections you made stay as they are", _scene_tidy),
    operator("save", "Save", "Save to your library, with a picture", _save, {
        "kind": EnumProperty(items=_KIND_ITEMS, options=_HIDDEN), "name": _TEXT(name="Name", description="Leave empty for a sensible name")}, undo=False, ask=True),
    operator("export_file", "Export to a file", "Save to a file you can share", _export_file, {"kind": EnumProperty(items=_KIND_ITEMS, options=_HIDDEN)}, undo=False, pick="*.json"),
    operator("load_file", "Import a file", "Load anything these tools saved; it finds out what it is by itself", _load_file, pick="*.json"),
    operator("use", "Use", "Put this into the scene, or onto the selection", _use, {"path": _TEXT(options=_HIDDEN)}),
    operator("forget", "Delete", "Delete this from your library", _forget, {"path": _TEXT(options=_HIDDEN)}, undo=False, confirm="This deletes the saved file. It can't be undone."),
    operator("library_page", "Turn page", "Show more", _library_page, {"by": IntProperty(options=_HIDDEN)}, undo=False),
    operator("library_kind", "Kind", "Only show one kind of thing", _library_kind, {"kind": EnumProperty(items=[("all", "Everything", ""), *_KIND_ITEMS])}, undo=False),
    operator("library_folder", "Open folder", "Open the library's folder, and look for new files", _library_folder, undo=False),
)
DRAWS = {"storyboard": draw_storyboard, "scene": draw_scene, "library": draw_library}
