"""Agent mode: render the starter scenes on Colab through the official google-colab-cli.

plan -> quote -> (user approves the printed quote) -> run -> files land locally.
Only public `colab` commands are used. Tokens stay in the CLI's keyring; this
script never reads them. One approved quote allocates one runtime, once.
Exit codes: 0 done, 2 partial (resume code saved), 1 refused or failed.
"""

import argparse
import hashlib
import json
import os
import re
import secrets
import shlex
import signal
import subprocess
import sys
import tempfile
import threading
import time
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import verify as protocol  # noqa: E402

CLI_VERSION = "0.8.1"
DEFAULT_CLI = f"uvx -q --from google-colab-cli=={CLI_VERSION} colab"
JOB = HERE.parent / "assets" / "agent_job.py"
PART = 16 * 1024**2
QUOTE_TTL = 1800
# Historical rates from one test account, units per hour. Only a hint for the
# quote; the run re-reads the live rate after allocation and enforces the budget.
RATE_HINT = {"T4": 1.32, "L4": 2.73}
SETUP_MINUTES = 3


class Refused(Exception):
    pass


def cli():
    return shlex.split(os.environ.get("BC_COLAB", DEFAULT_CLI))


def colab(*args, check=True, timeout=180):
    p = subprocess.run(
        cli() + list(args),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    if check and p.returncode:
        raise Refused(f"colab {args[0]} failed ({p.returncode}): {(p.stderr or p.stdout).strip()[-400:]}")
    return p


def usage():
    out = colab("usage").stdout
    balance = re.search(r"Current balance:\s*([0-9.]+)", out)
    rate = re.search(r"Usage rate:\s*([0-9.]+)", out)
    active = re.search(r"Active assignments:\s*([0-9]+)", out)
    if not (balance and rate and active):
        raise Refused("Cannot read `colab usage`. Check the CLI version with `doctor`.")
    return float(balance[1]), float(rate[1]), int(active[1])


def sessions():
    out = colab("sessions").stdout
    rows = []
    for line in out.splitlines():
        m = re.match(r"\[(.+?)\]\s+(\S+)\s+\|", line.strip())
        if m:
            rows.append({"name": m[1], "endpoint": m[2]})
    return rows


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1024**2), b""):
            h.update(block)
    return h.hexdigest()


def dump(path, doc):
    tmp = Path(str(path) + ".tmp")
    tmp.write_text(json.dumps(doc, indent=2, ensure_ascii=False))
    tmp.replace(path)


# ---------- plan and quote ----------


def cmd_doctor(a):
    p = colab("version")
    version = re.search(r"([0-9]+\.[0-9]+\.[0-9]+)", p.stdout)
    if not version or version[1] != CLI_VERSION:
        raise Refused(f"Need google-colab-cli {CLI_VERSION}, found {p.stdout.strip()!r}.")
    balance, rate, active = usage()
    print(f"cli {CLI_VERSION} ok · balance {balance:.2f} · rate {rate:.2f}/h · active {active}")
    for row in sessions():
        print("session", row["name"], row["endpoint"])
    if not JOB.is_file():
        raise Refused("assets/agent_job.py is missing. Run tools/build_notebook.py.")
    return 0


