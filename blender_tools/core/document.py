"""The one file format every tool saves, imports and exports."""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum

from .codec import Json, decode, encode
from .result import Err, Ok, Problem, Result

FORMAT = "blender_tools"
VERSION = 1


class Kind(StrEnum):
    """What a saved file holds."""

    WEIGHTS = "weights"
    CORRECTIVES = "correctives"
    POSE = "pose"
    POSE_LIBRARY = "pose_library"
    CHARACTER_RIG = "character_rig"
    VEHICLE_RIG = "vehicle_rig"
    PROP_RIG = "prop_rig"
    ANIMATION = "animation"
    CONSTRAINTS = "constraints"
    SCENE_VIEW = "scene_view"
    TEXTURE_SET = "texture_set"
    CACHE_SETUP = "cache_setup"
    LIGHT_RIG = "light_rig"
    CAMERA_RIG = "camera_rig"
    RENDER_PRESET = "render_preset"
    RENDER_QUEUE = "render_queue"
    SHADER = "shader"
    MODEL_RECIPE = "model_recipe"
    MODEL = "model"
    EFFECT = "effect"
    LOOK = "look"
    STORYBOARD = "storyboard"
    EDIT = "edit"
    EXPORT_PRESET = "export_preset"
    MOUTH_SHAPES = "mouth_shapes"
    EXPRESSIONS = "expressions"


KIND_LABELS: Mapping[Kind, str] = {
    Kind.WEIGHTS: "Weights",
    Kind.CORRECTIVES: "Corrective shapes",
    Kind.POSE: "Pose",
    Kind.POSE_LIBRARY: "Pose library",
    Kind.CHARACTER_RIG: "Character rig",
    Kind.VEHICLE_RIG: "Vehicle rig",
    Kind.PROP_RIG: "Prop rig",
    Kind.ANIMATION: "Animation",
    Kind.CONSTRAINTS: "Constraint setup",
    Kind.SCENE_VIEW: "Scene view",
    Kind.TEXTURE_SET: "Texture set",
    Kind.CACHE_SETUP: "Cache setup",
    Kind.LIGHT_RIG: "Light rig",
    Kind.CAMERA_RIG: "Camera rig",
    Kind.RENDER_PRESET: "Render preset",
    Kind.RENDER_QUEUE: "Render queue",
    Kind.SHADER: "Shader",
    Kind.MODEL_RECIPE: "Modeling recipe",
    Kind.MODEL: "Model",
    Kind.EFFECT: "Effect",
    Kind.LOOK: "Look",
    Kind.STORYBOARD: "Storyboard",
    Kind.EDIT: "Edit",
    Kind.EXPORT_PRESET: "Export preset",
    Kind.MOUTH_SHAPES: "Mouth shapes",
    Kind.EXPRESSIONS: "Expressions",
}


@dataclass(frozen=True, slots=True)
class Document:
    """One saved thing: what it is, its name, when it was saved, and its data."""

    kind: Kind
    name: str
    created: str
    data: Json


def make_document(kind: Kind, name: str, created: str, value: object) -> Document:
    """Wrap a typed value for saving.

    Args:
        kind: What the value is.
        name: The name people see in the library.
        created: Local time stamp, in the file-name form `YYYY-MM-DDTHHMMSS`.
        value: The dataclass to save.

    Returns:
        A document ready for `to_text`.
    """
    return Document(kind, name, created, encode(value))


def to_text(document: Document) -> str:
    """Return the file contents for a document.

    Args:
        document: The document to write out.
    """
    body = {
        "format": FORMAT,
        "version": VERSION,
        "kind": document.kind.value,
        "name": document.name,
        "created": document.created,
        "data": document.data,
    }
    return json.dumps(body, separators=(",", ":"), ensure_ascii=False, allow_nan=False) + "\n"


def from_text(text: str) -> Result[Document]:
    """Read file contents back into a document.

    Args:
        text: Everything in the file.

    Returns:
        The document, or an `INVALID_FILE` error when the text isn't one of
        our files or was saved by a newer version of the tools.
    """
    try:
        body = json.loads(text)
    except (ValueError, RecursionError):
        return Err(Problem.INVALID_FILE, "This file isn't readable; it may be damaged")
    if not isinstance(body, dict) or body.get("format") != FORMAT:
        return Err(Problem.INVALID_FILE, "This file wasn't saved by Blender Tools")
    version = body.get("version")
    if not isinstance(version, int) or version > VERSION:
        return Err(Problem.INVALID_FILE, "This file needs a newer version of Blender Tools")
    return _read_body(body)


def _read_body(body: Mapping[str, Json]) -> Result[Document]:
    kind, name, created = body.get("kind"), body.get("name"), body.get("created")
    if kind not in {member.value for member in Kind}:
        return Err(Problem.INVALID_FILE, f"This file holds an unknown kind of data: {kind}")
    if not isinstance(name, str) or not isinstance(created, str) or "data" not in body:
        return Err(Problem.INVALID_FILE, "This file is missing its name, date or data")
    return Ok(Document(Kind(str(kind)), name, created, body["data"]))


def open_as[T](document: Document, kind: Kind, target: type[T]) -> Result[T]:
    """Return a document's data as a typed value.

    Args:
        document: The document that was read.
        kind: The kind the caller can use.
        target: The dataclass that kind is stored as.

    Returns:
        The value, a `WRONG_KIND` error when the file holds something else, or
        an `INVALID_FILE` error when its data is damaged.
    """
    if document.kind is not kind:
        found, wanted = KIND_LABELS[document.kind], KIND_LABELS[kind]
        return Err(Problem.WRONG_KIND, f"This file holds a {found.lower()}, not a {wanted.lower()}")
    return decode(target, document.data)


def slug(name: str) -> str:
    """Return a name that is safe in a file name on every system.

    Args:
        name: Any text. Text with nothing usable in it gives "untitled".
    """
    cleaned = re.sub(r"[^\w.-]+", "_", name.strip(), flags=re.UNICODE).strip("._-")
    return cleaned[:80] or "untitled"


def file_name(kind: Kind, name: str, created: str) -> str:
    """Return the file name for a saved document, starting with its time stamp.

    Args:
        kind: What the file holds; it becomes part of the name.
        name: The name the user gave it.
        created: Time stamp in the form `YYYY-MM-DDTHHMMSS`.
    """
    return f"{created}-{slug(name)}.{kind.value}.json"
