"""Build an offline, output-free Colab notebook from the reviewed sources."""

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "blender-colab-starter"
TARGET = SKILL / "assets" / "Blender_Colab.ipynb"
NOTICES = ("LICENSE", "THIRD_PARTY_NOTICES.md")

GUIDE = """# 用 Colab 渲染 Blender · 雪中红梅与橙色赛车

*Blender Colab Starter Notebook v{version}。分批任务的续渲码绑定这个版本。*

**先看预算，再连接。** GPU 从连接起就可能消耗计算单元。免费资源、机型和时长均无保证。确认自己能接受的机型、最高时长与额度。设置手机计时提醒。只接受确定免费且无法核实时，请保持断开。不要为了查价而点播放。无需购买、绑卡、粘贴授权码或挂载网盘。

**遇到 503、GPU 暂不可用或连不上时**，先停下，不要连点播放。503 也可能是临时服务故障。打开「运行时 → 管理会话」检查是否已分配，先取回已有文件，只释放本次不用的实例。确认没有重复分配后，再到「更改运行时类型」查看其他 GPU。没有合适的卡就稍后再试。

| 机型（以账号列表为准） | 历史单元 / 小时 | 连续 6 分钟估算 |
| --- | ---: | ---: |
| T4 · 建议先试红梅 | 1.32 | 0.132 单元 |
| L4 · T4 缺货时可选 | 2.73 | 0.273 单元 |

上表是一次测试账号的历史数据。用当前费率 × 准备、渲染和下载的总分钟数 ÷ 60 估算。6 分钟只是例子。换卡或重试前请重新确认机型、费率和预算。程序不会自动重连或切卡。

1. 使用你自己的 Google 账号，选择全新、未挂载 Drive 的托管运行时。在「运行时 → 更改运行时类型」选一张你接受的 NVIDIA GPU。不要选择 CPU 或 TPU。
2. 首次保留下方默认参数 **demo / 1 / 0**，只点一次左侧播放键。实际机型、消耗速率符合预期，才输入大写 **GO**。此提示只能阻止后面的任务，无法阻止连接计量。下载官方 Blender 需要时间，必要时会补装云端系统图形库。
3. 看「准备 → 渲染 → 检查」三步进度。渲染条按完成帧数前进，长帧约每 5 秒刷新已用时间，首帧后用最近最多 3 帧估算剩余渲染时间。本帧特别慢时会显示等待时间，暂停估算。100% 后还需编码、校验和下载。
4. 核对浏览器里的 **preview.zip** 或带帧范围的 ZIP。没弹下载时刷新左侧「文件」，进入本次显示的 plum- 开头的目录手动下载。若预算内还计划在同一会话测试 12 帧，先保存单帧，再修改 frames 运行并重新确认 GO。安装目录校验通过会跳过下载和解压。校验失败会停下，重装前要重新确认预算。每批有独立结果目录。
5. **取回文件后及时选择「运行时 → 断开连接并删除运行时」**。失败或取消也请释放。保留连接仍可能计量，不要为了缓存空等。内核重启后需要重新安装。

### 试渲赛车

在下方把 `mode` 改为 `racer`，无需上传文件。先选 `frames=1`、`start=1`、`360p`、8 采样看构图。改成 `start=48` 可看全车漆。高清参考图用 `720p`、16 采样。

完整镜头为 48 帧，24 fps，约 2 秒，线框从车门退向车尾。先确认预算，再设 `start=1`、`frames=48`、`batch=12`，720p 下分 4 批完成。首批顺利、预算也够时可改 `batch=24`。每次下载并核对 ZIP 后，用续渲码继续下一批。想比较速度，预算允许时先单独用 `start=1`、`frames=3`、`batch=3` 连渲，分开看首帧和后两帧均值。总耗时还要加上连接、准备、上传和下载。

默认优先用 GPU 做 OpenImageDenoise 降噪，内置动画复用场景数据。显存紧张时可在新任务中勾选 **low_vram**，改用 CPU 降噪并关闭跨帧缓存，可能明显变慢。续渲时保持此选项不变。内置示例能读到完整计时报告时会显示光线追踪和降噪各花了多久。

### 高清、贴图与续渲

- **第一次保留默认值。** `resolution` 为 360p、720p 或 1080p，长短边分别适配，保留横竖比例，尺寸取偶数。示例在 720p 输出 1280 × 720，在 1080p 输出 1920 × 1080。采样 `samples` 从 8 到 128。先试一帧确定预算，画质越高，第一帧等待和下载量可能越大。
- **分批保存。** `frames` 为全段总帧数，红梅可选 1–120，赛车可选 1–48，自有工程最多 2400。起始帧 `start` 填 0 表示从工程第一帧开始。`batch` 为本次最多渲几帧，默认 12，三档分辨率每批至多 48 / 24 / 12 帧，填大时自动缩小。每次点击仅跑一批。完成的多帧批次会尝试附送无声 H.264。本批渲染进程限时 `seconds`，默认 180 秒。准备、编码和连接另计，**没有费用硬上限**。
- **续渲示例。** 填 `frames=25`、`batch=12`，第一次 `resume_code` 留空。每批保存好 ZIP 后，复制输出的 BC4 开头整行至 `resume_code`，保持原工程包、起点、总帧数和画质，再确认预算和 GO。正常会得到 12 + 12 + 1 帧。可改每批大小和时限。停渲时尽量保留已完成帧，实例突然消失只保证已下载的包。用 Starter 工具包中的本地 `scripts/resume.py` 检查断点和合片，无需上传旧帧或挂载网盘。
- **自有工程。** 连接前先在 Blender 4.5.9 LTS 中用配套的 prepare.py 导出并审查。无图用 `project`，仅小型内嵌 PNG/JPEG 用 `textured`。上传前分别需输入 UPLOAD 或 UPLOAD TEXTURES。选择文件时立即上传，云端检查无法替你保护隐私。仅选择本人核准的 colab-input- 开头 ZIP。续渲时仍选第一次的同一个输入包。禁止上传未知工程、原始私人素材或无权分享的文件。

[Colab 资源与使用规则](https://research.google.com/colaboratory/faq.html) · [Blender 官方校验值](https://download.blender.org/release/Blender4.5/blender-4.5.9.sha256)
"""

