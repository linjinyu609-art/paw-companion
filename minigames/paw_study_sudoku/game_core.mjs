// game_core.mjs
// 《萌爪书房·六九数独 paw_study_sudoku》6x6/9x9 双规格核心状态机与裸单/隐单无猜逻辑推理引擎
import { SUDOKU_PUZZLES } from "./puzzles_data.mjs";
export { SUDOKU_PUZZLES } from "./puzzles_data.mjs";

export const GAME_ID = "paw_study_sudoku";

export const SUDOKU_MODES = Object.freeze({
  "6x6_easy": Object.freeze({
    id: "6x6_easy",
    size: 6,
    label: "6×6入门",
    sub: "1-2分钟午休局",
  }),
  "6x6_standard": Object.freeze({
    id: "6x6_standard",
    size: 6,
    label: "6×6进阶",
    sub: "2×3宫巧思短局",
  }),
  "9x9_quick": Object.freeze({
    id: "9x9_quick",
    size: 9,
    label: "9×9速解",
    sub: "经典3×3宫畅快局",
  }),
  "9x9_classic": Object.freeze({
    id: "9x9_classic",
    size: 9,
    label: "9×9经典",
    sub: "书房深度推理",
  }),
  daily: Object.freeze({
    id: "daily",
    size: 9,
    label: "今日书房",
    sub: "每日确定性新盘",
  }),
});

export const SUDOKU_COMPANIONS = Object.freeze({
  whale: Object.freeze({
    id: "whale",
    name: "汐汐",
    title: "书海里的温柔领航员",
    avatarFile: "./assets/avatar_whale.png",
    welcomeLines: [
      "把呼吸放慢，我们一起翻开今天的暖灯数字手账吧~",
      "书海很宽，一次确定一个唯一数字就已经很棒啦~",
      "午后的暖光刚刚好，汐汐陪你慢慢推演不赶时间。",
    ],
    fillLines: [
      "啵~ 这颗数字落稳啦，像一滴轻轻归位的海水！",
      "推理清晰的一步，线索正慢慢串联起来哟~",
      "又解开一格，离整页圆满更近一步啦！",
    ],
    conflictLines: [
      "这一格和同行、同列或同宫的数字撞衫啦，不扣分轻轻改一下就好~",
      "这里的线索还没对上，换个候选数字试试，完全零惩罚哦~",
      "小浪花绕了个弯，点『撤一步』或擦掉重写都很轻松~",
    ],
    hintLines: [
      "我们先找找同行、同列、同宫排除后只剩唯一候选的小格子~",
      "这一片宫格里，有个数字只剩唯一一个空位可以落脚哟！",
    ],
    undoLines: [
      "已经平稳退回上一步啦，慢慢看清线索再落笔~",
      "让小浪花退回一格，换个角度推演也很好。",
    ],
    winLines: [
      "哇！整页书房数独都被你点亮啦，盖上猫爪火漆章！",
      "谢谢你和汐汐一起完成这段安静治愈的数字航行~",
      "滴水不漏的纯逻辑通关，快来收下热茶与小鱼干谢礼！",
    ],
  }),
  cat: Object.freeze({
    id: "cat",
    name: "奶橘",
    title: "窗边晒太阳的陪读猫",
    avatarFile: "./assets/avatar_cat.png",
    welcomeLines: [
      "喵呜~ 给你留了书房台灯下最暖和的位置，一格格慢慢填吧！",
      "6×6短局两分钟解乏，9×9经典耐品耐推，随时切换哦~",
      "不确定时打开『✏️笔记』记候选小字，正式填数会自动帮同行同列消笔记！",
    ],
    fillLines: [
      "啪嗒~ 钢笔轻落，这一格坐得稳稳当当！",
      "好细心的排除法，奶橘给你轻轻碰个爪~",
      "又锁定一条关键数字，呼噜呼噜真顺畅！",
    ],
    conflictLines: [
      "喵~ 这一格和同行、同列或同宫的数字撞衫啦，不扣分轻轻改一下就好~",
      "这只数字好像走错座位啦，点撤回或换个数字就行哟~",
      "没关系喵，书房橡皮和奶橘都在这里温柔陪你！",
    ],
    hintLines: [
      "喵呜参谋来啦！看看高亮格是不是只剩唯一一个候选数？",
      "数一数这个数字在这一宫还能坐哪里，答案就浮出来咯~",
    ],
    undoLines: [
      "喵~ 小爪印已经轻轻收回来啦，不限次数随便撤！",
      "退回上一步好啦，书房手账依然干干净净~",
    ],
    winLines: [
      "喵呜满分！每个数字都找到了专属小窝，送你一串呼噜声！",
      "行云流水般的纯逻辑破局，书房火漆印章归你啦~",
      "今天的推理专注度太赞了，快收下萌爪币和纪念贴纸吧！",
    ],
  }),
  fox: Object.freeze({
    id: "fox",
    name: "雪团",
    title: "藏在书页间的线索伙伴",
    avatarFile: "./assets/avatar_fox.png",
    welcomeLines: [
      "书签与羽毛笔已备好，全库 640 道题皆可纯逻辑无猜解开~",
      "善用同数字高亮与宫内唯一位观察，往往能一眼锁定突破口。",
      "雪团会安静守在暖灯旁，陪你把数字脉络一点点理清。",
    ],
    fillLines: [
      "落笔有据，线索像雪花一样落到了唯一恰当的位置。",
      "这一格水落石出，相邻宫格的限制也随之明朗啦~",
      "观察入微，雪团看见你一步步解开连锁约束咯。",
    ],
    conflictLines: [
      "这一格与同行、同列或同宫已有数字重复啦，不扣分轻轻调整即可~",
      "此处约束暂时相冲，退回一步审视候选小字便能豁然开朗。",
      "数字稍稍迷路啦，我们温柔地帮它换回正确席位吧~",
    ],
    hintLines: [
      "先从已知数字最密集的行、列或宫看起，寻找裸单或隐单唯一位~",
      "注意蓝色高亮单元，其中某个数字只剩唯一一格可填。",
    ],
    undoLines: [
      "书签已轻轻退回上一页，从容再审视一遍吧~",
      "回溯完成，所有候选笔记也已精确复原。",
    ],
    winLines: [
      "妙笔成章！最后一枚数字严丝合缝归位，纯逻辑满贯达成！",
      "谢谢你陪雪团读完这页雅致数独，火漆猫爪章已为你封存~",
      "静心推理的时光格外治愈，愿这份清晰与从容伴你一整天。",
    ],
  }),
});

