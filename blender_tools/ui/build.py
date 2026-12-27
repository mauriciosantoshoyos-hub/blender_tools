"""Build: modeling, shaders and textures."""

from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty, StringProperty
from bpy.types import Context, Object, UILayout

from ..core.caches import room
from ..core.document import Kind
from ..core.mesh_checks import ABOUT, Trouble, Weight, score
from ..core.model_recipes import RECIPES, STEPS, Step
from ..core.result import Err, Ok, Problem, Result
from ..core.shaders import (
    BUILT_IN_DIALS,
    FINISH,
    PATTERN_LABELS,
    PLACE_LABELS,
    SHADERS,
    Pattern,
    Place,
    move_layer,
    new_layer,
    shuffled,
    with_layer,
    without_layer,
)
from ..core.shapes import STARTERS
from ..core.textures import SIZES
from ..shell import materials, modeling, shapes, texturing
from ..shell.common import activate, now, selected
from .base import big, gallery, note, operator, output_folder, save_row, section, shelf_strip

NO_MESH = Err(Problem.WRONG_SELECTION, "Select a mesh first")

# Modeling


def _check(context: Context, op: Any) -> Result[str]:
    meshes = selected(context, "MESH") or tuple(o for o in context.visible_objects if o.type == "MESH")
    if not meshes:
        return NO_MESH
    _remember_findings(context, meshes)
    rows = json.loads(context.scene.bt.findings)
    return Ok(f"{len(rows)} problem{'s' if len(rows) != 1 else ''} in {len(meshes)} mesh{'es' if len(meshes) > 1 else ''}" if rows else "Everything looks healthy")


def _remember_findings(context: Context, meshes: tuple[Object, ...]) -> None:
    rows = []
    for obj in meshes:
        found = modeling.check_object(obj)
        rows += [{"thing": obj.name, "trouble": f.trouble.value, "count": f.count, "score": score(found)} for f in found]
    context.scene.bt.findings = json.dumps(rows)
    context.scene["bt_checked"] = [obj.name for obj in meshes]


def _again(context: Context) -> None:
    checked = tuple(bpy.data.objects[n] for n in context.scene.get("bt_checked", ()) if n in bpy.data.objects)
    _remember_findings(context, checked)


def _fix(context: Context, op: Any) -> Result[str]:
    rows = [r for r in json.loads(context.scene.bt.findings or "[]") if not op.thing or (r["thing"], r["trouble"]) == (op.thing, op.trouble)]
    names = list(dict.fromkeys(r["thing"] for r in rows if r["thing"] in bpy.data.objects))
    if not names:
        return Err(Problem.NOT_FOUND, "Check again first")
    before = tuple(context.selected_objects)
    renamed = {}
    for name in names:
        obj = bpy.data.objects[name]
        if op.thing:
            modeling.fix_object(context, obj, [Trouble(op.trouble)])
        else:
            modeling.run_step(context, (obj,), Step("fix"))
        renamed[name] = obj.name
    context.scene["bt_checked"] = [renamed.get(n, n) for n in context.scene.get("bt_checked", ())]
    _again(context)
    for obj in before:
        obj.select_set(True)
    left = len(json.loads(context.scene.bt.findings))
    return Ok("All fixed" if not left else f"{left} left that need{'s' if left == 1 else ''} your eye")


def _show(context: Context, op: Any) -> Result[str]:
    obj = bpy.data.objects.get(op.thing)
    if obj is None:
        return Err(Problem.NOT_FOUND, f"{op.thing} is gone")
    points = next((f.points for f in modeling.check_object(obj) if f.trouble.value == op.trouble), ())
    if not points:
        return Err(Problem.INVALID_INPUT, "This isn't about one spot on the mesh")
    modeling.show_places(context, obj, points)
    return Ok(f"{len(points)} points selected")


def _recipe(context: Context, op: Any) -> Result[str]:
    meshes = selected(context, "MESH")
    done = modeling.run_recipe(context, meshes, RECIPES[op.recipe]) if meshes else NO_MESH
    if isinstance(done, Err):
        return done
    context.scene.bt.findings = ""
    return Ok(f"{RECIPES[op.recipe].label} is done")


