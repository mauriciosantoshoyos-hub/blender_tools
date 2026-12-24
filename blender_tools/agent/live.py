"""Let an assistant on this computer use the tools in the open Blender window.

It only listens on this computer, only when it's switched on in the
preferences, and only to programs that can read the key in our own folder. It
can only do what's in the list of actions; it never runs code.
"""

from __future__ import annotations

import json
import os
import queue
import secrets
import socketserver
import threading
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import bpy

from ..core.codec import Json
from .run import describe, do

KEY_FILE = "assistant.json"
_LONGEST = 64 * 1024 * 1024


class _Request:
    """One request, waiting for Blender's own thread to answer it."""

    def __init__(self, body: dict[str, Any]) -> None:
        self.body = body
        self.answer: Json = None
        self.ready = threading.Event()


def answer(body: Mapping[str, Any]) -> Json:
    """Answer one request: `describe` with a name, or `steps` to run."""
    if "describe" in body:
        return describe(str(body["describe"] or ""))
    steps = body.get("steps")
    if not isinstance(steps, list):
        return {"error": "Send steps to run, or describe to hear what's possible"}
    return do(*steps, keep_going=bool(body.get("keep_going")))  # type: ignore[return-value]


class Listener:
    """Takes requests on one thread and lets Blender answer them on its own, since only that one may touch the scene."""

    def __init__(self, folder: Path) -> None:
        self.waiting: queue.Queue[_Request] = queue.Queue()
        self.key = secrets.token_hex(24)
        self.file = folder / KEY_FILE
        self.server = _serve(self)
        folder.mkdir(parents=True, exist_ok=True)
        self.file.unlink(missing_ok=True)
        # Made readable by this person only, before the key goes in.
        with os.fdopen(os.open(self.file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as out:
            json.dump({"port": self.server.server_address[1], "key": self.key}, out)
        threading.Thread(target=self.server.serve_forever, daemon=True, name="Blender Tools assistant").start()
        bpy.app.timers.register(self.work, persistent=True)

    def work(self) -> float:
        """Answer what's waiting. Blender calls this many times a second."""
        while not self.waiting.empty():
            request = self.waiting.get_nowait()
            try:
                request.answer = answer(request.body)
            except Exception as error:
                request.answer = {"error": f"{type(error).__name__}: {error}"}
            finally:
                request.ready.set()
        return 0.05

    def close(self) -> None:
        """Stop listening and throw the key away."""
        if bpy.app.timers.is_registered(self.work):
            bpy.app.timers.unregister(self.work)
        self.server.shutdown()
        self.server.server_close()
        self.file.unlink(missing_ok=True)


def _serve(listener: Listener) -> socketserver.ThreadingTCPServer:
    class Handler(socketserver.StreamRequestHandler):
        """Reads one request per line and writes one answer per line."""

        def handle(self) -> None:
            for line in iter(lambda: self.rfile.readline(_LONGEST), b""):
                reply = self._reply(line)
                self.wfile.write(json.dumps(reply).encode() + b"\n")

        def _reply(self, line: bytes) -> Json:
            try:
                body = json.loads(line)
            except ValueError:
                return {"error": "That isn't JSON"}
            if not isinstance(body, dict) or not secrets.compare_digest(str(body.get("key", "")), listener.key):
                return {"error": "The key is wrong"}
            request = _Request(body)
            listener.waiting.put(request)
            request.ready.wait()
            return request.answer

    server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Handler, bind_and_activate=True)
    server.daemon_threads = True
    return server


# Blender hands nothing to `register`, so the one listener has to be reachable from here.
_OPEN: list[Listener] = []


def switch(on: bool, folder: Path) -> None:
    """Start or stop listening.

    Args:
        on: Whether to listen.
        folder: Where the key goes.
    """
    if on and not _OPEN:
        _OPEN.append(Listener(folder))
    while _OPEN and not on:
        _OPEN.pop().close()
