"""Reach the animation curves of anything, and change them."""

from __future__ import annotations

from collections.abc import Iterable, Sequence

import bpy
from bpy.types import ActionChannelbag, FCurve

from ..core.curves import Key, Sample


def curves_of(owner: object) -> tuple[FCurve, ...]:
    """Return the animation curves that drive something.

    Args:
        owner: Any data with animation: an object, a camera, a material.
    """
    animation = getattr(owner, "animation_data", None)
    if not animation or not animation.action or not animation.action_slot:
        return ()
    return tuple(
        curve
        for layer in animation.action.layers for strip in layer.strips
        for bag in (strip.channelbag(animation.action_slot),) if bag
        for curve in bag.fcurves
    )


def clear_keys(owner: object) -> None:
    """Take a thing's keyframes away but keep its drivers.

    Blender's own way of clearing animation also throws away drivers, and with
    them a rig's IK/FK switches.
    """
    animation = getattr(owner, "animation_data", None)
    if animation:
        animation.action = None
        for track in tuple(animation.nla_tracks):
            animation.nla_tracks.remove(track)


def bag_of(owner: object) -> ActionChannelbag | None:
    """Return the set of curves that can be added to or removed from."""
    animation = getattr(owner, "animation_data", None)
    if not animation or not animation.action or not animation.action_slot:
        return None
    bags = (strip.channelbag(animation.action_slot) for layer in animation.action.layers for strip in layer.strips)
    return next((bag for bag in bags if bag), None)


def samples(curve: FCurve) -> tuple[Sample, ...]:
    """Return a curve's value on every whole frame between its first and last key."""
    if not curve.keyframe_points:
        return ()
    first, last = curve.range()
    return tuple((float(f), float(curve.evaluate(f))) for f in range(round(first), round(last) + 1))


def keys(curve: FCurve) -> tuple[Sample, ...]:
    """Return a curve's keys as frames and values."""
    return tuple((float(p.co.x), float(p.co.y)) for p in curve.keyframe_points)


def put_keys(curve: FCurve, new: Sequence[Key]) -> None:
    """Replace a curve's keys with smooth ones that have the given slopes."""
    points = curve.keyframe_points
    points.clear()
    points.add(len(new))
    for index, (point, key) in enumerate(zip(points, new, strict=True)):
        before = (key.frame - new[index - 1].frame) / 3.0 if index else 1.0
        after = (new[index + 1].frame - key.frame) / 3.0 if index + 1 < len(new) else 1.0
        point.co = (key.frame, key.value)
        point.interpolation = "BEZIER"
        point.handle_left_type = point.handle_right_type = "FREE" if key.slope_in != key.slope_out else "ALIGNED"
        point.handle_left = (key.frame - before, key.value - key.slope_in * before)
        point.handle_right = (key.frame + after, key.value + key.slope_out * after)
    curve.update()


def put_samples(curve: FCurve, new: Sequence[Sample], interpolation: str = "BEZIER") -> None:
    """Replace a curve's keys with one per sample, joined automatically."""
    points = curve.keyframe_points
    points.clear()
    points.add(len(new))
    for point, (frame, value) in zip(points, new, strict=True):
        point.co = (frame, value)
        point.interpolation = interpolation
        point.handle_left_type = point.handle_right_type = "AUTO_CLAMPED"
    curve.update()


def animated(objects: Iterable[bpy.types.Object]) -> tuple[FCurve, ...]:
    """Return every curve on some objects, on their data and on their shape keys."""
    found: list[FCurve] = []
    for obj in objects:
        shapes = getattr(obj.data, "shape_keys", None) if obj.data else None
        for owner in (obj, obj.data, shapes):
            found.extend(curves_of(owner))
    return tuple(found)
