"""The finishing stage: one compositor group with a slider for each part of a look."""

from __future__ import annotations

import bpy
from bpy.types import Node, NodeOutputs, NodeSocket, NodeTree, Scene

from ..core.looks import LOOK_DIALS, Look, dial_value
from ..core.result import Err, Ok, Problem, Result

GROUP, STAGE = "BT Look v1", "BT Look"
type Wire = NodeSocket | float


def _join(tree: NodeTree, source: Wire | tuple[float, ...], target: NodeSocket) -> None:
    if isinstance(source, NodeSocket):
        tree.links.new(source, target)
    else:
        target.default_value = source


def _math(tree: NodeTree, operation: str, *values: Wire) -> NodeSocket:
    node = tree.nodes.new("ShaderNodeMath")
    node.operation = operation
    for value, target in zip(values, node.inputs, strict=False):
        _join(tree, value, target)
    return node.outputs[0]


def _mix(tree: NodeTree, blend: str, amount: Wire, below: Wire, above: Wire) -> NodeSocket:
    node = tree.nodes.new("ShaderNodeMix")
    node.data_type, node.blend_type = "RGBA", blend
    _join(tree, amount, node.inputs[0])
    _join(tree, below, node.inputs[6])
    _join(tree, above, node.inputs[7])
    return node.outputs[2]


