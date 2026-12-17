# Agent 模式方案（草案，未实施）

日期：2026-12-17　状态：P0–P4 已完成，P3 真机 1 帧通过

## 结论

在开源 starter 里加一个命令行入口 `scripts/cloud.py`。底层只调用 Google 官方 `google-colab-cli` 的公开命令，不碰它的私有函数。用户在终端自己完成一次 OAuth 授权，之后 Agent 可以走完 计划 → 报价 → **用户确认** → 分配 → 上传 → 渲染 → 下载校验 → 释放 这一整条链路，不需要再打开网页。网页 Notebook 继续给新手用，两条路径共用同一套协议（BC4 续跑码、`verify.py`、`render.py`）。

Gary 的 `gary-hf-cloud-render` 没有用 Colab。它走的是 GCP（Cloud Run 和 GCE L4），花的是 GCP 赠金，和 Colab 计算单元是两笔钱。它的做法可以作为备选，不进这一期。

## 为什么现在能做

- `google-colab-cli` 由 googlecolab 组织发布，Apache-2.0。它的 README 写明面向“headless automation, and AI agent integrations”，并提供 `new / exec / upload / download / stop / usage / run` 这些命令。
- 私有 skill 里已经验证过整条链路（`colab.py` 有 881 行），但它依赖 `_get_token_from_keyring`、`_issue_request`、`contents._request` 等私有 API，版本一升级就可能坏。开源版改用公开命令，维护面会小很多。
- 网页路径的最大痛点已经实测出来了：ego 里 Colab 的 ZIP 下载事件不会触发，这次白等了 5 分钟。改用 CLI 的 `colab download` 可以直接绕开。

## 条款边界（必须写进 README）

| 来源 | 原文要点 | 对本方案的影响 |
|---|---|---|
| Colab FAQ | 计算单元余额不为正的免费用户，禁止“bypassing the notebook UI”、SSH 等远程控制 | **Agent 模式只对余额为正的用户开放**。启动前用 `colab usage` 检查余额，为 0 直接拒绝运行，并提示改用网页 Notebook |
| Colab FAQ | 余额耗尽的付费用户退回免费层规则 | 每次报价都重新读余额，并按“余额必须大于预算”来判断 |
| Colab FAQ | 优先照顾正在 Notebook 里写代码的用户；空闲会超时 | 设硬性时限，跑完立即 `stop`，不挂机 |
| ToS（2026-08-13） | 不得以 Google 授权以外的方式访问；不得把访问权转给第三方 | 只用官方 CLI 和用户自己的账号；不做代跑服务，不共享令牌 |
| CLI README | 同时提供 `ssh` | 我们**不用 ssh**，只用 `exec / upload / download`，减少和 FAQ 冲突的面 |

还剩一个灰色地带：FAQ 里“bypassing the notebook UI”这条只针对免费层，对付费用户用 `exec` 没有明确说法。README 需要如实写明这一点，不要替 Google 作出解释。

## 用户视角流程

```bash
# 一次性：本人在终端授权（浏览器 OAuth，令牌存系统钥匙串）
uvx --from google-colab-cli==0.8.1 colab usage

# Agent 每次执行
python3 scripts/cloud.py plan  --scene racer --frames 48 --resolution 1080p --samples 64
python3 scripts/cloud.py quote --plan plan.json          # 输出 ref、机型、时限、预算、余额
#   ↓ Agent 把报价原样转给用户，等用户回复确认
python3 scripts/cloud.py run   --plan plan.json --approved-quote <ref>
python3 scripts/cloud.py status | release                # 随时可查、可强制释放
```

## 设计

### 1. 传输层：只走公开命令

- 用 `subprocess` 调用固定版本：`uvx --from google-colab-cli==0.8.1 colab ...`。不 import `colab_cli` 的任何东西。
- 会话名使用 `bc-<quote_ref>`，这样一次报价对应一个运行时，可以追溯，不会和用户手动开的会话撞名。
- 用到的命令：
  - `colab usage`：读余额和每小时消耗
  - `colab new -s NAME --gpu T4`：分配机器
  - `colab upload`：上传 runner、场景脚本和续跑状态
  - `colab exec -s NAME -f job.py`：执行渲染批次
  - `colab download`：拉回 ZIP
  - `colab stop -s NAME`：释放
  - `colab sessions`：对账和兜底清理
- 不用 `colab run`。它跑完自动拆机虽然省事，但单进程跑满全程，中途没法读进度、没法按批次落盘。改为 `new` 之后按批次多次 `exec`，每批产出一个续跑码，断了也能接着跑。

### 2. 授权

