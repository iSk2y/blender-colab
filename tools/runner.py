"""Single interactive Colab run. No API to provision, reconnect or buy a runtime."""

import hashlib
import json
import math
import os
import platform
import re
import shutil
import stat
import subprocess
import tempfile
import time
import zipfile
from fractions import Fraction
from pathlib import Path

# Local tests import the same protocol that the notebook embeds before this file.
if "check_plan" not in globals():
    from importlib import import_module

    protocol = import_module("skills.blender-colab-starter.scripts.verify")
    check_plan, output_size = protocol.check_plan, protocol.output_size
    continuation, read_position = protocol.continuation, protocol.read_position
    parse_resume_code = protocol.parse_resume_code
    series_id = protocol.series_id
    DEMO_FRAMES = protocol.DEMO_FRAMES
    NOTEBOOK_VERSION = protocol.NOTEBOOK_VERSION

RELEASE = "blender-4.5.9-linux-x64"
SHA256 = "dcdc3eca6c9825bb35a8033b689c053f3cb5a9b0cd2a61b2eac2a49436b4ad3d"
SOURCE = "https://download.blender.org/release/Blender4.5/" + RELEASE + ".tar.xz"
LIMIT = 64 * 1024**2
REMINDER = "请先核对下载，再点「运行时 → 断开连接并删除运行时」。关网页不能确认释放。"
# Colab re-executes this cell for every job. Only keep a trusted install in
# the current kernel. No paths, approvals or scene data are loaded from disk.
_BC_INSTALLS = globals().setdefault("_BC_INSTALLS", {})
GPU_HELP = (
    "先保存已有结果，检查「运行时 → 管理会话」，只释放本次不用的实例。"
    "确认没有重复分配后，可在「更改运行时类型」查看可选的 T4 或 L4，也可以稍后再试。"
    "按历史费率估算，6 分钟 T4 约 0.132 单元，L4 约 0.273 单元。"
    "以你账号的实际费率为准。换卡或重试前重新确认预算，程序不会自动申请。"
)
RENDER_LIMIT = 180


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as src:
        for chunk in iter(lambda: src.read(1024**2), b""):
            h.update(chunk)
    return h.hexdigest()


def run(args, timeout, cwd, step):
    try:
        p = subprocess.run(
            args,
            check=False,
            cwd=cwd,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=timeout,
        )
    except (OSError, subprocess.TimeoutExpired):
        raise RuntimeError(step + "失败或超时。") from None
    if p.returncode:
        raise RuntimeError(step + "失败。")
    return p.stdout.decode("utf8", "replace")


def preflight(place, count):
    require(
        platform.system() == "Linux" and platform.machine() == "x86_64" and place.is_dir(),
        "请在 Colab 托管的 Linux x86_64 运行时中操作。",
    )
    require(
        shutil.which("nvidia-smi"), "未找到 nvidia-smi，当前环境没有可用的 NVIDIA 驱动。" + GPU_HELP
    )
    try:
        gpu = run(
            ["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"], 10, place, "检查显卡"
        ).strip()
    except RuntimeError as error:
        raise ValueError("无法读取 GPU 状态。" + GPU_HELP) from error
    require(
        gpu
        and len(gpu.splitlines()) == 1
        and "no devices" not in gpu.lower()
        and "failed" not in gpu.lower()
        and "unable to" not in gpu.lower(),
        "当前环境需要一张可用的 NVIDIA GPU。" + GPU_HELP,
    )
    require(shutil.disk_usage(place).free >= 1_000_000_000, "云端可用磁盘不足 1 GB。")
    if count > 1:
        require(
            shutil.which("ffprobe")
            and shutil.which("ffmpeg")
            and "libx264" in run(["ffmpeg", "-hide_banner", "-encoders"], 10, place, "检查编码器"),
            "缺少 FFmpeg、ffprobe 或 libx264，请改用单帧预览。",
        )
    return gpu


