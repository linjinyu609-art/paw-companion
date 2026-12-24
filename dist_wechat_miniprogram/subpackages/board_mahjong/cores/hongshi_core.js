"use strict";
/**
 * paw_northeast_hongshi/game_core.mjs
 * 《萌爪东北红十·亮牌找朋友》纯 JS 零 DOM 依赖核心规则引擎与零作弊信念协同 AI
 * - 同时服务桌面端沙盒、手机触屏 H5 与微信小程序原生 Canvas (严禁引用任何 window / document API)
 * - 严格闭环第六期红队 P0 审计 R-01 ~ R-09：
 *   - R-01: 54张单牌严格偏序 (♥10=♦10[18] > 大王[17] > 小王[16] > 2[15] > A[14] > K..3)，54x54=2916 组零同级互管
 *   - R-02: RED_TEN / JOKER / NORMAL 三类彻底隔离，严禁红黑十混对、四张十混炸、含2/王/红十顺子
 *   - R-03: 七类合法牌型 (SINGLE, PAIR, STRAIGHT, TRIPLE_BOMB, QUAD_BOMB, JOKER_ROCKET, RED_TEN_SUPREME) 与唯一 canBeatPlay()
 *   - R-04: 2v2 六态提前终局真值表 (12/34 双抓±4M, 13/24 单胜±2M, 14/23 平局全员0分，严禁误判后跑完两人的 2+3 队获胜!)
 *   - R-05: 1v3 双十独打头游即终局 (独打头游 +6M/-2M*3，联军头游 -6M/+2M*3，全程 ΔSum === 0)
 *   - R-06: 已跑完玩家严格移出行动轮转 (inactiveTurnCount === 0)
 *   - R-07: 首局 ♥3 (H3) 持有者先出且首手必含 H3
 *   - R-08: AI 仅接收脱敏公开观测快照 buildAiObservation()，物理隔离未公开手牌与真实隐藏阵营 (hiddenReads === 0)
 *   - R-09: 信念协同让牌与防误炸队友机制 (严禁炸已确认或高置信度队友)
 */

const CARD_CLASS = Object.freeze({
  NORMAL: "NORMAL",
  RED_TEN: "RED_TEN",
  JOKER: "JOKER",
});

const PLAY_TYPE = Object.freeze({
  SINGLE: "SINGLE",
  PAIR: "PAIR",
  STRAIGHT: "STRAIGHT",
  TRIPLE_BOMB: "TRIPLE_BOMB",
  QUAD_BOMB: "QUAD_BOMB",
  JOKER_ROCKET: "JOKER_ROCKET",
  RED_TEN_SUPREME: "RED_TEN_SUPREME",
});

const BOMB_LEVEL = Object.freeze({
  SINGLE: 0,
  PAIR: 0,
  STRAIGHT: 0,
  TRIPLE_BOMB: 1,
  QUAD_BOMB: 2,
  JOKER_ROCKET: 3,
  RED_TEN_SUPREME: 4,
});

const SEAT_COMPANIONS = Object.freeze([
  {
    seat: 0,
    id: "player",
    name: "你",
    avatar: "🐾",
    accent: "#fbbf24",
    styleLabel: "暖屋牌友",
  },
  {
    seat: 1,
    id: "whale",
    name: "汐汐",
    avatar: "🐳",
    accent: "#38bdf8",
    styleLabel: "稳健控牌型",
    quotes: {
      reveal: "🔥亮红十咯！队友快跟汐汐冲呀~",
      playRed: "♥️红十亮剑！这手汐汐罩着~",
      bomb: "啵啵小炸弹出击✨",
      pass: "过牌让一让~",
      finish: "耶~ 汐汐先跑完喝冰糖雪梨咯✨",
    },
  },
  {
    seat: 2,
    id: "cat",
    name: "奶橘",
    avatar: "🐱",
    accent: "#fb923c",
    styleLabel: "积极抢跑型",
    quotes: {
      reveal: "🔥本喵亮红十翻倍！嘎嘎猛喵~",
      playRed: "♦️红十压场！谁敢拦本喵~",
      bomb: "炸弹开路！冲头游喵✨",
      pass: "先忍一手喵~",
      finish: "头游到手！糖葫芦归本喵啦✨",
    },
  },
  {
    seat: 3,
    id: "fox",
    name: "雪团",
    avatar: "🦊",
    accent: "#e879f9",
    styleLabel: "推理协作型",
    quotes: {
      reveal: "🔥雪团亮红十，咱们稳扎稳打~",
      playRed: "✨红十现身！队友放心跑~",
      bomb: "精准控场炸！",
      pass: "好牌，雪团顺风让过~",
      finish: "算无遗策，雪团安全撞线✨",
    },
  },
]);

