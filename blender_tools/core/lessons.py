"""The tutorial: a short film called The Light Delivery, made one small step at a time.

Every lesson says what to do and why, and also carries the steps an assistant
would take. "Show me" runs those steps, a new chapter can start from them, and
the example project is built from them. So what's taught, what's shown and
what's in the example can't drift apart.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from .codec import Json

type Do = Mapping[str, Json]

FILM = "The Light Delivery"
# Words that stand for something only known when a step runs: the project's folder, and files that come with the tools.
FOLDER, VOICE, SKETCH, EVERYTHING, SCENE = "@folder", "@keeper.wav", "@storyboard", "@everything", "@scene"


@dataclass(frozen=True, slots=True)
class Lesson:
    """One step of the tutorial.

    `done` says how to tell that it's been done, as a kind of check and what
    it's about. Empty means only the reader can tell.
    """

    title: str
    tool: str
    text: str
    show: tuple[Do, ...] = ()
    done: str = ""


@dataclass(frozen=True, slots=True)
class Chapter:
    """A part of the tutorial that leaves something finished behind."""

    key: str
    title: str
    about: str
    lessons: tuple[Lesson, ...]


@dataclass(frozen=True, slots=True)
class Spot:
    """Where the reader is. `finished` holds the chapters that were done, and `on` whether the tutorial is showing."""

    chapter: str = ""
    lesson: int = 0
    finished: tuple[str, ...] = ()
    on: bool = False


def _do(name: str, /, **args: Json) -> Do:
    return {"do": name, **args}


def _paint(shader: str, *things: str) -> Do:
    return _do("shader", shader=shader, select=list(things))


def _cam(name: str, frame: int, things: Sequence[str], around: float, up: float, covers: float, aim: float, lens: float, blur: float, move: Mapping[str, Json], frames: int) -> tuple[Do, ...]:
    """Return the steps that add a camera with an exact framing, and cut to it."""
    shot: Do = {"label": name, "covers": covers, "aim": aim, "around": around, "up": up, "lens": lens, "blur": blur}
    return (
        _do("write", kind="camera_rig", name=name, data={"shot": shot, "move": {"label": "Still", **move}, "frames": frames}, select=list(things), frame=frame),
        _do("film_with", rig=f"{name} Rig", cut=True, frame=frame),
    )


def _reach(frame: int, held: float, to: Sequence[float]) -> Do:
    """Return the step that keys the keeper's right hand at a place, with her arm on IK or not."""
    return _do("pose", rig="Keeper Rig", bones={"root": {"settings": {"arm_ik.R": held}}, "hand_ik.R": {"to": list(to)}}, key=True, frame=frame)


# Frame, then how far her head nods, turns and tilts.
_LOOKS = ((1, (0, -30, 0)), (60, (4, -18, 0)), (100, (14, -26, 0)), (132, (12, -24, 0)), (142, (2, -22, 0)), (160, (8, -20, 4)), (176, (2, 0, 0)), (262, (0, 4, 0)), (284, (-14, 30, 0)), (361, (-14, 34, 0)))
KEEPER, CAR, LID = "Keeper Rig", "Car Rig", "Lid Rig"
_CAR_PARTS = ("Body", "Cabin", "Wheel FL", "Wheel FR", "Wheel RL", "Wheel RR")
_PINES = ((-4.4, 4.6, 1.0), (-3.0, 5.7, 1.15), (5.0, 4.4, 1.1), (-6.0, 2.4, 0.8), (6.3, 1.2, 0.9), (4.9, 5.9, 0.85))

PROJECT = Chapter("project", "A home for the film", "Start a project, so everything lands in one place", (
    Lesson("Welcome", "project",
           "You're going to make a short film. A little red car brings a chest to a dark lighthouse, and there's a light inside. Do each step "
           "yourself, or press “Show me” and watch it happen. Undo takes back either one."),
    Lesson("Clear the stage", "project",
           "Blender opens with a cube, a lamp and a camera. Move the mouse over the 3D view, press A to select them all, then X to delete them.",
           (_do("remove", things=EVERYTHING),), "empty"),
    Lesson("Choose a folder", "project",
           "Press “Choose a folder” and make a new one, such as Light Delivery. From now on renders, exports and textures go there by "
           "themselves.",
           (_do("project_open", directory=FOLDER),), "project"),
    Lesson("The shape of the picture", "project",
           "Under “Picture”, type 2048 and 858, the wide shape of cinema. Keep 24 frames per second and press “Use in this scene”. Then set the "
           "timeline's end to 360, which is 15 seconds.",
           (_do("project_set", name=FILM, width=2048, height=858, fps=24), _do("project_fit"), _do("frames", first=1, last=360)), "fits"),
    Lesson("A tracking page", "project",
           "Do you follow your work on a board or an issue list? Paste its address in “Tracking page”, and “Open” takes you there. No board? "
           "Just press “Next”."),
    Lesson("Its own library", "project",
           "Open “Folders” and tick “Its own library”. What you save from any tool then stays with this film, so the whole folder can be shared "
           "or moved.",
           (_do("project_set", own_library=True),), "own_library"),
    Lesson("Save the scene", "project",
           "Press “Save this scene in the project” and call it light delivery. It shows up under “Scenes”, one click away.",
           (_do("project_save", name=SCENE),), "saved"),
))