def install(folder):
    require(shutil.disk_usage(folder).free >= 5_000_000_000, "首次安装需至少 5 GB 云端可用磁盘。")
    for name in ("curl", "xz", "tar"):
        require(shutil.which(name), "当前运行时缺少 " + name + "，无法安装 Blender。")
    print("从 Blender 官方站下载 4.5.9 LTS，校验后解压。", flush=True)
    archive = folder / "blender.tar.xz"
    run(
        [
            "curl",
            "--proto",
            "=https",
            "--proto-redir",
            "=https",
            "-fsSL",
            "--connect-timeout",
            "15",
            "--max-time",
            "120",
            "--max-filesize",
            "650000000",
            "-o",
            str(archive),
            SOURCE,
        ],
        130,
        folder,
        "官方下载，请检查网络",
    )
    require(digest(archive) == SHA256, "Blender 下载摘要不符，已停止。请勿跳过校验。")
    print("官方安装包 SHA-256 校验通过，正在解压。", flush=True)
    run(["tar", "-xf", str(archive), "-C", str(folder)], 90, folder, "解压 Blender")
    archive.unlink()
    binary = folder / RELEASE / "blender"
    version = subprocess.run(
        [binary, "--version"], check=False, cwd=folder, timeout=12, capture_output=True
    )
    if version.returncode and b"cannot open shared object file" in version.stderr:
        print("云端镜像缺少图形库，正在从当前系统的软件源安装依赖。", flush=True)
        require(shutil.which("apt-get") and os.geteuid() == 0, "当前镜像缺少所需图形库。")
        run(["apt-get", "-qq", "update"], 60, folder, "更新云端依赖索引")
        run(
            [
                "apt-get",
                "-qq",
                "install",
                "-y",
                "--no-install-recommends",
                "libgl1",
                "libxkbcommon0",
                "libxi6",
                "libxrender1",
                "libxxf86vm1",
                "libxfixes3",
                "libxinerama1",
                "libsm6",
            ],
            60,
            folder,
            "安装云端依赖",
        )
    # Initialize Blender's own Python bytecode before sealing the installation.
    banner = run(
        [
            binary,
            "-b",
            "--factory-startup",
            "--disable-autoexec",
            "-t",
            "2",
            "--python-exit-code",
            "1",
            "--python-expr",
            "import bpy; print('BC_READY', bpy.app.version_string)",
        ],
        30,
        folder,
        "初始化 Blender",
    )
    require(
        "BC_READY Blender 4.5.9 " in banner or "BC_READY 4.5.9 " in banner,
        "未能验证 Blender 版本。",
    )
    return binary


def tree_digest(root):
    """Cover executable, libraries, scripts, data and symlink targets, not just the version."""
    if root.is_symlink() or not root.is_dir():
        raise ValueError("安装目录无效")
    fingerprint = hashlib.sha256()
    for path in sorted(root.rglob("*")):
        mode = path.lstat().st_mode
        if stat.S_ISREG(mode):
            content = digest(path)
        elif stat.S_ISLNK(mode):
            content = os.readlink(path)
        elif stat.S_ISDIR(mode):
            content = ""
        else:
            raise ValueError("安装目录含异常文件")
        row = (str(path.relative_to(root)), mode, content)
        fingerprint.update(json.dumps(row).encode() + b"\n")
    return fingerprint.hexdigest()


def setup(folder):
    """An incomplete install is never visible to the next job."""
    key = (folder.parent.resolve(), RELEASE, SHA256)
    cached = _BC_INSTALLS.get(key)
    if cached is not None:
        owner, expected = cached
        root = Path(owner.name)
        print("正在核对本次运行时的 Blender 安装文件。", flush=True)
        try:
            if tree_digest(root) == expected:
                print("校验通过，复用 Blender 4.5.9，跳过下载和解压。", flush=True)
                return root / RELEASE / "blender"
        except (OSError, ValueError):
            pass
        _BC_INSTALLS.pop(key)
        raise ValueError(
            "安装文件缺失或校验不符，已停用旧缓存，本次未重新下载。"
            "需要重装时请先核对剩余预算，再运行并确认 GO。"
        )
    owner = tempfile.TemporaryDirectory(prefix=".bc-runtime-", dir=folder.parent)
    try:
        root = Path(owner.name)
        binary = install(root)
        _BC_INSTALLS[key] = (owner, tree_digest(root))
    except BaseException:
        owner.cleanup()
        raise
    print("Blender 安装完成。本次运行时可复用。", flush=True)
    return binary


