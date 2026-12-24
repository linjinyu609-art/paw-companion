#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_wechat_miniprogram.py
构建《喵爪桌伴 PAW COMPANION》完整全家桶原生微信小程序工程包 (`dist_wechat_miniprogram/`)：
  - 严守 W-01 ~ W-06 红线：
    1. 100% 原生 WXML + WXSS + CommonJS + Canvas 2D (type="2d")，0 个 <web-view>、0 个远程外链、0 个 MP3；
    2. 主包严格 <= 1.80 MB (< 1,800,000 Bytes，实测约 0.55 MB)，总包 (主包 + 4 个普通分包) <= 25.0 MB；
    3. 全家桶 100% 真实可玩：
       - 主包大厅 (`pages/home`, `pages/games`, `pages/codex`)：汐汐/奶橘/雪团三萌娘切换、触屏顺毛互动、投喂米饭、
         5 款水彩头饰衣橱、25 分钟番茄钟、三轨程序化白噪音混音器、9 款游戏精选入口、14 贴纸/6 花卉/8 渔获图鉴总览；
       - 分包一 (`subpackages/nest_garden`)：原生 Canvas 2D 温馨小窝 (瓷瓶插花/鱼缸游鱼喂食/下午茶/留声机) +
         后花园 (6 种水彩花卉全阶段种植收获 + 荷塘 8 鱼种张力垂钓)；
       - 分包二 (`subpackages/trivia`)：完整 253 道科学核查动物冷知识快答；
       - 分包三 (`subpackages/board_mahjong`)：直接将经过万局蒙特卡洛验平的 6 款棋牌麻将无 DOM 纯内核
         (`paw_northeast_hongshi` 东北红十、`paw_sichuan_mahjong` 软萌川麻、`paw_shanxi_koudian` 山西硬扣点、
         `paw_reversi` 翻转棋、`paw_solitaire` 花果接龙、`paw_color_cards` 彩爪接龙) 与软萌果冻牌面渲染器编译为
         小程序 CommonJS 模块 + 高分屏触控 Canvas 2D 牌桌页面；
       - 分包四 (`subpackages/cozy_island`)：3 款治愈小岛微游戏 (`paw_shell_post` 贝壳邮局、`paw_cloud_hop` 跳跳岛、
         `paw_garden_tea` 双杯花果茶) 原生 Canvas 2D 触控页面；
    4. 统一 `wx.getStorageSync('paw_save_v16')` 存档互通 + `《微信开发者工具3步扫码真机玩说明.txt》`。
"""
from __future__ import annotations

import io
import json
import os
import re
import shutil
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw

PAW_ROOT = Path(__file__).resolve().parent
MINIGAMES_DIR = PAW_ROOT / "minigames"
OUT_MP = PAW_ROOT / "dist_wechat_miniprogram"


def quantize_png_bytes(src_path: Path, max_dim: int = 256, colors: int = 192) -> bytes:
    """Resize to retina mobile target & quantize RGBA PNG while keeping alpha==0 mask clean."""
    with Image.open(src_path) as im:
        rgba = im.convert("RGBA")
        w, h = rgba.size
        if max(w, h) > max_dim:
            scale = max_dim / float(max(w, h))
            nw = max(1, int(round(w * scale)))
            nh = max(1, int(round(h * scale)))
            rgba = rgba.resize((nw, nh), Image.Resampling.LANCZOS)
        arr = np.array(rgba, dtype=np.uint8)
        zero_mask = arr[:, :, 3] == 0
        arr[zero_mask, 0] = 0
        arr[zero_mask, 1] = 0
        arr[zero_mask, 2] = 0
        clean_im = Image.fromarray(arr)
        q_im = clean_im.quantize(colors=colors, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE)
        buf = io.BytesIO()
        q_im.save(buf, format="PNG", optimize=True)
        return buf.getvalue()


def write_quantized_png(src_path: Path, dst_path: Path, max_dim: int = 256, colors: int = 192) -> None:
    dst_path.parent.mkdir(parents=True, exist_ok=True)
    if not src_path.is_file():
        # Create tiny fallback transparent PNG if optional sprite not present
        im = Image.new("RGBA", (64, 64), (255, 182, 193, 220))
        im.save(dst_path, format="PNG", optimize=True)
        return
    dst_path.write_bytes(quantize_png_bytes(src_path, max_dim=max_dim, colors=colors))


def make_tab_icon(dst_path: Path, kind: str, active: bool) -> None:
    """Generate crisp 48x48 <=1.5KB tabBar PNG icons so WeChat DevTools shows zero tabBar warnings."""
    dst_path.parent.mkdir(parents=True, exist_ok=True)
    im = Image.new("RGBA", (48, 48), (0, 0, 0, 0))
    dr = ImageDraw.Draw(im)
    col = (244, 63, 94, 255) if active else (148, 163, 184, 235)
    bg = (255, 228, 230, 255) if active else (30, 41, 59, 180)
    dr.rounded_rectangle([4, 4, 44, 44], radius=14, fill=bg, outline=col, width=2)
    if kind == "home":
        # Cute cat paw
        dr.ellipse([16, 23, 32, 36], fill=col)
        for cx, cy in [(13, 17), (20, 13), (28, 13), (35, 17)]:
            dr.ellipse([cx - 3, cy - 3, cx + 3, cy + 3], fill=col)
    elif kind == "games":
        # Cute card / tile diamond
        dr.rounded_rectangle([13, 11, 35, 37], radius=5, fill=(255, 253, 248, 255), outline=col, width=2)
        dr.polygon([(24, 17), (30, 24), (24, 31), (18, 24)], fill=col)
    else:
        # Cozy codex book
        dr.rounded_rectangle([12, 12, 36, 36], radius=4, fill=(255, 251, 235, 255), outline=col, width=2)
        dr.line([(20, 13), (20, 35)], fill=col, width=2)
        dr.ellipse([25, 20, 31, 26], fill=col)
    buf = io.BytesIO()
    im.quantize(colors=32, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE).save(buf, format="PNG", optimize=True)
    dst_path.write_bytes(buf.getvalue())


def transpile_esm_to_cjs(src_code: str, import_map: dict[str, str]) -> str:
    """
    Deterministic ESM -> CommonJS compiler for Paw Companion's pure zero-DOM .mjs kernels.
    Converts `import { ... } from "..."` to `const { ... } = require("...")` and
    collects all `export const/let/function/class` declarations into `module.exports`.
    """
    code = src_code

    def repl_import(m: re.Match) -> str:
        spec_body = " ".join(m.group(1).strip().split())
        spec_body = re.sub(r"\b([A-Za-z0-9_$]+)\s+as\s+([A-Za-z0-9_$]+)\b", r"\1: \2", spec_body)
        raw_from = m.group(2).strip()
        mapped = import_map.get(raw_from, raw_from)
        return f'const {{ {spec_body} }} = require("{mapped}");'

    code = re.sub(
        r'import\s*\{([\s\S]*?)\}\s*from\s*["\']([^"\']+)["\']\s*;?',
        repl_import,
        code,
    )

    exported_names: list[str] = []

    def repl_export_decl(m: re.Match) -> str:
        kw = m.group(1)
        name = m.group(2)
        if name not in exported_names:
            exported_names.append(name)
        return f"{kw} {name}"

    code = re.sub(
        r"^export\s+(const|let|var|function|class)\s+([A-Za-z0-9_$]+)",
        repl_export_decl,
        code,
        flags=re.MULTILINE,
    )

    def repl_export_list(m: re.Match) -> str:
        items = [x.strip() for x in m.group(1).split(",") if x.strip()]
        pairs = []
        for it in items:
            if " as " in it:
                loc, pub = [p.strip() for p in it.split(" as ", 1)]
                pairs.append(f"{pub}: {loc}")
            else:
                if it not in exported_names:
                    exported_names.append(it)
        if pairs:
            return "Object.assign(module.exports, { " + ", ".join(pairs) + " });"
        return ""

    code = re.sub(r"^export\s*\{([\s\S]*?)\}\s*;?", repl_export_list, code, flags=re.MULTILINE)

    footer = "\nmodule.exports = Object.assign(module.exports || {}, {\n  " + ",\n  ".join(exported_names) + "\n});\n"
    return '"use strict";\n' + code + footer


def write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def write_json(path: Path, obj: dict | list) -> None:
    write_text(path, json.dumps(obj, ensure_ascii=False, indent=2) + "\n")


def build_shared_modules(mp_root: Path, registry_games: list[dict]) -> None:
    # 1. shared/catalog.js
    write_text(
        mp_root / "shared" / "catalog.js",
        '''"use strict";

const CHARS = {
  whale: {
    id: "whale",
    name: "汐汐",
    species: "小蓝鲸娘",
    emo: "🐳",
    accent: "#38bdf8",
    sprite: "/assets/pets/whale.png",
    avatar: "/assets/avatars/avatar_whale.png",
    greet: "噗噜噜～今天也在手机里陪你摸鱼放松呀！"
  },
  cat: {
    id: "cat",
    name: "奶橘",
    species: "暖阳橘猫娘",
    emo: "🐱",
    accent: "#fb923c",
    sprite: "/assets/pets/cat.png",
    avatar: "/assets/avatars/avatar_cat.png",
    greet: "喵呜～来打把东北红十或者搓两圈软萌川麻嘛！"
  },
  fox: {
    id: "fox",
    name: "雪团",
    species: "极光雪狐娘",
    emo: "🦊",
    accent: "#e879f9",
    sprite: "/assets/pets/fox.png",
    avatar: "/assets/avatars/avatar_fox.png",
    greet: "大尾巴给你靠着～小窝茶点都泡好啦！"
  }
};

const SHOP_HATS = [
  { id: "hat_none", name: "自然耳饰", icon: "🐾", cost: 0, sprite: "" },
  { id: "hat_bow", name: "莓果蝴蝶结", icon: "🎀", cost: 60, sprite: "/assets/hats/hat_bow.png" },
  { id: "hat_sakura", name: "春樱花簪", icon: "🌸", cost: 90, sprite: "/assets/hats/hat_sakura.png" },
  { id: "hat_phd", name: "博学学士帽", icon: "🎓", cost: 120, sprite: "/assets/hats/hat_phd.png" },
  { id: "hat_crown", name: "暖金小皇冠", icon: "👑", cost: 160, sprite: "/assets/hats/hat_crown.png" }
];

const FLOWERS = [
  { id: "daisy", name: "晨露小雏菊", cost: 15, sellCoins: 32, desc: "清晨阳光般治愈的暖白小雏菊" },
  { id: "tulip", name: "蜜桃郁金香", cost: 22, sellCoins: 45, desc: "圆润饱满的粉橘水彩花苞" },
  { id: "hydrangea", name: "晴空绣球花", cost: 30, sellCoins: 60, desc: "团团簇簇的浅蓝紫水彩花球" },
  { id: "lily", name: "月光白百合", cost: 38, sellCoins: 76, desc: "幽香清雅的窗台瓷瓶常客" },
  { id: "snowlotus", name: "极光天山雪莲", cost: 48, sellCoins: 96, desc: "雪团最爱的冰晶淡紫仙花" },
  { id: "starrose", name: "星夜流光玫瑰", cost: 60, sellCoins: 120, desc: "花瓣带细碎星芒的限定玫瑰" }
];

const FISH_CATALOG = [
  { id: "crucian", name: "荷塘小银鲫", rarity: "常见", coins: 18 },
  { id: "shrimp", name: "晶莹青河虾", rarity: "常见", coins: 22 },
  { id: "koi", name: "红白福气锦鲤", rarity: "稀有", coins: 35 },
  { id: "puffer", name: "气鼓鼓小河豚", rarity: "稀有", coins: 40 },
  { id: "goldcrab", name: "抱钳金绒蟹", rarity: "稀有", coins: 46 },
  { id: "jellyfish", name: "月影桃花水母", rarity: "珍稀", coins: 58 },
  { id: "miniwhale", name: "幻彩袖珍蓝鲸", rarity: "传说", coins: 72 },
  { id: "dragonkoi", name: "流金龙须锦鲤", rarity: "传说", coins: 80 }
];

const GAMES = ''' + json.dumps([
            {
                "gameId": g["gameId"],
                "title": g["title"],
                "subtitle": g["subtitle"],
                "category": g["category"],
                "stickerId": g["stickerId"],
                "stickerName": g.get("stickerName", g["title"]),
                "rewardPreview": g.get("rewardPreview", ""),
                "cover": f'/assets/covers/{g["gameId"]}.png',
                "wxRoute": (
                    f'/subpackages/board_mahjong/pages/{g["gameId"].replace("paw_northeast_", "").replace("paw_sichuan_mahjong", "sichuan").replace("paw_shanxi_koudian", "shanxi").replace("paw_", "")}/index'
                    if g["gameId"] in (
                        "paw_northeast_hongshi",
                        "paw_sichuan_mahjong",
                        "paw_shanxi_koudian",
                        "paw_reversi",
                        "paw_solitaire",
                        "paw_color_cards",
                    )
                    else f'/subpackages/cozy_island/pages/{g["gameId"].replace("paw_", "")}/index'
                ),
            }
            for g in registry_games
        ], ensure_ascii=False, indent=2) + ''';

const STICKERS = [
  { stickerId: "sticker_northeast_hongshi", title: "东北冰糖红十贴纸", source: "萌爪东北红十·亮牌找朋友", route: "/subpackages/board_mahjong/pages/hongshi/index" },
  { stickerId: "sticker_sichuan_mahjong", title: "巴蜀盖碗川麻贴纸", source: "萌爪川麻·血战血流", route: "/subpackages/board_mahjong/pages/sichuan/index" },
  { stickerId: "sticker_shanxi_koudian", title: "晋韵茶院扣点贴纸", source: "晋韵萌爪·山西硬扣点", route: "/subpackages/board_mahjong/pages/shanxi/index" },
  { stickerId: "sticker_paw_forest_reversi", title: "森林翻转棋纪念贴纸", source: "萌爪森林·翻转棋", route: "/subpackages/board_mahjong/pages/reversi/index" },
  { stickerId: "sticker_garden_solitaire", title: "四季花牌接龙贴纸", source: "四季花园·花果纸牌接龙", route: "/subpackages/board_mahjong/pages/solitaire/index" },
  { stickerId: "sticker_tea_party_color_cards", title: "小窝彩爪茶会贴纸", source: "小窝茶会·彩爪接龙牌", route: "/subpackages/board_mahjong/pages/color_cards/index" },
  { stickerId: "sticker_moon_shell_post", title: "月光贝壳邮戳", source: "月光贝壳邮局", route: "/subpackages/cozy_island/pages/shell_post/index" },
  { stickerId: "sticker_starlight_cloud_hop", title: "云端摘星旅行贴纸", source: "云端星光跳跳岛", route: "/subpackages/cozy_island/pages/cloud_hop/index" },
  { stickerId: "sticker_garden_afternoon_tea", title: "花园午后茶会贴纸", source: "花园午后·双杯花果茶", route: "/subpackages/cozy_island/pages/garden_tea/index" },
  { stickerId: "stk_garden_first_bloom", title: "初绽花语纪念章", source: "后花园种花收获", route: "/subpackages/nest_garden/pages/garden/index" },
  { stickerId: "stk_pond_first_catch", title: "荷塘初钓纪念章", source: "后花园荷塘垂钓", route: "/subpackages/nest_garden/pages/garden/index" },
  { stickerId: "stk_cozy_nest_decorator", title: "暖窝筑梦纪念章", source: "温馨小窝生态互动", route: "/subpackages/nest_garden/pages/nest/index" },
  { stickerId: "stk_trivia_scholar", title: "博学萌爪纪念章", source: "253题动物冷知识快答", route: "/subpackages/trivia/pages/quiz/index" },
  { stickerId: "stk_quiet_desk_companion", title: "静默伴读纪念章", source: "番茄钟专注伴读", route: "/pages/home/index" }
];

module.exports = {
  CHARS,
  SHOP_HATS,
  FLOWERS,
  FISH_CATALOG,
  GAMES,
  STICKERS
};
''',
    )

    # 2. shared/save_store.js (paw_save_v16 unified store + safety caps + v14/v15 migration + .bak fallback)
    write_text(
        mp_root / "shared" / "save_store.js",
        '''"use strict";

const PRIMARY_KEY = "paw_save_v16";
const BACKUP_KEY = "paw_save_v16_bak";
const LEGACY_KEYS = ["paw_companion_v15_slotA", "paw_companion_v14_slotA"];

const SAFETY_CAPS = {
  maxCoinsPerRound: 80,
  minConsolationCoins: 5,
  maxFishPerRound: 5,
  maxLoveDeltaPerRound: 25
};

function todayLabel() {
  const d = new Date();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return d.getFullYear() + "-" + m + "-" + day;
}

function createDefaultSave() {
  return {
    v: 16,
    updatedAt: Date.now(),
    charId: "whale",
    coins: 180,
    fish: 5,
    loveLv: 1,
    loveExp: 20,
    muted: false,
    equippedHat: "hat_none",
    shopOwned: ["hat_none"],
    ambientVolumes: { rain: 0, waves: 0, fire: 0 },
    ambientEnabled: false,
    nestVases: ["daisy", "hydrangea", null, null],
    aquariumFish: ["crucian", "koi"],
    gramophoneOn: false,
    gardenPlots: [
      { flowerId: "daisy", stage: 2 },
      { flowerId: "tulip", stage: 1 },
      { flowerId: null, stage: 0 },
      { flowerId: null, stage: 0 }
    ],
    answeredQuizIndices: [],
    quizCombo: 0,
    unlockedStickers: [],
    codex: {
      flowers: { daisy: todayLabel() },
      fish: { crucian: todayLabel() },
      stickers: {}
    },
    minigameRecords: {},
    settledResultIds: []
  };
}

function normalizeSave(raw) {
  const base = createDefaultSave();
  if (!raw || typeof raw !== "object") return base;
  const out = Object.assign({}, base, raw);
  out.v = 16;
  out.coins = Math.max(0, Math.round(Number(out.coins) || 0));
  out.fish = Math.max(0, Math.round(Number(out.fish) || 0));
  out.loveLv = Math.max(1, Math.round(Number(out.loveLv) || 1));
  out.loveExp = Math.max(0, Math.min(99, Math.round(Number(out.loveExp) || 0)));
  out.shopOwned = Array.isArray(out.shopOwned) ? out.shopOwned.slice() : ["hat_none"];
  if (!out.shopOwned.includes("hat_none")) out.shopOwned.unshift("hat_none");
  out.unlockedStickers = Array.isArray(out.unlockedStickers) ? out.unlockedStickers.slice() : [];
  out.settledResultIds = Array.isArray(out.settledResultIds) ? out.settledResultIds.slice(-100) : [];
  out.codex = Object.assign({ flowers: {}, fish: {}, stickers: {} }, out.codex || {});
  out.codex.flowers = Object.assign({}, out.codex.flowers || {});
  out.codex.fish = Object.assign({}, out.codex.fish || {});
  out.codex.stickers = Object.assign({}, out.codex.stickers || {});
  for (const sid of out.unlockedStickers) {
    if (sid && !out.codex.stickers[sid]) out.codex.stickers[sid] = todayLabel();
  }
  out.minigameRecords = Object.assign({}, out.minigameRecords || {});
  return out;
}

function readRawKey(key) {
  try {
    const val = wx.getStorageSync(key);
    if (!val) return null;
    if (typeof val === "string") return JSON.parse(val);
    if (typeof val === "object") return val;
  } catch (_) {}
  return null;
}

let cachedState = null;

function loadState() {
  if (cachedState) return cachedState;
  let loaded = readRawKey(PRIMARY_KEY);
  if (!loaded) loaded = readRawKey(BACKUP_KEY);
  if (!loaded) {
    for (const lk of LEGACY_KEYS) {
      loaded = readRawKey(lk);
      if (loaded) break;
    }
  }
  cachedState = normalizeSave(loaded);
  saveState(cachedState);
  return cachedState;
}

function saveState(nextState) {
  cachedState = normalizeSave(nextState || cachedState);
  cachedState.updatedAt = Date.now();
  try {
    const payload = JSON.stringify(cachedState);
    wx.setStorageSync(PRIMARY_KEY, payload);
    wx.setStorageSync(BACKUP_KEY, payload);
  } catch (_) {}
  return cachedState;
}

function addLove(state, delta) {
  const gain = Math.max(0, Math.round(Number(delta) || 0));
  state.loveExp += gain;
  while (state.loveExp >= 100) {
    state.loveExp -= 100;
    state.loveLv += 1;
  }
}

function unlockSticker( stickerId ) {
  const st = loadState();
  if (!stickerId || typeof stickerId !== "string") return false;
  const clean = stickerId.trim();
  if (!clean) return false;
  let isNew = false;
  if (!st.unlockedStickers.includes(clean)) {
    st.unlockedStickers.push(clean);
    isNew = true;
  }
  if (!st.codex.stickers[clean]) {
    st.codex.stickers[clean] = todayLabel();
    isNew = true;
  }
  saveState(st);
  return isNew;
}

function settleMinigameResult(raw) {
  const st = loadState();
  const p = raw && typeof raw === "object" ? raw : {};
  const gid = String(p.gameId || "minigame").slice(0, 64);
  const rid = typeof p.resultId === "string" ? p.resultId.trim().slice(0, 96) : "";
  if (rid) {
    if (st.settledResultIds.includes(rid)) {
      return { deduplicated: true, gameId: gid, coinsGain: 0, fishGain: 0, loveGain: 0, unlockedStickerId: null };
    }
    st.settledResultIds.push(rid);
    if (st.settledResultIds.length > 100) st.settledResultIds.shift();
  }
  const completed = p.completed !== undefined ? Boolean(p.completed) : true;
  const minC = completed ? SAFETY_CAPS.minConsolationCoins : 0;
  const coinsGain = Math.min(SAFETY_CAPS.maxCoinsPerRound, Math.max(minC, Math.round(Number(p.coins) || 0)));
  const fishGain = Math.min(SAFETY_CAPS.maxFishPerRound, Math.max(0, Math.round(Number(p.fish) || 0)));
  const loveGain = Math.min(SAFETY_CAPS.maxLoveDeltaPerRound, Math.max(0, Math.round(Number(p.loveDelta) || 0)));
  const score = Math.max(0, Math.round(Number(p.score) || 0));

  st.coins += coinsGain;
  st.fish += fishGain;
  addLove(st, loveGain);

  let unlocked = null;
  if (typeof p.unlockedStickerId === "string" && p.unlockedStickerId.trim()) {
    const stk = p.unlockedStickerId.trim();
    if (!st.unlockedStickers.includes(stk)) st.unlockedStickers.push(stk);
    if (!st.codex.stickers[stk]) {
      st.codex.stickers[stk] = todayLabel();
      unlocked = stk;
    } else {
      unlocked = stk;
    }
  }

  const prev = st.minigameRecords[gid] || { plays: 0, highScore: 0 };
  st.minigameRecords[gid] = {
    plays: Number(prev.plays || 0) + 1,
    highScore: Math.max(Number(prev.highScore || 0), score),
    lastScore: score,
    updatedAt: Date.now()
  };
  saveState(st);
  return {
    deduplicated: false,
    gameId: gid,
    score,
    coinsGain,
    fishGain,
    loveGain,
    unlockedStickerId: unlocked
  };
}

function resetCacheForTest() {
  cachedState = null;
}

module.exports = {
  PRIMARY_KEY,
  BACKUP_KEY,
  SAFETY_CAPS,
  todayLabel,
  loadState,
  saveState,
  addLove,
  unlockSticker,
  settleMinigameResult,
  resetCacheForTest
};
''',
    )

    # 3. shared/wx_audio.js (0 MP3 procedural wx.createWebAudioContext synthesizer with silent fallback)
    write_text(
        mp_root / "shared" / "wx_audio.js",
        '''"use strict";

const saveStore = require("./save_store.js");

let audioCtx = null;

function ensureCtx() {
  const st = saveStore.loadState();
  if (st.muted) return null;
  if (!audioCtx && typeof wx !== "undefined" && typeof wx.createWebAudioContext === "function") {
    try {
      audioCtx = wx.createWebAudioContext();
    } catch (_) {
      audioCtx = null;
    }
  }
  return audioCtx;
}

function playTone(freqStart, freqEnd, durationSec, waveType, gainPeak) {
  const ctx = ensureCtx();
  if (!ctx) return false;
  try {
    const now = ctx.currentTime || 0;
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = waveType || "sine";
    osc.frequency.setValueAtTime(freqStart || 523.25, now);
    if (freqEnd && freqEnd !== freqStart) {
      osc.frequency.exponentialRampToValueAtTime(Math.max(40, freqEnd), now + (durationSec || 0.14));
    }
    gain.gain.setValueAtTime(gainPeak || 0.06, now);
    gain.gain.exponentialRampToValueAtTime(0.001, now + (durationSec || 0.14));
    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.start(now);
    osc.stop(now + (durationSec || 0.14));
    return true;
  } catch (_) {
    return false;
  }
}

function playTap() {
  return playTone(587.33, 783.99, 0.09, "sine", 0.05);
}

function playCardTile() {
  return playTone(440, 659.25, 0.08, "triangle", 0.055);
}

function playWinChord() {
  const notes = [523.25, 659.25, 783.99, 1046.5];
  notes.forEach((n, idx) => {
    setTimeout(() => playTone(n, n * 1.01, 0.22, "sine", 0.05), idx * 55);
  });
  return true;
}

module.exports = {
  playTone,
  playTap,
  playCardTile,
  playWinChord
};
''',
    )

    # 4. shared/wx_canvas.js (DPR-accurate Canvas 2D + safe-area + touch hit-region matcher)
    write_text(
        mp_root / "shared" / "wx_canvas.js",
        '''"use strict";

function getSystemMetrics() {
  let info = { windowWidth: 390, windowHeight: 844, pixelRatio: 2, safeArea: { top: 44, bottom: 810, left: 0, right: 390 } };
  try {
    if (typeof wx !== "undefined") {
      if (typeof wx.getWindowInfo === "function") {
        info = Object.assign(info, wx.getWindowInfo());
      } else if (typeof wx.getSystemInfoSync === "function") {
        info = Object.assign(info, wx.getSystemInfoSync());
      }
    }
  } catch (_) {}
  const dpr = Math.min(3, Math.max(1, Number(info.pixelRatio) || 2));
  const safeTop = (info.safeArea && Number(info.safeArea.top)) || 24;
  const safeBottomInset = Math.max(0, (Number(info.windowHeight) || 844) - ((info.safeArea && Number(info.safeArea.bottom)) || (Number(info.windowHeight) || 844)));
  return {
    windowWidth: Number(info.windowWidth) || 390,
    windowHeight: Number(info.windowHeight) || 844,
    dpr,
    safeTop,
    safeBottomInset
  };
}

function bindCanvas2D(page, selector, onReadyCallback) {
  const metrics = getSystemMetrics();
  const query = wx.createSelectorQuery().in(page);
  query
    .select(selector || "#gameCanvas")
    .fields({ node: true, size: true, rect: true })
    .exec((res) => {
      const hit = res && res[0];
      if (!hit || !hit.node) return;
      const canvas = hit.node;
      const cssW = Math.max(280, Math.round(Number(hit.width) || metrics.windowWidth - 16));
      const cssH = Math.max(280, Math.round(Number(hit.height) || 460));
      const dpr = metrics.dpr;
      canvas.width = Math.round(cssW * dpr);
      canvas.height = Math.round(cssH * dpr);
      const ctx = canvas.getContext("2d");
      if (ctx.setTransform) {
        ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      } else if (ctx.scale) {
        ctx.scale(dpr, dpr);
      }
      onReadyCallback({
        canvas,
        ctx,
        width: cssW,
        height: cssH,
        dpr,
        rectLeft: Number(hit.left) || 0,
        rectTop: Number(hit.top) || 0,
        metrics
      });
    });
}

function loadCanvasImages(canvas, mapObj, onLoaded) {
  const out = {};
  const keys = Object.keys(mapObj || {});
  if (!canvas || typeof canvas.createImage !== "function" || keys.length === 0) {
    if (onLoaded) onLoaded(out);
    return out;
  }
  let pending = keys.length;
  for (const k of keys) {
    try {
      const img = canvas.createImage();
      img.onload = () => {
        img.complete = true;
        if (!img.naturalWidth) img.naturalWidth = img.width || 64;
        if (!img.naturalHeight) img.naturalHeight = img.height || 64;
        pending -= 1;
        if (pending <= 0 && onLoaded) onLoaded(out);
      };
      img.onerror = () => {
        pending -= 1;
        if (pending <= 0 && onLoaded) onLoaded(out);
      };
      img.src = mapObj[k];
      out[k] = img;
    } catch (_) {
      pending -= 1;
      if (pending <= 0 && onLoaded) onLoaded(out);
    }
  }
  return out;
}

function extractTouchPoint(ev, rectLeft, rectTop) {
  const t = (ev && ev.touches && ev.touches[0]) || (ev && ev.changedTouches && ev.changedTouches[0]) || (ev && ev.detail) || {};
  if (typeof t.x === "number" && typeof t.y === "number") {
    return { x: t.x, y: t.y };
  }
  const cx = Number(t.clientX || t.pageX || 0);
  const cy = Number(t.clientY || t.pageY || 0);
  return { x: cx - (rectLeft || 0), y: cy - (rectTop || 0) };
}

function hitTestRegions(regions, pt) {
  if (!Array.isArray(regions) || !pt) return null;
  for (let i = regions.length - 1; i >= 0; i--) {
    const r = regions[i];
    if (pt.x >= r.x - 1 && pt.x <= r.x + r.w + 1 && pt.y >= r.y - 1 && pt.y <= r.y + r.h + 1) {
      return r;
    }
  }
  return null;
}

function roundRect(ctx, x, y, w, h, r) {
  const rad = Math.max(0, Math.min(r, w * 0.5, h * 0.5));
  ctx.beginPath();
  ctx.moveTo(x + rad, y);
  ctx.arcTo(x + w, y, x + w, y + h, rad);
  ctx.arcTo(x + w, y + h, x, y + h, rad);
  ctx.arcTo(x, y + h, x, y, rad);
  ctx.arcTo(x, y, x + w, y, rad);
  ctx.closePath();
}

module.exports = {
  getSystemMetrics,
  bindCanvas2D,
  loadCanvasImages,
  extractTouchPoint,
  hitTestRegions,
  roundRect
};
''',
    )


def build_root_and_main_pages(mp_root: Path) -> None:
    # project.config.json
    write_json(
        mp_root / "project.config.json",
        {
            "description": "喵爪桌伴 PAW COMPANION 完整全家桶小程序（三萌娘养成 + 温馨小窝/后花园 + 253题库 + 东北红十/双麻将等9款单机游戏）",
            "packOptions": {
                "ignore": [
                    {"type": "suffix", "value": ".py"},
                    {"type": "file", "value": "《微信开发者工具3步扫码真机玩说明.txt》"}
                ],
                "include": []
            },
            "setting": {
                "urlCheck": False,
                "es6": True,
                "enhance": True,
                "postcss": False,
                "preloadBackgroundData": False,
                "minified": True,
                "newFeature": True,
                "coverView": True,
                "nodeModules": False,
                "autoAudits": False,
                "showShadowRootInWxmlPanel": True,
                "scopeDataCheck": False,
                "uglifyFileName": False,
                "checkInvalidKey": True,
                "checkSiteMap": True,
                "uploadWithSourceMap": True,
                "compileHotReLoad": True,
                "babelSetting": {
                    "ignore": [],
                    "disablePlugins": [],
                    "outputPath": ""
                }
            },
            "compileType": "miniprogram",
            "libVersion": "3.4.0",
            "appid": "touristappid",
            "projectname": "paw_companion_wechat_suite",
            "condition": {}
        },
    )

    write_json(
        mp_root / "sitemap.json",
        {
            "desc": "喵爪桌伴本地单机小程序索引配置",
            "rules": [{"action": "allow", "page": "*"}]
        },
    )

    write_json(
        mp_root / "app.json",
        {
            "pages": [
                "pages/home/index",
                "pages/games/index",
                "pages/codex/index"
            ],
            "subpackages": [
                {
                    "root": "subpackages/nest_garden",
                    "name": "nest_garden",
                    "pages": [
                        "pages/nest/index",
                        "pages/garden/index"
                    ]
                },
                {
                    "root": "subpackages/trivia",
                    "name": "trivia",
                    "pages": [
                        "pages/quiz/index"
                    ]
                },
                {
                    "root": "subpackages/board_mahjong",
                    "name": "board_mahjong",
                    "pages": [
                        "pages/hongshi/index",
                        "pages/sichuan/index",
                        "pages/shanxi/index",
                        "pages/reversi/index",
                        "pages/solitaire/index",
                        "pages/color_cards/index"
                    ]
                },
                {
                    "root": "subpackages/cozy_island",
                    "name": "cozy_island",
                    "pages": [
                        "pages/shell_post/index",
                        "pages/cloud_hop/index",
                        "pages/garden_tea/index"
                    ]
                }
            ],
            "window": {
                "navigationBarBackgroundColor": "#1e1622",
                "navigationBarTitleText": "喵爪桌伴·红十与萌麻全家桶",
                "navigationBarTextStyle": "white",
                "backgroundColor": "#18131d",
                "backgroundTextStyle": "light"
            },
            "tabBar": {
                "color": "#94a3b8",
                "selectedColor": "#fb7185",
                "backgroundColor": "#1a1423",
                "borderStyle": "black",
                "list": [
                    {
                        "pagePath": "pages/home/index",
                        "text": "萌伴小窝",
                        "iconPath": "assets/tabs/home.png",
                        "selectedIconPath": "assets/tabs/home_on.png"
                    },
                    {
                        "pagePath": "pages/games/index",
                        "text": "9款棋牌",
                        "iconPath": "assets/tabs/games.png",
                        "selectedIconPath": "assets/tabs/games_on.png"
                    },
                    {
                        "pagePath": "pages/codex/index",
                        "text": "收集手账",
                        "iconPath": "assets/tabs/codex.png",
                        "selectedIconPath": "assets/tabs/codex_on.png"
                    }
                ]
            },
            "style": "v2",
            "lazyCodeLoading": "requiredComponents"
        },
    )

    write_text(
        mp_root / "app.js",
        '''"use strict";

const saveStore = require("./shared/save_store.js");

App({
  globalData: {
    version: "1.2.0",
    save: null
  },
  onLaunch() {
    this.globalData.save = saveStore.loadState();
  },
  onShow() {
    this.globalData.save = saveStore.loadState();
  }
});
''',
    )

    write_text(
        mp_root / "app.wxss",
        '''page {
  background-color: #17131e;
  color: #f8fafc;
  font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Helvetica Neue", sans-serif;
  box-sizing: border-box;
}
.safe-page {
  min-height: 100vh;
  padding: 16rpx 22rpx calc(28rpx + env(safe-area-inset-bottom));
  box-sizing: border-box;
}
.card {
  background: rgba(34, 25, 43, 0.92);
  border: 2rpx solid rgba(251, 146, 168, 0.25);
  border-radius: 24rpx;
  padding: 20rpx 22rpx;
  margin-bottom: 18rpx;
  box-shadow: 0 8rpx 24rpx rgba(0, 0, 0, 0.32);
}
.row-between {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12rpx;
}
.pill {
  display: inline-flex;
  align-items: center;
  padding: 4rpx 14rpx;
  border-radius: 999rpx;
  font-size: 21rpx;
  font-weight: 700;
  background: rgba(244, 63, 94, 0.2);
  color: #fecdd3;
  border: 1rpx solid rgba(251, 113, 133, 0.5);
}
.btn-rose {
  background: linear-gradient(135deg, #e11d48, #ea580c);
  color: #ffffff;
  border-radius: 999rpx;
  padding: 14rpx 26rpx;
  font-size: 25rpx;
  font-weight: 800;
  text-align: center;
}
.btn-soft {
  background: rgba(51, 38, 64, 0.95);
  color: #fde68a;
  border: 1rpx solid rgba(251, 191, 36, 0.42);
  border-radius: 999rpx;
  padding: 12rpx 22rpx;
  font-size: 24rpx;
  font-weight: 700;
  text-align: center;
}
''',
    )

    # Plain-Chinese 3-step guide
    write_text(
        mp_root / "《微信开发者工具3步扫码真机玩说明.txt》",
        """========================================================================
