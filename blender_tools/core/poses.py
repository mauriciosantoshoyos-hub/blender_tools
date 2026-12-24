"""Poses as plain data: blend, mirror and fit to other characters."""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace

from .names import flip_side
from .vectors import NO_TURN, ONE, ZERO, Quat, Vec3, X, flip_x, lerp, quat_about, scale, slerp


@dataclass(frozen=True, slots=True)
class BonePose:
    """How far one control is from its rest position, in its own space.

    `settings` holds the control's sliders, such as an IK/FK switch.
    """

    location: Vec3 = ZERO
    rotation: Quat = NO_TURN
    scale: Vec3 = ONE
    settings: Mapping[str, float] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class Pose:
    """A named pose.

    `size` is the rig's height, used to fit other characters. `rig` says what
    kind of rig it's for, so a car isn't offered a character's poses.
    """

    name: str
    bones: Mapping[str, BonePose]
    size: float = 1.0
    rig: str = ""


@dataclass(frozen=True, slots=True)
class PoseLibrary:
    """A set of poses that travel together."""

    name: str
    poses: tuple[Pose, ...]


def mirror_pose(pose: Pose) -> Pose:
    """Return the pose with left and right swapped.

    Args:
        pose: A pose from a rig whose two sides have mirrored bones.
    """

    def flipped(bone: BonePose) -> BonePose:
        w, x, y, z = bone.rotation
        settings = {flip_side(name): value for name, value in bone.settings.items()}
        return BonePose(flip_x(bone.location), (w, x, -y, -z), bone.scale, settings)

    return replace(pose, bones={flip_side(name): flipped(b) for name, b in pose.bones.items()})


def fit_pose(pose: Pose, size: float) -> Pose:
    """Return the pose with its movements sized for another character.

    Args:
        pose: The pose to fit.
        size: The other rig's height. Rotations don't depend on it.
    """
    ratio = size / pose.size if pose.size > 0.0 else 1.0
    bones = {n: replace(b, location=scale(b.location, ratio)) for n, b in pose.bones.items()}
    return Pose(pose.name, bones, size, pose.rig)


def blend_poses(current: Pose, target: Pose, amount: float) -> Pose:
    """Return a pose part of the way from one pose to another.

    Args:
        current: The pose the character is in now.
        target: The pose to move toward. Controls it doesn't mention are left out.
        amount: 0 keeps the current pose, 1 gives the target exactly.
    """

    def mixed(name: str, goal: BonePose) -> BonePose:
        start = current.bones.get(name, BonePose())
        settings = {
            key: start.settings.get(key, value) * (1.0 - amount) + value * amount
            for key, value in goal.settings.items()
        }
        return BonePose(
            lerp(start.location, goal.location, amount),
            slerp(start.rotation, goal.rotation, amount),
            lerp(start.scale, goal.scale, amount),
            settings,
        )

    return Pose(target.name, {n: mixed(n, b) for n, b in target.bones.items()}, target.size, target.rig)


def only_bones(pose: Pose, keep: Callable[[str], bool]) -> Pose:
    """Return the pose with only the controls that pass a test.

    Args:
        pose: The pose to cut down.
        keep: Says whether the control with a given name stays.
    """
    return replace(pose, bones={n: b for n, b in pose.bones.items() if keep(n)})


FINGERS = ("index", "middle", "ring", "pinky")


def _hand(name: str, curls: Mapping[str, float], thumb: float) -> Pose:
    turns = {**{finger: curls.get(finger, 0.0) for finger in FINGERS}, "thumb": thumb}
    bones = {
        f"{finger}_curl{side}": BonePose(rotation=quat_about(X, math.radians(angle)))
        for finger, angle in turns.items()
        for side in (".L", ".R")
    }
    return Pose(name, bones)


# Common-sense hand shapes. Angles are degrees of curl at every finger joint.
HAND_POSES: Mapping[str, Pose] = {
    "open": _hand("Open", {}, 0.0),
    "relaxed": _hand("Relaxed", {"index": 14, "middle": 18, "ring": 22, "pinky": 26}, 8.0),
    "fist": _hand("Fist", dict.fromkeys(FINGERS, 80.0), 35.0),
    "point": _hand("Point", {"middle": 80, "ring": 80, "pinky": 80}, 35.0),
    "grip": _hand("Grip", dict.fromkeys(FINGERS, 45.0), 25.0),
}
