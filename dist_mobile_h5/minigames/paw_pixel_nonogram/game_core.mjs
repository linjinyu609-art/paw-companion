// game_core.mjs
// PAW-MG-218 · 《萌爪画室·像素数织》核心状态机、行列候选交集一步推理器与离线续画引擎（零外部依赖）

import { PUZZLES } from "./puzzles_bank.mjs";

export const GAME_ID = "paw_pixel_nonogram";

export const CELL_STATE = Object.freeze({
  UNKNOWN: 0,
  FILLED: 1,
  CROSSED: 2,
});

export const NONOGRAM_TIERS = Object.freeze({
  "5x5": Object.freeze({ id: "5x5", size: 5, label: "5×5 入门小画" }),
  "8x8": Object.freeze({ id: "8x8", size: 8, label: "8×8 午休短局" }),
  "10x10": Object.freeze({ id: "10x10", size: 10, label: "10×10 画室精品" }),
});

function freezeTree(value) {
  if (value && typeof value === "object" && !Object.isFrozen(value)) {
    for (const child of Object.values(value)) freezeTree(child);
    Object.freeze(value);
  }
  return value;
}

export const NONOGRAM_COMPANIONS = freezeTree({
  whale: {
    id: "whale",
    name: "汐汐",
    title: "听海的小画家",
    avatarFile: "./assets/avatar_whale.png",
    welcomeLines: [
      "把空白铺开听灵感轻响",
      "小小画布盛着一湾晴天",
      "汐汐陪你慢慢看线索",
      "让思绪像小鱼轻轻游",
    ],
    lineDoneLines: [
      "这行小浪花排整齐啦",
      "这列线索轻轻打勾啦",
      "数字披上了浅灰睡衣",
      "又一串格子找到位置啦",
    ],
    hintLines: [
      "让小浪花指一处方向",
      "我们一起看看这条线",
      "这颗线索轻轻递给你",
      "这里藏着一枚小贝壳",
    ],
    mistakeComfortLines: [
      "小浪花帮你轻轻擦开",
      "线索绕个弯也没关系",
      "让这格先回到留白吧",
      "汐汐陪你换个方向看",
    ],
    galleryWinLines: [
      "颜色像潮水轻轻漫来",
      "这幅小画住进画廊啦",
      "把今天的海风收进画里",
      "你的画闪着贝壳微光",
    ],
  },
  cat: {
    id: "cat",
    name: "奶橘",
    title: "打盹的画室搭档",
    avatarFile: "./assets/avatar_cat.png",
    welcomeLines: [
      "喵空白画布晒好太阳啦",
      "奶橘把小坐垫留给你",
      "爪爪放轻慢慢看就好",
      "一起找找格子里的光",
    ],
    lineDoneLines: [
      "这一行像猫尾巴一样顺",
      "这一列也舒舒服服啦",
      "数字打个勾去晒太阳",
      "小格子们乖乖站好啦",
    ],
    hintLines: [
      "爪尖轻轻指给你看",
      "这条线索有一点暖光",
      "奶橘陪你瞧瞧这一排",
      "这里有个软乎乎的提示",
    ],
    mistakeComfortLines: [
      "喵轻轻擦擦就好啦",
      "格子打个滚重新躺好",
      "小爪印可以慢慢擦掉",
      "别担心奶橘一直陪着",
    ],
    galleryWinLines: [
      "喵小画穿上彩色衣裳啦",
      "把这份暖暖挂进画廊",
      "这幅画像午后阳光",
      "奶橘想在画旁打个盹",
    ],
  },
  fox: {
    id: "fox",
    name: "雪团",
    title: "收集微光的画友",
    avatarFile: "./assets/avatar_fox.png",
    welcomeLines: [
      "雪团铺好一片软软留白",
      "让小灵感在格间散步",
      "尾巴轻摇陪你看画布",
      "每格都藏着温柔可能",
    ],
    lineDoneLines: [
      "这一行落下轻轻的勾",
      "这一列像雪花排好队",
      "灰色数字安静歇脚啦",
      "线索牵起了一串星光",
    ],
    hintLines: [
      "借你一点雪团的小灵光",
      "沿着这条线轻轻看看",
      "这枚提示像一片小雪",
      "尾巴指向这处小线索",
    ],
    mistakeComfortLines: [
      "雪团帮你拂去小小笔痕",
      "这格先盖一层软软白雪",
      "换条小路风景也温柔",
      "慢慢理线索我陪着你",
    ],
    galleryWinLines: [
      "彩色悄悄落满小画布",
      "新画在画廊安家啦",
      "这份灵光有了小小相框",
      "雪团把喜欢藏进尾巴尖",
    ],
  },
});

