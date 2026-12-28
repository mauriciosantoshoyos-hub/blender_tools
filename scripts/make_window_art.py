"""Make the window's icons and its film still: `python scripts/make_window_art.py <blender source> <film frame>`.

The icons are Blender's own drawings, so a tool looks the same in the window
and in the sidebar. It needs `rsvg-convert`.
"""

from __future__ import annotations

import io
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1] / "blender_tools"
SIZE, STILL = 64, (720, 302)


def names() -> list[str]:
    """Every icon that's mentioned anywhere in the add-on."""
    found: set[str] = set()
    for path in ROOT.rglob("*.py"):
        found |= set(re.findall(r'"([A-Z][A-Z0-9_]{2,}|X)"', path.read_text(encoding="utf-8")))
    return sorted(found)


def drawn(path: Path) -> np.ndarray:
    """Return how solid an icon is at each point, top row first."""
    made = subprocess.run(["rsvg-convert", "-w", str(SIZE), "-h", str(SIZE), str(path)], capture_output=True, check=True)
    pixels = np.asarray(Image.open(io.BytesIO(made.stdout)).convert("RGBA"), dtype=np.float32) / 255.0
    # Grays in the drawing are meant as fainter parts.
    return np.round(pixels[..., 3] * pixels[..., :3].max(axis=2) * 255).astype(np.uint8)


def main(source: Path, frame: Path) -> None:
    """Write both files.

    Args:
        source: Blender's source code.
        frame: The film still, as an image.
    """
    folder = source / "release" / "datafiles" / "icons_svg"
    icons = [name for name in names() if (folder / f"{name.lower()}.svg").exists() and name not in {"NONE", "BLANK1"}]
    np.savez_compressed(ROOT / "data" / "icons.npz", names=np.array(icons), shapes=np.stack([drawn(folder / f"{n.lower()}.svg") for n in icons]))
    still = Image.open(frame).convert("RGB").resize(STILL, Image.Resampling.LANCZOS)
    np.savez_compressed(ROOT / "data" / "still.npz", pixels=np.asarray(still))
    print(len(icons), "icons")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