const POPCOUNT = Object.freeze(
  Array.from({ length: 1024 }, (_, i) => {
    let value = i;
    let count = 0;
    while (value) {
      value &= value - 1;
      count++;
    }
    return count;
  })
);

const REWARD = Object.freeze({
  "6x6_easy": 26,
  "6x6_standard": 32,
  "9x9_quick": 40,
  "9x9_classic": 46,
});

const BY_ID = new Map(SUDOKU_PUZZLES.map((p) => [p.id, p]));
const LAYOUTS = new Map();
const isInt = Number.isSafeInteger;
const clone = (value) => JSON.parse(JSON.stringify(value));
const equal = (a, b) => {
  if (a === b) return true;
  if (Array.isArray(a) && Array.isArray(b)) {
    return a.length === b.length && a.every((v, i) => equal(v, b[i]));
  }
  return false;
};

export function boxDimsForSize(size) {
  return size === 6 ? { boxRows: 2, boxCols: 3 } : { boxRows: 3, boxCols: 3 };
}

export function boxIndexAt(size, row, col) {
  const { boxRows, boxCols } = boxDimsForSize(size);
  return Math.floor(row / boxRows) * (size / boxCols) + Math.floor(col / boxCols);
}

function layout(size) {
  if (LAYOUTS.has(size)) return LAYOUTS.get(size);
  const { boxRows, boxCols } = boxDimsForSize(size);
  const rows = Array.from({ length: size }, (_, r) =>
    Array.from({ length: size }, (_, c) => r * size + c)
  );
  const cols = Array.from({ length: size }, (_, c) =>
    Array.from({ length: size }, (_, r) => r * size + c)
  );
  const boxes = [];
  for (let r0 = 0; r0 < size; r0 += boxRows) {
    for (let c0 = 0; c0 < size; c0 += boxCols) {
      const unit = [];
      for (let r = r0; r < r0 + boxRows; r++) {
        for (let c = c0; c < c0 + boxCols; c++) {
          unit.push(r * size + c);
        }
      }
      boxes.push(unit);
    }
  }
  const boxOf = Array.from({ length: size * size }, (_, i) =>
    boxIndexAt(size, Math.floor(i / size), i % size)
  );
  const peers = Array.from({ length: size * size }, (_, i) =>
    [
      ...new Set([
        ...rows[Math.floor(i / size)],
        ...cols[i % size],
        ...boxes[boxOf[i]],
      ]),
    ]
      .filter((j) => j !== i)
      .sort((a, b) => a - b)
  );
  const value = { rows, cols, boxes, boxOf, peers };
  LAYOUTS.set(size, value);
  return value;
}

