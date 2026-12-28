#!/usr/bin/env bash
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
if ! command -v python3 >/dev/null 2>&1; then
  echo "❌ 未找到 python3，请先安装 Python 3 后再运行局域网同桌房间启动器。"
  exit 1
fi
if [ ! -f "$DIR/lan_room/room_server.py" ]; then
  echo "❌ 未找到 lan_room/room_server.py，请确认已完整解压 H5 包。"
  exit 1
fi
echo "🐾 正在开启《喵爪桌伴》局域网同桌房间（仅限同一可信 Wi-Fi 的公开棋盘；关闭本终端或 Ctrl+C 即停服）..."
exec python3 "$DIR/lan_room/room_server.py" --root "$DIR" "$@"
