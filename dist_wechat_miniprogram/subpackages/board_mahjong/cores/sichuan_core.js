"use strict";
/**
 * paw_sichuan_mahjong/game_core.mjs
 * 《萌爪川麻·血战血流》无 DOM 纯函数四人状态机、番型计分、荒庄三步零和清算与三萌娘差异化 AI
 * - 108 张纯万/筒/条 (UIDs 0..107)
 * - 双模式: "xuezhan" (血战到底, 默认) | "xueliu" (血流成河)
 * - 完整支持: 智能定缺、碰、直杠、两阶段巴杠(抢杠胡窗口)、暗杠(含血流锁手听口恒等暗杠)、一炮多响、杠上开花、杠上炮+呼叫转移、查花猪→查大叫→退杠
 * - 每一步动作结束强制执行 assertMahjongInvariants(state, 108)，确保 100% 牌张守恒且四家茶点积分代数和 === 0
 */

const { SUIT_META, mulberry32, uidToType, typeToSuit, tileName, createShuffledWall, sortHandUids, countsFromUids, countSelfOwnedTiles, } = require("./mahjong_tiles.js");

const { canWinStandardCounts, canWinSevenPairsCounts, canWinAnyCounts, canWinAllTripletsCounts, isPureFlushCounts, countRoots, computeShanten, getStructuralWaits, canLockedConcealedKong, } = require("./mahjong_solver.js");

const { transferTeaPoints, splitAmountBySeatOrder, assertMahjongInvariants, } = require("./mahjong_invariants.js");

const TOTAL_SICHUAN_TILES = 108;
const MAX_SICHUAN_FAN = 5; // 5 番封顶 = 32 茶点分
const FLOWER_PIG_PENALTY = 32;

const SEAT_COMPANIONS = Object.freeze([
  {
    seat: 0,
    wind: "南",
    id: "player",
    name: "你",
    avatar: "🐾",
    accent: "#fbbf24",
    styleLabel: "萌爪茶友",
  },
  {
    seat: 1,
    wind: "东",
    id: "cat",
    name: "奶橘",
    avatar: "🐱",
    accent: "#fb923c",
    styleLabel: "贪清一色大番进攻",
    quotes: {
      missing: "本喵要憋清一色大牌喵~",
      peng: "碰！气势拉满喵！",
      kong: "刮风下雨咯，茶点拿来喵~",
      hu: "胡啦！超大番小鱼干到手喵✨",
    },
  },
  {
    seat: 2,
    wind: "北",
    id: "fox",
    name: "雪团",
    avatar: "🦊",
    accent: "#e879f9",
    styleLabel: "算张避铳防守高手",
    quotes: {
      missing: "先把缺门理干净最稳妥~",
      peng: "碰牌提速，听牌在望咯。",
      kong: "巧杠补张，步步为营~",
      hu: "算准这张啦，承让承让✨",
    },
  },
  {
    seat: 3,
    wind: "西",
    id: "whale",
    name: "汐汐",
    avatar: "🐳",
    accent: "#38bdf8",
    styleLabel: "温和新手友好陪打",
    quotes: {
      missing: "汐汐选这门定缺陪你慢慢打~",
      peng: "啵啵~ 碰一对小可爱！",
      kong: "哇，凑齐四张刮风下雨啦~",
      hu: "耶~ 汐汐胡牌喝花茶咯✨",
    },
  },
]);

/**
 * 智能定缺推荐：优先选择张数最少、成搭最弱的花色；若 role === "cat" (奶橘) 则倾向保留最长花色冲清一色
 */
function recommendMissingSuit(handUids, role = "balanced") {
  const counts = countsFromUids(handUids, new Int8Array(34));
  let bestSuit = 0;
  let bestScore = Infinity;

  const suitTotals = [0, 0, 0];
  for (let s = 0; s < 3; s++) {
    for (let r = 0; r < 9; r++) suitTotals[s] += counts[s * 9 + r];
  }

  for (let s = 0; s < 3; s++) {
    const base = s * 9;
    let count = 0;
    let pairWeight = 0;
    let adjWeight = 0;
    for (let r = 0; r < 9; r++) {
      const c = counts[base + r];
      count += c;
      if (c === 2) pairWeight += 7;
      else if (c === 3) pairWeight += 16;
      else if (c === 4) pairWeight += 24;
      if (r <= 7 && c > 0 && counts[base + r + 1] > 0) adjWeight += 3;
      if (r <= 6 && c > 0 && counts[base + r + 2] > 0) adjWeight += 1.5;
    }
    let keepScore = count * 12 + pairWeight + adjWeight;
    if (role === "cat") {
      // 奶橘偏爱留下张数最多的主花色，在其余两门中挑偏弱的一门定缺
      const otherMax = Math.max(...suitTotals.filter((_, idx) => idx !== s));
      if (otherMax >= 7) keepScore -= 4;
    }
    if (keepScore < bestScore) {
      bestScore = keepScore;
      bestSuit = s;
    }
  }
  return bestSuit;
}

function hasMissingSuitTiles(player) {
  if (player.missingSuit < 0) return false;
  for (let i = 0; i < player.hand.length; i++) {
    if (typeToSuit(player.hand[i] >> 2) === player.missingSuit) return true;
  }
  return false;
}

/**
 * 评估 13 张暗手 + 副露 + 胡牌张 winTileType 的川麻最高番数与番种明细
 */
function evaluateSichuanWin(concealedUids13, melds, winTileType, context = {}, missingSuit = -1) {
  if (missingSuit >= 0) {
    if (typeToSuit(winTileType) === missingSuit) return null;
    for (let i = 0; i < concealedUids13.length; i++) {
      if (typeToSuit(concealedUids13[i] >> 2) === missingSuit) return null;
    }
    for (let i = 0; i < melds.length; i++) {
      if (typeToSuit(melds[i].tileType) === missingSuit) return null;
    }
  }

  const counts14 = countsFromUids(concealedUids13, new Int8Array(34));
  counts14[winTileType]++;

  const is7Pairs = canWinSevenPairsCounts(counts14, melds.length);
  const isStd = canWinStandardCounts(counts14, melds.length);
  if (!is7Pairs && !isStd) return null;

  const roots = countRoots(counts14, melds);
  const isFlush = isPureFlushCounts(counts14, melds);

  // 比较七对路线与标准面子路线，取最高番
  let bestPatternFan = -1;
  let bestPatternTags = [];

  if (is7Pairs) {
    const f7 = 2 + roots;
    const tags7 = [];
    if (roots >= 2) tags7.push({ name: "双龙七对", fan: 2 + roots });
    else if (roots === 1) tags7.push({ name: "龙七对", fan: 3 });
    else tags7.push({ name: "七对", fan: 2 });
    bestPatternFan = f7;
    bestPatternTags = tags7;
  }

  if (isStd) {
    let fStd = 0;
    const tagsStd = [];
    const isJinGou = melds.length === 4 && concealedUids13.length === 1;
    const isTriplets = canWinAllTripletsCounts(counts14, melds);
    if (isJinGou) {
      fStd += 2;
      tagsStd.push({ name: "金钩钓", fan: 2 });
    } else if (isTriplets) {
      fStd += 1;
      tagsStd.push({ name: "对对胡", fan: 1 });
    }
    if (roots > 0) {
      fStd += roots;
      tagsStd.push({ name: `带根×${roots}`, fan: roots });
    }
    if (tagsStd.length === 0 && !isFlush) {
      tagsStd.push({ name: "平胡", fan: 0 });
    }
    if (fStd > bestPatternFan) {
      bestPatternFan = fStd;
      bestPatternTags = tagsStd;
    }
  }

  let rawFan = bestPatternFan;
  const tags = [...bestPatternTags];

  if (isFlush) {
    rawFan += 2;
    tags.unshift({ name: "清一色", fan: 2 });
  }

  if (context.isSelfDraw) {
    rawFan += 1;
    tags.push({ name: "自摸", fan: 1 });
  }
  if (context.isGangShangKaiHua) {
    rawFan += 1;
    tags.push({ name: "杠上开花", fan: 1 });
  }
  if (context.isGangShangPao) {
    rawFan += 1;
    tags.push({ name: "杠上炮", fan: 1 });
  }
  if (context.isRobKong) {
    rawFan += 1;
    tags.push({ name: "抢杠胡", fan: 1 });
  }

  const cappedFan = Math.min(MAX_SICHUAN_FAN, rawFan);
  const basePoints = 1 << cappedFan; // 1..32

  return {
    rawFan,
    fan: cappedFan,
    capped: rawFan > MAX_SICHUAN_FAN,
    pointsPerPayer: basePoints,
    tags,
    summaryText: tags.map((t) => (t.fan > 0 ? `${t.name}+${t.fan}番` : t.name)).join(" · "),
  };
}