def accept_bundle(path, folder):
    require(
        re.fullmatch(r"colab-input-[0-9a-f]{12}\.zip", path.name)
        and path.stat().st_size <= LIMIT + 8192,
        "请选择 prepare.py 生成的原名小包。",
    )
    with zipfile.ZipFile(path) as archive:
        entries = archive.infolist()
        require(
            len(entries) == 2
            and {i.filename for i in entries} == {"manifest.json", "scene.blend"}
            and all(i.compress_type == zipfile.ZIP_STORED and not i.flag_bits & 1 for i in entries)
            and archive.getinfo("manifest.json").file_size <= 4096
            and archive.getinfo("scene.blend").file_size <= LIMIT,
            "工程包格式或大小不符。",
        )
        manifest = json.loads(archive.read("manifest.json"))
        data = archive.read("scene.blend")
    sha = hashlib.sha256(data).hexdigest()
    require(
        manifest["version"] == 1
        and data.startswith(b"BLENDER")
        and sha == manifest["sha256"]
        and path.name == "colab-input-" + sha[:12] + ".zip",
        "工程摘要不符，请重新核对原始导出包。",
    )
    with (folder / "scene.blend").open("xb") as dst:
        dst.write(data)
    return manifest["scene"]


def make_job(
    info,
    start,
    count,
    resolution="360p",
    samples=8,
    batch=12,
    resume_code="",
    source=None,
    renderer=None,
    preset="demo",
    low_vram=False,
):
    require(type(low_vram) is bool, "low_vram 必须是布尔值。")
    cap = check_plan(count, resolution, samples, batch)
    if info is None:
        require(preset in DEMO_FRAMES, "未知示例。")
        scene = {"first": 1, "last": DEMO_FRAMES[preset], "fps": 24}
        if preset == "demo":
            source = hashlib.sha256(b"starter-winter-plum-v3").hexdigest()
        else:
            require(source is not None, "缺少赛车脚本摘要。")
    else:
        scene = info
    first, last, fps = scene["first"], scene["last"], scene["fps"]
    require(type(start) is int and type(first) is int and type(last) is int, "帧号必须为整数。")
    if start == 0:
        start = first
    require(
        first <= start <= start + count - 1 <= last,
        f"帧范围超出时间轴 {first} – {last}。起始帧填 0 可从第一帧开始。",
    )
    require(type(fps) in (int, float) and math.isfinite(fps) and 1 <= fps <= 120, "帧率不支持。")
    canvas = [scene.get("width", 640), scene.get("height", 360)]
    spec = {
        "version": 3,
        "first": start,
        "total": count,
        "resolution": resolution,
        "samples": samples,
        "low_vram": low_vram,
        "canvas": canvas,
        "size": output_size(*canvas, resolution),
        "fps": fps,
        "mode": preset if info is None else ("textured" if info.get("textures") else "project"),
        "source": source,
        "renderer": renderer or hashlib.sha256(RELEASE.encode()).hexdigest(),
        "notebook": NOTEBOOK_VERSION,
    }
    offset, stop = read_position(spec, resume_code.strip())
    return {
        "start": start + offset,
        "count": min(cap, stop - offset),
        "scene": info,
        "fps": fps,
        "custom": info is not None,
        "series": spec,
        "stop": stop,
    }


def frame_status(job, rows, elapsed, current_elapsed=0):
    count = job["count"]
    done = len(rows)
    width = 18
    filled = done * width // count
    bar = "█" * filled + "░" * (width - filled)
    if done == count:
        current = f"第 {rows[-1]['number']} 帧已完成"
        eta = "剩余 0 秒"
    else:
        current = f"正在渲染第 {job['start'] + done} 帧"
        if done:
            # Start-up can dominate a short clip. Prefer subsequent observations once available.
            recent = (rows[1:] or rows)[-3:]
            seconds = sum(row["seconds"] for row in recent) / len(recent)
            if current_elapsed > max(5, 1.5 * seconds):
                eta = f"本帧较慢，已等 {int(current_elapsed)} 秒，完成后重新估算"
            else:
                remaining = max(0, seconds - current_elapsed) + seconds * (count - done - 1)
                eta = f"预计剩余约 {max(1, math.ceil(remaining))} 秒"
        else:
            eta = "首帧完成后估算剩余时间"
    return (
        f"[{bar}] {done * 100 // count:3d}%  {done}/{count}  {current}  "
        f"已用 {int(elapsed)} 秒  {eta}"
    )


def timing_summary(rows):
    if not rows or any("seconds" not in row for row in rows):
        return ""
    text = f"首帧 {rows[0]['seconds']:.2f} 秒"
    if len(rows) == 1:
        return text + "。单帧包含初始化，无法据此判断动画速度。"
    later = rows[1:]
    mean = sum(r["seconds"] for r in later) / len(later)
    return text + f"，后续 {len(later)} 帧平均 {mean:.2f} 秒/帧。"