const BY_ID = new Map(PUZZLES.map((puzzle) => [puzzle.id, puzzle]));
const BY_TIER = new Map(
  Object.keys(NONOGRAM_TIERS).map((tier) => [
    tier,
    Object.freeze(PUZZLES.filter((puzzle) => puzzle.tier === tier)),
  ])
);
const EMPTY_LIST = Object.freeze([]);
const CANDIDATE_CACHE = new Map();
const DAY_MS = 86400000;

export function getPuzzlesByTier(tier) {
  return BY_TIER.get(tier) || EMPTY_LIST;
}

export function getPuzzleById(puzzleId) {
  return BY_ID.get(puzzleId) || null;
}

export function getAllPuzzles() {
  return PUZZLES;
}

export function computeLineClue(bitsArray) {
  if (!Array.isArray(bitsArray)) {
    throw new TypeError("线数据必须是数组");
  }
  const clue = [];
  let run = 0;
  for (const bit of bitsArray) {
    if (bit !== 0 && bit !== 1) {
      throw new TypeError("线数据只能包含零或一");
    }
    if (bit === 1) {
      run++;
    } else if (run) {
      clue.push(run);
      run = 0;
    }
  }
  if (run) clue.push(run);
  return clue.length ? clue : [0];
}

function dateOrdinal(dateStr) {
  if (typeof dateStr !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(dateStr)) {
    throw new TypeError("日期格式应为 YYYY-MM-DD");
  }
  const [year, month, day] = dateStr.split("-").map(Number);
  const value = new Date(0);
  value.setUTCHours(0, 0, 0, 0);
  value.setUTCFullYear(year, month - 1, day);
  if (
    value.getUTCFullYear() !== year ||
    value.getUTCMonth() !== month - 1 ||
    value.getUTCDate() !== day
  ) {
    throw new RangeError("日期不存在");
  }
  return Math.floor(value.getTime() / DAY_MS);
}

export function selectDailyPuzzle(dateStr) {
  const ordinal = dateOrdinal(dateStr);
  const pool = getPuzzlesByTier("8x8");
  if (pool.length !== 110) {
    throw new Error("今日画室题库数量不正确");
  }
  // 37 与 110 互质，任意连续 110 天（含连续 14 天）严格零重复
  const index = (((ordinal * 37) % pool.length) + pool.length) % pool.length;
  return pool[index];
}

function sameArray(a, b) {
  return (
    Array.isArray(a) &&
    Array.isArray(b) &&
    a.length === b.length &&
    a.every((value, i) => value === b[i])
  );
}

function cloneGrid(grid) {
  return grid.map((row) => row.slice());
}

function isRecord(value) {
  if (value === null || typeof value !== "object" || Array.isArray(value)) {
    return false;
  }
  const proto = Object.getPrototypeOf(value);
  return proto === Object.prototype || proto === null;
}

function isGrid(grid, size) {
  if (!Array.isArray(grid) || grid.length !== size) return false;
  for (let r = 0; r < size; r++) {
    if (!Array.isArray(grid[r]) || grid[r].length !== size) return false;
    for (let c = 0; c < size; c++) {
      if (![0, 1, 2].includes(grid[r][c])) return false;
    }
  }
  return true;
}

