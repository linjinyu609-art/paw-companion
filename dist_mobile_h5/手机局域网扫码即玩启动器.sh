#!/usr/bin/env bash
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
PORT="${1:-8976}"
LAN_IP="$(ipconfig getifaddr en0 2>/dev/null || ipconfig getifaddr en1 2>/dev/null || echo 'localhost')"
echo "=================================================================="
echo "🐾 喵爪桌伴·手机触屏 H5 全家桶已启动！"
echo "👉 手机与电脑连同一个 Wi-Fi，在手机微信/浏览器打开："
echo "   http://${LAN_IP}:${PORT}/"
echo "👉 本机电脑直接预览： http://localhost:${PORT}/"
echo "=================================================================="
cd "$DIR"
python3 -m http.server "$PORT" --bind 0.0.0.0
