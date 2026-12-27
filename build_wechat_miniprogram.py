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
         5 款水彩头饰衣橱、25 分钟番茄钟、三轨程序化白噪音混音器、11 款原生可玩游戏入口、16 贴纸/6 花卉/8 渔获图鉴总览；
       - 分包一 (`subpackages/nest_garden`)：原生 Canvas 2D 温馨小窝 (瓷瓶插花/鱼缸游鱼喂食/下午茶/留声机) +
         后花园 (6 种水彩花卉全阶段种植收获 + 荷塘 8 鱼种张力垂钓)；
       - 分包二 (`subpackages/trivia`)：完整 253 道科学核查动物冷知识快答；
       - 分包三 (`subpackages/board_mahjong`)：7 款有原生页面的棋牌麻将无 DOM 纯内核
         (`paw_northeast_hongshi` 东北红十、`paw_sichuan_mahjong` 软萌川麻、`paw_shanxi_koudian` 山西硬扣点、
         `paw_daily_puzzle` 每日残局、`paw_reversi` 翻转棋、`paw_solitaire` 花果接龙、`paw_color_cards` 彩爪接龙)
         与软萌果冻牌面渲染器编译为小程序 CommonJS 模块 + 高分屏触控 Canvas 2D 牌桌页面；
       - 分包四 (`subpackages/cozy_island`)：4 款治愈小岛微游戏 (`paw_shell_post` 贝壳邮局、`paw_cloud_hop` 跳跳岛、
         `paw_garden_tea` 双杯花果茶、`paw_pastry_link` 午后连连看) 原生 Canvas 2D 触控页面；
    4. 诚实范围分流（v1.7.0 起随 registry 动态计算）：小程序原生仅内置以上 11 款拥有真实页面的游戏；
       registry 中其余 N-11 款（v1.7.0 为 9 款，含 `paw_pixel_nonogram` 像素数织、`paw_twentyfour` 二十四点等）
       仅在手机 H5 / Mac+Win 绿色包提供，小程序 catalog 与游戏大厅不再展示点击会 navigateTo 失败的入口，
       仅保留一行静态提示「更多 N-11 款（共 N 款）请打开手机 H5 / 电脑版畅玩」(无跳转/无外链，数字由 registry 自动计算)；
    5. 统一 `wx.getStorageSync('paw_save_v16')` 存档互通 + `《微信开发者工具3步扫码真机玩说明.txt》`。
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

# 诚实范围：以下 11 款是微信小程序内拥有真实原生页面（四件套齐全）的游戏（v1.7.0 不新增第 20 款原生页）；
# 其余 registry 游戏（v1.7.0 起为 9 款，含 paw_pixel_nonogram、paw_twentyfour）仅在手机 H5 / Mac+Win 绿色包提供。
# 小程序 catalog.js / games 页只列出本集合，避免再出现「列表有入口、点击 navigateTo 失败」的假入口。
WX_NATIVE_GAME_IDS = (
    "paw_northeast_hongshi",
    "paw_sichuan_mahjong",
    "paw_shanxi_koudian",
    "paw_daily_puzzle",
    "paw_reversi",
    "paw_solitaire",
    "paw_color_cards",
    "paw_shell_post",
    "paw_cloud_hop",
    "paw_garden_tea",
    "paw_pastry_link",
)
WX_NATIVE_GAME_ID_SET = frozenset(WX_NATIVE_GAME_IDS)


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
    registry_ids = {g["gameId"] for g in registry_games}
    missing_native = [gid for gid in WX_NATIVE_GAME_IDS if gid not in registry_ids]
    if missing_native:
        raise RuntimeError(f"Native WeChat game ids missing from minigames/registry.json: {missing_native}")
    native_games = [g for g in registry_games if g["gameId"] in WX_NATIVE_GAME_ID_SET]
    h5_only_games = [g for g in registry_games if g["gameId"] not in WX_NATIVE_GAME_ID_SET]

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

