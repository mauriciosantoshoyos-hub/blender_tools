"""Everything the panels remember with the scene."""

from __future__ import annotations

from typing import Any

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty, PointerProperty, StringProperty
from bpy.types import AddonPreferences, Context, PropertyGroup, UILayout

from ..core.expressions import EXPRESSION_CONTROLS, change_expression, rename_expression
from ..core.mouth import CONTROLS, change_shape, clean_name, rename_shape
from ..core.project import Folders, Project
from ..core.result import Err, Ok
from ..core.scene import Sort
from ..core.story import TONES
from ..core.textures import SIZES
from ..core.weights import Match
from ..shell import expressing, lighting, storyboard, talking
from ..shell.common import Role, find_rig
from .base import change_project, home_folder, project_here
from .pictures import session

PACKAGE = __package__.rsplit(".", 1)[0] if __package__ else ""


def _brightness(self: Any) -> float:
    rig = lighting.find_light_rig(bpy.context)
    return float(rig.get("bt_brightness", 1.0)) if rig else 1.0


def _set_brightness(self: Any, value: float) -> None:
    rig = lighting.find_light_rig(bpy.context)
    if rig:
        lighting.set_brightness(rig, value)


def _warmth(self: Any) -> float:
    rig = lighting.find_light_rig(bpy.context)
    return float(rig.get("bt_warmth", 0.0)) if rig else 0.0


def _set_warmth(self: Any, value: float) -> None:
    rig = lighting.find_light_rig(bpy.context)
    if rig:
        lighting.set_warmth(rig, value)


def _panel_field(name: str, usual: object) -> tuple[Any, Any]:
    """Return the two functions that let a field show and change the storyboard panel on screen."""

    def get(self: Any) -> Any:
        scene = storyboard.board_scene()
        infos = scene.get("bt_panels", ()) if scene else ()
        index = storyboard.current_panel(scene) if scene else 0
        return infos[index][name] if index < len(infos) else usual

    def put(self: Any, value: Any) -> None:
        scene = storyboard.board_scene()
        if scene:
            index = storyboard.current_panel(scene)
            storyboard.set_info(scene, index, **{name: value})
            storyboard.go_to(scene, index)

    return get, put


def _shape_field(name: str, usual: object) -> tuple[Any, Any]:
    """Return the two functions that let a field show and change the mouth shape being edited."""

    def get(self: Any) -> Any:
        face = talking.face_for(bpy.context, self.voice_face)
        shape = talking.read_library(face).find(self.mouth_shape) if face else None
        return getattr(shape, name) if shape else usual

    def put(self: Any, value: Any) -> None:
        face, old = talking.face_for(bpy.context, self.voice_face), self.mouth_shape
        if face is None:
            return
        library = talking.read_library(face)
        if name != "name":
            changed = change_shape(library, old, **{name: value})
            if isinstance(changed, Ok):
                talking.write_library(face, changed.value)
            return
        renamed, new = rename_shape(library, old, value), clean_name(value) or old
        if isinstance(renamed, Ok) and isinstance(talking.write_library(face, renamed.value, {old: new}), Ok):
            self.mouth_shape = new

    return get, put


def _shape_control(name: str) -> Any:
    """Return a slider for one thing about the mouth shape being edited."""
    about, (get, put) = CONTROLS[name], _shape_field(name, 0.0)
    # Typing can go a little past what dragging offers, for faces that need it.
    return FloatProperty(name=about.label, description=about.tip, min=about.low * 2.0 - 0.5, max=about.high * 2.0, soft_min=about.low, soft_max=about.high, get=get, set=put)


_SHAPE_NAME = _shape_field("name", "")


def _expression_field(name: str, usual: object) -> tuple[Any, Any]:
    """Return the two functions that let a field show and change the expression being edited."""

    def rig() -> Any:
        found = find_rig(bpy.context, Role.CHARACTER)
        return found.value if isinstance(found, Ok) and expressing.has_expressions(found.value) else None

    def get(self: Any) -> Any:
        owner = rig()
        face = expressing.read_expressions(owner).find(self.expression) if owner else None
        return getattr(face, name) if face else usual

    def put(self: Any, value: Any) -> None:
        owner, old = rig(), self.expression
        if owner is None:
            return
        library = expressing.read_expressions(owner)
        if name != "name":
            changed = change_expression(library, old, **{name: value})
            if isinstance(changed, Ok):
                expressing.write_expressions(owner, changed.value)
            return
        renamed, new = rename_expression(library, old, value), clean_name(value) or old
        if isinstance(renamed, Ok) and isinstance(expressing.write_expressions(owner, renamed.value, {old: new}), Ok):
            self.expression = new

    return get, put


