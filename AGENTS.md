# Blender Colab Starter

- 公开示例只用程序生成的场景。拒绝打包用户工程、凭据、历史记录和本机绝对路径。
- 默认离线检查。每次连接前核对机型、时限、预计用量与用户确认。不要代为续用或购买算力。不要运行不明来源的工程。
- 仅限 Agent 模式（`scripts/cloud.py`）：用户明确确认本次报价后，可代为分配一台 GPU。一份报价只分配一次，不重试、不换卡、不续用、不购买。报价原文必须转给用户。代码只用官方 `google-colab-cli` 的公开命令，不读令牌，不申请 Drive 或 GCP 权限。
- 修改 `tools/runner.py` 或 `tools/build_notebook.py` 后同时会重建 `assets/agent_job.py`。
- 编辑 Python 源文件后运行 `python3 tools/build_notebook.py`，再运行 `python3 -B -m unittest discover -s tests -v`。保持 Notebook 无执行记录、无账户信息，无运行时绑定。
- 发布包只包含显式列出的文件。开源许可和对外发布需仓库所有者确认。