export function getPuzzlesByTier(tier) {
  return SUDOKU_PUZZLES.filter((p) => p.tier === tier);
}

let _dailyPool = null;
function getDailyPool() {
  if (_dailyPool) return _dailyPool;
  const standard = getPuzzlesByTier("6x6_standard").slice(0, 90);
  const quick = getPuzzlesByTier("9x9_quick").slice(0, 90);
  if (standard.length !== 90 || quick.length !== 90) {
    throw new Error("Daily pool requires both complete tiers");
  }
  _dailyPool = Object.freeze(standard.flatMap((p, i) => [p, quick[i]]));
  return _dailyPool;
}

export function getDailyPuzzleInfo(dateStr) {
  if (
    typeof dateStr !== "string" ||
    !/^[0-9]{4}-[0-9]{2}-[0-9]{2}$/.test(dateStr) ||
    Number(dateStr.slice(0, 4)) < 1
  ) {
    throw new RangeError("Invalid date");
  }
  const date = new Date(dateStr + "T00:00:00Z");
  if (
    !Number.isFinite(date.getTime()) ||
    date.toISOString().slice(0, 10) !== dateStr
  ) {
    throw new RangeError("Invalid date");
  }
  const pool = getDailyPool();
  const day = Math.floor(date.getTime() / 86400000);
  const index = ((day % pool.length) + pool.length) % pool.length;
  return {
    dateKey: dateStr,
    puzzle: pool[index],
    dailyNumber: day + 1,
  };
}

function conflictsFor(grid, size) {
  const result = Array(size * size).fill(false);
  const { rows, cols, boxes } = layout(size);
  for (const unit of [...rows, ...cols, ...boxes]) {
    const first = new Map();
    for (const i of unit) {
      const digit = grid[i];
      if (!digit) continue;
      if (first.has(digit)) {
        result[i] = true;
        result[first.get(digit)] = true;
      } else {
        first.set(digit, i);
      }
    }
  }
  return result;
}

function allCandidateMasks(grid, size) {
  const full = (1 << (size + 1)) - 2;
  const rows = Array(size).fill(0);
  const cols = Array(size).fill(0);
  const boxes = Array(size).fill(0);
  const { boxOf } = layout(size);
  grid.forEach((digit, i) => {
    if (digit) {
      const bit = 1 << digit;
      rows[Math.floor(i / size)] |= bit;
      cols[i % size] |= bit;
      boxes[boxOf[i]] |= bit;
    }
  });
  return grid.map((digit, i) =>
    digit
      ? 0
      : full &
        ~(rows[Math.floor(i / size)] | cols[i % size] | boxes[boxOf[i]])
  );
}

export function getCandidatesMask(grid, size, idx) {
  if (
    (size !== 6 && size !== 9) ||
    !Array.isArray(grid) ||
    grid.length !== size * size ||
    !isInt(idx) ||
    idx < 0 ||
    idx >= grid.length ||
    grid[idx] !== 0
  ) {
    return 0;
  }
  let mask = (1 << (size + 1)) - 2;
  for (const j of layout(size).peers[idx]) {
    if (grid[j]) mask &= ~(1 << grid[j]);
  }
  return mask;
}

export function createGameFromPuzzle(puz, options = {}) {
  const known = puz && BY_ID.get(puz.id);
  if (
    !known ||
    ["id", "index", "size", "tier", "givens", "puzzle", "solution"].some(
      (key) => puz[key] !== known[key]
    )
  ) {
    throw new TypeError("Unknown or modified puzzle");
  }
  const grid = Array.from(puz.puzzle, Number);
  return {
    gameId: GAME_ID,
    puzzleId: puz.id,
    puzzleIndex: puz.index,
    size: puz.size,
    tier: puz.tier,
    mode: options.mode || puz.tier,
    dateKey: options.dateKey || null,
    fixed: grid.map(Boolean),
    grid,
    solution: Array.from(puz.solution, Number),
    notes: Array(grid.length).fill(0),
    conflicts: conflictsFor(grid, puz.size),
    history: [],
    movesCount: 0,
    mistakeCount: 0,
    usedHintCount: 0,
    noteMode: false,
    selectedIdx: grid.indexOf(0),
    finished: false,
    elapsedSec: 0,
  };
}

