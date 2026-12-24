"use strict";
/**
 * game_core.mjs
 * 《月光贝壳邮局 paw_shell_post》确定性核心规则与双策略同源模拟器
 * - 浏览器运行态 (index.html) 与 Node.js 万局蒙特卡洛验平 (simulate_mc.mjs) 100% 共用同一状态机与洗牌函数
 * - 严格实现 PAW-MG-M02 契约：
 *   * 3 轮（晨曦浅滩 / 暖橘暮海 / 极光星湾），每轮 4x2 = 8 枚贝壳（4 对海洋萌物邮票）
 *   * 每轮限 6 次双翻机会、18 秒充裕倒计时
 *   * 总配对数 P in [0..12]，得分 S = 10 * P，P >= 11 通关
 *   * 结算：coins = 5 + 2*P + (P >= 11 ? 5 : 0) [5..34]，fish = P>=8 ? (P===12 ? 2 : 1) : 0，
 *           loveDelta = 4 + P [4..16]，满分 P===12 解锁 "sticker_moon_shell_post"
 */

const GAME_ID = "paw_shell_post";
const GAME_VERSION = "1.0.0";
const GAME_TITLE = "月光贝壳邮局";
const STICKER_ID = "sticker_moon_shell_post";

const TOTAL_ROUNDS = 3;
const PAIRS_PER_ROUND = 4;
const MAX_TURNS_PER_ROUND = 6;
const ROUND_TIME_SEC = 18.0;

const ROUND_THEMES = Object.freeze([
  {
    round: 1,
    key: "shoal",
    name: "第一封 · 晨曦浅滩",
    subtitle: "薄荷海玻璃与晨光细沙",
    bgTop: "#132a3e",
    bgBottom: "#0a1929",
    accent: "#38bdf8",
    cardGlow: "rgba(56, 189, 248, 0.30)",
  },
  {
    round: 2,
    key: "sunset",
    name: "第二封 · 暖橘暮海",
    subtitle: "落日珊瑚与琥珀晚潮",
    bgTop: "#2f1e36",
    bgBottom: "#171124",
    accent: "#fb923c",
    cardGlow: "rgba(251, 146, 60, 0.30)",
  },
  {
    round: 3,
    key: "starbay",
    name: "第三封 · 极光星湾",
    subtitle: "月光星屑与深海极光",
    bgTop: "#1a183b",
    bgBottom: "#0b0d22",
    accent: "#e879f9",
    cardGlow: "rgba(232, 121, 249, 0.32)",
  },
]);