FORM = """# @title 试渲预览 · 第一次保持 demo / 1 / 0
mode = "demo"  # @param ["demo", "racer", "project", "textured"]
frames = 1  # @param {type:"integer"}
start = 0  # @param {type:"integer"}
resolution = "360p"  # @param ["360p", "720p", "1080p"]
samples = "8"  # @param ["8", "16", "32", "64", "128"]
batch = 12  # @param {type:"integer"}
seconds = "180"  # @param ["60", "180", "300", "600"]
low_vram = False  # @param {type:"boolean"}
resume_code = ""  # @param {type:"string"}
"""
CALL = """
try:
    interactive(mode, frames, start, scripts, verify, resolution, int(samples), batch, resume_code, int(seconds), low_vram)
except KeyboardInterrupt:
    print("已中断，请查看左侧文件栏中是否有完整帧。")
except Exception as error:
    print("本次未正常完成。", type(error).__name__, str(error)[:300])
    print("若已创建输出目录，请先取回其中的 ZIP 或 frame- 开头的 PNG。不要自动重跑。")
    raise
finally:
    print(REMINDER)
"""


def guide():
    match = re.search(
        r'^NOTEBOOK_VERSION = "([0-9.]+)"$',
        (SKILL / "scripts/verify.py").read_text(encoding="utf8"),
        re.M,
    )
    return GUIDE.replace("{version}", match[1])


def code():
    verify = (
        (SKILL / "scripts/verify.py")
        .read_text(encoding="utf8")
        .split('if __name__ == "__main__":')[0]
    )
    runner = (ROOT / "tools/runner.py").read_text(encoding="utf8")
    sources = {
        "bc_prepare.py": SKILL / "scripts/prepare.py",
        "bc_racer.py": SKILL / "scripts/racer.py",
        "bc_render.py": ROOT / "tools/render.py",
    }
    embedded = "scripts = {}\n"
    for name, path in sources.items():
        source = path.read_text(encoding="utf8")
        if "'''" in source:
            raise ValueError("Use double quotes for script docstrings")
        embedded += f"scripts[{name!r}] = r'''" + source + "'''\n"
    # Keep the MIT notice with the standalone notebook, including offline copies.
    license_lines = (ROOT / "LICENSE").read_text(encoding="utf8").splitlines()
    license_comment = "".join("# " + line + "\n" for line in license_lines)
    return FORM + license_comment + verify + runner + "\n" + embedded + CALL


def notebook():
    return {
        "nbformat": 4,
        "nbformat_minor": 5,
        "metadata": {
            "kernelspec": {"name": "python3", "display_name": "Python 3"},
            "language_info": {"name": "python"},
            "colab": {"provenance": []},
        },
        "cells": [
            {
                "cell_type": "markdown",
                "id": "before-connect",
                "metadata": {},
                "source": guide().splitlines(True),
            },
            {
                "cell_type": "code",
                "id": "preview",
                "metadata": {"cellView": "form"},
                "execution_count": None,
                "outputs": [],
                "source": code().splitlines(True),
            },
        ],
    }


if __name__ == "__main__":
    compile(code(), "preview", "exec")
    for name in NOTICES:
        (SKILL / name).write_bytes((ROOT / name).read_bytes())
    TARGET.write_text(json.dumps(notebook(), ensure_ascii=False, indent=1) + "\n", encoding="utf8")
    print(TARGET.relative_to(ROOT))
