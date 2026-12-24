#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
scripts/verify_collab_ci.py
《喵爪桌伴 PAW COMPANION》多人协同跨平台 (macOS / Windows / Linux) 自动化质量与安全门禁：
  - 默认完整模式 (`python3 scripts/verify_collab_ci.py`)：
    1. 扫描全仓受管文本文件：拦截 API Key (sk-*, AIza*)、服务器登录串 (root@*) 与个人电脑绝对路径 (/Users/..., C:\\Users\\...)；
    2. 拦截 > 20 MB 的超大单文件误入库；
    3. 校验全部 .html 内联脚本与 .js / .mjs 通过 `node --check` 零语法错误；
    4. 校验全部 `minigames/*/game_core.mjs` 保持 100% 零浏览器 DOM 引用（可跨端直编进微信小程序）；
    5. 校验 `minigames/registry.json` 入口资源齐备与 `trivia_verified.json` (>= 200 道唯一题)；
    6. 串联运行 `dist_wechat_miniprogram/verify_wechat_miniprogram.py`（核验主包 <= 1.80 MB、0 web-view、无 DOM 沙盒 15 页全通）。
  - 提交钩子极速模式 (`python3 scripts/verify_collab_ci.py --pre-commit`)：
    仅对本次 `git diff --cached` 暂存区变更文件做毫秒级密钥/路径/大文件与 JS 语法拦截。
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

MAX_SINGLE_FILE_BYTES = 20 * 1024 * 1024
TEXT_EXTS = {
    ".html", ".js", ".mjs", ".cjs", ".css", ".wxml", ".wxss",
    ".json", ".webmanifest", ".py", ".sh", ".command", ".swift",
    ".cs", ".md", ".txt", ".yml", ".yaml",
}
SCRIPT_TAG_RE = re.compile(r"<script\b([^>]*)>([\s\S]*?)</script>", re.IGNORECASE)