STORY = Chapter("story", "The story in four drawings", "Plan the shots before building anything", (
    Lesson("Open the storyboard", "storyboard",
           "Press “Start a storyboard”. The view turns into a sheet of paper. Stick figures are fine. This is only for finding out which shots "
           "you need.",
           (_do("board_open"),), "board"),
    Lesson("Draw four shots", "storyboard",
           "Draw one shot on each panel, and press “New panel” between them: the car arrives, the chest opens, the keeper speaks, the lighthouse "
           "shines. “Show me” draws a set to compare with.",
           (_do("draw", panels=SKETCH, add=False),), "panels:4"),
    Lesson("Time them", "storyboard",
           "Give the panels their “Seconds”: 4, 3, 4 and 4. Press Space to play. If it already feels like a film, the timing is right. Changing "
           "it now is free. Later it takes days.",
           (), "panels:4"),
    Lesson("Back to the scene", "storyboard",
           "Press “Back to the scene”. The storyboard stays in this file, so you can look at it whenever you like.",
           (_do("board_close"),), "no_board"),
))

SET = Chapter("set", "An island and a lighthouse", "Build the place where it happens", (
    Lesson("The island", "modeling",
           "Open “Start from” and press “Island”. Everything there is ready to rig and paint. The island's flat top is at height zero, so "
           "whatever you add stands on it.",
           (_do("starter", starter="island"),), "thing:Island"),
    Lesson("The sea", "modeling",
           "Press Shift+A over the view, then Mesh > Plane. Press S, type 200 and Enter to make it huge. Then G, Z, -0.9 and Enter to lower it. "
           "Press F2 and call it Sea.",
           (_do("shape", shape="floor", size=[400, 400, 1], at=[0, 0, -0.9], name="Sea"),), "thing:Sea"),
    Lesson("The lighthouse", "modeling",
           "Press “Lighthouse” under “Start from”. While it's still selected, press G and move it to the back of the island. Numpad 7 looks down "
           "from above.",
           (_do("starter", starter="lighthouse"), _do("place", at=[1.2, 3.4, 0])), "thing:Tower"),
    Lesson("Trees", "modeling",
           "Add a “Pine tree” and move it to the edge. For more, press Alt+D: those copies share one shape, so they stay light. S makes one "
           "smaller. Uneven sizes and gaps look natural.",
           (_do("starter", starter="pine"), _do("place", things=["Trunk", "Branches"], at=[*_PINES[0][:2], 0]),
            *(step for i, (x, y, size) in enumerate(_PINES[1:]) for step in (
                _do("copy", things=["Trunk", "Branches"], step=[x - _PINES[0][0], y - _PINES[0][1], 0], turn=[0, 0, 50 * (i + 1)]), _do("place", size=[size] * 3)))),
           "things:Branches:3"),
    Lesson("Check for problems", "modeling",
           "Click the island and press “Check”. It looks for holes, flipped faces, doubled points and more, and says what each one means. “Fix "
           "all” repairs them. Do this with anything you download.",
           (_do("check", select=["Island"]),), "checked"),
    Lesson("Tidy up", "scene",
           "Press “Tidy up”. Everything goes into a collection for its kind. You can also hide, lock or stop rendering a whole kind at once "
           "here, which helps as the scene grows.",
           (_do("scene_tidy"),), "tidy"),
))

