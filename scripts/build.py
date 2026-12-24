"""Pack the extension into a file Blender can install: `python scripts/build.py`."""

from __future__ import annotations

import tomllib
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def build(source: Path, folder: Path) -> Path:
    """Write the installable file.

    Args:
        source: The extension's own folder, with its manifest.
        folder: Where to put the finished file.
    """
    manifest = tomllib.loads((source / "blender_manifest.toml").read_text(encoding="utf-8"))
    target = folder / f"{manifest['id']}-{manifest['version']}.zip"
    folder.mkdir(parents=True, exist_ok=True)
    files = sorted(p for p in source.rglob("*") if p.is_file() and "__pycache__" not in p.parts)
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as pack:
        for file in files:
            pack.write(file, file.relative_to(source))
        pack.write(ROOT / "LICENSE", "LICENSE")
    return target


if __name__ == "__main__":
    print(build(ROOT / "blender_tools", ROOT / "dist"))
