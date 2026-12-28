#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
verify_wechat_miniprogram.py
《喵爪桌伴》原生微信小程序完整全家桶独立自动化真运行验收器（默认无参对工作区 100% 只读）：
  1. 包体硬预算门（W-02）：
     - 主包字节数 <= 1,800,000 Bytes（严格低于 1.85 MB 及微信 2048 KB 扫码预览上限）；
     - 单个分包 <= 15,000,000 Bytes，全工程总字节 <= 25,000,000 Bytes；
     - 0 个 .mp3 文件、0 个 .svg 文件/引用。
  2. 原生合规与零假壳门（W-01 / W-03 / W-06）：
     - 全目录扫描确认 0 处 `web-view`、0 处 `/Users/` 开发机路径泄漏、0 处 `http://` 或 `https://` 远程依赖、0 个 .svg 文件/引用；
     - `app.json` 注册的 3 个主包页面 + 4 个分包共 14 个页面（合计 17 个页面）四件套 (.js/.json/.wxml/.wxss) 100% 齐备；
     - v1.6.0 诚实范围门：catalog.js 中每一条 game 的 wxRoute 必须在 app.json 声明且页面四件套真实存在，杜绝「列表有入口、点击 navigateTo 失败」的假 PASS；
     - 全部 .js 模块通过 `node --check` 语法校验。
  3. Node `vm` 纯净无 DOM 沙盒全链路真运行门（W-03 / W-04 / W-05 / W-06）：
     - 强制 `window = undefined, document = undefined, HTMLElement = undefined, localStorage = undefined`；
     - 挂载模拟 `wx.*` API + 虚拟 DPR Canvas 2D Context（统计真实绘制指令数与触控热区边界）；
     - 真实实例化 `App()` 并逐一加载运行主包与全部分包 **17/17 个 Page**：
       * 主页萌娘抚摸、切换角色、投喂米饭、换装头饰、番茄钟解锁贴纸；
       * 温馨小窝 Canvas 2D 插花/喂鱼/留声机触控解锁贴纸；
       * 后花园 Canvas 2D 种花收获 + 荷塘钓鱼触控解锁双贴纸；
       * 253 道科学冷知识快答真实答题解锁贴纸；
       * **全部 11/11 款小程序原生可玩单机游戏**（东北红十、软萌川麻、山西硬扣点、每日残局、翻转棋、花果接龙、彩爪接龙、贝壳邮局、跳跳岛、双杯花果茶、午后连连看）
         真实执行 `onLoad -> onReady (Canvas 2D 渲染) -> 真实坐标 bindtouchstart 点击 -> 智能完局结算 -> 写入 wxStorage('paw_save_v16')`；
       * 输出并校验「小程序原生游戏数 = 11/registry_total」（v1.7.0 为 11/20，其余 9 款仅手机 H5 / Mac+Win 绿色包提供；
         数量随 registry 动态计算，不再写死 8/19）；
       * 图鉴页核验 **16/16 枚纪念贴纸 100% 集齐点亮**！
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

MP_ROOT = Path(__file__).resolve().parent

MAX_MAIN_BYTES = 1_800_000
MAX_SUB_BYTES = 15_000_000
MAX_TOTAL_BYTES = 25_000_000

# 小程序诚实范围：仅以下 11 款 registry 游戏在小程序内拥有真实原生页面（v1.7.0 不新增第 20 款原生页）。
# 其余 registry_total - 11 款（v1.7.0 起 9 款，含 paw_pixel_nonogram、paw_twentyfour）只在手机 H5 / Mac+Win
# 绿色包提供，不允许出现在 catalog 里制造失效入口；总数/差集由 registry.json 动态计算。
EXPECTED_NATIVE_GAME_COUNT = 11
EXPECTED_NATIVE_GAME_ROUTES = frozenset({
    "subpackages/board_mahjong/pages/hongshi/index",
    "subpackages/board_mahjong/pages/sichuan/index",
    "subpackages/board_mahjong/pages/shanxi/index",
    "subpackages/board_mahjong/pages/daily_puzzle/index",
    "subpackages/board_mahjong/pages/reversi/index",
    "subpackages/board_mahjong/pages/solitaire/index",
    "subpackages/board_mahjong/pages/color_cards/index",
    "subpackages/cozy_island/pages/shell_post/index",
    "subpackages/cozy_island/pages/cloud_hop/index",
    "subpackages/cozy_island/pages/garden_tea/index",
    "subpackages/cozy_island/pages/pastry_link/index",
})