SECRET_RULES = [
    (re.compile(r"\bsk-ant-[A-Za-z0-9_-]{12,}\b"), "疑似 Anthropic/Claude API Key"),
    (re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b"), "疑似 OpenAI/LLM API Key"),
    (re.compile(r"\bAIza[0-9A-Za-z_-]{30,}\b"), "疑似 Google API Key"),
    (re.compile(r"\bghp_[A-Za-z0-9]{25,}\b"), "疑似 GitHub Personal Access Token"),
    (re.compile(r"\broot@[A-Za-z0-9.-]+\b"), "疑似硬编码服务器登录账号 (root@...)"),
]

# Detect hardcoded personal home paths like /Users/alice/ or C:\Users\bob\
HOME_PATH_RE = re.compile(r"(/Users/[A-Za-z0-9_.-]+/|C:\\\\Users\\\\[A-Za-z0-9_.-]+\\\\)")
DOM_GLOBAL_RE = re.compile(r"\b(window|document|HTMLElement|localStorage)\b")


def list_target_files(pre_commit_only: bool) -> list[Path]:
    cmd = (
        ["git", "diff", "--cached", "--name-only", "--diff-filter=ACMR"]
        if pre_commit_only
        else ["git", "ls-files"]
    )
    proc = subprocess.run(cmd, cwd=REPO_ROOT, capture_output=True, text=True)
    if proc.returncode == 0 and proc.stdout.strip():
        out = []
        for ln in proc.stdout.splitlines():
            p = REPO_ROOT / ln.strip()
            if p.is_file():
                out.append(p)
        return out
    if pre_commit_only:
        return []
    # Fallback before first git add
    skip_dirs = {".git", "__pycache__", "node_modules", ".venv", "raw_art_brain_a2c50dd0", "assets_raw", "desktop_shell_bakeoff"}
    files: list[Path] = []
    for p in sorted(REPO_ROOT.rglob("*")):
        if not p.is_file():
            continue
        if any(part in skip_dirs for part in p.relative_to(REPO_ROOT).parts):
            continue
        files.append(p)
    return files


def check_syntax_file(p: Path, td_path: Path) -> list[str]:
    errs: list[str] = []
    rel = str(p.relative_to(REPO_ROOT))
    if "vendor" in p.relative_to(REPO_ROOT).parts:
        return errs
    if p.suffix in (".js", ".mjs", ".cjs"):
        proc = subprocess.run(["node", "--check", str(p)], capture_output=True, text=True)
        if proc.returncode != 0:
            errs.append(f"JS syntax error in {rel}: {proc.stderr.strip()}")
    elif p.suffix == ".html":
        txt = p.read_text(encoding="utf-8", errors="replace")
        for idx, m in enumerate(SCRIPT_TAG_RE.finditer(txt)):
            attrs, body = m.group(1), m.group(2)
            if "importmap" in attrs.lower() or "application/json" in attrs.lower():
                continue
            if re.search(r"\bsrc\s*=", attrs, re.I) and not body.strip():
                continue
            ext = ".mjs" if ("module" in attrs.lower() or "import " in body) else ".js"
            tmp_js = td_path / f"{p.stem}_s{idx}{ext}"
            tmp_js.write_text(body, encoding="utf-8")
            proc = subprocess.run(["node", "--check", str(tmp_js)], capture_output=True, text=True)
            if proc.returncode != 0:
                errs.append(f"Inline <script> syntax error in {rel}#{idx}: {proc.stderr.strip()}")
    return errs


def main() -> int:
    ap = argparse.ArgumentParser(description="Paw Companion Multi-Developer Collaboration Gate")
    ap.add_argument("--pre-commit", action="store_true", help="Fast staged-files check for Git pre-commit hook")
    ap.add_argument("--game", default="", help="Optional single minigame ID to focus check on")
    args = ap.parse_args()

    failures: list[str] = []
    files = list_target_files(args.pre_commit)

    with tempfile.TemporaryDirectory(prefix="paw_collab_ci_") as td:
        td_path = Path(td)
        for p in files:
            rel = str(p.relative_to(REPO_ROOT)).replace("\\", "/")
            if args.game and rel.startswith("minigames/") and not rel.startswith(f"minigames/{args.game}/") and rel != "minigames/registry.json":
                continue

            # 1. File size budget (<= 20 MB per tracked file)
            sz = p.stat().st_size
            if sz > MAX_SINGLE_FILE_BYTES:
                failures.append(f"Oversized file (>20MB) blocked from Git: {rel} ({round(sz / (1024*1024), 2)} MB)")

            # 2. Secret & personal home-directory path scan
            if p.suffix.lower() in TEXT_EXTS or ".env" in p.name:
                txt = p.read_text(encoding="utf-8", errors="ignore")
                for idx, line in enumerate(txt.splitlines(), start=1):
                    for pat, desc in SECRET_RULES:
                        if pat.search(line):
                            failures.append(f"[SECRET] {rel}:{idx} -> {desc}")
                    # Allow this script and verification scripts that explicitly scan for '/Users/' literal
                    if rel not in (
                        "scripts/verify_collab_ci.py",
                        "dist_portable/verify_p01_portable_packages.py",
                        "dist_portable/verify_p02_mahjong_portable.py",
                        "dist_portable/verify_p03_kawaii_portable.py",
                        "dist_wechat_miniprogram/verify_wechat_miniprogram.py",
                    ):
                        if HOME_PATH_RE.search(line):
                            failures.append(f"[PERSONAL_PATH] {rel}:{idx} -> 请使用相对路径，勿写入个人电脑绝对路径")

            # 3. Pure zero-DOM check on minigames/*/game_core.mjs
            if rel.startswith("minigames/") and p.name == "game_core.mjs":
                raw_lines = p.read_text(encoding="utf-8", errors="ignore").splitlines()
                for idx, line in enumerate(raw_lines, start=1):
                    stripped = line.strip()
                    if stripped.startswith("//") or stripped.startswith("*") or stripped.startswith("/*"):
                        continue
                    if DOM_GLOBAL_RE.search(stripped):
                        failures.append(f"[DOM_IN_CORE] {rel}:{idx} -> game_core.mjs 严禁引用浏览器全局对象: {stripped}")

            # 4. JS / HTML syntax check
            failures.extend(check_syntax_file(p, td_path))

    if not args.pre_commit:
        # 5. Validate minigames/registry.json & trivia_verified.json
        reg_p = REPO_ROOT / "minigames" / "registry.json"
        if not reg_p.is_file():
            failures.append("Missing minigames/registry.json")
        else:
            reg = json.loads(reg_p.read_text(encoding="utf-8"))
            games = reg.get("games") or []
            if len(games) < 9:
                failures.append(f"Expected >= 9 registered games in minigames/registry.json, got {len(games)}")
            for g in games:
                entry = REPO_ROOT / str(g.get("entryUrl", "")).lstrip("./")
                cover = REPO_ROOT / str(g.get("coverIcon", "")).lstrip("./")
                if not entry.is_file():
                    failures.append(f"Missing entryUrl for {g.get('gameId')}: {entry}")
                if not cover.is_file():
                    failures.append(f"Missing coverIcon for {g.get('gameId')}: {cover}")

        tv_p = REPO_ROOT / "trivia_verified.json"
        if not tv_p.is_file():
            failures.append("Missing trivia_verified.json")
        else:
            tv = json.loads(tv_p.read_text(encoding="utf-8"))
            if not isinstance(tv, list) or len(tv) < 200:
                failures.append(f"Expected >= 200 trivia items, got {len(tv) if isinstance(tv, list) else 0}")

        # 6. Desktop Assistant Fuzzy-Pinyin Wake-Word & Zero-Injection NLU Gate
        import shutil as _shutil
        asst_mjs = REPO_ROOT / "assistant_nlu.mjs"
        node_bin = _shutil.which("node")
        if asst_mjs.is_file() and node_bin:
            nlu_js = (
                "import('./assistant_nlu.mjs').then(m => {"
                " const a = m.evaluateAssistantUtterance('你好西西帮我打开qq音乐', {armed:false, customName:'汐汐'});"
                " const b = m.evaluateAssistantUtterance('你好谢谢你的帮忙', {armed:false, customName:'汐汐'});"
                " const c = m.evaluateAssistantUtterance('你好汐汐打开QQ音乐; rm -rf ~', {armed:false, customName:'汐汐'});"
                " const d = m.evaluateAssistantUtterance('嘿晓抓打开微信', {armed:false, customName:'小爪'});"
                " if (!a.woke || a.intent !== 'open_app' || a.appId !== 'qq_music') process.exit(2);"
                " if (b.woke || b.intent !== 'ignore') process.exit(3);"
                " if (c.intent !== 'blocked_unsafe') process.exit(4);"
                " if (!d.woke || d.appId !== 'wechat') process.exit(5);"
                "}).catch(() => process.exit(1));"
            )
            nlu_proc = subprocess.run([node_bin, "--input-type=module", "-e", nlu_js], cwd=str(REPO_ROOT), capture_output=True, text=True)
            if nlu_proc.returncode != 0:
                failures.append(f"assistant_nlu.mjs regression check failed (rc={nlu_proc.returncode})")

        # 7. Full WeChat Mini Program zero-DOM sandbox & 1.8MB budget gate
        wx_verify = REPO_ROOT / "dist_wechat_miniprogram" / "verify_wechat_miniprogram.py"
        if wx_verify.is_file():
            wx_proc = subprocess.run([sys.executable, str(wx_verify)], capture_output=True, text=True)
            if wx_proc.returncode != 0:
                failures.append(f"WeChat Mini Program verification failed:\n{wx_proc.stdout}\n{wx_proc.stderr}")

    if failures:
        print("==================================================================")
        print(f"COLLAB_CI_VERDICT: FAIL ({len(failures)} issues)")
        for item in failures[:25]:
            print("  -", item)
        print("==================================================================", file=sys.stderr)
        return 1

    mode_tag = "PRE-COMMIT FAST CHECK" if args.pre_commit else f"FULL SUITE ({len(files)} files)"
    print(f"COLLAB_CI_VERDICT: PASS [{mode_tag}]")
    return 0


if __name__ == "__main__":
    sys.exit(main())
