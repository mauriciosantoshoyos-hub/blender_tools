"""A library of facial expressions: what each looks like, and when to use it."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field, replace

from .mouth import Control, MouthShape, clean_name, lip_moves
from .names import LEFT, RIGHT
from .result import Err, Ok, Problem, Result
from .vectors import Vec3, add

BROW_IN, BROW_OUT, LID_TOP, LID_LOW = "brow_in", "brow_out", "lid_top", "lid_low"
EYE_CONTROLS = tuple(name + side for name in (BROW_IN, BROW_OUT, LID_TOP, LID_LOW) for side in (LEFT, RIGHT))
"""The controls around the eyes. They move in sizes of the eye; everything else moves in halves of the mouth."""
CLOSED = 1.28
"""How far down the upper eyelid goes to close the eye."""
MOST = 24
"""The most shapes a face can have. A slider's effect has to fit in one short sum."""


@dataclass(frozen=True, slots=True)
class Expression:
    """One facial expression.

    `use` says when it fits. `drop`, `up`, `down`, `wide`, `lift` and `push`
    are the same as for a mouth shape, next to half the width of the mouth.
    `inner` and `outer` raise the ends of the eyebrows and `knit` pulls them
    together, next to the size of the eye. `lids` closes the eyes from 0 to
    1, or opens them wider below 0, and `squint` raises the lower eyelids.
    `nudges` moves single controls further: to the character's left, up and
    forward. That's how a face gets lopsided.
    """

    name: str
    use: str = ""
    drop: float = 0.0
    up: float = 0.0
    down: float = 0.0
    wide: float = 0.0
    lift: float = 0.0
    push: float = 0.0
    inner: float = 0.0
    outer: float = 0.0
    knit: float = 0.0
    lids: float = 0.0
    squint: float = 0.0
    nudges: Mapping[str, Vec3] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class ExpressionLibrary:
    """A set of expressions."""

    expressions: tuple[Expression, ...]

    @property
    def names(self) -> tuple[str, ...]:
        """The expressions' names, in order."""
        return tuple(item.name for item in self.expressions)

    def find(self, name: str) -> Expression | None:
        """Return an expression by name."""
        return next((item for item in self.expressions if item.name == name), None)


_L, _R = LEFT, RIGHT
USUAL_EXPRESSIONS = ExpressionLibrary((
    Expression("Happy", "Good news", wide=0.30, lift=0.48, up=0.05, outer=0.12, inner=0.12, squint=0.32),
    Expression("Laughing", "A joke", drop=0.95, up=0.22, wide=0.32, lift=0.52, inner=0.35, outer=0.35, lids=0.50, squint=0.55),
    Expression("Sad", "Bad news", wide=-0.05, lift=-0.42, down=-0.08, push=0.12, inner=0.58, outer=-0.22, knit=0.18, lids=0.28),
    Expression("Angry", "Not fair", wide=0.08, lift=-0.30, up=0.14, down=0.10, inner=-0.52, outer=0.18, knit=0.34, lids=0.22, squint=0.34),
    Expression("Surprised", "No way!", drop=1.05, wide=-0.24, inner=0.78, outer=0.72, lids=-0.42),
    Expression("Afraid", "Danger", drop=0.28, down=0.22, wide=0.26, lift=-0.18, inner=0.70, outer=0.18, knit=0.26, lids=-0.38),
    Expression("Disgusted", "Bad smell", up=0.34, down=0.06, lift=-0.28, push=0.08, inner=-0.34, outer=-0.10, knit=0.20, lids=0.24, squint=0.50),
    Expression("Thinking", "Not sure", wide=-0.24, push=0.10, inner=0.05, lids=0.12, squint=0.12,
               nudges={f"{BROW_OUT}{_L}": (0.0, 0.55, 0.0), f"{BROW_IN}{_L}": (0.0, 0.42, 0.0), f"{BROW_IN}{_R}": (0.0, -0.28, 0.0), f"lip_corner{_L}": (0.0, 0.20, 0.0)}),
    Expression("Smirk", "A secret", lids=0.24, squint=0.14,
               nudges={f"lip_corner{_L}": (0.18, 0.46, 0.0), f"lip_corner{_R}": (0.06, -0.06, 0.0), f"{BROW_OUT}{_L}": (0.0, 0.38, 0.0), f"{BROW_IN}{_L}": (0.0, 0.18, 0.0)}),
    Expression("Wink", "Between us", wide=0.16, lift=0.30, nudges={f"{LID_TOP}{_L}": (0.0, -CLOSED, 0.0), f"{LID_LOW}{_L}": (0.0, 0.10, 0.0), f"{BROW_OUT}{_L}": (0.0, -0.16, 0.0), f"{BROW_OUT}{_R}": (0.0, 0.34, 0.0)}),
    Expression("Sleepy", "Tired", drop=0.10, lift=-0.10, inner=0.12, outer=-0.10, lids=0.58, squint=0.05),
    Expression("Blink", "Often", lids=1.0, squint=0.08, inner=-0.05, outer=-0.05),
))
"""The twelve expressions every face starts with."""

