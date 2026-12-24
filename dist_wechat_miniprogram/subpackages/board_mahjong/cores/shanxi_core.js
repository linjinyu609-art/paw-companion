"use strict";
/**
 * paw_shanxi_koudian/game_core.mjs
 * 《晋韵萌爪·山西硬扣点》无 DOM 纯函数四人状态机、必报听死听防呆、点数门槛计分与三萌娘 AI
 * - 正宗山西太原/晋中 136 张无耗子硬扣点 (万/筒/条 1..9 + 东南西北中发白，UIDs 0..135)
 * - 无任何赖子/耗子，不可吃牌，可碰、直杠、巴杠(两阶段抢杠窗口)、暗杠
 * - 严格必报听制 + 死听防呆：
 *   1. 未报听者一律不可胡牌 (unbaoting_wins === 0)
 *   2. 仅当打出候选舍牌后结构听口中至少含 1 种 >= 3 点的可胡牌时，才允许声明报听 (dead_1_2_only_baoting === 0)
 *   3. 报听落定后锁定 13 张基型与听口集合：摸入非胡牌自动摸切；仅在不改变完整结构听口与胡法倍率签名且有补牌时允许暗杠
 * - 点数门槛与正宗零和计分：
 *   - 1~2 点禁胡 (pts_1_2_wins === 0)
 *   - 3~5 点仅限自摸 (pts_3_5_discard_wins === 0)
 *   - 6~9 点与风字 10 点可捉铳点炮亦可自摸
 *   - 单份分 S = P(t) * M_番倍 (平胡x1, 清一色x2, 一条龙x2, 七小对x2, 豪华七小对/复合x4)
 *   - 自摸三家各付 S；捉铳若放铳者未报听则放铳者一家包三家 (独付 3S)，已报听摸切点炮则三家各付 S
 */

const { mulberry32, typeToSuit, tileName, getKoudianPoints, getKoudianPermission, createShuffledWall, sortHandUids, countsFromUids, } = require("./mahjong_tiles.js");

const { canWinStandardCounts, canWinSevenPairsCounts, canWinPureStraightCounts, isPureFlushCounts, countRoots, computeShanten, getStructuralWaits, canLockedConcealedKong, } = require("./mahjong_solver.js");

const { transferTeaPoints, assertMahjongInvariants, } = require("./mahjong_invariants.js");

const TOTAL_SHANXI_TILES = 136;

const SEAT_COMPANIONS = Object.freeze([
  {
    seat: 0,
    wind: "南",
    id: "player",
    name: "你",
    avatar: "🐾",
    accent: "#fbbf24",
    styleLabel: "晋韵茶友",
  },
  {
    seat: 1,
    wind: "东",
    id: "cat",
    name: "奶橘",
    avatar: "🐱",
    accent: "#fb923c",
    styleLabel: "专做风字大点快报听",
    quotes: {
      peng: "碰！10点大风字入袋喵~",
      kong: "开杠收茶点咯喵！",
      baoting: "🔔报听啦！大点等着捉铳喵~",
      hu: "胡啦！高点硬扣点真过瘾喵✨",
    },
  },
  {
    seat: 2,
    wind: "北",
    id: "fox",
    name: "雪团",
    avatar: "🦊",
    accent: "#e879f9",
    styleLabel: "扣住6-10点生张防包胡",
    quotes: {
      peng: "碰牌理顺，先看清局势~",
      kong: "稳稳开杠补张~",
      baoting: "🔔雪团报听咯，小心6点以上生张~",
      hu: "精准扣点算准啦，承让✨",
    },
  },
  {
    seat: 3,
    wind: "西",
    id: "whale",
    name: "汐汐",
    avatar: "🐳",
    accent: "#38bdf8",
    styleLabel: "温和新手友好陪练",
    quotes: {
      peng: "啵啵~ 碰一对热茶牌！",
      kong: "哇，凑齐四张开杠啦~",
      baoting: "🔔汐汐也报听试试运气咯~",
      hu: "耶~ 汐汐报听胡牌喝红枣茶咯✨",
    },
  },
]);

/**
 * 评估山西硬扣点 13 张暗手 + 副露 + 胡牌张 winTileType 的点数、番倍与合法性
 */
function evaluateKoudianWin(concealedUids13, melds, winTileType, isSelfDraw = true) {
  const perm = getKoudianPermission(winTileType);
  // 硬红线 1: 1、2 点禁胡
  if (!perm.canSelfDraw) return null;
  // 硬红线 2: 3、4、5 点严禁捉铳点炮
  if (!isSelfDraw && !perm.canDiscardWin) return null;

  const counts14 = countsFromUids(concealedUids13, new Int8Array(34));
  counts14[winTileType]++;

  const is7Pairs = canWinSevenPairsCounts(counts14, melds.length);
  const isStd = canWinStandardCounts(counts14, melds.length);
  if (!is7Pairs && !isStd) return null;

  const isFlush = isPureFlushCounts(counts14, melds);
  const roots = countRoots(counts14, melds);

  let bestMult = 1;
  let bestTags = [{ name: "平胡", mult: 1 }];

  // 路线 A: 七小对 / 豪华七小对
  if (is7Pairs) {
    if (roots >= 1) {
      bestMult = 4;
      bestTags = [{ name: "豪华七小对", mult: 4 }];
    } else if (isFlush) {
      bestMult = 4;
      bestTags = [{ name: "清一色七小对", mult: 4 }];
    } else {
      bestMult = 2;
      bestTags = [{ name: "七小对", mult: 2 }];
    }
  }

  // 路线 B: 标准 4 面子 + 1 将 (含一条龙、清一色)
  if (isStd) {
    const isStraight = canWinPureStraightCounts(counts14, melds.length);
    let mStd = 1;
    const tStd = [];
    if (isFlush && isStraight) {
      mStd = 4;
      tStd.push({ name: "清一色一条龙", mult: 4 });
    } else if (isFlush) {
      mStd = 2;
      tStd.push({ name: "清一色", mult: 2 });
    } else if (isStraight) {
      mStd = 2;
      tStd.push({ name: "一条龙", mult: 2 });
    } else {
      tStd.push({ name: "平胡", mult: 1 });
    }
    if (mStd > bestMult) {
      bestMult = mStd;
      bestTags = tStd;
    }
  }

  const singleShare = perm.points * bestMult;
  return {
    tileType: winTileType,
    tileName: tileName(winTileType),
    points: perm.points,
    multiplier: bestMult,
    singleShare,
    totalGain: singleShare * 3,
    canSelfDraw: perm.canSelfDraw,
    canDiscardWin: perm.canDiscardWin,
    tags: bestTags,
    summaryText: `${tileName(winTileType)}(${perm.points}点) · ${bestTags.map((t) => `${t.name}×${t.mult}`).join(" ")}`,
  };
}