COLOR = Chapter("color", "Color and materials", "Make rock, water, paint and light out of layers", (
    Lesson("Grass", "shaders",
           "Click the island, then press “Grass”. These materials are calculated and aren't photos, so they never get blurry and they fit any "
           "size.",
           (_paint("grass", "Island"),), "material:Grass"),
    Lesson("Sea water", "shaders",
           "Click the sea and press “Sea water”. Patterns grow with the thing they're on, and this sea is huge. So open its layers, turn “Scale” "
           "up to 200 and “Bump” down to 0.02.",
           (_do("write", kind="shader", name="Night sea", select=["Sea"], data={
               "label": "Night sea",
               "layers": [
                   {"name": "Deep", "pattern": "clouds", "place": "all", "color": [0.003, 0.03, 0.06], "second": [0.001, 0.01, 0.022], "dials": {"Rough": 0.12, "Scale": 60.0, "Bump": 0.02}},
                   {"name": "Ripples", "pattern": "clouds", "place": "pattern", "color": [0.01, 0.10, 0.16], "second": [0.004, 0.04, 0.08],
                    "dials": {"Rough": 0.16, "Scale": 200.0, "Warp": 0.8, "Spread": 0.42, "Soft": 0.6, "Amount": 0.6, "Bump": 0.012}},
               ], "finish": {"IOR": 1.33, "Coat Weight": 0.4, "Coat Roughness": 0.08}}),), "painted:Sea"),
    Lesson("Stripes for the tower", "shaders",
           "Click the tower and press “Candy stripe”. Then open its “Stripes” layer and drag “Scale” down until the stripes are broad.",
           (_paint("candy", "Tower"), _do("write", kind="shader", name="Tower stripes", select=["Tower"], data={
               "label": "Tower stripes",
               "layers": [
                   {"name": "Paint", "pattern": "plain", "place": "all", "color": [0.86, 0.80, 0.70], "second": [0.86, 0.80, 0.70], "dials": {"Rough": 0.4}},
                   {"name": "Stripes", "pattern": "stripes", "place": "pattern", "color": [0.62, 0.02, 0.03], "second": [0.5, 0.015, 0.025],
                    "dials": {"Rough": 0.38, "Scale": 0.85, "Spread": 0.5, "Soft": 0.03}},
                   {"name": "Weather", "pattern": "clouds", "place": "cavities", "color": [0.12, 0.08, 0.06], "second": [0.05, 0.04, 0.04],
                    "dials": {"Rough": 0.9, "Scale": 7.0, "Spread": 0.35, "Soft": 0.7, "Amount": 0.6}},
               ], "finish": {"Coat Weight": 0.3, "Coat Roughness": 0.2}})), "painted:Tower"),
    Lesson("The other parts", "shaders",
           "Give the roof “Copper”, the gallery “Brushed steel”, the base “Concrete” and the door “Oak”. A model in parts, each with its own "
           "material, looks real long before it has any detail.",
           (_paint("copper", "Roof"), _paint("brushed_steel", "Gallery"), _paint("concrete", "Base"), _paint("oak", "Door")), "painted:Roof"),
    Lesson("Things that shine", "shaders",
           "Give the lamp at the top and the windows “Warm light”, and the two beams “Light beam”. The beam has a black layer called “Fade”, "
           "away from the middle, so it dies out in the dark.",
           (_paint("lamp", "Lamp", "Windows"), _paint("beam", "Beam")), "material:Light beam"),
    Lesson("Snow on the pines", "shaders",
           "Give the trunks “Oak” and the branches “Grass”. Then press “Add a layer” for the branches, pick “Clouds” and choose “On top”. Make "
           "both its colors white. Snow only lands where a tree faces up.",
           (_paint("oak", "Trunk"), _do("write", kind="shader", name="Snowy pine", select=["Branches"], data={
               "label": "Snowy pine",
               "layers": [
                   {"name": "Needles", "pattern": "clouds", "place": "all", "color": [0.035, 0.12, 0.05], "second": [0.012, 0.05, 0.03], "dials": {"Rough": 0.9, "Scale": 9.0, "Bump": 0.4}},
                   {"name": "Snow", "pattern": "clouds", "place": "top", "color": [0.86, 0.91, 1.0], "second": [0.7, 0.8, 0.95],
                    "dials": {"Rough": 0.75, "Scale": 6.0, "Spread": 0.40, "Soft": 0.18, "Bump": 0.3}},
               ]})), "painted:Branches"),
    Lesson("Keep it", "shaders",
           "Click the tower and press “Save shader”. It gets a picture in this film's library, and any scene can use it from there.",
           (_do("save", kind="shader", name="Tower stripes", select=["Tower"]),), "kept:shader"),
    Lesson("Where it went", "library",
           "Everything you save, from any tool, is here with a picture. Type in “Find” to search, or show only one kind. To use something, "
           "click a thing in the scene and press the button under the picture."),
))

