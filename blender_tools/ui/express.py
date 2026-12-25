"""Expressions: pick one by its picture, key it, and change what it looks like."""

from __future__ import annotations

from typing import Any

from bpy.props import FloatProperty, IntProperty, StringProperty
from bpy.types import Context, Object, UILayout

from ..core.document import Kind
from ..core.expressions import EXPRESSION_CONTROLS, USUAL_EXPRESSIONS, Expression, add_expression, drop_expression
from ..core.face_picture import draw_face
from ..core.result import Err, Ok, Problem, Result
from ..shell import expressing, faces, talking
from ..shell.common import Role, find_rig
from .base import note, operator, save_row, section, shelf_strip
from .pictures import session


def _add_face(context: Context, op: Any) -> Result[str]:
    if op.style not in (faces.SIMPLE, faces.OWN):
        return Err(Problem.INVALID_INPUT, "The style is simple or own")
    chosen = context.scene.bt.voice_face
    rig = find_rig(context, Role.CHARACTER)
    found = talking.face_for(context, chosen) if isinstance(rig, Err) else rig.value
    return faces.add_mouth(context, found, op.style) if found else Err(Problem.WRONG_SELECTION, "Select a rig from the Character tool first")


def _rig(context: Context) -> Result[Object]:
    rig = find_rig(context, Role.CHARACTER)
    if isinstance(rig, Err) or expressing.has_expressions(rig.value):
        return rig
    return Err(Problem.WRONG_SELECTION, f"{rig.value.name} has no face to show expressions with yet. Give it one first")


def _change(context: Context, change: Any, show: Any) -> Result[str]:
    """Change a character's expressions, then show one of them."""
    rig, settings = _rig(context), context.scene.bt
    if isinstance(rig, Err):
        return rig
    library = change(expressing.read_expressions(rig.value))
    done = library if isinstance(library, Err) else expressing.write_expressions(rig.value, library.value)
    if isinstance(done, Err):
        return done
    settings.expression = show(library.value)
    expressing.show_expression(rig.value, settings.expression)
    return Ok("")


def _pick(context: Context, op: Any) -> Result[str]:
    rig, settings = _rig(context), context.scene.bt
    if isinstance(rig, Err):
        return rig
    # Pressing the open one again closes it, and gives the face back to its animation.
    settings.expression = "" if settings.expression == op.name else op.name
    expressing.show_expression(rig.value, settings.expression)
    if not settings.expression:
        talking.let_go(context.scene)
        context.scene.frame_set(context.scene.frame_current)
    return Ok("")


def _express(context: Context, op: Any) -> Result[str]:
    rig = _rig(context)
    return rig if isinstance(rig, Err) else expressing.key_expression(context, rig.value, op.name, op.amount, op.frames)


def _add(context: Context, op: Any) -> Result[str]:
    return _change(context, lambda library: add_expression(library, op.name, op.like), lambda library: library.names[-1])


def _drop(context: Context, op: Any) -> Result[str]:
    return _change(context, lambda library: drop_expression(library, op.name), lambda library: "")


def _pose(context: Context, op: Any) -> Result[str]:
    rig = _rig(context)
    return rig if isinstance(rig, Err) else expressing.take_expression(rig.value, op.name)


def _usual(context: Context, op: Any) -> Result[str]:
    done = _change(context, lambda library: Ok(USUAL_EXPRESSIONS), lambda library: "")
    return done if isinstance(done, Err) else Ok("The usual twelve expressions are back")


def draw_no_face(layout: UILayout, rig: Object) -> None:
    """Draw the two ways to get a face that moves."""
    note(layout, f"{rig.name} has no moving face yet")
    column = layout.column(align=True)
    column.scale_y = 1.3
    column.operator("bt.add_mouth", text="Make a simple face", icon="MONKEY").style = faces.SIMPLE
    column.operator("bt.add_mouth", text="Use the face it has", icon="MESH_DATA").style = faces.OWN


