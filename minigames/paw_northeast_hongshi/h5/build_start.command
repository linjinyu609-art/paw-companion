#!/bin/zsh
# Finder 双击启动时不会加载用户的交互式 shell 配置。
set -eu
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
cd "$(dirname "$0")"
if ! command -v node >/dev/null 2>&1; then
    echo "请先安装 Node.js 22 或更新版本。"
    exit 1
fi
if [[ -f hongshi/h5/build_local.mjs ]]; then
    cd hongshi/h5
elif [[ ! -f build_qr.mjs ]]; then
    python3 build_release.py
fi
exec node build_local.mjs --lan --open
