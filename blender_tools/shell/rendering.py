"""Run render jobs in their own Blender, so the window stays free."""

from __future__ import annotations

import os
import subprocess
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path

import bpy
from bpy.types import Context, Scene

from ..core.document import Kind, make_document, to_text
from ..core.render import Job, RenderPreset, Status, command, frames_of, job_folder, missing_frames, read_progress
from ..core.result import Err, Ok, Problem, Result
from .common import now

SCRIPT = Path(__file__).with_name("render_worker.py")


def apply_preset(scene: Scene, preset: RenderPreset) -> None:
    """Set a scene up to render the way a preset says."""
    render = scene.render
    render.engine = preset.engine
    if preset.width and preset.height:
        render.resolution_x, render.resolution_y = preset.width, preset.height
    render.resolution_percentage = preset.scale
    if preset.engine == "CYCLES":
        scene.cycles.samples, scene.cycles.use_denoising = preset.samples, preset.denoise
        scene.cycles.use_adaptive_sampling = True
    else:
        scene.eevee.taa_render_samples = preset.samples
    render.film_transparent = preset.transparent
    images = render.image_settings
    images.media_type = "MULTI_LAYER_IMAGE" if preset.file_format == "OPEN_EXR_MULTILAYER" else "IMAGE"
    images.file_format = preset.file_format
    images.color_mode = "RGBA" if preset.transparent and preset.file_format != "JPEG" else "RGB" if preset.file_format in {"JPEG", "PNG"} else images.color_mode
    if preset.file_format in {"PNG", "OPEN_EXR", "OPEN_EXR_MULTILAYER"}:
        images.color_depth = preset.depth
    if preset.file_format == "JPEG":
        images.quality = 92


def read_preset(scene: Scene, label: str) -> RenderPreset:
    """Return a scene's render settings as a preset."""
    render, images = scene.render, scene.render.image_settings
    cycles = render.engine == "CYCLES"
    known = images.file_format if images.file_format in {"JPEG", "PNG", "OPEN_EXR", "OPEN_EXR_MULTILAYER"} else "PNG"
    return RenderPreset(
        label, render.engine, render.resolution_x, render.resolution_y, render.resolution_percentage,
        scene.cycles.samples if cycles else scene.eevee.taa_render_samples, known, render.film_transparent,
        bool(scene.cycles.use_denoising), images.color_depth if known != "JPEG" else "8",
    )


def concerns(job: Job) -> tuple[str, ...]:
    """Return what would go wrong with a job, in plain sentences."""
    scene = bpy.data.scenes.get(job.scene)
    if scene is None:
        return (f"The scene {job.scene} is gone",)
    found = []
    editing = scene.sequence_editor is not None and len(scene.sequence_editor.strips) > 0
    if not editing and job.camera and job.camera not in scene.objects:
        found.append(f"The camera {job.camera} is gone")
    if not editing and not job.camera and scene.camera is None:
        found.append("There's no camera")
    lit = any(o.type == "LIGHT" and not o.hide_render for o in scene.objects)
    glow = scene.world is not None
    if not editing and not lit and not glow:
        found.append("Nothing lights this scene")
    lost = [i.name for i in bpy.data.images if i.source == "FILE" and i.filepath and not i.packed_file and not Path(bpy.path.abspath(i.filepath)).exists()]
    if lost:
        found.append(f"{len(lost)} texture file{'s are' if len(lost) > 1 else ' is'} missing")
    return tuple(found)


@dataclass(slots=True)
class Worker:
    """A render that's running in its own Blender. This holds a live process, so it changes over time."""

    job: Job
    process: subprocess.Popen[bytes]
    log: Path
    seconds: tuple[float, ...] = ()
    last: int = 0


def launch(context: Context, job: Job, output: Path, blender: str, start: Callable[..., subprocess.Popen[bytes]] = subprocess.Popen) -> Result[Worker]:
    """Start rendering a job in the background.

    The open scene is copied first, so work can carry on while it renders. A
    job that was stopped earlier only renders the frames it's missing.

    Args:
        context: The current context.
        job: The job.
        output: The folder that holds every job's folder.
        blender: Path of the Blender program to run.
        start: Starts the process; replaced in tests.
    """
    problems = concerns(job)
    if problems:
        return Err(Problem.UNAVAILABLE, problems[0])
    ready = job if job.folder else replace(job, folder=str(output / job_folder(job, now())))
    folder = Path(ready.folder)
    if not missing_frames(ready, frozenset(p.name for p in folder.glob("*"))):
        return Err(Problem.INVALID_INPUT, f"{job.name} is already finished")
    try:
        folder.mkdir(parents=True, exist_ok=True)
        work = folder / ".job"
        work.mkdir(exist_ok=True)
        scene_file, job_file, log = work / "scene.blend", work / "job.json", work / "log.txt"
        bpy.ops.wm.save_as_mainfile(filepath=str(scene_file), copy=True, compress=False, relative_remap=True)
        job_file.write_text(to_text(make_document(Kind.RENDER_QUEUE, ready.name, now(), ready)), encoding="utf-8")
        with log.open("wb") as sink:
            process = start(command(blender, str(scene_file), str(SCRIPT), str(job_file)), stdout=sink, stderr=subprocess.STDOUT, env=_environment())
    except OSError as error:
        return Err(Problem.UNAVAILABLE, f"Couldn't start rendering: {error.strerror or error}")
    return Ok(Worker(ready, process, log))


