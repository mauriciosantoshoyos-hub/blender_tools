"""The storyboard: a paper scene, drawn on with a few grease pencil tones."""

from __future__ import annotations

import bpy
from bpy.types import Context, GreasePencilDrawing, Material, Object, Scene

from ..core.cameras import MOVES, SHOTS, CameraRig
from ..core.result import Err, Ok, Problem, Result
from ..core.story import SHORTEST, TONES, Panel, Storyboard, Stroke, panel_at, starts
from .common import Role, set_role
from .filming import add_camera, bind_shot, rig_camera

SCENE, PAGE = "Storyboard", "Storyboard Page"
LAYERS = ("Shading", "Lines")
FILL = " fill"


def board_scene() -> Scene | None:
    """Return the storyboard's scene, or None when there isn't one."""
    return next((s for s in bpy.data.scenes if s.get("bt_storyboard")), None)


def page_of(scene: Scene) -> Object | None:
    """Return the drawing in a storyboard scene."""
    return next((o for o in scene.objects if o.type == "GREASEPENCIL" and o.get("bt_page")), None)


def make_board(like: Scene) -> Scene:
    """Return the storyboard's scene, making it the first time.

    Args:
        like: The scene whose picture shape and frame rate the page copies.
    """
    known = board_scene()
    if known:
        return known
    scene = bpy.data.scenes.new(SCENE)
    scene["bt_storyboard"] = True
    render, source = scene.render, like.render
    render.resolution_x, render.resolution_y, render.fps, render.fps_base = source.resolution_x, source.resolution_y, source.fps, source.fps_base
    render.engine = "BLENDER_EEVEE"
    scene.view_settings.view_transform = "Standard"
    scene.world = bpy.data.worlds.new("Paper")
    background = next(n for n in scene.world.node_tree.nodes if n.type == "BACKGROUND")
    background.inputs["Color"].default_value = (0.90, 0.89, 0.86, 1.0)
    # The video editor previews scenes without rendering them, and takes its background from here.
    scene.world.color, scene.display.shading.background_type = (0.90, 0.89, 0.86), "WORLD"
    camera = bpy.data.objects.new("Page Camera", bpy.data.cameras.new("Page Camera"))
    camera.data.type, camera.data.ortho_scale = "ORTHO", max(1.0, render.resolution_y / render.resolution_x)
    camera.location, camera.rotation_euler = (0.0, -2.0, 0.0), (1.5707963, 0.0, 0.0)
    camera.data.passepartout_alpha = 1.0
    camera.hide_select = True
    scene.collection.objects.link(camera)
    scene.camera = camera
    drawing = bpy.data.grease_pencils.new(PAGE)
    page = bpy.data.objects.new(PAGE, drawing)
    page["bt_page"] = True
    scene.collection.objects.link(page)
    set_role(page, Role.HELPER)
    for name in TONES:
        drawing.materials.append(_tone(name, False))
        drawing.materials.append(_tone(name, True))
    for name in LAYERS:
        layer = drawing.layers.new(name)
        layer.use_lights = False
    write_board(scene, Storyboard((Panel("sh010", 2.0),)))
    return scene


def _tone(name: str, filled: bool) -> Material:
    label, color = TONES[name]
    material = bpy.data.materials.new(label + (FILL if filled else ""))
    bpy.data.materials.create_gpencil_data(material)
    style = material.grease_pencil
    style.color, style.fill_color = (*color, 1.0), (*color, 1.0)
    style.show_stroke, style.show_fill = not filled, filled
    material["bt_tone"] = name
    return material


def read_board(scene: Scene) -> Storyboard:
    """Return the storyboard with everything drawn on it."""
    page = page_of(scene)
    infos = list(scene.get("bt_panels", ()))
    drawn: list[list[Stroke]] = [[] for _ in infos]
    begins = _begins(scene)
    if page:
        for layer in page.data.layers:
            for frame in layer.frames:
                drawn[panel_at(frame.frame_number, begins)] += _read_strokes(page, frame.drawing)
    panels = tuple(
        Panel(str(info["name"]), float(info["seconds"]), str(info["note"]), str(info["shot"]), tuple(strokes))
        for info, strokes in zip(infos, drawn, strict=True)
    )
    return Storyboard(panels)


def _begins(scene: Scene) -> tuple[int, ...]:
    """The frame each panel starts on, as the drawings are laid out now."""
    return tuple(int(frame) for frame in scene.get("bt_starts", (1, 2)))


def _read_strokes(page: Object, drawing: GreasePencilDrawing) -> list[Stroke]:
    found = []
    for stroke in drawing.strokes:
        points = tuple((round(float(p.position[0]), 5), round(float(p.position[2]), 5)) for p in stroke.points)
        widths = tuple(round(float(p.radius), 5) for p in stroke.points)
        slot = page.data.materials[stroke.material_index] if stroke.material_index < len(page.data.materials) else None
        tone, filled = (str(slot.get("bt_tone", "ink")), slot.name.split(".")[0].endswith(FILL)) if slot else ("ink", False)
        if points:
            found.append(Stroke(points, widths, tone, filled))
    return found


