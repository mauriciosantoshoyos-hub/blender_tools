"""A library of mouth shapes: what each looks like, which sounds it's for, and when a voice needs it."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from enum import StrEnum
from functools import reduce

from .curves import Sample
from .lips import CORNER, LOW, TONGUE, TOP
from .names import LEFT, RIGHT
from .result import Err, Ok, Problem, Result
from .vectors import Vec3, add
from .voice import SILENCE, Phone

# Sounds


class Made(StrEnum):
    """What makes a sound. It decides what matters most when there's no time to show everything."""

    VOICE = "voice"
    LIPS = "lips"
    TONGUE = "tongue"


@dataclass(frozen=True, slots=True)
class SpokenSound:
    """One sound of speech.

    `letters` and `word` tell a person which one it is. `strength` is how
    much of its mouth shape it usually gets.
    """

    letters: str
    word: str
    made: Made
    strength: float = 1.0


SOUNDS: Mapping[str, SpokenSound] = {
    "AA": SpokenSound("ah", "father", Made.VOICE), "AE": SpokenSound("a", "cat", Made.VOICE), "AH": SpokenSound("uh", "cup", Made.VOICE, 0.62),
    "HH": SpokenSound("h", "hat", Made.VOICE, 0.4), "IY": SpokenSound("ee", "see", Made.VOICE), "IH": SpokenSound("i", "sit", Made.VOICE, 0.75),
    "EH": SpokenSound("e", "bed", Made.VOICE), "EY": SpokenSound("ay", "day", Made.VOICE), "Y": SpokenSound("y", "yes", Made.VOICE, 0.8),
    "OW": SpokenSound("oh", "go", Made.VOICE), "AO": SpokenSound("aw", "saw", Made.VOICE), "UW": SpokenSound("oo", "you", Made.VOICE),
    "UH": SpokenSound("oo", "book", Made.VOICE, 0.7), "W": SpokenSound("w", "we", Made.VOICE), "R": SpokenSound("r", "red", Made.VOICE, 0.55),
    "ER": SpokenSound("er", "bird", Made.VOICE, 0.55), "SH": SpokenSound("sh", "she", Made.TONGUE, 0.5), "CH": SpokenSound("ch", "chair", Made.TONGUE, 0.5),
    "JH": SpokenSound("j", "jam", Made.TONGUE, 0.5), "ZH": SpokenSound("zh", "vision", Made.TONGUE, 0.5), "M": SpokenSound("m", "mum", Made.LIPS),
    "B": SpokenSound("b", "boy", Made.LIPS), "P": SpokenSound("p", "pop", Made.LIPS), "F": SpokenSound("f", "five", Made.LIPS), "V": SpokenSound("v", "very", Made.LIPS),
    "L": SpokenSound("l", "love", Made.VOICE), "TH": SpokenSound("th", "think", Made.TONGUE, 0.55), "DH": SpokenSound("th", "this", Made.TONGUE, 0.55),
    "S": SpokenSound("s", "sun", Made.TONGUE), "Z": SpokenSound("z", "zoo", Made.TONGUE), "T": SpokenSound("t", "top", Made.TONGUE, 0.8),
    "D": SpokenSound("d", "dog", Made.TONGUE, 0.8), "N": SpokenSound("n", "no", Made.TONGUE, 0.8), "K": SpokenSound("k", "key", Made.TONGUE, 0.65),
    "G": SpokenSound("g", "give", Made.TONGUE, 0.65), "NG": SpokenSound("ng", "sing", Made.TONGUE, 0.65),
}
# Sounds that slide from one into another, each with its share of the time.
GLIDES: Mapping[str, tuple[tuple[str, float], ...]] = {
    "AY": (("AA", 0.6), ("IY", 0.4)), "AW": (("AA", 0.6), ("UW", 0.4)), "OY": (("AO", 0.6), ("IY", 0.4)), "OW": (("OW", 0.6), ("UW", 0.4)), "EY": (("EY", 0.6), ("IY", 0.4)),
}

# Shapes


