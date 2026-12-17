"""Offline tests for repeated cells, unavailable resources and live progress."""

import contextlib
import io
import json
import runpy
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import build_notebook, runner


def install_fixture(place):
    directory = place / runner.RELEASE
    directory.mkdir()
    (directory / "support.py").write_text("good")
    binary = directory / "blender"
    binary.write_bytes(b"original")
    return binary


class Session(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.a = self.root / "plum-a"
        self.b = self.root / "plum-b"
        self.a.mkdir()
        self.b.mkdir()
        self.log = io.StringIO()
        ctx = contextlib.redirect_stdout(self.log)
        ctx.__enter__()
        self.addCleanup(ctx.__exit__, None, None, None)
        self.state = {}
        p = patch.object(runner, "_BC_INSTALLS", self.state)
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(self.purge)

    def purge(self):
        for owner, _ in self.state.values():
            owner.cleanup()

    def test_same_notebook_reexecuted_new_job(self):
        # Rebuild the functions as Colab does on Run cell. Only globals survive.
        prefix = build_notebook.code()[: -len(build_notebook.CALL)]
        script = self.root / "cell.py"
        script.write_text(prefix, encoding="utf8")
        first = runpy.run_path(str(script), init_globals={"_BC_INSTALLS": self.state})
        initial = first["setup"].__globals__
        initial["install"] = Mock(side_effect=install_fixture)
        binary = first["setup"](self.a)
        (self.a / "scene.blend").write_bytes(b"LOCAL ONLY")
        second = runpy.run_path(str(script), init_globals=first)
        new = second["setup"].__globals__
        new["install"] = Mock(side_effect=AssertionError("unexpected re-install"))
        self.assertEqual(second["setup"](self.b), binary)
        initial["install"].assert_called_once()
        new["install"].assert_not_called()
        self.assertFalse(list(self.b.iterdir()))
        self.assertIn("跳过下载和解压", self.log.getvalue())

    def test_new_kernel_or_release_never_trusts_old_cache(self):
        with patch.object(runner, "install", side_effect=install_fixture) as install:
            one = runner.setup(self.a)
            with patch.object(runner, "SHA256", "a" * 64):
                two = runner.setup(self.b)
            self.assertNotEqual(one, two)
            self.assertEqual(install.call_count, 2)

    def test_modified_library_invalidates_even_if_binary_is_unchanged(self):
        with patch.object(runner, "install", side_effect=install_fixture) as install:
            one = runner.setup(self.a)
            (one.parent / "support.py").write_text("evil")
            with self.assertRaisesRegex(ValueError, "本次未重新下载"):
                runner.setup(self.b)
            self.assertEqual(install.call_count, 1)
            self.assertFalse(self.state)
            two = runner.setup(self.b)
            self.assertNotEqual(one, two)
            self.assertEqual((two.parent / "support.py").read_text(), "good")
            self.assertEqual(install.call_count, 2)

    def test_interrupted_install_never_reused(self):
        def broken(root):
            install_fixture(root)
            raise KeyboardInterrupt

        with (
            patch.object(runner, "install", side_effect=broken),
            self.assertRaises(KeyboardInterrupt),
        ):
            runner.setup(self.a)
        self.assertFalse(self.state)
        self.assertFalse(list(self.root.glob(".bc-runtime-*")))
        with patch.object(runner, "install", side_effect=install_fixture):
            self.assertTrue(runner.setup(self.b).exists())

    def test_missing_file_does_not_silently_reinstall(self):
        with patch.object(runner, "install", side_effect=install_fixture) as install:
            one = runner.setup(self.a)
            one.unlink()
            with self.assertRaisesRegex(ValueError, "本次未重新下载"):
                runner.setup(self.b)
            self.assertFalse(self.state)
            self.assertEqual(install.call_count, 1)

    def test_no_card_driver_failure_and_ambiguous_device(self):
        with (
            patch.object(runner.platform, "system", return_value="Linux"),
            patch.object(runner.platform, "machine", return_value="x86_64"),
            patch.object(runner.shutil, "which", return_value="test"),
            patch.object(runner.shutil, "disk_usage", return_value=SimpleNamespace(free=8 * 10**9)),
            patch.object(runner, "setup") as setup,
            patch.object(runner, "run") as query,
        ):
            for response in ("No devices were found", "A\nB", "", "NVIDIA-SMI has failed"):
                query.return_value = response
                with (
                    self.subTest(response=response),
                    self.assertRaisesRegex(ValueError, "管理会话.*T4.*L4"),
                ):
                    runner.preflight(self.root, 1)
            query.side_effect = RuntimeError("driver failed")
            with self.assertRaisesRegex(ValueError, "无法读取 GPU"):
                runner.preflight(self.root, 1)
            setup.assert_not_called()
            self.assertTrue(all(call.args[0][0] == "nvidia-smi" for call in query.call_args_list))

    def test_guidance_visible_before_running_any_code(self):
        doc = build_notebook.notebook()
        text = "".join(doc["cells"][0]["source"])
        self.assertEqual(doc["cells"][0]["cell_type"], "markdown")
        for item in ("503", "管理会话", "T4", "L4", "0.132", "0.273", "重新确认"):
            self.assertIn(item, text)
        self.assertNotIn("accelerator", doc["metadata"])

    def test_frame_status_timeline_and_eta(self):
        job = {"count": 12, "start": 51}
        self.assertIn("首帧完成后", runner.frame_status(job, [], 8))
        rows = [{"number": i + 51, "seconds": seconds} for i, seconds in enumerate([17, 1, 2, 3])]
        line = runner.frame_status(job, rows, 23.9)
        for piece in ("4/12", "第 55 帧", "33%", "已用 23 秒", "剩余约 16 秒"):
            self.assertIn(piece, line)

    def test_warm_estimate_ignores_cold_start(self):
        job = {"count": 12, "start": 1}
        rows = [{"number": 1, "seconds": 22}, {"number": 2, "seconds": 1.5}]
        self.assertIn("剩余约 15 秒", runner.frame_status(job, rows, 24))
        self.assertIn("单帧包含初始化", runner.timing_summary(rows[:1]))
        self.assertIn("后续 1 帧平均 1.50", runner.timing_summary(rows))
        self.assertIn("首帧 22.00", runner.timing_summary(rows))
        self.assertEqual(runner.timing_summary([{"number": 42}]), "")

    def test_cycles_timings_are_optional_and_never_copy_device_identifiers(self):
        log = self.a / "blender.log"
        self.assertEqual(runner.cycles_profile(log, 1), [])
        report = (
            "Full path tracing report\nDenoising on: Test [CUDA_private]\n"
            "   Path Tracing   1.265832   0.079114\nDenoiser 0.111517 0.111517\n"
            "Time: 00:02.36 (Saving: 00:00.25)\n"
        )
        log.write_text(report + report.replace("CUDA_private", "CPU"))
        rows = runner.cycles_profile(log, 2)
        self.assertEqual(rows[0], {"trace_s": 1.265832, "denoise_s": 0.111517, "oidn": "GPU"})
        self.assertEqual(rows[1]["oidn"], "CPU")
        self.assertEqual(runner.cycles_profile(log, 1), [])
        log.write_text(report.replace("Denoiser", "Other"))
        self.assertEqual(runner.cycles_profile(log, 1), [])

    def test_monitor_polls_real_progress_and_does_not_invent_frames(self):
        # No recorded frame despite a slow first wait, then two atomic commits.
        job = {"start": 10, "count": 2}
        proc = Mock(returncode=None)
        data = {"frames": []}

        def update(n):
            data["frames"].append({"number": n, "seconds": 1})
            stage = self.a / "progress.tmp"
            stage.write_text(json.dumps(data))
            stage.replace(self.a / "progress.json")

        def step(timeout):
            if proc.wait.call_count == 1:
                raise subprocess.TimeoutExpired("fixture", timeout)
            if proc.wait.call_count == 2:
                update(10)
                raise subprocess.TimeoutExpired("fixture", timeout)
            update(11)
            proc.returncode = 0

        proc.wait.side_effect = step
        with patch.object(runner.time, "monotonic", side_effect=[0, 0, 5.2, 6, 7]):
            self.assertTrue(runner.monitor(proc, self.a, job, 180))
        lines = self.log.getvalue().splitlines()
        self.assertTrue(any("已用 5 秒" in line and "0/2" in line for line in lines))
        self.assertIn("1/2", lines[-2])
        self.assertIn("100%", lines[-1])

    def test_slow_frame_withholds_stale_eta(self):
        job = {"start": 12, "count": 2}
        rows = [{"number": 12, "seconds": 6}]
        self.assertIn("约 2 秒", runner.frame_status(job, rows, 10, 4))
        slow = runner.frame_status(job, rows, 25, 19)
        self.assertIn("本帧较慢", slow)
        self.assertNotIn("预计剩余", slow)
        self.assertIn("1/2", slow)

    def test_measure_demo_only_and_keep_project_logs_quiet(self):
        for custom in (False, True):
            proc = Mock(returncode=0)
            proc.poll.return_value = 0
            folder = self.b if custom else self.a
            with (
                patch.object(runner.subprocess, "Popen", return_value=proc) as popen,
                patch.object(runner, "monitor", return_value=True),
            ):
                self.assertEqual(runner.launch(folder, "blender", {"custom": custom}), "")
            cmd = popen.call_args.args[0]
            self.assertEqual("--debug-cycles" in cmd, not custom)
            self.assertEqual(cmd[cmd.index("-t") + 1], "2" if custom else "4")
            self.assertIn("--disable-autoexec", cmd)

    def test_render_timeout_kills_only_own_process_and_keeps_partial(self):
        job = {"count": 12, "start": 1, "custom": False}
        progress = self.a / "progress.json"
        progress.write_text(json.dumps({"frames": [{"number": 1, "seconds": 2}]}))
        proc = Mock(returncode=None)
        proc.poll.return_value = None
        with (
            patch.object(runner.subprocess, "Popen", return_value=proc),
            patch.object(runner, "RENDER_LIMIT", 0),
        ):
            self.assertIn("超时", runner.launch(self.a, "blender", job))
        proc.kill.assert_called_once()
        proc.wait.assert_called_once()
        self.assertTrue(progress.exists())
        self.assertNotIn("100%", self.log.getvalue())

    def test_real_child_process_interruption(self):
        proc = subprocess.Popen([sys.executable, "-I", "-B", "-c", "import time; time.sleep(10)"])
        try:
            with (
                patch.object(runner.subprocess, "Popen", return_value=proc),
                patch.object(runner, "monitor", side_effect=KeyboardInterrupt),
                self.assertRaises(KeyboardInterrupt),
            ):
                runner.launch(self.a, "unused", {"start": 1, "count": 1, "custom": False})
            self.assertIsNotNone(proc.poll())
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()


if __name__ == "__main__":
    unittest.main()
