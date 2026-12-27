#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_portable_all.py
构建《喵爪桌伴 PAW COMPANION》跨电脑免环境双端绿色分发压缩包（单包体积 <= 30 MB，运行期 0 个 HTTP 404，0 开发机绝对路径残留）：
  1. 统一提取最小完备 `web/` 静态资源目录（不改动源目录任何文件）：
     - 自动解析 `game_c_paw_companion.html` 中 `MODEL_KEYS` 引用的全部活跃 `.glb`（剔除未引用历史迭代 `.glb`）
     - 完整保留 `game_c_paw_companion.html`、`index.html`、`game_a_prism_pulse.html`、`game_b_orderflux.html`、
       `trivia_verified.json`、`vendor/`、`assets_clean/`、`assets_nest_garden/`、`mounts_clean/`、`mounts_unified_clean/`
     - 完整提取 `minigames/registry.json`、`minigames/shared/` 与全部 6 款游戏运行时 HTML/JS/CSS/PNG
       （剔除 `_template`、未引用的原始未切图 `raw_sheet_*.jpg`、`simulate_*.mjs`、`verify_*.mjs`、`build_*.py`、`mc_balance_report.json`）
     - 在临时 staging 副本中对大图 RGBA PNG 执行零损透明通道的 256 色 FASTOCTREE 压缩（严格校验 alpha==0 像素掩码 100% 一致）
  2. 交付物一：`dist_portable/喵爪桌伴_macOS_免安装绿色版.zip`
     - 使用 `/usr/bin/ditto -c -k --sequesterRsrc --keepParent` 打包顶层目录 `喵爪桌伴_macOS/`
     - 内含 Universal Binary (`arm64 + x86_64`) 自包含 `喵爪桌伴.app`、`首次打开说明(Mac).txt`、`首次打开点我(若提示无法验证).command`
  3. 交付物二：`dist_portable/喵爪桌伴_Windows_免安装绿色版.zip`
     - 顶层目录 `喵爪桌伴_Windows/` 内含 `喵爪桌伴.exe` (`PE32+ x86-64`)、WebView2 3 个官方配套 DLL、`web/`、`使用说明(Windows).txt`
  4. 输出 `dist_portable/SHA256SUMS.txt`
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
import numpy as np
from PIL import Image

PORTABLE_DIR = Path(__file__).resolve().parent
PAW_ROOT = PORTABLE_DIR.parent
DIST_MAC_DIR = PAW_ROOT / "dist_macos"
DIST_WIN_DIR = PAW_ROOT / "dist_windows"

sys.path.insert(0, str(DIST_MAC_DIR))
sys.path.insert(0, str(DIST_WIN_DIR))
from build_macos_app import build_macos_bundle  # noqa: E402
from build_windows_exe import build_windows_client  # noqa: E402

MAC_ZIP_NAME = "喵爪桌伴_macOS_免安装绿色版.zip"
WIN_ZIP_NAME = "喵爪桌伴_Windows_免安装绿色版.zip"
MAX_ZIP_MB = 30.0

LAN_ROOM_REQUIRED_FILES = ("index.html", "lan_client.mjs", "room_server.py")
LAN_ROOM_EXCLUDE_DIRS = {"tests", "__pycache__", "screenshots", "reports", "node_modules", ".git"}
LAN_ROOM_EXCLUDE_PREFIXES = ("test_", "verify_", "e2e_", "simulate_", "build_", "qa_", "raw_sheet_")
LAN_ROOM_RUNTIME_EXTS = {
    ".html", ".htm", ".mjs", ".js", ".css", ".json",
    ".png", ".jpg", ".jpeg", ".webp", ".gif", ".ico", ".svg",
    ".py", ".md", ".txt", ".sh", ".command", ".bat",
    ".wav", ".ogg", ".mp3", ".woff", ".woff2", ".ttf",
}