@dataclass(frozen=True, slots=True)
class MouthShape:
    """One mouth shape, and the sounds it's for.

    Distances are next to half the width of the mouth at rest. `drop` lowers
    the jaw, `up` lifts the upper lip, `down` lowers the lower lip further
    than the jaw does, `wide` pulls the corners out, `lift` raises them,
    `push` brings the lips forward, `tuck` pulls the lower lip back under the
    teeth and `tongue` raises the tongue. `nudges` moves single lips further:
    to the character's left, up and forward.
    """

    name: str
    sounds: tuple[str, ...] = ()
    drop: float = 0.0
    up: float = 0.0
    down: float = 0.0
    wide: float = 0.0
    lift: float = 0.0
    push: float = 0.0
    tuck: float = 0.0
    tongue: float = 0.0
    nudges: Mapping[str, Vec3] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class MouthLibrary:
    """A set of mouth shapes. Each sound belongs to one shape at most; a sound without one leaves the mouth at rest."""

    shapes: tuple[MouthShape, ...]

    @property
    def names(self) -> tuple[str, ...]:
        """The shapes' names, in order."""
        return tuple(shape.name for shape in self.shapes)

    def find(self, name: str) -> MouthShape | None:
        """Return a shape by name."""
        return next((shape for shape in self.shapes if shape.name == name), None)


USUAL = MouthLibrary((
    MouthShape("Ah", ("AA", "AE", "AH", "HH"), drop=1.45, up=0.16, down=0.05),
    MouthShape("Ee", ("IY", "IH", "EH", "EY", "Y"), drop=0.32, up=0.17, down=0.16, wide=0.27, lift=0.10),
    MouthShape("Oh", ("OW", "AO"), drop=0.95, up=0.12, wide=-0.36, push=0.20),
    MouthShape("Oo", ("UW", "W", "UH", "R", "ER", "SH", "CH", "JH", "ZH"), drop=0.30, up=0.06, down=0.05, wide=-0.55, push=0.42),
    MouthShape("M", ("M", "B", "P"), up=-0.05, down=-0.06, wide=-0.04),
    MouthShape("F", ("F", "V"), drop=0.12, up=0.24, down=-0.16, tuck=0.16),
    MouthShape("L", ("L", "TH", "DH"), drop=0.72, up=0.14, tongue=0.55),
    MouthShape("S", ("S", "Z", "T", "D", "N", "K", "G", "NG"), drop=0.14, up=0.18, down=0.19, wide=0.12),
))
"""The eight shapes animators usually start with."""
REST = ""


@dataclass(frozen=True, slots=True)
class Control:
    """One thing about a shape that can be changed, with the lowest and highest value worth having."""

    label: str
    tip: str
    low: float
    high: float


CONTROLS: Mapping[str, Control] = {
    "drop": Control("Open jaw", "How far the jaw drops", 0.0, 2.5),
    "wide": Control("Wide or round", "Pulls the corners out, or in for a round mouth", -0.8, 0.8),
    "up": Control("Upper lip up", "Lifts the upper lip, which shows the teeth", -0.3, 1.0),
    "down": Control("Lower lip down", "Lowers the lower lip on its own, without the jaw", -0.5, 1.0),
    "lift": Control("Corners up", "Raises the corners, or lowers them", -0.6, 0.8),
    "push": Control("Lips forward", "Pushes the lips out, as in a kiss", -0.3, 1.0),
    "tuck": Control("Lip under teeth", "Pulls the lower lip in, as for F", 0.0, 0.6),
    "tongue": Control("Tongue up", "Raises the tongue behind the teeth, as for L", 0.0, 1.0),
}


def lip_moves(shape: MouthShape) -> dict[str, Vec3]:
    """Return how far a shape moves each lip, and the tongue: to the character's left, up and forward."""
    moves: dict[str, Vec3] = {
        TOP: (0.0, shape.up, shape.push), LOW: (0.0, -shape.down, shape.push - shape.tuck),
        CORNER + LEFT: (shape.wide, shape.lift, shape.push * 0.35), CORNER + RIGHT: (-shape.wide, shape.lift, shape.push * 0.35),
        TONGUE: (0.0, shape.tongue, 0.0),
    }
    return {name: add(move, shape.nudges.get(name, (0.0, 0.0, 0.0))) for name, move in moves.items()}


def words_for(shape: MouthShape, most: int = 3) -> str:
    """Return example words that need a shape, such as "go, saw"."""
    return ", ".join(SOUNDS[sound].word for sound in shape.sounds[:most] if sound in SOUNDS) or "no sound yet"


def check_library(library: MouthLibrary) -> Result[MouthLibrary]:
    """Return a library that's safe to use: known sounds, each used once, and names that can be sliders."""
    if not library.shapes:
        return Err(Problem.INVALID_INPUT, "A set of mouth shapes needs at least one shape")
    if len(library.shapes) > 24:
        return Err(Problem.INVALID_INPUT, "A face can have up to 24 mouth shapes")
    if len({name.lower() for name in library.names}) < len(library.shapes):
        return Err(Problem.INVALID_INPUT, "Two mouth shapes have the same name")
    wrong = [name for name in library.names if not name or clean_name(name) != name]
    if wrong:
        return Err(Problem.INVALID_INPUT, f"{wrong[0]!r} can't be a mouth shape's name")
    seen: list[str] = [sound for shape in library.shapes for sound in shape.sounds]
    strange = [sound for sound in seen if sound not in SOUNDS]
    if strange:
        return Err(Problem.INVALID_INPUT, f"{strange[0]} isn't a sound. Sounds are: {', '.join(SOUNDS)}")
    taken = next((sound for sound in seen if seen.count(sound) > 1), None)
    if taken:
        return Err(Problem.INVALID_INPUT, f"Two shapes are for {SOUNDS[taken].letters} as in {SOUNDS[taken].word}")
    return Ok(library)


