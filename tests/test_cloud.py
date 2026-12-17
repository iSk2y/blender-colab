"""Offline tests for agent mode. A fake `colab` stands in for the official CLI."""

import contextlib
import io
import json
import os
import shlex
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills/blender-colab-starter"
sys.path.insert(0, str(SKILL / "scripts"))
import cloud  # noqa: E402

FAKE = ROOT / "tests/fake_colab.py"


class CloudTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.env = {
            "BC_COLAB": f"{shlex.quote(sys.executable)} -I -B {shlex.quote(str(FAKE))}",
            "FAKE_STATE": str(self.tmp / "fake"),
        }
        self.out = self.tmp / "job"

    def call(self, *argv, **env):
        buf = io.StringIO()
        with patch.dict(os.environ, {**self.env, **env}), contextlib.redirect_stdout(buf), \
                contextlib.redirect_stderr(buf):
            code = cloud.main([str(a) for a in argv])
        return code, buf.getvalue()

    def state(self):
        return json.loads((self.tmp / "fake/state.json").read_text())

    def calls(self, name):
        return [c for c in self.state()["calls"] if c[0] == name]

    def quoted(self, frames=1, budget=0.5, **env):
        self.assertEqual(
            self.call("plan", "--mode", "demo", "--frames", frames, "--batch", 1, "--out", self.out)[0], 0
        )
        code, text = self.call("quote", self.out, "--max-minutes", 10, "--budget", budget, **env)
        self.assertEqual(code, 0, text)
        return json.loads((self.out / "quote.json").read_text())["ref"]

    def test_doctor_reads_version_balance_and_sessions(self):
        code, text = self.call("doctor")
        self.assertEqual(code, 0, text)
        self.assertIn("balance 100.00", text)

    def test_quote_refuses_zero_balance_and_budget_above_balance(self):
        self.call("plan", "--mode", "demo", "--out", self.out)
        code, text = self.call("quote", self.out, "--max-minutes", 10, "--budget", 0.2, FAKE_BALANCE="0")
        self.assertEqual(code, 1)
        self.assertIn("balance is 0", text)
        code, _ = self.call("quote", self.out, "--max-minutes", 10, "--budget", 5, FAKE_BALANCE="1")
        self.assertEqual(code, 1)
        self.assertFalse(self.calls("new"))

    def test_quote_prints_everything_the_user_approves(self):
        self.quoted()
        _, text = self.call("quote", self.out, "--max-minutes", 10, "--budget", 0.5)
        for word in ("1 x T4", "10.0 min", "0.5 units", "no purchase", "single use", "--approved-quote"):
            self.assertIn(word, text)

    def test_run_refuses_wrong_expired_tampered_or_reused_quotes(self):
        ref = self.quoted()
        self.assertEqual(self.call("run", self.out, "--approved-quote", "deadbeef")[0], 1)
        plan = json.loads((self.out / "plan.json").read_text())
        plan["params"]["samples"] = 128
        (self.out / "plan.json").write_text(json.dumps(plan))
        code, text = self.call("run", self.out, "--approved-quote", ref)
        self.assertEqual(code, 1)
        self.assertIn("Plan changed", text)
        ref = self.quoted()
        with patch.object(cloud.time, "time", return_value=time.time() + cloud.QUOTE_TTL + 1):
            code, text = self.call("run", self.out, "--approved-quote", ref)
        self.assertIn("expired", text)
        self.assertFalse(self.calls("new"))
        ref = self.quoted()
        self.assertEqual(self.call("run", self.out, "--approved-quote", ref)[0], 0)
        code, text = self.call("run", self.out, "--approved-quote", ref)
        self.assertEqual(code, 1)
        self.assertIn("already used", text)
        self.assertEqual(len(self.calls("new")), 1)

    def test_confirm_mode_needs_a_terminal(self):
        ref = self.quoted()
        code, text = self.call("run", self.out, "--approved-quote", ref, "--confirm")
        self.assertEqual(code, 1)
        self.assertIn("terminal", text)
        self.assertFalse(self.calls("new"))

    def test_happy_path_downloads_verifies_and_releases(self):
        ref = self.quoted()
        with patch.object(cloud, "PART", 4096):  # force several parts
            code, text = self.call("run", self.out, "--approved-quote", ref)
        self.assertEqual(code, 0, text)
        result = json.loads((self.out / "result.json").read_text())
        self.assertEqual(result["status"], "done")
        self.assertTrue(result["released"])
        self.assertEqual(result["batches"][0]["verified"], {"frames": 1, "complete": True})
        self.assertTrue((self.out / "preview.zip").is_file())
        self.assertGreater(len(self.calls("download")), 1)
        self.assertEqual(self.state()["sessions"], {})
        self.assertEqual(self.calls("new")[0][1:], ["-s", "bc-" + ref, "--gpu", "T4"])

    def test_batches_chain_resume_codes(self):
        ref = self.quoted(frames=3)
        code, text = self.call("run", self.out, "--approved-quote", ref, FAKE_BATCHES="3")
        self.assertEqual(code, 0, text)
        params = self.state()["params"]
        self.assertEqual([p["resume_code"] for p in params], ["", "BC4-fake-1", "BC4-fake-2"])
        self.assertEqual(len(self.calls("new")), 1)

    def test_503_is_not_retried(self):
        ref = self.quoted()
        code, text = self.call("run", self.out, "--approved-quote", ref, FAKE_NEW="503")
        self.assertEqual(code, 1)
        self.assertIn("not retrying", text)
        self.assertEqual(len(self.calls("new")), 1)
        self.assertFalse(self.calls("exec"))

    def test_failed_allocation_releases_orphan(self):
        ref = self.quoted()
        code, text = self.call("run", self.out, "--approved-quote", ref, FAKE_NEW="orphan")
        self.assertEqual(code, 1)
        self.assertIn("released orphan", text)
        self.assertEqual(self.state()["sessions"], {})

    def test_budget_deadline_kills_render_and_releases(self):
        ref = self.quoted(budget=0.1)
        began = time.monotonic()
        code, text = self.call("run", self.out, "--approved-quote", ref, FAKE_RATE="3600", FAKE_SLEEP="20")
        self.assertLess(time.monotonic() - began, 15)
        self.assertEqual(code, 1)
        result = json.loads((self.out / "result.json").read_text())
        self.assertEqual(result["status"], "failed")
        self.assertEqual(self.state()["sessions"], {})

    def test_bundle_change_after_plan_is_refused(self):
        bundle = self.tmp / "colab-input-0123456789ab.zip"
        bundle.write_bytes(b"x" * 10)
        self.call("plan", "--mode", "project", "--bundle", bundle, "--out", self.out)
        self.call("quote", self.out, "--max-minutes", 10, "--budget", 0.5)
        ref = json.loads((self.out / "quote.json").read_text())["ref"]
        bundle.write_bytes(b"y" * 10)
        code, text = self.call("run", self.out, "--approved-quote", ref)
        self.assertEqual(code, 1)
        self.assertIn("changed", text)

    def test_bundle_is_uploaded_in_parts_and_hash_checked(self):
        bundle = self.tmp / "colab-input-0123456789ab.zip"
        bundle.write_bytes(os.urandom(10000))
        self.call("plan", "--mode", "project", "--bundle", bundle, "--out", self.out)
        self.call("quote", self.out, "--max-minutes", 10, "--budget", 0.5)
        ref = json.loads((self.out / "quote.json").read_text())["ref"]
        with patch.object(cloud, "PART", 4096):
            code, text = self.call("run", self.out, "--approved-quote", ref)
        self.assertEqual(code, 0, text)
        self.assertEqual(len(self.calls("upload")), 3)
        remote = self.tmp / "fake/remote/content/bc-input" / bundle.name
        self.assertEqual(remote.read_bytes(), bundle.read_bytes())
        self.assertEqual(self.state()["params"][0]["bundle"], "/content/bc-input/" + bundle.name)

    def test_agent_job_is_built_from_the_same_sources_as_the_notebook(self):
        sys.path.insert(0, str(ROOT))
        from tools import build_notebook

        self.assertEqual((SKILL / "assets/agent_job.py").read_text(encoding="utf8"), build_notebook.agent_job())
        self.assertIn(build_notebook.body(), build_notebook.code())