def _step(context: Context, op: Any) -> Result[str]:
    meshes = selected(context, "MESH")
    done = modeling.run_step(context, meshes, Step(op.step, op.amount if op.amount >= 0.0 else STEPS[op.step].usual)) if meshes else NO_MESH
    if isinstance(done, Err):
        return done
    context.scene.bt.findings = ""
    if done.value:
        activate(context, done.value[0], done.value[1:])
    return Ok(f"{STEPS[op.step].label} is done")


def _starter(context: Context, op: Any) -> Result[str]:
    if context.object and context.object.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    shapes.add_starter(context, op.starter, op.height)
    return Ok("")


_STEP_GROUPS = (
    ("Shape", ("round", "shade", "subdivide", "thicken", "mirror")), ("Surface", ("quads", "retopo", "remesh", "reduce")),
    ("Ready for use", ("scale", "ground", "unwrap", "lods", "collider")), ("Parts", ("separate", "join")),
)


def draw_modeling(layout: UILayout, context: Context) -> None:
    """Draw the modeling tool: check and fix first, then jobs."""
    rows = json.loads(context.scene.bt.findings or "null")
    row = big(layout)
    row.operator("bt.check", text="Check", icon="VIEWZOOM")
    if rows:
        row.operator("bt.fix", text="Fix all", icon="CHECKMARK").thing = ""
    if rows is not None:
        _findings(layout, rows)
    if body := section(layout, "recipes", "One-click jobs"):
        grid = body.grid_flow(row_major=True, columns=2, even_columns=True, align=True)
        grid.scale_y = 1.3
        for key, recipe in RECIPES.items():
            grid.operator("bt.recipe", text=recipe.label).recipe = key
    if body := section(layout, "steps", "Single steps", True):
        for label, names in _STEP_GROUPS:
            body.label(text=label)
            grid = body.grid_flow(row_major=True, columns=2, even_columns=True, align=True)
            for name in names:
                button = grid.operator("bt.step", text=STEPS[name].label, icon=STEPS[name].icon)
                button.step, button.amount = name, -1.0
    if body := section(layout, "starters", "Start from", True):
        gallery(body, context, [(k, label) for k, (label, _) in STARTERS.items()], "starters", "starter", "starter")


def _findings(layout: UILayout, rows: list[dict[str, Any]]) -> None:
    if not rows:
        note(layout, "Everything looks healthy", "CHECKMARK")
        return
    icons = {Weight.BREAKS: "CANCEL", Weight.WARNS: "ERROR", Weight.TIP: "INFO"}
    names = list(dict.fromkeys(r["thing"] for r in rows))
    for name in names[:6]:
        mine = [r for r in rows if r["thing"] == name]
        box = layout.box().column(align=True)
        head = box.row()
        head.label(text=name, icon="MESH_DATA")
        head.progress(factor=mine[0]["score"] / 100.0, text=f"{mine[0]['score']}", type="BAR")
        for row in mine:
            about = ABOUT[Trouble(row["trouble"])]
            split = box.split(factor=0.76, align=True)
            split.label(text=about.title + (f"  ({row['count']})" if row["count"] > 1 else ""), icon=icons[about.weight])
            line = split.row(align=True)
            if row["count"] > 1 or row["trouble"] in ("doubles", "loose", "holes"):
                look = line.operator("bt.show", text="", icon="RESTRICT_SELECT_OFF", emboss=False)
                look.thing, look.trouble = name, row["trouble"]
            if about.fixable:
                button = line.operator("bt.fix", text="Fix")
                button.thing, button.trouble = name, row["trouble"]
    if len(names) > 6:
        note(layout, f"and {len(names) - 6} more meshes")


# Shaders


def _shader(context: Context, op: Any) -> Result[str]:
    meshes = selected(context, "MESH")
    if not meshes:
        return NO_MESH
    materials.give_material(meshes, SHADERS[op.shader])
    context.scene.bt.shader_layer = 0
    for area in context.screen.areas if context.screen else ():
        # A plain gray view would hide what was just picked.
        if area.type == "VIEW_3D" and area.spaces.active.shading.type in {"SOLID", "WIREFRAME"}:
            area.spaces.active.shading.type = "MATERIAL"
    return Ok("")


