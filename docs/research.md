# 调研记录（先调研后实现）

调研时间：2026-12-19 / 2026-12-20，机器：macOS 15.8.4 (24H326)，Intel x86_64。
原则：只读监听，不修改 Codex / Trae / DSH 的配置与文件。

## 1. Codex（ChatGPT 桌面端内置）

### 实际存在的通道

| 通道 | 路径/证据 | 结论 |
|---|---|---|
| 会话 rollout | `~/.codex/sessions/YYYY/MM/DD/rollout-*.jsonl`（旧文件也有 `.jsonl.zst`） | **采用**：结构化事件最稳定 |
| Codex 桌面端日志 | `~/Library/Logs/com.openai.codex/YYYY/MM/DD/codex-desktop-*.log` | **采用（辅助）**：可看到审批响应 `Sending server response ... method=item/.../requestApproval`，用于解除等待状态；debug 级 `Received server request` 当前默认不落盘 |
| 日志数据库 | `~/.codex/logs_2.sqlite` | 已查：`logs` 表有 `target/level/feedback_log_body`，`thread/status/changed` 只记录事件名，不记录 `waitingOnApproval` 细节；审批请求本身没有 payload，故只作辅助 |
| 状态数据库 | `~/.codex/state_5.sqlite`、`thread_history_1.sqlite` | 有线程/回合状态，但没有审批请求详情，未采用 |
| 官方 hooks | `~/.codex/hooks.json` 已存在；Codex 文档列出 `PermissionRequest` 等 hook | 可行，但安装 hook 需要改 `~/.codex/hooks.json`，与任务书“不要修改 Agent 配置”冲突；仅保留为可选扩展，不默认安装 |

### 实测样本

1) 任务报错（真实样本，来自 2026-12-14 的会话 rollout）：

```json
{"timestamp":"2026-12-14T04:52:14.744Z","type":"event_msg","payload":{"type":"task_complete","error":{"message":"unexpected status 404 Not Found: Model \"gpt-6.1-sol\" is not supported ...","codex_error_info":{"http_connection_failed":{"http_status_code":404}}}}}
```

- 判定：外层 `event_msg`，`payload.type == "task_complete"` 且 `payload.error` 非空。
- 摘要：`payload.error.message`。

2) 等待授权：

- Codex rollout 的 EventMsg 含 `exec_approval_request`、`apply_patch_approval_request`、`request_permissions` 等（可从本机 CodexCLI 二进制字符串确认）。
- 本机现有会话的 `approval_policy` 大多为 `never`（`state_5.sqlite` 中 39 个 never、6 个 on-request），因此当前样本中没有审批事件，**未能现场采到真实样本**；这是已知限制，README 中已说明。
- 桌面端日志只记录审批的响应（`Sending server response id=... method=item/commandExecution/requestApproval`），不保证记录请求；故用 rollout 作为主检测，桌面端日志用于清除等待状态。

3) 任务完成：

- `event_msg` / `payload.type == "task_complete"` 且无 `error`。

## 2. Trae CN（Trae CN.app）

### 实际存在的通道

| 通道 | 路径/证据 | 结论 |
|---|---|---|
| 渲染进程日志 | `~/Library/Application Support/Trae CN/logs/<timestamp>/window<N>/renderer.log` | **采用**：唯一稳定可读的 UI/任务状态日志 |
| 主进程日志 | 同目录 `main.log` | 有大量与任务无关的 `Request failed`（403 等），不采用 |
| AI Agent 进程日志 | `.../Modular/ai_agent-0-YYYY-MM-DD.alaudalog`、`ai-agent_*_stdout/stderr.log` | `.alaudalog` 是私有二进制格式（`file` 识别为 data，开头 `AalG`），stdout 为空、stderr 只有进程关闭提示；无法可靠解析，未采用 |
| AI Agent 快照/数据库 | `.../ModularData/ai-agent/database.db` | 文件头非 SQLite（加密/压缩），未采用 |
| VS Code 状态库 | `.../User/workspaceStorage/*/state.vscdb` | 只有 session 元数据，无任务报错/审批内容，未采用 |