class HeadlessTest(unittest.TestCase):
    def setUp(self):
        sys.path.insert(0, str(ROOT))
        from tools import build_notebook, runner

        self.runner = runner
        self.sources = {
            "bc_prepare.py": (SKILL / "scripts/prepare.py").read_text(),
            "bc_racer.py": (SKILL / "scripts/racer.py").read_text(),
            "bc_render.py": (ROOT / "tools/render.py").read_text(),
        }
        self.params = dict(mode="racer", frames=1, start=1, resolution="360p", samples=8,
                           batch=12, seconds=180, low_vram=False, resume_code="")

    def test_headless_reports_one_parseable_line(self):
        r = self.runner
        tmp = Path(tempfile.mkdtemp())
        zip_path = tmp / "preview.zip"
        zip_path.write_bytes(b"zip")
        doc = {"complete": True, "frames": [{"seconds": 1.5}], "resume": None}
        buf = io.StringIO()
        with patch.object(r, "preflight", return_value="Tesla T4"), \
                patch.object(r.tempfile, "mkdtemp", return_value=str(tmp)), \
                patch.object(r, "render_batch", return_value=(zip_path, doc, {"prepare_s": 1})) as rb, \
                contextlib.redirect_stdout(buf):
            r.headless(self.params, self.sources, None)
        line = [l for l in buf.getvalue().splitlines() if l.startswith("BC_RESULT ")]
        self.assertEqual(len(line), 1)
        report = json.loads(line[0][10:])
        self.assertEqual((report["gpu"], report["frames"], report["frame_s"]), ("Tesla T4", 1, [1.5]))
        self.assertIn("bc_racer.py", rb.call_args[0][2])

    def test_headless_only_reads_bundles_from_the_upload_folder(self):
        params = dict(self.params, mode="project", bundle="/etc/colab-input-0123456789ab.zip")
        with patch.object(self.runner.tempfile, "mkdtemp", return_value=tempfile.mkdtemp()):
            with self.assertRaises(ValueError):
                self.runner.headless(params, self.sources, None)


if __name__ == "__main__":
    unittest.main()