def _change_shader(context: Context, change: Any) -> Result[str]:
    """Read the active material, change its recipe, and build it again."""
    obj = context.active_object
    material = obj.active_material if obj else None
    recipe = materials.read_material(material)
    if isinstance(recipe, Err) or material is None:
        return Err(Problem.NOT_FOUND, "Pick a shader first")
    changed = change(recipe.value)
    if isinstance(changed, Err):
        return changed
    materials.build_material(material, changed, float(material.get("bt_size", 1.0)))
    return Ok("")


def _layer_add(context: Context, op: Any) -> Result[str]:
    def change(recipe: Any) -> Any:
        return with_layer(recipe, new_layer(Pattern(op.pattern), Place(op.place), len(recipe.layers)))

    done = _change_shader(context, change)
    if isinstance(done, Ok):
        context.scene.bt.shader_layer = len(materials.layer_nodes(context.active_object.active_material)) - 1
    return done


def _layer_remove(context: Context, op: Any) -> Result[str]:
    def change(recipe: Any) -> Any:
        fewer = without_layer(recipe, op.index)
        return fewer if isinstance(fewer, Err) else fewer.value

    context.scene.bt.shader_layer = max(0, op.index - 1)
    return _change_shader(context, change)


def _layer_move(context: Context, op: Any) -> Result[str]:
    count = len(materials.layer_nodes(context.active_object.active_material)) if context.active_object else 1
    context.scene.bt.shader_layer = min(max(op.index + op.by, 0), max(count - 1, 0))
    return _change_shader(context, lambda recipe: move_layer(recipe, op.index, op.by))


def _layer_open(context: Context, op: Any) -> Result[str]:
    context.scene.bt.shader_layer = op.index
    return Ok("")


def _shuffle(context: Context, op: Any) -> Result[str]:
    return _change_shader(context, lambda recipe: shuffled(recipe, tuple(random.uniform(0.0, 1000.0) for _ in recipe.layers)))


def _shader_copy(context: Context, op: Any) -> Result[str]:
    obj = context.active_object
    if obj is None or obj.active_material is None:
        return Err(Problem.NOT_FOUND, "Pick a shader first")
    obj.active_material = obj.active_material.copy()
    return Ok("This mesh has its own copy now")


def draw_shaders(layout: UILayout, context: Context) -> None:
    """Draw the shader tool: the material's layers, then the presets."""
    obj = context.active_object
    material = obj.active_material if obj and obj.type == "MESH" else None
    nodes = materials.layer_nodes(material)
    if nodes and material:
        row = layout.row(align=True)
        row.prop(material, "name", text="", icon="MATERIAL")
        if material.users > 1:
            row.operator("bt.shader_copy", text=str(material.users), icon="DUPLICATE")
        row.operator("bt.shuffle", text="", icon="FILE_REFRESH")
        _layers(layout, context, nodes)
        _finish(layout, material)
    if body := section(layout, "shader_presets", "Materials", bool(nodes)):
        if not selected(context, "MESH"):
            note(body, "Select a mesh to put a material on")
        gallery(body, context, [(k, r.label) for k, r in SHADERS.items()], "shaders", "shader", "shader")
    if body := section(layout, "shader_saved", "Your shaders", True):
        shelf_strip(body, context, Kind.SHADER, "Shaders you save show up here")
    save_row(layout, Kind.SHADER, "shader")


def _layers(layout: UILayout, context: Context, nodes: tuple[Any, ...]) -> None:
    """Draw the stack the way it's painted: the top layer first."""
    active = min(context.scene.bt.shader_layer, len(nodes) - 1)
    column = layout.column(align=True)
    for index in reversed(range(len(nodes))):
        node = nodes[index]
        row = column.row(align=True)
        row.scale_y = 1.1
        row.operator("bt.layer_open", text=node.label, depress=index == active, icon="DOWNARROW_HLT" if index == active else "RIGHTARROW").index = index
        swatch = row.row(align=True)
        swatch.scale_x = 0.35
        swatch.prop(node.inputs["Color"], "default_value", text="")
        swatch.prop(node.inputs["Second"], "default_value", text="")
        if index == active:
            _layer(column.box().column(align=True), node, index)
    layout.operator_menu_enum("bt.layer_add", "pattern", text="Add a layer", icon="ADD")


