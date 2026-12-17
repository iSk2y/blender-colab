# Blender Colab Starter

![云海上方的 Colab 双色环下，蓝色线框逐渐变成橙色金属赛车](docs/blender-colab.png)

**本地用 Blender 建模，交给 Google Colab 的 NVIDIA GPU 跑 Cycles。** 适合想腾出本机内存、显存和磁盘，或电脑没有独立显卡的人。只用浏览器就能试两个内置场景，无需上传自己的文件。

*横幅是 AI 概念图。赛车本身由 Python 在 Blender 里生成，可以直接渲染。[看实渲效果](#实际效果)*

<!-- colab-launch -->
[![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/iSk2y/blender-colab/blob/v1.1.0/skills/blender-colab-starter/assets/Blender_Colab.ipynb)
<!-- colab-launch -->

按钮固定打开 **v1.1.0** 稳定版。分批渲染的续渲码绑定版本，仓库后续更新不会让进行中的任务失效。**连接 GPU 就可能消耗计算单元，请先核对预算。**

## 快速开始

1. 登录自己的 Google 账号，点上方 **Open in Colab**。
2. 在「运行时 → 更改运行时类型」选一张愿意使用的 NVIDIA GPU，例如 T4。**连接前先按「每小时费率 × 计划分钟 ÷ 60」估算用量**，不要为了查价去连接。
3. 唯一的代码格保留 `demo / 1 / 0`，点一次播放。对照资源面板核对机型和费率，愿意继续再输入 `GO`。
4. 浏览器会下载 `preview.zip`。核对后点「运行时 → 断开连接并删除运行时」，到「管理会话」确认没有活动实例。失败或取消也要释放，只关标签页不算。

想先离线看说明，可在 GitHub 选择 **Code → Download ZIP**，解压后打开 [开始使用.html](skills/blender-colab-starter/开始使用.html)。[图解入门](skills/blender-colab-starter/guide/steps.md) · [自己的工程](skills/blender-colab-starter/guide/project.md) · [高清与续渲](skills/blender-colab-starter/guide/resume.md)

## 实际效果

![Blender 实渲第 1 帧，车尾是蓝色网格，车头是橙色金属漆](skills/blender-colab-starter/guide/racer-720p.png)

*赛车第 1 帧 · Blender 4.5.9 LTS · Cycles · AgX · 1280 × 720 · 16 采样 · [48 帧完整镜头](skills/blender-colab-starter/guide/racer-48.mp4)*

在笔记本里把 `mode` 改成 **`racer`**。车身、轮毂、灯光和天空都由代码生成，不读取任何图片。

| 想看到的画面 | `start` | `frames` | `batch` | `resolution` | `samples` |
| --- | ---: | ---: | ---: | --- | ---: |
| 快速看构图 | 1 | 1 | 12 | 360p | 8 |
| 复现上面的首帧 | 1 | 1 | 12 | 720p | 16 |
| 完整车漆与车头反射 | 48 | 1 | 12 | 720p | 16 |
| **完整 48 帧动画** | 1 | 48 | **12** | 720p | 16 |

完整动画分 4 批完成。每批下载 ZIP 后，把输出的续渲码填进 `resume_code` 再跑下一批，`frames` 始终填 48。首批顺利、预算也够时，可把 `batch` 改成 24，两批完成。

<details>
<summary>另一个内置示例：雪中红梅（默认 <code>demo</code>）</summary>

![RC3 720p 红梅和落雪](skills/blender-colab-starter/guide/plum-720p.png)

红梅是最早的验收场景，最多 120 帧。有 Colab T4 实渲的[单帧](skills/blender-colab-starter/guide/t4.png)和 [12 帧动画](skills/blender-colab-starter/guide/example-12.mp4)，以及本地 [1080p 原图](skills/blender-colab-starter/guide/plum-1080p.png)和[贴图续渲测试视频](skills/blender-colab-starter/guide/texture-25.mp4)。
</details>

## 适合谁

| 情况 | 建议 |
| --- | --- |
| 电脑没有独立显卡，或是低内存的 Mac mini / MacBook Air | 值得试 Colab |
| 渲动画的同时还要用电脑建模、剪辑或开发 | 值得试 Colab，本机只跑一个轻量网页 |
| 已有 Colab 计算单元，想用起来 | 值得试 Colab |
| 想学 Agent 或脚本怎样驱动云端 GPU 渲染 | 可以当实战教程读代码 |
| 本机已有较强的 GPU，只想最快拿到短片 | 本地渲染通常更快，省去连接、安装和下载 |
| 工程超过 64 MiB，或依赖 HDRI、外链、模拟缓存 | 公开版暂不支持，见[用自己的工程](#用自己的工程) |

## 真实测试

**v1.0.0 浏览器验收（2026-12-17）**　从 README 的 Open in Colab 按钮打开，选 T4，赛车 `720p`、16 采样、`frames=48`、`batch=12`。第二批填入第一批输出的续渲码，在同一个运行时接着跑。

| 批次 | 环境准备 | 首帧 | 后续每帧 | 从 GO 到打包完成 |
| --- | ---: | ---: | ---: | ---: |
| 第 1–12 帧，首次安装 Blender | 41.1 秒 | 8.65 秒 | 2.75 秒 | 84 秒 |
| 第 13–24 帧，续渲码接上，复用安装 | 5.2 秒 | 3.70 秒 | 2.67 秒 | 42 秒 |

两批都用 OptiX 渲染、GPU 降噪，12 帧齐全并通过 MP4 逐帧解码检查。从点运行连接到删除运行时共约 9.5 分钟，余额实际减少 0.164 个单元，按 1.32 单元/小时估算约 0.209 个单元。这次用的自动化浏览器没有收到下载文件，本地未做 ZIP 校验，见下方说明。

**RC2 浏览器实测**　红梅在 Chrome 中用新分配的 T4，从 GO 到本地收到 ZIP：1 帧 51.44 秒，12 帧 116.85 秒，均通过 SHA-256 校验。

连接、分配和释放的时间都未计入上面的单批数字。以你账户里显示的费率为准。

<details>
<summary>赛车渲染速度：T4 与 Apple M4 对照</summary>

**原来最慢的一步是云端 CPU 降噪。** 同一台 T4 改用 GPU 降噪并复用场景数据后，赛车每帧从 22.23 秒降到 2.37 秒，耗时减少约 89%。

| 赛车第 2、3 帧均值 | Colab T4 | Apple M4（10 核 GPU） |
| --- | ---: | ---: |
| CPU 降噪，关闭跨帧缓存 | 22.23 秒 | 3.21 秒 |
| CPU 降噪，开启缓存 | 21.45 秒 | 2.78 秒 |
| GPU 降噪，关闭缓存 | 3.64 秒 | 2.48 秒 |
| **GPU 降噪，开启缓存** | **2.37 秒** | **1.93 秒** |

这些数字只算连续渲染中第 2、3 帧的平均耗时，不含首帧初始化、连接、安装和传输。测试用 Blender 4.5.9、Cycles、AgX、720p、16 采样、4 次反弹和高质量 OIDN，每组只跑一次。优化前后 RGB SSIM 约 0.9994。[逐帧数据](skills/blender-colab-starter/guide/racer-benchmark.json)

**L4** 在 2026-12-17 两次申请都在分配阶段收到 HTTP 503，尚无成绩。按历史费率（T4 1.32、L4 2.73 单元/小时）推算，L4 要快到约 1.15 秒/帧，单帧用量才与 T4 持平。
</details>

## 用自己的工程

先读[小工程与贴图](skills/blender-colab-starter/guide/project.md)。在可信副本里用 [prepare.py](skills/blender-colab-starter/scripts/prepare.py) 本地导出 `colab-input-….zip`，笔记本里选 `project`（无图片）或 `textured`（内嵌 PNG/JPEG）。

- 原文件和展开后的渲染副本各不超过 64 MiB。只支持单场景、一台活动相机和普通关键帧。
- 内嵌图片最多 16 张，每张不超过 8 MiB，总计不超过 32 MiB。HDRI、UDIM、外链、模拟缓存、合成器和脚本不支持。
- 选择文件时会立即上传，误选无法撤回。不要上传个人照片、客户文件或来路不明的工程。

**想改赛车再上传**，先用命令把它存成只含赛车的工程，再在 Blender 里改车漆、机位或灯光：

```sh
"<Blender>" -b --factory-startup --python-exit-code 1 -P skills/blender-colab-starter/scripts/racer.py -- my-racer.blend
```

改好保存后照常运行 prepare.py。不想用命令行时，在 Scripting 工作区运行 racer.py，然后要删掉原来的场景和 racer.py 文本，否则导出会报「请保留单个场景」。详见[工程指南](skills/blender-colab-starter/guide/project.md#改赛车再上传)。

## 进阶使用

**分批与续渲**　`frames` 是全段总帧数，`batch` 是本次最多渲几帧，单批上限 360p / 720p / 1080p 分别为 48 / 24 / 12 帧。每次运行只跑一批，下载后把输出的 `BC4-…` 续渲码填进 `resume_code`，其他参数保持不变。

**续渲码绑定版本**　续渲码里写着生成它的 Notebook 版本。用别的版本打开时，笔记本会直接给出原版本的链接。v1.0.0 之前的旧任务请用对应的旧版 Notebook，见[旧版本任务](#旧版本任务)。

**离线查缺口与合片**　把同一任务的原始 ZIP 放进 `takes` 文件夹，不用解压。浏览器重复下载的同名副本会自动跳过。[完整步骤](skills/blender-colab-starter/guide/resume.md)

```sh
python3 -I -B skills/blender-colab-starter/scripts/resume.py takes
python3 -I -B skills/blender-colab-starter/scripts/resume.py takes --output movie.mp4
```

**显存不够**　新任务勾选 `low_vram`，改用 CPU 降噪并关闭跨帧缓存，会明显变慢。续渲时不要改这个选项。

**Agent 辅助**　支持 Agent Skills 的工具可导入 [blender-colab-starter](skills/blender-colab-starter) 文件夹，或让助手读取其中的 `SKILL.md` 做离线预检。它不会替你连接 GPU、上传文件或确认 GO。

> 请按 blender-colab-starter 的 SKILL.md 帮我离线检查这个工程是否适合 Colab。列出阻塞点和预计额度，费率未知就注明。不要连接 GPU 或上传文件。

**Agent 模式（命令行，实验中）**　网页 Notebook 适合人，命令行更适合 Agent。[`scripts/cloud.py`](skills/blender-colab-starter/scripts/cloud.py) 只调用 Google 官方 [google-colab-cli](https://github.com/googlecolab/google-colab-cli) 的公开命令（固定 0.8.1），走完 计划 → 报价 → 你确认 → 开机 → 分批渲染 → 分块下载并校验 SHA-256 → 释放。续渲码和 Notebook 通用。

- 先在终端本人授权一次：`uvx --from google-colab-cli==0.8.1 colab usage`。令牌存在系统钥匙串，脚本不读取。授权页只需勾选 Colab 和邮箱，不必给 Drive 或 Cloud 权限。
- 只支持 macOS 和 Linux，且**计算单元余额必须为正**。Colab FAQ 规定免费用户不得绕开 Notebook 界面，余额为 0 时请用网页版。付费用户用命令行的边界条款没有明说，请自行阅读 [Colab FAQ](https://research.google.com/colaboratory/faq.html)。
- 每份报价只能用一次，30 分钟内有效，任务改动即作废。到时限或预算先到者为准，自动释放。遇到 503 不重试、不换卡。

```sh
S=skills/blender-colab-starter/scripts
python3 $S/cloud.py doctor
python3 $S/cloud.py plan --mode racer --frames 48 --start 1 --resolution 720p --samples 16 --batch 12 --out job
python3 $S/cloud.py quote job --max-minutes 25 --budget 0.6   # 把报价原文给本人确认
python3 $S/cloud.py run job --approved-quote <ref>            # 加 --confirm 则要求本人在终端输入
```

## 常见问题

| 现象 | 先做什么 |
| --- | --- |
| 连接时出现 503 或没有 GPU | 先到「运行时 → 管理会话」看是否已分配，避免连点。503 可能是机型紧张，也可能是临时故障。换卡前重新核对费率和预算 |
| 提示缺少 nvidia-smi、OptiX 或 CUDA | 当前运行时不能做 GPU 渲染。保留已有结果后释放，检查运行时类型 |
| 进度停在 0%，已用时间还在增加 | 首帧包含初始化，写完第一帧才有进度。不要重复点播放 |
| 显存或内存不足 | 先保存已有帧。新任务勾选 `low_vram` 或降低分辨率 |
| 只收到 `partial*.zip` | 先保存。用 resume.py 离线核对缺口，拿到续渲码。再次连接前重新确认预算 |
| 浏览器没弹下载 | 刷新左侧「文件」，到输出显示的 `plum-…` 目录手动下载 ZIP。v1.0.0 验收用的自动化浏览器两种方式都没收到文件，普通 Chrome 在 RC2 正常。仍收不到时先别释放运行时，检查浏览器是否拦截了该站点的下载 |
| 续渲码提示版本不符 | 按提示打开对应版本的 Notebook 继续，不要改参数硬凑 |
| 本地导出失败 | 读弹窗。检查 Blender 版本、场景数量、相机、外部数据和文件大小 |

单个结果包可用 `python3 -I -B skills/blender-colab-starter/scripts/verify.py "preview.zip"` 校验帧号、文件列表、PNG 完整性和 SHA-256。Windows 用 `py -3`。反馈问题时只提供失败阶段、系统版本和脱敏提示，不要附上工程、账号或完整日志。

本工具不购买、提额、自动重连、自动续跑或自动关机。请遵守 [Colab 资源与使用限制](https://research.google.com/colaboratory/faq.html)，不要用并发或换号绕过平台限制。

### 旧版本任务

v1.0.0 之前开始的分批任务，请用开始时的笔记本继续：[首版赛车 Notebook](https://github.com/iSk2y/blender-colab/blob/e41a0d0267e6be4041406e8303b744a2233d3034/skills/blender-colab-starter/assets/Blender_Colab.ipynb) · [GPU 降噪版 Notebook](https://github.com/iSk2y/blender-colab/blob/28c5589cad647e6f6217ec91cfab347a9dffd7d6/skills/blender-colab-starter/assets/Blender_Colab.ipynb) · [加入赛车前的 RC3 Notebook](https://github.com/iSk2y/blender-colab/blob/d211a49c7791bc2dda44aeb52750d3f152e83b83/skills/blender-colab-starter/assets/Blender_Colab.ipynb)

## 许可与来源

原创代码、文档与自制示例采用 [MIT 许可证](LICENSE)。Google Colab 界面截图、徽章及运行所需软件的归属见[第三方内容说明](THIRD_PARTY_NOTICES.md)。

## 维护者

只改源码，然后重新生成无输出、无机型绑定的笔记本并做离线检查。改入门文档时另用 Python-Markdown 3.7 执行 `python3 tools/build_guide.py`。`python3 tools/package_release.py "<new-directory>"` 生成源码包、Starter 工具包、单独的 Notebook 和 SHA-256 清单。

```sh
python3 tools/build_notebook.py
python3 tools/colab_link.py --check
python3 -B -m unittest discover -s tests -v
```

**发布新版本**　改动渲染相关代码后，先把 `scripts/verify.py` 里的 `NOTEBOOK_VERSION` 改成新版本号，运行 `python3 tools/colab_link.py --repo iSk2y/blender-colab --ref v<新版本>` 更新按钮，测试通过后提交并打同名标签。旧标签不要移动，进行中的任务靠它续渲。Fork 后同样改 `HOME` 和按钮里的仓库名。

以下可选测试用本地 Blender CPU 实渲程序生成的场景，输出路径都用全新目录。需要 Blender 4.5.9 LTS、FFmpeg、ffprobe 和 Python 3.10+。

```sh
"<Blender>" -b --factory-startup --disable-autoexec -t 2 --python-exit-code 1 -P tests/blender_smoke.py -- "<new-plum-directory>"
"<Blender>" -b --factory-startup --disable-autoexec -t 2 --python-exit-code 1 -P tests/blender_racer.py -- "<new-racer-directory>"
"<Blender>" -b --factory-startup --disable-autoexec -t 2 --python-exit-code 1 -P tests/blender_hd.py -- "<new-texture-directory>"
python3 -B tests/verify_hd.py "<new-texture-directory>" "<new-check-directory>"
```
