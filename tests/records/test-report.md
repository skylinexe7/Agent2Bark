# Agent 状态 Bark 推送测试记录

- 生成时间：2026-12-20 02:07:15 +0800
- 环境：macOS 15.8.4 / Intel x86_64 / Python 3.9.6
- Bark 目标：**本地 mock Bark 服务器**（`http://127.0.0.1:<随机端口>/push`），用于验证请求格式、重试、去重、冷却、重启游标；
  未使用真实 iPhone device key，因此“手机实际收到”需要用户填入自己的 Bark key 后再运行 `agent-bark-alert test-push` 验证。
- 测试日志：临时目录中按真实日志格式追加的样本（见 `sample-logs/`），未修改 Codex / Trae / DSH 的真实文件。

## 推送记录

| 时间 | Agent | 状态 | 标题 | 正文 | level | 尝试次数 |
|---|---|---|---|---|---|---|
| 2026-12-20T02:07:07+0800 | codex | waiting | [Codex] 等待授权 | 正在请求执行命令：npm install | timeSensitive | 1 |
| 2026-12-20T02:07:07+0800 | trae | waiting | [Trae] 等待授权 | 有任务在等你确认，回去看一眼 | timeSensitive | 1 |
| 2026-12-20T02:07:07+0800 | dsh | waiting | [DSH] 等待授权 | 正在请求授权：bash（执行 npm install） | timeSensitive | 1 |
| 2026-12-20T02:07:08+0800 | codex | error | [Codex] 任务报错 | unexpected status 503 Service Unavailable, url: https://api.example.invalid/v1/responses | active | 1 |
| 2026-12-20T02:07:08+0800 | trae | error | [Trae] 任务报错 | 5 分钟内已报错 3 次：任务没有返回结果，已停止 | active | 1 |
| 2026-12-20T02:07:08+0800 | dsh | error | [DSH] 任务报错 | API 返回 503，任务已停止 | active | 1 |
| 2026-12-20T02:07:14+0800 | trae | waiting | [Trae] 等待授权 | 有任务在等你确认，回去看一眼 | timeSensitive | 1 |

## 验证结论

- 三个 Agent 的等待授权与任务报错触发：通过
- 报错风暴合并：Trae 连续 3 次 `empty_result` 合并为一条，正文含 `5 分钟内已报错 3 次`
- 去重：同一等待状态重复日志不再推送
- 冷却：冷却窗口内的重复报错不再推送
- 重启不重推：停止并重启守护进程后，历史事件没有再次推送
- 状态解除后重推：`hasAnyConfirmModal:false` 后再次 `true`，产生新推送
- 单测覆盖：等待授权去重、报错风暴/冷却、免打扰时段、暂停/恢复、Bark 重试、配置校验、日志摘要脱敏

## 失败项

- 无

## 复现命令

```bash
cd /Users/<you>/Desktop/Agent2Bark
PYTHONPATH=. /usr/bin/python3 -m unittest discover -s tests -v
PYTHONPATH=.:tests /usr/bin/python3 tests/generate_test_records.py
```

## 真实设备验证

```bash
bin/agent-bark-alert init          # 填入真实 Bark key，会立即发一条测试推送
bin/agent-bark-alert test-push     # 再验证一次
scripts/install.sh                 # 安装 LaunchAgent 并开始常驻
```