def draw_expressions(layout: UILayout, context: Context, rig: Object) -> None:
    """Draw a character's expressions."""
    if not expressing.has_expressions(rig):
        draw_no_face(layout, rig)
        return
    settings, library = context.scene.bt, expressing.read_expressions(rig)
    grid = layout.grid_flow(row_major=True, columns=3, even_columns=True, even_rows=True, align=False)
    for face in library.expressions:
        cell = grid.column(align=True)
        cell.template_icon(icon_value=_picture(face), scale=3.4)
        cell.operator("bt.expression_pick", text=face.name, depress=face.name == settings.expression).name = face.name
        words = cell.column()
        words.active, words.scale_y = False, 0.8
        words.label(text=face.use)
    shown = library.find(settings.expression)
    if shown:
        _draw_one(layout.box(), shown, settings)
    else:
        key = layout.row(align=True).operator("bt.express", text="Back to rest here", icon="KEY_HLT")
        key.name, key.amount, key.frames = "", 1.0, settings.expression_frames
    new = layout.operator("bt.expression_add", text="New expression", icon="ADD")
    new.name, new.like = "New", settings.expression
    if body := section(layout, "expression_sets", "Your sets", True):
        shelf_strip(body, context, Kind.EXPRESSIONS, "Sets of expressions you save show up here")
        body.operator("bt.expression_usual", text="Back to the usual twelve", icon="LOOP_BACK")
    save_row(layout, Kind.EXPRESSIONS, "expressions")


def _picture(face: Expression) -> int:
    look = tuple(getattr(face, name) for name in EXPRESSION_CONTROLS), tuple(sorted(face.nudges.items()))
    return session().drawing(f"face {face.name}", look, lambda: draw_face(face))


def _draw_one(layout: UILayout, face: Expression, settings: Any) -> None:
    """The open expression: keying it, its name, when to use it, and what it looks like."""
    row = layout.row(align=True)
    row.scale_y = 1.3
    key = row.operator("bt.express", text=f"Key {face.name} here", icon="KEY_HLT")
    key.name, key.amount, key.frames = face.name, settings.expression_amount, settings.expression_frames
    row = layout.row(align=True)
    row.prop(settings, "expression_amount", slider=True)
    row.prop(settings, "expression_frames")
    layout.separator(factor=0.5)
    row = layout.row(align=True)
    row.prop(settings, "expression_name", text="")
    row.operator("bt.expression_drop", text="", icon="TRASH").name = face.name
    row.operator("bt.expression_pick", text="", icon="X").name = face.name
    layout.prop(settings, "expression_use", text="When")
    if body := section(layout, "expression_look", "Change how it looks", True):
        column = body.column(align=True)
        for name in EXPRESSION_CONTROLS:
            column.prop(settings, f"expression_{name}", slider=True)
        body.operator("bt.expression_pose", text="Use the face as I posed it", icon="POSE_HLT").name = face.name


def _hidden(name: str) -> dict[str, Any]:
    return {name: StringProperty(options={"HIDDEN"})}


OPERATORS = (
    operator("add_mouth", "Give it a face", "Add lips, a tongue, eyebrows and eyelids that move, with mouth shapes and expressions. Weights, pose and animation stay", _add_face, _hidden("style")),
    operator("expression_pick", "Expression", "Show this expression on the face. Press it again when you're done", _pick, _hidden("name")),
    operator("express", "Key expression", "Change to this expression, arriving on the current frame. It mixes with what the mouth is saying", _express, {
        **_hidden("name"), "amount": FloatProperty(name="Strength", description="How strong; 1 is all the way", default=1.0, min=0.0, max=2.0),
        "frames": IntProperty(name="Takes", description="How many frames the change takes", default=6, min=0, max=500)}),
    operator("expression_add", "New expression", "Add an expression, starting from the open one", _add, {**_hidden("name"), **_hidden("like")}),
    operator("expression_drop", "Delete expression", "Delete this expression and its keys", _drop, _hidden("name")),
    operator("expression_pose", "Use my pose", "Move the brows, eyelids, lips and jaw by hand first. This makes the expression look like that, and puts the controls back", _pose, _hidden("name")),
    operator("expression_usual", "Usual expressions", "Go back to the twelve expressions every face starts with", _usual),
)