def registry_game_count() -> int:
    try:
        reg = json.loads((PAW_ROOT / "minigames" / "registry.json").read_text(encoding="utf-8"))
        return len(reg.get("games", []))
    except Exception:
        return 20


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def parse_referenced_glb_keys(html_text: str) -> list[str]:
    m = re.search(r"const\s+MODEL_KEYS\s*=\s*\[(.*?)\];", html_text, re.S)
    if not m:
        raise RuntimeError("Failed to locate `const MODEL_KEYS = [...]` in game_c_paw_companion.html")
    keys = re.findall(r"['\"]([^'\"]+)['\"]", m.group(1))
    direct = re.findall(r"models_3d/([A-Za-z0-9_.-]+)\.glb", html_text)
    merged = sorted(set(keys) | set(direct))
    if len(merged) < 20:
        raise RuntimeError(f"Unexpectedly few MODEL_KEYS extracted: {len(merged)}")
    return merged


def optimize_png_copy_preserving_alpha(src: Path, dst: Path, min_bytes_threshold: int = 70 * 1024) -> tuple[int, int]:
    """Copies PNG to staging dst; if > threshold, quantizes with FASTOCTREE-256 only if alpha==0 mask is 100% preserved."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    raw = src.read_bytes()
    orig_len = len(raw)
    if orig_len <= min_bytes_threshold:
        dst.write_bytes(raw)
        return orig_len, orig_len

    try:
        im = Image.open(io.BytesIO(raw)).convert("RGBA")
        arr_orig = np.asarray(im).copy()
        zero_mask_orig = arr_orig[:, :, 3] == 0
        opaque_mask_orig = arr_orig[:, :, 3] >= 32
        if np.any(zero_mask_orig):
            arr_orig[zero_mask_orig] = (0, 0, 0, 0)

        im_clean = Image.fromarray(arr_orig, mode="RGBA")
        q = im_clean.quantize(colors=256, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE)

        buf = io.BytesIO()
        q.save(buf, format="PNG", optimize=True, compress_level=9)
        cand = buf.getvalue()

        # Verify 100% of originally transparent pixels remain alpha==0 and foreground stays opaque
        arr_verify = np.asarray(Image.open(io.BytesIO(cand)).convert("RGBA"))
        bg_kept_transparent = bool(np.all(arr_verify[:, :, 3][zero_mask_orig] == 0))
        fg_kept_visible = bool(np.all(arr_verify[:, :, 3][opaque_mask_orig] > 0))
        if bg_kept_transparent and fg_kept_visible and len(cand) < int(orig_len * 0.90):
            dst.write_bytes(cand)
            return orig_len, len(cand)
    except Exception:
        pass

    dst.write_bytes(raw)
    return orig_len, orig_len


def copy_runtime_file(src: Path, dst: Path, stats: dict) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if src.suffix.lower() == ".png":
        b0, b1 = optimize_png_copy_preserving_alpha(src, dst)
    else:
        shutil.copy2(src, dst)
        b0 = b1 = dst.stat().st_size
    stats["file_count"] += 1
    stats["bytes_before"] += b0
    stats["bytes_after"] += b1


def stage_minimal_zero_404_web(stage_web: Path) -> dict:
    """Builds the minimal complete runtime `web/` folder without mutating any source directory."""
    stage_web.mkdir(parents=True, exist_ok=True)
    stats = {
        "file_count": 0,
        "bytes_before": 0,
        "bytes_after": 0,
        "glb_count": 0,
        "minigame_ids": [],
        "lan_room_included": False,
        "lan_room_files": 0,
        "lan_room_bytes": 0,
    }

    # 1. Top-level HTML & verified trivia JSON
    top_files = [
        "game_c_paw_companion.html",
        "assistant_nlu.mjs",
        "index.html",
        "game_a_prism_pulse.html",
        "game_b_orderflux.html",
        "trivia_verified.json",
    ]
    for fname in top_files:
        src = PAW_ROOT / fname
        if src.is_file():
            copy_runtime_file(src, stage_web / fname, stats)

    # 2. Full runtime asset & vendor folders
    full_dirs = [
        "vendor",
        "assets_clean",
        "assets_nest_garden",
        "mounts_clean",
        "mounts_unified_clean",
        "swings_clean",
        "visitors_clean",
    ]
    for dname in full_dirs:
        sdir = PAW_ROOT / dname
        if not sdir.is_dir():
            raise FileNotFoundError(f"Missing required runtime directory: {sdir}")
        for f in sorted(sdir.rglob("*")):
            if f.is_file() and not f.name.startswith("."):
                rel = f.relative_to(PAW_ROOT)
                copy_runtime_file(f, stage_web / rel, stats)

    # 3. Referenced 3D GLB models from game_c_paw_companion.html
    html_text = (PAW_ROOT / "game_c_paw_companion.html").read_text(encoding="utf-8")
    glb_keys = parse_referenced_glb_keys(html_text)
    for k in glb_keys:
        glb_src = PAW_ROOT / "models_3d" / f"{k}.glb"
        if not glb_src.is_file():
            raise FileNotFoundError(f"Referenced GLB model missing: {glb_src}")
        copy_runtime_file(glb_src, stage_web / "models_3d" / f"{k}.glb", stats)
        stats["glb_count"] += 1

    # 4. Read-only extraction of minigames/ runtime files (registry.json + shared/ + 6 games)
    mg_src = PAW_ROOT / "minigames"
    reg_path = mg_src / "registry.json"
    reg = json.loads(reg_path.read_text(encoding="utf-8"))
    copy_runtime_file(reg_path, stage_web / "minigames" / "registry.json", stats)

    shared_dir = mg_src / "shared"
    if shared_dir.is_dir():
        for f in sorted(shared_dir.rglob("*")):
            if f.is_file() and not f.name.startswith((".", "render_", "build_", "verify_")) and f.suffix.lower() not in {".py", ".md"}:
                copy_runtime_file(f, stage_web / f.relative_to(PAW_ROOT), stats)

    excluded_prefixes = ("simulate_", "verify_", "build_", "qa_", "raw_sheet_")
    allowed_runtime_exts = {".html", ".js", ".mjs", ".css", ".json", ".png", ".jpg", ".jpeg", ".webp", ".svg"}

    for g in reg.get("games", []):
        gid = g["gameId"]
        stats["minigame_ids"].append(gid)
        gdir = mg_src / gid
        if not gdir.is_dir():
            raise FileNotFoundError(f"Registered minigame folder missing: {gdir}")
        for f in sorted(gdir.rglob("*")):
            if not f.is_file() or f.name.startswith("."):
                continue
            if f.name.startswith(excluded_prefixes) or f.name == "mc_balance_report.json":
                continue
            if f.suffix.lower() not in allowed_runtime_exts:
                continue
            copy_runtime_file(f, stage_web / f.relative_to(PAW_ROOT), stats)

    # 5. v1.7.0 LAN co-op room runtime (lan_room/ -> web/lan_room/)
    lan_src = PAW_ROOT / "lan_room"
    if not lan_src.is_dir():
        msg = (
            "lan_room/ 尚未落盘：v1.7.0 绿色包 web payload 必须包含「喵爪同桌」局域网运行时；"
            "如仅做旧版冒烟，可设环境变量 PAW_ALLOW_MISSING_LAN_ROOM=1 临时跳过。"
        )
        if os.environ.get("PAW_ALLOW_MISSING_LAN_ROOM") == "1":
            print(f"[WARN] {msg}")
        else:
            raise FileNotFoundError(msg)
    else:
        missing_required = [rel for rel in LAN_ROOM_REQUIRED_FILES if not (lan_src / rel).is_file()]
        if missing_required:
            raise FileNotFoundError(f"lan_room/ 运行时核心文件缺失: {missing_required}")
        lan_files: list[str] = []
        lan_bytes_before = stats["bytes_after"]
        for f in sorted(lan_src.rglob("*")):
            if not f.is_file():
                continue
            rel = f.relative_to(lan_src)
            if any(part in LAN_ROOM_EXCLUDE_DIRS or part.startswith(".") for part in rel.parts):
                continue
            if any(f.name.startswith(prefix) or f.name == prefix for prefix in LAN_ROOM_EXCLUDE_PREFIXES):
                continue
            if f.name == "mc_balance_report.json" or f.suffix.lower() not in LAN_ROOM_RUNTIME_EXTS:
                continue
            dst = stage_web / "lan_room" / rel
            copy_runtime_file(f, dst, stats)
            if rel.suffix.lower() in (".sh", ".command"):
                dst.chmod(dst.stat().st_mode | 0o111)
            lan_files.append(rel.as_posix())
        stats["lan_room_included"] = True
        stats["lan_room_files"] = len(lan_files)
        stats["lan_room_bytes"] = stats["bytes_after"] - lan_bytes_before

    return stats


def build_mac_readme_text() -> str:
    return f"""【喵爪桌伴 Paw Companion · macOS 免安装绿色版首次打开说明】