def _layer(box: UILayout, node: Any, index: int) -> None:
    pattern, place = Pattern(node["bt_pattern"]), Place(node["bt_place"])
    names = ["Amount", "Rough", "Metal"]
    if pattern is not Pattern.PLAIN:
        names += ["Scale", "Detail", "Warp"]
    if place is not Place.ALL:
        names += ["Spread", "Soft"]
    names += ["Bump", "Glow"] + (["Seed"] if pattern is not Pattern.PLAIN else [])
    row = box.row(align=True)
    row.label(text=f"{PATTERN_LABELS[pattern]}, {PLACE_LABELS[place].lower()}")
    for by, icon in ((1, "TRIA_UP"), (-1, "TRIA_DOWN")):
        button = row.operator("bt.layer_move", text="", icon=icon)
        button.index, button.by = index, by
    row.operator("bt.layer_remove", text="", icon="TRASH").index = index
    for name in (n for n in names if n in BUILT_IN_DIALS):
        box.prop(node.inputs[name], "default_value", text=name, slider=True)


def _finish(layout: UILayout, material: Any) -> None:
    surface = materials.surface_node(material)
    if surface and (body := section(layout, "shader_finish", "Glass, coat and skin", True)):
        column = body.column(align=True)
        for name, label in FINISH.items():
            column.prop(surface.inputs[name], "default_value", text=label, slider=True)


# Textures


def _texture_folder(context: Context, op: Any) -> Result[str]:
    found, meshes = texturing.sets_in(Path(op.directory)), selected(context, "MESH")
    if not found:
        return Err(Problem.NOT_FOUND, "No texture sets in that folder. Names like wood_color and wood_roughness are recognized")
    if not meshes:
        return NO_MESH
    settings = context.scene.bt
    box = settings.box_map or any(not m.data.uv_layers for m in meshes)
    made = [texturing.material_from_set(one, box, settings.repeat) for one in found]
    for mesh in meshes:
        mesh.data.materials.clear()
        mesh.data.materials.append(made[0])
    extra = f"; {len(made) - 1} more sets are ready as materials" if len(made) > 1 else ""
    return Ok(f"{found[0].name} is on {len(meshes)} mesh{'es' if len(meshes) > 1 else ''}{extra}")


def _bake(context: Context, op: Any) -> Result[str]:
    meshes = selected(context, "MESH")
    if not meshes:
        return NO_MESH
    folder = output_folder(context, "textures") / f"{now()}-bake"
    for mesh in meshes:
        done = texturing.bake_textures(context, mesh, folder, SIZES[context.scene.bt.texture_size])
        if isinstance(done, Err):
            return done
        if op.swap:
            material = texturing.material_from_set(done.value, False, 1.0)
            mesh.data.materials.clear()
            mesh.data.materials.append(material)
    return Ok(f"{len(meshes)} baked to {folder}")


def _paint(context: Context, op: Any) -> Result[str]:
    meshes = selected(context, "MESH")
    done = texturing.start_painting(context, meshes[0], SIZES[context.scene.bt.texture_size]) if meshes else NO_MESH
    return done if isinstance(done, Err) else Ok("Paint away; the picture is saved inside your project")


def _find_missing(context: Context, op: Any) -> Result[str]:
    found = texturing.find_missing(Path(op.directory))
    return Ok(f"{found} found") if found else Err(Problem.NOT_FOUND, "None of the missing images are in that folder")


def _shrink(context: Context, op: Any) -> Result[str]:
    return Ok(f"{texturing.shrink(texturing.scene_images(), SIZES[op.size])} images made smaller")


def draw_textures(layout: UILayout, context: Context) -> None:
    """Draw the texture tool."""
    settings, meshes = context.scene.bt, selected(context, "MESH")
    big(layout).operator("bt.texture_folder", text="Use a texture folder", icon="FILE_FOLDER")
    row = layout.row(align=True)
    row.prop(settings, "box_map", toggle=True)
    row.prop(settings, "repeat")
    if body := section(layout, "texture_bake", "Shader to textures"):
        body.row(align=True).prop(settings, "texture_size", expand=True)
        if meshes and meshes[0].data.uv_layers and len(meshes[0].data.polygons) < 50000:
            sharp = texturing.pixels_per_meter(meshes[0], SIZES[settings.texture_size])
            note(body, f"About {sharp:.0f} pixels per meter on {meshes[0].name}", "TEXTURE")
        row = body.row(align=True)
        row.scale_y = 1.3
        row.operator("bt.bake", text="Bake", icon="RENDER_STILL").swap = False
        row.operator("bt.bake", text="Bake and use", icon="FILE_REFRESH").swap = True
        body.operator("bt.paint", text="Paint on it", icon="BRUSH_DATA")
    images = texturing.scene_images()
    if images and (body := section(layout, "texture_images", f"Images ({len(images)}, {room(sum(map(texturing.image_size, images)))})", True)):
        column = body.column(align=True)
        for image in images[:12]:
            row = column.row()
            row.label(text=image.name, icon="ERROR" if texturing.missing(image) else "IMAGE_DATA")
            row.label(text=f"{image.size[0]} x {image.size[1]}")
        row = body.row(align=True)
        row.operator_menu_enum("bt.shrink", "size", text="Limit size")
        if any(map(texturing.missing, images)):
            row.operator("bt.find_missing", text="Find missing", icon="VIEWZOOM")
    save_row(layout, Kind.TEXTURE_SET, "texture set")