def cycles_profile(log, count):
    """Read only fixed tokens from complete, single-layer demo reports."""
    rows, row = [], {}
    try:
        with log.open(errors="replace") as lines:
            for raw in lines:
                line = raw.strip()
                if line == "Full path tracing report":
                    row = {}
                device = re.match(r"^Denoising on: .*\[(CPU|CUDA|OPTIX|METAL)(?:_|\])", line)
                if device:
                    row["oidn"] = "CPU" if device[1] == "CPU" else "GPU"
                timing = re.fullmatch(r"(Path Tracing|Denoiser)\s+(\d+\.\d+)\s+\d+\.\d+", line)
                if timing:
                    key = "trace_s" if timing[1] == "Path Tracing" else "denoise_s"
                    row[key] = float(timing[2])
                if line.startswith("Time: ") and "(Saving: " in line:
                    if len(row) != 3:
                        return []
                    rows.append(row)
                    row = {}
    except (OSError, ValueError):
        return []
    return rows if len(rows) == count else []


def monitor(proc, folder, job, limit):
    # Blender replaces progress.json atomically only after writing each PNG.
    began = time.monotonic()
    last_count, last_report = -1, began
    changed = began
    progress = folder / "progress.json"
    while True:
        now = time.monotonic()
        elapsed = now - began
        rows = json.loads(progress.read_text())["frames"] if progress.exists() else []
        require(
            len(rows) <= job["count"]
            and all(
                row["number"] == job["start"] + i
                and math.isfinite(row["seconds"])
                and row["seconds"] >= 0
                for i, row in enumerate(rows)
            ),
            "帧进度与当前任务不一致。",
        )
        if len(rows) != last_count:
            changed = now
        if len(rows) != last_count or now - last_report >= 5:
            line = frame_status(job, rows, elapsed, now - changed)
            print("\r" + line.ljust(76), end="", flush=True)
            last_count, last_report = len(rows), now
        if proc.returncode is not None:
            return True
        if elapsed >= limit:
            return False
        try:
            proc.wait(timeout=min(0.5, limit - elapsed))
        except subprocess.TimeoutExpired:
            continue


def launch(folder, binary, job):
    (folder / "job.json").write_text(json.dumps(job))
    cmd = [
        binary,
        "-b",
        "--factory-startup",
        "--disable-autoexec",
        "-t",
        "2" if job["custom"] else "4",
        "--python-exit-code",
        "1",
    ]
    if job["custom"]:
        cmd.append(folder / "scene.blend")
    else:
        cmd.append("--debug-cycles")
    cmd.extend(["-P", folder / "bc_render.py"])
    limit = job.get("seconds", RENDER_LIMIT)
    print(f"正在渲染。进度按已写入的帧计算，计时仅覆盖渲染，最多等待 {limit} 秒。", flush=True)
    with (folder / "blender.log").open("xb") as log:
        proc = subprocess.Popen(
            cmd, cwd=folder, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL
        )
        try:
            if not monitor(proc, folder, job, limit):
                return "渲染超时，正在检查可取回的帧。"
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
            print(flush=True)
    if proc.returncode:
        with (folder / "blender.log").open("rb") as f:
            f.seek(max(0, os.fstat(f.fileno()).st_size - 8192))
            tail = f.read()
        if b"NO_CYCLES_GPU" in tail:
            return "Cycles 未发现可用的 OptiX 或 CUDA 设备。" + GPU_HELP
        if b"out of memory" in tail.lower():
            return "显存或内存不足。先保存已有帧。另开任务可勾选 low_vram 或精简场景。"
        return "Blender 中断，请检查场景依赖及云端临时目录中的 blender.log，勿公开日志"
    return ""