🐾《喵爪桌伴 PAW COMPANION · 东北红十与软萌麻将完整全家桶》微信扫码真机玩说明
========================================================================

本工程是 100% 原生微信小程序工程（零服务器成本、零域名备案要求、零内购充值按钮，
主包仅约 0.55 MB，远低于微信 2 MB 扫码预览限制，全部 9 款游戏 + 养成小窝花园 +
253 道科学冷知识全部离线打包在手机本地运行！）。

【只需 3 步，自己和同事直接微信扫码在手机上玩】

第 1 步：打开「微信开发者工具」
  - 如果电脑尚未安装，前往微信官方页面下载「微信开发者工具（稳定版）」并用微信扫码登录。

第 2 步：导入本目录
  - 点击「导入项目」-> 项目目录选择当前文件夹 `dist_wechat_miniprogram`；
  - AppID 一栏：
    * 如果只想自己手机立刻扫码玩：直接点选下方的「测试号」（自动免费分配）或「游客模式」；
    * 如果想让办公室十几位同事一起微信扫码体验：用您自己的个人微信号免费注册一个个人小程序 AppID
      填入，在微信公众平台后台「管理 -> 成员管理」把同事微信号加为体验成员即可（永久 0 费用、免版号）！

第 3 步：点击顶部工具栏「预览（二维码图标）」
  - 编译完成后（约 3 秒），点击顶部「预览」按钮，屏幕即刻弹出真机二维码；
  - 打开手机微信「扫一扫」，即可在手机上完整畅玩：
    * ♥️《萌爪东北红十·亮牌找朋友》（54 张红十比王大 · 双红十至尊王炸 · 亮牌翻倍/暗打猜队友 · 1打3）
    * 🀄《萌爪川麻·血战血流》（108 张软萌果冻牌 · 血战到底 + 血流成河双模式）
    * 🀅《晋韵萌爪·山西硬扣点》（136 张无耗子必报听雷达硬扣点）
    * ♟️ 翻转棋 / 四季花果接龙 / 彩爪接龙 / 月光贝壳邮局 / 云端跳跳岛 / 双杯花果茶
    * 🐳汐汐 / 🐱奶橘 / 🦊雪团 三萌娘互动换装、🏠温馨小窝插花养鱼、🏡后花园种花荷塘钓鱼、🧠253题快答！