/**
 * 一次性预计算视角下全部 34 种牌的剩余未公开张数 (0..4)，避免内层循环重复扫描牌河
 */
function computeAllUnseenCounts(state, viewerSeat, out = new Int8Array(34)) {
  out.fill(4);
  const me = state.players[viewerSeat];
  for (let i = 0; i < me.hand.length; i++) {
    out[me.hand[i] >> 2]--;
  }
  for (let s = 0; s < 4; s++) {
    const p = state.players[s];
    for (let m = 0; m < p.melds.length; m++) {
      const uids = p.melds[m].uids;
      for (let u = 0; u < uids.length; u++) out[uids[u] >> 2]--;
    }
    for (let r = 0; r < p.river.length; r++) {
      out[p.river[r] >> 2]--;
    }
    for (let w = 0; w < p.selfDrawnWinUids.length; w++) {
      out[p.selfDrawnWinUids[w] >> 2]--;
    }
  }
  if (state.pendingDiscard) out[state.pendingDiscard.tileType]--;
  if (state.pendingKong) out[state.pendingKong.tileType]--;
  for (let t = 0; t < 34; t++) {
    if (out[t] < 0) out[t] = 0;
  }
  return out;
}

/**
 * 统计视角下某牌种剩余未公开张数 (0..4)
 */
function countUnseenTileCopies(state, viewerSeat, tileType) {
  const all = computeAllUnseenCounts(state, viewerSeat);
  return all[tileType];
}

/**
 * 构建 13 张态听口详情与报听合法性签名：
 * - 严格死听防呆：若 structuralWaits 全为 1/2 点禁胡牌 (validWinWaits.length === 0)，canBaoting 强制为 false！
 */
function inspectKoudianTenpai13(concealedUids13, melds, state = null, viewerSeat = 0, unseenArr = null) {
  const structuralWaits = getStructuralWaits(concealedUids13, melds, {
    maxTypes: 34,
    allowSevenPairs: true,
  });
  if (structuralWaits.length === 0) {
    return { isStructuralTenpai: false, canBaoting: false, structuralWaits: [], waitItems: [], signature: "" };
  }

  const unseen = unseenArr || (state ? computeAllUnseenCounts(state, viewerSeat) : null);
  const waitItems = [];
  let legalWinCount = 0;
  const sigParts = [];

  for (let i = 0; i < structuralWaits.length; i++) {
    const wt = structuralWaits[i];
    const perm = getKoudianPermission(wt);
    const evSelf = perm.canSelfDraw ? evaluateKoudianWin(concealedUids13, melds, wt, true) : null;
    const mult = evSelf ? evSelf.multiplier : 1;
    const remaining = unseen ? unseen[wt] : 4;
    if (perm.canSelfDraw) legalWinCount++;

    const modeTag = !perm.canSelfDraw
      ? "禁胡(1-2点)"
      : perm.canDiscardWin
      ? "可捉铳/自摸"
      : "仅自摸";

    waitItems.push({
      tileType: wt,
      tileName: tileName(wt),
      points: perm.points,
      canSelfDraw: perm.canSelfDraw,
      canDiscardWin: perm.canDiscardWin,
      multiplier: mult,
      singleShare: perm.canSelfDraw ? perm.points * mult : 0,
      modeTag,
      remaining,
    });
    sigParts.push(`${wt}:${perm.canSelfDraw ? 1 : 0}:${perm.canDiscardWin ? 1 : 0}:${mult}`);
  }

  return {
    isStructuralTenpai: true,
    canBaoting: legalWinCount >= 1, // 至少含 1 种 >= 3 点可胡牌才允许报听!
    structuralWaits,
    waitItems,
    signature: sigParts.join("|"),
  };
}

/**
 * 扫描当前 14 张手牌中所有可合法声明「报听」的候选舍牌及其听口雷达明细
 */
function getBaotingCandidates(state, seat = state.turnSeat) {
  const p = state.players[seat];
  if (p.isBaoting || state.phase !== "SELF_TURN" || state.turnSeat !== seat) {
    return [];
  }
  // O(1) 向听预筛：14 张态若向听数 > 0，则打出任何一张后 13 张态绝不可能成听！
  const counts14 = countsFromUids(p.hand, new Int8Array(34));
  if (computeShanten(counts14, p.melds.length, { maxTypes: 34 }) > 0) {
    return [];
  }

  const unseen = computeAllUnseenCounts(state, seat);
  const seenTypes = new Map();
  const candidates = [];
  for (let i = 0; i < p.hand.length; i++) {
    const uid = p.hand[i];
    const t = uid >> 2;
    if (seenTypes.has(t)) {
      const prev = seenTypes.get(t);
      if (prev) candidates.push({ ...prev, discardUid: uid });
      continue;
    }
    const rem13 = p.hand.filter((u) => u !== uid);
    const info = inspectKoudianTenpai13(rem13, p.melds, state, seat, unseen);
    if (info.canBaoting) {
      const item = {
        discardUid: uid,
        discardType: t,
        discardName: tileName(t),
        structuralWaits: info.structuralWaits,
        waitItems: info.waitItems,
        signature: info.signature,
      };
      seenTypes.set(t, item);
      candidates.push(item);
    } else {
      seenTypes.set(t, null);
    }
  }
  return candidates;
}

