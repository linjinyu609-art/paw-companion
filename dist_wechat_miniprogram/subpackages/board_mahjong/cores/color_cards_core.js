"use strict";
/**
 * game_core.mjs
 * 《小窝茶会·彩爪接龙牌 paw_color_cards》确定性核心规则、同点连打机制与三档萌娘 AI 同源模拟器
 * - 68 张吉卜力水彩圆角萌牌：
 *   * 4 花色（0:🌸樱粉花瓣, 1:🍃青茗茶芽, 2:🌙海盐蓝月, 3:⭐蜜桃暖星）× 点数 1..7 各 2 张 = 56 张
 *   * 4 花色 × 点数 8（🫖茶歇连奏牌：打出后立即额外再行动一回合！）各 2 张 = 8 张
 *   * 4 张 🐾彩虹万能肉垫牌（任何时候可出，并指定新的桌面花色 0..3）
 * - 核心策略点（同点数多张连打 Combo Dump）：
 *   * 首张牌与桌面顶牌同花色或同点数即可合法带出手中任意多张相同点数的牌（对子/三连/四连），
 *     并以最后压顶那张牌的花色作为新桌面引导花色！
 * - 零涉赌、零倒计时催促、零死锁（上限 80 步手牌少者胜，全程 0 死局）。
 */

const GAME_ID = "paw_color_cards";
const GAME_VERSION = "1.0.0";
const GAME_TITLE = "小窝茶会·彩爪接龙牌";
const STICKER_ID = "sticker_tea_party_color_cards";

const INITIAL_HAND_SIZE = 7;
const ENCORE_RANK = 8;
const WILD_RANK = 9;
const MAX_PLIES = 80;