const STAMP_TYPES = Object.freeze([
  {
    id: 0,
    code: "whale",
    name: "星海小蓝鲸邮票",
    shortName: "星海蓝鲸",
    color: "#38bdf8",
    bgTint: "#e0f2fe",
    noteIdx: 0,
  },
  {
    id: 1,
    code: "jellyfish",
    name: "月光水母邮票",
    shortName: "月光水母",
    color: "#e879f9",
    bgTint: "#fae8ff",
    noteIdx: 2,
  },
  {
    id: 2,
    code: "otter",
    name: "抱珠小海獭邮票",
    shortName: "抱珠海獭",
    color: "#fb923c",
    bgTint: "#ffedd5",
    noteIdx: 3,
  },
  {
    id: 3,
    code: "seahorse",
    name: "琥珀小海马邮票",
    shortName: "琥珀海马",
    color: "#facc15",
    bgTint: "#fef9c3",
    noteIdx: 4,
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

function shuffleDeck(rng) {
  const deck = [0, 0, 1, 1, 2, 2, 3, 3];
  for (let i = deck.length - 1; i > 0; i--) {
    const j = Math.floor(rng() * (i + 1));
    const tmp = deck[i];
    deck[i] = deck[j];
    deck[j] = tmp;
  }
  return deck;
}

function computeSettlement(totalPairs, durationSec = 36.0, completed = true) {
  const P = Math.max(0, Math.min(TOTAL_ROUNDS * PAIRS_PER_ROUND, Math.round(Number(totalPairs) || 0)));
  const score = 10 * P;
  const cleared = P >= 11;
  const coins = 5 + 2 * P + (cleared ? 5 : 0);
  const fish = P >= 8 ? (P === 12 ? 2 : 1) : 0;
  const loveDelta = 4 + P;
  const unlockedStickerId = P === 12 ? STICKER_ID : null;
  return {
    gameId: GAME_ID,
    totalPairs: P,
    cleared,
    score,
    coins,
    fish,
    loveDelta,
    unlockedStickerId,
    durationSec: Math.max(1, Number(Number(durationSec).toFixed(1))),
    completed: Boolean(completed),
  };
}

/**
 * 确定性单局状态机（既可驱动实时交互 UI，也可供无头浏览器与 Node 蒙特卡洛一步步推演）
 */
class ShellPostSession {
  constructor(seed = 42) {
    this.reset(seed);
  }

  reset(seed = 42) {
    this.seed = Number(seed) >>> 0;
    this.rng = mulberry32(this.seed);
    this.roundIndex = 0; // 0..2
    this.totalMatchedPairs = 0;
    this.combo = 0;
    this.maxCombo = 0;
    this.elapsedSec = 0;
    this.finished = false;
    this._initRound(0);
    return this;
  }

  _initRound(rIdx) {
    this.roundIndex = rIdx;
    const deck = shuffleDeck(this.rng);
    this.cards = deck.map((stampId, idx) => ({
      index: idx,
      stampId,
      matched: false,
      faceUp: false,
    }));
    this.roundMatchedPairs = 0;
    this.turnsLeft = MAX_TURNS_PER_ROUND;
    this.timeLeftSec = ROUND_TIME_SEC;
    this.firstPick = -1;
    this.secondPick = -1;
    this.lockState = "idle"; // "idle" | "one_open" | "resolving_mismatch" | "round_clear_pause"
  }

  getTheme() {
    return ROUND_THEMES[Math.min(ROUND_THEMES.length - 1, this.roundIndex)];
  }

  canPickCard(idx) {
    if (this.finished) return false;
    if (this.lockState !== "idle" && this.lockState !== "one_open") return false;
    if (idx < 0 || idx >= this.cards.length) return false;
    const c = this.cards[idx];
    if (c.matched || c.faceUp) return false;
    if (this.turnsLeft <= 0 || this.timeLeftSec <= 0) return false;
    return true;
  }

  /**
   * 翻开一张贝壳，返回动作事件结果供 UI 播放粒子与五声音阶音效
   */
  pickCard(idx) {
    if (!this.canPickCard(idx)) {
      return { accepted: false };
    }
    const card = this.cards[idx];
    card.faceUp = true;

    if (this.firstPick === -1) {
      this.firstPick = idx;
      this.lockState = "one_open";
      return {
        accepted: true,
        phase: "first",
        cardIndex: idx,
        stampId: card.stampId,
      };
    }

    this.secondPick = idx;
    this.turnsLeft -= 1;
    const firstCard = this.cards[this.firstPick];

    if (firstCard.stampId === card.stampId) {
      firstCard.matched = true;
      card.matched = true;
      const pairIndices = [this.firstPick, idx];
      this.firstPick = -1;
      this.secondPick = -1;
      this.roundMatchedPairs += 1;
      this.totalMatchedPairs += 1;
      this.combo += 1;
      if (this.combo > this.maxCombo) this.maxCombo = this.combo;

      const roundDone =
        this.roundMatchedPairs >= PAIRS_PER_ROUND || this.turnsLeft <= 0;
      this.lockState = roundDone ? "round_clear_pause" : "idle";

      return {
        accepted: true,
        phase: "match",
        pairIndices,
        stampId: card.stampId,
        combo: this.combo,
        roundMatchedPairs: this.roundMatchedPairs,
        totalMatchedPairs: this.totalMatchedPairs,
        turnsLeft: this.turnsLeft,
        roundDone,
      };
    }

    // 失配：进入温和展示缓冲，随后调用 finishResolveTurn() 合拢并判断是否进下一轮
    this.combo = 0;
    this.lockState = "resolving_mismatch";
    const roundDone = this.turnsLeft <= 0;
    return {
      accepted: true,
      phase: "mismatch",
      pairIndices: [this.firstPick, idx],
      firstStampId: firstCard.stampId,
      secondStampId: card.stampId,
      turnsLeft: this.turnsLeft,
      roundDone,
    };
  }

  /**
   * 结束失配展示（合拢两枚未配对贝壳），若本轮次数耗尽或全配完则推进轮次
   */
  finishResolveTurn() {
    if (this.firstPick !== -1 && !this.cards[this.firstPick].matched) {
      this.cards[this.firstPick].faceUp = false;
    }
    if (this.secondPick !== -1 && !this.cards[this.secondPick].matched) {
      this.cards[this.secondPick].faceUp = false;
    }
    this.firstPick = -1;
    this.secondPick = -1;

    if (this.roundMatchedPairs >= PAIRS_PER_ROUND || this.turnsLeft <= 0 || this.timeLeftSec <= 0) {
      return this.advanceRoundOrFinish();
    }
    this.lockState = "idle";
    return { event: "continue_round", roundIndex: this.roundIndex };
  }

  advanceRoundOrFinish() {
    if (this.roundIndex + 1 < TOTAL_ROUNDS) {
      this._initRound(this.roundIndex + 1);
      return { event: "next_round", roundIndex: this.roundIndex };
    }
    this.finished = true;
    this.lockState = "finished";
    return {
      event: "game_finished",
      settlement: this.getSettlement(),
    };
  }

  tickTimer(dtSec) {
    if (this.finished) return null;
    this.elapsedSec += dtSec;
    if (this.lockState === "round_clear_pause") return null;
    this.timeLeftSec = Math.max(0, this.timeLeftSec - dtSec);
    if (this.timeLeftSec <= 0) {
      return this.advanceRoundOrFinish();
    }
    return null;
  }

  getSettlement(completed = true) {
    return computeSettlement(this.totalMatchedPairs, Math.max(12, this.elapsedSec), completed);
  }
}

/**
 * 同源策略自动推演函数（供万局蒙特卡洛与无头浏览器 100 局同种子一致性核验调用）
 * @param {number} seed - 局种子（决定三轮洗牌；策略随机决策使用派生独立 PRNG，保证两策略面对完全一致的牌局）
 * @param {"random"|"memory"} policy - "random": 均匀随机盲翻; "memory": 记忆已知牌优先配对
 */
function simulateSingleGame(seed, policy = "memory") {
  const session = new ShellPostSession(seed);
  const policyRng = mulberry32(((Number(seed) >>> 0) ^ 0x9e3779b9) >>> 0);
  let totalTurnsUsed = 0;
  let simDurationSec = 0;

  while (!session.finished) {
    const known = new Map(); // cardIndex -> stampId (仅当前轮记忆)

    while (!session.finished) {
      const rBefore = session.roundIndex;
      const unmatched = session.cards.filter((c) => !c.matched).map((c) => c.index);
      if (unmatched.length < 2 || session.turnsLeft <= 0) {
        session.advanceRoundOrFinish();
        break;
      }

      let pick1 = -1;
      let pick2 = -1;

      if (policy === "random") {
        const i1 = Math.floor(policyRng() * unmatched.length);
        pick1 = unmatched[i1];
        const rem = unmatched.filter((idx) => idx !== pick1);
        const i2 = Math.floor(policyRng() * rem.length);
        pick2 = rem[i2];
      } else {
        // 1) 检查记忆中是否已凑齐一对未消除同图案贝壳
        const byStamp = new Map();
        for (const idx of unmatched) {
          if (known.has(idx)) {
            const sid = known.get(idx);
            if (byStamp.has(sid)) {
              pick1 = byStamp.get(sid);
              pick2 = idx;
              break;
            }
            byStamp.set(sid, idx);
          }
        }

        if (pick1 !== -1 && pick2 !== -1) {
          session.pickCard(pick1);
          const res2 = session.pickCard(pick2);
          totalTurnsUsed += 1;
          simDurationSec += 2.1;
          if (res2.roundDone) {
            session.advanceRoundOrFinish();
            break;
          }
          continue;
        }

        // 2) 先翻一张未知牌探索
        const unknowns = unmatched.filter((idx) => !known.has(idx));
        const pool1 = unknowns.length > 0 ? unknowns : unmatched;
        pick1 = pool1[Math.floor(policyRng() * pool1.length)];

        const res1 = session.pickCard(pick1);
        known.set(pick1, res1.stampId);

        // 3) 看到第一张图案后，检查记忆里是否已有它的另一半！
        let knownMate = -1;
        for (const idx of unmatched) {
          if (idx !== pick1 && known.get(idx) === res1.stampId) {
            knownMate = idx;
            break;
          }
        }

        if (knownMate !== -1) {
          pick2 = knownMate;
        } else {
          const unknowns2 = unmatched.filter((idx) => idx !== pick1 && !known.has(idx));
          const pool2 = unknowns2.length > 0 ? unknowns2 : unmatched.filter((idx) => idx !== pick1);
          pick2 = pool2[Math.floor(policyRng() * pool2.length)];
        }

        const res2 = session.pickCard(pick2);
        known.set(pick2, session.cards[pick2].stampId);
        totalTurnsUsed += 1;

        if (res2.phase === "match") {
          simDurationSec += 2.2;
          if (res2.roundDone) {
            session.advanceRoundOrFinish();
            break;
          }
        } else {
          simDurationSec += 2.7;
          const stepOut = session.finishResolveTurn();
          if (stepOut.event !== "continue_round" || session.roundIndex !== rBefore) {
            break;
          }
        }
        continue;
      }

      // 执行 random 策略的两步翻牌
      session.pickCard(pick1);
      const res2 = session.pickCard(pick2);
      totalTurnsUsed += 1;
      if (res2.phase === "match") {
        simDurationSec += 2.2;
        if (res2.roundDone) {
          session.advanceRoundOrFinish();
          break;
        }
      } else {
        simDurationSec += 2.7;
        const stepOut = session.finishResolveTurn();
        if (stepOut.event !== "continue_round" || session.roundIndex !== rBefore) {
          break;
        }
      }
    }
  }

  session.elapsedSec = simDurationSec;
  return {
    seed: session.seed,
    policy,
    turnsUsed: totalTurnsUsed,
    ...session.getSettlement(true),
  };
}

module.exports = Object.assign(module.exports || {}, {
  GAME_ID,
  GAME_VERSION,
  GAME_TITLE,
  STICKER_ID,
  TOTAL_ROUNDS,
  PAIRS_PER_ROUND,
  MAX_TURNS_PER_ROUND,
  ROUND_TIME_SEC,
  ROUND_THEMES,
  STAMP_TYPES,
  mulberry32,
  shuffleDeck,
  computeSettlement,
  ShellPostSession,
  simulateSingleGame
});
