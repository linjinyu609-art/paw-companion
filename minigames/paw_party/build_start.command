#!/bin/bash
set -eu
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
cd "$(dirname "$0")"
if ! command -v node >/dev/null 2>&1 || ! node -e 'process.exit(Number(process.versions.node.split(".")[0]) < 22 ? 1 : 0)'; then
  echo "请安装 Node.js 22 或更新版本，再启动游戏厅。"
  exit 1
fi
if [[ -f minigames/paw_party/build_local.mjs ]]; then
  cd minigames/paw_party
elif [[ ! -f ../paw_northeast_hongshi/h5/build_qr.mjs ]]; then
  python3 -B build_release.py --prepare
fi
exec node build_local.mjs --lan --open
