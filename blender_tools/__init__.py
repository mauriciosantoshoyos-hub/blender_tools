"""Blender Tools: everything from the first sketch to the final cut."""

from __future__ import annotations

import bpy
from bpy.app.handlers import persistent

from .agent import command, live
from .shell import rendering, talking
from .ui import animate, base, build, express, finish, learn, panels, pictures, plan, project, rig, settings, talk, window

CLASSES = (*learn.OPERATORS, *project.OPERATORS, *plan.OPERATORS, *build.OPERATORS, *rig.OPERATORS, *animate.OPERATORS, *express.OPERATORS, *talk.OPERATORS, *finish.OPERATORS, *panels.OPERATORS, *panels.PANELS, *window.CLASSES)


# Blender's way of marking these has no types.
@persistent  # type: ignore[untyped-decorator]
def _time_moved(scene: bpy.types.Scene, graph: object = None) -> None:
    if scene.bt.mouth_shape or scene.bt.expression:
        talking.time_moved(scene)


@persistent  # type: ignore[untyped-decorator]
def _render_starts(scene: bpy.types.Scene, graph: object = None) -> None:
    talking.let_go(scene)


# The terminal command Blender knows, kept so it can be taken away again.
COMMANDS: list[object] = []


def register() -> None:
    """Add the tools to Blender."""
    settings.register()
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    window.connect()
    bpy.app.handlers.frame_change_pre.append(_time_moved)
    bpy.app.handlers.render_init.append(_render_starts)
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
    bpy.app.handlers.frame_change_pre.remove(_time_moved)
    bpy.app.handlers.render_init.remove(_render_starts)
    live.switch(False, base.home_folder())
    window.disconnect()
    while COMMANDS:
        bpy.utils.unregister_cli_command(COMMANDS.pop())
    for worker in pictures.session().workers.values():
        rendering.stop(worker)
    pictures.close_session()
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
    settings.unregister()
