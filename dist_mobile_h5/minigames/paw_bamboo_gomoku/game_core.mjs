// game_core.mjs
// 《萌爪竹庭·五子棋 paw_bamboo_gomoku》确定性核心规则与三档启发式/极大极小值 AI 引擎
export const GAME_ID = "paw_bamboo_gomoku";
export const BOARD_SIZE = 9;
export const TOTAL_CELLS = 81;

export const AI_TIERS = Object.freeze({
  easy: Object.freeze({ id: "easy", name: "汐汐", title: "轻风入门" }),
  medium: Object.freeze({ id: "medium", name: "奶橘", title: "进阶谋士" }),
  hard: Object.freeze({ id: "hard", name: "雪团", title: "竹庭棋圣" }),
});

export const GOMOKU_COMPANIONS = Object.freeze({
  whale: Object.freeze({
    id: "whale",
    name: "汐汐",
    tier: "easy",
    title: "轻风入门",
    avatarFile: "./assets/avatar_whale.png",
    welcomeLines: [
      "竹影轻摇茶香暖，陪你慢慢下一局无压力五子棋~",
      "小鳍就位！9×9无禁手五连即胜，随时可以悔一步哦~",
    ],
    moveLines: [
      "啵~ 这一爪轻轻落在竹影旁，轮到你啦！",
      "不着急，喝口清茶看看四周的连线机会吧~",
      "风吹竹叶沙沙响，我想往这边铺一朵小浪花~",
    ],
    threatLines: [
      "哇，你的棋子连得好紧凑，我要小心挡一下啦~",
      "这里有连续的猫爪印，留心看看下一步哦！",
    ],
    winLines: ["谢谢你陪我对弈，胜负皆风雅，再喝一口暖茶吧~"],
    playerWinLines: ["好漂亮的五子连珠！这一步妙手值得收进竹庭棋谱~"],
    drawLines: ["81格落满啦！棋盘满满，竹庭的陪伴也满满~"],
  }),
  cat: Object.freeze({
    id: "cat",
    name: "奶橘",
    tier: "medium",
    title: "进阶谋士",
    avatarFile: "./assets/avatar_cat.png",
    welcomeLines: [
      "喵呜~ 竹庭棋席已摆好，来切磋一局活三冲四吧！",
      "执黑执白随你挑，遇到难处点『棋路提示』我帮你参谋~",
    ],
    moveLines: [
      "喵~ 占住要道，攻守兼备的一爪！",
      "既连自己的棋筋，也盯着你的斜线呼应哦~",
      "竹影斜映天元位，看看你准备怎么破招？",
    ],
    threatLines: [
      "喵呜！嗅到四连先手的气息，赶紧封住这格！",
      "这手斜飞很有威胁呀，奶橘得认真防守了~",
    ],
    winLines: ["嘿嘿，侥幸连成五爪！喝盏汝窑清茶再来一局吧~"],
    playerWinLines: ["喵呜佩服！双线呼应防不胜防，进阶印章归你啦！"],
    drawLines: ["满盘星罗棋布不分伯仲，真是棋逢对手的一局~"],
  }),
  fox: Object.freeze({
    id: "fox",
    name: "雪团",
    tier: "hard",
    title: "竹庭棋圣",
    avatarFile: "./assets/avatar_fox.png",
    welcomeLines: [
      "清风拂翠竹，落子见真章。请赐教竹庭棋圣局~",
      "善弈者谋势，9×9方寸之间最看双活三与先手次序。",
    ],
    moveLines: [
      "落玉声清，这一子伏下两路先手呼应。",
      "守中带攻，且看你如何化解这处双线牵制。",
      "棋道如烹茶，急缓得宜方能水到渠成。",
    ],
    threatLines: [
      "好凌厉的杀招，幸好提前算清了这一处防点。",
      "锋芒已露，雪团可不能让这一线轻易成五~",
    ],
    winLines: ["承让啦~ 你的中盘布局已有章法，再弈一局定能破阵！"],
    playerWinLines: ["妙极！竟能算破竹庭三层深搜，棋圣印章实至名归！"],
    drawLines: ["八十一格落子无悔，满盘和气，当浮一大白茶~"],
  }),
});

const DIRS = [[0, 1], [1, 0], [1, 1], [1, -1]];
const has = (o, k) => Object.prototype.hasOwnProperty.call(o, k);
const uint = (x) => Number.isInteger(x) && x >= 0 && x <= 0xffffffff;
const clone = (x) => JSON.parse(JSON.stringify(x));

