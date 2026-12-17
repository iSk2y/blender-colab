"""Turn a quad mesh into a painted endurance racer. No downloads or image textures."""

from bisect import bisect_right
from itertools import pairwise
from math import cos, pi, radians, sin, sqrt, tau

import bpy
from mathutils import Vector


def samples(a, b, n):
    return [a + (b - a) * i / n for i in range(n + 1)]


def smooth(a, b, x):
    u = min(1, max(0, (x - a) / (b - a)))
    return u * u * (3 - 2 * u)


def profile(stations):
    """Cubic Hermite interpolation with horizontal tangents at local extrema."""
    xs, ys = zip(*stations)
    slopes = [(ys[i + 1] - ys[i]) / (xs[i + 1] - xs[i]) for i in range(len(xs) - 1)]
    tangents = (
        [slopes[0]]
        + [2 * a * b / (a + b) if a * b > 0 else 0 for a, b in pairwise(slopes)]
        + [slopes[-1]]
    )

    def read(x):
        i = min(len(xs) - 2, max(0, bisect_right(xs, x) - 1))
        d = xs[i + 1] - xs[i]
        t = min(1, max(0, (x - xs[i]) / d))
        return (
            ys[i]
            + (ys[i + 1] - ys[i]) * t * t * (3 - 2 * t)
            + d * t * (1 - t) * ((1 - t) * tangents[i] - t * tangents[i + 1])
        )

    return read


def attach(group, name, data):
    obj = bpy.data.objects.new(name, data)
    group.objects.link(obj)
    return obj


def mesh(group, name, verts, faces, material, uv=None, bevel=0, smooth=True):
    data = bpy.data.meshes.new(name)
    data.from_pydata(verts, [], faces)
    data.materials.append(material)
    if smooth:
        data.polygons.foreach_set("use_smooth", [True] * len(faces))
    if uv:
        layer = data.uv_layers.new(name="Lattice")
        layer.data.foreach_set("uv", [n for face in faces for idx in face for n in uv[idx]])
    data.update()
    obj = attach(group, name, data)
    if bevel:
        mod = obj.modifiers.new("Rolled edges", "BEVEL")
        mod.width, mod.segments, mod.harden_normals = bevel, 3, True
        obj.modifiers.new("Face normals", "WEIGHTED_NORMAL")
    return obj


def patch(group, name, us, vs, point, material, grid=None, reverse=False):
    # The wire shader follows these quad coordinates, including curved arches and tires.
    verts = [point(u, v) for u in us for v in vs]
    uv = [grid(u, v) for u in us for v in vs] if grid else None
    n = len(vs)
    faces = []
    for i in range(len(us) - 1):
        for j in range(n - 1):
            a = i * n + j
            f = (a, a + n, a + n + 1, a + 1)
            faces.append(f[::-1] if reverse else f)
    return mesh(group, name, verts, faces, material, uv)


def box(group, name, center, size, material, bevel=0):
    verts = [
        (i * size[0] / 2, j * size[1] / 2, k * size[2] / 2)
        for k in (-1, 1)
        for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))
    ]
    faces = [(3, 2, 1, 0), (4, 5, 6, 7)] + [
        (k, (k + 1) % 4, (k + 1) % 4 + 4, k + 4) for k in range(4)
    ]
    obj = mesh(group, name, verts, faces, material, bevel=bevel, smooth=False)
    obj.location = center
    return obj


def trim(group, name, pts, radius, material, closed=False):
    data = bpy.data.curves.new(name, "CURVE")
    data.dimensions, data.bevel_depth, data.bevel_resolution = "3D", radius, 2
    data.use_fill_caps = True
    curve = data.splines.new("POLY")
    curve.points.add(len(pts) - 1)
    curve.points.foreach_set("co", [x for p in pts for x in (*p, 1)])
    curve.use_cyclic_u = closed
    data.materials.append(material)
    return attach(group, name, data)


class Nodes:
    """Small node helpers. Input values can be constants or sockets."""

    def __init__(self, tree):
        self.tree = tree

    def node(self, kind, *args, **options):
        n = self.tree.nodes.new("ShaderNode" + kind)
        for attr, value in options.items():
            setattr(n, attr, value)
        depth = 0
        for socket, value in zip(n.inputs, args):
            if value is None:
                continue
            if isinstance(value, bpy.types.NodeSocket):
                self.tree.links.new(value, socket)
                depth = max(depth, value.node.location.x + 215)
            else:
                socket.default_value = value
        n.location = (
            depth,
            -235 * sum(abs(p.location.x - depth) < 1 for p in self.tree.nodes if p != n),
        )
        return n

    def math(self, op, a, b):
        return self.node("Math", a, b, operation=op).outputs[0]

    def ramp(self, factor, stops):
        ramp = self.node("ValToRGB", factor)
        stripe = ramp.color_ramp
        stripe.elements.remove(stripe.elements[1])
        for i, (position, col) in enumerate(stops):
            element = stripe.elements.new(position) if i else stripe.elements[0]
            element.position, element.color = position, (*col, 1)
        return ramp.outputs[0]


