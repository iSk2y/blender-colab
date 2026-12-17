"""Offline checks of RC3 quality, consent, checkpoints, offline assembly and release links."""

import contextlib
import hashlib
import io
import json
import re
import runpy
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
import zipfile
from html.parser import HTMLParser
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "blender-colab-starter"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(SKILL / "scripts"))

import resume
import verify

from tools import build_notebook, colab_link, package_release, runner


class Quality(unittest.TestCase):
    def test_framing(self):
        for resolution, width, height in (
            ("360p", 640, 360),
            ("720p", 1280, 720),
            ("1080p", 1920, 1080),
        ):
            self.assertEqual(verify.output_size(640, 360, resolution), [width, height])
            self.assertEqual(verify.output_size(2160, 3840, resolution), [height, width])
            self.assertEqual(verify.output_size(1024, 1024, resolution), [height, height])
        self.assertEqual(verify.output_size(4032, 3024, "1080p"), [1440, 1080])
        self.assertEqual(verify.output_size(3840, 1600, "1080p"), [1920, 800])
        for args in [(2, 23, "720p"), (0, 5, "360p"), (720, 1280, "2160p")]:
            with self.assertRaises(ValueError):
                verify.output_size(*args)

    def test_batch_limits_and_samples(self):
        for res, cap in (("360p", 48), ("720p", 24), ("1080p", 12)):
            for sample in (8, 16, 32, 64, 128):
                job = runner.make_job(None, 0, 120, res, sample, batch=48)
                self.assertEqual(job["count"], cap)
                self.assertEqual(job["series"]["samples"], sample)
        scene = {"first": 10, "last": 3000, "width": 1080, "height": 1920, "fps": 23.976}
        job = runner.make_job(scene, 0, 2400, "1080p", source="a" * 64)
        self.assertEqual(job["start"], 10)
        self.assertEqual(job["series"]["size"], [1080, 1920])
        for bad in (0, 2401, True, 1.5):
            with self.assertRaises(ValueError):
                runner.make_job(scene, 0, bad)
        for kwargs in (
            {"samples": 2},
            {"samples": True},
            {"batch": 0},
            {"batch": 49},
            {"resolution": "4K"},
        ):
            with self.assertRaises(ValueError):
                runner.make_job(None, 0, 12, **kwargs)

    def test_resume_rejects_changed_settings_or_content(self):
        scene = {"first": 1, "last": 500, "fps": 24}
        original = {
            "info": scene,
            "start": 1,
            "count": 100,
            "resolution": "720p",
            "samples": 32,
            "source": "a" * 64,
            "renderer": "1" * 64,
        }
        spec = runner.make_job(**original)["series"]
        code = verify.continuation(spec, 13)
        for change in (
            {"start": 2},
            {"count": 101},
            {"samples": 8},
            {"resolution": "1080p"},
            {"source": "b" * 64},
            {"renderer": "2" * 64},
            {"low_vram": True},
            {"info": dict(scene, fps=30)},
        ):
            with self.assertRaises(ValueError):
                runner.make_job(**(original | change), resume_code=code)
        job = runner.make_job(**original, batch=4, resume_code=code)
        self.assertEqual((job["start"], job["count"]), (14, 4))
        for bad in (code.replace("-13-", "-14-"), code[:12], "extra" + code, code + "x"):
            with self.assertRaises(ValueError):
                runner.make_job(**original, resume_code=bad)

    def test_bad_resume_code_stops_before_project_upload(self):
        files = Mock()
        modules = {
            "google.colab": types.SimpleNamespace(files=files),
            "IPython.display": types.SimpleNamespace(Image=Mock(), display=Mock()),
        }
        code = verify.continuation({"total": 25}, 12)
        bad_codes = (
            code[:12],
            code.replace("-12-", "-13-"),
            verify.continuation({"total": 26}, 12),
        )
        with (
            patch.dict(sys.modules, modules),
            patch.object(runner, "preflight") as preflight,
            patch("builtins.input") as prompt,
        ):
            for mode in ("project", "textured"):
                for bad in bad_codes:
                    with (
                        self.subTest(mode=mode, code=bad),
                        self.assertRaisesRegex(ValueError, "续渲码"),
                    ):
                        runner.interactive(mode, 25, 1, {}, verify.verify, resume_code=bad)
            preflight.assert_not_called()
            prompt.assert_not_called()
            files.upload.assert_not_called()

    def test_resume_code_names_the_release_that_can_continue_it(self):
        spec = runner.make_job(None, 0, 48, preset="racer", source="c" * 64)["series"]
        code = verify.continuation(spec, 12)
        self.assertTrue(code.startswith(f"BC4-{verify.NOTEBOOK_VERSION}-"))
        older = verify.continuation(dict(spec, notebook="0.9.0"), 12)
        with self.assertRaisesRegex(ValueError, "v0.9.0") as caught:
            verify.parse_resume_code(older, 48)
        self.assertIn(verify.notebook_url("0.9.0"), str(caught.exception))
        self.assertIn("/blob/v0.9.0/", verify.notebook_url("0.9.0"))
        legacy = verify.continuation({k: v for k, v in spec.items() if k != "notebook"}, 12)
        self.assertTrue(legacy.startswith("BC3-"))
        with self.assertRaisesRegex(ValueError, "旧版本任务"):
            verify.parse_resume_code(legacy, 48)

    def test_final_project_frame_does_not_require_an_encoder(self):
        modules = {
            "google.colab": types.SimpleNamespace(files=Mock()),
            "IPython.display": types.SimpleNamespace(Image=Mock(), display=Mock()),
        }
        spec = runner.make_job({"first": 1, "last": 25, "fps": 24}, 0, 25, source="a" * 64)
        code = verify.continuation(spec["series"], 24)
        with (
            patch.dict(sys.modules, modules),
            patch.object(runner, "preflight", side_effect=RuntimeError("stop")) as preflight,
            contextlib.redirect_stdout(io.StringIO()),
        ):
            with self.assertRaisesRegex(RuntimeError, "stop"):
                runner.interactive("project", 25, 0, {"bc_render.py": "", "bc_prepare.py": ""},
                                   verify.verify, batch=12, resume_code=code)
        self.assertEqual(preflight.call_args.args[1], 1)

    def test_racer_range_and_resume_are_bound_to_the_scene(self):
        args = {"preset": "racer", "source": "c" * 64}
        spec = runner.make_job(None, 0, 48, **args)["series"]
        self.assertIn('"racer"', build_notebook.FORM)
        code = verify.continuation(spec, 24)
        take = runner.make_job(None, 0, 48, resume_code=code, **args)
        self.assertEqual((take["start"], take["count"], take["custom"]), (25, 12, False))
        self.assertEqual(runner.make_job(None, 48, 1, **args)["start"], 48)
        for start, count in [(0, 49), (2, 48), (49, 1)]:
            with self.assertRaises(ValueError):
                runner.make_job(None, start, count, **args)
        with self.assertRaises(ValueError):
            runner.make_job(None, 0, 48, resume_code=code)
        with self.assertRaises(ValueError):
            runner.make_job(None, 0, 48, resume_code=code, preset="racer", source="d" * 64)

    def test_form_and_input_defaults(self):
        form = build_notebook.FORM
        self.assertIn("low_vram = False", form)
        with self.assertRaises(ValueError):
            runner.make_job(None, 1, 3, low_vram="False")
        for field in ("resolution", "samples", "batch", "resume_code", "seconds", '"textured"'):
            self.assertIn(field, form)
        self.assertIn('resume_code = ""', form)
        self.assertIn("frames = 1 ", form)
        self.assertIn('resolution = "360p"', form)

    def test_release_button(self):
        with contextlib.redirect_stdout(io.StringIO()):
            colab_link.update(check=True)
        self.assertIn("/github/author/example/blob/v2/", colab_link.button("author/example", "v2"))
        readme = (ROOT / "README.md").read_text(encoding="utf8")
        stable = verify.notebook_url(verify.NOTEBOOK_VERSION)
        self.assertTrue(f"svg)]({stable})" in readme, "README button must use the stable tag")
        for repo, ref in (
            ("a/b/c", "main"),
            ("a/b", "../main"),
            ("a/b.git", "main"),
            ("a/b", "v2?"),
        ):
            with self.assertRaises(ValueError):
                colab_link.button(repo, ref)

    def test_links_in_guide(self):
        links = []
        ids = set()

        class Links(HTMLParser):
            def handle_starttag(self, tag, attrs):
                for name, value in attrs:
                    if name in ("href", "src", "poster"):
                        links.append(value)
                    if name == "id":
                        ids.add(value)

        parser = Links()
        parser.feed((SKILL / "开始使用.html").read_text())
        self.assertIn("resume", ids)
        self.assertGreater(len(links), 25)
        for path in links:
            if path.startswith("#"):
                self.assertIn(path[1:], ids)
            elif not path.startswith("https://"):
                self.assertIn(path, package_release.BUNDLE)
                self.assertTrue((SKILL / path).is_file(), path)
        for path in (ROOT / "README.md", *SKILL.glob("*.md"), *(SKILL / "guide").glob("*.md")):
            for href in re.findall(r"\]\(([^)]+)\)", path.read_text()):
                if not href.startswith(("https://", "#")):
                    target = (path.parent / href.split("#", 1)[0]).resolve()
                    self.assertTrue(target.exists() and target.is_relative_to(ROOT), href)

    def test_legacy_zip(self):
        result = verify.verify(SKILL / "guide/example-1.zip")
        self.assertTrue(result["complete"])
        self.assertEqual(result["size"], [640, 360])

    def test_licensing_survives_standalone_distribution(self):
        for name in ("LICENSE", "THIRD_PARTY_NOTICES.md"):
            self.assertIn(name, package_release.BUNDLE)
            self.assertIn(name, package_release.PROJECT)
            self.assertEqual((ROOT / name).read_bytes(), (SKILL / name).read_bytes())
        notice = (ROOT / "LICENSE").read_text(encoding="utf8")
        self.assertIn("MIT License", notice)
        self.assertIn(
            "".join("# " + line + "\n" for line in notice.splitlines()), build_notebook.code()
        )

    def test_rc3_demo_dimensions_without_path_metadata(self):
        for label, size in (("720p", [1280, 720]), ("1080p", [1920, 1080])):
            data = (SKILL / f"guide/plum-{label}.png").read_bytes()
            verify.check_png(data, size)
            cursor = 8
            while cursor < len(data):
                kind = data[cursor + 4 : cursor + 8]
                self.assertNotIn(kind, (b"tEXt", b"zTXt", b"iTXt", b"eXIf"))
                cursor += 12 + int.from_bytes(data[cursor : cursor + 4], "big")

    @unittest.skipUnless(shutil.which("ffprobe"), "needs ffprobe")
    def test_racer_media(self):
        guide = SKILL / "guide"
        verify.check_png((guide / "racer-720p.png").read_bytes(), [1280, 720])
        (stream,) = json.loads(
            subprocess.check_output(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-count_frames",
                    "-show_entries",
                    "stream=width,height,codec_name,r_frame_rate,nb_read_frames",
                    "-of",
                    "json",
                    str(guide / "racer-48.mp4"),
                ]
            )
        )["streams"]
        self.assertEqual(stream["codec_name"], "h264")
        self.assertEqual([stream["width"], stream["height"]], [1280, 720])
        self.assertEqual((stream["r_frame_rate"], stream["nb_read_frames"]), ("24/1", "48"))

    def test_release_includes_notebook_and_checksums(self):
        with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()):
            dist = Path(folder) / "release"
            package_release.build(dist)
            self.assertEqual(
                (dist / "Blender_Colab.ipynb").read_bytes(), build_notebook.TARGET.read_bytes()
            )
            sums = (dist / "SHA256SUMS").read_text().splitlines()
            self.assertEqual(len(sums), 3)
            for line in sums:
                expected, name = line.split()
                self.assertEqual(runner.digest(dist / name), expected)


