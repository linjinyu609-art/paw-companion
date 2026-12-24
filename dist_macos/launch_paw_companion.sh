#!/usr/bin/env bash
set -euo pipefail

# launch_paw_companion.sh — 一键编译(按需)并启动 macOS 右下角零打扰桌宠《喵爪桌伴 PawCompanion.app》
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_BUNDLE="${SCRIPT_DIR}/PawCompanion.app"
APP_BIN="${APP_BUNDLE}/Contents/MacOS/PawCompanion"

if [[ "${1:-}" == "--rebuild" || ! -x "${APP_BIN}" ]]; then
  echo "[喵爪桌伴] 正在编译原生 arm64 PawCompanion.app..."
  python3 "${SCRIPT_DIR}/build_macos_app.py"
fi

echo "[喵爪桌伴] 正在启动右下角透明桌面挂件 PawCompanion.app（顶部状态栏会出现 18pt 🐾 萌爪菜单）..."
open "${APP_BUNDLE}"