/**
 * 计算 13 张态的最大静态听牌番数 (用于荒庄查大叫，不含自摸/杠开/抢杠等未发生事件番)
 */
function evaluateBestReadyStaticInfo(player) {
  if (hasMissingSuitTiles(player)) {
    return { isReady: false, waits: [], bestFan: 0, bestPoints: 0, waitDetails: [] };
  }
  const waits = player.locked && player.lockedWaits.length > 0
    ? [...player.lockedWaits]
    : getStructuralWaits(player.hand, player.melds, { missingSuit: player.missingSuit, maxTypes: 27 });

  if (waits.length === 0) {
    return { isReady: false, waits: [], bestFan: 0, bestPoints: 0, waitDetails: [] };
  }

  let bestFan = 0;
  let bestPoints = 1;
  const waitDetails = [];
  for (let i = 0; i < waits.length; i++) {
    const wt = waits[i];
    const ev = evaluateSichuanWin(player.hand, player.melds, wt, {}, player.missingSuit);
    if (ev) {
      if (ev.pointsPerPayer > bestPoints || ev.fan > bestFan) {
        bestFan = ev.fan;
        bestPoints = ev.pointsPerPayer;
      }
      waitDetails.push({
        tileType: wt,
        tileName: tileName(wt),
        fan: ev.fan,
        points: ev.pointsPerPayer,
        summaryText: ev.summaryText,
      });
    }
  }
  return {
    isReady: waitDetails.length > 0,
    waits,
    bestFan,
    bestPoints,
    waitDetails,
  };
}

/**
 * 统计视角下某牌种剩余未公开张数 (供 UI 💡 听牌提示条 & 雪团 AI 算张使用)
 */
function countUnseenTileCopies(state, viewerSeat, tileType) {
  let visible = 0;
  const me = state.players[viewerSeat];
  for (let i = 0; i < me.hand.length; i++) {
    if ((me.hand[i] >> 2) === tileType) visible++;
  }
  for (let s = 0; s < 4; s++) {
    const p = state.players[s];
    for (let m = 0; m < p.melds.length; m++) {
      const meld = p.melds[m];
      for (let u = 0; u < meld.uids.length; u++) {
        if ((meld.uids[u] >> 2) === tileType) visible++;
      }
    }
    for (let r = 0; r < p.river.length; r++) {
      if ((p.river[r] >> 2) === tileType) visible++;
    }
    for (let w = 0; w < p.selfDrawnWinUids.length; w++) {
      if ((p.selfDrawnWinUids[w] >> 2) === tileType) visible++;
    }
  }
  if (state.pendingDiscard && state.pendingDiscard.tileType === tileType) visible++;
  if (state.pendingKong && state.pendingKong.tileType === tileType) visible++;
  return Math.max(0, 4 - visible);
}

/**
 * 创建一局新的《萌爪川麻·血战血流》状态
 */
function createSichuanGame(options = {}) {
  const mode = options.mode === "xueliu" ? "xueliu" : "xuezhan";
  const seed = (Number(options.seed) >>> 0) || 20261223;
  const dealerSeat = Number.isInteger(options.dealerSeat) ? (options.dealerSeat & 3) : 0;
  const rng = mulberry32(seed);
  const wall = createShuffledWall(TOTAL_SICHUAN_TILES, rng);

  const players = Array.from({ length: 4 }, (_, seat) => ({
    seat,
    hand: [],
    melds: [],
    river: [],
    selfDrawnWinUids: [],
    winHistory: [],
    missingSuit: -1,
    recommendedMissing: 0,
    exited: false,
    hasWon: false,
    locked: false,
    lockedWaits: [],
    bubbleText: "",
    bubbleExpireStep: 0,
  }));

  // 标准发牌：每人 13 张，庄家多发第 14 张
  for (let round = 0; round < 13; round++) {
    for (let s = 0; s < 4; s++) {
      const seat = (dealerSeat + s) % 4;
      players[seat].hand.push(wall.pop());
    }
  }
  const dealerFirstDraw = wall.pop();
  players[dealerSeat].hand.push(dealerFirstDraw);

  for (let s = 0; s < 4; s++) {
    const role = SEAT_COMPANIONS[s].id;
    players[s].recommendedMissing = recommendMissingSuit(players[s].hand, role);
    players[s].hand = sortHandUids(players[s].hand, -1);
  }

  const state = {
    gameId: "paw_sichuan_mahjong",
    mode, // "xuezhan" | "xueliu"
    seed,
    stepCount: 0,
    phase: "CHOOSE_MISSING", // CHOOSE_MISSING | SELF_TURN | REACTION_WINDOW | ROB_KONG_WINDOW | ROUND_END
    dealerSeat,
    turnSeat: dealerSeat,
    lastDrawnUid: dealerFirstDraw,
    mustDiscardOnly: false,
    isReplacementDraw: false,
    activeKongChain: null, // { id, owner, kongEventIds: [] }
    nextKongEventSeq: 1,
    nextChainSeq: 1,
    kongEvents: [], // { id, owner, kind, tileType, totalReceived, payments: [{from,to,amount}], status: "ACTIVE"|"TRANSFERRED"|"REFUNDED" }
    pendingDiscard: null, // { fromSeat, tileUid, tileType, afterKongChainId, eligibleMap, choices }
    pendingKong: null,    // { seat, meldIndex, tileType, tileUid, eligibleMap, choices }
    wall,
    players,
    scores: [0, 0, 0, 0],
    ledger: [],
    huangzhuangReport: null,
    endReason: null,
    illegalMissingSuitWins: 0,
  };

  assertMahjongInvariants(state, TOTAL_SICHUAN_TILES);
  return state;
}

