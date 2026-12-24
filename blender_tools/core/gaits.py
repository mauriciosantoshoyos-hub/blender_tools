"""Ready-made motion for characters: walk, run, sneak and idle.

Moves are in body heights and turns in degrees, both along the character's own
directions: X to its left, Y backward and Z up.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace

from .vectors import ZERO, Vec3


@dataclass(frozen=True, slots=True)
class Beat:
    """Where one control is on one frame. A planted foot moves evenly until the next beat."""

    frame: int
    move: Vec3 = ZERO
    turn: Vec3 = ZERO
    planted: bool = False


@dataclass(frozen=True, slots=True)
class Gait:
    """The feel of a walk. `ground` is the share of a step a foot stays down."""

    label: str
    frames: int
    stride: float
    lift: float
    bounce: float
    ground: float
    arms: float
    elbow: float
    lean: float
    drop: float
    sway: float = 0.012


GAITS: Mapping[str, Gait] = {
    "walk": Gait("Walk", 28, 0.31, 0.055, 0.010, 0.60, 24.0, 14.0, 3.0, 0.031),
    "run": Gait("Run", 18, 0.36, 0.17, 0.022, 0.36, 40.0, 78.0, 13.0, 0.050, 0.006),
    "sneak": Gait("Sneak", 44, 0.30, 0.09, 0.010, 0.64, 10.0, 62.0, 22.0, 0.10),
    "strut": Gait("Strut", 32, 0.32, 0.06, 0.016, 0.60, 34.0, 22.0, -4.0, 0.028, 0.03),
    "idle": Gait("Idle", 72, 0.0, 0.0, 0.0, 1.0, 0.0, 10.0, 0.0, 0.004, 0.004),
}


@dataclass(frozen=True, slots=True)
class Cycle:
    """A looping motion. `travel` is how far it moves forward in one loop."""

    frames: int
    beats: Mapping[str, tuple[Beat, ...]]
    travel: float


def make_cycle(gait: Gait, four_legs: bool, arm_rest: float) -> Cycle:
    """Work out a looping motion.

    Args:
        gait: The feel of the motion.
        four_legs: Whether the front limbs walk too.
        arm_rest: How far the arms are below level at rest, in degrees, so
            they can be brought down to the character's sides.
    """
    # Feet land and lift on whole frames, so the keys can say exactly when.
    gait = replace(gait, ground=round(gait.ground * gait.frames) / gait.frames)
    if gait.stride == 0.0:
        return Cycle(gait.frames, _idle(gait, arm_rest, four_legs), 0.0)
    beats = {
        "torso": _beats(gait, lambda p: (_sway(gait, p), 0.0, _bob(gait, p)), lambda p: (gait.lean, 0.0, 0.0)),
        "hips": _beats(gait, lambda p: ZERO, lambda p: (0.0, 3.0 * _wave(p, 0.25), 7.0 * _wave(p, 0.0))),
        "chest": _beats(gait, lambda p: ZERO, lambda p: (0.0, 0.0, -9.0 * _wave(p, 0.0))),
        "head": _beats(gait, lambda p: ZERO, lambda p: (-gait.lean * 0.8, 0.0, 2.0 * _wave(p, 0.0))),
        **_feet(gait, "foot_ik", 0.0),
    }
    if four_legs:
        beats |= {**_feet(gait, "front_foot_ik", 0.25), "tail_1": _beats(gait, lambda p: ZERO, lambda p: (0.0, 0.0, 12.0 * _wave(p, 0.1)))}
    else:
        beats |= _arms(gait, arm_rest)
    # A foot on the ground covers half a stride either way while the body passes over it.
    return Cycle(gait.frames, beats, gait.stride / gait.ground)


def _wave(phase: float, offset: float) -> float:
    return math.cos(math.tau * (phase - offset))


def _bob(gait: Gait, phase: float) -> float:
    # Lowest just after each foot lands, highest as the legs pass.
    return -gait.drop - gait.bounce * math.cos(2.0 * math.tau * (phase - 0.06))


def _sway(gait: Gait, phase: float) -> float:
    return gait.sway * _wave(phase, gait.ground / 2.0)


def _beats(gait: Gait, move: Callable[[float], Vec3], turn: Callable[[float], Vec3], steps: int = 8) -> tuple[Beat, ...]:
    # Working from the whole frame, and not from the exact step, keeps planted feet from sliding.
    frames = [round(gait.frames * i / steps) for i in range(steps + 1)]
    return tuple(Beat(f, move(f / gait.frames), turn(f / gait.frames)) for f in frames)


def _feet(gait: Gait, control: str, shift: float) -> dict[str, tuple[Beat, ...]]:
    beats: dict[str, tuple[Beat, ...]] = {}
    for side, offset in ((".L", shift), (".R", shift + 0.5)):
        late = round(offset * gait.frames)
        moments = {round(gait.frames * i / 16) for i in range(17)}
        landing = {late % gait.frames, (late + round(gait.ground * gait.frames)) % gait.frames}
        beats[control + side] = tuple(_step(gait, frame, late) for frame in sorted(moments | landing))
    return beats


def _step(gait: Gait, frame: int, late: int) -> Beat:
    since = (frame - late) % gait.frames
    phase = since / gait.frames
    return Beat(frame, _foot(gait, phase), _foot_turn(gait, phase), since < round(gait.ground * gait.frames))


def _foot(gait: Gait, phase: float) -> Vec3:
    """A foot's place: on the ground it slides back evenly, in the air it swings ahead."""
    half = gait.stride / 2.0
    if phase <= gait.ground:
        return (0.0, half * (2.0 * phase / gait.ground - 1.0), 0.0)
    swing = (phase - gait.ground) / (1.0 - gait.ground)
    eased = swing * swing * (3.0 - 2.0 * swing)
    return (0.0, half * (1.0 - 2.0 * eased), gait.lift * math.sin(math.pi * swing) ** 1.2)