def reveal_group():
    tree = bpy.data.node_groups.new("01 • Wire to enamel", "ShaderNodeTree")
    tree.interface.new_socket(name="Paint", in_out="INPUT", socket_type="NodeSocketShader")
    tree.interface.new_socket(name="Surface", in_out="OUTPUT", socket_type="NodeSocketShader")
    g = Nodes(tree)
    coord = g.node("TexCoord").outputs["UV"]
    lattice = g.node("SeparateXYZ", coord)
    # A soft profile avoids strobing when the fine lines move by a fraction of a pixel.
    u, v = (g.math("PINGPONG", g.math("MULTIPLY", socket, 2), 1) for socket in lattice.outputs[:2])
    line = g.node("MapRange", g.math("MINIMUM", u, v), 0.015, 0.105, 1.0, 0.0).outputs[0]
    facing = g.node("LayerWeight", 0.48).outputs["Fresnel"]
    power = g.math("ADD", g.math("MULTIPLY", line, 2.5), g.math("MULTIPLY", facing, 1.2))
    neon = g.node("Emission", (0.14, 0.72, 1, 1), power)
    base = g.node("BsdfDiffuse", (0.004, 0.024, 0.052, 1), 0.55)
    wire = g.node("AddShader", base.outputs[0], neon.outputs[0])
    transition = g.node("Value")
    transition.label = "Reveal position in metres"
    for frame, x in [(1, 0.06), (15, -0.5), (42, -2.66), (48, -2.72)]:
        transition.outputs[0].default_value = x
        transition.outputs[0].keyframe_insert("default_value", frame=frame)
    pos = g.node("SeparateXYZ", g.node("NewGeometry").outputs[0]).outputs[0]
    dist = g.math("SUBTRACT", pos, transition.outputs[0])
    factor = g.node(
        "MapRange", dist, -0.27, 0.27, 0.0, 1.0, interpolation_type="SMOOTHSTEP"
    ).outputs[0]
    paint = tree.nodes.new("NodeGroupInput")
    paint.location = (wire.location.x, -470)
    mixed = g.node("MixShader", factor, wire.outputs[0], paint.outputs[0])
    output = tree.nodes.new("NodeGroupOutput")
    output.location = (mixed.location.x + 230, 0)
    tree.links.new(mixed.outputs[0], output.inputs[0])
    return tree


def finish(name, color, metal=0, rough=0.25, coat=0, glow=0, grid=None):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1)
    mat.use_nodes = True
    tree = mat.node_tree
    bsdf = tree.nodes.get("Principled BSDF")
    pins = bsdf.inputs
    pins["Base Color"].default_value = (*color, 1)
    pins["Metallic"].default_value = metal
    pins["Roughness"].default_value = rough
    pins["Coat Weight"].default_value = coat
    pins["Coat Roughness"].default_value = 0.095
    pins["Emission Color"].default_value = (*color, 1)
    pins["Emission Strength"].default_value = glow
    if grid:
        over = tree.nodes.new("ShaderNodeGroup")
        over.node_tree = grid
        over.location = (60, 200)
        tree.links.new(bsdf.outputs[0], over.inputs[0])
        target = tree.nodes.get("Material Output")
        target.location.x = 340
        tree.links.new(over.outputs[0], target.inputs[0])
    return mat


def palette():
    grid = reveal_group()
    return {
        "paint": finish(
            "Solar orange • base and clear coat", (0.89, 0.102, 0.008), 0.68, 0.198, 0.72, grid=grid
        ),
        "black": finish("Carbon", (0.005, 0.007, 0.012), 0.35, 0.32, 0.13),
        "trim": finish("Anodized black", (0.014, 0.021, 0.035), 0.67, 0.24, 0.3),
        "tire": finish("Satin vulcanised rubber", (0.018, 0.021, 0.026), 0.06, 0.51, grid=grid),
        "glass": finish("Smoked safety glass", (0.012, 0.024, 0.045), 0.46, 0.085, 0.88, grid=grid),
        "chrome": finish("Polished aluminium", (0.65, 0.68, 0.7), 0.93, 0.2, 0.31),
        "wheel": finish("Forged dish", (0.295, 0.219, 0.155), 0.9, 0.235, 0.32, grid=grid),
        "rim": finish("Forged titanium", (0.28, 0.205, 0.135), 0.88, 0.24, 0.32),
        "disc": finish("Brake rotor", (0.145, 0.16, 0.18), 0.83, 0.45),
        "stripe": finish("Champagne accent", (0.98, 0.62, 0.19), 0.58, 0.21, 0.34),
        "led": finish("Warm white lamps", (1, 0.68, 0.32), 0.15, 0.12, 0.3, 7),
        "rear": finish("Tail lamps", (0.81, 0.008, 0.001), 0.25, 0.16, 0.55, 2.2),
    }


