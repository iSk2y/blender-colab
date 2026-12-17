"""Explicitly local CPU smoke test. Run via Blender's -P option with a new output path."""

import sys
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
s = render.demo()
assert prepare.inspect_scene(s)["first"] == 1
s.render.engine = "CYCLES"
s.cycles.device = "CPU"
render.draw(
    s,
    {"start": 1, "count": 12, "fps": 24, "series": {"size": [640, 360], "samples": 8}},
    out,
    "CPU-TEST",
    "offline",
)
bpy.ops.wm.save_as_mainfile(filepath=str(out / "local.blend"))
before = s.render.filepath
dest, info = prepare.export_scene()
assert before == s.render.filepath
assert dest.exists() and info["last"] == 120
for folder, number, size, samples in (("hd", 25, [1280, 720], 8), ("full", 96, [1920, 1080], 16)):
    target = out / folder
    target.mkdir()
    render.draw(
        s,
        {"start": number, "count": 1, "fps": 24, "series": {"size": size, "samples": samples}},
        target,
        "CPU-TEST",
        "offline",
    )
    assert s.cycles.samples == samples
    print("DEMO_HD_OK", number, size, samples, flush=True)
print("OFFLINE_OK")
