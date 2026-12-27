/**
 * paw_meadow_mines/game_core.mjs
 * 《萌爪草甸·扫雷寻花》纯 JS 零 DOM 依赖确定性 8x8 无猜逻辑棋盘生成器与约束推理引擎
 */

export const GAME_ID = "paw_meadow_mines";
export const GRID_SIZE = 8;
export const TOTAL_CELLS = 64;

export const DIFFICULTY_CONFIG = Object.freeze({
  easy: Object.freeze({
    id: "easy",
    label: "轻松草甸",
    hedgehogs: 8,
  }),
  dense: Object.freeze({
    id: "dense",
    label: "茂密花原",
    hedgehogs: 12,
  }),
  daily: Object.freeze({
    id: "daily",
    label: "今日挑战",
    hedgehogs: 12,
  }),
});

export const MEADOW_COMPANIONS = Object.freeze({
  whale: Object.freeze({
    id: "whale",
    name: "汐汐",
    avatarFile: "./assets/avatar_whale.png",
    welcomeLines: Object.freeze([
      "点任意草格开局（首击九宫格100%安全），右键或长按插小木牌~",
      "每一片草甸都支持纯逻辑无猜寻花，陪你慢慢推理~",
    ]),
    bloomLines: Object.freeze([
      "微风拂过，又一簇洋甘菊盛开啦~",
      "数字周围插满对应木牌后，再点数字就能一键快捷扫开哟~",
      "草甸花香越来越浓啦，继续稳稳推进~",
      "好清晰的逻辑推理，汐汐为你鼓掌~",
    ]),
    flagLines: Object.freeze([
      "🪧 立好温柔小木牌，让打盹小刺猬安心睡午觉~",
      "已轻轻收起这块小木牌~",
    ]),
    shieldLines: Object.freeze([
      "🛡️ 露珠护盾温柔接住啦！已自动帮小刺猬立好木牌，不扣分继续寻花~",
    ]),
    wakeLines: Object.freeze([
      "🦔 小刺猬伸了个懒腰醒来啦，不碍事，喝口花茶随时再来~",
    ]),
    winLines: Object.freeze([
      "🌸 满园野花全部绽放，打盹的小刺猬一只也没被吵醒，太棒啦！",
    ]),
  }),
  cat: Object.freeze({
    id: "cat",
    name: "奶橘",
    avatarFile: "./assets/avatar_cat.png",
    welcomeLines: Object.freeze([
      "喵~ 随便点一格开局吧，首击九宫格必出一片安全花丛！",
      "全程零猜雷纯逻辑，卡住时点【💡逻辑提示】本喵帮你看~",
    ]),
    bloomLines: Object.freeze([
      "喵呜！好漂亮的一片野花绽放啦~",
      "点已翻开的数字格可以一键快捷扫开周围安全草丛喵~",
      "鼻子动一动，离满园开花越来越近咯~",
      "这步推理稳准狠，不愧是寻花高手喵！",
    ]),
    flagLines: Object.freeze([
      "🪧 插上猫爪小木牌，嘘——小刺猬在里面睡午觉喵~",
      "小木牌收回来咯，重新观察一下周围数字吧~",
    ]),
    shieldLines: Object.freeze([
      "🛡️ 喵！露珠护盾帮你挡住小刺猬的软刺啦，木牌已自动插好！",
    ]),
    wakeLines: Object.freeze([
      "🦔 哎呀把第二只小刺猬挠醒打哈欠啦~ 零惩罚领安慰茶点喵！",
    ]),
    winLines: Object.freeze([
      "🌸 喵哇大满贯！整片花原盛开，小刺猬们睡得香喷喷！",
    ]),
  }),
  fox: Object.freeze({
    id: "fox",
    name: "雪团",
    avatarFile: "./assets/avatar_fox.png",
    welcomeLines: Object.freeze([
      "草甸晨露清澈，首击任意格开启九宫格安全花海吧~",
      "右键或长按立木牌，点数字可快捷扫开，全程无需猜运气~",
    ]),
    bloomLines: Object.freeze([
      "花瓣随风舒展，推理节奏真优雅~",
      "相邻两个数字的差值，往往藏着确定无疑的线索哟~",
      "一步步抽丝剥茧，花海已经连成片啦~",
      "雪团最喜欢看你胸有成竹翻开新花丛的样子~",
    ]),
    flagLines: Object.freeze([
      "🪧 木牌轻落，替熟睡的小刺猬守好安静角落~",
      "已撤回这枚木牌，咱们再核对一遍数字~",
    ]),
    shieldLines: Object.freeze([
      "🛡️ 晨露护盾生效！已替你温柔标出这只小刺猬，安心继续吧~",
    ]),
    wakeLines: Object.freeze([
      "🦔 小刺猬揉揉眼睛醒啦，休息片刻再来挑战吧~",
    ]),
    winLines: Object.freeze([
      "🌸 纯逻辑推理圆满通关！整座草甸都在为你绽放~",
    ]),
  }),
});

