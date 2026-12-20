# 补充验证记录：资源占用与 LaunchAgent

日期：2026-12-20，环境：macOS 15.8.4 / Intel x86_64 / Python 3.9.6。

## 1. 空闲资源占用

用一个临时配置（mock Bark 服务，日志目录为空）启动 `bin/agent-bark-alert run`，空闲等待 20 秒后采样：

```text
$ ps -o pid=,rss=,pcpu=,etime=,command= -p <pid>
13642  16064   0.0 00:20 .../Python -m agent_bark_alert run --config /tmp/agent-bark-measure/config.json
```

- RSS：16,064 KB（约 15.7 MB）
- CPU：0.0%
- 结论：满足常驻内存 < 50 MB、空闲 CPU 接近 0 的要求。

## 2. LaunchAgent 安装 / 自启 / KeepAlive / 卸载

使用临时配置（路径在 `/tmp/agent-bark-launch2`，mock Bark 服务 `http://127.0.0.1:18083`），在真实 `~/Library/LaunchAgents` 中安装后验证：

```text
install rc=0
launchctl print gui/<uid>/com.agentbark.alert:
  state = running
  program = /Users/<you>/Library/Application Support/agent-bark-alert/bin/agent-bark-alert
  working directory = /Users/<you>/Library/Application Support/agent-bark-alert
  pid = 15798
```

向 Trae 临时日志追加 `hasAnyConfirmModal:true` 后，mock Bark 收到：

```json
{"title": "[Trae] 等待授权", "body": "有任务在等你确认，回去看一眼", "group": "agent-alert", "level": "timeSensitive"}
```

随后对守护进程执行 `kill -9 15798`：

- launchd 自动拉起新进程 `pid = 15980`（KeepAlive 生效）；
- 等待 3 秒后 mock Bark 收到的请求数仍为 1（没有重推历史事件）；
- 状态文件中的游标保留在 `~/.local/state/agent-bark-alert/state.json`（测试配置中为临时 state 目录）。

最后执行 `scripts/uninstall.sh --purge-config`：

- `~/Library/LaunchAgents/com.agentbark.alert.plist` 已不存在；
- `~/Library/Application Support/agent-bark-alert` 已删除；
- 临时配置、状态目录、日志已删除；
- 没有残留的 `agent_bark_alert` 进程。

## 3. 说明

- 以上 LaunchAgent 测试使用临时配置和 mock Bark 服务，测试结束后已卸载，不会在用户机器上留下常驻服务或测试配置。
- 测试记录中的 `device_key` 均为占位值，且 mock 请求文件已去掉该字段；仓库与记录中没有真实 key。


## 4. 原生 App 构建验证

- 构建：`app/build_app.sh` 成功生成 `dist/AgentBarkAlert.app`，可执行文件为 x86_64，`codesign --verify --deep --strict` 通过。
- 启动：`open dist/AgentBarkAlert.app` 后进程正常运行，窗口包含 Bark 服务地址、Device key 输入框、三个 Agent 的开关、免打扰时段、保存/启动/测试推送/暂停/停止控制。
- 兼容旧配置：如果旧配置把 device key 拼在服务地址路径中，App 会拆分到 Device key 输入框并显示迁移提示；点击「保存并启动监控」会写入修正后的配置并重启后台服务。
- 未在测试中点击真实「保存并启动监控」或「发送测试推送」，避免替用户改动现有配置/发送真实推送。

## 5. WorkBuddy 适配器验证

- 适配器：`agent_bark_alert/adapters/workbuddy.py`，监听 `~/.workbuddy/projects/**/*.jsonl` 与 `~/.workbuddy-ai/projects/**/*.jsonl`，忽略 `subagents/`。
- 自动化测试：`test_workbuddy_transcript_events_and_subagent_ignored` 覆盖等待授权记录（兼容解析）、等待解除、assistant `providerData.error`、`acp-terminal-state` 错误、`acp-terminal-state` 完成，以及子代理文件过滤。
- 真实样本：本机 2026-11-29 的 WorkBuddy 旧会话因模型 404 结束，留下 `status: incomplete` + `providerData.error` 的 assistant 消息；该样本用于错误检测。
- 等待授权限制：WorkBuddy 当前只读 transcript 不记录权限请求；适配器保留 `permission_request` 兼容解析，但 App 中 WorkBuddy 的「等待授权」默认关闭。可靠检测需要 WorkBuddy 的 `PermissionRequest` hook（会修改 `~/.workbuddy/settings.json`，未默认安装）。
- 样例日志：`tests/records/sample-logs/workbuddy-session.jsonl`。