- 默认使用 `--auth oauth2`：用户本人在浏览器授权，令牌存在系统钥匙串里。
- 可选 `--auth adc`：仅限 scope 为 `openid / userinfo.email / colaboratory`。README 里的 ADC 命令还带了 `cloud-platform`，我们的文档要明确说这个 scope 不是必需的，避免把 GCP 权限顺手交出去（如果实测 ADC 必须带它才能用，就只保留 oauth2）。
- 令牌不进文件、不进日志、不进聊天。`cloud.py` 不读取、不打印任何令牌，只透传 `--auth` 参数。
- 不申请 Drive 权限，不用 `drivemount`。

### 3. 费用闸门（Agent 不能自己批准自己）

沿用私有 skill 已经验证过的模型：

- `quote` 写出 `quote.json`，内容包括：
  - `ref`（随机 8 位）、`plan_sha256`
  - 机型、`max_minutes`、`budget_units`、当前余额、每小时消耗、预计用量
  - `expires`（30 分钟后失效）
  - `billing: "existing-units-only"`
- `run` 必须带 `--approved-quote <ref>`，并逐项校验：
  - ref 存在、未过期、`plan_sha256` 与当前 plan 一致、余额仍大于预算
  - 任何一项不符就拒绝运行
  - 每个 ref 只能用一次，用过即作废，防止 Agent 复用旧的批准
- 这里有一个现实情况要讲清楚：Agent 在技术上能读到 ref，也能自己把它填进去。所以这道闸门真正起约束作用的是 **SKILL.md 里的硬规则**（必须把报价原文转给用户，等用户明确回复后才能执行）。代码只负责保证“批准的就是报价的那一单”。如果想要更硬的约束，可以加 `--confirm` 交互模式：`run` 时在 TTY 里让用户亲手输入 ref，非 TTY 环境下直接拒绝。这个作为可选项。
- 运行时的约束：
  - 后台计时器到 `max_minutes` 就强制 `stop`
  - 每批结束后读一次 `usage`，累计消耗超过预算就停止
  - 收到 503 或没有可用 GPU 时直接退出，不重试，也不换机型
  - 用 `try/finally` 加信号处理，确保任何退出路径都会执行 `stop`
  - 结束时用 `colab sessions` 对账，确认 `bc-<ref>` 已经不在

### 4. 渲染与结果

- 远端执行复用现有的 `tools/runner.py` 和 `render.py`。需要把 runner 里“交互式单次运行”的部分和“执行一批”的部分拆开，Notebook 和 CLI 都调用同一个函数。
- 每批渲染完：
  - 远端打包 ZIP，`exec` 输出 SHA-256 和续跑码
  - `download` 下载后在本地重新计算哈希并比对
  - 用 `verify.py` 检查帧数、尺寸和 PNG 完整性
- 本地写一份 `result.json`，记录：每批耗时、准备时间、首帧时间、平均帧时间、消耗的计算单元、续跑码链。这正好是公众号测速数据的标准格式。
- 大文件：先实测 `colab download` 的单文件上限和稳定性。如果不行，退回私有 skill 的做法，按 3 MiB 分块并逐块校验哈希，但要通过 `exec` 输出 base64 来实现，仍然不碰私有 API。

### 5. 仓库规则要先改

`AGENTS.md` 目前写着“不要代为分配、续用或购买算力”。按照约束先行的原则，实施前要先改成：

> 仅限 Agent 模式：在用户确认报价后可代为分配一台 GPU，一次报价对应一次分配；不得续用、不得购买、不得重试。

SKILL.md 也要同步加一节 Agent 模式规则。

## 里程碑

| 阶段 | 内容 | 是否花钱 | 估时 |
|---|---|---|---|
| P0 探针 | 确认 0.8.1 各命令的输出格式（有没有 JSON、退出码）、ADC 是否必须带 cloud-platform、`download` 的单文件上限。只跑 `usage` 和 `sessions` | 否 | 0.5 天 |
| P1 离线骨架 | 实现 `cloud.py plan/quote/approve` 校验，传输层用假 `colab` 可执行文件来测。参考私有 `test_transport.py`，覆盖：过期、ref 复用、plan 被篡改、余额不足、503、超时 stop、异常退出 stop | 否 | 1.5 天 |
| P2 runner 拆分 | 把 runner 拆成“单批函数”，重新生成 Notebook，原有测试全部通过 | 否 | 1 天 |
| P3 真机验证 | 360p 红梅 1 帧，T4，最多 10 分钟，预算 0.2 单位，**单独报价，等你确认** | 约 0.1 单位 | 0.5 天 |
| P4 文档 | README 的 Agent 模式章节（含条款表）、SKILL.md 规则、`AGENTS.md` 修订 | 否 | 0.5 天 |

总计约 4 个工作日，真机费用约 0.1 单位（按本次实测 T4 每小时约 1.07 单位、连接 5 分钟左右估算）。

## 风险

