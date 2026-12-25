"""Show, change and key a character's expressions."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace

from bpy.types import Context, Object

from ..core.expressions import EYE_CONTROLS, USUAL_EXPRESSIONS, ExpressionLibrary, check_expressions, put_expression
from ..core.result import Err, Ok, Problem, Result
from .curve_tools import curves_of
from .faces import has_mouth
from .posing import refresh
from .talking import LIPS, hold, let_go, moved_by_hand, posed, read_plan, replan, rest, slider_path, sliders

HUB = "expression"


def has_expressions(rig: Object) -> bool:
    """Whether a rig has sliders for expressions."""
    return has_mouth(rig) and HUB in rig.pose.bones


def read_expressions(rig: Object) -> ExpressionLibrary:
    """Return a character's expressions. A new face has the usual ones."""
    plan = read_plan(rig)
    return ExpressionLibrary(plan.value.expressions) if isinstance(plan, Ok) and plan.value.expressions else USUAL_EXPRESSIONS


def write_expressions(rig: Object, library: ExpressionLibrary, renamed: Mapping[str, str] | None = None) -> Result[str]:
    """Give a character a set of expressions. Animation it already has uses the new versions right away.

    Args:
        rig: A character rig with a face.
        library: The expressions.
        renamed: New names by old name, so keys follow their expression.
    """
    sound, plan = check_expressions(library), read_plan(rig)
    if isinstance(sound, Err):
        return sound
    if isinstance(plan, Err) or not has_expressions(rig):
        return Err(Problem.WRONG_SELECTION, f"{rig.name} has no face to show expressions with yet. Give it one first")
    done = replan(rig, replace(plan.value, expressions=library.expressions), HUB, renamed or {})
    return done if isinstance(done, Err) else Ok(f"{len(library.expressions)} expressions are on {rig.name}")


def show_expression(rig: Object, name: str, amount: float = 1.0) -> None:
    """Hold one expression on a face and let go of the others. What the mouth is saying stays.

    Args:
        rig: A character rig with a face.
        name: The expression, or nothing for the face at rest.
        amount: How strong.
    """
    hold(rig, bool(name))
    for slider in sliders(rig, HUB):
        rig.pose.bones[HUB][slider] = amount if slider == name else 0.0
    refresh(rig)


def key_expression(context: Context, rig: Object, name: str, amount: float, frames: int) -> Result[str]:
    """Change to an expression, arriving on the current frame.

    Args:
        context: The current context.
        rig: A character rig with a face.
        name: The expression, or nothing to go back to rest.
        amount: How strong.
        frames: How long the change takes. Until then the face stays the way it is.
    """
    if name and read_expressions(rig).find(name) is None:
        return Err(Problem.NOT_FOUND, f"There's no expression called {name}")
    let_go(context.scene)
    control, now = rig.pose.bones[HUB], context.scene.frame_current
    known = {curve.data_path: curve for curve in curves_of(rig)}
    before = now - frames
    for slider in sliders(rig, HUB):
        curve, wanted = known.get(slider_path(HUB, slider)), amount if slider == name else 0.0
        held = float(curve.evaluate(before)) if curve else 0.0
        # Sliders that do nothing get no keys, so the curves stay easy to read.
        if curve is None and wanted == 0.0:
            continue
        if frames > 0:
            control[slider] = held
            control.keyframe_insert(f'["{slider}"]', frame=before, group="Expression")
        control[slider] = wanted
        control.keyframe_insert(f'["{slider}"]', frame=now, group="Expression")
    refresh(rig)
    return Ok(f"{name or 'At rest'} on frame {now}")


def take_expression(rig: Object, name: str) -> Result[str]:
    """Make an expression look the way the face has been posed by hand, then put those controls back.

    Args:
        rig: A character rig showing the expression.
        name: The expression to change.
    """
    library, plan = read_expressions(rig), read_plan(rig)
    found = library.find(name)
    if isinstance(plan, Err) or not has_expressions(rig):
        return Err(Problem.WRONG_SELECTION, "Only rigs from the Character tool have a face to pose")
    if found is None:
        return Err(Problem.NOT_FOUND, "Pick an expression first")
    controls = (*LIPS, *EYE_CONTROLS)
    nudges, drop = posed(rig, plan.value, controls, HUB, found.nudges, found.drop)
    if not moved_by_hand(found.nudges, nudges, found.drop, drop):
        return Err(Problem.INVALID_INPUT, "Move the brows, eyelids, lips or jaw first. They're the small controls on the face")
    changed = put_expression(library, name, replace(found, drop=drop, nudges=nudges))
    done = changed if isinstance(changed, Err) else write_expressions(rig, changed.value)
    if isinstance(done, Err):
        return done
    rest(rig, (*controls, "mouth", HUB, "jaw"))
    return Ok(f"{name} looks like this now")