# Design coordinates in metres: +X forward, origin midway between the axles.
AXLES = [(-1.36, 0.365, 0.347), (1.26, 0.343, 0.282)]
WIDTH = profile(
    [
        (-2.29, 0.935),
        (-2.02, 1.018),
        (-1.36, 1.052),
        (-0.67, 0.974),
        (-0.08, 0.947),
        (0.82, 0.99),
        (1.29, 1.032),
        (1.75, 0.985),
        (2.24, 0.846),
    ]
)
SPINE = profile(
    [
        (-2.29, 0.683),
        (-1.84, 0.704),
        (-1.12, 0.638),
        (-0.42, 0.605),
        (0.4, 0.564),
        (0.91, 0.485),
        (1.44, 0.427),
        (1.84, 0.325),
        (2.24, 0.267),
    ]
)
BROW = profile(
    [
        (-2.29, 0.731),
        (-1.9, 0.806),
        (-1.36, 0.892),
        (-0.94, 0.79),
        (-0.25, 0.625),
        (0.26, 0.597),
        (0.79, 0.713),
        (1.26, 0.847),
        (1.56, 0.766),
        (1.94, 0.558),
        (2.24, 0.301),
    ]
)


def deck(x, t):
    w = WIDTH(x)
    a = abs(t)
    ridge = smooth(0.26, 0.78, a)
    z = SPINE(x) + (BROW(x) - SPINE(x)) * ridge
    z -= (0.046 + 0.031 * smooth(0.48, 1.23, x)) * smooth(0.8, 1, a)
    r = x - 0.326 * smooth(1.46, 2.24, x) * a**3.2 + 0.104 * smooth(-1.97, -2.29, x) * a**4
    return r, t * w, z


def arch(x):
    for center, r, _ in AXLES:
        a = r + 0.037
        if abs(x - center) <= a:
            return r + sqrt(max(0, a * a - (x - center) ** 2))
    return 0.12


def flank(x, t, side):
    xx, y, top = deck(x, side)
    z = top + (arch(x) - top) * t
    taper = 0.145 * (1 - smooth(0.21, 0.62, z)) * (1 - 0.89 * smooth(0.57, 0.93, abs(x)))
    return xx, side * (abs(y) + 0.012 * sin(pi * t) - taper), z


def cockpit(x, t):
    w = CANOPY_WIDTH(x)
    bottom = deck(x, w / WIDTH(x))[2] - 0.018
    z = bottom + (ROOF(x) - bottom) * max(0, 1 - abs(t) ** 3.35) ** 0.62
    return x, w * t, z


CANOPY_WIDTH = profile(
    [
        (-1.33, 0.49),
        (-1, 0.604),
        (-0.54, 0.669),
        (-0.14, 0.668),
        (0.34, 0.613),
        (0.77, 0.535),
        (1.04, 0.36),
    ]
)
ROOF = profile(
    [
        (-1.33, 0.669),
        (-1.08, 0.819),
        (-0.71, 1.032),
        (-0.37, 1.114),
        (-0.125, 1.128),
        (0.15, 1.10),
        (0.49, 0.964),
        (0.87, 0.677),
        (1.04, 0.472),
    ]
)


def raised(p, h):
    return p[0], p[1], p[2] + h