def clean_name(name: str) -> str:
    """Return a name without anything that would break a slider."""
    return re.sub(r'["\\\[\]\n]', "", name).strip()[:40]


def _with_shape(library: MouthLibrary, name: str, new: MouthShape) -> MouthLibrary:
    return MouthLibrary(tuple(new if shape.name == name else shape for shape in library.shapes))


def _missing(name: str) -> Err:
    return Err(Problem.NOT_FOUND, f"There's no mouth shape called {name}" if name else "Pick a mouth shape first")


def change_shape(library: MouthLibrary, name: str, **changes: float) -> Result[MouthLibrary]:
    """Return the library with some of a shape's controls changed."""
    shape = library.find(name)
    return Ok(_with_shape(library, name, replace(shape, **changes))) if shape else _missing(name)  # type: ignore[arg-type]  # every control is a number


def rename_shape(library: MouthLibrary, name: str, new: str) -> Result[MouthLibrary]:
    """Return the library with a shape under another name."""
    shape = library.find(name)
    return check_library(_with_shape(library, name, replace(shape, name=clean_name(new) or name))) if shape else _missing(name)


def add_shape(library: MouthLibrary, name: str, like: str = "") -> Result[MouthLibrary]:
    """Return the library with a new shape at the end. It has no sounds yet.

    Args:
        library: The library.
        name: What to call it. A number is added when that's taken.
        like: The shape to start from; the mouth at rest when left out.
    """
    base, taken = clean_name(name) or "New", {n.lower() for n in library.names}
    free = next(n for n in (base, *(f"{base} {i}" for i in range(2, len(taken) + 3))) if n.lower() not in taken)
    start = library.find(like) or MouthShape(free)
    return check_library(MouthLibrary((*library.shapes, replace(start, name=free, sounds=()))))


def drop_shape(library: MouthLibrary, name: str) -> Result[MouthLibrary]:
    """Return the library without a shape. Its sounds leave the mouth at rest until another shape gets them."""
    if library.find(name) is None:
        return _missing(name)
    return check_library(MouthLibrary(tuple(shape for shape in library.shapes if shape.name != name)))


def give_sound(library: MouthLibrary, sound: str, name: str) -> Result[MouthLibrary]:
    """Return the library with a sound belonging to a shape, taken from the one that had it.

    Args:
        library: The library.
        sound: A key of `SOUNDS`.
        name: The shape, or nothing to leave the mouth at rest for this sound.
    """
    if sound not in SOUNDS:
        return Err(Problem.NOT_FOUND, f"There's no sound called {sound}")
    if name and library.find(name) is None:
        return _missing(name)
    without = [replace(shape, sounds=tuple(s for s in shape.sounds if s != sound)) for shape in library.shapes]
    return Ok(MouthLibrary(tuple(replace(shape, sounds=(*shape.sounds, sound)) if shape.name == name else shape for shape in without)))


# From sounds to shapes

# Which sound wins a frame that two of them share. A missed M or F is what people notice first.
_WEIGHT: Mapping[Made, float] = {Made.LIPS: 4.0, Made.VOICE: 1.2, Made.TONGUE: 0.7}
_LEAD = 0.04
_EASE = 0.04


@dataclass(frozen=True, slots=True)
class Beat:
    """A mouth shape held from its first frame up to, and not including, its last. An empty shape is the mouth at rest.

    `firm` is for sounds made with the lips, which have to be exactly on time.
    """

    shape: str
    amount: float
    first: int
    last: int
    firm: bool = False


@dataclass(frozen=True, slots=True)
class Hold:
    """How far each shape is on, at one frame. Shapes that aren't named are off."""

    frame: int
    shapes: Mapping[str, float]