function createShanxiGame(options = {}) {
  const seed = (Number(options.seed) >>> 0) || 20261223;
  const dealerSeat = Number.isInteger(options.dealerSeat) ? (options.dealerSeat & 3) : 0;
  const rng = mulberry32(seed);
  const wall = createShuffledWall(TOTAL_SHANXI_TILES, rng);

  const players = Array.from({ length: 4 }, (_, seat) => ({
    seat,
    hand: [],
    melds: [],
    river: [],
    baotingRiverIndex: -1,
    selfDrawnWinUids: [],
    winHistory: [],
    isBaoting: false,
    lockedWaits: [],
    lockedSignature: "",
    bubbleText: "",
    bubbleExpireStep: 0,
  }));

  for (let round = 0; round < 13; round++) {
    for (let s = 0; s < 4; s++) {
      const seat = (dealerSeat + s) % 4;
      players[seat].hand.push(wall.pop());
    }
  }
  const firstDraw = wall.pop();
  players[dealerSeat].hand.push(firstDraw);

  for (let s = 0; s < 4; s++) {
    players[s].hand = sortHandUids(players[s].hand, -1);
  }

  const state = {
    gameId: "paw_shanxi_koudian",
    seed,
    stepCount: 0,
    phase: "SELF_TURN", // SELF_TURN | REACTION_WINDOW | ROB_KONG_WINDOW | ROUND_END
    dealerSeat,
    turnSeat: dealerSeat,
    lastDrawnUid: firstDraw,
    mustDiscardOnly: false,
    pendingDiscard: null, // { fromSeat, tileUid, tileType, wasAlreadyBaoting, declareBaotingInfo, eligibleMap, choices }
    pendingKong: null,    // { seat, meldIndex, tileType, tileUid, eligibleMap, choices }
    wall,
    players,
    scores: [0, 0, 0, 0],
    ledger: [],
    endReason: null,
    winnerSeats: [],
    ruleViolations: {
      unbaotingWins: 0,
      pts12Wins: 0,
      pts35DiscardWins: 0,
      dead12OnlyBaoting: 0,
    },
  };

  assertMahjongInvariants(state, TOTAL_SHANXI_TILES);
  return state;
}

function setBubble(state, seat, text) {
  state.players[seat].bubbleText = text;
  state.players[seat].bubbleExpireStep = state.stepCount + 6;
}

/**
 * 获取当前 SELF_TURN 座位合法动作：
 * - 未报听者绝不可胡牌！但可普通出牌、声明报听并出牌 (declareBaoting: true)、暗杠、巴杠
 * - 已报听者：可自摸胡 (>=3点)、不改听口与倍率签名的暗杠、自动摸切刚摸到的牌
 */
function getLegalSelfActions(state, seat = state.turnSeat) {
  if (state.phase !== "SELF_TURN" || seat !== state.turnSeat) {
    return { canHu: false, huEval: null, kongActions: [], baotingCandidates: [], legalDiscardUids: [] };
  }
  const p = state.players[seat];

  // 1. 合法普通舍牌列表
  let legalDiscardUids = [];
  if (p.isBaoting) {
    if (Number.isInteger(state.lastDrawnUid) && p.hand.includes(state.lastDrawnUid)) {
      legalDiscardUids = [state.lastDrawnUid];
    } else {
      legalDiscardUids = [p.hand[p.hand.length - 1]];
    }
  } else {
    legalDiscardUids = [...p.hand];
  }

  // 2. 自摸胡判定 (必须此前已完成报听 p.isBaoting === true 且非碰后直出回合)
  let canHu = false;
  let huEval = null;
  if (p.isBaoting && !state.mustDiscardOnly) {
    const winUid = Number.isInteger(state.lastDrawnUid) && p.hand.includes(state.lastDrawnUid)
      ? state.lastDrawnUid
      : p.hand[p.hand.length - 1];
    const winType = winUid >> 2;
    if (p.lockedWaits.includes(winType)) {
      const base13 = p.hand.filter((u) => u !== winUid);
      const ev = evaluateKoudianWin(base13, p.melds, winType, true);
      if (ev) {
        canHu = true;
        huEval = { ...ev, winUid, winType };
      }
    }
  }

  // 3. 报听候选舍牌 (仅未报听时可用，碰牌后亦可边打边报听!)
  const baotingCandidates = p.isBaoting ? [] : getBaotingCandidates(state, seat);

  // 4. 杠牌动作 (牌墙 > 0 且非碰后直出回合)
  const kongActions = [];
  if (!state.mustDiscardOnly && state.wall.length > 0) {
    const counts = countsFromUids(p.hand, new Int8Array(34));
    if (p.isBaoting) {
      if (Number.isInteger(state.lastDrawnUid)) {
        const drawnType = state.lastDrawnUid >> 2;
        if (
          counts[drawnType] === 4 &&
          canLockedConcealedKong({
            concealedUids14: p.hand,
            melds: p.melds,
            candidateType: drawnType,
            lockedWaits: p.lockedWaits,
            wallRemaining: state.wall.length,
            options: {
              maxTypes: 34,
              allowSevenPairs: true,
              extraValidator: (rem10, nextMelds) => {
                const postInfo = inspectKoudianTenpai13(rem10, nextMelds, null, seat);
                return postInfo.canBaoting && postInfo.signature === p.lockedSignature;
              },
            },
          })
        ) {
          kongActions.push({ kind: "CONCEALED_KONG", tileType: drawnType });
        }
      }
    } else {
      for (let t = 0; t < 34; t++) {
        if (counts[t] === 4) {
          kongActions.push({ kind: "CONCEALED_KONG", tileType: t });
        }
      }
      for (let mIdx = 0; mIdx < p.melds.length; mIdx++) {
        const m = p.melds[mIdx];
        if (m.kind === "peng" && counts[m.tileType] >= 1) {
          const uid = p.hand.find((u) => (u >> 2) === m.tileType);
          if (uid !== undefined) {
            kongActions.push({ kind: "ADDED_KONG", tileType: m.tileType, meldIndex: mIdx, tileUid: uid });
          }
        }
      }
    }
  }

  return { canHu, huEval, kongActions, baotingCandidates, legalDiscardUids };
}

function drawTileForSeat(state, seat) {
  if (state.wall.length === 0) {
    state.phase = "ROUND_END";
    state.endReason = "WALL_EXHAUSTED";
    return state;
  }
  const uid = state.wall.pop();
  const p = state.players[seat];
  p.hand.push(uid);
  if (!p.isBaoting) {
    p.hand = sortHandUids(p.hand, -1);
  }
  state.phase = "SELF_TURN";
  state.turnSeat = seat;
  state.lastDrawnUid = uid;
  state.mustDiscardOnly = false;
  return state;
}

