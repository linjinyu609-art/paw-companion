#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_mobile_h5.py
构建《喵爪桌伴 PAW COMPANION》手机触屏自适应全套 H5 掌上版 (`dist_mobile_h5/`)：
  - 自包含打包全部 9 款游戏（含东北红十、软萌川麻、山西硬扣点）、253 道科学冷知识题库、14 张纪念贴纸图鉴、
    三萌娘水彩互动换装、温馨小窝插花养鱼、后花园 6 花种植与荷塘垂钓；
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


MOBILE_INDEX_HTML = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1, user-scalable=no, viewport-fit=cover" />
  <meta name="apple-mobile-web-app-capable" content="yes" />
  <meta name="theme-color" content="#18131f" />
  <link rel="manifest" href="./manifest.webmanifest" />
  <title>喵爪桌伴·掌上全家桶 — 东北红十·软萌双麻将·萌娘小窝花园</title>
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
    <button class="dock-btn" data-tab="games" type="button"><span>🃏</span><span>9款棋牌</span></button>
    <button class="dock-btn" data-tab="quiz" type="button"><span>🧠</span><span>253题</span></button>
    <button class="dock-btn" data-tab="codex" type="button"><span>📖</span><span>14贴纸</span></button>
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

    function todayStr() {
      return new Date().toISOString().slice(0, 10);
    }

    function loadSave() {
      const def = {
        v: 16, charId: "whale", coins: 180, fish: 5, loveLv: 1, loveExp: 20, muted: false,
        equippedHat: "hat_none", shopOwned: ["hat_none"], ambientOn: false,
        vases: ["daisy", "hydrangea", null, null], aquarium: ["crucian", "koi"],
        plots: [{ fid: "daisy", st: 2 }, { fid: "tulip", st: 1 }, { fid: null, st: 0 }, { fid: null, st: 0 }],
        unlockedStickers: [], codex: { flowers: { daisy: todayStr() }, fish: { crucian: todayStr() }, stickers: {} },
        minigameRecords: {}, settledIds: [], quizSeen: [], quizCombo: 0
      };
      try {
        const raw = localStorage.getItem(SAVE_KEY);
        if (raw) {
          const parsed = JSON.parse(raw);
          return Object.assign(def, parsed, {
            codex: Object.assign(def.codex, (parsed && parsed.codex) || {})
          });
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
        const gid = String(p.gameId || activeGameId || "minigame");
        const prev = S.minigameRecords[gid] || { plays: 0, highScore: 0 };
        S.minigameRecords[gid] = {
          plays: Number(prev.plays || 0) + 1,
          highScore: Math.max(Number(prev.highScore || 0), Math.round(Number(p.score) || 0))
        };
        persist();
      }
    });

    function renderTab() {
      const box = document.getElementById("tab-content");
      const ch = CHARS[S.charId] || CHARS.whale;
      const hat = HATS.find((h) => h.id === S.equippedHat);

      if (activeTab === "pet") {
        const featured = registryGames.slice(0, 3);
        box.innerHTML = `
          <div class="card">
            <div class="pet-box" id="pet-tap-zone">
              <div class="bubble">${bubbleMsg}</div>
              ${hat && hat.sprite ? `<img class="hat" src="${hat.sprite}" alt="" />` : ""}
              <img class="pet" src="${ch.sprite}" alt="${ch.name}" />
              <div style="font-size:11px;color:#fbcfe8;margin-top:3px;">👆 轻触${ch.name}摸头顺毛 (+好感)</div>
            </div>
            <div class="grid-3" style="margin-top:9px;">
              ${Object.values(CHARS).map((c) => `<button class="m-btn ${S.charId === c.id ? "active" : ""}" data-char="${c.id}">${c.emo} ${c.name}</button>`).join("")}
            </div>
            <div class="grid-2" style="margin-top:8px;">
              <button class="m-btn primary" id="btn-feed">🍚 投喂大白米饭</button>
              <button class="m-btn" id="btn-pomo">👓 专注伴读打卡</button>
            </div>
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
          bubbleMsg = ch.emo + " 呼噜噜～被摸头超开心！好感+4 · 萌爪币+2";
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
          unlockSticker("stk_quiet_desk_companion");
          S.coins += 8;
          bubbleMsg = "👓 专注伴读打卡成功！已点亮【静默伴读纪念章】";
          chime(523, 987, 0.14); persist(); renderTab();
        };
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
        box.innerHTML = `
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
      box.innerHTML = `
        <div class="card">
          <strong style="font-size:14px;color:#fde68a;">📖 治愈收集手账（贴纸 ${stGot}/${allStickers.length} · 花语 ${Object.keys(S.codex.flowers).length}/6 · 鱼种 ${Object.keys(S.codex.fish).length}/8）</strong>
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

    window.__PAW_MOBILE_H5_STATUS__ = () => ({
      gamesLoaded: registryGames.length,
      triviaLoaded: triviaBank.length,
      stickerTotal: registryGames.length + BASE_STICKERS.length,
      activeTab,
      scrollW: document.documentElement.scrollWidth,
      innerW: window.innerWidth
    });

    persist();
    Promise.all([
      fetch("./minigames/registry.json", { cache: "no-store" }).then((r) => r.json()).catch(() => ({ games: [] })),
      fetch("./trivia_verified.json", { cache: "no-store" }).then((r) => r.json()).catch(() => triviaBank)
    ]).then(([reg, tv]) => {
      if (Array.isArray(reg.games)) registryGames = reg.games;
      if (Array.isArray(tv) && tv.length > 0) triviaBank = tv;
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

    # 1. index.html + manifest.webmanifest + trivia_verified.json
    (OUT_H5 / "index.html").write_text(MOBILE_INDEX_HTML, encoding="utf-8")
    (OUT_H5 / "manifest.webmanifest").write_text(
        json.dumps(
            {
                "name": "喵爪桌伴·东北红十与软萌麻将掌上全家桶",
                "short_name": "喵爪桌伴",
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

    # 2. Copy & quantize pet/hat sprites (including /assets_clean/*_idle.png referenced by board/island minigames) + all 9 minigames
    for cid in ("whale", "cat", "fox"):
        quantize_copy_png(PAW_ROOT / "assets_clean" / f"{cid}_idle.png", OUT_H5 / "assets" / "pets" / f"{cid}.png", max_dim=280)
        quantize_copy_png(PAW_ROOT / "assets_clean" / f"{cid}_idle.png", OUT_H5 / "assets_clean" / f"{cid}_idle.png", max_dim=280)
    for hid in ("hat_bow", "hat_sakura", "hat_phd", "hat_crown"):
        quantize_copy_png(PAW_ROOT / "assets_nest_garden" / "v16" / f"{hid}.png", OUT_H5 / "assets" / "hats" / f"{hid}.png", max_dim=140)

    mg_files = copy_minigames_runtime(OUT_H5 / "minigames")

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
        """========================================================================
📱《喵爪桌伴 · 手机触屏自适应 H5 掌上版》使用说明
========================================================================
1. 办公室/家里局域网手机秒玩：
   双击或终端运行 `bash 手机局域网扫码即玩启动器.sh`，手机连同一 Wi-Fi 打开终端显示的网址，
   即可在手机浏览器或微信聊天框内直接触屏畅玩《东北红十》、《软萌川麻》、《山西硬扣点》与萌娘养成！
2. 静态网页免服务器托管：
   本目录 (`dist_mobile_h5/`) 为 100% 纯前端静态文件，也可直接拖入任意静态托管（如 GitHub Pages /
   Cloudflare Pages / 内网 Nginx），生成永久分享链接发到微信群点开即玩。
""",
        encoding="utf-8",
    )

    total_bytes = sum(f.stat().st_size for f in OUT_H5.rglob("*") if f.is_file())
    summary = {
        "out_dir": str(OUT_H5),
        "minigame_runtime_files": mg_files,
        "total_bytes": total_bytes,
        "total_mb": round(total_bytes / (1024 * 1024), 3),
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return summary


if __name__ == "__main__":
    build_mobile_h5()
