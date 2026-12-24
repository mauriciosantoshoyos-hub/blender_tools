"""Renders one job. Blender runs this file on its own, in the background."""

from __future__ import annotations

import importlib
import os
import sys
import time
from pathlib import Path
from types import ModuleType
from typing import Any

import bpy


def main(job_file: Path) -> int:
    """Render every missing frame of a job.

    Args:
        job_file: The saved job.

    Returns:
        0 when every frame is there, 1 when the job can't be read.
    """
    package = os.environ["BT_PACKAGE_NAME"]
    sys.path.insert(0, os.environ["BT_PACKAGE_PATH"])
    document = importlib.import_module(f"{package}.core.document")
    codec = importlib.import_module(f"{package}.core.codec")
    render = importlib.import_module(f"{package}.core.render")
    rendering = importlib.import_module(f"{package}.shell.rendering")
    saved = document.from_text(job_file.read_text(encoding="utf-8"))
    job = codec.decode(render.Job, saved.value.data) if hasattr(saved, "value") else saved
    if not hasattr(job, "value"):
        print(f"Error: {job.message}")
        return 1
    _render(job.value, render, rendering)
    return 0


def _render(job: Any, names: ModuleType, rendering: ModuleType) -> None:
    """Render a job. Its type comes from a module that's only found while running, so it can't be named here."""
    scene = bpy.data.scenes[job.scene]
    if job.camera:
        scene.camera = scene.objects[job.camera]
        for marker in scene.timeline_markers:
            marker.camera = None
    rendering.apply_preset(scene, job.preset)
    folder = Path(job.folder)
    for frame in rendering.frames_left(job):
        began = time.monotonic()
        scene.frame_set(frame)
        target = folder / names.frame_file(job, frame)
        # Writing under another name first means a half-written frame never looks finished.
        partial = target.with_name(f".part_{target.name}")
        scene.render.filepath = str(partial)
        bpy.ops.render.render(write_still=True, scene=scene.name)
        partial.replace(target)
        print(f"BT_FRAME {frame} {time.monotonic() - began:.2f}", flush=True)


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[sys.argv.index("--") + 1])))
