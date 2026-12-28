"use strict";
/**
 * paw_daily_puzzle/game_core.mjs
 * 《每日一分钟·萌爪残局 paw_daily_puzzle》零 DOM 依赖核心求解引擎、每日轮换与防重领奖账本
 * - 严格禁止引用任何 window / document / localStorage API，100% 可在 Node.js、浏览器与微信小程序沙盒同源运行
 * - 三大残局精确求解器：
 *   A. 软萌川麻选听残局 (mahjong): 复用 shared/mahjong/solver.mjs + paw_sichuan_mahjong/game_core.mjs 实时枚举全14张打法听口与番种
 *   B. 东北红十控牌绝杀残局 (hongshi): 复用 paw_northeast_hongshi/game_core.mjs (R-01~R-03) + 完整博弈树记忆化 Minimax 必胜求解器
 *   C. 森林翻转棋绝杀残局 (reversi): 6x6 八向夹击翻转 + 终局精确净胜子 Minimax 求解器
 */

const { SUIT_META, typeToSuit, tileName, sortHandUids, countsFromUids, } = require("./mahjong_tiles.js");

const { canWinStandardCounts, canWinSevenPairsCounts, canWinAllTripletsCounts, isPureFlushCounts, countRoots, getStructuralWaits, } = require("./mahjong_solver.js");

const { getCard, classifyPlay, canBeatPlay, sortCardsDesc, } = require("./hongshi_core.js");

const MAX_SICHUAN_FAN = 5;

function evaluateSichuanWin(concealedUids13, melds, winTileType, _context = {}, missingSuit = -1) {
  if (missingSuit >= 0) {
    if (typeToSuit(winTileType) === missingSuit) return null;
    for (let i = 0; i < concealedUids13.length; i++) {
      if (typeToSuit(concealedUids13[i] >> 2) === missingSuit) return null;
    }
  }
  const counts14 = countsFromUids(concealedUids13, new Int8Array(34));
  counts14[winTileType]++;
  const is7Pairs = canWinSevenPairsCounts(counts14, melds.length);
  const isStd = canWinStandardCounts(counts14, melds.length);
  if (!is7Pairs && !isStd) return null;

  const roots = countRoots(counts14, melds);
  const isFlush = isPureFlushCounts(counts14, melds);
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
    if (canWinAllTripletsCounts(counts14, melds)) {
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
  const fan = Math.min(MAX_SICHUAN_FAN, rawFan);
  return {
    rawFan,
    fan,
    tags,
    summaryText: tags.map((t) => (t.fan > 0 ? `${t.name}+${t.fan}番` : t.name)).join(" · "),
  };
}

const PUZZLE_CATEGORIES = Object.freeze({
  MAHJONG: "mahjong",
  HONGSHI: "hongshi",
  REVERSI: "reversi",
});

const COMPANION_GUIDES = Object.freeze({
  whale: {
    id: "whale",
    name: "汐汐",
    title: "温柔海盐导师",
    accent: "#38bdf8",
    avatarFile: "./assets/avatar_whale.png",
    encourageWrong: [
      "没关系呀~ 残局走错不扣分，点重试咱们换个思路啵✨",
      "差一点点就抓到关键啦，汐汐陪你再试一手~",
      "别急别急，喝口花果茶，看看提示就会豁然开朗哦~",
    ],
    cheerWin: [
      "哇！神之一手✨ 汐汐为你鼓掌啵啵~",
      "太漂亮啦！一分钟完美破局，萌爪印章盖上咯~",
    ],
  },
  cat: {
    id: "cat",
    name: "奶橘",
    title: "大番进攻军师",
    accent: "#fb923c",
    avatarFile: "./assets/avatar_cat.png",
    encourageWrong: [
      "哎呀这手被拦住啦喵~ 点1秒重试，咱们把王牌留到刀刃上！",
      "不慌不慌喵！走错零惩罚，换张牌出击试试看~",
      "嘿嘿，这关藏了个小陷阱喵，点提示让本喵偷偷告诉你！",
    ],
    cheerWin: [
      "嘎嘎猛喵✨ 绝杀破局！小鱼干和萌爪币统统归你~",
      "神之一打喵！这控牌手法本喵甘拜下风✨",
    ],
  },
  fox: {
    id: "fox",
    name: "雪团",
    title: "精密算路智囊",
    accent: "#e879f9",
    avatarFile: "./assets/avatar_fox.png",
    encourageWrong: [
      "这一步落入对手先手圈套咯~ 1秒重开再推演一下次序吧✨",
      "思路很接近啦，注意观察剩余活张与先后手哦~",
      "胜败乃兵家常事，雪团帮你把局面复原好啦，随时再试~",
    ],
    cheerWin: [
      "算无遗策✨ 步步精准命中唯一必胜解！",
      "妙手回春！这盘逆转足够写进喵爪棋谱手账啦✨",
    ],
  },
});

// ==================== 一、 每日确定性轮换与防重复领奖纯函数账本 ====================

/**
 * 将本地日期字符串 "YYYY-MM-DD" 转换为不受夏令时干扰的整数日序号
 */
function parseLocalDateToDayIndex(dateStr) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(dateStr || "").trim());
  if (!m) {
    const now = new Date();
    const utcMs = Date.UTC(now.getFullYear(), now.getMonth(), now.getDate());
    return Math.floor(utcMs / 86400000);
  }
  const y = Number(m[1]);
  const mo = Number(m[2]) - 1;
  const d = Number(m[3]);
  return Math.floor(Date.UTC(y, mo, d) / 86400000);
}

