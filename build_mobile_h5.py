#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_mobile_h5.py
构建《喵爪桌伴 PAW COMPANION》v1.7.0 手机触屏自适应全套 H5 掌上版 (`dist_mobile_h5/`)：
  - 自包含打包全部 registry 小游戏（v1.7.0 目标 20 款：19 款 + 萌爪算数屋·二十四点）、253 道科学冷知识题库、
    纪念贴纸图鉴、三萌娘水彩互动换装、温馨小窝插花养鱼、后花园 6 花种植与荷塘垂钓；
  - 内置「喵爪同桌」局域网双人五子棋运行时 (`lan_room/`) 与顶层启动器（需本机 Python 3 显式开房，默认不监听）；
  - 专为手机竖屏 (`390×844`) 与手机横屏 (`844×390`) 双视口触屏优化：
    * 大拇指友好 5 栏底导、安全区 `env(safe-area-inset-*)` 适配、0 横向溢出裁切；
    * 内置单次握手幂等锁 (`WeakSet`) 与 `paw_save_v16` 本地持久化互通；
    * 附带 `手机局域网扫码即玩启动器.sh`（自动识别本机 Wi-Fi 局域网地址并打印终端二维码，自己和同事手机连同一 Wi-Fi 扫码即玩）与说明文档。
