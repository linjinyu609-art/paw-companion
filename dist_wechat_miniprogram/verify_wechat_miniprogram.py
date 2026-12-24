#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
verify_wechat_miniprogram.py
《喵爪桌伴》原生微信小程序完整全家桶独立自动化真运行验收器（默认无参对工作区 100% 只读）：
  1. 包体硬预算门（W-02）：
     - 主包字节数 <= 1,800,000 Bytes（严格低于 1.85 MB 及微信 2048 KB 扫码预览上限）；
     - 单个分包 <= 15,000,000 Bytes，全工程总字节 <= 25,000,000 Bytes；
     - 0 个 .mp3 文件。
  2. 原生合规与零假壳门（W-01 / W-03 / W-06）：
     - 全目录扫描确认 0 处 `web-view`、0 处 `/Users/` 开发机路径泄漏、0 处 `http://` 或 `https://` 远程依赖；
     - `app.json` 注册的 3 个主包页面 + 4 个分包共 12 个页面（合计 15 个页面）四件套 (.js/.json/.wxml/.wxss) 100% 齐备；
     - 全部 .js 模块通过 `node --check` 语法校验。
  3. Node `vm` 纯净无 DOM 沙盒全链路真运行门（W-03 / W-04 / W-05 / W-06）：
     - 强制 `window = undefined, document = undefined, HTMLElement = undefined, localStorage = undefined`；
     - 挂载模拟 `wx.*` API + 虚拟 DPR Canvas 2D Context（统计真实绘制指令数与触控热区边界）；
     - 真实实例化 `App()` 并逐一加载运行主包与全部分包 **15/15 个 Page**：
       * 主页萌娘抚摸、切换角色、投喂米饭、换装头饰、番茄钟解锁贴纸；
       * 温馨小窝 Canvas 2D 插花/喂鱼/留声机触控解锁贴纸；
       * 后花园 Canvas 2D 种花收获 + 荷塘钓鱼触控解锁双贴纸；
       * 253 道科学冷知识快答真实答题解锁贴纸；
       * **全部 9/9 款单机游戏**（东北红十、软萌川麻、山西硬扣点、翻转棋、花果接龙、彩爪接龙、贝壳邮局、跳跳岛、双杯花果茶）
         真实执行 `onLoad -> onReady (Canvas 2D 渲染) -> 真实坐标 bindtouchstart 点击 -> 智能完局结算 -> 写入 wxStorage('paw_save_v16')`；
       * 图鉴页核验 **14/14 枚纪念贴纸 100% 集齐点亮**！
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

