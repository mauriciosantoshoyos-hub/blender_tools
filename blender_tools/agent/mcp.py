"""Give any AI assistant that speaks MCP the use of every tool.

Run it as `python3 blender_tools/agent/mcp.py`, or `blender --background --command blender_tools mcp`.
When the open Blender window lets assistants in, everything happens there. When
it doesn't, a Blender without a window does the work, if the bpy package is installed.
"""

from __future__ import annotations

import base64
import importlib.util
import json
import os
import socket
import sys
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

Ask = Callable[[Mapping[str, Any]], Any]
VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
_STEPS = {
    "type": "array", "items": {"type": "object", "properties": {"do": {"type": "string"}}, "required": ["do"]},
    "description": 'Steps to run in order, such as [{"do": "starter", "starter": "human"}, {"do": "picture"}]',
}
TOOLS = (
    {
        "name": "blender_tools_list", "description": (
            "Say what Blender Tools can do: storyboards, modeling, materials, rigs, animation, effects, lights, cameras, rendering, editing and export. "
            "Call it with no name first for the whole list, then with the name of a tool or an action to see its arguments."),
        "inputSchema": {"type": "object", "properties": {"name": {"type": "string", "description": "A tool or an action"}}},
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "blender_tools_do", "description": (
            "Run steps in Blender. Each step is one action and one undo step. It stops at the first one that can't be done and says why. "
            "Pictures taken with the picture action come back so you can look at them; take one after every few changes."),
        "inputSchema": {
            "type": "object", "required": ["steps"],
            "properties": {"steps": _STEPS, "keep_going": {"type": "boolean", "description": "Carry on after a step that couldn't be done"}},
        },
    },
)


def key_file(environment: Mapping[str, str], home: Path) -> Path:
    """Return where the open Blender window leaves its key.

    Args:
        environment: The environment variables. BLENDER_TOOLS_KEY names the file directly.
        home: The person's home folder.
    """
    named = environment.get("BLENDER_TOOLS_KEY")
    if named:
        return Path(named)
    # Loaded by its place, because this file also runs on its own, outside the package.
    spec = importlib.util.spec_from_file_location("places", Path(__file__).resolve().parents[1] / "core" / "places.py")
    if spec is None or spec.loader is None:
        raise FileNotFoundError("core/places.py is missing")
    places = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(places)
    return Path(places.data_folder(sys.platform, environment, str(home))) / "assistant.json"


def ask_window(file: Path) -> Ask | None:
    """Return a way to ask the open Blender window, or None when none is listening."""
    try:
        found = json.loads(file.read_text(encoding="utf-8"))
        line = socket.create_connection(("127.0.0.1", int(found["port"])), timeout=2.0)
    except (OSError, ValueError, KeyError, TypeError):
        return None
    line.settimeout(None)
    pipe = line.makefile("rwb")

    def ask(body: Mapping[str, Any]) -> Any:
        pipe.write(json.dumps({**body, "key": found["key"]}).encode() + b"\n")
        pipe.flush()
        answer = pipe.readline()
        if not answer:
            raise ConnectionError("Blender was closed")
        return json.loads(answer)

    return ask


def ask_here() -> Ask:
    """Return a way to use the Blender this runs in, or the bpy package."""
    if __package__:
        from .live import answer

        return answer
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    import blender_tools
    from blender_tools.agent.live import answer as found

    blender_tools.register()
    return found


def content(answer: Any) -> list[dict[str, str]]:
    """Turn an answer into what MCP carries: its text, then any pictures."""
    parts = [{"type": "text", "text": json.dumps(answer, ensure_ascii=False)}]
    for step in answer if isinstance(answer, list) else ():
        for name in step.get("pictures", ()) if isinstance(step, dict) else ():
            path = Path(name)
            if path.suffix == ".png" and path.is_file():
                parts.append({"type": "image", "mimeType": "image/png", "data": base64.b64encode(path.read_bytes()).decode()})
    return parts


def reply(message: Mapping[str, Any], ask: Ask) -> dict[str, Any] | None:
    """Answer one MCP message, or return None when it doesn't need an answer.

    Args:
        message: The message, already read from JSON.
        ask: Passes a request on to Blender.
    """
    if "id" not in message:
        return None
    method, params = message.get("method"), message.get("params") or {}
    if method == "initialize":
        asked = params.get("protocolVersion")
        result: dict[str, Any] = {
            "protocolVersion": asked if asked in VERSIONS else VERSIONS[0], "capabilities": {"tools": {}},
            "serverInfo": {"name": "blender_tools", "version": "1.1.0"},
        }
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": list(TOOLS)}
    elif method == "tools/call":
        result = _call(str(params.get("name")), params.get("arguments") or {}, ask)
    else:
        return {"jsonrpc": "2.0", "id": message["id"], "error": {"code": -32601, "message": f"Unknown method {method}"}}
    return {"jsonrpc": "2.0", "id": message["id"], "result": result}


def _call(name: str, given: Mapping[str, Any], ask: Ask) -> dict[str, Any]:
    if name == "blender_tools_list":
        body: dict[str, Any] = {"describe": given.get("name", "")}
    elif name == "blender_tools_do":
        body = {"steps": given.get("steps"), "keep_going": given.get("keep_going", False)}
    else:
        return {"isError": True, "content": [{"type": "text", "text": f"There's no tool called {name}"}]}
    try:
        answer = ask(body)
    except Exception as error:
        return {"isError": True, "content": [{"type": "text", "text": f"Blender didn't answer: {error}"}]}
    failed = isinstance(answer, dict) and "error" in answer
    return {"isError": failed, "content": content(answer)}


def main() -> int:
    """Serve one assistant until it hangs up."""
    # Blender prints whatever it likes, which would break the conversation, so
    # only answers go to the real output and everything else goes to the log.
    out = os.fdopen(os.dup(1), "wb")
    os.dup2(2, 1)
    file = key_file(os.environ, Path.home())
    here: Ask | None = None
    window = ask_window(file)

    def ask(body: Mapping[str, Any]) -> Any:
        nonlocal here, window
        if window is not None:
            try:
                return window(body)
            except (OSError, ValueError):
                window = None
        if here is None:
            # The window may have been opened after this started.
            window = ask_window(file)
            if window is not None:
                return window(body)
            here = ask_here()
        return here(body)

    for line in sys.stdin.buffer:
        try:
            message = json.loads(line)
        except ValueError:
            continue
        answer = reply(message, ask) if isinstance(message, dict) else None
        if answer is not None:
            out.write(json.dumps(answer, ensure_ascii=False).encode() + b"\n")
            out.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
