#!/bin/bash
# 安装 Agent 状态 Bark 推送监控：初始化配置 + 写入并启动 LaunchAgent。
set -euo pipefail

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
PYTHON=${AGENT_BARK_PYTHON:-/usr/bin/python3}
if [ ! -x "$PYTHON" ]; then
  PYTHON=$(command -v python3 || true)
fi
if [ -z "$PYTHON" ]; then
  echo "未找到 python3，请先安装 Command Line Tools：xcode-select --install" >&2
  exit 1
fi

LABEL="com.agentbark.alert"
CONFIG="${AGENT_BARK_CONFIG:-$HOME/.config/agent-bark-alert/config.json}"
INSTALL_DIR="$HOME/Library/Application Support/agent-bark-alert"
NO_LAUNCH=0
while [ $# -gt 0 ]; do
  case "$1" in
    --config) CONFIG="$2"; shift 2 ;;
    --no-launch) NO_LAUNCH=1; shift ;;
    --help|-h)
      cat <<EOF
用法: $(basename "$0") [--config PATH] [--no-launch]
  --config PATH  使用指定配置文件（默认 ~/.config/agent-bark-alert/config.json）
  --no-launch    只初始化配置，不写入/启动 LaunchAgent
环境变量：
  AGENT_BARK_KEY  非交互初始化时提供 Bark device key
  AGENT_BARK_SERVER  非交互初始化时提供 Bark 服务地址
EOF
      exit 0 ;;
    *) echo "未知参数：$1" >&2; exit 2 ;;
  esac
done

BIN="$ROOT/bin/agent-bark-alert"
chmod +x "$BIN" 2>/dev/null || true
mkdir -p "$(dirname "$CONFIG")"
chmod 700 "$(dirname "$CONFIG")"

if [ ! -f "$CONFIG" ]; then
  echo "首次运行：初始化 Bark 配置"
  if [ -n "${AGENT_BARK_KEY:-}" ]; then
    printf '%s\n' "$AGENT_BARK_KEY" | "$BIN" init --config "$CONFIG" --key-stdin \
      --server "${AGENT_BARK_SERVER:-https://api.day.app}" --force
  else
    "$BIN" init --config "$CONFIG" --force
  fi
else
  echo "检测到已有配置：$CONFIG"
  "$BIN" validate --config "$CONFIG"
fi

# 必须有 key 才能常驻；只检查是否为空，不打印内容。
if ! "$PYTHON" - "$CONFIG" <<'PY'
import json, sys
try:
    data = json.load(open(sys.argv[1], encoding='utf-8'))
    key = str(data.get('bark', {}).get('device_key', '')).strip()
except Exception:
    key = ''
sys.exit(0 if key else 1)
PY
then
  echo "配置文件缺少 bark.device_key。请先运行：$BIN init --config \"$CONFIG\" --force" >&2
  exit 1
fi
chmod 600 "$CONFIG"

# 从配置中读取 state_dir / log_file，创建目录（逐行读取，兼容带空格的路径）。
STATE_LOG=$("$PYTHON" - "$CONFIG" <<'PY'
import json, os, sys
d = json.load(open(sys.argv[1], encoding='utf-8'))
state = os.path.expanduser(os.path.expandvars(d.get('state_dir', '~/.local/state/agent-bark-alert')))
log = os.path.expanduser(os.path.expandvars(d.get('log_file', '~/Library/Logs/agent-bark-alert/agent-bark-alert.log')))
print(state)
print(log)
PY
)
STATE_DIR=$(printf '%s\n' "$STATE_LOG" | sed -n '1p')
LOG_FILE=$(printf '%s\n' "$STATE_LOG" | sed -n '2p')
mkdir -p "$STATE_DIR" "$(dirname "$LOG_FILE")"
chmod 700 "$STATE_DIR" 2>/dev/null || true

if [ "$NO_LAUNCH" = "1" ]; then
  echo "配置完成，未安装 LaunchAgent（--no-launch）。"
  echo "可手动运行：$BIN run --config \"$CONFIG\""
  exit 0
fi

# 程序复制到 ~/Library/Application Support，避免 LaunchAgent 因 TCC 无法读取桌面目录。
mkdir -p "$INSTALL_DIR/bin"
rm -rf "$INSTALL_DIR/agent_bark_alert"
cp -R "$ROOT/agent_bark_alert" "$INSTALL_DIR/agent_bark_alert"
cp "$BIN" "$INSTALL_DIR/bin/agent-bark-alert"
chmod +x "$INSTALL_DIR/bin/agent-bark-alert"
RUN_BIN="$INSTALL_DIR/bin/agent-bark-alert"

PLIST_DIR="$HOME/Library/LaunchAgents"
PLIST="$PLIST_DIR/$LABEL.plist"
mkdir -p "$PLIST_DIR"
"$PYTHON" - "$PLIST" "$INSTALL_DIR" "$CONFIG" "$HOME" "$STATE_DIR" "$LOG_FILE" "$RUN_BIN" <<'PY'
import plistlib, sys
plist_path, install_dir, config, home, state_dir, log_file, binary = sys.argv[1:8]
data = {
    "Label": "com.agentbark.alert",
    "ProgramArguments": [binary, "run", "--config", config],
    "WorkingDirectory": install_dir,
    "EnvironmentVariables": {
        "PYTHONPATH": install_dir,
        "HOME": home,
        "AGENT_BARK_CONFIG": config,
    },
    "RunAtLoad": True,
    "KeepAlive": True,
    "ThrottleInterval": 10,
    "ProcessType": "Background",
    "StandardOutPath": log_file,
    "StandardErrorPath": log_file,
}
with open(plist_path, "wb") as handle:
    plistlib.dump(data, handle)
PY
chmod 600 "$PLIST"

UID_VALUE=$(id -u)
launchctl bootout "gui/$UID_VALUE/$LABEL" >/dev/null 2>&1 || true
# bootout 后 launchd 可能需要一点时间释放旧服务，稍等再 bootstrap。
for _ in 1 2 3 4 5 6; do
  if ! launchctl print "gui/$UID_VALUE/$LABEL" >/dev/null 2>&1; then
    break
  fi
  sleep 0.5
done
if ! launchctl bootstrap "gui/$UID_VALUE" "$PLIST"; then
  sleep 1
  if ! launchctl bootstrap "gui/$UID_VALUE" "$PLIST"; then
    echo "launchctl bootstrap 失败。请确认在图形登录会话中运行，并检查：$PLIST" >&2
    exit 1
  fi
fi
launchctl enable "gui/$UID_VALUE/$LABEL" >/dev/null 2>&1 || true
launchctl kickstart -k "gui/$UID_VALUE/$LABEL" >/dev/null 2>&1 || true

echo "安装完成。"
echo "  LaunchAgent: $PLIST"
echo "  运行程序:    $INSTALL_DIR"
echo "  配置文件:    ${CONFIG}（权限 600）"
echo "  状态目录:    $STATE_DIR"
echo "  日志:        $LOG_FILE"
echo "  查看状态:    $RUN_BIN status --config \"$CONFIG\""
echo "  暂停/恢复:   $RUN_BIN pause|resume --config \"$CONFIG\""
echo "  卸载:        $ROOT/scripts/uninstall.sh"