DRIVE = Chapter("car", "A little red car", "Rig a vehicle and drive it along a road", (
    Lesson("Add the car", "modeling",
           "Under “Start from”, press “Car”. In the corner of the view, set the height to 0.95, so it's toy-sized next to the lighthouse.",
           (_do("starter", starter="car", height=0.95),), "thing:Cabin"),
    Lesson("Paint it", "shaders",
           "The body gets “Car paint”, the cabin “Glass” and the four wheels “Rubber”. Shift+click selects several at once.",
           (_paint("car_paint", "Body"), _paint("glass", "Cabin"), _paint("rubber", *_CAR_PARTS[2:])), "painted:Body"),
    Lesson("Find the joints", "vehicle",
           "Select every part of the car and press “Car” under “Pick a type”. Markers appear on the wheels and doors. If one is off, just move "
           "it. That's all there is to setting up a rig.",
           (_do("markers", role="vehicle", style="car", select=list(_CAR_PARTS)),), "markers"),
    Lesson("Build the rig", "vehicle",
           "Press “Build rig”. The car now has springs, steering, and wheels that know how far they roll. Press F2 and name it Car Rig.",
           (_do("build_rig"), _do("rename", thing="Body Rig", name=CAR)), "role:vehicle"),
    Lesson("Draw the road", "vehicle",
           "Press Shift+A, then Curve > Path. Press Tab and move its points into a road, from the left edge of the island to just before the "
           "lighthouse. Tab again to finish.",
           (_do("path", name="Road", points=[[-5.9, -3.7, 0], [-4.2, -3.9, 0], [-2.7, -3.2, 0], [-1.95, -1.9, 0], [-1.95, -0.6, 0]]),), "curve"),
    Lesson("Drive", "vehicle",
           "Click the road, then Shift+click the car's rig. Set “Frames” to 88 and press “Drive”. The wheels turn at the right speed, it leans "
           "into the corner, and it dips when it brakes.",
           (_do("drive", select=["Road", CAR], set={"path_frames": 88}),), "moves:vehicle"),
))

HERO = Chapter("keeper", "The keeper", "Rig a character, dress her and give her a face", (
    Lesson("Add a body", "modeling",
           "Press “Toon body” under “Start from”. Press F2 and name it Keeper. Then give it “Skin” in the shader tool.",
           (_do("starter", starter="toon"), _do("rename", thing="Toon body", name="Keeper"), _paint("skin", "Keeper")), "thing:Keeper"),
    Lesson("Markers", "character",
           "Click her and press “Toon”. Markers go to her joints. On your own characters, check the elbows, knees and chin first. Those matter "
           "most.",
           (_do("markers", role="character", style="toon", select=["Keeper"]),), "markers"),
    Lesson("Build the rig", "character",
           "Press “Build rig”. Bones, controls and skin are ready. Click a control and press R or G to try it, then “Rest” under “Poses” to go "
           "back.",
           (_do("build_rig"),), "role:character"),
    Lesson("Dress her", "character",
           "Add “Fisher's clothes” from “Start from”. Use “Plastic” for the coat and hat, and “Rubber” for the boots. Then select the clothes, "
           "Shift+click the rig and press “Attach mesh”. They follow her from now on.",
           (_do("starter", starter="fisher"), _do("write", kind="shader", name="Raincoat", select=["Coat", "Hat"], data={
               "label": "Raincoat",
               "layers": [
                   {"name": "Oilcloth", "pattern": "clouds", "place": "all", "color": [0.86, 0.50, 0.02], "second": [0.74, 0.38, 0.01], "dials": {"Rough": 0.32, "Scale": 5.0, "Bump": 0.06}},
                   {"name": "Creases", "pattern": "clouds", "place": "cavities", "color": [0.30, 0.13, 0.01], "second": [0.2, 0.08, 0.01],
                    "dials": {"Rough": 0.6, "Spread": 0.3, "Soft": 0.7, "Amount": 0.7}},
               ], "finish": {"Coat Weight": 0.4, "Coat Roughness": 0.2}}),
            _paint("rubber", "Boots"), _do("attach", role="character", select=["Boots", "Coat", "Hat", KEEPER])), "worn:Coat"),
    Lesson("Give her a face", "character",
           "Under “Expressions”, press “Make a simple face”. She gets lips, teeth, eyebrows and eyes that blink, with a control for each.",
           (_do("add_mouth", style="simple", select=[KEEPER]),), "face"),
    Lesson("Elbows and knees", "character",
           "Under “Corrective shapes”, press “Auto joints”. Bent joints tend to fold like a straw. This adds shapes that fill them out again as "
           "they bend.",
           (_do("auto_fix", select=[KEEPER]),), "fixes"),
    Lesson("Put her in place", "character",
           "In Object Mode, click her rig and move her in front of the lighthouse, to the right of where the car stops. Turn her a little toward "
           "it.",
           (_do("place", things=[KEEPER], at=[0.72, -0.55, 0], turn=[0, 0, -10]),), "moved:Keeper Rig"),
    Lesson("Keep the rig", "character",
           "Press “Save rig”. It saves where the joints are and not the mesh, so another body with other proportions can use it too.",
           (_do("save", kind="character_rig", name="Keeper", select=[KEEPER]),), "kept:character_rig"),
))