function recordVerifiedWin(state, winnerSeat, winType, sourceUid, isSelfDraw, fromSeat, ev, isBaoThree) {
  const p = state.players[winnerSeat];
  const pts = getKoudianPoints(winType);
  if (!p.isBaoting) {
    state.ruleViolations.unbaotingWins++;
    throw new Error(`严重违规: 未报听座位 ${winnerSeat} 胡牌!`);
  }
  if (pts <= 2) {
    state.ruleViolations.pts12Wins++;
    throw new Error(`严重违规: 1-2点禁胡牌被胡 pts=${pts}`);
  }
  if (!isSelfDraw && pts <= 5) {
    state.ruleViolations.pts35DiscardWins++;
    throw new Error(`严重违规: 3-5点牌被捉铳点炮胡 pts=${pts}`);
  }

  p.winHistory.push({
    isSelfDraw,
    fromSeat,
    isBaoThree,
    tileType: winType,
    sourceUid,
    points: ev.points,
    multiplier: ev.multiplier,
    singleShare: ev.singleShare,
    totalGain: ev.totalGain,
    summaryText: ev.summaryText,
    step: state.stepCount,
  });
  if (SEAT_COMPANIONS[winnerSeat]?.quotes?.hu) {
    setBubble(state, winnerSeat, SEAT_COMPANIONS[winnerSeat].quotes.hu);
  }
}

/**
 * 执行 SELF_TURN 动作：
 * - { type: "SELF_HU" }
 * - { type: "CONCEALED_KONG", tileType }
 * - { type: "ADDED_KONG", tileType }
 * - { type: "DISCARD", tileUid, declareBaoting?: boolean }
 */
function applySelfAction(state, seat, action) {
  if (state.phase !== "SELF_TURN" || seat !== state.turnSeat) {
    throw new Error(`非座位 ${seat} 的出牌回合`);
  }
  const legal = getLegalSelfActions(state, seat);
  const p = state.players[seat];
  state.stepCount++;

  if (action.type === "SELF_HU") {
    if (!legal.canHu || !legal.huEval) {
      throw new Error(`座位 ${seat} 不满足硬扣点自摸条件`);
    }
    const { winUid, winType } = legal.huEval;
    const idx = p.hand.indexOf(winUid);
    p.hand.splice(idx, 1);
    p.selfDrawnWinUids.push(winUid);

    for (let opp = 0; opp < 4; opp++) {
      if (opp !== seat) {
        transferTeaPoints(state, opp, seat, legal.huEval.singleShare, "SELF_HU", {
          points: legal.huEval.points,
          multiplier: legal.huEval.multiplier,
        });
      }
    }
    recordVerifiedWin(state, seat, winType, winUid, true, seat, legal.huEval, false);
    state.lastDrawnUid = null;
    state.winnerSeats = [seat];
    state.phase = "ROUND_END";
    state.endReason = "SELF_DRAW_WIN";
    assertMahjongInvariants(state, TOTAL_SHANXI_TILES);
    return state;
  }

  if (action.type === "CONCEALED_KONG") {
    const ka = legal.kongActions.find((k) => k.kind === "CONCEALED_KONG" && k.tileType === action.tileType);
    if (!ka) throw new Error(`座位 ${seat} 非法暗杠`);

    const kongUids = [];
    const rest = [];
    for (let i = 0; i < p.hand.length; i++) {
      const u = p.hand[i];
      if ((u >> 2) === action.tileType && kongUids.length < 4) kongUids.push(u);
      else rest.push(u);
    }
    p.hand = sortHandUids(rest, -1);
    p.melds.push({ kind: "kong_concealed", tileType: action.tileType, uids: kongUids, fromSeat: seat });

    // 山西传统暗杠：三家各付 10 茶点分
    for (let opp = 0; opp < 4; opp++) {
      if (opp !== seat) transferTeaPoints(state, opp, seat, 10, "CONCEALED_KONG", { tileType: action.tileType });
    }
    if (SEAT_COMPANIONS[seat]?.quotes?.kong) setBubble(state, seat, SEAT_COMPANIONS[seat].quotes.kong);

    drawTileForSeat(state, seat);
    assertMahjongInvariants(state, TOTAL_SHANXI_TILES);
    return state;
  }

  if (action.type === "ADDED_KONG") {
    const ka = legal.kongActions.find((k) => k.kind === "ADDED_KONG" && k.tileType === action.tileType);
    if (!ka) throw new Error(`座位 ${seat} 非法巴杠`);

    const idx = p.hand.indexOf(ka.tileUid);
    p.hand.splice(idx, 1);

    // 抢杠检查：仅已报听且该牌 >= 6 点的对手才能抢杠捉铳
    const eligibleMap = {};
    let anyRobber = false;
    const perm = getKoudianPermission(ka.tileType);
    if (perm.canDiscardWin) {
      for (let step = 1; step <= 3; step++) {
        const opp = (seat + step) % 4;
        const op = state.players[opp];
        if (!op.isBaoting || !op.lockedWaits.includes(ka.tileType)) continue;
        const ev = evaluateKoudianWin(op.hand, op.melds, ka.tileType, false);
        if (ev) {
          eligibleMap[opp] = { canHu: true, huEval: ev };
          anyRobber = true;
        }
      }
    }

    state.pendingKong = {
      seat,
      meldIndex: ka.meldIndex,
      tileType: ka.tileType,
      tileUid: ka.tileUid,
      eligibleMap,
      choices: {},
    };

    if (anyRobber) {
      state.phase = "ROB_KONG_WINDOW";
      assertMahjongInvariants(state, TOTAL_SHANXI_TILES);
      return state;
    }

    commitAddedKongPhase2(state);
    assertMahjongInvariants(state, TOTAL_SHANXI_TILES);
    return state;
  }

  if (action.type === "DISCARD") {
    const uid = action.tileUid;
    if (!legal.legalDiscardUids.includes(uid)) {
      throw new Error(`座位 ${seat} 非法舍牌 uid=${uid}`);
    }
    const wasAlreadyBaoting = p.isBaoting;
    let declareBaotingInfo = null;

    if (action.declareBaoting) {
      if (p.isBaoting) throw new Error("已报听玩家不可重复报听");
      const cand = legal.baotingCandidates.find((c) => c.discardUid === uid);
      if (!cand) {
        state.ruleViolations.dead12OnlyBaoting++;
        throw new Error(`座位 ${seat} 试图以无 >=3点活口的死听牌报听!`);
      }
      declareBaotingInfo = cand;
    }

    const idx = p.hand.indexOf(uid);
    p.hand.splice(idx, 1);
    p.hand = sortHandUids(p.hand, -1);

    const tileType = uid >> 2;
    state.lastDrawnUid = null;
    state.mustDiscardOnly = false;

    openDiscardReactionWindow(state, seat, uid, tileType, wasAlreadyBaoting, declareBaotingInfo);
    assertMahjongInvariants(state, TOTAL_SHANXI_TILES);
    return state;
  }

  throw new Error(`未知动作类型: ${action?.type}`);
}