def write_board(scene: Scene, board: Storyboard) -> None:
    """Lay a storyboard out in its scene: one drawing per panel, one after another in time."""
    page = page_of(scene)
    if page is None:
        return
    fps = scene.render.fps / scene.render.fps_base
    begins = starts([p.seconds for p in board.panels], fps)
    slots = {(str(m.get("bt_tone")), m.name.split(".")[0].endswith(FILL)): i for i, m in enumerate(page.data.materials) if m}
    for layer in page.data.layers:
        for number in [f.frame_number for f in layer.frames]:
            layer.frames.remove(number)
        for panel, begin in zip(board.panels, begins, strict=False):
            drawing = layer.frames.new(begin).drawing
            mine = [s for s in panel.strokes if (layer.name == LAYERS[0]) == s.filled]
            _write_strokes(drawing, mine, slots)
    scene["bt_starts"] = list(begins)
    scene["bt_panels"] = [{"name": p.name, "seconds": max(p.seconds, SHORTEST), "note": p.note, "shot": p.shot} for p in board.panels]
    scene.frame_start, scene.frame_end = 1, begins[-1] - 1
    for marker in tuple(scene.timeline_markers):
        scene.timeline_markers.remove(marker)
    for panel, begin in zip(board.panels, begins, strict=False):
        scene.timeline_markers.new(panel.name, frame=begin)


def _write_strokes(drawing: GreasePencilDrawing, strokes: list[Stroke], slots: dict[tuple[str, bool], int]) -> None:
    if not strokes:
        return
    drawing.add_strokes([len(s.points) for s in strokes])
    for target, stroke in zip(drawing.strokes, strokes, strict=True):
        target.material_index = slots.get((stroke.tone, stroke.filled), 0)
        target.cyclic = stroke.filled
        for point, (x, z), width in zip(target.points, stroke.points, stroke.widths, strict=True):
            point.position, point.radius, point.opacity = (x, 0.0, z), width, 1.0


def set_info(scene: Scene, index: int, **changes: str | float) -> None:
    """Change a panel's name, note, shot or length without touching its drawing."""
    infos = [dict(info) for info in scene["bt_panels"]]
    if "seconds" in changes:
        board = read_board(scene)
        infos[index] |= changes
        panels = tuple(
            Panel(str(i["name"]), float(i["seconds"]), str(i["note"]), str(i["shot"]), p.strokes) for i, p in zip(infos, board.panels, strict=True)
        )
        write_board(scene, Storyboard(panels))
        return
    infos[index] |= changes
    scene["bt_panels"] = infos
    if "name" in changes:
        markers = sorted(scene.timeline_markers, key=lambda m: m.frame)
        markers[index].name = str(changes["name"])


def current_panel(scene: Scene) -> int:
    """Return the panel that's showing."""
    return panel_at(scene.frame_current, _begins(scene))


def go_to(scene: Scene, index: int) -> None:
    """Show a panel."""
    begins = _begins(scene)
    scene.frame_set(begins[min(max(index, 0), len(begins) - 2)])


def pick_tone(context: Context, scene: Scene, tone: str, filled: bool, width: float) -> None:
    """Get ready to draw with a tone.

    Args:
        context: The current context, showing the storyboard scene.
        scene: The storyboard scene.
        tone: A key of `TONES`.
        filled: Fill shapes instead of drawing lines.
        width: Line thickness as a share of the page's width.
    """
    page = page_of(scene)
    if page is None:
        return
    drawing = page.data
    page.active_material_index = next(
        i for i, m in enumerate(drawing.materials) if m.get("bt_tone") == tone and m.name.split(".")[0].endswith(FILL) == filled
    )
    drawing.layers.active = drawing.layers[LAYERS[0] if filled else LAYERS[1]]
    context.view_layer.objects.active = page
    page.select_set(True)
    if page.mode != "PAINT_GREASE_PENCIL":
        bpy.ops.object.mode_set(mode="PAINT_GREASE_PENCIL")
    # Lines go on the page itself, never on whatever is behind it.
    context.tool_settings.gpencil_stroke_placement_view3d = "ORIGIN"
    context.tool_settings.gpencil_sculpt.lock_axis = "AXIS_Y"
    brush = context.tool_settings.gpencil_paint.brush
    if brush:
        brush.unprojected_size = width * 2.0
        brush.use_locked_size = "SCENE"


def set_onion(scene: Scene, on: bool) -> None:
    """Show a faint ghost of the panel before, or not."""
    page = page_of(scene)
    if page:
        page.data.ghost_before_range, page.data.ghost_after_range = 1, 0
        for layer in page.data.layers:
            layer.use_onion_skinning = on


def make_shots(context: Context, scene: Scene, target: Scene) -> Result[str]:
    """Turn every panel into a real camera in the main scene, cut together on its timeline.

    Args:
        context: The current context, showing the main scene.
        scene: The storyboard scene.
        target: The main scene.
    """
    board, begins = read_board(scene), _begins(scene)
    for panel, first, after in zip(board.panels, begins, begins[1:], strict=False):
        plan = CameraRig(SHOTS.get(panel.shot, SHOTS["medium"]), MOVES["still"], after - first)
        made = add_camera(context, plan, panel.name, first)
        if isinstance(made, Err):
            return made
        camera = rig_camera(made.value)
        if camera is None:
            return Err(Problem.NOT_FOUND, "The new camera went missing")
        bind_shot(context, camera, first)
    target.frame_start, target.frame_end = 1, begins[-1] - 1
    return Ok(f"{len(board.panels)} shots are ready to film")