def _expression_control(name: str) -> Any:
    """Return a slider for one thing about the expression being edited."""
    about, (get, put) = EXPRESSION_CONTROLS[name], _expression_field(name, 0.0)
    return FloatProperty(name=about.label, description=about.tip, min=about.low * 2.0 - 0.5, max=about.high * 2.0, soft_min=about.low, soft_max=about.high, get=get, set=put)


_FACE_NAME, _FACE_USE = _expression_field("name", ""), _expression_field("use", "")


def _onion(self: Any, context: Context) -> None:
    scene = storyboard.board_scene()
    if scene:
        storyboard.set_onion(scene, self.onion)


_NAME, _SECONDS, _NOTE = _panel_field("name", ""), _panel_field("seconds", 2.0), _panel_field("note", "")
_MATCHES = (
    (Match.AUTO, "Best match", "Pick the most reliable way automatically"), (Match.ORDER, "Same mesh", "Match vertices by their number"),
    (Match.POSITION, "By position", "Match vertices that are in the same place"), (Match.SHAPE, "By shape", "Match meshes of different size and place"),
    (Match.UV, "By UV", "Match vertices with the same place on the texture"),
)


def _assistant(self: Any, context: Context) -> None:
    # Loaded here because the assistant's actions are made from the panels, which are made from these settings.
    from ..agent import live

    live.switch(self.assistant, home_folder())