def encode(folder, fps, count, size):
    rate = str(Fraction(str(fps)).limit_denominator(100000))
    run(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-xerror",
            "-framerate",
            rate,
            "-i",
            "frame-%03d.png",
            "-frames:v",
            str(count),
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
            "preview.mp4",
        ],
        45,
        folder,
        "编码",
    )
    stream = json.loads(
        run(
            [
                "ffprobe",
                "-v",
                "error",
                "-count_frames",
                "-select_streams",
                "v:0",
                "-show_entries",
                "stream=codec_name,nb_read_frames,width,height,avg_frame_rate",
                "-of",
                "json",
                "preview.mp4",
            ],
            20,
            folder,
            "检查视频",
        )
    )["streams"][0]
    require(
        stream["codec_name"] == "h264"
        and int(stream["nb_read_frames"]) == count
        and [stream["width"], stream["height"]] == size
        and abs(float(Fraction(stream["avg_frame_rate"])) - fps) < 0.001,
        "视频参数不符。",
    )
    run(
        ["ffmpeg", "-v", "error", "-xerror", "-i", "preview.mp4", "-f", "null", "-"],
        20,
        folder,
        "完整解码",
    )


def package(folder, job, warning, verify):
    progress = folder / "progress.json"
    require(progress.is_file(), warning or "未获得任何完整帧。")
    doc = json.loads(progress.read_text())
    done = len(doc["frames"])
    require(1 <= done <= job["count"], "帧数异常。")
    paths = [f"frame-{i:03d}.png" for i in range(done)]
    complete = done == job["count"]
    spec = job["series"]
    require(doc["size"] == spec["size"] and doc["fps"] == spec["fps"], "渲染尺寸或帧率有误。")
    if not job["custom"]:
        profile = cycles_profile(folder / "blender.log", done)
        if profile:
            doc["cycles_profile"] = profile
    if complete and done > 1 and not warning:
        print("正在编码 MP4 并逐帧解码检查。", flush=True)
        try:
            encode(folder, job["fps"], done, doc["size"])
            paths.append("preview.mp4")
        except (
            RuntimeError,
            OSError,
            ValueError,
            KeyError,
            IndexError,
            TypeError,
            ZeroDivisionError,
            KeyboardInterrupt,
        ) as error:
            print(
                "未能确认 MP4。将交付 PNG，可在本地合成。", type(error).__name__, str(error)[:150]
            )
    offset = job["start"] - spec["first"] + done
    doc.update(
        complete=complete,
        video="preview.mp4" in paths,
        start=job["start"],
        requested=job["count"],
        series=spec,
        series_id=series_id(spec),
        stop=job["stop"],
        resume=continuation(spec, offset, job["stop"]),
        sha256={name: digest(folder / name) for name in paths},
    )
    label = "preview" if complete else "partial"
    if spec["total"] != job["count"] or job["start"] != spec["first"]:
        label += f"-{doc['series_id'][:8]}-{job['start']}-{job['start'] + done - 1}"
    result = folder / (label + ".zip")
    staging = result.with_suffix(".zip.tmp")
    with zipfile.ZipFile(staging, "x") as archive:
        archive.writestr("result.json", json.dumps(doc, indent=2))
        for name in paths:
            archive.write(folder / name, name)
    print("正在核对 ZIP、帧序与文件摘要。", flush=True)
    verify(staging)
    require(not result.exists(), "已有同名文件，请检查。")
    staging.replace(result)
    return result, doc


def renderer_digest(sources):
    return hashlib.sha256(
        (SHA256 + sources["bc_render.py"] + sources["bc_prepare.py"]).encode()
    ).hexdigest()


def builtin_job(mode, args, sources, low_vram):
    """Job for the generated scenes. Returns the job and the scripts to stage."""
    scripts = ["bc_prepare.py", "bc_render.py"]
    source = None
    if mode == "racer":
        scripts.append("bc_racer.py")
        source = hashlib.sha256(sources["bc_racer.py"].encode()).hexdigest()
    job = make_job(
        None, *args, renderer=renderer_digest(sources), preset=mode, source=source, low_vram=low_vram
    )
    return job, scripts


def check_options(mode, start, seconds, low_vram):
    require(mode in DEMO_FRAMES or mode in ("project", "textured"), "未知模式。")
    require(type(low_vram) is bool, "low_vram 必须是布尔值。")
    require(type(seconds) is int and seconds in (60, 180, 300, 600), "请选择有效的单批渲染时限。")
    require(type(start) is int, "请输入整数起始帧。")