CHEST = Chapter("chest", "A chest with a light in it", "Rig a lid, and tie things together", (
    Lesson("Chest and lantern", "modeling",
           "Add the “Chest” and the “Lantern”. Chest and lid get “Oak”, the bands “Brushed steel”, the lantern “Copper”. Give its light “Warm "
           "light”, and turn its “Glow” up to 60 so it lights her face.",
           (_do("starter", starter="chest"), _paint("oak", "Chest", "Lid"), _paint("brushed_steel", "Chest bands", "Lid bands"), _do("starter", starter="lantern"),
            _paint("copper", "Lantern"), _paint("lamp", "Light"), _do("write", kind="shader", name="Lantern light", select=["Light"], data={"label": "Lantern light", "layers": [{
               "name": "Glow", "pattern": "plain", "place": "all", "color": [1.0, 0.62, 0.24], "second": [1.0, 0.62, 0.24], "dials": {"Glow": 60.0}}]}), _do("place", things=["Lantern", "Light"], at=[0, 0, 0.055])), "thing:Lantern"),
    Lesson("A lid that opens", "prop",
           "Select the lid and its bands and press “Hinge”, then “Build rig”. The markers sit along the back edge, so it opens the right way.",
           (_do("markers", role="prop", style="hinge", select=["Lid bands", "Lid"]), _do("build_rig")), "role:prop"),
    Lesson("Hold it together", "constraints",
           "Select the chest and its bands, Shift+click the lid's rig, and press “Attach”. Now one control moves the whole chest. Attach the "
           "light to the lantern the same way.",
           (_do("link", link="attach", things=["Chest", "Chest bands"], to=f"{LID}/root"), _do("link", link="attach", things=["Light"], to="Lantern")), "tied:Chest"),
    Lesson("Hide the lantern", "constraints",
           "Go to frame 1. Put the lantern inside the chest, Shift+click the lid's rig and press “Pick up here”. It's held from this frame on, "
           "until you let go of it.",
           (_do("grab", thing="Lantern", to=f"{LID}/root", frame=1),), "tied:Lantern"),
    Lesson("On the roof of the car", "constraints",
           "Still on frame 1, move the chest onto the car's roof, and have the car pick it up the same way. Press Space: the lantern rides in "
           "the chest, and the chest rides on the car.",
           (_do("place", things=[LID], at=[-5.98, -3.68, 0.945], turn=[0, 0, 83], frame=1), _do("grab", thing=LID, to=f"{CAR}/body", frame=1)), f"tied:{LID}"),
))