function commitAddedKongPhase2(state) {
  const pk = state.pendingKong;
  const p = state.players[pk.seat];
  const meld = p.melds[pk.meldIndex];
  meld.kind = "kong_added";
  meld.uids.push(pk.tileUid);
  state.pendingKong = null;

  // 明杠(巴杠)：三家各付 5 茶点分
  for (let opp = 0; opp < 4; opp++) {
    if (opp !== pk.seat) transferTeaPoints(state, opp, pk.seat, 5, "ADDED_KONG", { tileType: pk.tileType });
  }
  if (SEAT_COMPANIONS[pk.seat]?.quotes?.kong) setBubble(state, pk.seat, SEAT_COMPANIONS[pk.seat].quotes.kong);

  drawTileForSeat(state, pk.seat);
}

function submitRobKongResponse(state, seat, choice) {
  if (state.phase !== "ROB_KONG_WINDOW" || !state.pendingKong) {
    throw new Error("当前不在抢杠窗口");
  }
  const pk = state.pendingKong;
  if (!pk.eligibleMap[seat]) throw new Error(`座位 ${seat} 无抢杠资格`);
  if (choice !== "HU" && choice !== "PASS") throw new Error(`非法抢杠响应: ${choice}`);

  state.stepCount++;
  pk.choices[seat] = choice;

  const allAnswered = Object.keys(pk.eligibleMap).every((s) => pk.choices[s] !== undefined);
  if (!allAnswered) {
    assertMahjongInvariants(state, TOTAL_SHANXI_TILES);
    return state;
  }

  const winners = Object.keys(pk.eligibleMap)
    .map(Number)
    .filter((s) => pk.choices[s] === "HU")
    .sort((a, b) => ((a - pk.seat + 4) % 4) - ((b - pk.seat + 4) % 4));

  if (winners.length === 0) {
    commitAddedKongPhase2(state);
    assertMahjongInvariants(state, TOTAL_SHANXI_TILES);
    return state;
  }

  // 巴杠只有未报听者才能发起，故被抢杠按未报听放铳包三家结算！
  state.players[pk.seat].river.push(pk.tileUid);
  state.pendingKong = null;
  const w = winners[0]; // 按逆时针截胡或首家胡结算
  const ev = pk.eligibleMap[w].huEval;
  transferTeaPoints(state, pk.seat, w, ev.singleShare * 3, "ROB_KONG_BAO", {
    points: ev.points,
    multiplier: ev.multiplier,
  });
  recordVerifiedWin(state, w, pk.tileType, pk.tileUid, false, pk.seat, ev, true);
  state.winnerSeats = [w];
  state.phase = "ROUND_END";
  state.endReason = "ROB_KONG_WIN";
  assertMahjongInvariants(state, TOTAL_SHANXI_TILES);
  return state;
}

function finalizeBaotingLandingIfAny(state, fromSeat, declareBaotingInfo) {
  if (!declareBaotingInfo) return;
  const p = state.players[fromSeat];
  p.isBaoting = true;
  p.lockedWaits = [...declareBaotingInfo.structuralWaits];
  p.lockedSignature = declareBaotingInfo.signature;
  p.baotingRiverIndex = p.river.length - 1;
  if (SEAT_COMPANIONS[fromSeat]?.quotes?.baoting) {
    setBubble(state, fromSeat, SEAT_COMPANIONS[fromSeat].quotes.baoting);
  }
}

function openDiscardReactionWindow(state, fromSeat, tileUid, tileType, wasAlreadyBaoting, declareBaotingInfo) {
  const perm = getKoudianPermission(tileType);
  const eligibleMap = {};
  let anyEligible = false;

  for (let step = 1; step <= 3; step++) {
    const s = (fromSeat + step) % 4;
    const p = state.players[s];

    let canHu = false;
    let huEval = null;
    // 只有已报听且点数 >= 6 的牌才允许捉铳接炮！
    if (p.isBaoting && perm.canDiscardWin && p.lockedWaits.includes(tileType)) {
      const ev = evaluateKoudianWin(p.hand, p.melds, tileType, false);
      if (ev) {
        canHu = true;
        huEval = ev;
      }
    }

    let canKong = false;
    let canPeng = false;
    // 只有未报听者才能碰牌与直杠 (严禁吃牌!)
    if (!p.isBaoting) {
      let sameCount = 0;
      for (let i = 0; i < p.hand.length; i++) {
        if ((p.hand[i] >> 2) === tileType) sameCount++;
      }
      if (sameCount >= 2) canPeng = true;
      if (sameCount >= 3 && state.wall.length > 0) canKong = true;
    }

    if (canHu || canKong || canPeng) {
      eligibleMap[s] = { canHu, huEval, canKong, canPeng };
      anyEligible = true;
    }
  }

  if (!anyEligible) {
    state.players[fromSeat].river.push(tileUid);
    finalizeBaotingLandingIfAny(state, fromSeat, declareBaotingInfo);
    drawTileForSeat(state, (fromSeat + 1) % 4);
    return;
  }

  state.pendingDiscard = {
    fromSeat,
    tileUid,
    tileType,
    wasAlreadyBaoting,
    declareBaotingInfo,
    eligibleMap,
    choices: {},
  };
  state.phase = "REACTION_WINDOW";
}