class BT_Settings(PropertyGroup):
    """The panels' settings, saved with the scene."""

    tool: StringProperty(default="modeling")
    # The project this file was put in by hand, and where the file was at the time
    project: StringProperty()
    project_for: StringProperty()
    # Rigging
    fingers: BoolProperty(name="Fingers", description="Add controls for every finger", default=True)
    face: BoolProperty(name="Face", description="Add controls for the eyes and jaw", default=True)
    links: IntProperty(name="Links", description="How many controls a rope gets", default=8, min=2, max=64)
    weight_match: EnumProperty(name="Match", description="How saved weights are matched to a mesh", items=[(m.value, label, tip) for m, label, tip in _MATCHES])
    pose_amount: FloatProperty(name="Strength", description="How much of a saved pose to use", default=1.0, min=0.0, max=1.0, subtype="FACTOR")
    path_frames: IntProperty(name="Frames", description="How long the drive takes", default=120, min=2, max=100000)
    softness: FloatProperty(name="Softness", description="How much the body leans and bounces", default=0.5, min=0.0, max=1.0, subtype="FACTOR")
    # Animation
    clean: FloatProperty(name="Cleanup", description="From lossless on the left to bold on the right", default=0.2, min=0.0, max=1.0, subtype="FACTOR")
    travel: BoolProperty(name="Move forward", description="Travel through the scene instead of staying on the spot", default=False)
    pace: FloatProperty(name="Speed", description="1 is the usual speed", default=1.0, min=0.25, max=4.0)
    # Voice to mouth shapes
    voice_file: StringProperty(name="Recording", description="The WAV file to speak")
    voice_face: PointerProperty(name="Face", description="Who speaks", type=bpy.types.Object, poll=lambda self, obj: talking.is_face(obj))
    voice_start: IntProperty(name="Starts on frame", description="Where in time the recording goes", default=1)
    voice_strength: FloatProperty(name="Strength", description="1 is normal speech. Lower mumbles, higher overdoes it", default=1.0, min=0.1, max=2.0, subtype="FACTOR")
    mouth_shape: StringProperty()
    mouth_name: StringProperty(name="Name", description="What this mouth shape is called", get=_SHAPE_NAME[0], set=_SHAPE_NAME[1])
    mouth_drop: _shape_control("drop")
    mouth_wide: _shape_control("wide")
    mouth_up: _shape_control("up")
    mouth_down: _shape_control("down")
    mouth_lift: _shape_control("lift")
    mouth_push: _shape_control("push")
    mouth_tuck: _shape_control("tuck")
    mouth_tongue: _shape_control("tongue")
    # Expressions
    expression: StringProperty()
    expression_name: StringProperty(name="Name", description="What this expression is called", get=_FACE_NAME[0], set=_FACE_NAME[1])
    expression_use: StringProperty(name="When", description="When to use it. It's shown under the picture", get=_FACE_USE[0], set=_FACE_USE[1])
    expression_amount: FloatProperty(name="Strength", description="How strong the expression is", default=1.0, min=0.0, max=2.0, soft_max=1.0, subtype="FACTOR")
    expression_frames: IntProperty(name="Takes", description="How many frames the face takes to change", default=6, min=0, max=500)
    expression_lift: _expression_control("lift")
    expression_wide: _expression_control("wide")
    expression_drop: _expression_control("drop")
    expression_up: _expression_control("up")
    expression_down: _expression_control("down")
    expression_push: _expression_control("push")
    expression_inner: _expression_control("inner")
    expression_outer: _expression_control("outer")
    expression_knit: _expression_control("knit")
    expression_lids: _expression_control("lids")
    expression_squint: _expression_control("squint")
    # Lights and cameras
    brightness: FloatProperty(name="Brightness", description="Brightness of the whole light rig", min=0.01, max=20.0, soft_max=4.0, get=_brightness, set=_set_brightness)
    warmth: FloatProperty(name="Warmth", description="Cooler to warmer, for the whole light rig", min=-1.0, max=1.0, get=_warmth, set=_set_warmth)
    move_frames: IntProperty(name="Length", description="How many frames the camera moves for", default=96, min=2, max=100000)
    # Effects
    effect_amount: FloatProperty(name="Amount", description="How much of it there is", default=1.0, min=0.05, max=20.0, soft_max=4.0)
    effect_speed: FloatProperty(name="Speed", description="How fast it moves", default=1.0, min=0.0, max=20.0, soft_max=4.0)
    effect_size: FloatProperty(name="Size", description="How big each bit is", default=1.0, min=0.05, max=20.0, soft_max=4.0)
    # Shaders and textures
    shader_layer: IntProperty(default=0, min=0)
    texture_size: EnumProperty(name="Size", description="Width and height of baked images", items=[(key, key, f"{pixels} pixels") for key, pixels in SIZES.items()], default="2K")
    box_map: BoolProperty(name="No UVs needed", description="Wrap images around from all sides", default=False)
    repeat: FloatProperty(name="Repeat", description="How many times the images repeat", default=1.0, min=0.01, max=100.0)
    # Modeling
    findings: StringProperty()
    # Scene
    scene_sort: EnumProperty(name="Sort", items=[(Sort.NAME.value, "Name", "Alphabetical, with numbers in order"), (Sort.SIZE.value, "Size", "Biggest first"), (Sort.HEAVY.value, "Faces", "Heaviest first")])
    scene_words: StringProperty(name="Find", description="Only show things with these words in their name", options={"TEXTEDIT_UPDATE"})
    scene_group: StringProperty(default="character")
    scene_page: IntProperty(default=0, min=0)
    # Library
    library_words: StringProperty(name="Find", description="Search by name or kind", options={"TEXTEDIT_UPDATE"})
    library_kind: StringProperty(default="")
    library_page: IntProperty(default=0, min=0)
    # Storyboard
    panel_name: StringProperty(name="Shot", get=_NAME[0], set=_NAME[1])
    panel_seconds: FloatProperty(name="Seconds", description="How long this panel stays up", min=0.1, max=600.0, get=_SECONDS[0], set=_SECONDS[1])
    panel_note: StringProperty(name="Note", description="What happens in this shot", get=_NOTE[0], set=_NOTE[1])
    pen: FloatProperty(name="Pen", description="Line thickness", default=0.004, min=0.0005, max=0.05, precision=4)
    tone: EnumProperty(name="Tone", items=[(key, label, label) for key, (label, _) in TONES.items()])
    onion: BoolProperty(name="Ghost", description="Faintly show the panel before", default=False, update=_onion)
    # Editor and render
    crossfade: IntProperty(name="Crossfade", description="Frames that clips overlap by; 0 for straight cuts", default=0, min=0, max=500)
    render_queue: StringProperty()
    # Export
    concerns: StringProperty()


