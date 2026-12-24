"use strict";
/**
 * game_core.mjs
 * 《花园午后·双杯花果茶 paw_garden_tea》确定性核心规则与双策略同源模拟器
 * - 浏览器运行态 (index.html) 与 Node.js 万局蒙特卡洛验平 (simulate_mc.mjs) 100% 共用同一状态机
 * - 严格实现 PAW-MG-M04 契约：
 *   * 共 8 道下午茶订单，开席迎宾分 4 分
 *   * 每道从 4 种花园水彩花果原料中抽 3 种，各 2 份共 6 枚摆上托盘
 *   * 左盏（萌娘杯）目标配方为 (2, 1, 0) 的随机排列，右盏（主人对饮杯）自动互补为 (0, 1, 2) 对应互补排列
 *   * 玩家从 6 枚托盘原料中选 3 枚入左盏（提交前可撤回），剩余 3 枚自动入右盏
 *   * 单道匹配度 m = sum(min(x_j, t_j)) in {1, 2, 3}：m===3 得 12 分，m===2 得 4 分，m===1 得 1 分
 *   * 总分 S in [12..100]，S >= 80 判定通关
 *   * 结算：coins = min(36, max(5, round(S*0.30) + (S>=80 ? 6 : 0))) [5..36]，
 *           fish = S>=80 ? (S>=96 ? 2 : 1) : 0，loveDelta = min(22, 5 + floor(S/6))，
 *           S>=80 解锁 "sticker_garden_afternoon_tea" 并携带唯一 resultId
 */

const GAME_ID = "paw_garden_tea";
const GAME_VERSION = "1.0.0";
const GAME_TITLE = "花园午后·双杯花果茶";
const STICKER_ID = "sticker_garden_afternoon_tea";

const TOTAL_ORDERS = 8;
const ORDER_TIME_SEC = 8.0;
const WELCOME_SCORE = 4;

const INGREDIENTS = Object.freeze([
  {
    id: 0,
    code: "hydrangea",
    name: "海蓝绣球露",
    shortName: "绣球露",
    color: "#38bdf8",
    teaTint: "rgba(56, 189, 248, 0.52)",
    spriteKey: "ing_hydrangea",
  },
  {
    id: 1,
    code: "peach_lily",
    name: "粉铃兰蜜桃",
    shortName: "蜜桃铃兰",
    color: "#f472b6",
    teaTint: "rgba(244, 114, 182, 0.50)",
    spriteKey: "ing_peach_lily",
  },
  {
    id: 2,
    code: "snowlotus_lemon",
    name: "雪莲冰柠檬",
    shortName: "雪莲柠檬",
    color: "#facc15",
    teaTint: "rgba(250, 204, 21, 0.50)",
    spriteKey: "ing_snowlotus_lemon",
  },
  {
    id: 3,
    code: "starrose_berry",
    name: "星愿玫瑰莓",
    shortName: "玫瑰红莓",
    color: "#fb7185",
    teaTint: "rgba(251, 113, 133, 0.54)",
    spriteKey: "ing_starrose_berry",
  },
]);

