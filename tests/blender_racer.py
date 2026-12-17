"""Offline Blender test of the actual notebook payload. Pass -- <new-output-dir>."""

import hashlib
import json
import runpy
import sys
from pathlib import Path

import bpy

sys.dont_write_bytecode = True
root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from tools import build_notebook

out = Path(sys.argv[sys.argv.index("--") + 1])
out.mkdir()
notebook = json.loads(build_notebook.TARGET.read_text(encoding="utf8"))
assert notebook == build_notebook.notebook()
source = "".join(notebook["cells"][1]["source"])
assert source.endswith(build_notebook.CALL)
cell = out / "cell.py"
cell.write_text(source.removesuffix(build_notebook.CALL), encoding="utf8")
scope = runpy.run_path(str(cell))
scripts = scope["scripts"]
for name in ("bc_racer.py", "bc_prepare.py", "bc_render.py"):
    (out / name).write_text(scripts[name], encoding="utf8")
sys.path.insert(0, str(out))
import bc_prepare

sys.modules["prepare"] = bc_prepare
import bc_render

digest = hashlib.sha256(scripts["bc_racer.py"].encode()).hexdigest()
job = scope["make_job"](None, 1, 48, preset="racer", source=digest)
scene = bc_render.load_scene(job)
assert len(bpy.data.scenes) == 1 and not bpy.data.libraries and not bc_prepare.image_blocks()
assert (
    scene.frame_end == 48 and scene.render.fps == 24 and scene.view_settings.view_transform == "AgX"
)
assert len(scene.collection.children) == 5
scene.render.threads_mode, scene.render.threads = "FIXED", 2
scene.cycles.device = "CPU"
assert bc_render.render_options(scene, job) == (True, False)
low_memory = scope["make_job"](None, 1, 48, preset="racer", source=digest, low_vram=True)
assert bc_render.render_options(scene, low_memory) == (False, False)
custom = scope["make_job"]({"first": 1, "last": 48, "fps": 24}, 1, 3)
assert bc_render.render_options(scene, custom) == (False, False)
poses, images = set(), set()
for n, count in [(1, 1), (24, 2), (48, 1)]:
    dest = out / str(n)
    dest.mkdir()
    take = scope["make_job"](None, n, count, preset="racer", source=digest)
    bc_render.draw(scene, take, dest, "CPU-TEST", "offline")
    assert scene.render.use_persistent_data == (count > 1)
    assert len(list(dest.glob("frame-*.png"))) == count
    pixels = (dest / "frame-000.png").read_bytes()
    scope["check_png"](pixels, [640, 360])
    scene.frame_set(n)
    poses.add(tuple(scene.camera.location))
    images.add(hashlib.sha256(pixels).hexdigest())
    receipt = json.loads((dest / "progress.json").read_text())
    assert receipt["oidn_requested"] == "CPU" and receipt["persistent_data"] == (count > 1)
    rows = receipt["frames"]
    assert [row["number"] for row in rows] == list(range(n, n + count))
assert len(poses) == len(images) == 3
print("RACER_OFFLINE_OK", len(scene.objects), "objects, 3 camera positions, no uploads")