const NATIVE_GAME_IDS = ''' + json.dumps(list(WX_NATIVE_GAME_IDS), ensure_ascii=False) + ''';
const NATIVE_GAME_COUNT = ''' + str(len(native_games)) + ''';
const REGISTRY_TOTAL_GAMES = ''' + str(len(registry_games)) + ''';
const H5_ONLY_GAME_COUNT = ''' + str(len(h5_only_games)) + ''';
const H5_ONLY_GAME_IDS = ''' + json.dumps([g["gameId"] for g in h5_only_games], ensure_ascii=False) + ''';
const H5_ONLY_GAME_TITLES = ''' + json.dumps([g["title"] for g in h5_only_games], ensure_ascii=False) + ''';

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
                        "paw_daily_puzzle",
                        "paw_reversi",
                        "paw_solitaire",
                        "paw_color_cards",
                    )
                    else f'/subpackages/cozy_island/pages/{g["gameId"].replace("paw_", "")}/index'
                ),
            }
            for g in sorted(
                native_games,
                key=lambda x: (
                    ["paw_northeast_hongshi", "paw_sichuan_mahjong", "paw_shanxi_koudian", "paw_daily_puzzle"].index(x["gameId"])
                    if x["gameId"] in ["paw_northeast_hongshi", "paw_sichuan_mahjong", "paw_shanxi_koudian", "paw_daily_puzzle"]
                    else (4 if x.get("category") == "board_card" else 5)
                ),
            )
        ], ensure_ascii=False, indent=2) + ''';

const STICKERS = [
  { stickerId: "sticker_northeast_hongshi", title: "东北冰糖红十贴纸", source: "萌爪东北红十·亮牌找朋友", route: "/subpackages/board_mahjong/pages/hongshi/index" },
  { stickerId: "sticker_sichuan_mahjong", title: "巴蜀盖碗川麻贴纸", source: "萌爪川麻·血战血流", route: "/subpackages/board_mahjong/pages/sichuan/index" },
  { stickerId: "sticker_shanxi_koudian", title: "晋韵茶院扣点贴纸", source: "晋韵萌爪·山西硬扣点", route: "/subpackages/board_mahjong/pages/shanxi/index" },
  { stickerId: "sticker_daily_puzzle", title: "每日萌爪破局宗师贴纸", source: "每日一分钟·萌爪残局", route: "/subpackages/board_mahjong/pages/daily_puzzle/index" },
  { stickerId: "sticker_paw_forest_reversi", title: "森林翻转棋纪念贴纸", source: "萌爪森林·翻转棋", route: "/subpackages/board_mahjong/pages/reversi/index" },
  { stickerId: "sticker_garden_solitaire", title: "四季花牌接龙贴纸", source: "四季花园·花果纸牌接龙", route: "/subpackages/board_mahjong/pages/solitaire/index" },
  { stickerId: "sticker_tea_party_color_cards", title: "小窝彩爪茶会贴纸", source: "小窝茶会·彩爪接龙牌", route: "/subpackages/board_mahjong/pages/color_cards/index" },
  { stickerId: "sticker_moon_shell_post", title: "月光贝壳邮戳", source: "月光贝壳邮局", route: "/subpackages/cozy_island/pages/shell_post/index" },
  { stickerId: "sticker_starlight_cloud_hop", title: "云端摘星旅行贴纸", source: "云端星光跳跳岛", route: "/subpackages/cozy_island/pages/cloud_hop/index" },
  { stickerId: "sticker_garden_afternoon_tea", title: "花园午后茶会贴纸", source: "花园午后·双杯花果茶", route: "/subpackages/cozy_island/pages/garden_tea/index" },
  { stickerId: "sticker_pastry_link", title: "萌爪和菓子食盒贴纸", source: "萌爪点心铺·午后连连看", route: "/subpackages/cozy_island/pages/pastry_link/index" },
  { stickerId: "stk_garden_first_bloom", title: "初绽花语纪念章", source: "后花园种花收获", route: "/subpackages/nest_garden/pages/garden/index" },
  { stickerId: "stk_pond_first_catch", title: "荷塘初钓纪念章", source: "后花园荷塘垂钓", route: "/subpackages/nest_garden/pages/garden/index" },
  { stickerId: "stk_cozy_nest_decorator", title: "暖窝筑梦纪念章", source: "温馨小窝生态互动", route: "/subpackages/nest_garden/pages/nest/index" },
  { stickerId: "stk_trivia_scholar", title: "博学萌爪纪念章", source: "253题动物冷知识快答", route: "/subpackages/trivia/pages/quiz/index" },
  { stickerId: "stk_quiet_desk_companion", title: "静默伴读纪念章", source: "番茄钟专注伴读", route: "/pages/home/index" }
];

const HIDDEN_VISITORS = [
  { id: "rainbell_frog", name: "雨铃青蛙·滴答", title: "暮雨听铃客", sprite: "/assets/visitors/visitor_rainbell_frog.png", clue: "黄昏把细雨声送到窗边，晴空绣球花下，黄铜小铃正等一滴雨来敲门。", bio: "水蓝圆润的小雨蛙披着鹅黄雨披，提着黄铜雨铃，喜欢给窗台的花讲云朵旅行的故事。", lines: ["滴答轻晃黄铜小铃，把窗边的一滴细雨摇成了问候呢♪", "鹅黄雨披鼓起圆圆一角，里面藏着刚收好的暮色呀♡"] },
  { id: "hearth_hedgehog", name: "壁炉栗子猬·团栗", title: "炉边伴读客", sprite: "/assets/visitors/visitor_hearth_hedgehog.png", clue: "静谧星夜里，让暖炉柴火声陪你专注伴读，书页边便会飘来甜栗香。", bio: "暖栗棕的小刺猬圆得像颗栗子，围着莓红围巾，抱着烤甜栗，最爱守在书页旁陪人阅读。", lines: ["团栗把烤甜栗捧高一点，让香甜的热气先来问候你♡", "莓红围巾轻轻晃了晃，它已经选好今晚陪读的位置☆"] },
  { id: "foam_otter", name: "海沫小水獭·泡泡", title: "午后拾贝客", sprite: "/assets/visitors/visitor_foam_otter.png", clue: "慵懒午后，让月湾海浪声漫过窗台的月光白百合，粉色贝光便会浮近。", bio: "奶茶可可色的小海獭软乎乎的，肚皮上抱着微光粉珍珠贝壳，喜欢把午后过成轻轻摇晃的海湾。", lines: ["泡泡拍拍圆肚皮，粉色贝壳就在柔软绒毛上轻轻发亮✧", "它把小爪搭在胸前，邀请你和午后的海浪一起摇晃♪"] },
  { id: "starlight_owl", name: "星夜猫头鹰·星羽", title: "提灯守页客", sprite: "/assets/visitors/visitor_starlight_owl.png", clue: "静谧星夜，让细雨与暖炉双声伴读，窗台星夜流光玫瑰会迎来一盏小灯。", bio: "雪白渐染暮紫的小圆猫头鹰戴着星月睡帽，提着暖金小灯，喜欢替夜读的人照亮书页边的小花。", lines: ["星羽把小提灯抬高一点，让暖金光刚好落在书页边✧", "星月睡帽轻轻歪向一旁，它眨眼送来一枚圆圆月亮☾"] },
  { id: "dew_bunny", name: "晨露垂耳兔·绒雪", title: "晨光温茶客", sprite: "/assets/visitors/visitor_dew_bunny.png", clue: "清新晨间，轻柔细雨或晨海潮声拂过窗台晨露小雏菊，暖茶香便悄悄靠近。", bio: "奶白微粉的蓬松垂耳兔戴着洋甘菊花环，捧着暖瓷茶杯，喜欢把晨光和花香一起分享给桌边的人。", lines: ["绒雪把暖瓷茶杯捧近一点，让清甜茶香先绕着你坐下♡", "两只垂耳随着点头轻轻摇晃，花环也跟着问候晨光✿"] },
  { id: "shiba_finch", name: "花窗小柴雀·暖啾", title: "衔花送暖客", sprite: "/assets/visitors/visitor_shiba_finch.png", clue: "午后或黄昏暖光里，海浪与暖炉声携着微风，轻拂窗台蜜桃郁金香。", bio: "橘金奶白的小长尾山雀圆滚滚的，系着樱花丝带、衔着蜜桃花瓣，喜欢把暖光送到每个桌角。", lines: ["暖啾把蜜桃花瓣放在桌边，再用圆圆胸脯轻轻行礼✿", "樱花丝带随着小脑袋一晃，像有一阵微风路过窗前♡"] }
];

module.exports = {
  CHARS,
  SHOP_HATS,
  FLOWERS,
  FISH_CATALOG,
  GAMES,
  NATIVE_GAME_IDS,
  NATIVE_GAME_COUNT,
  REGISTRY_TOTAL_GAMES,
  H5_ONLY_GAME_COUNT,
  H5_ONLY_GAME_IDS,
  H5_ONLY_GAME_TITLES,
  STICKERS,
  HIDDEN_VISITORS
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
    settledResultIds: [],
    focusCustomMin: 35,
    focusTimer: {
      status: "idle",
      sessionId: "",
      durationMin: 25,
      totalDurationMs: 1500000,
      targetEndTs: 0,
      pausedRemainingMs: 0,
      soundMode: "silent"
    },
    focusLedger: {
      settledSessionIds: [],
      dailyMinutesByDate: {},
      dailySessionsByDate: {},
      totalMinutes: 0,
      totalSessions: 0
    }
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
  out.focusCustomMin = Math.max(5, Math.min(120, Math.round(Number(out.focusCustomMin) || 35)));
  out.focusTimer = Object.assign({
    status: "idle", sessionId: "", durationMin: 25, totalDurationMs: 1500000, targetEndTs: 0, pausedRemainingMs: 0, soundMode: "silent"
  }, out.focusTimer || {});
  out.focusLedger = Object.assign({
    settledSessionIds: [], dailyMinutesByDate: {}, dailySessionsByDate: {}, totalMinutes: 0, totalSessions: 0
  }, out.focusLedger || {});
  out.focusLedger.settledSessionIds = Array.isArray(out.focusLedger.settledSessionIds)
    ? out.focusLedger.settledSessionIds.slice(-200)
    : [];
  out.focusLedger.dailyMinutesByDate = Object.assign({}, out.focusLedger.dailyMinutesByDate || {});
  out.focusLedger.dailySessionsByDate = Object.assign({}, out.focusLedger.dailySessionsByDate || {});
  const curDay = todayLabel();
  const cr = Object.assign({}, out.careReminders || {});
  const rawPrefs = Object.assign({}, cr.preferences || {});
  const defMins = { water: 45, eyes: 30, stretch: 60 };
  const cleanPrefs = {};
  for (const t of ["water", "eyes", "stretch"]) {
    const rp = Object.assign({}, rawPrefs[t] || {});
    const en = rp.enabled === true;
    const iv = Math.max(30, Math.min(180, Math.round(Number(rp.intervalMin) || defMins[t])));
    cleanPrefs[t] = {
      enabled: en,
      intervalMin: iv,
      nextDueTs: en ? (Number(rp.nextDueTs) > 0 ? Number(rp.nextDueTs) : Date.now() + iv * 60000) : null,
      snoozeUntilTs: (en && Number(rp.snoozeUntilTs) > 0) ? Number(rp.snoozeUntilTs) : null
    };
  }
  const sameCareDay = cr.day === curDay;
  out.careReminders = {
    preferences: cleanPrefs,
    deferredTypes: Array.isArray(cr.deferredTypes) ? ["water", "eyes", "stretch"].filter((t) => cr.deferredTypes.includes(t) && cleanPrefs[t].enabled) : [],
    activeBubble: (!sameCareDay || cr.dndDate === curDay || !cr.activeBubble || !cr.activeBubble.eventId) ? null : cr.activeBubble,
    dndDate: cr.dndDate === curDay ? curDay : null,
    day: curDay,
    todayCounts: sameCareDay ? Object.assign({ water: 0, eyes: 0, stretch: 0 }, cr.todayCounts || {}) : { water: 0, eyes: 0, stretch: 0 },
    dailyRewardedCheckIns: sameCareDay ? Math.max(0, Math.min(8, Math.round(Number(cr.dailyRewardedCheckIns) || 0))) : 0,
    completedIds: Array.isArray(cr.completedIds) ? cr.completedIds.slice(-200) : [],
    sequence: Math.max(0, Math.round(Number(cr.sequence) || 0))
  };
  const gh = Object.assign({}, out.gardenHelper || {});
  const ghHid = ["whale", "cat", "fox"].includes(gh.helperId) ? gh.helperId : "whale";
  const ghClaimed = Array.isArray(gh.claimedWindowIds) ? gh.claimedWindowIds.slice(-200) : [];
  out.gardenHelper = {
    enabled: Boolean(gh.enabled),
    helperId: ghHid,
    helperAssignedAt: Math.max(0, Math.round(Number(gh.helperAssignedAt) || 0)),
    lastHarvestTs: Math.max(0, Math.round(Number(gh.lastHarvestTs) || Number(gh.helperAssignedAt) || 0)),
    pendingReport: (gh.pendingReport && gh.pendingReport.harvestWindowId && !ghClaimed.includes(gh.pendingReport.harvestWindowId)) ? gh.pendingReport : null,
    claimedWindowIds: ghClaimed,
    totalFlowersHarvested: Math.max(0, Math.round(Number(gh.totalFlowersHarvested) || 0)),
    totalCoinsHarvested: Math.max(0, Math.round(Number(gh.totalCoinsHarvested) || 0)),
    harvestedBySpecies: Object.assign({ daisy: 0, tulip: 0, hydrangea: 0, lily: 0, snowlotus: 0, starrose: 0 }, gh.harvestedBySpecies || {})
  };
  const td = Object.assign({}, out.dailyTodos || {});
  const tdDay = (typeof td.day === "string" && /^\d{4}-\d{2}-\d{2}$/.test(td.day)) ? td.day : curDay;
  out.dailyTodos = {
    day: tdDay,
    sequence: Math.max(0, Math.round(Number(td.sequence) || 0)),
    items: Array.isArray(td.items) ? td.items.slice(0, 3) : [],
    carryoverCandidates: Array.isArray(td.carryoverCandidates) ? td.carryoverCandidates.slice(0, 3) : [],
    rewardedTodoIds: (td.rewardedTodoIds && typeof td.rewardedTodoIds === "object") ? Object.assign({}, td.rewardedTodoIds) : {},
    rewardedCardDates: (td.rewardedCardDates && typeof td.rewardedCardDates === "object") ? Object.assign({}, td.rewardedCardDates) : {},
    activeFocusTodoId: typeof td.activeFocusTodoId === "string" ? td.activeFocusTodoId : null,
    dailyCard: (td.dailyCard && typeof td.dailyCard === "object") ? td.dailyCard : null,
    archive: Array.isArray(td.archive) ? td.archive.slice(0, 7) : [],
    careDailyByDate: (td.careDailyByDate && typeof td.careDailyByDate === "object") ? Object.assign({}, td.careDailyByDate) : {},
    gardenDailyByDate: (td.gardenDailyByDate && typeof td.gardenDailyByDate === "object") ? Object.assign({}, td.gardenDailyByDate) : {},
    gamesDailyByDate: (td.gamesDailyByDate && typeof td.gamesDailyByDate === "object") ? Object.assign({}, td.gamesDailyByDate) : {}
  };
  const vs = Object.assign({}, out.visitors || {});
  out.visitors = {
    unlocked: (vs.unlocked && typeof vs.unlocked === "object") ? Object.assign({}, vs.unlocked) : {},
    rewardedIds: (vs.rewardedIds && typeof vs.rewardedIds === "object") ? Object.assign({}, vs.rewardedIds) : {},
    lastLines: (vs.lastLines && typeof vs.lastLines === "object") ? Object.assign({}, vs.lastLines) : {},
    lastPassiveAt: (vs.lastPassiveAt && typeof vs.lastPassiveAt === "object") ? Object.assign({}, vs.lastPassiveAt) : {},
    recent5: Array.isArray(vs.recent5) ? vs.recent5.slice(-5) : [],
    consecutiveMisses: Math.max(0, Math.round(Number(vs.consecutiveMisses) || 0)),
    rain: Math.max(0, Math.min(100, Number(vs.rain) || 0)),
    waves: Math.max(0, Math.min(100, Number(vs.waves) || 0)),
    fire: Math.max(0, Math.min(100, Number(vs.fire) || 0)),
    timeMood: ["morning", "afternoon", "dusk", "night"].includes(vs.timeMood) ? vs.timeMood : "dusk",
    flowerId: typeof vs.flowerId === "string" ? vs.flowerId : "hydrangea"
  };
  const qd = Object.assign({}, out.quietDesk || {});
  out.quietDesk = {
    dockMode: ["right_thumb", "left_thumb", "bottom_peek"].includes(qd.dockMode) ? qd.dockMode : "right_thumb",
    intensityTier: ["silent_still", "gentle_micro", "lively"].includes(qd.intensityTier) ? qd.intensityTier : "gentle_micro",
    touchAvoidanceOn: qd.touchAvoidanceOn !== false,
    ghostPassthrough: Boolean(qd.ghostPassthrough),
    activeMicroId: typeof qd.activeMicroId === "string" ? qd.activeMicroId : "gentle_blink",
    noParkZones: Array.isArray(qd.noParkZones) ? qd.noParkZones.slice(0, 8) : []
  };
  const mb = Object.assign({}, out.memoryBook || {});
  out.memoryBook = {
    seq: Math.max(0, Math.round(Number(mb.seq) || 0)),
    readTodoTextAllowed: false,
    lastProactiveWhisperDay: typeof mb.lastProactiveWhisperDay === "string" ? mb.lastProactiveWhisperDay : "",
    lastCitedByMemId: (mb.lastCitedByMemId && typeof mb.lastCitedByMemId === "object") ? Object.assign({}, mb.lastCitedByMemId) : {},
    todayWhisper: (mb.todayWhisper && typeof mb.todayWhisper === "object") ? mb.todayWhisper : null,
    entries: Array.isArray(mb.entries) ? mb.entries.slice(0, 600) : []
  };
  const pw = Object.assign({}, out.patchwork || {});
  out.patchwork = {
    seq: Math.max(1, Math.round(Number(pw.seq) || 1)),
    activeTemplateId: typeof pw.activeTemplateId === "string" ? pw.activeTemplateId : "quilt_tpl_01",
    coActionId: typeof pw.coActionId === "string" ? pw.coActionId : "whale_thread",
    unlockedSwatches: (pw.unlockedSwatches && typeof pw.unlockedSwatches === "object") ? Object.assign({}, pw.unlockedSwatches) : { fab_paw_doudizhu_1: { day: todayLabel(), sourceId: "paw_doudizhu", count: 1 } },
    dailySourceCounts: (pw.dailySourceCounts && typeof pw.dailySourceCounts === "object") ? Object.assign({}, pw.dailySourceCounts) : {},
    settledNonces: Array.isArray(pw.settledNonces) ? pw.settledNonces.slice(-300) : [],
    placements: Array.isArray(pw.placements) ? pw.placements.slice(0, 12) : [],
    undoStack: Array.isArray(pw.undoStack) ? pw.undoStack.slice(-30) : [],
    savedWorks: Array.isArray(pw.savedWorks) ? pw.savedWorks.slice(0, 24) : [],
    nestHungWorkId: typeof pw.nestHungWorkId === "string" ? pw.nestHungWorkId : ""
  };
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
  const gDay = todayLabel();
  if (st.dailyTodos) {
    const gmPrev = (st.dailyTodos.gamesDailyByDate || {})[gDay] || { played: 0, coins: 0, bestTitle: "" };
    st.dailyTodos.gamesDailyByDate[gDay] = {
      played: Number(gmPrev.played || 0) + 1,
      coins: Number(gmPrev.coins || 0) + coinsGain,
      bestTitle: String(p.title || gid)
    };
  }
  if (completed) {
    grantPatchworkSwatchInState(st, gid, "完成" + String(p.title || gid) + "有效对局", gDay, rid ? "wxmg_pw:" + rid : "");
  }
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

function settleFocusSession(sessionId, durationMin, nowMs) {
  const st = loadState();
  const sid = typeof sessionId === "string" ? sessionId.trim().slice(0, 96) : "";
  if (!sid) {
    return { deduplicated: false, completed: false, coinsGain: 0, loveGain: 0, minutesAdded: 0 };
  }
  if (!Array.isArray(st.focusLedger.settledSessionIds)) st.focusLedger.settledSessionIds = [];
  if (st.focusLedger.settledSessionIds.includes(sid)) {
    return { deduplicated: true, completed: false, coinsGain: 0, loveGain: 0, minutesAdded: 0 };
  }
  st.focusLedger.settledSessionIds.push(sid);
  if (st.focusLedger.settledSessionIds.length > 200) {
    st.focusLedger.settledSessionIds = st.focusLedger.settledSessionIds.slice(-200);
  }
  const mins = Math.max(5, Math.min(120, Math.round(Number(durationMin) || 25)));
  const coinsGain = Math.min(60, Math.max(12, mins));
  const loveGain = Math.min(25, Math.max(6, Math.round(mins * 0.4)));
  const d = new Date(Number(nowMs) || Date.now());
  const day = d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0");
  st.focusLedger.dailyMinutesByDate[day] = Number(st.focusLedger.dailyMinutesByDate[day] || 0) + mins;
  st.focusLedger.dailySessionsByDate[day] = Number(st.focusLedger.dailySessionsByDate[day] || 0) + 1;
  st.focusLedger.totalMinutes = Number(st.focusLedger.totalMinutes || 0) + mins;
  st.focusLedger.totalSessions = Number(st.focusLedger.totalSessions || 0) + 1;
  st.coins += coinsGain;
  addLove(st, loveGain);
  if (!st.unlockedStickers.includes("stk_quiet_desk_companion")) st.unlockedStickers.push("stk_quiet_desk_companion");
  if (!st.codex.stickers["stk_quiet_desk_companion"]) st.codex.stickers["stk_quiet_desk_companion"] = day;
  st.focusTimer = {
    status: "idle",
    sessionId: "",
    durationMin: mins,
    totalDurationMs: mins * 60000,
    targetEndTs: 0,
    pausedRemainingMs: 0,
    soundMode: (st.focusTimer && st.focusTimer.soundMode) || "silent"
  };
  if (st.dailyTodos && st.dailyTodos.activeFocusTodoId) {
    const linked = (st.dailyTodos.items || []).find((x) => x.id === st.dailyTodos.activeFocusTodoId);
    if (linked) linked.focusMinutes = Number(linked.focusMinutes || 0) + mins;
    st.dailyTodos.activeFocusTodoId = null;
  }
  const mergedCare = flushCareAfterFocus(st, Number(nowMs) || Date.now());
  saveState(st);
  return { deduplicated: false, completed: true, coinsGain, loveGain, minutesAdded: mins, unlockedStickerId: "stk_quiet_desk_companion", mergedCare };
}

function getFocusStats(nowMs) {
  const st = loadState();
  const fl = st.focusLedger || {};
  const ts = Number(nowMs) || Date.now();
  const d0 = new Date(ts);
  const day = d0.getFullYear() + "-" + String(d0.getMonth() + 1).padStart(2, "0") + "-" + String(d0.getDate()).padStart(2, "0");
  const mon = new Date(ts);
  mon.setHours(12, 0, 0, 0);
  mon.setDate(mon.getDate() - ((mon.getDay() + 6) % 7));
  let weekMinutes = 0;
  for (let i = 0; i < 7; i++) {
    const di = new Date(mon.getTime());
    di.setDate(mon.getDate() + i);
    const ki = di.getFullYear() + "-" + String(di.getMonth() + 1).padStart(2, "0") + "-" + String(di.getDate()).padStart(2, "0");
    weekMinutes += Number((fl.dailyMinutesByDate || {})[ki] || 0);
  }
  const badge = weekMinutes >= 300 ? "🏡 星海小屋" : (weekMinutes >= 180 ? "🏮 冬樱暖灯" : (weekMinutes >= 90 ? "🐾 暖阳软垫" : (weekMinutes >= 25 ? "🐚 微光贝壳" : "🌱 静心启程")));
  const nextTarget = weekMinutes < 25 ? 25 : (weekMinutes < 90 ? 90 : (weekMinutes < 180 ? 180 : 300));
  return {
    todaySessions: Number((fl.dailySessionsByDate || {})[day] || 0),
    todayMinutes: Number((fl.dailyMinutesByDate || {})[day] || 0),
    weekMinutes,
    totalMinutes: Number(fl.totalMinutes || 0),
    totalSessions: Number(fl.totalSessions || 0),
    badge,
    nextTarget
  };
}

const WX_CARE_TYPES = ["water", "eyes", "stretch"];
const WX_CARE_META = {
  water: { icon: "💧", label: "温柔喝水", doneBtn: "✓ 已喝水", phrase: "喝一小口温水", defMin: 45 },
  eyes: { icon: "🌿", label: "远眺护眼", doneBtn: "✓ 已护眼", phrase: "望望远处歇歇眼", defMin: 30 },
  stretch: { icon: "🧘", label: "久坐舒展", doneBtn: "✓ 已舒展", phrase: "起身伸个小懒腰", defMin: 60 }
};

function emitWxCareBubble(st, types, nowMs, merged) {
  const c = st.careReminders;
  const ord = WX_CARE_TYPES.filter((t) => types.includes(t) && c.preferences[t] && c.preferences[t].enabled);
  if (!ord.length) return null;
  for (const t of ord) {
    c.preferences[t].nextDueTs = nowMs + c.preferences[t].intervalMin * 60000;
    c.preferences[t].snoozeUntilTs = null;
  }
  c.sequence = Number(c.sequence || 0) + 1;
  const ph = ord.map((t) => WX_CARE_META[t].phrase).join("、");
  const text = (merged || ord.length > 1)
    ? "✨ 专注时光告一段落，若此刻方便，可以" + ph + "，按自己的节奏歇一歇～"
    : WX_CARE_META[ord[0]].icon + " 桌边暖光轻轻提醒：有空时可以" + WX_CARE_META[ord[0]].phrase + "，不完成也零扣分无压力～";
  const doneBtn = "✓ " + ord.map((t) => WX_CARE_META[t].doneBtn.replace("✓ ", "")).join("/") + " (+小鼓励)";
  c.activeBubble = {
    eventId: "wxcare_" + c.sequence + "_" + nowMs,
    types: ord,
    merged: Boolean(merged || ord.length > 1),
    text,
    doneBtn
  };
  return c.activeBubble;
}

function flushCareAfterFocus(st, nowMs) {
  const c = st.careReminders;
  if (!c) return null;
  const due = WX_CARE_TYPES.filter((t) => {
    const p = c.preferences[t];
    return p && p.enabled && Math.max(Number(p.nextDueTs || Infinity), Number(p.snoozeUntilTs || 0)) <= nowMs;
  });
  const set = new Set((c.deferredTypes || []).concat(due));
  const pend = WX_CARE_TYPES.filter((t) => set.has(t) && c.preferences[t] && c.preferences[t].enabled);
  c.deferredTypes = [];
  if (c.dndDate !== c.day && pend.length > 0) {
    return emitWxCareBubble(st, pend, nowMs, true);
  }
  return null;
}

function reconcileCareReminders(nowMs) {
  const ts = Number(nowMs) || Date.now();
  const st = loadState();
  const c = st.careReminders;
  const focusBusy = Boolean(st.focusTimer && (st.focusTimer.status === "running" || st.focusTimer.status === "paused"));
  const due = WX_CARE_TYPES.filter((t) => {
    const p = c.preferences[t];
    return p && p.enabled && Math.max(Number(p.nextDueTs || Infinity), Number(p.snoozeUntilTs || 0)) <= ts;
  });
  if (focusBusy) {
    const set = new Set((c.deferredTypes || []).concat(due));
    if (c.activeBubble && Array.isArray(c.activeBubble.types)) {
      c.activeBubble.types.forEach((t) => set.add(t));
    }
    c.activeBubble = null;
    c.deferredTypes = WX_CARE_TYPES.filter((t) => set.has(t) && c.preferences[t].enabled);
    due.forEach((t) => {
      c.preferences[t].nextDueTs = ts + c.preferences[t].intervalMin * 60000;
      c.preferences[t].snoozeUntilTs = null;
    });
    saveState(st);
    return null;
  }
  if (c.dndDate === c.day) {
    c.activeBubble = null;
    saveState(st);
    return null;
  }
  if (!c.activeBubble) {
    const pend = WX_CARE_TYPES.filter((t) => ((c.deferredTypes || []).includes(t) || due.includes(t)) && c.preferences[t].enabled);
    if (pend.length) {
      const wasDef = (c.deferredTypes || []).length > 0;
      c.deferredTypes = [];
      emitWxCareBubble(st, pend, ts, wasDef || pend.length > 1);
      saveState(st);
    }
  }
  return c.activeBubble;
}

function setCarePreference(type, patch, nowMs) {
  const ts = Number(nowMs) || Date.now();
  const st = loadState();
  if (!WX_CARE_META[type]) return null;
  const c = st.careReminders;
  const p = c.preferences[type];
  const wasEn = p.enabled;
  const prevIv = p.intervalMin;
  if (patch && "enabled" in patch) p.enabled = Boolean(patch.enabled);
  if (patch && "intervalMin" in patch) {
    p.intervalMin = Math.max(30, Math.min(180, Math.round(Number(patch.intervalMin) || WX_CARE_META[type].defMin)));
  }
  if (!p.enabled) {
    p.nextDueTs = null;
    p.snoozeUntilTs = null;
    c.deferredTypes = (c.deferredTypes || []).filter((t) => t !== type);
    if (c.activeBubble && Array.isArray(c.activeBubble.types)) {
      c.activeBubble.types = c.activeBubble.types.filter((t) => t !== type);
      if (!c.activeBubble.types.length) c.activeBubble = null;
    }
  } else if (!wasEn || prevIv !== p.intervalMin) {
    const dueInMs = (patch && Number(patch._testDueInMs) >= 50) ? Math.round(Number(patch._testDueInMs)) : p.intervalMin * 60000;
    p.nextDueTs = ts + dueInMs;
    p.snoozeUntilTs = null;
  }
  saveState(st);
  reconcileCareReminders(ts);
  return st.careReminders.preferences[type];
}

function completeCareReminder(eventId, nowMs) {
  const ts = Number(nowMs) || Date.now();
  const st = loadState();
  const c = st.careReminders;
  const eid = typeof eventId === "string" && eventId.trim() ? eventId.trim() : (c.activeBubble ? c.activeBubble.eventId : "");
  if (!eid) return { deduplicated: false, completed: false, coinsGain: 0, loveGain: 0 };
  if (c.completedIds.includes(eid)) return { deduplicated: true, completed: false, coinsGain: 0, loveGain: 0 };
  reconcileCareReminders(ts);
  if (!c.activeBubble || c.activeBubble.eventId !== eid) return { deduplicated: false, completed: false, coinsGain: 0, loveGain: 0 };
  c.completedIds.push(eid);
  if (c.completedIds.length > 200) c.completedIds = c.completedIds.slice(-200);
  const types = c.activeBubble.types.slice();
  types.forEach((t) => { c.todayCounts[t] = Number(c.todayCounts[t] || 0) + 1; });
  if (st.dailyTodos) {
    st.dailyTodos.careDailyByDate[c.day] = Object.assign({}, c.todayCounts);
  }
  const reward = Number(c.dailyRewardedCheckIns || 0) < 8;
  const coinsGain = reward ? 4 : 0;
  const loveGain = reward ? 3 : 0;
  if (reward) {
    c.dailyRewardedCheckIns = Number(c.dailyRewardedCheckIns || 0) + 1;
    st.coins += coinsGain;
    addLove(st, loveGain);
  }
  c.activeBubble = null;
  saveState(st);
  return { deduplicated: false, completed: true, eventId: eid, coinsGain, loveGain, todayCounts: Object.assign({}, c.todayCounts) };
}

function snoozeCareReminder(minutes, nowMs) {
  const ts = Number(nowMs) || Date.now();
  const mins = Math.max(5, Math.min(60, Math.round(Number(minutes) || 15)));
  const st = loadState();
  const c = st.careReminders;
  if (!c.activeBubble) return { snoozed: false };
  c.activeBubble.types.forEach((t) => {
    c.preferences[t].snoozeUntilTs = ts + mins * 60000;
    c.preferences[t].nextDueTs = c.preferences[t].snoozeUntilTs;
  });
  c.activeBubble = null;
  saveState(st);
  return { snoozed: true, snoozeMin: mins };
}

function enableCareTodayDnd(nowMs) {
  const ts = Number(nowMs) || Date.now();
  const st = loadState();
  const c = st.careReminders;
  c.dndDate = c.day;
  c.activeBubble = null;
  saveState(st);
  reconcileCareReminders(ts);
  return { dndToday: true, dndDate: c.dndDate };
}

function getCareStats() {
  const st = loadState();
  const c = st.careReminders || {};
  const prefs = c.preferences || {};
  const anyEnabled = WX_CARE_TYPES.some((t) => Boolean(prefs[t] && prefs[t].enabled));
  return {
    anyEnabled,
    dndToday: c.dndDate === c.day,
    todayCounts: Object.assign({ water: 0, eyes: 0, stretch: 0 }, c.todayCounts || {}),
    preferences: prefs,
    activeBubble: c.activeBubble || null,
    deferredTypes: (c.deferredTypes || []).slice()
  };
}

// PAW-204 WeChat Mini Program Deterministic Offline Garden Helper (24h Cap, 0 Wilting, Clock-Rollback Safe, 100x Idempotent)
const WX_GH_FLOWERS = ["daisy", "tulip", "hydrangea", "lily", "snowlotus", "starrose"];
const WX_GH_COINS = { daisy: 6, tulip: 9, hydrangea: 12, lily: 12, snowlotus: 15, starrose: 22 };
const WX_GH_MIN_MS = 5 * 60 * 1000;
const WX_GH_MAX_MS = 24 * 60 * 60 * 1000;
const WX_GH_HOUR_MS = 60 * 60 * 1000;
const WX_GH_FIRST4 = {
  whale: ["hydrangea", "daisy", "snowlotus", "starrose"],
  cat: ["lily", "tulip", "hydrangea", "starrose"],
  fox: ["snowlotus", "starrose", "daisy", "tulip"]
};
const WX_GH_NEXT20 = [
  "lily", "tulip", "daisy", "hydrangea", "snowlotus", "starrose", "daisy", "tulip", "hydrangea", "lily",
  "daisy", "tulip", "hydrangea", "lily", "daisy", "tulip", "hydrangea", "lily", "tulip", "tulip"
];
const WX_GH_KNOTS = [
  { ms: WX_GH_MIN_MS, flowers: 1, love: 2 },
  { ms: WX_GH_HOUR_MS, flowers: 4, love: 6 },
  { ms: 8 * WX_GH_HOUR_MS, flowers: 14, love: 15 },
  { ms: WX_GH_MAX_MS, flowers: 24, love: 25 }
];

function interpWxGh(effMs, key) {
  if (effMs < WX_GH_MIN_MS) return 0;
  for (let i = 1; i < WX_GH_KNOTS.length; i++) {
    const l = WX_GH_KNOTS[i - 1], r = WX_GH_KNOTS[i];
    if (effMs <= r.ms) return l[key] + Math.floor(((effMs - l.ms) * (r[key] - l[key])) / (r.ms - l.ms));
  }
  return WX_GH_KNOTS[WX_GH_KNOTS.length - 1][key];
}

function computeOfflineGardenYield(helperId, lastHarvestTs, nowMs) {
  const cid = WX_GH_FIRST4[helperId] ? helperId : "whale";
  const anchor = Math.max(0, Math.round(Number(lastHarvestTs) || 0));
  const now = Math.max(0, Math.round(Number(nowMs) || 0));
  const clockRollbackProtected = anchor > 0 && now < anchor;
  const rawDeltaMs = (anchor <= 0 || clockRollbackProtected) ? 0 : (now - anchor);
  const effectiveMs = Math.min(rawDeltaMs, WX_GH_MAX_MS);
  const totalFlowers = interpWxGh(effectiveMs, "flowers");
  const flowers = { daisy: 0, tulip: 0, hydrangea: 0, lily: 0, snowlotus: 0, starrose: 0 };
  const seq = WX_GH_FIRST4[cid].concat(WX_GH_NEXT20);
  for (let i = 0; i < totalFlowers; i++) flowers[seq[i]] += 1;
  const baseVal = WX_GH_FLOWERS.reduce((s, f) => s + flowers[f] * WX_GH_COINS[f], 0);
  const bucket = Math.floor(effectiveMs / WX_GH_MIN_MS);
  return {
    helperId: cid,
    lastHarvestTs: anchor,
    harvestWindowId: "gh_" + cid + "_" + anchor + "_" + bucket,
    rawDeltaMs,
    effectiveMs,
    clockRollbackProtected,
    cappedAt24h: rawDeltaMs >= WX_GH_MAX_MS,
    eligible: effectiveMs >= WX_GH_MIN_MS,
    flowers,
    totalFlowers,
    coinsGain: Math.round((baseVal * 4) / 5),
    loveGain: interpWxGh(effectiveMs, "love"),
    wiltedCount: 0,
    penaltyCoins: 0
  };
}

function assignGardenHelper(helperId, nowMs) {
  const ts = Number(nowMs) || Date.now();
  const st = loadState();
  const cid = ["whale", "cat", "fox"].includes(helperId) ? helperId : "whale";
  st.gardenHelper.enabled = true;
  st.gardenHelper.helperId = cid;
  st.gardenHelper.helperAssignedAt = ts;
  if (!st.gardenHelper.pendingReport) st.gardenHelper.lastHarvestTs = ts;
  saveState(st);
  return st.gardenHelper;
}

function pauseGardenHelper() {
  const st = loadState();
  st.gardenHelper.enabled = false;
  saveState(st);
  return st.gardenHelper;
}

function evaluateGardenHelper(nowMs) {
  const ts = Number.isFinite(Number(nowMs)) ? Math.round(Number(nowMs)) : Date.now();
  const st = loadState();
  const g = st.gardenHelper;
  if (!g.enabled || g.lastHarvestTs <= 0 || ts < g.lastHarvestTs) return null;
  if (g.pendingReport && !g.claimedWindowIds.includes(g.pendingReport.harvestWindowId)) return g.pendingReport;
  const rep = computeOfflineGardenYield(g.helperId, g.lastHarvestTs, ts);
  if (!rep.eligible || g.claimedWindowIds.includes(rep.harvestWindowId)) return null;
  const mins = Math.max(5, Math.round(rep.effectiveMs / 60000));
  const durTxt = rep.cappedAt24h ? "24小时(满篮封顶)" : (mins >= 60 ? Math.floor(mins / 60) + "小时" : mins + "分钟");
  const names = { whale: "🐳汐汐", cat: "🐱奶橘", fox: "🦊雪团" };
  g.pendingReport = Object.assign({}, rep, {
    evaluatedAtMs: ts,
    durTxt,
    line: names[g.helperId] + "：离开" + durTxt + "期间已收好 " + rep.totalFlowers + " 朵鲜花，花田永不枯萎～"
  });
  saveState(st);
  return g.pendingReport;
}

function claimOfflineGardenHarvest(windowId, nowMs) {
  const ts = Number(nowMs) || Date.now();
  const st = loadState();
  const g = st.gardenHelper;
  const wid = (typeof windowId === "string" && windowId.trim()) ? windowId.trim() : (g.pendingReport ? g.pendingReport.harvestWindowId : "");
  if (!wid) return { deduplicated: false, claimed: false, extraFlowers: 0, extraCoins: 0 };
  if (g.claimedWindowIds.includes(wid)) return { deduplicated: true, claimed: false, extraFlowers: 0, extraCoins: 0 };
  if (!g.pendingReport || g.pendingReport.harvestWindowId !== wid) return { deduplicated: false, claimed: false, extraFlowers: 0, extraCoins: 0 };
  const rep = g.pendingReport;
  g.claimedWindowIds.push(wid);
  if (g.claimedWindowIds.length > 200) g.claimedWindowIds = g.claimedWindowIds.slice(-200);
  const d = new Date(ts);
  const day = d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0");
  WX_GH_FLOWERS.forEach((f) => {
    const cnt = Number(rep.flowers[f] || 0);
    if (cnt > 0) {
      g.harvestedBySpecies[f] = Number(g.harvestedBySpecies[f] || 0) + cnt;
      st.codex.flowers[f] = day;
    }
  });
  if (!st.unlockedStickers.includes("stk_garden_first_bloom")) st.unlockedStickers.push("stk_garden_first_bloom");
  if (!st.codex.stickers["stk_garden_first_bloom"]) st.codex.stickers["stk_garden_first_bloom"] = day;
  st.coins += rep.coinsGain;
  addLove(st, rep.loveGain);
  g.totalFlowersHarvested += rep.totalFlowers;
  g.totalCoinsHarvested += rep.coinsGain;
  g.lastHarvestTs = Math.max(g.lastHarvestTs, Number(rep.evaluatedAtMs) || ts);
  g.pendingReport = null;
  if (st.dailyTodos) {
    const pg = (st.dailyTodos.gardenDailyByDate || {})[day] || { flowers: 0, coins: 0 };
    st.dailyTodos.gardenDailyByDate[day] = {
      flowers: Number(pg.flowers || 0) + rep.totalFlowers,
      coins: Number(pg.coins || 0) + rep.coinsGain
    };
  }
  saveState(st);
  return { deduplicated: false, claimed: true, harvestWindowId: wid, extraFlowers: rep.totalFlowers, extraCoins: rep.coinsGain };
}

function getGardenHelperStats() {
  const st = loadState();
  return Object.assign({}, st.gardenHelper);
}

// PAW-205 WeChat Mini Program Minimal 3-Focus Daily Todos & 5-Module Healing Daily Summary Card (<=3 Local Todos, 0 Upload, 100x Idempotent)
const WX_TODO_STAMPS = { tier0: "静静被拥抱", tier1: "微光启程章", tier2: "稳稳前行章", tier3: "满载星光章" };
const WX_TODO_QUOTES = {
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

function fmtWxDay(ts) {
  const d = new Date(Number(ts) || Date.now());
  return d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0");
}

function cleanWxTodoText(raw) {
  return Array.from(String(raw == null ? "" : raw).replace(/<[^>]*>/g, "").replace(/[<>]/g, "").replace(/[\u0000-\u001f]/g, "").replace(/\s+/g, " ").trim()).slice(0, 36).join("");
}

function buildWxDailyCard(st, targetDay) {
  const t = st.dailyTodos;
  const cid = ["whale", "cat", "fox"].includes(st.charId) ? st.charId : "whale";
  const items = Array.isArray(t.items) ? t.items : [];
  const done = Math.min(3, items.filter((x) => x && x.done).length);
  const tier = "tier" + done;
  const fl = st.focusLedger || {};
  const liveCare = (st.careReminders && st.careReminders.day === targetDay) ? st.careReminders.todayCounts : null;
  const stCare = (t.careDailyByDate || {})[targetDay] || { water: 0, eyes: 0, stretch: 0 };
  const careCounts = {
    water: Math.max(Number(stCare.water || 0), Number((liveCare && liveCare.water) || 0)),
    eyes: Math.max(Number(stCare.eyes || 0), Number((liveCare && liveCare.eyes) || 0)),
    stretch: Math.max(Number(stCare.stretch || 0), Number((liveCare && liveCare.stretch) || 0))
  };
  const gd = (t.gardenDailyByDate || {})[targetDay] || { flowers: 0, coins: 0 };
  const gm = (t.gamesDailyByDate || {})[targetDay] || { played: 0, coins: 0, bestTitle: "" };
  return {
    date: targetDay,
    charId: cid,
    stampTier: tier,
    stampTitle: WX_TODO_STAMPS[tier],
    quote: WX_TODO_QUOTES[cid][tier],
    focusMinutes: Number((fl.dailyMinutesByDate || {})[targetDay] || 0),
    focusSessions: Number((fl.dailySessionsByDate || {})[targetDay] || 0),
    todosDone: done,
    todosTotal: Math.min(3, items.length),
    todoItems: items.map((x) => ({ id: x.id, text: x.text, done: Boolean(x.done), focusMinutes: Number(x.focusMinutes || 0) })),
    careCounts,
    careTotal: careCounts.water + careCounts.eyes + careCounts.stretch,
    gardenFlowers: Number(gd.flowers || 0),
    gardenCoins: Number(gd.coins || 0),
    gamesPlayed: Number(gm.played || 0),
    bestGameTitle: String(gm.bestTitle || "")
  };
}

function reconcileWxDailyTodos(st, nowMs) {
  const curDay = fmtWxDay(nowMs);
  const t = st.dailyTodos;
  if (curDay > t.day) {
    const prevCard = buildWxDailyCard(st, t.day);
    t.archive = [prevCard].concat((t.archive || []).filter((c) => c && c.date !== prevCard.date)).slice(0, 7);
    t.carryoverCandidates = (t.items || []).filter((x) => !x.done).slice(0, 3);
    t.day = curDay;
    t.items = [];
    t.rewardedTodoIds = {};
    t.dailyCard = null;
    t.activeFocusTodoId = null;
  }
}

function addDailyTodo(rawText, nowMs) {
  const ts = Number(nowMs) || Date.now();
  const st = loadState();
  reconcileWxDailyTodos(st, ts);
  const t = st.dailyTodos;
  if (t.items.length >= 3) return { added: false, reason: "max_3_limit" };
  const text = cleanWxTodoText(rawText);
  if (!text) return { added: false, reason: "empty_text" };
  t.sequence = Number(t.sequence || 0) + 1;
  const item = { id: "wxtodo_" + t.day + "_" + t.sequence, text, done: false, createdAt: ts, doneAt: null, focusMinutes: 0 };
  t.items.push(item);
  saveState(st);
  return { added: true, item };
}

function toggleDailyTodo(todoId, nowMs) {
  const ts = Number(nowMs) || Date.now();
  const st = loadState();
  reconcileWxDailyTodos(st, ts);
  const t = st.dailyTodos;
  const item = t.items.find((x) => x.id === todoId);
  if (!item) return { changed: false, coinsGain: 0 };
  item.done = !item.done;
  item.doneAt = item.done ? ts : null;
  let coinsGain = 0;
  if (item.done && !t.rewardedTodoIds[item.id] && Object.keys(t.rewardedTodoIds).length < 3) {
    t.rewardedTodoIds[item.id] = true;
    coinsGain = 5;
    st.coins += 5;
    addLove(st, 3);
  }
  saveState(st);
  return { changed: true, done: item.done, coinsGain };
}

function removeDailyTodo(todoId, nowMs) {
  const ts = Number(nowMs) || Date.now();
  const st = loadState();
  reconcileWxDailyTodos(st, ts);
  st.dailyTodos.items = st.dailyTodos.items.filter((x) => x.id !== todoId);
  if (st.dailyTodos.activeFocusTodoId === todoId) st.dailyTodos.activeFocusTodoId = null;
  saveState(st);
  return { removed: true };
}

function carryoverYesterdayTodos(nowMs) {
  const ts = Number(nowMs) || Date.now();
  const st = loadState();
  reconcileWxDailyTodos(st, ts);
  const t = st.dailyTodos;
  const room = Math.max(0, 3 - t.items.length);
  const picked = t.carryoverCandidates.splice(0, room);
  picked.forEach((old) => {
    t.sequence = Number(t.sequence || 0) + 1;
    t.items.push({ id: "wxtodo_" + t.day + "_" + t.sequence, text: cleanWxTodoText(old.text), done: false, createdAt: ts, doneAt: null, focusMinutes: 0 });
  });
  saveState(st);
  return { addedCount: picked.length };
}

function linkTodoToActiveFocus(todoId) {
  const st = loadState();
  if (st.dailyTodos.items.some((x) => x.id === todoId)) {
    st.dailyTodos.activeFocusTodoId = todoId;
    saveState(st);
    return true;
  }
  return false;
}

function generateDailySummaryCard(nowMs) {
  const ts = Number(nowMs) || Date.now();
  const st = loadState();
  reconcileWxDailyTodos(st, ts);
  const t = st.dailyTodos;
  const card = buildWxDailyCard(st, t.day);
  t.dailyCard = card;
  t.archive = [card].concat((t.archive || []).filter((c) => c && c.date !== card.date)).slice(0, 7);
  let coinsGain = 0;
  if (!t.rewardedCardDates[t.day]) {
    t.rewardedCardDates[t.day] = true;
    coinsGain = 6;
    st.coins += 6;
    addLove(st, 4);
  }
  saveState(st);
  return { card, coinsGain };
}

function getDailyTodoStats(nowMs) {
  const ts = Number(nowMs) || Date.now();
  const st = loadState();
  reconcileWxDailyTodos(st, ts);
  const t = st.dailyTodos;
  const liveCard = buildWxDailyCard(st, t.day);
  const archive7d = [liveCard].concat((t.archive || []).filter((c) => c && c.date !== liveCard.date)).slice(0, 7);
  return {
    day: t.day,
    items: t.items.slice(),
    todosDone: liveCard.todosDone,
    todosTotal: liveCard.todosTotal,
    carryoverCount: (t.carryoverCandidates || []).length,
    dailyCard: t.dailyCard || null,
    liveCard,
    archive7d
  };
}

// PAW-206 WeChat Mini Program Atmosphere Combinations & 6 Hidden Watercolor Visitors + R1 24 Contextual Lines & 30m Cooldown
const WX_VISITOR_IDS = ["rainbell_frog", "hearth_hedgehog", "foam_otter", "starlight_owl", "dew_bunny", "shiba_finch"];
const WX_VIS_CONTEXTUAL = {
  rainbell_frog: [
    "小帮手收好{flowers}朵花，滴答也把清润轻轻摇进今晚的黄铜雨铃里。",
    "今天先让花篮留白，滴答披着鹅黄雨披，陪你听一阵不赶路的雨。",
    "此刻是{moodLabel}，滴答替窗边的绣球接住细雨，留一小片清凉。",
    "六位老友又围坐窗边，滴答把新收的{flowers}朵花摆好，雨铃多了花香。",
    "滴答轻晃黄铜小铃，把窗边的一滴细雨摇成了问候呢♪",
    "鹅黄雨披鼓起圆圆一角，里面藏着刚收好的暮色呀♡"
  ],
  hearth_hedgehog: [
    "专注攒下{focusMin}分钟，团栗把烤甜栗的暖香轻轻分你一半。",
    "今天的专注与小事都可以留白，团栗坐在炉边陪你过得松软。",
    "此刻是{moodLabel}，团栗拢好莓红围巾，让炉火陪你安静坐一会儿。",
    "六位老友都熟悉这处炉边了，团栗听你说起今日的{focusMin}分钟。",
    "团栗把烤甜栗捧高一点，让香甜的热气先来问候你♡",
    "莓红围巾轻轻晃了晃，它已经选好今晚陪读的位置☆"
  ],
  foam_otter: [
    "旅行留下{stickersCount}枚贴纸，泡泡抱着粉贝壳陪你翻看新故事。",
    "今天没有新的鱼影或贴纸也很好，泡泡把粉贝壳贴近耳边陪你听海呼吸。",
    "此刻是{moodLabel}，泡泡理了理天蓝领巾，让一阵海风停在桌边。",
    "六位老友重聚的午后，泡泡摊开{stickersCount}枚旅行贴纸聊海边小事。",
    "泡泡拍拍圆肚皮，粉色贝壳就在柔软绒毛上轻轻发亮✧",
    "它把小爪搭在胸前，邀请你和午后的海浪一起摇晃♪"
  ],
  starlight_owl: [
    "近七日已有{journalDays}天收进手账，星羽把暖金星灯挪近一点。",
    "今天的手账可以先空着，星羽把星灯调得柔柔的，留白也有温度。",
    "此刻是{moodLabel}，星羽扶正星月睡帽，让暖光陪你守着这一页安静。",
    "图鉴亮着{visitorsCount}/6位老友的灯，星羽翻到今晚这一页。",
    "星羽把小提灯抬高一点，让暖金光刚好落在书页边✧",
    "星月睡帽轻轻歪向一旁，它眨眼送来一枚圆圆月亮☾"
  ],
  dew_bunny: [
    "花语也点亮了{flowerDexCount}种，绒雪捧着暖茶，陪你慢慢回味。",
    "今天的小关怀记录先留白也很好，绒雪捧稳暖瓷茶杯陪你静坐。",
    "此刻是{moodLabel}，绒雪的洋甘菊花环沾着薄雾，暖茶香飘过窗台。",
    "六位老友又来窗边喝茶，绒雪翻开已亮起{flowerDexCount}种的花语标本。",
    "绒雪把暖瓷茶杯捧近一点，让清甜茶香先绕着你坐下♡",
    "两只垂耳随着点头轻轻摇晃，花环也跟着问候晨光✿"
  ],
  shiba_finch: [
    "亲密来到Lv.{loveLv}，暖啾衔来一片郁金香花瓣轻轻放在棋盘旁。",
    "今天棋盘空着也很自在，暖啾把花瓣摆在茶杯旁陪你分享窗边暖意。",
    "此刻是{moodLabel}，暖啾的樱蜜桃丝带轻轻晃动，茶香慢慢散开。",
    "六位老友围着熟悉的茶桌，暖啾又把新花瓣放进你手边的小碟。",
    "暖啾把蜜桃花瓣放在桌边，再用圆圆胸脯轻轻行礼✿",
    "樱花丝带随着小脑袋一晃，像有一阵微风路过窗前♡"
  ]
};

function evaluateHiddenVisitors(ov, nowMs, opts) {
  const ts = Number(nowMs) || Date.now();
  const isPassive = Boolean(opts && opts.passive);
  const st = loadState();
  const v = st.visitors;
  if (!v.lastPassiveAt || typeof v.lastPassiveAt !== "object") v.lastPassiveAt = {};
  if (!v.recent5 || !Array.isArray(v.recent5)) v.recent5 = [];
  if (ov && typeof ov === "object") {
    if ("rain" in ov) v.rain = Math.max(0, Math.min(100, Number(ov.rain) || 0));
    if ("waves" in ov) v.waves = Math.max(0, Math.min(100, Number(ov.waves) || 0));
    if ("fire" in ov) v.fire = Math.max(0, Math.min(100, Number(ov.fire) || 0));
    if ("timeMood" in ov && ["morning", "afternoon", "dusk", "night"].includes(ov.timeMood)) v.timeMood = ov.timeMood;
    if ("flowerId" in ov && typeof ov.flowerId === "string") v.flowerId = ov.flowerId;
  }
  const day = fmtWxDay(ts);
  const focusReady = Boolean(
    (ov && ov.focusActive) ||
    (st.focusTimer && (st.focusTimer.status === "running" || st.focusTimer.status === "paused")) ||
    Number(((st.focusLedger || {}).dailyMinutesByDate || {})[day] || 0) > 0
  );
  const matches = [];
  if (v.rain >= 20 && v.fire >= 20 && v.timeMood === "night" && v.flowerId === "starrose") matches.push("starlight_owl");
  if (v.waves >= 20 && v.fire >= 20 && (v.timeMood === "afternoon" || v.timeMood === "dusk") && v.flowerId === "tulip") matches.push("shiba_finch");
  if (v.rain >= 20 && v.timeMood === "dusk" && v.flowerId === "hydrangea") matches.push("rainbell_frog");
  if (v.fire >= 20 && v.timeMood === "night" && focusReady) matches.push("hearth_hedgehog");
  if (v.waves >= 20 && v.timeMood === "afternoon" && v.flowerId === "lily") matches.push("foam_otter");
  if ((v.rain >= 20 || v.waves >= 20) && v.timeMood === "morning" && v.flowerId === "daisy") matches.push("dew_bunny");
  if (!matches.length) {
    if (!isPassive) v.consecutiveMisses = Math.max(0, Number(v.consecutiveMisses || 0)) + 1;
    saveState(st);
    return { matched: false, visitorId: null, coinsGain: 0, consecutiveMisses: Number(v.consecutiveMisses || 0) };
  }
  v.consecutiveMisses = 0;
  const chosenId = matches.find((id) => !v.unlocked[id]) || matches[0];
  const isNew = !v.unlocked[chosenId];
  if (isNew) v.unlocked[chosenId] = day;
  let coinsGain = 0;
  if (!v.rewardedIds[chosenId]) {
    v.rewardedIds[chosenId] = true;
    coinsGain = 18;
    st.coins += 18;
    addLove(st, 10);
  }
  const lastP = Number(v.lastPassiveAt[chosenId] || 0);
  const passiveBlocked = Boolean(isPassive && !isNew && lastP > 0 && (ts - lastP) < 30 * 60 * 1000);
  if (!passiveBlocked && isPassive) v.lastPassiveAt[chosenId] = ts;
  saveState(st);
  return {
    matched: true,
    visitorId: chosenId,
    isFirstUnlock: isNew,
    passiveCooldownBlocked: passiveBlocked,
    coinsGain,
    unlockedCount: Object.keys(v.unlocked).length
  };
}

function tapHiddenVisitorContextual(vid, nowMs) {
  const ts = Number(nowMs) || Date.now();
  const st = loadState();
  const v = st.visitors;
  if (!v.unlocked || !v.unlocked[vid] || !WX_VIS_CONTEXTUAL[vid]) return null;
  if (!Array.isArray(v.recent5)) v.recent5 = [];
  const day = fmtWxDay(ts);
  const moodMap = { morning: "清晨", afternoon: "午后", dusk: "黄昏", night: "星夜" };
  const ctx = {
    moodLabel: moodMap[v.timeMood] || "窗边",
    flowers: Number((st.gardenHelper && st.gardenHelper.todayHarvestedFlowers) || 0),
    focusMin: Number(((st.focusLedger || {}).dailyMinutesByDate || {})[day] || 0),
    stickersCount: (st.unlockedStickers || []).length,
    journalDays: ((st.dailyTodos && st.dailyTodos.archive) || []).length || 1,
    visitorsCount: Object.keys(v.unlocked).length,
    flowerDexCount: Object.keys(st.flowersUnlocked || {}).length || 1,
    loveLv: Math.max(1, Number(st.loveLv || 1))
  };
  const pool = WX_VIS_CONTEXTUAL[vid].map((tpl) => tpl.replace(/\{([a-zA-Z0-9_]+)\}/g, (_, k) => String(ctx[k] !== undefined ? ctx[k] : "")));
  const chosen = pool.find((ln) => !v.recent5.includes(ln)) || pool[0];
  v.recent5.push(chosen);
  while (v.recent5.length > 5) v.recent5.shift();
  saveState(st);
  return { visitorId: vid, line: chosen };
}

function getVisitorsStats() {
  const st = loadState();
  return Object.assign({}, st.visitors, {
    unlockedCount: Object.keys((st.visitors && st.visitors.unlocked) || {}).length,
    totalCount: WX_VISITOR_IDS.length
  });
}

// PAW-215 WeChat Mini Program Quiet Companion Workstation (One-Handed Edge Dock, Touch Hotzone Avoidance, <=8 No-Park Zones, 3 Tiers & 12 Silent Micro-Actions)
const WX_MICRO_ACTIONS_12 = [
  "gentle_blink", "head_tilt_listen", "soft_tail_sway", "warm_tea_steam",
  "mini_stretch", "chin_rest", "ear_tip_twitch", "cozy_doze",
  "window_gaze", "page_turn", "hug_cushion", "paw_wave"
];

function setQuietDeskPref(patch) {
  const st = loadState();
  const q = st.quietDesk;
  if (patch && typeof patch === "object") {
    if (["right_thumb", "left_thumb", "bottom_peek"].includes(patch.dockMode)) q.dockMode = patch.dockMode;
    if (["silent_still", "gentle_micro", "lively"].includes(patch.intensityTier)) q.intensityTier = patch.intensityTier;
    if ("touchAvoidanceOn" in patch) q.touchAvoidanceOn = Boolean(patch.touchAvoidanceOn);
    if ("ghostPassthrough" in patch) q.ghostPassthrough = Boolean(patch.ghostPassthrough);
    if (Array.isArray(patch.noParkZones)) q.noParkZones = patch.noParkZones.slice(0, 8);
  }
  saveState(st);
  return Object.assign({}, q);
}

function triggerQuietMicroAction(explicitId) {
  const st = loadState();
  const q = st.quietDesk;
  if (!explicitId && q.intensityTier === "silent_still") return null;
  const nxt = WX_MICRO_ACTIONS_12.includes(explicitId)
    ? explicitId
    : WX_MICRO_ACTIONS_12[(WX_MICRO_ACTIONS_12.indexOf(q.activeMicroId) + 1) % WX_MICRO_ACTIONS_12.length];
  q.activeMicroId = nxt;
  saveState(st);
  return { id: nxt, totalActions: WX_MICRO_ACTIONS_12.length };
}

function resetQuietDeskDefaults() {
  const st = loadState();
  st.quietDesk = {
    dockMode: "right_thumb",
    intensityTier: "gentle_micro",
    touchAvoidanceOn: true,
    ghostPassthrough: false,
    activeMicroId: "gentle_blink",
    noParkZones: []
  };
  saveState(st);
  return Object.assign({}, st.quietDesk);
}

function getQuietDeskStats() {
  const st = loadState();
  return Object.assign({}, st.quietDesk, {
    microActionsTotal: WX_MICRO_ACTIONS_12.length,
    silentZeroDisturbance: st.quietDesk.intensityTier === "silent_still"
  });
}

// PAW-213 WeChat Mini Program 180-Day Old-Friend Memory Book & Cross-Day Whispers (8 Categories, 14d Cooldown, 0 Todo-Text Read)
const WX_MEM_CATS = ["first_meet", "focus_milestone", "gentle_care", "garden_harvest", "aquarium_fish", "minigame_highlight", "visitor_reunion", "dress_companion_pref"];
function wxEpochDay(ms) {
  const d = new Date(Number(ms) || Date.now());
  return Math.floor(Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()) / 86400000);
}
function recordSharedMemory(cat, rawDetail, nowMs, opts) {
  if (!WX_MEM_CATS.includes(cat)) return null;
  const ts = Number(nowMs) || Date.now();
  const st = loadState();
  const mb = st.memoryBook;
  let detail = String(rawDetail || "").trim().slice(0, 90);
  ((st.dailyTodos && st.dailyTodos.items) || []).forEach((it) => {
    if (it && it.text && it.text.length >= 2 && detail.includes(it.text)) {
      detail = detail.split(it.text).join("安静专注时光");
    }
  });
  if (!detail) return null;
  const ep = wxEpochDay(ts);
  mb.seq = Number(mb.seq || 0) + 1;
  const entry = {
    id: "wxmem_" + ep + "_" + mb.seq,
    cat,
    date: fmtWxDay(ts),
    epochDay: ep,
    ts,
    charId: st.charId || "whale",
    detail,
    starred: Boolean(opts && opts.starred),
    isFirstOfCat: !mb.entries.some((e) => e.cat === cat)
  };
  mb.entries.unshift(entry);
  mb.entries = mb.entries.filter((e) => e.starred || (ep - e.epochDay) <= 180);
  saveState(st);
  return entry;
}
function triggerProactiveMemoryWhisper(nowMs) {
  const ts = Number(nowMs) || Date.now();
  const st = loadState();
  if (st.focusTimer && (st.focusTimer.status === "running" || st.focusTimer.status === "paused")) {
    return { shown: false, reason: "focus_active" };
  }
  if (st.quietDesk && st.quietDesk.intensityTier === "silent_still") {
    return { shown: false, reason: "quiet_mode" };
  }
  const mb = st.memoryBook;
  const curDay = fmtWxDay(ts);
  const curEp = wxEpochDay(ts);
  if (mb.lastProactiveWhisperDay === curDay) {
    return { shown: false, reason: "daily_limit_1", todayWhisper: mb.todayWhisper };
  }
  mb.entries = mb.entries.filter((e) => e.starred || (curEp - e.epochDay) <= 180);
  const cand = mb.entries.find((e) => (curEp - e.epochDay) >= 1 && (mb.lastCitedByMemId[e.id] === undefined || (curEp - mb.lastCitedByMemId[e.id]) >= 14));
  if (!cand) return { shown: false, reason: "no_eligible_prior_memory" };
  mb.lastCitedByMemId[cand.id] = curEp;
  mb.lastProactiveWhisperDay = curDay;
  mb.todayWhisper = {
    memId: cand.id,
    cat: cand.cat,
    date: cand.date,
    detail: cand.detail,
    text: "💌 还记得 " + cand.date + " 那天我们" + cand.detail + "吗？这份温暖一直留在老友记忆簿里呢。"
  };
  saveState(st);
  return { shown: true, whisper: mb.todayWhisper };
}
function toggleStarMemory(memId) {
  const st = loadState();
  const hit = st.memoryBook.entries.find((e) => e.id === memId);
  if (!hit) return null;
  hit.starred = !hit.starred;
  saveState(st);
  return { id: hit.id, starred: hit.starred };
}
function forgetMemoryEntry(memId) {
  const st = loadState();
  const mb = st.memoryBook;
  mb.entries = mb.entries.filter((e) => e.id !== memId);
  delete mb.lastCitedByMemId[memId];
  if (mb.todayWhisper && mb.todayWhisper.memId === memId) mb.todayWhisper = null;
  saveState(st);
  return { remainingCount: mb.entries.length };
}
function clearAllMemories() {
  const st = loadState();
  st.memoryBook = { seq: 0, readTodoTextAllowed: false, lastProactiveWhisperDay: "", lastCitedByMemId: {}, todayWhisper: null, entries: [] };
  saveState(st);
  return { remainingCount: 0 };
}
function getMemoryBookStats(nowMs) {
  const ts = Number(nowMs) || Date.now();
  const st = loadState();
  const curEp = wxEpochDay(ts);
  const entries = (st.memoryBook.entries || []).filter((e) => e.starred || (curEp - e.epochDay) <= 180);
  return {
    totalEntries: entries.length,
    starredCount: entries.filter((e) => e.starred).length,
    readTodoTextAllowed: false,
    todayWhisper: st.memoryBook.todayWhisper || null,
    entries: entries.slice(0, 20)
  };
}

const WX_PW_SWATCHES = [{"id": "fab_paw_doudizhu_1", "sourceType": "minigame", "sourceId": "paw_doudizhu", "sourceTitle": "萌爪粮仓·经典斗地主", "name": "春芽粮仓格", "season": "spring"}, {"id": "fab_paw_doudizhu_2", "sourceType": "minigame", "sourceId": "paw_doudizhu", "sourceTitle": "萌爪粮仓·经典斗地主", "name": "夏风爪印浪", "season": "summer"}, {"id": "fab_paw_doudizhu_3", "sourceType": "minigame", "sourceId": "paw_doudizhu", "sourceTitle": "萌爪粮仓·经典斗地主", "name": "秋仓橡果纹", "season": "autumn"}, {"id": "fab_paw_doudizhu_4", "sourceType": "minigame", "sourceId": "paw_doudizhu", "sourceTitle": "萌爪粮仓·经典斗地主", "name": "冬灯守仓菱", "season": "winter"}, {"id": "fab_paw_study_sudoku_1", "sourceType": "minigame", "sourceId": "paw_study_sudoku", "sourceTitle": "萌爪书房·六九数独", "name": "春窗数格花", "season": "spring"}, {"id": "fab_paw_study_sudoku_2", "sourceType": "minigame", "sourceId": "paw_study_sudoku", "sourceTitle": "萌爪书房·六九数独", "name": "夏叶九宫格", "season": "summer"}, {"id": "fab_paw_study_sudoku_3", "sourceType": "minigame", "sourceId": "paw_study_sudoku", "sourceTitle": "萌爪书房·六九数独", "name": "秋茶书页线", "season": "autumn"}, {"id": "fab_paw_study_sudoku_4", "sourceType": "minigame", "sourceId": "paw_study_sudoku", "sourceTitle": "萌爪书房·六九数独", "name": "冬星数独绣", "season": "winter"}, {"id": "fab_paw_cat_jam_1", "sourceType": "minigame", "sourceId": "paw_cat_jam", "sourceTitle": "萌爪巷口·猫车华容道", "name": "春巷爪印径", "season": "spring"}, {"id": "fab_paw_cat_jam_2", "sourceType": "minigame", "sourceId": "paw_cat_jam", "sourceTitle": "萌爪巷口·猫车华容道", "name": "夏潮猫车道", "season": "summer"}, {"id": "fab_paw_cat_jam_3", "sourceType": "minigame", "sourceId": "paw_cat_jam", "sourceTitle": "萌爪巷口·猫车华容道", "name": "秋叶错车菱", "season": "autumn"}, {"id": "fab_paw_cat_jam_4", "sourceType": "minigame", "sourceId": "paw_cat_jam", "sourceTitle": "萌爪巷口·猫车华容道", "name": "冬灯归车线", "season": "winter"}, {"id": "fab_paw_bamboo_gomoku_1", "sourceType": "minigame", "sourceId": "paw_bamboo_gomoku", "sourceTitle": "萌爪竹庭·五子棋", "name": "春竹落子格", "season": "spring"}, {"id": "fab_paw_bamboo_gomoku_2", "sourceType": "minigame", "sourceId": "paw_bamboo_gomoku", "sourceTitle": "萌爪竹庭·五子棋", "name": "夏茶连珠点", "season": "summer"}, {"id": "fab_paw_bamboo_gomoku_3", "sourceType": "minigame", "sourceId": "paw_bamboo_gomoku", "sourceTitle": "萌爪竹庭·五子棋", "name": "秋庭橡果绣", "season": "autumn"}, {"id": "fab_paw_bamboo_gomoku_4", "sourceType": "minigame", "sourceId": "paw_bamboo_gomoku", "sourceTitle": "萌爪竹庭·五子棋", "name": "冬雪棋盘菱", "season": "winter"}, {"id": "fab_paw_meadow_mines_1", "sourceType": "minigame", "sourceId": "paw_meadow_mines", "sourceTitle": "萌爪草甸·扫雷寻花", "name": "春甸寻花绽", "season": "spring"}, {"id": "fab_paw_meadow_mines_2", "sourceType": "minigame", "sourceId": "paw_meadow_mines", "sourceTitle": "萌爪草甸·扫雷寻花", "name": "夏草探路格", "season": "summer"}, {"id": "fab_paw_meadow_mines_3", "sourceType": "minigame", "sourceId": "paw_meadow_mines", "sourceTitle": "萌爪草甸·扫雷寻花", "name": "秋莓寻径点", "season": "autumn"}, {"id": "fab_paw_meadow_mines_4", "sourceType": "minigame", "sourceId": "paw_meadow_mines", "sourceTitle": "萌爪草甸·扫雷寻花", "name": "冬星花甸绣", "season": "winter"}, {"id": "fab_paw_hunan_paodekuai_1", "sourceType": "minigame", "sourceId": "paw_hunan_paodekuai", "sourceTitle": "萌爪湘味·十六张跑得快", "name": "春湘爪步格", "season": "spring"}, {"id": "fab_paw_hunan_paodekuai_2", "sourceType": "minigame", "sourceId": "paw_hunan_paodekuai", "sourceTitle": "萌爪湘味·十六张跑得快", "name": "夏湘快步浪", "season": "summer"}, {"id": "fab_paw_hunan_paodekuai_3", "sourceType": "minigame", "sourceId": "paw_hunan_paodekuai", "sourceTitle": "萌爪湘味·十六张跑得快", "name": "秋茶十六线", "season": "autumn"}, {"id": "fab_paw_hunan_paodekuai_4", "sourceType": "minigame", "sourceId": "paw_hunan_paodekuai", "sourceTitle": "萌爪湘味·十六张跑得快", "name": "冬灯跑牌菱", "season": "winter"}, {"id": "fab_paw_fruit_merge_1", "sourceType": "minigame", "sourceId": "paw_fruit_merge", "sourceTitle": "萌爪果园·六十步合果", "name": "春花合果枝", "season": "spring"}, {"id": "fab_paw_fruit_merge_2", "sourceType": "minigame", "sourceId": "paw_fruit_merge", "sourceTitle": "萌爪果园·六十步合果", "name": "夏莓合果点", "season": "summer"}, {"id": "fab_paw_fruit_merge_3", "sourceType": "minigame", "sourceId": "paw_fruit_merge", "sourceTitle": "萌爪果园·六十步合果", "name": "秋叶六十格", "season": "autumn"}, {"id": "fab_paw_fruit_merge_4", "sourceType": "minigame", "sourceId": "paw_fruit_merge", "sourceTitle": "萌爪果园·六十步合果", "name": "冬雪果枝绣", "season": "winter"}, {"id": "fab_paw_pastry_link_1", "sourceType": "minigame", "sourceId": "paw_pastry_link", "sourceTitle": "萌爪点心铺·午后连连看", "name": "春花双糕绽", "season": "spring"}, {"id": "fab_paw_pastry_link_2", "sourceType": "minigame", "sourceId": "paw_pastry_link", "sourceTitle": "萌爪点心铺·午后连连看", "name": "夏茶连点浪", "season": "summer"}, {"id": "fab_paw_pastry_link_3", "sourceType": "minigame", "sourceId": "paw_pastry_link", "sourceTitle": "萌爪点心铺·午后连连看", "name": "秋莓夹心菱", "season": "autumn"}, {"id": "fab_paw_pastry_link_4", "sourceType": "minigame", "sourceId": "paw_pastry_link", "sourceTitle": "萌爪点心铺·午后连连看", "name": "冬暖双心线", "season": "winter"}, {"id": "fab_paw_daily_puzzle_1", "sourceType": "minigame", "sourceId": "paw_daily_puzzle", "sourceTitle": "每日一分钟·萌爪残局", "name": "春爪解局格", "season": "spring"}, {"id": "fab_paw_daily_puzzle_2", "sourceType": "minigame", "sourceId": "paw_daily_puzzle", "sourceTitle": "每日一分钟·萌爪残局", "name": "夏贝片刻浪", "season": "summer"}, {"id": "fab_paw_daily_puzzle_3", "sourceType": "minigame", "sourceId": "paw_daily_puzzle", "sourceTitle": "每日一分钟·萌爪残局", "name": "秋叶残局绣", "season": "autumn"}, {"id": "fab_paw_daily_puzzle_4", "sourceType": "minigame", "sourceId": "paw_daily_puzzle", "sourceTitle": "每日一分钟·萌爪残局", "name": "冬星一分钟", "season": "winter"}, {"id": "fab_paw_northeast_hongshi_1", "sourceType": "minigame", "sourceId": "paw_northeast_hongshi", "sourceTitle": "萌爪东北红十·亮牌找朋友", "name": "春桃红十相逢", "season": "spring"}, {"id": "fab_paw_northeast_hongshi_2", "sourceType": "minigame", "sourceId": "paw_northeast_hongshi", "sourceTitle": "萌爪东北红十·亮牌找朋友", "name": "夏野同心亮牌", "season": "summer"}, {"id": "fab_paw_northeast_hongshi_3", "sourceType": "minigame", "sourceId": "paw_northeast_hongshi", "sourceTitle": "萌爪东北红十·亮牌找朋友", "name": "秋穗爪印结伴", "season": "autumn"}, {"id": "fab_paw_northeast_hongshi_4", "sourceType": "minigame", "sourceId": "paw_northeast_hongshi", "sourceTitle": "萌爪东北红十·亮牌找朋友", "name": "冬灯红十暖友", "season": "winter"}, {"id": "fab_paw_shell_post_1", "sourceType": "minigame", "sourceId": "paw_shell_post", "sourceTitle": "月光贝壳邮局", "name": "春汐贝笺初寄", "season": "spring"}, {"id": "fab_paw_shell_post_2", "sourceType": "minigame", "sourceId": "paw_shell_post", "sourceTitle": "月光贝壳邮局", "name": "夏潮月邮轻漾", "season": "summer"}, {"id": "fab_paw_shell_post_3", "sourceType": "minigame", "sourceId": "paw_shell_post", "sourceTitle": "月光贝壳邮局", "name": "秋星邮路拾光", "season": "autumn"}, {"id": "fab_paw_shell_post_4", "sourceType": "minigame", "sourceId": "paw_shell_post", "sourceTitle": "月光贝壳邮局", "name": "冬雪贝函安眠", "season": "winter"}, {"id": "fab_paw_cloud_hop_1", "sourceType": "minigame", "sourceId": "paw_cloud_hop", "sourceTitle": "云端星光跳跳岛", "name": "春云花岛轻跃", "season": "spring"}, {"id": "fab_paw_cloud_hop_2", "sourceType": "minigame", "sourceId": "paw_cloud_hop", "sourceTitle": "云端星光跳跳岛", "name": "夏夜星阶漫跳", "season": "summer"}, {"id": "fab_paw_cloud_hop_3", "sourceType": "minigame", "sourceId": "paw_cloud_hop", "sourceTitle": "云端星光跳跳岛", "name": "秋叶浮岛小憩", "season": "autumn"}, {"id": "fab_paw_cloud_hop_4", "sourceType": "minigame", "sourceId": "paw_cloud_hop", "sourceTitle": "云端星光跳跳岛", "name": "冬绒云爪踏雪", "season": "winter"}, {"id": "fab_paw_garden_tea_1", "sourceType": "minigame", "sourceId": "paw_garden_tea", "sourceTitle": "花园午后·双杯花果茶", "name": "春樱双杯轻语", "season": "spring"}, {"id": "fab_paw_garden_tea_2", "sourceType": "minigame", "sourceId": "paw_garden_tea", "sourceTitle": "花园午后·双杯花果茶", "name": "夏莓茶庭微凉", "season": "summer"}, {"id": "fab_paw_garden_tea_3", "sourceType": "minigame", "sourceId": "paw_garden_tea", "sourceTitle": "花园午后·双杯花果茶", "name": "秋叶暖盏相依", "season": "autumn"}, {"id": "fab_paw_garden_tea_4", "sourceType": "minigame", "sourceId": "paw_garden_tea", "sourceTitle": "花园午后·双杯花果茶", "name": "冬窗雪茶慢暖", "season": "winter"}, {"id": "fab_paw_reversi_1", "sourceType": "minigame", "sourceId": "paw_reversi", "sourceTitle": "萌爪森林·翻转棋", "name": "春芽翻叶棋语", "season": "spring"}, {"id": "fab_paw_reversi_2", "sourceType": "minigame", "sourceId": "paw_reversi", "sourceTitle": "萌爪森林·翻转棋", "name": "夏荫双爪落子", "season": "summer"}, {"id": "fab_paw_reversi_3", "sourceType": "minigame", "sourceId": "paw_reversi", "sourceTitle": "萌爪森林·翻转棋", "name": "秋实棋林拾趣", "season": "autumn"}, {"id": "fab_paw_reversi_4", "sourceType": "minigame", "sourceId": "paw_reversi", "sourceTitle": "萌爪森林·翻转棋", "name": "冬星棋径归巢", "season": "winter"}, {"id": "fab_paw_solitaire_1", "sourceType": "minigame", "sourceId": "paw_solitaire", "sourceTitle": "四季花园·花果纸牌接龙", "name": "春花牌径初绽", "season": "spring"}, {"id": "fab_paw_solitaire_2", "sourceType": "minigame", "sourceId": "paw_solitaire", "sourceTitle": "四季花园·花果纸牌接龙", "name": "夏莓纸叶成行", "season": "summer"}, {"id": "fab_paw_solitaire_3", "sourceType": "minigame", "sourceId": "paw_solitaire", "sourceTitle": "四季花园·花果纸牌接龙", "name": "秋叶叠牌成诗", "season": "autumn"}, {"id": "fab_paw_solitaire_4", "sourceType": "minigame", "sourceId": "paw_solitaire", "sourceTitle": "四季花园·花果纸牌接龙", "name": "冬雪牌园静候", "season": "winter"}, {"id": "fab_paw_color_cards_1", "sourceType": "minigame", "sourceId": "paw_color_cards", "sourceTitle": "小窝茶会·彩爪接龙牌", "name": "春爪彩牌相邀", "season": "spring"}, {"id": "fab_paw_color_cards_2", "sourceType": "minigame", "sourceId": "paw_color_cards", "sourceTitle": "小窝茶会·彩爪接龙牌", "name": "夏盏彩序微风", "season": "summer"}, {"id": "fab_paw_color_cards_3", "sourceType": "minigame", "sourceId": "paw_color_cards", "sourceTitle": "小窝茶会·彩爪接龙牌", "name": "秋心接彩入窝", "season": "autumn"}, {"id": "fab_paw_color_cards_4", "sourceType": "minigame", "sourceId": "paw_color_cards", "sourceTitle": "小窝茶会·彩爪接龙牌", "name": "冬灯茶牌暖聚", "season": "winter"}, {"id": "fab_paw_sichuan_mahjong_1", "sourceType": "minigame", "sourceId": "paw_sichuan_mahjong", "sourceTitle": "萌爪川麻·血战血流", "name": "春竹花牌轻叙", "season": "spring"}, {"id": "fab_paw_sichuan_mahjong_2", "sourceType": "minigame", "sourceId": "paw_sichuan_mahjong", "sourceTitle": "萌爪川麻·血战血流", "name": "夏江牌浪清和", "season": "summer"}, {"id": "fab_paw_sichuan_mahjong_3", "sourceType": "minigame", "sourceId": "paw_sichuan_mahjong", "sourceTitle": "萌爪川麻·血战血流", "name": "秋巷茶牌慢聚", "season": "autumn"}, {"id": "fab_paw_sichuan_mahjong_4", "sourceType": "minigame", "sourceId": "paw_sichuan_mahjong", "sourceTitle": "萌爪川麻·血战血流", "name": "冬炉爪牌守暖", "season": "winter"}, {"id": "fab_paw_shanxi_koudian_1", "sourceType": "minigame", "sourceId": "paw_shanxi_koudian", "sourceTitle": "晋韵萌爪·山西硬扣点", "name": "春杏晋院点芳", "season": "spring"}, {"id": "fab_paw_shanxi_koudian_2", "sourceType": "minigame", "sourceId": "paw_shanxi_koudian", "sourceTitle": "晋韵萌爪·山西硬扣点", "name": "夏槐窗格数点", "season": "summer"}, {"id": "fab_paw_shanxi_koudian_3", "sourceType": "minigame", "sourceId": "paw_shanxi_koudian", "sourceTitle": "晋韵萌爪·山西硬扣点", "name": "秋灯晋巷扣月", "season": "autumn"}, {"id": "fab_paw_shanxi_koudian_4", "sourceType": "minigame", "sourceId": "paw_shanxi_koudian", "sourceTitle": "晋韵萌爪·山西硬扣点", "name": "冬雪爪点归院", "season": "winter"}, {"id": "fab_focus_timer_1", "sourceType": "daily", "sourceId": "focus_timer", "sourceTitle": "喵伴专注钟", "name": "春窗爪影", "season": "spring"}, {"id": "fab_focus_timer_2", "sourceType": "daily", "sourceId": "focus_timer", "sourceTitle": "喵伴专注钟", "name": "夏潮静读", "season": "summer"}, {"id": "fab_focus_timer_3", "sourceType": "daily", "sourceId": "focus_timer", "sourceTitle": "喵伴专注钟", "name": "秋茶慢针", "season": "autumn"}, {"id": "fab_focus_timer_4", "sourceType": "daily", "sourceId": "focus_timer", "sourceTitle": "喵伴专注钟", "name": "冬夜星绗", "season": "winter"}, {"id": "fab_focus_timer_5", "sourceType": "daily", "sourceId": "focus_timer", "sourceTitle": "喵伴专注钟", "name": "花间缓息", "season": "spring"}, {"id": "fab_care_reminder_1", "sourceType": "daily", "sourceId": "care_reminder", "sourceTitle": "温柔喝水护眼关怀", "name": "清夏茶露", "season": "summer"}, {"id": "fab_care_reminder_2", "sourceType": "daily", "sourceId": "care_reminder", "sourceTitle": "温柔喝水护眼关怀", "name": "秋叶远眺", "season": "autumn"}, {"id": "fab_care_reminder_3", "sourceType": "daily", "sourceId": "care_reminder", "sourceTitle": "温柔喝水护眼关怀", "name": "雪窗暖盏", "season": "winter"}, {"id": "fab_care_reminder_4", "sourceType": "daily", "sourceId": "care_reminder", "sourceTitle": "温柔喝水护眼关怀", "name": "春心柔格", "season": "spring"}, {"id": "fab_care_reminder_5", "sourceType": "daily", "sourceId": "care_reminder", "sourceTitle": "温柔喝水护眼关怀", "name": "贝湾润目", "season": "summer"}, {"id": "fab_garden_helper_1", "sourceType": "daily", "sourceId": "garden_helper", "sourceTitle": "后花园与离线小帮手", "name": "橡果秋眠", "season": "autumn"}, {"id": "fab_garden_helper_2", "sourceType": "daily", "sourceId": "garden_helper", "sourceTitle": "后花园与离线小帮手", "name": "冬圃小灯", "season": "winter"}, {"id": "fab_garden_helper_3", "sourceType": "daily", "sourceId": "garden_helper", "sourceTitle": "后花园与离线小帮手", "name": "春圃花信", "season": "spring"}, {"id": "fab_garden_helper_4", "sourceType": "daily", "sourceId": "garden_helper", "sourceTitle": "后花园与离线小帮手", "name": "夏叶轻织", "season": "summer"}, {"id": "fab_garden_helper_5", "sourceType": "daily", "sourceId": "garden_helper", "sourceTitle": "后花园与离线小帮手", "name": "莓枝暮秋", "season": "autumn"}, {"id": "fab_daily_summary_1", "sourceType": "daily", "sourceId": "daily_summary", "sourceTitle": "喵爪治愈日结手账", "name": "雪页微星", "season": "winter"}, {"id": "fab_daily_summary_2", "sourceType": "daily", "sourceId": "daily_summary", "sourceTitle": "喵爪治愈日结手账", "name": "春页爪印", "season": "spring"}, {"id": "fab_daily_summary_3", "sourceType": "daily", "sourceId": "daily_summary", "sourceTitle": "喵爪治愈日结手账", "name": "夏笺潮声", "season": "summer"}, {"id": "fab_daily_summary_4", "sourceType": "daily", "sourceId": "daily_summary", "sourceTitle": "喵爪治愈日结手账", "name": "秋笺心暖", "season": "autumn"}, {"id": "fab_daily_summary_5", "sourceType": "daily", "sourceId": "daily_summary", "sourceTitle": "喵爪治愈日结手账", "name": "冬灯缝晚", "season": "winter"}, {"id": "fab_bond_aquarium_memory_1", "sourceType": "daily", "sourceId": "bond_aquarium_memory", "sourceTitle": "老友记忆与生态鱼缸陪伴", "name": "春水旧友", "season": "spring"}, {"id": "fab_bond_aquarium_memory_2", "sourceType": "daily", "sourceId": "bond_aquarium_memory", "sourceTitle": "老友记忆与生态鱼缸陪伴", "name": "夏湾贝梦", "season": "summer"}, {"id": "fab_bond_aquarium_memory_3", "sourceType": "daily", "sourceId": "bond_aquarium_memory", "sourceTitle": "老友记忆与生态鱼缸陪伴", "name": "秋水叶舟", "season": "autumn"}, {"id": "fab_bond_aquarium_memory_4", "sourceType": "daily", "sourceId": "bond_aquarium_memory", "sourceTitle": "老友记忆与生态鱼缸陪伴", "name": "冬澜雪忆", "season": "winter"}];
const WX_PW_TEMPLATES = [{"id": "quilt_tpl_01", "season": "spring", "name": "樱风桌旗", "displayTarget": "nest_tea_table"}, {"id": "quilt_tpl_02", "season": "spring", "name": "春雨茶杯垫", "displayTarget": "nest_tea_table"}, {"id": "quilt_tpl_03", "season": "spring", "name": "新芽窗边挂幅", "displayTarget": "nest_wall"}, {"id": "quilt_tpl_04", "season": "summer", "name": "荷塘茶席垫", "displayTarget": "nest_tea_table"}, {"id": "quilt_tpl_05", "season": "summer", "name": "潮汐贝壳风帘", "displayTarget": "nest_wall"}, {"id": "quilt_tpl_06", "season": "summer", "name": "星夏野餐方巾", "displayTarget": "nest_tea_table"}, {"id": "quilt_tpl_07", "season": "autumn", "name": "枫叶软抱枕", "displayTarget": "nest_wall"}, {"id": "quilt_tpl_08", "season": "autumn", "name": "金桂书衣卷", "displayTarget": "nest_tea_table"}, {"id": "quilt_tpl_09", "season": "autumn", "name": "暖秋粮仓壁挂", "displayTarget": "nest_wall"}, {"id": "quilt_tpl_10", "season": "winter", "name": "雪夜壁炉挂毯", "displayTarget": "nest_wall"}, {"id": "quilt_tpl_11", "season": "winter", "name": "绒雪暖膝毯", "displayTarget": "nest_tea_table"}, {"id": "quilt_tpl_12", "season": "winter", "name": "星愿迎春织幅", "displayTarget": "nest_wall"}];
const WX_PW_CO_ACTIONS = [{"id": "whale_thread", "charId": "whale", "title": "汐汐轻递彩线"}, {"id": "cat_knead", "charId": "cat", "title": "奶橘踩奶抚角"}, {"id": "fox_star_patch", "charId": "fox", "title": "雪团轻缀星芒"}, {"id": "trio_cheer", "charId": "all", "title": "三萌围坐装订"}];
const WX_PW_DAILY_CAP = 3;

function grantPatchworkSwatchInState(st, sourceId, summary, dayStr, nonce) {
  const pw = st.patchwork;
  const n = String(nonce || "").trim();
  if (n) {
    if (pw.settledNonces.includes(n)) return { granted: false, deduplicated: true };
    pw.settledNonces.push(n);
    if (pw.settledNonces.length > 300) pw.settledNonces.shift();
  }
  const pool = WX_PW_SWATCHES.filter((s) => s.sourceId === sourceId);
  if (!pool.length) return { granted: false, reason: "unknown_source" };
  const d = dayStr || todayLabel();
  if (!pw.dailySourceCounts[d]) pw.dailySourceCounts[d] = {};
  const used = Number(pw.dailySourceCounts[d][sourceId] || 0);
  if (used >= WX_PW_DAILY_CAP) return { granted: false, reason: "daily_cap" };
  const chosen = pool.find((s) => !pw.unlockedSwatches[s.id]) || pool[used % pool.length];
  pw.dailySourceCounts[d][sourceId] = used + 1;
  pw.unlockedSwatches[chosen.id] = {
    day: d,
    sourceId: chosen.sourceId,
    sourceTitle: chosen.sourceTitle,
    summary: String(summary || chosen.name).slice(0, 60),
    count: Number((pw.unlockedSwatches[chosen.id] && pw.unlockedSwatches[chosen.id].count) || 0) + 1
  };
  return { granted: true, swatchId: chosen.id, sourceId: chosen.sourceId, day: d };
}

function grantPatchworkSwatch(sourceId, summary, dayOverride, nonce) {
  const st = loadState();
  const res = grantPatchworkSwatchInState(st, sourceId, summary, dayOverride || todayLabel(), nonce);
  saveState(st);
  return res;
}

function placePatchworkCell(row, col, swatchId, rotationDeg) {
  const st = loadState();
  const pw = st.patchwork;
  const sw = WX_PW_SWATCHES.find((s) => s.id === swatchId) || WX_PW_SWATCHES[0];
  pw.undoStack.push(JSON.parse(JSON.stringify(pw.placements)));
  const r = Math.max(0, Math.min(2, Number(row) || 0));
  const c = Math.max(0, Math.min(3, Number(col) || 0));
  const rot = (((Math.round((Number(rotationDeg) || 0) / 90) * 90) % 360) + 360) % 360;
  const rec = pw.unlockedSwatches[sw.id] || { day: todayLabel(), summary: sw.name };
  const item = { row: r, col: c, swatchId: sw.id, rotationDeg: rot, acquiredDay: rec.day, sourceId: sw.sourceId, sourceTitle: sw.sourceTitle, summary: rec.summary };
  pw.placements = pw.placements.filter((p) => !(p.row === r && p.col === c)).concat([item]);
  saveState(st);
  return item;
}

function rotatePatchworkCell(row, col, deltaDeg) {
  const st = loadState();
  const pw = st.patchwork;
  const hit = pw.placements.find((p) => p.row === row && p.col === col);
  if (!hit) return null;
  pw.undoStack.push(JSON.parse(JSON.stringify(pw.placements)));
  hit.rotationDeg = (((hit.rotationDeg + (Number(deltaDeg) || 90)) % 360) + 360) % 360;
  saveState(st);
  return hit;
}

function movePatchworkCell(r1, c1, r2, c2) {
  const st = loadState();
  const pw = st.patchwork;
  const src = pw.placements.find((p) => p.row === r1 && p.col === c1);
  if (!src) return null;
  pw.undoStack.push(JSON.parse(JSON.stringify(pw.placements)));
  const dst = pw.placements.find((p) => p.row === r2 && p.col === c2);
  src.row = r2; src.col = c2;
  if (dst) { dst.row = r1; dst.col = c1; }
  saveState(st);
  return { moved: true };
}

function undoPatchworkEdit() {
  const st = loadState();
  const pw = st.patchwork;
  if (!pw.undoStack.length) return { undone: false };
  pw.placements = pw.undoStack.pop();
  saveState(st);
  return { undone: true, placementsCount: pw.placements.length };
}

function saveAndHangPatchwork(title, templateId, coActionId) {
  const st = loadState();
  const pw = st.patchwork;
  const tp = WX_PW_TEMPLATES.find((t) => t.id === (templateId || pw.activeTemplateId)) || WX_PW_TEMPLATES[0];
  const ca = WX_PW_CO_ACTIONS.find((a) => a.id === (coActionId || pw.coActionId)) || WX_PW_CO_ACTIONS[0];
  pw.seq = Number(pw.seq || 1) + 1;
  const wid = "wx_quilt_" + pw.seq;
  const work = {
    id: wid,
    title: String(title || tp.name).slice(0, 24),
    templateId: tp.id,
    coActionId: ca.id,
    createdDay: todayLabel(),
    boundInCodex: true,
    placements: JSON.parse(JSON.stringify(pw.placements))
  };
  pw.savedWorks.unshift(work);
  pw.nestHungWorkId = wid;
  saveState(st);
  return work;
}

function getPatchworkStats() {
  const st = loadState();
  const pw = st.patchwork;
  return {
    swatchesTotal: WX_PW_SWATCHES.length,
    templatesTotal: WX_PW_TEMPLATES.length,
    coActionsTotal: WX_PW_CO_ACTIONS.length,
    unlockedCount: Object.keys(pw.unlockedSwatches || {}).length,
    savedWorksCount: (pw.savedWorks || []).length,
    nestHungWorkId: pw.nestHungWorkId || "",
    dailyCap: WX_PW_DAILY_CAP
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
  settleFocusSession,
  getFocusStats,
  reconcileCareReminders,
  setCarePreference,
  completeCareReminder,
  snoozeCareReminder,
  enableCareTodayDnd,
  getCareStats,
  computeOfflineGardenYield,
  assignGardenHelper,
  pauseGardenHelper,
  evaluateGardenHelper,
  claimOfflineGardenHarvest,
  getGardenHelperStats,
  addDailyTodo,
  toggleDailyTodo,
  removeDailyTodo,
  carryoverYesterdayTodos,
  linkTodoToActiveFocus,
  generateDailySummaryCard,
  getDailyTodoStats,
  evaluateHiddenVisitors,
  tapHiddenVisitorContextual,
  getVisitorsStats,
  setQuietDeskPref,
  triggerQuietMicroAction,
  resetQuietDeskDefaults,
  getQuietDeskStats,
  recordSharedMemory,
  triggerProactiveMemoryWhisper,
  toggleStarMemory,
  forgetMemoryEntry,
  clearAllMemories,
  getMemoryBookStats,
  grantPatchworkSwatch,
  placePatchworkCell,
  rotatePatchworkCell,
  movePatchworkCell,
  undoPatchworkEdit,
  saveAndHangPatchwork,
  getPatchworkStats,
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


def build_root_and_main_pages(mp_root: Path, registry_games: list[dict]) -> None:
    native_games = [g for g in registry_games if g["gameId"] in WX_NATIVE_GAME_ID_SET]
    h5_only_games = [g for g in registry_games if g["gameId"] not in WX_NATIVE_GAME_ID_SET]
    native_count = len(native_games)
    registry_total = len(registry_games)
    h5_only_count = len(h5_only_games)
    h5_only_short = "、".join(str(g.get("title", g["gameId"])).split("·")[-1] for g in h5_only_games)

    # project.config.json
    write_json(
        mp_root / "project.config.json",
        {
            "description": f"喵爪桌伴 PAW COMPANION 完整全家桶小程序（三萌娘养成 + 温馨小窝/后花园 + 253题库 + {native_count} 款原生可玩单机游戏；全部 {registry_total} 款见手机 H5 / 电脑版）",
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
                        "pages/daily_puzzle/index",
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
                        "pages/garden_tea/index",
                        "pages/pastry_link/index"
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
                        "text": f"{native_count}款棋牌",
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
    version: "1.6.0",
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
        f"""========================================================================
🐾《喵爪桌伴 PAW COMPANION · 东北红十与软萌麻将完整全家桶》微信扫码真机玩说明
========================================================================

本工程是 100% 原生微信小程序工程（零服务器成本、零域名备案要求、零内购充值按钮，
主包仅约 0.33 MB，远低于微信 2 MB 扫码预览限制，小程序原生可玩 {native_count} 款游戏
（全部 {registry_total} 款中的其余 {h5_only_count} 款请打开手机 H5 / 电脑版畅玩）+ 养成小窝花园 +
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
    * ♟️ 每日残局 / 翻转棋 / 四季花果接龙 / 彩爪接龙 / 月光贝壳邮局 / 云端跳跳岛 / 双杯花果茶 / 午后连连看
    * 📱 另有 {h5_only_count} 款（{h5_only_short}）请打开手机 H5 / 电脑版畅玩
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
      <view class="btn-soft" bindtap="onTogglePomodoro">⏱ {{pomoRunning ? '专注中 ' + pomoDisplay : '25m一键专注'}}</view>
    </view>
  </view>

  <view class="card" style="border-color:rgba(167,243,208,0.52);">
    <view class="row-between">
      <text style="font-size:25rpx;font-weight:800;color:#d1fae5;">🛡️ 无声陪办公位 · 单手贴边停靠</text>
      <view class="pill" bindtap="onToggleQuietGhost">{{quietDesk.ghostPassthrough ? '👻 恢复实像' : '👻 透明避让'}}</view>
    </view>
    <view style="display:grid;grid-template-columns:repeat(3,1fr);gap:10rpx;margin-top:10rpx;">
      <view class="hat-chip {{quietDesk.dockMode === 'left_thumb' ? 'on' : ''}}" style="text-align:center;" data-dock="left_thumb" bindtap="onSetQuietDock">👈 左手贴边</view>
      <view class="hat-chip {{quietDesk.dockMode === 'bottom_peek' ? 'on' : ''}}" style="text-align:center;" data-dock="bottom_peek" bindtap="onSetQuietDock">🐾 底部半探头</view>
      <view class="hat-chip {{quietDesk.dockMode === 'right_thumb' ? 'on' : ''}}" style="text-align:center;" data-dock="right_thumb" bindtap="onSetQuietDock">👉 右手贴边</view>
    </view>
    <view style="display:grid;grid-template-columns:repeat(3,1fr);gap:10rpx;margin-top:10rpx;">
      <view class="hat-chip {{quietDesk.intensityTier === 'silent_still' ? 'on' : ''}}" style="text-align:center;" data-tier="silent_still" bindtap="onSetQuietTier">🔇 静音安静</view>
      <view class="hat-chip {{quietDesk.intensityTier === 'gentle_micro' ? 'on' : ''}}" style="text-align:center;" data-tier="gentle_micro" bindtap="onSetQuietTier">🍃 轻柔微动</view>
      <view class="hat-chip {{quietDesk.intensityTier === 'lively' ? 'on' : ''}}" style="text-align:center;" data-tier="lively" bindtap="onSetQuietTier">✨ 活泼陪伴</view>
    </view>
  </view>

  <view class="card">
    <view class="row-between">
      <text style="font-size:26rpx;font-weight:800;color:#a7f3d0;">⏱ 喵伴低打扰专注钟 · {{focusStats.badge}}</text>
      <view class="pill" bindtap="onToggleAmbient">{{ambientOn ? '🎧 轻音伴读' : '🔇 静音专注'}}</view>
    </view>
    <view class="row-between" style="margin-top:10rpx;">
      <text style="font-size:36rpx;font-weight:900;color:#fff8eb;">{{pomoDisplay}}</text>
      <text style="font-size:21rpx;color:#cbd5e1;">今日 {{focusStats.todaySessions}} 次 · {{focusStats.todayMinutes}} 分钟 (本周 {{focusStats.weekMinutes}}m)</text>
    </view>
    <view style="display:grid;grid-template-columns:repeat(4,1fr);gap:10rpx;margin-top:12rpx;">
      <view class="hat-chip {{focusDurMin === 15 ? 'on' : ''}}" style="text-align:center;" data-min="15" bindtap="onStartFocusPreset">15m</view>
      <view class="hat-chip {{focusDurMin === 25 ? 'on' : ''}}" style="text-align:center;" data-min="25" bindtap="onStartFocusPreset">25m</view>
      <view class="hat-chip {{focusDurMin === 45 ? 'on' : ''}}" style="text-align:center;" data-min="45" bindtap="onStartFocusPreset">45m</view>
      <view class="hat-chip" style="text-align:center;" bindtap="onCycleCustomFocus">{{save.focusCustomMin || 35}}m+</view>
    </view>
    <view wx:if="{{pomoRunning || pomoPaused}}" class="action-grid" style="margin-top:12rpx;">
      <view class="btn-soft" bindtap="onPauseResumeFocus">{{pomoPaused ? '▶ 继续专注' : '⏸ 暂停'}}</view>
      <view class="btn-soft" bindtap="onStopFocusEarly">⏹ 提前结束(0扣分)</view>
    </view>
  </view>

  <view class="card" style="border-color:rgba(246,223,169,0.58);">
    <view class="row-between">
      <text style="font-size:25rpx;font-weight:800;color:#fef3c7;">📝 今日三件事（{{todoStats.todosDone}}/3 · 本地零上传）</text>
      <view class="pill" bindtap="onGenerateDailyCard">💌 日结卡</view>
    </view>
    <view wx:if="{{todoStats.items.length < 3}}" style="display:flex;flex-wrap:wrap;gap:10rpx;margin-top:10rpx;">
      <view class="hat-chip" data-text="推进核心工作25分钟" bindtap="onAddTodoPreset">+ 推进核心工作25分钟</view>
      <view class="hat-chip" data-text="整理今日重点笔记" bindtap="onAddTodoPreset">+ 整理重点笔记</view>
      <view class="hat-chip" data-text="喝水舒展歇息片刻" bindtap="onAddTodoPreset">+ 喝水舒展歇息</view>
    </view>
    <view style="display:flex;flex-direction:column;gap:10rpx;margin-top:10rpx;">
      <view wx:for="{{todoStats.items}}" wx:key="id" class="row-between" style="padding:10rpx 12rpx;border-radius:16rpx;background:rgba(24,19,34,0.85);">
        <view style="font-size:23rpx;color:{{item.done ? '#a7f3d0' : '#f8fafc'}};" data-id="{{item.id}}" bindtap="onToggleTodo">{{item.done ? '✓ ' : '○ '}}{{item.text}}</view>
        <view style="display:flex;gap:8rpx;">
          <view class="hat-chip on" data-id="{{item.id}}" bindtap="onFocusTodo">⏱25m</view>
          <view class="hat-chip" data-id="{{item.id}}" bindtap="onRemoveTodo">✕</view>
        </view>
      </view>
    </view>
    <view wx:if="{{todoStats.dailyCard}}" style="margin-top:12rpx;padding:12rpx;border-radius:16rpx;background:rgba(28,36,58,0.92);border:1rpx solid rgba(246,223,169,0.5);">
      <view class="row-between">
        <text style="font-size:23rpx;font-weight:800;color:#fef3c7;">🐾 {{todoStats.dailyCard.date}} 喵爪治愈日结卡</text>
        <text class="pill">✦ {{todoStats.dailyCard.stampTitle}}</text>
      </view>
      <view style="font-size:20rpx;color:#e2e8f0;margin-top:6rpx;">
        专注 {{todoStats.dailyCard.focusMinutes}}m · 三件事 {{todoStats.dailyCard.todosDone}}/{{todoStats.dailyCard.todosTotal}} · 轻关怀 {{todoStats.dailyCard.careTotal}}次 · 花园 {{todoStats.dailyCard.gardenFlowers}}花 · 棋牌 {{todoStats.dailyCard.gamesPlayed}}局
      </view>
      <view style="font-size:21rpx;color:#fde68a;margin-top:6rpx;">{{todoStats.dailyCard.quote}}</view>
    </view>
  </view>

  <view wx:if="{{careStats.activeBubble && !pomoRunning && !pomoPaused}}" class="card" style="border-color:rgba(246,223,169,0.72);">
    <view style="font-size:25rpx;font-weight:800;color:#fde68a;">💧 温柔健康轻提醒（0扣分·无压力）</view>
    <view style="font-size:23rpx;color:#f8fafc;margin-top:8rpx;line-height:1.45;">{{careStats.activeBubble.text}}</view>
    <view style="display:grid;grid-template-columns:1.3fr 0.9fr 0.9fr;gap:10rpx;margin-top:12rpx;">
      <view class="btn-rose" style="padding:10rpx 12rpx;font-size:22rpx;" bindtap="onCompleteCare">{{careStats.activeBubble.doneBtn}}</view>
      <view class="btn-soft" style="padding:10rpx 10rpx;font-size:21rpx;" bindtap="onSnoozeCare">稍后15m</view>
      <view class="btn-soft" style="padding:10rpx 10rpx;font-size:21rpx;" bindtap="onEnableCareDnd">今日免扰</view>
    </view>
  </view>

  <view class="card" style="border-color:rgba(125,211,252,0.45);">
    <view class="row-between">
      <text style="font-size:25rpx;font-weight:800;color:#bae6fd;">💧 喝水·护眼·久坐轻提醒（{{careStats.dndToday ? '今日免扰' : (careStats.anyEnabled ? '守护中' : '默认关闭')}}）</text>
      <view class="pill" bindtap="onToggleCarePanel">{{carePanelOpen ? '收起 ▴' : '设置 ▾'}}</view>
    </view>
    <view style="font-size:21rpx;color:#cbd5e1;margin-top:8rpx;">
      今日已喝水 {{careStats.todayCounts.water}} 次 · 护眼 {{careStats.todayCounts.eyes}} 次 · 舒展 {{careStats.todayCounts.stretch}} 次（专注期自动暂缓合并）
    </view>
    <view wx:if="{{carePanelOpen}}" style="margin-top:12rpx;display:flex;flex-direction:column;gap:10rpx;">
      <view wx:for="{{careItems}}" wx:key="id" class="row-between" style="padding:10rpx 12rpx;border-radius:16rpx;background:rgba(24,19,34,0.8);">
        <text style="font-size:23rpx;font-weight:700;">{{item.icon}} {{item.label}} ({{item.intervalMin}}m)</text>
        <view style="display:flex;gap:8rpx;">
          <view class="hat-chip" data-type="{{item.id}}" bindtap="onCycleCareInterval">{{item.intervalMin}}m⟳</view>
          <view class="hat-chip {{item.enabled ? 'on' : ''}}" data-type="{{item.id}}" bindtap="onToggleCareType">{{item.enabled ? '已开启' : '已关闭'}}</view>
        </view>
      </view>
    </view>
  </view>

  <view class="card">
    <view class="row-between" style="margin-bottom:12rpx;">
      <text style="font-size:27rpx;font-weight:800;color:#fecdd3;">♥️ 热门地方扑克与软萌麻将一键开局</text>
      <text style="font-size:22rpx;color:#fda4af;" bindtap="onGoAllGames">全部 {{nativeCount}} 款 →</text>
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
    nativeCount: catalog.NATIVE_GAME_COUNT,
    curChar: catalog.CHARS.whale,
    curHatSprite: "",
    hats: [],
    bubbleText: catalog.CHARS.whale.greet,
    pomoRunning: false,
    pomoPaused: false,
    focusDurMin: 25,
    pomoSec: 1500,
    pomoDisplay: "25:00",
    focusStats: { todaySessions: 0, todayMinutes: 0, weekMinutes: 0, badge: "🌱 静心启程", nextTarget: 25 },
    careStats: { anyEnabled: false, dndToday: false, todayCounts: { water: 0, eyes: 0, stretch: 0 }, activeBubble: null },
    careItems: [],
    carePanelOpen: false,
    todoStats: { items: [], todosDone: 0, todosTotal: 0, dailyCard: null },
    quietDesk: { dockMode: "right_thumb", intensityTier: "gentle_micro", touchAvoidanceOn: true, ghostPassthrough: false },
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
    const ft = st.focusTimer || { status: "idle", durationMin: 25 };
    const nowMs = Date.now();
    let remSec = Math.max(5, Math.round(Number(ft.durationMin) || 25)) * 60;
    let running = false;
    let paused = false;
    if (ft.status === "running") {
      const remMs = Math.max(0, Number(ft.targetEndTs || 0) - nowMs);
      if (remMs <= 0 && ft.sessionId) {
        saveStore.settleFocusSession(ft.sessionId, ft.durationMin, nowMs);
        return this.syncFromSave();
      }
      running = true;
      remSec = Math.ceil(remMs / 1000);
    } else if (ft.status === "paused") {
      paused = true;
      remSec = Math.ceil(Math.max(1000, Number(ft.pausedRemainingMs || 60000)) / 1000);
    }
    const mm = String(Math.floor(remSec / 60)).padStart(2, "0");
    const ss = String(remSec % 60).padStart(2, "0");
    saveStore.reconcileCareReminders(nowMs);
    const careStats = saveStore.getCareStats();
    const careItems = [
      { id: "water", icon: "💧", label: "温柔喝水", enabled: Boolean(careStats.preferences.water && careStats.preferences.water.enabled), intervalMin: (careStats.preferences.water && careStats.preferences.water.intervalMin) || 45 },
      { id: "eyes", icon: "🌿", label: "远眺护眼", enabled: Boolean(careStats.preferences.eyes && careStats.preferences.eyes.enabled), intervalMin: (careStats.preferences.eyes && careStats.preferences.eyes.intervalMin) || 30 },
      { id: "stretch", icon: "🧘", label: "久坐舒展", enabled: Boolean(careStats.preferences.stretch && careStats.preferences.stretch.enabled), intervalMin: (careStats.preferences.stretch && careStats.preferences.stretch.intervalMin) || 60 }
    ];
    this.setData({
      save: st,
      curChar,
      curHatSprite: hatObj ? hatObj.sprite : "",
      hats,
      pomoRunning: running,
      pomoPaused: paused,
      focusDurMin: Number(ft.durationMin || 25),
      pomoSec: remSec,
      pomoDisplay: mm + ":" + ss,
      focusStats: saveStore.getFocusStats(nowMs),
      careStats,
      careItems,
      todoStats: saveStore.getDailyTodoStats(nowMs),
      quietDesk: saveStore.getQuietDeskStats(),
      ambientOn: Boolean(st.ambientEnabled)
    });
  },
  onSetQuietDock(e) {
    const dm = (e && e.currentTarget && e.currentTarget.dataset && e.currentTarget.dataset.dock) || "right_thumb";
    saveStore.setQuietDeskPref({ dockMode: dm });
    this.syncFromSave();
  },
  onSetQuietTier(e) {
    const tr = (e && e.currentTarget && e.currentTarget.dataset && e.currentTarget.dataset.tier) || "gentle_micro";
    saveStore.setQuietDeskPref({ intensityTier: tr });
    this.syncFromSave();
  },
  onToggleQuietGhost() {
    const cur = saveStore.getQuietDeskStats();
    saveStore.setQuietDeskPref({ ghostPassthrough: !cur.ghostPassthrough });
    this.syncFromSave();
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
  startFocusByMinutes(mins) {
    wxAudio.playTap();
    if (this._pomoTimer) { clearInterval(this._pomoTimer); this._pomoTimer = null; }
    const durMin = Math.max(5, Math.min(120, Math.round(Number(mins) || 25)));
    const nowMs = Date.now();
    const sid = "wxft_" + nowMs + "_" + Math.floor(Math.random() * 1e6).toString(36);
    const st = saveStore.loadState();
    st.focusTimer = {
      status: "running",
      sessionId: sid,
      durationMin: durMin,
      totalDurationMs: durMin * 60000,
      targetEndTs: nowMs + durMin * 60000,
      pausedRemainingMs: 0,
      soundMode: st.ambientEnabled ? "ambient" : "silent"
    };
    saveStore.saveState(st);
    saveStore.unlockSticker("stk_quiet_desk_companion");
    const cur = catalog.CHARS[st.charId] || catalog.CHARS.whale;
    this.setData({ bubbleText: cur.emo + " 开启 " + durMin + " 分钟低打扰专注伴读啦～" });
    this.syncFromSave();
    this._pomoTimer = setInterval(() => {
      const sNow = saveStore.loadState();
      if (!sNow.focusTimer || sNow.focusTimer.status !== "running") {
        clearInterval(this._pomoTimer);
        this._pomoTimer = null;
        return;
      }
      const remMs = Math.max(0, Number(sNow.focusTimer.targetEndTs || 0) - Date.now());
      if (remMs <= 0) {
        clearInterval(this._pomoTimer);
        this._pomoTimer = null;
        this.completeActiveFocusSession();
        return;
      }
      this.syncFromSave();
    }, 1000);
    return sid;
  },
  completeActiveFocusSession() {
    const st = saveStore.loadState();
    const ft = st.focusTimer || {};
    if (!ft.sessionId) return { deduplicated: true, coinsGain: 0 };
    const res = saveStore.settleFocusSession(ft.sessionId, ft.durationMin, Date.now());
    if (!res.deduplicated) {
      wxAudio.playWinChord();
      const lines = {
        whale: "🌊 " + ft.durationMin + "分钟专注靠岸啦！喝口温水转转肩膀吧 (+" + res.coinsGain + "🪙)",
        cat: "🐾 " + ft.durationMin + "分钟专注完成喵！奶橘陪你伸个懒腰喝口水 (+" + res.coinsGain + "🪙)",
        fox: "❄️ " + ft.durationMin + "分钟专注化作星光收进手账啦，轻舒肩背歇息片刻吧 (+" + res.coinsGain + "🪙)"
      };
      this.setData({ bubbleText: lines[st.charId] || lines.whale });
    }
    this.syncFromSave();
    return res;
  },
  onStartFocusPreset(e) {
    const m = Number(e && e.currentTarget && e.currentTarget.dataset && e.currentTarget.dataset.min) || 25;
    this.startFocusByMinutes(m);
  },
  onCycleCustomFocus() {
    const st = saveStore.loadState();
    const cycle = [10, 20, 35, 60, 90, 120];
    const cur = Math.max(5, Math.min(120, Math.round(Number(st.focusCustomMin) || 35)));
    const nxt = cycle[(cycle.indexOf(cur) + 1) % cycle.length];
    st.focusCustomMin = nxt;
    saveStore.saveState(st);
    this.startFocusByMinutes(nxt);
  },
  onPauseResumeFocus() {
    const st = saveStore.loadState();
    const ft = st.focusTimer || { status: "idle" };
    const nowMs = Date.now();
    if (ft.status === "running") {
      ft.status = "paused";
      ft.pausedRemainingMs = Math.max(1000, Number(ft.targetEndTs || 0) - nowMs);
      ft.targetEndTs = 0;
      saveStore.saveState(st);
      this.setData({ bubbleText: "⏸ 专注钟已暂停，喝口水随时继续～" });
    } else if (ft.status === "paused") {
      ft.status = "running";
      ft.targetEndTs = nowMs + Math.max(1000, Number(ft.pausedRemainingMs || 60000));
      ft.pausedRemainingMs = 0;
      saveStore.saveState(st);
      this.setData({ bubbleText: "▶ 继续安静陪伴你专注啦～" });
    }
    this.syncFromSave();
  },
  onStopFocusEarly() {
    if (this._pomoTimer) { clearInterval(this._pomoTimer); this._pomoTimer = null; }
    const st = saveStore.loadState();
    const dur = Number((st.focusTimer && st.focusTimer.durationMin) || 25);
    st.focusTimer = { status: "idle", sessionId: "", durationMin: dur, totalDurationMs: dur * 60000, targetEndTs: 0, pausedRemainingMs: 0, soundMode: "silent" };
    saveStore.saveState(st);
    this.setData({ bubbleText: "🫧 提前结束零扣分、无压力，先歇口气喝杯温水吧～" });
    this.syncFromSave();
  },
  onTogglePomodoro() {
    const st = saveStore.loadState();
    if (st.focusTimer && (st.focusTimer.status === "running" || st.focusTimer.status === "paused")) {
      this.onStopFocusEarly();
      return;
    }
    this.startFocusByMinutes(25);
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
  onToggleCarePanel() {
    this.setData({ carePanelOpen: !this.data.carePanelOpen });
  },
  onToggleCareType(e) {
    const t = (e && e.currentTarget && e.currentTarget.dataset && e.currentTarget.dataset.type) || "water";
    const cur = saveStore.getCareStats();
    const curEn = Boolean(cur.preferences[t] && cur.preferences[t].enabled);
    saveStore.setCarePreference(t, { enabled: !curEn }, Date.now());
    this.syncFromSave();
  },
  onCycleCareInterval(e) {
    const t = (e && e.currentTarget && e.currentTarget.dataset && e.currentTarget.dataset.type) || "water";
    const cur = saveStore.getCareStats();
    const cycle = [30, 45, 60, 90];
    const curIv = (cur.preferences[t] && cur.preferences[t].intervalMin) || 45;
    const nxt = cycle[(cycle.indexOf(curIv) + 1) % cycle.length];
    saveStore.setCarePreference(t, { intervalMin: nxt }, Date.now());
    this.syncFromSave();
  },
  onCompleteCare() {
    const res = saveStore.completeCareReminder("", Date.now());
    if (res.completed) {
      wxAudio.playTap();
      this.setData({ bubbleText: "💧 谢谢你温柔照顾自己～" + (res.coinsGain > 0 ? " (+" + res.coinsGain + "🪙)" : "") });
    }
    this.syncFromSave();
  },
  onSnoozeCare() {
    saveStore.snoozeCareReminder(15, Date.now());
    this.setData({ bubbleText: "🫧 好哒，15分钟后再轻轻提醒你～" });
    this.syncFromSave();
  },
  onEnableCareDnd() {
    saveStore.enableCareTodayDnd(Date.now());
    this.setData({ bubbleText: "🌙 今日健康轻提醒已免打扰，明天自动恢复～" });
    this.syncFromSave();
  },
  onAddTodoPreset(e) {
    const txt = (e && e.currentTarget && e.currentTarget.dataset && e.currentTarget.dataset.text) || "推进核心工作25分钟";
    const res = saveStore.addDailyTodo(txt, Date.now());
    if (res.added) wxAudio.playTap();
    this.syncFromSave();
  },
  onToggleTodo(e) {
    const id = (e && e.currentTarget && e.currentTarget.dataset && e.currentTarget.dataset.id) || "";
    const res = saveStore.toggleDailyTodo(id, Date.now());
    if (res.changed && res.done) wxAudio.playTap();
    this.syncFromSave();
  },
  onRemoveTodo(e) {
    const id = (e && e.currentTarget && e.currentTarget.dataset && e.currentTarget.dataset.id) || "";
    saveStore.removeDailyTodo(id, Date.now());
    this.syncFromSave();
  },
  onFocusTodo(e) {
    const id = (e && e.currentTarget && e.currentTarget.dataset && e.currentTarget.dataset.id) || "";
    const sid = this.startFocusByMinutes(25);
    saveStore.linkTodoToActiveFocus(id);
    this.syncFromSave();
    return sid;
  },
  onGenerateDailyCard() {
    const res = saveStore.generateDailySummaryCard(Date.now());
    wxAudio.playWinChord();
    this.setData({ bubbleText: "💌 已生成今日喵爪治愈日结卡并存入手账！" + (res.coinsGain > 0 ? " (+" + res.coinsGain + "🪙)" : "") });
    this.syncFromSave();
    return res;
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
    write_json(mp_root / "pages" / "games" / "index.json", {"navigationBarTitleText": f"🃏 {native_count}款原生单机棋牌与治愈小游戏"})
    write_text(
        mp_root / "pages" / "games" / "index.wxml",
        '''<view class="safe-page">
  <view class="card" style="padding:16rpx 20rpx;">
    <view class="row-between">
      <text style="font-size:25rpx;font-weight:800;color:#fde68a;">🐾 小程序原生可玩 {{nativeCount}} 款单机游戏 · 0内购 · 离线畅玩</text>
      <view class="pill">🪙 {{coins}}</view>
    </view>
  </view>
  <view class="card" style="padding:14rpx 20rpx;border-color:rgba(203,213,225,0.38);">
    <view style="font-size:21rpx;color:#cbd5e1;line-height:1.5;">📱 更多 {{h5OnlyCount}} 款（共 {{registryTotal}} 款，含{{h5OnlyExample}}）请打开手机 H5 / 电脑版畅玩。</view>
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
const h5OnlyTitles = catalog.H5_ONLY_GAME_TITLES || [];
const h5OnlyExample = h5OnlyTitles.length
  ? (h5OnlyTitles.slice(0, 2).join("、") + (h5OnlyTitles.length > 2 ? " 等" : ""))
  : "更多新游";