def cmd_plan(a):
    cap = protocol.check_plan(a.frames, a.resolution, a.samples, a.batch)
    if a.mode in protocol.DEMO_FRAMES:
        if a.bundle:
            raise Refused("Built-in scenes take no bundle.")
        last = protocol.DEMO_FRAMES[a.mode]
        first = a.start or 1
        if not 1 <= first <= first + a.frames - 1 <= last:
            raise Refused(f"{a.mode} has frames 1-{last}.")
    elif a.mode in ("project", "textured"):
        if not a.bundle or not re.fullmatch(r"colab-input-[0-9a-f]{12}\.zip", Path(a.bundle).name):
            raise Refused("Project mode needs the colab-input-*.zip made by prepare.py.")
    else:
        raise Refused("Unknown mode.")
    if a.gpu not in RATE_HINT:
        raise Refused("GPU must be T4 or L4.")
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    params = {
        "mode": a.mode,
        "frames": a.frames,
        "start": a.start,
        "resolution": a.resolution,
        "samples": a.samples,
        "batch": a.batch,
        "seconds": a.seconds,
        "low_vram": a.low_vram,
        "resume_code": a.resume_code or "",
    }
    plan = {
        "params": params,
        "gpu": a.gpu,
        "batches": -(-a.frames // cap),
        "bundle": str(Path(a.bundle).resolve()) if a.bundle else None,
        "bundle_sha256": sha(a.bundle) if a.bundle else None,
        "job_sha256": sha(JOB),
        "cli": CLI_VERSION,
    }
    dump(out / "plan.json", plan)
    print(f"plan {out / 'plan.json'} · {plan['batches']} batch(es) of up to {cap} frames")
    return 0


def plan_digest(plan):
    return hashlib.sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest()


def cmd_quote(a):
    out = Path(a.dir)
    plan = json.loads((out / "plan.json").read_text())
    if a.max_minutes < 5 or a.max_minutes > 120:
        raise Refused("max-minutes must be 5-120.")
    rate = RATE_HINT[plan["gpu"]]
    estimate = round(rate * a.max_minutes / 60, 3)
    if a.budget <= 0:
        raise Refused("Budget must be positive.")
    balance, _, active = usage()
    if balance <= 0:
        raise Refused("Compute-unit balance is 0. Agent mode needs a positive balance; use the notebook.")
    if balance < a.budget:
        raise Refused(f"Balance {balance:.2f} is below the budget {a.budget}.")
    quote = {
        "ref": secrets.token_hex(4),
        "plan_sha256": plan_digest(plan),
        "gpu": plan["gpu"],
        "max_minutes": a.max_minutes,
        "budget_units": a.budget,
        "balance": balance,
        "active_sessions": active,
        "rate_hint": rate,
        "estimate_at_limit": estimate,
        "billing": "existing-units-only",
        "created": int(time.time()),
        "expires": int(time.time()) + QUOTE_TTL,
        "used": False,
    }
    dump(out / "quote.json", quote)
    p = plan["params"]
    print("=== Quote (relay to the user verbatim and wait for an explicit yes) ===")
    print(f"ref            {quote['ref']}")
    print(f"machine        1 x {plan['gpu']}, new runtime, no Drive, no retry, no GPU switch")
    print(f"job            {p['mode']} {p['resolution']} {p['samples']} samples, "
          f"{p['frames']} frames from {p['start']}, {plan['batches']} batch(es)")
    print(f"hard limits    {a.max_minutes} min wall clock, {a.budget} units, whichever comes first")
    print(f"rate hint      ~{rate}/h (historical) -> up to ~{estimate} units at the time limit")
    print(f"balance        {balance:.2f} units, existing balance only, no purchase")
    if active:
        print(f"WARNING        {active} runtime(s) already active on this account")
    print(f"expires        in {QUOTE_TTL // 60} min, single use")
    print(f"approve with   cloud.py run {out} --approved-quote {quote['ref']}")
    return 0


def approve(out, ref, confirm):
    plan = json.loads((out / "plan.json").read_text())
    qpath = out / "quote.json"
    if not qpath.is_file():
        raise Refused("No quote. Run quote first.")
    quote = json.loads(qpath.read_text())
    if quote["used"]:
        raise Refused("This quote was already used. Make a new quote.")
    if not ref or ref != quote["ref"]:
        raise Refused("Approved ref does not match the quote.")
    if time.time() > quote["expires"]:
        raise Refused("Quote expired. Make a new quote.")
    if plan_digest(plan) != quote["plan_sha256"]:
        raise Refused("Plan changed after the quote.")
    if plan["job_sha256"] != sha(JOB) or (plan["bundle"] and sha(plan["bundle"]) != plan["bundle_sha256"]):
        raise Refused("Job script or bundle changed after the plan.")
    if confirm:
        if not sys.stdin.isatty():
            raise Refused("--confirm needs a terminal so the user types the ref.")
        typed = input(f"Type the quote ref to allocate 1 x {quote['gpu']}: ").strip()
        if typed != quote["ref"]:
            raise Refused("Not confirmed.")
    # Burn the quote before allocating so a crash can never reuse it.
    quote["used"] = True
    quote["used_at"] = int(time.time())
    dump(qpath, quote)
    return plan, quote


# ---------- run ----------


class Lease:
    """One runtime with a wall-clock deadline and a budget check."""

    def __init__(self, name, quote, log):
        self.name = name
        self.quote = quote
        self.log = log
        self.began = None
        self.allocated = False
        self.stopped = False
        self.rate = None
        self.proc = None
        self.reason = ""
        self.lock = threading.Lock()
        self.timer = None

    def say(self, *parts):
        line = " ".join(str(p) for p in parts)
        print(line, flush=True)
        with open(self.log, "a") as f:
            f.write(time.strftime("%H:%M:%S ") + line + "\n")

    def elapsed_min(self):
        return (time.monotonic() - self.began) / 60 if self.began else 0

    def allowed_min(self):
        cap = self.quote["max_minutes"]
        if self.rate:
            cap = min(cap, self.quote["budget_units"] / self.rate * 60)
        return cap

    def left_min(self):
        return self.allowed_min() - self.elapsed_min()

    def arm(self):
        if self.timer:
            self.timer.cancel()
        self.timer = threading.Timer(max(0, self.left_min()) * 60, self.expire)
        self.timer.daemon = True
        self.timer.start()

    def expire(self):
        self.reason = "deadline or budget reached"
        self.say("!! limit reached, stopping the runtime")
        with self.lock:
            proc = self.proc
        if proc and proc.poll() is None:
            proc.kill()
        self.release()

    def release(self):
        with self.lock:
            if self.stopped or not self.allocated:
                return
            self.stopped = True
        if self.timer:
            self.timer.cancel()
        for attempt in range(3):
            p = colab("stop", "-s", self.name, check=False)
            if p.returncode == 0:
                self.say("runtime released", self.name)
                return
            time.sleep(5)
        self.say("!! stop failed; run `colab sessions` and `colab stop -s", self.name + "` now")

    def stream(self, *args, timeout=600):
        """Run a colab command, echo its output, return the full text."""
        cmd = cli() + list(args)
        with self.lock:
            if self.stopped:
                raise Refused(self.reason or "runtime stopped")
            self.proc = subprocess.Popen(
                cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True
            )
        lines = []
        for line in self.proc.stdout:
            lines.append(line)
            if not line.startswith("BC_"):
                self.say("  |", line.rstrip())
        code = self.proc.wait()
        self.proc = None
        if self.stopped:
            raise Refused(self.reason or "runtime stopped")
        if code:
            raise Refused(f"colab {args[0]} exited {code}")
        return "".join(lines)


def remote_py(lease, code, timeout=120):
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code)
    try:
        return lease.stream("exec", "-s", lease.name, "-f", f.name, "--timeout", str(timeout))
    finally:
        os.unlink(f.name)