ACTING = Chapter("acting", "Acting", "Poses, expressions and a voice", (
    Lesson("Breathing", "animation",
           "Click the keeper and press “Idle”. Nobody stands perfectly still. This small motion is what makes her look alive while she waits.",
           (_do("motion", motion="idle", select=[KEEPER]),), "moves:character"),
    Lesson("The chest on the ground", "constraints",
           "The second shot starts on frame 97, and nobody sees what happens in a cut. On 96 press “Let go here” for the chest. On 97 move it to "
           "the grass beside her, and press I to key it.",
           (_do("release", thing=LID, frame=96), _do("key", things=[LID], keys=[{"frame": 97, "at": [-0.12, -1.0, 0], "turn": [0, 0, -16]}])), f"keys:{LID}"),
    Lesson("Open the lid", "prop",
           "On frame 108, select the hinge control and press “Key”. On 126, press R and turn it wide open, then press “Key” again. Blender fills "
           "in everything between.",
           (_do("pose", rig=LID, bones={"hinge": {"turn": [0, 0, 0]}}, key=True, frame=108), _do("pose", rig=LID, bones={"hinge": {"turn": [98, 0, 0]}}, key=True, frame=126)), "keys:hinge"),
    Lesson("The light floats up", "animation",
           "On frame 118 have the chest let go of the lantern. Then move it and press I three times: low in the chest on 120, high above it on "
           "142, and beside her on 160.",
           (_do("release", thing="Lantern", frame=118),
            _do("key", things=["Lantern"], keys=[
                {"frame": 120, "at": [-0.12, -1.0, 0.07], "turn": [0, 0, -16]}, {"frame": 142, "at": [-0.06, -1.0, 0.62], "turn": [0, 0, 20]},
                {"frame": 160, "at": [0.40, -0.80, 0.345], "turn": [0, 0, 0]}])), "keys:Lantern"),
    Lesson("Reach for it", "character",
           "Press “Arm right: FK” to switch that arm to IK. Now you place her hand and the elbow follows. Key the hand by her side on 147, and "
           "at the lantern's handle on 160.",
           (_reach(146, 0.0, (0.52, -0.55, 0.24)), _reach(147, 1.0, (0.52, -0.55, 0.24)), _reach(160, 1.0, (0.40, -0.80, 0.665))), "limb:arm_ik.R"),
    Lesson("Take it", "constraints",
           "On frame 162, click the lantern, Shift+click her hand control and press “Pick up here”. From now on it goes where her hand goes. "
           "Raise the hand between 266 and 282.",
           (_do("grab", thing="Lantern", to=f"{KEEPER}/hand_ik.R", frame=162),
            _reach(180, 1.0, (0.43, -0.79, 0.70)), _reach(266, 1.0, (0.43, -0.79, 0.71)), _reach(282, 1.0, (0.45, -0.70, 0.84)), _reach(361, 1.0, (0.45, -0.70, 0.85))), "held:Lantern"),
    Lesson("Where she looks", "character",
           "Click the head control. Turn it to the road on frame 1, down to the chest on 100, to us on 176, and up to the light on 284. Eyes "
           "tell the story before words do.",
           tuple(_do("pose", rig=KEEPER, bones={"head": {"turn": list(turn)}}, key=True, frame=frame) for frame, turn in _LOOKS), "keys:head:12"),
    Lesson("What she feels", "character",
           "Under “Expressions”: “Happy” on frame 1, “Surprised” on 128 as the light comes out, and “Happy” again on 166. An expression arrives "
           "on the frame you're on, so go there first.",
           (_do("express", name="Happy", amount=0.5, frame=1), _do("express", name="Happy", amount=0.5, frame=116), _do("express", name="Surprised", frame=128),
            _do("express", name="Surprised", frame=150), _do("express", name="Happy", amount=0.8, frame=166)), "keys:Surprised"),
    Lesson("What she says", "voice",
           "Open keeper.wav from the sounds folder in your project. Go to frame 178 and press “Speak”. It hears each sound, shapes her mouth to "
           "it and puts the voice on the timeline.",
           (_do("talk", sound=VOICE, face=KEEPER, first=178),), "voice"),
    Lesson("Clean up the curves", "animation",
           "Click the lantern and press “Clean”. It keeps the motion with as few keys as it can. Fewer keys are easier to change when you want "
           "something different.",
           (_do("clean_curves", select=["Lantern"]),), ""),
))