Page({
  data: {
    coins: 0,
    games: [],
    nativeCount: catalog.NATIVE_GAME_COUNT,
    registryTotal: catalog.REGISTRY_TOTAL_GAMES,
    h5OnlyCount: catalog.H5_ONLY_GAME_COUNT,
    h5OnlyExample: h5OnlyExample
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
    const target = catalog.GAMES.find((g) => g.wxRoute === url);
    if (target) wx.navigateTo({ url });
  }
});
''',
    )

    # ---------------- Page 3: pages/codex/index ----------------
    write_json(mp_root / "pages" / "codex" / "index.json", {"navigationBarTitleText": "📖 治愈收集手账 (15贴纸·专注记录·花语·鱼种)"})
    write_text(
        mp_root / "pages" / "codex" / "index.wxml",
        '''<view class="safe-page">
  <view class="card" style="border-color:rgba(246,223,169,0.58);">
    <view class="row-between">
      <text style="font-size:25rpx;font-weight:800;color:#fce7f3;">💌 老友记忆簿（{{memoryStats.totalEntries}}条 · 星标{{memoryStats.starredCount}} · 0读待办）</text>
      <view wx:if="{{memoryStats.totalEntries > 0}}" class="pill" bindtap="onClearMemories">清空</view>
    </view>
    <view wx:if="{{memoryStats.todayWhisper}}" style="font-size:21rpx;color:#fdf2f8;margin-top:8rpx;">{{memoryStats.todayWhisper.text}}</view>
    <view wx:else style="font-size:20rpx;color:#cbd5e1;margin-top:6rpx;">180日真实共同经历留存 · 14日防重 · 专注期0打扰</view>
  </view>

  <view class="card" style="border-color:rgba(253,230,138,0.62);">
    <view class="row-between">
      <text style="font-size:25rpx;font-weight:800;color:#fef3c7;">🧵 四季拼布共创手账（{{patchworkStats.unlockedCount}}/{{patchworkStats.swatchesTotal}}布片 · {{patchworkStats.templatesTotal}}底稿）</text>
      <view class="pill">作品 {{patchworkStats.savedWorksCount}}</view>
    </view>
    <view style="font-size:20rpx;color:#cbd5e1;margin-top:6rpx;">小程序 {{nativeCount}} 款原生游戏完局即获布片 + 5 类日常陪伴共创 · 挂入小窝与永久手账溯源</view>
  </view>

  <view class="card" style="border-color:rgba(246,223,169,0.58);">
    <view class="row-between">
      <text style="font-size:25rpx;font-weight:800;color:#fef3c7;">💌 喵爪治愈日结卡（近 {{todoStats.archive7d.length}} 日归档）</text>
      <view class="pill">✦ {{todoStats.liveCard.stampTitle}}</view>
    </view>
    <view style="font-size:21rpx;color:#e2e8f0;margin-top:8rpx;">
      今日三件事 {{todoStats.liveCard.todosDone}}/{{todoStats.liveCard.todosTotal}} · 专注 {{todoStats.liveCard.focusMinutes}}m · 轻关怀 {{todoStats.liveCard.careTotal}}次 · 花园 {{todoStats.liveCard.gardenFlowers}}花 · 棋牌 {{todoStats.liveCard.gamesPlayed}}局
    </view>
    <view style="font-size:21rpx;color:#fde68a;margin-top:6rpx;">{{todoStats.liveCard.quote}}</view>
  </view>

  <view class="card" style="border-color:rgba(134,222,193,0.5);">
    <view class="row-between">
      <text style="font-size:26rpx;font-weight:800;color:#a7f3d0;">⏱ 今日专注记录 · {{focusStats.badge}}</text>
      <view class="pill">本周 {{focusStats.weekMinutes}}/{{focusStats.nextTarget}}m</view>
    </view>
    <view style="font-size:22rpx;color:#e2e8f0;margin-top:8rpx;">
      今日完成 {{focusStats.todaySessions}} 次 · 累计 {{focusStats.todayMinutes}} 分钟（总计 {{focusStats.totalSessions}} 次 / {{focusStats.totalMinutes}} 分钟）
    </view>
  </view>

  <view class="card" style="border-color:rgba(125,211,252,0.45);">
    <view class="row-between">
      <text style="font-size:25rpx;font-weight:800;color:#bae6fd;">💧 今日喝水·护眼·舒展轻记录</text>
      <view class="pill">{{careStats.anyEnabled ? '温和守护中' : '默认未开启'}}</view>
    </view>
    <view style="font-size:22rpx;color:#e2e8f0;margin-top:8rpx;">
      💧喝水 {{careStats.todayCounts.water}} 次 · 🌿护眼 {{careStats.todayCounts.eyes}} 次 · 🧘舒展 {{careStats.todayCounts.stretch}} 次（零焦虑·0扣分）
    </view>
  </view>

  <view class="card" style="border-color:rgba(134,239,172,0.48);">
    <view class="row-between">
      <text style="font-size:25rpx;font-weight:800;color:#a7f3d0;">🌱 离线花园小帮手收获记录</text>
      <view class="pill">{{ghStats.enabled ? ghStats.helperId + '看护中' : '未指派'}}</view>
    </view>
    <view style="font-size:22rpx;color:#e2e8f0;margin-top:8rpx;">
      累计收获 {{ghStats.totalFlowersHarvested}} 朵水彩鲜花 · +{{ghStats.totalCoinsHarvested}} 萌爪币（24h封顶·永不枯萎）
    </view>
  </view>

  <view class="card">
    <view class="tab-bar-4">
      <view class="t-btn {{tab === 'visitors' ? 'on' : ''}}" data-tab="visitors" bindtap="onTab">🐾 访客 ({{visCount}}/6)</view>
      <view class="t-btn {{tab === 'stickers' ? 'on' : ''}}" data-tab="stickers" bindtap="onTab">🏷️ 贴纸 ({{stCount}}/{{stTotal}})</view>
      <view class="t-btn {{tab === 'flowers' ? 'on' : ''}}" data-tab="flowers" bindtap="onTab">🌸 花语 ({{flCount}}/6)</view>
      <view class="t-btn {{tab === 'fish' ? 'on' : ''}}" data-tab="fish" bindtap="onTab">🐠 鱼种 ({{fiCount}}/8)</view>
    </view>
  </view>

  <view wx:if="{{tab === 'visitors'}}">
    <view wx:for="{{visitors}}" wx:key="id" class="card" style="display:flex;gap:16rpx;align-items:center;">
      <image src="{{item.sprite}}" mode="aspectFit" style="width:92rpx;height:92rpx;flex-shrink:0;{{item.got ? '' : 'opacity:0.35;'}}" />
      <view style="flex:1;min-width:0;">
        <view class="row-between">
          <text style="font-size:25rpx;font-weight:800;color:{{item.got ? '#fef3c7' : '#cbd5e1'}};">{{item.got ? '🐾 ' + item.name : '❓ 神秘访客 · ' + item.title}}</text>
          <text class="pill">{{item.got || '待寻访'}}</text>
        </view>
        <view style="font-size:21rpx;color:#bae6fd;margin-top:6rpx;">{{item.got ? item.bio : '📜 线索：' + item.clue}}</view>
      </view>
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
.tab-bar-4 {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 8rpx;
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
    nativeCount: catalog.NATIVE_GAME_COUNT,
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
    const visUnlocked = (st.visitors && st.visitors.unlocked) || {};
    const visitors = (catalog.HIDDEN_VISITORS || []).map((v) => Object.assign({}, v, {
      got: visUnlocked[v.id] || ""
    }));
    this.setData({
      stickers,
      flowers,
      fishList,
      visitors,
      focusStats: saveStore.getFocusStats(Date.now()),
      careStats: saveStore.getCareStats(),
      ghStats: saveStore.getGardenHelperStats(),
      todoStats: saveStore.getDailyTodoStats(Date.now()),
      memoryStats: saveStore.getMemoryBookStats(Date.now()),
      patchworkStats: saveStore.getPatchworkStats(),
      stTotal: stickers.length,
      stCount: stickers.filter((x) => Boolean(x.got)).length,
      flCount: flowers.filter((x) => Boolean(x.got)).length,
      fiCount: fishList.filter((x) => Boolean(x.got)).length,
      visCount: visitors.filter((x) => Boolean(x.got)).length
    });
  },
  onTab(e) {
    const tab = (e && e.currentTarget && e.currentTarget.dataset && e.currentTarget.dataset.tab) || "stickers";
    this.setData({ tab });
  },
  onClearMemories() {
    saveStore.clearAllMemories();
    this.syncCodex();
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
  <view wx:if="{{ghPending}}" class="card" style="border-color:rgba(246,223,169,0.72);">
    <view style="font-size:25rpx;font-weight:800;color:#a7f3d0;">🌱 小帮手归来收获小报（0枯萎）</view>
    <view style="font-size:22rpx;color:#f8fafc;margin-top:6rpx;">{{ghPending.line}} (+{{ghPending.coinsGain}}🪙)</view>
    <view class="btn-rose" style="margin-top:10rpx;padding:10rpx 18rpx;font-size:23rpx;" bindtap="onClaimGh">🧺 一键收入花篮与手账</view>
  </view>
  <view class="card" style="border-color:rgba(134,239,172,0.45);">
    <view class="row-between">
      <text style="font-size:24rpx;font-weight:800;color:#a7f3d0;">🌱 离线花园小帮手（24h封顶·永不枯萎）</text>
      <text wx:if="{{ghEnabled}}" class="pill" bindtap="onPauseGh">暂停</text>
    </view>
    <view style="display:grid;grid-template-columns:repeat(3,1fr);gap:10rpx;margin-top:10rpx;">
      <view class="btn-soft" style="{{ghHelperId === 'whale' && ghEnabled ? 'border-color:#34d399;color:#a7f3d0;' : ''}}" data-id="whale" bindtap="onAssignGh">🐳汐汐</view>
      <view class="btn-soft" style="{{ghHelperId === 'cat' && ghEnabled ? 'border-color:#34d399;color:#a7f3d0;' : ''}}" data-id="cat" bindtap="onAssignGh">🐱奶橘</view>
      <view class="btn-soft" style="{{ghHelperId === 'fox' && ghEnabled ? 'border-color:#34d399;color:#a7f3d0;' : ''}}" data-id="fox" bindtap="onAssignGh">🦊雪团</view>
    </view>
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
    ghEnabled: false,
    ghHelperId: "whale",
    ghPending: null,
    statusMsg: "🌱 轻触花圃播种/浇水/收获 6 种水彩花卉，或点击木栈桥荷塘垂钓 8 种珍稀鱼类！"
  },
  onLoad() {
    this.hitRegions = [];
    this.selectedSeedIdx = 0;
    this.fishingTension = 0;
    this.syncGh();
  },
  onShow() {
    this.syncGh();
  },
  syncGh() {
    saveStore.evaluateGardenHelper(Date.now());
    const st = saveStore.loadState();
    const gh = saveStore.getGardenHelperStats();
    this.setData({
      coins: st.coins,
      ghEnabled: Boolean(gh.enabled),
      ghHelperId: gh.helperId,
      ghPending: gh.pendingReport || null
    });
  },
  onAssignGh(e) {
    const cid = (e && e.currentTarget && e.currentTarget.dataset && e.currentTarget.dataset.id) || "whale";
    saveStore.assignGardenHelper(cid, Date.now());
    wxAudio.playTap();
    this.setData({ statusMsg: "🌱 已指派小帮手温柔照看花田（24h封顶·永不枯萎）～" });
    this.syncGh();
  },
  onPauseGh() {
    saveStore.pauseGardenHelper();
    this.setData({ statusMsg: "🌱 小帮手已暂停歇息～" });
    this.syncGh();
  },
  onClaimGh() {
    const res = saveStore.claimOfflineGardenHarvest("", Date.now());
    if (res.claimed) {
      wxAudio.playWinChord();
      this.setData({ statusMsg: "🧺 已收下离线看护的 " + res.extraFlowers + " 朵鲜花与 +" + res.extraCoins + "🪙！" });
    }
    this.syncGh();
    this.drawGarden();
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
        "../paw_northeast_hongshi/game_core.mjs": "./hongshi_core.js",
    }
    for src_dir, out_name in [
        ("paw_northeast_hongshi", "hongshi_core.js"),
        ("paw_sichuan_mahjong", "sichuan_core.js"),
        ("paw_shanxi_koudian", "shanxi_core.js"),
        ("paw_daily_puzzle", "daily_puzzle_core.js"),
        ("paw_reversi", "reversi_core.js"),
        ("paw_solitaire", "solitaire_core.js"),
        ("paw_color_cards", "color_cards_core.js"),
    ]:
        write_text(
            bm_root / "cores" / out_name,
            transpile_esm_to_cjs((MINIGAMES_DIR / src_dir / "game_core.mjs").read_text(encoding="utf-8"), mj_import_map),
        )
    write_text(
        bm_root / "cores" / "daily_puzzle_bank.js",
        transpile_esm_to_cjs((MINIGAMES_DIR / "paw_daily_puzzle" / "puzzles_bank.mjs").read_text(encoding="utf-8"), {}),
    )

    for src_dir, out_name in [
        ("paw_shell_post", "shell_post_core.js"),
        ("paw_cloud_hop", "cloud_hop_core.js"),
        ("paw_garden_tea", "garden_tea_core.js"),
        ("paw_pastry_link", "pastry_link_core.js"),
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


    # ---------------- Game 6B: Daily 1-Minute Puzzle (`subpackages/board_mahjong/pages/daily_puzzle`) ----------------
    dp_dir = bm_root / "pages" / "daily_puzzle"
    write_json(dp_dir / "index.json", {"navigationBarTitleText": "🧩 每日一分钟·萌爪残局"})
    write_text(dp_dir / "index.wxss", game_wxss)
    write_text(dp_dir / "index.wxml", make_game_wxml())
    write_text(
        dp_dir / "index.js",
        '''"use strict";

const core = require("../../cores/daily_puzzle_core.js");
const bankMod = require("../../cores/daily_puzzle_bank.js");
const tilesMod = require("../../cores/mahjong_tiles.js");
const hsCore = require("../../cores/hongshi_core.js");
const saveStore = require("../../../../shared/save_store.js");
const wxCanvas = require("../../../../shared/wx_canvas.js");
const wxAudio = require("../../../../shared/wx_audio.js");

const BANK = bankMod.PUZZLES_BANK || [];

Page({
  data: {
    headerBadge: "🧩 每日一分钟·萌爪残局",
    primaryLabel: "✨ 智能妙手破局",
    settlementTitle: "",
    settlementText: ""
  },
  onLoad() {
    this.hitRegions = [];
    this.puzzleIdx = 0;
    this.solvedCount = 0;
    this.startRound(0);
  },
  onReady() {
    wxCanvas.bindCanvas2D(this, "#gameCanvas", (surface) => {
      this.surface = surface;
      this.render();
    });
  },
  startRound(idxOrSeed) {
    const raw = Number(idxOrSeed);
    this.puzzleIdx = BANK.length > 0 ? ((Math.abs(Math.round(raw || 0))) % BANK.length) : 0;
    this.puzzle = BANK[this.puzzleIdx];
    this.finished = false;
    this.statusTip = this.puzzle ? this.puzzle.goalBanner : "点击牌面或点智能妙手破局";
    if (this.puzzle && this.puzzle.category === "mahjong") {
      this.mjInfo = core.analyzeMahjongPuzzle(this.puzzle);
    } else if (this.puzzle && this.puzzle.category === "hongshi") {
      this.hsState = core.createHongshiPuzzleState(this.puzzle);
    } else if (this.puzzle && this.puzzle.category === "reversi") {
      this.revBoard = core.parseReversiBoard6x6(this.puzzle.boardRows);
    }
    this.setData({
      headerBadge: "🧩 " + (this.puzzle ? this.puzzle.id + " " + this.puzzle.title : "每日残局"),
      primaryLabel: "✨ 妙手破局",
      settlementTitle: "",
      settlementText: ""
    });
    this.render();
  },
  completePuzzleWin(summaryNote) {
    if (this.finished) return;
    this.finished = true;
    this.solvedCount = (this.solvedCount || 0) + 1;
    const pid = this.puzzle ? this.puzzle.id : "A01";
    const res = saveStore.settleMinigameResult({
      gameId: "paw_daily_puzzle",
      resultId: "wx_dp_" + core.formatLocalDateKey(new Date()) + "_" + pid + "_" + this.solvedCount,
      score: 120,
      coins: 26,
      fish: 1,
      loveDelta: 8,
      unlockedStickerId: "sticker_daily_puzzle",
      completed: true
    });
    wxAudio.playWinChord();
    this.setData({
      settlementTitle: "🎉 " + (this.puzzle ? this.puzzle.winStampTitle : "一分钟绝妙破局！"),
      settlementText: summaryNote + " · 获得 +" + res.coinsGain + " 萌爪币 +" + res.loveGain + " 好感（点亮【每日萌爪破局宗师贴纸】）"
    });
    this.render();
  },
  render() {
    if (!this.surface || !this.puzzle) return;
    const { ctx, width: W, height: H } = this.surface;
    this.hitRegions = [];

    const grad = ctx.createLinearGradient(0, 0, 0, H);
    grad.addColorStop(0, "#243447");
    grad.addColorStop(1, "#141d2b");
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, W, H);

    ctx.fillStyle = "#fde68a";
    ctx.font = "bold 13px sans-serif";
    ctx.textAlign = "center";
    ctx.fillText(this.puzzle.title + " (" + this.puzzle.difficulty + ")", W * 0.5, 26);

    ctx.fillStyle = "#cbd5e1";
    ctx.font = "11px sans-serif";
    ctx.fillText(String(this.statusTip || "").slice(0, 28), W * 0.5, 48);

    if (this.puzzle.category === "mahjong" && this.mjInfo) {
      const uids = this.mjInfo.uids14;
      const cols = 7;
      const tw = 44, th = 62, gap = 6;
      const startX = Math.max(8, Math.floor((W - (cols * tw + (cols - 1) * gap)) * 0.5));
      uids.forEach((uid, idx) => {
        const r = Math.floor(idx / cols);
        const c = idx % cols;
        const x = startX + c * (tw + gap);
        const y = 86 + r * (th + 14);
        const tType = uid >> 2;
        wxCanvas.roundRect(ctx, x, y, tw, th, 8);
        ctx.fillStyle = "#fffbeb";
        ctx.fill();
        ctx.fillStyle = "#1e293b";
        ctx.font = "bold 12px sans-serif";
        ctx.fillText(tilesMod.tileName(tType), x + tw * 0.5, y + 36);
        this.hitRegions.push({ kind: "MJ_TILE", tileType: tType, x, y, w: tw, h: th });
      });
    } else if (this.puzzle.category === "hongshi" && this.hsState) {
      const leadTxt = this.hsState.trickLead ? ("对手出牌: " + this.hsState.trickLead.play.label) : "你拥有自由领出权";
      ctx.fillStyle = "#fda4af";
      ctx.font = "bold 12px sans-serif";
      ctx.fillText(leadTxt + " · 对手剩 " + this.hsState.oppHand.length + " 张", W * 0.5, 92);

      const hand = this.hsState.playerHand;
      const cw = 44, ch = 64;
      const step = hand.length > 1 ? Math.min(44, Math.floor((W - 28 - cw) / (hand.length - 1))) : 0;
      let cx = Math.max(10, Math.floor((W - (cw + Math.max(0, hand.length - 1) * step)) * 0.5));
      const cy = 176;
      hand.forEach((cid, idx) => {
        const card = hsCore.getCard(cid);
        wxCanvas.roundRect(ctx, cx, cy, cw, ch, 8);
        ctx.fillStyle = "#fff1f2";
        ctx.fill();
        ctx.fillStyle = (card.suit === "H" || card.suit === "D" || card.rank === 17) ? "#e11d48" : "#0f172a";
        ctx.font = "bold 12px sans-serif";
        ctx.fillText(card.suitSymbol + card.rankLabel, cx + cw * 0.5, cy + 36);
        this.hitRegions.push({ kind: "HS_CARD", cardId: cid, x: cx, y: cy, w: idx === hand.length - 1 ? cw : Math.max(18, step), h: ch });
        cx += step;
      });
    } else if (this.puzzle.category === "reversi" && this.revBoard) {
      const cell = 44;
      const bx0 = Math.floor((W - cell * 6) * 0.5);
      const by0 = 76;
      const legal = core.getLegalReversiMoves(this.revBoard, 1);
      for (let r = 0; r < 6; r++) {
        for (let c = 0; c < 6; c++) {
          const x = bx0 + c * cell;
          const y = by0 + r * cell;
          wxCanvas.roundRect(ctx, x + 1, y + 1, cell - 2, cell - 2, 6);
          ctx.fillStyle = "#1e3a2f";
          ctx.fill();
          const v = this.revBoard[r * 6 + c];
          if (v === 1 || v === 2) {
            ctx.beginPath();
            ctx.arc(x + cell * 0.5, y + cell * 0.5, 15, 0, Math.PI * 2);
            ctx.fillStyle = v === 1 ? "#fde68a" : "#334155";
            ctx.fill();
          } else {
            const mv = legal.find((m) => m.r === r && m.c === c);
            if (mv) {
              ctx.beginPath();
              ctx.arc(x + cell * 0.5, y + cell * 0.5, 5, 0, Math.PI * 2);
              ctx.fillStyle = "#6ee7b7";
              ctx.fill();
            }
          }
          this.hitRegions.push({ kind: "REV_CELL", r, c, x, y, w: cell, h: cell });
        }
      }
    }
  },
  onCanvasTouch(ev) {
    if (!this.surface || !this.puzzle || this.finished) return;
    const pt = wxCanvas.extractTouchPoint(ev, this.surface.rectLeft, this.surface.rectTop);
    const hit = wxCanvas.hitTestRegions(this.hitRegions, pt);
    if (!hit) return;
    wxAudio.playCardTile();
    if (hit.kind === "MJ_TILE" && this.mjInfo) {
      if (this.mjInfo.optimalDiscards.includes(hit.tileType)) {
        this.completePuzzleWin("打出最优定缺/听口牌 " + tilesMod.tileName(hit.tileType));
      } else {
        this.statusTip = "这手不是最宽高番听口哦，零惩罚再试一张～";
        this.render();
      }
    } else if (hit.kind === "HS_CARD" && this.hsState) {
      const nxt = core.stepHongshiEndgame(this.hsState, { type: "PLAY", cardIds: [hit.cardId] });
      if (nxt) {
        this.hsState = nxt;
        if (this.hsState.playerHand.length === 0) {
          this.completePuzzleWin("红十残局精准清手绝杀");
          return;
        }
        if (this.hsState.turn === "opp" && this.hsState.oppHand.length > 0) {
          const oppSol = core.solveHongshiEndgame(this.hsState);
          if (oppSol && oppSol.bestAction) {
            const afterOpp = core.stepHongshiEndgame(this.hsState, oppSol.bestAction);
            if (afterOpp) this.hsState = afterOpp;
          }
        }
        if (this.hsState.oppHand.length === 0) {
          this.hsState = core.createHongshiPuzzleState(this.puzzle);
          this.statusTip = "被对手抢先走完啦，已1秒无损重置重试～";
        }
        this.render();
      }
    } else if (hit.kind === "REV_CELL" && this.revBoard) {
      const legal = core.getLegalReversiMoves(this.revBoard, 1);
      const mv = legal.find((m) => m.r === hit.r && m.c === hit.c);
      if (mv) {
        let stepRes = core.applyReversiMove(this.revBoard, mv, 1);
        this.revBoard = stepRes.board;
        while (!stepRes.terminal && stepRes.turn === 2) {
          const oppSol = core.solveReversiEndgame(this.revBoard, 2);
          if (!oppSol || !oppSol.bestMove) break;
          stepRes = core.applyReversiMove(this.revBoard, oppSol.bestMove, 2);
          this.revBoard = stepRes.board;
        }
        if (stepRes.terminal) {
          const cnt = core.countReversiDiscs(this.revBoard);
          if (cnt.margin > 0) this.completePuzzleWin("翻转棋净胜 +" + cnt.margin + " 子逆转");
          else {
            this.revBoard = core.parseReversiBoard6x6(this.puzzle.boardRows);
            this.statusTip = "差一点翻盘，已1秒无损复原再试～";
          }
        }
        this.render();
      }
    }
  },
  onSmartHint() {
    if (!this.puzzle || this.finished) return;
    wxAudio.playTap();
    if (this.puzzle.category === "mahjong" && this.mjInfo) {
      const bestTile = this.mjInfo.optimalDiscards[0];
      this.completePuzzleWin("妙手打出 " + tilesMod.tileName(bestTile) + " 达成最优听口");
    } else if (this.puzzle.category === "hongshi" && this.hsState) {
      // Reset if a random touch test put hsState into a losing branch, then execute solver forced-win line
      let sol = core.solveHongshiEndgame(this.hsState);
      if (!sol || !sol.forcedWin || !sol.bestAction) {
        this.hsState = core.createHongshiPuzzleState(this.puzzle);
        sol = core.solveHongshiEndgame(this.hsState);
      }
      if (sol && sol.bestAction) {
        const nxt = core.stepHongshiEndgame(this.hsState, sol.bestAction);
        if (nxt) {
          this.hsState = nxt;
          if (this.hsState.playerHand.length === 0) {
            this.completePuzzleWin("东北红十控牌必胜解达成");
            return;
          }
          if (this.hsState.turn === "opp" && this.hsState.oppHand.length > 0) {
            const oppSol = core.solveHongshiEndgame(this.hsState);
            if (oppSol && oppSol.bestAction) {
              const afterOpp = core.stepHongshiEndgame(this.hsState, oppSol.bestAction);
              if (afterOpp) this.hsState = afterOpp;
            }
          }
          if (this.hsState.playerHand.length === 0) {
            this.completePuzzleWin("东北红十控牌必胜解达成");
            return;
          }
        }
      }
      this.render();
    } else if (this.puzzle.category === "reversi" && this.revBoard) {
      let sol = core.solveReversiEndgame(this.revBoard, 1);
      if (!sol || !sol.solvable || !sol.bestMove) {
        this.revBoard = core.parseReversiBoard6x6(this.puzzle.boardRows);
        sol = core.solveReversiEndgame(this.revBoard, 1);
      }
      if (sol && sol.bestMove) {
        let stepRes = core.applyReversiMove(this.revBoard, sol.bestMove, 1);
        this.revBoard = stepRes.board;
        while (!stepRes.terminal && stepRes.turn === 2) {
          const oppSol = core.solveReversiEndgame(this.revBoard, 2);
          if (!oppSol || !oppSol.bestMove) break;
          stepRes = core.applyReversiMove(this.revBoard, oppSol.bestMove, 2);
          this.revBoard = stepRes.board;
        }
        if (stepRes.terminal) {
          const cnt = core.countReversiDiscs(this.revBoard);
          if (cnt.margin > 0) {
            this.completePuzzleWin("翻转棋净胜 +" + cnt.margin + " 子完美收官");
            return;
          }
        }
      }
      this.render();
    }
  },
  onPrimaryAction() {
    this.onSmartHint();
  },
  onNewRound() {
    this.startRound(this.puzzleIdx + 1);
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

    # ---------------- Game 10: Pastry Link (`subpackages/cozy_island/pages/pastry_link`) ----------------
    pl_dir = ci_root / "pages" / "pastry_link"
    write_json(pl_dir / "index.json", {"navigationBarTitleText": "🍡 萌爪点心铺·午后连连看"})
    write_text(pl_dir / "index.wxss", game_wxss)
    write_text(pl_dir / "index.wxml", make_game_wxml())
    write_text(
        pl_dir / "index.js",
        '''"use strict";

const core = require("../../cores/pastry_link_core.js");
const saveStore = require("../../../../shared/save_store.js");
const wxCanvas = require("../../../../shared/wx_canvas.js");
const wxAudio = require("../../../../shared/wx_audio.js");

Page({
  data: {
    headerBadge: "🍡 8×6 和菓子两折连线",
    primaryLabel: "🍡 智能牵线一对",
    settlementTitle: "",
    settlementText: ""
  },
  onLoad() {
    this.hitRegions = [];
    this.selectedCell = null;
    this.seed = (Date.now() & 0x7fffffff) || 20261225;
    this.startRound(this.seed);
  },
  onReady() {
    wxCanvas.bindCanvas2D(this, "#gameCanvas", (surface) => {
      this.surface = surface;
      this.render();
    });
  },
  startRound(seed) {
    this.seed = (Number(seed) >>> 0) || 20261225;
    this.game = core.createGame(this.seed);
    this.selectedCell = null;
    this.settled = false;
    this.setData({
      headerBadge: "🍡 剩余 " + this.game.remainingTiles + " 枚和菓子",
      primaryLabel: "🍡 智能牵线一对",
      settlementTitle: "",
      settlementText: ""
    });
    this.render();
  },
  checkSettle() {
    if (!this.game) return;
    this.setData({
      headerBadge: "🍡 得分 " + this.game.score + " · 剩余 " + this.game.remainingTiles + " 枚"
    });
    if (this.game.won && !this.settled) {
      this.settled = true;
      const res = saveStore.settleMinigameResult({
        gameId: "paw_pastry_link",
        resultId: "wx_pl_" + this.seed + "_" + Date.now(),
        score: this.game.score,
        coins: this.game.coins || 32,
        fish: 1,
        loveDelta: 9,
        unlockedStickerId: "sticker_pastry_link",
        completed: true
      });
      wxAudio.playWinChord();
      this.setData({
        settlementTitle: "🎉 24 对和菓子完美清盘！",
        settlementText: "获得 +" + res.coinsGain + " 萌爪币 · 好感 +" + res.loveGain + "（点亮【萌爪和菓子食盒贴纸】）"
      });
    }
  },
  render() {
    if (!this.surface || !this.game) return;
    const { ctx, width: W, height: H } = this.surface;
    this.hitRegions = [];

    const grad = ctx.createLinearGradient(0, 0, 0, H);
    grad.addColorStop(0, "#3b232e");
    grad.addColorStop(1, "#1e1420");
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, W, H);

    const cw = 40, ch = 46, gap = 3;
    const x0 = Math.max(6, Math.floor((W - (8 * cw + 7 * gap)) * 0.5));
    const y0 = 42;
    for (let r = 1; r <= 6; r++) {
      for (let c = 1; c <= 8; c++) {
        const val = this.game.grid[r][c];
        const x = x0 + (c - 1) * (cw + gap);
        const y = y0 + (r - 1) * (ch + gap);
        if (val >= 0) {
          const isSel = this.selectedCell && this.selectedCell[0] === r && this.selectedCell[1] === c;
          wxCanvas.roundRect(ctx, x, y, cw, ch, 7);
          ctx.fillStyle = isSel ? "#fde68a" : "#fff1f2";
          ctx.fill();
          ctx.fillStyle = "#881337";
          ctx.font = "bold 11px sans-serif";
          ctx.textAlign = "center";
          const nm = (core.PASTRY_CATALOG[val] && core.PASTRY_CATALOG[val].name) || ("菓" + val);
          ctx.fillText(nm.slice(0, 2), x + cw * 0.5, y + 27);
          this.hitRegions.push({ kind: "PASTRY", r, c, x, y, w: cw, h: ch });
        }
      }
    }
  },
  onCanvasTouch(ev) {
    if (!this.surface || !this.game || this.game.won) return;
    const pt = wxCanvas.extractTouchPoint(ev, this.surface.rectLeft, this.surface.rectTop);
    const hit = wxCanvas.hitTestRegions(this.hitRegions, pt);
    if (!hit || hit.kind !== "PASTRY") return;
    wxAudio.playTap();
    if (!this.selectedCell) {
      this.selectedCell = [hit.r, hit.c];
    } else {
      core.playMatch(this.game, this.selectedCell, [hit.r, hit.c]);
      this.selectedCell = null;
      this.checkSettle();
    }
    this.render();
  },
  onSmartHint() {
    if (!this.game || this.game.won) return;
    wxAudio.playTap();
    const pair = core.chooseHeuristicPair(this.game.grid);
    if (pair) {
      core.playMatch(this.game, pair.a, pair.b);
      this.selectedCell = null;
      this.checkSettle();
      this.render();
    }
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

    # Main package 6 hidden Ghibli watercolor visitors (quantized 128px ~10KB each -> ~62KB total!)
    for vid in ("rainbell_frog", "hearth_hedgehog", "foam_otter", "starlight_owl", "dew_bunny", "shiba_finch"):
        write_quantized_png(
            PAW_ROOT / "visitors_clean" / f"visitor_{vid}.png",
            mp_root / "assets" / "visitors" / f"visitor_{vid}.png",
            max_dim=128,
            colors=128,
        )

    # Main package game covers: only the 11 native-playable games (no dead covers for H5/desktop-only titles)
    for g in registry_games:
        if g["gameId"] not in WX_NATIVE_GAME_ID_SET:
            continue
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
    build_root_and_main_pages(OUT_MP, games)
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
    native_ids = [g["gameId"] for g in games if g["gameId"] in WX_NATIVE_GAME_ID_SET]
    h5_only_ids = [g["gameId"] for g in games if g["gameId"] not in WX_NATIVE_GAME_ID_SET]
    summary = {
        "out_dir": str(OUT_MP),
        "main_package_bytes": main_bytes,
        "main_package_mb": round(main_bytes / 1_000_000, 4),
        "subpackages_bytes": sub_bytes,
        "total_bytes": total_bytes,
        "total_mb": round(total_bytes / 1_000_000, 4),
        "games_count": len(games),
        "registry_games_count": len(games),
        "native_games_count": len(native_ids),
        "native_games_ratio": f"{len(native_ids)}/{len(games)}",
        "native_game_ids": native_ids,
        "h5_only_games_count": len(h5_only_ids),
        "h5_only_game_ids": h5_only_ids,
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return summary


if __name__ == "__main__":
    build_all()