function refresh(session) {
  const n = session.size;
  session.rowSatisfied = Array.from({ length: n }, (_, r) =>
    sameArray(
      computeLineClue(session.grid[r].map((cell) => (cell === 1 ? 1 : 0))),
      session.rowClues[r]
    )
  );
  session.colSatisfied = Array.from({ length: n }, (_, c) =>
    sameArray(
      computeLineClue(
        Array.from({ length: n }, (_, r) => (session.grid[r][c] === 1 ? 1 : 0))
      ),
      session.colClues[c]
    )
  );
  session.completed =
    session.rowSatisfied.every(Boolean) && session.colSatisfied.every(Boolean);

  if (session.completed) {
    for (const row of session.grid) {
      for (let c = 0; c < n; c++) {
        if (row[c] === CELL_STATE.UNKNOWN) row[c] = CELL_STATE.CROSSED;
      }
    }
  }
}

export function createPuzzleSession(puzzleId, options = {}) {
  const puzzle = getPuzzleById(puzzleId);
  if (!puzzle) throw new RangeError("找不到这幅画");
  if (!isRecord(options)) throw new TypeError("会话选项应为普通对象");

  const dailyDateStr = options.dailyDateStr || null;
  if (dailyDateStr !== null) dateOrdinal(dailyDateStr);

  const session = {
    gameId: GAME_ID,
    puzzleId: puzzle.id,
    tier: puzzle.tier,
    size: puzzle.size,
    title: puzzle.title,
    category: puzzle.category,
    caption: puzzle.caption,
    palette: { ...puzzle.palette },
    accentMask: puzzle.accentMask,
    rowClues: puzzle.rowClues.map((clue) => clue.slice()),
    colClues: puzzle.colClues.map((clue) => clue.slice()),
    grid: Array.from({ length: puzzle.size }, () =>
      Array(puzzle.size).fill(CELL_STATE.UNKNOWN)
    ),
    undoStack: [],
    hintsUsed: 0,
    softChecks: 0,
    completed: false,
    isDaily: Boolean(options.isDaily),
    dailyDateStr,
    elapsedSec: 0,
    rowSatisfied: Array(puzzle.size).fill(false),
    colSatisfied: Array(puzzle.size).fill(false),
  };
  refresh(session);
  return session;
}

function assertSessionShape(session) {
  if (
    !isRecord(session) ||
    session.gameId !== GAME_ID ||
    !getPuzzleById(session.puzzleId) ||
    getPuzzleById(session.puzzleId).size !== session.size ||
    !isGrid(session.grid, session.size) ||
    !Array.isArray(session.undoStack)
  ) {
    throw new TypeError("会话结构不合法");
  }
}

export function applyBatchStroke(session, changes) {
  assertSessionShape(session);
  if (!Array.isArray(changes)) throw new TypeError("笔画必须是数组");

  const updates = new Map();
  for (const change of changes) {
    if (!isRecord(change)) throw new TypeError("格子变更不合法");
    const { r, c, nextState } = change;
    if (
      !Number.isInteger(r) ||
      !Number.isInteger(c) ||
      r < 0 ||
      c < 0 ||
      r >= session.size ||
      c >= session.size ||
      ![0, 1, 2].includes(nextState)
    ) {
      throw new RangeError("格子坐标或状态不合法");
    }
    updates.set(r * session.size + c, { r, c, nextState });
  }

  const effective = [...updates.values()].filter(
    ({ r, c, nextState }) => session.grid[r][c] !== nextState
  );
  if (!effective.length) return session;

  session.undoStack.push(cloneGrid(session.grid));
  for (const { r, c, nextState } of effective) {
    session.grid[r][c] = nextState;
  }
  refresh(session);
  return session;
}

