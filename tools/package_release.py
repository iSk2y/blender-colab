"""Create clean local distribution archives without touching Git or any online service."""

import argparse
import hashlib
import json
import re
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = "skills/blender-colab-starter"
BUNDLE = (
    "LICENSE",
    "THIRD_PARTY_NOTICES.md",
    "SKILL.md",
    "README.md",
    "开始使用.html",
    "agents/openai.yaml",
    "assets/Blender_Colab.ipynb",
    "assets/preview.png",
    "assets/agent_job.py",
    "scripts/prepare.py",
    "scripts/racer.py",
    "scripts/verify.py",
    "scripts/resume.py",
    "scripts/cloud.py",
    "guide/steps.md",
    "guide/project.md",
    "guide/resume.md",
    "guide/home.png",
    "guide/browse.png",
    "guide/menu.png",
    "guide/runtime.png",
    "guide/go.png",
    "guide/result.png",
    "guide/files.png",
    "guide/t4.png",
    "guide/example-1.zip",
    "guide/example-12.mp4",
    "guide/result.json",
    "guide/plum-720p.png",
    "guide/plum-1080p.png",
    "guide/racer-720p.png",
    "guide/racer-48.mp4",
    "guide/racer-benchmark.json",
    "guide/texture-25.mp4",
)
PROJECT = (
    "LICENSE",
    "THIRD_PARTY_NOTICES.md",
    ".gitignore",
    "AGENTS.md",
    "README.md",
    "docs/blender-colab.png",
    "tests/blender_smoke.py",
    "tests/blender_racer.py",
    "tests/blender_hd.py",
    "tests/verify_hd.py",
    "tests/test_extended.py",
    "tests/test_starter.py",
    "tests/test_runtime.py",
    "tools/build_notebook.py",
    "tools/build_guide.py",
    "tools/colab_link.py",
    "tools/package_release.py",
    "tools/render.py",
    "tools/runner.py",
) + tuple(f"{SKILL}/{item}" for item in BUNDLE)
FORBIDDEN = re.compile(
    rb"(?i)(?:/(?:Users|home)/[\w.-]{2,}/|[A-Z]:\\Users\\[\w.-]{2,}\\"
    rb"|-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----|gh[pousr]_[a-z0-9]{24,}"
    rb"|github_pat_[a-z0-9_]{25,}|ya29\.[a-z0-9_-]{20,}|AIza[0-9A-Za-z_-]{35}"
    rb"|[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}|(?:refresh_token|client_secret|access_token)\s*[:=])"
)


def collect():
    items = {}
    for name in PROJECT:
        p = ROOT / name
        maximum = {
            f"{SKILL}/guide/plum-1080p.png": 3 * 1024**2,
            f"{SKILL}/guide/racer-720p.png": 2 * 1024**2,
            f"{SKILL}/guide/racer-48.mp4": 2 * 1024**2,
        }.get(name, 1024**2)
        if not p.is_file() or p.resolve() != p or p.stat().st_size > maximum:
            raise ValueError(f"Missing, linked or oversized entry: {name}")
        data = p.read_bytes()
        if FORBIDDEN.search(data):
            raise ValueError(f"Check for local path or sensitive data in {name}")
        if name.endswith(".zip"):
            with zipfile.ZipFile(p) as z:
                if (
                    sorted(z.namelist()) != ["frame-000.png", "result.json"]
                    or z.read("frame-000.png") != (p.parent / "t4.png").read_bytes()
                    or z.read("result.json") != (p.parent / "result.json").read_bytes()
                ):
                    raise ValueError("Unexpected demonstration archive")
        if name.endswith(".ipynb"):
            nb = json.loads(data)
            if "accelerator" in nb["metadata"] or any(
                c.get("outputs") or c.get("execution_count") is not None for c in nb["cells"]
            ):
                raise ValueError("Rebuild a clean notebook first.")
        items[name] = data
    return items


def write_bundle(path, files):
    with zipfile.ZipFile(path, "x") as z:
        for name, content in sorted(files.items()):
            entry = zipfile.ZipInfo(name)
            entry.compress_type = zipfile.ZIP_DEFLATED
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            z.writestr(entry, content)
    with zipfile.ZipFile(path) as z:
        if z.testzip() is not None or set(z.namelist()) != set(files):
            raise RuntimeError("Archive verification failed")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(output):
    data = collect()
    archives = {
        "blender-colab-source.zip": {f"blender-colab/{n}": v for n, v in data.items()},
        "blender-colab-starter.zip": {
            f"blender-colab-starter/{n}": data[f"{SKILL}/{n}"] for n in BUNDLE
        },
    }
    output.mkdir(parents=True, exist_ok=False)
    checks = []
    notebook = data[f"{SKILL}/assets/Blender_Colab.ipynb"]
    (output / "Blender_Colab.ipynb").write_bytes(notebook)
    checks.append(f"{hashlib.sha256(notebook).hexdigest()}  Blender_Colab.ipynb\n")
    for filename, entries in archives.items():
        checksum = write_bundle(output / filename, entries)
        checks.append(f"{checksum}  {filename}\n")
        print(filename, len(entries), checksum)
    (output / "SHA256SUMS").write_text("".join(checks), encoding="ascii")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("new_directory", type=Path)
    build(parser.parse_args().new_directory)
