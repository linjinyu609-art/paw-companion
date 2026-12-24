"use strict";
/**
 * game_core.mjs
 * 《四季花园·花果纸牌接龙 paw_solitaire》确定性核心规则与万局蒙特卡洛同源模拟器
 * - 双茶碟 TriPeaks 花果纸牌接龙（36 张大字号四季花牌：1..9 点 × 春樱/夏桃/秋栗/冬莓 4 花色）
 * - 牌桌：上方 3 座小花峰共 18 张明牌（顶峰 3 张 + 中层 6 张 + 底层 9 张，全部正面朝上便于规划）
 * - 下方：左茶碟 + 右茶碟（2 个接牌基座）+ 9 张备用茶罐牌堆 + 每局 1 次免费「🍵 萌娘递茶万能花牌」
 * - 规则：未被下层压住的明牌，只要与左茶碟或右茶碟点数循环相邻（±1，且 1 与 9 相邻；万能花牌可接任意点数）即可消除！
 * - 零涉赌治愈结算：coins 6..44（未清台 6..24 保底币，清台 32..44），fish = 清台 ? 2 : (消除>=12 ? 1 : 0)，
 *   loveDelta = 清台 ? 18 : 8，清台解锁 "sticker_garden_solitaire"，携带唯一 resultId
 */

const GAME_ID = "paw_solitaire";
const GAME_VERSION = "1.0.0";
const GAME_TITLE = "四季花园·花果纸牌接龙";
const STICKER_ID = "sticker_garden_solitaire";

const TABLEAU_COUNT = 18;
const INITIAL_STOCK_COUNT = 9;

const SUITS = Object.freeze([
  { id: 0, code: "spring", name: "春樱绣球", symbol: "🌸", color: "#db2777", tint: "#fdf2f8", spriteKey: "suit_spring" },
  { id: 1, code: "summer", name: "夏桃铃兰", symbol: "🍑", color: "#ea580c", tint: "#fff7ed", spriteKey: "suit_summer" },
  { id: 2, code: "autumn", name: "秋栗金桂", symbol: "🍁", color: "#b45309", tint: "#fefce8", spriteKey: "suit_autumn" },
  { id: 3, code: "winter", name: "冬莓雪莲", symbol: "❄️", color: "#0284c7", tint: "#f0f9ff", spriteKey: "suit_winter" },
]);

/**
 * 构建 18 张三峰金字塔拓扑（3 座并排小峰，每峰 1+2+3=6 张，共 18 张）
 * - Row 0 (id 0..2): 顶峰 3 张，colPos = 3*p + 1，被 Row 1 的 [3+2*p, 3+2*p+1] 压住
 * - Row 1 (id 3..8): 中层 6 张，colPos = 3*p + 0.5 / 3*p + 1.5，被 Row 2 对应相邻两张压住
 * - Row 2 (id 9..17): 底层 9 张，colPos = 3*p + 0, 1, 2，无下层压牌（开局可直接点选）
 */
const PYRAMID_LAYOUT = Object.freeze(
  (() => {
    const slots = [];
    // Row 0: 0..2
    for (let p = 0; p < 3; p++) {
      slots.push({
        slotId: p,
        peak: p,
        row: 0,
        colPos: 3 * p + 1,
        coveredBy: [3 + 2 * p, 3 + 2 * p + 1],
      });
    }
    // Row 1: 3..8
    for (let p = 0; p < 3; p++) {
      slots.push({
        slotId: 3 + 2 * p,
        peak: p,
        row: 1,
        colPos: 3 * p + 0.5,
        coveredBy: [9 + 3 * p, 9 + 3 * p + 1],
      });
      slots.push({
        slotId: 3 + 2 * p + 1,
        peak: p,
        row: 1,
        colPos: 3 * p + 1.5,
        coveredBy: [9 + 3 * p + 1, 9 + 3 * p + 2],
      });
    }
    // Row 2: 9..17
    for (let p = 0; p < 3; p++) {
      for (let k = 0; k < 3; k++) {
        slots.push({
          slotId: 9 + 3 * p + k,
          peak: p,
          row: 2,
          colPos: 3 * p + k,
          coveredBy: [],
        });
      }
    }
    return slots;
  })()
);

