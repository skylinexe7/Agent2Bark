<p align="center">
  <img src="app/icon/AppIcon-1024.png" width="120" alt="Agent2Bark">
</p>

<h1 align="center">Agent2Bark</h1>

<p align="center">
  监控 AI Agent 状态，Bark 推送到 iPhone。
</p>

<p align="center">
  <a href="https://github.com/skylinexe7/Agent2Bark/releases"><img src="https://img.shields.io/github/v/release/skylinexe7/Agent2Bark?style=flat-square&labelColor=333&color=2ea44f" alt="Release"></a>
  <a href="https://github.com/skylinexe7/Agent2Bark/stargazers"><img src="https://img.shields.io/github/stars/skylinexe7/Agent2Bark?style=flat-square&labelColor=333&color=e3b341" alt="Stars"></a>
  <a href="https://github.com/skylinexe7/Agent2Bark/releases"><img src="https://img.shields.io/github/downloads/skylinexe7/Agent2Bark/total?style=flat-square&labelColor=333&color=0969da" alt="Downloads"></a>
  <a href="LICENSE-MIT"><img src="https://img.shields.io/badge/license-MIT%20OR%20Apache--2.0-555?style=flat-square&labelColor=333" alt="License"></a>
  <a href="#-快速开始"><img src="https://img.shields.io/badge/platform-macOS%20%7C%20Intel%20x86__64-555?style=flat-square&logo=apple&logoColor=white&labelColor=333" alt="Platform"></a>
</p>

<p align="center">
  <img src="assets/banner-agent2bark-line.png" width="800" alt="Agent2Bark">
</p>

<p align="center">
  宣传图：<a href="assets/banner-agent2bark-line.png">线稿版</a> / <a href="assets/banner-agent2bark.png">当前图标版</a>（1280×184 / 640×92）
</p>

## ✨ 特性

- 支持 **Codex / Trae CN / DSH NEXT / WorkBuddy** 四个 Agent。
- 以 **kqueue** 事件驱动，空闲 CPU 接近 0，内存约 16 MB。
- 覆盖 **等待授权 / 任务报错 / 任务完成** 三类通知。
- 内置等待去重、报错风暴合并、冷却与重启不重推。
- 提供原生菜单栏 App，可视化配置 Bark、发送测试消息和查看历史。
- 保持只读监听，配置权限 600，摘要自动脱敏。

## 🚀 快速开始