def find_beats(phones: Sequence[Phone], library: MouthLibrary, fps: float, strength: float = 1.0) -> tuple[Beat, ...]:
    """Decide which mouth shape each frame shows.

    The mouth gets into place just before its sound, as it does in life.

    Args:
        phones: The sounds that were heard, in order.
        library: The shapes, and which sounds they're for.
        fps: Frames a second.
        strength: 1 for normal speech, less to mumble and more to overdo it.

    Returns:
        The shapes from frame 0 on, each next to the one before.
    """
    shapes = {sound: shape.name for shape in library.shapes for sound in shape.sounds}
    parts = [part for phone in phones for part in _split(phone, shapes, fps, strength)]
    if not parts:
        return ()
    frames = [_strongest(parts, frame) for frame in range(max(1, round(parts[-1].end)))]
    none: tuple[Beat, ...] = ()
    shortest = max(1, round(0.07 * fps))
    return reduce(lambda done, beat: _absorb(done, beat, shortest), reduce(_extend, enumerate(frames), none), none)


@dataclass(frozen=True, slots=True)
class _Part:
    """A sound's claim on some time, in frames."""

    shape: str
    amount: float
    start: float
    end: float
    weight: float
    firm: bool


def _split(phone: Phone, shapes: Mapping[str, str], fps: float, strength: float) -> tuple[_Part, ...]:
    found: list[_Part] = []
    at = phone.start
    for name, share in GLIDES.get(phone.name, ((phone.name, 1.0),)):
        end = at + (phone.end - phone.start) * share
        sound, shape = SOUNDS.get(name), shapes.get(name, REST)
        first, last = (at - _LEAD) * fps, (end - _LEAD) * fps
        if sound is None or phone.name == SILENCE or not shape:
            found.append(_Part(REST, 0.0, first, last, 0.8, False))
        else:
            # Quiet talking opens the mouth less, but an M is always fully closed.
            force = 0.6 + 0.4 * min(1.0, phone.loud * 1.25) if sound.made is Made.VOICE else 1.0
            found.append(_Part(shape, sound.strength * force * strength, first, last, _WEIGHT[sound.made], sound.made is Made.LIPS))
        at = end
    return tuple(found)


def _strongest(parts: Sequence[_Part], frame: int) -> _Part:
    best = max(parts, key=lambda part: _shared(part, frame) * part.weight)
    return best if _shared(best, frame) > 0.0 else _Part(REST, 0.0, frame, frame + 1, 0.0, False)


def _shared(part: _Part, frame: int) -> float:
    return max(0.0, min(part.end, frame + 0.5) - max(part.start, frame - 0.5))


def _extend(done: tuple[Beat, ...], item: tuple[int, _Part]) -> tuple[Beat, ...]:
    frame, part = item
    if done and done[-1].shape == part.shape:
        return (*done[:-1], replace(done[-1], amount=max(part.amount, done[-1].amount), last=frame + 1, firm=done[-1].firm or part.firm))
    return (*done, Beat(part.shape, part.amount, frame, frame + 1, part.firm))


def _absorb(done: tuple[Beat, ...], beat: Beat, shortest: int) -> tuple[Beat, ...]:
    """Add a beat, unless it's too short to see. Then the shape before it lasts longer, so the mouth never chatters."""
    if not done:
        return (beat,)
    before = done[-1]
    if before.shape == beat.shape:
        return (*done[:-1], replace(before, amount=max(before.amount, beat.amount), last=beat.last, firm=before.firm or beat.firm))
    if beat.last - beat.first < shortest and not beat.firm:
        return (*done[:-1], replace(before, last=beat.last))
    return (*done, beat)


