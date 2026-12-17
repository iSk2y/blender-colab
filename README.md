# Blender Colab Starter

![云海上方的 Colab 双色环下，蓝色线框逐渐变成橙色金属赛车](docs/blender-colab.png)

*横幅是 AI 概念图。用 Blender 重建的赛车可以自己渲染，先看[实渲首帧](skills/blender-colab-starter/guide/racer-720p.png)或 [2 秒动画](skills/blender-colab-starter/guide/racer-48.mp4)。*

**本地用 Blender 建模，交给 Google Colab 的 GPU 跑 Cycles。** 适合想腾出本机内存、显存和临时磁盘空间的人。只用浏览器就能试红梅和赛车，无需上传自己的文件。

**赛车实测**　优化后，T4 平均 **2.37 秒/帧**，本地 M4 为 **1.93 秒/帧**。L4 两次申请都遇到 503，尚无同场景成绩。[看测试条件](#三帧速度对照) · [怎么选 GPU](#怎么选-gpu)

<!-- colab-launch -->
[![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/iSk2y/blender-colab/blob/main/skills/blender-colab-starter/assets/Blender_Colab.ipynb)
<!-- colab-launch -->

点击上方按钮打开笔记本。**连接 GPU 就可能消耗计算单元，请先核对预算。** 想离线看说明、导出工程或合片，可以在 GitHub 选择 **Code → Download ZIP**，解压后打开 [开始使用.html](skills/blender-colab-starter/开始使用.html)。

[图解入门](skills/blender-colab-starter/guide/steps.md) · [带贴图的工程](skills/blender-colab-starter/guide/project.md) · [高清与断点续渲](skills/blender-colab-starter/guide/resume.md) · [离线工具包说明](skills/blender-colab-starter/README.md)

| 你想试什么 | 怎么做 | 需要准备什么 |
| --- | --- | --- |
| 第一张红梅 | 保留全部默认值 | 桌面浏览器、Google 账号和可用的 Colab NVIDIA GPU |
| 橙色赛车 | 选 `racer`，先试第 1 帧 | 同上。两个示例都无需上传文件 |
| 高清画质 | 选 360p / 720p / 1080p 和 8 / 16 / 32 / 64 / 128 采样 | 先用目标画质试一帧，横竖画幅自动适配 |
| 自己的小场景 | 程序材质选 `project`，内嵌 PNG/JPEG 选 `textured` | 本地 Blender 4.5.9 LTS 和可信、可上云的工程副本 |
| 分段动画 | 每次一批，下载后用续渲码接着做 | 本地 Python 3.10+ 可检查缺口，合片还需 FFmpeg 与 ffprobe |

## 第一次试，只需要浏览器

1. 用自己的 Google 账号登录 [Google Colab](https://colab.research.google.com/)，点本页顶部的 **Open in Colab**。如果按钮打不开，在 [Blender_Colab.ipynb](skills/blender-colab-starter/assets/Blender_Colab.ipynb) 文件页点 **Download raw file**，然后在 Colab 选择「文件 → 上传笔记本」。试红梅无须在本机安装 Skill、Blender、Python、驱动或 Google Cloud SDK。
2. **连接之前核对预算。** 连接 GPU 可能立即消耗计算单元。免费资源、特定卡型与持续时间均无保证。只想用免费资源却无法确认时，请保持断开。先按你看到的每小时单元 × 计划总分钟 ÷ 60 估算，包含准备和下载，设手机计时提醒。没有可信费率就记为未知。**不要为了查价而点击播放或连接**。可以先看上面的离线示例图和检查本地工程。此工具不购买、升级或绑定支付方式。
3. 在「运行时 / 代码执行程序 → 更改运行时类型」选你愿意使用的单张 NVIDIA GPU，例如可用的 T4。使用一个未挂载网盘的全新托管运行时。在唯一的代码格保留 **demo / 1 / 0**，点一次播放。对照资源面板检查实际机型和费率，愿意继续再输入 **GO**。不符合预期就停止并释放。此确认发生在连接之后。
4. 等红梅出现。浏览器应下载 `preview.zip`，打开看 `frame-000.png` 和 `result.json`。如未收到，刷新左侧「文件」，到输出显示的 `plum-…` 目录下载。**取回后及时点「运行时 → 断开连接并删除运行时」并确认没有活动实例。失败或取消也要释放。只删除本次专用运行时。** 关标签页无法确认已释放。

默认示例不会读取你的电脑、要求授权码或挂载 Drive。云端需要 Linux x86_64 和一张 NVIDIA GPU。首次安装或修复需 5 GB 可用空间，复用时需 1 GB。下载 [官方 Blender 4.5.9](https://download.blender.org/release/Blender4.5/) 并核对 [SHA-256](https://download.blender.org/release/Blender4.5/blender-4.5.9.sha256)，如缺共享库会从当前系统软件源补装图形依赖。优先 OptiX，其次 CUDA，找不到 GPU 就停止。设备支持时优先用 GPU 做 OpenImageDenoise 降噪。

## 试渲赛车

![Blender 实渲第 1 帧，车尾是蓝色网格，车头是橙色金属漆](skills/blender-colab-starter/guide/racer-720p.png)

*Blender 4.5.9 LTS · Cycles · AgX · 本地 CPU 实渲 · 1280 × 720 · 16 采样。*

在上方笔记本里选 **`mode = racer`**。车身、轮毂、灯光、双环和天空都由 Python 在 Blender 里生成。横幅只提供设计参考，渲染过程中不读取图片。

| 想看到的画面 | `start` | `frames` | `resolution` | `samples` |
| --- | ---: | ---: | --- | ---: |
| 快速看构图 | 1 | 1 | 360p | 8 |
| 复现上面的首帧 | 1 | 1 | 720p | 16 |
| 线框退到后轮 | 24 | 1 | 720p | 16 |
| 完整车漆与车头反射 | 48 | 1 | 720p | 16 |

**[看完整镜头](skills/blender-colab-starter/guide/racer-48.mp4)** · 48 帧，24 fps，2 秒，无声。镜头绕向车头，蓝色网格沿车身退去。想自己渲完整段，先测一帧并核对预算，再设 `start=1`、`frames=48`、`batch=4`。每批下载 ZIP 并按[续渲指南](skills/blender-colab-starter/guide/resume.md)接上，别把 `frames` 改成剩余帧数。

这段动画的第 1–16 帧来自 Colab T4，第 17–48 帧由本地 Apple Metal 补齐。两端使用同一份场景、720p、16 采样和 4 次光线反弹。云端在限时内回传两段后就释放了实例。已有 GPU 的电脑建议先对照一帧，再决定是否值得上云。

**想改车漆或机位**，在 Blender 4.5.9 的 Scripting 工作区打开[赛车脚本](skills/blender-colab-starter/scripts/racer.py)，运行一次即可新建独立场景。切到相机视图，用时间轴上的三个标记选帧，按 F12 渲染。另存为 `.blend` 即可继续编辑。

## 三帧速度对照

**原来最慢的一步是云端 CPU 降噪。** 同一台 T4 换用 GPU 降噪并复用场景数据后，赛车平均每帧从 22.23 秒降到 2.37 秒，耗时减少约 89%。只开缓存时仍需 21.45 秒。两端都优化后，M4 每帧快约 0.44 秒。

| 赛车第 2、3 帧均值 | Colab T4 | Apple M4（10 核 GPU） |
| --- | ---: | ---: |
| CPU 降噪，关闭跨帧缓存 | 22.23 秒 | 3.21 秒 |
| CPU 降噪，开启缓存 | 21.45 秒 | 2.78 秒 |
| GPU 降噪，关闭缓存 | 3.64 秒 | 2.48 秒 |
| **GPU 降噪，开启缓存** | **2.37 秒** | **1.93 秒** |

T4 的降噪从 18.38 秒降到 0.11 秒。三帧优化前后 RGB SSIM 均约 0.9994，像素仍有细微差异。测试用 Blender 4.5.9、Cycles、AgX、720p、16 采样、4 次反弹和高质量 OIDN。两端使用同一份赛车副本，在各自的 Blender 进程内依次测试五组，每组各跑一次。T4 设 4 个 CPU 线程，M4 设 2 个。帧耗时含写图，排除了每组第一帧、连接、安装和传输。[逐帧数据和无降噪对照](skills/blender-colab-starter/guide/racer-benchmark.json)

## 怎么选 GPU

- **想尽快拿到短片**，这组赛车测试中本地 M4 更快，还省去连接、准备和下载的时间。
- **想腾出电脑继续建模或剪辑**，可以先试 T4。预算允许时用 `mode=racer`、`start=1`、`frames=3`、`batch=3`、`720p`、16 采样，对照本机相同帧。先看首帧和后两帧均值，再比较从开始到取回文件的总时间。
- **考虑 L4**，这组赛车还没有可用的 L4 成绩。2026-12-17 的两次三帧测试都在分配实例时收到 HTTP 503。两次复查均无活动实例，未上传工程、未启动 Blender，也未观察到计算单元变化。可能是资源紧张或服务暂时不可用，具体原因未确认。[查看脱敏记录](skills/blender-colab-starter/guide/racer-benchmark.json)

**L4 多快才划算？** 按下表的历史费率，仅计算连续渲染的单帧用量，L4 与 T4 的持平点约为 **1.15 秒/帧**（`2.373 × 1.32 ÷ 2.73`）。这是估算值。L4 低于 1.93 秒/帧即可在这个镜头上超过 M4 的渲染速度，但仍可能比 T4 多用计算单元。整批用量请按实际费率和完整连接时长计算。

**显存不够时**　新任务勾选 `low_vram`，改用 CPU 降噪并关闭缓存。默认只有内置动画的多帧任务会用跨帧缓存，上传工程保持关闭。降噪设备不支持时也会请求 CPU。续渲时保持同一份笔记本和相同设置。

## 遇到 503 或 GPU 不可用

如果连接时就出现 503，代码还可能没有开始执行。服务暂时不可用和机型紧张都有可能。请先到「运行时 → 管理会话」查看分配状态，避免反复点击。如果出现本次的实例，先下载已生成的结果，释放不用的实例。状态不明时先停止。确认没有重复分配后再考虑以下两种选择。

| 「更改运行时类型」里的备选项 | 单个测试账号的历史费率 | 连续使用 6 分钟的估算 |
| --- | ---: | ---: |
| T4，建议先试红梅 | 1.32 单元/小时 | 0.132 单元 |
| L4，先核对可用性和预算 | 2.73 单元/小时 | 0.273 单元 |

实际可选机型、费率和计费以你的账户为准。6 分钟是示例，不会自动停机。每次换卡、重试前都应重新核对预算。若暂时没有可接受的 GPU，可保存 Notebook 稍后再试。请勿通过并发启动、切换账号等方式绕过[平台资源限制](https://research.google.com/colaboratory/faq.html)。

## 从一帧到一段动画

第一次用 `demo` 试好单帧后，把 `frames` 改成 12，就能得到 12 张 PNG 和一段 0.5 秒的无声 H.264。再跑一批时会复核同一内核中的 Blender 安装，检查通过就跳过重复安装。每批仍要核实预算和确认 GO。不要为了保留缓存延长占用。

要做 25 帧，`frames` 始终填 25，`batch` 填 12。第一次 `resume_code` 留空。逐批保存 ZIP 后把上一次输出的 BC3 续渲码填回去。若首批只渲完 5 帧，下一次将从第 6 帧接上。保持原输入包、Notebook、起点、画质与总帧数一致。不要把每批的 PNG 解压进同一个文件夹。

- 红梅 1–120 帧，赛车 1–48 帧，小工程 1–2400 帧，单次最多 48 / 24 / 12 帧，对应 360p / 720p / 1080p。只会执行本批，支持的渲染时限为 60、180、300 或 600 秒。手动中断或超时会尽量打包已完成的 PNG。**机器突然消失时只能依靠已下载的批次。**
- 每批 ZIP 有独立回执。缺了中间一包时，先离线检查，按提示补缺口。检查和合片都不会连接网盘或 GPU。把同一段原始结果 ZIP 放在 `takes`，在仓库根目录运行以下命令。详见[完整步骤](skills/blender-colab-starter/guide/resume.md)。

```sh
python3 -I -B skills/blender-colab-starter/scripts/resume.py takes
python3 -I -B skills/blender-colab-starter/scripts/resume.py takes --output movie.mp4
```

旧批次请继续用原版本的笔记本。可取回[首版赛车 Notebook](https://github.com/iSk2y/blender-colab/blob/e41a0d0267e6be4041406e8303b744a2233d3034/skills/blender-colab-starter/assets/Blender_Colab.ipynb)或[加入赛车前的 RC3 Notebook](https://github.com/iSk2y/blender-colab/blob/d211a49c7791bc2dda44aeb52750d3f152e83b83/skills/blender-colab-starter/assets/Blender_Colab.ipynb)。

## 用自己的文件

先阅读[小工程与贴图](skills/blender-colab-starter/guide/project.md)。在 Blender 里操作可信副本，用 [prepare.py](skills/blender-colab-starter/scripts/prepare.py) 本地导出到新 ZIP。原文件和未压缩渲染副本各不超过 64 MiB。仅支持单场景、普通关键帧和指定的小型贴图。内嵌 PNG / JPEG 最多 16 张，每张至多 8 MiB，总和至多 32 MiB。HDRI、UDIM、模拟缓存、外部链接和脚本等不受支持。

请确认画面、贴图内容、元数据与授权。云端会重新核对摘要和依赖，但无法撤销误上传。普通包输入 UPLOAD，含贴图包输入 UPLOAD TEXTURES。只选亲自审查过的文件，选择时立即上传。不要上传个人照片、未知来源工程、客户文件或登录凭据。

## 可选的 Agent 辅助

只使用浏览器的人可跳过。要让支持 Agent Skills 的工具帮忙做预检，用其本地技能管理器导入解压后的 [blender-colab-starter](skills/blender-colab-starter) 文件夹。也可以直接让能访问项目文件的助手读取其中的 `SKILL.md`。无需开放 Google 账号权限。可复制下面这句。

> 请按 blender-colab-starter 的 SKILL.md 帮我离线检查这个工程是否适合 Colab。列出阻塞点和预计额度，费率未知就注明。不要连接 GPU 或上传文件。

浏览器版由你自行连接、确认上传和下载，不含云端代开机、后台轮询、批量调度、自动续租或自动断连。遵守 [Colab 资源与使用限制](https://research.google.com/colaboratory/faq.html)。只在交互式笔记本中做短预览，不绕过平台限制或搭建分布式渲染集群。

## 卡住了怎么办

| 现象 | 先做什么 |
| --- | --- |
| 503、没有 GPU 或只有 CPU / TPU | 先检查分配状态。按上面的机型表核价，不要反复连接 |
| 已连接但提示缺少 nvidia-smi、OptiX 或 CUDA | 当前运行时无法完成 GPU 渲染。保留已有结果后释放，核实运行时类型和预算 |
| 进度停在 0%，已用时间还在增加 | 包含首次初始化。看到第一帧写完后才会有帧数进度，不要重复点击播放 |
| 官方下载超时、摘要异常、找不到图形库 | 立即释放，检查网络和发行文件。不要禁用校验 |
| 本地导出失败 | 阅读弹窗。检查版本、相机、外部数据和大小。先用新建的默认立方体定位环境问题 |
| 只有 `partial*.zip` | 保存完整帧。`result.json` 写有原始帧号。先离线核对缺口和续渲码。再次连接前重新确认预算 |
| 浏览器阻止下载或编码失败 | 先在左侧文件栏取回 ZIP 或已生成的 PNG。实例已被回收时无法保证恢复 |
| 未看到脚本提示或 GO 输入框 | 确认打开的是 .ipynb 原文件，使用桌面浏览器并展开当前格输出。不要重复点击运行 |

核对下载时，可使用自带的解压工具和播放器。可选用 Python 3.10+ 执行 `python3 -I -B skills/blender-colab-starter/scripts/verify.py "preview.zip"` 校验帧号、文件列表、PNG 完整性和 SHA-256。Windows 可用 `py -3` 代替 `python3`。本地再对照笔记本显示的整包哈希。已完成的动画在云端打包前用 FFmpeg 完整解码。反馈问题时只提供失败阶段、系统版本和脱敏提示，不要附上工程、账号、日志全文或私密图片。

## 实测范围

赛车的生成脚本已从 Notebook 中提取，在本地 Blender 里验证了第 1、24、48 帧。云端试渲使用同场景的独立工程副本，浏览器中的赛车模式尚未做端到端验收。

![RC3 720p 红梅和落雪](skills/blender-colab-starter/guide/plum-720p.png)

*RC3 · 本地 Cycles CPU 参考帧，720p，8 采样。[1080p 实渲原图](skills/blender-colab-starter/guide/plum-1080p.png) · [贴图与续渲测试视频](skills/blender-colab-starter/guide/texture-25.mp4)*

红梅的 Colab T4 实渲样例有[单帧](skills/blender-colab-starter/guide/t4.png)和 [12 帧动画](skills/blender-colab-starter/guide/example-12.mp4)。

- RC2 曾在 Chrome 中分别用两台 T4 验证单帧和 12 帧的下载。[实测记录与样例](skills/blender-colab-starter/README.md)仅供估时。
- RC3 使用本地 Blender 4.5.9 CPU 实渲红梅、两种内嵌图片、720p 和 1080p，完成断点检查及 25 帧合片。新版云端全流程、不同账号与发布后的入口仍需独立验收。高采样不保证更快，也不会补齐缺失的工程依赖。

## 许可与来源

本项目的原创代码、文档与自制示例采用 [MIT 许可证](LICENSE)。Google Colab 界面截图、徽章及运行所需软件的归属见[第三方内容说明](THIRD_PARTY_NOTICES.md)。

## 维护者

只改源码，运行下列命令重新生成无输出、无机型绑定的笔记本并做离线检查。修改入门文档时另用 Python-Markdown 3.7 执行 `python3 tools/build_guide.py` 更新 HTML。测试不会申请 GPU。可用 `python3 tools/package_release.py "<new-directory>"` 生成源码包、Starter 工具包、单独的 Notebook 和 SHA-256 清单。

```sh
python3 tools/build_notebook.py
python3 tools/colab_link.py --check
python3 -B -m unittest discover -s tests -v
```

GitHub 的按钮采用 [Colab 官方 GitHub 示例](https://github.com/googlecolab/colabtools/blob/main/notebooks/colab-github-demo.ipynb) 的仓库路径。Fork 或改名后，运行 `python3 tools/colab_link.py --repo OWNER/REPO --ref main`，将 OWNER、REPO 和分支替换成实际值。可把分支换成已发布的标签或提交。检查器只核对路径和本地文件，不会创建仓库、推送或连接 Colab。发布前确认仓库名、授权与许可。发布后用无痕窗口核实它能打开正确版本，再决定是否连接 GPU。

以下可选测试由本地 Blender CPU 实渲程序生成的场景，所有输出路径使用不同的全新目录。需要 Blender 4.5.9 LTS、FFmpeg、ffprobe 和 Python 3.10+。最后一步验证两张贴图重新打开、两个高清档、模拟中断和 25 帧合片。

```sh
"<Blender>" -b --factory-startup --disable-autoexec -t 2 --python-exit-code 1 -P tests/blender_smoke.py -- "<new-plum-directory>"
"<Blender>" -b --factory-startup --disable-autoexec -t 2 --python-exit-code 1 -P tests/blender_racer.py -- "<new-racer-directory>"
"<Blender>" -b --factory-startup --disable-autoexec -t 2 --python-exit-code 1 -P tests/blender_hd.py -- "<new-texture-directory>"
python3 -B tests/verify_hd.py "<new-texture-directory>" "<new-check-directory>"
```
