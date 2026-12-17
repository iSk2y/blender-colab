"""Stand-in for the `colab` CLI used by test_cloud.py. Never touches the network.

State lives in $FAKE_STATE. Behaviour switches:
  FAKE_BALANCE   balance printed by `usage` (default 100)
  FAKE_RATE      hourly rate once a session exists (default 1.32)
  FAKE_NEW       ok | 503 | orphan  (orphan: fails but leaves an assignment)
  FAKE_SLEEP     seconds a render exec sleeps before answering
  FAKE_BATCHES   how many render calls return a resume code before finishing
"""

import ast
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

STATE = Path(os.environ["FAKE_STATE"])
REMOTE = STATE / "remote"
ZIP = Path(__file__).resolve().parents[1] / "skills/blender-colab-starter/guide/example-1.zip"


def load():
    path = STATE / "state.json"
    if path.exists():
        return json.loads(path.read_text())
    return {"sessions": {}, "calls": [], "renders": 0}


def save(state):
    (STATE / "state.json").write_text(json.dumps(state))


def main(argv):
    STATE.mkdir(exist_ok=True)
    REMOTE.mkdir(exist_ok=True)
    state = load()
    state["calls"].append(argv)
    save(state)
    cmd, rest = argv[0], argv[1:]
    opts = dict(zip(rest[::2], rest[1::2]))
    if cmd == "version":
        print("Version: 0.8.1")
    elif cmd == "usage":
        active = len(state["sessions"])
        rate = float(os.environ.get("FAKE_RATE", "1.32")) if active else 0.0
        balance = float(os.environ.get("FAKE_BALANCE", "100"))
        print(f"Current balance: {balance:.2f} compute units\nUsage rate: {rate:.2f}/hr\nActive assignments: {active}")
    elif cmd == "sessions":
        if not state["sessions"]:
            print("[colab] No active sessions found on server.")
        for endpoint, name in state["sessions"].items():
            print(f"[{name}] {endpoint} | Hardware: T4 | Shape: STANDARD | Variant: GPU")
    elif cmd == "new":
        mode = os.environ.get("FAKE_NEW", "ok")
        if mode == "503":
            print("[colab] Backend returned HTTP 503 while allocating T4.", file=sys.stderr)
            return 1
        endpoint = f"gpu-t4-s-{len(state['calls'])}"
        state["sessions"][endpoint] = "?" if mode == "orphan" else opts["-s"]
        save(state)
        if mode == "orphan":
            print("[colab] Allocation request for T4 timed out.", file=sys.stderr)
            return 1
        print("[colab] Session READY.")
    elif cmd == "stop":
        target = opts["-s"]
        for endpoint, name in list(state["sessions"].items()):
            if target in (endpoint, name):
                del state["sessions"][endpoint]
                save(state)
                print("[colab] Session terminated.")
                return 0
        print(f"[colab] Session '{target}' not found.", file=sys.stderr)
        return 1
    elif cmd == "upload":
        src, dst = rest[-2], rest[-1]
        local = REMOTE / dst.lstrip("/")
        local.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, local)
    elif cmd == "download":
        src, dst = rest[-2], rest[-1]
        shutil.copyfile(REMOTE / src.lstrip("/"), dst)
    elif cmd == "exec":
        assert opts["-s"] in state["sessions"].values(), "exec on unknown session"
        code = Path(opts["-f"]).read_text()
        if "BC_PARAMS" in code:
            params = json.loads(ast.literal_eval(re.search(r"BC_PARAMS = json\.loads\((.*)\)\n", code)[1]))
            state["renders"] += 1
            state.setdefault("params", []).append(params)
            save(state)
            print("1/3 · 准备 Blender", flush=True)
            time.sleep(float(os.environ.get("FAKE_SLEEP", "0")))
            n = state["renders"]
            out = REMOTE / f"content/bc-{n}/preview.zip"
            out.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ZIP, out)
            import hashlib

            more = n < int(os.environ.get("FAKE_BATCHES", "1"))
            report = {
                "zip": f"/content/bc-{n}/preview.zip",
                "bytes": out.stat().st_size,
                "sha256": hashlib.sha256(out.read_bytes()).hexdigest(),
                "complete": True,
                "frames": 1,
                "start": n,
                "resume": f"BC4-fake-{n}" if more else None,
                "timing": {},
            }
            print("BC_RESULT " + json.dumps(report), flush=True)
        else:
            code = code.replace("/content", str(REMOTE / "content"))
            p = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True)
            sys.stdout.write(p.stdout)
            sys.stderr.write(p.stderr)
            return p.returncode
    else:
        print("unsupported", cmd, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    import fcntl

    STATE.mkdir(exist_ok=True)
    with open(STATE / "lock", "w") as lock:
        # Hold the lock except while a render sleeps, like a server that serialises state.
        fcntl.flock(lock, fcntl.LOCK_EX)
        if sys.argv[1] == "exec" and os.environ.get("FAKE_SLEEP"):
            fcntl.flock(lock, fcntl.LOCK_UN)
        sys.exit(main(sys.argv[1:]))