export function undoStroke(session) {
  assertSessionShape(session);
  if (!session.undoStack.length) return false;
  const previous = session.undoStack[session.undoStack.length - 1];
  if (!isGrid(previous, session.size)) {
    throw new TypeError("撤销快照不合法");
  }
  session.undoStack.pop();
  session.grid = cloneGrid(previous);
  refresh(session);
  return true;
}

function candidatesForLine(size, clue) {
  const key = `${size}:${clue.join(",")}`;
  if (CANDIDATE_CACHE.has(key)) return CANDIDATE_CACHE.get(key);
  if (clue.length === 1 && clue[0] === 0) {
    const result = Object.freeze([0]);
    CANDIDATE_CACHE.set(key, result);
    return result;
  }

  const result = [];
  const suffix = clue.map(
    (_, index) =>
      clue.slice(index).reduce((sum, width) => sum + width, 0) +
      clue.length -
      index -
      1
  );
  function place(index, start, mask) {
    if (index === clue.length) {
      result.push(mask);
      return;
    }
    for (let offset = start; offset <= size - suffix[index]; offset++) {
      place(
        index + 1,
        offset + clue[index] + 1,
        mask | (((1 << clue[index]) - 1) << offset)
      );
    }
  }
  place(0, 0, 0);
  Object.freeze(result);
  CANDIDATE_CACHE.set(key, result);
  return result;
}

export function findLogicalHint(session) {
  assertSessionShape(session);
  const puzzle = getPuzzleById(session.puzzleId);
  const n = puzzle.size;

  for (let r = 0; r < n; r++) {
    for (let c = 0; c < n; c++) {
      const current = session.grid[r][c];
      const targetState = puzzle.bitmap[r * n + c] === "1" ? 1 : 2;
      if (current !== CELL_STATE.UNKNOWN && current !== targetState) {
        return {
          kind: "fix_conflict",
          r,
          c,
          targetState,
          reason: `第${r + 1}行线索矛盾，已温柔修正`,
        };
      }
    }
  }
  if (session.completed) return null;

  for (const axis of ["row", "col"]) {
    for (let lineIndex = 0; lineIndex < n; lineIndex++) {
      const clue =
        axis === "row" ? puzzle.rowClues[lineIndex] : puzzle.colClues[lineIndex];
      let knownOn = 0;
      let knownOff = 0;
      for (let pos = 0; pos < n; pos++) {
        const cell =
          axis === "row"
            ? session.grid[lineIndex][pos]
            : session.grid[pos][lineIndex];
        if (cell === CELL_STATE.FILLED) knownOn |= 1 << pos;
        if (cell === CELL_STATE.CROSSED) knownOff |= 1 << pos;
      }

      let every = (1 << n) - 1;
      let anyBit = 0;
      let count = 0;
      for (const mask of candidatesForLine(n, clue)) {
        if ((mask & knownOn) !== knownOn || (mask & knownOff) !== 0) continue;
        every &= mask;
        anyBit |= mask;
        count++;
      }
      if (!count) continue;

      for (let pos = 0; pos < n; pos++) {
        const r = axis === "row" ? lineIndex : pos;
        const c = axis === "row" ? pos : lineIndex;
        if (session.grid[r][c] !== CELL_STATE.UNKNOWN) continue;
        const bit = 1 << pos;
        let targetState;
        if (every & bit) targetState = CELL_STATE.FILLED;
        else if (!(anyBit & bit)) targetState = CELL_STATE.CROSSED;
        else continue;

        const axisLabel = axis === "row" ? "行" : "列";
        const decision = targetState === CELL_STATE.FILLED ? "必涂" : "必空";
        return {
          kind: "deduce_line",
          axis,
          lineIndex,
          r,
          c,
          targetState,
          reason: `第${lineIndex + 1}${axisLabel}提示[${clue.join(",")}]推知该格${decision}`,
        };
      }
    }
  }
  return null;
}