export function nextMulberry32(state) {
  const nextState = ((state >>> 0) + 0x6d2b79f5) >>> 0;
  let t = nextState;
  t = Math.imul(t ^ (t >>> 15), t | 1);
  t ^= (t + Math.imul(t ^ (t >>> 7), t | 61)) | 0;
  return [((t ^ (t >>> 14)) >>> 0) / 4294967296, nextState];
}

export function createGame(seed, { humanColor = 1, tier = "medium" } = {}) {
  if (!uint(seed)) throw new TypeError("seed must be a uint32");
  if (humanColor !== 1 && humanColor !== 2) throw new TypeError("humanColor");
  if (!has(AI_TIERS, tier)) throw new TypeError("tier");
  return {
    gameId: GAME_ID,
    seed,
    humanColor,
    aiColor: 3 - humanColor,
    tier,
    rngState: seed,
    board: Array(81).fill(0),
    currentColor: 1,
    movesCount: 0,
    movesHistory: [],
    lastMoveIdx: -1,
    undoRemaining: 1,
    finished: false,
    winner: null,
    winLine: [],
    endReason: null,
  };
}

function random(game) {
  if (!has(game, "_turnRngState")) game._turnRngState = game.rngState;
  const [v, s] = nextMulberry32(game.rngState);
  game.rngState = s;
  return v;
}

function lineAt(board, idx, color) {
  const r = Math.floor(idx / 9);
  const c = idx % 9;
  for (const [dr, dc] of DIRS) {
    const before = [];
    const after = [];
    for (let k = 1; k < 9; k++) {
      const y = r - dr * k;
      const x = c - dc * k;
      if (y < 0 || y > 8 || x < 0 || x > 8 || board[y * 9 + x] !== color) break;
      before.push(y * 9 + x);
    }
    for (let k = 1; k < 9; k++) {
      const y = r + dr * k;
      const x = c + dc * k;
      if (y < 0 || y > 8 || x < 0 || x > 8 || board[y * 9 + x] !== color) break;
      after.push(y * 9 + x);
    }
    const line = before.reverse().concat([idx], after);
    if (line.length >= 5) return line;
  }
  return [];
}

export function placeStone(game, idx) {
  if (!Number.isInteger(idx) || idx < 0 || idx >= 81) {
    return { ok: false, reason: "invalid_index" };
  }
  if (game.finished) return { ok: false, reason: "finished" };
  if (game.board[idx] !== 0) return { ok: false, reason: "occupied" };
  const color = game.currentColor;
  const prevRngState = has(game, "_turnRngState") ? game._turnRngState : game.rngState;
  game.movesHistory.push({ idx, color, prevRngState });
  delete game._turnRngState;
  game.board[idx] = color;
  game.movesCount++;
  game.lastMoveIdx = idx;
  game.winLine = lineAt(game.board, idx, color);
  if (game.winLine.length) {
    game.finished = true;
    game.winner = color;
    game.endReason = "win";
  } else if (game.movesCount === 81) {
    game.finished = true;
    game.winner = 0;
    game.endReason = "draw";
  } else {
    game.currentColor = 3 - color;
  }
  return {
    ok: true,
    idx,
    color,
    finished: game.finished,
    winner: game.winner,
    winLine: game.winLine.slice(),
  };
}

export function undoRoundMove(game) {
  if (game.finished) return { ok: false, reason: "finished" };
  if (game.undoRemaining <= 0) return { ok: false, reason: "no_undo" };
  const n = game.movesHistory.length;
  let count = 0;
  if (game.currentColor === game.humanColor && n >= 2) count = 2;
  else if (n && game.movesHistory[n - 1].color === game.humanColor) count = 1;
  if (!count) return { ok: false, reason: "nothing_to_undo" };
  const first = game.movesHistory[n - count];
  game.rngState = first.prevRngState;
  game.currentColor = first.color;
  for (let i = 0; i < count; i++) {
    const m = game.movesHistory.pop();
    game.board[m.idx] = 0;
  }
  delete game._turnRngState;
  game.movesCount = game.movesHistory.length;
  game.lastMoveIdx = game.movesCount ? game.movesHistory[game.movesCount - 1].idx : -1;
  game.undoRemaining--;
  game.finished = false;
  game.winner = null;
  game.winLine = [];
  game.endReason = null;
  return { ok: true, undone: count };
}

