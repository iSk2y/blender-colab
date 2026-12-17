"""Runs inside the pinned Blender binary. No files imported from the user's zip."""

import json
import math
import random
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parent
if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    from bc_prepare import inspect_scene, strip_png_metadata
else:
    from prepare import inspect_scene, strip_png_metadata


def demo():
    """A miniature winter plum branch, simple enough for a first GPU preview."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = bpy.context.scene
    s.frame_start, s.frame_end, s.render.fps = 1, 120, 24
    s.render.resolution_x, s.render.resolution_y = 640, 360
    s.view_settings.view_transform = "AgX"
    s.view_settings.look = "AgX - Medium High Contrast"
    s.world = bpy.data.worlds.new("Winter")
    s.world.color = (0.1, 0.19, 0.29)
    rng = random.Random(12)

    def material(name, rgb, roughness, metal=0):
        mat = bpy.data.materials.new(name)
        mat.use_nodes = True
        inputs = mat.node_tree.nodes["Principled BSDF"].inputs
        inputs["Base Color"].default_value = (*rgb, 1)
        inputs["Roughness"].default_value = roughness
        inputs["Metallic"].default_value = metal
        return mat

    bark = material("Bark", (0.038, 0.015, 0.013), 0.72)
    red = material("Carmine", (0.58, 0.008, 0.034), 0.36)
    rose = material("Rose", (0.77, 0.035, 0.077), 0.43)
    gold = material("Pollen", (0.96, 0.47, 0.067), 0.3, 0.45)
    white = material("Powder", (0.83, 0.9, 0.96), 0.75)
    teal = material("Twilight", (0.012, 0.064, 0.089), 1)
    moon = material("Moon", (0.87, 0.5, 0.24), 0.43)
    moon_bsdf = moon.node_tree.nodes["Principled BSDF"].inputs
    moon_bsdf["Emission Color"].default_value = (1.0, 0.57, 0.23, 1)
    moon_bsdf["Emission Strength"].default_value = 1.8
    meshes = {}

    def oval(pos, scale, mat):
        if mat not in meshes:
            bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=16)
            obj = bpy.context.object
            for face in obj.data.polygons:
                face.use_smooth = True
            obj.data.materials.append(mat)
            meshes[mat] = obj.data
        else:
            obj = bpy.data.objects.new(mat.name, meshes[mat])
            s.collection.objects.link(obj)
        obj.location = pos
        obj.scale = scale
        return obj

    def twig(points, thickness):
        c = bpy.data.curves.new("Twig", "CURVE")
        c.dimensions, c.bevel_depth, c.bevel_resolution = "3D", thickness, 3
        path = c.splines.new("BEZIER")
        path.bezier_points.add(len(points) - 1)
        for i, (p, coord) in enumerate(zip(path.bezier_points, points)):
            p.co = coord
            p.handle_left_type = p.handle_right_type = "AUTO"
            p.radius = 1 - i / len(points)
        c.materials.append(bark)
        s.collection.objects.link(bpy.data.objects.new("Twig", c))

    def bloom(x, y, z, radius):
        center = Vector((x, y - radius * 0.28, z))
        turn = rng.random() * math.pi
        for i in range(5):
            angle = turn + math.tau * i / 5
            axis = Vector((math.cos(angle), 0, math.sin(angle)))
            petal = oval(
                center + axis * (radius * 0.48),
                (0.57 * radius, 0.19 * radius, 0.46 * radius),
                rng.choice([red, red, rose]),
            )
            petal.rotation_euler = (0.32, -angle, -0.24)
        for i in range(9):
            angle = i * math.tau / 9
            tip = center + radius * Vector((0.22 * math.cos(angle), -0.49, 0.22 * math.sin(angle)))
            twig([center, tip], radius * 0.018)
            oval(tip, (0.052 * radius,) * 3, gold)

    twig(
        [
            (-3.8, 0, -1.43),
            (-2.4, 0, -0.64),
            (-1.7, 0, -0.59),
            (-0.8, 0, -0.14),
            (0.42, 0, 0.13),
            (1.33, 0.1, 0.66),
            (2.45, 0, 0.91),
        ],
        0.15,
    )
    twig([(-1.64, 0, -0.57), (-1.35, 0, 0.28), (-1.48, 0, 1.05), (-0.94, 0, 1.52)], 0.072)
    twig([(-0.05, 0, 0.04), (0.55, 0, -0.27), (1.68, 0, -0.43)], 0.047)
    for x, y, z, radius in [
        (-2.32, 0, -0.45, 0.22),
        (-1.53, 0, 0.98, 0.21),
        (-1.37, 0, 0.47, 0.3),
        (-0.72, -0.05, -0.09, 0.43),
        (-0.22, -0.05, 0.18, 0.28),
        (0.54, -0.1, -0.29, 0.19),
        (1.07, 0, 0.57, 0.31),
        (1.76, 0, 0.83, 0.15),
    ]:
        bloom(x, y, z, radius)
    for x, z in [(-0.94, 1.52), (-1.47, 1.23), (0.39, 0.2), (1.68, -0.43), (2.39, 0.94)]:
        oval((x, -0.025, z), (0.073, 0.069, 0.092), red)
    for a, b in [
        ((-2.9, -0.69), (-2.45, -0.5)),
        ((-2.38, -0.49), (-1.65, -0.46)),
        ((-1.65, -0.46), (-1.06, -0.15)),
        ((0.2, 0.14), (0.81, 0.39)),
    ]:
        x, z = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        dx, dz = b[0] - a[0], b[1] - a[1]
        oval(
            (x, -0.02, z), (math.hypot(dx, dz) * 0.54, 0.11, 0.071), white
        ).rotation_euler.y = -math.atan2(dz, dx)

    oval((2.2, 3.2, 0.65), (1.18, 0.12, 1.18), moon)
    bpy.ops.mesh.primitive_plane_add(size=40, location=(0, 4, 0), rotation=(math.pi / 2, 0, 0))
    bpy.context.object.data.materials.append(teal)
    for _ in range(94):
        x, y, z = rng.uniform(-3.4, 3.4), rng.uniform(-1.85, 2.5), rng.uniform(-2, 2.5)
        particle = oval((x, y, z), (rng.uniform(0.009, 0.033),) * 3, white)
        # Wrap only outside the frustum. Keep evaluating flakes after the original 24 frames.
        speed = rng.uniform(0.45, 1.35) / 23
        for frame in range(1, s.frame_end + 1):
            t = frame - 1
            particle.location = (
                x + 0.18 * math.sin(t * 0.032 + z),
                y,
                (z + 2.65 - speed * t) % 5.3 - 2.65,
            )
            particle.keyframe_insert("location", frame=frame)
    for pos, energy, color in [
        ((-2, -3, 4), 410, (0.84, 0.92, 1)),
        ((2.1, 1, 2.8), 600, (1, 0.55, 0.27)),
    ]:
        bpy.ops.object.light_add(type="AREA", location=pos)
        lamp = bpy.context.object
        lamp.data.energy, lamp.data.color, lamp.data.size = energy, color, 3
        lamp.rotation_euler = (-Vector(pos)).to_track_quat("-Z", "Y").to_euler()
    bpy.ops.object.camera_add(location=(0, -8.4, 0.1))
    s.camera = cam = bpy.context.object
    cam.rotation_euler = (math.pi / 2, 0, 0)
    cam.data.lens = 52
    cam.data.dof.use_dof = True
    cam.data.dof.focus_distance = 8.18
    cam.data.dof.aperture_fstop = 0.72
    cam.keyframe_insert("location", frame=1)
    cam.location.x, cam.location.y = 0.28, -7.96
    cam.keyframe_insert("location", frame=s.frame_end)
    return s


def enable_gpu(s):
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for backend in ("OPTIX", "CUDA"):
        try:
            prefs.compute_device_type = backend
            prefs.get_devices()
            gpu = next(d for d in prefs.devices if d.type == backend)
        except (ValueError, TypeError, RuntimeError, StopIteration):
            continue
        for device in prefs.devices:
            device.use = device.id == gpu.id and device.type == backend
        s.cycles.device = "GPU"
        return backend, gpu.name
    raise RuntimeError("NO_CYCLES_GPU")


def render_options(scene, job):
    series = job["series"]
    if series.get("low_vram", False):
        return False, False
    # Only these scenes have bounded, known geometry. Uploaded scenes may change every frame.
    cache = series.get("mode") in ("demo", "racer") and job["count"] > 1
    prefs = bpy.context.preferences.addons["cycles"].preferences
    gpu = scene.cycles.device == "GPU" and prefs.has_oidn_gpu_devices()
    return cache, gpu


def draw(scene, job, root, backend, device):
    r = scene.render
    r.engine = "CYCLES"
    r.use_file_extension = True
    r.use_sequencer = r.use_stamp = r.use_compositing = False
    cache, gpu_oidn = render_options(scene, job)
    r.use_persistent_data = cache
    r.image_settings.file_format = "PNG"
    r.image_settings.color_mode, r.image_settings.color_depth = "RGB", "8"
    quality = job["series"]
    if quality.get("mode") in ("demo", "racer"):
        r.image_settings.compression = 30
    size = quality["size"]
    r.resolution_x, r.resolution_y = size
    r.resolution_percentage = 100
    meta = {
        "backend": backend,
        "gpu": device,
        "oidn_requested": "GPU" if gpu_oidn else "CPU",
        "persistent_data": cache,
        "blender": bpy.app.version_string,
        "frames": [],
        "fps": job["fps"],
        "size": size,
        "view": scene.view_settings.view_transform,
    }
    for i in range(job["count"]):
        number = job["start"] + i
        scene.frame_set(number)
        # Render stamps and file metadata are separate controls in Blender.
        for prop in r.bl_rna.properties:
            if prop.identifier.startswith("use_stamp_") and prop.type == "BOOLEAN":
                setattr(r, prop.identifier, False)
        r.resolution_x, r.resolution_y = size
        r.resolution_percentage = 100
        scene.cycles.use_adaptive_sampling = False
        scene.cycles.denoiser = "OPENIMAGEDENOISE"
        scene.cycles.use_denoising = True
        scene.cycles.denoising_use_gpu = gpu_oidn
        scene.cycles.samples, scene.cycles.max_bounces = quality["samples"], 4
        scene.cycles.time_limit = 0
        for layer in scene.view_layers:
            layer.samples = 0
        target = root / f"frame-{i:03d}.png"
        r.filepath = str(target)
        started = time.monotonic()
        if target.exists() or "FINISHED" not in bpy.ops.render.render(write_still=True):
            raise RuntimeError("RENDER_INCOMPLETE")
        # Strip text chunks (including custom view layer names) without re-encoding pixels.
        clean = target.with_suffix(".clean")
        clean.write_bytes(strip_png_metadata(target.read_bytes()))
        clean.replace(target)
        meta["frames"].append({"number": number, "seconds": round(time.monotonic() - started, 3)})
        (root / "progress.tmp").write_text(json.dumps(meta))
        (root / "progress.tmp").replace(root / "progress.json")
        print("FRAME_OK", number, flush=True)


def load_scene(job):
    mode = job["series"]["mode"]
    if mode == "racer":
        from bc_racer import build

        s = build(factory=True)
    else:
        s = bpy.context.scene if job["custom"] else demo()
    info = inspect_scene(s, textures=job["series"]["mode"] == "textured", exported=True)
    if job["custom"] and job["scene"] != info:
        raise ValueError("SCENE_CHANGED")
    if not info["first"] <= job["start"] <= job["start"] + job["count"] - 1 <= info["last"]:
        raise ValueError("FRAME_RANGE")
    return s


def main():
    job = json.loads((ROOT / "job.json").read_text())
    s = load_scene(job)
    s.render.engine = "CYCLES"
    backend, name = enable_gpu(s)
    print("CYCLES_DEVICE", backend, name, flush=True)
    draw(s, job, ROOT, backend, name)


if __name__ == "__main__":
    main()
