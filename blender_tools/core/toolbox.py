"""The list of tools, in the order a production uses them."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Tool:
    """One tool: its name, the stage it belongs to, its icon and what it's for. `short` is for where there's less room."""

    label: str
    stage: str
    icon: str
    tip: str
    short: str = ""


STAGES: Mapping[str, str] = {"plan": "Plan", "build": "Build", "rig": "Rig", "animate": "Animate", "finish": "Finish"}

TOOLS: Mapping[str, Tool] = {
    "project": Tool("Project", "plan", "FILE_FOLDER", "Keep a production's files, settings and tracking page together"),
    "storyboard": Tool("Storyboard", "plan", "GREASEPENCIL", "Sketch your shots and time them"),
    "scene": Tool("Scene", "plan", "OUTLINER", "See and organize everything at a glance"),
    "library": Tool("Library", "plan", "ASSET_MANAGER", "Browse everything you've saved, by picture"),
    "modeling": Tool("Modeling", "build", "MESH_DATA", "Find and fix problems, and automate modeling jobs"),
    "shaders": Tool("Shaders", "build", "MATERIAL", "Make procedural materials in layers"),
    "textures": Tool("Textures", "build", "TEXTURE", "Image textures, baking and painting"),
    "character": Tool("Character", "rig", "ARMATURE_DATA", "Rig people, animals and birds"),
    "vehicle": Tool("Vehicle", "rig", "AUTO", "Rig cars, trucks, bikes and planes"),
    "prop": Tool("Prop", "rig", "PACKAGE", "Rig doors, drawers, ropes and more"),
    "constraints": Tool("Constraints", "rig", "CONSTRAINT", "Tie anything to anything"),
    "animation": Tool("Animation", "animate", "ACTION", "Clean curves, set tangents and add motion"),
    "voice": Tool("Voice to Mouth Shapes", "animate", "OUTLINER_OB_SPEAKER", "Make a face say what's in a recording", "Voice"),
    "effects": Tool("Effects", "animate", "PARTICLES", "Fire, water, rain, shattering and cloth"),
    "lights": Tool("Lights", "animate", "LIGHT", "Light a subject in one click"),
    "cameras": Tool("Cameras", "animate", "CAMERA_DATA", "Frame a shot and move the camera"),
    "caches": Tool("Caches", "finish", "DISK_DRIVE", "Bake and manage simulations"),
    "render": Tool("Render", "finish", "RENDER_ANIMATION", "Queue renders and keep working"),
    "compositing": Tool("Compositing", "finish", "NODE_COMPOSITING", "Give the picture its final look"),
    "editor": Tool("Editor", "finish", "SEQUENCE", "Cut shots, footage and scenes together"),
    "export": Tool("Export", "finish", "EXPORT", "Send models to game engines and printers"),
    # This one belongs to no stage, so the panel offers it on its own.
    "learn": Tool("Learn", "learn", "HELP", "Make a short film with every tool, one small step at a time"),
}


# What each stage is for, and the icon that stands for it.
ABOUT: Mapping[str, tuple[str, str]] = {
    "plan": ("GREASEPENCIL", "Set up the project and sketch the story"), "build": ("MESH_ICOSPHERE", "Make things and give them color"),
    "rig": ("ARMATURE_DATA", "Give things joints and controls"), "animate": ("KEY_HLT", "Make it move, light it and film it"),
    "finish": ("RENDER_ANIMATION", "Render, cut and deliver"),
}


def tools_in(stage: str) -> tuple[tuple[str, Tool], ...]:
    """Return a stage's tools, in order."""
    return tuple((key, tool) for key, tool in TOOLS.items() if tool.stage == stage)