export function restoreGameFromSave(saved) {
  try {
    if (!saved || typeof saved !== "object" || Array.isArray(saved)) return null;
    if (saved.gameId !== GAME_ID || !uint(saved.seed) || !uint(saved.rngState)) {
      return null;
    }
    if (
      !Array.isArray(saved.board) ||
      saved.board.length !== 81 ||
      !saved.board.every((x) => Number.isInteger(x) && x >= 0 && x <= 2)
    ) {
      return null;
    }
    if (!Array.isArray(saved.movesHistory) || saved.movesHistory.length > 81) {
      return null;
    }
    if (saved.undoRemaining !== 0 && saved.undoRemaining !== 1) return null;
    const g = createGame(saved.seed, {
      humanColor: saved.humanColor,
      tier: saved.tier,
    });
    for (const m of saved.movesHistory) {
      if (!m || m.color !== g.currentColor || !uint(m.prevRngState)) return null;
      g.rngState = m.prevRngState;
      if (!placeStone(g, m.idx).ok) return null;
    }
    const fields = [
      "board",
      "currentColor",
      "movesCount",
      "movesHistory",
      "lastMoveIdx",
      "finished",
      "winner",
      "winLine",
      "endReason",
      "aiColor",
    ];
    for (const key of fields) {
      if (JSON.stringify(g[key]) !== JSON.stringify(saved[key])) return null;
    }
    g.rngState = saved.rngState;
    g.undoRemaining = saved.undoRemaining;
    if (has(saved, "_turnRngState")) {
      if (!uint(saved._turnRngState) || g.finished) return null;
      g._turnRngState = saved._turnRngState;
    }
    if (
      has(saved, "elapsedSec") &&
      typeof saved.elapsedSec === "number" &&
      Number.isFinite(saved.elapsedSec) &&
      saved.elapsedSec >= 0
    ) {
      g.elapsedSec = Math.floor(saved.elapsedSec);
    }
    return clone(g);
  } catch {
    return null;
  }
}

const NEIGHBORS = Array.from({ length: 81 }, (_, idx) => {
  const r = Math.floor(idx / 9);
  const c = idx % 9;
  return DIRS.map(([dr, dc]) => {
    const a = [];
    for (let k = -4; k <= 4; k++) {
      if (k === 0) continue;
      const y = r + dr * k;
      const x = c + dc * k;
      a.push(y < 0 || y > 8 || x < 0 || x > 8 ? -1 : y * 9 + x);
    }
    return a;
  });
});

const LOCAL = Array.from({ length: 81 }, (_, i) => {
  const a = [];
  const r = Math.floor(i / 9);
  const c = i % 9;
  for (let y = Math.max(0, r - 2); y <= Math.min(8, r + 2); y++) {
    for (let x = Math.max(0, c - 2); x <= Math.min(8, c + 2); x++) {
      a.push(y * 9 + x);
    }
  }
  return a;
});

const CENTER = Array.from(
  { length: 81 },
  (_, idx) => (8 - Math.abs(Math.floor(idx / 9) - 4) - Math.abs((idx % 9) - 4)) * 6
);

const PATTERN_BASIC = new Array(6561);
const PATTERN_ADV = new Array(6561);
const PATTERN_F1 = new Array(6561);
const PATTERN_LF = new Array(6561);
const PATTERN_TH = new Array(6561);
const PATTERN_WIN = new Array(6561);

let _patternReady = false;

function winningExtensions(a) {
  let mask = 0;
  for (let s = 0; s <= 4; s++) {
    let ones = 0;
    let zeros = 0;
    let empty = -1;
    for (let j = s; j < s + 5; j++) {
      if (a[j] === 1) ones++;
      else if (a[j] === 0) {
        zeros++;
        empty = j;
      }
    }
    if (ones === 4 && zeros === 1) mask |= 1 << empty;
  }
  let count = 0;
  while (mask) {
    mask &= mask - 1;
    count++;
  }
  return count;
}