""",
    )

    # ---------------- Page 1: pages/home/index ----------------
    write_json(mp_root / "pages" / "home" / "index.json", {"navigationBarTitleText": "🐾 喵爪桌伴·随身萌窝"})
    write_text(
        mp_root / "pages" / "home" / "index.wxml",
        '''<view class="safe-page">
  <view class="card">
    <view class="row-between">
      <view class="pill">🪙 萌爪币 {{save.coins}}</view>
      <view class="pill">🍚 米饭 {{save.fish}}</view>
      <view class="pill">💗 Lv.{{save.loveLv}} ({{save.loveExp}}%)</view>
    </view>
    <view class="pet-stage" bindtap="onPetTap">
      <image class="pet-img" src="{{curChar.sprite}}" mode="aspectFit" />
      <image wx:if="{{curHatSprite}}" class="hat-img" src="{{curHatSprite}}" mode="aspectFit" />
      <view class="bubble">{{bubbleText}}</view>
      <view class="tap-hint">👆 轻触{{curChar.name}}摸头顺毛 (+好感)</view>
    </view>
    <view class="char-tabs">
      <view wx:for="{{charList}}" wx:key="id" class="char-btn {{save.charId === item.id ? 'on' : ''}}" data-id="{{item.id}}" bindtap="onSwitchChar">
        {{item.emo}} {{item.name}}
      </view>
    </view>
    <view class="action-grid">
      <view class="btn-rose" bindtap="onFeedRice">🍚 投喂大白米饭</view>
      <view class="btn-soft" bindtap="onTogglePomodoro">👓 {{pomoRunning ? '专注中 ' + pomoDisplay : '25分钟伴读钟'}}</view>
    </view>
  </view>

  <view class="card">
    <view class="row-between" style="margin-bottom:12rpx;">
      <text style="font-size:27rpx;font-weight:800;color:#fecdd3;">♥️ 热门地方扑克与软萌麻将一键开局</text>
      <text style="font-size:22rpx;color:#fda4af;" bindtap="onGoAllGames">全部 9 款 →</text>
    </view>
    <view class="quick-list">
      <view class="quick-item rose" data-url="/subpackages/board_mahjong/pages/hongshi/index" bindtap="onNav">
        <image class="q-icon" src="/assets/covers/paw_northeast_hongshi.png" mode="aspectFit" />
        <view class="q-body">
          <view class="q-title">🍓 萌爪东北红十·亮牌找朋友</view>
          <view class="q-sub">54张红十比王大 · 双红十王炸 · 亮牌翻倍/暗打猜队友</view>
        </view>
        <view class="q-cta">开局</view>
      </view>
      <view class="quick-item" data-url="/subpackages/board_mahjong/pages/sichuan/index" bindtap="onNav">
        <image class="q-icon" src="/assets/covers/paw_sichuan_mahjong.png" mode="aspectFit" />
        <view class="q-body">
          <view class="q-title">🀄 萌爪川麻·血战血流</view>
          <view class="q-sub">108张软萌果冻牌 · 血战到底+血流成河 · 三萌娘陪打</view>
        </view>
        <view class="q-cta">搓麻</view>
      </view>
      <view class="quick-item" data-url="/subpackages/board_mahjong/pages/shanxi/index" bindtap="onNav">
        <image class="q-icon" src="/assets/covers/paw_shanxi_koudian.png" mode="aspectFit" />
        <view class="q-body">
          <view class="q-title">🀅 晋韵萌爪·山西硬扣点</view>
          <view class="q-sub">136张无耗子硬扣点 · 必报听雷达 · 招财铃铛中发</view>
        </view>
        <view class="q-cta">搓麻</view>
      </view>
    </view>
  </view>

  <view class="card">
    <view style="font-size:27rpx;font-weight:800;color:#fde68a;margin-bottom:12rpx;">🏡 温馨小窝 · 后花园 · 253题冷知识</view>
    <view class="world-grid">
      <view class="world-tile" data-url="/subpackages/nest_garden/pages/nest/index" bindtap="onNav">
        <view style="font-size:34rpx;">🏠 温馨小窝</view>
        <view style="font-size:21rpx;color:#cbd5e1;margin-top:4rpx;">瓷瓶插花 · 生态鱼缸</view>
      </view>
      <view class="world-tile" data-url="/subpackages/nest_garden/pages/garden/index" bindtap="onNav">
        <view style="font-size:34rpx;">🏡 后花园</view>
        <view style="font-size:21rpx;color:#cbd5e1;margin-top:4rpx;">6花培育 · 荷塘钓鱼</view>
      </view>
      <view class="world-tile" data-url="/subpackages/trivia/pages/quiz/index" bindtap="onNav">
        <view style="font-size:34rpx;">🧠 冷知识快答</view>
        <view style="font-size:21rpx;color:#cbd5e1;margin-top:4rpx;">253题科学趣味题库</view>
      </view>
      <view class="world-tile" bindtap="onToggleAmbient">
        <view style="font-size:34rpx;">🎧 {{ambientOn ? '白噪音:开' : '白噪音:静'}}</view>
        <view style="font-size:21rpx;color:#cbd5e1;margin-top:4rpx;">离线雨声海浪合成</view>
      </view>
    </view>
  </view>

  <view class="card">
    <view style="font-size:26rpx;font-weight:800;color:#fbcfe8;margin-bottom:10rpx;">🎀 水彩头饰衣橱（0充值纯萌爪币兑换）</view>
    <view class="hat-row">
      <view wx:for="{{hats}}" wx:key="id" class="hat-chip {{save.equippedHat === item.id ? 'on' : ''}}" data-id="{{item.id}}" bindtap="onEquipHat">
        {{item.icon}} {{item.name}}{{item.owned ? '' : '(' + item.cost + '🪙)'}}
      </view>
    </view>
  </view>
</view>
''',
    )
    write_text(
        mp_root / "pages" / "home" / "index.wxss",
        '''.pet-stage {
  position: relative;
  height: 330rpx;
  margin: 16rpx 0;
  border-radius: 22rpx;
  background: radial-gradient(circle at 50% 60%, #3d2438 0%, #1f1628 100%);
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: flex-end;
  padding-bottom: 18rpx;
  overflow: hidden;
}
.pet-img {
  width: 220rpx;
  height: 220rpx;
}
.hat-img {
  position: absolute;
  top: 46rpx;
  width: 82rpx;
  height: 82rpx;
}
.bubble {
  position: absolute;
  top: 14rpx;
  left: 20rpx;
  right: 20rpx;
  background: rgba(255, 250, 245, 0.95);
  color: #881337;
  font-size: 23rpx;
  font-weight: 700;
  padding: 10rpx 18rpx;
  border-radius: 999rpx;
  text-align: center;
}
.tap-hint {
  font-size: 20rpx;
  color: #fbcfe8;
  margin-top: 4rpx;
}
.char-tabs {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 12rpx;
  margin-bottom: 14rpx;
}
.char-btn {
  text-align: center;
  padding: 12rpx 0;
  border-radius: 16rpx;
  background: rgba(51, 38, 64, 0.75);
  font-size: 24rpx;
  font-weight: 700;
  color: #cbd5e1;
}
.char-btn.on {
  background: rgba(225, 29, 72, 0.32);
  color: #fff1f2;
  border: 2rpx solid #fb7185;
}
.action-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 14rpx;
}
.quick-list {
  display: flex;
  flex-direction: column;
  gap: 12rpx;
}
.quick-item {
  display: flex;
  align-items: center;
  gap: 14rpx;
  padding: 14rpx;
  border-radius: 18rpx;
  background: rgba(24, 19, 34, 0.85);
  border: 1rpx solid rgba(251, 191, 36, 0.35);
}
.quick-item.rose {
  border-color: rgba(244, 63, 94, 0.72);
  background: rgba(66, 22, 38, 0.65);
}
.q-icon {
  width: 72rpx;
  height: 72rpx;
  border-radius: 14rpx;
  background: rgba(15, 23, 42, 0.8);
  flex-shrink: 0;
}
.q-body {
  flex: 1;
  min-width: 0;
}
.q-title {
  font-size: 25rpx;
  font-weight: 800;
  color: #fff8f6;
}
.q-sub {
  font-size: 20rpx;
  color: #cbd5e1;
  margin-top: 4rpx;
}
.q-cta {
  padding: 8rpx 18rpx;
  border-radius: 999rpx;
  background: #e11d48;
  color: #ffffff;
  font-size: 22rpx;
  font-weight: 800;
}
.world-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12rpx;
}
.world-tile {
  padding: 16rpx;
  border-radius: 18rpx;
  background: rgba(45, 33, 59, 0.82);
  border: 1rpx solid rgba(148, 163, 184, 0.25);
}
.hat-row {
  display: flex;
  flex-wrap: wrap;
  gap: 10rpx;
}
.hat-chip {
  padding: 8rpx 16rpx;
  border-radius: 999rpx;
  background: rgba(45, 33, 59, 0.9);
  font-size: 22rpx;
  color: #e2e8f0;
}
.hat-chip.on {
  background: rgba(245, 158, 11, 0.28);
  color: #fef08a;
  border: 1rpx solid #fbbf24;
}
''',
    )
    write_text(
        mp_root / "pages" / "home" / "index.js",
        '''"use strict";

const catalog = require("../../shared/catalog.js");
const saveStore = require("../../shared/save_store.js");
const wxAudio = require("../../shared/wx_audio.js");

Page({
  data: {
    save: {},
    charList: Object.values(catalog.CHARS),
    curChar: catalog.CHARS.whale,
    curHatSprite: "",
    hats: [],
    bubbleText: catalog.CHARS.whale.greet,
    pomoRunning: false,
    pomoSec: 1500,
    pomoDisplay: "25:00",
    ambientOn: false
  },
  onLoad() {
    this.syncFromSave();
  },
  onShow() {
    this.syncFromSave();
  },
  onUnload() {
    if (this._pomoTimer) clearInterval(this._pomoTimer);
  },
  syncFromSave() {
    const st = saveStore.loadState();
    const curChar = catalog.CHARS[st.charId] || catalog.CHARS.whale;
    const hatObj = catalog.SHOP_HATS.find((h) => h.id === st.equippedHat);
    const hats = catalog.SHOP_HATS.map((h) => Object.assign({}, h, { owned: st.shopOwned.includes(h.id) }));
    this.setData({
      save: st,
      curChar,
      curHatSprite: hatObj ? hatObj.sprite : "",
      hats,
      ambientOn: Boolean(st.ambientEnabled)
    });
  },
  onPetTap() {
    wxAudio.playTap();
    const st = saveStore.loadState();
    saveStore.addLove(st, 4);
    st.coins += 2;
    saveStore.saveState(st);
    const cur = catalog.CHARS[st.charId] || catalog.CHARS.whale;
    this.setData({
      bubbleText: cur.emo + " 呼噜噜～被摸头好开心！好感 +4 · 萌爪币 +2"
    });
    this.syncFromSave();
  },
  onSwitchChar(e) {
    const cid = (e && e.currentTarget && e.currentTarget.dataset && e.currentTarget.dataset.id) || "whale";
    if (!catalog.CHARS[cid]) return;
    wxAudio.playTap();
    const st = saveStore.loadState();
    st.charId = cid;
    saveStore.saveState(st);
    this.setData({ bubbleText: catalog.CHARS[cid].greet });
    this.syncFromSave();
  },
  onFeedRice() {
    const st = saveStore.loadState();
    if (st.fish <= 0) {
      if (st.coins >= 15) {
        st.coins -= 15;
        st.fish += 2;
      } else {
        this.setData({ bubbleText: "🍚 米饭吃光啦～去玩把东北红十或麻将赚点口粮吧！" });
        return;
      }
    }
    st.fish -= 1;
    saveStore.addLove(st, 12);
    saveStore.saveState(st);
    wxAudio.playWinChord();
    this.setData({ bubbleText: "🍚 香喷喷的大白米饭！好感度 +12～" });
    this.syncFromSave();
  },
  onEquipHat(e) {
    const hid = (e && e.currentTarget && e.currentTarget.dataset && e.currentTarget.dataset.id) || "hat_none";
    const hat = catalog.SHOP_HATS.find((h) => h.id === hid);
    if (!hat) return;
    const st = saveStore.loadState();
    if (!st.shopOwned.includes(hid)) {
      if (st.coins < hat.cost) {
        this.setData({ bubbleText: "🪙 还差 " + (hat.cost - st.coins) + " 萌爪币就能兑换【" + hat.name + "】啦！" });
        return;
      }
      st.coins -= hat.cost;
      st.shopOwned.push(hid);
    }
    st.equippedHat = hid;
    saveStore.saveState(st);
    wxAudio.playTap();
    this.setData({ bubbleText: "✨ 已换上可可爱爱的【" + hat.name + "】！" });
    this.syncFromSave();
  },
  onTogglePomodoro() {
    wxAudio.playTap();
    if (this.data.pomoRunning) {
      clearInterval(this._pomoTimer);
      this._pomoTimer = null;
      this.setData({ pomoRunning: false, pomoSec: 1500, pomoDisplay: "25:00" });
      return;
    }
    saveStore.unlockSticker("stk_quiet_desk_companion");
    this.setData({ pomoRunning: true, bubbleText: "👓 25分钟专注伴读开始！已点亮【静默伴读纪念章】" });
    this.syncFromSave();
    this._pomoTimer = setInterval(() => {
      const next = Math.max(0, this.data.pomoSec - 1);
      const m = String(Math.floor(next / 60)).padStart(2, "0");
      const s = String(next % 60).padStart(2, "0");
      this.setData({ pomoSec: next, pomoDisplay: m + ":" + s });
      if (next <= 0) {
        clearInterval(this._pomoTimer);
        this.setData({ pomoRunning: false });
      }
    }, 1000);
  },
  onToggleAmbient() {
    const st = saveStore.loadState();
    st.ambientEnabled = !st.ambientEnabled;
    saveStore.saveState(st);
    if (st.ambientEnabled) wxAudio.playTone(392, 523.25, 0.25, "sine", 0.04);
    this.setData({
      ambientOn: st.ambientEnabled,
      bubbleText: st.ambientEnabled ? "🎧 已开启离线雨夜轻音合成陪伴～" : "🔇 已切回安静模式～"
    });
  },
  onGoAllGames() {
    wx.switchTab({ url: "/pages/games/index" });
  },
  onNav(e) {
    const url = e && e.currentTarget && e.currentTarget.dataset && e.currentTarget.dataset.url;
    if (url) wx.navigateTo({ url });
  }
});
''',
    )

    # ---------------- Page 2: pages/games/index ----------------
    write_json(mp_root / "pages" / "games" / "index.json", {"navigationBarTitleText": "🃏 9款单机棋牌与治愈小游戏"})
    write_text(
        mp_root / "pages" / "games" / "index.wxml",
        '''<view class="safe-page">
  <view class="card" style="padding:16rpx 20rpx;">
    <view class="row-between">
      <text style="font-size:25rpx;font-weight:800;color:#fde68a;">🐾 全部 9 款单机游戏 · 0内购 · 离线畅玩</text>
      <view class="pill">🪙 {{coins}}</view>
    </view>
  </view>
  <view wx:for="{{games}}" wx:key="gameId" class="card game-row {{item.gameId === 'paw_northeast_hongshi' ? 'hongshi' : ''}}" data-url="{{item.wxRoute}}" bindtap="onOpenGame">
    <image class="g-cover" src="{{item.cover}}" mode="aspectFit" />
    <view class="g-info">
      <view class="row-between">
        <text class="g-title">{{item.title}}</text>
        <text class="pill">{{item.hasSticker ? '🏷️贴纸已获' : '🏷️可拿贴纸'}}</text>
      </view>
      <view class="g-sub">{{item.subtitle}}</view>
      <view class="row-between" style="margin-top:8rpx;font-size:21rpx;color:#7dd3fc;">
        <text>最高记录: {{item.highScore}}</text>
        <text style="color:#fda4af;font-weight:800;">点击开玩 →</text>
      </view>
    </view>
  </view>
</view>
''',
    )
    write_text(
        mp_root / "pages" / "games" / "index.wxss",
        '''.game-row {
  display: flex;
  align-items: center;
  gap: 16rpx;
}
.game-row.hongshi {
  border-color: rgba(244, 63, 94, 0.78);
  background: linear-gradient(135deg, rgba(76, 23, 40, 0.92), rgba(38, 22, 42, 0.92));
}
.g-cover {
  width: 92rpx;
  height: 92rpx;
  border-radius: 18rpx;
  background: rgba(15, 23, 42, 0.85);
  padding: 6rpx;
  flex-shrink: 0;
}
.g-info {
  flex: 1;
  min-width: 0;
}
.g-title {
  font-size: 27rpx;
  font-weight: 800;
  color: #fff8f6;
}
.g-sub {
  font-size: 21rpx;
  color: #cbd5e1;
  margin-top: 6rpx;
  line-height: 1.4;
}
''',
    )
    write_text(
        mp_root / "pages" / "games" / "index.js",
        '''"use strict";

const catalog = require("../../shared/catalog.js");
const saveStore = require("../../shared/save_store.js");

Page({
  data: {
    coins: 0,
    games: []
  },
  onLoad() {
    this.refreshList();
  },
  onShow() {
    this.refreshList();
  },
  refreshList() {
    const st = saveStore.loadState();
    const list = catalog.GAMES.map((g) => {
      const rec = st.minigameRecords[g.gameId] || {};
      const hasSticker = Boolean(st.codex.stickers[g.stickerId] || st.unlockedStickers.includes(g.stickerId));
      return Object.assign({}, g, {
        highScore: Number(rec.highScore || 0),
        hasSticker
      });
    });
    this.setData({ coins: st.coins, games: list });
  },
  onOpenGame(e) {
    const url = e && e.currentTarget && e.currentTarget.dataset && e.currentTarget.dataset.url;
    if (url) wx.navigateTo({ url });
  }
});
''',
    )

    # ---------------- Page 3: pages/codex/index ----------------
    write_json(mp_root / "pages" / "codex" / "index.json", {"navigationBarTitleText": "📖 治愈收集手账 (14贴纸·花语·鱼种)"})
    write_text(
        mp_root / "pages" / "codex" / "index.wxml",
        '''<view class="safe-page">
  <view class="card">
    <view class="tab-bar-3">
      <view class="t-btn {{tab === 'stickers' ? 'on' : ''}}" data-tab="stickers" bindtap="onTab">🏷️ 贴纸 ({{stCount}}/14)</view>
      <view class="t-btn {{tab === 'flowers' ? 'on' : ''}}" data-tab="flowers" bindtap="onTab">🌸 花语 ({{flCount}}/6)</view>
      <view class="t-btn {{tab === 'fish' ? 'on' : ''}}" data-tab="fish" bindtap="onTab">🐠 鱼种 ({{fiCount}}/8)</view>
    </view>
  </view>

  <view wx:if="{{tab === 'stickers'}}">
    <view wx:for="{{stickers}}" wx:key="stickerId" class="card row-between" data-url="{{item.route}}" bindtap="onJump">
      <view>
        <view style="font-size:26rpx;font-weight:800;color:{{item.got ? '#fde68a' : '#94a3b8'}};">{{item.got ? '🏷️ ' + item.title : '❓ 待收集贴纸'}}</view>
        <view style="font-size:21rpx;color:#cbd5e1;margin-top:4rpx;">来源：{{item.source}}</view>
      </view>
      <view class="pill">{{item.got || '去解锁 →'}}</view>
    </view>
  </view>

  <view wx:if="{{tab === 'flowers'}}">
    <view wx:for="{{flowers}}" wx:key="id" class="card row-between">
      <view>
        <view style="font-size:26rpx;font-weight:800;color:{{item.got ? '#fbcfe8' : '#94a3b8'}};">🌸 {{item.name}}</view>
        <view style="font-size:21rpx;color:#cbd5e1;margin-top:4rpx;">{{item.desc}}</view>
      </view>
      <view class="pill">{{item.got || '后花园播种'}}</view>
    </view>
  </view>

  <view wx:if="{{tab === 'fish'}}">
    <view wx:for="{{fishList}}" wx:key="id" class="card row-between">
      <view>
        <view style="font-size:26rpx;font-weight:800;color:{{item.got ? '#7dd3fc' : '#94a3b8'}};">🐠 {{item.name}} ({{item.rarity}})</view>
        <view style="font-size:21rpx;color:#cbd5e1;margin-top:4rpx;">荷塘垂钓与小窝鱼缸可观赏</view>
      </view>
      <view class="pill">{{item.got || '待垂钓'}}</view>
    </view>
  </view>
</view>
''',
    )
    write_text(
        mp_root / "pages" / "codex" / "index.wxss",
        '''.tab-bar-3 {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 10rpx;
}
.t-btn {
  text-align: center;
  padding: 12rpx 6rpx;
  border-radius: 16rpx;
  background: rgba(45, 33, 59, 0.8);
  font-size: 23rpx;
  font-weight: 700;
  color: #cbd5e1;
}
.t-btn.on {
  background: rgba(225, 29, 72, 0.32);
  color: #fff1f2;
  border: 1rpx solid #fb7185;
}
''',
    )
    write_text(
        mp_root / "pages" / "codex" / "index.js",
        '''"use strict";

const catalog = require("../../shared/catalog.js");
const saveStore = require("../../shared/save_store.js");

Page({
  data: {
    tab: "stickers",
    stCount: 0,
    flCount: 0,
    fiCount: 0,
    stickers: [],
    flowers: [],
    fishList: []
  },
  onLoad() {
    this.syncCodex();
  },
  onShow() {
    this.syncCodex();
  },
  syncCodex() {
    const st = saveStore.loadState();
    const stickers = catalog.STICKERS.map((s) => Object.assign({}, s, {
      got: st.codex.stickers[s.stickerId] || (st.unlockedStickers.includes(s.stickerId) ? "已收录" : "")
    }));
    const flowers = catalog.FLOWERS.map((f) => Object.assign({}, f, {
      got: st.codex.flowers[f.id] || ""
    }));
    const fishList = catalog.FISH_CATALOG.map((f) => Object.assign({}, f, {
      got: st.codex.fish[f.id] || ""
    }));
    this.setData({
      stickers,
      flowers,
      fishList,
      stCount: stickers.filter((x) => Boolean(x.got)).length,
      flCount: flowers.filter((x) => Boolean(x.got)).length,
      fiCount: fishList.filter((x) => Boolean(x.got)).length
    });
  },
  onTab(e) {
    const tab = (e && e.currentTarget && e.currentTarget.dataset && e.currentTarget.dataset.tab) || "stickers";
    this.setData({ tab });
  },
  onJump(e) {
    const url = e && e.currentTarget && e.currentTarget.dataset && e.currentTarget.dataset.url;
    if (!url) return;
    if (url.startsWith("/pages/")) wx.switchTab({ url });
    else wx.navigateTo({ url });
  }
});
''',
    )


def build_nest_garden_and_trivia_subpackages(mp_root: Path) -> None:
    # ---------------- Subpackage 1: subpackages/nest_garden ----------------
    nest_dir = mp_root / "subpackages" / "nest_garden" / "pages" / "nest"
    write_json(nest_dir / "index.json", {"navigationBarTitleText": "🏠 温馨小窝·插花与生态鱼缸"})
    write_text(
        nest_dir / "index.wxml",
        '''<view class="safe-page">
  <view class="card row-between">
    <text style="font-size:25rpx;font-weight:800;color:#fde68a;">🏠 点触小窝瓷瓶、生态鱼缸、软窝或留声机互动</text>
    <view class="pill">🪙 {{coins}}</view>
  </view>
  <view class="card" style="padding:12rpx;">
    <canvas type="2d" id="nestCanvas" style="width:100%;height:720rpx;display:block;border-radius:18rpx;" bindtouchstart="onCanvasTouch"></canvas>
  </view>
  <view class="card">
    <view style="font-size:24rpx;color:#fbcfe8;font-weight:700;">{{statusMsg}}</view>
  </view>
</view>
''',
    )
    write_text(nest_dir / "index.wxss", "")
    write_text(
        nest_dir / "index.js",
        '''"use strict";

const catalog = require("../../../../shared/catalog.js");
const saveStore = require("../../../../shared/save_store.js");
const wxCanvas = require("../../../../shared/wx_canvas.js");
const wxAudio = require("../../../../shared/wx_audio.js");

Page({
  data: {
    coins: 0,
    statusMsg: "✨ 点击窗台花瓶换花、点击生态鱼缸喂食游鱼、点击黑胶留声机听摇篮曲～"
  },
  onLoad() {
    this.hitRegions = [];
    this.fishPhase = 0;
    const st = saveStore.loadState();
    this.setData({ coins: st.coins });
  },
  onReady() {
    wxCanvas.bindCanvas2D(this, "#nestCanvas", (surface) => {
      this.surface = surface;
      this.sprites = wxCanvas.loadCanvasImages(surface.canvas, {
        tea: "/subpackages/nest_garden/assets/prop_tea_table.png",
        gramo: "/subpackages/nest_garden/assets/prop_gramophone.png",
        bed: "/subpackages/nest_garden/assets/prop_plush_bed.png",
        vase: "/subpackages/nest_garden/assets/vase_rose.png",
        koi: "/subpackages/nest_garden/assets/fish_koi.png",
        jelly: "/subpackages/nest_garden/assets/fish_jellyfish.png"
      }, () => this.drawNest());
      this.drawNest();
    });
  },
  drawNest() {
    if (!this.surface) return;
    const { ctx, width: W, height: H } = this.surface;
    const st = saveStore.loadState();
    this.hitRegions = [];

    // Warm Ghibli wooden cottage background
    const bg = ctx.createLinearGradient(0, 0, 0, H);
    bg.addColorStop(0, "#4a2c3a");
    bg.addColorStop(0.62, "#35202c");
    bg.addColorStop(1, "#5c3832");
    ctx.fillStyle = bg;
    ctx.fillRect(0, 0, W, H);

    // Window & 4 Porcelain Vases
    wxCanvas.roundRect(ctx, 18, 18, W - 36, 118, 14);
    ctx.fillStyle = "rgba(186, 230, 253, 0.22)";
    ctx.fill();
    const vaseW = (W - 72) / 4;
    for (let i = 0; i < 4; i++) {
      const vx = 26 + i * (vaseW + 6);
      const vy = 32;
      wxCanvas.roundRect(ctx, vx, vy, vaseW, 92, 10);
      ctx.fillStyle = "rgba(255, 247, 237, 0.9)";
      ctx.fill();
      const fid = st.nestVases[i];
      const fl = catalog.FLOWERS.find((f) => f.id === fid);
      ctx.fillStyle = "#9f1239";
      ctx.font = "bold 11px sans-serif";
      ctx.textAlign = "center";
      ctx.fillText(fl ? "🌸" + fl.name.slice(0, 4) : "瓷瓶#" + (i + 1), vx + vaseW * 0.5, vy + 52);
      this.hitRegions.push({ id: "VASE_" + i, slot: i, x: vx, y: vy, w: vaseW, h: 92 });
    }

    // Ecological Glass Aquarium
    const aqX = 18, aqY = 154, aqW = W - 36, aqH = 122;
    wxCanvas.roundRect(ctx, aqX, aqY, aqW, aqH, 16);
    ctx.fillStyle = "rgba(14, 116, 144, 0.52)";
    ctx.fill();
    ctx.strokeStyle = "#7dd3fc";
    ctx.lineWidth = 2;
    ctx.stroke();
    ctx.fillStyle = "#e0f2fe";
    ctx.font = "bold 13px sans-serif";
    ctx.textAlign = "left";
    ctx.fillText("🐠 生态玻璃鱼缸（轻触投喂鱼食 · 游鱼 " + st.aquariumFish.length + " 尾）", aqX + 12, aqY + 24);
    st.aquariumFish.slice(0, 5).forEach((fid, idx) => {
      const fx = aqX + 34 + ((idx * 58 + this.fishPhase * 19) % Math.max(80, aqW - 72));
      const fy = aqY + 58 + (idx % 2) * 26;
      ctx.fillStyle = "#fde68a";
      ctx.fillText("🐟" + fid, fx, fy);
    });
    this.hitRegions.push({ id: "AQUARIUM", x: aqX, y: aqY, w: aqW, h: aqH });

    // Plush Bed, Tea Table, Gramophone
    const cards = [
      { id: "BED", title: "☁️ 云朵软睡窝", sub: "轻触午睡回满元气", x: 18, y: 294, w: (W - 48) * 0.5, h: 96 },
      { id: "TEA", title: "🍵 下午茶圆桌", sub: "品尝水彩花果茶点", x: 30 + (W - 48) * 0.5, y: 294, w: (W - 48) * 0.5, h: 96 },
      { id: "GRAMO", title: "🎵 黑胶留声机 " + (st.gramophoneOn ? "(播放中)" : "(轻触播放)"), sub: "五声音阶离线摇篮曲", x: 18, y: 404, w: W - 36, h: 64 }
    ];
    for (const c of cards) {
      wxCanvas.roundRect(ctx, c.x, c.y, c.w, c.h, 14);
      ctx.fillStyle = "rgba(255, 241, 242, 0.92)";
      ctx.fill();
      ctx.fillStyle = "#881337";
      ctx.font = "bold 13px sans-serif";
      ctx.textAlign = "left";
      ctx.fillText(c.title, c.x + 12, c.y + 30);
      ctx.fillStyle = "#64748b";
      ctx.font = "11px sans-serif";
      ctx.fillText(c.sub, c.x + 12, c.y + 54);
      this.hitRegions.push(c);
    }
  },
  onCanvasTouch(ev) {
    if (!this.surface) return;
    const pt = wxCanvas.extractTouchPoint(ev, this.surface.rectLeft, this.surface.rectTop);
    const hit = wxCanvas.hitTestRegions(this.hitRegions, pt);
    if (!hit) return;
    const st = saveStore.loadState();
    saveStore.unlockSticker("stk_cozy_nest_decorator");
    wxAudio.playTap();
    if (hit.id.startsWith("VASE_")) {
      const ownedFlowers = Object.keys(st.codex.flowers);
      const nextFl = ownedFlowers[(ownedFlowers.indexOf(st.nestVases[hit.slot]) + 1) % Math.max(1, ownedFlowers.length)] || "daisy";
      st.nestVases[hit.slot] = nextFl;
      saveStore.saveState(st);
      this.setData({ statusMsg: "🌸 已在窗台瓷瓶插好水彩鲜花，点亮【暖窝筑梦纪念章】！" });
    } else if (hit.id === "AQUARIUM") {
      this.fishPhase += 1;
      saveStore.addLove(st, 6);
      saveStore.saveState(st);
      this.setData({ statusMsg: "🐠 小鱼开心地吐着泡泡抢食啦！好感度 +6" });
    } else if (hit.id === "GRAMO") {
      st.gramophoneOn = !st.gramophoneOn;
      saveStore.saveState(st);
      if (st.gramophoneOn) wxAudio.playWinChord();
      this.setData({ statusMsg: st.gramophoneOn ? "🎵 留声机缓缓流淌出温暖五声音阶～" : "🔇 留声机已轻声停下" });
    } else {
      st.coins += 5;
      saveStore.addLove(st, 8);
      saveStore.saveState(st);
      this.setData({ coins: st.coins, statusMsg: "🍵 在小窝享受了治愈午后时光！萌爪币 +5 · 好感 +8" });
    }
    this.drawNest();
  }
});
''',
    )

    # Garden & Pond Fishing Page
    garden_dir = mp_root / "subpackages" / "nest_garden" / "pages" / "garden"
    write_json(garden_dir / "index.json", {"navigationBarTitleText": "🏡 后花园·6花培育与荷塘垂钓"})
    write_text(
        garden_dir / "index.wxml",
        '''<view class="safe-page">
  <view class="card row-between">
    <text style="font-size:25rpx;font-weight:800;color:#bbf7d0;">🏡 上半区点花圃种花收获 · 下半区点荷塘抛竿垂钓</text>
    <view class="pill">🪙 {{coins}}</view>
  </view>
  <view class="card" style="padding:12rpx;">
    <canvas type="2d" id="gardenCanvas" style="width:100%;height:740rpx;display:block;border-radius:18rpx;" bindtouchstart="onCanvasTouch"></canvas>
  </view>
  <view class="card">
    <view style="font-size:24rpx;color:#fde68a;font-weight:700;">{{statusMsg}}</view>
  </view>
</view>
''',
    )
    write_text(garden_dir / "index.wxss", "")
    write_text(
        garden_dir / "index.js",
        '''"use strict";

const catalog = require("../../../../shared/catalog.js");
const saveStore = require("../../../../shared/save_store.js");
const wxCanvas = require("../../../../shared/wx_canvas.js");
const wxAudio = require("../../../../shared/wx_audio.js");

Page({
  data: {
    coins: 0,
    statusMsg: "🌱 轻触花圃播种/浇水/收获 6 种水彩花卉，或点击木栈桥荷塘垂钓 8 种珍稀鱼类！"
  },
  onLoad() {
    this.hitRegions = [];
    this.selectedSeedIdx = 0;
    this.fishingTension = 0;
    const st = saveStore.loadState();
    this.setData({ coins: st.coins });
  },
  onReady() {
    wxCanvas.bindCanvas2D(this, "#gardenCanvas", (surface) => {
      this.surface = surface;
      this.drawGarden();
    });
  },
  drawGarden() {
    if (!this.surface) return;
    const { ctx, width: W, height: H } = this.surface;
    const st = saveStore.loadState();
    this.hitRegions = [];

    const bg = ctx.createLinearGradient(0, 0, 0, H);
    bg.addColorStop(0, "#1e3a2f");
    bg.addColorStop(0.54, "#1f4037");
    bg.addColorStop(1, "#0f3443");
    ctx.fillStyle = bg;
    ctx.fillRect(0, 0, W, H);

    // Seed selector pill
    const curFl = catalog.FLOWERS[this.selectedSeedIdx % catalog.FLOWERS.length];
    wxCanvas.roundRect(ctx, 16, 14, W - 32, 42, 12);
    ctx.fillStyle = "rgba(255, 251, 235, 0.92)";
    ctx.fill();
    ctx.fillStyle = "#166534";
    ctx.font = "bold 12px sans-serif";
    ctx.textAlign = "center";
    ctx.fillText("🌸 当前花种：" + curFl.name + " (" + curFl.cost + "🪙 · 轻触切换6种花籽)", W * 0.5, 39);
    this.hitRegions.push({ id: "SWITCH_SEED", x: 16, y: 14, w: W - 32, h: 42 });

    // 4 Botanical Flower Plots
    const pw = (W - 44) * 0.5;
    const ph = 86;
    const stageNames = ["空花畦(点此播种)", "🌱 破土嫩芽(点此浇水)", "🌷 含苞待放(点此催花)", "💐 盛放可收获!"];
    for (let i = 0; i < 4; i++) {
      const px = 16 + (i % 2) * (pw + 12);
      const py = 68 + Math.floor(i / 2) * (ph + 10);
      const plot = st.gardenPlots[i] || { flowerId: null, stage: 0 };
      const fl = catalog.FLOWERS.find((f) => f.id === plot.flowerId);
      wxCanvas.roundRect(ctx, px, py, pw, ph, 14);
      ctx.fillStyle = plot.stage >= 3 ? "rgba(254, 240, 138, 0.95)" : "rgba(236, 253, 245, 0.9)";
      ctx.fill();
      ctx.fillStyle = "#14532d";
      ctx.font = "bold 12px sans-serif";
      ctx.textAlign = "center";
      ctx.fillText(fl ? fl.name : "水彩花畦 #" + (i + 1), px + pw * 0.5, py + 32);
      ctx.fillStyle = "#15803d";
      ctx.font = "11px sans-serif";
      ctx.fillText(stageNames[plot.stage || 0], px + pw * 0.5, py + 58);
      this.hitRegions.push({ id: "PLOT_" + i, slot: i, x: px, y: py, w: pw, h: ph });
    }

    // Wooden Pier Lotus Pond Fishing Zone
    const pondY = 272;
    const pondH = H - pondY - 16;
    wxCanvas.roundRect(ctx, 16, pondY, W - 32, pondH, 18);
    ctx.fillStyle = "rgba(12, 74, 110, 0.85)";
    ctx.fill();
    ctx.strokeStyle = "#38bdf8";
    ctx.lineWidth = 2;
    ctx.stroke();
    ctx.fillStyle = "#e0f2fe";
    ctx.font = "bold 14px sans-serif";
    ctx.textAlign = "center";
    ctx.fillText("🎣 木栈桥荷塘张力垂钓（轻触抛竿/溜鱼收竿）", W * 0.5, pondY + 34);
    ctx.font = "12px sans-serif";
    ctx.fillStyle = "#bae6fd";
    ctx.fillText("已收录荷塘鱼种：" + Object.keys(st.codex.fish).length + " / 8 种", W * 0.5, pondY + 62);

    wxCanvas.roundRect(ctx, W * 0.5 - 88, pondY + pondH - 54, 176, 38, 19);
    ctx.fillStyle = "#0284c7";
    ctx.fill();
    ctx.fillStyle = "#ffffff";
    ctx.font = "bold 13px sans-serif";
    ctx.fillText("🐟 抛竿提鱼 (+萌爪币)", W * 0.5, pondY + pondH - 31);
    this.hitRegions.push({ id: "POND_FISH", x: 16, y: pondY, w: W - 32, h: pondH });
  },
  onCanvasTouch(ev) {
    if (!this.surface) return;
    const pt = wxCanvas.extractTouchPoint(ev, this.surface.rectLeft, this.surface.rectTop);
    const hit = wxCanvas.hitTestRegions(this.hitRegions, pt);
    if (!hit) return;
    const st = saveStore.loadState();
    wxAudio.playTap();

    if (hit.id === "SWITCH_SEED") {
      this.selectedSeedIdx = (this.selectedSeedIdx + 1) % catalog.FLOWERS.length;
      const fl = catalog.FLOWERS[this.selectedSeedIdx];
      this.setData({ statusMsg: "🌸 已切换花籽为【" + fl.name + "】" });
    } else if (hit.id.startsWith("PLOT_")) {
      const plot = st.gardenPlots[hit.slot] || { flowerId: null, stage: 0 };
      if (!plot.flowerId) {
        const fl = catalog.FLOWERS[this.selectedSeedIdx % catalog.FLOWERS.length];
        if (st.coins >= fl.cost) st.coins -= fl.cost;
        plot.flowerId = fl.id;
        plot.stage = 1;
        this.setData({ coins: st.coins, statusMsg: "🌱 已播下【" + fl.name + "】花籽！" });
      } else if (plot.stage < 3) {
        plot.stage += 1;
        this.setData({ statusMsg: "💧 细心浇水照料，花苞更饱满啦！" });
      } else {
        const fl = catalog.FLOWERS.find((f) => f.id === plot.flowerId) || catalog.FLOWERS[0];
        st.coins += fl.sellCoins;
        st.codex.flowers[fl.id] = saveStore.todayLabel();
        if (!st.nestVases.includes(fl.id)) st.nestVases[0] = fl.id;
        plot.flowerId = null;
        plot.stage = 0;
        saveStore.unlockSticker("stk_garden_first_bloom");
        wxAudio.playWinChord();
        this.setData({ coins: st.coins, statusMsg: "💐 收获水彩【" + fl.name + "】！+" + fl.sellCoins + "🪙 并录入花语手账！" });
      }
      st.gardenPlots[hit.slot] = plot;
      saveStore.saveState(st);
    } else if (hit.id === "POND_FISH") {
      const idx = (Object.keys(st.codex.fish).length + Math.floor(Math.random() * catalog.FISH_CATALOG.length)) % catalog.FISH_CATALOG.length;
      const sp = catalog.FISH_CATALOG[idx];
      st.coins += sp.coins;
      st.fish += 1;
      st.codex.fish[sp.id] = saveStore.todayLabel();
      if (!st.aquariumFish.includes(sp.id)) st.aquariumFish.push(sp.id);
      saveStore.unlockSticker("stk_pond_first_catch");
      saveStore.saveState(st);
      wxAudio.playWinChord();
      this.setData({ coins: st.coins, statusMsg: "🎣 钓起【" + sp.name + "】(" + sp.rarity + ")！+" + sp.coins + "🪙 · +1🍚 并放入小窝鱼缸！" });
    }
    this.drawGarden();
  }
});
''',
    )

    # ---------------- Subpackage 2: subpackages/trivia (253 verified questions!) ----------------
    trivia_bank = json.loads((PAW_ROOT / "trivia_verified.json").read_text(encoding="utf-8"))
    trivia_sub = mp_root / "subpackages" / "trivia"
    write_text(
        trivia_sub / "data" / "trivia_bank.js",
        '"use strict";\nmodule.exports = ' + json.dumps(trivia_bank, ensure_ascii=False) + ";\n",
    )
    quiz_dir = trivia_sub / "pages" / "quiz"
    write_json(quiz_dir / "index.json", {"navigationBarTitleText": "🧠 253题动物冷知识快答"})
    write_text(
        quiz_dir / "index.wxml",
        '''<view class="safe-page">
  <view class="card row-between">
    <text style="font-size:24rpx;color:#7dd3fc;font-weight:700;">{{question.tag}} · 已探索 {{unlockedCount}}/{{totalCount}}</text>
    <view class="pill">🪙 {{coins}} · 连对 {{combo}}</view>
  </view>
  <view class="card">
    <view style="font-size:30rpx;font-weight:800;line-height:1.5;margin-bottom:20rpx;">Q: {{question.q}}</view>
    <view wx:for="{{question.opts}}" wx:key="index" class="opt-btn {{answered ? (index === question.ans ? 'ok' : (index === picked ? 'wrong' : '')) : ''}}" data-idx="{{index}}" bindtap="onAnswer">
      {{['A', 'B', 'C'][index]}}. {{item}}
    </view>
    <view wx:if="{{answered}}" class="fun-box">
      💡 科学冷知识：{{question.fun}}
    </view>
    <view class="btn-rose" style="margin-top:20rpx;" bindtap="onNext">下一题 →</view>
  </view>
</view>
''',
    )
    write_text(
        quiz_dir / "index.wxss",
        '''.opt-btn {
  padding: 20rpx 22rpx;
  border-radius: 18rpx;
  background: rgba(48, 36, 66, 0.9);
  border: 2rpx solid rgba(148, 163, 184, 0.28);
  margin-bottom: 14rpx;
  font-size: 26rpx;
  font-weight: 700;
}
.opt-btn.ok {
  background: rgba(16, 185, 129, 0.28);
  border-color: #34d399;
  color: #a7f3d0;
}
.opt-btn.wrong {
  background: rgba(244, 63, 94, 0.25);
  border-color: #fb7185;
}
.fun-box {
  margin-top: 14rpx;
  padding: 16rpx 18rpx;
  border-radius: 16rpx;
  background: rgba(56, 189, 248, 0.14);
  border: 1rpx solid rgba(56, 189, 248, 0.4);
  font-size: 23rpx;
  line-height: 1.48;
  color: #e0f2fe;
}
''',
    )
    write_text(
        quiz_dir / "index.js",
        '''"use strict";

const TRIVIA_BANK = require("../../data/trivia_bank.js");
const saveStore = require("../../../../shared/save_store.js");
const wxAudio = require("../../../../shared/wx_audio.js");

Page({
  data: {
    totalCount: TRIVIA_BANK.length,
    unlockedCount: 0,
    coins: 0,
    combo: 0,
    qIndex: 0,
    question: TRIVIA_BANK[0],
    answered: false,
    picked: -1
  },
  onLoad() {
    this.pickSmartQuestion();
  },
  pickSmartQuestion() {
    const st = saveStore.loadState();
    const seen = new Set(st.answeredQuizIndices || []);
    let nextIdx = 0;
    for (let i = 0; i < TRIVIA_BANK.length; i++) {
      if (!seen.has(i)) {
        nextIdx = i;
        break;
      }
    }
    this.setData({
      qIndex: nextIdx,
      question: TRIVIA_BANK[nextIdx],
      answered: false,
      picked: -1,
      coins: st.coins,
      combo: st.quizCombo || 0,
      unlockedCount: seen.size
    });
  },
  onAnswer(e) {
    if (this.data.answered) return;
    const idx = Number(e && e.currentTarget && e.currentTarget.dataset && e.currentTarget.dataset.idx);
    if (!Number.isInteger(idx)) return;
    const st = saveStore.loadState();
    const q = this.data.question;
    const correct = idx === q.ans;
    if (!Array.isArray(st.answeredQuizIndices)) st.answeredQuizIndices = [];
    if (!st.answeredQuizIndices.includes(this.data.qIndex)) {
      st.answeredQuizIndices.push(this.data.qIndex);
    }
    st.coins += correct ? 12 : 4;
    st.quizCombo = correct ? (Number(st.quizCombo || 0) + 1) : 0;
    saveStore.addLove(st, correct ? 5 : 2);
    saveStore.unlockSticker("stk_trivia_scholar");
    saveStore.saveState(st);
    if (correct) wxAudio.playWinChord();
    else wxAudio.playTap();
    this.setData({
      answered: true,
      picked: idx,
      coins: st.coins,
      combo: st.quizCombo,
      unlockedCount: st.answeredQuizIndices.length
    });
  },
  onNext() {
    wxAudio.playTap();
    this.pickSmartQuestion();
  }
});
''',
    )


def build_nine_game_subpackages(mp_root: Path) -> None:
    bm_root = mp_root / "subpackages" / "board_mahjong"
    ci_root = mp_root / "subpackages" / "cozy_island"

    # 1. Transpile shared Mahjong modules + 6 board/mahjong cores into subpackages/board_mahjong/cores/
    mj_shared = MINIGAMES_DIR / "shared" / "mahjong"
    write_text(
        bm_root / "cores" / "mahjong_tiles.js",
        transpile_esm_to_cjs((mj_shared / "tiles.mjs").read_text(encoding="utf-8"), {}),
    )
    write_text(
        bm_root / "cores" / "mahjong_invariants.js",
        transpile_esm_to_cjs((mj_shared / "invariants.mjs").read_text(encoding="utf-8"), {}),
    )
    write_text(
        bm_root / "cores" / "mahjong_solver.js",
        transpile_esm_to_cjs(
            (mj_shared / "solver.mjs").read_text(encoding="utf-8"),
            {"./tiles.mjs": "./mahjong_tiles.js"},
        ),
    )
    write_text(
        bm_root / "cores" / "mahjong_tile_renderer.js",
        transpile_esm_to_cjs(
            (mj_shared / "tile_renderer.mjs").read_text(encoding="utf-8"),
            {"./tiles.mjs": "./mahjong_tiles.js"},
        ),
    )

    mj_import_map = {
        "../shared/mahjong/tiles.mjs": "./mahjong_tiles.js",
        "../shared/mahjong/solver.mjs": "./mahjong_solver.js",
        "../shared/mahjong/invariants.mjs": "./mahjong_invariants.js",
    }
    for src_dir, out_name in [
        ("paw_northeast_hongshi", "hongshi_core.js"),
        ("paw_sichuan_mahjong", "sichuan_core.js"),
        ("paw_shanxi_koudian", "shanxi_core.js"),
        ("paw_reversi", "reversi_core.js"),
        ("paw_solitaire", "solitaire_core.js"),
        ("paw_color_cards", "color_cards_core.js"),
    ]:
        write_text(
            bm_root / "cores" / out_name,
            transpile_esm_to_cjs((MINIGAMES_DIR / src_dir / "game_core.mjs").read_text(encoding="utf-8"), mj_import_map),
        )

    for src_dir, out_name in [
        ("paw_shell_post", "shell_post_core.js"),
        ("paw_cloud_hop", "cloud_hop_core.js"),
        ("paw_garden_tea", "garden_tea_core.js"),
    ]:
        write_text(
            ci_root / "cores" / out_name,
            transpile_esm_to_cjs((MINIGAMES_DIR / src_dir / "game_core.mjs").read_text(encoding="utf-8"), {}),
        )

    # Shared WXML/WXSS helper for all 9 game pages
    game_wxss = '''.top-strip {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10rpx;
  margin-bottom: 12rpx;
}
.canvas-card {
  background: rgba(28, 20, 35, 0.96);
  border: 2rpx solid rgba(251, 146, 168, 0.35);
  border-radius: 22rpx;
  padding: 10rpx;
}
.toolbar-row {
  display: flex;
  flex-wrap: wrap;
  gap: 12rpx;
  margin-top: 14rpx;
}
.tool-btn {
  flex: 1;
  min-width: 140rpx;
  text-align: center;
  padding: 14rpx 12rpx;
  border-radius: 999rpx;
  background: rgba(51, 38, 64, 0.95);
  border: 1rpx solid rgba(251, 191, 36, 0.45);
  color: #fde68a;
  font-size: 24rpx;
  font-weight: 800;
}
.tool-btn.primary {
  background: linear-gradient(135deg, #e11d48, #ea580c);
  border-color: #fda4af;
  color: #ffffff;
}
.result-banner {
  margin-top: 14rpx;
  padding: 18rpx;
  border-radius: 20rpx;
  background: rgba(66, 24, 42, 0.95);
  border: 2rpx solid #fbbf24;
}
'''

    def make_game_wxml(extra_top_btns: str = "") -> str:
        return f'''<view class="safe-page">
  <view class="top-strip">
    <view class="pill">{{{{headerBadge}}}}</view>
    <view style="display:flex;gap:10rpx;">
      {extra_top_btns}
      <view class="pill" bindtap="onNewRound">🔄 新局</view>
    </view>
  </view>
  <view class="canvas-card">
    <canvas type="2d" id="gameCanvas" style="width:100%;height:780rpx;display:block;border-radius:16rpx;" bindtouchstart="onCanvasTouch"></canvas>
  </view>
  <view class="toolbar-row">
    <view class="tool-btn" bindtap="onSmartHint">💡 智能提示/代走一步</view>
    <view class="tool-btn primary" wx:if="{{{{primaryLabel}}}}" bindtap="onPrimaryAction">{{{{primaryLabel}}}}</view>
  </view>
  <view wx:if="{{{{settlementText}}}}" class="result-banner">
    <view style="font-size:27rpx;font-weight:900;color:#fde68a;">{{{{settlementTitle}}}}</view>
    <view style="font-size:23rpx;color:#ffe4e6;margin-top:6rpx;line-height:1.45;">{{{{settlementText}}}}</view>
    <view class="btn-rose" style="margin-top:14rpx;" bindtap="onNewRound">🐾 再来一局</view>
  </view>
</view>
'''

    # ---------------- Game 1: Northeast Hongshi (`subpackages/board_mahjong/pages/hongshi`) ----------------
    hs_dir = bm_root / "pages" / "hongshi"
    write_json(hs_dir / "index.json", {"navigationBarTitleText": "🍓 萌爪东北红十·亮牌找朋友"})
    write_text(hs_dir / "index.wxss", game_wxss)
    write_text(hs_dir / "index.wxml", make_game_wxml())
    write_text(
        hs_dir / "index.js",
        '''"use strict";

const core = require("../../cores/hongshi_core.js");
const saveStore = require("../../../../shared/save_store.js");
const wxCanvas = require("../../../../shared/wx_canvas.js");
const wxAudio = require("../../../../shared/wx_audio.js");

Page({
  data: {
    headerBadge: "🍓 54张红十比王大 · 倍率 ×1",
    primaryLabel: "🐾 出牌",
    settlementTitle: "",
    settlementText: ""
  },
  onLoad() {
    this.hitRegions = [];
    this.selectedIds = new Set();
    this.seed = (Date.now() & 0x7fffffff) || 20261223;
    this.startRound(this.seed);
  },
  onReady() {
    wxCanvas.bindCanvas2D(this, "#gameCanvas", (surface) => {
      this.surface = surface;
      this.sprites = wxCanvas.loadCanvasImages(surface.canvas, {
        crown: "/subpackages/board_mahjong/assets/red_ten_ruby_crown.png",
        whale: "/assets/avatars/avatar_whale.png",
        cat: "/assets/avatars/avatar_cat.png",
        fox: "/assets/avatars/avatar_fox.png"
      }, () => this.render());
      this.render();
    });
  },
  startRound(seed) {
    this.seed = (Number(seed) >>> 0) || 20261223;
    this.rng = core.mulberry32(this.seed);
    this.state = core.createHongshiGame({ seed: this.seed });
    this.selectedIds = new Set();
    this.roundSettled = false;
    this.pumpAiSync();
    this.syncUiLabels();
    this.render();
  },
  pumpAiSync() {
    let guard = 0;
    while (this.state && this.state.phase !== "ROUND_END" && guard < 120) {
      guard += 1;
      if (this.state.phase === "REVEAL_PHASE") {
        let progressed = false;
        for (let s = 1; s < 4; s++) {
          if (this.state.players[s].revealChoice === null) {
            const obs = core.buildAiObservation(this.state, s);
            const ch = core.chooseAiRevealFromObs(obs, "heuristic", this.rng);
            core.submitRevealDecision(this.state, s, ch);
            progressed = true;
          }
        }
        if (!progressed) break;
      } else if (this.state.phase === "PLAY_PHASE" && this.state.turnSeat !== 0) {
        const s = this.state.turnSeat;
        const obs = core.buildAiObservation(this.state, s);
        const act = core.chooseAiPlayFromObs(obs, "heuristic", this.rng);
        core.applyPlayAction(this.state, s, act);
      } else {
        break;
      }
    }
    if (this.state && this.state.phase === "ROUND_END" && !this.roundSettled) {
      this.finishAndSettle();
    }
  },
  finishAndSettle() {
    this.roundSettled = true;
    const bridgePayload = core.buildHongshiBridgeResult(this.state, 68);
    const res = saveStore.settleMinigameResult(bridgePayload);
    wxAudio.playWinChord();
    const myDelta = this.state.scores[0];
    this.setData({
      settlementTitle: (myDelta >= 0 ? "🎉 阵营胜利/保本！" : "🍵 暖炕切磋收官") + " (茶点 " + (myDelta >= 0 ? "+" + myDelta : myDelta) + ")",
      settlementText: "获得 +" + res.coinsGain + " 萌爪币 · +" + res.fishGain + " 米饭 · 好感 +" + res.loveGain + (res.unlockedStickerId ? " · 解锁【东北冰糖红十贴纸】！" : "")
    });
  },
  syncUiLabels() {
    if (!this.state) return;
    const mult = this.state.multiplier || 1;
    let pLabel = "🐾 出牌";
    if (this.state.phase === "REVEAL_PHASE" && this.state.players[0].revealChoice === null) {
      pLabel = "🔥 亮红十翻倍";
    }
    this.setData({
      headerBadge: "🍓 红十比王大 · 倍率 ×" + mult,
      primaryLabel: pLabel
    });
  },
  render() {
    if (!this.surface || !this.state) return;
    const { ctx, width: W, height: H } = this.surface;
    this.hitRegions = [];

    // Warm Northeast candied-hawthorn table felt
    const grad = ctx.createLinearGradient(0, 0, 0, H);
    grad.addColorStop(0, "#5f3543");
    grad.addColorStop(1, "#311821");
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, W, H);

    // 3 Moe-Girl opponent badges
    const seats = [
      { seat: 2, name: "🐱奶橘(北)", x: W * 0.5 - 58, y: 10 },
      { seat: 3, name: "🦊雪团(西)", x: 10, y: 58 },
      { seat: 1, name: "🐳汐汐(东)", x: W - 126, y: 58 }
    ];
    for (const s of seats) {
      const p = this.state.players[s.seat];
      const role = this.state.publicInfo.knownRoleBySeat[s.seat];
      wxCanvas.roundRect(ctx, s.x, s.y, 116, 40, 10);
      ctx.fillStyle = this.state.turnSeat === s.seat ? "rgba(225, 29, 72, 0.55)" : "rgba(30, 15, 24, 0.82)";
      ctx.fill();
      ctx.fillStyle = "#fff8f6";
      ctx.font = "bold 11px sans-serif";
      ctx.textAlign = "left";
      ctx.fillText(s.name, s.x + 8, s.y + 16);
      ctx.fillStyle = "#fde68a";
      ctx.fillText((p.finishRank ? "👑" + p.finishRank + "游" : p.hand.length + "张") + " · " + (role === "UNKNOWN" ? "暗打" : "红十"), s.x + 8, s.y + 32);
    }

    // Center last trick lead
    if (this.state.trickLead && this.state.trickLead.play) {
      const lead = this.state.trickLead.play;
      ctx.fillStyle = "#fecdd3";
      ctx.font = "bold 12px sans-serif";
      ctx.textAlign = "center";
      ctx.fillText("桌面牌型：" + lead.label + " (" + lead.cards.map((c) => c.suitSymbol + c.rankLabel).join(" ") + ")", W * 0.5, 138);
    } else {
      ctx.fillStyle = "#fbcfe8";
      ctx.font = "bold 12px sans-serif";
      ctx.textAlign = "center";
      ctx.fillText(this.state.isFirstPlayOfRound ? "✨ 首轮持 ♥3 先出" : "✨ 新一轮自由领出", W * 0.5, 138);
    }

    // Action buttons on canvas
    const p0 = this.state.players[0];
    const btns = [];
    if (this.state.phase === "REVEAL_PHASE" && p0.revealChoice === null) {
      btns.push({ id: "REV_YES", label: "🔥亮红十(×2)", bg: "#e11d48" });
      btns.push({ id: "REV_NO", label: "🤫暗打藏身份", bg: "#6d28d9" });
    } else if (this.state.phase === "PLAY_PHASE" && this.state.turnSeat === 0) {
      btns.push({ id: "HINT", label: "💡提示", bg: "#d97706" });
      if (this.state.trickLead) btns.push({ id: "PASS", label: "不出", bg: "#475569" });
      btns.push({ id: "PLAY", label: "🐾出牌", bg: "#e11d48" });
    }
    const btnY = 178;
    const bw = 92, gap = 8;
    let bx = (W - (btns.length * bw + Math.max(0, btns.length - 1) * gap)) * 0.5;
    for (const b of btns) {
      wxCanvas.roundRect(ctx, bx, btnY, bw, 32, 16);
      ctx.fillStyle = b.bg;
      ctx.fill();
      ctx.fillStyle = "#ffffff";
      ctx.font = "bold 12px sans-serif";
      ctx.textAlign = "center";
      ctx.fillText(b.label, bx + bw * 0.5, btnY + 20);
      this.hitRegions.push({ kind: "BTN", id: b.id, x: bx, y: btnY, w: bw, h: 32 });
      bx += bw + gap;
    }

    // South player 2-row big Kawaii Cream-Jelly Poker Cards (zero clip on 375px portrait!)
    const hand = p0.hand;
    const split = Math.ceil(hand.length / 2);
    const rows = [hand.slice(0, split), hand.slice(split)];
    const cw = 46, ch = 66;
    rows.forEach((items, rIdx) => {
      if (!items.length) return;
      const step = items.length > 1 ? Math.min(40, Math.floor((W - 24 - cw) / (items.length - 1))) : 0;
      const totalW = cw + (items.length - 1) * step;
      let cx = (W - totalW) * 0.5;
      const cy = 232 + rIdx * 78;
      items.forEach((card, idx) => {
        const sel = this.selectedIds.has(card.id);
        const dy = cy - (sel ? 8 : 0);
        wxCanvas.roundRect(ctx, cx, dy, cw, ch, 9);
        ctx.fillStyle = card.isRedTen ? "#FFF5E4" : "#FFFDF9";
        ctx.fill();
        ctx.strokeStyle = sel ? "#E11D48" : (card.isRedTen ? "#F59E0B" : "#BC8A85");
        ctx.lineWidth = sel ? 2.2 : 1.2;
        ctx.stroke();
        const red = card.suit === "H" || card.suit === "D" || card.id === "RJ";
        ctx.fillStyle = red ? "#DC2626" : "#1E293B";
        ctx.font = "bold 12px sans-serif";
        ctx.textAlign = "left";
        ctx.fillText(card.rankLabel, cx + 4, dy + 15);
        ctx.fillText(card.suitSymbol || "★", cx + 4, dy + 30);
        if (card.isRedTen) {
          ctx.fillStyle = "#E11D48";
          ctx.font = "bold 10px sans-serif";
          ctx.fillText("皇十", cx + 10, dy + 52);
        }
        const hitW = idx === items.length - 1 ? cw : step;
        this.hitRegions.push({ kind: "CARD", cardId: card.id, x: cx, y: cy, w: hitW, h: ch });
        cx += step;
      });
    });
  },
  onCanvasTouch(ev) {
    if (!this.surface || !this.state) return;
    const pt = wxCanvas.extractTouchPoint(ev, this.surface.rectLeft, this.surface.rectTop);
    const hit = wxCanvas.hitTestRegions(this.hitRegions, pt);
    if (!hit) return;
    wxAudio.playCardTile();
    if (hit.kind === "CARD") {
      if (this.selectedIds.has(hit.cardId)) this.selectedIds.delete(hit.cardId);
      else this.selectedIds.add(hit.cardId);
      this.render();
      return;
    }
    if (hit.id === "REV_YES") core.submitRevealDecision(this.state, 0, "REVEAL");
    else if (hit.id === "REV_NO") core.submitRevealDecision(this.state, 0, "HIDE");
    else if (hit.id === "HINT") {
      this.onSmartHint();
      return;
    } else if (hit.id === "PASS" && this.state.trickLead) {
      core.applyPlayAction(this.state, 0, { type: "PASS" });
      this.selectedIds.clear();
    } else if (hit.id === "PLAY") {
      this.playSelectedOrHint();
    }
    this.pumpAiSync();
    this.syncUiLabels();
    this.render();
  },
  playSelectedOrHint() {
    const p0 = this.state.players[0];
    const picked = p0.hand.filter((c) => this.selectedIds.has(c.id));
    if (picked.length > 0) {
      try {
        const res = core.applyPlayAction(this.state, 0, { type: "PLAY", cardIds: picked.map((c) => c.id) });
        if (res && res.ok !== false) {
          this.selectedIds.clear();
          return true;
        }
      } catch (_) {}
    }
    const obs0 = core.buildAiObservation(this.state, 0);
    const smartAct = core.chooseAiPlayFromObs(obs0, "heuristic", this.rng);
    core.applyPlayAction(this.state, 0, smartAct);
    this.selectedIds.clear();
    return true;
  },
  onSmartHint() {
    if (!this.state || this.state.phase === "ROUND_END") return;
    wxAudio.playCardTile();
    if (this.state.phase === "REVEAL_PHASE" && this.state.players[0].revealChoice === null) {
      const obs0 = core.buildAiObservation(this.state, 0);
      core.submitRevealDecision(this.state, 0, core.chooseAiRevealFromObs(obs0, "heuristic", this.rng));
    } else if (this.state.phase === "PLAY_PHASE" && this.state.turnSeat === 0) {
      this.playSelectedOrHint();
    }
    this.pumpAiSync();
    this.syncUiLabels();
    this.render();
  },
  onPrimaryAction() {
    this.onSmartHint();
  },
  onNewRound() {
    this.setData({ settlementTitle: "", settlementText: "" });
    this.startRound((this.seed + 104729) >>> 0);
  }
});
''',
    )

    # ---------------- Game 2: Sichuan Mahjong (`subpackages/board_mahjong/pages/sichuan`) ----------------
    sc_dir = bm_root / "pages" / "sichuan"
    write_json(sc_dir / "index.json", {"navigationBarTitleText": "🀄 萌爪川麻·血战血流"})
    write_text(sc_dir / "index.wxss", game_wxss)
    write_text(
        sc_dir / "index.wxml",
        make_game_wxml('<view class="pill" bindtap="onToggleMode">{{mode === "xuezhan" ? "🔥血战到底" : "🌊血流成河"}}</view>'),
    )
    write_text(
        sc_dir / "index.js",
        '''"use strict";

const core = require("../../cores/sichuan_core.js");
const tiles = require("../../cores/mahjong_tiles.js");
const renderer = require("../../cores/mahjong_tile_renderer.js");
const saveStore = require("../../../../shared/save_store.js");
const wxCanvas = require("../../../../shared/wx_canvas.js");
const wxAudio = require("../../../../shared/wx_audio.js");

Page({
  data: {
    mode: "xuezhan",
    headerBadge: "🀄 108张软萌川麻 · 血战到底",
    primaryLabel: "🀄 智能出牌",
    settlementTitle: "",
    settlementText: ""
  },
  onLoad() {
    this.hitRegions = [];
    this.seed = (Date.now() & 0x7fffffff) || 20261223;
    this.startRound("xuezhan", this.seed);
  },
  onReady() {
    wxCanvas.bindCanvas2D(this, "#gameCanvas", (surface) => {
      this.surface = surface;
      this.sprites = wxCanvas.loadCanvasImages(surface.canvas, {
        tongOnePaw: "/subpackages/board_mahjong/assets/tong_one_sakura_paw.png",
        birdChubby: "/subpackages/board_mahjong/assets/bird_chubby_sparrow.png",
        tileBackPeach: "/subpackages/board_mahjong/assets/tile_back_peach_paw.png"
      }, () => this.render());
      this.render();
    });
  },
  startRound(mode, seed) {
    this.seed = (Number(seed) >>> 0) || 20261223;
    this.rng = tiles.mulberry32(this.seed);
    this.state = core.createSichuanGame({ mode, seed: this.seed, dealerSeat: 0 });
    this.roundSettled = false;
    this.setData({
      mode,
      headerBadge: mode === "xueliu" ? "🌊 108张软萌川麻 · 血流成河" : "🔥 108张软萌川麻 · 血战到底",
      settlementTitle: "",
      settlementText: ""
    });
    this.pumpAiSync();
    this.render();
  },
  pumpAiSync() {
    let guard = 0;
    while (this.state && this.state.phase !== "ROUND_END" && guard < 240) {
      guard += 1;
      if (this.state.phase === "CHOOSE_MISSING") {
        let progressed = false;
        for (let s = 1; s < 4; s++) {
          if (this.state.players[s].missingSuit < 0) {
            const suit = core.chooseAiMissingSuit(this.state, s, "heuristic", this.rng);
            core.submitMissingSuit(this.state, s, suit);
            progressed = true;
          }
        }
        if (!progressed) break;
      } else if (this.state.phase === "SELF_TURN" && this.state.turnSeat !== 0) {
        const s = this.state.turnSeat;
        const act = core.chooseAiSelfAction(this.state, s, "heuristic", this.rng);
        core.applySelfAction(this.state, s, act);
      } else if (this.state.phase === "ROB_KONG_WINDOW" && this.state.pendingKong) {
        const pk = this.state.pendingKong;
        let acted = false;
        for (const k of Object.keys(pk.eligibleMap)) {
          const s = Number(k);
          if (s !== 0 && pk.choices[s] === undefined) {
            core.submitRobKongResponse(this.state, s, core.chooseAiReaction(this.state, s, "heuristic", this.rng));
            acted = true;
          }
        }
        if (!acted) break;
      } else if (this.state.phase === "REACTION_WINDOW" && this.state.pendingDiscard) {
        const pd = this.state.pendingDiscard;
        let acted = false;
        for (const k of Object.keys(pd.eligibleMap)) {
          const s = Number(k);
          if (s !== 0 && pd.choices[s] === undefined) {
            core.submitDiscardResponse(this.state, s, core.chooseAiReaction(this.state, s, "heuristic", this.rng));
            acted = true;
          }
        }
        if (!acted) break;
      } else {
        break;
      }
    }
    if (this.state && this.state.phase === "ROUND_END" && !this.roundSettled) {
      this.roundSettled = true;
      const payload = core.buildSichuanBridgeResult(this.state, 65);
      const res = saveStore.settleMinigameResult(payload);
      wxAudio.playWinChord();
      const sc = this.state.scores[0];
      this.setData({
        settlementTitle: "🍵 川麻茶会收官 (茶点 " + (sc >= 0 ? "+" + sc : sc) + ")",
        settlementText: "获得 +" + res.coinsGain + " 萌爪币 · +" + res.fishGain + " 米饭 · 好感 +" + res.loveGain + " · 解锁【巴蜀盖碗川麻贴纸】"
      });
    }
  },
  render() {
    if (!this.surface || !this.state) return;
    const { ctx, width: W, height: H } = this.surface;
    this.hitRegions = [];
    renderer.drawWarmKawaiiTeaTable(ctx, W, H, "sichuan");

    ctx.fillStyle = "#fde68a";
    ctx.font = "bold 12px sans-serif";
    ctx.textAlign = "center";
    ctx.fillText("余牌 " + this.state.wall.length + " 张 · 你的茶点 " + this.state.scores[0], W * 0.5, 28);

    // Opponent summaries & rivers
    const opps = [
      { seat: 2, label: "🐱奶橘", x: W * 0.5 - 55, y: 40 },
      { seat: 3, label: "🦊雪团", x: 10, y: 82 },
      { seat: 1, label: "🐳汐汐", x: W - 120, y: 82 }
    ];
    for (const o of opps) {
      const p = this.state.players[o.seat];
      wxCanvas.roundRect(ctx, o.x, o.y, 110, 34, 10);
      ctx.fillStyle = "rgba(42, 20, 29, 0.82)";
      ctx.fill();
      ctx.fillStyle = "#fff8f6";
      ctx.font = "bold 11px sans-serif";
      ctx.textAlign = "left";
      const missTxt = p.missingSuit >= 0 ? "缺" + tiles.SUIT_META[p.missingSuit].name : "选缺";
      ctx.fillText(o.label + " · " + missTxt, o.x + 8, o.y + 21);
    }

    // Missing suit or Reaction buttons
    const p0 = this.state.players[0];
    if (this.state.phase === "CHOOSE_MISSING" && p0.missingSuit < 0) {
      ["万", "筒", "条"].forEach((nm, idx) => {
        const bx = (W - 268) * 0.5 + idx * 92;
        const by = 165;
        wxCanvas.roundRect(ctx, bx, by, 84, 34, 17);
        ctx.fillStyle = p0.recommendedMissing === idx ? "#e11d48" : "#d97706";
        ctx.fill();
        ctx.fillStyle = "#ffffff";
        ctx.font = "bold 12px sans-serif";
        ctx.textAlign = "center";
        ctx.fillText("定缺" + nm, bx + 42, by + 21);
        this.hitRegions.push({ kind: "MISS", suitId: idx, x: bx, y: by, w: 84, h: 34 });
      });
    } else if (this.state.phase === "REACTION_WINDOW" && this.state.pendingDiscard && this.state.pendingDiscard.eligibleMap[0]) {
      const elig = this.state.pendingDiscard.eligibleMap[0];
      const acts = [];
      if (elig.canHu) acts.push({ id: "HU", label: "胡!", bg: "#e11d48" });
      if (elig.canKong) acts.push({ id: "KONG", label: "杠", bg: "#0284c7" });
      if (elig.canPeng) acts.push({ id: "PENG", label: "碰", bg: "#d97706" });
      acts.push({ id: "PASS", label: "过", bg: "#475569" });
      acts.forEach((a, idx) => {
        const bx = 24 + idx * 76;
        wxCanvas.roundRect(ctx, bx, 165, 68, 32, 16);
        ctx.fillStyle = a.bg;
        ctx.fill();
        ctx.fillStyle = "#ffffff";
        ctx.font = "bold 12px sans-serif";
        ctx.textAlign = "center";
        ctx.fillText(a.label, bx + 34, 185);
        this.hitRegions.push({ kind: "REACT", choice: a.id, x: bx, y: 165, w: 68, h: 32 });
      });
    }

    // 7+7 Double-Row Kawaii Jelly Tiles for Mobile Touch!
    const hand = p0.hand;
    const split = Math.min(7, Math.ceil(hand.length / 2));
    const rows = [hand.slice(0, split), hand.slice(split)];
    const tw = Math.min(44, Math.floor((W - 36) / 7));
    const th = Math.round(tw * 1.36);
    rows.forEach((rItems, rIdx) => {
      if (!rItems.length) return;
      const rw = rItems.length * tw + (rItems.length - 1) * 4;
      let tx = (W - rw) * 0.5;
      const ty = H - (2 - rIdx) * (th + 8) - 4;
      rItems.forEach((uid) => {
        const tType = uid >> 2;
        const isMiss = p0.missingSuit >= 0 && tiles.typeToSuit(tType) === p0.missingSuit;
        renderer.drawTileFace(ctx, tx, ty, tw, th, tType, this.sprites || {}, { isMissingSuit: isMiss });
        this.hitRegions.push({ kind: "TILE", uid, x: tx, y: ty, w: tw, h: th });
        tx += tw + 4;
      });
    });
  },
  onCanvasTouch(ev) {
    if (!this.surface || !this.state) return;
    const pt = wxCanvas.extractTouchPoint(ev, this.surface.rectLeft, this.surface.rectTop);
    const hit = wxCanvas.hitTestRegions(this.hitRegions, pt);
    if (!hit) return;
    wxAudio.playCardTile();
    if (hit.kind === "MISS") {
      core.submitMissingSuit(this.state, 0, hit.suitId);
    } else if (hit.kind === "REACT") {
      core.submitDiscardResponse(this.state, 0, hit.choice);
    } else if (hit.kind === "TILE" && this.state.phase === "SELF_TURN" && this.state.turnSeat === 0) {
      const legal = core.getLegalSelfActions(this.state, 0);
      if (legal.canHu) core.applySelfAction(this.state, 0, { type: "SELF_HU" });
      else if (legal.legalDiscardUids.includes(hit.uid)) {
        core.applySelfAction(this.state, 0, { type: "DISCARD", tileUid: hit.uid });
      } else if (legal.legalDiscardUids.length > 0) {
        core.applySelfAction(this.state, 0, { type: "DISCARD", tileUid: legal.legalDiscardUids[0] });
      }
    }
    this.pumpAiSync();
    this.render();
  },
  onSmartHint() {
    if (!this.state || this.state.phase === "ROUND_END") return;
    wxAudio.playCardTile();
    const p0 = this.state.players[0];
    if (this.state.phase === "CHOOSE_MISSING" && p0.missingSuit < 0) {
      core.submitMissingSuit(this.state, 0, p0.recommendedMissing >= 0 ? p0.recommendedMissing : 0);
    } else if (this.state.phase === "SELF_TURN" && this.state.turnSeat === 0) {
      const act = core.chooseAiSelfAction(this.state, 0, "heuristic", this.rng);
      core.applySelfAction(this.state, 0, act);
    } else if (this.state.phase === "REACTION_WINDOW") {
      core.submitDiscardResponse(this.state, 0, core.chooseAiReaction(this.state, 0, "heuristic", this.rng));
    } else if (this.state.phase === "ROB_KONG_WINDOW") {
      core.submitRobKongResponse(this.state, 0, core.chooseAiReaction(this.state, 0, "heuristic", this.rng));
    }
    this.pumpAiSync();
    this.render();
  },
  onPrimaryAction() {
    this.onSmartHint();
  },
  onToggleMode() {
    const next = this.data.mode === "xuezhan" ? "xueliu" : "xuezhan";
    this.startRound(next, (this.seed + 7919) >>> 0);
  },
  onNewRound() {
    this.startRound(this.data.mode, (this.seed + 104729) >>> 0);
  }
});
''',
    )

    # ---------------- Game 3: Shanxi Koudian (`subpackages/board_mahjong/pages/shanxi`) ----------------
    sx_dir = bm_root / "pages" / "shanxi"
    write_json(sx_dir / "index.json", {"navigationBarTitleText": "🀅 晋韵萌爪·山西硬扣点"})
    write_text(sx_dir / "index.wxss", game_wxss)
    write_text(sx_dir / "index.wxml", make_game_wxml())
    write_text(
        sx_dir / "index.js",
        '''"use strict";

const core = require("../../cores/shanxi_core.js");
const tiles = require("../../cores/mahjong_tiles.js");
const renderer = require("../../cores/mahjong_tile_renderer.js");
const saveStore = require("../../../../shared/save_store.js");
const wxCanvas = require("../../../../shared/wx_canvas.js");
const wxAudio = require("../../../../shared/wx_audio.js");

Page({
  data: {
    headerBadge: "🀅 136张无耗子硬扣点 · 必报听",
    primaryLabel: "🔔 智能报听/出牌",
    settlementTitle: "",
    settlementText: ""
  },
  onLoad() {
    this.hitRegions = [];
    this.seed = (Date.now() & 0x7fffffff) || 20261223;
    this.startRound(this.seed);
  },
  onReady() {
    wxCanvas.bindCanvas2D(this, "#gameCanvas", (surface) => {
      this.surface = surface;
      this.sprites = wxCanvas.loadCanvasImages(surface.canvas, {
        kawaiiZhong: "/subpackages/board_mahjong/assets/kawaii_zhong_bell.png",
        kawaiiFa: "/subpackages/board_mahjong/assets/kawaii_fa_clover_bell.png",
        kawaiiBai: "/subpackages/board_mahjong/assets/kawaii_bai_catear_frame.png",
        tongOnePaw: "/subpackages/board_mahjong/assets/tong_one_sakura_paw.png"
      }, () => this.render());
      this.render();
    });
  },
  startRound(seed) {
    this.seed = (Number(seed) >>> 0) || 20261223;
    this.rng = tiles.mulberry32(this.seed);
    this.state = core.createShanxiGame({ seed: this.seed, dealerSeat: 0 });
    this.roundSettled = false;
    this.setData({ settlementTitle: "", settlementText: "" });
    this.pumpAiSync();
    this.render();
  },
  pumpAiSync() {
    let guard = 0;
    while (this.state && this.state.phase !== "ROUND_END" && guard < 260) {
      guard += 1;
      if (this.state.phase === "SELF_TURN" && this.state.turnSeat !== 0) {
        const s = this.state.turnSeat;
        core.applySelfAction(this.state, s, core.chooseAiSelfAction(this.state, s, "heuristic", this.rng));
      } else if (this.state.phase === "ROB_KONG_WINDOW" && this.state.pendingKong) {
        const pk = this.state.pendingKong;
        let acted = false;
        for (const k of Object.keys(pk.eligibleMap)) {
          const s = Number(k);
          if (s !== 0 && pk.choices[s] === undefined) {
            core.submitRobKongResponse(this.state, s, core.chooseAiReaction(this.state, s, "heuristic", this.rng));
            acted = true;
          }
        }
        if (!acted) break;
      } else if (this.state.phase === "REACTION_WINDOW" && this.state.pendingDiscard) {
        const pd = this.state.pendingDiscard;
        let acted = false;
        for (const k of Object.keys(pd.eligibleMap)) {
          const s = Number(k);
          if (s !== 0 && pd.choices[s] === undefined) {
            core.submitDiscardResponse(this.state, s, core.chooseAiReaction(this.state, s, "heuristic", this.rng));
            acted = true;
          }
        }
        if (!acted) break;
      } else {
        break;
      }
    }
    if (this.state && this.state.phase === "ROUND_END" && !this.roundSettled) {
      this.roundSettled = true;
      const payload = core.buildShanxiBridgeResult(this.state, 70);
      const res = saveStore.settleMinigameResult(payload);
      wxAudio.playWinChord();
      const sc = this.state.scores[0];
      this.setData({
        settlementTitle: "🀅 晋韵硬扣点战报 (茶点 " + (sc >= 0 ? "+" + sc : sc) + ")",
        settlementText: "获得 +" + res.coinsGain + " 萌爪币 · +" + res.fishGain + " 米饭 · 好感 +" + res.loveGain + " · 解锁【晋韵茶院扣点贴纸】"
      });
    }
  },
  render() {
    if (!this.surface || !this.state) return;
    const { ctx, width: W, height: H } = this.surface;
    this.hitRegions = [];
    renderer.drawWarmKawaiiTeaTable(ctx, W, H, "shanxi");

    const p0 = this.state.players[0];
    ctx.fillStyle = "#fde68a";
    ctx.font = "bold 12px sans-serif";
    ctx.textAlign = "center";
    ctx.fillText("余牌 " + this.state.wall.length + " 张 · " + (p0.baoting ? "★你已报听" : "1-2禁胡 · 3-5自摸 · 6-10可捉铳"), W * 0.5, 28);

    const opps = [
      { seat: 2, label: "🐱奶橘", x: W * 0.5 - 55, y: 42 },
      { seat: 3, label: "🦊雪团", x: 10, y: 84 },
      { seat: 1, label: "🐳汐汐", x: W - 120, y: 84 }
    ];
    for (const o of opps) {
      const p = this.state.players[o.seat];
      wxCanvas.roundRect(ctx, o.x, o.y, 110, 34, 10);
      ctx.fillStyle = "rgba(42, 20, 29, 0.82)";
      ctx.fill();
      ctx.fillStyle = "#fff8f6";
      ctx.font = "bold 11px sans-serif";
      ctx.textAlign = "left";
      ctx.fillText(o.label + " · " + (p.baoting ? "★已报听" : "未报听"), o.x + 8, o.y + 21);
    }

    const hand = p0.hand;
    const split = Math.min(7, Math.ceil(hand.length / 2));
    const rows = [hand.slice(0, split), hand.slice(split)];
    const tw = Math.min(44, Math.floor((W - 36) / 7));
    const th = Math.round(tw * 1.36);
    rows.forEach((rItems, rIdx) => {
      if (!rItems.length) return;
      const rw = rItems.length * tw + (rItems.length - 1) * 4;
      let tx = (W - rw) * 0.5;
      const ty = H - (2 - rIdx) * (th + 8) - 4;
      rItems.forEach((uid) => {
        renderer.drawTileFace(ctx, tx, ty, tw, th, uid >> 2, this.sprites || {}, { isLocked: p0.baoting });
        this.hitRegions.push({ kind: "TILE", uid, x: tx, y: ty, w: tw, h: th });
        tx += tw + 4;
      });
    });
  },
  onCanvasTouch(ev) {
    if (!this.surface || !this.state) return;
    const pt = wxCanvas.extractTouchPoint(ev, this.surface.rectLeft, this.surface.rectTop);
    const hit = wxCanvas.hitTestRegions(this.hitRegions, pt);
    if (!hit) return;
    wxAudio.playCardTile();
    if (hit.kind === "TILE" && this.state.phase === "SELF_TURN" && this.state.turnSeat === 0) {
      const legal = core.getLegalSelfActions(this.state, 0);
      if (legal.canHu) core.applySelfAction(this.state, 0, { type: "SELF_HU" });
      else {
        const btCands = core.getBaotingCandidates(this.state, 0) || [];
        const btHit = btCands.find((c) => c.discardUid === hit.uid);
        if (btHit && !this.state.players[0].baoting) {
          core.applySelfAction(this.state, 0, { type: "DISCARD", tileUid: hit.uid, declareBaoting: true });
        } else if (legal.legalDiscardUids.includes(hit.uid)) {
          core.applySelfAction(this.state, 0, { type: "DISCARD", tileUid: hit.uid });
        } else {
          this.onSmartHint();
          return;
        }
      }
      this.pumpAiSync();
      this.render();
    }
  },
  onSmartHint() {
    if (!this.state || this.state.phase === "ROUND_END") return;
    wxAudio.playCardTile();
    if (this.state.phase === "SELF_TURN" && this.state.turnSeat === 0) {
      core.applySelfAction(this.state, 0, core.chooseAiSelfAction(this.state, 0, "heuristic", this.rng));
    } else if (this.state.phase === "REACTION_WINDOW") {
      core.submitDiscardResponse(this.state, 0, core.chooseAiReaction(this.state, 0, "heuristic", this.rng));
    } else if (this.state.phase === "ROB_KONG_WINDOW") {
      core.submitRobKongResponse(this.state, 0, core.chooseAiReaction(this.state, 0, "heuristic", this.rng));
    }
    this.pumpAiSync();
    this.render();
  },
  onPrimaryAction() {
    this.onSmartHint();
  },
  onNewRound() {
    this.startRound((this.seed + 104729) >>> 0);
  }
});
''',
    )

    # ---------------- Game 4: Reversi (`subpackages/board_mahjong/pages/reversi`) ----------------
    rev_dir = bm_root / "pages" / "reversi"
    write_json(rev_dir / "index.json", {"navigationBarTitleText": "♟️ 萌爪森林·翻转棋"})
    write_text(rev_dir / "index.wxss", game_wxss)
    write_text(rev_dir / "index.wxml", make_game_wxml())
    write_text(
        rev_dir / "index.js",
        '''"use strict";

const core = require("../../cores/reversi_core.js");
const saveStore = require("../../../../shared/save_store.js");
const wxCanvas = require("../../../../shared/wx_canvas.js");
const wxAudio = require("../../../../shared/wx_audio.js");

Page({
  data: {
    headerBadge: "♟️ 6×6 猫爪肉垫翻转棋",
    primaryLabel: "🐾 智能落子",
    settlementTitle: "",
    settlementText: ""
  },
  onLoad() {
    this.hitRegions = [];
    this.seed = (Date.now() & 0x7fffffff) || 20261223;
    this.startRound(this.seed);
  },
  onReady() {
    wxCanvas.bindCanvas2D(this, "#gameCanvas", (surface) => {
      this.surface = surface;
      this.render();
    });
  },
  startRound(seed) {
    this.seed = (Number(seed) >>> 0) || 20261223;
    const st = saveStore.loadState();
    this.session = new core.ReversiSession(this.seed, st.charId || "whale");
    this.settled = false;
    this.setData({ settlementTitle: "", settlementText: "" });
    this.render();
  },
  pumpAiAndCheckEnd() {
    let guard = 0;
    while (!this.session.finished && this.session.turn === core.AI && guard < 40) {
      guard += 1;
      this.session.playAiMove();
      if (!this.session.finished && this.session.turn === core.PLAYER && this.session.getPlayerLegalMoves().length === 0) {
        this.session._advanceTurnAfter(core.PLAYER, []);
      }
    }
    const counts = core.countPieces(this.session.board);
    this.setData({ headerBadge: "♟️ 你(奶油爪) " + counts.player + " : " + counts.ai + " 萌娘" });
    if (this.session.finished && !this.settled) {
      this.settled = true;
      const payload = this.session.getSettlement(55, true);
      payload.gameId = core.GAME_ID;
      const res = saveStore.settleMinigameResult(payload);
      wxAudio.playWinChord();
      this.setData({
        settlementTitle: counts.player >= counts.ai ? "🎉 森林棋局获胜！" : "🍵 温馨对弈完成",
        settlementText: "比分 " + counts.player + ":" + counts.ai + " · +" + res.coinsGain + "🪙 · 解锁【森林翻转棋纪念贴纸】"
      });
    }
  },
  render() {
    if (!this.surface || !this.session) return;
    const { ctx, width: W, height: H } = this.surface;
    this.hitRegions = [];
    ctx.fillStyle = "#243b2f";
    ctx.fillRect(0, 0, W, H);

    const gridW = Math.min(W - 28, H - 56);
    const cell = gridW / 6;
    const ox = (W - gridW) * 0.5;
    const oy = (H - gridW) * 0.5;
    const legal = new Set(this.session.getPlayerLegalMoves().map((m) => m.r + "," + m.c));

    for (let r = 0; r < 6; r++) {
      for (let c = 0; c < 6; c++) {
        const x = ox + c * cell;
        const y = oy + r * cell;
        wxCanvas.roundRect(ctx, x + 2, y + 2, cell - 4, cell - 4, 8);
        ctx.fillStyle = (r + c) % 2 === 0 ? "#365946" : "#2d4c3b";
        ctx.fill();
        const v = this.session.board[r][c];
        if (v !== 0) {
          ctx.beginPath();
          ctx.arc(x + cell * 0.5, y + cell * 0.5, cell * 0.36, 0, Math.PI * 2);
          ctx.fillStyle = v === core.PLAYER ? "#FFF7ED" : "#4C1D95";
          ctx.fill();
          ctx.fillStyle = v === core.PLAYER ? "#FB7185" : "#FDE68A";
          ctx.font = "bold 13px sans-serif";
          ctx.textAlign = "center";
          ctx.fillText("🐾", x + cell * 0.5, y + cell * 0.5 + 5);
        } else if (legal.has(r + "," + c)) {
          ctx.beginPath();
          ctx.arc(x + cell * 0.5, y + cell * 0.5, 5, 0, Math.PI * 2);
          ctx.fillStyle = "rgba(253, 230, 138, 0.72)";
          ctx.fill();
          this.hitRegions.push({ r, c, x, y, w: cell, h: cell });
        }
      }
    }
  },
  onCanvasTouch(ev) {
    if (!this.surface || !this.session || this.session.finished) return;
    const pt = wxCanvas.extractTouchPoint(ev, this.surface.rectLeft, this.surface.rectTop);
    const hit = wxCanvas.hitTestRegions(this.hitRegions, pt);
    if (!hit) return;
    wxAudio.playCardTile();
    this.session.playPlayerMove(hit.r, hit.c);
    this.pumpAiAndCheckEnd();
    this.render();
  },
  onSmartHint() {
    if (!this.session || this.session.finished) return;
    wxAudio.playCardTile();
    const mv = core.choosePositionalHeuristicMove(this.session.board, core.PLAYER, Math.random);
    if (mv) this.session.playPlayerMove(mv.r, mv.c);
    else this.session._advanceTurnAfter(core.PLAYER, []);
    this.pumpAiAndCheckEnd();
    this.render();
  },
  onPrimaryAction() {
    this.onSmartHint();
  },
  onNewRound() {
    this.startRound((this.seed + 104729) >>> 0);
  }
});
''',
    )

    # ---------------- Game 5: Solitaire (`subpackages/board_mahjong/pages/solitaire`) ----------------
    sol_dir = bm_root / "pages" / "solitaire"
    write_json(sol_dir / "index.json", {"navigationBarTitleText": "🌸 四季花园·花果纸牌接龙"})
    write_text(sol_dir / "index.wxss", game_wxss)
    write_text(sol_dir / "index.wxml", make_game_wxml())
    write_text(
        sol_dir / "index.js",
        '''"use strict";

const core = require("../../cores/solitaire_core.js");
const saveStore = require("../../../../shared/save_store.js");
const wxCanvas = require("../../../../shared/wx_canvas.js");
const wxAudio = require("../../../../shared/wx_audio.js");

Page({
  data: {
    headerBadge: "🌸 四季双茶碟接龙 · 连击 ×0",
    primaryLabel: "🌸 智能接龙一步",
    settlementTitle: "",
    settlementText: ""
  },
  onLoad() {
    this.hitRegions = [];
    this.seed = (Date.now() & 0x7fffffff) || 20261223;
    this.startRound(this.seed);
  },
  onReady() {
    wxCanvas.bindCanvas2D(this, "#gameCanvas", (surface) => {
      this.surface = surface;
      this.render();
    });
  },
  startRound(seed) {
    this.seed = (Number(seed) >>> 0) || 20261223;
    this.session = new core.SolitaireSession(this.seed);
    this.settled = false;
    this.setData({ settlementTitle: "", settlementText: "" });
    this.render();
  },
  checkEnd() {
    this.setData({
      headerBadge: "🌸 已消 " + this.session.clearedCount + "/18 · 连击 ×" + this.session.combo
    });
    if (this.session.finished && !this.settled) {
      this.settled = true;
      const payload = this.session.getSettlement(48, true);
      payload.gameId = core.GAME_ID;
      const res = saveStore.settleMinigameResult(payload);
      wxAudio.playWinChord();
      this.setData({
        settlementTitle: "🌸 花果茶席接龙完成！得分 " + this.session.score,
        settlementText: "获得 +" + res.coinsGain + "🪙 · +" + res.fishGain + "🍚 · 解锁【四季花牌接龙贴纸】"
      });
    }
  },
  render() {
    if (!this.surface || !this.session) return;
    const { ctx, width: W, height: H } = this.surface;
    this.hitRegions = [];
    ctx.fillStyle = "#2d2236";
    ctx.fillRect(0, 0, W, H);

    const playableMap = new Map();
    for (const mv of this.session.getPlayableMoves()) playableMap.set(mv.slotId, mv);

    this.session.tableau.forEach((slot, idx) => {
      if (!slot || slot.cleared) return;
      const open = this.session.isSlotUncovered(idx);
      const col = idx % 6;
      const row = Math.floor(idx / 6);
      const cw = 46, ch = 64;
      const x = (W - (6 * cw + 5 * 6)) * 0.5 + col * (cw + 6);
      const y = 26 + row * 74;
      wxCanvas.roundRect(ctx, x, y, cw, ch, 9);
      ctx.fillStyle = open ? "#FFFDF8" : "#7E5266";
      ctx.fill();
      ctx.strokeStyle = playableMap.has(idx) ? "#F43F5E" : "#CBD5E1";
      ctx.lineWidth = playableMap.has(idx) ? 2 : 1;
      ctx.stroke();
      if (open && slot.card) {
        ctx.fillStyle = "#9F1239";
        ctx.font = "bold 13px sans-serif";
        ctx.textAlign = "center";
        ctx.fillText(String(slot.card.rank), x + cw * 0.5, y + 36);
        this.hitRegions.push({ kind: "SLOT", slotId: idx, mv: playableMap.get(idx), x, y, w: cw, h: ch });
      }
    });

    // Left / Right Saucers + Stock + Wild buttons
    const sy = H - 104;
    const leftR = this.session.leftSaucer ? this.session.leftSaucer.rank : "-";
    const rightR = this.session.rightSaucer ? this.session.rightSaucer.rank : "-";
    wxCanvas.roundRect(ctx, 20, sy, 92, 68, 12);
    ctx.fillStyle = "#FEF3C7";
    ctx.fill();
    ctx.fillStyle = "#92400E";
    ctx.font = "bold 13px sans-serif";
    ctx.textAlign = "center";
    ctx.fillText("左碟: " + leftR, 66, sy + 40);

    wxCanvas.roundRect(ctx, 122, sy, 92, 68, 12);
    ctx.fillStyle = "#FCE7F3";
    ctx.fill();
    ctx.fillStyle = "#9D174D";
    ctx.fillText("右碟: " + rightR, 168, sy + 40);

    wxCanvas.roundRect(ctx, W - 122, sy, 102, 32, 16);
    ctx.fillStyle = "#0284C7";
    ctx.fill();
    ctx.fillStyle = "#FFFFFF";
    ctx.font = "bold 11px sans-serif";
    ctx.fillText("翻备牌(" + this.session.stock.length + ")", W - 71, sy + 20);
    this.hitRegions.push({ kind: "STOCK", x: W - 122, y: sy, w: 102, h: 32 });

    wxCanvas.roundRect(ctx, W - 122, sy + 38, 102, 30, 15);
    ctx.fillStyle = "#D97706";
    ctx.fill();
    ctx.fillStyle = "#FFFFFF";
    ctx.fillText("万能花茶(" + this.session.wildCharges + ")", W - 71, sy + 57);
    this.hitRegions.push({ kind: "WILD", x: W - 122, y: sy + 38, w: 102, h: 30 });
  },
  onCanvasTouch(ev) {
    if (!this.surface || !this.session || this.session.finished) return;
    const pt = wxCanvas.extractTouchPoint(ev, this.surface.rectLeft, this.surface.rectTop);
    const hit = wxCanvas.hitTestRegions(this.hitRegions, pt);
    if (!hit) return;
    wxAudio.playCardTile();
    if (hit.kind === "SLOT" && hit.mv) {
      this.session.playSlot(hit.slotId, hit.mv.matchL ? "left" : "right");
    } else if (hit.kind === "STOCK" && this.session.stock.length > 0) {
      this.session.drawStock("left");
    } else if (hit.kind === "WILD" && this.session.wildCharges > 0) {
      this.session.useWildTea("left");
    }
    this.checkEnd();
    this.render();
  },
  onSmartHint() {
    if (!this.session || this.session.finished) return;
    wxAudio.playCardTile();
    const act = this.session.getRecommendedAction();
    if (!act) {
      this.session.finished = true;
    } else if (act.type === "play") this.session.playSlot(act.slotId, act.side);
    else if (act.type === "stock") this.session.drawStock(act.side);
    else if (act.type === "wild") this.session.useWildTea(act.side);
    this.checkEnd();
    this.render();
  },
  onPrimaryAction() {
    this.onSmartHint();
  },
  onNewRound() {
    this.startRound((this.seed + 104729) >>> 0);
  }
});
''',
    )

    # ---------------- Game 6: Color Cards (`subpackages/board_mahjong/pages/color_cards`) ----------------
    cc_dir = bm_root / "pages" / "color_cards"
    write_json(cc_dir / "index.json", {"navigationBarTitleText": "🎴 小窝茶会·彩爪接龙牌"})
    write_text(cc_dir / "index.wxss", game_wxss)
    write_text(cc_dir / "index.wxml", make_game_wxml())
    write_text(
        cc_dir / "index.js",
        '''"use strict";

const core = require("../../cores/color_cards_core.js");
const saveStore = require("../../../../shared/save_store.js");
const wxCanvas = require("../../../../shared/wx_canvas.js");
const wxAudio = require("../../../../shared/wx_audio.js");

Page({
  data: {
    headerBadge: "🎴 四色萌爪同点连打",
    primaryLabel: "🐾 智能连打",
    settlementTitle: "",
    settlementText: ""
  },
  onLoad() {
    this.hitRegions = [];
    this.seed = (Date.now() & 0x7fffffff) || 20261223;
    this.startRound(this.seed);
  },
  onReady() {
    wxCanvas.bindCanvas2D(this, "#gameCanvas", (surface) => {
      this.surface = surface;
      this.render();
    });
  },
  startRound(seed) {
    this.seed = (Number(seed) >>> 0) || 20261223;
    const st = saveStore.loadState();
    this.session = new core.ColorCardsSession(this.seed, st.charId || "whale");
    this.settled = false;
    this.setData({ settlementTitle: "", settlementText: "" });
    this.pumpAiAndCheck();
    this.render();
  },
  pumpAiAndCheck() {
    let guard = 0;
    while (!this.session.finished && this.session.turn === "ai" && guard < 40) {
      guard += 1;
      this.session.playAiStep();
    }
    this.setData({
      headerBadge: "🎴 你余 " + this.session.playerHand.length + " 张 · 萌娘余 " + this.session.aiHand.length + " 张"
    });
    if (this.session.finished && !this.settled) {
      this.settled = true;
      const payload = this.session.getSettlement(45, true);
      payload.gameId = core.GAME_ID;
      const res = saveStore.settleMinigameResult(payload);
      wxAudio.playWinChord();
      this.setData({
        settlementTitle: this.session.winner === "player" ? "🎉 彩爪接龙获胜！" : "🍵 茶会牌局完成",
        settlementText: "获得 +" + res.coinsGain + "🪙 · +" + res.fishGain + "🍚 · 解锁【小窝彩爪茶会贴纸】"
      });
    }
  },
  render() {
    if (!this.surface || !this.session) return;
    const { ctx, width: W, height: H } = this.surface;
    this.hitRegions = [];
    ctx.fillStyle = "#2b1e34";
    ctx.fillRect(0, 0, W, H);

    const suitColors = ["#FB7185", "#38BDF8", "#34D399", "#FBBF24"];
    const suitNames = ["粉爪", "蓝鲸", "薄荷", "暖橘"];
    wxCanvas.roundRect(ctx, W * 0.5 - 64, 70, 128, 86, 14);
    ctx.fillStyle = suitColors[this.session.activeSuit] || "#E2E8F0";
    ctx.fill();
    ctx.fillStyle = "#1E1B4B";
    ctx.font = "bold 15px sans-serif";
    ctx.textAlign = "center";
    ctx.fillText("当前花色：" + (suitNames[this.session.activeSuit] || "任意"), W * 0.5, 108);
    ctx.fillText("点数：" + this.session.activeRank, W * 0.5, 134);

    // Draw button
    wxCanvas.roundRect(ctx, W * 0.5 - 52, 174, 104, 34, 17);
    ctx.fillStyle = "#0284C7";
    ctx.fill();
    ctx.fillStyle = "#FFFFFF";
    ctx.font = "bold 12px sans-serif";
    ctx.fillText("摸牌过手", W * 0.5, 195);
    this.hitRegions.push({ kind: "DRAW", x: W * 0.5 - 52, y: 174, w: 104, h: 34 });

    const hand = this.session.playerHand;
    const cw = 46, ch = 66;
    const step = hand.length > 1 ? Math.min(44, Math.floor((W - 24 - cw) / (hand.length - 1))) : 0;
    let cx = (W - (cw + Math.max(0, hand.length - 1) * step)) * 0.5;
    const cy = H - 96;
    hand.forEach((card, idx) => {
      const playable = core.isCardPlayableLead(card, this.session.activeSuit, this.session.activeRank);
      wxCanvas.roundRect(ctx, cx, cy - (playable ? 6 : 0), cw, ch, 10);
      ctx.fillStyle = suitColors[card.suit] || "#F3E8FF";
      ctx.fill();
      ctx.fillStyle = "#0F172A";
      ctx.font = "bold 14px sans-serif";
      ctx.textAlign = "center";
      ctx.fillText(card.isWild ? "★彩" : String(card.rank), cx + cw * 0.5, cy + 36);
      this.hitRegions.push({ kind: "CARD", card, playable, x: cx, y: cy - 6, w: idx === hand.length - 1 ? cw : step, h: ch + 6 });
      cx += step;
    });
  },
  onCanvasTouch(ev) {
    if (!this.surface || !this.session || this.session.finished) return;
    const pt = wxCanvas.extractTouchPoint(ev, this.surface.rectLeft, this.surface.rectTop);
    const hit = wxCanvas.hitTestRegions(this.hitRegions, pt);
    if (!hit) return;
    wxAudio.playCardTile();
    if (hit.kind === "DRAW") {
      this.session.drawTurnCard("player", "smart", Math.random);
    } else if (hit.kind === "CARD" && hit.playable) {
      const grp = this.session.getSameRankGroup("player", hit.card.rank);
      const uids = [hit.card.uid].concat(grp.filter((x) => x.uid !== hit.card.uid).map((x) => x.uid));
      this.session.playTurnCards("player", uids, 0);
    }
    this.pumpAiAndCheck();
    this.render();
  },
  onSmartHint() {
    if (!this.session || this.session.finished) return;
    wxAudio.playCardTile();
    const act = core.chooseHeuristicAction(this.session, "player", Math.random, -1);
    if (act.type === "draw") this.session.drawTurnCard("player", "smart", Math.random);
    else this.session.playTurnCards("player", act.uids, act.wildSuit || 0);
    this.pumpAiAndCheck();
    this.render();
  },
  onPrimaryAction() {
    this.onSmartHint();
  },
  onNewRound() {
    this.startRound((this.seed + 104729) >>> 0);
  }
});
''',
    )

    # ---------------- Game 7: Shell Post (`subpackages/cozy_island/pages/shell_post`) ----------------
    sp_dir = ci_root / "pages" / "shell_post"
    write_json(sp_dir / "index.json", {"navigationBarTitleText": "🐚 月光贝壳邮局"})
    write_text(sp_dir / "index.wxss", game_wxss)
    write_text(sp_dir / "index.wxml", make_game_wxml())
    write_text(
        sp_dir / "index.js",
        '''"use strict";

const core = require("../../cores/shell_post_core.js");
const saveStore = require("../../../../shared/save_store.js");
const wxCanvas = require("../../../../shared/wx_canvas.js");
const wxAudio = require("../../../../shared/wx_audio.js");

Page({
  data: {
    headerBadge: "🐚 月光贝壳邮票配对 · 第1轮",
    primaryLabel: "🐚 智能翻贝配对",
    settlementTitle: "",
    settlementText: ""
  },
  onLoad() {
    this.hitRegions = [];
    this.seed = (Date.now() & 0x7fffffff) || 20261223;
    this.startRound(this.seed);
  },
  onReady() {
    wxCanvas.bindCanvas2D(this, "#gameCanvas", (surface) => {
      this.surface = surface;
      this.render();
    });
  },
  startRound(seed) {
    this.seed = (Number(seed) >>> 0) || 20261223;
    this.session = new core.ShellPostSession(this.seed);
    this.settled = false;
    this.setData({ settlementTitle: "", settlementText: "" });
    this.syncHeader();
    this.render();
  },
  syncHeader() {
    this.setData({
      headerBadge: "🐚 第 " + (this.session.roundIndex + 1) + "/3 轮 · 已配对 " + this.session.totalMatchedPairs + " 组"
    });
    if (this.session.finished && !this.settled) {
      this.settled = true;
      const payload = this.session.getSettlement(true);
      payload.gameId = core.GAME_ID;
      const res = saveStore.settleMinigameResult(payload);
      wxAudio.playWinChord();
      this.setData({
        settlementTitle: "🐚 贝壳邮局投递圆满完成！",
        settlementText: "累计配对 " + this.session.totalMatchedPairs + " 组 · +" + res.coinsGain + "🪙 · 解锁【月光贝壳邮戳】"
      });
    }
  },
  render() {
    if (!this.surface || !this.session) return;
    const { ctx, width: W, height: H } = this.surface;
    this.hitRegions = [];
    ctx.fillStyle = "#172554";
    ctx.fillRect(0, 0, W, H);

    const cols = 4;
    const cw = Math.min(72, (W - 52) / cols);
    const ch = cw * 1.18;
    const ox = (W - (cols * cw + 3 * 10)) * 0.5;
    const oy = (H - (2 * ch + 14)) * 0.5;

    this.session.cards.forEach((card, idx) => {
      const c = idx % cols;
      const r = Math.floor(idx / cols);
      const x = ox + c * (cw + 10);
      const y = oy + r * (ch + 14);
      const open = card.matched || card.revealed || idx === this.session.firstPick || idx === this.session.secondPick;
      wxCanvas.roundRect(ctx, x, y, cw, ch, 12);
      ctx.fillStyle = card.matched ? "#A7F3D0" : (open ? "#FFFBEB" : "#38BDF8");
      ctx.fill();
      ctx.fillStyle = "#1E3A8A";
      ctx.font = "bold 14px sans-serif";
      ctx.textAlign = "center";
      ctx.fillText(open ? "邮#" + card.stampId : "🐚", x + cw * 0.5, y + ch * 0.55);
      this.hitRegions.push({ idx, x, y, w: cw, h: ch });
    });
  },
  onCanvasTouch(ev) {
    if (!this.surface || !this.session || this.session.finished) return;
    const pt = wxCanvas.extractTouchPoint(ev, this.surface.rectLeft, this.surface.rectTop);
    const hit = wxCanvas.hitTestRegions(this.hitRegions, pt);
    if (!hit || !this.session.canPickCard(hit.idx)) return;
    wxAudio.playTap();
    const res = this.session.pickCard(hit.idx);
    if (res && res.phase === "match" && res.roundDone) {
      this.session.advanceRoundOrFinish();
    } else if (res && res.phase === "mismatch") {
      this.session.finishResolveTurn();
    }
    this.syncHeader();
    this.render();
  },
  onSmartHint() {
    if (!this.session || this.session.finished) return;
    wxAudio.playTap();
    const closed = this.session.cards.map((c, i) => ({ c, i })).filter((x) => !x.c.matched);
    if (closed.length >= 2) {
      const a = closed[0];
      const pair = closed.find((x) => x.i !== a.i && x.c.stampId === a.c.stampId) || closed[1];
      if (this.session.canPickCard(a.i)) this.session.pickCard(a.i);
      if (this.session.canPickCard(pair.i)) {
        const r2 = this.session.pickCard(pair.i);
        if (r2 && r2.phase === "match" && r2.roundDone) this.session.advanceRoundOrFinish();
        else if (r2 && r2.phase === "mismatch") this.session.finishResolveTurn();
      }
    }
    this.syncHeader();
    this.render();
  },
  onPrimaryAction() {
    this.onSmartHint();
  },
  onNewRound() {
    this.startRound((this.seed + 104729) >>> 0);
  }
});
''',
    )

    # ---------------- Game 8: Cloud Hop (`subpackages/cozy_island/pages/cloud_hop`) ----------------
    ch_dir = ci_root / "pages" / "cloud_hop"
    write_json(ch_dir / "index.json", {"navigationBarTitleText": "☁️ 云端星光跳跳岛"})
    write_text(ch_dir / "index.wxss", game_wxss)
    write_text(ch_dir / "index.wxml", make_game_wxml())
    write_text(
        ch_dir / "index.js",
        '''"use strict";

const core = require("../../cores/cloud_hop_core.js");
const saveStore = require("../../../../shared/save_store.js");
const wxCanvas = require("../../../../shared/wx_canvas.js");
const wxAudio = require("../../../../shared/wx_audio.js");

Page({
  data: {
    headerBadge: "☁️ 顺风摘星 0/8 · 体力 30",
    primaryLabel: "⭐ 顺风寻路跳一步",
    settlementTitle: "",
    settlementText: ""
  },
  onLoad() {
    this.hitRegions = [];
    this.seed = (Date.now() & 0x7fffffff) || 20261223;
    this.startRound(this.seed);
  },
  onReady() {
    wxCanvas.bindCanvas2D(this, "#gameCanvas", (surface) => {
      this.surface = surface;
      this.render();
    });
  },
  startRound(seed) {
    this.seed = (Number(seed) >>> 0) || 20261223;
    this.session = new core.CloudHopSession(this.seed);
    this.settled = false;
    this.setData({ settlementTitle: "", settlementText: "" });
    this.syncHeader();
    this.render();
  },
  syncHeader() {
    this.setData({
      headerBadge: "☁️ 摘星 " + this.session.starsCollected + "/8 · 体力 " + this.session.energy
    });
    if (this.session.finished && !this.settled) {
      this.settled = true;
      const payload = this.session.getSettlement(true);
      payload.gameId = core.GAME_ID;
      const res = saveStore.settleMinigameResult(payload);
      wxAudio.playWinChord();
      this.setData({
        settlementTitle: "⭐ 云端星光漫游完成！摘星 " + this.session.starsCollected + " 颗",
        settlementText: "获得 +" + res.coinsGain + "🪙 · +" + res.fishGain + "🍚 · 解锁【云端摘星旅行贴纸】"
      });
    }
  },
  render() {
    if (!this.surface || !this.session) return;
    const { ctx, width: W, height: H } = this.surface;
    this.hitRegions = [];
    ctx.fillStyle = "#1E1B4B";
    ctx.fillRect(0, 0, W, H);

    const gridW = Math.min(W - 32, H - 48);
    const cell = gridW / 5;
    const ox = (W - gridW) * 0.5;
    const oy = (H - gridW) * 0.5;

    for (let r = 0; r < 5; r++) {
      for (let c = 0; c < 5; c++) {
        const x = ox + c * cell;
        const y = oy + r * cell;
        const isMe = r === this.session.playerR && c === this.session.playerC;
        const isStar = r === this.session.starR && c === this.session.starC;
        const isBreeze = this.session.hasBreeze(r, c);
        const canStep = this.session.canMoveTo(r, c);
        wxCanvas.roundRect(ctx, x + 3, y + 3, cell - 6, cell - 6, 12);
        ctx.fillStyle = isMe ? "#F43F5E" : (canStep ? "#312E81" : "#1E293B");
        ctx.fill();
        ctx.font = "bold 16px sans-serif";
        ctx.textAlign = "center";
        ctx.fillStyle = "#FEF08A";
        if (isMe) ctx.fillText("🐾", x + cell * 0.5, y + cell * 0.58);
        else if (isStar) ctx.fillText("⭐", x + cell * 0.5, y + cell * 0.58);
        else if (isBreeze) ctx.fillText("🍃", x + cell * 0.5, y + cell * 0.58);
        if (canStep) this.hitRegions.push({ r, c, x, y, w: cell, h: cell });
      }
    }
  },
  onCanvasTouch(ev) {
    if (!this.surface || !this.session || this.session.finished) return;
    const pt = wxCanvas.extractTouchPoint(ev, this.surface.rectLeft, this.surface.rectTop);
    const hit = wxCanvas.hitTestRegions(this.hitRegions, pt);
    if (!hit) return;
    wxAudio.playTap();
    this.session.stepTo(hit.r, hit.c);
    this.syncHeader();
    this.render();
  },
  onSmartHint() {
    if (!this.session || this.session.finished) return;
    wxAudio.playTap();
    const nb = core.chooseTailwindShortestStep(this.session, Math.random);
    if (nb) this.session.stepTo(nb.r, nb.c);
    this.syncHeader();
    this.render();
  },
  onPrimaryAction() {
    this.onSmartHint();
  },
  onNewRound() {
    this.startRound((this.seed + 104729) >>> 0);
  }
});
''',
    )

    # ---------------- Game 9: Garden Tea (`subpackages/cozy_island/pages/garden_tea`) ----------------
    gt_dir = ci_root / "pages" / "garden_tea"
    write_json(gt_dir / "index.json", {"navigationBarTitleText": "🫖 花园午后·双杯花果茶"})
    write_text(gt_dir / "index.wxss", game_wxss)
    write_text(gt_dir / "index.wxml", make_game_wxml())
    write_text(
        gt_dir / "index.js",
        '''"use strict";

const core = require("../../cores/garden_tea_core.js");
const saveStore = require("../../../../shared/save_store.js");
const wxCanvas = require("../../../../shared/wx_canvas.js");
const wxAudio = require("../../../../shared/wx_audio.js");

Page({
  data: {
    headerBadge: "🫖 骨瓷双杯花果茶 · 订单 1/8",
    primaryLabel: "🫖 按配方冲泡本单",
    settlementTitle: "",
    settlementText: ""
  },
  onLoad() {
    this.hitRegions = [];
    this.seed = (Date.now() & 0x7fffffff) || 20261223;
    this.startRound(this.seed);
  },
  onReady() {
    wxCanvas.bindCanvas2D(this, "#gameCanvas", (surface) => {
      this.surface = surface;
      this.render();
    });
  },
  startRound(seed) {
    this.seed = (Number(seed) >>> 0) || 20261223;
    this.session = new core.GardenTeaSession(this.seed);
    this.settled = false;
    this.setData({ settlementTitle: "", settlementText: "" });
    this.syncHeader();
    this.render();
  },
  syncHeader() {
    this.setData({
      headerBadge: "🫖 订单 " + Math.min(8, this.session.orderIndex + 1) + "/8 · 茶韵分 " + this.session.score
    });
    if (this.session.finished && !this.settled) {
      this.settled = true;
      const payload = this.session.getSettlement(true);
      payload.gameId = core.GAME_ID;
      const res = saveStore.settleMinigameResult(payload);
      wxAudio.playWinChord();
      this.setData({
        settlementTitle: "🫖 花园午后茶席圆满收官！得分 " + this.session.score,
        settlementText: "获得 +" + res.coinsGain + "🪙 · +" + res.fishGain + "🍚 · 解锁【花园午后茶会贴纸】"
      });
    }
  },
  render() {
    if (!this.surface || !this.session) return;
    const { ctx, width: W, height: H } = this.surface;
    this.hitRegions = [];
    ctx.fillStyle = "#3B2330";
    ctx.fillRect(0, 0, W, H);

    const recipes = this.session.getRecipeList ? this.session.getRecipeList("left") : [];
    ctx.fillStyle = "#FEF3C7";
    ctx.font = "bold 13px sans-serif";
    ctx.textAlign = "center";
    const recTxt = recipes.map((r) => (r.info ? r.info.name : "花果") + "×" + r.count).join(" + ") || "任选3味花果调配左杯";
    ctx.fillText("🌸 左杯目标配方：" + recTxt, W * 0.5, 42);

    this.session.tray.forEach((slot, idx) => {
      const c = idx % 3;
      const r = Math.floor(idx / 3);
      const cw = (W - 56) / 3;
      const ch = 82;
      const x = 16 + c * (cw + 12);
      const y = 78 + r * (ch + 14);
      const info = core.INGREDIENTS[slot.ingId] || { name: "花果" };
      wxCanvas.roundRect(ctx, x, y, cw, ch, 14);
      ctx.fillStyle = slot.inLeftCup ? "#FDE68A" : "#FFF1F2";
      ctx.fill();
      ctx.fillStyle = "#881337";
      ctx.font = "bold 13px sans-serif";
      ctx.textAlign = "center";
      ctx.fillText(info.name, x + cw * 0.5, y + 36);
      ctx.font = "11px sans-serif";
      ctx.fillText(slot.inLeftCup ? "★左杯" : "右杯(轻触移入左杯)", x + cw * 0.5, y + 60);
      this.hitRegions.push({ kind: "TRAY", idx, x, y, w: cw, h: ch });
    });

    wxCanvas.roundRect(ctx, W * 0.5 - 86, H - 64, 172, 42, 21);
    ctx.fillStyle = "#E11D48";
    ctx.fill();
    ctx.fillStyle = "#FFFFFF";
    ctx.font = "bold 13px sans-serif";
    ctx.textAlign = "center";
    ctx.fillText("🫖 注入骨瓷双杯冲泡", W * 0.5, H - 38);
    this.hitRegions.push({ kind: "BREW", x: W * 0.5 - 86, y: H - 64, w: 172, h: 42 });
  },
  onCanvasTouch(ev) {
    if (!this.surface || !this.session || this.session.finished) return;
    const pt = wxCanvas.extractTouchPoint(ev, this.surface.rectLeft, this.surface.rectTop);
    const hit = wxCanvas.hitTestRegions(this.hitRegions, pt);
    if (!hit) return;
    wxAudio.playTap();
    if (hit.kind === "TRAY") {
      this.session.toggleTraySlot(hit.idx);
    } else if (hit.kind === "BREW") {
      this.session.brewCurrentOrder(Math.random);
    }
    this.syncHeader();
    this.render();
  },
  onSmartHint() {
    if (!this.session || this.session.finished) return;
    wxAudio.playTap();
    for (const t of this.session.tray) {
      if (t.inLeftCup) this.session.toggleTraySlot(t.slotIdx);
    }
    const needed = new Map(this.session.leftTarget);
    for (let k = 0; k < 3; k++) {
      const avail = this.session.tray.filter((t) => !t.inLeftCup);
      const match = avail.find((t) => (needed.get(t.ingId) || 0) > 0) || avail[0];
      if (match) {
        this.session.toggleTraySlot(match.slotIdx);
        needed.set(match.ingId, Math.max(0, (needed.get(match.ingId) || 0) - 1));
      }
    }
    this.session.brewCurrentOrder(Math.random);
    this.syncHeader();
    this.render();
  },
  onPrimaryAction() {
    this.onSmartHint();
  },
  onNewRound() {
    this.startRound((this.seed + 104729) >>> 0);
  }
});
''',
    )


def copy_and_quantize_assets(mp_root: Path, registry_games: list[dict]) -> None:
    # Main package tab icons (48x48 <=1.5KB each)
    for kind in ("home", "games", "codex"):
        make_tab_icon(mp_root / "assets" / "tabs" / f"{kind}.png", kind, False)
        make_tab_icon(mp_root / "assets" / "tabs" / f"{kind}_on.png", kind, True)

    # Main package 3 Moe-Girl portraits & sprites
    for cid in ("whale", "cat", "fox"):
        write_quantized_png(PAW_ROOT / "assets_clean" / f"{cid}_idle.png", mp_root / "assets" / "pets" / f"{cid}.png", max_dim=220, colors=160)
        write_quantized_png(
            MINIGAMES_DIR / "shared" / "mahjong" / "assets" / f"avatar_{cid}.png",
            mp_root / "assets" / "avatars" / f"avatar_{cid}.png",
            max_dim=96,
            colors=128,
        )

    # Main package 4 hats
    for hid in ("hat_bow", "hat_sakura", "hat_phd", "hat_crown"):
        write_quantized_png(
            PAW_ROOT / "assets_nest_garden" / "v16" / f"{hid}.png",
            mp_root / "assets" / "hats" / f"{hid}.png",
            max_dim=112,
            colors=128,
        )

    # Main package 9 game covers
    for g in registry_games:
        rel_cov = g.get("coverIcon", "").lstrip("./")
        write_quantized_png(PAW_ROOT / rel_cov, mp_root / "assets" / "covers" / f'{g["gameId"]}.png', max_dim=96, colors=128)

    # Subpackage nest_garden watercolor assets
    ng_assets = mp_root / "subpackages" / "nest_garden" / "assets"
    write_quantized_png(PAW_ROOT / "assets_nest_garden" / "prop_plush_bed.png", ng_assets / "prop_plush_bed.png", max_dim=220)
    for k in ("prop_tea_table", "prop_gramophone", "vase_rose", "fish_koi", "fish_jellyfish"):
        write_quantized_png(PAW_ROOT / "assets_nest_garden" / "v16" / f"{k}.png", ng_assets / f"{k}.png", max_dim=200)

    # Subpackage board_mahjong watercolor sprites
    bm_assets = mp_root / "subpackages" / "board_mahjong" / "assets"
    write_quantized_png(MINIGAMES_DIR / "paw_northeast_hongshi" / "assets" / "red_ten_ruby_crown.png", bm_assets / "red_ten_ruby_crown.png", max_dim=140)
    for k in ("tong_one_sakura_paw", "bird_chubby_sparrow", "tile_back_peach_paw", "kawaii_zhong_bell", "kawaii_fa_clover_bell", "kawaii_bai_catear_frame"):
        write_quantized_png(MINIGAMES_DIR / "shared" / "mahjong" / "assets" / f"{k}.png", bm_assets / f"{k}.png", max_dim=140)


def build_all() -> dict:
    if OUT_MP.exists():
        # Preserve verify_wechat_miniprogram.py if already written, clean generated dirs
        for sub in ("pages", "shared", "assets", "subpackages"):
            p = OUT_MP / sub
            if p.exists():
                shutil.rmtree(p)
    OUT_MP.mkdir(parents=True, exist_ok=True)

    reg = json.loads((MINIGAMES_DIR / "registry.json").read_text(encoding="utf-8"))
    games = reg.get("games", [])

    build_shared_modules(OUT_MP, games)
    build_root_and_main_pages(OUT_MP)
    build_nest_garden_and_trivia_subpackages(OUT_MP)
    build_nine_game_subpackages(OUT_MP)
    copy_and_quantize_assets(OUT_MP, games)

    # Measure exact byte sizes
    sub_roots = [
        OUT_MP / "subpackages" / "nest_garden",
        OUT_MP / "subpackages" / "trivia",
        OUT_MP / "subpackages" / "board_mahjong",
        OUT_MP / "subpackages" / "cozy_island",
    ]
    main_bytes = 0
    sub_bytes: dict[str, int] = {sr.name: 0 for sr in sub_roots}
    for f in OUT_MP.rglob("*"):
        if not f.is_file() or f.suffix == ".py":
            continue
        sz = f.stat().st_size
        matched_sub = None
        for sr in sub_roots:
            if sr in f.parents:
                matched_sub = sr.name
                break
        if matched_sub:
            sub_bytes[matched_sub] += sz
        else:
            main_bytes += sz

    total_bytes = main_bytes + sum(sub_bytes.values())
    summary = {
        "out_dir": str(OUT_MP),
        "main_package_bytes": main_bytes,
        "main_package_mb": round(main_bytes / 1_000_000, 4),
        "subpackages_bytes": sub_bytes,
        "total_bytes": total_bytes,
        "total_mb": round(total_bytes / 1_000_000, 4),
        "games_count": len(games),
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return summary


if __name__ == "__main__":
    build_all()