def _environment() -> dict[str, str]:
    """The worker needs to find this package, however it was installed."""
    package = Path(__file__).resolve().parents[1]
    return {**os.environ, "BT_PACKAGE_PATH": str(package.parent), "BT_PACKAGE_NAME": package.name, "PYTHONUNBUFFERED": "1"}


def check(worker: Worker) -> Status:
    """Read a worker's progress and return where it is."""
    lines = worker.log.read_text(encoding="utf-8", errors="replace").splitlines() if worker.log.exists() else []
    done = [progress for line in lines if (progress := read_progress(line))]
    worker.seconds, worker.last = tuple(s for _, s in done), done[-1][0] if done else worker.last
    code = worker.process.poll()
    if code is None:
        return Status.RUNNING
    return Status.DONE if code == 0 and not frames_left(worker.job) else Status.FAILED


def frames_left(job: Job) -> tuple[int, ...]:
    """Return the frames a job still has to render."""
    folder = Path(job.folder) if job.folder else None
    present = frozenset(p.name for p in folder.glob("*")) if folder and folder.is_dir() else frozenset()
    return missing_frames(job, present) if folder else frames_of(job)


def why_failed(worker: Worker) -> str:
    """Return the most useful line from a failed render's log."""
    lines = worker.log.read_text(encoding="utf-8", errors="replace").splitlines() if worker.log.exists() else []
    errors = [line.strip() for line in lines if "error" in line.lower()]
    return errors[-1][:160] if errors else "Blender stopped before it finished"


def stop(worker: Worker) -> None:
    """Stop a render. Frames that are finished stay, so it can carry on later."""
    if worker.process.poll() is None:
        worker.process.terminate()
        try:
            worker.process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            worker.process.kill()


def clean_up(job: Job) -> None:
    """Delete a finished job's working copy of the scene, keeping its frames and log."""
    copy = Path(job.folder) / ".job" / "scene.blend"
    if job.folder and copy.exists():
        copy.unlink()




def can_draw() -> bool:
    """Whether this Blender can use EEVEE. Without a window that depends on the computer."""
    if not bpy.app.background:
        return True
    import gpu

    try:
        gpu.init()
    except (RuntimeError, SystemError):
        return False
    return True


def render_now(scene: Scene, target: Path, frames: tuple[int, int] | None) -> Result[tuple[Path, str]]:
    """Render a picture or a movie, and wait for it.

    Args:
        scene: The scene, or the edit.
        target: The file to write, without its ending.
        frames: The first and last frame of a movie, or None for one picture of the current frame.

    Returns:
        The file, and a remark when something had to be done another way.
    """
    render, images = scene.render, scene.render.image_settings
    kept = (render.engine, render.filepath, render.use_overwrite, scene.frame_start, scene.frame_end, images.media_type, images.file_format)
    remark = ""
    if render.engine != "CYCLES" and not can_draw():
        render.engine, remark = "CYCLES", "There's no graphics card here, so Cycles rendered this instead of EEVEE"
    ending = ".mp4" if frames else ".png"
    file = target.with_name(target.name + ending)
    file.parent.mkdir(parents=True, exist_ok=True)
    render.filepath, render.use_overwrite = str(file), True
    try:
        if frames:
            scene.frame_start, scene.frame_end = frames
            images.media_type = "VIDEO"
            render.ffmpeg.format, render.ffmpeg.codec = "MPEG4", "H264"
            render.ffmpeg.constant_rate_factor, render.ffmpeg.audio_codec = "HIGH", "AAC"
            bpy.ops.render.render(animation=True, scene=scene.name)
        else:
            images.media_type, images.file_format = "IMAGE", "PNG"
            bpy.ops.render.render(write_still=True, scene=scene.name)
    except (RuntimeError, TypeError) as error:
        return Err(Problem.UNAVAILABLE, f"Rendering didn't work: {error}")
    finally:
        render.engine, render.filepath, render.use_overwrite, scene.frame_start, scene.frame_end = kept[:5]
        images.media_type = kept[5]
        images.file_format = kept[6]
    return Ok((file, remark)) if file.exists() else Err(Problem.UNAVAILABLE, "Blender finished without writing a file")