def shell(group, p):
    xs = samples(-2.29, 2.24, 146)
    for center, r, _ in AXLES:
        for sign in (-1, 1):
            xs.extend(center + sign * (r + 0.037 + gap) for gap in (-0.004, 0, 0.001))
    xs = sorted(set(xs))
    patch(
        group,
        "Shoulders and nose",
        xs,
        samples(-1, 1, 72),
        deck,
        p["paint"],
        lambda x, t: (x * 14, 16 * t),
    )
    for s in (-1, 1):
        patch(
            group,
            "Side panel",
            xs,
            samples(0, 1, 16),
            lambda x, u, s=s: flank(x, u, s),
            p["paint"],
            lambda x, u: (x * 14, u * 8),
            reverse=s < 0,
        )
        for c, r, _ in AXLES:
            pts = [(c + (r + 0.037) * cos(a), r + (r + 0.037) * sin(a)) for a in samples(0, pi, 88)]
            pts = [(pts[0][0], 0.125), *pts, (pts[-1][0], 0.125)]
            trim(
                group,
                "Wheel arch",
                [(x, s * (WIDTH(x) + 0.001), z) for x, z in pts],
                0.009,
                p["trim"],
            )
            patch(
                group,
                "Wheel well",
                range(len(pts)),
                [0, 1],
                lambda i, u, pts=pts, s=s: (
                    pts[i][0],
                    s * (WIDTH(pts[i][0]) - 0.41 * u),
                    pts[i][1],
                ),
                p["black"],
            )
        box(group, "Sill", (-0.03, s * 0.892, 0.126), (1.75, 0.15, 0.101), p["trim"], 0.025)
        box(
            group,
            "Sill highlight",
            (-0.027, s * 0.968, 0.157),
            (1.68, 0.009, 0.012),
            p["stripe"],
            0.004,
        )

        # Windowed side intake, its lip and the door shut line are projected onto the flank.
        def outside(x, t, extra=0.003, s=s):
            xx, y, z = flank(x, t, s)
            return xx, y + s * extra, z

        def duct(a, d):
            return outside(
                -0.664 + d * (0.177 * cos(a) + 0.075 * sin(a)), 0.45 + 0.316 * d * sin(a), 0.008
            )

        patch(group, "Cooling inlet", samples(0, tau, 56), samples(0.0001, 1, 15), duct, p["black"])
        trim(group, "Intake lip", [duct(a, 1) for a in samples(0, tau, 56)], 0.012, p["trim"])
        for j in (-1, 0, 1):
            trim(
                group,
                "Louvre",
                [outside(-0.665 + 0.13 * u, 0.45 + 0.132 * j, 0.013) for u in samples(-1, 1, 12)],
                0.008,
                p["disc"],
            )
        seams = [
            outside(x, t) for x, t in [(-0.867, 0), (-0.883, 0.5), (-0.876, 0.77), (-0.82, 0.87)]
        ]
        seams.extend(outside(x, 0.873) for x in samples(-0.8, 0.462, 30))
        seams.extend(
            outside(x, t) for x, t in [(0.521, 0.8), (0.616, 0.36), (0.592, 0.09), (0.552, 0)]
        )
        trim(group, "Door seam", seams, 0.0032, p["trim"])
        for x in (-0.867, 0.552):
            trim(
                group,
                "Door cut",
                [raised(deck(x, s * t), 0.002) for t in samples(0.60, 1, 28)],
                0.003,
                p["trim"],
            )
        for t in (0.143, 0.179):
            trim(
                group,
                "Pinstripe",
                [raised(deck(x, s * t), 0.003) for x in xs],
                0.006 if t < 0.15 else 0.002,
                p["stripe"],
            )
        for i in range(6):
            x = -2.014 + i * 0.09
            trim(
                group,
                "Engine vent",
                [raised(deck(x, s * t), 0.002) for t in samples(0.22, 0.62, 10)],
                0.02,
                p["trim"],
            )
        lamps(group, p, s)
        trim(
            group,
            "Front blade",
            [
                (flank(x, 1, s)[0], flank(x, 1, s)[1] + s * 0.003, 0.116)
                for x in samples(1.66, 2.24, 30)
            ],
            0.023,
            p["trim"],
        )
        for k in range(4):
            x = 1.296 + 0.05 * k
            trim(
                group,
                "Bonnet cooling slot",
                [
                    raised(deck(x - 0.02 * v * v, s * (0.247 + 0.074 * v)), 0.002)
                    for v in samples(-1, 1, 12)
                ],
                0.012,
                p["trim"],
            )
        for k in range(4):
            x = 0.86 + 0.062 * k
            trim(
                group,
                "Fender slit",
                [raised(deck(x, s * t), 0.002) for t in samples(0.683, 0.853, 14)],
                0.009,
                p["black"],
            )

    for x in (-2.29, 2.24):

        def end(t, u, x=x):
            xx, y, z = deck(x, t)
            return xx, y, (1 - u) * z + u * 0.12

        patch(
            group,
            "Fascia",
            samples(-1, 1, 72),
            samples(0, 1, 12),
            end,
            p["paint"],
            lambda t, u, x=x: (t * 14, u * (6 if x < 0 else 2)),
            reverse=x > 0,
        )
        trim(group, "Splitter", [end(t, 1) for t in samples(-1, 1, 64)], 0.027, p["black"])
    box(group, "Undertray", (-0.03, 0, 0.126), (4.32, 1.35, 0.092), p["black"], 0.045)

    def grille(a, r, offset=0):
        t = 0.608 * r * (abs(cos(a)) ** 0.52) * (1 if cos(a) > 0 else -1)
        z = 0.199 + 0.068 * r * (abs(sin(a)) ** 0.62) * (1 if sin(a) > 0 else -1)
        x, y, _ = deck(2.24, t)
        return x + 0.005 + offset, y, z

    loop = samples(0, tau, 112)
    patch(group, "Radiator", loop, samples(0.001, 1, 24), grille, p["black"])
    trim(group, "Grille lip", [grille(a, 1, 0.003) for a in loop], 0.013, p["trim"])
    for i in range(-14, 15):
        x, y, _ = deck(2.24, i * 0.038)
        box(group, "Core divider", (x + 0.007, y, 0.199), (0.005, 0.004, 0.09), p["trim"])
    for z in (0.166, 0.199, 0.232):
        trim(
            group,
            "Grille blade",
            [(deck(2.24, t)[0] + 0.009, 0.846 * t, z) for t in samples(-0.554, 0.554, 48)],
            0.003,
            p["disc"],
        )
    for side in (-1, 1):

        def intake(a, u, side=side):
            x, y, _ = deck(2.24, side * (0.796 + 0.116 * cos(a) * u))
            return x + 0.006, y, 0.187 + 0.042 * sin(a) * u

        patch(group, "Brake duct", loop, samples(0.001, 1, 10), intake, p["black"])
        trim(group, "Duct lip", [intake(a, 1) for a in loop], 0.005, p["trim"])
    box(group, "Transom", (-2.285, 0, 0.446), (0.036, 1.504, 0.334), p["trim"], 0.017)
    for s in (-1, 1):
        box(group, "Brake lamp", (-2.307, s * 0.502, 0.494), (0.026, 0.429, 0.06), p["rear"], 0.012)
        box(
            group, "Fin", (-2.035, s * 0.742, 0.855), (0.212, 0.024, 0.354), p["trim"], 0.01
        ).rotation_euler.y = -0.22
        box(group, "End plate", (-2.116, s * 0.993, 1.04), (0.307, 0.021, 0.137), p["trim"], 0.01)
    patch(
        group,
        "Aerofoil",
        samples(-1, 1, 10),
        samples(-1, 1, 46),
        lambda t, y: (-2.11 + 0.16 * t, 0.994 * y, 1.045 - 0.028 * t + 0.013 * t * t),
        p["paint"],
        lambda t, y: (2 * t, 20 * y),
    ).modifiers.new("Skin", "SOLIDIFY").thickness = 0.023


