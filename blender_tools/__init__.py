"""Blender Tools: everything from the first sketch to the final cut."""

from __future__ import annotations

import bpy

from .shell import rendering
from .ui import animate, build, finish, panels, pictures, plan, rig, settings

CLASSES = (*plan.OPERATORS, *build.OPERATORS, *rig.OPERATORS, *animate.OPERATORS, *finish.OPERATORS, *panels.OPERATORS, *panels.PANELS)


def register() -> None:
    """Add the tools to Blender."""
    settings.register()
    for cls in CLASSES:
        bpy.utils.register_class(cls)


def unregister() -> None:
    """Take the tools out of Blender, stopping any render they started."""
    for worker in pictures.session().workers.values():
        rendering.stop(worker)
    pictures.close_session()
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
    settings.unregister()
