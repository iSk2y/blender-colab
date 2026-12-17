"""Check a downloaded preview using only Python's standard library."""

import hashlib
import json
import math
import re
import struct
import sys
import zipfile
import zlib
from pathlib import Path


def check(ok, message):
    if not ok:
        raise ValueError(message)


def check_png(data, size):
    check(data[:8] == b"\x89PNG\r\n\x1a\n", "PNG 文件头异常")
    start = 8
    chunks = []
    while start + 12 <= len(data):
        length, kind = struct.unpack_from(">I4s", data, start)
        end = start + 8 + length
        check(end + 4 <= len(data), "PNG 数据截断")
        crc = struct.unpack_from(">I", data, end)[0]
        check(zlib.crc32(data[start + 4 : end]) == crc, "PNG 数据校验失败")
        if not chunks:
            check(
                kind == b"IHDR"
                and length == 13
                and list(struct.unpack_from(">II", data, start + 8)) == size,
                "PNG 尺寸不匹配",
            )
        chunks.append(kind)
        start = end + 4
    check(start == len(data) and b"IDAT" in chunks and chunks[-1] == b"IEND", "PNG 不完整")


BOXES = {"360p": (640, 360), "720p": (1280, 720), "1080p": (1920, 1080)}
CAPS = {"360p": 48, "720p": 24, "1080p": 12}
SAMPLES = (8, 16, 32, 64, 128)
MAX_FRAMES = 2400
DEMO_FRAMES = {"demo": 120, "racer": 48}
# Bump with each tagged release. Resume codes name the release that can continue them.
NOTEBOOK_VERSION = "1.1.0"
HOME = "iSk2y/blender-colab"
NOTEBOOK_PATH = "skills/blender-colab-starter/assets/Blender_Colab.ipynb"
LEGACY_HELP = "这是 v1.0.0 之前的续渲码。请用 README「旧版本任务」里列出的原 Notebook 继续。"


def notebook_url(version):
    return f"https://colab.research.google.com/github/{HOME}/blob/v{version}/{NOTEBOOK_PATH}"


def output_size(width, height, resolution):
    check(resolution in BOXES, "请选择 360p / 720p / 1080p。")
    check(
        all(type(v) is int and 1 <= v <= 65536 for v in (width, height))
        and max(width, height) <= 10 * min(width, height),
        "画幅异常。",
    )
    long, short = BOXES[resolution]
    scale = min(long / max(width, height), short / min(width, height))
    return [2 * round(x * scale / 2) for x in (width, height)]


def check_plan(count, resolution, samples, batch):
    check(type(count) is int and 1 <= count <= MAX_FRAMES, "总帧数应为 1 到 2400。")
    check(resolution in BOXES, "请选择 360p / 720p / 1080p。")
    check(type(samples) is int and samples in SAMPLES, "采样可选 8、16、32、64 或 128。")
    check(type(batch) is int and 1 <= batch <= 48, "每批应为 1 到 48 帧。")
    return min(count, batch, CAPS[resolution])