function ensurePatterns() {
  if (_patternReady) return;
  _patternReady = true;
  for (let code = 0; code < 6561; code++) {
    let v = code;
    const a = Array(9).fill(1);
    for (let j = 8; j >= 0; j--) {
      if (j === 4) continue;
      a[j] = v % 3;
      v = Math.floor(v / 3);
    }
    let l = 4;
    let r = 4;
    while (l > 0 && a[l - 1] === 1) l--;
    while (r < 8 && a[r + 1] === 1) r++;
    const length = r - l + 1;
    const open =
      Number(l > 0 && a[l - 1] === 0) + Number(r < 8 && a[r + 1] === 0);
    let basic = 0;
    if (length >= 5) basic = 1000000;
    else if (length === 4) basic = open === 2 ? 100000 : open ? 12000 : 0;
    else if (length === 3) basic = open === 2 ? 7500 : open ? 800 : 0;
    else if (length === 2) basic = open === 2 ? 240 : open ? 40 : 0;

    let four = 0;
    let three = 0;
    let advanced = basic;
    if (length < 5) {
      four = winningExtensions(a);
      if (four >= 2) advanced = Math.max(advanced, 100000);
      else if (four === 1) advanced = Math.max(advanced, 12000);
      else {
        for (let j = 0; j < 9; j++) {
          if (a[j] !== 0) continue;
          a[j] = 1;
          if (winningExtensions(a) >= 2) three = 1;
          a[j] = 0;
          if (three) break;
        }
        if (three) advanced = Math.max(advanced, 7500);
      }
    }
    PATTERN_BASIC[code] = basic;
    PATTERN_ADV[code] = advanced;
    PATTERN_F1[code] = Number(four === 1);
    PATTERN_LF[code] = Number(four >= 2);
    PATTERN_TH[code] = three;
    PATTERN_WIN[code] = Number(length >= 5);
  }
}

function features(board, idx, color, hard) {
  ensurePatterns();
  let score = 0;
  let fours = 0;
  let threes = 0;
  let liveFour = 0;
  let win = false;
  const pt = hard ? PATTERN_ADV : PATTERN_BASIC;
  for (const line of NEIGHBORS[idx]) {
    let code = 0;
    for (const j of line) {
      const digit = j < 0 ? 2 : board[j] === 0 ? 0 : board[j] === color ? 1 : 2;
      code = code * 3 + digit;
    }
    score += pt[code];
    if (hard) {
      fours += PATTERN_F1[code];
      liveFour += PATTERN_LF[code];
      threes += PATTERN_TH[code];
    }
    if (PATTERN_WIN[code]) win = true;
  }
  if (hard && (liveFour || fours >= 2 || (fours && threes) || threes >= 2)) {
    score += 95000;
  }
  return [score, win];
}

function candidates(board) {
  const marked = Array(81).fill(false);
  let occupied = 0;
  for (let i = 0; i < 81; i++) {
    if (!board[i]) continue;
    occupied++;
    for (const j of LOCAL[i]) if (!board[j]) marked[j] = true;
  }
  if (!occupied) return [30, 31, 32, 39, 40, 41, 48, 49, 50];
  const out = [];
  for (let i = 0; i < 81; i++) if (marked[i]) out.push(i);
  return out;
}

function ranked(board, color, hard) {
  const out = [];
  const awMult = hard ? 104 : 112;
  const dwMult = hard ? 96 : 14;
  for (const idx of candidates(board)) {
    const [a, aw] = features(board, idx, color, hard);
    const [d, dw] = features(board, idx, 3 - color, hard);
    out.push({ idx, a, d, aw, dw, s: a * awMult + d * dwMult + CENTER[idx] * 100 });
  }
  out.sort((a, b) => b.s - a.s || a.idx - b.idx);
  return out;
}

function jitterPick(game, entries, amplitude, value = (x) => x.s) {
  let best = null;
  let bestScore = -Infinity;
  for (const e of entries.slice().sort((a, b) => a.idx - b.idx)) {
    const score = value(e) + random(game) * amplitude;
    if (score > bestScore) {
      bestScore = score;
      best = e.idx;
    }
  }
  return best;
}

export function chooseRandomMove(game) {
  if (game.finished) return null;
  const empty = [];
  for (let i = 0; i < 81; i++) if (!game.board[i]) empty.push(i);
  if (!empty.length) return null;
  return empty[Math.floor(random(game) * empty.length)];
}

const MATE = 1000000000;