const ALL = (1n << 64n) - 1n;
const BITS = Array.from({ length: 64 }, (_, i) => 1n << BigInt(i));

const NEIGHBORS = Array.from({ length: 64 }, (_, i) => {
  const a = [];
  const r = i >> 3;
  const c = i & 7;
  for (let rr = Math.max(0, r - 1); rr <= Math.min(7, r + 1); rr++) {
    for (let cc = Math.max(0, c - 1); cc <= Math.min(7, c + 1); cc++) {
      const j = rr * 8 + cc;
      if (j !== i) a.push(j);
    }
  }
  return Object.freeze(a);
});

const NEIGHBOR_MASKS = NEIGHBORS.map((ns) => ns.reduce((m, i) => m | BITS[i], 0n));

function checkIdx(i) {
  if (!Number.isInteger(i) || i < 0 || i >= 64) {
    throw new RangeError("idx must be an integer in [0, 63]");
  }
}

function checkCount(n) {
  if (n !== 8 && n !== 12) {
    throw new RangeError("hedgehogCount must be 8 or 12");
  }
}

function popcount(m) {
  let n = 0;
  while (m !== 0n) {
    m &= m - 1n;
    n++;
  }
  return n;
}

function indices(m) {
  const a = [];
  for (let i = 0; i < 64; i++) {
    if ((m & BITS[i]) !== 0n) a.push(i);
  }
  return a;
}

function boolMask(a) {
  let m = 0n;
  for (let i = 0; i < 64; i++) {
    if (a[i]) m |= BITS[i];
  }
  return m;
}