function snapshot(game) {
  return {
    grid: game.grid.slice(),
    notes: game.notes.slice(),
    movesCount: game.movesCount,
    mistakeCount: game.mistakeCount,
    usedHintCount: game.usedHintCount,
    finished: game.finished,
  };
}

function applyValue(game, idx, digit, explicitNote = false) {
  if (!isInt(idx) || idx < 0 || idx >= game.grid.length) {
    return { ok: false, reason: "invalid_cell" };
  }
  if (!isInt(digit) || digit < 0 || digit > game.size) {
    return { ok: false, reason: "invalid_digit" };
  }
  if (game.finished) return { ok: false, reason: "finished" };
  if (game.fixed[idx]) return { ok: false, reason: "fixed" };

  const noteToggled = Boolean((explicitNote || game.noteMode) && digit > 0);
  if (!noteToggled && game.grid[idx] === digit && game.notes[idx] === 0) {
    return { ok: false, reason: "no_change" };
  }
  game.history.push(snapshot(game));
  if (noteToggled) {
    game.grid[idx] = 0;
    game.notes[idx] ^= 1 << digit;
  } else {
    game.grid[idx] = digit;
    game.notes[idx] = 0;
    if (digit > 0) {
      for (const j of layout(game.size).peers[idx]) {
        game.notes[j] &= ~(1 << digit);
      }
    }
  }
  game.movesCount++;
  game.conflicts = conflictsFor(game.grid, game.size);
  const hadConflict = Boolean(
    !noteToggled &&
      digit > 0 &&
      (game.conflicts[idx] || digit !== game.solution[idx])
  );
  if (hadConflict) game.mistakeCount++;
  game.finished = !game.grid.includes(0) && !game.conflicts.some(Boolean);
  return {
    ok: true,
    idx,
    digit,
    noteToggled,
    hadConflict,
    finished: game.finished,
  };
}

export function setCellValue(game, idx, digit) {
  return applyValue(game, idx, digit, false);
}

export function toggleNoteBit(game, idx, digit) {
  if (!isInt(digit) || digit < 1 || digit > game.size) {
    return { ok: false, reason: "invalid_digit" };
  }
  return applyValue(game, idx, digit, true);
}

export function undoMove(game) {
  if (game.finished) return { ok: false, reason: "finished" };
  if (!game.history.length) return { ok: false, reason: "no_history" };
  const previous = game.history.pop();
  Object.assign(game, previous);
  game.conflicts = conflictsFor(game.grid, game.size);
  return { ok: true };
}

export function resetPuzzle(game) {
  const fresh = createGameFromPuzzle(BY_ID.get(game.puzzleId), {
    mode: game.mode,
    dateKey: game.dateKey,
  });
  for (const key of Object.keys(game)) delete game[key];
  Object.assign(game, fresh);
  return { ok: true };
}

export function getLogicalHint(game) {
  if (game.finished) return null;
  const n = game.size;
  const { grid, solution } = game;
  const { rows, cols, boxes, peers } = layout(n);
  for (let i = 0; i < grid.length; i++) {
    if (grid[i] !== 0 && grid[i] !== solution[i]) {
      const row = Math.floor(i / n);
      const col = i % n;
      const digit = solution[i];
      return {
        idx: i,
        row,
        col,
        digit,
        kind: "fix_conflict",
        reason: `第${row + 1}行第${col + 1}列的数字与后续唯一解冲突啦，建议改为 ${digit} 试试~`,
      };
    }
  }
  const masks = allCandidateMasks(grid, n);
  for (let i = 0; i < masks.length; i++) {
    if (masks[i] && POPCOUNT[masks[i]] === 1) {
      const digit = 31 - Math.clz32(masks[i]);
      const row = Math.floor(i / n);
      const col = i % n;
      return {
        idx: i,
        row,
        col,
        digit,
        kind: "naked_single",
        unitCells: [...peers[i], i].sort((a, b) => a - b),
        reason: `【唯一候选·裸单】第${row + 1}行第${col + 1}列只剩 ${digit} 可以填啦~`,
      };
    }
  }
  const groups = [
    ["box", "宫内", "宫格", boxes],
    ["row", "行内", "行", rows],
    ["col", "列内", "列", cols],
  ];
  for (const [kind, label, noun, units] of groups) {
    for (const unit of units) {
      for (let digit = 1; digit <= n; digit++) {
        const bit = 1 << digit;
        let found = -1;
        let count = 0;
        for (const i of unit) {
          if (masks[i] & bit) {
            found = i;
            count++;
            if (count === 2) break;
          }
        }
        if (count === 1) {
          const row = Math.floor(found / n);
          const col = found % n;
          return {
            idx: found,
            row,
            col,
            digit,
            kind: "hidden_single_" + kind,
            unitCells: unit.slice(),
            reason: `【${label}唯一位·隐单】这片${noun}中，只有第${row + 1}行第${col + 1}列能填 ${digit} 哟~`,
          };
        }
      }
    }
  }
  return null;
}

