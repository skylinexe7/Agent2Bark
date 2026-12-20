#!/bin/bash
# 卸载 Agent 状态 Bark 推送监控。
set -euo pipefail

LABEL="com.agentbark.alert"
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
INSTALL_DIR="$HOME/Library/Application Support/agent-bark-alert"
PYTHON=${AGENT_BARK_PYTHON:-/usr/bin/python3}
if [ ! -x "$PYTHON" ]; then
  PYTHON=$(command -v python3 || true)
fi
CONFIG="${AGENT_BARK_CONFIG:-$HOME/.config/agent-bark-alert/config.json}"
PURGE=""
while [ $# -gt 0 ]; do
  case "$1" in
    --config) CONFIG="$2"; shift 2 ;;
    --keep-config) PURGE="keep"; shift ;;
    --purge-config) PURGE="purge"; shift ;;
    --help|-h)
      cat <<EOF
用法: $(basename "$0") [--config PATH] [--keep-config|--purge-config]
  --keep-config   保留配置文件与状态
  --purge-config  删除配置文件、状态目录与日志
EOF
      exit 0 ;;
    *) echo "未知参数：$1" >&2; exit 2 ;;
  esac
done

UID_VALUE=$(id -u)
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
launchctl bootout "gui/$UID_VALUE/$LABEL" >/dev/null 2>&1 || true
rm -f "$PLIST"
echo "已停止并移除 LaunchAgent：$PLIST"

if [ -f "$CONFIG" ]; then
  if [ -z "$PURGE" ]; then
    if [ -t 0 ]; then
      read -r -p "是否保留配置文件（${CONFIG}）？[Y/n] " answer || answer="Y"
      case "${answer:-Y}" in
        [Nn]*) PURGE="purge" ;;
        *) PURGE="keep" ;;
      esac
    else
      PURGE="keep"
      echo "非交互环境：默认保留配置文件。"
    fi
  fi
  if [ "$PURGE" = "purge" ]; then
    STATE_DIR=$("$PYTHON" - "$CONFIG" <<'PY' 2>/dev/null || true
import json, os, sys
d = json.load(open(sys.argv[1], encoding='utf-8'))
print(os.path.expanduser(os.path.expandvars(d.get('state_dir', '~/.local/state/agent-bark-alert'))))
PY
)
    LOG_FILE=$("$PYTHON" - "$CONFIG" <<'PY' 2>/dev/null || true
import json, os, sys
d = json.load(open(sys.argv[1], encoding='utf-8'))
print(os.path.expanduser(os.path.expandvars(d.get('log_file', '~/Library/Logs/agent-bark-alert/agent-bark-alert.log'))))
PY
)
    rm -f "$CONFIG" "$CONFIG.bak"
    rmdir "$(dirname "$CONFIG")" 2>/dev/null || true
    [ -n "$STATE_DIR" ] && rm -rf "$STATE_DIR"
    [ -n "$LOG_FILE" ] && rm -f "$LOG_FILE" "$LOG_FILE".1 "$LOG_FILE".2 "$LOG_FILE".3
    echo "已删除配置文件、状态目录与日志。"
  else
    echo "已保留配置文件：$CONFIG"
  fi
else
  echo "配置文件不存在：$CONFIG"
fi

if [ -d "$INSTALL_DIR" ]; then
  rm -rf "$INSTALL_DIR"
  echo "已删除程序目录：$INSTALL_DIR"
fi
echo "卸载完成。项目源码仍保留在：$ROOT"