LIGHT = Chapter("light", "Night, and a light", "Set the mood, and switch the lighthouse on", (
    Lesson("Moonlight", "lights",
           "Click the tower and press “Moonlight”. A whole set of lamps goes around it. Turn “Brightness” up to 2.2. It changes all of them "
           "together.",
           (_do("lights", setup="moonlight", select=["Tower"]), _do("frames", first=1, last=360, set={"brightness": 2.2})), "lights"),
    Lesson("A moon", "shaders",
           "Press Shift+A, then Mesh > UV Sphere. Make it huge, call it Full moon, and move it far out over the sea. Give it “Warm light”, make "
           "it pale and turn “Glow” down to 0.9. The sea draws a path to it.",
           (_do("shape", shape="ball", size=[15, 15, 15], at=[-96, 190, 8], name="Full moon"), _do("write", kind="shader", name="Moonshine", select=["Full moon"], data={
               "label": "Moonshine", "layers": [{"name": "Glow", "pattern": "clouds", "place": "all", "color": [0.80, 0.86, 1.0], "second": [0.42, 0.50, 0.68],
                                                  "dials": {"Rough": 1.0, "Scale": 3.0, "Glow": 0.9}}]})), "thing:Full moon"),
    Lesson("Switch it on", "animation",
           "The lamp stays dark until frame 268. Key its size at almost nothing there, and at 1 on 274. Things that glow light up what's around "
           "them, so there's nothing else to do.",
           (_do("key", things=["Lamp"], keys=[{"frame": 268, "size": [0.001] * 3}, {"frame": 274, "size": [1, 1, 1]}]),), "keys:Lamp"),
    Lesson("Sweep the beam", "animation",
           "Do the same with the beam, from 272 to 286. Then key its turn as well, so it sweeps over the sea until the last frame.",
           (_do("key", things=["Beam"], keys=[
               {"frame": 272, "size": [0.001] * 3, "turn": [0, 0, -42]}, {"frame": 286, "size": [1, 1, 1], "turn": [0, 0, -34]}, {"frame": 361, "size": [1, 1, 1], "turn": [0, 0, 40]}]),), "keys:Beam"),
    Lesson("Snow in the air", "effects",
           "Click the island and press “Snow”. Lower the cloud it falls from, and shrink it to fit the island. A few flakes give the air depth, "
           "and they catch the light.",
           (_do("effect", effect="snow", select=["Island"]), _do("place", things=["Snow"], at=[0, -2, 11], size=[0.19, 0.19, 1])), "role:effect"),
    Lesson("Bake it", "caches",
           "Press “Bake all”. A simulation is worked out frame by frame, so without this the snow could look different every time you render.",
           (_do("cache", on=True),), "baked"),
))

CAMERA = Chapter("camera", "Four cameras", "Film it the way the storyboard says", (
    Lesson("Shot 1: arriving", "cameras",
           "On frame 1, click the tower and press “Wide”. Add “Push in”: moving slowly toward the lighthouse says that's where we're going. Then "
           "press the marker beside the camera's name to cut to it.",
           _cam("Arrival", 1, ("Tower", "Roof"), 20, 6, 1.42, 0.40, 30, 0, {"label": "Push in", "distance": [1.0, 0.84]}, 96), "cuts:1"),
    Lesson("Shot 2: the chest", "cameras",
           "On frame 97, select the keeper and the chest and press “Medium”. Turn the camera's rig until both fit, with the chest in front. What "
           "matters most goes closest.",
           _cam("The chest", 97, (LID, KEEPER), -16, 7, 1.12, 0.56, 45, 4, {"label": "Push in", "distance": [1.06, 0.94]}, 72), "cuts:2"),
    Lesson("Shot 3: her line", "cameras",
           "On frame 169, click only the keeper and press “Close-up”. It finds her face by itself, and the blur keeps everyone looking at her.",
           _cam("Her line", 169, (KEEPER,), -14, 1, 0.30, 0.92, 80, 2.0, {"label": "Push in", "distance": [1.08, 1.0]}, 96), "cuts:3"),
    Lesson("Shot 4: the light", "cameras",
           "On frame 265, select the tower and the keeper and press “Hero low”. A low camera makes the lighthouse rise over us. Use “Pull out”, "
           "so the beam gets room.",
           _cam("Beacon", 265, ("Tower", "Roof", KEEPER), 8, -2, 1.10, 0.47, 26, 0, {"label": "Pull out", "distance": [0.92, 1.12]}, 96), "cuts:4"),
    Lesson("Watch it", "cameras",
           "Go to frame 1 and press Space. The cameras cut by themselves, because each has a marker on the timeline. Drag a marker to cut "
           "earlier or later.",
           (_do("frames", first=1, last=360),), "cuts:4"),
))

RENDER = Chapter("render", "The look, and the render", "Finish the picture and let it cook", (
    Lesson("The look", "compositing",
           "Press “Cinematic”. Bright spots get a soft glow, and the colors drift toward teal and orange. The sliders change the whole film at "
           "once.",
           (_do("look", look="cinematic"),), "look"),
    Lesson("Try one frame", "render",
           "Go to frame 200, press “Draft”, then “Still” to queue it, and “Render queue” to start. One picture shows most mistakes, and costs "
           "seconds instead of hours.",
           (_do("render_preset", preset="draft", frame=200), _do("queue_add", still=True)), "queued:1"),
    Lesson("Queue the film", "render",
           "Press “Cinema wide”, then “This shot”. When you start the queue, Blender renders in the background and you can keep working. If it's "
           "stopped, it goes on where it was.",
           (_do("render_preset", preset="cinema"), _do("queue_add")), "queued:2"),
))

