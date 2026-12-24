"""Animation curves as plain keys: clean up, retime, tangents and in-betweens."""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from itertools import pairwise
from statistics import median

type Sample = tuple[float, float]


@dataclass(frozen=True, slots=True)
class Key:
    """One keyframe. Slopes are in value per frame on each side of it."""

    frame: float
    value: float
    slope_in: float = 0.0
    slope_out: float = 0.0


@dataclass(frozen=True, slots=True)
class Tangent:
    """How a key joins its neighbours.

    `interpolation` and `handles` are Blender's own names. `flat` levels the
    handles off, so motion settles at the key.
    """

    label: str
    interpolation: str
    handles: str
    flat: bool = False
    easing: str = "AUTO"


TANGENTS: Mapping[str, Tangent] = {
    "auto": Tangent("Smooth", "BEZIER", "AUTO_CLAMPED"),
    "flat": Tangent("Flat", "BEZIER", "ALIGNED", flat=True),
    "spline": Tangent("Spline", "BEZIER", "AUTO"),
    "linear": Tangent("Linear", "LINEAR", "VECTOR"),
    "stepped": Tangent("Stepped", "CONSTANT", "AUTO_CLAMPED"),
    "ease_in": Tangent("Ease in", "CUBIC", "AUTO_CLAMPED", easing="EASE_IN"),
    "ease_out": Tangent("Ease out", "CUBIC", "AUTO_CLAMPED", easing="EASE_OUT"),
    "bounce": Tangent("Bounce", "BOUNCE", "AUTO_CLAMPED", easing="EASE_OUT"),
    "overshoot": Tangent("Overshoot", "BACK", "AUTO_CLAMPED", easing="EASE_OUT"),
}


def value_at(left: Key, right: Key, frame: float) -> float:
    """Return a curve's value between two keys."""
    span = right.frame - left.frame
    if span <= 0.0:
        return right.value
    t = (frame - left.frame) / span
    a, b = 1.0 - t, t
    return (
        a * a * (1.0 + 2.0 * b) * left.value
        + b * b * (1.0 + 2.0 * a) * right.value
        + a * a * b * span * left.slope_out
        - a * b * b * span * right.slope_in
    )


def simplify(samples: Sequence[Sample], tolerance: float) -> tuple[Key, ...]:
    """Return the fewest keys that keep a curve's shape.

    Args:
        samples: The curve's value on each frame, in order.
        tolerance: The furthest the new curve may stray, in the curve's units.

    Returns:
        Keys with slopes. A curve that never moves becomes a single key.
    """
    if not samples:
        return ()
    values = [value for _, value in samples]
    if max(values) - min(values) <= tolerance:
        return (Key(samples[0][0], values[0]),)
    slopes = _slopes(samples)
    keys = [Key(f, v, s, s) for (f, v), s in zip(samples, slopes, strict=True)]
    kept: set[int] = {0, len(keys) - 1}
    waiting = [(0, len(keys) - 1)]
    while waiting:
        low, high = waiting.pop()
        gaps = [(abs(value_at(keys[low], keys[high], k.frame) - k.value), i) for i, k in enumerate(keys[low + 1 : high], low + 1)]
        worst, index = max(gaps, default=(0.0, 0))
        if worst > tolerance:
            kept.add(index)
            waiting += [(low, index), (index, high)]
    return tuple(keys[i] for i in sorted(kept))


def _slopes(samples: Sequence[Sample]) -> list[float]:
    def slope(index: int) -> float:
        before, after = samples[max(index - 1, 0)], samples[min(index + 1, len(samples) - 1)]
        rise = (samples[index][1] - before[1]) * (after[1] - samples[index][1])
        if 0 < index < len(samples) - 1 and rise <= 0.0:
            return 0.0  # A peak or a dip; anything else would overshoot it.
        return (after[1] - before[1]) / max(after[0] - before[0], 1e-9)

    return [slope(i) for i in range(len(samples))]


def smooth(samples: Sequence[Sample], strength: float) -> tuple[Sample, ...]:
    """Return the curve with its jitter ironed out. The first and last values stay.

    Args:
        samples: The curve's value on each frame.
        strength: How many frames either side to average over.
    """
    if strength <= 0.0 or len(samples) < 3:
        return tuple(samples)
    reach = max(1, math.ceil(strength * 2.0))
    weights = [math.exp(-0.5 * (i / strength) ** 2) for i in range(-reach, reach + 1)]
    last = len(samples) - 1

    def value(index: int) -> float:
        if index in (0, last):
            return samples[index][1]
        # Closer to an end the window shrinks, so the ends aren't dragged inward.
        near = min(index, last - index, reach)
        shares = weights[reach - near : reach + near + 1]
        window = samples[index - near : index + near + 1]
        return sum(w * v for w, (_, v) in zip(shares, window, strict=True)) / sum(shares)

    return tuple((frame, value(i)) for i, (frame, _) in enumerate(samples))


