"""Set or verify the README's Colab launch button without making a network request."""

import argparse
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = "skills/blender-colab-starter/assets/Blender_Colab.ipynb"
MARK = "<!-- colab-launch -->"


def button(repo, ref):
    parts = repo.split("/")
    if len(parts) != 2 or not all(
        re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,99}", item)
        and ".." not in item
        and not item.endswith((".", ".git"))
        for item in [*parts, ref]
    ):
        raise ValueError("请指定 owner/repo 和不含斜杠的分支名、标签或提交。")
    url = f"https://colab.research.google.com/github/{repo}/blob/{ref}/{NOTEBOOK}"
    return f"[![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)]({url})"


def update(repo=None, ref="main", check=False, root=ROOT):
    file = root / "README.md"
    left, old, right = file.read_text(encoding="utf8").split(MARK)
    if repo is None:
        match = re.search(r"/github/([^/]+/[^/]+)/blob/([^/]+)/", old)
        if not match:
            raise ValueError("请先指定 --repo owner/repo。")
        repo, ref = match.groups()
    expected = button(repo, ref)
    if not (root / NOTEBOOK).is_file():
        raise ValueError("请先构建 Notebook。")
    if check:
        if old.strip() != expected:
            raise ValueError("README 的按钮与目标文件不一致。")
    else:
        file.write_text(f"{left}{MARK}\n{expected}\n{MARK}{right}", encoding="utf8")
    print("本地链接检查通过，线上可访问性需在发布后确认。", repo, ref, NOTEBOOK)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", help="Owner and repository, separated by a slash")
    parser.add_argument("--ref", default="main", help="Branch, tag or commit")
    parser.add_argument("--check", action="store_true", help="Verify locally without writing")
    args = parser.parse_args()
    if not args.check and not args.repo:
        parser.error("To update the README, specify --repo owner/repo")
    update(args.repo, args.ref, args.check)