def lamps(group, p, s):
    # Fit every housing, inset and luminous strip to the changing curvature of the fender.
    def offset(u, v):
        a, b = u * 0.234, v * 0.158
        return 1.876 + a, s * (0.767 + b - 0.15 * a)

    def cover(u, v, h=0):
        return raised(deck(*offset(u, v)), 0.006 + h + 0.013 * max(0, 1 - u * u - v * v))

    def lens(a, r):
        return cover(r * cos(a), r * sin(a))

    loop = samples(0, tau, 72)
    patch(group, "Lamp bucket", loop, samples(0.0001, 1, 24), lens, p["black"])
    trim(group, "Lens seal", [lens(a, 1) for a in loop], 0.008, p["trim"])
    trim(
        group,
        "Running light",
        [raised(lens(a, 0.9), 0.006) for a in samples(-1.14, 1.17, 45)],
        0.005,
        p["led"],
    )
    for k in (-1, 1):

        def puck(a, r, k=k):
            return cover(
                0.082 + r * 0.328 * cos(a),
                k * 0.387 + 0.316 * r * sin(a),
                0.006 + 0.006 * (1 - r * r),
            )

        patch(group, "Headlight optic", loop, samples(0.001, 1, 10), puck, p["led"])
        for r, mat, thickness in [(1.19, "chrome", 0.006), (1.05, "trim", 0.005)]:
            trim(group, "Concentric bezel", [puck(a, r) for a in loop], thickness, p[mat])


def canopy(group, p):
    for a, b in [(-1.33, -0.775), (-0.775, 0.108), (0.108, 1.04)]:
        roof = a == -0.775
        for lo, hi in [(-1, -0.738), (-0.738, 0.738), (0.738, 1)]:
            patch(
                group,
                "Roof" if roof and lo == -0.738 else "Glazing",
                samples(a, b, 34),
                samples(lo, hi, 36),
                cockpit,
                p["paint" if roof and lo == -0.738 else "glass"],
                lambda x, t: (x * 13, t * 11),
            )
    for s in (-1, 1):
        trim(
            group,
            "Window rail",
            [cockpit(x, 0.738 * s) for x in samples(-1.28, 1.015, 76)],
            0.019,
            p["trim"],
        )
        trim(
            group,
            "Gutter",
            [cockpit(x, 0.745 * s) for x in samples(-1.26, 1.0, 65)],
            0.011,
            p["chrome"],
        )
        trim(
            group,
            "Window seal",
            [cockpit(x, 0.997 * s) for x in samples(-1.28, 1, 83)],
            0.017,
            p["black"],
        )
        for x in (-0.78, 0.11):
            trim(
                group,
                "Roof rib",
                [cockpit(x, s * t) for t in samples(0, 0.74, 28)],
                0.008,
                p["trim"],
            )
        trim(
            group,
            "B-pillar",
            [cockpit(-0.71 - 0.136 * v, s * (0.74 + 0.26 * v)) for v in samples(0, 1, 24)],
            0.029,
            p["trim"],
        )
        trim(
            group,
            "Mirror post",
            [(0.414, 0.657 * s, 0.676), (0.41, 0.718 * s, 0.739), (0.4, 0.838 * s, 0.764)],
            0.014,
            p["trim"],
        )
        box(
            group,
            "Mirror housing",
            (0.4, 0.872 * s, 0.791),
            (0.121, 0.195, 0.088),
            p["paint"],
            0.043,
        )
        box(group, "Mirror", (0.338, 0.872 * s, 0.791), (0.009, 0.154, 0.062), p["chrome"], 0.004)