function submitDiscardResponse(state, seat, choice) {
  if (state.phase !== "REACTION_WINDOW" || !state.pendingDiscard) {
    throw new Error("当前不在舍牌响应窗口");
  }
  const pd = state.pendingDiscard;
  const elig = pd.eligibleMap[seat];
  if (!elig) throw new Error(`座位 ${seat} 无响应资格`);
  if (
    (choice === "HU" && !elig.canHu) ||
    (choice === "KONG" && !elig.canKong) ||
    (choice === "PENG" && !elig.canPeng) ||
    !["HU", "KONG", "PENG", "PASS"].includes(choice)
  ) {
    throw new Error(`座位 ${seat} 响应不合法: ${choice}`);
  }

  state.stepCount++;
  pd.choices[seat] = choice;

  const allAnswered = Object.keys(pd.eligibleMap).every((s) => pd.choices[s] !== undefined);
  if (!allAnswered) {
    assertMahjongInvariants(state, TOTAL_SHANXI_TILES);
    return state;
  }

  const winners = Object.keys(pd.eligibleMap)
    .map(Number)
    .filter((s) => pd.choices[s] === "HU")
    .sort((a, b) => ((a - pd.fromSeat + 4) % 4) - ((b - pd.fromSeat + 4) % 4));

  if (winners.length > 0) {
    // 传统山西扣点按放铳者下家逆时针截胡 (首位胡家结算)，或零和清晰交付
    const w = winners[0];
    const ev = pd.eligibleMap[w].huEval;
    state.players[pd.fromSeat].river.push(pd.tileUid);
    state.pendingDiscard = null;

    const isBaoThree = !pd.wasAlreadyBaoting;
    if (isBaoThree) {
      // 未报听放铳包三家：放铳者独付 3S，其余两家 0
      transferTeaPoints(state, pd.fromSeat, w, ev.singleShare * 3, "DISCARD_HU_BAO", {
        points: ev.points,
        multiplier: ev.multiplier,
      });
    } else {
      // 已报听摸切放铳不包：三家各付 S
      for (let opp = 0; opp < 4; opp++) {
        if (opp !== w) {
          transferTeaPoints(state, opp, w, ev.singleShare, "DISCARD_HU_SHARED", {
            points: ev.points,
            multiplier: ev.multiplier,
          });
        }
      }
    }

    recordVerifiedWin(state, w, pd.tileType, pd.tileUid, false, pd.fromSeat, ev, isBaoThree);
    state.winnerSeats = [w];
    state.phase = "ROUND_END";
    state.endReason = isBaoThree ? "DISCARD_WIN_BAO" : "DISCARD_WIN_SHARED";
    assertMahjongInvariants(state, TOTAL_SHANXI_TILES);
    return state;
  }

  // 若无人胡牌且舍牌者声明了报听，此时报听安全落地生效 (即使被碰/直杠，其 13 张听牌手型依然成立!)
  const claimers = Object.keys(pd.eligibleMap)
    .map(Number)
    .filter((s) => pd.choices[s] === "KONG" || pd.choices[s] === "PENG")
    .sort((a, b) => ((a - pd.fromSeat + 4) % 4) - ((b - pd.fromSeat + 4) % 4));

  if (claimers.length > 0) {
    if (pd.declareBaotingInfo) {
      const fp = state.players[pd.fromSeat];
      fp.isBaoting = true;
      fp.lockedWaits = [...pd.declareBaotingInfo.structuralWaits];
      fp.lockedSignature = pd.declareBaotingInfo.signature;
      if (SEAT_COMPANIONS[pd.fromSeat]?.quotes?.baoting) {
        setBubble(state, pd.fromSeat, SEAT_COMPANIONS[pd.fromSeat].quotes.baoting);
      }
    }

    const cSeat = claimers[0];
    const cAct = pd.choices[cSeat];
    const cp = state.players[cSeat];
    state.pendingDiscard = null;

    if (cAct === "KONG") {
      const taken = [];
      const rest = [];
      for (let i = 0; i < cp.hand.length; i++) {
        const u = cp.hand[i];
        if ((u >> 2) === pd.tileType && taken.length < 3) taken.push(u);
        else rest.push(u);
      }
      cp.hand = sortHandUids(rest, -1);
      cp.melds.push({
        kind: "kong_direct",
        tileType: pd.tileType,
        uids: [...taken, pd.tileUid],
        fromSeat: pd.fromSeat,
      });

      // 直杠：未报听点杠包 15 茶点，已报听点杠三家各付 5 茶点
      if (!pd.wasAlreadyBaoting) {
        transferTeaPoints(state, pd.fromSeat, cSeat, 15, "DIRECT_KONG_BAO", { tileType: pd.tileType });
      } else {
        for (let opp = 0; opp < 4; opp++) {
          if (opp !== cSeat) transferTeaPoints(state, opp, cSeat, 5, "DIRECT_KONG_SHARED", { tileType: pd.tileType });
        }
      }
      if (SEAT_COMPANIONS[cSeat]?.quotes?.kong) setBubble(state, cSeat, SEAT_COMPANIONS[cSeat].quotes.kong);

      drawTileForSeat(state, cSeat);
      assertMahjongInvariants(state, TOTAL_SHANXI_TILES);
      return state;
    }

    if (cAct === "PENG") {
      const taken = [];
      const rest = [];
      for (let i = 0; i < cp.hand.length; i++) {
        const u = cp.hand[i];
        if ((u >> 2) === pd.tileType && taken.length < 2) taken.push(u);
        else rest.push(u);
      }
      cp.hand = sortHandUids(rest, -1);
      cp.melds.push({
        kind: "peng",
        tileType: pd.tileType,
        uids: [...taken, pd.tileUid],
        fromSeat: pd.fromSeat,
      });
      if (SEAT_COMPANIONS[cSeat]?.quotes?.peng) setBubble(state, cSeat, SEAT_COMPANIONS[cSeat].quotes.peng);

      state.phase = "SELF_TURN";
      state.turnSeat = cSeat;
      state.lastDrawnUid = null;
      state.mustDiscardOnly = true;
      assertMahjongInvariants(state, TOTAL_SHANXI_TILES);
      return state;
    }
  }

  // 全员 PASS
  state.players[pd.fromSeat].river.push(pd.tileUid);
  finalizeBaotingLandingIfAny(state, pd.fromSeat, pd.declareBaotingInfo);
  state.pendingDiscard = null;
  drawTileForSeat(state, (pd.fromSeat + 1) % 4);
  assertMahjongInvariants(state, TOTAL_SHANXI_TILES);
  return state;
}

// ==================== 山西硬扣点高点攻防启发式 AI 与随手乱打基线 ====================

function countBaotingOpponents(state, viewerSeat) {
  let cnt = 0;
  for (let s = 0; s < 4; s++) {
    if (s !== viewerSeat && state.players[s].isBaoting) cnt++;
  }
  return cnt;
}

function isGenbutsuToBaotingOpponents(state, viewerSeat, tileType) {
  // 检查该牌是否在所有已报听对手的牌河中出现过（或桌面已见 >= 3 张熟张）
  let appearedInBaotingRivers = true;
  let anyBt = false;
  for (let s = 0; s < 4; s++) {
    if (s === viewerSeat || !state.players[s].isBaoting) continue;
    anyBt = true;
    const hasInRiver = state.players[s].river.some((u) => (u >> 2) === tileType);
    if (!hasInRiver) appearedInBaotingRivers = false;
  }
  return anyBt && appearedInBaotingRivers;
}