def find_holds(beats: Sequence[Beat], fps: float, first: int = 0) -> tuple[Hold, ...]:
    """Turn shapes into the frames to set keys on. Between two of them the mouth moves.

    Args:
        beats: The shapes, in order.
        fps: Frames a second.
        first: The frame the recording starts on.
    """
    ease = max(1, round(_EASE * fps))
    found: list[Hold] = []
    for beat in beats:
        # Lips that touch stay put from the first frame to the last. Everything else gives some time to the move.
        room = 0 if beat.firm else min(ease, (beat.last - beat.first - 1) // 2)
        on = {beat.shape: beat.amount} if beat.shape else {}
        found += [Hold(first + frame, on) for frame in sorted({beat.first + room, beat.last - 1 - room})]
    return tuple(found)


def tracks(holds: Sequence[Hold], recipe: Mapping[str, Mapping[str, float]]) -> dict[str, tuple[Sample, ...]]:
    """Return the keys for everything that shapes a mouth.

    Args:
        holds: What the mouth should do.
        recipe: What to turn on for each shape, and how far: sliders of a
            rig, or shape keys of a mesh.

    Returns:
        For each slider or shape key, its frames and values. Keys that would
        change nothing are left out.
    """
    names = tuple(dict.fromkeys(name for parts in recipe.values() for name in parts))
    return {name: _needed(tuple((float(h.frame), sum(amount * recipe.get(shape, {}).get(name, 0.0) for shape, amount in h.shapes.items())) for h in holds)) for name in names}


def _needed(samples: tuple[Sample, ...]) -> tuple[Sample, ...]:
    return tuple(
        s for i, s in enumerate(samples)
        if i in (0, len(samples) - 1) or abs(samples[i - 1][1] - s[1]) > 1e-6 or abs(samples[i + 1][1] - s[1]) > 1e-6
    )


_FAMILIES: tuple[Mapping[str, Mapping[str, float]], ...] = (
    {shape.name: {shape.name.lower(): 1.0} for shape in USUAL.shapes},
    {"Ah": {"aa": 1.0}, "Ee": {"e": 0.7, "ih": 0.3}, "Oh": {"oh": 1.0}, "Oo": {"ou": 1.0}, "M": {"pp": 1.0}, "F": {"ff": 1.0}, "L": {"nn": 0.6, "th": 0.4}, "S": {"ss": 1.0}},
    {"Ah": {"aa": 1.0}, "Ee": {"ee": 0.7, "ih": 0.3}, "Oh": {"oh": 1.0}, "Oo": {"ou": 1.0}, "L": {"aa": 0.35}, "S": {"ih": 0.35}},
    {"Ah": {"ai": 1.0}, "Ee": {"e": 1.0}, "Oh": {"o": 1.0}, "Oo": {"u": 1.0}, "M": {"mbp": 1.0}, "F": {"fv": 1.0}, "L": {"l": 1.0}, "S": {"etc": 1.0}},
    {"Ah": {"a": 1.0}, "Ee": {"i": 0.7, "e": 0.3}, "Oh": {"o": 1.0}, "Oo": {"u": 1.0}, "L": {"a": 0.35}, "S": {"i": 0.35}},
    {"Ah": {"あ": 1.0}, "Ee": {"い": 0.7, "え": 0.3}, "Oh": {"お": 1.0}, "Oo": {"う": 1.0}, "L": {"あ": 0.35}, "S": {"い": 0.35}},
    {
        "Ah": {"jawopen": 0.65}, "Ee": {"jawopen": 0.15, "mouthsmileleft": 0.4, "mouthsmileright": 0.4, "mouthstretchleft": 0.3, "mouthstretchright": 0.3},
        "Oh": {"jawopen": 0.4, "mouthfunnel": 0.7}, "Oo": {"jawopen": 0.1, "mouthpucker": 0.85}, "M": {"mouthpressleft": 0.5, "mouthpressright": 0.5},
        "F": {"mouthrolllower": 0.6, "mouthupperupleft": 0.35, "mouthupperupright": 0.35}, "L": {"jawopen": 0.3, "mouthupperupleft": 0.15, "mouthupperupright": 0.15},
        "S": {"jawopen": 0.07, "mouthstretchleft": 0.35, "mouthstretchright": 0.35, "mouthlowerdownleft": 0.3, "mouthlowerdownright": 0.3},
    },
)
_PREFIX = re.compile(r"^(.*\.)?(viseme_|vrc_v_|v_|fcl_mth_|mth_|mouth_(?=.{1,3}$)|phoneme_)?")


def match_keys(names: Sequence[str]) -> dict[str, dict[str, float]] | None:
    """Work out how a mesh's own shape keys make mouth shapes.

    It knows the usual sets: these tools' own names, the ones used for game
    avatars and face tracking, the animator's A E O U, and the Japanese ones.

    Args:
        names: The mesh's shape keys.

    Returns:
        What to turn on for each mouth shape, or None when they aren't for talking.
    """
    known = {_PREFIX.sub("", name.lower()).replace("_", ""): name for name in reversed(names)}
    for family in _FAMILIES:
        # Without these three there is no telling one vowel from another.
        if all(any(key in known for key in family[shape]) for shape in ("Ah", "Oh", "Oo")):
            return {shape: found for shape, parts in family.items() if (found := {known[key]: amount for key, amount in parts.items() if key in known})}
    return None


def recipe_for(library: MouthLibrary, keys: Sequence[str] | None) -> dict[str, dict[str, float]]:
    """Return what to turn on for each shape in a library.

    Args:
        library: The shapes.
        keys: A mesh's shape keys, or None for a rig, which has a slider for each shape.
    """
    if keys is None:
        return {name: {name: 1.0} for name in library.names}
    known = match_keys(keys) or {}
    # A shape key with the shape's own name wins, so any mesh can have shapes of its own.
    return {name: {name: 1.0} if name in keys else known.get(name, {}) for name in library.names}
