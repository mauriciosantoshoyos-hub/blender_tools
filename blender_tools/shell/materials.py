"""Build layered procedural materials out of nodes, and read them back."""

from __future__ import annotations

from collections.abc import Callable

import bpy
from bpy.types import Material, Node, NodeOutputs, NodeSocket, NodeTree, Object

from ..core.result import Err, Ok, Problem, Result
from ..core.shaders import DIALS, FINISH, Pattern, Place, ShaderLayer, ShaderRecipe
from ..core.vectors import bounds, distance
from .common import box_points

GROUP_VERSION = 1
CHANNELS = (("Color", "NodeSocketColor"), ("Metal", "NodeSocketFloat"), ("Rough", "NodeSocketFloat"), ("Height", "NodeSocketFloat"), ("Glow", "NodeSocketColor"))
BELOW = "Below "


class _Graph:
    """A short way to add and join nodes. Lives only while one group is built."""

    def __init__(self, tree: NodeTree) -> None:
        self.tree = tree
        self.column = 0

    def add(self, kind: str, **settings: object) -> Node:
        node = self.tree.nodes.new(kind)
        for name, value in settings.items():
            setattr(node, name, value)
        self.column += 1
        node.location = (self.column % 8 * 190 - 700, -(self.column // 8) * 240)
        return node

    def join(self, source: NodeSocket | float, target: NodeSocket) -> None:
        if isinstance(source, NodeSocket):
            self.tree.links.new(source, target)
        else:
            target.default_value = source

    def math(self, operation: str, *values: NodeSocket | float) -> NodeSocket:
        node = self.add("ShaderNodeMath", operation=operation)
        for value, target in zip(values, node.inputs, strict=False):
            self.join(value, target)
        return node.outputs[0]

    def vector(self, operation: str, *values: NodeSocket | tuple[float, float, float]) -> NodeSocket:
        node = self.add("ShaderNodeVectorMath", operation=operation)
        for value, target in zip(values, node.inputs, strict=False):
            self.join(value, target)
        return node.outputs["Vector"]

    def scaled(self, vector: NodeSocket, factor: NodeSocket | float) -> NodeSocket:
        node = self.add("ShaderNodeVectorMath", operation="SCALE")
        self.join(vector, node.inputs[0])
        self.join(factor, node.inputs["Scale"])
        return node.outputs["Vector"]

    def spread(self, value: NodeSocket, low: NodeSocket | float, high: NodeSocket | float, smooth: bool = False) -> NodeSocket:
        node = self.add("ShaderNodeMapRange", interpolation_type="SMOOTHSTEP" if smooth else "LINEAR", clamp=True)
        self.join(value, node.inputs["Value"])
        self.join(low, node.inputs["From Min"])
        self.join(high, node.inputs["From Max"])
        return node.outputs["Result"]

    def mix(self, amount: NodeSocket, below: NodeSocket, above: NodeSocket) -> NodeSocket:
        node = self.add("ShaderNodeMix", data_type="RGBA")
        self.join(amount, node.inputs["Factor"])
        self.join(below, node.inputs[6])
        self.join(above, node.inputs[7])
        return node.outputs[2]


def layer_group(pattern: Pattern, place: Place) -> NodeTree:
    """Return the node group for one kind of layer, making it the first time.

    Args:
        pattern: What the layer looks like.
        place: Where it shows.
    """
    name = f"BT {pattern.value} {place.value} v{GROUP_VERSION}"
    known = bpy.data.node_groups.get(name)
    if known and known.library is None:
        return known
    tree = bpy.data.node_groups.new(name, "ShaderNodeTree")
    _add_sockets(tree)
    graph = _Graph(tree)
    inside, outside = graph.add("NodeGroupInput").outputs, graph.add("NodeGroupOutput").inputs
    look = _pattern(graph, pattern, inside)
    cover = graph.math("MULTIPLY", _cover(graph, place, look, inside), inside["Amount"])
    own = graph.mix(look, inside["Second"], inside["Color"])
    graph.join(graph.mix(cover, inside[f"{BELOW}Color"], own), outside["Color"])
    for channel in ("Metal", "Rough"):
        node = graph.add("ShaderNodeMix", data_type="FLOAT")
        graph.join(cover, node.inputs["Factor"])
        graph.join(inside[BELOW + channel], node.inputs[2])
        graph.join(inside[channel], node.inputs[3])
        graph.join(node.outputs[0], outside[channel])
    raised = graph.math("MULTIPLY", graph.math("MULTIPLY", cover, inside["Bump"]), _relief(graph, pattern, place, look))
    graph.join(graph.math("ADD", inside[f"{BELOW}Height"], raised), outside["Height"])
    light = graph.scaled(own, inside["Glow"])
    graph.join(graph.mix(cover, inside[f"{BELOW}Glow"], light), outside["Glow"])
    return tree


def _relief(graph: _Graph, pattern: Pattern, place: Place, look: NodeSocket) -> NodeSocket | float:
    """How high the layer stands: flat when it's plain, its own shape otherwise."""
    if pattern is Pattern.PLAIN:
        return 1.0
    if place is Place.PATTERN and pattern in (Pattern.BRICKS, Pattern.CRACKS, Pattern.SPECKLES):
        return 1.0
    return look


def _add_sockets(tree: NodeTree) -> None:
    make = tree.interface.new_socket
    for name, kind in CHANNELS:
        make(BELOW + name, in_out="INPUT", socket_type=kind).hide_value = True
        make(name, in_out="OUTPUT", socket_type=kind)
    make("Color", in_out="INPUT", socket_type="NodeSocketColor")
    make("Second", in_out="INPUT", socket_type="NodeSocketColor")
    for dial in DIALS:
        socket = make(dial.name, in_out="INPUT", socket_type="NodeSocketFloat")
        socket.default_value, socket.min_value, socket.max_value = dial.usual, dial.low, dial.high
        socket.description = dial.tip
        if dial.low == 0.0 and dial.high == 1.0:
            socket.subtype = "FACTOR"
    reach = make("Reach", in_out="INPUT", socket_type="NodeSocketFloat")
    reach.default_value, reach.description = 0.1, "How far edges and cracks are felt, in meters"


def _place_in_space(graph: _Graph, inside: NodeOutputs) -> NodeSocket:
    """Where on the object each point is, scaled, moved by the seed, and swirled."""
    where = graph.add("ShaderNodeTexCoord").outputs["Object"]
    moved = graph.vector("ADD", where, graph.scaled(_constant(graph, (17.3, 9.1, 5.7)), inside["Seed"]))
    scaled = graph.scaled(moved, inside["Scale"])
    swirl = graph.add("ShaderNodeTexNoise")
    graph.join(graph.scaled(scaled, 0.45), swirl.inputs["Vector"])
    swirl.inputs["Detail"].default_value = 3.0
    offset = graph.scaled(graph.vector("SUBTRACT", swirl.outputs["Color"], (0.5, 0.5, 0.5)), inside["Warp"])
    return graph.vector("ADD", scaled, offset)


def _constant(graph: _Graph, value: tuple[float, float, float]) -> NodeSocket:
    node = graph.add("ShaderNodeCombineXYZ")
    for part, target in zip(value, node.inputs, strict=True):
        target.default_value = part
    return node.outputs[0]


def _pattern(graph: _Graph, pattern: Pattern, inside: NodeOutputs) -> NodeSocket:
    """The pattern as a value from 0 to 1."""
    if pattern is Pattern.PLAIN:
        value = graph.add("ShaderNodeValue")
        value.outputs[0].default_value = 1.0
        return value.outputs[0]
    return _PATTERNS[pattern](graph, _place_in_space(graph, inside), inside)


def _noise(graph: _Graph, at: NodeSocket, inside: NodeOutputs, rough: float = 0.55) -> NodeSocket:
    node = graph.add("ShaderNodeTexNoise")
    graph.join(at, node.inputs["Vector"])
    graph.join(inside["Detail"], node.inputs["Detail"])
    node.inputs["Scale"].default_value, node.inputs["Roughness"].default_value = 1.0, rough
    return node.outputs[0]


def _clouds(graph: _Graph, at: NodeSocket, inside: NodeOutputs) -> NodeSocket:
    return graph.spread(_noise(graph, at, inside), 0.3, 0.7)


def _voronoi(graph: _Graph, at: NodeSocket, feature: str) -> Node:
    node = graph.add("ShaderNodeTexVoronoi", feature=feature)
    graph.join(at, node.inputs["Vector"])
    node.inputs["Scale"].default_value = 1.0
    return node


def _cells(graph: _Graph, at: NodeSocket, inside: NodeOutputs) -> NodeSocket:
    return graph.math("SUBTRACT", 1.0, graph.spread(_voronoi(graph, at, "F1").outputs["Distance"], 0.0, 0.85))


def _cracks(graph: _Graph, at: NodeSocket, inside: NodeOutputs) -> NodeSocket:
    edge = _voronoi(graph, at, "DISTANCE_TO_EDGE").outputs["Distance"]
    return graph.math("SUBTRACT", 1.0, graph.spread(edge, 0.0, 0.32))


def _veins(graph: _Graph, at: NodeSocket, inside: NodeOutputs) -> NodeSocket:
    ridge = graph.math("ABSOLUTE", graph.math("SUBTRACT", _noise(graph, at, inside, 0.5), 0.5))
    return graph.math("SUBTRACT", 1.0, graph.spread(ridge, 0.0, 0.14))


def _wave(graph: _Graph, at: NodeSocket, inside: NodeOutputs, kind: str) -> NodeSocket:
    node = graph.add("ShaderNodeTexWave", wave_type=kind)
    graph.join(at, node.inputs["Vector"])
    node.inputs["Scale"].default_value = 1.0
    return node.outputs[1]


def _wood(graph: _Graph, at: NodeSocket, inside: NodeOutputs) -> NodeSocket:
    # Stretching along Z turns round rings into long grain, like a sawn board.
    long = graph.vector("MULTIPLY", at, (1.0, 1.0, 0.08))
    node = graph.add("ShaderNodeTexWave", wave_type="RINGS", rings_direction="Z")
    graph.join(long, node.inputs["Vector"])
    node.inputs["Scale"].default_value, node.inputs["Distortion"].default_value = 1.6, 1.8
    graph.join(inside["Detail"], node.inputs["Detail"])
    return node.outputs[1]


def _stripes(graph: _Graph, at: NodeSocket, inside: NodeOutputs) -> NodeSocket:
    node = graph.add("ShaderNodeTexWave", wave_type="BANDS", bands_direction="DIAGONAL")
    graph.join(at, node.inputs["Vector"])
    node.inputs["Scale"].default_value = 1.0
    return node.outputs[1]


def _wall(graph: _Graph, at: NodeSocket) -> tuple[NodeSocket, NodeSocket, NodeSocket]:
    """Flatten space onto walls: along the wall, up the wall, and both as a vector."""
    parts = graph.add("ShaderNodeSeparateXYZ")
    graph.join(at, parts.inputs[0])
    along = graph.math("ADD", parts.outputs["X"], parts.outputs["Y"])
    flat = graph.add("ShaderNodeCombineXYZ")
    graph.join(along, flat.inputs["X"])
    graph.join(parts.outputs["Z"], flat.inputs["Y"])
    return along, parts.outputs["Z"], flat.outputs[0]


def _bricks(graph: _Graph, at: NodeSocket, inside: NodeOutputs) -> NodeSocket:
    node = graph.add("ShaderNodeTexBrick")
    graph.join(_wall(graph, at)[2], node.inputs["Vector"])
    node.inputs["Scale"].default_value = 1.0
    node.inputs["Mortar Size"].default_value, node.inputs["Mortar Smooth"].default_value = 0.022, 0.25
    solid = graph.math("SUBTRACT", 1.0, node.outputs["Fac"] if "Fac" in node.outputs else node.outputs["Factor"])
    # A little noise keeps every brick from being exactly the same color.
    return graph.math("MULTIPLY", solid, graph.math("ADD", 0.6, graph.math("MULTIPLY", 0.4, _clouds(graph, at, inside))))


def _checks(graph: _Graph, at: NodeSocket, inside: NodeOutputs) -> NodeSocket:
    node = graph.add("ShaderNodeTexChecker")
    graph.join(at, node.inputs["Vector"])
    node.inputs["Scale"].default_value = 1.0
    return node.outputs[1]


def _scratches(graph: _Graph, at: NodeSocket, inside: NodeOutputs) -> NodeSocket:
    long = graph.vector("MULTIPLY", at, (1.0, 1.0, 0.03))
    return graph.spread(_noise(graph, long, inside, 0.65), 0.32, 0.68)


def _speckles(graph: _Graph, at: NodeSocket, inside: NodeOutputs) -> NodeSocket:
    node = _voronoi(graph, at, "F1")
    shade = graph.add("ShaderNodeSeparateColor")
    graph.join(node.outputs["Color"], shade.inputs[0])
    round_dot = graph.math("SUBTRACT", 1.0, graph.spread(node.outputs["Distance"], 0.0, 0.6))
    return graph.math("MULTIPLY", round_dot, shade.outputs[0])


def _weave(graph: _Graph, at: NodeSocket, inside: NodeOutputs) -> NodeSocket:
    along, up, flat = _wall(graph, at)
    across_threads = graph.math("ABSOLUTE", graph.math("SINE", graph.math("MULTIPLY", along, 3.14159)))
    up_threads = graph.math("ABSOLUTE", graph.math("SINE", graph.math("MULTIPLY", up, 3.14159)))
    over = graph.add("ShaderNodeTexChecker")
    graph.join(flat, over.inputs["Vector"])
    over.inputs["Scale"].default_value = 1.0
    node = graph.add("ShaderNodeMix", data_type="FLOAT")
    graph.join(over.outputs[1], node.inputs["Factor"])
    graph.join(across_threads, node.inputs[2])
    graph.join(up_threads, node.inputs[3])
    return node.outputs[0]


_PATTERNS: dict[Pattern, Callable[[_Graph, NodeSocket, NodeOutputs], NodeSocket]] = {
    Pattern.CLOUDS: _clouds, Pattern.CELLS: _cells, Pattern.CRACKS: _cracks, Pattern.VEINS: _veins,
    Pattern.WOOD: _wood, Pattern.STRIPES: _stripes, Pattern.BRICKS: _bricks, Pattern.CHECKS: _checks,
    Pattern.SCRATCHES: _scratches, Pattern.SPECKLES: _speckles, Pattern.WEAVE: _weave,
}


def _cover(graph: _Graph, place: Place, look: NodeSocket, inside: NodeOutputs) -> NodeSocket | float:
    """Where the layer shows, from 0 to 1."""
    if place is Place.ALL:
        return 1.0
    if place is Place.PATTERN:
        value = look
    else:
        # The pattern roughens the border, so wear and dust never end in a clean line.
        ragged = graph.math("MULTIPLY", graph.math("SUBTRACT", look, 0.5), 0.45)
        value = graph.math("ADD", _reach(graph, place, inside), ragged)
    edge = graph.math("SUBTRACT", 1.0, inside["Spread"])
    half = graph.math("ADD", graph.math("MULTIPLY", inside["Soft"], 0.5), 0.004)
    return graph.spread(value, graph.math("SUBTRACT", edge, half), graph.math("ADD", edge, half), smooth=True)


def _reach(graph: _Graph, place: Place, inside: NodeOutputs) -> NodeSocket:
    if place is Place.RIM:
        node = graph.add("ShaderNodeLayerWeight")
        node.inputs["Blend"].default_value = 0.4
        return node.outputs["Facing"]
    if place is Place.TOP:
        parts = graph.add("ShaderNodeSeparateXYZ")
        graph.join(graph.add("ShaderNodeNewGeometry").outputs["Normal"], parts.inputs[0])
        return graph.spread(parts.outputs["Z"], -0.2, 1.0)
    if place is Place.OUTER:
        middle = graph.vector("SUBTRACT", graph.add("ShaderNodeTexCoord").outputs["Generated"], (0.5, 0.5, 0.5))
        far = graph.add("ShaderNodeVectorMath", operation="LENGTH")
        graph.join(middle, far.inputs[0])
        # The middle of a side is half a length away, and that counts as all the way out.
        return graph.math("MULTIPLY", far.outputs["Value"], 2.0)
    node = graph.add("ShaderNodeAmbientOcclusion", inside=place is Place.EDGES, samples=8)
    graph.join(inside["Reach"], node.inputs["Distance"])
    open_air = node.outputs["AO"]
    return graph.math("SUBTRACT", 1.0, graph.spread(open_air, 0.25, 1.0))


def build_material(material: Material, recipe: ShaderRecipe, size: float) -> None:
    """Make a material from a recipe, replacing whatever nodes it had.

    Args:
        material: The material to fill.
        recipe: Its layers and finish.
        size: How big the object is in meters, so wear and bumps fit it.
    """
    tree = material.node_tree
    tree.nodes.clear()
    output, surface = tree.nodes.new("ShaderNodeOutputMaterial"), tree.nodes.new("ShaderNodeBsdfPrincipled")
    bump = tree.nodes.new("ShaderNodeBump")
    count = len(recipe.layers)
    output.location, surface.location, bump.location = (count * 260 + 620, 0), (count * 260 + 300, 0), (count * 260 + 60, -420)
    bump.inputs["Distance"].default_value = size * 0.03
    previous: Node | None = None
    for index, layer in enumerate(recipe.layers):
        node = _add_layer(tree, layer, index, size)
        if previous:
            for name, _ in CHANNELS:
                tree.links.new(previous.outputs[name], node.inputs[BELOW + name])
        previous = node
    if previous is None:
        return
    ends = (("Color", "Base Color"), ("Metal", "Metallic"), ("Rough", "Roughness"), ("Glow", "Emission Color"))
    for name, target in ends:
        tree.links.new(previous.outputs[name], surface.inputs[target])
    surface.inputs["Emission Strength"].default_value = 1.0
    tree.links.new(previous.outputs["Height"], bump.inputs["Height"])
    tree.links.new(bump.outputs["Normal"], surface.inputs["Normal"])
    tree.links.new(surface.outputs[0], output.inputs["Surface"])
    for name, value in recipe.finish.items():
        if name in FINISH:
            surface.inputs[name].default_value = value
    # Without this the fast renderer draws see-through things as a cloud of dots.
    material.surface_render_method = "BLENDED" if recipe.finish.get("Alpha", 1.0) < 1.0 else "DITHERED"
    if recipe.finish.get("Subsurface Weight", 0.0) > 0.0:
        surface.inputs["Subsurface Scale"].default_value = size * 0.012
    material["bt_label"] = recipe.label
    material["bt_size"] = size
    base = recipe.layers[0]
    material.diffuse_color = (*base.color, 1.0)
    material.metallic, material.roughness = base.dials.get("Metal", 0.0), base.dials.get("Rough", 0.5)


def _add_layer(tree: NodeTree, layer: ShaderLayer, index: int, size: float) -> Node:
    node = tree.nodes.new("ShaderNodeGroup")
    node.node_tree = layer_group(layer.pattern, layer.place)
    node.name = node.label = layer.name
    node.location, node.width = (index * 260, 0), 220
    node["bt_layer"], node["bt_pattern"], node["bt_place"] = index, layer.pattern.value, layer.place.value
    node.inputs["Color"].default_value = (*layer.color, 1.0)
    node.inputs["Second"].default_value = (*layer.second, 1.0)
    for dial in DIALS:
        node.inputs[dial.name].default_value = layer.dials.get(dial.name, dial.usual)
    node.inputs["Reach"].default_value = size * 0.05
    return node


def layer_nodes(material: Material | None) -> tuple[Node, ...]:
    """Return a material's layers from the bottom up, or nothing if we didn't make it."""
    if material is None or material.node_tree is None:
        return ()
    return tuple(sorted((n for n in material.node_tree.nodes if "bt_layer" in n), key=lambda n: n["bt_layer"]))


def surface_node(material: Material | None) -> Node | None:
    """Return a material's main surface node, or None."""
    if material is None or material.node_tree is None:
        return None
    return next((n for n in material.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)


def read_material(material: Material | None) -> Result[ShaderRecipe]:
    """Return a material as a recipe, with every slider where it is now."""
    nodes, surface = layer_nodes(material), surface_node(material)
    if not nodes or surface is None or material is None:
        return Err(Problem.NOT_FOUND, "This material wasn't made with the shader tool")
    finish = {name: float(surface.inputs[name].default_value) for name in FINISH}
    return Ok(ShaderRecipe(material.name, tuple(_read_layer(node) for node in nodes), finish))


def _read_layer(node: Node) -> ShaderLayer:
    first, second = node.inputs["Color"].default_value, node.inputs["Second"].default_value
    dials = {dial.name: float(node.inputs[dial.name].default_value) for dial in DIALS}
    return ShaderLayer(
        node.label, Pattern(node["bt_pattern"]), Place(node["bt_place"]),
        (float(first[0]), float(first[1]), float(first[2])), (float(second[0]), float(second[1]), float(second[2])), dials,
    )


def object_size(obj: Object) -> float:
    """Return how big an object is, in meters."""
    low, high = bounds(box_points([obj]))
    return max(distance(low, high) / 1.7, 1e-3)


def give_material(objects: tuple[Object, ...], recipe: ShaderRecipe) -> Material:
    """Make a new material from a recipe and put it on some objects."""
    material = bpy.data.materials.new(recipe.label)
    build_material(material, recipe, max(object_size(obj) for obj in objects))
    for obj in objects:
        if obj.material_slots:
            obj.material_slots[obj.active_material_index].material = material
        else:
            obj.data.materials.append(material)
    return material
