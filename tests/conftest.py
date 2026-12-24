"""Shared set-up: a clean Blender with the tools registered."""

from __future__ import annotations

import sys
from collections.abc import Iterator
from pathlib import Path

import bpy
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import blender_tools


@pytest.fixture(scope="session", autouse=True)
def tools() -> Iterator[None]:
    """Register the tools once for the whole run."""
    blender_tools.register()
    yield
    blender_tools.unregister()


@pytest.fixture
def context(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> bpy.types.Context:
    """An empty scene, with the library and output folders in a throwaway place."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    from blender_tools.ui.pictures import session

    session().fresh = False
    session().marks.clear()
    session().undone.clear()
    bpy.context.scene.render.resolution_x, bpy.context.scene.render.resolution_y = 192, 108
    return bpy.context
