"""Run after blender_hd.py with a fresh output folder and Python 3.10+."""

import json
import shutil
import sys
from pathlib import Path

base = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(base))
sys.path.insert(0, str(base / "skills" / "blender-colab-starter" / "scripts"))
import resume
from verify import verify

from tools import build_notebook, runner

fixtures, out = map(Path, sys.argv[1:3])
out.mkdir()
batches = out / "parts"
batches.mkdir()
info = runner.accept_bundle(next(fixtures.glob("colab-input-*.zip")), out)
source = runner.digest(out / "scene.blend")
renderer = runner.hashlib.sha256(
    (
        runner.SHA256
        + (base / "tools/render.py").read_text()
        + (build_notebook.SKILL / "scripts/prepare.py").read_text()
    ).encode()
).hexdigest()
common = {"source": source, "renderer": renderer}


def package(label, job, warning=""):
    target = out / label
    shutil.copytree(fixtures / label, target)
    result, doc = runner.package(target, job, warning, verify)
    assert verify(result) == doc
    return result, doc


for key, number, res, samples in (("hd", 1, "720p", 8), ("full", 36, "1080p", 16)):
    path, doc = package(key, runner.make_job(info, number, 1, res, samples, **common))
    print(key, doc["size"], doc["series"]["samples"], runner.digest(path))
code = ""
for label, start, count in (("first", 1, 12), ("middle", 6, 12), ("last", 18, 8)):
    job = runner.make_job(info, 1, 25, resume_code=code, **common)
    assert (job["start"], job["count"]) == (start, count)
    path, doc = package(label, job, "simulated timeout" if label == "first" else "")
    code = doc["resume"]
    shutil.copyfile(path, batches / path.name)
    status = resume.main([str(batches)])
    assert status == (0 if label == "last" else 2)
    print(label, len(doc["frames"]), doc["complete"], path.name)
assert not code
assert resume.main([str(batches), "--output", str(out / "joined.mp4")]) == 0
assert (
    len({runner.digest(f) for d in ("first", "middle", "last") for f in (out / d).glob("*.png")})
    == 25
)
print("VERIFIED_HD_AND_25_DISTINCT_FRAMES", runner.digest(out / "joined.mp4"))
(out / "report.json").write_text(
    json.dumps(
        {
            "samples": [8, 16],
            "dimensions": [[1280, 720], [1920, 1080]],
            "frames": 25,
            "partial": 5,
            "parts": [5, 12, 8],
            "fps": info["fps"],
            "source": source,
            "mp4_sha256": runner.digest(out / "joined.mp4"),
        },
        indent=2,
    )
)
