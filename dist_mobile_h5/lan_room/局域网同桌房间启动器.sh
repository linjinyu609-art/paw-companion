#!/usr/bin/env bash
# 喵爪同桌 · 同 Wi-Fi 双人五子棋 —— 局域网房间启动器（macOS / Linux 终端用）
# 用法：在终端执行本脚本，或 `bash 局域网同桌房间启动器.sh --port 8977`
# 说明：只 cd 到脚本所在目录并启动 room_server.py；不含任何绝对路径、密钥或真实 IP。
set -u
cd "$(dirname "$0")" || exit 1

if command -v python3 >/dev/null 2>&1; then
  PYTHON_BIN="python3"
elif command -v python >/dev/null 2>&1; then
  PYTHON_BIN="python"
else
  echo "未找到 python3，请先安装 Python 3.9 或更高版本（仅需标准库，无第三方依赖）。"
  exit 1
fi

exec "$PYTHON_BIN" room_server.py "$@"