### 实测样本

1) 等待确认（渲染日志，真实存在）：

```text
2026-12-19T14:44:38.136+08:00 [info] [trae-chat-core] [MessageInput][input-bar-state] {"sessionId":"6b262601024be8ca0ccf6c74","appType":"lite","showInputBar":false,"hasAnyConfirmModal":false}
```

- 从 Trae 打包的 `@byted-icube/solo-lite` 代码可确认该字段为 `hasAnyConfirmModal`；为 `true` 时表示存在阻断输入的确认弹窗（审批/用户输入/工作树确认等）。
- 判定：`[MessageInput][input-bar-state]` 行中 `hasAnyConfirmModal":true` → 等待确认；`false` → 解除等待。
- 当前日志只采到 `false`，`true` 来自代码路径推断，未现场触发；README 已注明。

2) 任务报错（渲染日志，真实存在）：

```text
2026-12-17T22:23:04.820+08:00 [info] [ai-chat][ai-chat][☕] event:  cn_session_usage_tail ; params:  {"action":"request_fail","session_id":"6b1fc353432358f6818118d0","reason":"empty_result","source":"hover"}
```

- 判定：`cn_session_usage_tail` 的 `action=request_fail` 且 `reason` 属于失败原因（`empty_result` 等）。
- 已排除的噪声：`StarlingRefresh refresh failed`、`Repo list load failed`、`[BusinessError] ... Business error ignored`、`settings_custom_model_connect` 失败（模型设置页测试，不是任务执行）。

3) 任务完成：

- 当前日志未发现可靠的完成任务事件；默认关闭，用户可用自定义规则追加。

## 3. DSH NEXT（DeepSeek Harness 社区桌面端）

### 实际存在的通道

| 通道 | 路径/证据 | 结论 |
|---|---|---|
| 会话事件日志（zstd） | `~/.dsh/sessions/<workspace>/session-<id>/session.v4.jsonl.zstd` | **采用**：官方事件日志，含审批与回合结束/错误 |
| 桌面日志 | `~/.dsh/logs/desktop-next.log`、`desktop-next-YYYY-MM-DD.N.jsonl` | 仅宿主/Electron 启动日志，不含任务审批详情，未采用 |
| 插件 API | 安装包内有 `approval/request`、`approval/asked`、`approval/decided` 事件及审批模块 | 官方事件机制存在；但安装插件需要改 DSH 配置，与“只读监听”冲突；改为直接读会话事件 |

### 实测样本

从本机会话解压后的事件类型（`zstd -dc`）：

```json
{"type":"approval/policy","seq":2,"time":1797689760946,"data":{"policy":"ask"}}
{"type":"turn/start","seq":10,"time":1797689825974,"data":{"turn":1}}
{"type":"turn/end","seq":29,"time":1797677189469,"data":{"turn":1,"reason":{"kind":"completed"}}}
```

- 安装包代码确认事件结构：
  - `approval/asked`: `{id, toolName, callId?, reason?}`
  - `approval/decided`: `{id, outcome}`
  - `turn/end`: `{turn, reason:{kind:"error", error:{code, message}} | {kind:"completed"/"aborted"/"interrupted"}}`
- 判定：`approval/asked` 且未收到对应 `approval/decided` → 等待授权；`turn/end` 的 `reason.kind=="error"` → 任务报错；`completed` → 任务完成。
- 当前会话没有审批事件，但同一版本事件类型已从安装包确认；README 说明未现场触发。

## 4. WorkBuddy（腾讯 CodeBuddy）

### 实际存在的通道