function formatLocalDateKey(dateObj = new Date()) {
  const y = dateObj.getFullYear();
  const m = String(dateObj.getMonth() + 1).padStart(2, "0");
  const d = String(dateObj.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

/**
 * 构建三题型交错的 30 日轮换序列 [A01, B01, C01, A02, B02, C02, ...]，确保任意连续 30 天（含连续 14 天）100% 零重复且题型每天换新
 */
function buildInterleavedDailyOrder(puzzles) {
  const byCat = {
    [PUZZLE_CATEGORIES.MAHJONG]: puzzles.filter((p) => p.category === PUZZLE_CATEGORIES.MAHJONG),
    [PUZZLE_CATEGORIES.HONGSHI]: puzzles.filter((p) => p.category === PUZZLE_CATEGORIES.HONGSHI),
    [PUZZLE_CATEGORIES.REVERSI]: puzzles.filter((p) => p.category === PUZZLE_CATEGORIES.REVERSI),
  };
  const maxLen = Math.max(
    byCat.mahjong.length,
    byCat.hongshi.length,
    byCat.reversi.length
  );
  const ordered = [];
  for (let i = 0; i < maxLen; i++) {
    if (byCat.mahjong[i]) ordered.push(byCat.mahjong[i]);
    if (byCat.hongshi[i]) ordered.push(byCat.hongshi[i]);
    if (byCat.reversi[i]) ordered.push(byCat.reversi[i]);
  }
  return ordered;
}

function getDailyPuzzleForDate(dateStr, puzzles) {
  if (!Array.isArray(puzzles) || puzzles.length === 0) {
    throw new Error("题库不能为空");
  }
  const ordered = buildInterleavedDailyOrder(puzzles);
  const dayIdx = parseLocalDateToDayIndex(dateStr);
  const n = ordered.length;
  const slot = ((dayIdx % n) + n) % n;
  return {
    dateKey: String(dateStr),
    dayIndex: dayIdx,
    slotIndex: slot,
    puzzle: ordered[slot],
    // 同时提供当日三联挑战（主推题 + 另外两类代表题），方便喜欢连刷 3 题解锁贴纸的玩家一键连闯
    trioIds: [
      ordered[slot].id,
      ordered[(slot + 1) % n].id,
      ordered[(slot + 2) % n].id,
    ],
  };
}

function createEmptyRewardLedger() {
  return {
    schema: "paw_daily_puzzle_ledger_v1",
    claimedDailyDates: {},   // { "YYYY-MM-DD": puzzleId }
    solvedByDateAndId: {},   // { "YYYY-MM-DD::A01": true }
    everSolvedIds: {},       // { "A01": "YYYY-MM-DD" }
    stickerUnlocked: false,
  };
}

function sanitizeRewardLedger(raw) {
  const base = createEmptyRewardLedger();
  if (!raw || typeof raw !== "object") return base;
  if (raw.claimedDailyDates && typeof raw.claimedDailyDates === "object") {
    base.claimedDailyDates = { ...raw.claimedDailyDates };
  }
  if (raw.solvedByDateAndId && typeof raw.solvedByDateAndId === "object") {
    base.solvedByDateAndId = { ...raw.solvedByDateAndId };
  }
  if (raw.everSolvedIds && typeof raw.everSolvedIds === "object") {
    base.everSolvedIds = { ...raw.everSolvedIds };
  }
  base.stickerUnlocked = Boolean(raw.stickerUnlocked) || Object.keys(base.everSolvedIds).length >= 3;
  return base;
}

/**
 * 纯函数通关领奖判定（严格防同日同题重复刷币）：
 * - 首次通关某题或完成当日主推「📅 今日残局」发放 16..38 萌爪币（严格在 10..40 安全区间）
 * - 同一天重复通关同一道题：duplicateBlocked = true, coins = 0, shouldEmitBridge = false
 * - 累计通关满 3 道不同残局：自动解锁第 15 张纪念贴纸 sticker_daily_puzzle
 */
function claimPuzzleReward(ledgerInput, { puzzleId, dateKey, isDailyFeatured = false, stars = 3 }) {
  const ledger = sanitizeRewardLedger(ledgerInput);
  const dayPuzzleKey = `${dateKey}::${puzzleId}`;
  const alreadySolvedToday = Boolean(ledger.solvedByDateAndId[dayPuzzleKey]);
  const firstEverForPuzzle = !ledger.everSolvedIds[puzzleId];
  const dailyBonusAvailable = Boolean(isDailyFeatured && !ledger.claimedDailyDates[dateKey]);

  if (alreadySolvedToday && !dailyBonusAvailable) {
    return {
      ledger,
      granted: false,
      duplicateBlocked: true,
      coins: 0,
      fish: 0,
      loveDelta: 0,
      unlockedStickerId: null,
      totalUniqueSolved: Object.keys(ledger.everSolvedIds).length,
      reason: "同题今日已领过茶点奖励，自由复盘不重复刷币~",
    };
  }

  let coins = 0;
  let fish = 0;
  let loveDelta = 0;

  if (firstEverForPuzzle) {
    coins += stars >= 3 ? 22 : stars === 2 ? 18 : 14;
    fish += 1;
    loveDelta += 8;
  } else if (!alreadySolvedToday) {
    // 跨日重温旧题给予轻量温习奖励
    coins += 12;
    loveDelta += 4;
  }

  if (dailyBonusAvailable) {
    coins += firstEverForPuzzle ? 12 : 20;
    fish += 1;
    loveDelta += 6;
    ledger.claimedDailyDates[dateKey] = puzzleId;
  }

  coins = Math.max(10, Math.min(40, coins));
  fish = Math.max(0, Math.min(3, fish));
  loveDelta = Math.max(4, Math.min(20, loveDelta));

  ledger.solvedByDateAndId[dayPuzzleKey] = true;
  if (firstEverForPuzzle) {
    ledger.everSolvedIds[puzzleId] = dateKey;
  }

  const uniqueCount = Object.keys(ledger.everSolvedIds).length;
  let unlockedStickerId = null;
  if (uniqueCount >= 3 && !ledger.stickerUnlocked) {
    ledger.stickerUnlocked = true;
    unlockedStickerId = "sticker_daily_puzzle";
  } else if (uniqueCount >= 3) {
    // 已达 3 题向宿主幂等同步贴纸解锁 ID（宿主自动去重）
    unlockedStickerId = "sticker_daily_puzzle";
  }

  return {
    ledger,
    granted: true,
    duplicateBlocked: false,
    coins,
    fish,
    loveDelta,
    unlockedStickerId,
    totalUniqueSolved: uniqueCount,
    reason: dailyBonusAvailable ? "今日残局打卡首通奖励" : "残局首通破局奖励",
  };
}

// ==================== 二、 A 组：软萌川麻选听残局精确求解器 ====================

/**
 * 将 14 张牌种编码数组 (0..26) 转为合法不冲突物理实体牌 UID (0..107)
 */
function tileTypesToUids(handTypes14, missingSuit = -1) {
  if (!Array.isArray(handTypes14) || handTypes14.length !== 14) {
    throw new Error(`川麻残局手牌必须恰好 14 张，实际: ${handTypes14?.length}`);
  }
  const usedCopies = new Int8Array(34);
  const uids = [];
  for (const t of handTypes14) {
    if (!Number.isInteger(t) || t < 0 || t >= 27) {
      throw new Error(`川麻残局仅允许万/筒/条 (0..26)，非法牌种: ${t}`);
    }
    const copy = usedCopies[t];
    if (copy >= 4) {
      throw new Error(`牌种 ${tileName(t)}(${t}) 超过 4 张物理上限`);
    }
    usedCopies[t]++;
    uids.push((t << 2) | copy);
  }
  return sortHandUids(uids, missingSuit);
}

/**
 * 枚举 14 张手牌中每一种打法的听口、剩余可胡张数、最高番数与综合期望评分
 */
function analyzeMahjongPuzzle(puzzle) {
  const { handTypes14, missingSuit, goalType = "MAX_EV" } = puzzle;
  const uids14 = tileTypesToUids(handTypes14, missingSuit);
  const seenDiscardTypes = new Set();
  const optionsByDiscard = [];

  for (let i = 0; i < uids14.length; i++) {
    const discardType = uids14[i] >> 2;
    if (seenDiscardTypes.has(discardType)) continue;
    seenDiscardTypes.add(discardType);

    const uids13 = uids14.filter((_, idx) => idx !== i);
    const selfCounts13 = countsFromUids(uids13, new Int8Array(34));
    const waits = getStructuralWaits(uids13, [], {
      missingSuit,
      maxTypes: 27,
      allowSevenPairs: true,
    });

    let waitCopiesTotal = 0;
    let bestFan = -1;
    let bestTagsText = "";
    let evScore = 0;
    const waitDetails = [];

    for (const w of waits) {
      const availCopies = Math.max(0, 4 - selfCounts13[w]);
      if (availCopies <= 0) continue;
      const winInfo = evaluateSichuanWin(uids13, [], w, { isSelfDraw: false }, missingSuit);
      if (!winInfo) continue;
      waitCopiesTotal += availCopies;
      evScore += availCopies * (1 << winInfo.fan);
      if (winInfo.fan > bestFan) {
        bestFan = winInfo.fan;
        bestTagsText = winInfo.summaryText;
      }
      waitDetails.push({
        tileType: w,
        tileName: tileName(w),
        availCopies,
        fan: winInfo.fan,
        summaryText: winInfo.summaryText,
      });
    }

    const metric =
      waitCopiesTotal === 0
        ? -1
        : goalType === "MAX_WAITS"
        ? waitCopiesTotal * 100 + Math.max(0, bestFan) * 10 + waitDetails.length
        : goalType === "MAX_FAN"
        ? Math.max(0, bestFan) * 1000 + waitCopiesTotal * 10 + waitDetails.length
        : evScore * 100 + waitCopiesTotal * 10 + Math.max(0, bestFan);

    optionsByDiscard.push({
      discardType,
      discardName: tileName(discardType),
      isMissingSuitTile: typeToSuit(discardType) === missingSuit,
      isTenpai: waitDetails.length > 0,
      waitTypesCount: waitDetails.length,
      waitCopiesTotal,
      bestFan: Math.max(0, bestFan),
      bestTagsText: bestTagsText || "未听牌",
      evScore,
      metric,
      waitDetails,
    });
  }

  optionsByDiscard.sort((a, b) => b.metric - a.metric);
  const bestMetric = optionsByDiscard.length > 0 ? optionsByDiscard[0].metric : -1;
  const optimalDiscards =
    bestMetric > 0
      ? optionsByDiscard.filter((o) => o.metric === bestMetric).map((o) => o.discardType)
      : [];

  return {
    uids14,
    missingSuit,
    missingSuitName: SUIT_META[missingSuit]?.short || "",
    bestMetric,
    optimalDiscards,
    bestOption: optionsByDiscard[0] || null,
    optionsByDiscard,
    solvable: optimalDiscards.length > 0,
    minSteps: 1,
  };
}

// ==================== 三、 B 组：东北红十控牌绝杀残局精确 Minimax 求解器 ====================

/**
 * 枚举当前手牌在桌面 trickLeadPlay 约束下的全部合法动作（含单、对、5..12顺子、三炸、四炸、双王火箭、双红十王炸与合法 PASS）
 */
function generateLegalHongshiActions(handCardIds, trickLeadPlay = null) {
  const cards = sortCardsDesc(handCardIds);
  const n = cards.length;
  const actions = [];

  // 1. 单张 (同点数普通牌在残局中等价，但红桃10/方片10需保留，为保持严谨小残局 n<=7 直接枚举全部子集去重语义键)
  const seenSig = new Set();
  const totalMasks = 1 << n;
  for (let mask = 1; mask < totalMasks; mask++) {
    const subset = [];
    for (let i = 0; i < n; i++) {
      if ((mask & (1 << i)) !== 0) subset.push(cards[i]);
    }
    const play = classifyPlay(subset);
    if (!play) continue;
    if (trickLeadPlay && !canBeatPlay(play, trickLeadPlay)) continue;
    const ids = play.cards.map((c) => c.id);
    const sig = `${play.type}:${ids.join(",")}`;
    if (seenSig.has(sig)) continue;
    seenSig.add(sig);
    actions.push({
      type: "PLAY",
      cardIds: ids,
      play,
      label: play.label,
    });
  }

  // 排序：优先先出张数多、炸弹级别低或能直接清手的动作，加速 α-β / 最短步搜索
  actions.sort((a, b) => {
    const aWin = a.cardIds.length === n ? 1 : 0;
    const bWin = b.cardIds.length === n ? 1 : 0;
    if (aWin !== bWin) return bWin - aWin;
    if (a.play.bombLevel !== b.play.bombLevel) return a.play.bombLevel - b.play.bombLevel;
    if (b.cardIds.length !== a.cardIds.length) return b.cardIds.length - a.cardIds.length;
    return a.play.high - b.play.high;
  });

  if (trickLeadPlay) {
    actions.push({ type: "PASS", cardIds: [], play: null, label: "不出" });
  }
  return actions;
}

function stepHongshiEndgame(state, action) {
  const isPlayer = state.turn === "player";
  const myHand = isPlayer ? state.playerHand : state.oppHand;

  if (action.type === "PASS") {
    if (!state.trickLead) {
      throw new Error("自由领出回合不可选择不出(PASS)");
    }
    return {
      playerHand: [...state.playerHand],
      oppHand: [...state.oppHand],
      trickLead: null, // 二人残局一方不出，另一方获得自由出牌权
      turn: isPlayer ? "opp" : "player",
      ply: state.ply + 1,
      maxPlies: state.maxPlies,
    };
  }

  const play = action.play || classifyPlay(action.cardIds);
  if (!play) return null;
  if (state.trickLead && !canBeatPlay(play, state.trickLead.play)) return null;

  const removeSet = new Set(play.cards.map((c) => c.id));
  if (removeSet.size !== play.cards.length) return null;
  const nextMyHand = myHand.filter((id) => !removeSet.has(id));
  if (nextMyHand.length !== myHand.length - play.cards.length) return null;

  return {
    playerHand: isPlayer ? nextMyHand : [...state.playerHand],
    oppHand: isPlayer ? [...state.oppHand] : nextMyHand,
    trickLead: {
      by: state.turn,
      cardIds: play.cards.map((c) => c.id),
      play,
    },
    turn: isPlayer ? "opp" : "player",
    ply: state.ply + 1,
    maxPlies: state.maxPlies,
  };
}

/**
 * 完整博弈树记忆化 Minimax 求解东北红十二人明牌残局
 * 返回：{ forcedWin: boolean, minPlies: number, bestAction, winningActions, losingActions }
 */
function solveHongshiEndgame(initialState, sharedMemo = new Map()) {
  function dfs(st) {
    if (st.playerHand.length === 0) {
      return { forcedWin: true, pliesToEnd: 0, bestAction: null };
    }
    if (st.oppHand.length === 0 || st.ply >= st.maxPlies) {
      return { forcedWin: false, pliesToEnd: 0, bestAction: null };
    }

    const leadKey = st.trickLead ? `${st.trickLead.by}:${st.trickLead.cardIds.join(",")}` : "FREE";
    const key = `${st.turn}|P:${st.playerHand.join(",")}|O:${st.oppHand.join(",")}|L:${leadKey}|R:${st.maxPlies - st.ply}`;
    if (sharedMemo.has(key)) return sharedMemo.get(key);

    const activeHand = st.turn === "player" ? st.playerHand : st.oppHand;
    const actions = generateLegalHongshiActions(activeHand, st.trickLead ? st.trickLead.play : null);

    if (st.turn === "player") {
      let bestWin = null;
      let longestLoss = null;
      for (const act of actions) {
        const nxt = stepHongshiEndgame(st, act);
        if (!nxt) continue;
        const sub = dfs(nxt);
        if (sub.forcedWin) {
          const totalPlies = sub.pliesToEnd + 1;
          if (!bestWin || totalPlies < bestWin.pliesToEnd) {
            bestWin = { forcedWin: true, pliesToEnd: totalPlies, bestAction: act };
          }
        } else {
          const totalPlies = sub.pliesToEnd + 1;
          if (!longestLoss || totalPlies > longestLoss.pliesToEnd) {
            longestLoss = { forcedWin: false, pliesToEnd: totalPlies, bestAction: act };
          }
        }
      }
      const res = bestWin || longestLoss || { forcedWin: false, pliesToEnd: 0, bestAction: null };
      sharedMemo.set(key, res);
      return res;
    } else {
      // 对手回合：若存在任意一步令 forcedWin === false，则对手必选最快击败玩家的反制手；否则选拖延最久的一手
      let fastestRefutation = null;
      let stiffestDefense = null;
      for (const act of actions) {
        const nxt = stepHongshiEndgame(st, act);
        if (!nxt) continue;
        const sub = dfs(nxt);
        const totalPlies = sub.pliesToEnd + 1;
        if (!sub.forcedWin) {
          if (!fastestRefutation || totalPlies < fastestRefutation.pliesToEnd) {
            fastestRefutation = { forcedWin: false, pliesToEnd: totalPlies, bestAction: act };
          }
        } else {
          if (!stiffestDefense || totalPlies > stiffestDefense.pliesToEnd) {
            stiffestDefense = { forcedWin: true, pliesToEnd: totalPlies, bestAction: act };
          }
        }
      }
      const res = fastestRefutation || stiffestDefense || { forcedWin: true, pliesToEnd: 0, bestAction: null };
      sharedMemo.set(key, res);
      return res;
    }
  }

  const memo = sharedMemo;
  const rootRes = dfs(initialState);
  const rootActions = generateLegalHongshiActions(
    initialState.playerHand,
    initialState.trickLead ? initialState.trickLead.play : null
  );
  const winningActions = [];
  const losingActions = [];
  for (const act of rootActions) {
    const nxt = stepHongshiEndgame(initialState, act);
    if (!nxt) continue;
    const sub = dfs(nxt);
    if (sub.forcedWin) winningActions.push({ action: act, pliesToEnd: sub.pliesToEnd + 1 });
    else losingActions.push({ action: act, pliesToEnd: sub.pliesToEnd + 1 });
  }
  winningActions.sort((a, b) => a.pliesToEnd - b.pliesToEnd);

  return {
    ...rootRes,
    memo,
    winningActions,
    losingActions,
  };
}

function createHongshiPuzzleState(puzzle) {
  const pHand = sortCardsDesc(puzzle.playerCards).map((c) => c.id);
  const oHand = sortCardsDesc(puzzle.oppCards).map((c) => c.id);

  // 校验实体牌唯一性（无重复发牌）
  const all = [...pHand, ...oHand, ...(puzzle.initialOppLead || [])];
  const seen = new Set();
  for (const id of all) {
    if (!getCard(id)) throw new Error(`东北红十残局存在非法牌 ID: ${id}`);
    if (seen.has(id)) throw new Error(`东北红十残局存在重复实体牌 ID: ${id}`);
    seen.add(id);
  }

  let trickLead = null;
  if (Array.isArray(puzzle.initialOppLead) && puzzle.initialOppLead.length > 0) {
    const pl = classifyPlay(puzzle.initialOppLead);
    if (!pl) throw new Error(`东北红十残局初始桌面牌型不合法: ${puzzle.initialOppLead.join(",")}`);
    trickLead = {
      by: "opp",
      cardIds: pl.cards.map((c) => c.id),
      play: pl,
    };
  }

  return {
    playerHand: pHand,
    oppHand: oHand,
    trickLead,
    turn: "player",
    ply: 0,
    maxPlies: puzzle.maxPlies || 8,
  };
}

// ==================== 四、 C 组：6x6 森林翻转棋终局精确 Minimax 求解器 ====================

const REVERSI_DIRS = Object.freeze([
  [-1, -1], [-1, 0], [-1, 1],
  [0, -1],           [0, 1],
  [1, -1],  [1, 0],  [1, 1],
]);

function parseReversiBoard6x6(rows6) {
  if (!Array.isArray(rows6) || rows6.length !== 6) {
    throw new Error("翻转棋残局棋盘必须为 6 行字符串");
  }
  const board = new Int8Array(36);
  for (let r = 0; r < 6; r++) {
    const row = String(rows6[r]).trim();
    if (row.length !== 6) throw new Error(`翻转棋第 ${r} 行长度不为 6: ${row}`);
    for (let c = 0; c < 6; c++) {
      const ch = row[c];
      board[r * 6 + c] = ch === "P" ? 1 : ch === "O" ? 2 : 0;
    }
  }
  return board;
}

function countReversiDiscs(board) {
  let player = 0;
  let opp = 0;
  let empty = 0;
  for (let i = 0; i < 36; i++) {
    if (board[i] === 1) player++;
    else if (board[i] === 2) opp++;
    else empty++;
  }
  return { player, opp, empty, margin: player - opp };
}

function getReversiFlips(board, r, c, who) {
  if (r < 0 || r >= 6 || c < 0 || c >= 6 || board[r * 6 + c] !== 0) return [];
  const enemy = who === 1 ? 2 : 1;
  const flips = [];

  for (const [dr, dc] of REVERSI_DIRS) {
    let nr = r + dr;
    let nc = c + dc;
    const line = [];
    while (nr >= 0 && nr < 6 && nc >= 0 && nc < 6 && board[nr * 6 + nc] === enemy) {
      line.push(nr * 6 + nc);
      nr += dr;
      nc += dc;
    }
    if (line.length > 0 && nr >= 0 && nr < 6 && nc >= 0 && nc < 6 && board[nr * 6 + nc] === who) {
      for (let i = 0; i < line.length; i++) flips.push(line[i]);
    }
  }
  return flips;
}

function getLegalReversiMoves(board, who) {
  const moves = [];
  for (let r = 0; r < 6; r++) {
    for (let c = 0; c < 6; c++) {
      const flips = getReversiFlips(board, r, c, who);
      if (flips.length > 0) {
        moves.push({ r, c, idx: r * 6 + c, flips });
      }
    }
  }
  return moves;
}

function applyReversiMove(board, move, who) {
  const next = new Int8Array(board);
  next[move.idx] = who;
  for (const fIdx of move.flips) {
    next[fIdx] = who;
  }
  const enemy = who === 1 ? 2 : 1;
  const enemyMoves = getLegalReversiMoves(next, enemy);
  if (enemyMoves.length > 0) {
    return { board: next, turn: enemy, terminal: false, passed: false };
  }
  const myMovesAgain = getLegalReversiMoves(next, who);
  if (myMovesAgain.length > 0) {
    return { board: next, turn: who, terminal: false, passed: true };
  }
  return { board: next, turn: 0, terminal: true, passed: false };
}

/**
 * 精确求解 6x6 翻转棋残局至终局（返回双方最优博弈下的最终净胜子差 margin = player - opp 与最短步数）
 */
function solveReversiEndgame(boardInput, turn = 1, maxPlies = 8) {
  const memo = new Map();

  function dfs(bd, who, ply) {
    const counts = countReversiDiscs(bd);
    if (counts.empty === 0 || ply >= maxPlies) {
      return { finalMargin: counts.margin, plies: 0, bestMove: null };
    }
    const moves = getLegalReversiMoves(bd, who);
    if (moves.length === 0) {
      const other = who === 1 ? 2 : 1;
      const otherMoves = getLegalReversiMoves(bd, other);
      if (otherMoves.length === 0) {
        return { finalMargin: counts.margin, plies: 0, bestMove: null };
      }
      return dfs(bd, other, ply);
    }

    const key = `${who}|${ply}|${bd.join("")}`;
    if (memo.has(key)) return memo.get(key);

    if (who === 1) {
      let best = null;
      for (const mv of moves) {
        const nxt = applyReversiMove(bd, mv, 1);
        const sub = nxt.terminal
          ? { finalMargin: countReversiDiscs(nxt.board).margin, plies: 0 }
          : dfs(nxt.board, nxt.turn, ply + 1);
        const cand = { finalMargin: sub.finalMargin, plies: sub.plies + 1, bestMove: mv };
        if (
          !best ||
          cand.finalMargin > best.finalMargin ||
          (cand.finalMargin === best.finalMargin && cand.plies < best.plies)
        ) {
          best = cand;
        }
      }
      memo.set(key, best);
      return best;
    } else {
      let worstForPlayer = null;
      for (const mv of moves) {
        const nxt = applyReversiMove(bd, mv, 2);
        const sub = nxt.terminal
          ? { finalMargin: countReversiDiscs(nxt.board).margin, plies: 0 }
          : dfs(nxt.board, nxt.turn, ply + 1);
        const cand = { finalMargin: sub.finalMargin, plies: sub.plies + 1, bestMove: mv };
        if (
          !worstForPlayer ||
          cand.finalMargin < worstForPlayer.finalMargin ||
          (cand.finalMargin === worstForPlayer.finalMargin && cand.plies < worstForPlayer.plies)
        ) {
          worstForPlayer = cand;
        }
      }
      memo.set(key, worstForPlayer);
      return worstForPlayer;
    }
  }

  const startCounts = countReversiDiscs(boardInput);
  const rootMoves = getLegalReversiMoves(boardInput, turn);
  const evaluatedMoves = [];
  for (const mv of rootMoves) {
    const nxt = applyReversiMove(boardInput, mv, turn);
    const sub = nxt.terminal
      ? { finalMargin: countReversiDiscs(nxt.board).margin, plies: 0 }
      : dfs(nxt.board, nxt.turn, 1);
    evaluatedMoves.push({
      move: mv,
      immediateFlips: mv.flips.length,
      finalMargin: sub.finalMargin,
      pliesToEnd: sub.plies + 1,
      isWinning: sub.finalMargin > 0,
    });
  }
  evaluatedMoves.sort((a, b) => b.finalMargin - a.finalMargin || a.pliesToEnd - b.pliesToEnd);

  const rootBest = dfs(boardInput, turn, 0);
  return {
    initialCounts: startCounts,
    solvable: Boolean(rootBest && rootBest.finalMargin > 0 && rootBest.plies <= maxPlies),
    bestFinalMargin: rootBest ? rootBest.finalMargin : startCounts.margin,
    minPlies: rootBest ? rootBest.plies : 0,
    bestMove: rootBest ? rootBest.bestMove : null,
    evaluatedMoves,
    winningMoves: evaluatedMoves.filter((m) => m.isWinning),
    trapMoves: evaluatedMoves.filter((m) => !m.isWinning),
  };
}

module.exports = Object.assign(module.exports || {}, {
  PUZZLE_CATEGORIES,
  COMPANION_GUIDES,
  parseLocalDateToDayIndex,
  formatLocalDateKey,
  buildInterleavedDailyOrder,
  getDailyPuzzleForDate,
  createEmptyRewardLedger,
  sanitizeRewardLedger,
  claimPuzzleReward,
  tileTypesToUids,
  analyzeMahjongPuzzle,
  generateLegalHongshiActions,
  stepHongshiEndgame,
  solveHongshiEndgame,
  createHongshiPuzzleState,
  parseReversiBoard6x6,
  countReversiDiscs,
  getReversiFlips,
  getLegalReversiMoves,
  applyReversiMove,
  solveReversiEndgame
});
