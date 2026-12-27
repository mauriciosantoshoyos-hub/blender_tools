"""Build the example project by playing the tutorial from start to end: `python scripts/make_example.py [folder]`.

Run it with a Python that has Blender's module. With frames of the finished
film in the project's `renders/frames`, it cuts them together too.
"""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
from pathlib import Path

import bpy

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def build(folder: Path) -> None:
    """Make the project in a folder, replacing the one that's there but keeping its README and renders.

    Args:
        folder: Where the project goes.
    """
    import blender_tools
    from blender_tools.agent import do
    from blender_tools.agent.teach import play
    from blender_tools.core.lessons import CHAPTERS
    from blender_tools.core.result import Err

    for old in folder.glob("*"):
        if old.name not in {"README.md", "renders"}:
            shutil.rmtree(old) if old.is_dir() else old.unlink()
    blender_tools.register()
    bpy.ops.wm.read_factory_settings()
    done = play((lesson for chapter in CHAPTERS for lesson in chapter.lessons), folder)
    if isinstance(done, Err):
        raise SystemExit(done.message)
    # The model for games is big, and one press makes it again.
    shutil.rmtree(folder / "exports", ignore_errors=True)
    for backup in folder.rglob("*.blend1"):
        backup.unlink()
    frames = folder / "renders" / "frames"
    if frames.is_dir():
        answers = do({"do": "edit_open"}, {"do": "edit_swap", "directory": str(frames)}, {"do": "render", "what": "edit", "path": str(folder / "renders" / "the_light_delivery.mp4")})
        print(*answers, sep="\n")


if __name__ == "__main__":
    # The shared library and the reader's place belong to whoever runs this, so they stay out of it.
    os.environ["XDG_DATA_HOME"] = tempfile.mkdtemp()
    build(Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / "examples" / "the_light_delivery")