def render_batch(folder, job, scripts, sources, verify, seconds):
    """Shared by the notebook and the agent CLI: stage, render, package, report."""
    job["seconds"] = seconds
    spec = job["series"]
    print(
        f"本批第 {job['start']} 至 {job['start'] + job['count'] - 1} 帧，"
        f"实际尺寸 {spec['size'][0]} × {spec['size'][1]}。"
    )
    for name in scripts:
        (folder / name).write_text(sources[name], encoding="utf8")
    began = time.monotonic()
    print("1/3 · 准备 Blender", flush=True)
    binary = setup(folder)
    prepared = time.monotonic()
    print(f"2/3 · 准备用时 {prepared - began:.1f} 秒。开始渲染。", flush=True)
    try:
        warning = launch(folder, binary, job)
    except KeyboardInterrupt:
        warning = "收到停止指令，已终止渲染进程。正在打包已完成帧。"
    if warning:
        print(warning)
    rendered = time.monotonic()
    print("3/3 · 检查渲染结果", flush=True)
    result, doc = package(folder, job, warning, verify)
    packaged = time.monotonic()
    elapsed = round(packaged - began)
    if doc.get("cycles_profile"):
        profile = doc["cycles_profile"]
        window = profile[1:] or profile
        trace = sum(p["trace_s"] for p in window) / len(window)
        denoise = sum(p["denoise_s"] for p in window) / len(window)
        devices = "/".join(sorted({p["oidn"] for p in window}))
        label = "后续帧均值" if len(profile) > 1 else "首帧"
        print(f"{label} · 光线追踪 {trace:.2f} 秒，{devices} 降噪 {denoise:.2f} 秒。")
    elif "oidn_requested" in doc:
        cache = "开" if doc["persistent_data"] else "关"
        print(f"OIDN 降噪请求 {doc['oidn_requested']} · 跨帧缓存{cache}")
    print(timing_summary(doc["frames"]))
    print(
        f"Blender 进程 {rendered - prepared:.1f} 秒，检查和打包 {packaged - rendered:.1f} 秒。"
        "总计不含连接、上传或浏览器下载时间。"
    )
    print(
        "本批齐全" if doc["complete"] else "本批部分完成",
        len(doc["frames"]),
        "帧",
        doc["size"],
        doc["backend"],
        "准备到打包用时",
        elapsed,
        "秒。",
    )
    timing = {
        "prepare_s": round(prepared - began, 1),
        "blender_s": round(rendered - prepared, 1),
        "package_s": round(packaged - rendered, 1),
    }
    return result, doc, timing


def interactive(
    mode,
    count,
    start,
    sources,
    verify,
    resolution="360p",
    samples=8,
    batch=12,
    resume_code="",
    seconds=180,
    low_vram=False,
):
    from google.colab import files
    from IPython.display import Image, display

    builtin = mode in DEMO_FRAMES
    check_options(mode, start, seconds, low_vram)
    cap = check_plan(count, resolution, samples, batch)
    print(f"Blender Colab Starter · Notebook v{NOTEBOOK_VERSION}")
    if not builtin and resume_code.strip():
        # Size the encoder check by what is left, so a final single frame needs no FFmpeg.
        offset, end = parse_resume_code(resume_code.strip(), count)
        cap = min(cap, end - offset)
    args = (start, count, resolution, samples, batch, resume_code)
    scripts = ["bc_prepare.py", "bc_render.py"]
    if builtin:
        job, scripts = builtin_job(mode, args, sources, low_vram)
        cap = job["count"]
        print("内置示例", "赛车" if mode == "racer" else "红梅", "· 无需上传工程。")
    base = Path("/content")
    gpu = preflight(base, cap)
    print("已连接", gpu, "。连接可能已消耗额度。请对照资源面板核对机型和费率。")
    if (base.resolve(), RELEASE, SHA256) in _BC_INSTALLS:
        print("本次计划复用已安装的 Blender，复核失败会停止。")
    else:
        print("本次需要下载安装 Blender，请为准备和下载预留预算。")
    print(
        f"{resolution} · {samples} 采样 · 全段 {count} 帧，本批最多 {cap} 帧。"
        f"渲染限 {seconds} 秒，准备、编码、下载和等待另计。不会自动续跑。"
    )
    print("每小时费率 × 本次连接总分钟数 ÷ 60 = 预计计算单元。")
    require(
        input("本人已核对预算，同意用当前 GPU 试渲本批，请输入 GO，其他输入停止。").strip() == "GO",
        "已停止，未下载 Blender。",
    )
    folder = Path(tempfile.mkdtemp(prefix="plum-", dir=base))
    print("云端临时目录", folder, flush=True)
    if not builtin:
        print("仅选本人导出的无私密信息、可上云的小包。选择文件会立即上传，误选后无法撤回。")
        consent = "UPLOAD"
        if mode == "textured":
            consent = "UPLOAD TEXTURES"
            print("此模式会上传内嵌贴图原始字节及可能残留的元数据。先检查版权与隐私。")
        else:
            print("普通工程模式禁止贴图包。请不要选择含贴图的 ZIP。")
        require(
            input(f"已检查内容和授权请输入 {consent}，其他输入取消。").strip() == consent,
            "已取消上传。",
        )
        incoming = folder / "incoming"
        incoming.mkdir()
        uploaded = files.upload(target_dir=str(incoming))
        require(len(uploaded) == 1, "请选择一个包。")
        name = Path(next(iter(uploaded))).name
        info = accept_bundle(incoming / name, folder)
        del uploaded
        require(
            bool(info.get("textures")) == (mode == "textured"), "所选模式与工程包的贴图信息不符。"
        )
        job = make_job(
            info,
            *args,
            source=digest(folder / "scene.blend"),
            renderer=renderer_digest(sources),
            low_vram=low_vram,
        )
    result, doc, _ = render_batch(folder, job, scripts, sources, verify, seconds)
    spec = job["series"]
    print("下载", result, "SHA-256", digest(result))
    if doc["resume"]:
        print(
            f"保存并检查本批 ZIP 后，可将下面一行填入 resume_code。"
            f"其余任务参数保持不变，继续使用 Notebook v{NOTEBOOK_VERSION}。"
        )
        print(doc["resume"])
    elif spec["total"] > job["count"] or resume_code:
        print("本次范围已结束。请用 resume.py 核实所有批次并合成整段。")
    display(Image(filename=str(folder / "frame-000.png")))
    files.download(str(result))
    print("已请求浏览器下载。请打开本地 ZIP 核对文件。未收到时从左侧「文件」手动下载上面的 ZIP。")