def wheel(group, p, center, r, width, side):
    y = side * (WIDTH(center) - 0.016 - width / 2)

    def radial(a, d, h):
        return center + d * cos(a), y + side * h, r + d * sin(a)

    h = width / 2
    angles = samples(0, tau, 96)

    def turn(name, section, mat):
        patch(
            group,
            name,
            angles,
            range(len(section)),
            lambda a, i: radial(a, *section[i]),
            p[mat],
            (lambda a, i: (a * 44 / tau, i * 0.5)),
            reverse=side > 0,
        )

    section = [(0.635 * r, -h), (0.9 * r, -h), (0.973 * r, -h + 0.013), (r, -h + 0.037)]
    for k in (-0.57, -0.19, 0.19, 0.57):
        section.extend(
            [
                (r, h * k - 0.005),
                (r - 0.008, h * k - 0.003),
                (r - 0.008, h * k + 0.003),
                (r, h * k + 0.005),
            ]
        )
    section.extend(
        [
            (r, h - 0.037),
            (0.99 * r, h - 0.018),
            (0.965 * r, h - 0.008),
            (0.934 * r, h),
            (0.885 * r, h + 0.004),
            (0.831 * r, h + 0.006),
            (0.775 * r, h + 0.005),
            (0.726 * r, h),
            (0.67 * r, h - 0.004),
            (0.636 * r, h - 0.01),
        ]
    )
    turn("Slick with rain grooves", section, "tire")
    turn("Barrel", [(r * 0.676, h), (r * 0.676, -h), (0.01, -h), (0.01, h - 0.048)], "trim")
    turn(
        "Billet rim",
        [
            (r * 0.678, h - 0.013),
            (r * 0.687, h + 0.006),
            (r * 0.672, h + 0.011),
            (r * 0.653, h + 0.011),
            (r * 0.638, h + 0.005),
            (r * 0.626, h - 0.036),
        ],
        "wheel",
    )
    turn("Rotor", [(0.016, h - 0.051), (r * 0.534, h - 0.051), (r * 0.534, h - 0.066)], "disc")
    turn(
        "Centre lock",
        [
            (0.076, h - 0.046),
            (0.076, h - 0.012),
            (0.06, h + 0.006),
            (0.018, h + 0.012),
            (0, h + 0.012),
        ],
        "wheel",
    )
    turn("Nut", [(0.035, h), (0.035, h + 0.022), (0.028, h + 0.027), (0, h + 0.027)], "chrome")
    for j in range(10):
        a = tau * j / 10

        def spoke(point, a=a):
            radius, angle, height = point
            return radial(a + angle, r * radius, h + height)

        for spr in (-1, 1):
            outline = [
                (0.17, -0.082, -0.007),
                (0.37, -0.049, -0.025),
                (0.655, 0.12 * spr - 0.036, -0.004),
                (0.664, 0.12 * spr + 0.036, -0.003),
                (0.37, 0.061, -0.021),
                (0.17, 0.082, -0.007),
            ]
            verts = [spoke((d, t, z - dz)) for dz in (0.0, 0.033) for d, t, z in outline]
            faces = [tuple(range(6)), tuple(reversed(range(6, 12)))] + [
                (i, i + 6, (i + 1) % 6 + 6, (i + 1) % 6) for i in range(6)
            ]
            mesh(
                group,
                "Split spoke",
                verts,
                faces,
                p["wheel"],
                uv=[
                    (u, v)
                    for k in range(2)
                    for u, v in (
                        (0.055, 0.042),
                        (0.055, 1),
                        (0.055, 3),
                        (0.945, 3),
                        (0.945, 1),
                        (0.945, 0.042),
                    )
                ],
                bevel=0.003,
                smooth=False,
            )
        if j % 2 == 0:
            box(
                group, "Lug", radial(a, 0.048, h + 0.006), (0.017, 0.025, 0.017), p["chrome"], 0.005
            ).rotation_euler.y = -a
    for rad, depth in [(0.727, 0.0016), (0.923, 0.0014), (0.63, 0.0025)]:
        trim(
            group,
            "Sidewall bead",
            [radial(a, r * rad, h + 0.004) for a in angles],
            depth,
            p["trim"] if rad > 0.7 else p["rim"],
        )
    box(
        group,
        "Caliper",
        (center - 0.125, y + side * (h - 0.057), r),
        (0.075, 0.051, 0.159),
        p["stripe"],
        0.021,
    )