NODE_VM_HARNESS = r"""
"use strict";
const fs = require("fs");
const path = require("path");
const vm = require("vm");

const mpRoot = process.argv[2];
const EXPECTED_NATIVE_GAME_COUNT = Number(process.argv[3] || "11");
const appJson = JSON.parse(fs.readFileSync(path.join(mpRoot, "app.json"), "utf8"));

// All pages declared by app.json (main package + subpackages), used to block dangling catalog routes.
const declaredPages = new Set();
for (const p of (appJson.pages || [])) declaredPages.add(String(p).replace(/^\/+/, ""));
for (const sd of (appJson.subpackages || [])) {
  const root = String(sd.root || "").replace(/^\/+|\/+$/g, "");
  for (const sp of (sd.pages || [])) declaredPages.add((root + "/" + sp).replace(/^\/+/, ""));
}

// Virtual WeChat Storage & Audio & Canvas 2D Sandbox
const wxStorage = new Map();

function createMockCanvas2D(width, height) {
  let drawOps = 0;
  const ctx = {
    fillStyle: "#000",
    strokeStyle: "#000",
    lineWidth: 1,
    font: "12px sans-serif",
    textAlign: "left",
    textBaseline: "alphabetic",
    globalAlpha: 1,
    save() { drawOps++; },
    restore() { drawOps++; },
    setTransform() { drawOps++; },
    scale() { drawOps++; },
    translate() { drawOps++; },
    rotate() { drawOps++; },
    beginPath() { drawOps++; },
    closePath() { drawOps++; },
    moveTo() { drawOps++; },
    lineTo() { drawOps++; },
    arc() { drawOps++; },
    arcTo() { drawOps++; },
    ellipse() { drawOps++; },
    quadraticCurveTo() { drawOps++; },
    bezierCurveTo() { drawOps++; },
    rect() { drawOps++; },
    clip() { drawOps++; },
    fill() { drawOps++; },
    stroke() { drawOps++; },
    fillRect() { drawOps++; },
    strokeRect() { drawOps++; },
    clearRect() { drawOps++; },
    fillText() { drawOps++; },
    strokeText() { drawOps++; },
    drawImage() { drawOps++; },
    measureText(txt) { return { width: String(txt || "").length * 10 }; },
    createLinearGradient() { return { addColorStop() {} }; },
    createRadialGradient() { return { addColorStop() {} }; },
    get __drawOps() { return drawOps; }
  };
  const canvasNode = {
    width,
    height,
    getContext(type) {
      if (type !== "2d") throw new Error("Unsupported context: " + type);
      return ctx;
    },
    createImage() {
      const im = {
        width: 96,
        height: 96,
        naturalWidth: 96,
        naturalHeight: 96,
        complete: false,
        onload: null,
        onerror: null,
        set src(v) {
          this._src = v;
          const cleanRel = String(v || "").replace(/^\/+/, "");
          const diskPath = path.join(mpRoot, cleanRel);
          if (cleanRel && !fs.existsSync(diskPath)) {
            throw new Error("Missing Canvas image asset in miniprogram: " + v);
          }
          this.complete = true;
          if (typeof this.onload === "function") this.onload();
        },
        get src() { return this._src; }
      };
      return im;
    }
  };
  return { canvasNode, ctx };
}

let lastAppDef = null;
let lastPageDef = null;
const navHistory = [];
const canvasRegistry = new Map();

const wxMock = {
  getStorageSync(k) {
    return wxStorage.has(k) ? wxStorage.get(k) : "";
  },
  setStorageSync(k, v) {
    wxStorage.set(k, v);
  },
  removeStorageSync(k) {
    wxStorage.delete(k);
  },
  getWindowInfo() {
    return {
      windowWidth: 390,
      windowHeight: 844,
      pixelRatio: 2,
      safeArea: { top: 47, bottom: 810, left: 0, right: 390, width: 390, height: 763 }
    };
  },
  getSystemInfoSync() {
    return this.getWindowInfo();
  },
  createWebAudioContext() {
    return {
      currentTime: 0,
      destination: {},
      createOscillator() {
        return {
          type: "sine",
          frequency: { setValueAtTime() {}, exponentialRampToValueAtTime() {} },
          connect() {},
          start() {},
          stop() {}
        };
      },
      createGain() {
        return {
          gain: { setValueAtTime() {}, exponentialRampToValueAtTime() {} },
          connect() {}
        };
      }
    };
  },
  createSelectorQuery() {
    return {
      in() { return this; },
      select(sel) {
        this._sel = sel;
        return this;
      },
      fields(_f) { return this; },
      exec(cb) {
        const mock = createMockCanvas2D(366, 390);
        canvasRegistry.set(this._sel || "#gameCanvas", mock);
        cb([{ node: mock.canvasNode, width: 366, height: 390, left: 12, top: 84 }]);
      }
    };
  },
  navigateTo(opts) { navHistory.push(opts.url); },
  switchTab(opts) { navHistory.push(opts.url); }
};

// Pure Zero-DOM VM Loader (window, document, HTMLElement, localStorage strictly undefined!)
const moduleCache = new Map();

function loadCjsInSandbox(absFile) {
  const real = path.resolve(absFile);
  if (moduleCache.has(real)) return moduleCache.get(real).exports;
  if (!fs.existsSync(real)) {
    throw new Error("Required file does not exist: " + real);
  }
  const code = fs.readFileSync(real, "utf8");
  const mod = { exports: {} };
  moduleCache.set(real, mod);

  function localRequire(reqPath) {
    if (!reqPath.startsWith(".")) {
      throw new Error("External non-relative require forbidden in WeChat MP: " + reqPath);
    }
    let cand = path.resolve(path.dirname(real), reqPath);
    if (!fs.existsSync(cand) && fs.existsSync(cand + ".js")) cand += ".js";
    if (!fs.existsSync(cand) && fs.existsSync(cand + ".json")) {
      return JSON.parse(fs.readFileSync(cand + ".json", "utf8"));
    }
    return loadCjsInSandbox(cand);
  }

  const sandbox = vm.createContext({
    module: mod,
    exports: mod.exports,
    require: localRequire,
    wx: wxMock,
    App(def) { lastAppDef = def; },
    Page(def) { lastPageDef = def; },
    Component(def) { return def; },
    console,
    Math,
    Date,
    JSON,
    Object,
    Array,
    String,
    Number,
    Boolean,
    Set,
    Map,
    WeakSet,
    WeakMap,
    Int8Array,
    Uint8Array,
    Int32Array,
    Uint32Array,
    Float64Array,
    RegExp,
    Error,
    TypeError,
    RangeError,
    Promise,
    setTimeout: (fn) => { return 1; },
    clearTimeout: () => {},
    setInterval: () => 1,
    clearInterval: () => {},
    window: undefined,
    document: undefined,
    HTMLElement: undefined,
    localStorage: undefined,
    navigator: undefined
  });

  const script = new vm.Script(code, { filename: path.relative(mpRoot, real) });
  script.runInContext(sandbox);
  return mod.exports;
}

function instantiatePage(relPageRoute) {
  lastPageDef = null;
  moduleCache.delete(path.resolve(mpRoot, relPageRoute + ".js"));
  canvasRegistry.clear();
  loadCjsInSandbox(path.join(mpRoot, relPageRoute + ".js"));
  if (!lastPageDef) throw new Error("Page() not registered in " + relPageRoute);
  const inst = Object.assign({}, lastPageDef);
  inst.data = JSON.parse(JSON.stringify(lastPageDef.data || {}));
  inst.setData = function(patch) {
    Object.assign(this.data, patch || {});
  };
  if (typeof inst.onLoad === "function") inst.onLoad({});
  if (typeof inst.onShow === "function") inst.onShow();
  if (typeof inst.onReady === "function") inst.onReady();
  return inst;
}

// 1. Boot App()
loadCjsInSandbox(path.join(mpRoot, "app.js"));
if (!lastAppDef) throw new Error("App() did not register");
const appInst = Object.assign({}, lastAppDef);
appInst.onLaunch();
appInst.onShow();

const pageReports = {};

// 2. Main Package Pages
const homePage = instantiatePage("pages/home/index");
// PAW-202 default OFF assertion before any user action!
if (homePage.data.careStats.anyEnabled !== false || homePage.data.careStats.activeBubble !== null) {
  throw new Error("PAW-202 care reminders must default to ALL OFF on first boot in WeChat MP");
}
homePage.onPetTap();
homePage.onSwitchChar({ currentTarget: { dataset: { id: "fox" } } });
homePage.onFeedRice();
homePage.onEquipHat({ currentTarget: { dataset: { id: "hat_bow" } } });
// PAW-201 Focus Timer verification: 15m preset -> pause -> resume -> early stop (0 coin/love deduction) -> 25m completion + 100x idempotency
const coinsBeforeEarly = JSON.parse(wxMock.getStorageSync("paw_save_v16")).coins;
homePage.onStartFocusPreset({ currentTarget: { dataset: { min: 15 } } });
homePage.onPauseResumeFocus();
homePage.onPauseResumeFocus();
homePage.onStopFocusEarly();
const coinsAfterEarly = JSON.parse(wxMock.getStorageSync("paw_save_v16")).coins;
if (coinsAfterEarly !== coinsBeforeEarly) {
  throw new Error("Focus early stop deducted coins in WeChat MP: " + coinsBeforeEarly + " -> " + coinsAfterEarly);
}
const saveStoreRef = loadCjsInSandbox(path.join(mpRoot, "shared/save_store.js"));
// PAW-202 Focus-period auto-defer & post-focus merge + 100x check-in idempotency in WeChat MP
const tBase = Date.now();
saveStoreRef.setCarePreference("water", { enabled: true, intervalMin: 30, _testDueInMs: 100 }, tBase);
saveStoreRef.setCarePreference("eyes", { enabled: true, intervalMin: 30, _testDueInMs: 100 }, tBase);
const focusSid = homePage.startFocusByMinutes(25);
saveStoreRef.reconcileCareReminders(tBase + 250);
if (saveStoreRef.getCareStats().activeBubble !== null || saveStoreRef.getCareStats().deferredTypes.length !== 2) {
  throw new Error("PAW-202 WeChat MP failed to defer due care reminders during active focus");
}
const firstFocusSettle = homePage.completeActiveFocusSession();
const coinsAfterFirstFocus = JSON.parse(wxMock.getStorageSync("paw_save_v16")).coins;
for (let k = 0; k < 100; k++) {
  saveStoreRef.settleFocusSession(focusSid, 25, Date.now());
}
const coinsAfter100DupFocus = JSON.parse(wxMock.getStorageSync("paw_save_v16")).coins;
if (coinsAfter100DupFocus !== coinsAfterFirstFocus || !firstFocusSettle.completed) {
  throw new Error("Focus 100x idempotency failed in WeChat MP");
}
const mergedCareBub = saveStoreRef.getCareStats().activeBubble;
if (!mergedCareBub || !mergedCareBub.merged || mergedCareBub.types.length !== 2) {
  throw new Error("PAW-202 WeChat MP failed to emit merged post-focus care bubble");
}
const careFirstDone = saveStoreRef.completeCareReminder(mergedCareBub.eventId, Date.now());
const coinsAfterFirstCare = JSON.parse(wxMock.getStorageSync("paw_save_v16")).coins;
for (let k = 0; k < 100; k++) {
  saveStoreRef.completeCareReminder(mergedCareBub.eventId, Date.now());
}
const coinsAfter100DupCare = JSON.parse(wxMock.getStorageSync("paw_save_v16")).coins;
if (!careFirstDone.completed || coinsAfter100DupCare !== coinsAfterFirstCare) {
  throw new Error("PAW-202 WeChat MP 100x care check-in idempotency failed");
}
// PAW-205 Minimal 3-Focus Daily Todos (<=3 limit, 1-click toggle, 100x idempotency, Focus linkage)
const td1 = saveStoreRef.addDailyTodo("推进核心工作25分钟", Date.now());
const td2 = saveStoreRef.addDailyTodo("整理今日重点笔记", Date.now());
const td3 = saveStoreRef.addDailyTodo("喝水舒展歇息片刻", Date.now());
const td4 = saveStoreRef.addDailyTodo("超出上限第4条", Date.now());
if (!td1.added || !td2.added || !td3.added || td4.added !== false || td4.reason !== "max_3_limit") {
  throw new Error("PAW-205 WeChat MP <=3 todo cap failed");
}
const coinsBeforeTd1 = JSON.parse(wxMock.getStorageSync("paw_save_v16")).coins;
const firstToggleTd1 = saveStoreRef.toggleDailyTodo(td1.item.id, Date.now());
const coinsAfterTd1 = JSON.parse(wxMock.getStorageSync("paw_save_v16")).coins;
for (let k = 0; k < 100; k++) {
  saveStoreRef.toggleDailyTodo(td1.item.id, Date.now());
}
const coinsAfter100Td1 = JSON.parse(wxMock.getStorageSync("paw_save_v16")).coins;
if (!firstToggleTd1.done || coinsAfterTd1 <= coinsBeforeTd1 || coinsAfter100Td1 !== coinsAfterTd1) {
  throw new Error("PAW-205 WeChat MP 100x todo toggle idempotency failed");
}
const linkedSid = homePage.onFocusTodo({ currentTarget: { dataset: { id: td2.item.id } } });
homePage.completeActiveFocusSession();
saveStoreRef.toggleDailyTodo(td2.item.id, Date.now());
const tdStatsAfterFocus = saveStoreRef.getDailyTodoStats(Date.now());
const td2Item = tdStatsAfterFocus.items.find((x) => x.id === td2.item.id);
if (!linkedSid || !td2Item || td2Item.focusMinutes < 25 || tdStatsAfterFocus.todosDone !== 2) {
  throw new Error("PAW-205 WeChat MP todo-focus linkage failed: " + JSON.stringify(tdStatsAfterFocus));
}
homePage.onToggleAmbient();
homePage.syncFromSave();
pageReports["pages/home/index"] = {
  ok: true,
  charId: homePage.data.save.charId,
  hat: homePage.data.save.equippedHat,
  focusMinutesToday: homePage.data.focusStats.todayMinutes,
  careCountsToday: homePage.data.careStats.todayCounts
};

// v1.6.0 Honest-scope gate: every catalog game must point at a declared native page with all 4 files present.
const catalogMod = loadCjsInSandbox(path.join(mpRoot, "shared/catalog.js"));
const catalogGames = Array.isArray(catalogMod.GAMES) ? catalogMod.GAMES : [];
if (catalogGames.length !== EXPECTED_NATIVE_GAME_COUNT) {
  throw new Error("Expected " + EXPECTED_NATIVE_GAME_COUNT + " native catalog games, got " + catalogGames.length);
}
if (Number(catalogMod.NATIVE_GAME_COUNT) !== catalogGames.length) {
  throw new Error("catalog.NATIVE_GAME_COUNT mismatch: " + catalogMod.NATIVE_GAME_COUNT + " vs " + catalogGames.length);
}
const catalogRoutes = [];
for (const g of catalogGames) {
  const route = String(g.wxRoute || "").replace(/^\/+/, "");
  if (!g.gameId || !route) throw new Error("Catalog game missing gameId/wxRoute: " + JSON.stringify(g));
  if (!declaredPages.has(route)) {
    throw new Error("Catalog wxRoute is not declared in app.json: " + g.gameId + " -> " + g.wxRoute);
  }
  for (const ext of [".js", ".json", ".wxml", ".wxss"]) {
    if (!fs.existsSync(path.join(mpRoot, route + ext))) {
      throw new Error("Catalog game page file missing: " + route + ext);
    }
  }
  catalogRoutes.push(route);
}
if (new Set(catalogRoutes).size !== catalogRoutes.length) {
  throw new Error("Duplicate wxRoute among catalog games: " + JSON.stringify(catalogRoutes));
}
const catalogRegistryTotal = Number(catalogMod.REGISTRY_TOTAL_GAMES);
const catalogH5OnlyCount = Number(catalogMod.H5_ONLY_GAME_COUNT);
if (catalogRegistryTotal < catalogGames.length) {
  throw new Error("catalog.REGISTRY_TOTAL_GAMES invalid: " + catalogRegistryTotal);
}
if (catalogH5OnlyCount !== catalogRegistryTotal - catalogGames.length) {
  throw new Error("catalog.H5_ONLY_GAME_COUNT mismatch: " + catalogH5OnlyCount + " vs " + (catalogRegistryTotal - catalogGames.length));
}
const gamesWxml = fs.readFileSync(path.join(mpRoot, "pages/games/index.wxml"), "utf8");
const h5HintPresent = gamesWxml.includes("请打开手机 H5 / 电脑版畅玩");
if (!h5HintPresent) {
  throw new Error("pages/games/index.wxml missing static H5/desktop hint (请打开手机 H5 / 电脑版畅玩; count must be dynamic)");
}
const hintDynamicBindings = gamesWxml.includes("{{h5OnlyCount}}") && gamesWxml.includes("{{registryTotal}}");
if (!hintDynamicBindings) {
  throw new Error("pages/games/index.wxml hint must bind {{h5OnlyCount}} and {{registryTotal}} dynamically");
}

const gamesPage = instantiatePage("pages/games/index");
if (gamesPage.data.games.length !== EXPECTED_NATIVE_GAME_COUNT) {
  throw new Error("Expected " + EXPECTED_NATIVE_GAME_COUNT + " games in pages/games/index, got " + gamesPage.data.games.length);
}
const listedRoutes = (gamesPage.data.games || []).map((g) => String(g.wxRoute || "").replace(/^\/+/, ""));
if (listedRoutes.length !== EXPECTED_NATIVE_GAME_COUNT || listedRoutes.some((r) => !catalogRoutes.includes(r))) {
  throw new Error("pages/games/index listed routes differ from catalog: " + JSON.stringify(listedRoutes));
}
if (
  Number(gamesPage.data.nativeCount) !== EXPECTED_NATIVE_GAME_COUNT ||
  Number(gamesPage.data.registryTotal) !== catalogRegistryTotal ||
  Number(gamesPage.data.h5OnlyCount) !== catalogH5OnlyCount ||
  !gamesPage.data.h5OnlyExample
) {
  throw new Error(
    "pages/games/index scope counts mismatch: " +
    JSON.stringify({
      nativeCount: gamesPage.data.nativeCount,
      registryTotal: gamesPage.data.registryTotal,
      h5OnlyCount: gamesPage.data.h5OnlyCount,
      h5OnlyExample: gamesPage.data.h5OnlyExample
    })
  );
}
pageReports["pages/games/index"] = {
  ok: true,
  gamesListed: gamesPage.data.games.length,
  nativeCount: gamesPage.data.nativeCount,
  registryTotal: gamesPage.data.registryTotal,
  h5OnlyCount: gamesPage.data.h5OnlyCount,
  h5OnlyExample: gamesPage.data.h5OnlyExample
};

// 3. Subpackage: Nest & Garden
const nestPage = instantiatePage("subpackages/nest_garden/pages/nest/index");
const nestCv = canvasRegistry.get("#nestCanvas");
for (const r of (nestPage.hitRegions || [])) {
  nestPage.onCanvasTouch({ touches: [{ x: r.x + r.w * 0.5, y: r.y + r.h * 0.5 }] });
}
pageReports["subpackages/nest_garden/pages/nest/index"] = {
  ok: Boolean(nestCv && nestCv.ctx.__drawOps > 20),
  drawOps: nestCv ? nestCv.ctx.__drawOps : 0
};

const gardenPage = instantiatePage("subpackages/nest_garden/pages/garden/index");
const gardenCv = canvasRegistry.get("#gardenCanvas");
for (let step = 0; step < 4; step++) {
  const plot0 = (gardenPage.hitRegions || []).find((r) => r.id === "PLOT_0");
  if (plot0) gardenPage.onCanvasTouch({ touches: [{ x: plot0.x + 10, y: plot0.y + 10 }] });
}
const pondHit = (gardenPage.hitRegions || []).find((r) => r.id === "POND_FISH");
if (pondHit) gardenPage.onCanvasTouch({ touches: [{ x: pondHit.x + 20, y: pondHit.y + 20 }] });
// PAW-204 Offline Garden Helper verification: assign -> clock rollback (-3600s) -> 5-tier yield & 24h cap (72h===24h) -> +8h offline report -> 100x claim idempotency
gardenPage.onAssignGh({ currentTarget: { dataset: { id: "whale" } } });
const ghAnchor = saveStoreRef.getGardenHelperStats().lastHarvestTs;
const rollbackYield = saveStoreRef.computeOfflineGardenYield("whale", ghAnchor, ghAnchor - 3600000);
const rollbackReport = saveStoreRef.evaluateGardenHelper(ghAnchor - 3600000);
if (!rollbackYield.clockRollbackProtected || rollbackYield.totalFlowers !== 0 || rollbackYield.coinsGain !== 0 || rollbackReport !== null) {
  throw new Error("PAW-204 WeChat MP clock rollback guard failed");
}
const y24 = saveStoreRef.computeOfflineGardenYield("whale", ghAnchor, ghAnchor + 24 * 3600000);
const y72 = saveStoreRef.computeOfflineGardenYield("whale", ghAnchor, ghAnchor + 72 * 3600000);
if (!y72.cappedAt24h || y24.totalFlowers !== 24 || y72.totalFlowers !== y24.totalFlowers || y72.coinsGain !== y24.coinsGain) {
  throw new Error("PAW-204 WeChat MP 24h cap failed: " + JSON.stringify({ y24, y72 }));
}
const rep8h = saveStoreRef.evaluateGardenHelper(ghAnchor + 8 * 3600000);
if (!rep8h || rep8h.totalFlowers !== 14 || Object.values(rep8h.flowers).some((v) => v < 1)) {
  throw new Error("PAW-204 WeChat MP 8h offline evaluation failed: " + JSON.stringify(rep8h));
}
gardenPage.syncGh();
const coinsBeforeGhClaim = JSON.parse(wxMock.getStorageSync("paw_save_v16")).coins;
const ghWinId = rep8h.harvestWindowId;
gardenPage.onClaimGh();
const coinsAfterFirstGhClaim = JSON.parse(wxMock.getStorageSync("paw_save_v16")).coins;
for (let k = 0; k < 100; k++) {
  const dupRes = saveStoreRef.claimOfflineGardenHarvest(ghWinId, ghAnchor + 8 * 3600000 + 5000);
  if (dupRes.extraFlowers !== 0 || dupRes.extraCoins !== 0) {
    throw new Error("PAW-204 WeChat MP duplicate claim leaked rewards on iter " + k);
  }
}
const coinsAfter100GhClaim = JSON.parse(wxMock.getStorageSync("paw_save_v16")).coins;
if (coinsAfterFirstGhClaim <= coinsBeforeGhClaim || coinsAfter100GhClaim !== coinsAfterFirstGhClaim) {
  throw new Error("PAW-204 WeChat MP 100x harvest claim idempotency failed");
}
pageReports["subpackages/nest_garden/pages/garden/index"] = {
  ok: Boolean(gardenCv && gardenCv.ctx.__drawOps > 20),
  drawOps: gardenCv ? gardenCv.ctx.__drawOps : 0,
  offline8hFlowersHarvested: rep8h.totalFlowers,
  offline8hCoinsGain: rep8h.coinsGain,
  duplicate100ExtraCoins: coinsAfter100GhClaim - coinsAfterFirstGhClaim
};

// 4. Subpackage: 253-Question Trivia
const quizPage = instantiatePage("subpackages/trivia/pages/quiz/index");
if (quizPage.data.totalCount < 200) {
  throw new Error("Expected >=200 trivia questions in subpackages/trivia, got " + quizPage.data.totalCount);
}
quizPage.onAnswer({ currentTarget: { dataset: { idx: quizPage.data.question.ans } } });
quizPage.onNext();
pageReports["subpackages/trivia/pages/quiz/index"] = {
  ok: true,
  totalQuestions: quizPage.data.totalCount
};

// 5. All 11 Native Playable Minigame Pages (Board/Mahjong + Daily Puzzle + Cozy Island)
const routeToSticker = {
  "subpackages/board_mahjong/pages/hongshi/index": "sticker_northeast_hongshi",
  "subpackages/board_mahjong/pages/sichuan/index": "sticker_sichuan_mahjong",
  "subpackages/board_mahjong/pages/shanxi/index": "sticker_shanxi_koudian",
  "subpackages/board_mahjong/pages/daily_puzzle/index": "sticker_daily_puzzle",
  "subpackages/board_mahjong/pages/reversi/index": "sticker_paw_forest_reversi",
  "subpackages/board_mahjong/pages/solitaire/index": "sticker_garden_solitaire",
  "subpackages/board_mahjong/pages/color_cards/index": "sticker_tea_party_color_cards",
  "subpackages/cozy_island/pages/shell_post/index": "sticker_moon_shell_post",
  "subpackages/cozy_island/pages/cloud_hop/index": "sticker_starlight_cloud_hop",
  "subpackages/cozy_island/pages/garden_tea/index": "sticker_garden_afternoon_tea",
  "subpackages/cozy_island/pages/pastry_link/index": "sticker_pastry_link"
};
const nineGameRoutes = Object.keys(routeToSticker);
const catalogRouteSet = new Set(catalogRoutes);
if (nineGameRoutes.length !== EXPECTED_NATIVE_GAME_COUNT) {
  throw new Error("Expected " + EXPECTED_NATIVE_GAME_COUNT + " playable game routes, got " + nineGameRoutes.length);
}
for (const r of nineGameRoutes) {
  if (!catalogRouteSet.has(r)) throw new Error("Playable game route not present in catalog: " + r);
}
for (const r of catalogRoutes) {
  if (!routeToSticker[r]) throw new Error("Catalog game route not covered by playable E2E loop: " + r);
}

for (const route of nineGameRoutes) {
  const gp = instantiatePage(route);
  if (typeof gp.startRound === "function") {
    if (route.includes("/sichuan/")) gp.startRound("xuezhan", 20261223);
    else if (route.includes("/daily_puzzle/")) gp.startRound(0);
    else gp.startRound(20261223);
  }
  const gCv = canvasRegistry.get("#gameCanvas");
  const initialRegions = (gp.hitRegions || []).slice();
  if (!gCv || gCv.ctx.__drawOps < 15 || initialRegions.length === 0) {
    throw new Error("Canvas 2D failed to render hitRegions on " + route);
  }
  // Verify safe-area & viewport bounds on all hitRegions (0 out-of-canvas overflow!)
  const outOfBounds = initialRegions.filter((r) => r.x < -2 || r.y < -2 || (r.x + r.w) > 370 || (r.y + r.h) > 394);
  if (outOfBounds.length > 0) {
    throw new Error("HitRegion overflow on " + route + ": " + JSON.stringify(outOfBounds[0]));
  }
  // Simulate real finger touch on first rendered region
  const firstR = initialRegions[0];
  gp.onCanvasTouch({ touches: [{ x: firstR.x + firstR.w * 0.5, y: firstR.y + firstR.h * 0.5 }] });

  // Play game all the way to settlement (and replay up to 25 deterministic rounds until competitive 4-player game awards win sticker!)
  let totalSteps = 0;
  let roundsPlayed = 0;
  const expectedSticker = routeToSticker[route];
  for (let roundTry = 0; roundTry < 25; roundTry++) {
    roundsPlayed += 1;
    let steps = 0;
    while (!gp.data.settlementText && steps < 280) {
      steps += 1;
      totalSteps += 1;
      gp.onSmartHint();
    }
    if (!gp.data.settlementText) {
      throw new Error("Game did not reach natural settlement within 280 steps: " + route);
    }
    const curSave = JSON.parse(wxMock.getStorageSync("paw_save_v16"));
    if ((curSave.unlockedStickers || []).includes(expectedSticker)) break;
    gp.onNewRound();
  }
  pageReports[route] = {
    ok: true,
    drawOps: gCv.ctx.__drawOps,
    hitRegionsCount: initialRegions.length,
    roundsPlayed,
    stepsToSettle: totalSteps,
    settlementTitle: gp.data.settlementTitle
  };
}

// 6. Codex Page: Verify ALL Stickers Unlocked, Focus Daily Record & PAW-205 5-Module Daily Summary Card + 100x Stamp Idempotency!
const coinsBeforeDailyCard = JSON.parse(wxMock.getStorageSync("paw_save_v16")).coins;
const cardRes1 = saveStoreRef.generateDailySummaryCard(Date.now());
const coinsAfterDailyCard1 = JSON.parse(wxMock.getStorageSync("paw_save_v16")).coins;
for (let k = 0; k < 100; k++) {
  const dupCard = saveStoreRef.generateDailySummaryCard(Date.now());
  if (dupCard.coinsGain !== 0) {
    throw new Error("PAW-205 WeChat MP daily card leaked coins on iter " + k);
  }
}
const coinsAfterDailyCard100 = JSON.parse(wxMock.getStorageSync("paw_save_v16")).coins;
if (coinsAfterDailyCard1 <= coinsBeforeDailyCard || coinsAfterDailyCard100 !== coinsAfterDailyCard1) {
  throw new Error("PAW-205 WeChat MP 100x daily card idempotency failed");
}
// PAW-206 6 Hidden Watercolor Visitors deterministic recipe trigger + 100x unlock reward idempotency
const visRecipes = [
  { id: "rainbell_frog", ov: { rain: 42, waves: 0, fire: 0, timeMood: "dusk", flowerId: "hydrangea" } },
  { id: "hearth_hedgehog", ov: { rain: 0, waves: 0, fire: 45, timeMood: "night", focusActive: true } },
  { id: "foam_otter", ov: { rain: 0, waves: 46, fire: 0, timeMood: "afternoon", flowerId: "lily" } },
  { id: "starlight_owl", ov: { rain: 36, waves: 0, fire: 36, timeMood: "night", flowerId: "starrose" } },
  { id: "dew_bunny", ov: { rain: 34, waves: 24, fire: 0, timeMood: "morning", flowerId: "daisy" } },
  { id: "shiba_finch", ov: { rain: 0, waves: 34, fire: 34, timeMood: "afternoon", flowerId: "tulip" } }
];
for (const vr of visRecipes) {
  const cBeforeVis = JSON.parse(wxMock.getStorageSync("paw_save_v16")).coins;
  const r1 = saveStoreRef.evaluateHiddenVisitors(vr.ov, Date.now());
  const cAfterVis1 = JSON.parse(wxMock.getStorageSync("paw_save_v16")).coins;
  if (!r1.matched || r1.visitorId !== vr.id || cAfterVis1 <= cBeforeVis) {
    throw new Error("PAW-206 WeChat MP recipe failed for " + vr.id + ": " + JSON.stringify(r1));
  }
  for (let k = 0; k < 100; k++) {
    const rDup = saveStoreRef.evaluateHiddenVisitors(vr.ov, Date.now());
    if (rDup.coinsGain !== 0) throw new Error("PAW-206 WeChat MP visitor leaked coins on iter " + k);
  }
  const cAfterVis100 = JSON.parse(wxMock.getStorageSync("paw_save_v16")).coins;
  if (cAfterVis100 !== cAfterVis1) throw new Error("PAW-206 WeChat MP 100x visitor idempotency failed");
}
// PAW-206 R1: Verify 5-tap zero repeat contextual greetings & 30-minute passive cooldown in WeChat MP
const wxWin5 = [];
for (let k = 0; k < 5; k++) {
  const tr = saveStoreRef.tapHiddenVisitorContextual("starlight_owl", Date.now() + k * 10);
  if (!tr || !tr.line || wxWin5.includes(tr.line)) {
    throw new Error("PAW-206 R1 WeChat MP contextual 5-tap repeat or empty: " + JSON.stringify(tr));
  }
  wxWin5.push(tr.line);
}
const wxNow = Date.now() + 5000;
const wxPass1 = saveStoreRef.evaluateHiddenVisitors(visRecipes[0].ov, wxNow, { passive: true });
const wxPass2 = saveStoreRef.evaluateHiddenVisitors(visRecipes[0].ov, wxNow + 10 * 60 * 1000, { passive: true });
const wxPass3 = saveStoreRef.evaluateHiddenVisitors(visRecipes[0].ov, wxNow + 31 * 60 * 1000, { passive: true });
if (wxPass1.passiveCooldownBlocked || !wxPass2.passiveCooldownBlocked || wxPass3.passiveCooldownBlocked) {
  throw new Error("PAW-206 R1 WeChat MP 30m passive cooldown failed");
}
// PAW-215 WeChat MP Quiet Desk Workstation: 3 dock modes, 3 intensity tiers, <=8 no-park zones, 12 silent micro-actions & reset!
saveStoreRef.setQuietDeskPref({ dockMode: "left_thumb", intensityTier: "gentle_micro", noParkZones: Array.from({ length: 10 }, (_, i) => ({ id: "z" + i })) });
const qdAfter10 = saveStoreRef.getQuietDeskStats();
if (qdAfter10.dockMode !== "left_thumb" || qdAfter10.noParkZones.length !== 8 || qdAfter10.microActionsTotal !== 12) {
  throw new Error("PAW-215 WeChat MP quietDesk <=8 zones / 12 micro-actions check failed: " + JSON.stringify(qdAfter10));
}
const seenWxMicro = new Set();
for (let i = 0; i < 12; i++) {
  const m = saveStoreRef.triggerQuietMicroAction();
  if (m && m.id) seenWxMicro.add(m.id);
}
if (seenWxMicro.size !== 12) throw new Error("PAW-215 WeChat MP expected 12 distinct micro-actions, got " + seenWxMicro.size);
saveStoreRef.setQuietDeskPref({ intensityTier: "silent_still" });
if (saveStoreRef.triggerQuietMicroAction() !== null || !saveStoreRef.getQuietDeskStats().silentZeroDisturbance) {
  throw new Error("PAW-215 WeChat MP silent_still 0-disturbance failed");
}
saveStoreRef.resetQuietDeskDefaults();
// PAW-213 WeChat MP 180-Day Memory Book: 8 categories, 0 todo-text leak, 14d cooldown, max 1/day, star/forget/clear!
const wxMemBaseTs = Date.now();
const wxExistingTodo = (saveStoreRef.getDailyTodoStats(wxMemBaseTs).items[0] || {}).text || "SECRET_TODO_ALPHA_88";
if (!saveStoreRef.getDailyTodoStats(wxMemBaseTs).items.length) saveStoreRef.addDailyTodo(wxExistingTodo, wxMemBaseTs);
const wxM1 = saveStoreRef.recordSharedMemory("focus_milestone", "安静专注 25 分钟 " + wxExistingTodo, wxMemBaseTs - 2 * 86400000, { starred: true });
const wxM2 = saveStoreRef.recordSharedMemory("garden_harvest", "在花园收下 6 朵绣球", wxMemBaseTs - 200 * 86400000, { starred: false });
if (!wxM1 || wxM1.detail.includes(wxExistingTodo)) throw new Error("PAW-213 WeChat MP leaked todo text");
if (saveStoreRef.getMemoryBookStats(wxMemBaseTs).totalEntries !== 1) throw new Error("PAW-213 WeChat MP 180d pruning / starred retention failed");
// If focus timer is running from earlier home page test, verify focus_active blocks whisper (0 display during focus!), then test idle state!
const wxStPre = saveStoreRef.loadState();
if (wxStPre.focusTimer && wxStPre.focusTimer.status !== "idle") {
  const wxFocusBlocked = saveStoreRef.triggerProactiveMemoryWhisper(wxMemBaseTs);
  if (wxFocusBlocked.shown || wxFocusBlocked.reason !== "focus_active") {
    throw new Error("PAW-213 WeChat MP failed to block whisper during focus");
  }
  wxStPre.focusTimer.status = "idle";
  saveStoreRef.saveState(wxStPre);
}
const wxW1 = saveStoreRef.triggerProactiveMemoryWhisper(wxMemBaseTs);
const wxW2SameDay = saveStoreRef.triggerProactiveMemoryWhisper(wxMemBaseTs + 1000);
const wxW3Within14d = saveStoreRef.triggerProactiveMemoryWhisper(wxMemBaseTs + 5 * 86400000);
if (!wxW1.shown || wxW2SameDay.shown || wxW3Within14d.shown) {
  throw new Error("PAW-213 WeChat MP 1/day or 14d cooldown failed: " + JSON.stringify({ wxW1, wxW2SameDay, wxW3Within14d }));
}
saveStoreRef.forgetMemoryEntry(wxM1.id);
if (saveStoreRef.getMemoryBookStats(wxMemBaseTs).totalEntries !== 0) throw new Error("PAW-213 WeChat MP forgetMemoryEntry failed");
// PAW-214 WeChat MP Seasonal Patchwork: 96 swatches, 12 templates, 4 co-actions, daily cap 3, 30d idempotent dedup, place/rotate/move/undo/save&hang!
const pwInit = saveStoreRef.getPatchworkStats();
if (pwInit.swatchesTotal !== 96 || pwInit.templatesTotal !== 12 || pwInit.coActionsTotal !== 4) {
  throw new Error("PAW-214 WeChat MP catalog mismatch: " + JSON.stringify(pwInit));
}
const pwG1 = saveStoreRef.grantPatchworkSwatch("focus_timer", "专注25m", "2026-12-25", "pw_nonce_1");
const pwGDup = saveStoreRef.grantPatchworkSwatch("focus_timer", "专注25m", "2026-12-25", "pw_nonce_1");
saveStoreRef.grantPatchworkSwatch("focus_timer", "专注25m", "2026-12-25", "pw_nonce_2");
saveStoreRef.grantPatchworkSwatch("focus_timer", "专注25m", "2026-12-25", "pw_nonce_3");
const pwGCap = saveStoreRef.grantPatchworkSwatch("focus_timer", "专注25m", "2026-12-25", "pw_nonce_4");
if (!pwG1.granted || !pwGDup.deduplicated || pwGCap.granted || pwGCap.reason !== "daily_cap") {
  throw new Error("PAW-214 WeChat MP dedup / daily cap failed: " + JSON.stringify({ pwG1, pwGDup, pwGCap }));
}
saveStoreRef.placePatchworkCell(0, 0, pwG1.swatchId, 0);
const pwRot = saveStoreRef.rotatePatchworkCell(0, 0, 90);
if (!pwRot || pwRot.rotationDeg !== 90) throw new Error("PAW-214 WeChat MP rotate failed");
saveStoreRef.movePatchworkCell(0, 0, 1, 2);
saveStoreRef.undoPatchworkEdit();
const pwSaved = saveStoreRef.saveAndHangPatchwork("冬雪暖炉共创毯", "quilt_tpl_10", "fox_star_patch");
if (!pwSaved || saveStoreRef.getPatchworkStats().nestHungWorkId !== pwSaved.id) {
  throw new Error("PAW-214 WeChat MP saveAndHangPatchwork failed");
}
const codexPage = instantiatePage("pages/codex/index");
codexPage.onTab({ currentTarget: { dataset: { tab: "visitors" } } });
if (codexPage.data.visCount !== 6) {
  throw new Error("PAW-206 WeChat MP expected 6/6 visitors unlocked, got " + codexPage.data.visCount);
}
const liveCard = codexPage.data.todoStats && codexPage.data.todoStats.liveCard;
if (!liveCard || liveCard.focusMinutes < 50 || liveCard.todosDone !== 2 || liveCard.careTotal < 2 || liveCard.gardenFlowers < 14 || liveCard.gamesPlayed < 11) {
  throw new Error("PAW-205 WeChat MP 5-module daily summary card aggregation incomplete: " + JSON.stringify(liveCard));
}
pageReports["pages/codex/index"] = {
  ok: codexPage.data.stCount >= 15 && codexPage.data.stCount === codexPage.data.stTotal && codexPage.data.focusStats.todayMinutes >= 25,
  stickersUnlocked: codexPage.data.stCount,
  stickersTotal: codexPage.data.stTotal,
  focusMinutesToday: codexPage.data.focusStats.todayMinutes,
  flowersUnlocked: codexPage.data.flCount,
  fishUnlocked: codexPage.data.fiCount,
  dailySummaryCard5Modules: {
    todosDone: liveCard.todosDone,
    todosTotal: liveCard.todosTotal,
    focusMinutes: liveCard.focusMinutes,
    careTotal: liveCard.careTotal,
    gardenFlowers: liveCard.gardenFlowers,
    gamesPlayed: liveCard.gamesPlayed,
    stampTitle: liveCard.stampTitle,
    duplicate100ExtraCoins: coinsAfterDailyCard100 - coinsAfterDailyCard1
  }
};
if (codexPage.data.stCount < 15 || codexPage.data.stCount !== codexPage.data.stTotal) {
  throw new Error("Expected all stickers unlocked after full suite E2E, got " + codexPage.data.stCount + "/" + codexPage.data.stTotal);
}

const finalSave = JSON.parse(wxMock.getStorageSync("paw_save_v16"));
console.log(JSON.stringify({
  ok: true,
  totalPagesExecuted: Object.keys(pageReports).length,
  expectedDeclaredPages: declaredPages.size,
  nineGamesSettledCount: nineGameRoutes.length,
  tenGamesSettledCount: nineGameRoutes.length,
  nativeGamesSettledCount: nineGameRoutes.length,
  catalogGamesListed: gamesPage.data.games.length,
  catalogGames: catalogGames.map((g) => ({ gameId: g.gameId, title: g.title, wxRoute: g.wxRoute })),
  catalogRoutes,
  catalogNativeCount: Number(catalogMod.NATIVE_GAME_COUNT),
  catalogRegistryTotal: catalogRegistryTotal,
  catalogH5OnlyCount: catalogH5OnlyCount,
  catalogH5OnlyIds: Array.isArray(catalogMod.H5_ONLY_GAME_IDS) ? catalogMod.H5_ONLY_GAME_IDS.slice() : [],
  catalogH5OnlyTitles: Array.isArray(catalogMod.H5_ONLY_GAME_TITLES) ? catalogMod.H5_ONLY_GAME_TITLES.slice() : [],
  h5HintPresent: h5HintPresent,
  hintDynamicBindings: hintDynamicBindings,
  finalCoins: finalSave.coins,
  finalFish: finalSave.fish,
  finalLoveLv: finalSave.loveLv,
  finalFocusMinutes: finalSave.focusLedger.totalMinutes,
  finalStickersUnlocked: finalSave.unlockedStickers.length,
  pageReports
}));
"""