def headless(params, sources, verify):
    """Agent CLI entry. The local cloud.py holds the approved quote; this only renders.

    The bundle, if any, was uploaded by `colab upload` after the user approved it.
    Prints one BC_RESULT line with JSON that cloud.py parses.
    """
    mode = params["mode"]
    count, start = params["frames"], params["start"]
    resolution, samples = params["resolution"], params["samples"]
    batch, seconds = params["batch"], params["seconds"]
    low_vram, resume_code = params["low_vram"], params.get("resume_code", "")
    check_options(mode, start, seconds, low_vram)
    cap = check_plan(count, resolution, samples, batch)
    print(f"Blender Colab Starter · agent v{NOTEBOOK_VERSION}", flush=True)
    args = (start, count, resolution, samples, batch, resume_code)
    base = Path("/content")
    folder = Path(tempfile.mkdtemp(prefix="bc-", dir=base))
    if mode in DEMO_FRAMES:
        job, scripts = builtin_job(mode, args, sources, low_vram)
        cap = job["count"]
    else:
        if resume_code.strip():
            offset, end = parse_resume_code(resume_code.strip(), count)
            cap = min(cap, end - offset)
        bundle = Path(params["bundle"])
        require(bundle.parent == base / "bc-input", "工程包位置不符。")
        info = accept_bundle(bundle, folder)
        require(bool(info.get("textures")) == (mode == "textured"), "所选模式与工程包的贴图信息不符。")
        scripts = ["bc_prepare.py", "bc_render.py"]
        job = make_job(
            info,
            *args,
            source=digest(folder / "scene.blend"),
            renderer=renderer_digest(sources),
            low_vram=low_vram,
        )
        cap = job["count"]
    gpu = preflight(base, cap)
    print("GPU", gpu, flush=True)
    result, doc, timing = render_batch(folder, job, scripts, sources, verify, seconds)
    report = {
        "gpu": gpu,
        "zip": str(result),
        "bytes": result.stat().st_size,
        "sha256": digest(result),
        "complete": doc["complete"],
        "frames": len(doc["frames"]),
        "start": job["start"],
        "resume": doc["resume"],
        "timing": timing,
        "frame_s": [round(r.get("seconds", 0), 2) for r in doc["frames"] if isinstance(r, dict)],
        "notebook": NOTEBOOK_VERSION,
    }
    print("BC_RESULT " + json.dumps(report), flush=True)
    return report
