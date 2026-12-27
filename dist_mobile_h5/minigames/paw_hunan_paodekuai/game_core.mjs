/**
 * paw_hunan_paodekuai/game_core.mjs
 * 《萌爪湘味·十六张跑得快》纯 JS 零 DOM 依赖确定性规则引擎与最少手数拆牌控场 AI
 * - 48 张湖南正宗牌堆（去大小王、红桃/方块/梅花 2、黑桃 A，仅留 ♠2 与 ♥A/♦A/♣A）
 * - 三人各 16 张、首局黑桃 3 (S3) 先出必含 S3、有大必压（含炸弹）、下家报单顶最大单张
 * - 支持单张、对子、2+连对、5+顺子（不含2）、三带二（尾手领出可三不带/三带一）、飞机带翅膀（含尾手特例）、四张炸弹与三张 A 最大王牌炸弹
 */

export const GAME_ID = "paw_hunan_paodekuai";

export const PLAY_TYPE = Object.freeze({
  SINGLE: "SINGLE",
  PAIR: "PAIR",
  CONSECUTIVE_PAIRS: "CONSECUTIVE_PAIRS",
  STRAIGHT: "STRAIGHT",
  BOMB: "BOMB",
  TRIPLE_WITH_TWO: "TRIPLE_WITH_TWO",
  TRIPLE_TAIL: "TRIPLE_TAIL",
  AIRPLANE: "AIRPLANE",
  AIRPLANE_TAIL: "AIRPLANE_TAIL",
});

export const PAODEKUAI_COMPANIONS = Object.freeze({
  whale: Object.freeze({
    id: "whale",
    name: "汐汐",
    avatarFile: "./assets/avatar_whale.png",
    styleLabel: "湘江清风控牌",
    leadLines: Object.freeze(["湘江晚风吹，汐汐先出牌咯~", "顺顺当当走一手~", "慢品盖碗茶，这手稳稳走~"]),
    beatLines: Object.freeze(["有大必压，汐汐接住啦~", "小浪花顺势管上~", "茶香还暖着，这手归汐汐~"]),
    bombLines: Object.freeze(["🏮王牌灯笼亮，小炸弹出击！", "浪花开花，炸弹控场咯✨"]),
    baodanLines: Object.freeze(["🚨汐汐报单只剩1张啦~"]),
    passLines: Object.freeze(["要不起，歇歇爪喝口茶~", "这手真大，汐汐让过~"]),
    winLines: Object.freeze(["耶~ 汐汐抢先头游，糖油粑粑分你一半甜！"]),
    comfortLines: Object.freeze(["好牌好身手！这盅桂花芝麻茶敬头游~", "打得真漂亮，汐汐甘拜下风啦~"]),
  }),
  cat: Object.freeze({
    id: "cat",
    name: "奶橘",
    avatarFile: "./assets/avatar_cat.png",
    styleLabel: "火宫殿抢跑喵",
    leadLines: Object.freeze(["喵~ 本喵率先发车咯！", "连牌出击，看谁追得上喵~", "湘味茶席开张，走起~"]),
    beatLines: Object.freeze(["有大必压！本喵压一手~", "嘿咻，刚好大你一点点喵~", "接招啦，牌权拿来喵~"]),
    bombLines: Object.freeze(["🏮红椒礼花炸！本喵冲头游✨", "大炸弹震场，气势拉满喵！"]),
    baodanLines: Object.freeze(["🚨喵呜报单！本喵只剩最后1张咯！"]),
    passLines: Object.freeze(["要不起喵，先忍一手~", "牌太大啦，本喵喝茶看戏~"]),
    winLines: Object.freeze(["头游撞线喵！热腾腾茶点开席咯✨"]),
    comfortLines: Object.freeze(["喵哇太厉害啦，头游桂冠归你咯~", "你算牌好准喵，再来切磋一局！"]),
  }),
  fox: Object.freeze({
    id: "fox",
    name: "雪团",
    avatarFile: "./assets/avatar_fox.png",
    styleLabel: "岳麓桂香算牌",
    leadLines: Object.freeze(["桂香袅袅，雪团先探探路~", "拆好牌路，清爽领出~", "这一手请接招哟~"]),
    beatLines: Object.freeze(["按规矩有大必压，雪团管上~", "巧用高牌截回牌权~", "稳稳接住这一手~"]),
    bombLines: Object.freeze(["🏮金灯高挂，炸弹破局！", "算准时机，王牌炸弹出鞘✨"]),
    baodanLines: Object.freeze(["🚨雪团报单啦，仅剩最后1张！"]),
    passLines: Object.freeze(["要不起，雪团顺风让一让~", "管不上咯，请继续出牌~"]),
    winLines: Object.freeze(["算无遗策，雪团安全夺下头游✨"]),
    comfortLines: Object.freeze(["精彩绝伦的控牌！雪团为你鼓掌~", "这盘头游实至名归，喝口暖茶吧~"]),
  }),
});