function setBubble(state, seat, text) {
  state.players[seat].bubbleText = text;
  state.players[seat].bubbleExpireStep = state.stepCount + 6;
}

function countActiveSeats(state) {
  let cnt = 0;
  for (let s = 0; s < 4; s++) {
    if (!state.players[s].exited) cnt++;
  }
  return cnt;
}

function nextActiveSeat(state, fromSeat) {
  for (let step = 1; step <= 4; step++) {
    const cand = (fromSeat + step) % 4;
    if (!state.players[cand].exited) return cand;
  }
  return -1;
}

/**
 * 提交某座位的定缺选择；当四家均完成定缺后自动进入庄家出牌回合
 */
function submitMissingSuit(state, seat, suitId) {
  if (state.phase !== "CHOOSE_MISSING") {
    throw new Error(`当前阶段不可定缺: ${state.phase}`);
  }
  if (![0, 1, 2].includes(suitId)) {
    throw new Error(`非法定缺花色: ${suitId}`);
  }
  const p = state.players[seat];
  p.missingSuit = suitId;
  p.hand = sortHandUids(p.hand, suitId);
  if (seat > 0) {
    setBubble(state, seat, `定缺${SUIT_META[suitId].short}咯~`);
  }

  state.stepCount++;
  const allChosen = state.players.every((pl) => pl.missingSuit >= 0);
  if (allChosen) {
    state.phase = "SELF_TURN";
    state.turnSeat = state.dealerSeat;
  }
  assertMahjongInvariants(state, TOTAL_SICHUAN_TILES);
  return state;
}

/**
 * 获取当前 SELF_TURN 座位的全部合法自身动作
 */
function getLegalSelfActions(state, seat = state.turnSeat) {
  if (state.phase !== "SELF_TURN" || seat !== state.turnSeat) {
    return { canHu: false, huEval: null, kongActions: [], legalDiscardUids: [] };
  }
  const p = state.players[seat];
  const holdingMissing = hasMissingSuitTiles(p);

  // 1. 合法出牌列表：若持有缺门牌，强制只能打出缺门牌；若血流锁手，只能摸切刚摸到的那张牌 (若非胡非杠)
  let legalDiscardUids = [];
  if (p.locked) {
    if (Number.isInteger(state.lastDrawnUid) && p.hand.includes(state.lastDrawnUid)) {
      legalDiscardUids = [state.lastDrawnUid];
    } else {
      legalDiscardUids = [p.hand[p.hand.length - 1]];
    }
  } else if (holdingMissing) {
    legalDiscardUids = p.hand.filter((u) => typeToSuit(u >> 2) === p.missingSuit);
  } else {
    legalDiscardUids = [...p.hand];
  }

  // 2. 自摸胡牌判定 (碰牌后 mustDiscardOnly 不可直接自摸，持有缺门牌不可胡)
  let canHu = false;
  let huEval = null;
  if (!state.mustDiscardOnly && !holdingMissing) {
    const winUid = Number.isInteger(state.lastDrawnUid) && p.hand.includes(state.lastDrawnUid)
      ? state.lastDrawnUid
      : p.hand[p.hand.length - 1];
    const winType = winUid >> 2;
    if (!p.locked || p.lockedWaits.includes(winType)) {
      const base13 = p.hand.filter((u) => u !== winUid);
      const ev = evaluateSichuanWin(
        base13,
        p.melds,
        winType,
        { isSelfDraw: true, isGangShangKaiHua: state.isReplacementDraw },
        p.missingSuit
      );
      if (ev) {
        canHu = true;
        huEval = { ...ev, winUid, winType };
      }
    }
  }

  // 3. 暗杠与巴杠判定 (牌墙必须 > 0，未持缺门牌，非碰后直出回合)
  const kongActions = [];
  if (!state.mustDiscardOnly && !holdingMissing && state.wall.length > 0) {
    const counts = countsFromUids(p.hand, new Int8Array(34));

    if (p.locked) {
      // 血流锁手铁律：仅允许对刚摸到的第 4 张牌、且暗杠后结构听口 100% 恒等时执行暗杠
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
            options: { missingSuit: p.missingSuit, maxTypes: 27 },
          })
        ) {
          kongActions.push({ kind: "CONCEALED_KONG", tileType: drawnType });
        }
      }
    } else {
      // 未锁手：任意非缺门 4 张暗手可暗杠
      for (let t = 0; t < 27; t++) {
        if (typeToSuit(t) === p.missingSuit) continue;
        if (counts[t] === 4) {
          kongActions.push({ kind: "CONCEALED_KONG", tileType: t });
        }
      }
      // 未锁手：已有碰副露且手牌持有第 4 张可巴杠
      for (let mIdx = 0; mIdx < p.melds.length; mIdx++) {
        const m = p.melds[mIdx];
        if (m.kind === "peng" && typeToSuit(m.tileType) !== p.missingSuit && counts[m.tileType] >= 1) {
          const uid = p.hand.find((u) => (u >> 2) === m.tileType);
          if (uid !== undefined) {
            kongActions.push({ kind: "ADDED_KONG", tileType: m.tileType, meldIndex: mIdx, tileUid: uid });
          }
        }
      }
    }
  }

  return { canHu, huEval, kongActions, legalDiscardUids };
}

function recordKongPayments(state, ownerSeat, kind, tileType, payerSeats, amountPerPayer) {
  const payments = [];
  let totalReceived = 0;
  const eventId = `kong_${state.nextKongEventSeq++}`;
  for (let i = 0; i < payerSeats.length; i++) {
    const from = payerSeats[i];
    if (from === ownerSeat || amountPerPayer <= 0) continue;
    transferTeaPoints(state, from, ownerSeat, amountPerPayer, kind, { kongEventId: eventId, tileType });
    payments.push({ from, to: ownerSeat, amount: amountPerPayer });
    totalReceived += amountPerPayer;
  }
  const ev = {
    id: eventId,
    owner: ownerSeat,
    kind,
    tileType,
    totalReceived,
    payments,
    status: "ACTIVE",
  };
  state.kongEvents.push(ev);

  if (!state.activeKongChain || state.activeKongChain.owner !== ownerSeat) {
    state.activeKongChain = {
      id: `chain_${state.nextChainSeq++}`,
      owner: ownerSeat,
      kongEventIds: [eventId],
    };
  } else {
    state.activeKongChain.kongEventIds.push(eventId);
  }
  return ev;
}

function drawTileForSeat(state, seat, isReplacement = false) {
  if (state.wall.length === 0) {
    runHuangzhuangSettlement(state);
    return state;
  }
  const uid = state.wall.pop();
  const p = state.players[seat];
  p.hand.push(uid);
  if (!p.locked) {
    p.hand = sortHandUids(p.hand, p.missingSuit);
  }
  state.phase = "SELF_TURN";
  state.turnSeat = seat;
  state.lastDrawnUid = uid;
  state.mustDiscardOnly = false;
  state.isReplacementDraw = isReplacement;
  if (!isReplacement) {
    state.activeKongChain = null;
  }
  return state;
}