function mulberry32(seed) {
  let a = (Number(seed) >>> 0) || 20261223;
  return function nextRand() {
    let t = (a += 0x6d2b79f5);
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

const SUITS = ["S", "H", "C", "D"];
const SUIT_SYMBOLS = { S: "♠", H: "♥", C: "♣", D: "♦", J: "★" };
const RANK_LABELS = ["", "A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K"];

function createStandard54Deck() {
  const deck = [];
  const rankOrder = [3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 1, 2];
  for (const r of rankOrder) {
    for (const s of SUITS) {
      const id = `${s}${RANK_LABELS[r]}`;
      const isRed10 = r === 10 && (s === "H" || s === "D");
      const power = isRed10 ? 18 : r === 2 ? 15 : r === 1 ? 14 : r;
      const cardClass = isRed10 ? CARD_CLASS.RED_TEN : CARD_CLASS.NORMAL;
      deck.push(
        Object.freeze({
          id,
          suit: s,
          suitSymbol: SUIT_SYMBOLS[s],
          rank: r,
          rankLabel: RANK_LABELS[r],
          power,
          isRedTen: isRed10,
          joker: null,
          cardClass,
          displayName: isRed10 ? `红十(${SUIT_SYMBOLS[s]}10)` : `${SUIT_SYMBOLS[s]}${RANK_LABELS[r]}`,
        })
      );
    }
  }
  deck.push(
    Object.freeze({
      id: "BJ",
      suit: "J",
      suitSymbol: "🌙",
      rank: 16,
      rankLabel: "小王",
      power: 16,
      isRedTen: false,
      joker: "SMALL",
      cardClass: CARD_CLASS.JOKER,
      displayName: "小王",
    })
  );
  deck.push(
    Object.freeze({
      id: "RJ",
      suit: "J",
      suitSymbol: "☀️",
      rank: 17,
      rankLabel: "大王",
      power: 17,
      isRedTen: false,
      joker: "BIG",
      cardClass: CARD_CLASS.JOKER,
      displayName: "大王",
    })
  );
  return deck;
}

const STANDARD_DECK_54 = Object.freeze(createStandard54Deck());
const CARD_BY_ID = Object.freeze(
  Object.fromEntries(STANDARD_DECK_54.map((c) => [c.id, c]))
);

function getCard(cardOrId) {
  if (typeof cardOrId === "string") return CARD_BY_ID[cardOrId] || null;
  if (cardOrId && typeof cardOrId === "object" && CARD_BY_ID[cardOrId.id]) {
    return CARD_BY_ID[cardOrId.id];
  }
  return null;
}

/**
 * R-01: 单张严格比较 (严禁 >=，严禁花色二次比较，红桃10与方片10同为18互不可管，黑桃10与梅花10同为10互不可管)
 */
function canBeatSingle(nextCardOrId, prevCardOrId) {
  const a = getCard(nextCardOrId);
  const b = getCard(prevCardOrId);
  if (!a || !b) return false;
  return a.power > b.power;
}

/**
 * 自动化自检：验证全部 54 x 54 = 2916 组有序对严格反对称与偏序一致性
 */
function verifyAll2916SinglePairs() {
  let checked = 0;
  let violations = 0;
  for (let i = 0; i < STANDARD_DECK_54.length; i++) {
    const a = STANDARD_DECK_54[i];
    for (let j = 0; j < STANDARD_DECK_54.length; j++) {
      const b = STANDARD_DECK_54[j];
      checked++;
      const ab = canBeatSingle(a, b);
      const ba = canBeatSingle(b, a);
      if (ab !== (a.power > b.power)) violations++;
      if (ab && ba) violations++;
    }
  }
  if (
    canBeatSingle("H10", "D10") ||
    canBeatSingle("D10", "H10") ||
    !canBeatSingle("H10", "RJ") ||
    !canBeatSingle("D10", "RJ") ||
    canBeatSingle("RJ", "H10") ||
    canBeatSingle("S10", "C10") ||
    canBeatSingle("C10", "S10")
  ) {
    violations++;
  }
  return { checked, violations, ok: checked === 2916 && violations === 0 };
}

/**
 * 手牌排序：按牌力从大到小排列 (双红十最左醒目 -> 大王 -> 小王 -> 2 -> A -> ... -> 3)
 */
function sortCardsDesc(cards) {
  const suitOrder = { H: 4, D: 3, S: 2, C: 1, J: 5 };
  return [...cards]
    .map((c) => getCard(c))
    .filter(Boolean)
    .sort((a, b) => {
      if (b.power !== a.power) return b.power - a.power;
      return (suitOrder[b.suit] || 0) - (suitOrder[a.suit] || 0);
    });
}

/**
 * R-02 & R-03: 唯一合法牌型分类器 (拒绝任何混色十、四张十混炸、含2/王/红十顺子或重复实体牌)
 */
function classifyPlay(rawCards) {
  if (!Array.isArray(rawCards) || rawCards.length === 0) return null;
  const cards = [];
  const seen = new Set();
  for (let i = 0; i < rawCards.length; i++) {
    const c = getCard(rawCards[i]);
    if (!c || seen.has(c.id)) return null;
    seen.add(c.id);
    cards.push(c);
  }

  const n = cards.length;

  // 1. 单张
  if (n === 1) {
    const c = cards[0];
    return {
      type: PLAY_TYPE.SINGLE,
      bombLevel: BOMB_LEVEL.SINGLE,
      length: 1,
      high: c.power,
      cards,
      label: c.displayName,
    };
  }

  // 2. 二张组合：双红十至尊王炸 | 双王火箭 | 纯普通牌同点对子
  if (n === 2) {
    const [a, b] = cards;
    if (a.cardClass === CARD_CLASS.RED_TEN && b.cardClass === CARD_CLASS.RED_TEN) {
      return {
        type: PLAY_TYPE.RED_TEN_SUPREME,
        bombLevel: BOMB_LEVEL.RED_TEN_SUPREME,
        length: 2,
        high: 18,
        cards: sortCardsDesc(cards),
        label: "双红十至尊王炸",
      };
    }
    if (a.cardClass === CARD_CLASS.JOKER && b.cardClass === CARD_CLASS.JOKER) {
      return {
        type: PLAY_TYPE.JOKER_ROCKET,
        bombLevel: BOMB_LEVEL.JOKER_ROCKET,
        length: 2,
        high: 17,
        cards: sortCardsDesc(cards),
        label: "双王火箭",
      };
    }
    if (
      a.cardClass === CARD_CLASS.NORMAL &&
      b.cardClass === CARD_CLASS.NORMAL &&
      a.rank === b.rank
    ) {
      return {
        type: PLAY_TYPE.PAIR,
        bombLevel: BOMB_LEVEL.PAIR,
        length: 2,
        high: a.power,
        cards: sortCardsDesc(cards),
        label: `对${a.rankLabel}`,
      };
    }
    return null;
  }

  // 3. 三张普通炸弹 (必须全为 NORMAL 且同 rank，彻底拦截红十混黑十!)
  if (n === 3) {
    if (
      cards.every((c) => c.cardClass === CARD_CLASS.NORMAL && c.rank === cards[0].rank)
    ) {
      return {
        type: PLAY_TYPE.TRIPLE_BOMB,
        bombLevel: BOMB_LEVEL.TRIPLE_BOMB,
        length: 3,
        high: cards[0].power,
        cards: sortCardsDesc(cards),
        label: `三${cards[0].rankLabel}炸弹`,
      };
    }
    return null;
  }

  // 4. 四张普通炸弹 (必须全为 NORMAL 且同 rank，彻底拦截 H10+D10+S10+C10!)
  if (n === 4) {
    if (
      cards.every((c) => c.cardClass === CARD_CLASS.NORMAL && c.rank === cards[0].rank)
    ) {
      return {
        type: PLAY_TYPE.QUAD_BOMB,
        bombLevel: BOMB_LEVEL.QUAD_BOMB,
        length: 4,
        high: cards[0].power,
        cards: sortCardsDesc(cards),
        label: `四${cards[0].rankLabel}重炸`,
      };
    }
    return null;
  }

  // 5. 顺子 (5~12 张，全为 NORMAL，且仅限 3..A 即 power in [3..14]，严禁 2[15]、大小王、红十!)
  if (n >= 5 && n <= 12) {
    for (let i = 0; i < n; i++) {
      const c = cards[i];
      if (c.cardClass !== CARD_CLASS.NORMAL || c.power < 3 || c.power > 14) {
        return null;
      }
    }
    const asc = [...cards].sort((a, b) => a.power - b.power);
    for (let i = 1; i < n; i++) {
      if (asc[i].power !== asc[i - 1].power + 1) {
        return null;
      }
    }
    return {
      type: PLAY_TYPE.STRAIGHT,
      bombLevel: BOMB_LEVEL.STRAIGHT,
      length: n,
      high: asc[n - 1].power,
      cards: asc,
      label: `顺子(${asc[0].rankLabel}~${asc[n - 1].rankLabel})`,
    };
  }

  return null;
}

/**
 * R-03: 唯一跨级与同级管牌比较器
 */
function canBeatPlay(nextPlayOrCards, prevPlayOrCards) {
  const next = nextPlayOrCards?.type ? nextPlayOrCards : classifyPlay(nextPlayOrCards);
  if (!next) return false;
  if (!prevPlayOrCards) return true;
  const prev = prevPlayOrCards?.type ? prevPlayOrCards : classifyPlay(prevPlayOrCards);
  if (!prev) return false;

  if (next.bombLevel !== prev.bombLevel) {
    return next.bombLevel > prev.bombLevel;
  }
  if (next.type !== prev.type) {
    return false;
  }
  if (next.type === PLAY_TYPE.STRAIGHT && next.length !== prev.length) {
    return false;
  }
  return next.high > prev.high;
}

/**
 * R-04: 2v2 六态提前终局真值表解析器 ('R' = 红十队, 'A' = 联军队)
 * - ['R','R'] -> '12' 红十大胜 (+4M)
 * - ['A','A'] -> '34' 联军大胜 (-4M)
 * - ['R','A','R'] -> '13' 红十单胜 (+2M)
 * - ['A','R','A'] -> '24' 联军单胜 (-2M)
 * - ['R','A','A'] -> '14' 平局 (全员 0 分!)
 * - ['A','R','R'] -> '23' 平局 (全员 0 分!)
 */
function resolve2v2Outcome(finishedTeamTags) {
  const n = finishedTeamTags.length;
  if (n < 2) return null;
  const first = finishedTeamTags[0];
  const second = finishedTeamTags[1];

  if (first === second) {
    const redWin = first === "R";
    return {
      terminal: true,
      redRanks: redWin ? "12" : "34",
      outcome: redWin ? "RED_DOUBLE_WIN" : "ALLY_DOUBLE_WIN",
      redPerPlayerBase: redWin ? 4 : -4,
    };
  }

  if (n < 3) return null;
  const third = finishedTeamTags[2];
  if (first === third) {
    const redWin = first === "R";
    return {
      terminal: true,
      redRanks: redWin ? "13" : "24",
      outcome: redWin ? "RED_SINGLE_WIN" : "ALLY_SINGLE_WIN",
      redPerPlayerBase: redWin ? 2 : -2,
    };
  }

  // 14 vs 23：严格判和局，全员 0 分！
  return {
    terminal: true,
    redRanks: first === "R" ? "14" : "23",
    outcome: "DRAW_14_23",
    redPerPlayerBase: 0,
  };
}

/**
 * 枚举一手牌中所有合法候选出牌组合 (支持首手必含 H3 过滤与压制目标过滤)
 */
function enumerateLegalPlays(handCards, prevPlay = null, mustIncludeH3 = false) {
  const hand = sortCardsDesc(handCards);
  const results = [];

  function acceptIfLegal(cards) {
    if (mustIncludeH3 && !cards.some((c) => c.id === "H3")) return;
    const play = classifyPlay(cards);
    if (!play) return;
    if (prevPlay && !canBeatPlay(play, prevPlay)) return;
    results.push(play);
  }

  // 1. 单张 (同牌力且非特殊需求时保留全集供玩家点击，AI 按代表牌去重)
  for (let i = 0; i < hand.length; i++) {
    acceptIfLegal([hand[i]]);
  }

  // 2. 双红十 & 双王
  const h10 = hand.find((c) => c.id === "H10");
  const d10 = hand.find((c) => c.id === "D10");
  if (h10 && d10) acceptIfLegal([h10, d10]);

  const rj = hand.find((c) => c.id === "RJ");
  const bj = hand.find((c) => c.id === "BJ");
  if (rj && bj) acceptIfLegal([rj, bj]);

  // 按普通牌点数分组 (仅 NORMAL)
  const normalByPower = new Map();
  for (const c of hand) {
    if (c.cardClass !== CARD_CLASS.NORMAL) continue;
    if (!normalByPower.has(c.power)) normalByPower.set(c.power, []);
    normalByPower.get(c.power).push(c);
  }

  // 3. 普通对子、三张炸、四张炸
  for (const group of normalByPower.values()) {
    if (group.length >= 2) {
      // 若包含 H3 优先确保把 H3 选入代表对子
      const sortedG = [...group].sort((a, b) => (b.id === "H3" ? 1 : 0) - (a.id === "H3" ? 1 : 0));
      acceptIfLegal([sortedG[0], sortedG[1]]);
    }
    if (group.length >= 3) {
      const sortedG = [...group].sort((a, b) => (b.id === "H3" ? 1 : 0) - (a.id === "H3" ? 1 : 0));
      acceptIfLegal([sortedG[0], sortedG[1], sortedG[2]]);
    }
    if (group.length === 4) {
      acceptIfLegal(group);
    }
  }

  // 4. 顺子 (5..12 张连续 NORMAL in 3..14)
  if (!prevPlay || prevPlay.bombLevel === 0) {
    const minLen = prevPlay && prevPlay.type === PLAY_TYPE.STRAIGHT ? prevPlay.length : 5;
    const maxLen = prevPlay && prevPlay.type === PLAY_TYPE.STRAIGHT ? prevPlay.length : 12;
    if (!prevPlay || prevPlay.type === PLAY_TYPE.STRAIGHT) {
      for (let len = minLen; len <= maxLen; len++) {
        for (let startP = 3; startP + len - 1 <= 14; startP++) {
          if (prevPlay && prevPlay.type === PLAY_TYPE.STRAIGHT && startP + len - 1 <= prevPlay.high) {
            continue;
          }
          const seq = [];
          let ok = true;
          for (let p = startP; p < startP + len; p++) {
            const g = normalByPower.get(p);
            if (!g || g.length === 0) {
              ok = false;
              break;
            }
            const pick = g.find((c) => c.id === "H3") || g[g.length - 1];
            seq.push(pick);
          }
          if (ok) acceptIfLegal(seq);
        }
      }
    }
  }

  return results;
}

// ==================== 对局状态机 (支持亮红十/暗打、公开身份推断、接风轮转、提前终局) ====================

function createHongshiGame(options = {}) {
  const seed = (Number(options.seed) >>> 0) || 20261223;
  const startSeat = Number.isInteger(options.startSeat) ? (options.startSeat & 3) : 0;
  const mustIncludeHeart3 = options.mustIncludeHeart3 !== false;
  const rng = mulberry32(seed);

  const deck = [...STANDARD_DECK_54];
  for (let i = deck.length - 1; i > 0; i--) {
    const j = Math.floor(rng() * (i + 1));
    const tmp = deck[i];
    deck[i] = deck[j];
    deck[j] = tmp;
  }

  const hands = [[], [], [], []];
  for (let i = 0; i < deck.length; i++) {
    hands[(startSeat + i) % 4].push(deck[i]);
  }

  let h3Seat = 0;
  let h10Seat = -1;
  let d10Seat = -1;
  for (let s = 0; s < 4; s++) {
    hands[s] = sortCardsDesc(hands[s]);
    if (hands[s].some((c) => c.id === "H3")) h3Seat = s;
    if (hands[s].some((c) => c.id === "H10")) h10Seat = s;
    if (hands[s].some((c) => c.id === "D10")) d10Seat = s;
  }

  const isSolo1v3 = h10Seat === d10Seat;
  const redSeats = isSolo1v3 ? [h10Seat] : [h10Seat, d10Seat];
  const allySeats = [0, 1, 2, 3].filter((s) => !redSeats.includes(s));
  const firstTurnSeat = Number.isInteger(options.firstLeaderSeat) ? (options.firstLeaderSeat & 3) : h3Seat;

  const players = Array.from({ length: 4 }, (_, seat) => {
    const holdsRed = hands[seat].some((c) => c.isRedTen);
    return {
      seat,
      hand: hands[seat],
      holdsRedForUiOnly: seat === 0 ? holdsRed : undefined, // 仅对0号位真人UI暴露自己是否有红十可点亮
      revealChoice: holdsRed ? null : "NO_RED", // null | "REVEAL" | "HIDE" | "NO_RED"
      lastAction: null, // { kind: "PLAY"|"PASS", play, step }
      finishRank: null, // 1, 2, 3 (提前终局未跑完者保持 null, 绝不伪造名次!)
      bubbleText: "",
      bubbleExpireStep: 0,
    };
  });

  const state = {
    gameId: "paw_northeast_hongshi",
    seed,
    stepCount: 0,
    phase: "REVEAL_PHASE", // REVEAL_PHASE | PLAY_PHASE | ROUND_END
    mustIncludeHeart3,
    isFirstPlayOfRound: true,
    turnSeat: firstTurnSeat,
    multiplier: 1,
    revealedPlayerCount: 0,
    trickLead: null, // { seat, play }
    pendingResponders: [],
    finishOrder: [], // 按跑完先后记录 seat
    players,
    scores: [0, 0, 0, 0],
    settlement: null,
    // 公开桌面信息 (供 UI 与零作弊信念 AI 共同合法读取)
    publicInfo: {
      revealedRedCardsBySeat: [[], [], [], []], // 亮出或已打出的 H10 / D10
      knownRoleBySeat: ["UNKNOWN", "UNKNOWN", "UNKNOWN", "UNKNOWN"], // "RED" | "SOLO_RED" | "ALLY" | "UNKNOWN"
      playedCardsHistory: [], // { seat, cards, playType, step }
      coopSignalMatrix: [
        [0, 0, 0, 0],
        [0, 0, 0, 0],
        [0, 0, 0, 0],
        [0, 0, 0, 0],
      ], // 记录公开顺风让牌/炸敌行为信号
    },
    // 物理隔离的真实阵营真相：仅在全员提交亮牌与终局裁决时由裁判函数读取，AI 观测器绝不拷贝此字段!
    _secretTruth: Object.freeze({
      mode: isSolo1v3 ? "1v3" : "2v2",
      soloSeat: isSolo1v3 ? h10Seat : -1,
      h10Seat,
      d10Seat,
      redSeats: Object.freeze(redSeats),
      allySeats: Object.freeze(allySeats),
    }),
    auditCounters: {
      inactiveTurnViolations: 0,
      hiddenInfoViolations: 0,
      illegalPlayAccepted: 0,
    },
  };

  // 若开局四家中红十全在 AI 或玩家无红十时，待提交亮牌决定后推进
  return state;
}

function setBubble(state, seat, text) {
  state.players[seat].bubbleText = text;
  state.players[seat].bubbleExpireStep = state.stepCount + 5;
}

function refreshPublicDeductions(state) {
  const pub = state.publicInfo;
  // 1. 任何亮出或打出 2 张红十者 -> SOLO_RED，其余三家立知为 ALLY!
  for (let s = 0; s < 4; s++) {
    if (pub.revealedRedCardsBySeat[s].length === 2) {
      pub.knownRoleBySeat[s] = "SOLO_RED";
      for (let o = 0; o < 4; o++) {
        if (o !== s) pub.knownRoleBySeat[o] = "ALLY";
      }
      return;
    }
    if (pub.revealedRedCardsBySeat[s].length === 1) {
      pub.knownRoleBySeat[s] = "RED";
    }
  }

  // 2. 任何已跑完所有手牌 (hand.length === 0) 且从未亮出/打出红十者，必无红十 -> ALLY!
  for (let s = 0; s < 4; s++) {
    if (state.players[s].hand.length === 0 && pub.revealedRedCardsBySeat[s].length === 0) {
      pub.knownRoleBySeat[s] = "ALLY";
    }
  }

  // 3. 若已有两家不同座位确认为 RED，则本局必为 2v2，其余两家自动确认为 ALLY!
  const knownReds = [0, 1, 2, 3].filter((s) => pub.knownRoleBySeat[s] === "RED");
  if (knownReds.length === 2) {
    for (let s = 0; s < 4; s++) {
      if (!knownReds.includes(s)) pub.knownRoleBySeat[s] = "ALLY";
    }
    return;
  }

  // 4. 若已有三家确认为 ALLY，则剩余唯一一家必为 SOLO_RED!
  const knownAllies = [0, 1, 2, 3].filter((s) => pub.knownRoleBySeat[s] === "ALLY");
  if (knownAllies.length === 3) {
    const rem = [0, 1, 2, 3].find((s) => !knownAllies.includes(s));
    if (rem !== undefined) pub.knownRoleBySeat[rem] = "SOLO_RED";
  }
}

/**
 * 提交开局亮红十 / 暗打决定 (choice: "REVEAL" | "HIDE")
 */
function submitRevealDecision(state, seat, choice) {
  if (state.phase !== "REVEAL_PHASE") {
    throw new Error(`当前非亮牌阶段: ${state.phase}`);
  }
  const p = state.players[seat];
  const myReds = p.hand.filter((c) => c.isRedTen);
  if (myReds.length === 0) {
    p.revealChoice = "NO_RED";
  } else {
    if (choice !== "REVEAL" && choice !== "HIDE") {
      throw new Error(`非法亮牌选项: ${choice}`);
    }
    p.revealChoice = choice;
  }
  state.stepCount++;

  // 当所有持红十座位均提交完毕后，统一同时公开亮牌结果与翻倍倍率!
  const allDecided = state.players.every((pl) => pl.revealChoice !== null);
  if (allDecided) {
    let revealPlayers = 0;
    for (let s = 0; s < 4; s++) {
      if (state.players[s].revealChoice === "REVEAL") {
        revealPlayers++;
        const reds = state.players[s].hand.filter((c) => c.isRedTen).map((c) => c.id);
        // 独拿双红十若选择亮牌，必须双十齐亮，不可只亮一张伪装 2v2
        state.publicInfo.revealedRedCardsBySeat[s] = reds;
        if (SEAT_COMPANIONS[s]?.quotes?.reveal) {
          setBubble(state, s, SEAT_COMPANIONS[s].quotes.reveal);
        }
      }
    }
    state.revealedPlayerCount = revealPlayers;
    state.multiplier = 1 << revealPlayers; // 2 ** revealPlayers (1, 2, 4)
    refreshPublicDeductions(state);
    state.phase = "PLAY_PHASE";
  }
  return state;
}

function buildPendingRespondersFrom(state, leaderSeat) {
  const list = [];
  for (let step = 1; step <= 3; step++) {
    const cand = (leaderSeat + step) % 4;
    if (state.players[cand].hand.length > 0) {
      list.push(cand);
    }
  }
  return list;
}

function checkAndSettleTerminalIfReady(state) {
  const truth = state._secretTruth;
  const M = state.multiplier;

  if (truth.mode === "1v3") {
    if (state.finishOrder.length >= 1) {
      const firstSeat = state.finishOrder[0];
      const soloWon = firstSeat === truth.soloSeat;
      for (let s = 0; s < 4; s++) {
        if (s === truth.soloSeat) {
          state.scores[s] = soloWon ? 6 * M : -6 * M;
        } else {
          state.scores[s] = soloWon ? -2 * M : 2 * M;
        }
      }
      state.phase = "ROUND_END";
      state.settlement = {
        mode: "1v3",
        outcome: soloWon ? "SOLO_WIN" : "ALLY_WIN",
        multiplier: M,
        soloSeat: truth.soloSeat,
        redSeats: [...truth.redSeats],
        allySeats: [...truth.allySeats],
        finishOrder: [...state.finishOrder],
        scores: [...state.scores],
      };
      return true;
    }
    return false;
  }

  // 2v2 六态提前终局判定
  const tags = state.finishOrder.map((s) => (truth.redSeats.includes(s) ? "R" : "A"));
  const res = resolve2v2Outcome(tags);
  if (!res || !res.terminal) return false;

  for (let s = 0; s < 4; s++) {
    const isRed = truth.redSeats.includes(s);
    state.scores[s] = (isRed ? res.redPerPlayerBase : -res.redPerPlayerBase) * M;
  }
  state.phase = "ROUND_END";
  state.settlement = {
    mode: "2v2",
    outcome: res.outcome,
    redRanks: res.redRanks,
    multiplier: M,
    redSeats: [...truth.redSeats],
    allySeats: [...truth.allySeats],
    finishOrder: [...state.finishOrder],
    scores: [...state.scores],
  };
  return true;
}

/**
 * 执行出牌或过牌动作：
 * - action = { type: "PLAY", cardIds: ["H3", ...] }
 * - action = { type: "PASS" }
 */
function applyPlayAction(state, seat, action) {
  if (state.phase !== "PLAY_PHASE") {
    throw new Error(`当前不在出牌阶段: ${state.phase}`);
  }
  if (seat !== state.turnSeat) {
    throw new Error(`非座位 ${seat} 的行动回合 (当前 turn=${state.turnSeat})`);
  }
  const p = state.players[seat];
  if (p.hand.length === 0) {
    state.auditCounters.inactiveTurnViolations++;
    throw new Error(`严重违规 (R-06): 已跑完玩家 ${seat} 获得了行动权!`);
  }

  if (action.type === "PASS") {
    if (!state.trickLead) {
      throw new Error("自由领出回合不可选择不出(PASS)");
    }
    state.stepCount++;
    p.lastAction = { kind: "PASS", play: null, step: state.stepCount };

    // 公开信念信号：若桌面上是强势大牌(>=K)而本家主动过牌，轻微记录潜在顺风让牌信号
    if (state.trickLead.play.high >= 13 && p.hand.length >= 4) {
      state.publicInfo.coopSignalMatrix[seat][state.trickLead.seat] += 0.25;
    }

    if (SEAT_COMPANIONS[seat]?.quotes?.pass && (state.stepCount & 3) === 0) {
      setBubble(state, seat, SEAT_COMPANIONS[seat].quotes.pass);
    }

    // 移出当前响应队列
    if (state.pendingResponders[0] === seat) {
      state.pendingResponders.shift();
    } else {
      state.pendingResponders = state.pendingResponders.filter((s) => s !== seat);
    }

    if (state.pendingResponders.length > 0) {
      state.turnSeat = state.pendingResponders[0];
    } else {
      // 全场其余活跃玩家均不要 -> 领出者继续自由领出；若领出者刚才已跑完，则逆时针下一位活跃玩家接风自由领出!
      const prevLeader = state.trickLead.seat;
      // 清空一轮旧桌面展示标
      for (let s = 0; s < 4; s++) state.players[s].lastAction = null;
      state.trickLead = null;

      if (state.players[prevLeader].hand.length > 0) {
        state.turnSeat = prevLeader;
      } else {
        const nextActives = buildPendingRespondersFrom(state, prevLeader);
        state.turnSeat = nextActives[0];
      }
    }
    return state;
  }

  if (action.type === "PLAY") {
    const cardIds = Array.isArray(action.cardIds) ? action.cardIds : [];
    if (cardIds.length === 0) throw new Error("出牌列表不能为空");

    // 校验所有牌均真实存在于该座位手牌中
    const handMap = new Map(p.hand.map((c) => [c.id, c]));
    const pickedCards = [];
    for (const cid of cardIds) {
      if (!handMap.has(cid)) {
        throw new Error(`座位 ${seat} 手中不存在牌 ${cid}`);
      }
      pickedCards.push(handMap.get(cid));
      handMap.delete(cid);
    }

    if (state.isFirstPlayOfRound && state.mustIncludeHeart3) {
      if (!pickedCards.some((c) => c.id === "H3")) {
        throw new Error("首局第一手出牌必须包含红桃3 (♥3)!");
      }
    }

    const play = classifyPlay(pickedCards);
    if (!play) {
      state.auditCounters.illegalPlayAccepted++;
      throw new Error(`非法牌型组合: ${cardIds.join(",")}`);
    }
    if (state.trickLead && !canBeatPlay(play, state.trickLead.play)) {
      state.auditCounters.illegalPlayAccepted++;
      throw new Error(`所选牌型 ${play.label} 无法压制桌面 ${state.trickLead.play.label}`);
    }

    // 公开信念信号：若用炸弹炸了前一位领出者，说明双方极大概率敌对!
    if (state.trickLead && play.bombLevel > 0) {
      state.publicInfo.coopSignalMatrix[seat][state.trickLead.seat] -= 1.8;
      state.publicInfo.coopSignalMatrix[state.trickLead.seat][seat] -= 1.8;
    }

    state.stepCount++;
    state.isFirstPlayOfRound = false;

    // 扣除手牌
    const removeSet = new Set(cardIds);
    p.hand = p.hand.filter((c) => !removeSet.has(c.id));
    p.lastAction = { kind: "PLAY", play, step: state.stepCount };

    // 记录公开出牌历史；若打出红十则当场亮明身份!
    state.publicInfo.playedCardsHistory.push({
      seat,
      cardIds: [...cardIds],
      playType: play.type,
      step: state.stepCount,
    });
    let playedRedNow = false;
    for (const c of pickedCards) {
      if (c.isRedTen) {
        playedRedNow = true;
        const arr = state.publicInfo.revealedRedCardsBySeat[seat];
        if (!arr.includes(c.id)) arr.push(c.id);
      }
    }

    if (playedRedNow && SEAT_COMPANIONS[seat]?.quotes?.playRed) {
      setBubble(state, seat, SEAT_COMPANIONS[seat].quotes.playRed);
    } else if (play.bombLevel > 0 && SEAT_COMPANIONS[seat]?.quotes?.bomb) {
      setBubble(state, seat, SEAT_COMPANIONS[seat].quotes.bomb);
    }

    // 若该座位出完最后一张牌，登记真实名次
    if (p.hand.length === 0) {
      state.finishOrder.push(seat);
      p.finishRank = state.finishOrder.length;
      if (SEAT_COMPANIONS[seat]?.quotes?.finish) {
        setBubble(state, seat, SEAT_COMPANIONS[seat].quotes.finish);
      }
    }

    refreshPublicDeductions(state);

    // 立即检查是否触发提前终局 (1v3 头游即停，2v2 第2或第3人跑完即停!)
    if (checkAndSettleTerminalIfReady(state)) {
      state.trickLead = { seat, play };
      state.pendingResponders = [];
      return state;
    }

    state.trickLead = { seat, play };
    state.pendingResponders = buildPendingRespondersFrom(state, seat);
    state.turnSeat = state.pendingResponders[0];
    return state;
  }

  throw new Error(`未知动作: ${action?.type}`);
}

// ==================== R-08 & R-09: 零作弊公开观测快照与信念协同 AI ====================

/**
 * 构建严格脱敏的 AI 单座位观测快照 (绝不包含其他玩家手牌与 state._secretTruth!)
 */
function buildAiObservation(state, viewerSeat) {
  return {
    viewerSeat,
    myHand: [...state.players[viewerSeat].hand],
    handCounts: state.players.map((p) => p.hand.length),
    finishOrder: [...state.finishOrder],
    mustIncludeHeart3: state.isFirstPlayOfRound && state.mustIncludeHeart3,
    multiplier: state.multiplier,
    trickLead: state.trickLead
      ? { seat: state.trickLead.seat, play: state.trickLead.play }
      : null,
    revealedRedCardsBySeat: state.publicInfo.revealedRedCardsBySeat.map((a) => [...a]),
    knownRoleBySeat: [...state.publicInfo.knownRoleBySeat],
    coopSignalMatrix: state.publicInfo.coopSignalMatrix.map((row) => [...row]),
  };
}

/**
 * 基于自身手牌与公开桌面线索推算其余各座位是“本家队友”的概率 teammateProb[0..3] in [0, 1]
 */
function estimateTeammateBeliefs(obs) {
  const me = obs.viewerSeat;
  const myRedIds = obs.myHand.filter((c) => c.isRedTen).map((c) => c.id);
  const myPlayedReds = obs.revealedRedCardsBySeat[me];
  const myTotalReds = new Set([...myRedIds, ...myPlayedReds]).size;

  const probs = [0, 0, 0, 0];
  probs[me] = 1.0;

  // 情况 1：我自己持有双红十 -> 1v3 独打，其余三家 100% 全是对手!
  if (myTotalReds === 2 || obs.knownRoleBySeat[me] === "SOLO_RED") {
    return probs;
  }

  // 检查是否场上有其他玩家已确认为 SOLO_RED
  const soloOther = obs.knownRoleBySeat.findIndex((r, idx) => idx !== me && r === "SOLO_RED");
  if (soloOther >= 0) {
    // 我是联军，除 soloOther 外其余两家 100% 是我队友!
    for (let s = 0; s < 4; s++) {
      if (s !== me) probs[s] = s === soloOther ? 0.0 : 1.0;
    }
    return probs;
  }

  // 情况 2：我自己持有 1 张红十 (我是红十队!)
  if (myTotalReds === 1 || obs.knownRoleBySeat[me] === "RED") {
    // 找另一张红十是否已公开现身
    const otherKnownRed = [0, 1, 2, 3].find(
      (s) => s !== me && (obs.knownRoleBySeat[s] === "RED" || obs.revealedRedCardsBySeat[s].length > 0)
    );
    if (otherKnownRed !== undefined) {
      probs[otherKnownRed] = 1.0;
      return probs;
    }
    // 另一张红十仍在暗处 (排除已确认 ALLY 的人；也有小概率另一张红十根本不存在？不，54张牌必有2张红十，且不在我手里，必在某1个其他未跑完者手里!)
    const candidates = [0, 1, 2, 3].filter(
      (s) => s !== me && obs.knownRoleBySeat[s] !== "ALLY" && obs.handCounts[s] > 0
    );
    let totalW = 0;
    const weights = [0, 0, 0, 0];
    for (const c of candidates) {
      const sig = obs.coopSignalMatrix[c][me] + obs.coopSignalMatrix[me][c];
      const w = Math.max(0.15, obs.handCounts[c] * Math.exp(sig * 0.35));
      weights[c] = w;
      totalW += w;
    }
    if (totalW > 0) {
      for (const c of candidates) probs[c] = weights[c] / totalW;
    }
    return probs;
  }

  // 情况 3：我自己手中 0 张红十 (我是联军队!)
  // 任何已确认为 ALLY 的人 100% 是我队友；任何已确认为 RED 的人 100% 是我敌人!
  const definiteEnemies = new Set();
  const definiteTeammates = new Set();
  for (let s = 0; s < 4; s++) {
    if (s === me) continue;
    if (obs.knownRoleBySeat[s] === "RED" || obs.revealedRedCardsBySeat[s].length > 0) {
      definiteEnemies.add(s);
    } else if (obs.knownRoleBySeat[s] === "ALLY") {
      definiteTeammates.add(s);
    }
  }

  if (definiteEnemies.size === 2) {
    for (let s = 0; s < 4; s++) {
      if (s !== me) probs[s] = definiteEnemies.has(s) ? 0.0 : 1.0;
    }
    return probs;
  }

  for (const t of definiteTeammates) probs[t] = 1.0;

  const unknowns = [0, 1, 2, 3].filter(
    (s) => s !== me && !definiteEnemies.has(s) && !definiteTeammates.has(s)
  );
  if (unknowns.length > 0) {
    // 若已知 1 个红十敌人，剩余 2 个未知者中大概率 1 友 1 敌 (也有小概率已知敌人其实是双红十暗藏第2张)
    // 剩余手牌越少仍未暴露红十者，越可能是无红十联军队友；炸过已知红十敌人者高概率是联军队友!
    for (const u of unknowns) {
      let baseP = definiteEnemies.size === 1 ? 0.5 : 0.38;
      for (const en of definiteEnemies) {
        if (obs.coopSignalMatrix[u][en] < -0.5) baseP += 0.34; // 曾炸过红十敌人 -> 高置信度队友!
      }
      if (obs.handCounts[u] <= 3) baseP += 0.1;
      probs[u] = Math.max(0.05, Math.min(0.92, baseP));
    }
  }
  return probs;
}

/**
 * AI 开局亮牌决策 (仅读自身手牌!)
 */
function chooseAiRevealFromObs(obs, style = "heuristic", rng = Math.random) {
  const myReds = obs.myHand.filter((c) => c.isRedTen);
  if (myReds.length === 0) return "NO_RED";
  if (style === "random") return rng() < 0.5 ? "REVEAL" : "HIDE";

  let highControl = 0;
  const counts = new Map();
  for (const c of obs.myHand) {
    if (c.power >= 15) highControl += c.power >= 17 ? 1.5 : 1.0;
    else if (c.power === 14) highControl += 0.45;
    if (c.cardClass === CARD_CLASS.NORMAL) {
      counts.set(c.power, (counts.get(c.power) || 0) + 1);
    }
  }
  let bombs = 0;
  for (const cnt of counts.values()) {
    if (cnt >= 3) bombs += cnt === 4 ? 1.6 : 1.1;
  }

  if (myReds.length === 2) {
    // 1v3 独打：启发式仅在拥有压倒性牌力时亮双十翻倍，奶橘则偏爱自信亮双十冲锋
    const soloThresh = style === "cat" ? 2.8 : 7.6;
    return highControl + bombs >= soloThresh ? "REVEAL" : "HIDE";
  }
  // 2v2 持单红十：红十队在 2v2 天然强势，早亮红十不仅正收益翻倍还能令队友第1手即精准协同!
  if (style === "whale") return highControl + bombs >= 5.0 ? "REVEAL" : "HIDE";
  const threshold = style === "cat" ? 1.8 : 2.1;
  return highControl + bombs >= threshold ? "REVEAL" : "HIDE";
}

/**
 * 估计打出一手候选牌后剩余手牌的“手数与控制力惩罚值”(越低越优)
 */
function evaluateRemainingHandCost(remainingCards) {
  if (remainingCards.length === 0) return -1000; // 一手直接跑完最优!

  const cards = sortCardsDesc(remainingCards);
  let hasRedSupreme = cards.some((c) => c.id === "H10") && cards.some((c) => c.id === "D10");
  let hasRocket = cards.some((c) => c.id === "RJ") && cards.some((c) => c.id === "BJ");

  const used = new Set();
  let turns = 0;
  let controlBonus = 0;

  if (hasRedSupreme) {
    used.add("H10");
    used.add("D10");
    turns += 0.35;
    controlBonus += 14;
  }
  if (hasRocket) {
    used.add("RJ");
    used.add("BJ");
    turns += 0.45;
    controlBonus += 11;
  }

  const byPower = new Map();
  for (const c of cards) {
    if (used.has(c.id)) continue;
    if (c.cardClass === CARD_CLASS.NORMAL) {
      if (!byPower.has(c.power)) byPower.set(c.power, []);
      byPower.get(c.power).push(c);
    } else {
      // 单红十或单王
      used.add(c.id);
      turns += 0.65;
      controlBonus += (c.power - 13) * 1.8;
    }
  }

  // 先保留 3/4 张普通炸弹
  for (const [p, grp] of byPower.entries()) {
    if (grp.length >= 3) {
      grp.forEach((c) => used.add(c.id));
      byPower.set(p, []);
      turns += 0.55;
      controlBonus += grp.length === 4 ? 8.5 : 5.5;
    }
  }

  // 贪心提取 5+ 顺子消掉中低单张
  let foundStraight = true;
  while (foundStraight) {
    foundStraight = false;
    for (let startP = 3; startP <= 10; startP++) {
      let endP = startP;
      while (endP <= 14 && (byPower.get(endP)?.length || 0) >= 1) {
        endP++;
      }
      const len = endP - startP;
      if (len >= 5) {
        for (let p = startP; p < endP; p++) {
          const g = byPower.get(p);
          const c = g.pop();
          used.add(c.id);
        }
        turns += 0.9;
        foundStraight = true;
        break;
      }
    }
  }

  // 剩余对子与单张：小单张越多手数负担越重，大牌 (A, 2) 负担轻
  for (const [p, grp] of byPower.entries()) {
    if (grp.length === 2) {
      turns += p >= 13 ? 0.85 : 1.15;
      if (p === 15) controlBonus += 2.6;
    } else if (grp.length === 1) {
      turns += p >= 14 ? 0.8 : p >= 11 ? 1.1 : 1.38;
      if (p === 15) controlBonus += 1.6;
    }
  }

  return turns * 10 - controlBonus;
}

/**
 * R-08 & R-09: 零作弊信念协同出牌选择器 (输入仅为 obs!)
 */
function chooseAiPlayFromObs(obs, policy = "heuristic", rng = Math.random) {
  const prevPlay = obs.trickLead ? obs.trickLead.play : null;
  const legals = enumerateLegalPlays(obs.myHand, prevPlay, obs.mustIncludeHeart3);

  if (legals.length === 0) {
    return { type: "PASS" };
  }

  // 随机合法基线：完全随机在所有合法动作（含跟牌时的 PASS）中均匀盲选
  if (policy === "random") {
    const totalChoices = legals.length + (prevPlay ? 1 : 0);
    const idx = Math.floor(rng() * totalChoices);
    if (prevPlay && idx === legals.length) {
      return { type: "PASS" };
    }
    return { type: "PLAY", cardIds: legals[idx].cards.map((c) => c.id) };
  }

  // 1. 若自己能一手直接打光全部手牌撞线 -> 毫不犹豫直接出完!
  const instantWin = legals.find((pl) => pl.cards.length === obs.myHand.length);
  if (instantWin) {
    return { type: "PLAY", cardIds: instantWin.cards.map((c) => c.id) };
  }

  // 1b. 残局两手冲线必杀技 (熟练策略与雪团专属)：若打出一手大主牌后剩余全部手牌恰好1手走完，先打大主牌保控秒走!
  if (!prevPlay && (policy === "heuristic" || policy === "fox")) {
    for (const pl of legals) {
      if (pl.bombLevel > 0 || pl.high >= 15) {
        const usedSet = new Set(pl.cards.map((c) => c.id));
        const rem = obs.myHand.filter((c) => !usedSet.has(c.id));
        if (rem.length > 0 && classifyPlay(rem) !== null) {
          return { type: "PLAY", cardIds: pl.cards.map((c) => c.id) };
        }
      }
    }
  }

  // 汐汐 (whale) 温和新手友好陪练：32% 概率在非致命回合温和过牌或随手轻出
  if (policy === "whale" && rng() < 0.32) {
    if (prevPlay && obs.myHand.length >= 4) return { type: "PASS" };
    if (!prevPlay && legals.length >= 2) {
      const pick = legals[Math.floor(rng() * Math.min(3, legals.length))];
      return { type: "PLAY", cardIds: pick.cards.map((c) => c.id) };
    }
  }

  const beliefs = estimateTeammateBeliefs(obs);

  // 2. 自由领出回合 (prevPlay === null)
  if (!prevPlay) {
    // 检查是否有已确认队友仅剩 1 张牌，送最小单牌喂队友冲线!
    const oneCardConfirmedMate = [0, 1, 2, 3].find(
      (s) => s !== obs.viewerSeat && beliefs[s] >= 0.92 && obs.handCounts[s] === 1
    );
    if (oneCardConfirmedMate !== undefined && !obs.mustIncludeHeart3) {
      const singles = legals.filter((p) => p.type === PLAY_TYPE.SINGLE).sort((a, b) => a.high - b.high);
      if (singles.length > 0 && singles[0].high <= 11) {
        return { type: "PLAY", cardIds: [singles[0].cards[0].id] };
      }
    }

    let bestPlay = legals[0];
    let bestScore = -Infinity;

    for (const pl of legals) {
      const usedSet = new Set(pl.cards.map((c) => c.id));
      const rem = obs.myHand.filter((c) => !usedSet.has(c.id));
      const remCost = evaluateRemainingHandCost(rem);

      // 自由领出时优先打顺子/中小对子/中小单张清垃圾，不轻易空丢大炸弹（除非只剩最后两手）
      let leadBias = 0;
      if (pl.type === PLAY_TYPE.STRAIGHT) leadBias += 14 + pl.length * 1.5;
      else if (pl.type === PLAY_TYPE.PAIR) leadBias += 6 - Math.max(0, pl.high - 11) * 1.8;
      else if (pl.type === PLAY_TYPE.SINGLE) leadBias += 3 - Math.max(0, pl.high - 12) * 2.2;
      else if (pl.bombLevel > 0) {
        leadBias += rem.length <= 2 ? 22 : -24; // 仅剩两手冲刺时先炸再跑，平时绝不空丢炸弹!
      }

      const sc = -remCost + leadBias;
      if (sc > bestScore) {
        bestScore = sc;
        bestPlay = pl;
      }
    }
    return { type: "PLAY", cardIds: bestPlay.cards.map((c) => c.id) };
  }

  // 3. 跟牌压制回合 (prevPlay !== null)
  const leader = obs.trickLead.seat;
  const mateProb = beliefs[leader];
  const leaderRemaining = obs.handCounts[leader];

  // R-09 核心防坑队友铁律：当桌面领出者是已确认或高置信度队友 (mateProb >= 0.55)
  if (mateProb >= 0.55) {
    // 铁律 A：绝不用炸弹炸队友!
    // 铁律 B：队友仅剩 <= 4 张在冲刺，或队友已打出 >= Q 的控场牌 -> 100% 顺风让牌 PASS!
    if (leaderRemaining <= 4 || prevPlay.high >= 12) {
      return { type: "PASS" };
    }
    // 仅当队友打的是很小的过渡牌 (<= 9) 且我自己牌极顺能顺手带走小牌还不拆炸弹时才顺过一手
    const gentleFollows = legals.filter((pl) => pl.bombLevel === 0 && pl.high <= 14);
    if (gentleFollows.length === 0 || obs.myHand.length > 5) {
      return { type: "PASS" };
    }
  }

  // 对手领出 (mateProb < 0.55)：评估最小代价压制 vs 战略留炸
  const curHandCost = evaluateRemainingHandCost(obs.myHand);
  const enemyDangerous = leaderRemaining <= 4 || (mateProb <= 0.15 && leaderRemaining <= 6);

  let bestResp = null;
  let bestRespUtility = -Infinity;

  for (const pl of legals) {
    // 再加一道绝对防火墙：任何时候禁止对 mateProb >= 0.50 的人出炸弹!
    if (pl.bombLevel > 0 && mateProb >= 0.5) continue;

    const usedSet = new Set(pl.cards.map((c) => c.id));
    const rem = obs.myHand.filter((c) => !usedSet.has(c.id));
    const afterCost = evaluateRemainingHandCost(rem);
    const costDelta = afterCost - curHandCost; // 越小表示越顺手甚至改善了牌型!

    let util = -costDelta - pl.high * 0.45;
    if (pl.bombLevel > 0) {
      // 炸弹惩罚：除非敌方仅剩 <=4 张危险冲线，或炸完后自己只剩 <=2 张稳走，否则省住炸弹
      if (rem.length <= 2) util += 26;
      else if (enemyDangerous) util += 12 - pl.bombLevel * 2.5;
      else util -= 22 + pl.bombLevel * 4;
    } else {
      // 普通同型管牌：积极压制对手夺回出牌权!
      util += enemyDangerous ? 16 : 9;
    }

    if (util > bestRespUtility) {
      bestRespUtility = util;
      bestResp = pl;
    }
  }

  if (!bestResp || bestRespUtility < 0) {
    return { type: "PASS" };
  }
  return { type: "PLAY", cardIds: bestResp.cards.map((c) => c.id) };
}

/**
 * 供玩家点击「💡智能提示」循环推荐最优合法牌组
 */
function getPlayerSmartHints(state, seat = 0) {
  if (state.phase !== "PLAY_PHASE" || state.turnSeat !== seat) return [];
  const prevPlay = state.trickLead ? state.trickLead.play : null;
  const mustH3 = state.isFirstPlayOfRound && state.mustIncludeHeart3;
  const all = enumerateLegalPlays(state.players[seat].hand, prevPlay, mustH3);
  if (all.length === 0) return [];

  // 去重等价牌型并按推荐度排序 (普通同型由小到大优先，炸弹排后避免误点拆炸)
  const seenKeys = new Set();
  const unique = [];
  for (const pl of all) {
    const key = `${pl.type}_${pl.length}_${pl.high}`;
    if (!seenKeys.has(key)) {
      seenKeys.add(key);
      unique.push(pl);
    }
  }

  unique.sort((a, b) => {
    if (a.cards.length === state.players[seat].hand.length) return -1;
    if (b.cards.length === state.players[seat].hand.length) return 1;
    if (a.bombLevel !== b.bombLevel) return a.bombLevel - b.bombLevel;
    if (!prevPlay && a.type === PLAY_TYPE.STRAIGHT && b.type !== PLAY_TYPE.STRAIGHT) return -1;
    if (!prevPlay && b.type === PLAY_TYPE.STRAIGHT && a.type !== PLAY_TYPE.STRAIGHT) return 1;
    return a.high - b.high;
  });

  return unique;
}

/**
 * 换算 PawMiniGameBridge/v1 治愈结算奖励 (coins: 10..55, fish: 1..2, loveDelta: 10..20)
 */
function buildHongshiBridgeResult(state, durationSec = 75) {
  const playerNet = state.scores[0];
  const won = playerNet > 0;
  const isDraw = playerNet === 0;
  const finishRank = state.players[0].finishRank;

  let coins = 16;
  if (playerNet < 0) {
    coins = Math.max(10, Math.min(18, 17 + Math.round(playerNet / 8)));
  } else if (isDraw) {
    coins = 24;
  } else {
    coins = Math.min(55, Math.max(30, 28 + Math.round(playerNet * 1.8) + (finishRank === 1 ? 6 : 2)));
  }

  const fish = won ? 2 : 1;
  const loveDelta = won ? 20 : (isDraw ? 14 : 10);
  const unlockedStickerId = won ? "sticker_northeast_hongshi" : null;
  const performanceScore = Math.max(15, Math.round(65 + playerNet * 4.5 + (finishRank === 1 ? 25 : finishRank === 2 ? 12 : 0)));

  return {
    resultId: `paw_northeast_hongshi_${state.seed}_${state.stepCount}`,
    gameId: "paw_northeast_hongshi",
    score: performanceScore,
    coins,
    fish,
    loveDelta,
    unlockedStickerId,
    durationSec: Math.max(5, Math.round(durationSec)),
    completed: true,
    meta: {
      mode: state.settlement?.mode || "2v2",
      outcome: state.settlement?.outcome || "UNKNOWN",
      multiplier: state.multiplier,
      netTeaPoints: playerNet,
      scores: [...state.scores],
    },
  };
}

module.exports = Object.assign(module.exports || {}, {
  CARD_CLASS,
  PLAY_TYPE,
  BOMB_LEVEL,
  SEAT_COMPANIONS,
  mulberry32,
  createStandard54Deck,
  STANDARD_DECK_54,
  CARD_BY_ID,
  getCard,
  canBeatSingle,
  verifyAll2916SinglePairs,
  sortCardsDesc,
  classifyPlay,
  canBeatPlay,
  resolve2v2Outcome,
  enumerateLegalPlays,
  createHongshiGame,
  submitRevealDecision,
  applyPlayAction,
  buildAiObservation,
  estimateTeammateBeliefs,
  chooseAiRevealFromObs,
  chooseAiPlayFromObs,
  getPlayerSmartHints,
  buildHongshiBridgeResult
});
