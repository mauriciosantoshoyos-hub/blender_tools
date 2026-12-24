"""Run the tools from a terminal, with no window.

With Blender: `blender --command blender_tools do steps.json --save scene.blend`
With the bpy package: `python -m blender_tools do steps.json --save scene.blend`
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from .run import describe, do

NAME = "blender_tools"


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog=NAME, description="Use every Blender Tools action without a window")
    parts = parser.add_subparsers(dest="job", required=True)
    what = parts.add_parser("list", help="say what can be done")
    what.add_argument("name", nargs="?", default="", help="a tool or an action, to hear everything about it")
    run = parts.add_parser("do", help="run steps from a file, or from what's piped in")
    run.add_argument("steps", help="a JSON file with a list of steps, or - to read them from the pipe")
    run.add_argument("--open", metavar="FILE", help="start from this .blend file")
    run.add_argument("--save", metavar="FILE", help="save the result here")
    run.add_argument("--keep-going", action="store_true", help="carry on after a step that couldn't be done")
    parts.add_parser("mcp", help="serve an AI assistant over MCP")
    return parser


@contextmanager
def _only_answers() -> Iterator[None]:
    """Send Blender's own messages to the log, so what's printed can be read as JSON."""
    sys.stdout.flush()
    kept = os.dup(1)
    os.dup2(2, 1)
    try:
        yield
    finally:
        sys.stdout.flush()
        os.dup2(kept, 1)
        os.close(kept)


def main(words: list[str]) -> int:
    """Run one command.

    Args:
        words: What was typed after the program's name.

    Returns:
        0 when everything worked, 1 when a step didn't, 2 when the steps can't be read.
    """
    asked = _parser().parse_args(words)
    if asked.job == "mcp":
        from .mcp import main as serve

        return serve()
    if asked.job == "list":
        print(json.dumps(describe(asked.name), indent=1, ensure_ascii=False))
        return 0
    try:
        steps = json.loads(sys.stdin.read() if asked.steps == "-" else Path(asked.steps).read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        print(f"Can't read the steps: {error}", file=sys.stderr)
        return 2
    steps = steps if isinstance(steps, list) else [steps]
    first = [{"do": "open", "path": asked.open}] if asked.open else []
    with _only_answers():
        answers = do(*first, *steps, keep_going=asked.keep_going)
        if asked.save:
            # What did work is worth keeping even when a later step didn't.
            answers += do({"do": "save_file", "path": asked.save})
    print(json.dumps(answers, indent=1, ensure_ascii=False))
    return 0 if all(a["ok"] for a in answers) else 1
