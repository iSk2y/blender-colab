"""Offline tests. No account, Colab, credential store, GPU or database access."""

import contextlib
import hashlib
import io
import json
import runpy
import shutil
import sys
import tempfile
import types
import unittest
import zipfile
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills/blender-colab-starter"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(SKILL / "scripts"))
from verify import check_png, verify

from tools import build_notebook, package_release, runner

IMAGE = SKILL / "assets/preview.png"


def input_zip(folder, extra=False, altered=False):
    data = b"BLENDER" + b"fake" * 12
    sha = hashlib.sha256(data).hexdigest()
    name = folder / ("colab-input-" + sha[:12] + ".zip")
    meta = {"version": 1, "scene": {"first": 3, "last": 18, "fps": 24}, "sha256": sha}
    with zipfile.ZipFile(name, "w") as z:
        z.writestr("scene.blend", data + (b"+" if altered else b""))
        z.writestr("manifest.json", json.dumps(meta))
        if extra:
            z.writestr("../extra", "forbidden")
    return name


def rendered(folder, start, count):
    for i in range(count):
        shutil.copyfile(IMAGE, folder / f"frame-{i:03d}.png")
    meta = {
        "size": [640, 360],
        "frames": [{"number": start + i} for i in range(count)],
        "fps": 24,
        "backend": "offline-fixture",
    }
    (folder / "progress.json").write_text(json.dumps(meta))