def look_group() -> NodeTree:
    """Return the group that does all the finishing, making it the first time."""
    known = bpy.data.node_groups.get(GROUP)
    if known:
        return known
    tree = bpy.data.node_groups.new(GROUP, "CompositorNodeTree")
    make = tree.interface.new_socket
    make("Image", in_out="INPUT", socket_type="NodeSocketColor")
    make("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    for dial in LOOK_DIALS:
        socket = make(dial.name, in_out="INPUT", socket_type="NodeSocketFloat")
        socket.default_value, socket.min_value, socket.max_value = dial.rest, dial.low, dial.high
        socket.description, socket.subtype = dial.tip, "FACTOR"
    for name in ("Shadows", "Highlights"):
        make(name, in_out="INPUT", socket_type="NodeSocketColor").default_value = (0.5, 0.5, 0.5, 1.0)
    dials = tree.nodes.new("NodeGroupInput").outputs
    end = tree.nodes.new("NodeGroupOutput")
    image = _fringe(tree, dials["Image"], dials)
    image = _glow(tree, _sharpen(tree, image, dials), dials)
    image = _color(tree, image, dials)
    image = _tint(tree, image, dials)
    tree.links.new(_grain(tree, _vignette(tree, image, dials), dials), end.inputs["Image"])
    return tree


def _fringe(tree: NodeTree, image: NodeSocket, dials: NodeOutputs) -> NodeSocket:
    node = tree.nodes.new("CompositorNodeLensdist")
    _join(tree, image, node.inputs["Image"])
    _join(tree, _math(tree, "MULTIPLY", dials["Fringe"], 0.08), node.inputs["Dispersion"])
    return node.outputs[0]


def _sharpen(tree: NodeTree, image: NodeSocket, dials: NodeOutputs) -> NodeSocket:
    node = tree.nodes.new("CompositorNodeFilter")
    node.inputs["Type"].default_value = "Box Sharpen"
    _join(tree, image, node.inputs["Image"])
    _join(tree, _math(tree, "MULTIPLY", dials["Sharpen"], 0.35), node.inputs["Factor"])
    return node.outputs[0]


def _glow(tree: NodeTree, image: NodeSocket, dials: NodeOutputs) -> NodeSocket:
    node = tree.nodes.new("CompositorNodeGlare")
    node.inputs["Type"].default_value = "Bloom"
    node.inputs["Threshold"].default_value, node.inputs["Size"].default_value = 0.8, 0.6
    _join(tree, image, node.inputs["Image"])
    _join(tree, _math(tree, "MULTIPLY", dials["Glow"], 0.8), node.inputs["Strength"])
    return node.outputs[0]


def _color(tree: NodeTree, image: NodeSocket, dials: NodeOutputs) -> NodeSocket:
    exposure = tree.nodes.new("CompositorNodeExposure")
    _join(tree, image, exposure.inputs["Image"])
    _join(tree, dials["Exposure"], exposure.inputs["Exposure"])
    warm = tree.nodes.new("ShaderNodeCombineXYZ")
    warmth = dials["Warmth"]
    for index, share in enumerate((0.22, 0.02, -0.26)):
        _join(tree, _math(tree, "ADD", 1.0, _math(tree, "MULTIPLY", warmth, share)), warm.inputs[index])
    image = _mix(tree, "MULTIPLY", 1.0, exposure.outputs[0], warm.outputs[0])
    # Contrast bends light around middle gray, so it never crushes to black.
    power = tree.nodes.new("CompositorNodeColorBalance")
    power.inputs["Type"].default_value = "Offset/Power/Slope (ASC-CDL)"
    _join(tree, image, power.inputs["Image"])
    lift = _math(tree, "ADD", 1.0, dials["Contrast"])
    floats = [socket for socket in power.inputs if socket.type == "VALUE"]
    _join(tree, lift, next(s for s in floats if s.name == "Power"))
    _join(tree, _math(tree, "POWER", 5.55, dials["Contrast"]), next(s for s in floats if s.name == "Slope"))
    hue = tree.nodes.new("CompositorNodeHueSat")
    _join(tree, power.outputs[0], hue.inputs["Image"])
    _join(tree, dials["Saturation"], hue.inputs["Saturation"])
    return hue.outputs[0]


def _tint(tree: NodeTree, image: NodeSocket, dials: NodeOutputs) -> NodeSocket:
    gray = tree.nodes.new("CompositorNodeRGBToBW")
    _join(tree, image, gray.inputs[0])
    light = tree.nodes.new("ShaderNodeMapRange")
    light.interpolation_type = "SMOOTHSTEP"
    light.inputs["From Max"].default_value = 0.7
    _join(tree, gray.outputs[0], light.inputs["Value"])
    color = _mix(tree, "MIX", light.outputs[0], dials["Shadows"], dials["Highlights"])
    # Doubling makes middle gray neutral: it multiplies by one.
    doubled = _mix(tree, "ADD", 1.0, color, color)
    return _mix(tree, "MULTIPLY", dials["Tint strength"], image, doubled)


def _vignette(tree: NodeTree, image: NodeSocket, dials: NodeOutputs) -> NodeSocket:
    place = tree.nodes.new("CompositorNodeImageCoordinates")
    _join(tree, image, place.inputs[0])
    away = tree.nodes.new("ShaderNodeVectorMath")
    away.operation = "DISTANCE"
    _join(tree, place.outputs["Normalized"], away.inputs[0])
    away.inputs[1].default_value = (0.5, 0.5, 0.0)
    edge = tree.nodes.new("ShaderNodeMapRange")
    edge.interpolation_type = "SMOOTHSTEP"
    edge.inputs["From Min"].default_value, edge.inputs["From Max"].default_value = 0.28, 0.78
    _join(tree, away.outputs["Value"], edge.inputs["Value"])
    return _mix(tree, "MIX", _math(tree, "MULTIPLY", edge.outputs[0], dials["Vignette"]), image, (0.0, 0.0, 0.0, 1.0))


def _grain(tree: NodeTree, image: NodeSocket, dials: NodeOutputs) -> NodeSocket:
    place, time = tree.nodes.new("CompositorNodeImageCoordinates"), tree.nodes.new("CompositorNodeSceneTime")
    _join(tree, image, place.inputs[0])
    noise = tree.nodes.new("ShaderNodeTexWhiteNoise")
    noise.noise_dimensions = "4D"
    _join(tree, place.outputs["Pixel"], noise.inputs["Vector"])
    _join(tree, time.outputs["Frame"], noise.inputs["W"])
    shift = _math(tree, "MULTIPLY", _math(tree, "SUBTRACT", noise.outputs["Value"], 0.5), 0.5)
    speck = _math(tree, "ADD", 1.0, _math(tree, "MULTIPLY", shift, dials["Grain"]))
    gray = tree.nodes.new("ShaderNodeCombineXYZ")
    for target in gray.inputs:
        _join(tree, speck, target)
    return _mix(tree, "MULTIPLY", 1.0, image, gray.outputs[0])


def look_node(scene: Scene) -> Node | None:
    """Return the scene's finishing stage, or None when it has none."""
    tree = scene.compositing_node_group
    return next((n for n in tree.nodes if n.name == STAGE), None) if tree else None


def add_stage(scene: Scene) -> Result[Node]:
    """Add the finishing stage at the end of a scene's compositor, keeping what's there."""
    known = look_node(scene)
    if known:
        return Ok(known)
    tree = scene.compositing_node_group
    if tree is None:
        tree = bpy.data.node_groups.new(f"{scene.name} compositing", "CompositorNodeTree")
        tree.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
        scene.compositing_node_group = tree
    end = next((n for n in tree.nodes if n.type == "GROUP_OUTPUT"), None) or tree.nodes.new("NodeGroupOutput")
    if not end.inputs or not end.inputs[0].name:
        return Err(Problem.INVALID_INPUT, "This scene's compositor has no image output")
    if end.inputs[0].links:
        source = end.inputs[0].links[0].from_socket
    else:
        layers = next((n for n in tree.nodes if n.type == "R_LAYERS"), None) or tree.nodes.new("CompositorNodeRLayers")
        layers.location, source = (-500, 0), layers.outputs["Image"]
    node = tree.nodes.new("CompositorNodeGroup")
    node.node_tree, node.name, node.label = look_group(), STAGE, "Look"
    node.location, end.location = (0, 0), (350, 0)
    tree.links.new(source, node.inputs["Image"])
    tree.links.new(node.outputs["Image"], end.inputs[0])
    return Ok(node)


def apply_look(scene: Scene, look: Look) -> Result[Node]:
    """Set every finishing slider to a look's values."""
    stage = add_stage(scene)
    if isinstance(stage, Err):
        return stage
    node = stage.value
    for dial in LOOK_DIALS:
        node.inputs[dial.name].default_value = dial_value(look, dial.name)
    node.inputs["Shadows"].default_value = (*look.shadows, 1.0)
    node.inputs["Highlights"].default_value = (*look.highlights, 1.0)
    scene.render.use_compositing = True
    return Ok(node)


def read_look(scene: Scene) -> Result[Look]:
    """Return the scene's finishing look as it is now."""
    node = look_node(scene)
    if node is None:
        return Err(Problem.NOT_FOUND, "Pick a look first")
    dials = {d.name: float(node.inputs[d.name].default_value) for d in LOOK_DIALS}
    dark, bright = node.inputs["Shadows"].default_value, node.inputs["Highlights"].default_value
    return Ok(Look("My look", dials, (float(dark[0]), float(dark[1]), float(dark[2])), (float(bright[0]), float(bright[1]), float(bright[2]))))
