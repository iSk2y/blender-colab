"""Check downloaded batches offline and assemble the original PNGs without extracting them."""

import argparse
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from fractions import Fraction
from pathlib import Path


def load_verifier():
    spec = importlib.util.spec_from_file_location(
        "bc_verify", Path(__file__).with_name("verify.py")
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


protocol = load_verifier()


def inspect_batches(directory):
    if not directory.is_dir():
        raise ValueError("请选择只存放同一段结果 ZIP 的文件夹。")
    parts = []
    seen = {}
    for path in sorted(directory.glob("*.zip")):
        if path.is_symlink() or not path.is_file():
            raise ValueError("只接受本地结果文件。")
        # Browsers save repeated downloads as "preview (1).zip". Identical bytes add nothing.
        h = hashlib.sha256()
        with path.open("rb") as src:
            for chunk in iter(lambda: src.read(1024**2), b""):
                h.update(chunk)
        if h.hexdigest() in seen:
            print(f"跳过 {path.name}，与 {seen[h.hexdigest()]} 完全相同。")
            continue
        seen[h.hexdigest()] = path.name
        try:
            doc = protocol.verify(path)
        except (ValueError, OSError, TypeError, KeyError, zipfile.BadZipFile) as exc:
            raise ValueError(f"{path.name} 无法通过校验。{exc}") from exc
        if "series" not in doc:
            raise ValueError("仅支持 RC3 及其兼容的分批包。请移出旧样本。")
        if parts and doc["series_id"] != parts[0][1]["series_id"]:
            raise ValueError(f"混入其他任务或参数的文件 {path.name}，请分目录存放。")
        parts.append((path, doc))
    if not parts:
        raise ValueError("没有找到结果 ZIP。")
    parts.sort(key=lambda item: item[1]["start"])
    spec = parts[0][1]["series"]
    offset = 0
    gaps = []
    for path, doc in parts:
        index = doc["start"] - spec["first"]
        if index < offset:
            raise ValueError(f"{path.name} 含重复帧，请把重复包移出目录再检查。")
        if index > offset:
            gaps.append((offset, index))
        offset = index + len(doc["frames"])
    if offset < spec["total"]:
        gaps.append((offset, spec["total"]))
    return parts, gaps


def encode_series(parts, output):
    if os.path.lexists(output) or output.suffix.lower() != ".mp4" or not output.parent.is_dir():
        raise ValueError("输出必须是现有文件夹中的新 .mp4 文件。不会覆盖已有文件。")
    if not all(shutil.which(name) for name in ("ffmpeg", "ffprobe")):
        raise ValueError("合片需要 FFmpeg 和 ffprobe，检查进度无需安装。")
    spec = parts[0][1]["series"]
    rate = str(Fraction(str(spec["fps"])).limit_denominator(100000))
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        temp = Path(tmp) / "joined.mp4"
        cmd = [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-xerror",
            "-threads",
            "2",
            "-f",
            "image2pipe",
            "-framerate",
            rate,
            "-c:v",
            "png",
            "-i",
            "pipe:0",
            "-an",
            "-c:v",
            "libx264",
            "-threads",
            "2",
            "-crf",
            "17",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(temp),
        ]
        with subprocess.Popen(cmd, stdin=subprocess.PIPE) as proc:
            try:
                for path, doc in parts:
                    with zipfile.ZipFile(path) as archive:
                        for i in range(len(doc["frames"])):
                            name = f"frame-{i:03d}.png"
                            frame = archive.read(name)
                            if hashlib.sha256(frame).hexdigest() != doc["sha256"][name]:
                                raise ValueError("合片时检测到文件变化，已停止。")
                            proc.stdin.write(frame)
                proc.stdin.close()
                if proc.wait(timeout=120):
                    raise ValueError("FFmpeg 编码失败。请检查 libx264 支持与可用磁盘。")
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
        stream = json.loads(
            subprocess.check_output(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-count_frames",
                    "-select_streams",
                    "v:0",
                    "-show_entries",
                    "stream=codec_name,width,height,avg_frame_rate,nb_read_frames",
                    "-of",
                    "json",
                    str(temp),
                ]
            )
        )["streams"][0]
        if (
            stream["codec_name"] != "h264"
            or int(stream["nb_read_frames"]) != spec["total"]
            or [stream["width"], stream["height"]] != spec["size"]
            or abs(float(Fraction(stream["avg_frame_rate"])) - spec["fps"]) >= 0.001
        ):
            raise ValueError("合片结果尺寸、帧率或帧数不符。")
        subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-xerror",
                "-threads",
                "2",
                "-i",
                str(temp),
                "-f",
                "null",
                "-",
            ],
            check=True,
        )
        # Atomic no-clobber publish on the same volume. Fallback for FAT/exFAT.
        try:
            os.link(temp, output)
        except FileExistsError:
            raise
        except OSError:
            with output.open("xb") as dst, temp.open("rb") as src:
                shutil.copyfileobj(src, dst, 1024**2)


def main(argv=None):
    parser = argparse.ArgumentParser(description="检查已下载的批次，给出最早缺口的续渲码或合片。")
    parser.add_argument("folder", type=Path, help="同一任务的结果 ZIP 所在文件夹")
    parser.add_argument("--output", type=Path, help="全部齐全后合成新文件，例如 movie.mp4")
    args = parser.parse_args(argv)
    parts, gaps = inspect_batches(args.folder)
    spec = parts[0][1]["series"]
    count = sum(len(d["frames"]) for _, d in parts)
    start = spec["first"]
    print(
        f"已校验 {count}/{spec['total']} 帧。{spec['mode']} · {spec['resolution']} · "
        f"{spec['samples']} 采样 · {spec['fps']} fps。"
    )
    print(f"保持原参数，start = {start}，frames = {spec['total']}。")
    if "low_vram" in spec:
        print("保持 low_vram =", spec["low_vram"])
    if gaps:
        if spec["mode"] not in protocol.DEMO_FRAMES:
            print(f"需要原输入包 colab-input-{spec['source'][:12]}.zip。结果包不含源工程。")
        first, end = gaps[0]
        print(f"还缺 {len(gaps)} 段。先补第 {first + start} 到 {end + start - 1} 帧。")
        print("resume_code 只复制下一行，以本目录的检查结果为准。")
        print(protocol.continuation(spec, first, end))
        if spec.get("notebook"):
            print(f"用 Notebook v{spec['notebook']} 继续 {protocol.notebook_url(spec['notebook'])}")
        else:
            print(protocol.LEGACY_HELP)
        print("每批下载后再检查。不自动连接。")
        return 2
    print("全段完整。")
    if args.output:
        encode_series(parts, args.output.absolute())
        print("已合成并完整解码", args.output)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        subprocess.SubprocessError,
        zipfile.BadZipFile,
    ) as err:
        print("检查或合片失败", err, file=sys.stderr)
        sys.exit(1)