- 会话目录：`~/.workbuddy/projects/<cwd-slug>/<session>.jsonl`；新版本/WorkBuddy AI 可能使用 `~/.workbuddy-ai/projects/...`。
- 子代理：`<cwd-slug>/<session>/subagents/agent-<id>.jsonl`，本实现忽略，避免内部子任务刷屏。
- 本机安装记录显示 WorkBuddy 5.11.3；数据目录 `~/.workbuddy` 仍在，但 App 二进制当前不在 `/Applications`。
- 记录类型（来自本机样本和公开 transcript 解析实现）：`session-meta`、`message`、`function_call`、`function_call_result`、`reasoning`、`ai-title`、`summary`、`custom-title`、`topic`、`turn-metrics`、`file-history-snapshot`、`acp-terminal-state`。
- `message` 的 `role` 在顶层；assistant 的 `status` 可能是 `completed` / `incomplete`。`incomplete` 也可能是流式中间态，不能单独当失败。
- 完成/失败：`acp-terminal-state` 的 `stopReason` 为 `end_turn` / `error`；失败也可能表现为 assistant `message` 的 `providerData.error.message`。

### 实测样本

本机旧会话（2026-11-29）真实样本：模型 `gpt-6sol` 404，assistant 消息带 `providerData.error`：

```json
{"type":"message","role":"assistant","status":"incomplete","providerData":{"error":{"message":"404 Model \"gpt-6sol\" is not supported ..."}}}
```

本机没有 WorkBuddy 成功结束样本；`acp-terminal-state` 的 `end_turn` / `error` 结构来自 WorkBuddy 5.11.3/5.12 的 transcript 解析实现和公开资料。

### 等待授权

- WorkBuddy 的官方 hooks 有 `PermissionRequest`，但安装 hook 需要修改 `~/.workbuddy/settings.json`，与只读监听约束冲突。
- 会话 transcript 当前不记录权限请求；适配器保留了 `permission_request` / `acp-permission-request` 这类记录的兼容解析，但 WorkBuddy 的「等待授权」开关默认关闭。
- 因此 WorkBuddy 当前支持：任务报错、任务完成；等待授权为可选/尽力而为，缺失时不会有误报。

### 参考链接

- WorkBuddy transcript 解析实现（uniflo-adapters）：https://docs.rs/uniflo-adapters/0.1.1/src/uniflo_adapters/workbuddy.rs.html
- CodeBuddy/WorkBuddy 记录格式（deja-vu）：https://github.com/vshulcz/deja-vu/blob/57671b2ff2d76193b5916afe9fbe0e067b981d0c/docs/registry/codebuddy.md
- WorkBuddy 会话轨迹说明：https://www.workbuddy.ai/docs/ide/User-guide/Session-Trace
- 从 transcript 判断任务结束（phonebox PR #2066）：https://github.com/ersinkoc/phonebox/pull/2066

## 5. 系统通知 / 进程兜底

- macOS 通知数据库 `~/Library/Group Containers/group.com.apple.usernoted/db2/db` 需要“完全磁盘访问权限”，本机测试进程被系统拒绝（Operation not permitted）。按任务书列为可选兜底，本版本未启用，README 给出授权步骤。
- 进程存活检测只用于崩溃告警会引入误报（Agent 关闭是正常行为），本版本不启用；日志目录不存在时静默等待。

## 6. 去重/防刷屏设计

- 等待授权：按 Agent 维护 active 状态与待处理审批 id；同一状态存在时不重复推送，收到 `approval/decided` / `hasAnyConfirmModal:false` / 审批响应后解除，再次出现才重推。
- 报错：错误事件先进入短去抖（默认 3 秒）合并；之后进入冷却窗口（默认 300 秒）。冷却期内不重复推送但累计次数；下一次允许推送时正文带 `5 分钟内已报错 N 次`。
- 重启：每个日志文件持久化偏移量/行数，启动时只对“没有游标的历史文件”做基线，不重推历史。


## 7. 参考链接

- Codex hooks：https://learn.chatgpt.com/docs/hooks.md
- Codex rollout 格式参考：https://github.com/clickhouse/nerve/blob/c1852089f0eafa62ee81ee34c78cf3460caaeb9c/docs/codex-sync-format.md
- Bark：https://github.com/Finb/Bark