function estimateKoudianDanger(state, viewerSeat, tileType, unseenArr = null) {
  const pts = getKoudianPoints(tileType);
  if (pts <= 5) return 0;

  const btOpps = countBaotingOpponents(state, viewerSeat);
  if (btOpps === 0) return 0.15 * (pts - 5);

  const unseen = unseenArr ? unseenArr[tileType] : countUnseenTileCopies(state, viewerSeat, tileType);
  if (unseen === 0) return 0.2;
  if (isGenbutsuToBaotingOpponents(state, viewerSeat, tileType)) return 0.35;

  const rank = tileType >= 27 ? 10 : (tileType % 9) + 1;
  const shapeFactor = tileType >= 27 ? (unseen >= 2 ? 1.55 : 0.85) : (rank >= 6 && rank <= 8 ? 1.5 : 1.15);
  return btOpps * (pts * 0.65) * shapeFactor * (0.55 + unseen * 0.25);
}

function scoreBaotingCandidate(state, seat, cand, policy) {
  // 评估候选报听口质量：>=6 点可捉铳剩余张权重 x4 (因为 3 家舍牌+自己摸牌都能胡!)，3~5 点仅自摸权重 x1.1
  let winPower = 0;
  for (const w of cand.waitItems) {
    if (!w.canSelfDraw || w.remaining <= 0) continue;
    const ways = w.canDiscardWin ? 3.8 : 1.05;
    winPower += w.remaining * ways * (w.points * w.multiplier);
  }
  const discardDanger = estimateKoudianDanger(state, seat, cand.discardType);
  const dangerWeight = policy === "fox" ? 4.8 : policy === "heuristic" ? 3.8 : 1.4;
  return winPower - discardDanger * dangerWeight;
}

function chooseAiSelfAction(state, seat, policy = "heuristic", rng = Math.random) {
  const legal = getLegalSelfActions(state, seat);
  const p = state.players[seat];

  if (policy === "sloppy_random") {
    // 随手基线：已报听有胡偶尔点胡(65%)；未报听偶尔随手点报听(35%)，其余随机丢牌（不会扣 6~10 点防包胡）
    if (legal.canHu && rng() < 0.65) {
      return { type: "SELF_HU" };
    }
    if (!p.isBaoting && legal.baotingCandidates.length > 0 && rng() < 0.35) {
      const c = legal.baotingCandidates[Math.floor(rng() * legal.baotingCandidates.length)];
      return { type: "DISCARD", tileUid: c.discardUid, declareBaoting: true };
    }
    const pick = legal.legalDiscardUids[Math.floor(rng() * legal.legalDiscardUids.length)];
    return { type: "DISCARD", tileUid: pick, declareBaoting: false };
  }

  // 1. 有自摸必胡
  if (legal.canHu) {
    return { type: "SELF_HU" };
  }

  // 2. 检查是否立即报听！
  if (!p.isBaoting && legal.baotingCandidates.length > 0) {
    let bestCand = null;
    let bestScore = -Infinity;
    for (const c of legal.baotingCandidates) {
      const sc = scoreBaotingCandidate(state, seat, c, policy);
      if (sc > bestScore) {
        bestScore = sc;
        bestCand = c;
      }
    }
    // 只要活口尚有剩余牌且报听宣言牌不是必爆大炮（或牌墙尚充裕），果断报听抢攻！
    if (bestCand && (bestScore > -18 || (policy === "cat" && bestScore > -36))) {
      // 汐汐温和新手陪练：有 26% 概率晚一手报听给玩家留出先手机会
      if (!(policy === "whale" && rng() < 0.26)) {
        return { type: "DISCARD", tileUid: bestCand.discardUid, declareBaoting: true };
      }
    }
  }

  // 3. 检查暗杠 / 巴杠
  if (legal.kongActions.length > 0) {
    const counts = countsFromUids(p.hand, new Int8Array(34));
    const curSh = computeShanten(counts, p.melds.length, { maxTypes: 34 });
    for (const ka of legal.kongActions) {
      if (p.isBaoting) {
        return { type: "CONCEALED_KONG", tileType: ka.tileType };
      }
      if (ka.kind === "ADDED_KONG") {
        // 若有人报听且巴杠 6~10 点生张容易被抢杠包三家，雪团与熟练策略立刻忍住不杠！
        if ((policy === "fox" || policy === "heuristic") && estimateKoudianDanger(state, seat, ka.tileType) > 6.5) {
          continue;
        }
        return { type: "ADDED_KONG", tileType: ka.tileType };
      }
      if (ka.kind === "CONCEALED_KONG") {
        counts[ka.tileType] -= 4;
        const afterSh = computeShanten(counts, p.melds.length + 1, { maxTypes: 34 });
        counts[ka.tileType] += 4;
        if (afterSh <= curSh) {
          return { type: "CONCEALED_KONG", tileType: ka.tileType };
        }
      }
    }
  }

  if (legal.legalDiscardUids.length === 1) {
    return { type: "DISCARD", tileUid: legal.legalDiscardUids[0], declareBaoting: false };
  }

  // 4. 选最优普通舍牌：优先丢弃 1~2 点禁胡废孤张、保留 6~10 点高点搭子与字牌对刻，并在对手报听时严扣 6~10 点生张！
  const counts = countsFromUids(p.hand, new Int8Array(34));
  const unseenArr = computeAllUnseenCounts(state, seat);
  const byType = new Map();
  for (const u of legal.legalDiscardUids) {
    const t = u >> 2;
    if (!byType.has(t)) byType.set(t, u);
  }

  const btOpps = countBaotingOpponents(state, seat);
  const scored = [];

  for (const [t, uid] of byType.entries()) {
    const origC = counts[t];
    counts[t]--;
    const sh = computeShanten(counts, p.melds.length, { maxTypes: 34 });

    // 高点加权有效进张宽度 (一向听与两向听以内精确枚举进张宽度，三向听以上直接按孤张价值速选)
    let weightedUkeire = 0;
    if (sh <= 2) {
      for (let dt = 0; dt < 34; dt++) {
        const rem = unseenArr[dt];
        if (rem <= 0) continue;
        counts[dt]++;
        const nSh = computeShanten(counts, p.melds.length, { maxTypes: 34 });
        counts[dt]--;
        if (nSh < sh) {
          const pts = getKoudianPoints(dt);
          const ptW = pts >= 6 ? 1.45 : pts >= 3 ? 0.95 : 0.45;
          weightedUkeire += rem * ptW;
        }
      }
    }
    counts[t]++;

    const pts = getKoudianPoints(t);
    const danger = estimateKoudianDanger(state, seat, t, unseenArr);

    let tileKeepValue = 0;
    if (t >= 27) {
      const rem = unseenArr[t];
      tileKeepValue = origC >= 2 ? 18 : (rem >= 2 ? 3.2 : -2.5);
      if (policy === "cat") tileKeepValue += 3.5;
    } else {
      if (pts <= 2) tileKeepValue = origC >= 2 ? 1.5 : -4.5;
      else if (pts <= 5) tileKeepValue = 1.5;
      else tileKeepValue = 5.5 + (pts - 6) * 0.6;
      // 顺子邻接微加权 (供 sh >= 3 早巡快速识别孤张)
      const rank0 = t % 9;
      if (rank0 > 0 && counts[t - 1] > 0) tileKeepValue += 2.2;
      if (rank0 < 8 && counts[t + 1] > 0) tileKeepValue += 2.2;
    }

    let util = -sh * 92 + weightedUkeire * 3.1 - tileKeepValue;

    // 见对手报听时，雪团与熟练策略开启防包三家警戒：若自己一向听以外(sh>=2)或牌墙残局，宁可拆搭先打 1~5 点绝对安全牌！
    if (policy === "fox" || policy === "heuristic") {
      const foldMult = btOpps > 0 && (sh >= 2 || state.wall.length < 28)
        ? (policy === "fox" ? 11.5 : 9.5)
        : (policy === "fox" ? 4.2 : 3.4);
      util -= danger * foldMult;
    } else if (policy === "cat") {
      util -= danger * 1.1; // 奶橘重攻轻守
    } else {
      util -= danger * 1.6;
    }

    scored.push({ uid, tileType: t, util });
  }

  scored.sort((a, b) => b.util - a.util);
  if (policy === "whale" && scored.length >= 2 && rng() < 0.36) {
    const idx = Math.min(scored.length - 1, 1 + (rng() < 0.35 ? 1 : 0));
    return { type: "DISCARD", tileUid: scored[idx].uid, declareBaoting: false };
  }
  return { type: "DISCARD", tileUid: scored[0].uid, declareBaoting: false };
}