class Checks(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_notebook_clean_and_current(self):
        doc = json.loads(build_notebook.TARGET.read_text(encoding="utf8"))
        self.assertEqual(build_notebook.notebook(), doc)
        cell = doc["cells"][1]
        self.assertEqual(cell["outputs"], [])
        self.assertIsNone(cell["execution_count"])
        self.assertNotIn("accelerator", doc["metadata"])
        compile("".join(cell["source"]), "starter", "exec")

    def test_only_declared_files_are_packaged(self):
        with contextlib.redirect_stdout(io.StringIO()):
            package_release.build(self.root / "dist")
        with zipfile.ZipFile(self.root / "dist/blender-colab-starter.zip") as z:
            names = {Path(p).relative_to("blender-colab-starter").as_posix() for p in z.namelist()}
            self.assertEqual(names, set(package_release.BUNDLE))
            self.assertTrue(
                {"assets/Blender_Colab.ipynb", "assets/preview.png", "SKILL.md"} <= names
            )
        with (
            patch.object(package_release, "ROOT", self.root),
            patch.object(package_release, "PROJECT", ("guide.md",)),
        ):
            (self.root / "guide.md").write_text("someone" + "@" + "example.invalid")
            with self.assertRaises(ValueError):
                package_release.collect()

    def test_preflight_without_gpu(self):
        with (
            patch.object(runner.platform, "system", return_value="Linux"),
            patch.object(runner.platform, "machine", return_value="x86_64"),
            patch.object(
                runner.shutil, "disk_usage", return_value=types.SimpleNamespace(free=8 * 10**9)
            ),
            patch.object(runner.shutil, "which", return_value=None),
            patch.object(runner, "run") as proc,
        ):
            with self.assertRaisesRegex(ValueError, "nvidia-smi"):
                runner.preflight(self.root, 1)
            proc.assert_not_called()

    def test_no_execution_after_bad_installer(self):
        def fake_download(args, timeout, folder, step):
            (folder / "blender.tar.xz").write_bytes(b"not blender")

        with (
            patch.object(runner.shutil, "which", return_value="test"),
            patch.object(
                runner.shutil, "disk_usage", return_value=types.SimpleNamespace(free=8 * 10**9)
            ),
            patch.object(runner, "run", side_effect=fake_download) as process,
            contextlib.redirect_stdout(io.StringIO()),
        ):
            with self.assertRaisesRegex(ValueError, "摘要"):
                runner.setup(self.root)
            self.assertEqual(process.call_count, 1)

    def test_start_and_end(self):
        scene = runner.accept_bundle(input_zip(self.root), self.root)
        self.assertEqual(runner.make_job(scene, 0, 1)["start"], 3)
        self.assertEqual(runner.make_job(scene, 7, 12)["start"], 7)
        for args in [(scene, 8, 12), (scene, 1, 1), (None, 0, 240), (None, 1.4, 1)]:
            with self.assertRaises(ValueError):
                runner.make_job(*args)

    def test_block_extra_entry(self):
        with self.assertRaises(ValueError):
            runner.accept_bundle(input_zip(self.root, extra=True), self.root)
        self.assertFalse((self.root / "scene.blend").exists())

    def test_block_changed_blend(self):
        with self.assertRaises(ValueError):
            runner.accept_bundle(input_zip(self.root, altered=True), self.root)
        self.assertFalse((self.root / "scene.blend").exists())

    def test_partial_never_claims_mp4(self):
        rendered(self.root, 4, 2)
        path, result = runner.package(self.root, runner.make_job(None, 4, 12), "timeout", verify)
        self.assertFalse(result["complete"])
        self.assertEqual(path.name, "partial.zip")
        self.assertNotIn("preview.mp4", result["sha256"])

    def test_broken_png(self):
        b = bytearray(IMAGE.read_bytes())
        b[len(b) // 2] ^= 1
        with self.assertRaises(ValueError):
            check_png(bytes(b), [640, 360])
        with self.assertRaises(ValueError):
            check_png(IMAGE.read_bytes()[:-1], [640, 360])

    def test_wrong_frame(self):
        rendered(self.root, 6, 1)
        with self.assertRaises(ValueError):
            runner.package(self.root, runner.make_job(None, 4, 1), "", verify)

    def test_stop_before_any_setup(self):
        for mode, answers in [("demo", ["no"]), ("project", ["GO", "STOP"])]:
            with self.subTest(mode=mode):
                files, received = self.simulate(mode, answers, stop=True)
                files.upload.assert_not_called()
                self.assertFalse(received)

    def simulate(self, mode, answers, stop=False):
        # Compile the exact cell sources, replace only the cloud, browser and Blender boundary.
        cell = build_notebook.code()
        prefix, ending = cell[: -len(build_notebook.CALL)], build_notebook.CALL
        cell_path = self.root / "cell.py"
        cell_path.write_text(prefix, encoding="utf8")
        scope = runpy.run_path(str(cell_path))
        end_path = self.root / "action.py"
        end_path.write_text(ending, encoding="utf8")
        for key, file in [
            ("bc_render.py", ROOT / "tools/render.py"),
            ("bc_prepare.py", SKILL / "scripts/prepare.py"),
            ("bc_racer.py", SKILL / "scripts/racer.py"),
        ]:
            self.assertEqual(scope["scripts"][key], file.read_text(encoding="utf8"))
        files, display, received = Mock(), Mock(), []

        def upload(target_dir):
            folder = Path(target_dir)
            self.assertTrue(folder.is_dir())
            name = input_zip(folder)
            return {str(name): name.read_bytes()}

        def fake_launch(folder, binary, job):
            self.assertEqual(job["custom"], mode == "project")
            self.assertEqual((folder / "scene.blend").exists(), mode == "project")
            self.assertEqual((folder / "bc_racer.py").exists(), mode == "racer")
            rendered(folder, job["start"], job["count"])
            return ""

        files.upload.side_effect = upload
        files.download.side_effect = lambda path: received.append(verify(path))
        modules = {
            "google.colab": types.SimpleNamespace(files=files),
            "IPython.display": types.SimpleNamespace(display=display, Image=Mock()),
        }
        # Functions resolve their dependencies in the original module globals.
        scope["interactive"].__globals__.update(
            preflight=Mock(return_value="fake"), setup=Mock(), launch=fake_launch
        )
        scope.update(mode=mode, setup=scope["interactive"].__globals__["setup"])
        with (
            patch.dict(sys.modules, modules),
            patch("builtins.input", side_effect=answers),
            patch.object(tempfile, "mkdtemp", return_value=str(self.root)),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            if stop:
                with self.assertRaises(ValueError):
                    runpy.run_path(str(end_path), init_globals=scope)
                scope["setup"].assert_not_called()
            else:
                runpy.run_path(str(end_path), init_globals=scope)
                display.assert_called_once()
                files.download.assert_called_once()
                self.assertTrue(received[0]["complete"])
        return files, received

    def test_demo_never_uploads(self):
        files, received = self.simulate("demo", ["GO"])
        files.upload.assert_not_called()
        self.assertEqual(received[0]["start"], 1)

    def test_racer_uses_only_bundled_assets(self):
        files, received = self.simulate("racer", ["GO"])
        files.upload.assert_not_called()
        spec = received[0]["series"]
        self.assertEqual(spec["mode"], "racer")
        self.assertEqual(spec["source"], runner.digest(SKILL / "scripts/racer.py"))
        self.assertEqual(spec["fps"], 24)

    def test_racer_cancelled_before_installation(self):
        files, received = self.simulate("racer", ["no"], stop=True)
        files.upload.assert_not_called()
        self.assertFalse(received)

    def test_custom_only_uploads_after_two_prompts(self):
        files, received = self.simulate("project", ["GO", "UPLOAD"])
        files.upload.assert_called_once()
        self.assertEqual(received[0]["start"], 3)

    @unittest.skipUnless(
        shutil.which("ffmpeg") and shutil.which("ffprobe"), "needs ffmpeg + ffprobe"
    )
    def test_encode_and_decode(self):
        rendered(self.root, 1, 12)
        path, result = runner.package(self.root, runner.make_job(None, 1, 12), "", verify)
        self.assertEqual(path.name, "preview.zip")
        self.assertIn("preview.mp4", result["sha256"])
        self.assertTrue(result["complete"])


if __name__ == "__main__":
    unittest.main()