function applyPostWinModeRules(state, winnerSeat, winType, sourceUid, isSelfDraw, fromSeat, ev) {
  const p = state.players[winnerSeat];
  if (hasMissingSuitTiles(p) || typeToSuit(winType) === p.missingSuit) {
    state.illegalMissingSuitWins++;
    throw new Error(`严重违规: 座位 ${winnerSeat} 含缺门胡牌!`);
  }

  p.hasWon = true;
  p.winHistory.push({
    winNumber: p.winHistory.length + 1,
    isSelfDraw,
    fromSeat,
    tileType: winType,
    sourceUid,
    fan: ev.fan,
    rawFan: ev.rawFan,
    pointsPerPayer: ev.pointsPerPayer,
    tags: ev.tags,
    summaryText: ev.summaryText,
    step: state.stepCount,
  });

  if (SEAT_COMPANIONS[winnerSeat]?.quotes?.hu) {
    setBubble(state, winnerSeat, SEAT_COMPANIONS[winnerSeat].quotes.hu);
  }

  if (state.mode === "xuezhan") {
    p.exited = true;
  } else {
    // 血流成河：首次胡牌后锁定 13 张基础手牌并冻结结构听口集合
    if (!p.locked) {
      p.locked = true;
      p.lockedWaits = getStructuralWaits(p.hand, p.melds, {
        missingSuit: p.missingSuit,
        maxTypes: 27,
      });
    }
  }
}

/**
 * 执行 SELF_TURN 自身动作:
 * - { type: "SELF_HU" }
 * - { type: "CONCEALED_KONG", tileType }
 * - { type: "ADDED_KONG", tileType }
 * - { type: "DISCARD", tileUid }
 */