def remove_spikes(samples: Sequence[Sample], tolerance: float) -> tuple[Sample, ...]:
    """Replace single-frame pops, like motion capture glitches, with their surroundings.

    Args:
        samples: The curve's value on each frame.
        tolerance: How far a value may sit from its neighbours before it's a glitch.
    """

    def fixed(index: int) -> float:
        value = samples[index][1]
        if index in (0, len(samples) - 1):
            return value
        window = [v for _, v in samples[max(index - 2, 0) : index + 3]]
        middle = median(window)
        before, after = samples[index - 1][1], samples[index + 1][1]
        pops = (value - before) * (after - value) < 0.0
        return (before + after) / 2.0 if pops and abs(value - middle) > tolerance else value

    return tuple((frame, fixed(i)) for i, (frame, _) in enumerate(samples))


def unwrap_turns(values: Sequence[float]) -> tuple[float, ...]:
    """Return angles in radians without sudden jumps of a full turn."""
    result: list[float] = []
    for value in values:
        last = result[-1] if result else value
        result.append(value - math.tau * round((value - last) / math.tau))
    return tuple(result)


def redundant(keys: Sequence[Sample], tolerance: float) -> tuple[int, ...]:
    """Return which keys do nothing: the middle ones of a flat run.

    Args:
        keys: Frame and value of each key.
        tolerance: Values this close count as the same.
    """
    return tuple(
        i for i in range(1, len(keys) - 1)
        if abs(keys[i][1] - keys[i - 1][1]) <= tolerance and abs(keys[i][1] - keys[i + 1][1]) <= tolerance
    )


def retime(frame: float, pivot: float, factor: float, shift: float = 0.0) -> float:
    """Return where a key lands when time is stretched around a frame.

    Args:
        frame: The key's frame.
        pivot: The frame that stays put.
        factor: 2 makes the motion take twice as long.
        shift: Frames to move everything by afterward.
    """
    return pivot + (frame - pivot) * factor + shift


def on_frames(keys: Sequence[Sample]) -> tuple[Sample, ...]:
    """Move keys onto whole frames. If two land together, the later one wins."""
    landed = {float(round(frame)): value for frame, value in keys}
    return tuple(sorted(landed.items()))


def hold(samples: Sequence[Sample], step: int) -> tuple[Sample, ...]:
    """Return only every step-th sample, for animating on twos or threes."""
    return tuple(samples[:: max(step, 1)])


def between(before: float, after: float, amount: float) -> float:
    """Return an in-between value. Below 0 or above 1 goes past the keys."""
    return before + (after - before) * amount


def close_loop(samples: Sequence[Sample], blend: int) -> tuple[Sample, ...]:
    """Bend the end of a curve so it meets its own start.

    Args:
        samples: The curve's value on each frame.
        blend: How many frames at the end may change.
    """
    if len(samples) < 3:
        return tuple(samples)
    gap = samples[0][1] - samples[-1][1]
    count = min(max(blend, 1), len(samples) - 1)
    start = len(samples) - 1 - count

    def share(index: int) -> float:
        t = max(0.0, (index - start) / count)
        return t * t * (3.0 - 2.0 * t)

    return tuple((frame, value + gap * share(i)) for i, (frame, value) in enumerate(samples))


def count_problems(channels: Sequence[Sequence[Sample]], angles: Sequence[bool]) -> Mapping[str, int]:
    """Count what a curve cleanup would fix.

    Args:
        channels: The keys of every curve.
        angles: Whether each curve is a rotation in radians.
    """
    still = sum(1 for keys in channels if len(keys) > 1 and max(v for _, v in keys) - min(v for _, v in keys) < 1e-6)
    extra = sum(len(redundant(keys, 1e-6)) for keys in channels)
    off = sum(1 for keys in channels for frame, _ in keys if abs(frame - round(frame)) > 1e-3)
    flips = sum(
        1 for keys, angle in zip(channels, angles, strict=True) if angle
        for a, b in pairwise(keys) if abs(b[1] - a[1]) > math.pi * 1.5
    )
    return {"still": still, "extra": extra, "off_frame": off, "flips": flips}


def shifted(key: Key, by: float) -> Key:
    """Return a key moved in time."""
    return replace(key, frame=key.frame + by)


type Sampler = Callable[[float], float]