def _project_field(name: str) -> tuple[Any, Any]:
    """Return the two functions that let a field show and change one of the open project's settings."""
    folder = name in Folders.__slots__

    def get(self: Any) -> Any:
        place = project_here(bpy.context)
        project = place.project if place else Project("")
        return getattr(project.folders if folder else project, name)

    def put(self: Any, value: Any) -> None:
        done = change_project(bpy.context, {"folders": {name: value}} if folder else {name: value})
        session().complaint = done.message if isinstance(done, Err) else ""

    return get, put


_TITLE, _TRACKER, _RATE, _WIDTH, _HEIGHT, _OWN = (_project_field(n) for n in ("name", "tracker", "fps", "width", "height", "own_library"))
_SCENES, _RENDERS, _EXPORTS, _TEXTURES, _CACHES = (_project_field(n) for n in Folders.__slots__)
_INSIDE = "Inside the project's folder, or a whole path to somewhere else"


class BT_Project(PropertyGroup):
    """The open project's settings.

    They're kept in the project's own file and not in the scene. That's why
    they hang from the window: Blender's undo only covers the scene, and
    would otherwise get steps that take nothing back.
    """

    name: StringProperty(name="Name", description="What the project is called", get=_TITLE[0], set=_TITLE[1])
    tracker: StringProperty(name="Tracking page", description="The web page where this project's work is tracked", get=_TRACKER[0], set=_TRACKER[1])
    fps: FloatProperty(name="Frames per second", min=1.0, max=240.0, precision=3, step=100, get=_RATE[0], set=_RATE[1])
    width: IntProperty(name="Width", description="Pixels across", min=4, max=65536, subtype="PIXEL", get=_WIDTH[0], set=_WIDTH[1])
    height: IntProperty(name="Height", description="Pixels down", min=4, max=65536, subtype="PIXEL", get=_HEIGHT[0], set=_HEIGHT[1])
    own_library: BoolProperty(
        name="Its own library", description="Keep what you save from the tools in this project, instead of in the library every project shares", get=_OWN[0], set=_OWN[1])
    scenes: StringProperty(name="Scenes", description=_INSIDE, get=_SCENES[0], set=_SCENES[1])
    renders: StringProperty(name="Renders", description=_INSIDE, get=_RENDERS[0], set=_RENDERS[1])
    exports: StringProperty(name="Exports", description=_INSIDE, get=_EXPORTS[0], set=_EXPORTS[1])
    textures: StringProperty(name="Textures", description=_INSIDE, get=_TEXTURES[0], set=_TEXTURES[1])
    caches: StringProperty(name="Caches", description=_INSIDE, get=_CACHES[0], set=_CACHES[1])


class BT_Preferences(AddonPreferences):
    """Where things are kept."""

    bl_idname = PACKAGE
    library: StringProperty(name="Library folder", description="Leave empty for the usual place", subtype="DIR_PATH")
    renders: StringProperty(name="Render folder", description="For files that aren't in a project. Leave empty to render next to the file", subtype="DIR_PATH")
    sidebar: BoolProperty(name="Show the tools in the sidebars too", description="The window has everything. This also puts it in the 3D view's sidebar, and in the curve, key and film editors", default=False)
    assistant: BoolProperty(
        name="Let an AI assistant use the tools", default=False, update=_assistant,
        description="Programs on this computer can then use every tool in this window. They can't run code, and nothing is open to other computers")

    def draw(self, context: Context) -> None:
        """Draw the preferences."""
        layout: UILayout = self.layout
        layout.use_property_split = True
        layout.prop(self, "library")
        layout.prop(self, "renders")
        layout.prop(self, "sidebar")
        layout.prop(self, "assistant")


CLASSES = (BT_Settings, BT_Project, BT_Preferences)


def register() -> None:
    """Add the settings to every scene, and the open project's to the window."""
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Scene.bt = PointerProperty(type=BT_Settings)
    bpy.types.WindowManager.bt_project = PointerProperty(type=BT_Project)


def unregister() -> None:
    """Take the settings away again."""
    del bpy.types.Scene.bt, bpy.types.WindowManager.bt_project
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