function applySelfAction(state, seat, action) {
  if (state.phase !== "SELF_TURN" || seat !== state.turnSeat) {
    throw new Error(`非座位 ${seat} 的出牌回合 (phase=${state.phase}, turn=${state.turnSeat})`);
  }
  const legal = getLegalSelfActions(state, seat);
  const p = state.players[seat];
  state.stepCount++;

  if (action.type === "SELF_HU") {
    if (!legal.canHu || !legal.huEval) {
      throw new Error(`座位 ${seat} 当前不满足自摸条件`);
    }
    const { winUid, winType } = legal.huEval;
    const idx = p.hand.indexOf(winUid);
    p.hand.splice(idx, 1);
    p.selfDrawnWinUids.push(winUid);

    // 所有在场对手均支付 pointsPerPayer
    for (let opp = 0; opp < 4; opp++) {
      if (opp !== seat && !state.players[opp].exited) {
        transferTeaPoints(state, opp, seat, legal.huEval.pointsPerPayer, "SELF_HU", {
          fan: legal.huEval.fan,
          tileType: winType,
        });
      }
    }

    applyPostWinModeRules(state, seat, winType, winUid, true, seat, legal.huEval);
    state.lastDrawnUid = null;
    state.isReplacementDraw = false;
    state.activeKongChain = null;

    if (state.mode === "xuezhan" && countActiveSeats(state) <= 1) {
      state.phase = "ROUND_END";
      state.endReason = "THREE_WINNERS";
      assertMahjongInvariants(state, TOTAL_SICHUAN_TILES);
      return state;
    }

    const nxt = nextActiveSeat(state, seat);
    drawTileForSeat(state, nxt, false);
    assertMahjongInvariants(state, TOTAL_SICHUAN_TILES);
    return state;
  }

  if (action.type === "CONCEALED_KONG") {
    const ka = legal.kongActions.find((k) => k.kind === "CONCEALED_KONG" && k.tileType === action.tileType);
    if (!ka) {
      throw new Error(`座位 ${seat} 非法暗杠 tileType=${action.tileType}`);
    }
    const kongUids = [];
    const restHand = [];
    for (let i = 0; i < p.hand.length; i++) {
      const u = p.hand[i];
      if ((u >> 2) === action.tileType && kongUids.length < 4) kongUids.push(u);
      else restHand.push(u);
    }
    p.hand = sortHandUids(restHand, p.missingSuit);
    p.melds.push({ kind: "kong_concealed", tileType: action.tileType, uids: kongUids, fromSeat: seat });

    const payers = [0, 1, 2, 3].filter((s) => s !== seat && !state.players[s].exited);
    recordKongPayments(state, seat, "CONCEALED_KONG", action.tileType, payers, 2);
    if (SEAT_COMPANIONS[seat]?.quotes?.kong) setBubble(state, seat, SEAT_COMPANIONS[seat].quotes.kong);

    drawTileForSeat(state, seat, true);
    assertMahjongInvariants(state, TOTAL_SICHUAN_TILES);
    return state;
  }

  if (action.type === "ADDED_KONG") {
    const ka = legal.kongActions.find((k) => k.kind === "ADDED_KONG" && k.tileType === action.tileType);
    if (!ka) {
      throw new Error(`座位 ${seat} 非法巴杠 tileType=${action.tileType}`);
    }
    // 第一阶段：从手牌取下第 4 张挂入 pendingKong，开启抢杠胡检查窗口
    const idx = p.hand.indexOf(ka.tileUid);
    p.hand.splice(idx, 1);

    const eligibleMap = {};
    let anyRobber = false;
    for (let step = 1; step <= 3; step++) {
      const opp = (seat + step) % 4;
      const op = state.players[opp];
      if (op.exited) continue;
      if (op.locked && !op.lockedWaits.includes(ka.tileType)) continue;
      const ev = evaluateSichuanWin(
        op.hand,
        op.melds,
        ka.tileType,
        { isSelfDraw: false, isRobKong: true },
        op.missingSuit
      );
      if (ev) {
        eligibleMap[opp] = { canHu: true, huEval: ev };
        anyRobber = true;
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
      assertMahjongInvariants(state, TOTAL_SICHUAN_TILES);
      return state;
    }

    // 无人可抢杠 -> 直接进入第二阶段提交巴杠
    commitAddedKongPhase2(state);
    assertMahjongInvariants(state, TOTAL_SICHUAN_TILES);
    return state;
  }

  if (action.type === "DISCARD") {
    let uid = action.tileUid;
    if (!legal.legalDiscardUids.includes(uid)) {
      throw new Error(`座位 ${seat} 试图打出非法手牌 uid=${uid} (可能未优先打缺门或锁手违规)`);
    }
    const idx = p.hand.indexOf(uid);
    p.hand.splice(idx, 1);
    p.hand = sortHandUids(p.hand, p.missingSuit);

    const tileType = uid >> 2;
    const afterKongChainId = state.isReplacementDraw && state.activeKongChain ? state.activeKongChain.id : null;
    state.lastDrawnUid = null;
    state.mustDiscardOnly = false;
    state.isReplacementDraw = false;
    state.activeKongChain = null;

    openDiscardReactionWindow(state, seat, uid, tileType, afterKongChainId);
    assertMahjongInvariants(state, TOTAL_SICHUAN_TILES);
    return state;
  }

  throw new Error(`未知自身动作类型: ${action?.type}`);
}

function commitAddedKongPhase2(state) {
  const pk = state.pendingKong;
  const p = state.players[pk.seat];
  const meld = p.melds[pk.meldIndex];
  meld.kind = "kong_added";
  meld.uids.push(pk.tileUid);
  state.pendingKong = null;

  const payers = [0, 1, 2, 3].filter((s) => s !== pk.seat && !state.players[s].exited);
  recordKongPayments(state, pk.seat, "ADDED_KONG", pk.tileType, payers, 1);
  if (SEAT_COMPANIONS[pk.seat]?.quotes?.kong) setBubble(state, pk.seat, SEAT_COMPANIONS[pk.seat].quotes.kong);

  drawTileForSeat(state, pk.seat, true);
}

/**
 * 提交抢杠窗口响应 (choice: "HU" | "PASS")
 */
function submitRobKongResponse(state, seat, choice) {
  if (state.phase !== "ROB_KONG_WINDOW" || !state.pendingKong) {
    throw new Error("当前不在抢杠胡响应窗口");
  }
  const pk = state.pendingKong;
  if (!pk.eligibleMap[seat]) {
    throw new Error(`座位 ${seat} 无抢杠响应资格`);
  }
  if (choice !== "HU" && choice !== "PASS") {
    throw new Error(`非法抢杠响应: ${choice}`);
  }
  state.stepCount++;
  pk.choices[seat] = choice;

  const allAnswered = Object.keys(pk.eligibleMap).every((s) => pk.choices[s] !== undefined);
  if (!allAnswered) {
    assertMahjongInvariants(state, TOTAL_SICHUAN_TILES);
    return state;
  }

  const winners = Object.keys(pk.eligibleMap)
    .map(Number)
    .filter((s) => pk.choices[s] === "HU")
    .sort((a, b) => ((a - pk.seat + 4) % 4) - ((b - pk.seat + 4) % 4));

  if (winners.length === 0) {
    // 全部放弃抢杠 -> 巴杠正式生效计分并补牌
    commitAddedKongPhase2(state);
    assertMahjongInvariants(state, TOTAL_SICHUAN_TILES);
    return state;
  }

  // 被抢杠：巴杠不成立不计杠分，第 4 张牌落入被抢者牌河以保持物理唯一
  state.players[pk.seat].river.push(pk.tileUid);
  state.pendingKong = null;
  state.activeKongChain = null;
  state.isReplacementDraw = false;

  for (let i = 0; i < winners.length; i++) {
    const w = winners[i];
    const ev = pk.eligibleMap[w].huEval;
    transferTeaPoints(state, pk.seat, w, ev.pointsPerPayer, "ROB_KONG_HU", {
      fan: ev.fan,
      tileType: pk.tileType,
    });
    applyPostWinModeRules(state, w, pk.tileType, pk.tileUid, false, pk.seat, ev);
  }

  if (state.mode === "xuezhan" && countActiveSeats(state) <= 1) {
    state.phase = "ROUND_END";
    state.endReason = "THREE_WINNERS";
    assertMahjongInvariants(state, TOTAL_SICHUAN_TILES);
    return state;
  }

  const lastWinner = winners[winners.length - 1];
  const nxt = nextActiveSeat(state, lastWinner);
  drawTileForSeat(state, nxt, false);
  assertMahjongInvariants(state, TOTAL_SICHUAN_TILES);
  return state;
}

function openDiscardReactionWindow(state, fromSeat, tileUid, tileType, afterKongChainId) {
  const eligibleMap = {};
  let anyEligible = false;

  for (let step = 1; step <= 3; step++) {
    const s = (fromSeat + step) % 4;
    const p = state.players[s];
    if (p.exited) continue;

    let canHu = false;
    let huEval = null;
    if (!hasMissingSuitTiles(p) && typeToSuit(tileType) !== p.missingSuit) {
      if (!p.locked || p.lockedWaits.includes(tileType)) {
        const ev = evaluateSichuanWin(
          p.hand,
          p.melds,
          tileType,
          { isSelfDraw: false, isGangShangPao: Boolean(afterKongChainId) },
          p.missingSuit
        );
        if (ev) {
          canHu = true;
          huEval = ev;
        }
      }
    }

    let canKong = false;
    let canPeng = false;
    // 锁手状态禁止碰/直杠，定缺该花色禁止碰/直杠
    if (!p.locked && typeToSuit(tileType) !== p.missingSuit) {
      let sameCount = 0;
      for (let i = 0; i < p.hand.length; i++) {
        if ((p.hand[i] >> 2) === tileType) sameCount++;
      }
      if (sameCount >= 2) canPeng = true;
      if (sameCount >= 3 && state.wall.length > 0 && !hasMissingSuitTiles(p)) canKong = true;
    }

    if (canHu || canKong || canPeng) {
      eligibleMap[s] = { canHu, huEval, canKong, canPeng };
      anyEligible = true;
    }
  }

  if (!anyEligible) {
    state.players[fromSeat].river.push(tileUid);
    const nxt = nextActiveSeat(state, fromSeat);
    drawTileForSeat(state, nxt, false);
    return;
  }

  state.pendingDiscard = {
    fromSeat,
    tileUid,
    tileType,
    afterKongChainId,
    eligibleMap,
    choices: {},
  };
  state.phase = "REACTION_WINDOW";
}

/**
 * 提交他人舍牌后的响应 (choice: "HU" | "KONG" | "PENG" | "PASS")
 * - 优先级: HU (一炮多响批量结算) > KONG / PENG > PASS
 */
function submitDiscardResponse(state, seat, choice) {
  if (state.phase !== "REACTION_WINDOW" || !state.pendingDiscard) {
    throw new Error("当前不在舍牌响应窗口");
  }
  const pd = state.pendingDiscard;
  const elig = pd.eligibleMap[seat];
  if (!elig) {
    throw new Error(`座位 ${seat} 无响应资格`);
  }
  if (
    (choice === "HU" && !elig.canHu) ||
    (choice === "KONG" && !elig.canKong) ||
    (choice === "PENG" && !elig.canPeng) ||
    !["HU", "KONG", "PENG", "PASS"].includes(choice)
  ) {
    throw new Error(`座位 ${seat} 响应动作不合法: ${choice}`);
  }

  state.stepCount++;
  pd.choices[seat] = choice;

  const allAnswered = Object.keys(pd.eligibleMap).every((s) => pd.choices[s] !== undefined);
  if (!allAnswered) {
    assertMahjongInvariants(state, TOTAL_SICHUAN_TILES);
    return state;
  }

  // 1. 检查是否有一家或多家胡牌 (一炮多响)
  const winners = Object.keys(pd.eligibleMap)
    .map(Number)
    .filter((s) => pd.choices[s] === "HU")
    .sort((a, b) => ((a - pd.fromSeat + 4) % 4) - ((b - pd.fromSeat + 4) % 4));

  if (winners.length > 0) {
    state.players[pd.fromSeat].river.push(pd.tileUid);
    state.pendingDiscard = null;

    for (let i = 0; i < winners.length; i++) {
      const w = winners[i];
      const ev = pd.eligibleMap[w].huEval;
      transferTeaPoints(state, pd.fromSeat, w, ev.pointsPerPayer, "DISCARD_HU", {
        fan: ev.fan,
        tileType: pd.tileType,
      });
      applyPostWinModeRules(state, w, pd.tileType, pd.tileUid, false, pd.fromSeat, ev);
    }

    // 杠上炮呼叫转移：将本次杠链中仍处于 ACTIVE 的杠收益一次性公平转移给胡牌家，并标记 TRANSFERRED
    if (pd.afterKongChainId) {
      let transferable = 0;
      const chainEvents = state.kongEvents.filter(
        (ev) => ev.owner === pd.fromSeat && ev.status === "ACTIVE" && pd.afterKongChainId &&
          state.kongEvents.indexOf(ev) >= 0
      );
      // 仅转移属于本次连续杠链的活跃杠事件
      const chainIds = new Set();
      // 查找该轮杠链事件
      for (let i = state.kongEvents.length - 1; i >= 0; i--) {
        const kev = state.kongEvents[i];
        if (kev.owner === pd.fromSeat && kev.status === "ACTIVE") {
          chainIds.add(kev.id);
          transferable += kev.totalReceived;
          // 正常单次杠或连续杠均归于刚结束的同回合杠链；遇到他人杠则停止回溯
        } else if (kev.owner !== pd.fromSeat) {
          break;
        }
      }
      if (transferable > 0) {
        const shares = splitAmountBySeatOrder(transferable, pd.fromSeat, winners);
        for (let i = 0; i < shares.length; i++) {
          transferTeaPoints(state, pd.fromSeat, shares[i].seat, shares[i].amount, "CALL_TRANSFER", {
            chainId: pd.afterKongChainId,
          });
        }
        for (let i = 0; i < state.kongEvents.length; i++) {
          if (chainIds.has(state.kongEvents[i].id)) {
            state.kongEvents[i].status = "TRANSFERRED";
          }
        }
      }
    }

    if (state.mode === "xuezhan" && countActiveSeats(state) <= 1) {
      state.phase = "ROUND_END";
      state.endReason = "THREE_WINNERS";
      assertMahjongInvariants(state, TOTAL_SICHUAN_TILES);
      return state;
    }

    const lastWinner = winners[winners.length - 1];
    const nxt = nextActiveSeat(state, lastWinner);
    drawTileForSeat(state, nxt, false);
    assertMahjongInvariants(state, TOTAL_SICHUAN_TILES);
    return state;
  }

  // 2. 无胡牌 -> 检查直杠 / 碰牌 (由于无副露外第5张，最多仅一家有 2+ 张同牌)
  const claimers = Object.keys(pd.eligibleMap)
    .map(Number)
    .filter((s) => pd.choices[s] === "KONG" || pd.choices[s] === "PENG")
    .sort((a, b) => ((a - pd.fromSeat + 4) % 4) - ((b - pd.fromSeat + 4) % 4));

  if (claimers.length > 0) {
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
      cp.hand = sortHandUids(rest, cp.missingSuit);
      cp.melds.push({
        kind: "kong_direct",
        tileType: pd.tileType,
        uids: [...taken, pd.tileUid],
        fromSeat: pd.fromSeat,
      });

      // 直杠：点杠者支付 2 茶点分
      recordKongPayments(state, cSeat, "DIRECT_KONG", pd.tileType, [pd.fromSeat], 2);
      if (SEAT_COMPANIONS[cSeat]?.quotes?.kong) setBubble(state, cSeat, SEAT_COMPANIONS[cSeat].quotes.kong);

      drawTileForSeat(state, cSeat, true);
      assertMahjongInvariants(state, TOTAL_SICHUAN_TILES);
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
      cp.hand = sortHandUids(rest, cp.missingSuit);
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
      state.isReplacementDraw = false;
      state.activeKongChain = null;
      assertMahjongInvariants(state, TOTAL_SICHUAN_TILES);
      return state;
    }
  }

  // 3. 全部选择 PASS
  state.players[pd.fromSeat].river.push(pd.tileUid);
  state.pendingDiscard = null;
  const nxt = nextActiveSeat(state, pd.fromSeat);
  drawTileForSeat(state, nxt, false);
  assertMahjongInvariants(state, TOTAL_SICHUAN_TILES);
  return state;
}

