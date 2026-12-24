#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO_ROOT"

chmod +x .githooks/pre-commit scripts/setup_git_collab.sh dist_macos/launch_paw_companion.sh dist_mobile_h5/手机局域网扫码即玩启动器.sh 2>/dev/null || true
git config core.hooksPath .githooks

echo "✅ 已启用本地 Git pre-commit 安全与语法防呆钩子 (.githooks/pre-commit)"

PY_BIN="python3"
if ! command -v python3 >/dev/null 2>&1; then
  PY_BIN="python"
fi

"$PY_BIN" scripts/verify_collab_ci.py
echo "🎉 喵爪桌伴协同开发环境准备就绪！可阅读 CONTRIBUTING.md 开始并行开发～"