"""
from __future__ import annotations

import io
import json
import os
import shutil
import stat
from pathlib import Path
import numpy as np
from PIL import Image

PAW_ROOT = Path(__file__).resolve().parent
MINIGAMES_DIR = PAW_ROOT / "minigames"
OUT_H5 = PAW_ROOT / "dist_mobile_h5"

SKIP_DEV_PATTERNS = ("raw_sheet_", "simulate_", "verify_", "render_", "build_", "mc_balance_report.json")


def quantize_copy_png(src: Path, dst: Path, max_dim: int = 512) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(src) as im:
        rgba = im.convert("RGBA")
        w, h = rgba.size
        if max(w, h) > max_dim:
            sc = max_dim / float(max(w, h))
            rgba = rgba.resize((max(1, round(w * sc)), max(1, round(h * sc))), Image.Resampling.LANCZOS)
        arr = np.array(rgba, dtype=np.uint8)
        z = arr[:, :, 3] == 0
        arr[z, 0] = 0
        arr[z, 1] = 0
        arr[z, 2] = 0
        q = Image.fromarray(arr).quantize(colors=224, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE)
        q.save(dst, format="PNG", optimize=True)


def copy_minigames_runtime(dst_mg: Path) -> int:
    count = 0
    for f in sorted(MINIGAMES_DIR.rglob("*")):
        if not f.is_file():
            continue
        rel = f.relative_to(MINIGAMES_DIR)
        if rel.parts[0] == "_template" or "__pycache__" in rel.parts:
            continue
        if any(f.name.startswith(p) or f.name == p for p in SKIP_DEV_PATTERNS):
            continue
        if f.suffix.lower() in (".py", ".jpg", ".jpeg"):
            continue
        out_f = dst_mg / rel
        out_f.parent.mkdir(parents=True, exist_ok=True)
        if f.suffix.lower() == ".png":
            quantize_copy_png(f, out_f, max_dim=420)
        else:
            shutil.copy2(f, out_f)
        count += 1
    return count


LAN_ROOM_REQUIRED_FILES = ("index.html", "lan_client.mjs", "room_server.py")
LAN_ROOM_EXCLUDE_DIRS = {"tests", "__pycache__", "screenshots", "reports", "node_modules", ".git"}
LAN_ROOM_EXCLUDE_PREFIXES = ("test_", "verify_", "e2e_", "simulate_", "build_", "qa_", "raw_sheet_")
LAN_ROOM_RUNTIME_EXTS = {
    ".html", ".htm", ".mjs", ".js", ".css", ".json",
    ".png", ".jpg", ".jpeg", ".webp", ".gif", ".ico", ".svg",
    ".py", ".md", ".txt", ".sh", ".command", ".bat",
    ".wav", ".ogg", ".mp3", ".woff", ".woff2", ".ttf",
}


def copy_lan_room_runtime(dst_lan: Path) -> dict:
    """Copy the LAN room runtime (static page + Python stdlib server + assets + launchers), excluding tests/caches."""
    src_lan = PAW_ROOT / "lan_room"
    if not src_lan.is_dir():
        msg = (
            "lan_room/ 尚未落盘：v1.7.0 H5 必须包含「喵爪同桌」局域网运行时；"
            "如仅做旧版冒烟，可设环境变量 PAW_ALLOW_MISSING_LAN_ROOM=1 临时跳过。"
        )
        if os.environ.get("PAW_ALLOW_MISSING_LAN_ROOM") == "1":
            print(f"[WARN] {msg}")
            return {"present": False, "skipped": True, "files": 0, "bytes": 0, "files_list": []}
        raise RuntimeError(msg)
    missing_required = [rel for rel in LAN_ROOM_REQUIRED_FILES if not (src_lan / rel).is_file()]
    if missing_required:
        raise RuntimeError(f"lan_room/ 运行时核心文件缺失: {missing_required}")

    dst_lan.mkdir(parents=True, exist_ok=True)
    files_list: list[str] = []
    total_bytes = 0
    for f in sorted(src_lan.rglob("*")):
        if not f.is_file():
            continue
        rel = f.relative_to(src_lan)
        if any(part in LAN_ROOM_EXCLUDE_DIRS or part.startswith(".") for part in rel.parts):
            continue
        if any(f.name.startswith(prefix) or f.name == prefix for prefix in LAN_ROOM_EXCLUDE_PREFIXES):
            continue
        if f.name == "mc_balance_report.json" or f.suffix.lower() not in LAN_ROOM_RUNTIME_EXTS:
            continue
        out_f = dst_lan / rel
        out_f.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, out_f)
        if rel.suffix.lower() in (".sh", ".command"):
            out_f.chmod(out_f.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        files_list.append(rel.as_posix())
        total_bytes += out_f.stat().st_size
    return {"present": True, "skipped": False, "files": len(files_list), "bytes": total_bytes, "files_list": files_list}


H5_LAN_LAUNCHER_POSIX = """#!/usr/bin/env bash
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
"""

H5_LAN_LAUNCHER_BAT = """@echo off
chcp 65001 >nul
setlocal
set "PAW_DIR=%~dp0"
if "%PAW_DIR:~-1%"=="\\" set "PAW_DIR=%PAW_DIR:~0,-1%"
if not exist "%PAW_DIR%\\lan_room\\room_server.py" (
  echo [ERROR] 未找到 lan_room\\room_server.py，请确认已完整解压 H5 包。
  pause
  exit /b 1
)
where py >nul 2>nul
if %errorlevel%==0 (
  py -3 "%PAW_DIR%\\lan_room\\room_server.py" --root "%PAW_DIR%" %*
) else (
  python "%PAW_DIR%\\lan_room\\room_server.py" --root "%PAW_DIR%" %*
)
if errorlevel 1 pause
"""


def write_lan_room_launchers(dst_root: Path) -> list[str]:
    """Write top-level LAN room launchers (.sh/.command/.bat) at the H5 package root."""
    sh_path = dst_root / "局域网同桌房间启动器.sh"
    cmd_path = dst_root / "局域网同桌房间启动器.command"
    bat_path = dst_root / "局域网同桌房间启动器.bat"
    sh_path.write_text(H5_LAN_LAUNCHER_POSIX, encoding="utf-8")
    cmd_path.write_text(H5_LAN_LAUNCHER_POSIX, encoding="utf-8")
    bat_path.write_text(H5_LAN_LAUNCHER_BAT.replace("\n", "\r\n"), encoding="utf-8")
    for p in (sh_path, cmd_path):
        p.chmod(p.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return [sh_path.name, cmd_path.name, bat_path.name]


MOBILE_INDEX_HTML = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1, user-scalable=no, viewport-fit=cover" />
  <meta name="apple-mobile-web-app-capable" content="yes" />
  <meta name="theme-color" content="#18131f" />
  <link rel="manifest" href="./manifest.webmanifest" />
  <title>喵爪桌伴 v1.7.0·20 款掌上全家桶 — 局域网同桌·二十四点·萌娘小窝花园</title>
  <style>
    :root {
      --bg: #17121e;
      --card: rgba(34, 25, 44, 0.94);
      --border: rgba(251, 146, 168, 0.28);
      --rose: #e11d48;
      --amber: #f59e0b;
      --text: #f8fafc;
      --sub: #cbd5e1;
    }
    * { box-sizing: border-box; -webkit-tap-highlight-color: transparent; }
    html, body {
      margin: 0;
      padding: 0;
      width: 100%;
      max-width: 100vw;
      min-height: 100%;
      overflow-x: hidden;
      background: var(--bg);
      color: var(--text);
      font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Microsoft YaHei", sans-serif;
      touch-action: manipulation;
    }
    #mobile-shell {
      width: 100%;
      max-width: 680px;
      margin: 0 auto;
      padding: calc(10px + env(safe-area-inset-top, 0px)) 12px calc(76px + env(safe-area-inset-bottom, 0px));
    }
    .hud-bar {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 6px;
      background: rgba(26, 19, 35, 0.96);
      border: 1px solid var(--border);
      border-radius: 16px;
      padding: 8px 11px;
      margin-bottom: 10px;
      position: sticky;
      top: 4px;
      z-index: 20;
      backdrop-filter: blur(10px);
    }
    .hud-chips { display: flex; flex-wrap: wrap; gap: 5px; align-items: center; }
    .chip {
      display: inline-flex;
      align-items: center;
      gap: 3px;
      padding: 3px 9px;
      border-radius: 999px;
      font-size: 12px;
      font-weight: 800;
      background: rgba(244, 63, 94, 0.18);
      border: 1px solid rgba(251, 113, 133, 0.45);
      color: #ffe4e6;
    }
    .card {
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 18px;
      padding: 12px;
      margin-bottom: 10px;
      box-shadow: 0 8px 22px rgba(0, 0, 0, 0.32);
    }
    .pet-box {
      position: relative;
      height: 196px;
      border-radius: 15px;
      background: radial-gradient(circle at 50% 62%, #44253b 0%, #1e1527 100%);
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: flex-end;
      padding-bottom: 10px;
      cursor: pointer;
      overflow: hidden;
    }
    .pet-box img.pet { height: 138px; object-fit: contain; pointer-events: none; }
    .pet-box img.hat { position: absolute; top: 24px; width: 48px; height: 48px; object-fit: contain; pointer-events: none; }
    .bubble {
      position: absolute;
      top: 8px;
      left: 10px;
      right: 10px;
      background: rgba(255, 250, 245, 0.95);
      color: #881337;
      font-size: 12px;
      font-weight: 800;
      padding: 6px 12px;
      border-radius: 999px;
      text-align: center;
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }
    .grid-3 { display: grid; grid-template-columns: repeat(3, 1fr); gap: 7px; }
    .grid-2 { display: grid; grid-template-columns: repeat(2, 1fr); gap: 8px; }
    .m-btn {
      border: 1px solid rgba(251, 191, 36, 0.38);
      background: rgba(51, 38, 64, 0.92);
      color: #fde68a;
      font-size: 13px;
      font-weight: 800;
      padding: 10px 8px;
      border-radius: 13px;
      cursor: pointer;
      text-align: center;
    }
    .m-btn.active, .m-btn.primary {
      background: linear-gradient(135deg, #e11d48, #ea580c);
      border-color: #fda4af;
      color: #ffffff;
    }
    .game-item {
      display: flex;
      align-items: center;
      gap: 10px;
      padding: 10px;
      border-radius: 14px;
      background: rgba(23, 18, 33, 0.88);
      border: 1px solid rgba(251, 191, 36, 0.34);
      margin-bottom: 8px;
      cursor: pointer;
    }
    .game-item.hongshi {
      border-color: rgba(244, 63, 94, 0.78);
      background: linear-gradient(135deg, rgba(78, 22, 41, 0.9), rgba(34, 20, 40, 0.9));
    }
    .game-item img {
      width: 48px;
      height: 48px;
      border-radius: 11px;
      object-fit: contain;
      background: rgba(12, 18, 32, 0.9);
      padding: 3px;
      flex-shrink: 0;
    }
    .tab-dock {
      position: fixed;
      left: 0;
      right: 0;
      bottom: 0;
      z-index: 40;
      background: rgba(22, 16, 30, 0.97);
      border-top: 1px solid var(--border);
      display: grid;
      grid-template-columns: repeat(5, 1fr);
      padding: 5px 6px calc(6px + env(safe-area-inset-bottom, 0px));
      gap: 4px;
    }
    .dock-btn {
      border: none;
      background: transparent;
      color: #94a3b8;
      font-size: 11px;
      font-weight: 800;
      padding: 5px 2px;
      border-radius: 10px;
      cursor: pointer;
      display: flex;
      flex-direction: column;
      align-items: center;
      gap: 2px;
    }
    .dock-btn.on {
      color: #fff1f2;
      background: rgba(225, 29, 72, 0.28);
    }
    /* Full-bleed mobile touch game stage */
    #game-overlay {
      position: fixed;
      inset: 0;
      z-index: 80;
      background: #120d18;
      display: none;
      flex-direction: column;
      padding-top: env(safe-area-inset-top, 0px);
      padding-bottom: env(safe-area-inset-bottom, 0px);
    }
    #game-overlay.open { display: flex; }
    .overlay-bar {
      height: 40px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding: 0 10px;
      background: #1f1526;
      border-bottom: 1px solid var(--border);
      flex-shrink: 0;
    }
    #mobile-game-frame {
      flex: 1;
      width: 100%;
      border: none;
      background: #18131e;
      display: block;
    }
    .quiz-opt {
      width: 100%;
      text-align: left;
      padding: 11px 12px;
      border-radius: 12px;
      border: 1px solid rgba(148, 163, 184, 0.3);
      background: rgba(45, 34, 62, 0.9);
      color: #f8fafc;
      font-size: 13.5px;
      font-weight: 700;
      margin-bottom: 8px;
      cursor: pointer;
    }
    .quiz-opt.ok { background: rgba(16, 185, 129, 0.28); border-color: #34d399; }
    .quiz-opt.bad { background: rgba(244, 63, 94, 0.25); border-color: #fb7185; }
    @media (orientation: landscape) and (max-height: 460px) {
      #mobile-shell {
        max-width: 100vw;
        padding-bottom: 58px;
      }
      .pet-box { height: 146px; }
      .pet-box img.pet { height: 102px; }
    }
  </style>
</head>
<body>
  <div id="mobile-shell">
    <header class="hud-bar">
      <div class="hud-chips">
        <span class="chip">🪙 <b id="ui-coins">180</b></span>
        <span class="chip">🍚 <b id="ui-fish">5</b></span>
        <span class="chip">💗 <b id="ui-love">Lv.1</b></span>
      </div>
      <button id="btn-mute" class="m-btn" style="padding:4px 10px;font-size:11.5px;" type="button">🔊 音效</button>
    </header>

    <main id="tab-content"></main>
  </div>

  <nav class="tab-dock" aria-label="掌上底部导航">
    <button class="dock-btn on" data-tab="pet" type="button"><span>🐾</span><span>萌伴</span></button>
    <button class="dock-btn" data-tab="world" type="button"><span>🏡</span><span>小窝花园</span></button>
    <button class="dock-btn" data-tab="games" type="button"><span>🃏</span><span id="dock-games-lbl">20款棋牌</span></button>
    <button class="dock-btn" data-tab="quiz" type="button"><span>🧠</span><span>253题</span></button>
    <button class="dock-btn" data-tab="codex" type="button"><span>📖</span><span id="dock-codex-lbl">25贴纸</span></button>
  </nav>

  <div id="game-overlay" role="dialog" aria-label="掌上触屏牌桌">
    <div class="overlay-bar">
      <button id="btn-back-hall" class="m-btn" style="padding:4px 11px;font-size:12px;" type="button">← 返回大厅</button>
      <strong id="overlay-title" style="font-size:13px;color:#fde68a;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">🍓 萌爪东北红十</strong>
      <span class="chip" id="overlay-coins">🪙 180</span>
    </div>
    <iframe id="mobile-game-frame" title="喵爪掌上沙盒" src="about:blank"></iframe>
  </div>

  <script>
  (() => {
    "use strict";
    const SAVE_KEY = "paw_save_v16";
    const CHARS = {
      whale: { id: "whale", name: "汐汐", emo: "🐳", sprite: "./assets/pets/whale.png", greet: "噗噜噜～手机触屏也能打东北红十和软萌麻将啦！" },
      cat:   { id: "cat",   name: "奶橘", emo: "🐱", sprite: "./assets/pets/cat.png",   greet: "喵呜～来亮红十翻倍或者搓一把血战川麻嘛！" },
      fox:   { id: "fox",   name: "雪团", emo: "🦊", sprite: "./assets/pets/fox.png",   greet: "大尾巴给你暖手～小窝花茶都泡好啦！" }
    };
    const HATS = [
      { id: "hat_none", name: "自然耳饰", icon: "🐾", cost: 0, sprite: "" },
      { id: "hat_bow", name: "蝴蝶结", icon: "🎀", cost: 60, sprite: "./assets/hats/hat_bow.png" },
      { id: "hat_sakura", name: "樱花簪", icon: "🌸", cost: 90, sprite: "./assets/hats/hat_sakura.png" },
      { id: "hat_phd", name: "学士帽", icon: "🎓", cost: 120, sprite: "./assets/hats/hat_phd.png" },
      { id: "hat_crown", name: "小皇冠", icon: "👑", cost: 160, sprite: "./assets/hats/hat_crown.png" }
    ];
    const FLOWERS = [
      { id: "daisy", name: "晨露小雏菊", cost: 15, reward: 32 },
      { id: "tulip", name: "蜜桃郁金香", cost: 22, reward: 45 },
      { id: "hydrangea", name: "晴空绣球花", cost: 30, reward: 60 },
      { id: "lily", name: "月光白百合", cost: 38, reward: 76 },
      { id: "snowlotus", name: "极光雪莲", cost: 48, reward: 96 },
      { id: "starrose", name: "星夜玫瑰", cost: 60, reward: 120 }
    ];
    const FISH_LIST = [
      { id: "crucian", name: "荷塘小银鲫", coins: 18 },
      { id: "shrimp", name: "晶莹青河虾", coins: 22 },
      { id: "koi", name: "红白福气锦鲤", coins: 35 },
      { id: "puffer", name: "气鼓鼓小河豚", coins: 40 },
      { id: "goldcrab", name: "抱钳金绒蟹", coins: 46 },
      { id: "jellyfish", name: "桃花水母", coins: 58 },
      { id: "miniwhale", name: "袖珍蓝鲸", coins: 72 },
      { id: "dragonkoi", name: "流金龙须鲤", coins: 80 }
    ];
    const BASE_STICKERS = [
      { stickerId: "stk_garden_first_bloom", title: "初绽花语纪念章", source: "后花园种花收获" },
      { stickerId: "stk_pond_first_catch", title: "荷塘初钓纪念章", source: "后花园荷塘垂钓" },
      { stickerId: "stk_cozy_nest_decorator", title: "暖窝筑梦纪念章", source: "温馨小窝插花养鱼" },
      { stickerId: "stk_trivia_scholar", title: "博学萌爪纪念章", source: "253题动物冷知识" },
      { stickerId: "stk_quiet_desk_companion", title: "静默伴读纪念章", source: "25分钟专注伴读" }
    ];

    function todayStr(ms = Date.now()) {
      const d = new Date(ms);
      return d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0");
    }

    const FOCUS_LINES = {
      done: {
        whale: [
          "🌊 这段{min}分钟的专注已轻轻靠岸，汐汐送来一阵海风，陪你转转肩膀再出发。",
          "🐳 {min}分钟的专注化作晶亮泡泡啦，先喝口温水，让心里的小海湾也润一润。",
          "🫧 你把{min}分钟稳稳放进了今日的贝壳，汐汐陪你望望远处，让眼睛吹吹海风。",
          "✦ 专注的{min}分钟圆满收进蓝色潮汐里，来伸伸手臂吧，肩头也值得一朵浪花。",
          "🌊 这一程{min}分钟已抵达温柔海岸，温茶热气正好升起，喝口水再看看远方。",
          "🐳 {min}分钟的专注结成透亮海珠，汐汐轻轻摆尾，提醒你松开肩颈听会儿潮声。"
        ],
        cat: [
          "🐾 {min}分钟的专注完成啦，奶橘把小爪搭在阳光里，陪你转转肩膀伸个懒腰喵。",
          "🐱 这段{min}分钟被你认真照顾好啦，先喝口温水，奶橘的呼噜声替你暖着座位喵。",
          "🍊 你完成了{min}分钟的专注，小鱼干形状的云路过窗边，抬眼看看让眼睛歇歇。",
          "✦ {min}分钟顺顺当当收好啦，奶橘拍拍软垫，邀你放松肩颈晒一会儿小太阳喵。",
          "🐾 这趟{min}分钟的专注圆满到站，奶橘送上一声软呼噜，喝口水再摸摸暖杯子喵。",
          "🐱 专注的{min}分钟已经妥帖收进软窝，奶橘替你留好暖阳，起身伸伸腰喝点水吧。"
        ],
        fox: [
          "❄️ {min}分钟的专注已化作一缕星光，雪团轻拢绒尾，邀你舒展肩背让呼吸慢下来。",
          "🦊 你完成了{min}分钟的安静旅程，暖灯仍在桌边亮着，喝口温水让喉间也暖一些。",
          "✦ 这段{min}分钟已稳稳落进极光深处，雪团陪你望向远方，让眼睛在柔光里稍歇。",
          "💠 {min}分钟的专注如冬樱静静盛放，雪团为你留一方暖意，轻转肩颈再赏片刻天色。",
          "❄️ 今日的{min}分钟已点亮一盏小灯，雪团轻摇蓬松长尾，提醒你喝水润润安静时光。",
          "🦊 这场{min}分钟的专注温柔落幕，冬樱映着桌边暖灯，饮一口温水再舒展肩背。"
        ]
      },
      early: {
        whale: [
          "🫧 这{min}分钟已被海湾温柔收好，提前靠岸也不扣减、无压力，汐汐陪你歇歇。",
          "🐳 先停下也没关系，{min}分钟也有自己的微光，零扣分无负担，喝口温水就好。"
        ],
        cat: [
          "🐾 这{min}分钟已经暖进小窝啦，提前停下也不扣减、无压力，奶橘陪你伸懒腰喵。",
          "🐱 想休息就先歇歇，{min}分钟也值得收好，零扣分无压力，小爪一直陪着你喵。"
        ],
        fox: [
          "❄️ 雪团将这{min}分钟妥帖藏进星光，提前结束也不扣减、无压力，安心歇一歇吧。",
          "🦊 在这里稍作停留也好，{min}分钟自有温度，零扣分无压力，暖灯依旧为你亮着。"
        ]
      }
    };
    const _focusCursor = {};
    function pickFocusLine(kind, cid, mins) {
      const pool = (FOCUS_LINES[kind] && FOCUS_LINES[kind][cid]) || FOCUS_LINES[kind].whale;
      const k = kind + "_" + cid;
      const idx = Number(_focusCursor[k] || 0) % pool.length;
      _focusCursor[k] = idx + 1;
      return pool[idx].replace(/\{min\}/g, String(Math.max(1, Math.round(Number(mins) || 1))));
    }

    function loadSave() {
      const def = {
        v: 16, charId: "whale", coins: 180, fish: 5, loveLv: 1, loveExp: 20, muted: false,
        equippedHat: "hat_none", shopOwned: ["hat_none"], ambientOn: false,
        vases: ["daisy", "hydrangea", null, null], aquarium: ["crucian", "koi"],
        plots: [{ fid: "daisy", st: 2 }, { fid: "tulip", st: 1 }, { fid: null, st: 0 }, { fid: null, st: 0 }],
        unlockedStickers: [], codex: { flowers: { daisy: todayStr() }, fish: { crucian: todayStr() }, stickers: {} },
        minigameRecords: {}, settledIds: [], quizSeen: [], quizCombo: 0,
        focusCustomMin: 35,
        focusTimer: { status: "idle", sessionId: "", durationMin: 25, totalDurationMs: 1500000, targetEndTs: 0, pausedRemainingMs: 0, soundMode: "silent" },
        focusLedger: { settledSessionIds: [], dailyMinutesByDate: {}, dailySessionsByDate: {}, totalMinutes: 0, totalSessions: 0 },
        careReminders: {
          preferences: {
            water: { enabled: false, intervalMin: 45, nextDueTs: null, snoozeUntilTs: null },
            eyes: { enabled: false, intervalMin: 30, nextDueTs: null, snoozeUntilTs: null },
            stretch: { enabled: false, intervalMin: 60, nextDueTs: null, snoozeUntilTs: null }
          },
          deferredTypes: [],
          activeBubble: null,
          dndDate: null,
          day: todayStr(),
          todayCounts: { water: 0, eyes: 0, stretch: 0 },
          dailyRewardedCheckIns: 0,
          completedIds: [],
          sequence: 0
        },
        gardenHelper: {
          enabled: false,
          helperId: "whale",
          helperAssignedAt: 0,
          lastHarvestTs: 0,
          pendingReport: null,
          claimedWindowIds: [],
          totalFlowersHarvested: 0,
          totalCoinsHarvested: 0,
          harvestedBySpecies: { daisy: 0, tulip: 0, hydrangea: 0, lily: 0, snowlotus: 0, starrose: 0 }
        }
      };
      try {
        const raw = localStorage.getItem(SAVE_KEY);
        if (raw) {
          const parsed = JSON.parse(raw);
          const merged = Object.assign(def, parsed, {
            codex: Object.assign(def.codex, (parsed && parsed.codex) || {}),
            focusTimer: Object.assign(def.focusTimer, (parsed && parsed.focusTimer) || {}),
            focusLedger: Object.assign(def.focusLedger, (parsed && parsed.focusLedger) || {}),
            careReminders: Object.assign(def.careReminders, (parsed && parsed.careReminders) || {}),
            gardenHelper: Object.assign(def.gardenHelper, (parsed && parsed.gardenHelper) || {})
          });
          return merged;
        }
      } catch (_) {}
      return def;
    }

    const S = loadSave();
    function persist() {
      try { localStorage.setItem(SAVE_KEY, JSON.stringify(S)); } catch (_) {}
      document.getElementById("ui-coins").textContent = String(S.coins);
      document.getElementById("ui-fish").textContent = String(S.fish);
      document.getElementById("ui-love").textContent = "Lv." + S.loveLv + "(" + S.loveExp + "%)";
      document.getElementById("overlay-coins").textContent = "🪙 " + S.coins;
      document.getElementById("btn-mute").textContent = S.muted ? "🔇 静音" : "🔊 音效";
    }

    let audioCtx = null;
    function chime(f1 = 587, f2 = 880, dur = 0.1) {
      if (S.muted) return;
      try {
        const AC = window.AudioContext || window.webkitAudioContext;
        if (!AC) return;
        if (!audioCtx) audioCtx = new AC();
        const osc = audioCtx.createOscillator();
        const g = audioCtx.createGain();
        osc.frequency.setValueAtTime(f1, audioCtx.currentTime);
        osc.frequency.exponentialRampToValueAtTime(f2, audioCtx.currentTime + dur);
        g.gain.setValueAtTime(0.05, audioCtx.currentTime);
        g.gain.exponentialRampToValueAtTime(0.001, audioCtx.currentTime + dur);
        osc.connect(g); g.connect(audioCtx.destination);
        osc.start(); osc.stop(audioCtx.currentTime + dur);
      } catch (_) {}
    }

    function addLove(n) {
      S.loveExp += n;
      while (S.loveExp >= 100) { S.loveExp -= 100; S.loveLv += 1; }
    }
    function unlockSticker(id) {
      if (!id) return;
      if (!S.unlockedStickers.includes(id)) S.unlockedStickers.push(id);
      if (!S.codex.stickers[id]) S.codex.stickers[id] = todayStr();
    }

    // PAW-201 Mobile H5 Timestamp Focus Timer & Daily/Weekly Ledger
    let h5FocusTicker = null;
    function clampFocusMin(v) {
      return Math.max(5, Math.min(120, Math.round(Number(v) || 25)));
    }
    function getFocusSnap(nowMs = Date.now()) {
      const ft = S.focusTimer || { status: "idle", durationMin: 25 };
      const totalMs = Math.max(1000, Number(ft.totalDurationMs) || clampFocusMin(ft.durationMin) * 60000);
      if (ft.status !== "running" && ft.status !== "paused") {
        const sec = clampFocusMin(ft.durationMin) * 60;
        return { status: "idle", remainingMs: sec * 1000, mmss: String(Math.floor(sec / 60)).padStart(2, "0") + ":00", pct: 0, due: false };
      }
      const remMs = ft.status === "running"
        ? Math.max(0, Math.min(totalMs, Number(ft.targetEndTs || 0) - nowMs))
        : Math.max(0, Math.min(totalMs, Number(ft.pausedRemainingMs || 0)));
      const sec = Math.ceil(remMs / 1000);
      const mmss = String(Math.floor(sec / 60)).padStart(2, "0") + ":" + String(sec % 60).padStart(2, "0");
      return { status: ft.status, remainingMs: remMs, mmss, pct: Math.round((1 - remMs / totalMs) * 100), due: ft.status === "running" && remMs <= 0 };
    }
    function getFocusStats(nowMs = Date.now()) {
      const fl = S.focusLedger || (S.focusLedger = { settledSessionIds: [], dailyMinutesByDate: {}, dailySessionsByDate: {}, totalMinutes: 0, totalSessions: 0 });
      const day = todayStr(nowMs);
      const mon = new Date(nowMs);
      mon.setHours(12, 0, 0, 0);
      mon.setDate(mon.getDate() - ((mon.getDay() + 6) % 7));
      let weekMin = 0;
      for (let i = 0; i < 7; i++) {
        const d = new Date(mon.getTime());
        d.setDate(mon.getDate() + i);
        weekMin += Number((fl.dailyMinutesByDate || {})[todayStr(d.getTime())] || 0);
      }
      const badge = weekMin >= 300 ? "🏡 星海小屋" : (weekMin >= 180 ? "🏮 冬樱暖灯" : (weekMin >= 90 ? "🐾 暖阳软垫" : (weekMin >= 25 ? "🐚 微光贝壳" : "🌱 静心启程")));
      const nextTarget = weekMin < 25 ? 25 : (weekMin < 90 ? 90 : (weekMin < 180 ? 180 : 300));
      return {
        todaySessions: Number((fl.dailySessionsByDate || {})[day] || 0),
        todayMinutes: Number((fl.dailyMinutesByDate || {})[day] || 0),
        weekMinutes: weekMin,
        totalMinutes: Number(fl.totalMinutes || 0),
        totalSessions: Number(fl.totalSessions || 0),
        badge,
        nextTarget
      };
    }
    function settleMobileFocus(sid, durMin, nowMs = Date.now()) {
      const fl = S.focusLedger || (S.focusLedger = { settledSessionIds: [], dailyMinutesByDate: {}, dailySessionsByDate: {}, totalMinutes: 0, totalSessions: 0 });
      if (!Array.isArray(fl.settledSessionIds)) fl.settledSessionIds = [];
      if (!sid || fl.settledSessionIds.includes(sid)) {
        return { deduplicated: true, coinsGain: 0, loveGain: 0, minutesAdded: 0 };
      }
      fl.settledSessionIds.push(sid);
      const mins = clampFocusMin(durMin);
      const coinsGain = Math.min(60, Math.max(12, mins));
      const loveGain = Math.min(25, Math.max(6, Math.round(mins * 0.4)));
      const day = todayStr(nowMs);
      fl.dailyMinutesByDate = fl.dailyMinutesByDate || {};
      fl.dailySessionsByDate = fl.dailySessionsByDate || {};
      fl.dailyMinutesByDate[day] = Number(fl.dailyMinutesByDate[day] || 0) + mins;
      fl.dailySessionsByDate[day] = Number(fl.dailySessionsByDate[day] || 0) + 1;
      fl.totalMinutes = Number(fl.totalMinutes || 0) + mins;
      fl.totalSessions = Number(fl.totalSessions || 0) + 1;
      S.coins += coinsGain;
      addLove(loveGain);
      unlockSticker("stk_quiet_desk_companion");
      if (S.focusTimer && S.focusTimer.sessionId === sid) {
        S.focusTimer = { status: "idle", sessionId: "", durationMin: mins, totalDurationMs: mins * 60000, targetEndTs: 0, pausedRemainingMs: 0, soundMode: S.focusTimer.soundMode || "silent" };
      }
      if (S.dailyTodos && S.dailyTodos.activeFocusTodoId) {
        const td = (S.dailyTodos.items || []).find((x) => x.id === S.dailyTodos.activeFocusTodoId);
        if (td) td.focusMinutes = Number(td.focusMinutes || 0) + mins;
        S.dailyTodos.activeFocusTodoId = null;
      }
      const mergedCare = flushMobileCareAfterFocus(nowMs);
      bubbleMsg = mergedCare ? mergedCare.text : (pickFocusLine("done", S.charId, mins) + " (+" + coinsGain + "🪙)");
      chime(523, 987, 0.16);
      syncMobileFocusHeartbeat();
      persist();
      renderTab();
      return { deduplicated: false, coinsGain, loveGain, minutesAdded: mins, mergedCare };
    }
    function startMobileFocus(mins, opts = null) {
      const m = clampFocusMin(mins);
      const nowMs = Date.now();
      const durMs = (opts && Number(opts._testDurationMs) >= 200) ? Math.round(Number(opts._testDurationMs)) : m * 60000;
      const snd = (S.focusTimer && S.focusTimer.soundMode === "ambient") ? "ambient" : "silent";
      const sid = "mft_" + nowMs + "_" + Math.random().toString(36).slice(2, 8);
      S.focusTimer = { status: "running", sessionId: sid, durationMin: m, totalDurationMs: durMs, targetEndTs: nowMs + durMs, pausedRemainingMs: 0, soundMode: snd };
      reconcileMobileCare(nowMs);
      bubbleMsg = CHARS[S.charId].emo + " 已开启 " + m + " 分钟" + (snd === "ambient" ? "轻音" : "静音") + "专注伴读，安心忙吧～";
      if (snd === "ambient") chime(392, 523, 0.16);
      syncMobileFocusHeartbeat();
      persist();
      renderTab();
      return S.focusTimer;
    }
    function togglePauseMobileFocus() {
      const nowMs = Date.now();
      if (!S.focusTimer || S.focusTimer.status === "idle") return;
      if (S.focusTimer.status === "running") {
        const snap = getFocusSnap(nowMs);
        if (snap.due) { settleMobileFocus(S.focusTimer.sessionId, S.focusTimer.durationMin, nowMs); return; }
        S.focusTimer.status = "paused";
        S.focusTimer.pausedRemainingMs = snap.remainingMs;
        S.focusTimer.targetEndTs = 0;
        bubbleMsg = "⏸ 专注已暂停（剩 " + snap.mmss + "），随时继续～";
      } else {
        S.focusTimer.status = "running";
        S.focusTimer.targetEndTs = nowMs + Math.max(1000, Number(S.focusTimer.pausedRemainingMs || 60000));
        S.focusTimer.pausedRemainingMs = 0;
        bubbleMsg = "▶ 继续温柔陪伴你专注～";
      }
      syncMobileFocusHeartbeat();
      persist();
      renderTab();
    }
    function stopMobileFocusEarly() {
      const snap = getFocusSnap(Date.now());
      const totMs = Math.max(60000, Number(S.focusTimer?.totalDurationMs) || 1500000);
      const elapsed = Math.max(1, Math.round((totMs - snap.remainingMs) / 60000) || 1);
      const prevDur = clampFocusMin(S.focusTimer?.durationMin || 25);
      const prevSnd = S.focusTimer?.soundMode || "silent";
      S.focusTimer = { status: "idle", sessionId: "", durationMin: prevDur, totalDurationMs: prevDur * 60000, targetEndTs: 0, pausedRemainingMs: 0, soundMode: prevSnd };
      bubbleMsg = pickFocusLine("early", S.charId, elapsed);
      syncMobileFocusHeartbeat();
      persist();
      renderTab();
    }
    function syncMobileFocusHeartbeat() {
      const running = Boolean(S.focusTimer && S.focusTimer.status === "running");
      if (running && !h5FocusTicker) {
        h5FocusTicker = setInterval(() => {
          const snap = getFocusSnap(Date.now());
          if (snap.due) {
            settleMobileFocus(S.focusTimer.sessionId, S.focusTimer.durationMin, Date.now());
            return;
          }
          const el = document.getElementById("m-focus-mmss");
          const bar = document.getElementById("m-focus-bar");
          if (el) el.textContent = snap.mmss;
          if (bar) bar.style.width = snap.pct + "%";
        }, 1000);
      } else if (!running && h5FocusTicker) {
        clearInterval(h5FocusTicker);
        h5FocusTicker = null;
      }
    }

    // PAW-202 Mobile H5 Gentle Hydration, Eye-Care & Stretch Reminders (Default ALL OFF, Focus-Deferred, 100x Idempotent)
    const M_CARE_TYPES = ["water", "eyes", "stretch"];
    const M_CARE_META = {
      water: { icon: "💧", label: "温柔喝水", doneBtn: "✓ 已喝水", phrase: "喝一小口温水", defMin: 45 },
      eyes: { icon: "🌿", label: "远眺护眼", doneBtn: "✓ 已护眼", phrase: "望望远处歇歇眼", defMin: 30 },
      stretch: { icon: "🧘", label: "久坐舒展", doneBtn: "✓ 已舒展", phrase: "起身伸个小懒腰", defMin: 60 }
    };
    const M_CARE_LINES = {
      whale: {
        water: ["💧汐汐捧来一杯温水，若你愿意，就让小小潮汐轻轻润润唇边吧。", "🐳海风把杯沿吹得暖暖的，有空时陪汐汐喝一小口清水也很好呀。"],
        eyes: ["🫧汐汐把目光寄向远处云朵，若你愿意，也让眼睛去窗外散散步。", "🐳若已近看二十分钟，可望向六米外二十秒，让视线伴海风歇歇。"],
        stretch: ["🐳汐汐轻轻摆了摆尾巴，若身体愿意，也起身伸个舒服的小懒腰吧。", "🫧小泡泡从肩头慢慢升起，有空时松松肩膀，让双臂像海草轻轻摇。"]
      },
      cat: {
        water: ["☀️奶橘把小水杯挪到阳光里，若你愿意，就捧起来慢慢喝上一口吧。", "🐱软爪轻轻碰了碰杯垫，有空时喝点水，让这段午后也温温柔柔的。"],
        eyes: ["☀️奶橘正望着远处摇晃的树影，若你愿意，也让目光去窗外晒晒暖。", "🐱若已近看二十分钟，可看看六米外二十秒，奶橘陪你安静歇歇眼。"],
        stretch: ["🐱奶橘在软垫上伸了个懒腰，若你也想动动，可以慢慢起身舒展呀。", "🐾软爪向上轻轻探了探，邀请你松开肩膀，按舒服的幅度伸伸手臂。"]
      },
      fox: {
        water: ["❄️雪团用蓬尾围住杯边暖意，若你愿意，就慢慢喝一小口温水吧。", "🌟桌灯照着清水里的小星点，有空时捧起杯子，让这一刻温暖些吧。"],
        eyes: ["🌟雪团望向很远的星光，若你愿意，也让视线离开屏幕去远处歇歇。", "🦊若已近看二十分钟，可远望六米外二十秒，让眼睛安静停留片刻。"],
        stretch: ["🦊雪团轻轻舒开蓬松尾巴，若身体愿意，也慢慢起身伸一个小懒腰。", "❄️冬樱在窗外舒展着枝条，有空时松松肩膀，让手臂也轻轻展开吧。"]
      }
    };
    let h5CareOpen = false;
    function clampCareMin(v) { return Math.max(30, Math.min(180, Math.round(Number(v) || 45))); }
    function ensureCareState(nowMs = Date.now()) {
      const day = todayStr(nowMs);
      if (!S.careReminders || typeof S.careReminders !== "object") S.careReminders = {};
      const c = S.careReminders;
      c.preferences = c.preferences && typeof c.preferences === "object" ? c.preferences : {};
      for (const t of M_CARE_TYPES) {
        const p = c.preferences[t] || {};
        const en = p.enabled === true;
        const iv = clampCareMin(p.intervalMin || M_CARE_META[t].defMin);
        c.preferences[t] = {
          enabled: en,
          intervalMin: iv,
          nextDueTs: en ? (Number(p.nextDueTs) > 0 ? Number(p.nextDueTs) : nowMs + iv * 60000) : null,
          snoozeUntilTs: en && Number(p.snoozeUntilTs) > 0 ? Number(p.snoozeUntilTs) : null
        };
      }
      if (c.day !== day) {
        c.day = day;
        c.todayCounts = { water: 0, eyes: 0, stretch: 0 };
        c.dailyRewardedCheckIns = 0;
      }
      c.todayCounts = Object.assign({ water: 0, eyes: 0, stretch: 0 }, c.todayCounts || {});
      c.dailyRewardedCheckIns = Math.max(0, Math.min(8, Number(c.dailyRewardedCheckIns) || 0));
      if (c.dndDate !== day) c.dndDate = null;
      c.deferredTypes = Array.isArray(c.deferredTypes) ? M_CARE_TYPES.filter((t) => c.deferredTypes.includes(t) && c.preferences[t].enabled) : [];
      c.completedIds = Array.isArray(c.completedIds) ? c.completedIds.slice(-200) : [];
      c.sequence = Math.max(0, Math.round(Number(c.sequence) || 0));
      return c;
    }
    function isMobileFocusBusy() {
      return Boolean(S.focusTimer && (S.focusTimer.status === "running" || S.focusTimer.status === "paused"));
    }
    function emitMobileCareBubble(types, nowMs, merged) {
      const c = ensureCareState(nowMs);
      const ord = M_CARE_TYPES.filter((t) => types.includes(t) && c.preferences[t].enabled);
      if (!ord.length) return null;
      for (const t of ord) {
        c.preferences[t].nextDueTs = nowMs + c.preferences[t].intervalMin * 60000;
        c.preferences[t].snoozeUntilTs = null;
      }
      c.sequence += 1;
      const cid = CHARS[S.charId] ? S.charId : "whale";
      let text = "";
      let doneBtn = "";
      if (merged || ord.length > 1) {
        const ph = ord.map((t) => M_CARE_META[t].phrase).join("、");
        text = CHARS[cid].emo + " 这一段专注结束啦，若此刻方便，可以" + ph + "，照自己的节奏歇歇～";
        doneBtn = "✓ " + ord.map((t) => M_CARE_META[t].doneBtn.replace("✓ ", "")).join("/") + " (+小鼓励)";
      } else {
        const t0 = ord[0];
        const pool = M_CARE_LINES[cid][t0];
        text = pool[c.sequence % pool.length];
        doneBtn = M_CARE_META[t0].doneBtn + " (+小鼓励)";
      }
      c.activeBubble = { eventId: "mcare_" + c.sequence + "_" + nowMs, types: ord, merged: Boolean(merged || ord.length > 1), text, doneBtn };
      return c.activeBubble;
    }
    function reconcileMobileCare(nowMs = Date.now()) {
      const c = ensureCareState(nowMs);
      const due = M_CARE_TYPES.filter((t) => {
        const p = c.preferences[t];
        return p.enabled && Math.max(Number(p.nextDueTs || Infinity), Number(p.snoozeUntilTs || 0)) <= nowMs;
      });
      if (isMobileFocusBusy()) {
        const set = new Set(c.deferredTypes.concat(due));
        if (c.activeBubble && Array.isArray(c.activeBubble.types)) c.activeBubble.types.forEach((t) => set.add(t));
        c.activeBubble = null;
        c.deferredTypes = M_CARE_TYPES.filter((t) => set.has(t) && c.preferences[t].enabled);
        due.forEach((t) => { c.preferences[t].nextDueTs = nowMs + c.preferences[t].intervalMin * 60000; c.preferences[t].snoozeUntilTs = null; });
        return null;
      }
      if (c.dndDate === c.day) { c.activeBubble = null; return null; }
      if (c.activeBubble) return c.activeBubble;
      const pend = M_CARE_TYPES.filter((t) => (c.deferredTypes.includes(t) || due.includes(t)) && c.preferences[t].enabled);
      if (pend.length) {
        const wasDef = c.deferredTypes.length > 0;
        c.deferredTypes = [];
        emitMobileCareBubble(pend, nowMs, wasDef || pend.length > 1);
      }
      return c.activeBubble;
    }
    function flushMobileCareAfterFocus(nowMs = Date.now()) {
      const c = ensureCareState(nowMs);
      const due = M_CARE_TYPES.filter((t) => c.preferences[t].enabled && Math.max(Number(c.preferences[t].nextDueTs || Infinity), Number(c.preferences[t].snoozeUntilTs || 0)) <= nowMs);
      const set = new Set(c.deferredTypes.concat(due));
      const pend = M_CARE_TYPES.filter((t) => set.has(t) && c.preferences[t].enabled);
      c.deferredTypes = [];
      if (c.dndDate !== c.day && pend.length) {
        return emitMobileCareBubble(pend, nowMs, true);
      }
      return null;
    }
    function setMobileCarePref(type, patch, nowMs = Date.now()) {
      const c = ensureCareState(nowMs);
      if (!M_CARE_META[type]) return null;
      const p = c.preferences[type];
      const wasEn = p.enabled;
      const prevIv = p.intervalMin;
      if (patch && "enabled" in patch) p.enabled = Boolean(patch.enabled);
      if (patch && "intervalMin" in patch) p.intervalMin = clampCareMin(patch.intervalMin);
      if (!p.enabled) {
        p.nextDueTs = null; p.snoozeUntilTs = null;
        c.deferredTypes = c.deferredTypes.filter((t) => t !== type);
        if (c.activeBubble) {
          c.activeBubble.types = c.activeBubble.types.filter((t) => t !== type);
          if (!c.activeBubble.types.length) c.activeBubble = null;
        }
      } else if (!wasEn || prevIv !== p.intervalMin) {
        const testMs = (patch && Number(patch._testDueInMs) >= 50) ? Math.round(Number(patch._testDueInMs)) : p.intervalMin * 60000;
        p.nextDueTs = nowMs + testMs;
        p.snoozeUntilTs = null;
      }
      reconcileMobileCare(nowMs);
      persist();
      renderTab();
      return p;
    }
    function completeMobileCare(explicitId = null, nowMs = Date.now()) {
      const c = ensureCareState(nowMs);
      const eid = explicitId || (c.activeBubble && c.activeBubble.eventId) || "";
      if (!eid) return { deduplicated: false, completed: false, coinsGain: 0, loveGain: 0 };
      if (c.completedIds.includes(eid)) return { deduplicated: true, completed: false, coinsGain: 0, loveGain: 0 };
      reconcileMobileCare(nowMs);
      if (!c.activeBubble || c.activeBubble.eventId !== eid) return { deduplicated: false, completed: false, coinsGain: 0, loveGain: 0 };
      c.completedIds.push(eid);
      const types = c.activeBubble.types.slice();
      types.forEach((t) => { c.todayCounts[t] = Number(c.todayCounts[t] || 0) + 1; });
      if (S.dailyTodos && typeof S.dailyTodos === "object") {
        S.dailyTodos.careDailyByDate = S.dailyTodos.careDailyByDate || {};
        S.dailyTodos.careDailyByDate[c.day] = Object.assign({}, c.todayCounts);
      }
      const reward = c.dailyRewardedCheckIns < 8;
      const coinsGain = reward ? 4 : 0;
      const loveGain = reward ? 3 : 0;
      if (reward) {
        c.dailyRewardedCheckIns += 1;
        S.coins += coinsGain;
        addLove(loveGain);
      }
      c.activeBubble = null;
      bubbleMsg = CHARS[S.charId].emo + " 谢谢你温柔照顾自己～" + (coinsGain > 0 ? " (+" + coinsGain + "🪙 +" + loveGain + "亲密)" : "");
      chime(587, 880, 0.12);
      persist();
      renderTab();
      return { deduplicated: false, completed: true, eventId: eid, coinsGain, loveGain, todayCounts: Object.assign({}, c.todayCounts) };
    }
    function snoozeMobileCare(mins = 15, nowMs = Date.now()) {
      const c = ensureCareState(nowMs);
      if (!c.activeBubble) return { snoozed: false };
      c.activeBubble.types.forEach((t) => {
        c.preferences[t].snoozeUntilTs = nowMs + mins * 60000;
        c.preferences[t].nextDueTs = c.preferences[t].snoozeUntilTs;
      });
      c.activeBubble = null;
      bubbleMsg = "🫧 好哒，" + mins + " 分钟后再轻轻提醒你～";
      persist();
      renderTab();
      return { snoozed: true };
    }
    function enableMobileCareDnd(nowMs = Date.now()) {
      const c = ensureCareState(nowMs);
      c.dndDate = c.day;
      c.activeBubble = null;
      bubbleMsg = "🌙 今日健康轻提醒已免打扰，明天自动恢复～";
      persist();
      renderTab();
      return { dndToday: true };
    }

    // PAW-204 Mobile H5 Offline Garden Helper (Rusty-Style 6-Flower Passive Care, 24h Cap, 0 Wilting, Clock-Rollback Safe)
    const M_GH_FLOWERS = ["daisy", "tulip", "hydrangea", "lily", "snowlotus", "starrose"];
    const M_GH_COINS = { daisy: 6, tulip: 9, hydrangea: 12, lily: 12, snowlotus: 15, starrose: 22 };
    const M_GH_MIN_MS = 5 * 60 * 1000;
    const M_GH_MAX_MS = 24 * 60 * 60 * 1000;
    const M_GH_HOUR_MS = 60 * 60 * 1000;
    const M_GH_FIRST4 = {
      whale: ["hydrangea", "daisy", "snowlotus", "starrose"],
      cat: ["lily", "tulip", "hydrangea", "starrose"],
      fox: ["snowlotus", "starrose", "daisy", "tulip"]
    };
    const M_GH_NEXT20 = [
      "lily", "tulip", "daisy", "hydrangea", "snowlotus", "starrose", "daisy", "tulip", "hydrangea", "lily",
      "daisy", "tulip", "hydrangea", "lily", "daisy", "tulip", "hydrangea", "lily", "tulip", "tulip"
    ];
    const M_GH_KNOTS = [
      { ms: M_GH_MIN_MS, flowers: 1, love: 2 },
      { ms: M_GH_HOUR_MS, flowers: 4, love: 6 },
      { ms: 8 * M_GH_HOUR_MS, flowers: 14, love: 15 },
      { ms: M_GH_MAX_MS, flowers: 24, love: 25 }
    ];
    const M_GH_SPEC = {
      whale: "晨露润泽·偏爱绣球与雏菊",
      cat: "松土晒暖·偏爱铃兰与郁金香",
      fox: "星露细采·偏爱雪莲与玫瑰"
    };
    function interpMobileGh(effMs, key) {
      if (effMs < M_GH_MIN_MS) return 0;
      for (let i = 1; i < M_GH_KNOTS.length; i++) {
        const l = M_GH_KNOTS[i - 1], r = M_GH_KNOTS[i];
        if (effMs <= r.ms) return l[key] + Math.floor(((effMs - l.ms) * (r[key] - l[key])) / (r.ms - l.ms));
      }
      return M_GH_KNOTS[M_GH_KNOTS.length - 1][key];
    }
    function computeMobileGhYield(helperId, lastHarvestTs, nowMs) {
      const cid = M_GH_FIRST4[helperId] ? helperId : "whale";
      const anchor = Math.max(0, Math.round(Number(lastHarvestTs) || 0));
      const now = Math.max(0, Math.round(Number(nowMs) || 0));
      const rollback = anchor > 0 && now < anchor;
      const rawDeltaMs = (anchor <= 0 || rollback) ? 0 : (now - anchor);
      const effectiveMs = Math.min(rawDeltaMs, M_GH_MAX_MS);
      const totalFlowers = interpMobileGh(effectiveMs, "flowers");
      const flowers = { daisy: 0, tulip: 0, hydrangea: 0, lily: 0, snowlotus: 0, starrose: 0 };
      const seq = M_GH_FIRST4[cid].concat(M_GH_NEXT20);
      for (let i = 0; i < totalFlowers; i++) flowers[seq[i]] += 1;
      const baseVal = M_GH_FLOWERS.reduce((s, f) => s + flowers[f] * M_GH_COINS[f], 0);
      const bucket = Math.floor(effectiveMs / M_GH_MIN_MS);
      return {
        helperId: cid,
        lastHarvestTs: anchor,
        harvestWindowId: "gh_" + cid + "_" + anchor + "_" + bucket,
        rawDeltaMs,
        effectiveMs,
        clockRollbackProtected: rollback,
        cappedAt24h: rawDeltaMs >= M_GH_MAX_MS,
        eligible: effectiveMs >= M_GH_MIN_MS,
        flowers,
        totalFlowers,
        coinsGain: Math.round((baseVal * 4) / 5),
        loveGain: interpMobileGh(effectiveMs, "love"),
        wiltedCount: 0,
        penaltyCoins: 0
      };
    }
    function ensureMobileGhState() {
      if (!S.gardenHelper || typeof S.gardenHelper !== "object") S.gardenHelper = {};
      const g = S.gardenHelper;
      g.enabled = Boolean(g.enabled);
      g.helperId = CHARS[g.helperId] ? g.helperId : "whale";
      g.helperAssignedAt = Math.max(0, Math.round(Number(g.helperAssignedAt) || 0));
      g.lastHarvestTs = Math.max(0, Math.round(Number(g.lastHarvestTs) || g.helperAssignedAt));
      g.claimedWindowIds = Array.isArray(g.claimedWindowIds) ? g.claimedWindowIds.slice(-200) : [];
      g.totalFlowersHarvested = Math.max(0, Math.round(Number(g.totalFlowersHarvested) || 0));
      g.totalCoinsHarvested = Math.max(0, Math.round(Number(g.totalCoinsHarvested) || 0));
      g.harvestedBySpecies = Object.assign({ daisy: 0, tulip: 0, hydrangea: 0, lily: 0, snowlotus: 0, starrose: 0 }, g.harvestedBySpecies || {});
      return g;
    }
    function assignMobileGh(cid, nowMs = Date.now()) {
      const g = ensureMobileGhState();
      g.enabled = true;
      g.helperId = CHARS[cid] ? cid : "whale";
      g.helperAssignedAt = nowMs;
      if (!g.pendingReport) g.lastHarvestTs = nowMs;
      bubbleMsg = CHARS[g.helperId].emo + " " + CHARS[g.helperId].name + "已接管花园小帮手（" + M_GH_SPEC[g.helperId] + " · 24h封顶0枯萎）～";
      chime(523, 784, 0.12);
      persist();
      renderTab();
      return g;
    }
    function pauseMobileGh() {
      const g = ensureMobileGhState();
      g.enabled = false;
      persist();
      renderTab();
      return g;
    }
    function evaluateMobileGh(nowMs = Date.now()) {
      const g = ensureMobileGhState();
      if (!g.enabled || g.lastHarvestTs <= 0 || nowMs < g.lastHarvestTs) return null;
      if (g.pendingReport && !g.claimedWindowIds.includes(g.pendingReport.harvestWindowId)) return g.pendingReport;
      const rep = computeMobileGhYield(g.helperId, g.lastHarvestTs, nowMs);
      if (!rep.eligible || g.claimedWindowIds.includes(rep.harvestWindowId)) return null;
      const mins = Math.max(5, Math.round(rep.effectiveMs / 60000));
      const durTxt = rep.cappedAt24h ? "24小时(满篮封顶)" : (mins >= 60 ? Math.floor(mins / 60) + "小时" : mins + "分钟");
      g.pendingReport = Object.assign({}, rep, {
        evaluatedAtMs: nowMs,
        durTxt,
        line: CHARS[g.helperId].emo + " 欢迎回来～离开" + durTxt + "期间，" + CHARS[g.helperId].name + "为你温柔收好了 " + rep.totalFlowers + " 朵水彩鲜花，花田永不枯萎！"
      });
      persist();
      return g.pendingReport;
    }
    function claimMobileGh(explicitWid = null, nowMs = Date.now()) {
      const g = ensureMobileGhState();
      const wid = explicitWid || (g.pendingReport && g.pendingReport.harvestWindowId) || "";
      if (!wid) return { deduplicated: false, claimed: false, extraFlowers: 0, extraCoins: 0 };
      if (g.claimedWindowIds.includes(wid)) return { deduplicated: true, claimed: false, extraFlowers: 0, extraCoins: 0 };
      if (!g.pendingReport || g.pendingReport.harvestWindowId !== wid) return { deduplicated: false, claimed: false, extraFlowers: 0, extraCoins: 0 };
      const rep = g.pendingReport;
      g.claimedWindowIds.push(wid);
      const day = todayStr(nowMs);
      M_GH_FLOWERS.forEach((f) => {
        const cnt = Number(rep.flowers[f] || 0);
        if (cnt > 0) {
          g.harvestedBySpecies[f] = Number(g.harvestedBySpecies[f] || 0) + cnt;
          S.codex.flowers[f] = day;
        }
      });
      unlockSticker("stk_garden_first_bloom");
      S.coins += rep.coinsGain;
      addLove(rep.loveGain);
      g.totalFlowersHarvested += rep.totalFlowers;
      g.totalCoinsHarvested += rep.coinsGain;
      g.lastHarvestTs = Math.max(g.lastHarvestTs, Number(rep.evaluatedAtMs) || nowMs);
      g.pendingReport = null;
      if (S.dailyTodos && typeof S.dailyTodos === "object") {
        S.dailyTodos.gardenDailyByDate = S.dailyTodos.gardenDailyByDate || {};
        const pg = S.dailyTodos.gardenDailyByDate[day] || { flowers: 0, coins: 0 };
        S.dailyTodos.gardenDailyByDate[day] = { flowers: Number(pg.flowers || 0) + rep.totalFlowers, coins: Number(pg.coins || 0) + rep.coinsGain };
      }
      bubbleMsg = "🧺 已收入 " + rep.totalFlowers + " 朵鲜花与 +" + rep.coinsGain + "🪙，花语标本已点亮！";
      chime(523, 987, 0.14);
      persist();
      renderTab();
      return { deduplicated: false, claimed: true, harvestWindowId: wid, extraFlowers: rep.totalFlowers, extraCoins: rep.coinsGain };
    }

    // PAW-205 Mobile H5 Minimal 3-Focus Daily Todos & 5-Module Healing Daily Summary Card (<=3 Local Todos, 0 Upload, 100x Idempotent)
    const M_TODO_STAMPS = { tier0: "静静被拥抱", tier1: "微光启程章", tier2: "稳稳前行章", tier3: "满载星光章" };
    const M_TODO_QUOTES = {
      whale: {
        tier0: "今天只是安静地度过也已经很棒，潮声陪你靠岸，明天再慢慢来吧🫧",
        tier1: "今天完成了一件事，像第一颗泡泡浮上海面，小小一步也闪着光呢🫧",
        tier2: "两件事稳稳抵达了港湾，你专注的样子真好，今晚让潮声陪你放松🫧",
        tier3: "今天三件事都圆满靠岸啦，汐汐送你满满微光泡泡，陪你暖暖庆祝🫧"
      },
      cat: {
        tier0: "今天只是安静窝着也已经很棒，奶橘把靠垫让给你，明天慢慢来就好🐾",
        tier1: "今天完成了一件事，像阳光落进小小爪印，你从容迈出的这步真亮呀🐾",
        tier2: "两件事都稳稳做好了，奶橘佩服你的专注，今晚把自己交给蓬松靠垫吧🐾",
        tier3: "今天三件事都圆满完成啦，奶橘的呼噜声暖暖响起，为你办场小小庆祝🐾"
      },
      fox: {
        tier0: "今天只是安静度过也已经很棒，雪团用大尾巴围住你，明天再慢慢来呀✨",
        tier1: "今天完成了一件事，像第一滴星露亮起，小小一步也有温柔而清楚的光✨",
        tier2: "两件事稳稳完成了，雪团看见你的专注与笃定，今晚让花茶陪你好好歇息✨",
        tier3: "今日三件事都圆满收官啦，雪团捧来一杯花茶，为满载而归的你暖暖庆祝✨"
      }
    };
    function cleanMobileTodoText(v) {
      return Array.from(String(v == null ? "" : v).replace(/<[^>]*>/g, "").replace(/[<>]/g, "").replace(/[\u0000-\u001f]/g, "").replace(/\s+/g, " ").trim()).slice(0, 36).join("");
    }
    function buildMobileDailyCard(targetDay, itemsList, cid = S.charId) {
      const t = S.dailyTodos;
      const chKey = CHARS[cid] ? cid : "whale";
      const fl = S.focusLedger || { dailyMinutesByDate: {}, dailySessionsByDate: {} };
      const safeItems = Array.isArray(itemsList) ? itemsList : [];
      const done = Math.min(3, safeItems.filter((x) => x && x.done).length);
      const tier = "tier" + done;
      const liveCare = (S.careReminders && S.careReminders.day === targetDay) ? S.careReminders.todayCounts : null;
      const stCare = (t.careDailyByDate && t.careDailyByDate[targetDay]) || { water: 0, eyes: 0, stretch: 0 };
      const careCounts = {
        water: Math.max(Number(stCare.water || 0), Number(liveCare?.water || 0)),
        eyes: Math.max(Number(stCare.eyes || 0), Number(liveCare?.eyes || 0)),
        stretch: Math.max(Number(stCare.stretch || 0), Number(liveCare?.stretch || 0))
      };
      const gd = (t.gardenDailyByDate && t.gardenDailyByDate[targetDay]) || { flowers: 0, coins: 0 };
      const gm = (t.gamesDailyByDate && t.gamesDailyByDate[targetDay]) || { played: 0, coins: 0, bestTitle: "" };
      return {
        date: targetDay,
        charId: chKey,
        charLabel: CHARS[chKey].emo + CHARS[chKey].name,
        stampTier: tier,
        stampTitle: M_TODO_STAMPS[tier],
        quote: M_TODO_QUOTES[chKey][tier],
        focusMinutes: Number((fl.dailyMinutesByDate || {})[targetDay] || 0),
        focusSessions: Number((fl.dailySessionsByDate || {})[targetDay] || 0),
        todosDone: done,
        todosTotal: Math.min(3, safeItems.length),
        todoItems: safeItems.map((x) => ({ id: x.id, text: x.text, done: Boolean(x.done), focusMinutes: Number(x.focusMinutes || 0) })),
        careCounts,
        gardenFlowers: Number(gd.flowers || 0),
        gardenCoins: Number(gd.coins || 0),
        gamesPlayed: Number(gm.played || 0),
        bestGameTitle: String(gm.bestTitle || "")
      };
    }
    function ensureMobileTodoState(nowMs = Date.now()) {
      const curDay = todayStr(nowMs);
      if (!S.dailyTodos || typeof S.dailyTodos !== "object") S.dailyTodos = {};
      const t = S.dailyTodos;
      t.day = (typeof t.day === "string" && /^\d{4}-\d{2}-\d{2}$/.test(t.day)) ? t.day : curDay;
      t.sequence = Math.max(0, Math.round(Number(t.sequence) || 0));
      t.items = Array.isArray(t.items) ? t.items.slice(0, 3) : [];
      t.carryoverCandidates = Array.isArray(t.carryoverCandidates) ? t.carryoverCandidates.slice(0, 3) : [];
      t.rewardedTodoIds = (t.rewardedTodoIds && typeof t.rewardedTodoIds === "object") ? t.rewardedTodoIds : {};
      t.rewardedCardDates = (t.rewardedCardDates && typeof t.rewardedCardDates === "object") ? t.rewardedCardDates : {};
      t.archive = Array.isArray(t.archive) ? t.archive.slice(0, 7) : [];
      t.careDailyByDate = (t.careDailyByDate && typeof t.careDailyByDate === "object") ? t.careDailyByDate : {};
      t.gardenDailyByDate = (t.gardenDailyByDate && typeof t.gardenDailyByDate === "object") ? t.gardenDailyByDate : {};
      t.gamesDailyByDate = (t.gamesDailyByDate && typeof t.gamesDailyByDate === "object") ? t.gamesDailyByDate : {};
      if (curDay > t.day) {
        const prevCard = buildMobileDailyCard(t.day, t.items, S.charId);
        t.archive = [prevCard].concat(t.archive.filter((c) => c && c.date !== prevCard.date)).slice(0, 7);
        t.carryoverCandidates = t.items.filter((x) => !x.done).slice(0, 3);
        t.day = curDay;
        t.items = [];
        t.rewardedTodoIds = {};
        t.dailyCard = null;
        t.activeFocusTodoId = null;
      }
      return t;
    }
    function addMobileTodo(rawText, nowMs = Date.now()) {
      const t = ensureMobileTodoState(nowMs);
      if (t.items.length >= 3) return { added: false, reason: "max_3_limit" };
      const text = cleanMobileTodoText(rawText);
      if (!text) return { added: false, reason: "empty_text" };
      t.sequence += 1;
      const it = { id: "mtodo_" + t.day + "_" + t.sequence, text, done: false, createdAt: nowMs, doneAt: null, focusMinutes: 0 };
      t.items.push(it);
      if (t.dailyCard && t.dailyCard.date === t.day) t.dailyCard = buildMobileDailyCard(t.day, t.items, S.charId);
      persist(); renderTab();
      return { added: true, item: it };
    }
    function toggleMobileTodo(todoId, nowMs = Date.now()) {
      const t = ensureMobileTodoState(nowMs);
      const it = t.items.find((x) => x.id === todoId);
      if (!it) return { changed: false, coinsGain: 0 };
      it.done = !it.done;
      it.doneAt = it.done ? nowMs : null;
      let coinsGain = 0;
      if (it.done && !t.rewardedTodoIds[it.id] && Object.keys(t.rewardedTodoIds).length < 3) {
        t.rewardedTodoIds[it.id] = true;
        coinsGain = 5;
        S.coins += 5;
        addLove(3);
      }
      if (t.dailyCard && t.dailyCard.date === t.day) t.dailyCard = buildMobileDailyCard(t.day, t.items, S.charId);
      chime(587, 880, 0.09);
      persist(); renderTab();
      return { changed: true, done: it.done, coinsGain };
    }
    function removeMobileTodo(todoId, nowMs = Date.now()) {
      const t = ensureMobileTodoState(nowMs);
      t.items = t.items.filter((x) => x.id !== todoId);
      if (t.activeFocusTodoId === todoId) t.activeFocusTodoId = null;
      persist(); renderTab();
      return { removed: true };
    }
    function carryoverMobileTodos(nowMs = Date.now()) {
      const t = ensureMobileTodoState(nowMs);
      const room = Math.max(0, 3 - t.items.length);
      const picked = t.carryoverCandidates.splice(0, room);
      picked.forEach((old) => {
        t.sequence += 1;
        t.items.push({ id: "mtodo_" + t.day + "_" + t.sequence, text: cleanMobileTodoText(old.text), done: false, createdAt: nowMs, doneAt: null, focusMinutes: 0 });
      });
      persist(); renderTab();
      return { addedCount: picked.length };
    }
    function startMobileFocusForTodo(todoId, mins = 25, opts = null) {
      const t = ensureMobileTodoState(Date.now());
      const it = t.items.find((x) => x.id === todoId);
      if (!it) return null;
      t.activeFocusTodoId = it.id;
      return startMobileFocus(mins, opts);
    }
    function generateMobileDailyCard(nowMs = Date.now()) {
      const t = ensureMobileTodoState(nowMs);
      const card = buildMobileDailyCard(t.day, t.items, S.charId);
      t.dailyCard = card;
      t.archive = [card].concat(t.archive.filter((c) => c && c.date !== card.date)).slice(0, 7);
      let coinsGain = 0;
      if (!t.rewardedCardDates[t.day]) {
        t.rewardedCardDates[t.day] = true;
        coinsGain = 6;
        S.coins += 6;
        addLove(4);
      }
      bubbleMsg = "💌 已生成今日喵爪治愈日结卡并存入 7 日手账！" + (coinsGain > 0 ? " (+" + coinsGain + "🪙)" : "");
      chime(523, 987, 0.12);
      persist(); renderTab();
      return { card, coinsGain };
    }

    // PAW-206 Mobile H5 Atmosphere Combinations & 6 Hidden Ghibli Watercolor Visitors Codex + R1 24 Contextual Lines & 30m Cooldown
    const M_VISITORS = [
      { id: "rainbell_frog", name: "雨铃青蛙·滴答", title: "暮雨听铃客", sprite: "./visitors_clean/visitor_rainbell_frog.png", recipeTxt: "🌧️细雨+🌇黄昏+💠绣球", preset: { rain: 42, waves: 0, fire: 0, timeMood: "dusk", flowerId: "hydrangea" }, clue: "黄昏把细雨声送到窗边，晴空绣球花下，黄铜小铃正等一滴雨来敲门。", bio: "水蓝圆润的小雨蛙披着鹅黄雨披，提着黄铜雨铃，喜欢给窗台的花讲云朵旅行的故事。", lines: ["滴答轻晃黄铜小铃，把窗边的一滴细雨摇成了问候呢♪", "鹅黄雨披鼓起圆圆一角，里面藏着刚收好的暮色呀♡", "它抬头听窗边雨声，圆圆脸颊浮起两团淡粉浅笑✿", "小雨蛙把雨铃轻轻放在花瓣旁，叮铃一声像晚安前奏✧"], ctxTpls: ["小帮手收好{flowers}朵花，滴答也把清润摇进今晚的黄铜雨铃里。", "此刻是{moodLabel}，滴答替窗边的绣球接住几滴细雨，留一小片清凉。", "今天先让花篮留白，滴答披着鹅黄雨披，陪你听一阵不赶路的雨。", "六位老友又围坐窗边，滴答把新收的{flowers}朵花摆好，雨铃多了花香。"] },
      { id: "hearth_hedgehog", name: "壁炉栗子猬·团栗", title: "炉边伴读客", sprite: "./visitors_clean/visitor_hearth_hedgehog.png", recipeTxt: "🔥暖炉+🌙星夜+⏱专注", preset: { rain: 0, waves: 0, fire: 45, timeMood: "night", focusActive: true }, clue: "静谧星夜里，让暖炉柴火声陪你专注伴读，书页边便会飘来甜栗香。", bio: "暖栗棕的小刺猬圆得像颗栗子，围着莓红围巾，抱着烤甜栗，最爱守在书页旁陪人阅读。", lines: ["团栗把烤甜栗捧高一点，让香甜的热气先来问候你♡", "莓红围巾轻轻晃了晃，它已经选好今晚陪读的位置☆", "小刺猬团成暖融融的一球，守在书角不吵也不闹♪", "炉火映着它亮晶晶的小眼睛，像在替这一页悄悄鼓掌✧"], ctxTpls: ["专注攒下{focusMin}分钟，三件事走到{todosDone}件，团栗把烤栗暖香分你一半。", "此刻是{moodLabel}，团栗拢好莓红围巾，让炉火陪着书页安静坐一会儿。", "今天的专注与小事都可以留白，团栗抱着烤甜栗坐在炉边陪你松软度过。", "六位老友都熟悉这处炉边了，团栗听你说起今日的{focusMin}分钟，又添了颗甜栗。"] },
      { id: "foam_otter", name: "海沫小水獭·泡泡", title: "午后拾贝客", sprite: "./visitors_clean/visitor_foam_otter.png", recipeTxt: "🌊海浪+☀️午后+🌸百合", preset: { rain: 0, waves: 46, fire: 0, timeMood: "afternoon", flowerId: "lily" }, clue: "慵懒午后，让月湾海浪声漫过窗台的月光白百合，粉色贝光便会浮近。", bio: "奶茶可可色的小海獭软乎乎的，肚皮上抱着微光粉珍珠贝壳，喜欢把午后过成轻轻摇晃的海湾。", lines: ["泡泡拍拍圆肚皮，粉色贝壳就在柔软绒毛上轻轻发亮✧", "它把小爪搭在胸前，邀请你和午后的海浪一起摇晃♪", "天蓝小领巾随海风微动，像捎来一朵干净的浪花♡", "小水獭把贝壳贴近耳边，说里面录下了很轻的潮声☆"], ctxTpls: ["鱼册已有{fishCount}种相遇，旅行留下{stickersCount}枚贴纸，泡泡陪你翻看水边故事。", "此刻是{moodLabel}，泡泡理了理天蓝领巾，让一阵海风停在桌边。", "今天没有新的鱼影或贴纸也很好，泡泡把粉贝壳贴近耳边陪你听海呼吸。", "六位老友重聚的午后，泡泡摊开{stickersCount}枚旅行贴纸，想听哪段海边小事都好。"] },
      { id: "starlight_owl", name: "星夜猫头鹰·星羽", title: "提灯守页客", sprite: "./visitors_clean/visitor_starlight_owl.png", recipeTxt: "🌧️细雨+🔥暖炉+🌙星夜+🌈玫瑰", preset: { rain: 36, waves: 0, fire: 36, timeMood: "night", flowerId: "starrose" }, clue: "静谧星夜，让细雨与暖炉双声伴读，窗台星夜流光玫瑰会迎来一盏小灯。", bio: "雪白渐染暮紫的小圆猫头鹰戴着星月睡帽，提着暖金小灯，喜欢替夜读的人照亮书页边的小花。", lines: ["星羽把小提灯抬高一点，让暖金光刚好落在书页边✧", "星月睡帽轻轻歪向一旁，它眨眼送来一枚圆圆月亮☾", "暮紫色绒羽蓬了蓬，把夜里的微凉悄悄挡在窗外♡", "小猫头鹰安静蹲在玫瑰旁，像一盏不会催人的夜灯☆"], ctxTpls: ["近七日已有{journalDays}天收进手账，星羽把暖金星灯挪近一点陪日常发亮。", "此刻是{moodLabel}，星羽扶正星月睡帽，让细雨和暖光陪你守着这一页安静。", "今天的手账可以先空着，星羽把星灯调得柔柔的，留白也有自己的温度。", "图鉴亮着{visitorsCount}/6位老友的灯，星羽翻到今晚这一页又有了新闲话。"] },
      { id: "dew_bunny", name: "晨露垂耳兔·绒雪", title: "晨光温茶客", sprite: "./visitors_clean/visitor_dew_bunny.png", recipeTxt: "🌧️晨雨/🌊潮声+🌅晨间+🌼雏菊", preset: { rain: 34, waves: 24, fire: 0, timeMood: "morning", flowerId: "daisy" }, clue: "清新晨间，轻柔细雨或晨海潮声拂过窗台晨露小雏菊，暖茶香便悄悄靠近。", bio: "奶白微粉的蓬松垂耳兔戴着洋甘菊花环，捧着暖瓷茶杯，喜欢把晨光和花香一起分享给桌边的人。", lines: ["绒雪把暖瓷茶杯捧近一点，让清甜茶香先绕着你坐下♡", "两只垂耳随着点头轻轻摇晃，花环也跟着问候晨光✿", "小兔子理了理洋甘菊花瓣，替你把早晨抚得软软的♪", "它吹了吹杯口热气，说今天也可以慢慢开始呢✧"], ctxTpls: ["今天花语已点亮{flowerDexCount}种，绒雪捧着暖茶，陪你慢慢回味。", "此刻是{moodLabel}，绒雪的洋甘菊花环沾着薄雾，暖茶香气正飘过窗台。", "今天的小关怀记录先留白也很好，绒雪捧稳暖瓷茶杯陪你在雏菊旁静坐。", "六位老友又来窗边喝茶，绒雪翻开已亮起{flowerDexCount}种的花语标本。"] },
      { id: "shiba_finch", name: "花窗小柴雀·暖啾", title: "衔花送暖客", sprite: "./visitors_clean/visitor_shiba_finch.png", recipeTxt: "🌊海浪+🔥暖炉+☀️午后+🌷郁金香", preset: { rain: 0, waves: 34, fire: 34, timeMood: "afternoon", flowerId: "tulip" }, clue: "午后或黄昏暖光里，海浪与暖炉声携着微风，轻拂窗台蜜桃郁金香。", bio: "橘金奶白的小长尾山雀圆滚滚的，系着樱花丝带、衔着蜜桃花瓣，喜欢把暖光送到每个桌角。", lines: ["暖啾把蜜桃花瓣放在桌边，再用圆圆胸脯轻轻行礼✿", "樱花丝带随着小脑袋一晃，像有一阵微风路过窗前♡", "它翘起细长尾羽认真站好，准备唱一首暖融融的小调♪", "小柴雀在郁金香旁转半圈，把橘金绒毛晒得蓬蓬的☀"], ctxTpls: ["亲密来到Lv.{loveLv}，暖啾衔来一片郁金香花瓣，轻轻放在茶席旁。", "此刻是{moodLabel}，暖啾的樱蜜桃丝带轻轻晃动，窗边茶香慢慢散开。", "今天棋盘空着也很自在，暖啾把花瓣摆在茶杯旁陪你分享窗边暖意。", "六位老友围着熟悉的茶桌，暖啾又把新花瓣放进你手边的小碟。"] }
    ];
    const mVisCursor = {};
    const mVisRecent5 = [];
    function ensureMobileVisitors() {
      if (!S.visitors || typeof S.visitors !== "object") S.visitors = {};
      const v = S.visitors;
      v.unlocked = (v.unlocked && typeof v.unlocked === "object") ? v.unlocked : {};
      v.rewardedIds = (v.rewardedIds && typeof v.rewardedIds === "object") ? v.rewardedIds : {};
      v.lastLines = (v.lastLines && typeof v.lastLines === "object") ? v.lastLines : {};
      v.lastPassiveAt = (v.lastPassiveAt && typeof v.lastPassiveAt === "object") ? v.lastPassiveAt : {};
      v.consecutiveMisses = Math.max(0, Number(v.consecutiveMisses || 0));
      v.rain = Number(v.rain || 0);
      v.waves = Number(v.waves || 0);
      v.fire = Number(v.fire || 0);
      v.timeMood = ["morning", "afternoon", "dusk", "night"].includes(v.timeMood) ? v.timeMood : "dusk";
      v.flowerId = FLOWERS.some((f) => f.id === v.flowerId) ? v.flowerId : "hydrangea";
      return v;
    }
    function buildMobileVisitorCtx(nowMs = Date.now()) {
      const v = ensureMobileVisitors();
      const t = ensureMobileTodoState(nowMs);
      const moodLabels = { morning: "清晨", afternoon: "午后", dusk: "黄昏", night: "星夜" };
      return {
        moodLabel: moodLabels[v.timeMood] || "窗边",
        flowers: Number((S.gardenHelper && S.gardenHelper.todayHarvested) || 0),
        focusMin: getFocusStats(nowMs).todayMinutes,
        todosDone: (t.items || []).filter((x) => x && x.done).length,
        fishCount: Object.keys(S.fishDex || {}).length,
        stickersCount: (S.unlockedStickers || []).length,
        journalDays: (t.archive || []).length || 1,
        visitorsCount: Object.keys(v.unlocked || {}).length,
        flowerDexCount: Object.keys(S.flowerDex || {}).length || 1,
        loveLv: Math.max(1, Number(S.loveLv || 1))
      };
    }
    function evaluateMobileVisitors(ov = null, nowMs = Date.now(), opts = null) {
      const v = ensureMobileVisitors();
      const isPassive = Boolean(opts && opts.passive);
      if (ov && typeof ov === "object") {
        if ("rain" in ov) v.rain = Number(ov.rain) || 0;
        if ("waves" in ov) v.waves = Number(ov.waves) || 0;
        if ("fire" in ov) v.fire = Number(ov.fire) || 0;
        if ("timeMood" in ov && ["morning", "afternoon", "dusk", "night"].includes(ov.timeMood)) v.timeMood = ov.timeMood;
        if ("flowerId" in ov && FLOWERS.some((f) => f.id === ov.flowerId)) v.flowerId = ov.flowerId;
      }
      const focusReady = Boolean((ov && ov.focusActive) || isMobileFocusBusy() || getFocusStats(nowMs).todayMinutes > 0);
      const matches = [];
      if (v.rain >= 20 && v.fire >= 20 && v.timeMood === "night" && v.flowerId === "starrose") matches.push("starlight_owl");
      if (v.waves >= 20 && v.fire >= 20 && (v.timeMood === "afternoon" || v.timeMood === "dusk") && v.flowerId === "tulip") matches.push("shiba_finch");
      if (v.rain >= 20 && v.timeMood === "dusk" && v.flowerId === "hydrangea") matches.push("rainbell_frog");
      if (v.fire >= 20 && v.timeMood === "night" && focusReady) matches.push("hearth_hedgehog");
      if (v.waves >= 20 && v.timeMood === "afternoon" && v.flowerId === "lily") matches.push("foam_otter");
      if ((v.rain >= 20 || v.waves >= 20) && v.timeMood === "morning" && v.flowerId === "daisy") matches.push("dew_bunny");
      if (!matches.length) {
        if (!isPassive) v.consecutiveMisses = Number(v.consecutiveMisses || 0) + 1;
        persist(); renderTab();
        return { matched: false, coinsGain: 0, consecutiveMisses: v.consecutiveMisses };
      }
      v.consecutiveMisses = 0;
      const chosenId = matches.find((id) => !v.unlocked[id]) || matches[0];
      const def = M_VISITORS.find((x) => x.id === chosenId);
      const isNew = !v.unlocked[chosenId];
      if (isNew) v.unlocked[chosenId] = todayStr(nowMs);
      let coinsGain = 0;
      if (!v.rewardedIds[chosenId]) {
        v.rewardedIds[chosenId] = true;
        coinsGain = 18;
        S.coins += 18;
        addLove(10);
      }
      const lastP = Number(v.lastPassiveAt[chosenId] || 0);
      const passiveBlocked = Boolean(isPassive && !isNew && lastP > 0 && (nowMs - lastP) < 30 * 60 * 1000);
      if (!passiveBlocked) {
        if (isPassive) v.lastPassiveAt[chosenId] = nowMs;
        v.activeId = chosenId;
        v.lastLines[chosenId] = v.lastLines[chosenId] || def.lines[0];
        bubbleMsg = "🐾 " + def.name + "悄悄来串门啦！" + (coinsGain > 0 ? " (+" + coinsGain + "🪙)" : "");
        if (coinsGain > 0) chime(587, 1046, 0.12);
      }
      persist(); renderTab();
      return { matched: true, visitorId: chosenId, isFirstUnlock: isNew, passiveCooldownBlocked: passiveBlocked, coinsGain, unlockedCount: Object.keys(v.unlocked).length };
    }
    function tapMobileVisitor(vid, nowMs = Date.now()) {
      const v = ensureMobileVisitors();
      const def = M_VISITORS.find((x) => x.id === vid);
      if (!def || !v.unlocked[vid]) return null;
      const ctx = buildMobileVisitorCtx(nowMs);
      const ctxLines = (def.ctxTpls || []).map((tpl) => tpl.replace(/\{([a-zA-Z0-9_]+)\}/g, (_, k) => String(ctx[k] ?? "")));
      const pool = ctxLines.concat(def.lines);
      const start = Number(mVisCursor[vid] || 0) % pool.length;
      let chosen = pool[start];
      for (let i = 0; i < pool.length; i++) {
        const cand = pool[(start + i) % pool.length];
        if (!mVisRecent5.includes(cand)) {
          chosen = cand;
          mVisCursor[vid] = (start + i + 1) % pool.length;
          break;
        }
      }
      mVisRecent5.push(chosen);
      while (mVisRecent5.length > 5) mVisRecent5.shift();
      v.lastLines[vid] = chosen;
      chime(659, 987, 0.09);
      persist(); renderTab();
      return v.lastLines[vid];
    }

    // PAW-215 Mobile H5 One-Handed Edge Dock, Touch Hotzone Avoidance, 3 Intensity Tiers & 12 Silent Micro-Actions
    const M_MICRO_ACTIONS_12 = [
      { id: "gentle_blink", labelZh: "轻轻眨眼" },
      { id: "head_tilt_listen", labelZh: "侧耳倾听" },
      { id: "soft_tail_sway", labelZh: "柔尾轻摆" },
      { id: "warm_tea_steam", labelZh: "暖茶微汽" },
      { id: "mini_stretch", labelZh: "悄悄伸展" },
      { id: "chin_rest", labelZh: "托腮静伴" },
      { id: "ear_tip_twitch", labelZh: "耳尖轻颤" },
      { id: "cozy_doze", labelZh: "安心小憩" },
      { id: "window_gaze", labelZh: "窗边远望" },
      { id: "page_turn", labelZh: "轻轻翻页" },
      { id: "hug_cushion", labelZh: "抱枕依偎" },
      { id: "paw_wave", labelZh: "轻爪招呼" }
    ];
    let mActiveMicroId = "gentle_blink";
    let mTouchEvaded = false;
    function ensureMobileQuietDesk() {
      if (!S.quietDesk || typeof S.quietDesk !== "object") S.quietDesk = {};
      const q = S.quietDesk;
      q.dockMode = ["right_thumb", "left_thumb", "bottom_peek"].includes(q.dockMode) ? q.dockMode : "right_thumb";
      q.intensityTier = ["silent_still", "gentle_micro", "lively"].includes(q.intensityTier) ? q.intensityTier : "gentle_micro";
      q.touchAvoidanceOn = q.touchAvoidanceOn !== false;
      q.ghostPassthrough = Boolean(q.ghostPassthrough);
      return q;
    }
    function setMobileQuietDesk(patch = {}) {
      const q = ensureMobileQuietDesk();
      if (patch && typeof patch === "object") {
        if (["right_thumb", "left_thumb", "bottom_peek"].includes(patch.dockMode)) q.dockMode = patch.dockMode;
        if (["silent_still", "gentle_micro", "lively"].includes(patch.intensityTier)) q.intensityTier = patch.intensityTier;
        if ("touchAvoidanceOn" in patch) q.touchAvoidanceOn = Boolean(patch.touchAvoidanceOn);
        if ("ghostPassthrough" in patch) q.ghostPassthrough = Boolean(patch.ghostPassthrough);
      }
      persist(); renderTab();
      return q;
    }
    function triggerMobileMicroAction(id = null) {
      const q = ensureMobileQuietDesk();
      if (!id && q.intensityTier === "silent_still") return null;
      const hit = M_MICRO_ACTIONS_12.find((m) => m.id === id) || M_MICRO_ACTIONS_12[(M_MICRO_ACTIONS_12.findIndex((m) => m.id === mActiveMicroId) + 1) % M_MICRO_ACTIONS_12.length];
      mActiveMicroId = hit.id;
      renderTab();
      return hit;
    }
    function resetMobileQuietDesk() {
      S.quietDesk = { dockMode: "right_thumb", intensityTier: "gentle_micro", touchAvoidanceOn: true, ghostPassthrough: false };
      mTouchEvaded = false;
      persist(); renderTab();
      return S.quietDesk;
    }

    // PAW-213 Mobile H5 180-Day Old-Friend Memory Book & Cross-Day Whispers (8 Categories, 6 Time Relations, 14d Cooldown, 0 Todo-Text Read)
    const M_MEM_CATS = {
      first_meet: "🌅 首次相遇",
      focus_milestone: "⏱ 共同专注",
      gentle_care: "💧 温柔关怀",
      garden_harvest: "🌱 花园收获",
      aquarium_fish: "🐠 新鱼入缸",
      minigame_highlight: "🃏 微游高光",
      visitor_reunion: "🐾 访客重逢",
      dress_companion_pref: "🎠 装扮陪办"
    };
    const M_MEM_RELS = {
      yesterday: "昨日回响",
      few_days: "前几天",
      last_week: "上周时光",
      monthly_reunion: "满月重逢",
      first_milestone: "首次纪念",
      starred_treasure: "⭐星标珍藏"
    };
    function mEpochDay(ms) {
      const d = new Date(Number(ms) || Date.now());
      return Math.floor(Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()) / 86400000);
    }
    function ensureMobileMemoryBook(nowMs = Date.now()) {
      if (!S.memoryBook || typeof S.memoryBook !== "object") S.memoryBook = {};
      const mb = S.memoryBook;
      const curEp = mEpochDay(nowMs);
      mb.seq = Math.max(0, Number(mb.seq || 0));
      mb.readTodoTextAllowed = false;
      mb.lastProactiveWhisperDay = String(mb.lastProactiveWhisperDay || "");
      mb.lastCitedByMemId = (mb.lastCitedByMemId && typeof mb.lastCitedByMemId === "object") ? mb.lastCitedByMemId : {};
      mb.entries = Array.isArray(mb.entries)
        ? mb.entries.filter((e) => e && M_MEM_CATS[e.cat] && (e.starred || (curEp - Number(e.epochDay || curEp)) <= 180))
        : [];
      if (!mb.entries.some((e) => e.cat === "first_meet")) {
        mb.seq += 1;
        mb.entries.push({
          id: "mmem_" + mb.seq,
          cat: "first_meet",
          date: todayStr(nowMs),
          epochDay: curEp,
          ts: nowMs,
          charId: S.charId,
          detail: "在掌心萌窝第一次与" + CHARS[S.charId].name + "温柔相遇",
          starred: true,
          isFirstOfCat: true
        });
      }
      return mb;
    }
    function recordMobileMemory(cat, rawDetail, nowMs = Date.now(), opts = null) {
      if (!M_MEM_CATS[cat]) return null;
      const mb = ensureMobileMemoryBook(nowMs);
      let detail = String(rawDetail || "").trim().slice(0, 88);
      // Never leak Today's Todo text
      const td = ensureMobileTodoState(nowMs);
      (td.items || []).forEach((it) => {
        if (it && it.text && it.text.length >= 2 && detail.includes(it.text)) {
          detail = detail.split(it.text).join("安静专注时光");
        }
      });
      if (!detail) return null;
      const ep = mEpochDay(nowMs);
      mb.seq += 1;
      const entry = {
        id: "mmem_" + ep + "_" + mb.seq,
        cat,
        date: todayStr(nowMs),
        epochDay: ep,
        ts: nowMs,
        charId: S.charId,
        detail,
        starred: Boolean(opts && opts.starred),
        isFirstOfCat: !mb.entries.some((e) => e.cat === cat)
      };
      mb.entries.unshift(entry);
      persist();
      return entry;
    }
    function resolveMobileMemRel(e, curEp) {
      const diff = Math.max(0, curEp - Number(e.epochDay || curEp));
      if (e.starred) return "starred_treasure";
      if (e.isFirstOfCat && diff >= 2 && diff <= 4) return "first_milestone";
      if (diff <= 1) return "yesterday";
      if (diff <= 5) return "few_days";
      if (diff <= 14) return "last_week";
      return "monthly_reunion";
    }
    function triggerMobileMemoryWhisper(nowMs = Date.now()) {
      const mb = ensureMobileMemoryBook(nowMs);
      if (isMobileFocusBusy()) return { shown: false, reason: "focus_active" };
      if (ensureMobileQuietDesk().intensityTier === "silent_still") return { shown: false, reason: "quiet_mode" };
      const curDay = todayStr(nowMs);
      const curEp = mEpochDay(nowMs);
      if (mb.lastProactiveWhisperDay === curDay) return { shown: false, reason: "daily_limit_1", todayWhisper: mb.todayWhisper };
      const cand = mb.entries.find((e) => (e.starred || (curEp - e.epochDay) <= 180) && (curEp - e.epochDay) >= 1 && (mb.lastCitedByMemId[e.id] === undefined || (curEp - mb.lastCitedByMemId[e.id]) >= 14));
      if (!cand) return { shown: false, reason: "no_eligible_prior_memory" };
      const rel = resolveMobileMemRel(cand, curEp);
      const prefixByChar = { whale: "🫧 汐汐悄悄记着：", cat: "🐾 奶橘软软回味：", fox: "❄️ 雪团轻声翻起：" };
      const text = (prefixByChar[S.charId] || "💌 ") + cand.date + "那天我们" + cand.detail + "，这份老友回忆一直暖暖亮着呢。";
      mb.lastCitedByMemId[cand.id] = curEp;
      mb.lastProactiveWhisperDay = curDay;
      mb.todayWhisper = { memId: cand.id, rel, relLabel: M_MEM_RELS[rel], date: cand.date, detail: cand.detail, text };
      bubbleMsg = text;
      persist(); renderTab();
      return { shown: true, whisper: mb.todayWhisper };
    }
    function toggleStarMobileMemory(memId) {
      const mb = ensureMobileMemoryBook(Date.now());
      const hit = mb.entries.find((e) => e.id === memId);
      if (!hit) return null;
      hit.starred = !hit.starred;
      persist(); renderTab();
      return hit;
    }
    function forgetMobileMemory(memId) {
      const mb = ensureMobileMemoryBook(Date.now());
      mb.entries = mb.entries.filter((e) => e.id !== memId);
      delete mb.lastCitedByMemId[memId];
      if (mb.todayWhisper && mb.todayWhisper.memId === memId) mb.todayWhisper = null;
      persist(); renderTab();
      return mb.entries.length;
    }
    function clearAllMobileMemories() {
      S.memoryBook = { seq: 0, readTodoTextAllowed: false, lastProactiveWhisperDay: "", lastCitedByMemId: {}, todayWhisper: null, entries: [] };
      persist(); renderTab();
      return 0;
    }

    // PAW-214 Mobile Seasonal Patchwork & Co-Creation Codex (96 Swatches, 12 Templates, 4 Co-Actions)
    const M_PW_TEMPLATES = [{"id": "quilt_tpl_01", "seasonLabel": "春樱", "name": "樱风桌旗", "displayTargetLabel": "温馨小窝下午茶桌旗"}, {"id": "quilt_tpl_02", "seasonLabel": "春樱", "name": "春雨茶杯垫", "displayTargetLabel": "温馨小窝下午茶桌旗"}, {"id": "quilt_tpl_03", "seasonLabel": "春樱", "name": "新芽窗边挂幅", "displayTargetLabel": "温馨小窝墙面挂毯"}, {"id": "quilt_tpl_04", "seasonLabel": "夏荷", "name": "荷塘茶席垫", "displayTargetLabel": "温馨小窝下午茶桌旗"}, {"id": "quilt_tpl_05", "seasonLabel": "夏荷", "name": "潮汐贝壳风帘", "displayTargetLabel": "温馨小窝墙面挂毯"}, {"id": "quilt_tpl_06", "seasonLabel": "夏荷", "name": "星夏野餐方巾", "displayTargetLabel": "温馨小窝下午茶桌旗"}, {"id": "quilt_tpl_07", "seasonLabel": "秋枫", "name": "枫叶软抱枕", "displayTargetLabel": "温馨小窝墙面挂毯"}, {"id": "quilt_tpl_08", "seasonLabel": "秋枫", "name": "金桂书衣卷", "displayTargetLabel": "温馨小窝下午茶桌旗"}, {"id": "quilt_tpl_09", "seasonLabel": "秋枫", "name": "暖秋粮仓壁挂", "displayTargetLabel": "温馨小窝墙面挂毯"}, {"id": "quilt_tpl_10", "seasonLabel": "冬雪", "name": "雪夜壁炉挂毯", "displayTargetLabel": "温馨小窝墙面挂毯"}, {"id": "quilt_tpl_11", "seasonLabel": "冬雪", "name": "绒雪暖膝毯", "displayTargetLabel": "温馨小窝下午茶桌旗"}, {"id": "quilt_tpl_12", "seasonLabel": "冬雪", "name": "星愿迎春织幅", "displayTargetLabel": "温馨小窝墙面挂毯"}];
    const M_PW_SWATCHES = [{"id": "fab_paw_doudizhu_1", "sourceType": "minigame", "sourceId": "paw_doudizhu", "sourceTitle": "萌爪粮仓·经典斗地主", "name": "春芽粮仓格", "season": "spring", "bgHex": "#E8EEDC", "accentHex": "#A8BA93", "motifGlyph": "🌿"}, {"id": "fab_paw_doudizhu_2", "sourceType": "minigame", "sourceId": "paw_doudizhu", "sourceTitle": "萌爪粮仓·经典斗地主", "name": "夏风爪印浪", "season": "summer", "bgHex": "#E0EFF0", "accentHex": "#A0C4C2", "motifGlyph": "🐾"}, {"id": "fab_paw_doudizhu_3", "sourceType": "minigame", "sourceId": "paw_doudizhu", "sourceTitle": "萌爪粮仓·经典斗地主", "name": "秋仓橡果纹", "season": "autumn", "bgHex": "#F4E3C1", "accentHex": "#C9A477", "motifGlyph": "橡果"}, {"id": "fab_paw_doudizhu_4", "sourceType": "minigame", "sourceId": "paw_doudizhu", "sourceTitle": "萌爪粮仓·经典斗地主", "name": "冬灯守仓菱", "season": "winter", "bgHex": "#F3E8DF", "accentHex": "#CDA79A", "motifGlyph": "🏮"}, {"id": "fab_paw_study_sudoku_1", "sourceType": "minigame", "sourceId": "paw_study_sudoku", "sourceTitle": "萌爪书房·六九数独", "name": "春窗数格花", "season": "spring", "bgHex": "#FDE8E8", "accentHex": "#D7ABAF", "motifGlyph": "🌸"}, {"id": "fab_paw_study_sudoku_2", "sourceType": "minigame", "sourceId": "paw_study_sudoku", "sourceTitle": "萌爪书房·六九数独", "name": "夏叶九宫格", "season": "summer", "bgHex": "#E8F0DD", "accentHex": "#B3C69D", "motifGlyph": "🌿"}, {"id": "fab_paw_study_sudoku_3", "sourceType": "minigame", "sourceId": "paw_study_sudoku", "sourceTitle": "萌爪书房·六九数独", "name": "秋茶书页线", "season": "autumn", "bgHex": "#F5E8D3", "accentHex": "#CDB38C", "motifGlyph": "🍵"}, {"id": "fab_paw_study_sudoku_4", "sourceType": "minigame", "sourceId": "paw_study_sudoku", "sourceTitle": "萌爪书房·六九数独", "name": "冬星数独绣", "season": "winter", "bgHex": "#E8EAF3", "accentHex": "#B7BDD5", "motifGlyph": "⭐"}, {"id": "fab_paw_cat_jam_1", "sourceType": "minigame", "sourceId": "paw_cat_jam", "sourceTitle": "萌爪巷口·猫车华容道", "name": "春巷爪印径", "season": "spring", "bgHex": "#F7E7DF", "accentHex": "#D6B4A3", "motifGlyph": "🐾"}, {"id": "fab_paw_cat_jam_2", "sourceType": "minigame", "sourceId": "paw_cat_jam", "sourceTitle": "萌爪巷口·猫车华容道", "name": "夏潮猫车道", "season": "summer", "bgHex": "#D9F0FF", "accentHex": "#A4C8D8", "motifGlyph": "🌊"}, {"id": "fab_paw_cat_jam_3", "sourceType": "minigame", "sourceId": "paw_cat_jam", "sourceTitle": "萌爪巷口·猫车华容道", "name": "秋叶错车菱", "season": "autumn", "bgHex": "#F6E5D8", "accentHex": "#D3AC8E", "motifGlyph": "🍁"}, {"id": "fab_paw_cat_jam_4", "sourceType": "minigame", "sourceId": "paw_cat_jam", "sourceTitle": "萌爪巷口·猫车华容道", "name": "冬灯归车线", "season": "winter", "bgHex": "#F3E4E4", "accentHex": "#CCA5AA", "motifGlyph": "🏮"}, {"id": "fab_paw_bamboo_gomoku_1", "sourceType": "minigame", "sourceId": "paw_bamboo_gomoku", "sourceTitle": "萌爪竹庭·五子棋", "name": "春竹落子格", "season": "spring", "bgHex": "#E5EEDA", "accentHex": "#A9BF96", "motifGlyph": "🌿"}, {"id": "fab_paw_bamboo_gomoku_2", "sourceType": "minigame", "sourceId": "paw_bamboo_gomoku", "sourceTitle": "萌爪竹庭·五子棋", "name": "夏茶连珠点", "season": "summer", "bgHex": "#E5F0E8", "accentHex": "#A9C7B4", "motifGlyph": "🍵"}, {"id": "fab_paw_bamboo_gomoku_3", "sourceType": "minigame", "sourceId": "paw_bamboo_gomoku", "sourceTitle": "萌爪竹庭·五子棋", "name": "秋庭橡果绣", "season": "autumn", "bgHex": "#F0E6CF", "accentHex": "#C4AF83", "motifGlyph": "橡果"}, {"id": "fab_paw_bamboo_gomoku_4", "sourceType": "minigame", "sourceId": "paw_bamboo_gomoku", "sourceTitle": "萌爪竹庭·五子棋", "name": "冬雪棋盘菱", "season": "winter", "bgHex": "#E9EFF0", "accentHex": "#B3C6CA", "motifGlyph": "❄️"}, {"id": "fab_paw_meadow_mines_1", "sourceType": "minigame", "sourceId": "paw_meadow_mines", "sourceTitle": "萌爪草甸·扫雷寻花", "name": "春甸寻花绽", "season": "spring", "bgHex": "#F8E9E6", "accentHex": "#D8B0B5", "motifGlyph": "🌸"}, {"id": "fab_paw_meadow_mines_2", "sourceType": "minigame", "sourceId": "paw_meadow_mines", "sourceTitle": "萌爪草甸·扫雷寻花", "name": "夏草探路格", "season": "summer", "bgHex": "#E5F0DC", "accentHex": "#ADC798", "motifGlyph": "🌿"}, {"id": "fab_paw_meadow_mines_3", "sourceType": "minigame", "sourceId": "paw_meadow_mines", "sourceTitle": "萌爪草甸·扫雷寻花", "name": "秋莓寻径点", "season": "autumn", "bgHex": "#F3E1E5", "accentHex": "#C7A0AF", "motifGlyph": "莓果"}, {"id": "fab_paw_meadow_mines_4", "sourceType": "minigame", "sourceId": "paw_meadow_mines", "sourceTitle": "萌爪草甸·扫雷寻花", "name": "冬星花甸绣", "season": "winter", "bgHex": "#E8E9F1", "accentHex": "#B8BBD0", "motifGlyph": "⭐"}, {"id": "fab_paw_hunan_paodekuai_1", "sourceType": "minigame", "sourceId": "paw_hunan_paodekuai", "sourceTitle": "萌爪湘味·十六张跑得快", "name": "春湘爪步格", "season": "spring", "bgHex": "#F4EBDD", "accentHex": "#C8B599", "motifGlyph": "🐾"}, {"id": "fab_paw_hunan_paodekuai_2", "sourceType": "minigame", "sourceId": "paw_hunan_paodekuai", "sourceTitle": "萌爪湘味·十六张跑得快", "name": "夏湘快步浪", "season": "summer", "bgHex": "#E0EFEC", "accentHex": "#A4C6BD", "motifGlyph": "🌊"}, {"id": "fab_paw_hunan_paodekuai_3", "sourceType": "minigame", "sourceId": "paw_hunan_paodekuai", "sourceTitle": "萌爪湘味·十六张跑得快", "name": "秋茶十六线", "season": "autumn", "bgHex": "#F6E7D2", "accentHex": "#D1B18B", "motifGlyph": "🍵"}, {"id": "fab_paw_hunan_paodekuai_4", "sourceType": "minigame", "sourceId": "paw_hunan_paodekuai", "sourceTitle": "萌爪湘味·十六张跑得快", "name": "冬灯跑牌菱", "season": "winter", "bgHex": "#F5E3DF", "accentHex": "#D2AAA1", "motifGlyph": "🏮"}, {"id": "fab_paw_fruit_merge_1", "sourceType": "minigame", "sourceId": "paw_fruit_merge", "sourceTitle": "萌爪果园·六十步合果", "name": "春花合果枝", "season": "spring", "bgHex": "#FBE8E2", "accentHex": "#D7B0A8", "motifGlyph": "🌸"}, {"id": "fab_paw_fruit_merge_2", "sourceType": "minigame", "sourceId": "paw_fruit_merge", "sourceTitle": "萌爪果园·六十步合果", "name": "夏莓合果点", "season": "summer", "bgHex": "#F9E4E6", "accentHex": "#D5A3AE", "motifGlyph": "🍓"}, {"id": "fab_paw_fruit_merge_3", "sourceType": "minigame", "sourceId": "paw_fruit_merge", "sourceTitle": "萌爪果园·六十步合果", "name": "秋叶六十格", "season": "autumn", "bgHex": "#F3E6C9", "accentHex": "#CCB180", "motifGlyph": "🍁"}, {"id": "fab_paw_fruit_merge_4", "sourceType": "minigame", "sourceId": "paw_fruit_merge", "sourceTitle": "萌爪果园·六十步合果", "name": "冬雪果枝绣", "season": "winter", "bgHex": "#E9EEF3", "accentHex": "#B7C5D4", "motifGlyph": "❄️"}, {"id": "fab_paw_pastry_link_1", "sourceType": "minigame", "sourceId": "paw_pastry_link", "sourceTitle": "萌爪点心铺·午后连连看", "name": "春花双糕绽", "season": "spring", "bgHex": "#FCE8ED", "accentHex": "#D8AFBF", "motifGlyph": "🌸"}, {"id": "fab_paw_pastry_link_2", "sourceType": "minigame", "sourceId": "paw_pastry_link", "sourceTitle": "萌爪点心铺·午后连连看", "name": "夏茶连点浪", "season": "summer", "bgHex": "#E8F0DF", "accentHex": "#B4C69F", "motifGlyph": "🍵"}, {"id": "fab_paw_pastry_link_3", "sourceType": "minigame", "sourceId": "paw_pastry_link", "sourceTitle": "萌爪点心铺·午后连连看", "name": "秋莓夹心菱", "season": "autumn", "bgHex": "#F1E2E8", "accentHex": "#C7A9B8", "motifGlyph": "莓果"}, {"id": "fab_paw_pastry_link_4", "sourceType": "minigame", "sourceId": "paw_pastry_link", "sourceTitle": "萌爪点心铺·午后连连看", "name": "冬暖双心线", "season": "winter", "bgHex": "#F6E8E0", "accentHex": "#D3B4A5", "motifGlyph": "♡"}, {"id": "fab_paw_daily_puzzle_1", "sourceType": "minigame", "sourceId": "paw_daily_puzzle", "sourceTitle": "每日一分钟·萌爪残局", "name": "春爪解局格", "season": "spring", "bgHex": "#EAF0E1", "accentHex": "#B4C5A1", "motifGlyph": "🐾"}, {"id": "fab_paw_daily_puzzle_2", "sourceType": "minigame", "sourceId": "paw_daily_puzzle", "sourceTitle": "每日一分钟·萌爪残局", "name": "夏贝片刻浪", "season": "summer", "bgHex": "#E2EFF3", "accentHex": "#ACCAD5", "motifGlyph": "🐚"}, {"id": "fab_paw_daily_puzzle_3", "sourceType": "minigame", "sourceId": "paw_daily_puzzle", "sourceTitle": "每日一分钟·萌爪残局", "name": "秋叶残局绣", "season": "autumn", "bgHex": "#F3E7D7", "accentHex": "#CBB397", "motifGlyph": "🍁"}, {"id": "fab_paw_daily_puzzle_4", "sourceType": "minigame", "sourceId": "paw_daily_puzzle", "sourceTitle": "每日一分钟·萌爪残局", "name": "冬星一分钟", "season": "winter", "bgHex": "#ECE9F2", "accentHex": "#C2B8D3", "motifGlyph": "⭐"}, {"id": "fab_paw_northeast_hongshi_1", "sourceType": "minigame", "sourceId": "paw_northeast_hongshi", "sourceTitle": "萌爪东北红十·亮牌找朋友", "name": "春桃红十相逢", "season": "spring", "bgHex": "#FDE8E8", "accentHex": "#C98287", "motifGlyph": "🌸"}, {"id": "fab_paw_northeast_hongshi_2", "sourceType": "minigame", "sourceId": "paw_northeast_hongshi", "sourceTitle": "萌爪东北红十·亮牌找朋友", "name": "夏野同心亮牌", "season": "summer", "bgHex": "#EDF3DE", "accentHex": "#D89B95", "motifGlyph": "♡"}, {"id": "fab_paw_northeast_hongshi_3", "sourceType": "minigame", "sourceId": "paw_northeast_hongshi", "sourceTitle": "萌爪东北红十·亮牌找朋友", "name": "秋穗爪印结伴", "season": "autumn", "bgHex": "#F4E3C1", "accentHex": "#C59A78", "motifGlyph": "🐾"}, {"id": "fab_paw_northeast_hongshi_4", "sourceType": "minigame", "sourceId": "paw_northeast_hongshi", "sourceTitle": "萌爪东北红十·亮牌找朋友", "name": "冬灯红十暖友", "season": "winter", "bgHex": "#EEE9E4", "accentHex": "#BD8580", "motifGlyph": "🏮"}, {"id": "fab_paw_shell_post_1", "sourceType": "minigame", "sourceId": "paw_shell_post", "sourceTitle": "月光贝壳邮局", "name": "春汐贝笺初寄", "season": "spring", "bgHex": "#F8E8DF", "accentHex": "#C6A2A4", "motifGlyph": "🐚"}, {"id": "fab_paw_shell_post_2", "sourceType": "minigame", "sourceId": "paw_shell_post", "sourceTitle": "月光贝壳邮局", "name": "夏潮月邮轻漾", "season": "summer", "bgHex": "#DFF0ED", "accentHex": "#8CB8BE", "motifGlyph": "≈"}, {"id": "fab_paw_shell_post_3", "sourceType": "minigame", "sourceId": "paw_shell_post", "sourceTitle": "月光贝壳邮局", "name": "秋星邮路拾光", "season": "autumn", "bgHex": "#F4E8D1", "accentHex": "#C7A776", "motifGlyph": "⭐"}, {"id": "fab_paw_shell_post_4", "sourceType": "minigame", "sourceId": "paw_shell_post", "sourceTitle": "月光贝壳邮局", "name": "冬雪贝函安眠", "season": "winter", "bgHex": "#E8EDF5", "accentHex": "#B0B9D0", "motifGlyph": "❄️"}, {"id": "fab_paw_cloud_hop_1", "sourceType": "minigame", "sourceId": "paw_cloud_hop", "sourceTitle": "云端星光跳跳岛", "name": "春云花岛轻跃", "season": "spring", "bgHex": "#F7E9EE", "accentHex": "#C7A2BB", "motifGlyph": "🌸"}, {"id": "fab_paw_cloud_hop_2", "sourceType": "minigame", "sourceId": "paw_cloud_hop", "sourceTitle": "云端星光跳跳岛", "name": "夏夜星阶漫跳", "season": "summer", "bgHex": "#E2EDF7", "accentHex": "#B4B4D5", "motifGlyph": "⭐"}, {"id": "fab_paw_cloud_hop_3", "sourceType": "minigame", "sourceId": "paw_cloud_hop", "sourceTitle": "云端星光跳跳岛", "name": "秋叶浮岛小憩", "season": "autumn", "bgHex": "#F6E7CF", "accentHex": "#D0AC85", "motifGlyph": "🍁"}, {"id": "fab_paw_cloud_hop_4", "sourceType": "minigame", "sourceId": "paw_cloud_hop", "sourceTitle": "云端星光跳跳岛", "name": "冬绒云爪踏雪", "season": "winter", "bgHex": "#EDF0F4", "accentHex": "#AABCC7", "motifGlyph": "🐾"}, {"id": "fab_paw_garden_tea_1", "sourceType": "minigame", "sourceId": "paw_garden_tea", "sourceTitle": "花园午后·双杯花果茶", "name": "春樱双杯轻语", "season": "spring", "bgHex": "#FCE8E5", "accentHex": "#D5A1A0", "motifGlyph": "🌸"}, {"id": "fab_paw_garden_tea_2", "sourceType": "minigame", "sourceId": "paw_garden_tea", "sourceTitle": "花园午后·双杯花果茶", "name": "夏莓茶庭微凉", "season": "summer", "bgHex": "#EAF0DD", "accentHex": "#CA939B", "motifGlyph": "🍓"}, {"id": "fab_paw_garden_tea_3", "sourceType": "minigame", "sourceId": "paw_garden_tea", "sourceTitle": "花园午后·双杯花果茶", "name": "秋叶暖盏相依", "season": "autumn", "bgHex": "#F5E7CE", "accentHex": "#C8A27E", "motifGlyph": "🍵"}, {"id": "fab_paw_garden_tea_4", "sourceType": "minigame", "sourceId": "paw_garden_tea", "sourceTitle": "花园午后·双杯花果茶", "name": "冬窗雪茶慢暖", "season": "winter", "bgHex": "#EEEAF1", "accentHex": "#B8ADC5", "motifGlyph": "❄️"}, {"id": "fab_paw_reversi_1", "sourceType": "minigame", "sourceId": "paw_reversi", "sourceTitle": "萌爪森林·翻转棋", "name": "春芽翻叶棋语", "season": "spring", "bgHex": "#E9F0DF", "accentHex": "#A3BC96", "motifGlyph": "🍃"}, {"id": "fab_paw_reversi_2", "sourceType": "minigame", "sourceId": "paw_reversi", "sourceTitle": "萌爪森林·翻转棋", "name": "夏荫双爪落子", "season": "summer", "bgHex": "#E0EEEA", "accentHex": "#96B8AE", "motifGlyph": "🐾"}, {"id": "fab_paw_reversi_3", "sourceType": "minigame", "sourceId": "paw_reversi", "sourceTitle": "萌爪森林·翻转棋", "name": "秋实棋林拾趣", "season": "autumn", "bgHex": "#F1E4CD", "accentHex": "#BBA184", "motifGlyph": "橡果"}, {"id": "fab_paw_reversi_4", "sourceType": "minigame", "sourceId": "paw_reversi", "sourceTitle": "萌爪森林·翻转棋", "name": "冬星棋径归巢", "season": "winter", "bgHex": "#E8EBEE", "accentHex": "#A8B5BC", "motifGlyph": "⭐"}, {"id": "fab_paw_solitaire_1", "sourceType": "minigame", "sourceId": "paw_solitaire", "sourceTitle": "四季花园·花果纸牌接龙", "name": "春花牌径初绽", "season": "spring", "bgHex": "#FAE9E6", "accentHex": "#CFA4AE", "motifGlyph": "🌸"}, {"id": "fab_paw_solitaire_2", "sourceType": "minigame", "sourceId": "paw_solitaire", "sourceTitle": "四季花园·花果纸牌接龙", "name": "夏莓纸叶成行", "season": "summer", "bgHex": "#EBF1DE", "accentHex": "#D0A0A0", "motifGlyph": "🍓"}, {"id": "fab_paw_solitaire_3", "sourceType": "minigame", "sourceId": "paw_solitaire", "sourceTitle": "四季花园·花果纸牌接龙", "name": "秋叶叠牌成诗", "season": "autumn", "bgHex": "#F6E5C9", "accentHex": "#C5A078", "motifGlyph": "🍁"}, {"id": "fab_paw_solitaire_4", "sourceType": "minigame", "sourceId": "paw_solitaire", "sourceTitle": "四季花园·花果纸牌接龙", "name": "冬雪牌园静候", "season": "winter", "bgHex": "#E9EEF6", "accentHex": "#ADBBD0", "motifGlyph": "❄️"}, {"id": "fab_paw_color_cards_1", "sourceType": "minigame", "sourceId": "paw_color_cards", "sourceTitle": "小窝茶会·彩爪接龙牌", "name": "春爪彩牌相邀", "season": "spring", "bgHex": "#F9E6E4", "accentHex": "#D2A1AD", "motifGlyph": "🐾"}, {"id": "fab_paw_color_cards_2", "sourceType": "minigame", "sourceId": "paw_color_cards", "sourceTitle": "小窝茶会·彩爪接龙牌", "name": "夏盏彩序微风", "season": "summer", "bgHex": "#E3F0EA", "accentHex": "#A1C1B2", "motifGlyph": "🍵"}, {"id": "fab_paw_color_cards_3", "sourceType": "minigame", "sourceId": "paw_color_cards", "sourceTitle": "小窝茶会·彩爪接龙牌", "name": "秋心接彩入窝", "season": "autumn", "bgHex": "#F5E6D1", "accentHex": "#CBAB94", "motifGlyph": "♡"}, {"id": "fab_paw_color_cards_4", "sourceType": "minigame", "sourceId": "paw_color_cards", "sourceTitle": "小窝茶会·彩爪接龙牌", "name": "冬灯茶牌暖聚", "season": "winter", "bgHex": "#F0E9ED", "accentHex": "#C5A8B3", "motifGlyph": "🏮"}, {"id": "fab_paw_sichuan_mahjong_1", "sourceType": "minigame", "sourceId": "paw_sichuan_mahjong", "sourceTitle": "萌爪川麻·血战血流", "name": "春竹花牌轻叙", "season": "spring", "bgHex": "#E7EFDE", "accentHex": "#A5BD94", "motifGlyph": "🍃"}, {"id": "fab_paw_sichuan_mahjong_2", "sourceType": "minigame", "sourceId": "paw_sichuan_mahjong", "sourceTitle": "萌爪川麻·血战血流", "name": "夏江牌浪清和", "season": "summer", "bgHex": "#DEEFED", "accentHex": "#97BCB9", "motifGlyph": "≈"}, {"id": "fab_paw_sichuan_mahjong_3", "sourceType": "minigame", "sourceId": "paw_sichuan_mahjong", "sourceTitle": "萌爪川麻·血战血流", "name": "秋巷茶牌慢聚", "season": "autumn", "bgHex": "#F4E6CE", "accentHex": "#C3AA85", "motifGlyph": "🍵"}, {"id": "fab_paw_sichuan_mahjong_4", "sourceType": "minigame", "sourceId": "paw_sichuan_mahjong", "sourceTitle": "萌爪川麻·血战血流", "name": "冬炉爪牌守暖", "season": "winter", "bgHex": "#EEE7DF", "accentHex": "#B6AAA0", "motifGlyph": "🐾"}, {"id": "fab_paw_shanxi_koudian_1", "sourceType": "minigame", "sourceId": "paw_shanxi_koudian", "sourceTitle": "晋韵萌爪·山西硬扣点", "name": "春杏晋院点芳", "season": "spring", "bgHex": "#F9E8DF", "accentHex": "#D0AA9C", "motifGlyph": "🌸"}, {"id": "fab_paw_shanxi_koudian_2", "sourceType": "minigame", "sourceId": "paw_shanxi_koudian", "sourceTitle": "晋韵萌爪·山西硬扣点", "name": "夏槐窗格数点", "season": "summer", "bgHex": "#E8EEDC", "accentHex": "#AFBE98", "motifGlyph": "🍃"}, {"id": "fab_paw_shanxi_koudian_3", "sourceType": "minigame", "sourceId": "paw_shanxi_koudian", "sourceTitle": "晋韵萌爪·山西硬扣点", "name": "秋灯晋巷扣月", "season": "autumn", "bgHex": "#F3E2C8", "accentHex": "#C7A17D", "motifGlyph": "🏮"}, {"id": "fab_paw_shanxi_koudian_4", "sourceType": "minigame", "sourceId": "paw_shanxi_koudian", "sourceTitle": "晋韵萌爪·山西硬扣点", "name": "冬雪爪点归院", "season": "winter", "bgHex": "#ECE9E6", "accentHex": "#B5ADA8", "motifGlyph": "❄️"}, {"id": "fab_focus_timer_1", "sourceType": "daily", "sourceId": "focus_timer", "sourceTitle": "喵伴专注钟", "name": "春窗爪影", "season": "spring", "bgHex": "#F6EDE0", "accentHex": "#A9BEA1", "motifGlyph": "🐾"}, {"id": "fab_focus_timer_2", "sourceType": "daily", "sourceId": "focus_timer", "sourceTitle": "喵伴专注钟", "name": "夏潮静读", "season": "summer", "bgHex": "#E5F1EE", "accentHex": "#9BBFCA", "motifGlyph": "波纹"}, {"id": "fab_focus_timer_3", "sourceType": "daily", "sourceId": "focus_timer", "sourceTitle": "喵伴专注钟", "name": "秋茶慢针", "season": "autumn", "bgHex": "#F4E3C1", "accentHex": "#C8A887", "motifGlyph": "🍵"}, {"id": "fab_focus_timer_4", "sourceType": "daily", "sourceId": "focus_timer", "sourceTitle": "喵伴专注钟", "name": "冬夜星绗", "season": "winter", "bgHex": "#E8EAF3", "accentHex": "#B7B4CF", "motifGlyph": "⭐"}, {"id": "fab_focus_timer_5", "sourceType": "daily", "sourceId": "focus_timer", "sourceTitle": "喵伴专注钟", "name": "花间缓息", "season": "spring", "bgHex": "#FDE8E8", "accentHex": "#C9A5AC", "motifGlyph": "🌸"}, {"id": "fab_care_reminder_1", "sourceType": "daily", "sourceId": "care_reminder", "sourceTitle": "温柔喝水护眼关怀", "name": "清夏茶露", "season": "summer", "bgHex": "#EAF4E7", "accentHex": "#ACC8B0", "motifGlyph": "🍵"}, {"id": "fab_care_reminder_2", "sourceType": "daily", "sourceId": "care_reminder", "sourceTitle": "温柔喝水护眼关怀", "name": "秋叶远眺", "season": "autumn", "bgHex": "#F5E8D7", "accentHex": "#CEA78E", "motifGlyph": "🍁"}, {"id": "fab_care_reminder_3", "sourceType": "daily", "sourceId": "care_reminder", "sourceTitle": "温柔喝水护眼关怀", "name": "雪窗暖盏", "season": "winter", "bgHex": "#EDF1F4", "accentHex": "#B2C5D0", "motifGlyph": "雪花"}, {"id": "fab_care_reminder_4", "sourceType": "daily", "sourceId": "care_reminder", "sourceTitle": "温柔喝水护眼关怀", "name": "春心柔格", "season": "spring", "bgHex": "#F9E9E2", "accentHex": "#D5AEA1", "motifGlyph": "♡"}, {"id": "fab_care_reminder_5", "sourceType": "daily", "sourceId": "care_reminder", "sourceTitle": "温柔喝水护眼关怀", "name": "贝湾润目", "season": "summer", "bgHex": "#E6F1F1", "accentHex": "#ADC9C6", "motifGlyph": "🐚"}, {"id": "fab_garden_helper_1", "sourceType": "daily", "sourceId": "garden_helper", "sourceTitle": "后花园与离线小帮手", "name": "橡果秋眠", "season": "autumn", "bgHex": "#EEE6D1", "accentHex": "#BDB58D", "motifGlyph": "橡果"}, {"id": "fab_garden_helper_2", "sourceType": "daily", "sourceId": "garden_helper", "sourceTitle": "后花园与离线小帮手", "name": "冬圃小灯", "season": "winter", "bgHex": "#F2EBDD", "accentHex": "#D2B693", "motifGlyph": "🏮"}, {"id": "fab_garden_helper_3", "sourceType": "daily", "sourceId": "garden_helper", "sourceTitle": "后花园与离线小帮手", "name": "春圃花信", "season": "spring", "bgHex": "#F5EAE8", "accentHex": "#C7B3C5", "motifGlyph": "🌸"}, {"id": "fab_garden_helper_4", "sourceType": "daily", "sourceId": "garden_helper", "sourceTitle": "后花园与离线小帮手", "name": "夏叶轻织", "season": "summer", "bgHex": "#E7EFDC", "accentHex": "#ADC29B", "motifGlyph": "🍃"}, {"id": "fab_garden_helper_5", "sourceType": "daily", "sourceId": "garden_helper", "sourceTitle": "后花园与离线小帮手", "name": "莓枝暮秋", "season": "autumn", "bgHex": "#F3E4DF", "accentHex": "#C19B9E", "motifGlyph": "莓果"}, {"id": "fab_daily_summary_1", "sourceType": "daily", "sourceId": "daily_summary", "sourceTitle": "喵爪治愈日结手账", "name": "雪页微星", "season": "winter", "bgHex": "#EEEAF2", "accentHex": "#C0B5CE", "motifGlyph": "⭐"}, {"id": "fab_daily_summary_2", "sourceType": "daily", "sourceId": "daily_summary", "sourceTitle": "喵爪治愈日结手账", "name": "春页爪印", "season": "spring", "bgHex": "#F8EDDC", "accentHex": "#D3BE9E", "motifGlyph": "🐾"}, {"id": "fab_daily_summary_3", "sourceType": "daily", "sourceId": "daily_summary", "sourceTitle": "喵爪治愈日结手账", "name": "夏笺潮声", "season": "summer", "bgHex": "#D9F0FF", "accentHex": "#A8C5D5", "motifGlyph": "波纹"}, {"id": "fab_daily_summary_4", "sourceType": "daily", "sourceId": "daily_summary", "sourceTitle": "喵爪治愈日结手账", "name": "秋笺心暖", "season": "autumn", "bgHex": "#F5E5D6", "accentHex": "#D1AA97", "motifGlyph": "♡"}, {"id": "fab_daily_summary_5", "sourceType": "daily", "sourceId": "daily_summary", "sourceTitle": "喵爪治愈日结手账", "name": "冬灯缝晚", "season": "winter", "bgHex": "#F4EDDE", "accentHex": "#CDBB95", "motifGlyph": "🏮"}, {"id": "fab_bond_aquarium_memory_1", "sourceType": "daily", "sourceId": "bond_aquarium_memory", "sourceTitle": "老友记忆与生态鱼缸陪伴", "name": "春水旧友", "season": "spring", "bgHex": "#F5E9EA", "accentHex": "#C8ADB8", "motifGlyph": "♡"}, {"id": "fab_bond_aquarium_memory_2", "sourceType": "daily", "sourceId": "bond_aquarium_memory", "sourceTitle": "老友记忆与生态鱼缸陪伴", "name": "夏湾贝梦", "season": "summer", "bgHex": "#E1F0EC", "accentHex": "#A6C7BF", "motifGlyph": "🐚"}, {"id": "fab_bond_aquarium_memory_3", "sourceType": "daily", "sourceId": "bond_aquarium_memory", "sourceTitle": "老友记忆与生态鱼缸陪伴", "name": "秋水叶舟", "season": "autumn", "bgHex": "#F0E8D8", "accentHex": "#C4B58E", "motifGlyph": "🍁"}, {"id": "fab_bond_aquarium_memory_4", "sourceType": "daily", "sourceId": "bond_aquarium_memory", "sourceTitle": "老友记忆与生态鱼缸陪伴", "name": "冬澜雪忆", "season": "winter", "bgHex": "#E9EFF4", "accentHex": "#B6C1D1", "motifGlyph": "雪花"}];
    const M_PW_CO_ACTIONS = [{"id": "whale_thread", "title": "汐汐轻递彩线", "warmLine": "我把彩线轻轻递给你，想怎么转都好，汐汐陪你慢慢缝进今天的温柔。"}, {"id": "cat_knead", "title": "奶橘踩奶抚角", "warmLine": "这块小布角交给奶橘吧，我轻轻踩一踩，你只管把喜欢的颜色放在一起。"}, {"id": "fox_star_patch", "title": "雪团轻缀星芒", "warmLine": "雪团替你点一颗小星星吧，不遮住你的花纹，只让这份心意悄悄发亮。"}, {"id": "trio_cheer", "title": "三萌围坐装订", "warmLine": "我们都围坐好啦，为你的拼布轻轻喝彩，再把今天的暖意装订进永久手账。"}];
    const M_PW_DAILY_CAP = 3;
    let mPwSelectedIdx = 0;

    function ensureMobilePatchwork() {
      if (!S.patchwork || typeof S.patchwork !== "object") {
        const d = todayStr();
        S.patchwork = {
          seq: 1,
          tplId: M_PW_TEMPLATES[0].id,
          activeSwatchId: M_PW_SWATCHES[0].id,
          coActionId: M_PW_CO_ACTIONS[0].id,
          unlocked: {
            [M_PW_SWATCHES[0].id]: { day: d, sourceTitle: M_PW_SWATCHES[0].sourceTitle },
            [M_PW_SWATCHES[72].id]: { day: d, sourceTitle: M_PW_SWATCHES[72].sourceTitle }
          },
          dailyCounts: {},
          nonces: [],
          cells: [
            { idx: 0, swatchId: M_PW_SWATCHES[0].id, rot: 0, day: d, sourceTitle: M_PW_SWATCHES[0].sourceTitle },
            { idx: 1, swatchId: M_PW_SWATCHES[72].id, rot: 90, day: d, sourceTitle: M_PW_SWATCHES[72].sourceTitle }
          ],
          undoStack: [],
          savedWorks: [],
          hungWorkId: ""
        };
      }
      return S.patchwork;
    }
    function grantMobilePatchworkSwatch(sourceId, nonce = "") {
      const pw = ensureMobilePatchwork();
      if (nonce && pw.nonces.includes(nonce)) return { granted: false, deduplicated: true };
      if (nonce) { pw.nonces.push(nonce); if (pw.nonces.length > 240) pw.nonces.shift(); }
      const pool = M_PW_SWATCHES.filter((s) => s.sourceId === sourceId);
      if (!pool.length) return { granted: false };
      const d = todayStr();
      if (!pw.dailyCounts[d]) pw.dailyCounts[d] = {};
      const used = Number(pw.dailyCounts[d][sourceId] || 0);
      if (used >= M_PW_DAILY_CAP) return { granted: false, reason: "daily_cap" };
      const chosen = pool.find((s) => !pw.unlocked[s.id]) || pool[used % pool.length];
      pw.dailyCounts[d][sourceId] = used + 1;
      pw.unlocked[chosen.id] = { day: d, sourceTitle: chosen.sourceTitle };
      pw.activeSwatchId = chosen.id;
      persist();
      return { granted: true, swatchId: chosen.id };
    }
    window.__PAW_MOBILE_PATCHWORK_API = {
      getState: () => ensureMobilePatchwork(),
      grantSwatch: (sid, nonce) => grantMobilePatchworkSwatch(sid, nonce),
      rotateCell: (idx) => {
        const pw = ensureMobilePatchwork();
        const hit = pw.cells.find((c) => c.idx === idx) || pw.cells[0];
        if (!hit) return null;
        pw.undoStack.push(JSON.parse(JSON.stringify(pw.cells)));
        hit.rot = (hit.rot + 90) % 360;
        persist(); renderTab();
        return hit;
      },
      saveAndHang: () => {
        const pw = ensureMobilePatchwork();
        const tp = M_PW_TEMPLATES.find((t) => t.id === pw.tplId) || M_PW_TEMPLATES[0];
        pw.seq = Number(pw.seq || 1) + 1;
        const wid = "mpw_" + pw.seq;
        pw.savedWorks.unshift({ id: wid, title: tp.name, tplId: tp.id, day: todayStr(), coActionId: pw.coActionId, count: pw.cells.length });
        pw.hungWorkId = wid;
        persist(); renderTab();
        return wid;
      }
    };

    const REGIONAL_TOP3_IDS = ["paw_northeast_hongshi", "paw_sichuan_mahjong", "paw_shanxi_koudian"];
    function sortMobileRegistryGames(rawList) {
      const arr = Array.isArray(rawList) ? rawList.filter((g) => g && g.enabled !== false && g.online !== false) : [];
      const rankOf = (g) => {
        const idx = REGIONAL_TOP3_IDS.indexOf(g.gameId);
        if (idx >= 0) return idx;
        if (g.category === "mahjong") return 3;
        if (g.preferredPopoverSize === "wide" || g.gameId === "paw_daily_puzzle") return 4;
        if (g.category === "board_card") return 5;
        return 6;
      };
      return arr.slice().sort((a, b) => rankOf(a) - rankOf(b));
    }
    function getFeaturedRegionalTop3() {
      const regional = registryGames.filter((g) => REGIONAL_TOP3_IDS.includes(g.gameId) || g.category === "mahjong");
      return (regional.length >= 3 ? regional : registryGames).slice(0, 3);
    }

    let registryGames = [];
    let triviaBank = [{ q: "蓝鲸的心脏大约有多重？", opts: ["约180公斤", "约18公斤", "约1.8吨"], ans: 0, fun: "蓝鲸心脏重达约180公斤！", tag: "🐳 海洋" }];
    let activeTab = "pet";
    let bubbleMsg = CHARS[S.charId].greet;
    let quizIdx = 0;
    let quizAnswered = false;
    let quizPicked = -1;
    let selectedSeedIdx = 0;

    // Single-send idempotent handshake lock (prevents PAW_HOST_INIT ping-pong!)
    const initializedWins = new WeakSet();
    let mountSeed = 20261223;
    let activeGameId = null;

    function sendHostInitOnce(targetWin, gid) {
      if (!targetWin || initializedWins.has(targetWin)) return false;
      initializedWins.add(targetWin);
      const rec = S.minigameRecords[gid] || {};
      targetWin.postMessage({
        type: "PAW_HOST_INIT",
        protocol: "PawMiniGameBridge/v1",
        payload: {
          charId: S.charId,
          muted: Boolean(S.muted),
          loveLv: S.loveLv,
          highScore: Number(rec.highScore || 0),
          seed: mountSeed
        }
      }, "*");
      return true;
    }

    window.openMobileGame = function(gid, entryUrl, title) {
      chime(523, 784, 0.09);
      activeGameId = gid;
      mountSeed = ((Date.now() ^ ((Math.random() * 0x7fffffff) | 0)) & 0x7fffffff) || 20261223;
      const ov = document.getElementById("game-overlay");
      const fr = document.getElementById("mobile-game-frame");
      document.getElementById("overlay-title").textContent = title || gid;
      ov.classList.add("open");
      fr.onload = () => {
        try {
          const href = fr.contentWindow?.location?.href || "";
          if (!href || href === "about:blank") return;
        } catch (_) {}
        if (activeGameId === gid && fr.contentWindow) {
          sendHostInitOnce(fr.contentWindow, gid);
        }
      };
      fr.src = entryUrl;
    };

    function closeMobileGame() {
      activeGameId = null;
      const fr = document.getElementById("mobile-game-frame");
      fr.onload = null;
      fr.src = "about:blank";
      document.getElementById("game-overlay").classList.remove("open");
      renderTab();
    }
    document.getElementById("btn-back-hall").addEventListener("click", closeMobileGame);

    window.addEventListener("message", (ev) => {
      const msg = ev.data;
      if (!msg || typeof msg !== "object" || msg.protocol !== "PawMiniGameBridge/v1") return;
      if (msg.type === "PAW_MINIGAME_READY") {
        if (msg.payload?.ackHostInit === true) return;
        const fr = document.getElementById("mobile-game-frame");
        const target = (ev.source && ev.source !== window) ? ev.source : fr.contentWindow;
        if (target && !initializedWins.has(target)) {
          sendHostInitOnce(target, msg.payload?.gameId || activeGameId || "minigame");
        }
      } else if (msg.type === "PAW_MINIGAME_RESULT") {
        const p = msg.payload || {};
        const rid = String(p.resultId || "");
        if (rid && S.settledIds.includes(rid)) return;
        if (rid) S.settledIds.push(rid);
        const coinsGain = Math.min(80, Math.max(p.completed ? 5 : 0, Math.round(Number(p.coins) || 0)));
        const fishGain = Math.min(5, Math.max(0, Math.round(Number(p.fish) || 0)));
        const loveGain = Math.min(25, Math.max(0, Math.round(Number(p.loveDelta) || 0)));
        S.coins += coinsGain;
        S.fish += fishGain;
        addLove(loveGain);
        if (p.unlockedStickerId) unlockSticker(String(p.unlockedStickerId));
        if (p.completed !== false) grantMobilePatchworkSwatch(String(p.gameId || activeGameId || "paw_doudizhu"), rid ? "mpw:" + rid : "");
        const gid = String(p.gameId || activeGameId || "minigame");
        const prev = S.minigameRecords[gid] || { plays: 0, highScore: 0 };
        S.minigameRecords[gid] = {
          plays: Number(prev.plays || 0) + 1,
          highScore: Math.max(Number(prev.highScore || 0), Math.round(Number(p.score) || 0))
        };
        const mDay = todayStr(Date.now());
        ensureMobileTodoState(Date.now());
        const gmPrev = S.dailyTodos.gamesDailyByDate[mDay] || { played: 0, coins: 0, bestTitle: "" };
        const regItem = registryGames.find((x) => x.gameId === gid);
        S.dailyTodos.gamesDailyByDate[mDay] = {
          played: Number(gmPrev.played || 0) + 1,
          coins: Number(gmPrev.coins || 0) + coinsGain,
          bestTitle: (regItem && regItem.title) || gmPrev.bestTitle || gid
        };
        persist();
      }
    });

    function getLanRoomHref() {
      // 房间服务 room_server.py 只托管 /lan_room/ 与 /api（默认 8977 端口）；H5 静态页（默认 8976）自动指向同主机 8977。
      try {
        const loc = window.location;
        if (loc.protocol !== "http:" && loc.protocol !== "https:") return "./lan_room/index.html";
        const h = loc.hostname || "";
        const isLocalHost = h === "localhost" || /^127\./.test(h) || /^192\.168\./.test(h) || /^10\./.test(h) || /^172\.(1[6-9]|2\d|3[01])\./.test(h);
        if (!isLocalHost) return "./lan_room/index.html";
        if (loc.port === "8977") return "./lan_room/index.html";
        return loc.protocol + "//" + h + ":8977/lan_room/index.html";
      } catch (e) {
        return "./lan_room/index.html";
      }
    }

    function renderTab() {
      const box = document.getElementById("tab-content");
      const ch = CHARS[S.charId] || CHARS.whale;
      const hat = HATS.find((h) => h.id === S.equippedHat);

      if (activeTab === "pet") {
        const featured = getFeaturedRegionalTop3();
        const fSnap = getFocusSnap(Date.now());
        const fStats = getFocusStats(Date.now());
        const fActive = fSnap.status === "running" || fSnap.status === "paused";
        const fSnd = (S.focusTimer && S.focusTimer.soundMode === "ambient") ? "ambient" : "silent";
        const cState = ensureCareState(Date.now());
        reconcileMobileCare(Date.now());
        const cAnyOn = M_CARE_TYPES.some((t) => cState.preferences[t].enabled);
        const cBub = (!fActive && cState.dndDate !== cState.day) ? cState.activeBubble : null;
        const mTodo = ensureMobileTodoState(Date.now());
        const mDoneCnt = mTodo.items.filter((x) => x.done).length;
        const mCard = mTodo.dailyCard && mTodo.dailyCard.date === mTodo.day ? buildMobileDailyCard(mTodo.day, mTodo.items, S.charId) : null;
        const mQd = ensureMobileQuietDesk();
        const mMicro = M_MICRO_ACTIONS_12.find((m) => m.id === mActiveMicroId) || M_MICRO_ACTIONS_12[0];
        const petAlignStyle = mQd.dockMode === "left_thumb"
          ? "align-items:flex-start;padding-left:16px;"
          : (mQd.dockMode === "right_thumb" ? "align-items:flex-end;padding-right:16px;" : "align-items:center;");
        const petImgExtra = (mQd.dockMode === "bottom_peek" ? "transform:translateY(34%) scale(0.88);" : "") + (mQd.ghostPassthrough || mTouchEvaded ? "opacity:0.28;pointer-events:none;" : "");
        box.innerHTML = `
          <div class="card">
            <div class="pet-box" id="pet-tap-zone" style="${petAlignStyle}">
              ${mQd.intensityTier === "silent_still" ? "" : `<div class="bubble">${bubbleMsg}</div>`}
              ${hat && hat.sprite ? `<img class="hat" src="${hat.sprite}" alt="" style="${mQd.ghostPassthrough ? "opacity:0.28;" : ""}" />` : ""}
              <img class="pet" src="${ch.sprite}" alt="${ch.name}" style="${petImgExtra}transition:transform 0.22s,opacity 0.2s;" />
              <div style="font-size:11px;color:#fbcfe8;margin-top:3px;">${mQd.intensityTier === "silent_still" ? "🔇 静音安静陪伴中（0弹窗·0气泡·0打扰）" : `🍃 无声微动作：${mMicro.labelZh} · 轻触顺毛`}</div>
            </div>
            <div class="grid-3" style="margin-top:9px;">
              ${Object.values(CHARS).map((c) => `<button class="m-btn ${S.charId === c.id ? "active" : ""}" data-char="${c.id}">${c.emo} ${c.name}</button>`).join("")}
            </div>
            <div class="grid-2" style="margin-top:8px;">
              <button class="m-btn primary" id="btn-feed">🍚 投喂大白米饭</button>
              <button class="m-btn" id="btn-pomo">⏱ ${fActive ? "专注中 " + fSnap.mmss : "25m 一键专注"}</button>
            </div>
          </div>
          <div class="card" id="mobile-lan-card" style="border-color:rgba(125,211,252,0.68);background:linear-gradient(155deg,rgba(18,46,64,0.96),rgba(22,28,48,0.98));">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;">
              <strong style="font-size:14px;color:#bae6fd;">📡 局域网同桌 · 五子棋</strong>
              <span class="chip" style="background:rgba(125,211,252,0.16);color:#bae6fd;">同 Wi-Fi 双人</span>
            </div>
            <div style="font-size:11.5px;color:#e0f2fe;line-height:1.55;margin-top:6px;">电脑先双击「局域网同桌房间启动器」（默认端口 8977；若终端提示其他端口请用终端打印的地址），手机连同一个 Wi-Fi 后按终端地址开房，或用 6 位房码入座对弈。仅限同一可信 Wi-Fi 的公开棋盘，不含聊天与隐私数据；房主关页/离开即结束。</div>
            <a id="lan-room-entry" href="${getLanRoomHref()}" style="display:block;margin-top:8px;padding:10px 12px;border-radius:12px;background:linear-gradient(135deg,#0ea5e9,#7dd3fc);color:#082f49;font-weight:900;text-align:center;text-decoration:none;font-size:13px;">🎮 进入「喵爪同桌」局域网五子棋 →</a>
          </div>
          <div class="card" id="mobile-quiet-desk-card" style="border-color:rgba(167,243,208,0.52);">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;">
              <strong style="font-size:13px;color:#d1fae5;">🛡️ 无声陪办公位 · 单手贴边停靠</strong>
              <button class="m-btn ${mQd.ghostPassthrough ? "active" : ""}" id="btn-mqd-ghost" style="padding:3px 8px;font-size:11px;">${mQd.ghostPassthrough ? "👻 恢复实像" : "👻 透明避让"}</button>
            </div>
            <div style="font-size:10.5px;color:#cbd5e1;margin-top:4px;">🔒 纯本地工位偏好 · 触控热区自动避让 · 12 种无文字静音微动作</div>
            <div class="grid-3" style="margin-top:7px;">
              <button class="m-btn ${mQd.dockMode === "left_thumb" ? "active" : ""}" data-mqd-dock="left_thumb" style="font-size:11px;padding:5px 4px;">👈 左手贴边</button>
              <button class="m-btn ${mQd.dockMode === "bottom_peek" ? "active" : ""}" data-mqd-dock="bottom_peek" style="font-size:11px;padding:5px 4px;">🐾 底部半探头</button>
              <button class="m-btn ${mQd.dockMode === "right_thumb" ? "active" : ""}" data-mqd-dock="right_thumb" style="font-size:11px;padding:5px 4px;">👉 右手贴边</button>
            </div>
            <div class="grid-3" style="margin-top:6px;">
              <button class="m-btn ${mQd.intensityTier === "silent_still" ? "active" : ""}" data-mqd-tier="silent_still" style="font-size:11px;padding:5px 4px;">🔇 静音安静</button>
              <button class="m-btn ${mQd.intensityTier === "gentle_micro" ? "active" : ""}" data-mqd-tier="gentle_micro" style="font-size:11px;padding:5px 4px;">🍃 轻柔微动</button>
              <button class="m-btn ${mQd.intensityTier === "lively" ? "active" : ""}" data-mqd-tier="lively" style="font-size:11px;padding:5px 4px;">✨ 活泼陪伴</button>
            </div>
            <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;margin-top:7px;">
              <button class="m-btn" id="btn-mqd-micro" style="font-size:11px;padding:4px 8px;flex:1;">🐾 切换静音微动作 (${mMicro.labelZh})</button>
              <button class="m-btn" id="btn-mqd-reset" style="font-size:11px;padding:4px 8px;">↺ 重置</button>
            </div>
          </div>
          ${cBub ? `
          <div class="card" id="mobile-care-bubble" style="border-color:rgba(246,223,169,0.68);background:linear-gradient(155deg,rgba(25,36,56,0.96),rgba(16,22,38,0.98));">
            <div style="font-size:12.5px;font-weight:800;color:#fde68a;">💧 温柔健康轻提醒（0扣分·无压力）</div>
            <div style="font-size:12px;color:#f8fafc;line-height:1.45;margin-top:5px;">${cBub.text}</div>
            <div style="display:grid;grid-template-columns:1.35fr 0.9fr 0.9fr;gap:6px;margin-top:8px;">
              <button class="m-btn active" id="btn-mcare-done" style="padding:6px 4px;font-size:11.5px;">${cBub.doneBtn}</button>
              <button class="m-btn" id="btn-mcare-snooze" style="padding:6px 4px;font-size:11px;">稍后15m</button>
              <button class="m-btn" id="btn-mcare-dnd" style="padding:6px 4px;font-size:11px;">今日免扰</button>
            </div>
          </div>` : ""}
          <div class="card" id="mobile-todo-card" style="border-color:rgba(246,223,169,0.56);">
            <div style="display:flex;justify-content:space-between;align-items:center;">
              <strong style="font-size:13.5px;color:#fef3c7;">📝 今日三件事（${mDoneCnt}/3 · 100%本地零上传）</strong>
              <button class="m-btn active" id="btn-mtodo-gen-card" style="padding:3px 9px;font-size:11px;">💌 日结卡</button>
            </div>
            ${mTodo.carryoverCandidates.length > 0 && mTodo.items.length < 3 ? `
              <div style="display:flex;justify-content:space-between;align-items:center;margin-top:6px;padding:5px 8px;border-radius:9px;background:rgba(30,41,59,0.75);font-size:11px;">
                <span>🌅 昨日有 ${mTodo.carryoverCandidates.length} 件未完小事（0惩罚）</span>
                <button class="m-btn" id="btn-mtodo-carry" style="padding:2px 8px;font-size:10.5px;">温柔带入</button>
              </div>` : ""}
            ${mTodo.items.length < 3 ? `
              <div style="display:flex;gap:6px;margin-top:7px;">
                <input id="mtodo-input" type="text" maxlength="36" placeholder="写下一件今日焦点小事 (最多3件)…" style="flex:1;min-width:0;border-radius:10px;border:1px solid rgba(246,223,169,0.38);background:rgba(15,23,42,0.88);color:#fff;padding:6px 9px;font-size:12px;" />
                <button class="m-btn active" id="btn-mtodo-add" style="padding:6px 10px;font-size:12px;flex-shrink:0;">+添加</button>
              </div>` : `<div style="font-size:11px;color:#fde68a;margin-top:6px;">✦ 今日 3 件焦点已满格，轻松不焦虑～</div>`}
            <div style="display:flex;flex-direction:column;gap:6px;margin-top:7px;">
              ${mTodo.items.length ? mTodo.items.map((it) => `
                <div style="display:flex;align-items:center;gap:7px;padding:6px 8px;border-radius:11px;background:rgba(15,23,42,0.82);border:1px solid ${it.done ? "rgba(110,231,183,0.52)" : "rgba(236,204,146,0.22)"};">
                  <button class="m-btn ${it.done ? "active" : ""}" data-mtodo-toggle="${it.id}" style="padding:3px 8px;font-size:11.5px;">${it.done ? "✓" : "○"}</button>
                  <div style="flex:1;min-width:0;font-size:12px;color:${it.done ? "#a7f3d0" : "#f8fafc"};text-decoration:${it.done ? "line-through" : "none"};white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${it.text}${it.focusMinutes > 0 ? " (" + it.focusMinutes + "m)" : ""}</div>
                  <button class="m-btn" data-mtodo-focus="${it.id}" style="padding:3px 7px;font-size:11px;flex-shrink:0;">⏱25m</button>
                  <button class="m-btn" data-mtodo-del="${it.id}" style="padding:3px 6px;font-size:11px;flex-shrink:0;">✕</button>
                </div>
              `).join("") : `<div style="display:flex;flex-wrap:wrap;gap:5px;">
                <button class="m-btn" data-mtodo-preset="推进核心工作25分钟" style="font-size:11px;padding:4px 8px;">+ 推进核心工作25分钟</button>
                <button class="m-btn" data-mtodo-preset="整理重点笔记" style="font-size:11px;padding:4px 8px;">+ 整理重点笔记</button>
              </div>`}
            </div>
            ${mCard ? `
              <div id="mobile-daily-summary-card" style="margin-top:8px;padding:8px 9px;border-radius:12px;background:linear-gradient(160deg,rgba(28,36,58,0.96),rgba(15,21,36,0.98));border:1px solid rgba(246,223,169,0.6);">
                <div style="display:flex;justify-content:space-between;align-items:center;font-size:12px;">
                  <strong style="color:#fef3c7;">🐾 ${mCard.date} 喵爪治愈日结卡</strong>
                  <span class="chip">✦ ${mCard.stampTitle}</span>
                </div>
                <div style="display:grid;grid-template-columns:1fr 1fr;gap:4px;margin-top:6px;font-size:11px;color:#e2e8f0;">
                  <div>⏱专注: <b>${mCard.focusMinutes}m</b> (${mCard.focusSessions}次)</div>
                  <div>📝三件事: <b>${mCard.todosDone}/${mCard.todosTotal}</b> 件</div>
                  <div>💧轻关怀: 水${mCard.careCounts.water}·眼${mCard.careCounts.eyes}·展${mCard.careCounts.stretch}</div>
                  <div>🌱花园: <b>${mCard.gardenFlowers}朵</b> (+${mCard.gardenCoins}🪙)</div>
                  <div style="grid-column:1/-1;">🃏棋牌小游戏: <b>${mCard.gamesPlayed}局</b>${mCard.bestGameTitle ? " · " + mCard.bestGameTitle : ""}</div>
                </div>
                <div style="font-size:11.5px;color:#fde68a;margin-top:6px;line-height:1.4;">${mCard.quote}</div>
              </div>` : ""}
          </div>
          <div class="card" id="mobile-focus-card" style="border-color:rgba(134,222,193,0.46);">
            <div style="display:flex;justify-content:space-between;align-items:center;">
              <strong style="font-size:13.5px;color:#a7f3d0;">⏱ 喵伴低打扰专注钟 · ${fStats.badge}</strong>
              <button class="m-btn" id="btn-focus-snd" style="padding:3px 9px;font-size:11px;">${fSnd === "ambient" ? "🎧 轻音伴读" : "🔇 静音专注"}</button>
            </div>
            <div style="display:flex;justify-content:space-between;align-items:center;margin-top:7px;">
              <span id="m-focus-mmss" style="font-size:21px;font-weight:900;color:#fff8eb;font-variant-numeric:tabular-nums;">${fSnap.mmss}</span>
              <span style="font-size:11px;color:#cbd5e1;">今日 ${fStats.todaySessions} 次 · ${fStats.todayMinutes} 分钟 (本周 ${fStats.weekMinutes}m)</span>
            </div>
            <div style="height:6px;background:rgba(15,23,42,0.9);border-radius:99px;overflow:hidden;margin-top:5px;">
              <div id="m-focus-bar" style="height:100%;width:${fSnap.pct}%;background:linear-gradient(90deg,#34d399,#f6dfa9);"></div>
            </div>
            <div style="display:grid;grid-template-columns:repeat(4,1fr);gap:6px;margin-top:8px;">
              <button class="m-btn" data-fmin="15" style="padding:6px 4px;font-size:12px;">15m</button>
              <button class="m-btn active" data-fmin="25" style="padding:6px 4px;font-size:12px;">25m</button>
              <button class="m-btn" data-fmin="45" style="padding:6px 4px;font-size:12px;">45m</button>
              <button class="m-btn" id="btn-focus-custom" style="padding:6px 4px;font-size:11.5px;">${clampFocusMin(S.focusCustomMin || 35)}m+</button>
            </div>
            ${fActive ? `
              <div class="grid-2" style="margin-top:7px;">
                <button class="m-btn" id="btn-focus-pause">${fSnap.status === "paused" ? "▶ 继续专注" : "⏸ 暂停"}</button>
                <button class="m-btn" id="btn-focus-stop">⏹ 提前结束(0扣分)</button>
              </div>
            ` : ""}
          </div>
          <div class="card" id="mobile-care-card" style="border-color:rgba(125,211,252,0.44);">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;">
              <strong style="font-size:13px;color:#bae6fd;">💧 温柔喝水·护眼·舒展轻提醒（${cState.dndDate === cState.day ? "今日免扰" : (cAnyOn ? "守护中" : "默认关闭")}）</strong>
              <button class="m-btn" id="btn-care-expand" style="padding:3px 9px;font-size:11px;">${h5CareOpen ? "收起 ▴" : "设置 ▾"}</button>
            </div>
            <div style="font-size:11px;color:#cbd5e1;margin-top:5px;">
              今日已喝水 <b style="color:#7dd3fc;">${cState.todayCounts.water}</b> 次 · 护眼 <b style="color:#6ee7b7;">${cState.todayCounts.eyes}</b> 次 · 舒展 <b style="color:#fde68a;">${cState.todayCounts.stretch}</b> 次（专注期自动暂缓合并）
            </div>
            ${h5CareOpen ? `
            <div style="display:flex;flex-direction:column;gap:7px;margin-top:8px;">
              ${M_CARE_TYPES.map((t) => {
                const p = cState.preferences[t];
                const meta = M_CARE_META[t];
                return `<div style="padding:7px 8px;border-radius:11px;background:rgba(15,23,42,0.72);border:1px solid ${p.enabled ? "rgba(110,231,183,0.5)" : "rgba(148,163,184,0.22)"};">
                  <div style="display:flex;justify-content:space-between;align-items:center;">
                    <span style="font-size:12px;font-weight:700;">${meta.icon} ${meta.label}</span>
                    <button class="m-btn ${p.enabled ? "active" : ""}" data-ctoggle="${t}" style="padding:2px 9px;font-size:11px;">${p.enabled ? "已开启" : "已关闭"}</button>
                  </div>
                  <div style="display:grid;grid-template-columns:repeat(4,1fr);gap:5px;margin-top:6px;">
                    ${[30, 45, 60, 90].map((m) => `<button class="m-btn ${p.intervalMin === m ? "active" : ""}" data-cint="${t}:${m}" style="padding:3px 2px;font-size:11px;">${m}m</button>`).join("")}
                  </div>
                </div>`;
              }).join("")}
            </div>` : ""}
          </div>
          <div class="card">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
              <strong style="font-size:14px;color:#fecdd3;">♥️ 热门地方扑克与软萌麻将</strong>
              <span style="font-size:12px;color:#fda4af;cursor:pointer;" id="link-all-games">全部 ${registryGames.length} 款 →</span>
            </div>
            ${featured.map((g) => `
              <div class="game-item ${g.gameId === "paw_northeast_hongshi" ? "hongshi" : ""}" data-gid="${g.gameId}">
                <img src="${g.coverIcon}" alt="" />
                <div style="flex:1;min-width:0;">
                  <div style="font-size:13.5px;font-weight:800;color:#fff8f6;">${g.title}</div>
                  <div style="font-size:11px;color:#cbd5e1;margin-top:2px;">${g.subtitle}</div>
                </div>
                <span class="chip" style="background:#e11d48;color:#fff;">开局</span>
              </div>
            `).join("")}
          </div>
          <div class="card">
            <strong style="font-size:13px;color:#fde68a;">🎀 头饰衣橱（0内购纯萌爪币解锁）</strong>
            <div style="display:flex;flex-wrap:wrap;gap:6px;margin-top:8px;">
              ${HATS.map((h) => `<button class="m-btn ${S.equippedHat === h.id ? "active" : ""}" style="font-size:11.5px;padding:6px 10px;" data-hat="${h.id}">${h.icon}${h.name}${S.shopOwned.includes(h.id) ? "" : "(" + h.cost + "🪙)"}</button>`).join("")}
            </div>
          </div>
        `;
        document.getElementById("pet-tap-zone").onclick = () => {
          chime(587, 880, 0.08);
          addLove(4); S.coins += 2;
          const wRes = triggerMobileMemoryWhisper(Date.now());
          if (!wRes.shown) {
            bubbleMsg = ch.emo + " 呼噜噜～被摸头超开心！好感+4 · 萌爪币+2";
          }
          persist(); renderTab();
        };
        box.querySelectorAll("[data-char]").forEach((b) => {
          b.onclick = () => { S.charId = b.dataset.char; bubbleMsg = CHARS[S.charId].greet; chime(); persist(); renderTab(); };
        });
        document.getElementById("btn-feed").onclick = () => {
          if (S.fish <= 0 && S.coins >= 12) { S.coins -= 12; S.fish += 2; }
          if (S.fish > 0) { S.fish -= 1; addLove(12); bubbleMsg = "🍚 香喷喷米饭下肚！好感+12"; chime(523, 1046, 0.14); }
          else { bubbleMsg = "🍚 口粮不足啦～打把红十赚萌爪币吧！"; }
          persist(); renderTab();
        };
        document.getElementById("btn-pomo").onclick = () => {
          if (S.focusTimer && (S.focusTimer.status === "running" || S.focusTimer.status === "paused")) {
            togglePauseMobileFocus();
          } else {
            startMobileFocus(25);
          }
        };
        document.getElementById("btn-focus-snd").onclick = () => {
          if (!S.focusTimer) S.focusTimer = { status: "idle", durationMin: 25, soundMode: "silent" };
          S.focusTimer.soundMode = S.focusTimer.soundMode === "ambient" ? "silent" : "ambient";
          persist(); renderTab();
        };
        box.querySelectorAll("[data-fmin]").forEach((b) => {
          b.onclick = () => startMobileFocus(Number(b.dataset.fmin));
        });
        document.getElementById("btn-focus-custom").onclick = () => {
          const cycle = [10, 20, 35, 60, 90, 120];
          const cur = clampFocusMin(S.focusCustomMin || 35);
          const nxt = cycle[(cycle.indexOf(cur) + 1) % cycle.length];
          S.focusCustomMin = nxt;
          startMobileFocus(nxt);
        };
        const pBtn = document.getElementById("btn-focus-pause");
        if (pBtn) pBtn.onclick = togglePauseMobileFocus;
        const sBtn = document.getElementById("btn-focus-stop");
        if (sBtn) sBtn.onclick = stopMobileFocusEarly;
        const mtAdd = document.getElementById("btn-mtodo-add");
        const mqdGhost = document.getElementById("btn-mqd-ghost");
        if (mqdGhost) mqdGhost.onclick = () => setMobileQuietDesk({ ghostPassthrough: !ensureMobileQuietDesk().ghostPassthrough });
        const mqdMicro = document.getElementById("btn-mqd-micro");
        if (mqdMicro) mqdMicro.onclick = () => triggerMobileMicroAction();
        const mqdReset = document.getElementById("btn-mqd-reset");
        if (mqdReset) mqdReset.onclick = () => resetMobileQuietDesk();
        box.querySelectorAll("[data-mqd-dock]").forEach((b) => { b.onclick = () => setMobileQuietDesk({ dockMode: b.dataset.mqdDock }); });
        box.querySelectorAll("[data-mqd-tier]").forEach((b) => { b.onclick = () => setMobileQuietDesk({ intensityTier: b.dataset.mqdTier }); });
        if (mtAdd) mtAdd.onclick = () => { const inp = document.getElementById("mtodo-input"); if (inp) addMobileTodo(inp.value); };
        const mtGen = document.getElementById("btn-mtodo-gen-card");
        if (mtGen) mtGen.onclick = () => generateMobileDailyCard(Date.now());
        const mtCarry = document.getElementById("btn-mtodo-carry");
        if (mtCarry) mtCarry.onclick = () => carryoverMobileTodos(Date.now());
        box.querySelectorAll("[data-mtodo-preset]").forEach((b) => { b.onclick = () => addMobileTodo(b.dataset.mtodoPreset); });
        box.querySelectorAll("[data-mtodo-toggle]").forEach((b) => { b.onclick = () => toggleMobileTodo(b.dataset.mtodoToggle); });
        box.querySelectorAll("[data-mtodo-focus]").forEach((b) => { b.onclick = () => startMobileFocusForTodo(b.dataset.mtodoFocus, 25); });
        box.querySelectorAll("[data-mtodo-del]").forEach((b) => { b.onclick = () => removeMobileTodo(b.dataset.mtodoDel); });
        const cExp = document.getElementById("btn-care-expand");
        if (cExp) cExp.onclick = () => { h5CareOpen = !h5CareOpen; renderTab(); };
        const mcDone = document.getElementById("btn-mcare-done");
        if (mcDone) mcDone.onclick = () => completeMobileCare();
        const mcSnz = document.getElementById("btn-mcare-snooze");
        if (mcSnz) mcSnz.onclick = () => snoozeMobileCare(15);
        const mcDnd = document.getElementById("btn-mcare-dnd");
        if (mcDnd) mcDnd.onclick = () => enableMobileCareDnd();
        box.querySelectorAll("[data-ctoggle]").forEach((b) => {
          b.onclick = () => {
            const t = b.dataset.ctoggle;
            const cur = ensureCareState(Date.now()).preferences[t].enabled;
            setMobileCarePref(t, { enabled: !cur });
          };
        });
        box.querySelectorAll("[data-cint]").forEach((b) => {
          b.onclick = () => {
            const parts = String(b.dataset.cint || "").split(":");
            setMobileCarePref(parts[0], { intervalMin: Number(parts[1]) });
          };
        });
        document.getElementById("link-all-games").onclick = () => switchTab("games");
        box.querySelectorAll("[data-gid]").forEach((el) => {
          el.onclick = () => {
            const g = registryGames.find((x) => x.gameId === el.dataset.gid);
            if (g) window.openMobileGame(g.gameId, g.entryUrl, g.title);
          };
        });
        box.querySelectorAll("[data-hat]").forEach((b) => {
          b.onclick = () => {
            const h = HATS.find((x) => x.id === b.dataset.hat);
            if (!h) return;
            if (!S.shopOwned.includes(h.id)) {
              if (S.coins < h.cost) { bubbleMsg = "🪙 还差 " + (h.cost - S.coins) + " 萌爪币解锁" + h.name; renderTab(); return; }
              S.coins -= h.cost; S.shopOwned.push(h.id);
            }
            S.equippedHat = h.id; bubbleMsg = "✨ 已换上【" + h.name + "】！";
            chime(); persist(); renderTab();
          };
        });
        return;
      }

      if (activeTab === "world") {
        const curSeed = FLOWERS[selectedSeedIdx % FLOWERS.length];
        const stageTxt = ["空花畦(点此播种)", "🌱嫩芽(点此浇水)", "🌷含苞(点此催花)", "💐盛开(点此收获)"];
        evaluateMobileGh(Date.now());
        const gh = ensureMobileGhState();
        const ghRep = gh.pendingReport;
        box.innerHTML = `
          ${ghRep ? `
          <div class="card" id="mobile-gh-harvest-card" style="border-color:rgba(246,223,169,0.72);background:linear-gradient(155deg,rgba(19,36,40,0.96),rgba(14,22,34,0.98));">
            <strong style="font-size:13.5px;color:#a7f3d0;">🌱 花园小帮手归来小报（离开 ${ghRep.durTxt} · 0枯萎）</strong>
            <div style="font-size:12px;color:#f8fafc;line-height:1.45;margin-top:5px;">${ghRep.line}</div>
            <div style="display:flex;flex-wrap:wrap;gap:5px;margin-top:7px;font-size:11px;color:#fde68a;">
              ${FLOWERS.filter((fl) => ghRep.flowers[fl.id] > 0).map((fl) => `<span class="chip">🌸${fl.name.slice(-3)} ×${ghRep.flowers[fl.id]}</span>`).join("")}
              <span class="chip">+${ghRep.coinsGain}🪙 +${ghRep.loveGain}💗</span>
            </div>
            <button class="m-btn primary" id="btn-mgh-claim" style="width:100%;margin-top:8px;">🧺 一键收入花篮与手账 (+${ghRep.totalFlowers}花 +${ghRep.coinsGain}🪙)</button>
          </div>` : ""}
          <div class="card" id="mobile-gh-assign-card" style="border-color:rgba(134,239,172,0.48);">
            <div style="display:flex;justify-content:space-between;align-items:center;">
              <strong style="font-size:13.5px;color:#a7f3d0;">🌱 离线花园小帮手（${gh.enabled ? CHARS[gh.helperId].name + "看护中" : "一键指派"}）</strong>
              ${gh.enabled ? `<button class="m-btn" id="btn-mgh-pause" style="padding:3px 9px;font-size:11px;">暂停</button>` : `<span class="chip">24h封顶·0枯萎</span>`}
            </div>
            <div style="font-size:11.5px;color:#cbd5e1;margin-top:4px;">${M_GH_SPEC[gh.helperId]} · 累计已收 <b style="color:#6ee7b7;">${gh.totalFlowersHarvested}</b> 朵鲜花</div>
            <div class="grid-3" style="margin-top:8px;">
              ${Object.values(CHARS).map((c) => `<button class="m-btn ${gh.enabled && gh.helperId === c.id ? "active" : ""}" data-ghchar="${c.id}" style="font-size:12px;">${c.emo}${c.name}</button>`).join("")}
            </div>
          </div>
          <div class="card">
            <strong style="font-size:14px;color:#fde68a;">🏠 温馨小窝（窗台瓷瓶插花 · 生态玻璃鱼缸）</strong>
            <div class="grid-2" style="margin-top:8px;">
              <button class="m-btn" id="btn-nest-vase">🌸 窗台插花 (${S.vases.filter(Boolean).length}/4瓶)</button>
              <button class="m-btn" id="btn-nest-fish">🐠 投喂鱼缸 (${S.aquarium.length}尾游鱼)</button>
            </div>
          </div>
          <div class="card">
            <div style="display:flex;justify-content:space-between;align-items:center;">
              <strong style="font-size:14px;color:#bbf7d0;">🏡 后花园水彩花圃</strong>
              <button class="m-btn" id="btn-seed-switch" style="padding:4px 9px;font-size:11.5px;">花种: ${curSeed.name}</button>
            </div>
            <div class="grid-2" style="margin-top:8px;">
              ${S.plots.map((p, idx) => {
                const fl = FLOWERS.find((x) => x.id === p.fid);
                return `<button class="m-btn ${p.st >= 3 ? "primary" : ""}" data-plot="${idx}">${fl ? fl.name : "花畦#" + (idx + 1)}<br/><span style="font-size:11px;font-weight:600;">${stageTxt[p.st || 0]}</span></button>`;
              }).join("")}
            </div>
          </div>
          <div class="card">
            <strong style="font-size:14px;color:#7dd3fc;">🎣 木栈桥荷塘垂钓（已收录 ${Object.keys(S.codex.fish).length}/8 鱼种）</strong>
            <button class="m-btn primary" id="btn-pond-cast" style="width:100%;margin-top:8px;">🐟 抛竿提鱼 (+萌爪币 &amp; +口粮)</button>
          </div>
        `;
        document.getElementById("btn-nest-vase").onclick = () => {
          unlockSticker("stk_cozy_nest_decorator");
          const owned = Object.keys(S.codex.flowers);
          S.vases[0] = owned[0] || "daisy";
          addLove(5); chime(); persist(); renderTab();
        };
        box.querySelectorAll("[data-ghchar]").forEach((b) => {
          b.onclick = () => assignMobileGh(b.dataset.ghchar, Date.now());
        });
        const mghPause = document.getElementById("btn-mgh-pause");
        if (mghPause) mghPause.onclick = () => pauseMobileGh();
        const mghClaim = document.getElementById("btn-mgh-claim");
        if (mghClaim) mghClaim.onclick = () => claimMobileGh(null, Date.now());
        document.getElementById("btn-nest-fish").onclick = () => {
          unlockSticker("stk_cozy_nest_decorator");
          addLove(6); chime(); persist(); renderTab();
        };
        document.getElementById("btn-seed-switch").onclick = () => {
          selectedSeedIdx = (selectedSeedIdx + 1) % FLOWERS.length;
          renderTab();
        };
        box.querySelectorAll("[data-plot]").forEach((b) => {
          b.onclick = () => {
            const i = Number(b.dataset.plot);
            const p = S.plots[i];
            if (!p.fid) { p.fid = curSeed.id; p.st = 1; if (S.coins >= curSeed.cost) S.coins -= curSeed.cost; }
            else if (p.st < 3) { p.st += 1; }
            else {
              const fl = FLOWERS.find((x) => x.id === p.fid) || curSeed;
              S.coins += fl.reward; S.codex.flowers[fl.id] = todayStr();
              unlockSticker("stk_garden_first_bloom");
              p.fid = null; p.st = 0;
            }
            chime(); persist(); renderTab();
          };
        });
        document.getElementById("btn-pond-cast").onclick = () => {
          const sp = FISH_LIST[Math.floor(Math.random() * FISH_LIST.length)];
          S.coins += sp.coins; S.fish += 1; S.codex.fish[sp.id] = todayStr();
          if (!S.aquarium.includes(sp.id)) S.aquarium.push(sp.id);
          unlockSticker("stk_pond_first_catch");
          chime(523, 1046, 0.14); persist(); renderTab();
        };
        return;
      }

      if (activeTab === "games") {
        box.innerHTML = `
          <div class="card">
            <strong style="font-size:14px;color:#fde68a;">🃏 全部 ${registryGames.length} 款单机棋牌与治愈微游戏（触屏直玩）</strong>
            <div style="font-size:11.5px;color:#94a3b8;margin-top:3px;">手机横竖屏自适应 · 零内购 · 赢牌自动解锁手账贴纸</div>
          </div>
          <div class="card" style="border-color:rgba(125,211,252,0.62);background:linear-gradient(155deg,rgba(18,46,64,0.94),rgba(22,28,48,0.98));">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;">
              <strong style="font-size:13.5px;color:#bae6fd;">📡 局域网同桌 · 同 Wi-Fi 双人五子棋</strong>
              <a href="${getLanRoomHref()}" style="color:#7dd3fc;font-size:11.5px;font-weight:800;text-decoration:none;white-space:nowrap;">进入 →</a>
            </div>
            <div style="font-size:11px;color:#cbd5e1;line-height:1.5;margin-top:4px;">电脑运行顶层「局域网同桌房间启动器」开房后，手机同 Wi-Fi 输入 6 位房码即可双人对弈（首期仅竹庭五子棋公开棋盘）。</div>
          </div>
          ${registryGames.map((g) => {
            const hi = S.minigameRecords[g.gameId]?.highScore || 0;
            const got = Boolean(S.codex.stickers[g.stickerId] || S.unlockedStickers.includes(g.stickerId));
            return `
              <div class="game-item ${g.gameId === "paw_northeast_hongshi" ? "hongshi" : ""}" data-gid="${g.gameId}">
                <img src="${g.coverIcon}" alt="" />
                <div style="flex:1;min-width:0;">
                  <div style="display:flex;justify-content:space-between;align-items:center;gap:4px;">
                    <strong style="font-size:13.5px;color:#fff8f6;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${g.title}</strong>
                    <span class="chip">${got ? "🏷️已获" : "🏷️贴纸"}</span>
                  </div>
                  <div style="font-size:11px;color:#cbd5e1;margin-top:3px;line-height:1.35;">${g.subtitle}</div>
                  <div style="font-size:11px;color:#7dd3fc;margin-top:3px;">最高记录: ${hi} · 点击全屏开玩 →</div>
                </div>
              </div>
            `;
          }).join("")}
        `;
        box.querySelectorAll("[data-gid]").forEach((el) => {
          el.onclick = () => {
            const g = registryGames.find((x) => x.gameId === el.dataset.gid);
            if (g) window.openMobileGame(g.gameId, g.entryUrl, g.title);
          };
        });
        return;
      }

      if (activeTab === "quiz") {
        const q = triviaBank[quizIdx % triviaBank.length];
        box.innerHTML = `
          <div class="card">
            <div style="display:flex;justify-content:space-between;font-size:12px;color:#7dd3fc;font-weight:700;">
              <span>${q.tag || "🐾 科学冷知识"} · 题库 ${triviaBank.length} 题</span>
              <span>连对 ×${S.quizCombo || 0}</span>
            </div>
            <div style="font-size:15px;font-weight:800;line-height:1.48;margin:10px 0 12px;">Q: ${q.q}</div>
            ${q.opts.map((opt, idx) => {
              let cls = "quiz-opt";
              if (quizAnswered) {
                if (idx === q.ans) cls += " ok";
                else if (idx === quizPicked) cls += " bad";
              }
              return `<button class="${cls}" data-qopt="${idx}">${["A", "B", "C"][idx]}. ${opt}</button>`;
            }).join("")}
            ${quizAnswered ? `<div style="padding:10px;border-radius:11px;background:rgba(56,189,248,0.14);font-size:12.5px;line-height:1.45;color:#e0f2fe;margin-top:6px;">💡 ${q.fun}</div>` : ""}
            <button class="m-btn primary" id="btn-next-q" style="width:100%;margin-top:10px;">下一题 →</button>
          </div>
        `;
        box.querySelectorAll("[data-qopt]").forEach((b) => {
          b.onclick = () => {
            if (quizAnswered) return;
            quizPicked = Number(b.dataset.qopt);
            quizAnswered = true;
            const ok = quizPicked === q.ans;
            S.coins += ok ? 12 : 4;
            S.quizCombo = ok ? (S.quizCombo + 1) : 0;
            unlockSticker("stk_trivia_scholar");
            chime(ok ? 587 : 392, ok ? 1046 : 330, 0.12);
            persist(); renderTab();
          };
        });
        document.getElementById("btn-next-q").onclick = () => {
          quizIdx = (quizIdx + 1) % triviaBank.length;
          quizAnswered = false; quizPicked = -1;
          renderTab();
        };
        return;
      }

      // activeTab === "codex"
      const allStickers = [
        ...registryGames.map((g) => ({ stickerId: g.stickerId, title: g.stickerName || g.title, source: g.title })),
        ...BASE_STICKERS
      ];
      const stGot = allStickers.filter((s) => S.codex.stickers[s.stickerId] || S.unlockedStickers.includes(s.stickerId)).length;
      const fStats = getFocusStats(Date.now());
      const cStats = ensureCareState(Date.now());
      const tdState = ensureMobileTodoState(Date.now());
      const todayCard = buildMobileDailyCard(tdState.day, tdState.items, S.charId);
      const archList = [todayCard].concat((tdState.archive || []).filter((c) => c && c.date !== todayCard.date)).slice(0, 7);
      const mVis = ensureMobileVisitors();
      const mVisGot = Object.keys(mVis.unlocked).length;
      const mMem = ensureMobileMemoryBook(Date.now());
      const curEpNow = mEpochDay(Date.now());
      box.innerHTML = `
        <div class="card">
          <strong style="font-size:14px;color:#fde68a;">📖 治愈收集手账（老友记忆 ${mMem.entries.length} · 访客 ${mVisGot}/6 · 贴纸 ${stGot}/${allStickers.length}）</strong>
        </div>
        <div class="card" id="mobile-patchwork-card" style="border-color:rgba(253,230,138,0.62);">
          ${(() => {
            const mpw = ensureMobilePatchwork();
            const curTp = M_PW_TEMPLATES.find((t) => t.id === mpw.tplId) || M_PW_TEMPLATES[0];
            const unCnt = Object.keys(mpw.unlocked).length;
            const co = M_PW_CO_ACTIONS.find((a) => a.id === mpw.coActionId) || M_PW_CO_ACTIONS[0];
            const gridCells = Array.from({ length: 8 }, (_, idx) => {
              const hit = mpw.cells.find((c) => c.idx === idx);
              const sw = hit ? M_PW_SWATCHES.find((s) => s.id === hit.swatchId) : null;
              return `<button type="button" class="m-btn" data-mpw-cell="${idx}" style="height:40px;padding:2px;justify-content:center;background:${sw ? sw.bgHex : "rgba(15,23,42,0.8)"};border:1.5px dashed ${mPwSelectedIdx === idx ? "#fbbf24" : (sw ? sw.accentHex : "rgba(148,163,184,0.35)")};color:#1e293b;font-size:12px;">
                ${sw ? `<span style="display:inline-block;transform:rotate(${hit.rot}deg);">${sw.motifGlyph.slice(0, 2)}</span>` : "+"}
              </button>`;
            }).join("");
            return `
              <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;">
                <strong style="font-size:13.5px;color:#fef3c7;">🧵 四季拼布工坊（${unCnt}/96布片 · 12底稿）</strong>
                <span class="chip">${mpw.hungWorkId ? "🏠已挂小窝" : "共创中"}</span>
              </div>
              <div style="font-size:11px;color:#cbd5e1;margin-top:3px;">底稿：${curTp.seasonLabel}·${curTp.name} ｜ 共创：${co.title}</div>
              <div style="display:grid;grid-template-columns:repeat(4,1fr);gap:5px;margin-top:7px;">${gridCells}</div>
              <div style="display:flex;flex-wrap:wrap;gap:5px;margin-top:7px;">
                <button type="button" class="m-btn" id="btn-mpw-tpl" style="padding:3px 7px;font-size:10.5px;">换底稿</button>
                <button type="button" class="m-btn" id="btn-mpw-rot" style="padding:3px 7px;font-size:10.5px;">↻旋转90°</button>
                <button type="button" class="m-btn" id="btn-mpw-co" style="padding:3px 7px;font-size:10.5px;">🐾萌娘共创</button>
                <button type="button" class="m-btn" id="btn-mpw-undo" style="padding:3px 7px;font-size:10.5px;">↶撤销(${mpw.undoStack.length})</button>
                <button type="button" class="m-btn active" id="btn-mpw-save" style="padding:3px 8px;font-size:10.5px;">💾保存挂小窝(${mpw.savedWorks.length})</button>
              </div>
            `;
          })()}
        </div>
        <div class="card" id="mobile-memory-book-card" style="border-color:rgba(251,207,232,0.58);">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;">
            <strong style="font-size:13.5px;color:#fce7f3;">💌 老友记忆簿（${mMem.entries.length}条 · 180日本地记忆 · 0读待办）</strong>
            <button class="m-btn" id="btn-mmem-clear" style="padding:2px 8px;font-size:10.5px;">清空</button>
          </div>
          ${mMem.todayWhisper ? `<div style="margin-top:6px;padding:7px 8px;border-radius:10px;background:rgba(36,28,54,0.92);border:1px solid rgba(251,207,232,0.45);font-size:11.5px;color:#fdf2f8;line-height:1.4;">${mMem.todayWhisper.text}</div>` : `<div style="font-size:10.5px;color:#cbd5e1;margin-top:4px;">🔒 每日主动摸头最多轻声回味 1 次 · 14日不重复 · 专注期 0 打扰</div>`}
          <div style="display:flex;flex-direction:column;gap:6px;margin-top:7px;">
            ${mMem.entries.slice(0, 6).map((e) => {
              const rl = M_MEM_RELS[resolveMobileMemRel(e, curEpNow)] || "昨日回响";
              return `<div style="padding:7px 8px;border-radius:10px;background:rgba(15,23,42,0.86);border:1px solid ${e.starred ? "rgba(251,191,36,0.58)" : "rgba(148,163,184,0.22)"};">
                <div style="display:flex;justify-content:space-between;font-size:11.5px;">
                  <strong style="color:${e.starred ? "#fef3c7" : "#e2e8f0"};">${M_MEM_CATS[e.cat]} · ${rl}</strong>
                  <span style="color:#cbd5e1;font-size:10.5px;">${e.date}</span>
                </div>
                <div style="font-size:11.5px;color:#f8fafc;margin-top:3px;">${e.detail}</div>
                <div style="display:flex;justify-content:flex-end;gap:5px;margin-top:4px;">
                  <button class="m-btn ${e.starred ? "active" : ""}" data-mmem-star="${e.id}" style="padding:2px 7px;font-size:10px;">${e.starred ? "⭐珍藏" : "☆星标"}</button>
                  <button class="m-btn" data-mmem-forget="${e.id}" style="padding:2px 7px;font-size:10px;">遗忘</button>
                </div>
              </div>`;
            }).join("")}
          </div>
        </div>
        <div class="card" id="mobile-visitors-card" style="border-color:rgba(246,223,169,0.62);">
          <div style="display:flex;justify-content:space-between;align-items:center;">
            <strong style="font-size:13.5px;color:#fef3c7;">🐾 隐藏水彩小访客图鉴（${mVisGot}/6 · 静音视觉氛围可触发）</strong>
            <span class="chip">${mVis.timeMood === "morning" ? "🌅晨间" : (mVis.timeMood === "afternoon" ? "☀️午后" : (mVis.timeMood === "dusk" ? "🌇黄昏" : "🌙星夜"))}</span>
          </div>
          <div style="display:flex;flex-wrap:wrap;gap:5px;margin-top:7px;">
            <button class="m-btn ${mVis.rain >= 20 ? "active" : ""}" data-mvis-tr="rain" style="padding:3px 7px;font-size:11px;">🌧️细雨</button>
            <button class="m-btn ${mVis.waves >= 20 ? "active" : ""}" data-mvis-tr="waves" style="padding:3px 7px;font-size:11px;">🌊海浪</button>
            <button class="m-btn ${mVis.fire >= 20 ? "active" : ""}" data-mvis-tr="fire" style="padding:3px 7px;font-size:11px;">🔥暖炉</button>
            ${["morning", "afternoon", "dusk", "night"].map((m) => `<button class="m-btn ${mVis.timeMood === m ? "active" : ""}" data-mvis-mood="${m}" style="padding:3px 7px;font-size:11px;">${{ morning: "🌅晨", afternoon: "☀️午", dusk: "🌇暮", night: "🌙夜" }[m]}</button>`).join("")}
          </div>
          <div style="display:flex;flex-direction:column;gap:7px;margin-top:8px;">
            ${M_VISITORS.map((vf) => {
              const got = mVis.unlocked[vf.id];
              return `<div style="display:flex;gap:9px;align-items:center;padding:7px 8px;border-radius:11px;background:rgba(15,23,42,0.84);border:1px solid ${got ? "rgba(246,223,169,0.55)" : "rgba(148,163,184,0.22)"};">
                <img src="${vf.sprite}" loading="lazy" alt="" style="width:46px;height:46px;object-fit:contain;flex-shrink:0;${got ? "" : "filter:brightness(0.06) contrast(1.15);opacity:0.78;"}" />
                <div style="flex:1;min-width:0;">
                  <div style="display:flex;justify-content:space-between;align-items:center;">
                    <strong style="font-size:12.5px;color:${got ? "#fef3c7" : "#cbd5e1"};">${got ? vf.name : "❓ 神秘访客 · " + vf.title}</strong>
                    <span class="chip">${got || "待寻访"}</span>
                  </div>
                  <div style="font-size:11px;color:${got ? "#e2e8f0" : "#bae6fd"};margin-top:2px;line-height:1.35;">${got ? vf.bio : "📜 线索：" + vf.clue}</div>
                  ${got ? `<div style="display:flex;justify-content:space-between;align-items:center;margin-top:3px;"><span style="font-size:10.5px;color:#a7f3d0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${mVis.lastLines[vf.id] || vf.lines[0]}</span><button class="m-btn" data-mvis-tap="${vf.id}" style="padding:2px 7px;font-size:10.5px;flex-shrink:0;">👋轻点</button></div>` : ""}
                </div>
              </div>`;
            }).join("")}
          </div>
        </div>
        <div class="card" style="border-color:rgba(246,223,169,0.56);">
          <div style="display:flex;justify-content:space-between;align-items:center;">
            <strong style="font-size:13.5px;color:#fef3c7;">💌 喵爪治愈日结卡（近 ${archList.length} 日归档）</strong>
            <span class="chip">✦ ${todayCard.stampTitle}</span>
          </div>
          <div style="font-size:11.5px;color:#e2e8f0;margin-top:5px;">
            今日三件事 <b>${todayCard.todosDone}/${todayCard.todosTotal}</b> · 专注 <b>${todayCard.focusMinutes}m</b> · 轻关怀 <b>${todayCard.careCounts.water + todayCard.careCounts.eyes + todayCard.careCounts.stretch}次</b> · 花园 <b>${todayCard.gardenFlowers}花</b> · 棋牌 <b>${todayCard.gamesPlayed}局</b>
          </div>
          <div style="font-size:11.5px;color:#fde68a;margin-top:5px;">${todayCard.quote}</div>
        </div>
        <div class="card" style="border-color:rgba(134,222,193,0.45);">
          <div style="display:flex;justify-content:space-between;align-items:center;">
            <strong style="font-size:13.5px;color:#a7f3d0;">⏱ 今日专注记录 · ${fStats.badge}</strong>
            <span class="chip">本周 ${fStats.weekMinutes}/${fStats.nextTarget}m</span>
          </div>
          <div style="font-size:12px;color:#e2e8f0;margin-top:6px;">
            今日完成 <b style="color:#6ee7b7;">${fStats.todaySessions}</b> 次 · 累计 <b style="color:#fde68a;">${fStats.todayMinutes}</b> 分钟（总计 ${fStats.totalSessions} 次 / ${fStats.totalMinutes} 分钟）
          </div>
        </div>
        <div class="card" style="border-color:rgba(125,211,252,0.45);">
          <div style="display:flex;justify-content:space-between;align-items:center;">
            <strong style="font-size:13.5px;color:#bae6fd;">💧 今日喝水·护眼·舒展轻记录</strong>
            <span class="chip">${M_CARE_TYPES.some((t) => cStats.preferences[t].enabled) ? "温和守护中" : "默认未开启"}</span>
          </div>
          <div style="font-size:12px;color:#e2e8f0;margin-top:6px;">
            💧喝水 <b style="color:#7dd3fc;">${cStats.todayCounts.water}</b> 次 · 🌿护眼 <b style="color:#6ee7b7;">${cStats.todayCounts.eyes}</b> 次 · 🧘舒展 <b style="color:#fde68a;">${cStats.todayCounts.stretch}</b> 次（零焦虑·0扣分）
          </div>
        </div>
        <div class="card" style="border-color:rgba(134,239,172,0.45);">
          <div style="display:flex;justify-content:space-between;align-items:center;">
            <strong style="font-size:13.5px;color:#a7f3d0;">🌱 离线花园小帮手收获记录</strong>
            <span class="chip">${ensureMobileGhState().enabled ? CHARS[ensureMobileGhState().helperId].name + "看护中" : "未指派"}</span>
          </div>
          <div style="font-size:12px;color:#e2e8f0;margin-top:6px;">
            累计收获 <b style="color:#6ee7b7;">${ensureMobileGhState().totalFlowersHarvested}</b> 朵水彩鲜花 · <b style="color:#fde68a;">+${ensureMobileGhState().totalCoinsHarvested}</b> 萌爪币（24h封顶·永不枯萎）
          </div>
        </div>
        ${allStickers.map((s) => {
          const got = S.codex.stickers[s.stickerId] || (S.unlockedStickers.includes(s.stickerId) ? "已收录" : "");
          return `
            <div class="card" style="display:flex;justify-content:space-between;align-items:center;padding:10px 12px;">
              <div>
                <div style="font-size:13px;font-weight:800;color:${got ? "#fde68a" : "#94a3b8"};">${got ? "🏷️ " + s.title : "❓ 待解锁纪念贴纸"}</div>
                <div style="font-size:11px;color:#cbd5e1;margin-top:2px;">来源：${s.source}</div>
              </div>
              <span class="chip">${got || "待收集"}</span>
            </div>
          `;
        }).join("")}
      `;
      box.querySelectorAll("[data-mvis-tr]").forEach((b) => {
        b.onclick = () => {
          const k = b.dataset.mvisTr;
          const v = ensureMobileVisitors();
          const patch = {};
          patch[k] = v[k] >= 20 ? 0 : 40;
          evaluateMobileVisitors(patch, Date.now());
        };
      });
      box.querySelectorAll("[data-mvis-mood]").forEach((b) => {
        b.onclick = () => evaluateMobileVisitors({ timeMood: b.dataset.mvisMood }, Date.now());
      });
      box.querySelectorAll("[data-mvis-tap]").forEach((b) => {
        b.onclick = () => tapMobileVisitor(b.dataset.mvisTap);
      });
      box.querySelectorAll("[data-mpw-cell]").forEach((b) => {
        b.onclick = () => {
          const idx = Number(b.dataset.mpwCell || 0);
          mPwSelectedIdx = idx;
          const pw = ensureMobilePatchwork();
          const hit = pw.cells.find((c) => c.idx === idx);
          pw.undoStack.push(JSON.parse(JSON.stringify(pw.cells)));
          if (hit) {
            hit.rot = (hit.rot + 90) % 360;
          } else {
            const sw = M_PW_SWATCHES.find((s) => s.id === pw.activeSwatchId) || M_PW_SWATCHES[0];
            pw.cells.push({ idx, swatchId: sw.id, rot: 0, day: todayStr(), sourceTitle: sw.sourceTitle });
          }
          persist(); renderTab();
        };
      });
      const mpwTpl = document.getElementById("btn-mpw-tpl");
      if (mpwTpl) mpwTpl.onclick = () => {
        const pw = ensureMobilePatchwork();
        const i = M_PW_TEMPLATES.findIndex((t) => t.id === pw.tplId);
        pw.tplId = M_PW_TEMPLATES[(i + 1) % M_PW_TEMPLATES.length].id;
        persist(); renderTab();
      };
      const mpwRot = document.getElementById("btn-mpw-rot");
      if (mpwRot) mpwRot.onclick = () => window.__PAW_MOBILE_PATCHWORK_API.rotateCell(mPwSelectedIdx);
      const mpwCo = document.getElementById("btn-mpw-co");
      if (mpwCo) mpwCo.onclick = () => {
        const pw = ensureMobilePatchwork();
        const i = M_PW_CO_ACTIONS.findIndex((a) => a.id === pw.coActionId);
        pw.coActionId = M_PW_CO_ACTIONS[(i + 1) % M_PW_CO_ACTIONS.length].id;
        persist(); renderTab();
      };
      const mpwUndo = document.getElementById("btn-mpw-undo");
      if (mpwUndo) mpwUndo.onclick = () => {
        const pw = ensureMobilePatchwork();
        if (pw.undoStack.length) { pw.cells = pw.undoStack.pop(); persist(); renderTab(); }
      };
      const mpwSave = document.getElementById("btn-mpw-save");
      if (mpwSave) mpwSave.onclick = () => window.__PAW_MOBILE_PATCHWORK_API.saveAndHang();
      const mmClr = document.getElementById("btn-mmem-clear");
      if (mmClr) mmClr.onclick = () => clearAllMobileMemories();
      box.querySelectorAll("[data-mmem-star]").forEach((b) => { b.onclick = () => toggleStarMobileMemory(b.dataset.mmemStar); });
      box.querySelectorAll("[data-mmem-forget]").forEach((b) => { b.onclick = () => forgetMobileMemory(b.dataset.mmemForget); });
    }

    function switchTab(tab) {
      activeTab = tab;
      document.querySelectorAll(".dock-btn").forEach((b) => b.classList.toggle("on", b.dataset.tab === tab));
      renderTab();
    }
    document.querySelectorAll(".dock-btn").forEach((b) => {
      b.addEventListener("click", () => switchTab(b.dataset.tab));
    });
    document.getElementById("btn-mute").addEventListener("click", () => {
      S.muted = !S.muted; persist();
    });

    window.__PAW_MOBILE_H5_STATUS__ = () => {
      const feat = getFeaturedRegionalTop3();
      return {
        gamesLoaded: registryGames.length,
        featuredTop3Ids: feat.map((g) => g.gameId),
        orderedGameIds: registryGames.map((g) => g.gameId),
        nonRegionalInTop3: feat.filter((g) => !REGIONAL_TOP3_IDS.includes(g.gameId) && g.category !== "mahjong").length,
        triviaLoaded: triviaBank.length,
        stickerTotal: registryGames.length + BASE_STICKERS.length,
        focusStatus: getFocusSnap(Date.now()),
        focusStats: getFocusStats(Date.now()),
        careState: ensureCareState(Date.now()),
        gardenHelper: ensureMobileGhState(),
        activeTab,
        scrollW: document.documentElement.scrollWidth,
        innerW: window.innerWidth
      };
    };
    window.__PAW_MOBILE_FOCUS_API__ = {
      start: startMobileFocus,
      togglePause: togglePauseMobileFocus,
      stopEarly: stopMobileFocusEarly,
      settle: settleMobileFocus,
      getSnap: getFocusSnap,
      getStats: getFocusStats
    };
    window.__PAW_MOBILE_CARE_API__ = {
      setPref: setMobileCarePref,
      reconcile: reconcileMobileCare,
      complete: completeMobileCare,
      snooze: snoozeMobileCare,
      enableDnd: enableMobileCareDnd,
      getState: () => ensureCareState(Date.now()),
      setExpanded: (flag) => { h5CareOpen = Boolean(flag); renderTab(); }
    };
    window.__PAW_MOBILE_GH_API__ = {
      assign: assignMobileGh,
      pause: pauseMobileGh,
      evaluate: (ts) => { const r = evaluateMobileGh(ts); renderTab(); return r; },
      claim: claimMobileGh,
      computeYield: computeMobileGhYield,
      getState: ensureMobileGhState,
      switchTab
    };
    window.__PAW_MOBILE_TODO_API__ = {
      add: addMobileTodo,
      toggle: toggleMobileTodo,
      remove: removeMobileTodo,
      carryover: carryoverMobileTodos,
      startFocus: startMobileFocusForTodo,
      generateCard: generateMobileDailyCard,
      getState: ensureMobileTodoState,
      switchTab
    };
    window.__PAW_MOBILE_VISITORS_API__ = {
      evaluate: evaluateMobileVisitors,
      tap: tapMobileVisitor,
      getState: ensureMobileVisitors,
      catalog: M_VISITORS,
      switchTab
    };
    window.__PAW_MOBILE_QUIET_DESK_API__ = {
      setPref: setMobileQuietDesk,
      triggerMicro: triggerMobileMicroAction,
      reset: resetMobileQuietDesk,
      getState: ensureMobileQuietDesk,
      microCatalog: M_MICRO_ACTIONS_12,
      switchTab
    };
    window.__PAW_MOBILE_MEMORY_API__ = {
      record: recordMobileMemory,
      triggerWhisper: triggerMobileMemoryWhisper,
      toggleStar: toggleStarMobileMemory,
      forget: forgetMobileMemory,
      clearAll: clearAllMobileMemories,
      getState: ensureMobileMemoryBook,
      switchTab
    };

    if (getFocusSnap(Date.now()).due && S.focusTimer?.sessionId) {
      settleMobileFocus(S.focusTimer.sessionId, S.focusTimer.durationMin, Date.now());
    } else {
      syncMobileFocusHeartbeat();
    }
    persist();
    Promise.all([
      fetch("./minigames/registry.json", { cache: "no-store" }).then((r) => r.json()).catch(() => ({ games: [] })),
      fetch("./trivia_verified.json", { cache: "no-store" }).then((r) => r.json()).catch(() => triviaBank)
    ]).then(([reg, tv]) => {
      if (Array.isArray(reg.games)) registryGames = sortMobileRegistryGames(reg.games);
      if (Array.isArray(tv) && tv.length > 0) triviaBank = tv;
      const gLbl = document.getElementById("dock-games-lbl");
      const cLbl = document.getElementById("dock-codex-lbl");
      if (gLbl && registryGames.length > 0) gLbl.textContent = registryGames.length + "款棋牌";
      if (cLbl && registryGames.length > 0) cLbl.textContent = (registryGames.length + BASE_STICKERS.length) + "贴纸";
      renderTab();
    });
  })();
  </script>
</body>
</html>
"""