- **CLI 版本还是 0.x，接口会变**：固定 0.8.1；P0 写一个 `cloud.py doctor`，检查版本和命令输出格式，不匹配就拒绝运行。
- **条款灰区**：只开放给余额为正的用户、不用 ssh、README 如实引用原文。如果 Google 以后明确禁止，Agent 模式下线即可，网页 Notebook 不受影响。
- **OAuth 门槛**：首次需要本人在浏览器授权一次。这一步本来就应该由人来做，不算缺陷。
- **Windows 不支持**：CLI 本身只支持 Linux 和 macOS，README 要写清楚。
- **Agent 自批**：代码层面只能防误用，防不住恶意。硬约束靠 SKILL 规则，外加可选的 TTY 确认模式。

## 备选：GCP 路线（不在本期）

GCE Spot L4 或 Cloud Run GPU，用 GCP 赠金。权限、计费和 API 都很完整，自动化也没有条款灰区。缺点是用户要开 GCP 项目、绑卡、配配额，对“Mac 带不动 Blender 的普通用户”门槛太高。等 Agent 模式验证过需求之后，可以考虑作为“进阶”出口。

## P0 实测结论（2026-12-17）

- `google-colab-cli` 0.8.1 没有 JSON 输出，`usage` 只给两位小数，`sessions` 是 `[name] endpoint | Hardware…` 文本。cloud.py 用正则解析，`doctor` 先核对版本，不符就拒绝运行。
- `exec` 默认 30 秒没有输出就判失败，但退出码会如实传回（`sys.exit(N)` 返回 N，异常返回 1）。渲染批次传 `--timeout seconds+300`，墙钟由 cloud.py 的计时器兜底。
- `upload` 和 `download` 走 Jupyter contents API，一次请求传整个文件的 base64，没有分块。cloud.py 自己在远端切成 16 MiB 一块，逐块传输，最后在两端核对 SHA-256。
- `new` 超时时服务端可能已经分配成功（CLI 自己的提示也这么说）。cloud.py 在分配失败后对比前后的 `sessions`，释放多出来的孤儿实例。
- 授权：CLI 申请 6 个 scope（含 cloud-platform、drive.file），但支持部分授权。本机现有令牌只有 openid、userinfo.email、colaboratory 这 3 个，`usage` 和 `sessions` 都能用。ADC 模式必须带 cloud-platform（gcloud 自身要求），所以文档只推荐 oauth2。
- 实现中发现并修复了一个竞态：计时器释放实例的同时，主线程可能正在启动下一次 exec。现在 stop 之后不再启动新命令，结束时如果 `sessions` 里还有这台实例就再 stop 一次。

已完成：`tools/runner.py` 拆出 `render_batch` 和 `headless`；`build_notebook.py` 生成 `assets/agent_job.py`；`scripts/cloud.py`；`tests/test_cloud.py`（15 项，用假 `colab` 模拟 503、孤儿实例、预算截止、分块和报价篡改）；全套 73 项测试通过。README、SKILL.md、AGENTS.md 和发布清单都已同步。

## P3 真机结果（2026-12-17，单独报价，用户确认后执行）

- T4，红梅 360p 8 采样 1 帧。分配成功一次，首次安装 Blender 准备 37.9 秒，首帧 4.27 秒（光追 0.10 秒，GPU 降噪 0.12 秒），准备到打包 43 秒。
- 远端 ZIP 257,235 字节，分块下载后本地 SHA-256 与远端一致（c8ee975f…），`verify.py` 通过。
- 连接 1.01 分钟后自动释放，`sessions` 为空，报价已作废。`colab usage` 的余额只有两位小数，跑完当下没有变化；按实时费率 1.32/h 估算约 0.022 单位，余额显示有延迟。之后 `result.json` 同时记录 `units_used` 和 `units_estimated`。
- 修正：`headless()` 的返回值会被 IPython 回显，生成的 job 改为 `_ = headless(...)`。

## 1080p 多批实测（2026-12-17，单独报价，用户确认后执行）

- T4，赛车 1080p 64 采样，第 1–24 帧，2 批各 12 帧，一份报价一次分配跑完两批。
- 第 1 批：安装 Blender 35.5 秒，首帧 16.56 秒，后 11 帧平均 12.43 秒，Blender 进程 155.2 秒；ZIP 29,349,512 字节。
- 第 2 批：复用安装，准备 5.0 秒，首帧 13.61 秒，后 11 帧平均 13.18 秒，Blender 进程 160.7 秒；ZIP 29,241,343 字节。续渲码由 cloud.py 自动接上。
- 两个 ZIP 都超过 16 MiB，各分 2 块下载，本地 SHA-256 一致；切块加下载每批约 24–27 秒（批次墙钟 217.8 / 197.1 秒减去远端用时）。
- `resume.py` 校验 24/24 帧，全段完整。
- 连接 7.05 分钟后自动释放，`sessions` 为空。按实时费率估算 0.156 单位。余额跑完当下只减少 0.04，几分钟后两次真机测试合计减少 0.15 单位，与两次估算之和 0.178 同一量级。余额更新确有延迟，`units_used` 只能作参考。