def main() -> int:
    ap = argparse.ArgumentParser(description="Verify Native WeChat Mini Program Full-Suite Project")
    ap.add_argument("--output-json", default="", help="Optional path to write JSON verification report")
    args = ap.parse_args()

    failures: list[str] = []

    # 1. Required root configs & guide
    req_root_files = [
        "project.config.json",
        "app.json",
        "app.js",
        "app.wxss",
        "sitemap.json",
        "《微信开发者工具3步扫码真机玩说明.txt》",
    ]
    for rf in req_root_files:
        if not (MP_ROOT / rf).is_file():
            failures.append(f"Missing required root file: {rf}")

    app_json = json.loads((MP_ROOT / "app.json").read_text(encoding="utf-8")) if (MP_ROOT / "app.json").is_file() else {}
    sub_defs = app_json.get("subpackages") or []
    sub_roots = [MP_ROOT / sd["root"] for sd in sub_defs if sd.get("root")]

    # 2. Check all declared pages exist (.js, .json, .wxml, .wxss)
    declared_pages: list[str] = list(app_json.get("pages") or [])
    for sd in sub_defs:
        root_prefix = sd.get("root", "").strip("/")
        for sp in sd.get("pages") or []:
            declared_pages.append(f"{root_prefix}/{sp}")

    for pg in declared_pages:
        for ext in (".js", ".json", ".wxml", ".wxss"):
            if not (MP_ROOT / f"{pg}{ext}").is_file():
                failures.append(f"Missing page file: {pg}{ext}")

    # 3. Byte budget & static security scan (0 web-view, 0 /Users/, 0 remote http(s), 0 .svg, 0 .mp3)
    main_runtime_bytes = 0
    main_all_bytes = 0
    sub_bytes: dict[str, int] = {sr.name: 0 for sr in sub_roots}
    webview_hits: list[str] = []
    dev_path_hits: list[str] = []
    remote_url_hits: list[str] = []
    svg_files: list[str] = []
    svg_ref_hits: list[str] = []
    mp3_files: list[str] = []
    js_files: list[Path] = []

    for f in sorted(MP_ROOT.rglob("*")):
        if not f.is_file() or "__pycache__" in f.parts:
            continue
        rel = str(f.relative_to(MP_ROOT))
        sz = f.stat().st_size
        if f.suffix.lower() == ".mp3":
            mp3_files.append(rel)
        if f.suffix.lower() == ".svg":
            svg_files.append(rel)
        if f.suffix == ".js":
            js_files.append(f)

        matched_sub = None
        for sr in sub_roots:
            if sr in f.parents:
                matched_sub = sr.name
                break
        if matched_sub:
            sub_bytes[matched_sub] += sz
        else:
            main_all_bytes += sz
            if f.suffix != ".py" and not f.name.endswith(".txt"):
                main_runtime_bytes += sz

        if f.suffix in (".wxml", ".wxss", ".js", ".json"):
            txt = f.read_text(encoding="utf-8", errors="ignore")
            if re.search(r"<\s*web-view\b|\bweb-view\b", txt, re.I):
                webview_hits.append(rel)
            if "/Users/" in txt:
                dev_path_hits.append(rel)
            if re.search(r"https?://", txt, re.I):
                remote_url_hits.append(rel)
            if re.search(r"image/svg\+xml|\.svg\b", txt, re.I):
                svg_ref_hits.append(rel)

    total_bytes = main_runtime_bytes + sum(sub_bytes.values())

    if main_runtime_bytes > MAX_MAIN_BYTES or main_all_bytes > 1_850_000:
        failures.append(f"Main package exceeded budget: runtime={main_runtime_bytes}B, all={main_all_bytes}B (limit {MAX_MAIN_BYTES}B)")
    for sname, sbytes in sub_bytes.items():
        if sbytes > MAX_SUB_BYTES:
            failures.append(f"Subpackage {sname} exceeded 15MB budget: {sbytes}B")
    if total_bytes > MAX_TOTAL_BYTES:
        failures.append(f"Total package exceeded 25MB budget: {total_bytes}B")
    if webview_hits:
        failures.append(f"Forbidden web-view found: {webview_hits}")
    if dev_path_hits:
        failures.append(f"Dev path /Users/ leak found: {dev_path_hits}")
    if remote_url_hits:
        failures.append(f"Forbidden remote URL dependency found: {remote_url_hits}")
    if mp3_files:
        failures.append(f"Forbidden .mp3 files found: {mp3_files}")
    if svg_files:
        failures.append(f"Forbidden .svg files found (external/embedded SVG not allowed): {svg_files}")
    if svg_ref_hits:
        failures.append(f"Forbidden SVG references found: {svg_ref_hits}")

    # 4. Syntax check all .js files via node --check
    syntax_errors: list[str] = []
    for jf in js_files:
        proc = subprocess.run(["node", "--check", str(jf)], capture_output=True, text=True)
        if proc.returncode != 0:
            syntax_errors.append(f"{jf.relative_to(MP_ROOT)}: {proc.stderr.strip()}")
    if syntax_errors:
        failures.append(f"JS syntax errors: {syntax_errors}")

    # 5. Pure Zero-DOM Node vm Sandbox Full-Suite E2E Execution
    vm_report: dict = {}
    with tempfile.NamedTemporaryFile("w", suffix=".cjs", delete=False, encoding="utf-8") as tf:
        tf.write(NODE_VM_HARNESS)
        harness_path = Path(tf.name)
    try:
        vm_proc = subprocess.run(
            ["node", str(harness_path), str(MP_ROOT), str(EXPECTED_NATIVE_GAME_COUNT)],
            capture_output=True,
            text=True,
            timeout=30,
        )
        if vm_proc.returncode != 0:
            failures.append(f"Zero-DOM Node vm sandbox E2E failed: {vm_proc.stderr.strip() or vm_proc.stdout.strip()}")
        else:
            vm_report = json.loads(vm_proc.stdout.strip().splitlines()[-1])
            if (
                not vm_report.get("ok")
                or int(vm_report.get("nineGamesSettledCount", 0)) != EXPECTED_NATIVE_GAME_COUNT
                or int(vm_report.get("nativeGamesSettledCount", 0)) != EXPECTED_NATIVE_GAME_COUNT
                or int(vm_report.get("catalogGamesListed", 0)) != EXPECTED_NATIVE_GAME_COUNT
                or int(vm_report.get("finalStickersUnlocked", 0)) < 16
            ):
                failures.append(f"Incomplete WeChat MP sandbox run: {vm_report}")
            if int(vm_report.get("totalPagesExecuted", 0)) != len(declared_pages):
                failures.append(
                    f"Zero-DOM sandbox executed {vm_report.get('totalPagesExecuted')} pages, expected all {len(declared_pages)} declared pages"
                )
            if int(vm_report.get("expectedDeclaredPages", 0)) != len(declared_pages):
                failures.append(
                    f"Harness declaredPages mismatch: {vm_report.get('expectedDeclaredPages')} vs {len(declared_pages)}"
                )
    finally:
        harness_path.unlink(missing_ok=True)

    # 6. Honest-scope audit: catalog route/page integrity + registry coverage (11 native playable out of dynamic registry total)
    registry_path = MP_ROOT.parent / "minigames" / "registry.json"
    registry_ids: list[str] = []
    if registry_path.is_file():
        try:
            registry_ids = [str(g["gameId"]) for g in json.loads(registry_path.read_text(encoding="utf-8")).get("games", [])]
        except Exception as exc:
            failures.append(f"Failed to read registry.json for honest-scope audit: {exc}")
    else:
        failures.append(f"Missing registry.json for honest-scope audit: {registry_path}")

    catalog_games = [g for g in (vm_report.get("catalogGames") or []) if isinstance(g, dict)]
    catalog_ids = [str(g.get("gameId") or "") for g in catalog_games]
    catalog_routes = [str(g.get("wxRoute") or "").lstrip("/") for g in catalog_games]
    route_page_missing: list[str] = []
    route_undeclared: list[str] = []
    for g in catalog_games:
        route = str(g.get("wxRoute") or "").lstrip("/")
        if route not in declared_pages:
            route_undeclared.append(f"{g.get('gameId')} -> {route}")
        for ext in (".js", ".json", ".wxml", ".wxss"):
            if not (MP_ROOT / f"{route}{ext}").is_file():
                route_page_missing.append(f"{route}{ext}")
    if len(catalog_games) != EXPECTED_NATIVE_GAME_COUNT:
        failures.append(f"Expected {EXPECTED_NATIVE_GAME_COUNT} native catalog games, got {len(catalog_games)}")
    if set(catalog_routes) != set(EXPECTED_NATIVE_GAME_ROUTES):
        failures.append(
            "Catalog wxRoute set mismatch vs expected 11 native pages: "
            f"missing={sorted(set(EXPECTED_NATIVE_GAME_ROUTES) - set(catalog_routes))}, "
            f"unexpected={sorted(set(catalog_routes) - set(EXPECTED_NATIVE_GAME_ROUTES))}"
        )
    if route_undeclared:
        failures.append(f"Catalog wxRoute not declared in app.json: {route_undeclared}")
    if route_page_missing:
        failures.append(f"Catalog game page files missing: {route_page_missing}")
    if len(set(catalog_ids)) != len(catalog_ids):
        failures.append(f"Duplicate gameId in catalog: {catalog_ids}")
    unknown_catalog_ids = [gid for gid in catalog_ids if registry_ids and gid not in set(registry_ids)]
    if unknown_catalog_ids:
        failures.append(f"Catalog games not present in minigames/registry.json: {unknown_catalog_ids}")
    h5_only_ids = [gid for gid in registry_ids if gid not in set(catalog_ids)]
    if len(registry_ids) < len(catalog_ids):
        failures.append(f"Registry has fewer games ({len(registry_ids)}) than catalog ({len(catalog_ids)})")

    # Cross-check catalog's registry-derived counters/IDs against the real minigames/registry.json (dynamic 20 / 11 / 9 in v1.7.0).
    catalog_totals_match_registry = True
    if registry_ids:
        if int(vm_report.get("catalogRegistryTotal", -1)) != len(registry_ids):
            catalog_totals_match_registry = False
            failures.append(
                f"WeChat catalog REGISTRY_TOTAL_GAMES ({vm_report.get('catalogRegistryTotal')}) != registry.json ({len(registry_ids)})"
            )
        if int(vm_report.get("catalogH5OnlyCount", -1)) != len(h5_only_ids):
            catalog_totals_match_registry = False
            failures.append(
                f"WeChat catalog H5_ONLY_GAME_COUNT ({vm_report.get('catalogH5OnlyCount')}) != registry minus native ({len(h5_only_ids)})"
            )
        vm_h5_only_ids = sorted(str(x) for x in (vm_report.get("catalogH5OnlyIds") or []))
        if vm_h5_only_ids != sorted(h5_only_ids):
            catalog_totals_match_registry = False
            failures.append(
                f"WeChat catalog H5_ONLY_GAME_IDS mismatch: catalog={vm_h5_only_ids}, registry_minus_native={sorted(h5_only_ids)}"
            )

    games_wxml_path = MP_ROOT / "pages" / "games" / "index.wxml"
    games_wxml_text = games_wxml_path.read_text(encoding="utf-8") if games_wxml_path.is_file() else ""
    h5_hint_present = "请打开手机 H5 / 电脑版畅玩" in games_wxml_text
    hint_dynamic_bindings = ("{{h5OnlyCount}}" in games_wxml_text) and ("{{registryTotal}}" in games_wxml_text)
    if not h5_hint_present:
        failures.append("pages/games/index.wxml missing static H5/desktop hint (请打开手机 H5 / 电脑版畅玩)")
    if not hint_dynamic_bindings:
        failures.append("pages/games/index.wxml hint must bind {{h5OnlyCount}} / {{registryTotal}} dynamically (no hardcoded 8/19)")

    native_games_count = len(catalog_games)
    registry_total_games = len(registry_ids)
    native_games_ratio = f"{native_games_count}/{registry_total_games}"

    report = {
        "project_dir": MP_ROOT.name,
        "passed": len(failures) == 0,
        "failures": failures,
        "native_games": native_games_ratio,
        "scope": {
            "registry_total_games": registry_total_games,
            "native_playable_games": native_games_count,
            "native_playable_ratio": native_games_ratio,
            "native_game_ids": catalog_ids,
            "native_game_routes": catalog_routes,
            "h5_only_games_count": len(h5_only_ids),
            "h5_only_games": h5_only_ids,
            "h5_only_policy": f"{len(h5_only_ids)} 款（registry {registry_total_games} 款 - 原生 {native_games_count} 款）暂无微信小程序原生页面，仅在手机 H5 / Mac+Win 绿色包提供；小程序 catalog 不再展示失效入口，仅保留静态提示（计数随 registry 动态计算）",
            "catalog_route_integrity": "PASS" if not (route_page_missing or route_undeclared) else "FAIL",
            "catalog_totals_match_registry": "PASS" if catalog_totals_match_registry else "FAIL",
            "h5_hint_present": h5_hint_present,
            "h5_hint_dynamic_bindings": hint_dynamic_bindings,
        },
        "budgets": {
            "main_package_runtime_bytes": main_runtime_bytes,
            "main_package_all_files_bytes": main_all_bytes,
            "main_package_limit_bytes": MAX_MAIN_BYTES,
            "subpackages_bytes": sub_bytes,
            "total_runtime_bytes": total_bytes,
            "total_limit_bytes": MAX_TOTAL_BYTES,
        },
        "static_audit": {
            "declared_pages_count": len(declared_pages),
            "catalog_games_count": native_games_count,
            "catalog_route_files_missing_count": len(route_page_missing),
            "catalog_routes_undeclared_count": len(route_undeclared),
            "js_files_checked": len(js_files),
            "syntax_errors_count": len(syntax_errors),
            "webview_count": len(webview_hits),
            "dev_path_leaks_count": len(dev_path_hits),
            "remote_url_count": len(remote_url_hits),
            "svg_files_count": len(svg_files),
            "svg_refs_count": len(svg_ref_hits),
            "mp3_count": len(mp3_files),
        },
        "zero_dom_vm_runtime": vm_report,
    }

    if args.output_json:
        out_p = Path(args.output_json)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(json.dumps(report, ensure_ascii=False, indent=2))
    print(f"NATIVE_GAMES: {native_games_ratio} (registry={registry_total_games}, native_playable={native_games_count}, h5_only={len(h5_only_ids)})")
    if failures:
        print(f"VERDICT: FAIL ({len(failures)} issues)")
        return 1
    print("VERDICT: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