export function restoreGameFromSave(saved) {
  try {
    const check = (condition, message) => {
      if (!condition) throw new TypeError(message);
    };
    check(
      saved !== null && typeof saved === "object" && !Array.isArray(saved),
      "save object"
    );
    const p = BY_ID.get(saved.puzzleId);
    check(Boolean(p), "puzzle id");
    const base = createGameFromPuzzle(p);
    const n = p.size;
    const total = n * n;
    for (const key of [
      "gameId",
      "puzzleId",
      "puzzleIndex",
      "size",
      "tier",
      "fixed",
      "solution",
    ]) {
      check(equal(saved[key], base[key]), "metadata");
    }
    check(saved.fixed.every((v) => typeof v === "boolean"), "fixed type");
    check(saved.solution.every(isInt), "solution type");

    const mode = saved.mode;
    const dateKey = saved.dateKey;
    check(mode === p.tier || mode === "daily", "mode");
    if (mode === "daily") {
      check(getDailyPuzzleInfo(dateKey).puzzle.id === p.id, "daily");
    } else {
      check(dateKey === null, "dateKey");
    }

    const validArrays = (obj) => {
      check(Array.isArray(obj.grid) && obj.grid.length === total, "grid");
      check(Array.isArray(obj.notes) && obj.notes.length === total, "notes");
      const permitted = (1 << (n + 1)) - 2;
      for (let i = 0; i < total; i++) {
        const digit = obj.grid[i];
        const note = obj.notes[i];
        check(isInt(digit) && digit >= 0 && digit <= n, "grid range");
        check(
          isInt(note) &&
            note >= 0 &&
            note <= permitted &&
            (note & ~permitted) === 0,
          "notes range"
        );
        check(digit === 0 || note === 0, "occupied notes");
        check(!base.fixed[i] || digit === base.grid[i], "given changed");
      }
      for (const key of ["movesCount", "mistakeCount", "usedHintCount"]) {
        check(isInt(obj[key]) && obj[key] >= 0, "counter");
      }
      check(typeof obj.finished === "boolean", "finished type");
      const expected =
        !obj.grid.includes(0) && !conflictsFor(obj.grid, n).some(Boolean);
      check(obj.finished === expected, "finished value");
    };

    validArrays(saved);
    check(
      Array.isArray(saved.conflicts) &&
        saved.conflicts.length === total &&
        saved.conflicts.every((v) => typeof v === "boolean") &&
        equal(saved.conflicts, conflictsFor(saved.grid, n)),
      "conflicts"
    );
    check(Array.isArray(saved.history), "history");
    const historyKeys = [
      "grid",
      "notes",
      "movesCount",
      "mistakeCount",
      "usedHintCount",
      "finished",
    ].sort();
    for (const entry of saved.history) {
      check(
        entry !== null &&
          typeof entry === "object" &&
          !Array.isArray(entry) &&
          equal(Object.keys(entry).sort(), historyKeys),
        "snapshot"
      );
      validArrays(entry);
      check(!entry.finished, "snapshot finished");
    }
    check(typeof saved.noteMode === "boolean", "note mode");
    check(
      isInt(saved.selectedIdx) &&
        saved.selectedIdx >= -1 &&
        saved.selectedIdx < total,
      "selection"
    );
    const elapsed = saved.elapsedSec === undefined ? 0 : saved.elapsedSec;
    check(
      typeof elapsed === "number" && Number.isFinite(elapsed) && elapsed >= 0,
      "elapsed"
    );
    const result = createGameFromPuzzle(p, { mode, dateKey });
    for (const key of Object.keys(result)) {
      if (Object.prototype.hasOwnProperty.call(saved, key)) {
        result[key] = clone(saved[key]);
      }
    }
    result.elapsedSec = elapsed;
    return result;
  } catch {
    return null;
  }
}

export function coinsForSudokuRun(game) {
  if (!game.finished) return 14;
  const bonus = game.usedHintCount === 0 && game.mistakeCount === 0 ? 2 : 0;
  return Math.max(16, Math.min(48, (REWARD[game.tier] ?? 26) + bonus));
}