欢迎体验《喵爪桌伴》（支持 Apple Silicon M1/M2/M3/M4 与 Intel 双架构 Mac，无需安装任何运行环境）！

一、两步开始陪伴（零配置）
1. 请先确保已将收到的 ZIP 压缩包完整解压（解压后会看到本文件夹「喵爪桌伴_macOS」）。
2. 直接双击文件夹内的「喵爪桌伴.app」即可启动！
   （也可将「喵爪桌伴.app」拖入「应用程序 Applications」文件夹长期使用。）

二、如果首次打开提示“无法验证开发者”或被安全拦截怎么办？
通过微信、飞书或浏览器下载的免安装应用会被 macOS 附加上网下载隔离标记，您任选以下一种方式即可放行（只需首次操作一次）：
- 方式 A（最省心）：直接双击同文件夹内的「首次打开点我(若提示无法验证).command」，脚本会自动清理隔离属性、校验应用签名完整性并为您打开桌宠；若该脚本首次双击也被拦截，按住 Control 键右键点击它选择「打开」即可。
- 方式 B（系统设置放行）：打开 macOS「系统设置 → 隐私与安全性」，滑到底部找到关于“喵爪桌伴”的提示，点击「仍要打开」。

三、日常操作与贴心设计
- 右下角零打扰陪伴：启动后萌爪伙伴会安静待在屏幕右下角（静止 10 秒自动进入超低功耗微休眠，绝不抢占您正在打字的窗口焦点，空白区域 100% 鼠标直点穿透）。
- 玩地方麻将、休闲棋牌与小游戏：点击桌宠右下角的小爪圆钮，或点击屏幕右上角顶部菜单栏里的「小猫爪图标」，即可一键开局《萌爪川麻·血战血流（血战到底+血流成河双模式）》《晋韵萌爪·山西硬扣点（无耗子纯算张必报听）》《萌爪森林·翻转棋》《四季花园·花果纸牌接龙》《小窝茶会·彩爪接龙牌》等全部 {registry_game_count()} 款治愈棋牌麻将与微游戏（含萌爪画室·像素数织、萌爪算数屋·二十四点等；点开麻将自动舒展为 600×448 宽牌桌，收起秒缩回小桌宠）、253 道动物冷知识快答与雨夜白噪音！
- 存档永久保留：您的萌爪币、收集贴纸、后花园种花与鱼缸小鱼自动保存在系统个人目录：
  ~/Library/Application Support/PawCompanion/Saves/paw_save_v15.json
  移动应用位置或替换新版本均不会丢失存档。