/**
 * 牌墙摸空后的荒庄三步严格零和清算：
 * ① 查花猪 (赔在场非花猪各 32 茶点) -> ② 查大叫 (未听赔已听最大静态番值) -> ③ 未听/花猪原路退还 ACTIVE 杠分
 */
function runHuangzhuangSettlement(state) {
  const snapshots = state.players.map((p) => {
    if (p.exited) {
      return {
        seat: p.seat,
        inSettlement: false,
        isFlowerPig: false,
        isReady: true,
        bestFan: 0,
        bestPoints: 0,
      };
    }
    const isFlowerPig = hasMissingSuitTiles(p);
    const readyInfo = isFlowerPig
      ? { isReady: false, bestFan: 0, bestPoints: 0 }
      : evaluateBestReadyStaticInfo(p);
    return {
      seat: p.seat,
      inSettlement: true,
      isFlowerPig,
      isReady: readyInfo.isReady,
      bestFan: readyInfo.bestFan,
      bestPoints: readyInfo.bestPoints,
    };
  });

  const flowerTransfers = [];
  const dajiaoTransfers = [];
  const refundTransfers = [];

  // 第一步：查花猪 (在场花猪向在场非花猪支付 32 茶点)
  const flowerPigs = snapshots.filter((s) => s.inSettlement && s.isFlowerPig);
  const nonFlowerPigs = snapshots.filter((s) => s.inSettlement && !s.isFlowerPig);
  for (const pig of flowerPigs) {
    for (const clean of nonFlowerPigs) {
      const tr = transferTeaPoints(state, pig.seat, clean.seat, FLOWER_PIG_PENALTY, "CHA_HUA_ZHU");
      if (tr) flowerTransfers.push(tr);
    }
  }

  // 第二步：查大叫 (在场非花猪中，未听牌者向每位已听牌者支付其最高静态番茶点)
  const notReadyList = nonFlowerPigs.filter((s) => !s.isReady);
  const readyList = nonFlowerPigs.filter((s) => s.isReady);
  for (const unready of notReadyList) {
    for (const rdy of readyList) {
      const tr = transferTeaPoints(state, unready.seat, rdy.seat, rdy.bestPoints, "CHA_DA_JIAO", {
        bestFan: rdy.bestFan,
      });
      if (tr) dajiaoTransfers.push(tr);
    }
  }

  // 第三步：退税/退杠 (在场花猪或未听牌者，将其名下仍处于 ACTIVE 的杠分逐笔原路退还)
  const mustRefundSeats = new Set(
    snapshots.filter((s) => s.inSettlement && (s.isFlowerPig || !s.isReady)).map((s) => s.seat)
  );
  for (let i = 0; i < state.kongEvents.length; i++) {
    const kev = state.kongEvents[i];
    if (kev.status === "ACTIVE" && mustRefundSeats.has(kev.owner)) {
      for (let j = 0; j < kev.payments.length; j++) {
        const pay = kev.payments[j];
        const tr = transferTeaPoints(state, kev.owner, pay.from, pay.amount, "KONG_REFUND", {
          kongEventId: kev.id,
        });
        if (tr) refundTransfers.push(tr);
      }
      kev.status = "REFUNDED";
    }
  }

  state.huangzhuangReport = {
    snapshots,
    flowerTransfers,
    dajiaoTransfers,
    refundTransfers,
  };
  state.phase = "ROUND_END";
  state.endReason = "WALL_EXHAUSTED";
  return state;
}