_HIDDEN = {"HIDDEN"}
OPERATORS = (
    operator("check", "Check", "Look for problems in the selected meshes, or in every visible one", _check, undo=False),
    operator("fix", "Fix", "Repair this", _fix, {"thing": StringProperty(options=_HIDDEN), "trouble": StringProperty(options=_HIDDEN)}),
    operator("show", "Show me", "Select the exact spots", _show, {"thing": StringProperty(options=_HIDDEN), "trouble": StringProperty(options=_HIDDEN)}),
    operator("recipe", "Run job", "Do every step of this job in one go", _recipe, {"recipe": EnumProperty(items=[(k, r.label, ", then ".join(STEPS[s.name].label.lower() for s in r.steps)) for k, r in RECIPES.items()])}),
    operator("step", "Modeling step", "Do this to the selection. Adjust it afterward in the corner of the view", _step, {
        "step": EnumProperty(items=[(k, s.label, s.tip) for k, s in STEPS.items()], options=_HIDDEN), "amount": FloatProperty(name="Amount", default=-1.0, precision=3)}),
    operator("starter", "Add", "Add this at the 3D cursor", _starter, {
        "starter": EnumProperty(items=[(k, label, "") for k, (label, _) in STARTERS.items()], options=_HIDDEN), "height": FloatProperty(name="Height", description="0 keeps its own size", default=0.0, min=0.0, unit="LENGTH")}),
    operator("shader", "Material", "Put this material on the selection", _shader, {"shader": EnumProperty(items=[(k, r.label, "") for k, r in SHADERS.items()], options=_HIDDEN)}),
    operator("layer_add", "Add a layer", "Add a layer on top", _layer_add, {
        "pattern": EnumProperty(name="Pattern", items=[(p.value, label, "") for p, label in PATTERN_LABELS.items()]),
        "place": EnumProperty(name="Where", items=[(p.value, label, "") for p, label in PLACE_LABELS.items()], default="pattern")}),
    operator("layer_remove", "Remove layer", "Take this layer out", _layer_remove, {"index": IntProperty(options=_HIDDEN)}),
    operator("layer_move", "Move layer", "Move this layer up or down the stack", _layer_move, {"index": IntProperty(options=_HIDDEN), "by": IntProperty(options=_HIDDEN)}),
    operator("layer_open", "Open layer", "Show this layer's sliders", _layer_open, {"index": IntProperty(options=_HIDDEN)}, undo=False),
    operator("shuffle", "Shuffle", "Same material, new pattern", _shuffle),
    operator("shader_copy", "Make it its own", "Several things share this material. Give this one a copy", _shader_copy),
    operator("texture_folder", "Use folder", "Pick a folder of images; the tool works out which one does what", _texture_folder, pick="folder"),
    operator("bake", "Bake", "Turn the shader into images that work in any program", _bake, {"swap": BoolProperty(name="Use them", options=_HIDDEN)}),
    operator("paint", "Paint", "Set up everything needed and start painting", _paint),
    operator("find_missing", "Find missing images", "Look for missing images in a folder and everything inside it", _find_missing, pick="folder"),
    operator("shrink", "Limit size", "Make big images smaller to save memory. Files on disk stay as they are", _shrink, {"size": EnumProperty(name="Largest", items=[(k, k, f"No bigger than {v} pixels") for k, v in SIZES.items()])}),
)
DRAWS = {"modeling": draw_modeling, "shaders": draw_shaders, "textures": draw_textures}