class Batches(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.takes = self.root / "takes"
        self.takes.mkdir()
        self.serial = 0
        self.log = io.StringIO()
        self.context = contextlib.redirect_stdout(self.log)
        self.context.__enter__()
        self.addCleanup(self.context.__exit__, None, None, None)

    @staticmethod
    def draw(folder, start, n):
        for index in range(n):
            shutil.copyfile(SKILL / "assets/preview.png", folder / f"frame-{index:03d}.png")
        doc = {
            "fps": 24,
            "size": [640, 360],
            "backend": "local",
            "frames": [{"number": start + i, "seconds": 0.2} for i in range(n)],
        }
        (folder / "progress.json").write_text(json.dumps(doc))

    def batch(self, total, offset, done, batch=3, samples=8, warning="test"):
        self.serial += 1
        folder = self.root / str(self.serial)
        folder.mkdir()
        spec = runner.make_job(None, 0, total, samples=samples)["series"]
        code = verify.continuation(spec, offset)
        job = runner.make_job(None, 0, total, batch=batch, samples=samples, resume_code=code)
        self.draw(folder, job["start"], done)
        path, doc = runner.package(folder, job, warning, verify.verify)
        target = self.takes / f"download {self.serial}.zip"
        shutil.copyfile(path, target)
        return target, doc

    def test_racer_checkpoint_does_not_ask_for_a_project_zip(self):
        args = {"preset": "racer", "source": "a" * 64}
        job = runner.make_job(None, 0, 48, **args)
        self.draw(self.root, 1, 2)
        path, doc = runner.package(self.root, job, "interrupted", verify.verify)
        shutil.copyfile(path, self.takes / path.name)
        self.assertEqual(resume.main([str(self.takes)]), 2)
        self.assertNotIn("colab-input-", self.log.getvalue())
        self.assertIn(doc["resume"], self.log.getvalue())
        self.assertEqual(
            runner.make_job(None, 0, 48, resume_code=doc["resume"], **args)["start"], 3
        )

    def test_middle_gap_range_stops_before_good_frames(self):
        self.batch(10, 0, 2)
        self.batch(10, 7, 3)
        parts, gaps = resume.inspect_batches(self.takes)
        self.assertEqual(gaps, [(2, 7)])
        code = verify.continuation(parts[0][1]["series"], *gaps[0])
        job = runner.make_job(None, 0, 10, resume_code=code)
        self.assertEqual((job["start"], job["count"]), (3, 5))
        self.assertEqual(
            resume.main([str(self.takes), "--output", str(self.root / "missing.mp4")]), 2
        )
        self.assertFalse((self.root / "missing.mp4").exists())
        self.assertIn(code, self.log.getvalue())

    def test_multiple_holes_and_wrong_order(self):
        self.batch(16, 10, 2)
        self.batch(16, 3, 2)
        parts, gaps = resume.inspect_batches(self.takes)
        self.assertEqual(gaps, [(0, 3), (5, 10), (12, 16)])
        self.assertEqual([d["start"] for _, d in parts], [4, 11])

    def test_missing_inputs_identified_and_no_conflicting_single_package_code(self):
        scene = {"first": 10, "last": 90, "fps": 24}
        job = runner.make_job(scene, 0, 30, source="a" * 64)
        self.draw(self.root, 10, 2)
        path, doc = runner.package(self.root, job, "stopped", verify.verify)
        shutil.copyfile(path, self.takes / path.name)
        self.assertEqual(resume.main([str(self.takes)]), 2)
        self.assertIn("colab-input-aaaaaaaaaaaa.zip", self.log.getvalue())
        self.assertIn(doc["resume"], self.log.getvalue().splitlines())
        single = subprocess.run(
            [sys.executable, "-I", "-B", str(SKILL / "scripts/verify.py"), str(path)],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(single.returncode, 2)
        self.assertNotIn("BC3-", single.stdout)
        self.assertIn("resume.py", single.stdout)

    def test_ignore_zip_filename_and_do_not_extract(self):
        path, doc = self.batch(14, 0, 2)
        self.assertFalse(doc["complete"])
        self.assertTrue(doc["resume"])
        self.assertEqual(runner.make_job(None, 0, 14, resume_code=doc["resume"])["start"], 3)
        self.assertEqual(list(self.takes.iterdir()), [path])

    def test_duplicate_or_mixed_inputs_fail(self):
        p, _ = self.batch(4, 0, 2)
        q = self.takes / "duplicate.zip"
        shutil.copyfile(p, q)
        parts, gaps = resume.inspect_batches(self.takes)
        self.assertEqual((len(parts), gaps), (1, [(2, 4)]))
        self.assertIn("完全相同", self.log.getvalue())
        q.rename(self.root / "outside.zip")
        overlap, _ = self.batch(4, 0, 1, warning="stopped")
        with self.assertRaisesRegex(ValueError, "重复帧"):
            resume.inspect_batches(self.takes)
        overlap.rename(self.root / "overlap.zip")
        self.batch(4, 2, 2, samples=16)
        with self.assertRaisesRegex(ValueError, "混入"):
            resume.inspect_batches(self.takes)

    def test_corruption(self):
        src, doc = self.batch(4, 0, 2)
        for change in (
            {"series_id": "0" * 64},
            {"resume": ""},
            {"requested": 50},
            {"complete": True},
            {"size": [320, 180]},
            {"video": True},
            {"start": 2},
            {"fps": 23},
        ):
            with (
                zipfile.ZipFile(src) as source,
                zipfile.ZipFile(self.root / "bad.zip", "w") as fake,
            ):
                for n in source.namelist():
                    fake.writestr(
                        n, json.dumps(doc | change) if n == "result.json" else source.read(n)
                    )
            with self.assertRaises(ValueError):
                verify.verify(self.root / "bad.zip")

    def test_encoder_interrupted_preserves_png(self):
        for issue in (RuntimeError("codec failure"), KeyboardInterrupt()):
            with patch.object(runner, "encode", side_effect=issue):
                path, doc = self.batch(3, 0, 3, warning="")
            self.assertTrue(doc["complete"])
            self.assertFalse(doc["video"])
            self.assertNotIn("preview.mp4", verify.verify(path)["sha256"])

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "needs FFmpeg")
    def test_local_mp4_join_and_refuse_overwrite(self):
        self.batch(7, 0, 2)
        self.batch(7, 5, 2)
        self.batch(7, 2, 3)
        dest = self.root / "joined.mp4"
        args = [str(self.takes), "--output", str(dest)]
        self.assertEqual(resume.main(args), 0)
        before = runner.digest(dest)
        self.assertGreater(dest.stat().st_size, 512)
        with self.assertRaises(ValueError):
            resume.main(args)
        self.assertEqual(runner.digest(dest), before)
        check = subprocess.run(
            [sys.executable, "-I", "-B", str(SKILL / "scripts/resume.py"), str(self.takes)],
            capture_output=True,
            check=False,
            text=True,
            cwd=self.root,
        )
        self.assertEqual(check.returncode, 0, check.stderr)

    def run_cell(self, mode, answers, interrupted=False, include_images=True):
        code = build_notebook.code()
        cell = self.root / "cell.py"
        cell.write_text(code[: -len(build_notebook.CALL)], encoding="utf8")
        scope = runpy.run_path(str(cell))
        action = self.root / "action.py"
        action.write_text(build_notebook.CALL, encoding="utf8")
        files = Mock()
        display = Mock()
        results = []
        scene = {"first": 1, "last": 64, "fps": 24}
        if include_images:
            scene["textures"] = [["f" * 64, 4, 4]]

        def upload(target_dir):
            d = Path(target_dir)
            self.assertTrue(d.is_dir())
            raw = b"BLENDER" + bytes(300)
            sha = hashlib.sha256(raw).hexdigest()
            path = d / ("colab-input-" + sha[:12] + ".zip")
            with zipfile.ZipFile(path, "x") as z:
                z.writestr(
                    "manifest.json", json.dumps({"version": 1, "sha256": sha, "scene": scene})
                )
                z.writestr("scene.blend", raw)
            return {path.name: path.read_bytes()}

        def launch(folder, binary, job):
            self.assertEqual(job["series"]["mode"], mode)
            self.assertEqual(job["count"], 12)
            self.draw(folder, job["start"], 5)
            if interrupted:
                raise KeyboardInterrupt
            return "simulated stop"

        files.upload.side_effect = upload
        files.download.side_effect = lambda path: results.append(verify.verify(path))
        scope.update(
            mode=mode, frames=25, setup=Mock(), preflight=Mock(return_value="local"), launch=launch
        )
        scope["interactive"].__globals__.update(scope)
        modules = {
            "google.colab": types.SimpleNamespace(files=files),
            "IPython.display": types.SimpleNamespace(Image=Mock(), display=display),
        }
        with (
            patch.dict(sys.modules, modules),
            patch("builtins.input", side_effect=answers),
            patch.object(tempfile, "mkdtemp", return_value=str(self.root)),
        ):
            try:
                runpy.run_path(str(action), init_globals=scope)
            except ValueError:
                scope["setup"].assert_not_called()
                if answers[-1] != "UPLOAD TEXTURES":
                    files.upload.assert_not_called()
                raise
        self.assertEqual(len(results), 1)
        return files, results[0], scope

    def test_explicit_image_consent(self):
        with self.assertRaisesRegex(ValueError, "取消上传"):
            self.run_cell("textured", ["GO", "UPLOAD"])
        files, doc, scope = self.run_cell("textured", ["GO", "UPLOAD TEXTURES"])
        files.upload.assert_called_once()
        self.assertEqual(doc["series"]["source"], runner.digest(self.root / "scene.blend"))
        self.assertEqual(doc["series"]["mode"], "textured")
        scope["setup"].assert_called_once()

    def test_declared_image_mode_mismatch(self):
        with self.assertRaisesRegex(ValueError, "模式"):
            self.run_cell("textured", ["GO", "UPLOAD TEXTURES"], include_images=False)

    def test_stop_in_notebook_downloads_checkpoint_without_restarting(self):
        files, doc, scope = self.run_cell("demo", ["GO"], interrupted=True)
        self.assertFalse(doc["complete"])
        self.assertEqual(verify.read_position(doc["series"], doc["resume"]), (5, 25))
        files.upload.assert_not_called()
        files.download.assert_called_once()
        scope["setup"].assert_called_once()
        self.assertIn("断开连接", self.log.getvalue())


if __name__ == "__main__":
    unittest.main()