def build_mobile_h5() -> dict:
    if OUT_H5.exists():
        shutil.rmtree(OUT_H5)
    OUT_H5.mkdir(parents=True, exist_ok=True)
    registry_games = json.loads((MINIGAMES_DIR / "registry.json").read_text(encoding="utf-8")).get("games", [])
    registry_count = len(registry_games)

    # 1. index.html + manifest.webmanifest + trivia_verified.json
    (OUT_H5 / "index.html").write_text(MOBILE_INDEX_HTML, encoding="utf-8")
    (OUT_H5 / "manifest.webmanifest").write_text(
        json.dumps(
            {
                "name": "喵爪桌伴 v1.7.0·20 款掌上全家桶（含局域网同桌）",
                "short_name": "喵爪桌伴",
                "version": "1.7.0",
                "start_url": "./index.html",
                "display": "standalone",
                "background_color": "#17121e",
                "theme_color": "#e11d48",
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    shutil.copy2(PAW_ROOT / "trivia_verified.json", OUT_H5 / "trivia_verified.json")

    # 2. Copy & quantize pet/hat sprites (including /assets_clean/*_idle.png referenced by board/island minigames) + all registry minigames
    for cid in ("whale", "cat", "fox"):
        quantize_copy_png(PAW_ROOT / "assets_clean" / f"{cid}_idle.png", OUT_H5 / "assets" / "pets" / f"{cid}.png", max_dim=280)
        quantize_copy_png(PAW_ROOT / "assets_clean" / f"{cid}_idle.png", OUT_H5 / "assets_clean" / f"{cid}_idle.png", max_dim=280)
    for hid in ("hat_bow", "hat_sakura", "hat_phd", "hat_crown"):
        quantize_copy_png(PAW_ROOT / "assets_nest_garden" / "v16" / f"{hid}.png", OUT_H5 / "assets" / "hats" / f"{hid}.png", max_dim=140)
    for vid in ("rainbell_frog", "hearth_hedgehog", "foam_otter", "starlight_owl", "dew_bunny", "shiba_finch"):
        quantize_copy_png(PAW_ROOT / "visitors_clean" / f"visitor_{vid}.png", OUT_H5 / "visitors_clean" / f"visitor_{vid}.png", max_dim=180)

    mg_files = copy_minigames_runtime(OUT_H5 / "minigames")

    # 2b. v1.7.0 LAN co-op room runtime (lan_room/) + top-level launchers (.sh/.command/.bat)
    lan_stats = copy_lan_room_runtime(OUT_H5 / "lan_room")
    lan_launchers = write_lan_room_launchers(OUT_H5) if lan_stats["present"] else []

    # 3. LAN QR-code one-click launcher script + plain-Chinese guide
    launcher_sh = OUT_H5 / "手机局域网扫码即玩启动器.sh"
    launcher_sh.write_text(
        """#!/usr/bin/env bash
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
""",
        encoding="utf-8",
    )
    launcher_sh.chmod(launcher_sh.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

    (OUT_H5 / "《手机触屏H5掌上版使用说明.txt》").write_text(
        f"""========================================================================
📱《喵爪桌伴 · 手机触屏自适应 H5 掌上版》使用说明（v1.7.0 · {registry_count} 款小游戏）
========================================================================
1. 办公室/家里局域网手机秒玩（{registry_count} 款全量）：
   双击或终端运行 `bash 手机局域网扫码即玩启动器.sh`，手机连同一 Wi-Fi 打开终端显示的网址，
   即可在手机浏览器或微信聊天框内直接触屏畅玩全部 {registry_count} 款小游戏与萌娘养成！

2. 局域网同桌 · 同 Wi-Fi 双人五子棋（首期公开棋盘，默认不监听）：
   - 电脑端运行顶层启动器：`局域网同桌房间启动器.sh`（macOS 可双击 .command；Windows 双击 .bat）；
     也可直接运行 `python3 lan_room/room_server.py --root .`。需要本机已安装 Python 3（仅标准库，零外网）。
   - 按终端 banner 打印的 `http://<本机局域网IP>:<端口>/lan_room/index.html` 打开房间页（默认端口 8977；
     若 8977 被占用会自动尝试 8978–8985，请以终端打印地址为准）；手机连同一个 Wi-Fi 后输入 6 位房码加入，或复制链接入座。
   - H5 首页的「局域网同桌」卡片在默认端口下会自动指向同主机的 8977 房间页；纯静态托管场景不支持开房。
   - 首期仅 2 人（房主 / 来宾）与《萌爪竹庭·五子棋》公开棋盘；不含聊天、语音、观战、排行、积分、押注；
     房主关页/离开即结束；仅限同一可信 Wi-Fi，默认不监听、不做端口映射、不访问外网。
   - 隐藏手牌类游戏（红十 / 麻将 / 斗地主等）不参与局域网联机，请单机游玩。

3. 静态网页免服务器托管：
   本目录 (`dist_mobile_h5/`) 为 100% 纯前端静态文件，也可直接拖入任意静态托管（如 GitHub Pages /
   Cloudflare Pages / 内网 Nginx），生成永久分享链接发到微信群点开即玩。
   提示：局域网同桌需要本机运行 `lan_room/room_server.py` 开房；纯静态托管仅支持单机小游戏。
""",
        encoding="utf-8",
    )

    total_bytes = sum(f.stat().st_size for f in OUT_H5.rglob("*") if f.is_file())
    summary = {
        "out_dir": str(OUT_H5),
        "minigame_runtime_files": mg_files,
        "registry_games_count": registry_count,
        "lan_room_present": lan_stats["present"],
        "lan_room_runtime_files": lan_stats["files"],
        "lan_room_bytes": lan_stats["bytes"],
        "lan_room_launchers": lan_launchers,
        "total_bytes": total_bytes,
        "total_mb": round(total_bytes / (1024 * 1024), 3),
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return summary


if __name__ == "__main__":
    build_mobile_h5()
