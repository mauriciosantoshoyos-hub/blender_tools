"""Where this computer keeps things. This stands on its own, so programs outside Blender can use it too."""

from __future__ import annotations

from collections.abc import Mapping


def data_folder(platform: str, environment: Mapping[str, str], home: str) -> str:
    """Return where this computer keeps an app's data, so every Blender version shares one library.

    Args:
        platform: `sys.platform`.
        environment: The environment variables.
        home: The user's home folder.
    """
    if platform == "win32":
        base = environment.get("APPDATA") or f"{home}/AppData/Roaming"
    elif platform == "darwin":
        base = f"{home}/Library/Application Support"
    else:
        base = environment.get("XDG_DATA_HOME") or f"{home}/.local/share"
    return f"{base}/blender_tools"