function chooseAiReaction(state, seat, policy = "heuristic", rng = Math.random) {
  if (state.phase === "ROB_KONG_WINDOW") {
    if (policy === "sloppy_random") return rng() < 0.55 ? "HU" : "PASS";
    return "HU";
  }

  const pd = state.pendingDiscard;
  const elig = pd.eligibleMap[seat];
  if (!elig) return "PASS";

  if (policy === "sloppy_random") {
    if (elig.canHu && rng() < 0.65) return "HU";
    if (elig.canPeng && rng() < 0.25) return "PENG";
    return "PASS";
  }

  if (elig.canHu) return "HU";

  // 若已有对手报听，雪团为了不缩窄安全牌防御池不轻易乱碰低价值牌
  const p = state.players[seat];
  const counts = countsFromUids(p.hand, new Int8Array(34));
  const curSh = computeShanten(counts, p.melds.length, { maxTypes: 34 });
  const pts = getKoudianPoints(pd.tileType);

  if (elig.canKong) {
    counts[pd.tileType] -= 3;
    const afterSh = computeShanten(counts, p.melds.length + 1, { maxTypes: 34 });
    counts[pd.tileType] += 3;
    if (afterSh <= curSh) return "KONG";
  }

  if (elig.canPeng) {
    counts[pd.tileType] -= 2;
    let bestAfterSh = 8;
    for (let t = 0; t < 34; t++) {
      if (counts[t] <= 0) continue;
      counts[t]--;
      const sh = computeShanten(counts, p.melds.length + 1, { maxTypes: 34 });
      counts[t]++;
      if (sh < bestAfterSh) bestAfterSh = sh;
    }
    counts[pd.tileType] += 2;

    if (bestAfterSh < curSh) {
      if (policy === "fox" && countBaotingOpponents(state, seat) > 0 && bestAfterSh >= 2) {
        return "PASS";
      }
      return "PENG";
    }
    // 10 点风字碰出不仅加速还能留高点牌型，奶橘与熟练策略在一向听时积极碰字牌
    if (pts === 10 && bestAfterSh === curSh && curSh <= 2 && (policy === "cat" || policy === "heuristic")) {
      return "PENG";
    }
  }

  return "PASS";
}

/**
 * 换算 PawMiniGameBridge/v1 治愈结算奖励 (coins: 10..55, fish: 1..2, loveDelta: 10..20)
 */
function buildShanxiBridgeResult(state, durationSec = 70) {
  const playerNet = state.scores[0];
  const p0 = state.players[0];
  const won = p0.winHistory.length > 0;
  const maxWinPts = p0.winHistory.reduce((mx, w) => Math.max(mx, w.points), 0);

  let coins = 15;
  if (playerNet < 0) {
    coins = Math.max(10, Math.min(18, 17 + Math.round(playerNet / 22)));
  } else if (playerNet === 0 && !won) {
    coins = 20;
  } else {
    coins = Math.min(55, Math.max(28, 27 + Math.round(playerNet * 0.36) + (won ? maxWinPts : 0)));
  }

  const fish = playerNet > 0 || maxWinPts >= 8 ? 2 : 1;
  const loveDelta = playerNet > 0 ? 20 : 10;
  const unlockedStickerId = won ? "sticker_shanxi_koudian" : null;
  const performanceScore = Math.max(12, Math.round(65 + playerNet * 1.6 + (won ? 35 + maxWinPts * 3 : 0)));

  return {
    resultId: `paw_shanxi_koudian_${state.seed}_${state.stepCount}`,
    gameId: "paw_shanxi_koudian",
    score: performanceScore,
    coins,
    fish,
    loveDelta,
    unlockedStickerId,
    durationSec: Math.max(5, Math.round(durationSec)),
    completed: true,
    meta: {
      netTeaPoints: playerNet,
      won,
      isBaoting: p0.isBaoting,
      maxWinPts,
      scores: [...state.scores],
    },
  };
}

module.exports = Object.assign(module.exports || {}, {
  TOTAL_SHANXI_TILES,
  SEAT_COMPANIONS,
  evaluateKoudianWin,
  computeAllUnseenCounts,
  countUnseenTileCopies,
  inspectKoudianTenpai13,
  getBaotingCandidates,
  createShanxiGame,
  getLegalSelfActions,
  applySelfAction,
  submitRobKongResponse,
  submitDiscardResponse,
  chooseAiSelfAction,
  chooseAiReaction,
  buildShanxiBridgeResult
});