CUT = Chapter("cut", "Cut it and ship it", "Edit the film, then send its models anywhere", (
    Lesson("Open the edit", "editor",
           "Press “Start an edit”. It's a timeline of its own, for putting shots, sounds and titles in order.",
           (_do("edit_open"),), "edit"),
    Lesson("Add the scene", "editor",
           "Open “Scene” and pick yours. It's live: change something there and the edit changes too. When the render is done, “Swap in render” "
           "puts the finished frames in its place.",
           (_do("edit_scene", scene="Scene"),), "clips:1"),
    Lesson("A title", "editor",
           "Near the start, press “Title” and type the film's name. Three seconds is long enough to read it.",
           (_do("edit_title", text=FILM, seconds=3.0, frame=8),), "clips:2"),
    Lesson("Fade in, fade out", "editor",
           "Press “Fade in and out”. It opens from black and goes back to black. That's your film.",
           (_do("edit_fades"),), ""),
    Lesson("Back to the scene", "editor",
           "Press “Back to the scene”. The edit stays in the file, ready to be opened again.", (_do("edit_close"),), "no_edit"),
    Lesson("Bake the chest", "textures",
           "Games can't read calculated materials, so turn them into images. Click the chest and press “Bake”. The pictures go in the project's "
           "textures folder.",
           (_do("bake", select=["Chest"], set={"texture_size": "1K"}),), "folder:textures"),
    Lesson("Send it to a game", "export",
           "Click the keeper. The magnifier beside “Godot” says what would go wrong. “Godot” itself then writes a file with the right scale, "
           "bones and animation.",
           (_do("ship", target="godot", select=[KEEPER]),), "folder:exports"),
    Lesson("Save, and take a bow", "project",
           "Press Ctrl+S. You've used every tool in the box. Now change the story: another car, another voice, another ending. It's your "
           "project.",
           (_do("project_save", name=SCENE),), "clean"),
))

CHAPTERS: tuple[Chapter, ...] = (PROJECT, STORY, SET, COLOR, DRIVE, HERO, CHEST, ACTING, LIGHT, CAMERA, RENDER, CUT)
BY_KEY: Mapping[str, Chapter] = {chapter.key: chapter for chapter in CHAPTERS}


def before(key: str) -> tuple[Lesson, ...]:
    """Return every lesson of the chapters that come before one."""
    index = next((i for i, c in enumerate(CHAPTERS) if c.key == key), 0)
    return tuple(lesson for chapter in CHAPTERS[:index] for lesson in chapter.lessons)


def lesson_at(spot: Spot) -> Lesson:
    """Return the lesson the reader is on."""
    lessons = BY_KEY.get(spot.chapter, CHAPTERS[0]).lessons
    return lessons[min(max(spot.lesson, 0), len(lessons) - 1)]


def progress(spot: Spot) -> tuple[int, int]:
    """Return how many lessons came before this one, and how many there are."""
    total = sum(len(c.lessons) for c in CHAPTERS)
    return len(before(spot.chapter)) + spot.lesson, total


def turned(spot: Spot, by: int) -> Spot:
    """Return the place one lesson further, or one back. Going past the end of a chapter finishes it.

    Args:
        spot: Where the reader is.
        by: 1 for the next lesson, -1 for the one before.
    """
    index = next((i for i, c in enumerate(CHAPTERS) if c.key == spot.chapter), 0)
    lessons, target = CHAPTERS[index].lessons, spot.lesson + by
    if 0 <= target < len(lessons):
        return Spot(CHAPTERS[index].key, target, spot.finished, spot.on)
    if target < 0:
        return Spot(CHAPTERS[index - 1].key, len(CHAPTERS[index - 1].lessons) - 1, spot.finished, spot.on) if index else Spot(CHAPTERS[0].key, 0, spot.finished, spot.on)
    finished = spot.finished if spot.chapter in spot.finished else (*spot.finished, CHAPTERS[index].key)
    if index + 1 < len(CHAPTERS):
        return Spot(CHAPTERS[index + 1].key, 0, finished, spot.on)
    return Spot("", 0, finished, False)


def filled(value: Json, words: Mapping[str, Json]) -> Json:
    """Return a step with its stand-in words replaced.

    Args:
        value: The step, or any part of it.
        words: What each word stands for right now.
    """
    if isinstance(value, str):
        return words.get(value, value)
    if isinstance(value, Mapping):
        return {key: filled(item, words) for key, item in value.items()}
    if isinstance(value, Sequence):
        return [filled(item, words) for item in value]
    return value