NODE_VM_HARNESS = r"""
"use strict";
const fs = require("fs");
const path = require("path");
const vm = require("vm");

const mpRoot = process.argv[2];
const appJson = JSON.parse(fs.readFileSync(path.join(mpRoot, "app.json"), "utf8"));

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
homePage.onPetTap();
homePage.onSwitchChar({ currentTarget: { dataset: { id: "fox" } } });
homePage.onFeedRice();
homePage.onEquipHat({ currentTarget: { dataset: { id: "hat_bow" } } });
homePage.onTogglePomodoro();
homePage.onTogglePomodoro();
homePage.onToggleAmbient();
pageReports["pages/home/index"] = { ok: true, charId: homePage.data.save.charId, hat: homePage.data.save.equippedHat };

const gamesPage = instantiatePage("pages/games/index");
if (gamesPage.data.games.length !== 9) {
  throw new Error("Expected 9 games in pages/games/index, got " + gamesPage.data.games.length);
}
pageReports["pages/games/index"] = { ok: true, gamesListed: gamesPage.data.games.length };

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
pageReports["subpackages/nest_garden/pages/garden/index"] = {
  ok: Boolean(gardenCv && gardenCv.ctx.__drawOps > 20),
  drawOps: gardenCv ? gardenCv.ctx.__drawOps : 0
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

// 5. All 9 Playable Minigame Pages (Board/Mahjong + Cozy Island)
const routeToSticker = {
  "subpackages/board_mahjong/pages/hongshi/index": "sticker_northeast_hongshi",
  "subpackages/board_mahjong/pages/sichuan/index": "sticker_sichuan_mahjong",
  "subpackages/board_mahjong/pages/shanxi/index": "sticker_shanxi_koudian",
  "subpackages/board_mahjong/pages/reversi/index": "sticker_paw_forest_reversi",
  "subpackages/board_mahjong/pages/solitaire/index": "sticker_garden_solitaire",
  "subpackages/board_mahjong/pages/color_cards/index": "sticker_tea_party_color_cards",
  "subpackages/cozy_island/pages/shell_post/index": "sticker_moon_shell_post",
  "subpackages/cozy_island/pages/cloud_hop/index": "sticker_starlight_cloud_hop",
  "subpackages/cozy_island/pages/garden_tea/index": "sticker_garden_afternoon_tea"
};
const nineGameRoutes = Object.keys(routeToSticker);

for (const route of nineGameRoutes) {
  const gp = instantiatePage(route);
  if (typeof gp.startRound === "function") {
    if (route.includes("/sichuan/")) gp.startRound("xuezhan", 20261223);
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

// 6. Codex Page: Verify ALL 14 Stickers Unlocked!
const codexPage = instantiatePage("pages/codex/index");
pageReports["pages/codex/index"] = {
  ok: codexPage.data.stCount === 14,
  stickersUnlocked: codexPage.data.stCount,
  flowersUnlocked: codexPage.data.flCount,
  fishUnlocked: codexPage.data.fiCount
};
if (codexPage.data.stCount !== 14) {
  throw new Error("Expected all 14 stickers unlocked after full suite E2E, got " + codexPage.data.stCount);
}

const finalSave = JSON.parse(wxMock.getStorageSync("paw_save_v16"));
console.log(JSON.stringify({
  ok: true,
  totalPagesExecuted: Object.keys(pageReports).length,
  nineGamesSettledCount: nineGameRoutes.length,
  finalCoins: finalSave.coins,
  finalFish: finalSave.fish,
  finalLoveLv: finalSave.loveLv,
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

    # 3. Byte budget & static security scan (0 web-view, 0 /Users/, 0 remote http(s), 0 .mp3)
    main_runtime_bytes = 0
    main_all_bytes = 0
    sub_bytes: dict[str, int] = {sr.name: 0 for sr in sub_roots}
    webview_hits: list[str] = []
    dev_path_hits: list[str] = []
    remote_url_hits: list[str] = []
    mp3_files: list[str] = []
    js_files: list[Path] = []

    for f in sorted(MP_ROOT.rglob("*")):
        if not f.is_file() or "__pycache__" in f.parts:
            continue
        rel = str(f.relative_to(MP_ROOT))
        sz = f.stat().st_size
        if f.suffix.lower() == ".mp3":
            mp3_files.append(rel)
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
            ["node", str(harness_path), str(MP_ROOT)],
            capture_output=True,
            text=True,
            timeout=30,
        )
        if vm_proc.returncode != 0:
            failures.append(f"Zero-DOM Node vm sandbox E2E failed: {vm_proc.stderr.strip() or vm_proc.stdout.strip()}")
        else:
            vm_report = json.loads(vm_proc.stdout.strip().splitlines()[-1])
            if not vm_report.get("ok") or int(vm_report.get("nineGamesSettledCount", 0)) != 9 or int(vm_report.get("finalStickersUnlocked", 0)) != 14:
                failures.append(f"Incomplete WeChat MP sandbox run: {vm_report}")
    finally:
        harness_path.unlink(missing_ok=True)

    report = {
        "project_dir": str(MP_ROOT),
        "passed": len(failures) == 0,
        "failures": failures,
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
            "js_files_checked": len(js_files),
            "syntax_errors_count": len(syntax_errors),
            "webview_count": len(webview_hits),
            "dev_path_leaks_count": len(dev_path_hits),
            "remote_url_count": len(remote_url_hits),
            "mp3_count": len(mp3_files),
        },
        "zero_dom_vm_runtime": vm_report,
    }

    if args.output_json:
        out_p = Path(args.output_json)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(json.dumps(report, ensure_ascii=False, indent=2))
    if failures:
        print(f"VERDICT: FAIL ({len(failures)} issues)")
        return 1
    print("VERDICT: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