def sky(scene):
    world = bpy.data.worlds.new("Blue hour")
    scene.world = world
    world.use_nodes = True
    g = Nodes(world.node_tree)
    direction = g.node("TexCoord").outputs["Generated"]

    def dot(v):
        return g.node("VectorMath", direction, v, operation="DOT_PRODUCT").outputs["Value"]

    height = g.math("ADD", 0.22, g.math("MULTIPLY", dot((0, 0, 1)), 2.7))
    right = g.math("ADD", 0.43, g.math("MULTIPLY", dot((0.82, 0.57, 0)), 1.42))
    cold = g.ramp(
        height,
        [
            (0.0, (0.057, 0.108, 0.185)),
            (0.22, (0.336, 0.53, 0.82)),
            (0.52, (0.038, 0.129, 0.241)),
            (1, (0.002, 0.011, 0.05)),
        ],
    )
    warm = g.ramp(
        height,
        [
            (0, (0.14, 0.19, 0.254)),
            (0.22, (4.9, 1.63, 0.419)),
            (0.37, (1.96, 0.584, 0.167)),
            (0.68, (0.138, 0.125, 0.215)),
            (1, (0.012, 0.025, 0.088)),
        ],
    )
    gradient = g.node("MixRGB", right, cold, warm)
    noise = g.node("TexNoise", direction)
    noise.inputs["Scale"].default_value = 18
    noise.inputs["Roughness"].default_value = 0.62
    noise.inputs["Detail"].default_value = 7
    alpha = g.node(
        "MapRange",
        g.math("SUBTRACT", noise.outputs[0], g.math("MULTIPLY", height, 0.41)),
        0.25,
        0.47,
        0,
        1,
    ).outputs[0]
    haze = g.ramp(
        noise.outputs[0],
        [
            (0.12, (0.07, 0.144, 0.265)),
            (0.42, (0.363, 0.401, 0.513)),
            (0.64, (0.076, 0.137, 0.242)),
            (0.92, (0.032, 0.072, 0.137)),
        ],
    )
    low = g.node(
        "MapRange", height, 0.565, 0.158, 0.0, 1.0, interpolation_type="SMOOTHSTEP"
    ).outputs[0]
    sunlit = g.ramp(
        noise.outputs[0],
        [
            (0.21, (0.31, 0.15, 0.16)),
            (0.43, (2.66, 1.22, 0.38)),
            (0.56, (0.89, 0.262, 0.12)),
            (0.74, (0.208, 0.103, 0.143)),
        ],
    )
    cloud = g.node("MixRGB", right, haze, sunlit)
    sky_color = g.node(
        "MixRGB", g.math("MULTIPLY", alpha, low), gradient.outputs[0], cloud.outputs[0]
    )
    sun = Vector((-0.6, 0.8, 0.106)) + Vector((0.8, 0.6, 0)) * 0.291
    glint = g.math("POWER", g.math("MAXIMUM", dot(tuple(sun.normalized())), 0.0), 585.0)
    mix = g.node("MixRGB", glint, sky_color.outputs[0], (3.4, 1.18, 0.32, 1), blend_type="ADD")
    bg = world.node_tree.nodes.get("Background")
    bg.inputs[1].default_value = 0.72
    world.node_tree.links.new(mix.outputs[0], bg.inputs[0])
    bg.location = (mix.location.x + 240, 0)
    world.node_tree.nodes.get("World Output").location = (bg.location.x + 230, 0)


def stage(group):
    mat = finish("Polished basalt", (0.021, 0.031, 0.048), 0.78, 0.145, 0.125)
    tree = mat.node_tree
    g = Nodes(tree)
    noise = g.node("TexNoise", g.node("NewGeometry").outputs[0])
    noise.inputs["Scale"].default_value = 53
    noise.inputs["Detail"].default_value = 4
    bump = g.node("Bump", 0.175, 0.0018, noise.outputs[0])
    bsdf = tree.nodes.get("Principled BSDF")
    tree.links.new(bump.outputs[0], bsdf.inputs["Normal"])
    bsdf.location = (bump.location.x + 230, 0)
    pos = g.node("NewGeometry").outputs[0]
    dist = g.node("VectorMath", pos, operation="LENGTH").outputs["Value"]
    blur = g.node("MapRange", dist, 6.0, 23.0, 0.0, 1.0, interpolation_type="SMOOTHSTEP").outputs[0]
    coords = g.node("SeparateXYZ", pos)
    x, y = coords.outputs[:2]
    left = g.node(
        "MapRange",
        g.node("VectorMath", pos, (0.8, 0.6, 0.0), operation="DOT_PRODUCT").outputs["Value"],
        -3.6,
        -0.7,
        1.0,
        0.0,
    ).outputs[0]
    marks = [g.math("PINGPONG", g.math("MULTIPLY", v, 4.0), 1) for v in (x, y)]
    line = g.node("MapRange", g.math("MINIMUM", *marks), 0.0, 0.022, 1.0, 0.0).outputs[0]
    power = g.math("MULTIPLY", g.math("MULTIPLY", left, line), 1.85)
    bsdf.inputs["Emission Color"].default_value = (0.046, 0.57, 1, 1)
    tree.links.new(power, bsdf.inputs["Emission Strength"])
    faded = g.node("MixShader", blur, bsdf.outputs[0], g.node("BsdfTransparent").outputs[0])
    out = tree.nodes.get("Material Output")
    tree.links.new(faded.outputs[0], out.inputs[0])
    out.location = (faded.location.x + 240, 0)
    patch(group, "Mirror floor", [-90, 90], [-90, 90], lambda x, y: (x, y, -0.002), mat)
    right = Vector((0.80, 0.60, 0))
    up = Vector((0, 0, 1))
    normal = right.cross(up)
    for idx, (offset, color) in enumerate([(-0.62, (1, 0.316, 0.003)), (0.89, (1, 0.066, 0.002))]):
        c = right * offset + up * 1.30 - normal * (2.45 + 0.252 * idx)
        ring = finish("Amber" if not idx else "Tangerine", color, 0.74, 0.174, 0.18, 0.61)
        edge = finish("Neon edge", color, 0.1, 0.2, 0.1, 3.8)

        def point(a, r, h, c=c):
            return c + (right * cos(a) + up * sin(a)) * r + normal * h

        angle = samples(0.725, tau - 0.725, 110) if not idx else samples(0, tau, 144)
        profile = [
            (0.801, -0.078),
            (0.80, 0.064),
            (0.811, 0.094),
            (0.87, 0.123),
            (1.055, 0.112),
            (1.125, 0.105),
            (1.151, 0.085),
            (1.155, 0.062),
            (1.155, -0.064),
            (1.13, -0.094),
            (0.801, -0.078),
        ]
        patch(
            group,
            "Open arc" if not idx else "Solar ring",
            angle,
            range(len(profile)),
            lambda a, i, profile=profile: point(a, *profile[i]),
            ring,
            reverse=True,
        )
        for radius in (0.82, 1.135):
            trim(group, "Halo", [point(a, radius, 0.115) for a in angle], 0.009, edge)
        if not idx:
            for a in [angle[0], angle[-1]]:
                mesh(
                    group,
                    "End cap",
                    [point(a, *section) for section in profile[:-1]],
                    [tuple(range(len(profile) - 1))],
                    ring,
                    smooth=False,
                )