从 [Releases](https://github.com/skylinexe7/Agent2Bark/releases) 下载 `Agent2Bark-1.0.0.zip`，解压后打开 `Agent2Bark.app`（ad-hoc 签名未公证，首次打开可能需要在系统设置里允许）。

点击菜单栏 A 图标，填入 Bark key，点击「保存并启动」。

## 📖 使用方法

1. 启动 App，点击菜单栏 A 图标。
2. 填写 Bark 服务地址和 Device key，勾选要监控的 Agent。
3. 点击「保存并启动」，再用「发送测试消息」验证 iPhone 能收到。

## 1. 安装与运行

### 环境要求

- macOS（已在 macOS 15.8.4 / Intel x86_64 验证）
- Python 3（使用系统 `/usr/bin/python3`，本机为 3.9.6）
- 可选：`zstd` 命令行（DSH 的会话日志是 zstd 压缩；本机已有 `/opt/local/bin/zstd`）

### 图形界面 App（推荐）

项目包含一个原生 SwiftUI App，适合不想用命令行的日常使用：

- 预构建 App：从 [Releases](https://github.com/skylinexe7/Agent2Bark/releases) 下载 `Agent2Bark-1.0.0.zip`
- 重新构建：`app/build_app.sh`
- 打开解压出的 `Agent2Bark.app`，启动后在菜单栏右上角出现 A 图标（不显示 Dock 图标）

App 里可以直接填写 **Bark 服务地址** 和 **Device key**，勾选 Codex / Trae / DSH / WorkBuddy 以及「等待授权 / 任务报错 / 任务完成」，设置免打扰，然后：

- **保存并启动监控**：保存配置（权限 600）并安装/重启 LaunchAgent；
- **发送测试消息**：可自定义测试消息内容，发送后自动记录到发送历史；
- **消息发送历史**：显示最近 10 条真实推送/测试记录（时间、标题、正文、成功状态）；
- **暂停推送 / 恢复推送**：开会/睡觉时静默；
- **停止监控（保留配置）**：停止 LaunchAgent，保留配置；
- **打开日志 / 打开配置目录**：方便排查。

它是一个**菜单栏 App**：App 图标使用白底黑色简单线条机器人 + 右下角短信气泡；菜单栏图标保留 A + 短信气泡的单色模板，会跟随系统深浅色自动着色。菜单栏 PDF 页面本身为 18×18pt，图形占页面的 88%；如果页面是 44pt，菜单栏会按图片原始尺寸渲染并裁切，导致 SwiftUI 的 frame 看起来无效。菜单栏图标为矢量 PDF，A 使用 Helvetica Neue Bold 粗体。点击菜单栏的 A 图标会打开紧凑控制面板，面板内分为「概览 / 设置 / 历史」三个标签页；点击底部「退出」右侧的「完整窗口」可打开完整的双栏仪表盘。菜单栏面板和完整窗口共享同一套配置与运行状态。

界面采用深色卡片式布局：顶部状态栏、配置区、运行状态/消息历史/测试消息/快捷操作区。

菜单栏面板和完整窗口底部都固定显示 Builder 信息：圆形头像 + `Builder: Skyline`，以及带 X / GitHub logo 的蓝色可点击链接。

App 复用同一套 Python 监控程序和 `~/.config/agent-bark-alert/config.json`。它是 ad-hoc 签名，适合本机使用；如需对外分发，请自行使用 Developer ID 签名并公证。

> 如果旧配置把 device key 拼在服务地址里（例如 `https://api.day.app/<device-key>`），App 打开时会自动把 key 拆分到 Device key 输入框并显示橙色提示；点击一次「保存并启动监控」即可让后台服务也使用修正后的配置。

### 一键安装

```bash
cd /path/to/Agent2Bark
scripts/install.sh
```

脚本会：

1. 首次运行时引导输入 Bark 服务地址和 device key（key 输入不回显），并立即发一条测试推送；
2. 把配置写入 `~/.config/agent-bark-alert/config.json`，权限设为 600；
3. 把程序复制到 `~/Library/Application Support/agent-bark-alert`（避免 LaunchAgent 因 macOS TCC 无法读取桌面目录）；
4. 写入 `~/Library/LaunchAgents/com.agentbark.alert.plist` 并 `launchctl bootstrap`，`RunAtLoad` + `KeepAlive`。

非交互初始化（例如已有 key 在环境变量里）：

```bash
AGENT_BARK_KEY='你的 key' AGENT_BARK_SERVER='https://api.day.app' scripts/install.sh
```

### 手动步骤

```bash
bin/agent-bark-alert init            # 交互式配置并发送测试推送
bin/agent-bark-alert validate        # 校验配置
bin/agent-bark-alert test-push       # 再发一条测试推送
bin/agent-bark-alert status          # 查看暂停/等待/冷却/统计状态
scripts/install.sh                   # 安装并启动 LaunchAgent
```

### 暂停与恢复

```bash
bin/agent-bark-alert pause           # 开会/睡觉时静默，仍记录游标和状态
bin/agent-bark-alert resume
```

暂停状态保存在 `~/.local/state/agent-bark-alert/paused`，守护进程每秒检查一次；暂停期间不推送，但继续读取日志、更新游标和等待状态，恢复后不会补推暂停期间的历史事件。

### 卸载

```bash
scripts/uninstall.sh
```

卸载会停止并移除 LaunchAgent、删除已安装的程序目录；配置文件默认保留，交互式会询问是否保留，非交互可用 `--keep-config` / `--purge-config` 明确指定。`--purge-config` 会同时删除配置、状态目录和日志。


## 2. 它是怎么工作的

```text
~/.codex/sessions/**.jsonl(.zst)        ┐
~/Library/Logs/com.openai.codex/**.log  │
~/Library/Application Support/Trae CN/logs/**/renderer.log  ├─> kqueue 事件驱动
~/.dsh/sessions/*/*/session.v4.jsonl.zstd                    │
                                         ┘        │
                                                  ▼
                         各 Agent Adapter（只读、按游标增量读取）
                                                  │
                                                  ▼
             Engine：状态机 / 冷却 / 报错风暴合并 / 免打扰 / 暂停
                                                  │
                                                  ▼
                    BarkClient（HTTPS POST /push，指数退避重试）
```

### 选型理由

- **Python 3 + 标准库**：系统自带、Intel 原生、无编译型依赖；`select.kqueue` 可直接做事件监听，避免引入 watchdog 等第三方包。
- **kqueue 事件驱动**：监听文件 `NOTE_WRITE/NOTE_EXTEND` 和目录变化；另有 30 秒安全扫描兜底。若 kqueue 不可用，回退为 2 秒轮询（满足任务书 ≥2 秒的要求）。
- **不用 SQLite 作为主通道**：Codex 的 `logs_2.sqlite` 里 `thread/status/changed` 不记录 `waitingOnApproval` 详情；Trae 的 ai-agent 日志是私有二进制格式；DSH 的会话 JSONL 最完整。详见 [docs/research.md](docs/research.md)。

### 资源占用（实测）

在 Intel Mac、Python 3.9.6 下，空闲运行 20 秒后：

- 常驻内存 RSS：**16,064 KB（约 15.7 MB）**，低于 50 MB 要求；
- CPU：**0.0%**（`ps -o pcpu` 采样）。


## 3. 四个 Agent 的检测方式与依据

调研过程、原始路径和样本见 [docs/research.md](docs/research.md)。以下是结论摘要。

### Codex（ChatGPT 桌面端内置）

**主通道：会话 rollout**

- 路径：`~/.codex/sessions/YYYY/MM/DD/rollout-*.jsonl`（也兼容旧 `.jsonl.zst` 与 `~/.codex/archived_sessions`）。
- 任务报错：`event_msg` → `payload.type == "task_complete"` 且 `payload.error` 非空；摘要取 `payload.error.message`。
- 等待授权：rollout 中 `event_msg` 的 `exec_approval_request` / `apply_patch_approval_request` / `request_permissions`；摘要取 `command` / `reason` / `grant_root` / `permissions`。
- 任务完成（默认关）：`task_complete` 且无 `error`。
- 解除等待：同一会话出现 `exec_command_begin` / `patch_apply_begin` / `task_complete` / `turn_aborted`，或桌面端日志出现审批响应。

**辅助通道：桌面端日志**

- 路径：`~/Library/Logs/com.openai.codex/YYYY/MM/DD/codex-desktop-*.log`。
- 用来识别审批已响应：`Sending server response id=... method=item/commandExecution/requestApproval ...`，从而清除等待状态，允许下一次授权重新推送。

**实测样本（真实）**

```json
{"type":"event_msg","payload":{"type":"task_complete","error":{"message":"unexpected status 404 Not Found: Model ..."}}}
```

**限制说明**

- 本机现有会话的 `approval_policy` 多为 `never`，调研期间没有在现场触发到真实审批事件，因此“等待授权”规则依据的是 Codex rollout 的 EventMsg 结构（可从本机 CodexCLI 二进制字符串确认），没有真实审批样本；任务书要求先调研再写死，这一点已在 `docs/research.md` 中如实记录。
- Codex 官方 hooks 也支持 `PermissionRequest`，但安装 hook 需要改 `~/.codex/hooks.json`，与“只读监听”约束冲突，所以默认不使用；如需更实时的授权检测，可自行加一个 Codex hook 将事件写到本机文件，再用 `custom_rules` 接入。

### Trae CN

**通道：渲染进程日志**

- 路径：`~/Library/Application Support/Trae CN/logs/<时间戳>/window<N>/renderer.log`。
- 等待确认：`[trae-chat-core] [MessageInput][input-bar-state] ... "hasAnyConfirmModal":true`；`false` 时解除。该字段来自 Trae 打包的 `@byted-icube/solo-lite` 代码，含义是“存在阻断输入的确认弹窗”。
- 任务报错：`[ai-chat] ... event: cn_session_usage_tail ; params: {"action":"request_fail", ... "reason":"empty_result" ...}`；`empty_result` 文案为「任务没有返回结果，已停止」。
- 任务完成：未找到可靠的完成任务事件，默认关闭；可用 `custom_rules` 追加。

**实测样本（真实）**

```text
2026-12-19T14:44:38.136+08:00 [info] [trae-chat-core] [MessageInput][input-bar-state] {"sessionId":"...","appType":"lite","showInputBar":false,"hasAnyConfirmModal":false}
2026-12-17T22:23:04.820+08:00 [info] [ai-chat][ai-chat][☕] event:  cn_session_usage_tail ; params:  {"action":"request_fail","reason":"empty_result","source":"hover"}
```

**限制说明**

- 本机日志里只观察到 `hasAnyConfirmModal:false`；`true` 的判定来自 Trae 前端代码路径，未在现场触发。`request_fail` 是真实样本。
- `main.log` 里大量 `Request failed`（403 等）与任务执行无关，已排除；`StarlingRefresh`、`Repo list load failed`、`BusinessError ... ignored`、`settings_custom_model_connect` 失败也都已排除，避免刷屏。

### DSH NEXT

**通道：会话事件日志（zstd）**

- 路径：`~/.dsh/sessions/<workspace>/session-<id>/session.v4.jsonl.zstd`。
- 等待授权：`approval/asked`，取 `data.id`、`data.toolName`、`data.reason`；`approval/decided` 按 `data.id` 解除；`turn/end` 清除该会话的等待状态。
- 任务报错：`turn/end` 的 `data.reason.kind == "error"`，摘要取 `data.reason.error.message`。
- 任务完成（默认关）：`turn/end` 的 `reason.kind == "completed"`。

**实测样本（本机解压后）**

```json
{"type":"turn/end","seq":29,"time":1797677189469,"data":{"turn":1,"reason":{"kind":"completed"}}}
{"type":"approval/asked","seq":30,"data":{"id":"approval-1","toolName":"bash","reason":"执行 npm install"}}
```

**限制说明**

- 需要 `zstd` 命令；找不到时 DSH 适配器会记录一次警告并跳过压缩会话，不影响 Codex/Trae。可用 `zstd_path` 指定路径。
- 当前会话没有审批事件，但事件结构从安装包内的 `approval/asked`、`approval/decided` 代码和会话格式确认；`turn/end` 的 `completed` 有真实样本。

### WorkBuddy（腾讯 CodeBuddy）

**通道：项目会话 JSONL**

- 路径：`~/.workbuddy/projects/<cwd-slug>/<session>.jsonl`，同时兼容 `~/.workbuddy-ai/projects/...`；忽略 `subagents/` 子代理会话，避免内部子任务刷屏。
- 任务完成：`type == "acp-terminal-state"` 且 `stopReason == "end_turn"`。
- 任务报错：
  - `type == "acp-terminal-state"` 且 `stopReason == "error"`（当前 WorkBuddy 5.11.3 的会话终态记录）；
  - 或 assistant `message` 带有 `providerData.error.message`（本机旧会话真实样本：模型 404）。
- 等待授权：WorkBuddy 当前不会把权限请求写进只读 transcript；适配器保留了 `permission_request` / `acp-permission-request` 这类记录的兼容解析，但**默认关闭**。要可靠收到等待授权，需要安装 WorkBuddy 官方的 `PermissionRequest` hook，这会修改 `~/.workbuddy/settings.json`，与只读约束冲突，因此默认不安装。
- 已处理的记录类型：`session-meta`、`file-history-snapshot`、`reasoning`、`function_call`、`function_call_result`、`ai-title`、`summary`、`topic`、`turn-metrics` 等；未知记录会忽略。

**实测样本（本机旧会话，真实）**

```json
{"type":"message","role":"assistant","status":"incomplete","providerData":{"error":{"message":"404 Model \"gpt-6sol\" is not supported ..."}}}
```

**限制说明**

- `acp-terminal-state` 的 `end_turn` / `error` 结构来自 WorkBuddy 5.11.3/5.12 会话格式和公开的 WorkBuddy transcript 解析实现；本机旧会话因模型 404 结束时只留下 incomplete assistant message，没有成功结束样本。真实成功结束时会以 `acp-terminal-state` 为准。
- 等待授权默认关闭；如果后续 WorkBuddy 版本写入明确的权限请求记录，可在 App 中打开 WorkBuddy 的「等待授权」开关。

### 可选的系统通知兜底

macOS 通知数据库 `~/Library/Group Containers/group.com.apple.usernoted/db2/db` 需要“完全磁盘访问权限”，本机测试进程被系统拒绝（`Operation not permitted`）。本版本**未启用**，按任务书列为可选方案。授权步骤：

1. 打开「系统设置」→「隐私与安全性」→「完全磁盘访问权限」；
2. 点击「+」，加入 `/usr/bin/python3` 或运行守护进程的终端/程序；
3. 重新启动守护进程。


## 4. 配置说明

配置文件默认路径：`~/.config/agent-bark-alert/config.json`，权限应为 `600`。模板见 [config/config.example.json](config/config.example.json)。

### 关键字段

| 字段 | 默认值 | 说明 |
|---|---|---|
| `bark.server` | `https://api.day.app` | 只允许 HTTPS；本机 mock 需显式设置 `allow_insecure_localhost=true` 并使用 `http://127.0.0.1:端口` |
| `bark.proxy` | 空 | 可选 HTTP 代理，例如 `http://127.0.0.1:7890`；本机网络无法直连 Bark 时使用，仅影响本程序 |
| `bark.device_key` | 空 | **只存本地配置文件**；init 时写入，权限 600 |
| `bark.group` | `agent-alert` | Bark 分组 |
| `bark.sound` | 空 | 可选提示音 |
| `bark.waiting_time_sensitive` | `true` | 等待授权时传 `level=timeSensitive` |
| `bark.max_retries` | `3` | 失败重试次数（指数退避；总尝试次数为 1+重试） |
| `agents.<name>.enabled` | `true` | 是否监控该 Agent |
| `agents.<name>.events` | 见模板 | `error` / `waiting` / `done` 三类独立开关；`done` 默认关 |
| `agents.<name>.paths` | 见模板 | 日志/会话目录，可按实际安装位置覆盖 |
| `agents.<name>.recent_days` | 7/7/14 | 只扫描最近 N 天修改过的日志 |
| `rules.<agent>.<event>` | 见模板 | 正则数组，可增删；`error` / `waiting` / `waiting_clear` / `done` |
| `agents.<name>.custom_rules` | `[]` | 追加自定义规则，不改内置规则 |
| `dedup.cooldown_seconds` | `300` | 同一 Agent 同一状态的冷却窗口 |
| `dedup.storm_window_seconds` | `300` | 报错风暴统计窗口；正文「N 分钟内已报错 M 次」 |
| `dedup.error_debounce_seconds` | `3` | 报错去抖，用于合并同一瞬间的连续报错 |
| `quiet_hours` | 关闭 | `enabled/start/end/mode`；`mode` 为 `silent` 或 `waiting_only` |
| `poll_interval_seconds` | `2.0` | 轮询回退间隔，校验强制 ≥2 秒 |
| `safety_poll_seconds` | `30` | kqueue 模式下的安全扫描间隔 |
| `state_dir` | `~/.local/state/agent-bark-alert` | 游标、等待状态、推送记录 |
| `log_file` | `~/Library/Logs/agent-bark-alert/agent-bark-alert.log` | 程序日志，自动轮转（1 MB × 3） |
| `record_pushes` | `true` | 是否在 state_dir 写 `push-records.jsonl`（不含 key） |
| `zstd_path` | 空 | 自定义 zstd 路径；空则自动查找 |

### 自定义规则示例

在 `agents.trae.custom_rules` 里追加一个“任务完成”规则：

```json
{
  "name": "trae-done",
  "event": "done",
  "regex": "你的 Trae 完成任务日志特征",
  "summary": "任务已完成"
}
```

在 `agents.dsh.custom_rules` 里把“进程中断”也当报错：

```json
{
  "name": "dsh-interrupted",
  "event": "error",
  "regex": "\"type\"\\s*:\\s*\"turn/end\".*\"kind\"\\s*:\\s*\"interrupted\"",
  "summary": "任务被中断"
}
```

`event` 支持 `error` / `waiting` / `waiting_clear` / `done`。`waiting_clear` 用于解除等待状态，不推送。内置规则也可以直接在 `rules.<agent>.*` 数组里删除或修改。

### 免打扰时段

```json
"quiet_hours": {
  "enabled": true,
  "start": "23:30",
  "end": "07:00",
  "mode": "waiting_only"
}
```

- `silent`：全静默；
- `waiting_only`：只推「等待授权」，不推报错/完成；
- 支持跨午夜；`start == end` 视为关闭。


## 5. 去重、冷却、报错风暴、重启不重推

- **等待授权**：每个 Agent 维护 `active` 和待处理审批 id 集合。同一状态存在时不重复推送；收到 `approval/decided`、`hasAnyConfirmModal:false`、Codex 审批响应、`turn/end` 等清除事件后解除；状态解除后再次出现才重新推送。
- **报错**：错误事件先进入 `error_debounce_seconds` 去抖，合并同一瞬间的连续报错；推送后进入 `cooldown_seconds` 冷却。冷却期内不推但继续计数；下一次允许推送时正文带「5 分钟内已报错 N 次」。
- **任务完成**：默认关闭；开启后同样有去抖和冷却。
- **重启**：每个日志文件持久化偏移量（文本）或已处理行数（zstd）到 `state.json`。启动时只对没有游标的既存历史文件建立基线，不重推历史；已处理过的文件从上次位置继续。
- **日志轮转/截断**：文本文件 inode 变化或长度变短时重置游标；zstd 文件行数变少时重置。


## 6. 安全与隐私

- 只在本机匹配日志；**不收集、不上传任何其他数据**。
- 只向配置的 Bark 服务发 HTTPS 请求；HTTP 仅允许显式开启的 localhost mock。
- 推送正文只含一句话摘要，截断 ≤100 字，并过滤疑似 key/token/`Bearer`/`sk-` 等字符串；不发送完整日志或代码片段。
- device key 只存 `~/.config/agent-bark-alert/config.json`，权限 600；代码、日志、推送记录中都不写 key。
- 日志/状态目录权限 700；推送记录 `push-records.jsonl` 不含 key。
- 配置损坏时程序给出明确提示并以非零码退出，不会“裸奔”。


## 7. 权限说明

本版本的日志监听**不需要**完全磁盘访问权限、辅助功能权限或通知中心权限：

- Codex：`~/.codex/` 与 `~/Library/Logs/com.openai.codex/` 当前用户可读；
- Trae：`~/Library/Application Support/Trae CN/logs/` 当前用户可读；
- DSH：`~/.dsh/sessions/` 当前用户可读。

**注意 TCC**：项目在 `~/Desktop` 时，LaunchAgent 进程直接运行会因 macOS 桌面目录保护而报 `Operation not permitted`。安装脚本因此把程序复制到 `~/Library/Application Support/agent-bark-alert` 再启动；请不要把 plist 的 `ProgramArguments` 改回桌面路径，否则需要给 Python/终端授予“完全磁盘访问权限”。


## 8. 测试与验证

### 自动化测试

```bash
cd /path/to/Agent2Bark
PYTHONPATH=. /usr/bin/python3 -m unittest discover -s tests -v
```

共 27 个测试，覆盖：配置校验、Bark 请求/重试/非重试 4xx、四个适配器、等待去重与解除、报错风暴合并、冷却、免打扰、暂停/恢复、重启不重推、摘要脱敏、端到端监听、日志目录缺失静默等待。当前结果：**全部通过**。

### 生成测试记录

```bash
PYTHONPATH=.:tests /usr/bin/python3 tests/generate_test_records.py
```

输出目录：[tests/records/](tests/records/)，包含：

- [test-report.md](tests/records/test-report.md)：推送记录表、验证结论、复现命令；
- [push-records.jsonl](tests/records/push-records.jsonl)：程序写入的推送记录（无 key）；
- [mock-bark-requests.json](tests/records/mock-bark-requests.json)：mock Bark 收到的请求（已去掉 device_key）；
- [sample-logs/](tests/records/sample-logs/)：测试用日志样本；
- [verification-notes.md](tests/records/verification-notes.md)：空闲资源占用与 LaunchAgent 安装/自启/KeepAlive/卸载验证记录。

### 实测结果摘要

- Codex / Trae / DSH 样本各触发一次「等待授权」和一次「任务报错」；WorkBuddy 由适配器测试覆盖，推送标题/正文/`group`/`level` 符合要求；
- 等待授权推送 `level=timeSensitive`，正文 ≤100 字；
- Trae 连续 3 次 `empty_result` 合并为一条，正文「5 分钟内已报错 3 次：任务没有返回结果，已停止」；
- 同一等待状态重复日志不重复推；冷却期内重复报错不推；
- 停止/重启守护进程后不重推历史；`hasAnyConfirmModal:false` 后再 `true` 产生新推送；
- LaunchAgent 实测：安装后 `launchctl print` 状态 running；等待事件在 10 秒内产生推送；`kill -9` 后 launchd 自动拉起新 PID，请求数不变（不重推）；卸载后 plist、程序目录、配置/状态/日志按选项清理。

### 真实手机验证（需要你的 key）

以上端到端测试使用本地 mock Bark 服务验证请求格式与状态逻辑。真实 iPhone 投递请填入你自己的 Bark key 后做最后一步：

```bash
bin/agent-bark-alert init          # 输入真实 Bark key，会立即发测试推送
bin/agent-bark-alert test-push
scripts/install.sh
```

也可以直接打开从 Releases 下载的菜单栏 App，点击菜单栏 A 图标，在面板或完整窗口里填写 Bark key，点击「发送测试消息」。

然后在对应 Agent 里触发一次需要确认的操作或一次任务报错，手机应在 10 秒内收到 `[Agent] 等待授权` / `[Agent] 任务报错`。


## 9. 常见问题

**Q：启动后没有推送？**
1. `bin/agent-bark-alert validate` 检查配置；
2. `bin/agent-bark-alert test-push` 检查 Bark 连通性；
3. 查看 `~/Library/Logs/agent-bark-alert/agent-bark-alert.log`；
4. 确认对应 Agent 的日志目录存在且当前用户可读；
5. 确认 `events.waiting` / `events.error` 为 true，且不在暂停/免打扰状态。

**Q：测试推送提示 `Connection refused` / 无法连接 `api.day.app`？**
本机可能使用了 Clash 等代理工具的 TUN/fake-IP 模式，域名被解析成 `198.18.x.x`，但该路径不可达。可在 App 的「HTTP 代理」里填本机代理地址（例如 `http://127.0.0.1:7890`），或在代理工具里把 `api.day.app` 设为直连/可用节点。程序只会在配置了 `bark.proxy` 时使用该代理。

**Q：DSH 没有反应？**
确认 `zstd` 可用：`which zstd`。本机在 `/opt/local/bin/zstd`。如不在 PATH，配置 `zstd_path`。DSH 的会话是 zstd 压缩的 `session.v4.jsonl.zstd`。

**Q：Codex 等待授权没有触发？**
本机多数会话的审批策略是 `never`。需要在 Codex 里把审批策略设为会询问用户（如 on-request/untrusted），让审批真正出现。日志规则会读取 rollout 中的 `exec_approval_request` / `apply_patch_approval_request` / `request_permissions`；桌面端日志仅作为解除状态的辅助。

**Q：Trae 的 `hasAnyConfirmModal` 一直 false？**
该字段只有在确认弹窗出现时才为 true；当前测试环境未现场触发过 true，规则来自 Trae 前端代码。可在 Trae 里触发一次需要确认的操作后查看 `renderer.log` 验证。

**Q：安装 LaunchAgent 失败？**
需要在图形登录会话中执行 `launchctl bootstrap gui/$(id -u)`。如果通过 SSH 登录，请先在 Mac 本机登录桌面会话。查看 `~/Library/Logs/agent-bark-alert/agent-bark-alert.log` 和 `launchctl print gui/$(id -u)/com.agentbark.alert`。

**Q：可以不改配置直接试运行吗？**
```bash
bin/agent-bark-alert run --config config/config.example.json --verbose
```
但示例配置没有 device key，需要先复制一份并填入 key；否则 `run` 会明确报错退出。

**Q：如何重置游标/重新开始？**
停止程序后删除 `~/.local/state/agent-bark-alert/state.json`，再启动。注意这会重新建立基线，不会补推历史。

**Q：如何看最近推送？**
```bash
tail -n 20 ~/.local/state/agent-bark-alert/push-records.jsonl
bin/agent-bark-alert status
```

**Q：会修改 Codex/Trae/DSH 的配置吗？**
不会。程序只读日志和会话文件；安装脚本只写自己的配置文件、LaunchAgent、程序目录。


## 10. 文件结构

```text
Agent2Bark/
├── README.md
├── LICENSE-MIT / LICENSE-APACHE        # MIT OR Apache-2.0 双协议
├── app/Agent2BarkApp.swift              # 原生 SwiftUI App 源码
├── app/make_icon.py                     # 生成白底圆角 + 黑色机器人线条 + 短信图标
├── app/make_banner.py                   # 生成 Agent2Bark 宣传图
├── assets/                              # 宣传图 PNG
├── app/make_brand_assets.py             # 生成蓝色 X/GitHub logo 与圆形头像
├── app/icon/AppIcon.icns                # App 图标
├── app/icon/MenuBarIcon.png             # 菜单栏图标（PNG 回退）
├── app/icon/MenuBarIcon.pdf             # 菜单栏矢量图标
├── app/make_menubar_pdf.swift           # 生成矢量菜单栏图标 PDF
├── app/assets/                          # 头像、X/GitHub 链接图标
├── app/build_app.sh                     # 构建 dist/Agent2Bark.app
├── bin/agent-bark-alert                 # 命令行入口
├── agent_bark_alert/
│   ├── cli.py / runner.py / engine.py
│   ├── config.py / bark.py / state.py / watcher.py / util.py
│   └── adapters/{base,codex,trae,dsh,workbuddy}.py
├── config/config.example.json           # 配置模板（不含 key）
├── scripts/install.sh / uninstall.sh
├── docs/research.md                     # 调研过程与依据
└── tests/
    ├── test_*.py
    ├── support.py / mock_bark_server.py
    ├── generate_test_records.py
    └── records/                         # 测试记录与样本
```


## 11. 已知限制与后续可选增强

- **真实手机投递**：交付的记录使用本地 mock；真实设备请用你的 Bark key 在 App 或 CLI 中发送一次测试推送确认。
- **Codex/Trae 的等待授权现场样本缺失**：本机没有触发到真实审批/确认弹窗；规则来自官方/前端代码路径与已有日志格式。上线后建议先观察 `push-records.jsonl`，如误报/漏报再调整 `rules`。
- **Trae 任务完成**：未找到可靠事件，默认关闭。
- **DSH 需要 zstd**：未安装 `zstd` 时 DSH 压缩会话无法读取。
- **WorkBuddy 等待授权**：只读 transcript 不记录权限请求，默认关闭；可靠检测需要 WorkBuddy 的 PermissionRequest hook（会修改 `~/.workbuddy/settings.json`）。
- **菜单栏 App 登录项**：App 本身未自动加入登录项；监控守护进程由 LaunchAgent 自启，菜单栏 App 需手动打开或自行加入登录项。
- **系统通知中心兜底**：未启用，需要“完全磁盘访问权限”；README 已给出授权步骤。
- **Codex hooks**：官方 `PermissionRequest` hook 需要修改 `~/.codex/hooks.json`，与只读约束冲突，未默认安装。


## 12. 参考

- Bark：https://github.com/Finb/Bark
- Codex hooks 文档：https://learn.chatgpt.com/docs/hooks.md
- Codex rollout 格式参考：https://github.com/clickhouse/nerve/blob/c1852089f0eafa62ee81ee34c78cf3460caaeb9c/docs/codex-sync-format.md

## 📄 License

本项目采用 **MIT OR Apache-2.0** 双协议，任选其一：[LICENSE-MIT](LICENSE-MIT) 或 [LICENSE-APACHE](LICENSE-APACHE)。© Skyline

## Builder

<div align="center">
  <img src="app/assets/AvatarCircle.png" width="72" alt="Skyline 头像">
  <br>
  <strong>Builder: Skyline</strong>
  <br><br>
  <a href="https://x.com/fdhynyy93448"><img src="app/assets/XLogoBlue.png" width="18" alt="X"> X</a>
  &nbsp;&nbsp;&nbsp;
  <a href="https://github.com/skylinexe7"><img src="app/assets/GitHubLogoBlue.png" width="18" alt="GitHub"> GitHub</a>
</div>
