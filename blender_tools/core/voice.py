"""Hear which speech sounds a recording has, and when.

The listening works the way speech recognizers do: the sound is measured a
hundred times a second, each measurement is compared with a model of how
every speech sound usually measures, and the most likely run of sounds wins.
"""

from __future__ import annotations

import math
import struct
from dataclasses import dataclass
from functools import reduce

import numpy as np
from numpy.typing import NDArray

from .result import Err, Ok, Problem, Result

type Floats = NDArray[np.float32]

RATE = 16000
"""Samples a second the listening is done at."""
STEP = 0.01
"""Seconds between measurements."""
SILENCE = "SIL"

_WINDOW, _HOP, _FFT = 410, 160, 512
_BANDS, _LOW, _HIGH, _CEPSTRA, _LIFTER = 25, 130.0, 6800.0, 13, 22.0


@dataclass(frozen=True, slots=True)
class Sound:
    """A recording, mixed down to one channel from -1 to 1."""

    samples: Floats
    rate: int

    @property
    def seconds(self) -> float:
        """How long it lasts."""
        return len(self.samples) / self.rate


@dataclass(frozen=True, slots=True)
class SpeechModel:
    """How every speech sound usually measures.

    `phones` names the sounds. Each has three moments: its start, middle and
    end. `means`, `spreads` and `shares` describe the measurements usual for
    each, `stay` and `leave` how long a moment lasts, and `follows` which
    sound tends to come after which. Everything but `means` and `spreads` is
    a natural logarithm.
    """

    phones: tuple[str, ...]
    means: Floats
    spreads: Floats
    shares: Floats
    stay: Floats
    leave: Floats
    follows: Floats


@dataclass(frozen=True, slots=True)
class Phone:
    """One speech sound, from `start` to `end` in seconds. `loud` is next to the loudest part of the recording."""

    name: str
    start: float
    end: float
    loud: float = 1.0


# Reading the file

_PLAIN, _FLOAT, _EXTENDED = 1, 3, 0xFFFE


def read_wav(data: bytes) -> Result[Sound]:
    """Read a WAV file.

    Args:
        data: Everything in the file. Whole numbers of 8 to 32 bits and
            decimal numbers of 32 or 64 bits are understood.
    """
    if len(data) < 12 or data[:4] not in (b"RIFF", b"RF64") or data[8:12] != b"WAVE":
        return Err(Problem.INVALID_INPUT, "This isn't a WAV file")
    chunks = _chunks(data)
    head, body = chunks.get(b"fmt "), chunks.get(b"data")
    if head is None or len(head) < 16 or body is None:
        return Err(Problem.INVALID_INPUT, "This WAV file is damaged")
    form, channels, rate, _, _, bits = struct.unpack_from("<HHIIHH", head)
    if form == _EXTENDED and len(head) >= 26:
        form = struct.unpack_from("<H", head, 24)[0]
    values = _values(body, form, bits)
    if values is None or not channels or not rate:
        return Err(Problem.INVALID_INPUT, "This WAV file is compressed. Save it as a plain (PCM) WAV first")
    whole = len(values) // channels * channels
    if whole == 0:
        return Err(Problem.INVALID_INPUT, "This WAV file is empty")
    mixed = values[:whole].reshape(-1, channels).mean(axis=1, dtype=np.float32)
    return Ok(Sound(np.nan_to_num(mixed), int(rate)))


def _chunks(data: bytes) -> dict[bytes, bytes]:
    """Return the first chunk of each kind. A cut-off last chunk keeps what there is."""
    found: dict[bytes, bytes] = {}
    at = 12
    while at + 8 <= len(data):
        name, size = data[at:at + 4], struct.unpack_from("<I", data, at + 4)[0]
        found.setdefault(name, data[at + 8:at + 8 + size])
        # Recorders that were interrupted leave the size at zero; the sound is still there.
        if name == b"data" and size == 0:
            return {**found, name: data[at + 8:]}
        at += 8 + size + size % 2
    return found


