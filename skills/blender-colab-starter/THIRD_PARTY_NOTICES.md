# 第三方内容与运行环境

本项目的原创代码、文档和程序生成的示例采用 [MIT 许可证](LICENSE)。第三方软件、服务、界面和商标各自保留原有权利及许可。本项目由社区独立维护，未获得 Google、Blender Foundation 或其他所列机构的官方背书。

## 示例与界面

- 红梅、积雪、赛车和棋盘格立方体均由本项目的程序生成。示例 PNG、MP4 和 ZIP 展示这些场景的渲染结果。
- 仓库首页的赛车横幅是 AI 生成的概念插画。赛车案例通过 Blender 脚本独立建模，不使用横幅、外部车模或贴图库。双色环仅用于说明 Colab 渲染场景。
- 教程中的 `home.png`、`browse.png`、`menu.png`、`runtime.png`、`go.png`、`result.png` 和 `files.png` 为 Google Colab 界面截图，仅作操作说明。界面、图标和商标归相应权利人所有。
- README 引用 Google 托管的 [Open in Colab 徽章](https://colab.research.google.com/assets/colab-badge.svg)。Google Colab 的使用受 [Colab 服务条款](https://research.google.com/colaboratory/tos_v5.html) 和 [资源使用规则](https://research.google.com/colaboratory/faq.html) 约束。

## 外部软件

本仓库和 Starter 压缩包不附带下列软件的安装包或可执行文件。

- [Blender、Cycles 与 bpy](https://docs.blender.org/manual/en/latest/getting_started/about/license.html) 由 Blender 项目提供。Notebook 运行时按需下载官方 Blender 4.5.9 LTS 并核对摘要。Blender 及其捆绑组件遵循各自的许可，参见 [4.5.9 随附的许可文件](https://github.com/blender/blender/blob/v4.5.9/COPYING)。
- [FFmpeg、ffprobe](https://ffmpeg.org/legal.html) 与 [x264](https://www.videolan.org/developers/x264.html) 用于编码和检查视频。实际使用的组件取决于本机或 Colab 运行时所安装的构建版本。
- [NVIDIA CUDA 和 OptiX](https://developer.nvidia.com/optix) 以及相关驱动由运行环境提供。Colab 的 Python 接口由 [googlecolab/colabtools](https://github.com/googlecolab/colabtools) 提供。
- [Python-Markdown](https://python-markdown.github.io/) 只用于维护者重新生成离线图文指南。

用户自己的工程、贴图和渲染输出不因使用本工具而自动采用本项目的 MIT 许可证。请在上传前确认素材使用权及隐私要求。