function mulberry32(seed) {
  let a = (Number(seed) >>> 0) || 42;
  return function next() {
    let t = (a += 0x6d2b79f5);
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function shuffleArray(arr, rng) {
  const out = arr.slice();
  for (let i = out.length - 1; i > 0; i--) {
    const j = Math.floor(rng() * (i + 1));
    const tmp = out[i];
    out[i] = out[j];
    out[j] = tmp;
  }
  return out;
}

function scoreOrderOverlap(overlapM) {
  if (overlapM >= 3) return 12;
  if (overlapM === 2) return 4;
  return 1;
}

function computeSettlement(totalScore, durationSec = 44.0, completed = true, resultId = "") {
  const S = Math.max(12, Math.min(100, Math.round(Number(totalScore) || 12)));
  const cleared = S >= 80;
  const coins = Math.min(36, Math.max(5, Math.round(S * 0.3) + (cleared ? 6 : 0)));
  const fish = cleared ? (S >= 96 ? 2 : 1) : 0;
  const loveDelta = Math.min(22, 5 + Math.floor(S / 6));
  const unlockedStickerId = cleared ? STICKER_ID : null;
  const out = {
    gameId: GAME_ID,
     cleared,
    score: S,
    coins,
    fish,
    loveDelta,
    unlockedStickerId,
    durationSec: Math.max(1, Number(Number(durationSec).toFixed(1))),
    completed: Boolean(completed),
  };
  if (resultId) out.resultId = resultId;
  return out;
}

class GardenTeaSession {
  constructor(seed = 42) {
    this.reset(seed);
  }

  reset(seed = 42) {
    this.seed = Number(seed) >>> 0;
    this.rng = mulberry32(this.seed);
    this.orderIndex = 0; // 0..7
    this.score = WELCOME_SCORE;
    this.perfectCount = 0;
    this.elapsedSec = 0;
    this.finished = false;
    this.history = [];
    this._setupOrder(0);
    return this;
  }

  _setupOrder(idx) {
    this.orderIndex = idx;
    // 从 4 种水彩花果中随机挑 3 种参与本道茶席
    const pickedTypes = shuffleArray([0, 1, 2, 3], this.rng).slice(0, 3);
    this.activeTypes = pickedTypes; // length 3: [type0, type1, type2]

    // 左杯目标配方为 [2, 1, 0] 的随机排列，右杯自动互补 [2-t0, 2-t1, 2-t2]
    const countsPerm = shuffleArray([2, 1, 0], this.rng);
    this.leftTarget = new Map();
    this.rightTarget = new Map();
    for (let j = 0; j < 3; j++) {
      const ingId = pickedTypes[j];
      const tj = countsPerm[j];
      this.leftTarget.set(ingId, tj);
      this.rightTarget.set(ingId, 2 - tj);
    }

    // 生成 6 枚托盘花果（每种各 2 枚）并洗牌
    const rawTray = [
      pickedTypes[0], pickedTypes[0],
      pickedTypes[1], pickedTypes[1],
      pickedTypes[2], pickedTypes[2],
    ];
    const shuffledTray = shuffleArray(rawTray, this.rng);
    this.tray = shuffledTray.map((ingId, slotIdx) => ({
      slotIdx,
      ingId,
      inLeftCup: false,
    }));

    this.orderTimeLeftSec = ORDER_TIME_SEC;
  }

  getSelectedSlots() {
    return this.tray.filter((item) => item.inLeftCup).map((item) => item.slotIdx);
  }

  toggleTraySlot(slotIdx) {
    if (this.finished || slotIdx < 0 || slotIdx >= this.tray.length) {
      return { accepted: false };
    }
    const item = this.tray[slotIdx];
    if (item.inLeftCup) {
      item.inLeftCup = false;
      return { accepted: true, action: "removed", slotIdx, selectedCount: this.getSelectedSlots().length };
    }
    if (this.getSelectedSlots().length >= 3) {
      return { accepted: false, reason: "left_cup_full" };
    }
    item.inLeftCup = true;
    return {
      accepted: true,
      action: "added",
      slotIdx,
      ingId: item.ingId,
      selectedCount: this.getSelectedSlots().length,
    };
  }

  /**
   * 冲泡提交本道双杯茶（若左杯不足 3 枚，从剩余托盘花果中均匀随机柔和补齐，零扣分！）
   */
  brewCurrentOrder(autoFillRng = null) {
    if (this.finished) return null;
    const fillRand = autoFillRng || this.rng;
    while (this.getSelectedSlots().length < 3) {
      const rem = this.tray.filter((t) => !t.inLeftCup);
      const pick = rem[Math.floor(fillRand() * rem.length)];
      pick.inLeftCup = true;
    }

    const leftCounts = new Map(this.activeTypes.map((id) => [id, 0]));
    for (const item of this.tray) {
      if (item.inLeftCup) {
        leftCounts.set(item.ingId, (leftCounts.get(item.ingId) || 0) + 1);
      }
    }

    let overlapM = 0;
    for (const ingId of this.activeTypes) {
      const xj = leftCounts.get(ingId) || 0;
      const tj = this.leftTarget.get(ingId) || 0;
      overlapM += Math.min(xj, tj);
    }

    const gained = scoreOrderOverlap(overlapM);
    this.score += gained;
    if (overlapM === 3) this.perfectCount += 1;

    const roundSummary = {
      orderIndex: this.orderIndex,
      overlapM,
      gained,
      totalScore: this.score,
      perfect: overlapM === 3,
    };
    this.history.push(roundSummary);

    if (this.orderIndex + 1 < TOTAL_ORDERS) {
      this._setupOrder(this.orderIndex + 1);
      return { ...roundSummary, gameFinished: false, nextOrderIndex: this.orderIndex };
    }

    this.finished = true;
    return {
      ...roundSummary,
      gameFinished: true,
      settlement: this.getSettlement(true),
    };
  }

  tickTimer(dtSec) {
    if (this.finished) return null;
    this.elapsedSec += dtSec;
    this.orderTimeLeftSec = Math.max(0, this.orderTimeLeftSec - dtSec);
    if (this.orderTimeLeftSec <= 0) {
      return { autoBrewed: true, ...this.brewCurrentOrder() };
    }
    return null;
  }

  getRecipeList(side = "left") {
    const map = side === "left" ? this.leftTarget : this.rightTarget;
    const out = [];
    for (const ingId of this.activeTypes) {
      const cnt = map.get(ingId) || 0;
      if (cnt > 0) {
        out.push({ ingId, count: cnt, info: INGREDIENTS[ingId] });
      }
    }
    out.sort((a, b) => b.count - a.count);
    return out;
  }

  getSettlement(completed = true, resultId = "") {
    return computeSettlement(this.score, Math.max(15, this.elapsedSec), completed, resultId);
  }
}

/**
 * 同源单局策略推演（供 10,000 局蒙特卡洛与无头浏览器 100 组共享种子一致性核验调用）
 * @param {number} seed - 订单种子
 * @param {"random"|"recipe_skilled"} policy - "random": 6 选 3 均匀盲选; "recipe_skilled": 按左杯目标缺口选材（含 2.5% 真实玩家轻手误）
 */
function simulateSingleGame(seed, policy = "recipe_skilled") {
  const session = new GardenTeaSession(seed);
  const policyRng = mulberry32(((Number(seed) >>> 0) ^ 0xc2b2ae35) >>> 0);
  let simDur = 0;

  while (!session.finished) {
    if (policy === "random") {
      const indices = shuffleArray([0, 1, 2, 3, 4, 5], policyRng).slice(0, 3);
      for (const idx of indices) session.toggleTraySlot(idx);
      simDur += 4.2 + policyRng() * 1.4;
    } else {
      const needed = new Map(session.leftTarget);
      for (let pickStep = 0; pickStep < 3; pickStep++) {
        const available = session.tray.filter((t) => !t.inLeftCup);
        const matching = available.filter((t) => (needed.get(t.ingId) || 0) > 0);
        // 97.5% 精准拿取配方所需花果，2.5% 模拟轻触手误随机点选
        let chosen = null;
        if (matching.length > 0 && policyRng() >= 0.025) {
          chosen = matching[Math.floor(policyRng() * matching.length)];
        } else {
          chosen = available[Math.floor(policyRng() * available.length)];
        }
        session.toggleTraySlot(chosen.slotIdx);
        needed.set(chosen.ingId, Math.max(0, (needed.get(chosen.ingId) || 0) - 1));
      }
      simDur += 5.1 + policyRng() * 1.2;
    }
    session.brewCurrentOrder(policyRng);
  }

  session.elapsedSec = Number(simDur.toFixed(1));
  return {
    seed: session.seed,
    policy,
    perfectOrders: session.perfectCount,
    ...session.getSettlement(true),
  };
}

module.exports = Object.assign(module.exports || {}, {
  GAME_ID,
  GAME_VERSION,
  GAME_TITLE,
  STICKER_ID,
  TOTAL_ORDERS,
  ORDER_TIME_SEC,
  WELCOME_SCORE,
  INGREDIENTS,
  mulberry32,
  shuffleArray,
  scoreOrderOverlap,
  computeSettlement,
  GardenTeaSession,
  simulateSingleGame
});
