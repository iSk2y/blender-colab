"""Local Blender 4.5.9 smoke test. Only programmatic fixtures, no cloud account."""

import hashlib
import json
import sys
import zipfile
from pathlib import Path

import bpy

sys.dont_write_bytecode = True
base = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(base / "tools"))
sys.path.insert(0, str(base / "skills" / "blender-colab-starter" / "scripts"))
import prepare
import render

out = Path(sys.argv[sys.argv.index("--") + 1])
out.mkdir()
bpy.ops.wm.read_factory_settings(use_empty=False)
scene = bpy.context.scene
scene.frame_start, scene.frame_end = 1, 72
scene.render.resolution_x, scene.render.resolution_y = 1920, 1080
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.render.threads_mode = "FIXED"
scene.render.threads = 2
scene.view_settings.view_transform = "AgX"
cube = bpy.data.objects["Cube"]
cube.rotation_euler.z = -0.1
cube.keyframe_insert("rotation_euler", frame=1)
cube.rotation_euler.z = 2.75
cube.keyframe_insert("rotation_euler", frame=72)


def texture(obj, fmt, suffix, color):
    # Create a small calibration checker in Blender itself.
    path = out / ("original-fixture-" + "x" * 90 + "-pathcanary-" + suffix + "." + suffix)
    gen = bpy.data.images.new("checker", width=64, height=64)
    gen.pixels = [
        v
        for x in range(64)
        for y in range(64)
        for v in (color if (x // 16 + y // 16) % 2 else (0.95, 0.80, 0.56, 1))
    ]
    gen.filepath_raw, gen.file_format = str(path), fmt
    gen.save()
    bpy.data.images.remove(gen)
    img = bpy.data.images.load(str(path))
    mat = bpy.data.materials.new("Checker material")
    mat.use_nodes = True
    obj.data.materials.clear()
    obj.data.materials.append(mat)
    tree = mat.node_tree
    node = tree.nodes.new("ShaderNodeTexImage")
    node.image = img
    tree.links.new(node.outputs["Color"], tree.nodes["Principled BSDF"].inputs["Base Color"])
    return img


def blocked(callback):
    try:
        callback()
    except ValueError as exc:
        print("REJECTED", exc)
        return
    raise AssertionError("Unsafe export allowed")


one = texture(cube, "PNG", "png", (0.76, 0.035, 0.018, 1))
bpy.ops.mesh.primitive_plane_add(size=15, location=(0, 0, -1.01))
two = texture(bpy.context.object, "JPEG", "jpg", (0.022, 0.10, 0.17, 1))
blocked(lambda: prepare.inspect_scene(scene, textures=True))
for img in (one, two):
    img.pack()
blocked(lambda: prepare.inspect_scene(scene))
material = cube.data.materials[0]
material.use_fake_user = True
cube.data.materials.clear()
assert one.users > 0
blocked(lambda: prepare.inspect_scene(scene, textures=True))
cube.data.materials.append(material)
material.use_fake_user = False
assert len(prepare.inspect_scene(scene, textures=True)["textures"]) == 2
original = out / "local.blend"
scene.render.filepath = "//" + "y" * 90 + "/outputcanary"
bpy.ops.wm.save_as_mainfile(filepath=str(original))
before = hashlib.sha256(original.read_bytes()).digest()
snapshot = [(im.name, im.filepath_raw, im.packed_files[0].filepath) for im in (one, two)]
dest, info = prepare.export_scene(textures=True)
assert len(info["textures"]) == 2 and hashlib.sha256(original.read_bytes()).digest() == before
assert snapshot == [(im.name, im.filepath_raw, im.packed_files[0].filepath) for im in (one, two)]
with zipfile.ZipFile(dest) as archive:
    data = archive.read("scene.blend")
    assert not any(
        token in data
        for token in (b"original-fixture", b"pathcanary", b"outputcanary", bytes(str(out), "utf8"))
    )
    assert json.loads(archive.read("manifest.json"))["scene"] == info
restored = out / "scene.blend"
restored.write_bytes(data)
bpy.ops.wm.open_mainfile(filepath=str(restored), load_ui=False, use_scripts=False)
scene = bpy.context.scene
assert prepare.inspect_scene(scene, textures=True, exported=True) == info
assert all(max(i.size) == 64 and i.packed_file for i in prepare.image_blocks())
print("PACKED_ROUNDTRIP_OK", flush=True)
for prefix, start, count, size, samples in [
    ("hd", 1, 1, [1280, 720], 8),
    ("full", 36, 1, [1920, 1080], 16),
    ("first", 1, 5, [640, 360], 8),
    ("middle", 6, 12, [640, 360], 8),
    ("last", 18, 8, [640, 360], 8),
]:
    target = out / prefix
    target.mkdir()
    job = {
        "start": start,
        "count": count,
        "fps": info["fps"],
        "series": {"size": size, "samples": samples},
    }
    render.draw(scene, job, target, "CPU-TEST", "offline")
    assert scene.cycles.samples == samples
    print("DRAW_OK", prefix, size, samples, flush=True)
print("OFFLINE_HD_OK")