function leafValue(entries) {
  if (!entries.length) return 0;
  if (entries.some((e) => e.aw)) return MATE;
  const threats = entries.filter((e) => e.dw);
  if (threats.length >= 2) return -MATE;
  let d1 = -1;
  let d1Idx = -1;
  let d2 = 0;
  for (const e of entries) {
    if (e.d > d1) {
      d2 = Math.max(0, d1);
      d1 = e.d;
      d1Idx = e.idx;
    } else if (e.d > d2) {
      d2 = e.d;
    }
  }
  if (threats.length === 1) {
    const t = threats[0];
    const rd = t.idx === d1Idx ? d2 : d1;
    return t.a * 100 + CENTER[t.idx] * 40 - rd * 110;
  }
  let best = -MATE;
  for (const e of entries.slice(0, 4)) {
    const rd = e.idx === d1Idx ? d2 : d1;
    const v = e.a * 112 + CENTER[e.idx] * 50 - rd * 98;
    if (v > best) best = v;
  }
  return best;
}

function hardMove(game, roots) {
  const winning = roots.filter((e) => e.aw);
  if (winning.length) return jitterPick(game, winning, 1800);
  const blocks = roots.filter((e) => e.dw);
  if (blocks.length) return jitterPick(game, blocks, 1800, (e) => e.a * 100);

  if (game.movesCount <= 1) return jitterPick(game, roots, 3500);

  const board = game.board;
  const color = game.currentColor;
  let alpha = -Infinity;
  const evaluated = [];
  for (const root of roots.slice(0, 6)) {
    board[root.idx] = color;
    let value;
    try {
      const responses = ranked(board, 3 - color, true);
      if (!responses.length) value = 0;
      else if (responses.some((e) => e.aw)) value = -MATE;
      else {
        const forced = responses.filter((e) => e.dw);
        if (forced.length >= 2) value = MATE;
        else {
          const replies = forced.length ? forced : responses.slice(0, 5);
          value = Infinity;
          for (const reply of replies) {
            board[reply.idx] = 3 - color;
            let v;
            try {
              v = leafValue(ranked(board, color, true));
            } finally {
              board[reply.idx] = 0;
            }
            value = Math.min(value, v);
            if (value + Math.floor(root.s / 32) < alpha - 1800) break;
          }
        }
      }
    } finally {
      board[root.idx] = 0;
    }
    value += Math.floor(root.s / 32);
    evaluated.push({ idx: root.idx, s: value });
    alpha = Math.max(alpha, value);
  }
  const best = Math.max(...evaluated.map((e) => e.s));
  return jitterPick(
    game,
    evaluated.filter((e) => best - e.s < 1800),
    1800
  );
}

export function chooseAiMove(game, tierOverride = null) {
  const tier = tierOverride === null ? game.tier : tierOverride;
  if (!has(AI_TIERS, tier)) throw new TypeError("tier");
  if (game.finished) return null;
  const entries = ranked(game.board, game.currentColor, tier === "hard");
  if (!entries.length) return null;
  if (tier === "hard") return hardMove(game, entries);

  const winning = entries.filter((e) => e.aw);
  if (winning.length) return jitterPick(game, winning, 3500);
  const blocks = entries.filter((e) => e.dw);
  if (tier === "medium") {
    if (blocks.length) return jitterPick(game, blocks, 3500, (e) => e.a * 100);
    return jitterPick(game, entries, 1750000);
  }

  if (blocks.length && random(game) < 0.72) {
    return jitterPick(game, blocks, 3500);
  }
  return jitterPick(
    game,
    entries,
    1800000,
    (e) => Math.min(e.a, 7500) * 20 + Math.min(e.d, 800) * 5
  );
}

export function getSmartHint(game) {
  if (game.finished) return null;
  const copy = clone(game);
  const idx = chooseAiMove(copy, "hard");
  if (idx === null) return null;
  const [, aw] = features(game.board, idx, game.currentColor, true);
  const [, dw] = features(game.board, idx, 3 - game.currentColor, true);
  return {
    idx,
    row: Math.floor(idx / 9),
    col: idx % 9,
    reason: aw
      ? "此处可直接连成五子。"
      : dw
      ? "先封住对方的一步连五点。"
      : "兼顾自己的连线与对方威胁，并比较后续应手。",
  };
}

export function coinsForGomokuRun(game) {
  if (!game.finished) return 14;
  if (game.winner === game.humanColor) {
    return (
      { easy: 30, medium: 38, hard: 46 }[game.tier] +
      (game.undoRemaining === 1 ? 2 : 0)
    );
  }
  if (game.winner === 0) return 24;
  return 14 + Math.min(8, Math.floor(game.movesHistory.length / 4));
}
