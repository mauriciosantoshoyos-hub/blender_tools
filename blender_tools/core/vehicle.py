"""Vehicle rigs: wheels, steering, suspension, and moving parts."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from .parts import Part, Slot, by_corner, find_wheels
from .result import Err, Ok, Problem, Result
from .rig import DEFORM, MECHANISM, ROOT, Bone, Constraint, Layer, Link, RigSpec, Shape, check, deform_for, join, root_bone
from .vectors import Vec3, X, Y, Z, add, scale


@dataclass(frozen=True, slots=True)
class Wheel:
    """One wheel. `steers` is how strongly it follows the steering control."""

    name: str
    center: Vec3
    radius: float
    steers: float = 0.0


@dataclass(frozen=True, slots=True)
class MovingPart:
    """A part that turns on the body, such as a door or a propeller.

    `axis` is the line it turns around. `words` are names that mark its mesh.
    """

    name: str
    pivot: Vec3
    axis: Vec3
    words: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class VehicleRig:
    """What gets saved for a vehicle: its wheels, moving parts and body box."""

    style: str
    wheels: tuple[Wheel, ...]
    moving: tuple[MovingPart, ...]
    low: Vec3
    high: Vec3


@dataclass(frozen=True, slots=True)
class VehiclePlan:
    """A vehicle type.

    Positions run from 0 to 1 across the vehicle's box: left-right, then
    front-back, then up. Wheels are (name, x, y, radius next to the height,
    steering share); parts are (name, position, axis, words in mesh names).
    """

    label: str
    wheels: tuple[tuple[str, float, float, float, float], ...]
    moving: tuple[tuple[str, Vec3, Vec3, tuple[str, ...]], ...] = ()


def _doors(front: float, height: float) -> tuple[tuple[str, Vec3, Vec3, tuple[str, ...]], ...]:
    return (
        ("door_front.L", (0.97, front, height), Z, ("door_front.l", "door_fl", "door.l", "door_l")),
        ("door_front.R", (0.03, front, height), Z, ("door_front.r", "door_fr", "door.r", "door_r")),
    )


VEHICLES: Mapping[str, VehiclePlan] = {
    "car": VehiclePlan(
        "Car",
        (
            ("wheel_front.L", 0.92, 0.18, 0.23, 1.0), ("wheel_front.R", 0.08, 0.18, 0.23, 1.0),
            ("wheel_rear.L", 0.92, 0.81, 0.23, 0.0), ("wheel_rear.R", 0.08, 0.81, 0.23, 0.0),
        ),
        (*_doors(0.36, 0.45), ("hood", (0.5, 0.33, 0.62), X, ("hood", "bonnet")), ("trunk", (0.5, 0.82, 0.68), X, ("trunk", "boot", "tailgate"))),
    ),
    "truck": VehiclePlan(
        "Truck",
        (
            ("wheel_front.L", 0.92, 0.12, 0.16, 1.0), ("wheel_front.R", 0.08, 0.12, 0.16, 1.0),
            ("wheel_mid.L", 0.92, 0.72, 0.16, 0.0), ("wheel_mid.R", 0.08, 0.72, 0.16, 0.0),
            ("wheel_rear.L", 0.92, 0.88, 0.16, 0.0), ("wheel_rear.R", 0.08, 0.88, 0.16, 0.0),
        ),
        _doors(0.08, 0.4),
    ),
    "motorcycle": VehiclePlan(
        "Motorcycle",
        (("wheel_front", 0.5, 0.16, 0.29, 1.0), ("wheel_rear", 0.5, 0.84, 0.29, 0.0)),
        (("fork", (0.5, 0.30, 0.85), (0.0, 0.42, 0.91), ("fork", "handlebar", "handle")),),
    ),
    "plane": VehiclePlan(
        "Plane",
        (("wheel_front", 0.5, 0.18, 0.07, 1.0), ("wheel_main.L", 0.58, 0.48, 0.09, 0.0), ("wheel_main.R", 0.42, 0.48, 0.09, 0.0)),
        (
            ("propeller", (0.5, 0.0, 0.45), Y, ("propeller", "prop")),
            ("aileron.L", (0.85, 0.42, 0.5), X, ("aileron.l", "aileron_l")), ("aileron.R", (0.15, 0.42, 0.5), X, ("aileron.r", "aileron_r")),
            ("elevator", (0.5, 0.95, 0.55), X, ("elevator",)), ("rudder", (0.5, 0.95, 0.8), Z, ("rudder",)),
        ),
    ),
}


def plan_vehicle(style: str, parts: Sequence[Part]) -> Result[VehicleRig]:
    """Work out where a vehicle's wheels and moving parts are.

    Args:
        style: A key of `VEHICLES`.
        parts: The vehicle's meshes, facing -Y. Separate wheels are found by
            name or shape; anything not found goes in its usual place.

    Returns:
        The layout, or an error when the type is unknown or nothing is selected.
    """
    plan = VEHICLES.get(style)
    if plan is None:
        return Err(Problem.NOT_FOUND, f"There is no vehicle type called {style}")
    if not parts:
        return Err(Problem.WRONG_SELECTION, "Select the vehicle's meshes first")
    low = (min(p.low[0] for p in parts), min(p.low[1] for p in parts), min(p.low[2] for p in parts))
    high = (max(p.high[0] for p in parts), max(p.high[1] for p in parts), max(p.high[2] for p in parts))
    size = (high[0] - low[0], high[1] - low[1], high[2] - low[2])
    if min(size) < 1e-4:
        return Err(Problem.INVALID_INPUT, "This model is flat; a vehicle needs some depth")

    def place(at: Vec3) -> Vec3:
        return (low[0] + size[0] * at[0], low[1] + size[1] * at[1], low[2] + size[2] * at[2])

    guessed = tuple(Wheel(n, place((x, y, r)), size[2] * r, steer) for n, x, y, r, steer in plan.wheels)
    found = by_corner(find_wheels(parts))
    wheels = _from_corners(found) if len(found) >= 2 else guessed
    moving = tuple(_moving(name, place(at), axis, words, parts) for name, at, axis, words in plan.moving)
    return Ok(VehicleRig(style, wheels, moving, low, high))


def _from_corners(corners: Mapping[tuple[int, str], Part]) -> tuple[Wheel, ...]:
    axles = 1 + max(number for number, _ in corners)
    names = {0: "front", axles - 1: "rear"}

    def name(number: int, side: str) -> str:
        middle = "mid" if axles == 3 else f"mid_{number}"
        return f"wheel_{names.get(number, middle)}{side}"

    return tuple(
        Wheel(name(number, side), part.center, part.size[2] / 2.0, 1.0 if number == 0 else 0.0)
        for (number, side), part in sorted(corners.items())
    )


def _moving(name: str, usual: Vec3, axis: Vec3, words: tuple[str, ...], parts: Sequence[Part]) -> MovingPart:
    """Hinge a part on its own front edge when its mesh is there."""
    mesh = next((p for p in parts if any(word in p.name.lower() for word in words)), None)
    if mesh is None:
        return MovingPart(name, usual, axis, words)
    middle = mesh.center
    pivots = {
        "door": (middle[0], mesh.low[1], middle[2]),
        "hood": (middle[0], mesh.high[1], mesh.high[2]),
        "trunk": (middle[0], mesh.low[1], mesh.high[2]),
        "propeller": middle,
    }
    pivot = pivots.get(name.split("_")[0].split(".")[0], (middle[0], mesh.low[1], middle[2]))
    return MovingPart(name, pivot, axis, words)


def build_vehicle(rig: VehicleRig) -> Result[RigSpec]:
    """Turn a vehicle's layout into a rig.

    Args:
        rig: The wheels, moving parts and body box.

    Returns:
        The rig, or an error when two things share a name or a wheel has no size.
    """
    low, high = rig.low, rig.high
    size = high[1] - low[1]
    if any(wheel.radius <= 0.0 for wheel in rig.wheels):
        return Err(Problem.INVALID_INPUT, "Every wheel needs a radius above zero")
    middle = ((low[0] + high[0]) / 2.0, (low[1] + high[1]) / 2.0)
    spec = join(size, _frame(middle, low, high), *(_wheel(w, size) for w in rig.wheels), *(_part(p, size) for p in rig.moving))
    mistakes = check(spec)
    return Err(Problem.INVALID_INPUT, mistakes[0]) if mistakes else Ok(spec)


def _frame(middle: tuple[float, float], low: Vec3, high: Vec3) -> RigSpec:
    length, height = high[1] - low[1], high[2] - low[2]
    floor: Vec3 = (middle[0], middle[1], low[2])
    everything = ("location", "rotation")
    body_at: Vec3 = (middle[0], middle[1], low[2] + height * 0.35)
    body = Bone("body", body_at, add(body_at, (0.0, length * 0.3, 0.0)), Z, ROOT, Layer.MAIN, Shape.PLATE, 1.6, everything)
    ahead: Vec3 = (middle[0], low[1] - length * 0.12, low[2] + height * 0.1)
    steering = Bone("steering", ahead, add(ahead, (0.0, length * 0.08, 0.0)), Z, ROOT, Layer.MAIN, Shape.ARROWS, 1.2, ("rotation",))
    deform, tie = deform_for(body, "")
    return RigSpec((root_bone(floor, length * 0.35), body, steering, deform), (tie,))


def _wheel(wheel: Wheel, size: float) -> RigSpec:
    """A hub that rides up and down, a swivel for steering, and the spinning wheel."""
    across = (0.0, wheel.radius, 0.0)
    hub_name = wheel.name.replace("wheel", "hub", 1)
    hub = Bone(hub_name, wheel.center, add(wheel.center, scale(across, 1.35)), Z, ROOT, Layer.PARTS, Shape.CUBE, 0.35, ("location",))
    swivel = Bone(MECHANISM + wheel.name, wheel.center, add(wheel.center, across), Z, hub_name)
    spin = Bone(wheel.name, wheel.center, add(wheel.center, across), Z, swivel.name, Layer.PARTS, Shape.WHEEL, 2.3, ("rotation",))
    deform, tie = deform_for(spin, "")
    steer = Constraint(swivel.name, Link.COPY_ROTATION, "steering", influence=wheel.steers, local=True, axes="Z")
    return RigSpec((hub, swivel, spin, deform), (tie, steer) if wheel.steers > 0.0 else (tie,))


def _part(part: MovingPart, size: float) -> RigSpec:
    # The bone lies along its hinge, so opening it is always a turn around Y.
    front = Z if abs(part.axis[2]) < 0.9 else (0.0, -1.0, 0.0)
    control = Bone(part.name, part.pivot, add(part.pivot, scale(part.axis, size * 0.07)), front, "body", Layer.PARTS, Shape.CIRCLE, 0.8, ("rotation",))
    deform, tie = deform_for(control, f"{DEFORM}body")
    return RigSpec((control, deform), (tie,))


def slots(rig: VehicleRig) -> tuple[Slot, ...]:
    """Return where the vehicle's meshes can attach.

    Args:
        rig: The vehicle's layout.
    """
    wheels = tuple(Slot(DEFORM + w.name, w.center, w.radius * 0.8) for w in rig.wheels)
    moving = tuple(Slot(DEFORM + p.name, p.pivot, 0.0, p.words) for p in rig.moving)
    return moving + wheels
