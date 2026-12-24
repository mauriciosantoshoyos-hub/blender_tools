"""Camera shots and moves, framed around a subject of any size."""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Shot:
    """How a subject is framed.

    `covers` is how much of the subject's height fills the picture, `aim` how
    far up it the camera looks. `around` is degrees from the front toward its
    left, `up` degrees above level. `blur` is the f-stop, or 0 for all sharp.
    """

    label: str
    covers: float
    aim: float
    around: float
    up: float
    lens: float
    tilt: float = 0.0
    blur: float = 0.0


SHOTS: Mapping[str, Shot] = {
    "close_up": Shot("Close-up", 0.24, 0.92, 22, 2, 85, blur=2.0),
    "portrait": Shot("Portrait", 0.45, 0.82, 28, 3, 85, blur=2.8),
    "medium": Shot("Medium", 0.66, 0.70, 20, 3, 50, blur=4.0),
    "full": Shot("Full body", 1.18, 0.5, 18, 5, 50),
    "wide": Shot("Wide", 2.6, 0.55, 30, 9, 28),
    "hero": Shot("Hero low", 1.25, 0.52, 24, -14, 28),
    "high": Shot("High angle", 1.35, 0.5, 32, 38, 40),
    "top": Shot("Top down", 1.6, 0.5, 0, 84, 50),
    "profile": Shot("Profile", 1.18, 0.5, 90, 3, 65),
    "back": Shot("From behind", 1.3, 0.62, 158, 10, 40),
    "dutch": Shot("Dutch tilt", 0.9, 0.66, 26, -5, 32, tilt=14.0),
    "macro": Shot("Macro", 0.10, 0.9, 30, 8, 100, blur=2.8),
}


@dataclass(frozen=True, slots=True)
class Move:
    """A camera move. Each pair is a value at the start and at the end.

    `around` and `up` are added to the shot's angles, `distance` multiplies its
    distance, and `lift` is in subject heights. `lens` multiplies the lens.
    """

    label: str
    around: tuple[float, float] = (0.0, 0.0)
    up: tuple[float, float] = (0.0, 0.0)
    distance: tuple[float, float] = (1.0, 1.0)
    lift: tuple[float, float] = (0.0, 0.0)
    slide: tuple[float, float] = (0.0, 0.0)
    keep_size: bool = False
    shake: float = 0.0
    even: bool = False


MOVES: Mapping[str, Move] = {
    "still": Move("Still"),
    "push_in": Move("Push in", distance=(1.45, 1.0)),
    "pull_out": Move("Pull out", distance=(1.0, 1.7)),
    "orbit": Move("Orbit", around=(-35.0, 35.0)),
    "turntable": Move("Turntable", around=(0.0, 360.0), even=True),
    "truck": Move("Slide", slide=(-0.45, 0.45)),
    "crane": Move("Crane up", up=(-6.0, 24.0), lift=(-0.25, 0.15)),
    "vertigo": Move("Vertigo", distance=(1.0, 2.6), keep_size=True),
    "handheld": Move("Handheld", distance=(1.05, 1.0), shake=1.0),
    "drone": Move("Drone", around=(-60.0, 40.0), up=(28.0, 10.0), distance=(3.0, 1.2)),
}


@dataclass(frozen=True, slots=True)
class CameraRig:
    """What gets saved for a camera: its shot, its move, and how long it runs."""

    shot: Shot
    move: Move
    frames: int


@dataclass(frozen=True, slots=True)
class CameraKey:
    """The camera at one moment. Angles are in radians, lengths in meters."""

    frame: int
    around: float
    up: float
    distance: float
    lift: float
    slide: float
    lens: float


def fit_distance(height: float, lens: float, sensor_height: float) -> float:
    """Return how far back a camera must be to see a given height.

    Args:
        height: What should fit from top to bottom, in meters.
        lens: Focal length in millimeters.
        sensor_height: The part of the sensor used top to bottom, in millimeters.
    """
    return height * lens / sensor_height


def sensor_used(sensor: float, width: int, height: int) -> float:
    """Return how much of the sensor is used from top to bottom.

    Args:
        sensor: Sensor size in millimeters, along the picture's longer side.
        width: Picture width in pixels.
        height: Picture height in pixels.
    """
    return sensor * height / max(width, height)


def camera_keys(rig: CameraRig, size: float, width: float, sensor_height: float, aspect: float) -> tuple[CameraKey, CameraKey]:
    """Return the camera at the start and the end of its move.

    Args:
        rig: The shot and the move.
        size: The subject's height in meters.
        width: The subject's widest side in meters, so wide things fit too.
        sensor_height: The part of the sensor used top to bottom.
        aspect: Picture width divided by its height.
    """
    shot, move = rig.shot, rig.move
    seen = max(size * shot.covers, width * min(shot.covers, 1.2) / aspect)
    base = fit_distance(seen, shot.lens, sensor_height)

    def key(index: int, frame: int) -> CameraKey:
        distance = base * move.distance[index]
        return CameraKey(
            frame, math.radians(shot.around + move.around[index]), math.radians(shot.up + move.up[index]),
            distance, move.lift[index] * size, move.slide[index] * seen * aspect,
            shot.lens * (move.distance[index] / move.distance[0] if move.keep_size else 1.0),
        )

    return key(0, 1), key(1, max(rig.frames, 2))