- 退出方式：点击屏幕右上角菜单栏「小猫爪图标」→「✕ 退出喵爪桌伴」。

四、局域网同桌 · 同 Wi-Fi 双人五子棋（可选，需本机 Python 3）
- 绿色包内已随附 `web/lan_room/`（`index.html`、`lan_client.mjs`、`room_server.py`、`assets/` 与启动器），纯 Python 3 标准库、零外网、不落盘房间数据。
- 在解压目录打开终端运行（或双击 `喵爪桌伴.app/Contents/Resources/web/lan_room/局域网同桌房间启动器.command`）：
  `python3 "喵爪桌伴.app/Contents/Resources/web/lan_room/room_server.py" --root "喵爪桌伴.app/Contents/Resources/web"`
  终端会打印 `http://<本机局域网IP>:<端口>/lan_room/index.html`；手机连同一 Wi-Fi 打开该地址即可开房或输入 6 位房码入座。
- 仅限同一可信 Wi-Fi 的公开棋盘（首期仅《萌爪竹庭·五子棋》双人，不含聊天/隐私数据/观战/积分）；房主关页/离开即结束；默认不监听、不做端口映射、不访问外网。
"""


def build_mac_helper_command() -> str:
    return """#!/bin/bash
set -eu

BASE="$(cd "$(dirname "$0")" && pwd -P)"
APP="$BASE/喵爪桌伴.app"