def _values(body: bytes, form: int, bits: int) -> Floats | None:
    kinds = {(_PLAIN, 16): "<i2", (_PLAIN, 32): "<i4", (_FLOAT, 32): "<f4", (_FLOAT, 64): "<f8"}
    usable = body[:len(body) // (bits // 8 or 1) * (bits // 8 or 1)]
    if (form, bits) in kinds:
        values = np.frombuffer(usable, kinds[form, bits]).astype(np.float32)
        return values if form == _FLOAT else values / np.float32(2 ** (bits - 1))
    if (form, bits) == (_PLAIN, 8):
        return (np.frombuffer(usable, np.uint8).astype(np.float32) - 128.0) / np.float32(128.0)
    if (form, bits) == (_PLAIN, 24):
        parts = np.frombuffer(usable, np.uint8).reshape(-1, 3).astype(np.int32)
        whole = (parts[:, 0] << 8 | parts[:, 1] << 16 | parts[:, 2] << 24) >> 8
        return whole.astype(np.float32) / np.float32(2**23)
    return None


def resample(sound: Sound, rate: int = RATE) -> Sound:
    """Return a sound at another rate, without the false tones of just skipping samples.

    Args:
        sound: The recording.
        rate: Samples a second to end up with.
    """
    if sound.rate == rate:
        return sound
    step = sound.rate / rate
    # When slowing down, everything the new rate can't hold has to be filtered out first.
    cut = min(1.0, 1.0 / step)
    reach = math.ceil(12.0 / cut)
    padded = np.pad(sound.samples, (reach, reach + 1))
    count = int(len(sound.samples) / step)
    pieces = [_between(padded, (np.arange(i, min(i + 65536, count)) * step).astype(np.float64), cut, reach) for i in range(0, count, 65536)]
    return Sound(np.concatenate(pieces) if pieces else np.zeros(0, np.float32), rate)


def _between(padded: Floats, places: NDArray[np.float64], cut: float, reach: int) -> Floats:
    first = np.floor(places).astype(np.int64)
    offsets = np.arange(-reach + 1, reach + 1)
    gaps = offsets[None, :] - (places - first)[:, None]
    weights = np.sinc(gaps * cut) * cut * (0.5 + 0.5 * np.cos(np.pi * np.clip(gaps / reach, -1.0, 1.0)))
    near = padded[first[:, None] + offsets[None, :] + reach]
    return np.asarray(np.einsum("ij,ij->i", near, weights.astype(np.float32)), np.float32)


# Measuring


def _mel(hertz: float) -> float:
    return 2595.0 * math.log10(1.0 + hertz / 700.0)


def _bands() -> Floats:
    """Return how much each frequency counts for each band. Bands follow the ear: narrow low down, wide high up."""
    edges = np.linspace(_mel(_LOW), _mel(_HIGH), _BANDS + 2)
    spacing = RATE / _FFT
    hertz = np.floor(700.0 * (10.0 ** (edges / 2595.0) - 1.0) / spacing + 0.5) * spacing
    low, middle, high = hertz[:-2, None], hertz[1:-1, None], hertz[2:, None]
    spots = np.arange(_FFT // 2 + 1)[None, :] * spacing
    shape = np.minimum((spots - low) / (middle - low), (high - spots) / (high - middle))
    return (np.maximum(shape, 0.0) * 2.0 / (high - low)).astype(np.float32)


def _power(samples: Floats) -> Floats:
    """Return how strong each band is at each step."""
    # The model learned from 16-bit recordings with the high tones lifted.
    loud = samples * np.float32(32768.0)
    lifted = np.append(loud[:1], loud[1:] - np.float32(0.97) * loud[:-1])
    count = max(1, 1 + (len(lifted) - _WINDOW) // _HOP)
    padded = np.pad(lifted, (0, max(0, _WINDOW + (count - 1) * _HOP - len(lifted))))
    frames = np.lib.stride_tricks.sliding_window_view(padded, _WINDOW)[::_HOP][:count]
    window = np.hamming(_WINDOW).astype(np.float32)
    bands = _bands()
    # In pieces, so an hour of sound doesn't need gigabytes.
    parts = [np.abs(np.fft.rfft(frames[i:i + 4096] * window, _FFT)) ** 2 @ bands.T for i in range(0, count, 4096)]
    return np.concatenate(parts).astype(np.float32)


def _envelope(value: Floats, floor: Floats) -> Floats:
    """Follow a value quickly down and slowly up, which finds the steady noise under it."""
    pull = np.where(value >= floor, np.float32(0.995), np.float32(0.5))
    return (pull * floor + (1.0 - pull) * value).astype(np.float32)


def _without_noise(power: Floats) -> Floats:
    """Turn down steady background noise, the same way it was done for the recordings the model learned from."""
    level, noise, floor, peak = power[0], power[0] / 20.0, power[0] / 20.0, np.zeros_like(power[0])
    gains = np.empty_like(power)
    for index, now in enumerate(power):
        level = np.float32(0.7) * level + np.float32(0.3) * now
        noise = _envelope(level, noise)
        signal = np.maximum(level - noise, 1.0)
        floor = _envelope(signal, floor)
        faded = peak * np.float32(0.85)
        masked = np.where(signal < np.float32(0.85) * faded, faded * np.float32(0.2), signal)
        peak = np.maximum(faded, signal)
        gains[index] = np.maximum(masked, floor) / np.maximum(level, 1e-10)
    clipped = np.pad(np.clip(gains, 1.0 / 20.0, 20.0), ((0, 0), (1, 0)))
    total = np.cumsum(clipped, axis=1)
    spots = np.arange(_BANDS)
    low, high = np.maximum(spots - 4, 0), np.minimum(spots + 4, _BANDS - 1) + 1
    return np.asarray(power * (total[:, high] - total[:, low]) / (high - low), np.float32)


def measure(samples: Floats) -> Floats:
    """Return 39 numbers for each step: the sound's shape, how it changes, and how that changes.

    Args:
        samples: The recording at `RATE`.
    """
    bands = np.log(_without_noise(_power(samples)) + np.float32(1e-4))
    order = np.arange(_CEPSTRA)
    waves = np.cos(np.pi / _BANDS * order[:, None] * (np.arange(_BANDS) + 0.5)[None, :]) * math.sqrt(2.0 / _BANDS)
    waves[0] = math.sqrt(1.0 / _BANDS)
    lift = 1.0 + _LIFTER / 2.0 * np.sin(order * np.pi / _LIFTER)
    shape = (bands @ waves.T * lift).astype(np.float32)
    centered = np.pad(shape - shape.mean(axis=0), ((3, 3), (0, 0)), mode="edge")
    change = centered[4:] - centered[:-4]
    return np.concatenate([centered[3:-3], change[1:-1], change[2:] - change[:-2]], axis=1).astype(np.float32)


def loudness(samples: Floats, count: int) -> Floats:
    """Return how loud each step is, from 0 to 1, next to the loudest parts.

    Args:
        samples: The recording at `RATE`.
        count: How many steps to return.
    """
    padded = np.pad(samples, (0, max(0, count * _HOP + _WINDOW - len(samples))))
    frames = np.lib.stride_tricks.sliding_window_view(padded, _WINDOW)[::_HOP][:count]
    level = np.sqrt(np.mean(np.square(frames), axis=1))
    top = float(np.percentile(level, 95)) if count else 0.0
    return np.clip(level / top, 0.0, 1.0).astype(np.float32) if top > 1e-5 else np.zeros(count, np.float32)


# Listening


def compare(measured: Floats, model: SpeechModel) -> Floats:
    """Return how well each step fits each moment of each sound, as logarithms.

    Args:
        measured: What `measure` returned.
        model: How each sound usually measures.
    """
    parts = [_compare(measured[i:i + 2048], model) for i in range(0, len(measured), 2048)]
    return np.concatenate(parts)


def _compare(measured: Floats, model: SpeechModel) -> Floats:
    sounds, kinds, spots, width = model.means.shape
    total = np.zeros((len(measured), sounds, 3), np.float32)
    for kind in range(kinds):
        part = measured[:, kind * width:(kind + 1) * width]
        mean, weight = model.means[:, kind].reshape(-1, width), 1.0 / model.spreads[:, kind].reshape(-1, width)
        base = -0.5 * np.sum(mean * mean * weight + np.log(2.0 * np.pi / weight), axis=1)
        fit = base + part @ (mean * weight).T - 0.5 * np.square(part) @ weight.T
        grouped = fit.reshape(-1, sounds, 1, spots) + model.shares[None, :, :, kind, :]
        best = grouped.max(axis=3, keepdims=True)
        total += best[..., 0] + np.log(np.exp(grouped - best).sum(axis=3))
    return total.reshape(len(measured), -1)


def most_likely(fits: Floats, model: SpeechModel, habit: float = 3.0, cost: float = 0.0) -> tuple[tuple[str, int, int], ...]:
    """Return the most likely run of sounds, each with its first step and the one after its last.

    Args:
        fits: What `compare` returned.
        model: How sounds usually follow each other.
        habit: How much the usual order of sounds counts next to what's heard.
        cost: How much more likely a new sound must be before it's believed.
    """
    sounds = len(model.phones)
    stay, leave = model.stay.reshape(-1), model.leave
    first = np.arange(sounds) * 3
    order = habit * model.follows - cost
    best = np.full(sounds * 3, -1e30, np.float32)
    best[first[model.phones.index(SILENCE)]] = 0.0
    came = np.empty(fits.shape, np.int32)
    states = np.arange(sounds * 3)
    for index, fit in enumerate(fits):
        moved = np.full_like(best, -1e30)
        moved[1:] = best[:-1] + leave.reshape(-1)[:-1]
        source = states - 1
        ending = best[first + 2] + leave[:, 2]
        entering = ending[:, None] + order
        winner = entering.argmax(axis=0)
        moved[first], source[first] = entering[winner, np.arange(sounds)], first[winner] + 2
        kept = best + stay
        came[index] = np.where(kept >= moved, states, source)
        best = np.maximum(kept, moved) + fit
    return _runs(_walk_back(came, int(best.argmax())), model.phones)


def hush(fits: Floats, loud: Floats, model: SpeechModel, level: float = 0.02, shortest: int = 12) -> Floats:
    """Return the fits with every long quiet stretch sure to be silence.

    Args:
        fits: What `compare` returned.
        loud: What `loudness` returned, one for each step.
        model: The same model.
        level: Anything quieter counts as quiet.
        shortest: Steps a stretch must last. Shorter ones are the closed lips of a P or B.
    """
    quiet = np.concatenate([[False], loud < level, [False]])
    edges = np.flatnonzero(quiet[1:] != quiet[:-1])
    first = model.phones.index(SILENCE) * 3
    sure = fits.copy()
    for start, end in zip(edges[::2], edges[1::2], strict=True):
        if end - start >= shortest:
            sure[start:end, first:first + 3] += 200.0
    return sure


def _walk_back(came: NDArray[np.int32], last: int) -> tuple[tuple[int, bool], ...]:
    """Return the state at each step, and whether it was entered just then."""
    path: list[tuple[int, bool]] = []
    state = last
    for index in range(len(came) - 1, -1, -1):
        before = int(came[index, state])
        path.append((state, before != state))
        state = before
    return tuple(reversed(path))


def _runs(path: tuple[tuple[int, bool], ...], phones: tuple[str, ...]) -> tuple[tuple[str, int, int], ...]:
    starts = [i for i, (state, fresh) in enumerate(path) if i == 0 or (fresh and state % 3 == 0)]
    return tuple((phones[path[a][0] // 3], a, b) for a, b in zip(starts, (*starts[1:], len(path)), strict=True))


def listen(sound: Sound, model: SpeechModel) -> Result[tuple[Phone, ...]]:
    """Return the speech sounds in a recording, in order.

    Args:
        sound: The recording, at any rate.
        model: How speech sounds usually measure.
    """
    samples = resample(sound).samples
    if len(samples) < _WINDOW:
        return Err(Problem.INVALID_INPUT, "This recording is too short to hear anything in")
    if float(np.abs(samples).max()) < 1e-4:
        return Err(Problem.INVALID_INPUT, "This recording is silent")
    measured = measure(samples)
    loud = loudness(samples, len(measured))
    runs = most_likely(hush(compare(measured, model), loud, model), model)
    heard = tuple(Phone(name.strip("+"), a * STEP, b * STEP, round(float(loud[a:b].max()), 4)) for name, a, b in runs)
    return Ok(reduce(_join_silence, heard, ()))


def _join_silence(done: tuple[Phone, ...], phone: Phone) -> tuple[Phone, ...]:
    """Add a sound, treating coughs and noises as silence and joining silences up."""
    now = Phone(SILENCE, phone.start, phone.end, phone.loud) if phone.name in ("NSN", "SPN", SILENCE) else phone
    if done and done[-1].name == SILENCE == now.name:
        return (*done[:-1], Phone(SILENCE, done[-1].start, now.end, max(done[-1].loud, now.loud)))
    return (*done, now)