EXPRESSION_CONTROLS: Mapping[str, Control] = {
    "lift": Control("Smile", "Raises the corners of the mouth, or lowers them", -0.8, 0.8),
    "wide": Control("Wide or round", "Pulls the corners out, or in for a round mouth", -0.8, 0.8),
    "drop": Control("Open jaw", "How far the jaw drops", 0.0, 2.0),
    "up": Control("Upper lip up", "Lifts the upper lip, which shows the teeth", -0.3, 0.8),
    "down": Control("Lower lip down", "Lowers the lower lip on its own", -0.4, 0.8),
    "push": Control("Pout", "Pushes the lips out", -0.2, 0.8),
    "inner": Control("Inner brows", "Raises the inner ends of the eyebrows, or lowers them", -0.8, 1.0),
    "outer": Control("Outer brows", "Raises the outer ends of the eyebrows, or lowers them", -0.8, 1.0),
    "knit": Control("Frown", "Pulls the eyebrows together", 0.0, 0.6),
    "lids": Control("Close eyes", "Closes the eyes, or opens them wide", -0.5, 1.0),
    "squint": Control("Squint", "Raises the lower eyelids", 0.0, 0.8),
}


def face_moves(face: Expression) -> dict[str, Vec3]:
    """Return how far an expression moves each control: to the character's left, up and forward."""
    none: Vec3 = (0.0, 0.0, 0.0)
    mouth = lip_moves(MouthShape(face.name, drop=face.drop, up=face.up, down=face.down, wide=face.wide, lift=face.lift, push=face.push))
    eyes: dict[str, Vec3] = {}
    for side, way in ((LEFT, 1.0), (RIGHT, -1.0)):
        eyes[BROW_IN + side] = (-face.knit * way, face.inner, 0.0)
        eyes[BROW_OUT + side] = (-face.knit * 0.35 * way, face.outer, 0.0)
        eyes[LID_TOP + side] = (0.0, -face.lids * CLOSED, 0.0)
        eyes[LID_LOW + side] = (0.0, face.squint * 0.6, 0.0)
    return {name: add(move, face.nudges.get(name, none)) for name, move in {**mouth, **eyes}.items()}


def check_expressions(library: ExpressionLibrary) -> Result[ExpressionLibrary]:
    """Return a library that's safe to use, with names that can be sliders."""
    names = library.names
    if not names:
        return Err(Problem.INVALID_INPUT, "A set of expressions needs at least one")
    if len(names) > MOST:
        return Err(Problem.INVALID_INPUT, f"A face can have up to {MOST} expressions")
    if len({name.lower() for name in names}) < len(names):
        return Err(Problem.INVALID_INPUT, "Two expressions have the same name")
    wrong = next((name for name in names if not name or clean_name(name) != name), None)
    return Ok(library) if wrong is None else Err(Problem.INVALID_INPUT, f"{wrong!r} can't be an expression's name")


def _missing(name: str) -> Err:
    return Err(Problem.NOT_FOUND, f"There's no expression called {name}" if name else "Pick an expression first")


def put_expression(library: ExpressionLibrary, name: str, new: Expression) -> Result[ExpressionLibrary]:
    """Return the library with one expression replaced by another version of it."""
    if library.find(name) is None:
        return _missing(name)
    return check_expressions(ExpressionLibrary(tuple(new if item.name == name else item for item in library.expressions)))


def change_expression(library: ExpressionLibrary, name: str, **changes: float) -> Result[ExpressionLibrary]:
    """Return the library with some of an expression's controls changed."""
    found = library.find(name)
    return put_expression(library, name, replace(found, **changes)) if found else _missing(name)  # type: ignore[arg-type]  # every control is a number


def rename_expression(library: ExpressionLibrary, name: str, new: str) -> Result[ExpressionLibrary]:
    """Return the library with an expression under another name."""
    found = library.find(name)
    return put_expression(library, name, replace(found, name=clean_name(new) or name)) if found else _missing(name)


def add_expression(library: ExpressionLibrary, name: str, like: str = "") -> Result[ExpressionLibrary]:
    """Return the library with a new expression at the end.

    Args:
        library: The library.
        name: What to call it. A number is added when that's taken.
        like: The one to start from; the face at rest when left out.
    """
    base, taken = clean_name(name) or "New", {n.lower() for n in library.names}
    free = next(n for n in (base, *(f"{base} {i}" for i in range(2, len(taken) + 3))) if n.lower() not in taken)
    start = library.find(like) or Expression(free)
    return check_expressions(ExpressionLibrary((*library.expressions, replace(start, name=free, use=""))))


def drop_expression(library: ExpressionLibrary, name: str) -> Result[ExpressionLibrary]:
    """Return the library without an expression."""
    if library.find(name) is None:
        return _missing(name)
    return check_expressions(ExpressionLibrary(tuple(item for item in library.expressions if item.name != name)))