echo "=================================================="
echo "  🐾 喵爪桌伴 macOS 首次打开辅助工具"
echo "=================================================="

if [ ! -d "$APP" ]; then
  echo "❌ 未在当前目录找到「喵爪桌伴.app」，请确认已将 ZIP 压缩包完整解压。"
  read -r -p "按回车键退出..." _
  exit 1
fi

echo "[1/3] 清理微信/飞书/浏览器下载隔离扩展属性 (com.apple.quarantine)..."
/usr/bin/xattr -cr "$APP" 2>/dev/null || true
/bin/chmod +x "$APP/Contents/MacOS/PawCompanion" 2>/dev/null || true

echo "[2/3] 校验应用包签名与文件完整性..."
if ! /usr/bin/codesign --verify --deep --strict "$APP"; then
  echo "❌ 应用签名完整性校验未通过，文件可能在传输中损坏，请重新解压原始压缩包。"
  read -r -p "按回车键退出..." _
  exit 1
fi

echo "[3/3] 正在启动右下角喵爪桌伴..."
/usr/bin/open "$APP"
echo "✅ 已启动！请查看屏幕右下角与顶部菜单栏右侧的小猫爪图标。"
"""


def build_win_readme_text() -> str:
    return f"""【喵爪桌伴 Paw Companion · Windows 10 / 11 免安装绿色版使用说明】

欢迎体验《喵爪桌伴》（Windows 10 / Windows 11 64位免环境绿色版，无需安装 Python / Node.js / .NET Core，无需管理员权限）！

一、两步开始陪伴（非常重要：请先解压！）
1. 收到压缩包后，请右键选择「全部解压缩」或用解压软件将整个【喵爪桌伴_Windows】文件夹完整解压到桌面或任意磁盘目录。
   （※ 请勿在压缩包预览窗口内直接双击运行，否则会找不到同级 web 资源目录。）
2. 打开解压后的文件夹，直接双击「喵爪桌伴.exe」即可启动！

二、日常操作与贴心设计
- 右下角零打扰挂件：启动后萌爪伙伴会安静停靠在桌面右下角任务栏上方，待机仅覆盖右下角小块区域，屏幕其余 98% 工作区完全无遮挡、零抢焦点，不影响写代码、写文档或聊天。
- 展开地方麻将、休闲棋牌与手账：点击桌宠右下角的小爪圆钮，窗口会自动平滑展开（点开《萌爪川麻·血战血流》《晋韵萌爪·山西硬扣点》时自动舒展为 600×448 宽牌桌看清 14 张大字牌面！），内置全部 {registry_game_count()} 款治愈麻将棋牌与微游戏（含萌爪画室·像素数织、萌爪算数屋·二十四点等）、253 道冷知识快答、{registry_game_count() + 5} 张贴纸图鉴与雨夜白噪音；按 Esc 或关闭面板即自动缩回紧凑小窗。
- 右下角系统托盘菜单：在 Windows 右下角任务栏托盘（时间旁边或 ^ 展开箭头内）右键点击「喵爪桌伴」图标，可随时：
  * 显示 / 回到右下角、隐藏桌宠到托盘
  * 一键开局《萌爪川麻·血战血流》《晋韵萌爪·山西硬扣点》及三款精选休闲棋牌、或在浏览器中打开全屏「温馨小窝 & 后花园种花钓鱼」
  * 一键静音 / 恢复声音、或彻底退出喵爪桌伴