/**
 * 实时计算玩家当前选牌（或已成听 13 张态）的 💡 听牌提示信息
 */
function getTingHintForPlayer(state, seat = 0, candidateDiscardUid = null) {
  const p = state.players[seat];
  let testHand13 = null;
  if (p.hand.length + p.melds.length * 3 === 13) {
    testHand13 = p.hand;
  } else if (candidateDiscardUid !== null && p.hand.includes(candidateDiscardUid)) {
    testHand13 = p.hand.filter((u) => u !== candidateDiscardUid);
  } else {
    return null;
  }

  for (let i = 0; i < testHand13.length; i++) {
    if (typeToSuit(testHand13[i] >> 2) === p.missingSuit) return null;
  }

  const waits = p.locked && p.lockedWaits.length > 0
    ? [...p.lockedWaits]
    : getStructuralWaits(testHand13, p.melds, { missingSuit: p.missingSuit, maxTypes: 27 });
  if (waits.length === 0) return null;

  const items = waits.map((wt) => {
    const ev = evaluateSichuanWin(testHand13, p.melds, wt, {}, p.missingSuit);
    const remaining = countUnseenTileCopies(state, seat, wt);
    return {
      tileType: wt,
      tileName: tileName(wt),
      fan: ev ? ev.fan : 0,
      points: ev ? ev.pointsPerPayer : 1,
      remaining,
    };
  });
  return items;
}

/**
 * AI 策略与蒙特卡洛评估策略选择器
 * - policy = "sloppy_random": 仅遵守优先打缺门规则的随手乱打基线 (开局随机选缺或次优定缺、不主动凑搭、随机舍牌)
 * - policy = "heuristic" | "cat" | "fox" | "whale": 智能定缺 + 向听进张效率 + 大番/避铳差异化权重
 */
function chooseAiMissingSuit(state, seat, policy = "heuristic", rng = Math.random) {
  const p = state.players[seat];
  if (policy === "sloppy_random") {
    return Math.floor(rng() * 3);
  }
  const role = policy === "cat" || policy === "fox" || policy === "whale" ? policy : SEAT_COMPANIONS[seat].id;
  return recommendMissingSuit(p.hand, role);
}

function estimateDiscardDanger(state, viewerSeat, tileType) {
  // 若牌河中刚出现过很多该牌，剩余少、点炮率低；若中张生张且牌墙后半段有人多副露/锁手，则危险度高
  const unseen = countUnseenTileCopies(state, viewerSeat, tileType);
  if (unseen === 0) return 0; // 现物绝张相对安全
  const rank = (tileType % 9) + 1;
  const centerRisk = rank >= 3 && rank <= 7 ? 1.4 : rank === 2 || rank === 8 ? 1.0 : 0.65;
  let threatOpponents = 0;
  for (let s = 0; s < 4; s++) {
    if (s === viewerSeat || state.players[s].exited) continue;
    const op = state.players[s];
    // 若该对手已打出过不少该门花色，可能就是他的定缺门 (极安全!)
    if (op.missingSuit === typeToSuit(tileType)) continue;
    if (op.locked || op.melds.length >= 2 || state.wall.length < 24) {
      threatOpponents++;
    }
  }
  return centerRisk * threatOpponents * (0.6 + unseen * 0.22);
}

function chooseAiSelfAction(state, seat, policy = "heuristic", rng = Math.random) {
  const legal = getLegalSelfActions(state, seat);
  const p = state.players[seat];

  if (policy === "sloppy_random") {
    // 随机随手基线：有胡偶尔能看到胡(55%)，不细算碰杠，合法牌中随机丢一张
    if (legal.canHu && rng() < 0.55) {
      return { type: "SELF_HU" };
    }
    const pick = legal.legalDiscardUids[Math.floor(rng() * legal.legalDiscardUids.length)];
    return { type: "DISCARD", tileUid: pick };
  }

  // 智能启发式 & 三萌娘性格：有胡必胡！
  if (legal.canHu) {
    return { type: "SELF_HU" };
  }

  // 检查暗杠 / 巴杠是否不破坏向听数
  if (legal.kongActions.length > 0) {
    const curCounts = countsFromUids(p.hand, new Int8Array(34));
    const curShanten = computeShanten(curCounts, p.melds.length, {
      missingSuit: p.missingSuit,
      maxTypes: 27,
    });
    for (const ka of legal.kongActions) {
      if (p.locked) {
        return { type: "CONCEALED_KONG", tileType: ka.tileType };
      }
      if (ka.kind === "ADDED_KONG") {
        // 雪团在残局若巴杠生张极度危险会谨慎，平时积极巴杠收茶点
        if (policy === "fox" && estimateDiscardDanger(state, seat, ka.tileType) > 3.6) {
          continue;
        }
        return { type: "ADDED_KONG", tileType: ka.tileType };
      }
      if (ka.kind === "CONCEALED_KONG") {
        curCounts[ka.tileType] -= 4;
        const afterSh = computeShanten(curCounts, p.melds.length + 1, {
          missingSuit: p.missingSuit,
          maxTypes: 27,
        });
        curCounts[ka.tileType] += 4;
        if (afterSh <= curShanten) {
          return { type: "CONCEALED_KONG", tileType: ka.tileType };
        }
      }
    }
  }

  if (legal.legalDiscardUids.length === 1) {
    return { type: "DISCARD", tileUid: legal.legalDiscardUids[0] };
  }

  // 若汐汐 (whale) 温和新手友好，有 18% 概率选次优牌给玩家留出舒适胡牌空间
  const counts = countsFromUids(p.hand, new Int8Array(34));
  const candidatesByType = new Map();
  for (let i = 0; i < legal.legalDiscardUids.length; i++) {
    const u = legal.legalDiscardUids[i];
    const t = u >> 2;
    if (!candidatesByType.has(t)) candidatesByType.set(t, u);
  }

  // 统计主花色占比 (供奶橘冲清一色加权)
  const suitCounts = [0, 0, 0];
  for (let t = 0; t < 27; t++) suitCounts[typeToSuit(t)] += counts[t];
  for (const m of p.melds) suitCounts[typeToSuit(m.tileType)] += 3;
  const dominantSuit = suitCounts[0] >= suitCounts[1] && suitCounts[0] >= suitCounts[2]
    ? 0
    : suitCounts[1] >= suitCounts[2]
    ? 1
    : 2;
  const dominantTotal = suitCounts[dominantSuit];

  const scored = [];
  const holdingMissing = hasMissingSuitTiles(p);
  for (const [t, uid] of candidatesByType.entries()) {
    const origCount = counts[t];
    counts[t]--;
    const sh = computeShanten(counts, p.melds.length, {
      missingSuit: p.missingSuit,
      maxTypes: 27,
    });

    // 计算有效进张宽度 (ukeire): 能使向听数进一步下降的未见牌总张数 (打缺门阶段仅比较孤张危险度，省去内层枚举提速)
    let ukeire = 0;
    if (!holdingMissing) {
      for (let drawT = 0; drawT < 27; drawT++) {
        if (typeToSuit(drawT) === p.missingSuit) continue;
        const rem = countUnseenTileCopies(state, seat, drawT);
        if (rem <= 0) continue;
        counts[drawT]++;
        const nextSh = computeShanten(counts, p.melds.length, {
          missingSuit: p.missingSuit,
          maxTypes: 27,
        });
        counts[drawT]--;
        if (nextSh < sh) ukeire += rem;
      }
    }
    counts[t]++;

    const rank = (t % 9) + 1;
    const centerKeep = 4 - Math.abs(5 - rank); // 0..4, 优先留中张丢幺九孤张
    const danger = estimateDiscardDanger(state, seat, t);

    let util = -sh * 100 + ukeire * 3.4 - centerKeep * 0.4;
    // 熟练策略与奶橘懂得保护根(3/4张)与冲清一色番值
    if (policy === "heuristic" || policy === "cat") {
      if (origCount >= 3) util -= 9.5; // 保护刻子与根 (+1番)
      else if (origCount === 2) util -= 2.2; // 轻度保护对子
      if (dominantTotal >= 9 && typeToSuit(t) !== dominantSuit) {
        util += policy === "cat" ? 26 : 14;
      }
    }
    if (policy === "fox" || policy === "heuristic") {
      const defWeight = policy === "fox" ? 3.4 : 2.6;
      util -= danger * defWeight;
    }

    scored.push({ uid, tileType: t, util });
  }

  scored.sort((a, b) => b.util - a.util);
  if (policy === "whale" && scored.length >= 2 && rng() < 0.38) {
    const pickIdx = Math.min(scored.length - 1, 1 + (rng() < 0.35 ? 1 : 0));
    return { type: "DISCARD", tileUid: scored[pickIdx].uid };
  }
  return { type: "DISCARD", tileUid: scored[0].uid };
}