def put(lease, local, remote_dir):
    """Upload in parts with public `colab upload`, join and hash remotely."""
    size = os.path.getsize(local)
    name = Path(local).name
    remote_py(lease, f"import os; os.makedirs({remote_dir!r}, exist_ok=True)")
    parts = []
    with open(local, "rb") as src:
        for i in range(max(1, -(-size // PART))):
            with tempfile.NamedTemporaryFile(delete=False) as part:
                part.write(src.read(PART))
            target = f"{remote_dir}/{name}.part{i:03d}"
            try:
                colab("upload", "-s", lease.name, part.name, target, timeout=600)
            finally:
                os.unlink(part.name)
            parts.append(target)
    out = remote_py(
        lease,
        "import hashlib, os\n"
        f"parts = {parts!r}\n"
        f"with open({remote_dir + '/' + name!r}, 'xb') as dst:\n"
        "    for p in parts:\n"
        "        dst.write(open(p, 'rb').read()); os.remove(p)\n"
        f"print('BC_SHA', hashlib.sha256(open({remote_dir + '/' + name!r}, 'rb').read()).hexdigest())\n",
    )
    m = re.search(r"BC_SHA ([0-9a-f]{64})", out)
    if not m or m[1] != sha(local):
        raise Refused("Upload hash mismatch.")
    return f"{remote_dir}/{name}"


def fetch(lease, remote, size, digest, dest):
    """Split remotely, download each part, join and check the SHA-256 locally."""
    count = max(1, -(-size // PART))
    out = remote_py(
        lease,
        "import os\n"
        f"src = {remote!r}\n"
        f"with open(src, 'rb') as f:\n"
        f"    for i in range({count}):\n"
        f"        open(src + '.part%03d' % i, 'wb').write(f.read({PART}))\n"
        "print('BC_SPLIT ok')\n",
    )
    if "BC_SPLIT ok" not in out:
        raise Refused("Remote split failed.")
    tmp = Path(str(dest) + ".tmp")
    with open(tmp, "wb") as dst:
        for i in range(count):
            part = Path(str(dest) + f".part{i:03d}")
            colab("download", "-s", lease.name, f"{remote}.part{i:03d}", str(part), timeout=600)
            dst.write(part.read_bytes())
            part.unlink()
    if tmp.stat().st_size != size or sha(tmp) != digest:
        tmp.unlink()
        raise Refused("Download hash mismatch.")
    tmp.replace(dest)


def cmd_run(a):
    out = Path(a.dir)
    plan, quote = approve(out, a.approved_quote, a.confirm)
    name = "bc-" + quote["ref"]
    lease = Lease(name, quote, out / "run.log")
    record = {"ref": quote["ref"], "gpu": plan["gpu"], "batches": [], "status": "started"}
    before = {r["endpoint"] for r in sessions()}
    balance0, _, _ = usage()
    record["balance_before"] = balance0
    if balance0 < quote["budget_units"]:
        raise Refused("Balance fell below the budget since the quote.")

    def on_signal(signum, frame):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, on_signal)
    params = dict(plan["params"])
    code = 1
    try:
        lease.say(f"allocating 1 x {plan['gpu']} as {name} (no retry)")
        lease.began = time.monotonic()
        p = colab("new", "-s", name, "--gpu", plan["gpu"], check=False, timeout=300)
        if p.returncode:
            # An allocation can succeed server-side even when the call fails.
            orphans = [r for r in sessions() if r["endpoint"] not in before]
            for r in orphans:
                colab("stop", "-s", r["endpoint"], check=False)
                lease.say("released orphan", r["endpoint"])
            raise Refused("Allocation failed, not retrying: " + (p.stderr or p.stdout).strip()[-300:])
        lease.allocated = True
        lease.arm()
        _, rate, _ = usage()
        lease.rate = rate or None
        record["rate"] = rate
        lease.say(f"allocated · live rate {rate:.2f}/h · {lease.left_min():.1f} min allowed")
        lease.arm()
        if plan["bundle"]:
            params["bundle"] = put(lease, plan["bundle"], "/content/bc-input")
        job = JOB.read_text(encoding="utf8")
        while True:
            last = record["batches"][-1]["wall_s"] / 60 if record["batches"] else SETUP_MINUTES
            if record["batches"] and lease.left_min() < last * 1.3 + 1:
                lease.say("stopping early: not enough time left for another batch")
                break
            began = time.monotonic()
            header = "import json\nBC_PARAMS = json.loads(" + repr(json.dumps(params)) + ")\n"
            text = remote_py(lease, header + job, timeout=params["seconds"] + 300)
            m = re.search(r"^BC_RESULT (\{.*\})$", text, re.M)
            if not m:
                raise Refused("No BC_RESULT from the runtime.")
            report = json.loads(m[1])
            dest = out / Path(report["zip"]).name
            fetch(lease, report["zip"], report["bytes"], report["sha256"], dest)
            try:
                checked = protocol.verify(dest)
            except (KeyError, TypeError, ValueError, OSError, zipfile.BadZipFile) as error:
                raise Refused(f"verify.py rejected {dest.name}: {error}") from None
            report.update(
                local=str(dest),
                wall_s=round(time.monotonic() - began, 1),
                verified={"frames": len(checked["frames"]), "complete": checked["complete"]},
            )
            record["batches"].append(report)
            lease.say(f"batch ok · {report['frames']} frames · {dest.name} · sha256 {report['sha256'][:12]}")
            if not report["resume"] or not report["complete"]:
                break
            params["resume_code"] = report["resume"]
        record["resume"] = record["batches"][-1]["resume"] if record["batches"] else None
        code = 2 if record["resume"] else 0
        record["status"] = "partial" if code == 2 else "done"
    except KeyboardInterrupt:
        record["status"] = "interrupted"
        lease.say("interrupted")
    except (Refused, subprocess.TimeoutExpired, ValueError, OSError) as error:
        record["status"] = "failed"
        record["error"] = str(error)[:500]
        lease.say("!!", error)
    finally:
        lease.release()
        record["connected_min"] = round(lease.elapsed_min(), 2)
        try:
            left = [r for r in sessions() if r["name"] == name]
            if left and lease.allocated:
                lease.say("!! runtime still listed, stopping again")
                colab("stop", "-s", name, check=False)
                left = [r for r in sessions() if r["name"] == name]
            record["released"] = not left
            balance1, _, _ = usage()
            record["balance_after"] = balance1
            record["units_used"] = round(balance0 - balance1, 3)
            # `colab usage` shows two decimals and the balance can lag; keep the rate-based figure too.
            if lease.rate:
                record["units_estimated"] = round(lease.rate * lease.elapsed_min() / 60, 3)
        except Refused as error:
            record["released"] = None
            record["check_error"] = str(error)
        if record["batches"] and record["batches"][-1].get("resume"):
            record["resume"] = record["batches"][-1]["resume"]
        dump(out / "result.json", record)
        lease.say(
            f"status {record['status']} · connected {record['connected_min']} min · "
            f"units {record.get('units_used')} (est {record.get('units_estimated')}) · released {record.get('released')}"
        )
        if record.get("resume"):
            lease.say("resume code", record["resume"])
    return code


def cmd_status(a):
    balance, rate, active = usage()
    print(f"balance {balance:.2f} · rate {rate:.2f}/h · active {active}")
    for row in sessions():
        print("session", row["name"], row["endpoint"])
    return 0


def cmd_release(a):
    p = colab("stop", "-s", a.session, check=False)
    print((p.stdout + p.stderr).strip())
    return p.returncode


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("doctor")
    sub.add_parser("status")
    r = sub.add_parser("release")
    r.add_argument("session")
    p = sub.add_parser("plan")
    p.add_argument("--mode", required=True)
    p.add_argument("--frames", type=int, default=1)
    p.add_argument("--start", type=int, default=0)
    p.add_argument("--resolution", default="360p", choices=sorted(protocol.BOXES))
    p.add_argument("--samples", type=int, default=8, choices=sorted(protocol.SAMPLES))
    p.add_argument("--batch", type=int, default=12)
    p.add_argument("--seconds", type=int, default=180, choices=(60, 180, 300, 600))
    p.add_argument("--low-vram", action="store_true")
    p.add_argument("--resume-code")
    p.add_argument("--bundle")
    p.add_argument("--gpu", default="T4")
    p.add_argument("--out", required=True)
    q = sub.add_parser("quote")
    q.add_argument("dir")
    q.add_argument("--max-minutes", type=float, required=True)
    q.add_argument("--budget", type=float, required=True)
    x = sub.add_parser("run")
    x.add_argument("dir")
    x.add_argument("--approved-quote", required=True)
    x.add_argument("--confirm", action="store_true", help="user types the ref in this terminal")
    a = ap.parse_args(argv)
    handler = {
        "doctor": cmd_doctor,
        "status": cmd_status,
        "release": cmd_release,
        "plan": cmd_plan,
        "quote": cmd_quote,
        "run": cmd_run,
    }[a.cmd]
    try:
        return handler(a)
    except (Refused, ValueError) as error:
        print("refused:", error, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
