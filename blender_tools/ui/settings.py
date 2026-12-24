"""Everything the panels remember with the scene."""

from __future__ import annotations

from typing import Any

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty, PointerProperty, StringProperty
from bpy.types import AddonPreferences, Context, PropertyGroup, UILayout

from ..core.scene import Sort
from ..core.story import TONES
from ..core.textures import SIZES
from ..core.weights import Match
from ..shell import lighting, storyboard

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
    from .base import home_folder

    live.switch(self.assistant, home_folder())


class BT_Settings(PropertyGroup):
    """The panels' settings, saved with the scene."""

    tool: StringProperty(default="modeling")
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


class BT_Preferences(AddonPreferences):
    """Where things are kept."""

    bl_idname = PACKAGE
    library: StringProperty(name="Library folder", description="Leave empty for the usual place", subtype="DIR_PATH")
    renders: StringProperty(name="Render folder", description="Leave empty to render next to the project", subtype="DIR_PATH")
    assistant: BoolProperty(
        name="Let an AI assistant use the tools", default=False, update=_assistant,
        description="Programs on this computer can then use every tool in this window. They can't run code, and nothing is open to other computers")

    def draw(self, context: Context) -> None:
        """Draw the preferences."""
        layout: UILayout = self.layout
        layout.use_property_split = True
        layout.prop(self, "library")
        layout.prop(self, "renders")
        layout.prop(self, "assistant")


CLASSES = (BT_Settings, BT_Preferences)


def register() -> None:
    """Add the settings to every scene."""
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Scene.bt = PointerProperty(type=BT_Settings)


def unregister() -> None:
    """Take the settings away again."""
    del bpy.types.Scene.bt
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
