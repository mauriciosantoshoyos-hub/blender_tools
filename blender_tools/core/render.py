"""Render jobs: presets, file names, commands, progress and time left."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum

from .document import slug


@dataclass(frozen=True, slots=True)
class RenderPreset:
    """How to render. Zero width keeps the scene's own size."""

    label: str
    engine: str
    width: int
    height: int
    scale: int
    samples: int
    file_format: str
    transparent: bool = False
    denoise: bool = True
    depth: str = "8"


PRESETS: Mapping[str, RenderPreset] = {
    "preview": RenderPreset("Preview", "BLENDER_EEVEE", 0, 0, 50, 16, "JPEG"),
    "draft": RenderPreset("Draft", "CYCLES", 0, 0, 50, 48, "PNG"),
    "hd": RenderPreset("HD final", "CYCLES", 1920, 1080, 100, 256, "PNG", depth="16"),
    "uhd": RenderPreset("4K final", "CYCLES", 3840, 2160, 100, 256, "PNG", depth="16"),
    "cinema": RenderPreset("Cinema wide", "CYCLES", 2048, 858, 100, 384, "PNG", depth="16"),
    "vertical": RenderPreset("Phone", "BLENDER_EEVEE", 1080, 1920, 100, 64, "PNG"),
    "square": RenderPreset("Square", "BLENDER_EEVEE", 1080, 1080, 100, 64, "PNG"),
    "cutout": RenderPreset("No background", "CYCLES", 0, 0, 100, 128, "PNG", True, depth="16"),
    "compositing": RenderPreset("For compositing", "CYCLES", 0, 0, 100, 256, "OPEN_EXR_MULTILAYER", True, depth="16"),
}


class Status(StrEnum):
    """Where a job is."""

    WAITING = "waiting"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"
    STOPPED = "stopped"


@dataclass(frozen=True, slots=True)
class Job:
    """One thing to render. `folder` is empty until it first starts."""

    name: str
    scene: str
    camera: str
    preset: RenderPreset
    first: int
    last: int
    step: int = 1
    folder: str = ""


@dataclass(frozen=True, slots=True)
class Queue:
    """Every job, in the order they run."""

    jobs: tuple[Job, ...]


EXTENSIONS: Mapping[str, str] = {"JPEG": ".jpg", "PNG": ".png", "OPEN_EXR": ".exr", "OPEN_EXR_MULTILAYER": ".exr"}


def job_folder(job: Job, created: str) -> str:
    """Return the folder name for a job, starting with its time stamp."""
    return f"{created}-{slug(job.name)}"


def frames_of(job: Job) -> tuple[int, ...]:
    """Return every frame a job renders."""
    return tuple(range(job.first, max(job.first, job.last) + 1, max(job.step, 1)))


def frame_file(job: Job, frame: int) -> str:
    """Return the file name of one rendered frame."""
    return f"{slug(job.name)}_{frame:04d}{EXTENSIONS.get(job.preset.file_format, '.png')}"


def missing_frames(job: Job, present: frozenset[str]) -> tuple[int, ...]:
    """Return the frames still to render, so a stopped job can pick up where it was.

    Args:
        job: The job.
        present: Names of the files already in its folder.
    """
    return tuple(frame for frame in frames_of(job) if frame_file(job, frame) not in present)


def command(blender: str, scene_file: str, script: str, job_file: str) -> tuple[str, ...]:
    """Return the command that renders a job in its own Blender.

    Args:
        blender: Path of the Blender program.
        scene_file: Copy of the scene to render.
        script: The script that runs the job.
        job_file: The job, as a saved document.
    """
    return (blender, "--background", scene_file, "--python-exit-code", "3", "--python", script, "--", job_file)


_PROGRESS = re.compile(r"^BT_FRAME (-?\d+) ([\d.]+)$")


def read_progress(line: str) -> tuple[int, float] | None:
    """Return the frame just finished and how many seconds it took, if a line says so."""
    found = _PROGRESS.match(line.strip())
    return (int(found[1]), float(found[2])) if found else None


def time_left(seconds: Sequence[float], frames_left: int) -> float:
    """Return about how many seconds remain.

    Args:
        seconds: How long each finished frame took. Recent ones count most,
            since scenes often get heavier as they go.
        frames_left: How many frames remain.
    """
    recent = seconds[-10:]
    return sum(recent) / len(recent) * frames_left if recent else 0.0


def clock(seconds: float) -> str:
    """Return a length of time as people say it, such as `2h 05m`."""
    whole = max(0, round(seconds))
    hours, minutes = whole // 3600, whole % 3600 // 60
    if hours:
        return f"{hours}h {minutes:02d}m"
    return f"{minutes}m {whole % 60:02d}s" if minutes else f"{whole}s"


@dataclass(frozen=True, slots=True)
class QueuedJob:
    """A job in the queue and how it's doing. `note` says why it failed or how long is left."""

    job: Job
    status: Status = Status.WAITING
    done: int = 0
    note: str = ""


@dataclass(frozen=True, slots=True)
class QueueState:
    """The queue as the window shows it."""

    entries: tuple[QueuedJob, ...] = ()


def next_waiting(queue: QueueState) -> int | None:
    """Return which job runs next, or None when nothing is waiting or one is running."""
    if any(entry.status is Status.RUNNING for entry in queue.entries):
        return None
    return next((i for i, entry in enumerate(queue.entries) if entry.status is Status.WAITING), None)


def with_entry(queue: QueueState, index: int, entry: QueuedJob) -> QueueState:
    """Return the queue with one job replaced."""
    return QueueState((*queue.entries[:index], entry, *queue.entries[index + 1 :]))