function mulberry32(seed) {
  let a = (Number(seed) >>> 0) || 42;
  return function next() {
    let t = (a += 0x6d2b79f5);
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function createShuffledDeck(rng) {
  const deck = [];
  let uid = 1;
  for (let suit = 0; suit < 4; suit++) {
    for (let rank = 1; rank <= 9; rank++) {
      deck.push({ uid: uid++, rank, suit, isWild: false });
    }
  }
  for (let i = deck.length - 1; i > 0; i--) {
    const j = Math.floor(rng() * (i + 1));
    const tmp = deck[i];
    deck[i] = deck[j];
    deck[j] = tmp;
  }
  return deck;
}

function cyclicRankDist(r1, r2) {
  if (r1 === 0 || r2 === 0) return 0; // 万能花茶牌
  const d = Math.abs(r1 - r2);
  return Math.min(d, 9 - d);
}

function isRankAdjacent(cardRank, saucerRank) {
  if (cardRank === 0 || saucerRank === 0) return true;
  const d = Math.abs(cardRank - saucerRank);
  return d === 1 || d === 8;
}

function computeSettlement(
  clearedCount,
  rawScore,
  stockRemaining = 0,
  maxCombo = 1,
  durationSec = 52.0,
  completed = true,
  resultId = ""
) {
  const c = Math.max(0, Math.min(TABLEAU_COUNT, Math.round(Number(clearedCount) || 0)));
  const cleared = c === TABLEAU_COUNT;
  let coins = 6;
  if (cleared) {
    coins = Math.max(32, Math.min(44, 32 + Math.round(stockRemaining * 1.5) + (maxCombo >= 6 ? 2 : 0)));
  } else {
    coins = Math.max(6, Math.min(24, 6 + c));
  }
  const fish = cleared ? 2 : c >= 12 ? 1 : 0;
  const loveDelta = cleared ? 18 : 8;
  const unlockedStickerId = cleared ? STICKER_ID : null;

  const out = {
    gameId: GAME_ID,
    cleared,
    clearedCount: c,
    stockRemaining,
    maxCombo,
    score: Math.max(10, Math.round(Number(rawScore) || c * 15)),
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

class SolitaireSession {
  constructor(seed = 42) {
    this.reset(seed);
  }

  reset(seed = 42) {
    this.seed = Number(seed) >>> 0;
    this.rng = mulberry32(this.seed);
    const deck = createShuffledDeck(this.rng);

    this.tableau = PYRAMID_LAYOUT.map((meta, idx) => ({
      ...meta,
      card: { ...deck[idx] },
      removed: false,
    }));
    this.leftSaucer = { ...deck[18] };
    this.rightSaucer = { ...deck[19] };
    this.stock = deck.slice(20, 20 + INITIAL_STOCK_COUNT).map((c) => ({ ...c }));
    this.wildCharges = 1; // 每局 1 次免费「🍵 萌娘递茶万能花牌」
    this.preferredSide = "auto"; // "auto" | "left" | "right"

    this.clearedCount = 0;
    this.combo = 0;
    this.maxCombo = 0;
    this.score = 10;
    this.finished = false;
    this.finishReason = "";
    this.undoStack = [];
    this._checkTerminalState();
    return this;
  }

  _saveUndo() {
    this.undoStack.push({
      removedMask: this.tableau.map((t) => t.removed),
      leftSaucer: { ...this.leftSaucer },
      rightSaucer: { ...this.rightSaucer },
      stock: this.stock.map((c) => ({ ...c })),
      wildCharges: this.wildCharges,
      clearedCount: this.clearedCount,
      combo: this.combo,
      maxCombo: this.maxCombo,
      score: this.score,
    });
  }

  canUndo() {
    return this.undoStack.length > 0 && !this.finished;
  }

  undo() {
    if (!this.canUndo()) return false;
    const snap = this.undoStack.pop();
    this.tableau.forEach((t, i) => {
      t.removed = snap.removedMask[i];
    });
    this.leftSaucer = { ...snap.leftSaucer };
    this.rightSaucer = { ...snap.rightSaucer };
    this.stock = snap.stock.map((c) => ({ ...c }));
    this.wildCharges = snap.wildCharges;
    this.clearedCount = snap.clearedCount;
    this.combo = snap.combo;
    this.maxCombo = snap.maxCombo;
    this.score = snap.score;
    this.finished = false;
    this.finishReason = "";
    return true;
  }

  isSlotUncovered(slotId) {
    const slot = this.tableau[slotId];
    if (!slot || slot.removed) return false;
    return slot.coveredBy.every((cid) => this.tableau[cid].removed);
  }

  getUncoveredSlots() {
    return this.tableau.filter((t) => !t.removed && this.isSlotUncovered(t.slotId));
  }

  getPlayableMoves() {
    if (this.finished) return [];
    const moves = [];
    for (const slot of this.getUncoveredSlots()) {
      const matchL = isRankAdjacent(slot.card.rank, this.leftSaucer.rank);
      const matchR = isRankAdjacent(slot.card.rank, this.rightSaucer.rank);
      if (matchL || matchR) {
        moves.push({
          slotId: slot.slotId,
          rank: slot.card.rank,
          suit: slot.card.suit,
          row: slot.row,
          matchL,
          matchR,
        });
      }
    }
    return moves;
  }

  /**
   * 当一张牌同时可接左右两个茶碟时，自动挑选让两只茶碟点数张开更大、能覆盖更多剩余明牌的一侧
   */
  _chooseBestSaucerForCard(card) {
    const matchL = isRankAdjacent(card.rank, this.leftSaucer.rank);
    const matchR = isRankAdjacent(card.rank, this.rightSaucer.rank);
    if (matchL && !matchR) return "left";
    if (matchR && !matchL) return "right";
    if (!matchL && !matchR) return null;

    if (this.preferredSide === "left" || this.preferredSide === "right") {
      return this.preferredSide;
    }

    // 优先替换万能茶牌（保留另一侧真实数字跨度）或最大化双碟对剩余未消牌的可接覆盖数
    if (this.leftSaucer.isWild && !this.rightSaucer.isWild) return "left";
    if (this.rightSaucer.isWild && !this.leftSaucer.isWild) return "right";

    const remCards = this.tableau.filter((t) => !t.removed && t.card.uid !== card.uid);
    const countCov = (rL, rR) =>
      remCards.filter((t) => isRankAdjacent(t.card.rank, rL) || isRankAdjacent(t.card.rank, rR)).length;

    const covIfLeft = countCov(card.rank, this.rightSaucer.rank) + cyclicRankDist(card.rank, this.rightSaucer.rank) * 0.4;
    const covIfRight = countCov(this.leftSaucer.rank, card.rank) + cyclicRankDist(this.leftSaucer.rank, card.rank) * 0.4;
    return covIfLeft >= covIfRight ? "left" : "right";
  }

  playSlot(slotId, explicitSide = "auto") {
    if (this.finished || !this.isSlotUncovered(slotId)) {
      return { accepted: false };
    }
    const slot = this.tableau[slotId];
    const matchL = isRankAdjacent(slot.card.rank, this.leftSaucer.rank);
    const matchR = isRankAdjacent(slot.card.rank, this.rightSaucer.rank);
    if (!matchL && !matchR) {
      return { accepted: false };
    }

    let side = null;
    if (explicitSide === "left" && matchL) side = "left";
    else if (explicitSide === "right" && matchR) side = "right";
    else side = this._chooseBestSaucerForCard(slot.card);

    this._saveUndo();
    slot.removed = true;
    if (side === "left") this.leftSaucer = { ...slot.card };
    else this.rightSaucer = { ...slot.card };

    this.clearedCount += 1;
    this.combo += 1;
    if (this.combo > this.maxCombo) this.maxCombo = this.combo;

    const peakBonus = slot.row === 0 ? 25 : 0;
    const gained = 15 + Math.min(28, (this.combo - 1) * 4) + peakBonus;
    this.score += gained;

    if (this.clearedCount >= TABLEAU_COUNT) {
      this.score += 120 + this.stock.length * 16 + this.wildCharges * 20;
      this.finished = true;
      this.finishReason = "cleared_all";
    } else {
      this._checkTerminalState();
    }

    return {
      accepted: true,
      slotId,
      targetSide: side,
      gained,
      combo: this.combo,
      peakCleared: slot.row === 0,
      finished: this.finished,
      cleared: this.clearedCount === TABLEAU_COUNT,
    };
  }

  _chooseStalledSaucer() {
    const uncov = this.getUncoveredSlots();
    const hitsL = uncov.filter((s) => isRankAdjacent(s.card.rank, this.leftSaucer.rank)).length;
    const hitsR = uncov.filter((s) => isRankAdjacent(s.card.rank, this.rightSaucer.rank)).length;
    if (hitsL !== hitsR) return hitsL < hitsR ? "left" : "right";

    const rem = this.tableau.filter((t) => !t.removed);
    const allL = rem.filter((s) => isRankAdjacent(s.card.rank, this.leftSaucer.rank)).length;
    const allR = rem.filter((s) => isRankAdjacent(s.card.rank, this.rightSaucer.rank)).length;
    return allL <= allR ? "left" : "right";
  }

  drawStock(targetSide = "auto") {
    if (this.finished || this.stock.length === 0) {
      return { accepted: false };
    }
    this._saveUndo();
    const nextCard = this.stock.pop();
    const side =
      targetSide === "left" || targetSide === "right"
        ? targetSide
        : this.preferredSide !== "auto"
        ? this.preferredSide
        : this._chooseStalledSaucer();

    if (side === "left") this.leftSaucer = nextCard;
    else this.rightSaucer = nextCard;
    this.combo = 0;

    this._checkTerminalState();
    return {
      accepted: true,
      targetSide: side,
      card: nextCard,
      stockRemaining: this.stock.length,
      finished: this.finished,
    };
  }

  useWildTea(targetSide = "auto") {
    if (this.finished || this.wildCharges <= 0) {
      return { accepted: false };
    }
    this._saveUndo();
    this.wildCharges -= 1;
    const side =
      targetSide === "left" || targetSide === "right"
        ? targetSide
        : this._chooseStalledSaucer();
    const wildCard = { uid: 999, rank: 0, suit: 0, isWild: true };
    if (side === "left") this.leftSaucer = wildCard;
    else this.rightSaucer = wildCard;

    return {
      accepted: true,
      targetSide: side,
      wildCharges: this.wildCharges,
    };
  }

  _checkTerminalState() {
    if (this.clearedCount >= TABLEAU_COUNT) {
      this.finished = true;
      this.finishReason = "cleared_all";
      return;
    }
    const moves = this.getPlayableMoves();
    if (moves.length === 0 && this.stock.length === 0 && this.wildCharges === 0) {
      this.finished = true;
      this.finishReason = "no_more_moves";
    }
  }

  getRecommendedAction() {
    if (this.finished) return null;
    const moves = this.getPlayableMoves();
    if (moves.length > 0) {
      let best = null;
      let bestVal = -Infinity;
      for (const mv of moves) {
        const sides = [];
        if (mv.matchL) sides.push("left");
        if (mv.matchR) sides.push("right");
        for (const sd of sides) {
          const val = evaluateHeuristicMove(this, mv.slotId, sd);
          if (val > bestVal) {
            bestVal = val;
            best = { type: "play", slotId: mv.slotId, side: sd };
          }
        }
      }
      return best;
    }
    // 无牌可消时：优先在库存较低或剩少量关键顶牌时用免费万能茶牌，否则翻库存
    if (this.stock.length > 0 && (this.tableau.filter((t) => !t.removed).length > 5 || this.wildCharges === 0)) {
      return { type: "stock", side: this._chooseStalledSaucer() };
    }
    if (this.wildCharges > 0) {
      return { type: "wild", side: this._chooseStalledSaucer() };
    }
    if (this.stock.length > 0) {
      return { type: "stock", side: this._chooseStalledSaucer() };
    }
    return null;
  }

  getSettlement(durationSec = 52.0, completed = true, resultId = "") {
    return computeSettlement(
      this.clearedCount,
      this.score,
      this.stock.length,
      this.maxCombo,
      durationSec,
      completed,
      resultId
    );
  }
}

/**
 * 启发式规划评估：模拟走出 (slotId, side) 后的「即时解锁上层牌数 + 下一步可连消宽度 + 双碟点数张开度」
 */
function evaluateHeuristicMove(session, slotId, side) {
  const slot = session.tableau[slotId];
  const newL = side === "left" ? slot.card.rank : session.leftSaucer.rank;
  const newR = side === "right" ? slot.card.rank : session.rightSaucer.rank;

  // 统计移除 slotId 后新增解锁了多少张上层牌！
  let newlyUncovered = 0;
  let newlyPlayable = 0;
  for (const t of session.tableau) {
    if (t.removed || t.slotId === slotId) continue;
    const wasUncov = t.coveredBy.every((cid) => session.tableau[cid].removed);
    const nowUncov = t.coveredBy.every((cid) => cid === slotId || session.tableau[cid].removed);
    if (!wasUncov && nowUncov) {
      newlyUncovered += 1;
      if (isRankAdjacent(t.card.rank, newL) || isRankAdjacent(t.card.rank, newR)) {
        newlyPlayable += 1;
      }
    } else if (nowUncov) {
      if (isRankAdjacent(t.card.rank, newL) || isRankAdjacent(t.card.rank, newR)) {
        newlyPlayable += 1;
      }
    }
  }

  // 压住越多上层牌的底层支柱优先级越高（比如中间列 10, 13, 16 同时压住两张中层牌！）
  let parentsWaiting = 0;
  for (const t of session.tableau) {
    if (!t.removed && t.coveredBy.includes(slotId)) {
      parentsWaiting += t.row === 0 ? 1.8 : 1.2;
    }
  }

  const spread = cyclicRankDist(newL, newR); // 0..4，理想双碟距离为 3..4（覆盖最多不同点数！）
  const spreadScore = spread === 0 ? -4 : spread * 2.4;

  return newlyPlayable * 14 + newlyUncovered * 11 + parentsWaiting * 6 + spreadScore;
}

/**
 * 同源单局推演（供 10,000 局蒙特卡洛与无头浏览器 100 组共享种子一致性核验调用）
 * @param {number} seed - 牌局种子
 * @param {"sloppy_random"|"heuristic_planner"} policy
 *   - "sloppy_random": 随手乱点/不善用双碟张开度且偶尔过早翻库存（新手无规划基线）
 *   - "heuristic_planner": 双茶碟张开度+解锁上层前瞻规划+关键时刻使用免费万能花牌
 */
function simulateSingleGame(seed, policy = "heuristic_planner") {
  const session = new SolitaireSession(seed);
  const policyRng = mulberry32(((Number(seed) >>> 0) ^ 0x517cc1b7) >>> 0);
  let steps = 0;

  while (!session.finished && steps < 120) {
    steps++;
    const moves = session.getPlayableMoves();

    if (policy === "sloppy_random") {
      // 随手乱点基线：即使有隐蔽可消牌也有 26% 概率没看出来而直接翻库存，且随机丢进左/右碟、不用万能牌规划
      if (moves.length > 0 && !(session.stock.length > 0 && policyRng() < 0.26)) {
        const mv = moves[Math.floor(policyRng() * moves.length)];
        const side =
          mv.matchL && mv.matchR
            ? policyRng() < 0.5
              ? "left"
              : "right"
            : mv.matchL
            ? "left"
            : "right";
        session.playSlot(mv.slotId, side);
      } else if (session.stock.length > 0) {
        session.drawStock(policyRng() < 0.5 ? "left" : "right");
      } else if (moves.length > 0) {
        const mv = moves[Math.floor(policyRng() * moves.length)];
        session.playSlot(mv.slotId, mv.matchL ? "left" : "right");
      } else {
        // 耗尽无步（不使用万能牌或最后随手乱放）
        if (session.wildCharges > 0 && policyRng() < 0.25) {
          session.useWildTea(policyRng() < 0.5 ? "left" : "right");
        } else {
          session.finished = true;
          session.finishReason = "stopped_early";
        }
      }
    } else {
      const act = session.getRecommendedAction();
      if (!act) break;
      if (act.type === "play") session.playSlot(act.slotId, act.side);
      else if (act.type === "stock") session.drawStock(act.side);
      else if (act.type === "wild") session.useWildTea(act.side);
    }
  }

  const dur = Number((22 + steps * 1.35).toFixed(1));
  return {
    seed: session.seed,
    policy,
    steps,
    deadlocked: !session.finished,
    ...session.getSettlement(dur, true),
  };
}

module.exports = Object.assign(module.exports || {}, {
  GAME_ID,
  GAME_VERSION,
  GAME_TITLE,
  STICKER_ID,
  TABLEAU_COUNT,
  INITIAL_STOCK_COUNT,
  SUITS,
  PYRAMID_LAYOUT,
  mulberry32,
  createShuffledDeck,
  cyclicRankDist,
  isRankAdjacent,
  computeSettlement,
  SolitaireSession,
  simulateSingleGame
});