function structuredCloneSafe(value) {
  return JSON.parse(JSON.stringify(value));
}

const SUITS = ["S", "H", "C", "D"];
const SUIT_SYMBOLS = { S: "♠", H: "♥", C: "♣", D: "♦" };
const SUIT_POWER = { S: 4, H: 3, C: 2, D: 1 };
const RANK_TEXT = {
  3: "3",
  4: "4",
  5: "5",
  6: "6",
  7: "7",
  8: "8",
  9: "9",
  10: "10",
  11: "J",
  12: "Q",
  13: "K",
  14: "A",
  15: "2",
};
const POW5 = Array.from({ length: 13 }, (_, i) => 5 ** i);

function makeCard(suit, power) {
  const rankLabel = RANK_TEXT[power] || String(power);
  const rank = power === 14 ? 1 : power === 15 ? 2 : power;
  return Object.freeze({
    id: suit + rankLabel,
    suit,
    suitSymbol: SUIT_SYMBOLS[suit],
    rank,
    rankLabel,
    power,
  });
}

export function createPaodekuai48Deck() {
  const result = [];
  for (let power = 3; power <= 15; power++) {
    for (const suit of SUITS) {
      if (power === 14 && suit === "S") continue;
      if (power === 15 && suit !== "S") continue;
      result.push(makeCard(suit, power));
    }
  }
  return result;
}

const DECK = createPaodekuai48Deck();
const CARD_MAP = new Map(DECK.map((c) => [c.id, c]));

export function cardsFromIds(cardIds) {
  if (!Array.isArray(cardIds)) return [];
  const list = [];
  for (const id of cardIds) {
    const c = CARD_MAP.get(typeof id === "string" ? id : id?.id);
    if (c) list.push({ ...c });
  }
  return sortCards(list);
}

function cardId(card) {
  return typeof card === "string" ? card : card && card.id;
}

function normalizeCards(cards) {
  if (!Array.isArray(cards)) return null;
  const ids = cards.map(cardId);
  if (ids.some((id) => !CARD_MAP.has(id))) return null;
  if (new Set(ids).size !== ids.length) return null;
  return ids.map((id) => CARD_MAP.get(id));
}

export function sortCards(cards) {
  const normalized = normalizeCards(cards);
  if (!normalized) throw new TypeError("牌集合无效");
  return [...normalized]
    .sort((a, b) => b.power - a.power || SUIT_POWER[b.suit] - SUIT_POWER[a.suit])
    .map((c) => ({ ...c }));
}