export const findLogicalStep = findLogicalHint;

export function applyLogicalHint(session) {
  const hint = findLogicalHint(session);
  if (!hint) return null;
  applyBatchStroke(session, [
    {
      r: hint.r,
      c: hint.c,
      nextState: hint.targetState,
    },
  ]);
  session.hintsUsed += 1;
  return hint;
}

function isCounter(value) {
  return Number.isSafeInteger(value) && value >= 0;
}

function equalClues(actual, expected) {
  if (!Array.isArray(actual) || actual.length !== expected.length) return false;
  for (let i = 0; i < expected.length; i++) {
    if (!sameArray(actual[i], expected[i])) return false;
  }
  return true;
}

export function restoreSessionFromSave(saved) {
  try {
    const source = typeof saved === "string" ? JSON.parse(saved) : saved;
    if (!isRecord(source)) return null;
    const puzzle = getPuzzleById(source.puzzleId);
    if (
      !puzzle ||
      source.gameId !== GAME_ID ||
      source.tier !== puzzle.tier ||
      source.size !== puzzle.size ||
      source.title !== puzzle.title ||
      source.category !== puzzle.category ||
      source.caption !== puzzle.caption ||
      source.accentMask !== puzzle.accentMask
    ) {
      return null;
    }

    if (
      !isRecord(source.palette) ||
      !["bg", "main", "accent"].every(
        (key) => source.palette[key] === puzzle.palette[key]
      ) ||
      !equalClues(source.rowClues, puzzle.rowClues) ||
      !equalClues(source.colClues, puzzle.colClues) ||
      !isGrid(source.grid, puzzle.size) ||
      !Array.isArray(source.undoStack)
    ) {
      return null;
    }
    for (let i = 0; i < source.undoStack.length; i++) {
      if (!isGrid(source.undoStack[i], puzzle.size)) return null;
    }

    if (
      !isCounter(source.hintsUsed) ||
      !isCounter(source.softChecks) ||
      typeof source.elapsedSec !== "number" ||
      !Number.isFinite(source.elapsedSec) ||
      source.elapsedSec < 0 ||
      typeof source.completed !== "boolean" ||
      typeof source.isDaily !== "boolean" ||
      !(source.dailyDateStr === null || typeof source.dailyDateStr === "string")
    ) {
      return null;
    }
    if (source.dailyDateStr !== null) dateOrdinal(source.dailyDateStr);

    const restored = createPuzzleSession(puzzle.id, {
      isDaily: source.isDaily,
      dailyDateStr: source.dailyDateStr,
    });
    restored.grid = cloneGrid(source.grid);
    restored.undoStack = source.undoStack.map(cloneGrid);
    restored.hintsUsed = source.hintsUsed;
    restored.softChecks = source.softChecks;
    restored.elapsedSec = source.elapsedSec;
    refresh(restored);

    if (
      restored.completed !== source.completed ||
      !sameArray(source.rowSatisfied, restored.rowSatisfied) ||
      !sameArray(source.colSatisfied, restored.colSatisfied)
    ) {
      return null;
    }
    for (let r = 0; r < puzzle.size; r++) {
      if (!sameArray(source.grid[r], restored.grid[r])) return null;
    }
    return restored;
  } catch {
    return null;
  }
}

export function coinsForNonogramRun(session) {
  if (!session || session.completed !== true) return 14;
  const bases = { "5x5": 26, "8x8": 34, "10x10": 42 };
  const base = bases[session.tier];
  if (!base) return 14;
  const hints = isCounter(session.hintsUsed)
    ? session.hintsUsed
    : Number.POSITIVE_INFINITY;
  const hintBonus = hints === 0 ? 6 : hints <= 2 ? 3 : 0;
  const dailyBonus = session.isDaily === true ? 2 : 0;
  return Math.max(14, Math.min(50, base + hintBonus + dailyBonus));
}
