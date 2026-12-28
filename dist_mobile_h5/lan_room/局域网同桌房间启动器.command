#!/usr/bin/env bash
# 喵爪同桌 · 同 Wi-Fi 双人五子棋 —— 局域网房间启动器（macOS 双击运行）
# 双击后会在终端窗口启动房间服务：默认自动探测本机私网 IP 并监听 8977（占用时顺延）。
# 说明：只 cd 到脚本所在目录并启动 room_server.py；不含任何绝对路径、密钥或真实 IP。
set -u
cd "$(dirname "$0")" || exit 1

pause_on_error() {
  echo ""
  echo "启动失败。按回车键关闭窗口…"
  read -r _unused || true
}

if command -v python3 >/dev/null 2>&1; then
  PYTHON_BIN="python3"
elif command -v python >/dev/null 2>&1; then
  PYTHON_BIN="python"
else
  echo "未找到 python3，请先安装 Python 3.9 或更高版本（仅需标准库，无第三方依赖）。"
  pause_on_error
  exit 1
fi

"$PYTHON_BIN" room_server.py "$@"
STATUS=$?
if [ "$STATUS" -ne 0 ]; then
  pause_on_error
fi
exit "$STATUS"
