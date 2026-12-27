"""The editor: put footage, renders and live scenes on a timeline and cut them together."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import bpy
from bpy.types import Scene, Strip

from ..core.edit import Clip, CutList, Media, Source, end_to_end, group_files, overlaps
from ..core.result import Err, Ok, Problem, Result
from .curve_tools import curves_of
from .storyboard import board_scene, read_board

SCENE = "Edit"
PICTURES = frozenset({"IMAGE", "MOVIE", "SCENE", "META", "COLOR"})
_SOUND_TRACK, _TITLE_TRACK, _FADE_TRACK = 1, 6, 5
_KIND = {"MOVIE": Source.MOVIE, "SCENE": Source.SCENE, "SOUND": Source.SOUND}


def edit_scene() -> Scene | None:
    """Return the edit's scene, or None when there isn't one."""
    return next((s for s in bpy.data.scenes if s.get("bt_edit")), None)


def make_edit(like: Scene) -> Scene:
    """Return the edit's scene, making it the first time with another scene's size and speed."""
    known = edit_scene()
    if known:
        return known
    scene = bpy.data.scenes.new(SCENE)
    scene["bt_edit"] = True
    render, source = scene.render, like.render
    render.resolution_x, render.resolution_y, render.fps, render.fps_base = source.resolution_x, source.resolution_y, source.fps, source.fps_base
    # What comes in is finished already, so no second film look goes on top.
    scene.view_settings.view_transform = "Standard"
    scene.sequence_editor_create()
    return scene


def pictures(scene: Scene) -> tuple[Strip, ...]:
    """Return the clips that show a picture, in time order."""
    editor = scene.sequence_editor
    strips = [s for s in editor.strips if s.type in PICTURES] if editor else []
    return tuple(sorted(strips, key=lambda s: (s.left_handle, s.channel)))


def _after(scene: Scene) -> int:
    return max((s.right_handle for s in pictures(scene)), default=1)


def look_in(folder: Path) -> tuple[Media, ...]:
    """Return the media in a folder, with numbered images grouped into sequences."""
    return group_files(p.name for p in folder.iterdir() if p.is_file()) if folder.is_dir() else ()


def add_media(scene: Scene, folder: Path, media: Media, start: int | None = None) -> Strip:
    """Put a sequence, still, movie or sound at the end of the edit.

    Args:
        scene: The edit's scene.
        folder: Where the files are.
        media: What to add.
        start: The frame to put it on; right after the last clip when left out.
    """
    first = folder / media.files[0]
    at = _after(scene) if start is None else start
    strips = scene.sequence_editor.strips
    if media.source is Source.SOUND:
        return strips.new_sound(media.name, str(first), _SOUND_TRACK, 1 if start is None else start)
    if media.source is Source.MOVIE:
        strip = strips.new_movie(media.name, str(first), 2, at, fit_method="FIT")
    else:
        strip = strips.new_image(media.name, str(first), 2, at, fit_method="FIT")
        for name in media.files[1:]:
            strip.elements.append(name)
        if media.source is Source.IMAGE:
            strip.right_handle = at + round(scene.render.fps * 3)
    _fit_range(scene)
    return strip


def add_scene(scene: Scene, source: Scene, start: int | None = None) -> Result[Strip]:
    """Put a Blender scene in the edit, live: changes to it show up straight away.

    Args:
        scene: The edit's scene.
        source: The scene to show.
        start: The frame to put it on; right after the last clip when left out.
    """
    if source == scene:
        return Err(Problem.INVALID_INPUT, "An edit can't contain itself")
    if source.camera is None:
        return Err(Problem.INVALID_INPUT, f"{source.name} needs a camera first")
    strip = scene.sequence_editor.strips.new_scene(source.name, source, 2, _after(scene) if start is None else start)
    _fit_range(scene)
    return Ok(strip)


def add_storyboard(scene: Scene) -> Result[int]:
    """Put every storyboard panel in the edit as its own live clip, for an instant animatic."""
    board = board_scene()
    if board is None:
        return Err(Problem.NOT_FOUND, "There's no storyboard yet")
    begins, at = [int(f) for f in board["bt_starts"]], _after(scene)
    for panel, first, after in zip(read_board(board).panels, begins, begins[1:], strict=False):
        strip = scene.sequence_editor.strips.new_scene(panel.name, board, 2, at)
        _trim(strip, at, first - 1, after - first)
        at += after - first
    _fit_range(scene)
    return Ok(len(begins) - 1)


def _trim(strip: Strip, start: int, offset: int, length: int) -> None:
    """Show only part of a strip, beginning at a frame."""
    strip.content_start = start - offset
    strip.left_handle = start
    strip.right_handle = start + length


def swap_in_render(scene: Scene, strip: Strip, folder: Path) -> Result[Strip]:
    """Replace a clip with rendered frames, keeping its place, its length, its fades and what's heard in it.

    Args:
        scene: The edit's scene.
        strip: The clip to replace, such as a storyboard panel or a live scene.
        folder: The folder of rendered frames.
    """
    found = [m for m in look_in(folder) if m.source in {Source.SEQUENCE, Source.MOVIE}]
    if not found:
        return Err(Problem.NOT_FOUND, "There's no image sequence or movie in that folder")
    start, end, track, name = strip.left_handle, strip.right_handle, strip.channel, strip.name
    see_through, blend, source, began = _fade_keys(scene, strip), strip.blend_type, strip.scene if strip.type == "SCENE" else None, strip.content_start
    _drop_fades(scene, (strip,))
    scene.sequence_editor.strips.remove(strip)
    new = add_media(scene, folder, found[0], start)
    new.channel, new.name = track, name
    if new.right_handle > end:
        new.right_handle = end
    new.blend_type = blend
    for frame, value in see_through:
        new.blend_alpha = value
        new.keyframe_insert("blend_alpha", frame=frame)
    if source:
        # Frames are silent, so what the scene was playing comes along as clips of its own.
        _bring_sounds(scene, source, round(began) - source.frame_start, start, end)
    return Ok(new)


def _fade_keys(scene: Scene, strip: Strip) -> tuple[tuple[int, float], ...]:
    """Return when a clip fades: frames, and how solid it is there."""
    path = strip.path_from_id("blend_alpha")
    return tuple((round(k.co.x), float(k.co.y)) for c in curves_of(scene) if c.data_path == path for k in c.keyframe_points)


def _bring_sounds(scene: Scene, source: Scene, shift: int, start: int, end: int) -> None:
    """Copy the sounds of a scene to the edit.

    Args:
        scene: The edit's scene.
        source: The scene whose sounds to copy.
        shift: How many frames later the scene plays in the edit.
        start: The first frame of the clip. Nothing is heard before it.
        end: The frame after its last one.
    """
    editor = source.sequence_editor
    for sound in [s for s in editor.strips if s.type == "SOUND" and s.sound] if editor else ():
        if sound.right_handle + shift <= start or sound.left_handle + shift >= end:
            continue
        copy = scene.sequence_editor.strips.new_sound(sound.name, sound.sound.filepath, _SOUND_TRACK, round(sound.content_start) + shift)
        copy.left_handle, copy.right_handle = max(sound.left_handle + shift, start), min(sound.right_handle + shift, end)
        copy.volume, copy.pan = sound.volume, sound.pan


def _drop_fades(scene: Scene, touching: Sequence[Strip] = ()) -> None:
    """Remove crossfades: all of them, or only those that use some clips."""
    strips = scene.sequence_editor.strips
    for fade in [s for s in strips if s.type in {"CROSS", "GAMMA_CROSS"}]:
        if not touching or fade.input_1 in touching or fade.input_2 in touching:
            strips.remove(fade)


def close_gaps(scene: Scene, overlap: int) -> Result[int]:
    """Line every clip up with no gaps, with a crossfade between them if wanted.

    Args:
        scene: The edit's scene.
        overlap: Length of each crossfade in frames, or 0 for straight cuts.

    Returns:
        How many clips were lined up.
    """
    strips = pictures(scene)
    if not strips:
        return Err(Problem.NOT_FOUND, "Add some clips first")
    _drop_fades(scene)
    clips = tuple(_clip(s) for s in strips)
    placed = end_to_end(clips, 1, overlap)
    # First everything moves out of the way, so no two clips bump into each other.
    parking = max(s.right_handle for s in strips) + sum(c.end - c.start for c in clips) + 1000
    for index, strip in enumerate(strips):
        strip.channel = 10 + index % 100
        strip.content_start += parking
    for strip, clip in zip(strips, placed, strict=True):
        strip.content_start += clip.start - strip.left_handle
        strip.channel = clip.track + 1
    for first, second, start, end in overlaps(placed):
        fade = scene.sequence_editor.strips.new_effect(
            "Crossfade", "GAMMA_CROSS", _FADE_TRACK, start, length=end - start, input1=strips[first], input2=strips[second]
        )
        fade.use_default_fade = True
    _fit_range(scene)
    return Ok(len(strips))


def _fit_range(scene: Scene) -> None:
    scene.frame_start, scene.frame_end = 1, max(2, _after(scene) - 1)


def move_clip(scene: Scene, strip: Strip, by: int, overlap: int) -> Result[int]:
    """Swap a clip with its neighbour, then close the gaps."""
    order = list(pictures(scene))
    index = order.index(strip)
    target = min(max(index + by, 0), len(order) - 1)
    if target == index:
        return Ok(0)
    order.insert(target, order.pop(index))
    _drop_fades(scene)
    parking = max(s.right_handle for s in order) + 1000
    for place, item in enumerate(order):
        item.channel = 10 + place % 100
        item.content_start += parking - item.left_handle
        parking += item.right_handle - item.left_handle + 1
    return close_gaps(scene, overlap)


def fade_ends(scene: Scene, frames: int) -> Result[str]:
    """Fade the edit in from black and out to black."""
    strips = pictures(scene)
    if not strips:
        return Err(Problem.NOT_FOUND, "Add some clips first")
    for strip, begin, end, values in (
        (strips[0], strips[0].left_handle, strips[0].left_handle + frames, (0.0, 1.0)),
        (strips[-1], strips[-1].right_handle - frames, strips[-1].right_handle, (1.0, 0.0)),
    ):
        strip.blend_type = "ALPHA_OVER"
        for frame, value in zip((begin, end), values, strict=True):
            strip.blend_alpha = value
            strip.keyframe_insert("blend_alpha", frame=frame)
    return Ok("The edit fades in and out")


def add_title(scene: Scene, text: str, start: int, length: int) -> Strip:
    """Put a title over the edit."""
    strip = scene.sequence_editor.strips.new_effect("Title", "TEXT", _TITLE_TRACK, start, length=length)
    strip.text, strip.font_size = text, max(24.0, scene.render.resolution_y * 0.075)
    strip.location, strip.anchor_x, strip.anchor_y, strip.alignment_x = (0.5, 0.14), "CENTER", "CENTER", "CENTER"
    strip.use_shadow, strip.blend_type = True, "ALPHA_OVER"
    ease = max(1, min(10, length // 4))
    for frame, value in ((start, 0.0), (start + ease, 1.0), (start + length - ease, 1.0), (start + length, 0.0)):
        strip.blend_alpha = value
        strip.keyframe_insert("blend_alpha", frame=frame)
    return strip


def _clip(strip: Strip) -> Clip:
    source, path, files = _KIND.get(strip.type, Source.SEQUENCE), "", ()
    if strip.type == "IMAGE":
        path, files = strip.directory, tuple(e.filename for e in strip.elements)
        source = Source.SEQUENCE if len(files) > 1 else Source.IMAGE
    elif strip.type == "MOVIE":
        path = strip.filepath
    elif strip.type == "SOUND":
        path = strip.sound.filepath if strip.sound else ""
    elif strip.type == "SCENE":
        path = strip.scene.name if strip.scene else ""
    start = int(strip.left_handle)
    return Clip(strip.name, source, path, start, int(strip.right_handle), round(start - strip.content_start), strip.channel, files)


def read_cuts(scene: Scene) -> CutList:
    """Return the whole edit as plain data."""
    strips = scene.sequence_editor.strips if scene.sequence_editor else ()
    clips = tuple(_clip(s) for s in strips if s.type in {"IMAGE", "MOVIE", "SCENE", "SOUND"})
    fades = [s.right_handle - s.left_handle for s in strips if s.type in {"CROSS", "GAMMA_CROSS"}]
    return CutList(float(scene.render.fps), tuple(sorted(clips, key=lambda c: (c.start, c.track))), int(max(fades, default=0)))


def write_cuts(scene: Scene, cuts: CutList) -> Result[str]:
    """Rebuild an edit from saved data, replacing what's on the timeline.

    Clips whose files or scenes are gone are skipped and counted.
    """
    ready = [c for c in cuts.clips if _there(c)]
    if not ready:
        return Err(Problem.NOT_FOUND, "None of this edit's files or scenes can be found")
    strips = scene.sequence_editor.strips
    # Blender removes a fade together with either of its clips, so fades go first.
    _drop_fades(scene)
    for strip in tuple(strips):
        strips.remove(strip)
    for clip in ready:
        strip = _make(scene, clip)
        _trim(strip, clip.start, clip.offset, clip.end - clip.start)
        strip.channel, strip.name = clip.track, clip.name
    if cuts.fade:
        close_gaps(scene, cuts.fade)
    _fit_range(scene)
    skipped = len(cuts.clips) - len(ready)
    return Ok(f"{len(ready)} clips loaded" + (f", {skipped} missing" if skipped else ""))


def _there(clip: Clip) -> bool:
    if clip.source is Source.SCENE:
        return clip.path in bpy.data.scenes
    path = Path(bpy.path.abspath(clip.path))
    return (path / clip.files[0]).exists() if clip.files else path.exists()


def _make(scene: Scene, clip: Clip) -> Strip:
    strips, path = scene.sequence_editor.strips, Path(bpy.path.abspath(clip.path))
    if clip.source is Source.SCENE:
        return strips.new_scene(clip.name, bpy.data.scenes[clip.path], clip.track, clip.start)
    if clip.source is Source.MOVIE:
        return strips.new_movie(clip.name, str(path), clip.track, clip.start, fit_method="FIT")
    if clip.source is Source.SOUND:
        return strips.new_sound(clip.name, str(path), clip.track, clip.start)
    strip = strips.new_image(clip.name, str(path / clip.files[0]), clip.track, clip.start, fit_method="FIT")
    for name in clip.files[1:]:
        strip.elements.append(name)
    return strip
