#!/usr/bin/env bash
set -euo pipefail

# launch_paw_companion.sh — 一键编译(按需)、终止旧驻留进程并热启动最新 macOS《喵爪桌伴 PawCompanion.app》
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_BUNDLE="${SCRIPT_DIR}/PawCompanion.app"
APP_BIN="${APP_BUNDLE}/Contents/MacOS/PawCompanion"

# 先彻底退出本机已驻留的旧版 PawCompanion / 喵爪桌伴 进程（避免 macOS open 复用旧内存实例）
if pgrep -f "MacOS/PawCompanion" >/dev/null 2>&1; then
  echo "[喵爪桌伴] 检测到旧版后台进程正在运行，正在为您平滑重启到最新版..."
  pkill -f "MacOS/PawCompanion" 2>/dev/null || true
  for _ in {1..15}; do
    pgrep -f "MacOS/PawCompanion" >/dev/null 2>&1 || break
    sleep 0.1
  done
fi

if [[ "${1:-}" == "--rebuild" || ! -x "${APP_BIN}" ]]; then
  echo "[喵爪桌伴] 正在编译原生 Universal PawCompanion.app..."
  python3 "${SCRIPT_DIR}/build_macos_app.py"
fi

echo "[喵爪桌伴] 正在启动右下角透明桌面挂件 PawCompanion.app（按 Option+Space 可随时唤出汐汐助手）..."
open "${APP_BUNDLE}"