def series_id(spec):
    raw = json.dumps(spec, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(raw.encode()).hexdigest()


def continuation(spec, offset, stop=None):
    # A portable position, not a credential or proof of possession. No paths or file contents.
    end = spec["total"] if stop is None else stop
    if offset == end:
        return ""
    check(0 <= offset < end <= spec["total"], "续渲范围异常。")
    tag = spec.get("notebook")
    head = f"BC4-{tag}" if tag else "BC3"
    body = f"{head}-{series_id(spec)[:24]}-{offset}-{end}"
    return body + "-" + hashlib.sha256(body.encode()).hexdigest()[:10]


def parse_resume_code(code, total):
    # Validate copy errors without needing the user's uploaded scene.
    match = re.fullmatch(
        r"BC(?:3|4-([0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}))-[0-9a-f]{24}"
        r"-([0-9]{1,4})-([0-9]{1,4})-[0-9a-f]{10}",
        code,
    )
    check(match, "续渲码格式错误。请复制完整的一行。")
    tag, offset, end = match[1], int(match[2]), int(match[3])
    body, checksum = code.rsplit("-", 1)
    check(hashlib.sha256(body.encode()).hexdigest()[:10] == checksum, "续渲码校验失败，请重新复制。")
    check(tag, "续渲码版本不符。" + LEGACY_HELP)
    check(
        tag == NOTEBOOK_VERSION,
        f"续渲码来自 Notebook v{tag}，当前是 v{NOTEBOOK_VERSION}。"
        f"请在浏览器打开 v{tag} 继续这个任务 {notebook_url(tag)}",
    )
    check(0 <= offset < end <= total, "续渲码超出所选帧范围。")
    return offset, end


def read_position(spec, code):
    if not code:
        return 0, spec["total"]
    offset, end = parse_resume_code(code, spec["total"])
    check(code == continuation(spec, offset, end), "续渲码与工程、版本、画质或帧范围不符。")
    return offset, end


def check_series(doc, done):
    spec = doc["series"]
    check(isinstance(spec, dict) and doc["series_id"] == series_id(spec), "任务摘要不符。")
    limit = check_plan(spec["total"], spec["resolution"], spec["samples"], 48)
    check(
        spec["version"] == 3
        and type(spec.get("low_vram", False)) is bool
        and re.fullmatch(r"[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}", spec.get("notebook", "0.0.0"))
        and (spec["mode"] in DEMO_FRAMES or spec["mode"] in ("project", "textured"))
        and all(re.fullmatch("[0-9a-f]{64}", spec[key]) for key in ("source", "renderer"))
        and type(spec["first"]) is int
        and (
            spec["mode"] not in DEMO_FRAMES
            or 1 <= spec["first"] <= DEMO_FRAMES[spec["mode"]] - spec["total"] + 1
        )
        and type(spec["fps"]) in (float, int)
        and math.isfinite(spec["fps"])
        and 1 <= spec["fps"] <= 120
        and spec["fps"] == doc["fps"]
        and spec["size"] == doc["size"] == output_size(*spec["canvas"], spec["resolution"])
        and doc["requested"] <= limit
        and type(doc["stop"]) is int
        and 0 <= doc["start"] - spec["first"] <= doc["stop"] - doc["requested"]
        and doc["stop"] <= spec["total"],
        "结果与任务参数不符。",
    )
    next_index = doc["start"] + done - spec["first"]
    check(doc["resume"] == continuation(spec, next_index, doc["stop"]), "续渲位置不符。")


def verify(path):
    with zipfile.ZipFile(path) as archive:
        entries = archive.infolist()
        names = {i.filename for i in entries}
        check(
            len(entries) == len(names) <= 50
            and "result.json" in names
            and archive.getinfo("result.json").file_size <= 64 * 1024
            and sum(i.file_size for i in entries) < 192 * 1024**2
            and all(i.compress_type == zipfile.ZIP_STORED and not i.flag_bits & 1 for i in entries),
            "请使用本工具原样下载的结果包",
        )
        doc = json.loads(archive.read("result.json"))
        numbers = [f["number"] for f in doc["frames"]]
        check(
            1 <= len(numbers) <= 48
            and type(doc["start"]) is int
            and all(type(n) is int for n in numbers)
            and numbers == list(range(doc["start"], doc["start"] + len(numbers))),
            "帧号有缺口",
        )
        check(
            type(doc["requested"]) is int
            and len(numbers) <= doc["requested"]
            and doc["complete"] is (len(numbers) == doc["requested"]),
            "完成状态与帧数不符",
        )
        if "series" in doc:
            check_series(doc, len(numbers))
            check(type(doc["video"]) is bool, "视频状态缺失")
            video = doc["video"]
            check(not video or (doc["complete"] and len(numbers) > 1), "视频状态不符")
        else:
            check(doc["requested"] in (1, 12) and "series_id" not in doc, "无法识别旧包")
            video = doc["complete"] and len(numbers) > 1
        expected = {f"frame-{i:03d}.png" for i in range(len(numbers))}
        if video:
            expected.add("preview.mp4")
        check(
            names == expected | {"result.json"} and set(doc["sha256"]) == expected,
            "结果包缺文件或有额外内容",
        )
        for name, digest in doc["sha256"].items():
            data = archive.read(name)
            check(hashlib.sha256(data).hexdigest() == digest, "文件摘要不匹配")
            if name.endswith(".png"):
                check_png(data, doc["size"])
            else:
                check(data[4:8] == b"ftyp", "MP4 文件头异常")
        return doc


if __name__ == "__main__":
    try:
        if len(sys.argv) != 2:
            raise ValueError("用法 python verify.py 下载的结果.zip")
        result = verify(Path(sys.argv[1]))
        print(
            "已校验",
            len(result["frames"]),
            "帧",
            result["size"],
            result["backend"],
            "本批齐全" if result["complete"] else "本批仅部分帧",
        )
        if "series" in result:
            print("这只核验了一个包。请用 resume.py 检查同一目录内所有批次，取得准确的补帧码。")
        sys.exit(0 if result["complete"] else 2)
    except (OSError, ValueError, KeyError, TypeError, zipfile.BadZipFile) as error:
        print("校验失败", error)
        sys.exit(1)