export function mulberry32(seed) {
  let a = Number(seed) >>> 0;
  return function random() {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function countsOf(cards) {
  const counts = Array(13).fill(0);
  for (const card of cards) counts[card.power - 3]++;
  return counts;
}

function encodeCounts(counts) {
  return counts.reduce((s, n, i) => s + n * POW5[i], 0);
}

function decodeCounts(code) {
  const result = [];
  for (let i = 0; i < 13; i++) {
    result.push(code % 5);
    code = Math.floor(code / 5);
  }
  return result;
}

function playLabel(type, power, size, mainLength) {
  const rText = RANK_TEXT[power] || String(power);
  switch (type) {
    case PLAY_TYPE.SINGLE:
      return `单${rText}`;
    case PLAY_TYPE.PAIR:
      return `对${rText}`;
    case PLAY_TYPE.CONSECUTIVE_PAIRS:
      return `${mainLength}连对`;
    case PLAY_TYPE.STRAIGHT:
      return `${size}张顺子`;
    case PLAY_TYPE.TRIPLE_WITH_TWO:
      return "三带二";
    case PLAY_TYPE.TRIPLE_TAIL:
      return size === 3 ? "尾手三不带" : "尾手三带一";
    case PLAY_TYPE.AIRPLANE:
      return `${mainLength}连飞机`;
    case PLAY_TYPE.AIRPLANE_TAIL:
      return "尾手飞机";
    case PLAY_TYPE.BOMB:
      return power === 14 ? "三A王牌炸" : `四${rText}炸弹`;
    default:
      return type;
  }
}

function descriptor(type, power, size, mainLength = 1) {
  return {
    type,
    power,
    size,
    mainLength,
    bombPower: type === PLAY_TYPE.BOMB ? power : 0,
    label: playLabel(type, power, size, mainLength),
  };
}

function consecutive(indices) {
  return indices.every((v, i) => i === 0 || v === indices[i - 1] + 1);
}

function classifyCounts(counts, isLastHand = false, isFreeLead = true) {
  const n = counts.reduce((a, b) => a + b, 0);
  if (n === 0) return null;
  const occupied = [];
  for (let i = 0; i < 13; i++) if (counts[i]) occupied.push(i);

  if (n === 4 && occupied.length === 1 && occupied[0] <= 10) {
    return descriptor(PLAY_TYPE.BOMB, occupied[0] + 3, n);
  }
  if (n === 3 && counts[11] === 3) {
    return descriptor(PLAY_TYPE.BOMB, 14, n);
  }
  if (n === 1) {
    return descriptor(PLAY_TYPE.SINGLE, occupied[0] + 3, n);
  }
  if (n === 2 && occupied.length === 1) {
    return descriptor(PLAY_TYPE.PAIR, occupied[0] + 3, n);
  }
  if (
    n >= 4 &&
    n % 2 === 0 &&
    occupied.length === n / 2 &&
    occupied.every((i) => i <= 11 && counts[i] === 2) &&
    consecutive(occupied)
  ) {
    return descriptor(
      PLAY_TYPE.CONSECUTIVE_PAIRS,
      occupied[occupied.length - 1] + 3,
      n,
      occupied.length
    );
  }
  if (n >= 5 && occupied.length === n && occupied.every((i) => i <= 11) && consecutive(occupied)) {
    return descriptor(PLAY_TYPE.STRAIGHT, occupied[occupied.length - 1] + 3, n, occupied.length);
  }

  if (counts.some((c) => c === 4) || counts[11] === 3) return null;

  const tailAllowed = isLastHand && isFreeLead;
  const airplaneCandidates = [];
  for (let k = 2; k <= 5; k++) {
    const regular = n === 5 * k;
    const tail = tailAllowed && n >= 3 * k && n < 5 * k;
    if (!regular && !tail) continue;
    for (let start = 0; start + k - 1 <= 10; start++) {
      let valid = true;
      for (let i = start; i < start + k; i++) {
        if (counts[i] !== 3) valid = false;
      }
      if (valid) {
        airplaneCandidates.push(
          descriptor(regular ? PLAY_TYPE.AIRPLANE : PLAY_TYPE.AIRPLANE_TAIL, start + k + 2, n, k)
        );
      }
    }
  }
  if (airplaneCandidates.length) {
    airplaneCandidates.sort((a, b) => b.mainLength - a.mainLength || b.power - a.power);
    return airplaneCandidates[0];
  }

  const triple = occupied.filter((i) => i <= 10 && counts[i] === 3);
  if (triple.length === 1) {
    if (n === 5) {
      return descriptor(PLAY_TYPE.TRIPLE_WITH_TWO, triple[0] + 3, n);
    }
    if (tailAllowed && (n === 3 || n === 4)) {
      return descriptor(PLAY_TYPE.TRIPLE_TAIL, triple[0] + 3, n);
    }
  }
  return null;
}

export function classifyPlay(cards, { isLastHand = false, isFreeLead = true } = {}) {
  const normalized = normalizeCards(cards);
  if (!normalized) return null;
  const play = classifyCounts(countsOf(normalized), isLastHand, isFreeLead);
  if (!play) return null;
  return { ...play, cardIds: normalized.map((c) => c.id).sort() };
}

export function canBeatPlay(candidate, target) {
  if (!candidate) return false;
  if (!target) return true;
  if (candidate.type === PLAY_TYPE.TRIPLE_TAIL || candidate.type === PLAY_TYPE.AIRPLANE_TAIL) {
    return false;
  }
  if (candidate.type === PLAY_TYPE.BOMB) {
    return target.type !== PLAY_TYPE.BOMB || candidate.bombPower > target.bombPower;
  }
  if (target.type === PLAY_TYPE.BOMB) return false;
  return (
    candidate.type === target.type &&
    candidate.size === target.size &&
    candidate.mainLength === target.mainLength &&
    candidate.power > target.power
  );
}

function rankTemplates(handCounts, includeTails) {
  const found = new Map();

  function emit(counts) {
    const code = encodeCounts(counts);
    if (found.has(code)) return;
    let play = classifyCounts(counts, false, true);
    let tail = false;
    if (!play && includeTails) {
      play = classifyCounts(counts, true, true);
      tail = Boolean(play);
    }
    if (play) {
      found.set(code, {
        counts: [...counts],
        code,
        play,
        tail,
        size: counts.reduce((a, b) => a + b, 0),
      });
    }
  }

  for (let i = 0; i < 13; i++) {
    for (const amount of [1, 2, 4]) {
      if (handCounts[i] >= amount) {
        const c = Array(13).fill(0);
        c[i] = amount;
        emit(c);
      }
    }
  }
  if (handCounts[11] === 3) {
    const c = Array(13).fill(0);
    c[11] = 3;
    emit(c);
  }

  for (const amount of [1, 2]) {
    const minimum = amount === 1 ? 5 : 2;
    for (let start = 0; start <= 11; start++) {
      const c = Array(13).fill(0);
      for (let end = start; end <= 11; end++) {
        if (handCounts[end] < amount) break;
        c[end] = amount;
        if (end - start + 1 >= minimum) emit(c);
      }
    }
  }

  const total = handCounts.reduce((a, b) => a + b, 0);
  for (let k = 1; k <= 5; k++) {
    if (3 * k > total) break;
    for (let start = 0; start + k - 1 <= 10; start++) {
      const core = Array(13).fill(0);
      let valid = true;
      for (let i = start; i < start + k; i++) {
        if (handCounts[i] < 3) valid = false;
        core[i] = 3;
      }
      if (!valid) continue;
      const caps = handCounts.map((n, i) => {
        if (core[i]) return 0;
        return Math.min(n, i === 11 ? 2 : 3);
      });
      const suffix = Array(14).fill(0);
      for (let i = 12; i >= 0; i--) suffix[i] = suffix[i + 1] + caps[i];

      function wings(index, left) {
        if (left < 0 || left > suffix[index]) return;
        if (index === 13) {
          if (left === 0) emit(core);
          return;
        }
        const base = core[index];
        for (let amount = 0; amount <= Math.min(caps[index], left); amount++) {
          core[index] = base + amount;
          wings(index + 1, left - amount);
        }
        core[index] = base;
      }

      const low = includeTails ? 0 : 2 * k;
      for (let wingCount = low; wingCount <= 2 * k; wingCount++) {
        if (3 * k + wingCount <= total) wings(0, wingCount);
      }
    }
  }
  return [...found.values()];
}

function combinations(values, k) {
  const result = [];
  function visit(start, picked) {
    if (picked.length === k) {
      result.push([...picked]);
      return;
    }
    for (let i = start; i <= values.length - (k - picked.length); i++) {
      picked.push(values[i]);
      visit(i + 1, picked);
      picked.pop();
    }
  }
  visit(0, []);
  return result;
}

function playKey(play) {
  return play.type + ":" + play.cardIds.join(",");
}

function compareText(a, b) {
  return a < b ? -1 : a > b ? 1 : 0;
}

function legalFromView(view, compact = false) {
  if (view.winnerSeat !== null || view.currentSeat !== view.seat) return [];
  const hand = normalizeCards(view.hand);
  if (!hand || hand.length === 0) return [];

  const counts = countsOf(hand);
  const groups = Array.from({ length: 13 }, () => []);
  for (const c of hand) groups[c.power - 3].push(c.id);
  for (const group of groups) group.sort();

  const free = view.trickLead === null;
  const target = free ? null : view.trickLead.play;
  const nextIsSingle = view.handCounts[(view.seat + 1) % 3] === 1;
  const maxPower = Math.max(...hand.map((c) => c.power));
  const first = view.isFirstPlayOfRound;
  const result = [];

  for (const template of rankTemplates(counts, free)) {
    const last = template.size === hand.length;
    const p = classifyCounts(template.counts, last, free);
    if (!p || !canBeatPlay(p, target)) continue;
    if (p.type === PLAY_TYPE.SINGLE && nextIsSingle && p.power !== maxPower) {
      continue;
    }
    if (first && template.counts[0] === 0) continue;

    const choices = [];
    let valid = true;
    for (let i = 0; i < 13; i++) {
      if (!template.counts[i]) continue;
      let variants = combinations(groups[i], template.counts[i]);
      if (first && i === 0) variants = variants.filter((v) => v.includes("S3"));
      if (compact) variants = variants.slice(0, 1);
      if (!variants.length) valid = false;
      choices.push(variants);
    }
    if (!valid) continue;

    function expand(index, ids) {
      if (index === choices.length) {
        result.push({ ...p, cardIds: [...ids].sort() });
        return;
      }
      for (const variant of choices[index]) {
        expand(index + 1, ids.concat(variant));
      }
    }
    expand(0, []);
  }
  result.sort((a, b) => compareText(playKey(a), playKey(b)));
  return result;
}

function gameView(game, seat) {
  return {
    seat,
    hand: game.players[seat].hand,
    handCounts: game.players.map((p) => p.hand.length),
    trickLead: game.trickLead,
    isFirstPlayOfRound: game.isFirstPlayOfRound,
    currentSeat: game.currentSeat,
    winnerSeat: game.winnerSeat,
  };
}

export function getLegalPlays(game, seat) {
  if (!Number.isInteger(seat) || seat < 0 || seat > 2) return [];
  return legalFromView(gameView(game, seat));
}

const ALL_COMPANION_IDS = ["whale", "cat", "fox"];

export function createGame(seed, humanCharId = "whale") {
  const cleanSeed = Number(seed) >>> 0;
  const human = ALL_COMPANION_IDS.includes(humanCharId) ? humanCharId : "whale";
  const others = ALL_COMPANION_IDS.filter((id) => id !== human);
  const chars = [human, ...others];

  const deck = createPaodekuai48Deck();
  const rng = mulberry32(cleanSeed);
  for (let i = deck.length - 1; i > 0; i--) {
    const j = Math.floor(rng() * (i + 1));
    [deck[i], deck[j]] = [deck[j], deck[i]];
  }

  const players = chars.map((characterId, seat) => ({
    seat,
    characterId,
    companionId: characterId,
    name: seat === 0 ? "你" : PAODEKUAI_COMPANIONS[characterId].name,
    hand: sortCards(deck.slice(seat * 16, seat * 16 + 16)),
    lastAction: null,
    bubbleText: "",
  }));

  const opener = players.findIndex((p) => p.hand.some((c) => c.id === "S3"));
  return {
    gameId: GAME_ID,
    seed: cleanSeed,
    players,
    currentSeat: opener,
    turnSeat: opener,
    isFirstPlayOfRound: true,
    trickLead: null,
    consecutivePasses: 0,
    playedHistory: [],
    actionCount: 0,
    stepCount: 0,
    finished: false,
    winnerSeat: null,
    winnerScore: 0,
    remainingScores: [0, 0, 0],
    settlement: null,
    elapsedSec: 0,
  };
}

export function restoreGameFromSave(saved) {
  if (!saved || typeof saved !== "object" || !Array.isArray(saved.players) || saved.players.length !== 3) {
    return null;
  }
  try {
    const seen = new Set();
    const players = saved.players.map((p, seat) => {
      const compId = ALL_COMPANION_IDS.includes(p.companionId || p.characterId)
        ? (p.companionId || p.characterId)
        : ALL_COMPANION_IDS[seat];
      const hand = sortCards((p.hand || []).map((c) => (typeof c === "string" ? c : c.id)));
      for (const c of hand) {
        if (seen.has(c.id)) return null;
        seen.add(c.id);
      }
      let lastAction = null;
      if (p.lastAction && p.lastAction.type === "PASS") {
        lastAction = { type: "PASS" };
      } else if (p.lastAction && p.lastAction.play && Array.isArray(p.lastAction.play.cardIds)) {
        lastAction = { type: "PLAY", play: structuredCloneSafe(p.lastAction.play) };
      }
      return {
        seat,
        characterId: compId,
        companionId: compId,
        name: seat === 0 ? "你" : PAODEKUAI_COMPANIONS[compId].name,
        hand,
        lastAction,
        bubbleText: typeof p.bubbleText === "string" ? p.bubbleText : "",
      };
    });
    if (players.some((p) => !p)) return null;

    const currentSeat = Number(saved.currentSeat ?? saved.turnSeat);
    if (!Number.isInteger(currentSeat) || currentSeat < 0 || currentSeat > 2) return null;
    const winnerSeat = saved.winnerSeat === 0 || saved.winnerSeat === 1 || saved.winnerSeat === 2 ? saved.winnerSeat : null;

    let trickLead = null;
    if (saved.trickLead && saved.trickLead.play && Array.isArray(saved.trickLead.play.cardIds)) {
      trickLead = structuredCloneSafe(saved.trickLead);
    }

    const actionCount = Math.max(0, Math.floor(Number(saved.actionCount ?? saved.stepCount) || 0));
    return {
      gameId: GAME_ID,
      seed: Number(saved.seed) >>> 0,
      players,
      currentSeat,
      turnSeat: currentSeat,
      isFirstPlayOfRound: Boolean(saved.isFirstPlayOfRound),
      trickLead,
      consecutivePasses: Math.max(0, Math.min(2, Number(saved.consecutivePasses) || 0)),
      playedHistory: Array.isArray(saved.playedHistory) ? structuredCloneSafe(saved.playedHistory) : [],
      actionCount,
      stepCount: actionCount,
      finished: winnerSeat !== null || Boolean(saved.finished),
      winnerSeat,
      winnerScore: Number(saved.winnerScore) || 0,
      remainingScores: Array.isArray(saved.remainingScores) ? [...saved.remainingScores] : [0, 0, 0],
      settlement: saved.settlement ? structuredCloneSafe(saved.settlement) : null,
      elapsedSec: Math.max(0, Math.floor(Number(saved.elapsedSec) || 0)),
    };
  } catch (_err) {
    return null;
  }
}

export function buildPublicObservation(game, seat, compact = false) {
  if (!Number.isInteger(seat) || seat < 0 || seat > 2) {
    throw new RangeError("座位无效");
  }
  const view = structuredCloneSafe(gameView(game, seat));
  view.playedHistory = structuredCloneSafe(game.playedHistory);
  view.legalPlays = legalFromView(view, compact);
  return view;
}

function remainingScore(n) {
  if (n <= 1) return 0;
  return n === 16 ? 32 : n;
}

function pickLine(lines, cursor) {
  if (!Array.isArray(lines) || lines.length === 0) return "";
  return lines[Math.abs(cursor) % lines.length];
}

export function applyAction(game, seat, action) {
  const reject = (reason) => ({ ok: false, reason });
  if (!action || typeof action !== "object") return reject("行动格式无效");
  if (game.winnerSeat !== null) return reject("本局已结束");
  if (seat !== game.currentSeat) return reject("尚未轮到该座位");

  const actor = game.players[seat];
  const comp = PAODEKUAI_COMPANIONS[actor.companionId] || PAODEKUAI_COMPANIONS.whale;

  if (action.type === "PASS") {
    if (!game.trickLead) return reject("自由领出时不能要不起");
    if (legalFromView(gameView(game, seat), true).length) {
      return reject("湖南规则有大必压，手中有可压的牌须出牌");
    }
    game.actionCount++;
    game.stepCount = game.actionCount;
    game.consecutivePasses++;
    actor.lastAction = { type: "PASS" };
    if (seat !== 0) {
      actor.bubbleText = pickLine(comp.passLines, game.actionCount);
    }

    if (game.consecutivePasses === 2) {
      const leader = game.trickLead.seat;
      game.trickLead = null;
      game.consecutivePasses = 0;
      game.currentSeat = leader;
      game.turnSeat = leader;
      for (const p of game.players) {
        if (p.seat !== leader) p.lastAction = null;
      }
    } else {
      game.currentSeat = (seat + 1) % 3;
      game.turnSeat = game.currentSeat;
    }
    return { ok: true, play: null };
  }

  if (action.type !== "PLAY" || !Array.isArray(action.cardIds)) {
    return reject("行动格式无效");
  }
  if (action.cardIds.some((id) => typeof id !== "string")) {
    return reject("牌标识无效");
  }
  const ids = [...action.cardIds];
  if (!ids.length || new Set(ids).size !== ids.length) {
    return reject("牌集合为空或重复");
  }
  const hand = actor.hand;
  const held = new Set(hand.map((c) => c.id));
  if (ids.some((id) => !held.has(id))) return reject("所选牌不在手中");

  const free = game.trickLead === null;
  const play = classifyPlay(ids, {
    isLastHand: ids.length === hand.length,
    isFreeLead: free,
  });
  if (!play) return reject("所选牌型不合法");
  if (game.isFirstPlayOfRound && !ids.includes("S3")) {
    return reject("首手出牌必须包含黑桃3 (♠3)");
  }
  if (
    game.players[(seat + 1) % 3].hand.length === 1 &&
    play.type === PLAY_TYPE.SINGLE &&
    play.power !== Math.max(...hand.map((c) => c.power))
  ) {
    return reject("下家已报单，出单张必须顶手中最大单牌");
  }
  if (!canBeatPlay(play, free ? null : game.trickLead.play)) {
    return reject("这手牌管不住桌面牌");
  }

  if (free) {
    for (const p of game.players) p.lastAction = null;
  }

  const removed = new Set(ids);
  actor.hand = hand.filter((c) => !removed.has(c.id));
  actor.lastAction = { type: "PLAY", play };
  game.trickLead = { seat, play };
  game.isFirstPlayOfRound = false;
  game.consecutivePasses = 0;
  game.actionCount++;
  game.stepCount = game.actionCount;
  game.playedHistory.push({
    seat,
    cardIds: [...play.cardIds],
    play: structuredCloneSafe(play),
  });

  if (seat !== 0) {
    if (actor.hand.length === 0) {
      actor.bubbleText = pickLine(comp.winLines, game.actionCount);
    } else if (actor.hand.length === 1) {
      actor.bubbleText = pickLine(comp.baodanLines, game.actionCount);
    } else if (play.type === PLAY_TYPE.BOMB) {
      actor.bubbleText = pickLine(comp.bombLines, game.actionCount);
    } else if (free) {
      actor.bubbleText = pickLine(comp.leadLines, game.actionCount);
    } else {
      actor.bubbleText = pickLine(comp.beatLines, game.actionCount);
    }
  }

  if (actor.hand.length === 0) {
    game.winnerSeat = seat;
    game.finished = true;
    game.remainingScores = game.players.map((p, i) => (i === seat ? 0 : remainingScore(p.hand.length)));
    game.winnerScore = game.remainingScores.reduce((a, b) => a + b, 0);
    const scoreDeltas = game.players.map((_, i) =>
      i === seat ? game.winnerScore : -game.remainingScores[i]
    );
    game.settlement = { winnerSeat: seat, scoreDeltas };
    game.currentSeat = seat;
    game.turnSeat = seat;
  } else {
    game.currentSeat = (seat + 1) % 3;
    game.turnSeat = game.currentSeat;
  }
  return { ok: true, play };
}

function toAction(play) {
  return play ? { type: "PLAY", cardIds: [...play.cardIds] } : { type: "PASS" };
}

export function chooseRandomLegalAction(obs, rngFn = Math.random) {
  if (!obs.legalPlays.length) return { type: "PASS" };
  const value = rngFn();
  if (!(value >= 0 && value < 1)) throw new RangeError("随机值须在左闭右开单位区间");
  return toAction(obs.legalPlays[Math.floor(value * obs.legalPlays.length)]);
}

function playCounts(play) {
  return countsOf(play.cardIds.map((id) => CARD_MAP.get(id)));
}

function splitBombCount(handCounts, selectedCounts) {
  let result = 0;
  for (let i = 0; i < 13; i++) {
    const bomb = handCounts[i] === 4 || (i === 11 && handCounts[i] === 3);
    if (bomb && selectedCounts[i] > 0 && selectedCounts[i] < handCounts[i]) {
      result++;
    }
  }
  return result;
}

const LEAD_ORDER = {
  STRAIGHT: 0,
  CONSECUTIVE_PAIRS: 1,
  AIRPLANE: 2,
  AIRPLANE_TAIL: 2,
  TRIPLE_WITH_TWO: 3,
  TRIPLE_TAIL: 3,
  PAIR: 4,
  SINGLE: 5,
  BOMB: 6,
};

function tupleCompare(a, b) {
  for (let i = 0; i < Math.min(a.length, b.length); i++) {
    if (a[i] !== b[i]) return a[i] < b[i] ? -1 : 1;
  }
  return a.length - b.length;
}

export function chooseBaselineAiAction(obs) {
  if (!obs.legalPlays.length) return { type: "PASS" };
  const counts = countsOf(normalizeCards(obs.hand));
  const free = obs.trickLead === null;
  const nextSingle = obs.handCounts[(obs.seat + 1) % 3] === 1;
  const ranked = obs.legalPlays.map((p) => {
    const split = splitBombCount(counts, playCounts(p));
    let rank;
    if (!free) {
      const same = p.type === obs.trickLead.play.type;
      rank = [split, same ? 0 : 1, p.power, p.size, playKey(p)];
    } else {
      rank = [
        p.size === obs.hand.length ? -1 : 0,
        split,
        nextSingle && p.size === 1 ? 1 : 0,
        LEAD_ORDER[p.type],
        -p.size,
        p.power,
        playKey(p),
      ];
    }
    return { p, rank };
  });
  ranked.sort((a, b) => tupleCompare(a.rank, b.rank));
  return toAction(ranked[0].p);
}

function makePlanner(handCounts) {
  const templates = rankTemplates(handCounts, true);
  templates.sort((a, b) => b.size - a.size || a.code - b.code);
  const byRank = Array.from({ length: 13 }, () => []);
  for (const t of templates) {
    for (let i = 0; i < 13; i++) if (t.counts[i]) byRank[i].push(t);
  }
  const memo = new Map();

  function solve(code, tailAllowed = true) {
    if (code === 0) return 0;
    const key = code * 2 + Number(tailAllowed);
    if (memo.has(key)) return memo.get(key);
    const counts = decodeCounts(code);
    const first = counts.findIndex((n) => n > 0);
    const n = counts.reduce((a, b) => a + b, 0);
    const candidates = byRank[first].filter(
      (t) => (!t.tail || tailAllowed) && t.counts.every((v, i) => v <= counts[i])
    );
    let best = n;
    const maxSize = Math.max(...candidates.map((t) => t.size));
    const lower = Math.ceil(n / maxSize);
    for (const t of candidates) {
      const next = 1 + solve(code - t.code, tailAllowed && !t.tail);
      if (next < best) best = next;
      if (best === lower) break;
    }
    memo.set(key, best);
    return best;
  }

  return { solve };
}

function masterPowers(obs, ownCounts) {
  const seen = Array(13).fill(0);
  for (const entry of obs.playedHistory) {
    for (const id of entry.cardIds) seen[CARD_MAP.get(id).power - 3]++;
  }
  const total = [...Array(11).fill(4), 3, 1];
  const masters = new Set();
  let higherOutside = 0;
  for (let i = 12; i >= 0; i--) {
    if (ownCounts[i] > 0 && higherOutside === 0) masters.add(i + 3);
    higherOutside += Math.max(0, total[i] - seen[i] - ownCounts[i]);
  }
  return masters;
}

function skilledRanked(obs) {
  if (!obs.legalPlays.length) return [];
  const own = countsOf(normalizeCards(obs.hand));
  const ownCode = encodeCounts(own);
  const planner = makePlanner(own);
  const masters = masterPowers(obs, own);
  const free = obs.trickLead === null;
  const nextCount = obs.handCounts[(obs.seat + 1) % 3];
  const danger = nextCount <= 3;
  const rankCache = new Map();

  const ranked = obs.legalPlays.map((p) => {
    const selected = playCounts(p);
    const selectedCode = encodeCounts(selected);
    if (!rankCache.has(selectedCode)) {
      const rest = ownCode - selectedCode;
      if (rest === 0) {
        rankCache.set(selectedCode, [-1000000, 0, 0]);
      } else {
        const turns = planner.solve(rest);
        const split = splitBombCount(own, selected);
        const bomb = p.type === PLAY_TYPE.BOMB;
        const master = p.type === PLAY_TYPE.SINGLE && masters.has(p.power);
        const secure = bomb || master;
        let value = turns * 100 + split * 180;

        if (free) {
          value -= p.size * 3;
          value += secure ? 16 : 0;
          value += p.power >= 14 && !secure ? 10 : 0;
          if (turns === 1 && secure) value -= 125;
          if (danger) {
            if (p.size > nextCount) value -= 50;
            if (p.type === PLAY_TYPE.SINGLE) value += 70 - p.power * 6;
            if (bomb) value -= 20;
          }
        } else {
          value += p.power * 0.3 + (bomb ? 28 : 0);
          if (turns <= 1 && secure) value -= 90;
          if (danger) {
            value -= p.power * 3;
            if (bomb) value -= 55;
          }
        }
        rankCache.set(selectedCode, [value, turns, -p.size]);
      }
    }
    return {
      p,
      rank: [...rankCache.get(selectedCode), p.power, playKey(p)],
    };
  });
  ranked.sort((a, b) => tupleCompare(a.rank, b.rank));
  return ranked.map((item) => item.p);
}

export function chooseSkilledControlAction(obs) {
  return toAction(skilledRanked(obs)[0]);
}

export function getSmartHints(game, seat) {
  return skilledRanked(buildPublicObservation(game, seat));
}

export function coinsForPaodekuaiRun(game, humanSeat = 0) {
  if (!Number.isInteger(humanSeat) || humanSeat < 0 || humanSeat > 2) {
    throw new RangeError("座位无效");
  }
  if (game.winnerSeat === null) throw new Error("本局尚未结束");
  if (game.winnerSeat === humanSeat) {
    return Math.min(50, 28 + Math.floor(game.winnerScore / 2));
  }
  return Math.max(14, 22 - Math.floor(game.players[humanSeat].hand.length / 2));
}