function chooseAiReaction(state, seat, policy = "heuristic", rng = Math.random) {
  if (state.phase === "ROB_KONG_WINDOW") {
    if (policy === "sloppy_random") return rng() < 0.5 ? "HU" : "PASS";
    return "HU";
  }

  const pd = state.pendingDiscard;
  const elig = pd.eligibleMap[seat];
  if (!elig) return "PASS";

  if (policy === "sloppy_random") {
    if (elig.canHu && rng() < 0.55) return "HU";
    if (elig.canPeng && rng() < 0.25) return "PENG";
    return "PASS";
  }

  if (elig.canHu) return "HU";

  const p = state.players[seat];
  const curCounts = countsFromUids(p.hand, new Int8Array(34));
  const curSh = computeShanten(curCounts, p.melds.length, {
    missingSuit: p.missingSuit,
    maxTypes: 27,
  });

  if (elig.canKong) {
    curCounts[pd.tileType] -= 3;
    const afterKongSh = computeShanten(curCounts, p.melds.length + 1, {
      missingSuit: p.missingSuit,
      maxTypes: 27,
    });
    curCounts[pd.tileType] += 3;
    if (afterKongSh <= curSh) return "KONG";
  }

  if (elig.canPeng) {
    // 模拟碰牌并打出最优一张后的向听数是否严格前进 (或奶橘同色积极碰牌)
    curCounts[pd.tileType] -= 2;
    let bestAfterPengSh = 8;
    for (let t = 0; t < 27; t++) {
      if (curCounts[t] <= 0) continue;
      curCounts[t]--;
      const sh = computeShanten(curCounts, p.melds.length + 1, {
        missingSuit: p.missingSuit,
        maxTypes: 27,
      });
      curCounts[t]++;
      if (sh < bestAfterPengSh) bestAfterPengSh = sh;
    }
    curCounts[pd.tileType] += 2;

    if (bestAfterPengSh < curSh) return "PENG";
    if (policy === "cat" && bestAfterPengSh === curSh && curSh <= 1) return "PENG";
  }

  return "PASS";
}

/**
 * 换算 PawMiniGameBridge/v1 治愈结算奖励 (严格落在 coins: 10..55, fish: 1..2, loveDelta: 10..20)
 */
function buildSichuanBridgeResult(state, durationSec = 65) {
  const playerNet = state.scores[0];
  const p0 = state.players[0];
  const winCount = p0.winHistory.length;
  const maxFan = p0.winHistory.reduce((mx, w) => Math.max(mx, w.fan), 0);

  let coins = 14;
  if (playerNet < 0) {
    // 即使局内茶点负分，仍给予 10..18 枚暖心茶点保底币，零挫败感
    coins = Math.max(10, Math.min(18, 16 + Math.round(playerNet / 16)));
  } else if (playerNet === 0 && winCount === 0) {
    coins = 20;
  } else {
    coins = Math.min(55, Math.max(28, 28 + Math.round(playerNet * 0.45) + maxFan * 3 + Math.min(6, winCount * 2)));
  }

  const fish = playerNet > 0 || maxFan >= 2 ? 2 : 1;
  const loveDelta = playerNet > 0 ? 20 : 10;
  const unlockedStickerId = winCount >= 1 && playerNet >= 0 ? "sticker_sichuan_mahjong" : null;
  // 用于蒙特卡洛统一正向策略得分对比的非负综合表现分
  const performanceScore = Math.max(12, Math.round(60 + playerNet * 2.2 + winCount * 24 + maxFan * 10));

  return {
    resultId: `paw_sichuan_mahjong_${state.mode}_${state.seed}_${state.stepCount}`,
    gameId: "paw_sichuan_mahjong",
    score: performanceScore,
    coins,
    fish,
    loveDelta,
    unlockedStickerId,
    durationSec: Math.max(5, Math.round(durationSec)),
    completed: true,
    meta: {
      mode: state.mode,
      netTeaPoints: playerNet,
      winCount,
      maxFan,
      scores: [...state.scores],
    },
  };
}

module.exports = Object.assign(module.exports || {}, {
  TOTAL_SICHUAN_TILES,
  MAX_SICHUAN_FAN,
  FLOWER_PIG_PENALTY,
  SEAT_COMPANIONS,
  recommendMissingSuit,
  hasMissingSuitTiles,
  evaluateSichuanWin,
  evaluateBestReadyStaticInfo,
  countUnseenTileCopies,
  createSichuanGame,
  countActiveSeats,
  nextActiveSeat,
  submitMissingSuit,
  getLegalSelfActions,
  applySelfAction,
  submitRobKongResponse,
  submitDiscardResponse,
  runHuangzhuangSettlement,
  getTingHintForPlayer,
  chooseAiMissingSuit,
  chooseAiSelfAction,
  chooseAiReaction,
  buildSichuanBridgeResult
});