export function mulberry32(seed) {
  let a = Number(seed) >>> 0;
  return function next() {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function mixSeed(seed, count, first) {
  let x =
    (Number(seed) >>> 0) ^
    Math.imul(count, 0x9e3779b9) ^
    Math.imul(first + 1, 0x85ebca6b);
  x ^= x >>> 16;
  x = Math.imul(x, 0x7feb352d);
  x ^= x >>> 15;
  x = Math.imul(x, 0x846ca68b);
  x ^= x >>> 16;
  return x >>> 0;
}

export function formatLocalDateKey(dateObj = new Date()) {
  if (!(dateObj instanceof Date) || !Number.isFinite(dateObj.getTime())) {
    throw new TypeError("A valid Date is required");
  }
  const y = dateObj.getFullYear();
  if (y < 0 || y > 9999) throw new RangeError("Unsupported year");
  return (
    String(y).padStart(4, "0") +
    "-" +
    String(dateObj.getMonth() + 1).padStart(2, "0") +
    "-" +
    String(dateObj.getDate()).padStart(2, "0")
  );
}

function validateDateKey(s) {
  if (typeof s !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(s)) {
    throw new TypeError("Expected YYYY-MM-DD");
  }
  const y = Number(s.slice(0, 4));
  const m = Number(s.slice(5, 7));
  const d = Number(s.slice(8, 10));
  const leap = y % 4 === 0 && (y % 100 !== 0 || y % 400 === 0);
  const days = [31, leap ? 29 : 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];
  if (m < 1 || m > 12 || d < 1 || d > days[m - 1]) {
    throw new RangeError("Invalid calendar date");
  }
}

export function dailySeedFromDateKey(dateKey) {
  validateDateKey(dateKey);
  let h = 0x811c9dc5;
  for (let i = 0; i < dateKey.length; i++) {
    h = Math.imul(h ^ dateKey.charCodeAt(i), 0x01000193) >>> 0;
  }
  return h >>> 0;
}

function numbersFor(hedgehogs) {
  return hedgehogs.map((v, i) =>
    v ? -1 : NEIGHBORS[i].reduce((n, j) => n + Number(hedgehogs[j]), 0)
  );
}

function infer(opened, known, numbers, count) {
  const unknown = ALL & ~(opened | known);
  const remaining = count - popcount(known);
  const size = popcount(unknown);

  if (remaining < 0 || remaining > size) {
    throw new Error("Inconsistent public observations");
  }
  if (unknown === 0n) return { safe: 0n, mines: 0n, rule: "L3" };
  if (remaining === 0) return { safe: unknown, mines: 0n, rule: "L3" };
  if (remaining === size) return { safe: 0n, mines: unknown, rule: "L3" };

  let safe = 0n;
  let mines = 0n;
  const constraints = [];
  const seen = new Map();

  for (let i = 0; i < 64; i++) {
    if ((opened & BITS[i]) === 0n) continue;
    const k = numbers[i];
    if (k < 0) throw new Error("A revealed hedgehog is not a clue");
    const u = NEIGHBOR_MASKS[i] & unknown;
    const r = k - popcount(NEIGHBOR_MASKS[i] & known);
    const n = popcount(u);

    if (r < 0 || r > n) throw new Error("Inconsistent clue");
    if (u === 0n) continue;
    if (r === 0) safe |= u;
    else if (r === n) mines |= u;

    const key = u.toString();
    if (seen.has(key)) {
      if (seen.get(key) !== r) throw new Error("Conflicting constraints");
    } else {
      seen.set(key, r);
      constraints.push([u, r]);
    }
  }

  if ((safe | mines) !== 0n) return { safe, mines, rule: "L1" };

  for (let a = 0; a < constraints.length; a++) {
    const [u1, r1] = constraints[a];
    for (let b = a + 1; b < constraints.length; b++) {
      const [u2, r2] = constraints[b];
      const only1 = u1 & ~u2;
      const only2 = u2 & ~u1;
      if ((only1 | only2) === 0n) continue;

      const d = r2 - r1;
      if (d === popcount(only2)) {
        safe |= only1;
        mines |= only2;
      }
      if (-d === popcount(only1)) {
        safe |= only2;
        mines |= only1;
      }
    }
  }
  if ((safe & mines) !== 0n) throw new Error("Conflicting deductions");
  return { safe, mines, rule: "L2" };
}

function openForSolver(opened, cells, hedgehogs, numbers) {
  const queue = indices(cells & ~opened);
  let head = 0;
  while (head < queue.length) {
    const i = queue[head++];
    if ((opened & BITS[i]) !== 0n) continue;
    if (hedgehogs[i]) return null;
    opened |= BITS[i];
    if (numbers[i] === 0) {
      for (const j of NEIGHBORS[i]) {
        if ((opened & BITS[j]) === 0n) queue.push(j);
      }
    }
  }
  return opened;
}

export function canSolveWithoutGuess(hedgehogs, numbers, hedgehogCount, firstClickIdx) {
  checkIdx(firstClickIdx);
  checkCount(hedgehogCount);
  if (
    !Array.isArray(hedgehogs) ||
    hedgehogs.length !== 64 ||
    !Array.isArray(numbers) ||
    numbers.length !== 64
  ) {
    throw new TypeError("Expected two 64-cell arrays");
  }

  let opened = openForSolver(0n, BITS[firstClickIdx], hedgehogs, numbers);
  if (opened === null) return false;
  let known = 0n;

  for (let step = 0; step < 128; step++) {
    if (popcount(opened) === 64 - hedgehogCount) return true;
    const d = infer(opened, known, numbers, hedgehogCount);
    if ((d.safe | d.mines) === 0n) return false;
    known |= d.mines;
    const next = openForSolver(opened, d.safe, hedgehogs, numbers);
    if (next === null) return false;
    opened = next;
  }
  return false;
}

function fallbackLayout(count, first) {
  const hedgehogs = Array(64).fill(false);
  const top = (first >> 3) >= 3;
  const outer = top ? 0 : 7;
  const inner = top ? 1 : 6;
  for (let c = 0; c < 8; c++) hedgehogs[outer * 8 + c] = true;
  if (count === 12) {
    for (let c = 0; c < 4; c++) hedgehogs[inner * 8 + c] = true;
  }
  const numbers = numbersFor(hedgehogs);
  if (!canSolveWithoutGuess(hedgehogs, numbers, count, first)) {
    throw new Error("Fallback invariant failed");
  }
  return { hedgehogs, numbers };
}

export function generateNoGuessLayout(seed, hedgehogCount, firstClickIdx) {
  checkCount(hedgehogCount);
  checkIdx(firstClickIdx);

  const excluded = NEIGHBOR_MASKS[firstClickIdx] | BITS[firstClickIdx];
  const candidates = indices(ALL & ~excluded);
  const rng = mulberry32(mixSeed(seed, hedgehogCount, firstClickIdx));

  for (let attempt = 0; attempt < 512; attempt++) {
    const shuffled = candidates.slice();
    for (let i = shuffled.length - 1; i > 0; i--) {
      const j = Math.floor(rng() * (i + 1));
      [shuffled[i], shuffled[j]] = [shuffled[j], shuffled[i]];
    }
    const hedgehogs = Array(64).fill(false);
    for (let i = 0; i < hedgehogCount; i++) hedgehogs[shuffled[i]] = true;
    const numbers = numbersFor(hedgehogs);
    if (canSolveWithoutGuess(hedgehogs, numbers, hedgehogCount, firstClickIdx)) {
      return { hedgehogs, numbers };
    }
  }
  return fallbackLayout(hedgehogCount, firstClickIdx);
}

export function createGame(seed, mode = "easy") {
  if (!Object.prototype.hasOwnProperty.call(DIFFICULTY_CONFIG, mode)) {
    throw new RangeError("Unknown mode");
  }
  return {
    gameId: GAME_ID,
    seed: Number(seed) >>> 0,
    mode,
    hedgehogCount: DIFFICULTY_CONFIG[mode].hedgehogs,
    generated: false,
    firstClickIdx: null,
    hedgehogs: Array(64).fill(false),
    numbers: Array(64).fill(0),
    revealed: Array(64).fill(false),
    flagged: Array(64).fill(false),
    revealedSafeCount: 0,
    shieldRemaining: 1,
    shieldSaves: 0,
    finished: false,
    won: false,
    endReason: null,
    wokeCell: null,
  };
}

function finishIfWon(game) {
  if (game.revealedSafeCount !== 64 - game.hedgehogCount) return;
  for (let i = 0; i < 64; i++) {
    if (game.hedgehogs[i]) game.flagged[i] = true;
  }
  game.finished = true;
  game.won = true;
  game.endReason = "all_flowers_bloomed";
}

function bloom(game, start) {
  const queue = [start];
  const changed = [];
  let head = 0;
  while (head < queue.length) {
    const i = queue[head++];
    if (game.revealed[i] || game.hedgehogs[i]) continue;

    game.flagged[i] = false;
    game.revealed[i] = true;
    game.revealedSafeCount++;
    changed.push(i);

    if (game.numbers[i] === 0) {
      for (const j of NEIGHBORS[i]) {
        if (!game.revealed[j] && !game.hedgehogs[j]) queue.push(j);
      }
    }
  }
  finishIfWon(game);
  return changed;
}

export function revealCell(game, idx) {
  checkIdx(idx);
  if (game.finished) return { changed: false, reason: "finished" };
  if (game.flagged[idx]) return { changed: false, reason: "flagged" };
  if (game.revealed[idx]) return { changed: false, reason: "revealed" };

  if (!game.generated) {
    const layout = generateNoGuessLayout(game.seed, game.hedgehogCount, idx);
    game.hedgehogs = layout.hedgehogs;
    game.numbers = layout.numbers;
    game.generated = true;
    game.firstClickIdx = idx;
  }

  if (game.hedgehogs[idx]) {
    if (game.shieldRemaining > 0) {
      game.shieldRemaining--;
      game.shieldSaves++;
      game.flagged[idx] = true;
      return {
        changed: true,
        hitHedgehog: true,
        shieldSaved: true,
        shieldedCell: idx,
        finished: false,
      };
    }
    game.revealed[idx] = true;
    game.finished = true;
    game.won = false;
    game.endReason = "hedgehog_woke";
    game.wokeCell = idx;
    return {
      changed: true,
      hitHedgehog: true,
      shieldSaved: false,
      wokeCell: idx,
      finished: true,
      won: false,
    };
  }

  const revealed = bloom(game, idx);
  return {
    changed: revealed.length > 0,
    revealed,
    finished: game.finished,
    won: game.won,
  };
}

export function toggleFlag(game, idx) {
  checkIdx(idx);
  if (game.finished) return { changed: false, reason: "finished" };
  if (game.revealed[idx]) return { changed: false, reason: "revealed" };
  game.flagged[idx] = !game.flagged[idx];
  return { changed: true, flagged: game.flagged[idx], idx };
}

export function chordCell(game, idx) {
  checkIdx(idx);
  if (game.finished) return { changed: false, reason: "finished" };
  if (!game.generated || !game.revealed[idx] || game.numbers[idx] <= 0) {
    return { changed: false, reason: "not_number" };
  }

  const ns = NEIGHBORS[idx];
  const flagCount = ns.reduce((n, j) => n + Number(game.flagged[j]), 0);
  const hidden = ns.filter((j) => !game.revealed[j] && !game.flagged[j]);
  if (flagCount !== game.numbers[idx] || hidden.length === 0) {
    return { changed: false, reason: "flag_count_mismatch" };
  }

  const results = [];
  let changed = false;
  for (const j of hidden) {
    if (game.finished) break;
    const r = revealCell(game, j);
    results.push(r);
    changed ||= r.changed;
  }
  return {
    changed,
    results,
    finished: game.finished,
    won: game.won,
  };
}

export function getLogicalHint(game) {
  if (game.finished) return null;
  if (!game.generated) {
    return {
      action: "REVEAL",
      idx: 27,
      reason: "首击草甸中心任意一格，九宫格 100% 安全绽放野花~",
    };
  }

  const opened = boolMask(game.revealed);
  let known = 0n;
  let safe = 0n;
  let rule = "L1";

  for (let round = 0; round < 65; round++) {
    const d = infer(opened, known, game.numbers, game.hedgehogCount);
    safe |= d.safe;
    rule = d.rule;
    const fresh = d.mines & ~known;
    known |= d.mines;
    if (fresh === 0n) break;
  }

  for (const i of indices(safe)) {
    if (game.flagged[i]) {
      return {
        action: "UNFLAG",
        idx: i,
        reason: "公开数字已证明这里安全，先收起小木牌吧。",
      };
    }
  }

  for (let i = 0; i < 64; i++) {
    if (game.flagged[i] && (known & BITS[i]) === 0n) {
      return {
        action: "UNFLAG",
        idx: i,
        reason: "这块木牌尚无公开数字依据，先收起，避免影响判断。",
      };
    }
  }

  for (const i of indices(known)) {
    if (!game.flagged[i]) {
      return {
        action: "FLAG",
        idx: i,
        reason: `${rule}：这些公开约束已确定这里有沉睡小刺猬，先插上小木牌吧~`,
      };
    }
  }
  for (const i of indices(safe)) {
    if (!game.revealed[i]) {
      return {
        action: "REVEAL",
        idx: i,
        reason: `${rule}：根据公开数字与木牌约束，这里一定是安全野花~`,
      };
    }
  }
  return null;
}

export function coinsForMeadowRun(game) {
  if (game.won) {
    const dense = game.hedgehogCount === 12;
    return (dense ? 40 : 30) + (game.shieldSaves === 0 ? (dense ? 8 : 6) : 0);
  }
  return 14 + Math.min(12, Math.floor(game.revealedSafeCount / 4));
}

export function restoreGameFromSave(saved) {
  if (!saved || typeof saved !== "object" || Array.isArray(saved)) {
    return null;
  }
  try {
    const s = JSON.parse(JSON.stringify(saved));
    if (
      s.gameId !== GAME_ID ||
      !Number.isInteger(s.seed) ||
      s.seed < 0 ||
      s.seed > 0xffffffff
    ) {
      return null;
    }
    const g = createGame(s.seed, s.mode);
    if (s.hedgehogCount !== g.hedgehogCount) {
      return null;
    }

    for (const key of ["generated", "finished", "won"]) {
      if (typeof s[key] !== "boolean") return null;
    }
    for (const key of ["hedgehogs", "revealed", "flagged"]) {
      if (
        !Array.isArray(s[key]) ||
        s[key].length !== 64 ||
        s[key].some((x) => typeof x !== "boolean")
      ) {
        return null;
      }
    }
    if (
      !Array.isArray(s.numbers) ||
      s.numbers.length !== 64 ||
      s.numbers.some((x) => !Number.isInteger(x) || x < -1 || x > 8)
    ) {
      return null;
    }
    if (
      ![0, 1].includes(s.shieldRemaining) ||
      ![0, 1].includes(s.shieldSaves) ||
      s.shieldRemaining + s.shieldSaves !== 1
    ) {
      return null;
    }

    if (!s.generated) {
      if (
        s.firstClickIdx !== null ||
        s.finished ||
        s.won ||
        s.revealedSafeCount !== 0 ||
        s.shieldRemaining !== 1 ||
        s.shieldSaves !== 0 ||
        s.endReason !== null ||
        s.wokeCell !== null ||
        s.hedgehogs.some(Boolean) ||
        s.revealed.some(Boolean) ||
        s.numbers.some((x) => x !== 0)
      ) {
        return null;
      }
    } else {
      checkIdx(s.firstClickIdx);
      const layout = generateNoGuessLayout(s.seed, s.hedgehogCount, s.firstClickIdx);
      if (
        JSON.stringify(layout.hedgehogs) !== JSON.stringify(s.hedgehogs) ||
        JSON.stringify(layout.numbers) !== JSON.stringify(s.numbers)
      ) {
        return null;
      }
      if (!s.revealed[s.firstClickIdx]) return null;
    }

    let safeCount = 0;
    const woke = [];
    for (let i = 0; i < 64; i++) {
      if (s.revealed[i] && s.flagged[i]) return null;
      if (s.revealed[i]) {
        if (s.hedgehogs[i]) woke.push(i);
        else safeCount++;
      }
    }
    if (safeCount !== s.revealedSafeCount) return null;

    if (s.won) {
      if (
        !s.generated ||
        !s.finished ||
        woke.length !== 0 ||
        safeCount !== 64 - s.hedgehogCount ||
        s.endReason !== "all_flowers_bloomed" ||
        s.wokeCell !== null ||
        s.hedgehogs.some((v, i) => v && !s.flagged[i])
      ) {
        return null;
      }
    } else if (s.finished) {
      if (
        !s.generated ||
        s.shieldRemaining !== 0 ||
        woke.length !== 1 ||
        s.wokeCell !== woke[0] ||
        s.endReason !== "hedgehog_woke" ||
        safeCount === 64 - s.hedgehogCount
      ) {
        return null;
      }
    } else if (
      woke.length !== 0 ||
      s.endReason !== null ||
      s.wokeCell !== null ||
      safeCount === 64 - s.hedgehogCount
    ) {
      return null;
    }

    for (const key of Object.keys(g)) g[key] = s[key];
    return g;
  } catch (_err) {
    return null;
  }
}
