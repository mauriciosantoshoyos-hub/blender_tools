"""Blender Tools: everything from the first sketch to the final cut."""

from __future__ import annotations

import bpy

from .agent import command, live
from .shell import rendering
from .ui import animate, base, build, finish, panels, pictures, plan, rig, settings

CLASSES = (*plan.OPERATORS, *build.OPERATORS, *rig.OPERATORS, *animate.OPERATORS, *finish.OPERATORS, *panels.OPERATORS, *panels.PANELS)


# The terminal command Blender knows, kept so it can be taken away again.
COMMANDS: list[object] = []


def register() -> None:
    """Add the tools to Blender."""
    settings.register()
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    COMMANDS.append(bpy.utils.register_cli_command(command.NAME, command.main))
    # Blender reads the preferences only after this returns.
    bpy.app.timers.register(_greet_assistant, first_interval=0.5)


def _greet_assistant() -> None:
    """Listen for an assistant from the start when the preferences say so."""
    chosen = base.preferences(bpy.context)
    if chosen and chosen.assistant and not bpy.app.background:
        live.switch(True, base.home_folder())


def unregister() -> None:
    """Take the tools out of Blender, stopping any render they started."""
    if bpy.app.timers.is_registered(_greet_assistant):
        bpy.app.timers.unregister(_greet_assistant)
    live.switch(False, base.home_folder())
    while COMMANDS:
        bpy.utils.unregister_cli_command(COMMANDS.pop())
    for worker in pictures.session().workers.values():
        rendering.stop(worker)
    pictures.close_session()
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
    settings.unregister()