def _foot_turn(gait: Gait, phase: float) -> Vec3:
    """Toes up as the heel lands, heel up as the foot pushes off."""
    strength = min(gait.stride / 0.36, 1.6)
    if phase < gait.ground * 0.2:
        return (-18.0 * strength * (1.0 - phase / (gait.ground * 0.2)), 0.0, 0.0)
    if phase < gait.ground * 0.65:
        return ZERO
    if phase <= gait.ground:
        return (26.0 * strength * (phase / gait.ground - 0.65) / 0.35, 0.0, 0.0)
    swing = (phase - gait.ground) / (1.0 - gait.ground)
    return ((26.0 - 44.0 * swing) * strength, 0.0, 0.0)


def _arms(gait: Gait, arm_rest: float) -> dict[str, tuple[Beat, ...]]:
    down = 76.0 - arm_rest
    beats: dict[str, tuple[Beat, ...]] = {}
    for side, sign, offset in ((".L", 1.0, 0.5), (".R", -1.0, 0.0)):
        def swing(phase: float, way: float = sign, late: float = offset) -> Vec3:
            return (-gait.arms * _wave(phase, late), way * down, 0.0)

        def bend(phase: float, late: float = offset) -> Vec3:
            return (-gait.elbow - gait.arms * 0.35 * (1.0 + _wave(phase, late)), 0.0, 0.0)

        beats[f"upper_arm_fk{side}"] = _beats(gait, lambda p: ZERO, swing)
        beats[f"forearm_fk{side}"] = _beats(gait, lambda p: ZERO, bend)
    return beats


def _idle(gait: Gait, arm_rest: float, four_legs: bool) -> dict[str, tuple[Beat, ...]]:
    beats = {
        "torso": _beats(gait, lambda p: (gait.sway * _wave(p, 0.0), 0.0, -gait.drop + 0.0025 * _wave(p, 0.5)), lambda p: ZERO),
        "chest": _beats(gait, lambda p: ZERO, lambda p: (1.4 * _wave(p * 2.0, 0.5), 0.0, 0.0)),
        "head": _beats(gait, lambda p: ZERO, lambda p: (-1.0 * _wave(p * 2.0, 0.4), 0.0, 3.0 * _wave(p, 0.2))),
    }
    return beats if four_legs else {**beats, **_arms(gait, arm_rest)}