const SUITS = Object.freeze([
  {
    id: 0,
    code: "sakura",
    name: "樱粉花瓣",
    shortName: "樱粉",
    symbol: "🌸",
    color: "#db2777",
    ringColor: "#f472b6",
    tint: "#fdf2f8",
    spriteKey: "emblem_sakura",
  },
  {
    id: 1,
    code: "celadon",
    name: "青茗茶芽",
    shortName: "青茗",
    symbol: "🍃",
    color: "#0d9488",
    ringColor: "#2dd4bf",
    tint: "#f0fdfa",
    spriteKey: "emblem_celadon",
  },
  {
    id: 2,
    code: "moon",
    name: "海盐蓝月",
    shortName: "蓝月",
    symbol: "🌙",
    color: "#0284c7",
    ringColor: "#38bdf8",
    tint: "#f0f9ff",
    spriteKey: "emblem_moon",
  },
  {
    id: 3,
    code: "star",
    name: "蜜桃暖星",
    shortName: "暖星",
    symbol: "⭐",
    color: "#ea580c",
    ringColor: "#fb923c",
    tint: "#fff7ed",
    spriteKey: "emblem_star",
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

function createDeck68(rng) {
  const deck = [];
  let uid = 1;
  for (let suit = 0; suit < 4; suit++) {
    for (let rank = 1; rank <= 8; rank++) {
      for (let copy = 0; copy < 2; copy++) {
        deck.push({
          uid: uid++,
          suit,
          rank,
          isWild: false,
          isEncore: rank === ENCORE_RANK,
        });
      }
    }
  }
  for (let w = 0; w < 4; w++) {
    deck.push({
      uid: uid++,
      suit: -1,
      rank: WILD_RANK,
      isWild: true,
      isEncore: false,
    });
  }
  for (let i = deck.length - 1; i > 0; i--) {
    const j = Math.floor(rng() * (i + 1));
    const tmp = deck[i];
    deck[i] = deck[j];
    deck[j] = tmp;
  }
  return deck;
}

function isCardPlayableLead(card, activeSuit, activeRank) {
  if (!card) return false;
  if (card.isWild) return true;
  if (card.suit === activeSuit) return true;
  if (activeRank >= 1 && activeRank <= 8 && card.rank === activeRank) return true;
  return false;
}

function computeSettlement(
  won,
  playerRem,
  aiRem,
  comboDumpsCount,
  maxDumpSize,
  durationSec = 58.0,
  completed = true,
  resultId = ""
) {
  let coins = 12;
  if (won) {
    coins = Math.max(28, Math.min(45, 28 + aiRem * 2 + comboDumpsCount * 2));
  } else {
    coins = Math.max(8, Math.min(18, 18 - Math.min(10, playerRem)));
  }
  const score =
    (won ? 180 : 45) +
    Math.max(0, aiRem) * 18 +
    comboDumpsCount * 24 +
    Math.max(0, maxDumpSize - 1) * 15;
  const fish = won ? 2 : 1;
  const loveDelta = won ? 18 : 10;
  const unlockedStickerId = won ? STICKER_ID : null;

  const out = {
    gameId: GAME_ID,
    won: Boolean(won),
    cleared: Boolean(won),
    playerRemaining: playerRem,
    aiRemaining: aiRem,
    comboDumpsCount,
    maxDumpSize,
    score,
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

class ColorCardsSession {
  constructor(seed = 42, aiCharId = "whale") {
    this.reset(seed, aiCharId);
  }

  reset(seed = 42, aiCharId = "whale") {
    this.seed = Number(seed) >>> 0;
    this.rng = mulberry32(this.seed);
    this.aiCharId = ["whale", "cat", "fox"].includes(aiCharId) ? aiCharId : "whale";

    const deck = createDeck68(this.rng);
    this.playerHand = deck.splice(0, INITIAL_HAND_SIZE);
    this.aiHand = deck.splice(0, INITIAL_HAND_SIZE);

    // 选一张普通数字起始牌 (1..7) 作为茶盘首张翻开牌
    let startIdx = deck.findIndex((c) => !c.isWild && c.rank <= 7);
    if (startIdx < 0) startIdx = 0;
    const firstCard = deck.splice(startIdx, 1)[0];

    this.drawPile = deck;
    this.discardPile = [firstCard];
    this.activeSuit = firstCard.suit;
    this.activeRank = firstCard.rank;

    this.turn = "player"; // "player" | "ai"
    this.plyCount = 0;
    this.finished = false;
    this.winner = null; // "player" | "ai"

    this.playerComboDumps = 0;
    this.playerMaxDump = 1;
    this.playerLastDrySuit = -1; // 供高手档雪团记牌推断玩家缺哪门花色
    this.lastAction = null;

    this._sortHand(this.playerHand);
    return this;
  }

  _sortHand(hand) {
    hand.sort((a, b) => {
      if (a.isWild !== b.isWild) return a.isWild ? 1 : -1;
      if (a.rank !== b.rank) return a.rank - b.rank;
      return a.suit - b.suit;
    });
  }

  getTopDiscard() {
    return this.discardPile[this.discardPile.length - 1];
  }

  getPlayableLeads(who = "player") {
    const hand = who === "player" ? this.playerHand : this.aiHand;
    return hand.filter((c) => isCardPlayableLead(c, this.activeSuit, this.activeRank));
  }

  getSameRankGroup(who, rank) {
    const hand = who === "player" ? this.playerHand : this.aiHand;
    return hand.filter((c) => !c.isWild && c.rank === rank);
  }

  _drawOneFromDeck() {
    if (this.drawPile.length === 0) {
      if (this.discardPile.length <= 1) return null;
      const top = this.discardPile.pop();
      const rest = this.discardPile.splice(0, this.discardPile.length);
      for (let i = rest.length - 1; i > 0; i--) {
        const j = Math.floor(this.rng() * (i + 1));
        const tmp = rest[i];
        rest[i] = rest[j];
        rest[j] = tmp;
      }
      this.drawPile = rest;
      this.discardPile = [top];
    }
    return this.drawPile.pop() || null;
  }

  /**
   * 执行一次出牌（单张或同点数多张连打！）
   * @param {"player"|"ai"} who
   * @param {number[]} cardUids - 按落牌顺序排列的 uid 数组；首张必须合法，其余必须与首张同点数；最后一张决定新桌面花色！
   * @param {number} wildSuit - 若打出彩虹万能肉垫牌，指定的新花色 0..3
   */
  playTurnCards(who, cardUids, wildSuit = 0) {
    if (this.finished || this.turn !== who || !Array.isArray(cardUids) || cardUids.length === 0) {
      return { accepted: false };
    }
    const hand = who === "player" ? this.playerHand : this.aiHand;
    const picked = [];
    for (const uid of cardUids) {
      const found = hand.find((c) => c.uid === uid);
      if (!found || picked.some((p) => p.uid === uid)) {
        return { accepted: false, reason: "card_not_in_hand" };
      }
      picked.push(found);
    }

    const lead = picked[0];
    if (!isCardPlayableLead(lead, this.activeSuit, this.activeRank)) {
      return { accepted: false, reason: "lead_not_playable" };
    }
    if (lead.isWild && picked.length > 1) {
      return { accepted: false, reason: "wild_must_play_single" };
    }
    for (let i = 1; i < picked.length; i++) {
      if (picked[i].isWild || picked[i].rank !== lead.rank) {
        return { accepted: false, reason: "combo_rank_mismatch" };
      }
    }

    // 从手牌移除并压入弃牌堆
    for (const c of picked) {
      const idx = hand.findIndex((h) => h.uid === c.uid);
      if (idx >= 0) hand.splice(idx, 1);
      this.discardPile.push(c);
    }
    if (who === "player") {
      this._sortHand(this.playerHand);
      if (picked.length >= 2) {
        this.playerComboDumps += 1;
        if (picked.length > this.playerMaxDump) this.playerMaxDump = picked.length;
      }
    }

    const topPlayed = picked[picked.length - 1];
    if (lead.isWild) {
      this.activeSuit = [0, 1, 2, 3].includes(wildSuit) ? wildSuit : 0;
      this.activeRank = 0;
    } else {
      this.activeSuit = topPlayed.suit;
      this.activeRank = topPlayed.rank;
    }

    this.plyCount += 1;
    const encoreExtraTurn = !lead.isWild && lead.rank === ENCORE_RANK && hand.length > 0;

    if (hand.length === 0) {
      this.finished = true;
      this.winner = who;
    } else if (this.plyCount >= MAX_PLIES) {
      this.finished = true;
      this.winner = this.playerHand.length <= this.aiHand.length ? "player" : "ai";
    } else if (!encoreExtraTurn) {
      this.turn = who === "player" ? "ai" : "player";
    }

    this.lastAction = {
      type: "play",
      who,
      cards: picked,
      activeSuit: this.activeSuit,
      activeRank: this.activeRank,
      encoreExtraTurn,
    };

    return {
      accepted: true,
      who,
      playedCount: picked.length,
      topCard: topPlayed,
      activeSuit: this.activeSuit,
      activeRank: this.activeRank,
      encoreExtraTurn,
      nextTurn: this.turn,
      finished: this.finished,
      winner: this.winner,
    };
  }

  /**
   * 摸一张牌（若 autoPlayMode !== "none" 且摸到的牌可直接接上，按策略可当场打出）
   */
  drawTurnCard(who, autoPlayMode = "none", rng = this.rng) {
    if (this.finished || this.turn !== who) return { accepted: false };
    const hand = who === "player" ? this.playerHand : this.aiHand;

    if (who === "player" && this.getPlayableLeads("player").length === 0) {
      this.playerLastDrySuit = this.activeSuit;
    }

    const drawn = this._drawOneFromDeck();
    if (drawn) {
      hand.push(drawn);
      if (who === "player") this._sortHand(this.playerHand);
    }

    this.plyCount += 1;

    // 检查是否当场即摸即打
    if (drawn && autoPlayMode !== "none" && isCardPlayableLead(drawn, this.activeSuit, this.activeRank)) {
      if (autoPlayMode === "smart") {
        const smartAct = chooseHeuristicAction(this, who, rng);
        if (smartAct && smartAct.type === "play") {
          this.plyCount -= 1; // 避免重复计步
          const playRes = this.playTurnCards(who, smartAct.uids, smartAct.wildSuit);
          return { accepted: true, drawnCard: drawn, playedImmediately: true, playRes };
        }
      } else if (autoPlayMode === "single_50" && rng() < 0.5) {
        this.plyCount -= 1;
        const wSuit = drawn.isWild ? Math.floor(rng() * 4) : 0;
        const playRes = this.playTurnCards(who, [drawn.uid], wSuit);
        return { accepted: true, drawnCard: drawn, playedImmediately: true, playRes };
      }
    }

    if (this.plyCount >= MAX_PLIES || (!drawn && this.getPlayableLeads(who === "player" ? "ai" : "player").length === 0)) {
      this.finished = true;
      this.winner = this.playerHand.length <= this.aiHand.length ? "player" : "ai";
    } else {
      this.turn = who === "player" ? "ai" : "player";
    }

    this.lastAction = { type: "draw", who, drawnCard: drawn };
    return {
      accepted: true,
      drawnCard: drawn,
      playedImmediately: false,
      nextTurn: this.turn,
      finished: this.finished,
      winner: this.winner,
    };
  }

  playAiStep() {
    if (this.finished || this.turn !== "ai") return { accepted: false };
    const act = chooseCompanionAiAction(this, this.aiCharId, this.rng);
    if (act.type === "play") {
      return this.playTurnCards("ai", act.uids, act.wildSuit);
    }
    return this.drawTurnCard("ai", this.aiCharId === "whale" ? "none" : "smart", this.rng);
  }

  getSettlement(durationSec = 58.0, completed = true, resultId = "") {
    return computeSettlement(
      this.winner === "player",
      this.playerHand.length,
      this.aiHand.length,
      this.playerComboDumps,
      this.playerMaxDump,
      durationSec,
      completed,
      resultId
    );
  }
}

function countSuitsInHand(hand, excludeUids = new Set()) {
  const counts = [0, 0, 0, 0];
  for (const c of hand) {
    if (!c.isWild && !excludeUids.has(c.uid)) {
      counts[c.suit] += 1;
    }
  }
  return counts;
}

/**
 * 启发式同点连打 + 控色 + 连奏串联决策器（供蒙特卡洛技术玩家与 UI 智能推荐共用）
 */
function chooseHeuristicAction(session, who = "player", rng = Math.random, avoidSuit = -1) {
  const hand = who === "player" ? session.playerHand : session.aiHand;
  const leads = session.getPlayableLeads(who);
  if (leads.length === 0) {
    return { type: "draw" };
  }

  const nonWildLeads = leads.filter((c) => !c.isWild);
  // 留存彩虹万能肉垫牌收尾（除非没有普通合法牌，或手牌只剩 <=2 张可直接冲刺收官）
  if (nonWildLeads.length > 0) {
    let bestPlan = null;
    let bestScore = -Infinity;

    // 按点数聚合可带出的连打组合
    const seenRanks = new Set();
    for (const lead of nonWildLeads) {
      // 同一点数中，既可以单张 lead 起手，也可以把同点数全部带上！
      const sameRank = hand.filter((c) => !c.isWild && c.rank === lead.rank);
      if (seenRanks.has(lead.rank) && lead.suit !== session.activeSuit) {
        // 已评估过该点数（注意首张必须是自身合法的 lead！）
      }
      seenRanks.add(lead.rank);

      // 构造把全部 sameRank 一并甩出的排列：首张必须是合法的 lead，末张（顶牌）尝试每种可选花色以引导最有利花色！
      if (sameRank.length === 1) {
        const excl = new Set([lead.uid]);
        const remSuits = countSuitsInHand(hand, excl);
        let sc = 24 + remSuits[lead.suit] * 10 + (lead.rank === ENCORE_RANK ? 28 : 0);
        if (lead.suit === avoidSuit) sc += 7; // 高手雪团偏好切到玩家缺的花色
        if (hand.length === 1) sc += 500;
        if (sc > bestScore) {
          bestScore = sc;
          bestPlan = { type: "play", uids: [lead.uid], wildSuit: 0 };
        }
      } else {
        const excl = new Set(sameRank.map((c) => c.uid));
        const remSuits = countSuitsInHand(hand, excl);
        for (const topCand of sameRank) {
          // 若总共 >=2 张，首张需要是合法 lead 且首张 !== topCand（除非所有合法 lead 就是 topCand 自己）
          const validFirsts = sameRank.filter(
            (c) => isCardPlayableLead(c, session.activeSuit, session.activeRank) && c.uid !== topCand.uid
          );
          let ordered = null;
          if (validFirsts.length > 0) {
            const first = validFirsts[0];
            const mids = sameRank.filter((c) => c.uid !== first.uid && c.uid !== topCand.uid);
            ordered = [first, ...mids, topCand];
          } else if (isCardPlayableLead(topCand, session.activeSuit, session.activeRank) && sameRank.length === 1) {
            ordered = [topCand];
          }
          if (!ordered) continue;

          let sc =
            ordered.length * 32 +
            remSuits[topCand.suit] * 11 +
            (lead.rank === ENCORE_RANK ? 32 : 0) +
            (ordered.length === hand.length ? 600 : 0);
          if (topCand.suit === avoidSuit) sc += 8;
          if (sc > bestScore) {
            bestScore = sc;
            bestPlan = { type: "play", uids: ordered.map((c) => c.uid), wildSuit: 0 };
          }
        }
        // 兜底：若唯一合法 lead 只能排第一张（例如只有 1 张同色匹配，另一张同点异色排顶牌）
        const legalFirst = sameRank.find((c) => isCardPlayableLead(c, session.activeSuit, session.activeRank));
        if (legalFirst) {
          const others = sameRank.filter((c) => c.uid !== legalFirst.uid);
          // 选 others 中剩余花色最多的放最后一张
          others.sort((a, b) => remSuits[a.suit] - remSuits[b.suit]);
          const ord2 = [legalFirst, ...others];
          const topC = ord2[ord2.length - 1];
          let sc2 =
            ord2.length * 32 +
            remSuits[topC.suit] * 11 +
            (lead.rank === ENCORE_RANK ? 32 : 0) +
            (ord2.length === hand.length ? 600 : 0);
          if (sc2 > bestScore) {
            bestScore = sc2;
            bestPlan = { type: "play", uids: ord2.map((c) => c.uid), wildSuit: 0 };
          }
        }
      }
    }
    if (bestPlan) return bestPlan;
  }

  // 出彩虹万能肉垫牌：选手中牌数最多的花色
  const wildCard = leads.find((c) => c.isWild) || leads[0];
  const suitCounts = countSuitsInHand(hand, new Set([wildCard.uid]));
  let bestSuit = 0;
  let bestCnt = -1;
  for (let s = 0; s < 4; s++) {
    const val = suitCounts[s] + (s === avoidSuit ? 0.6 : 0) + rng() * 0.05;
    if (val > bestCnt) {
      bestCnt = val;
      bestSuit = s;
    }
  }
  return { type: "play", uids: [wildCard.uid], wildSuit: bestSuit };
}

/**
 * 三角色陪玩 AI 策略
 * - whale (汐汐·悠闲陪玩档): 单张随性出牌（偶尔礼让不甩多张，新手极易体验连打反超乐趣）
 * - cat   (奶橘·机灵对弈档): 72% 概率使用连打与控色，28% 随性单出
 * - fox   (雪团·茶会高手档): 100% 连打控色 + 记忆玩家上次断牌花色针对性控盘
 */
function chooseCompanionAiAction(session, charId = "whale", rng = Math.random) {
  const leads = session.getPlayableLeads("ai");
  if (leads.length === 0) return { type: "draw" };

  if (charId === "whale") {
    // 优先打普通单张，保留或随性打万能牌
    const nonWilds = leads.filter((c) => !c.isWild);
    const pool = nonWilds.length > 0 ? nonWilds : leads;
    const chosen = pool[Math.floor(rng() * pool.length)];
    return {
      type: "play",
      uids: [chosen.uid],
      wildSuit: Math.floor(rng() * 4),
    };
  }

  if (charId === "cat") {
    if (rng() < 0.72) {
      return chooseHeuristicAction(session, "ai", rng, -1);
    }
    const chosen = leads[Math.floor(rng() * leads.length)];
    return { type: "play", uids: [chosen.uid], wildSuit: Math.floor(rng() * 4) };
  }

  return chooseHeuristicAction(session, "ai", rng, session.playerLastDrySuit);
}

/**
 * 同源单局自动对局模拟（供万局蒙特卡洛与无头浏览器 100 组共享种子一致性核验调用）
 * @param {number} seed
 * @param {"random_single"|"combo_heuristic"} playerPolicy
 * @param {"whale"|"cat"|"fox"} aiCharId
 */
function simulateSingleGame(seed, playerPolicy = "combo_heuristic", aiCharId = "whale") {
  const session = new ColorCardsSession(seed, aiCharId);
  const playerRng = mulberry32(((Number(seed) >>> 0) ^ 0x27d4eb2f) >>> 0);
  let loopGuard = 0;

  while (!session.finished && loopGuard < 200) {
    loopGuard++;
    if (session.turn === "player") {
      if (playerPolicy === "random_single") {
        const leads = session.getPlayableLeads("player");
        if (leads.length === 0) {
          session.drawTurnCard("player", "single_50", playerRng);
        } else {
          const pick = leads[Math.floor(playerRng() * leads.length)];
          const wSuit = pick.isWild ? Math.floor(playerRng() * 4) : 0;
          session.playTurnCards("player", [pick.uid], wSuit);
        }
      } else {
        const act = chooseHeuristicAction(session, "player", playerRng, -1);
        if (act.type === "draw") {
          session.drawTurnCard("player", "smart", playerRng);
        } else {
          session.playTurnCards("player", act.uids, act.wildSuit);
        }
      }
    } else {
      session.playAiStep();
    }
  }

  const deadlocked = !session.finished;
  const dur = Number((25 + session.plyCount * 1.45).toFixed(1));
  return {
    seed: session.seed,
    playerPolicy,
    aiCharId,
    plyCount: session.plyCount,
    deadlocked,
    ...session.getSettlement(dur, true),
  };
}

module.exports = Object.assign(module.exports || {}, {
  GAME_ID,
  GAME_VERSION,
  GAME_TITLE,
  STICKER_ID,
  INITIAL_HAND_SIZE,
  ENCORE_RANK,
  WILD_RANK,
  MAX_PLIES,
  SUITS,
  mulberry32,
  createDeck68,
  isCardPlayableLead,
  computeSettlement,
  ColorCardsSession,
  chooseHeuristicAction,
  chooseCompanionAiAction,
  simulateSingleGame
});