def aim(obj, at):
    obj.rotation_euler = (Vector(at) - obj.location).to_track_quat("-Z", "Y").to_euler()


def shoot(scene, group):
    for name, pos, target, power, width, height, color in [
        ("Skylight", (-0.4, -1.3, 4.1), (0, 0, 0), 490, 4.5, 1.33, (0.82, 0.935, 1)),
        ("Sunset", (2, 3.8, 2.8), (0, 0, 0.45), 1020, 4.1, 1.25, (1, 0.448, 0.183)),
        ("Long strip", (-1, -4.4, 1.68), (0, 0, 0.52), 266, 4.7, 0.47, (1, 0.849, 0.67)),
        ("Rim light", (-3.2, 0.6, 2.1), (-1, 0, 0.48), 634, 2.5, 1, (0.23, 0.588, 1)),
        ("Nose strip", (4.9, 0.6, 2.65), (1, 0, 0.31), 523, 3, 0.7, (1, 0.85, 0.68)),
    ]:
        light = bpy.data.lights.new(name, "AREA")
        light.shape, light.size, light.size_y = "RECTANGLE", width, height
        light.energy, light.color = power, color
        lamp = attach(group, name, light)
        lamp.location = pos
        aim(lamp, target)
    cam = bpy.data.cameras.new("Dolly")
    scene.camera = eye = attach(group, "Dolly", cam)
    cam.lens = 49.5
    for f, angle, dist, z in [(1, 36, 8.10, 0.94), (24, 41, 8.0, 1.09), (48, 48, 7.94, 1.29)]:
        a = radians(angle)
        eye.location = (dist * sin(a), -dist * cos(a), z)
        aim(eye, (0.15, 0, 0.925 - 0.062 * f / 48))
        eye.keyframe_insert("location", frame=f)
        eye.keyframe_insert("rotation_euler", frame=f)


def build(*, factory=False):
    """Create the procedural demo without loading a project or deleting the user's work."""
    if factory:
        if not bpy.app.background or bpy.data.filepath:
            raise ValueError("Factory mode requires a blank background session.")
        bpy.ops.wm.read_factory_settings(use_empty=True)
        scene = bpy.context.scene
    else:
        scene = bpy.data.scenes.new("Racer")
        bpy.context.window.scene = scene
    scene.name = "Racer • Solar circuit"

    def group(label):
        collection = bpy.data.collections.new(label)
        scene.collection.children.link(collection)
        return collection

    scene.frame_start, scene.frame_end, scene.render.fps = 1, 48, 24
    scene.render.engine = "CYCLES"
    scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage = (
        1280,
        720,
        100,
    )
    scene.render.filepath = "//racer-"
    scene.cycles.samples, scene.cycles.max_bounces = 16, 4
    scene.cycles.use_denoising = True
    scene.cycles.use_adaptive_sampling = False
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.view_settings.exposure = -0.5
    p = palette()
    shell(group("01 • Bodywork"), p)
    canopy(group("02 • Cockpit"), p)
    wheels = group("03 • Running gear")
    for c, r, w in AXLES:
        for side in (-1, 1):
            wheel(wheels, p, c, r, w, side)
    sky(scene)
    stage(group("04 • Horizon"))
    shoot(scene, group("05 • Camera and lighting"))
    for n, title in [(1, "Wire and paint"), (24, "Passing the rear axle"), (48, "Clear coat")]:
        scene.timeline_markers.new(title, frame=n)
    scene.frame_set(1)
    return scene


if __name__ == "__main__":
    import sys
    from pathlib import Path

    args = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    if bpy.app.background and args:
        # Save a single-scene copy that prepare.py can export after you edit it.
        target = Path(args[0]).absolute()
        if len(args) != 1 or target.suffix != ".blend" or target.exists():
            raise ValueError("Pass one new .blend path, for example -- my-racer.blend")
        build(factory=True)
        bpy.ops.wm.save_as_mainfile(filepath=str(target))
        print("Saved", target)
    else:
        build()