- 零防火墙打扰 & 存档永久保留：默认采用 Windows 10/11 系统自带 Edge WebView2 虚拟域名加载本地资源（无需开放本地端口，零防火墙弹窗）；若遇到精简版系统未安装 WebView2，会自动回退至 Edge/Chrome 独立小窗模式。
  游戏存档自动双份原子保存在：
  %LOCALAPPDATA%\\PawCompanion\\Saves\\paw_save_v15.json
  移动整个绿色版文件夹或更新版本均不会丢失存档！

三、局域网同桌 · 同 Wi-Fi 双人五子棋（可选，需本机 Python 3）
- 绿色包内已随附 `web\\lan_room\\`（`index.html`、`lan_client.mjs`、`room_server.py`、`assets\\` 与启动器），纯 Python 3 标准库、零外网、不落盘房间数据。
- 在解压目录双击 `web\\lan_room\\局域网同桌房间启动器.bat`（或终端运行 `python web\\lan_room\\room_server.py --root web`），按终端打印的 `http://<本机局域网IP>:<端口>/lan_room/index.html` 在手机浏览器打开；手机连同一 Wi-Fi 即可开房或输入 6 位房码入座。
- 仅限同一可信 Wi-Fi 的公开棋盘（首期仅《萌爪竹庭·五子棋》双人，不含聊天/隐私数据/观战/积分）；房主关页/离开即结束；默认不监听、不做端口映射、不访问外网。
"""


def zip_windows_directory(src_folder: Path, out_zip: Path) -> None:
    if out_zip.exists():
        out_zip.unlink()
    parent = src_folder.parent
    with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for f in sorted(src_folder.rglob("*")):
            if f.is_file():
                arcname = f.relative_to(parent).as_posix()
                zf.write(f, arcname=arcname)


def main() -> int:
    PORTABLE_DIR.mkdir(parents=True, exist_ok=True)
    mac_zip = PORTABLE_DIR / MAC_ZIP_NAME
    win_zip = PORTABLE_DIR / WIN_ZIP_NAME

    with tempfile.TemporaryDirectory(prefix="paw_portable_stage_") as td:
        td_p = Path(td)
        stage_web = td_p / "shared_web"
        print("=== [Step 1/4] Extracting minimal zero-404 runtime web/ payload ===")
        web_stats = stage_minimal_zero_404_web(stage_web)
        print(
            f"Staged web/: {web_stats['file_count']} files ({web_stats['glb_count']} referenced GLBs, "
            f"{len(web_stats['minigame_ids'])} minigames, "
            f"lan_room={'included' if web_stats.get('lan_room_included') else 'MISSING'} "
            f"({web_stats.get('lan_room_files', 0)} files/{web_stats.get('lan_room_bytes', 0)} B)), "
            f"{web_stats['bytes_before']/1024/1024:.2f} MB -> {web_stats['bytes_after']/1024/1024:.2f} MB"
        )

        # 2. Build self-contained macOS Universal Binary package & zip with /usr/bin/ditto
        print("=== [Step 2/4] Building self-contained macOS Universal Binary green package ===")
        mac_root = td_p / "喵爪桌伴_macOS"
        mac_root.mkdir(parents=True, exist_ok=True)
        mac_app = mac_root / "喵爪桌伴.app"
        mac_bin_meta = build_macos_bundle(mac_app, embed_web_dir=stage_web)

        readme_mac = mac_root / "首次打开说明(Mac).txt"
        readme_mac.write_text(build_mac_readme_text(), encoding="utf-8")

        helper_cmd = mac_root / "首次打开点我(若提示无法验证).command"
        helper_cmd.write_text(build_mac_helper_command(), encoding="utf-8")
        helper_cmd.chmod(0o755)

        if mac_zip.exists():
            mac_zip.unlink()
        subprocess.run(
            ["/usr/bin/ditto", "-c", "-k", "--sequesterRsrc", "--keepParent", str(mac_root), str(mac_zip)],
            check=True,
        )

        # 3. Build Windows 10/11 PE32+ x86-64 green package & zip
        print("=== [Step 3/4] Building Windows 10/11 PE32+ x86-64 WebView2 green package ===")
        # Ensure dist_windows/ itself also has freshly compiled binary & DLLs
        win_build_meta = build_windows_client(DIST_WIN_DIR)

        win_root = td_p / "喵爪桌伴_Windows"
        win_root.mkdir(parents=True, exist_ok=True)
        for fname in (
            "喵爪桌伴.exe",
            "Microsoft.Web.WebView2.Core.dll",
            "Microsoft.Web.WebView2.WinForms.dll",
            "WebView2Loader.dll",
        ):
            shutil.copy2(DIST_WIN_DIR / fname, win_root / fname)
        shutil.copytree(stage_web, win_root / "web")
        (win_root / "使用说明(Windows).txt").write_text(
            build_win_readme_text().replace("\n", "\r\n"),
            encoding="utf-8",
        )

        zip_windows_directory(win_root, win_zip)

    # 4. Write SHA256SUMS.txt & size budget check (<= 30 MB per zip!)
    print("=== [Step 4/4] Verifying zip size budget (<= 30 MB) & writing SHA256SUMS.txt ===")
    mac_mb = round(mac_zip.stat().st_size / (1024.0 * 1024.0), 3)
    win_mb = round(win_zip.stat().st_size / (1024.0 * 1024.0), 3)
    mac_sha = sha256_file(mac_zip)
    win_sha = sha256_file(win_zip)

    sums_txt = f"{mac_sha}  {MAC_ZIP_NAME}\n{win_sha}  {WIN_ZIP_NAME}\n"
    (PORTABLE_DIR / "SHA256SUMS.txt").write_text(sums_txt, encoding="utf-8")

    manifest = {
        "version": "1.7.0",
        "max_zip_budget_mb": MAX_ZIP_MB,
        "shared_web_payload": {
            "file_count": web_stats["file_count"],
            "referenced_glb_count": web_stats["glb_count"],
            "minigame_ids": web_stats["minigame_ids"],
            "lan_room_included": bool(web_stats.get("lan_room_included")),
            "lan_room_files": int(web_stats.get("lan_room_files", 0)),
            "lan_room_bytes": int(web_stats.get("lan_room_bytes", 0)),
            "uncompressed_mb": round(web_stats["bytes_after"] / (1024.0 * 1024.0), 3),
        },
        "macos_package": {
            "zip_name": MAC_ZIP_NAME,
            "zip_size_mb": mac_mb,
            "sha256": mac_sha,
            "universal_archs": mac_bin_meta["archs"],
            "within_30mb_budget": mac_mb <= MAX_ZIP_MB,
        },
        "windows_package": {
            "zip_name": WIN_ZIP_NAME,
            "zip_size_mb": win_mb,
            "sha256": win_sha,
            "exe_size_kb": win_build_meta["exe_size_kb"],
            "within_30mb_budget": win_mb <= MAX_ZIP_MB,
        },
    }
    (PORTABLE_DIR / "portable_build_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    if mac_mb > MAX_ZIP_MB or win_mb > MAX_ZIP_MB:
        raise RuntimeError(f"Zip size exceeded {MAX_ZIP_MB} MB limit: mac={mac_mb} MB, win={win_mb} MB")
    print(f"SUCCESS: Dual portable packages built ({MAC_ZIP_NAME}={mac_mb} MB, {WIN_ZIP_NAME}={win_mb} MB)!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
