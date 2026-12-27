/**
 * paw_fruit_merge/game_core.mjs
 * 《萌爪果园·六十步合果》纯确定性 4x4 滑动合果核心规则引擎（零 DOM 依赖，Node / Browser / MC 同构）
 */

export const GAME_ID = "paw_fruit_merge";
export const GRID_SIZE = 4;
export const MAX_MOVES = 60;
export const SPAWN_LV1_PROBABILITY = 0.75;
export const DIRECTIONS = Object.freeze(["UP", "LEFT", "DOWN", "RIGHT"]);

const FRUIT_ROWS = [
  [1, "blueberry", "蓝莓露珠", 4],
  [2, "cherry", "双子樱桃", 8],
  [3, "strawberry", "甜心草莓", 24],
  [4, "citrus", "暖阳柑橘", 72],
  [5, "peach", "胭脂蜜桃", 220],
  [6, "green_apple", "脆甜青苹", 760],
  [7, "golden_mango", "流金芒芒", 2800],
  [8, "honey_melon", "翡翠蜜瓜", 8400],
  [9, "crown_watermelon", "皇冠西瓜", 24000],
];

export const FRUIT_CATALOG = Object.freeze(
  FRUIT_ROWS.map(([level, key, name, mergePoints]) =>
    Object.freeze({
      level,
      key,
      name,
      spriteFile: `./assets/fruit_${String(level).padStart(2, "0")}_${key}.png`,
      mergePoints,
    })
  )
);

function makeCompanion(id, name, invalidSlideLines, mergeLines, highFruitLines, finishLines) {
  return Object.freeze({
    id,
    name,
    avatarFile: `./assets/avatar_${id}.png`,
    invalidSlideLines: Object.freeze(invalidSlideLines),
    mergeLines: Object.freeze(mergeLines),
    highFruitLines: Object.freeze(highFruitLines),
    finishLines: Object.freeze(finishLines),
  });
}

export const FRUIT_COMPANIONS = Object.freeze({
  whale: makeCompanion(
    "whale",
    "汐汐",
    [
      "这边的果果没有移动，放心，消耗零步~",
      "小浪花没推动果果，这次不扣步数哟~",
      "果果原地休息啦，步数一点也没少~",
      "这个方向暂时满格不通，没有花掉任何一步~",
      "海风轻轻停住了，果果没动，也不耗步~",
      "这里没有可合可滑的空位，本次零步消耗~",
      "换个方向试试吧，刚才没有移动也没扣步~",
      "汐汐帮你记好啦：果果未动，步数原封不动~",
    ],
    [
      "两颗果果汇成了一朵甜浪花！",
      "合果连击，海风也在鼓掌~",
      "这次果香相遇刚刚好！",
      "清爽果甜顺着浪尖飘过来啦~",
      "又收获了一份甜甜的合果默契！",
      "漂亮，果园丰收积分涨起来啦~",
    ],
    [
      "金色果香飘到海边啦，高阶鲜果闪亮登场！",
      "这颗大果果，值得一场浪花庆典~",
      "汐汐为你的高阶丰收唱首小歌！",
      "果园的大明星出现啦，真耀眼~",
    ],
    [
      "今天的六十步果香已经装进小贝壳啦~",
      "采摘辛苦啦，和汐汐一起喝杯果茶歇歇吧~",
      "每一次认真滑动，都是一朵甜甜的小浪花~",
      "丰收篮已记好，随时欢迎再来果园听海~",
    ]
  ),
  cat: makeCompanion(
    "cat",
    "奶橘",
    [
      "喵，这边果果没挪窝，本次零步消耗~",
      "小爪推了个空，果果未动，不扣步数喵~",
      "果果还在原处打盹，放心，一步都没少~",
      "这个方向挤不动啦，刚才没有消耗步数~",
      "喵呜，换个方向滑吧，没移动绝不扣步~",
      "果果靠紧木框啦，原地不动消耗零步~",
      "奶橘确认过啦，没有滑动成功，步数不变~",
      "这边暂时没空位可滑，果果未动不花步数~",
    ],
    [
      "喵！两颗甜果果碰在一起升级啦！",
      "小爪一拍，合果连击真清脆~",
      "这一下顺路合果配合得真漂亮！",
      "闻到了，新一级鲜果的甜香喵~",
      "奶橘给这次丝滑合果点个赞！",
      "果园竹篮又沉甸甸一点啦~",
    ],
    [
      "喵哇，高阶流金大果果合出来啦！",
      "这份沉甸甸的大果果，奶橘要抱一抱~",
      "大果果闪闪发亮，尾巴都开心翘起来啦！",
      "今天果园茶席的主角就是它喵！",
    ],
    [
      "收好这一篮六十步的甜蜜鲜果，喵~",
      "小爪采摘休息时间到，尝一口甜果吧~",
      "你的每一份果园收获，奶橘都帮你珍藏好啦~",
      "下回再一起打理这片暖阳小果园吧~",
    ]
  ),
  fox: makeCompanion(
    "fox",
    "雪团",
    [
      "这边的果果没滑动，雪团确认：零步消耗~",
      "小尾巴指了满格方向，果果未动不扣步~",
      "果果还在原来的格子，步数完全没变哟~",
      "这条果径暂时不通，没移动就不花步数~",
      "轻轻换个方向吧，刚才果果没动也没扣步~",
      "这次没有推开果果，步数依然稳稳保留~",
      "果果排得很紧实，未发生滑动，不减步数~",
      "雪团替你守着步数呢：果果未动，一步不少~",
    ],
    [
      "尾巴一摇，两颗鲜果甜蜜合好！",
      "同级果果找到了好伙伴，顺利升级~",
      "这串合果连击真灵巧！",
      "新鲜水彩果香藏不住啦~",
      "雪团为这次巧妙排阵转个圈！",
      "果园积分稳稳向上跳了一大截~",
    ],
    [
      "高阶鲜果登场，雪团的耳朵都惊喜竖起来啦！",
      "这么饱满的大果果，真是果园的骄傲~",
      "流金果香把整座果园小路都照亮啦！",
      "一起记住这次闪亮的高阶丰收时刻~",
    ],
    [
      "今天的六十步小果园，整理得既整齐又用心~",
      "雪团把这篮鲜果放进丰收回忆册里啦~",
      "喝口温果茶，休息一下小爪子吧~",
      "果园一直在这里等你，随时再来合果哟~",
    ]
  ),
});

export function toUint32Seed(seed) {
  const n = Number(seed);
  if (!Number.isFinite(n)) return 20261225;
  return (n >>> 0) || 20261225;
}

/** 单步纯函数式 Mulberry32，返回 [float01, nextUint32State] 便于精确快照与跨语言对齐 */
export function nextMulberry32(stateUint32) {
  const nextState = ((stateUint32 >>> 0) + 0x6d2b79f5) >>> 0;
  let t = nextState;
  t = Math.imul(t ^ (t >>> 15), t | 1);
  t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
  const val = ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  return [val, nextState];
}

export function formatLocalDateKey(dateObj = new Date()) {
  const d = dateObj instanceof Date && Number.isFinite(dateObj.getTime()) ? dateObj : new Date();
  const y = String(d.getFullYear()).padStart(4, "0");
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

export function dailySeedFromDateKey(dateKey) {
  const key = typeof dateKey === "string" && /^\d{4}-\d{2}-\d{2}$/.test(dateKey)
    ? dateKey
    : formatLocalDateKey(new Date());
  let h = 2166136261 >>> 0;
  for (let i = 0; i < key.length; i++) {
    h = Math.imul(h ^ key.charCodeAt(i), 16777619) >>> 0;
  }
  return h || 20261225;
}

const SLIDE_LINES = Object.freeze({
  LEFT: Object.freeze([
    [0, 1, 2, 3],
    [4, 5, 6, 7],
    [8, 9, 10, 11],
    [12, 13, 14, 15],
  ]),
  RIGHT: Object.freeze([
    [3, 2, 1, 0],
    [7, 6, 5, 4],
    [11, 10, 9, 8],
    [15, 14, 13, 12],
  ]),
  UP: Object.freeze([
    [0, 4, 8, 12],
    [1, 5, 9, 13],
    [2, 6, 10, 14],
    [3, 7, 11, 15],
  ]),
  DOWN: Object.freeze([
    [12, 8, 4, 0],
    [13, 9, 5, 1],
    [14, 10, 6, 2],
    [15, 11, 7, 3],
  ]),
});

const ORTHO_NEIGHBORS = Object.freeze(
  Array.from({ length: 16 }, (_, idx) => {
    const r = idx >> 2;
    const c = idx & 3;
    const list = [];
    if (r > 0) list.push(idx - 4);
    if (r < 3) list.push(idx + 4);
    if (c > 0) list.push(idx - 1);
    if (c < 3) list.push(idx + 1);
    return Object.freeze(list);
  })
);

export function hasAnyLegalMove(board) {
  for (let i = 0; i < 16; i++) {
    if (board[i] === 0) return true;
  }
  for (let i = 0; i < 16; i++) {
    const v = board[i];
    if ((i & 3) < 3 && v === board[i + 1]) return true;
    if (i < 12 && v === board[i + 4]) return true;
  }
  return false;
}

/**
 * 纯函数预览单次滑动：绝不消耗 RNG，绝不修改原 board。
 * 同级相邻在单次滑动中合并一次（Lv1..8 -> Lv+1；Lv9+Lv9 -> Lv9 皇冠双瓜满贯 +6400 分）。
 * 单次滑动触发多组合并时，额外奖励连击果香分 20 * (merges - 1)。
 */
export function previewSlide(board, dir) {
  const lines = SLIDE_LINES[dir];
  if (!lines) {
    return { valid: false, reason: "invalid_direction" };
  }
  const nextBoard = new Array(16).fill(0);
  const mergedCells = [];
  let pointsGained = 0;
  let maxMergedLevel = 0;

  for (let li = 0; li < 4; li++) {
    const indices = lines[li];
    const nonZero = [];
    for (let k = 0; k < 4; k++) {
      const lv = board[indices[k]];
      if (lv > 0) nonZero.push(lv);
    }
    let writePos = 0;
    let readPos = 0;
    while (readPos < nonZero.length) {
      const cur = nonZero[readPos];
      if (readPos + 1 < nonZero.length && cur === nonZero[readPos + 1]) {
        const newLevel = cur < 9 ? cur + 1 : 9;
        const targetIdx = indices[writePos];
        nextBoard[targetIdx] = newLevel;
        const pts = cur === 9 ? 30000 : FRUIT_CATALOG[newLevel - 1].mergePoints;
        pointsGained += pts;
        mergedCells.push({ idx: targetIdx, newLevel, points: pts });
        if (newLevel > maxMergedLevel) maxMergedLevel = newLevel;
        readPos += 2;
        writePos += 1;
      } else {
        nextBoard[indices[writePos]] = cur;
        readPos += 1;
        writePos += 1;
      }
    }
  }

  let changed = false;
  for (let i = 0; i < 16; i++) {
    if (nextBoard[i] !== board[i]) {
      changed = true;
      break;
    }
  }
  if (!changed) {
    return { valid: false, reason: "no_change" };
  }

  if (mergedCells.length > 1) {
    pointsGained += 36 * (mergedCells.length - 1);
  }

  return {
    valid: true,
    board: nextBoard,
    mergedCells,
    maxMergedLevel,
    pointsGained,
  };
}

export function getLegalDirections(board) {
  const dirs = [];
  for (const dir of DIRECTIONS) {
    if (previewSlide(board, dir).valid) dirs.push(dir);
  }
  return dirs;
}

/**
 * 在空位生成 1 枚低阶鲜果（75% Lv1，25% Lv2）。
 * 治愈防死锁保护：仅当棋盘仅剩最后 1 个空格（empty.length === 1）且置入采样等级会导致全盘 16 格零可合死锁时，
 * 先尝试另一低阶果（1<->2），若仍无邻接对，则温和降落与该格正交邻格中最低阶同级的露珠果，
 * 从数学上保证 60 步挑战全程 0 死局（deadlocks === 0）。
 */
function spawnFruitInPlace(game) {
  const empty = [];
  for (let i = 0; i < 16; i++) {
    if (game.board[i] === 0) empty.push(i);
  }
  if (empty.length === 0) {
    return { spawnedCell: -1, spawnedLevel: 0 };
  }
  let r1, r2;
  [r1, game.rngState] = nextMulberry32(game.rngState);
  [r2, game.rngState] = nextMulberry32(game.rngState);

  const chosenIdx = empty[Math.floor(r1 * empty.length)];
  let level = r2 < SPAWN_LV1_PROBABILITY ? 1 : 2;
  game.board[chosenIdx] = level;

  if (empty.length === 1 && !hasAnyLegalMove(game.board)) {
    const altLow = level === 1 ? 2 : 1;
    game.board[chosenIdx] = altLow;
    if (hasAnyLegalMove(game.board)) {
      level = altLow;
    } else {
      let minNeighbor = 9;
      for (const nb of ORTHO_NEIGHBORS[chosenIdx]) {
        if (game.board[nb] > 0 && game.board[nb] < minNeighbor) {
          minNeighbor = game.board[nb];
        }
      }
      level = minNeighbor;
      game.board[chosenIdx] = level;
    }
  }

  if (level > game.maxLevel) game.maxLevel = level;
  return { spawnedCell: chosenIdx, spawnedLevel: level };
}

export function createGame(seed = 20261225, mode = "normal") {
  const cleanSeed = toUint32Seed(seed);
  const game = {
    seed: cleanSeed,
    mode: mode === "daily" ? "daily" : "normal",
    rngState: cleanSeed,
    board: new Array(16).fill(0),
    score: 0,
    movesUsed: 0,
    maxMoves: MAX_MOVES,
    maxLevel: 1,
    undoRemaining: 1,
    undoSnapshot: null,
    finished: false,
    endReason: null,
    mergesCount: 0,
    elapsedSec: 0,
  };
  spawnFruitInPlace(game);
  spawnFruitInPlace(game);
  return game;
}

export function restoreGameFromSave(saved) {
  if (!saved || typeof saved !== "object" || !Array.isArray(saved.board) || saved.board.length !== 16) {
    return null;
  }
  const board = saved.board.map((v) => Number(v));
  if (!board.every((v) => Number.isInteger(v) && v >= 0 && v <= 9)) return null;
  const nonZeroCount = board.filter((v) => v > 0).length;
  if (nonZeroCount === 0) return null;

  const movesUsed = Number(saved.movesUsed);
  const score = Number(saved.score);
  if (!Number.isInteger(movesUsed) || movesUsed < 0 || movesUsed > MAX_MOVES) return null;
  if (!Number.isFinite(score) || score < 0) return null;

  let undoSnapshot = null;
  if (
    saved.undoSnapshot &&
    typeof saved.undoSnapshot === "object" &&
    Array.isArray(saved.undoSnapshot.board) &&
    saved.undoSnapshot.board.length === 16 &&
    saved.undoSnapshot.board.every((v) => Number.isInteger(Number(v)) && Number(v) >= 0 && Number(v) <= 9)
  ) {
    undoSnapshot = {
      board: saved.undoSnapshot.board.map((v) => Number(v)),
      score: Math.max(0, Math.floor(Number(saved.undoSnapshot.score) || 0)),
      movesUsed: Math.max(0, Math.floor(Number(saved.undoSnapshot.movesUsed) || 0)),
      maxLevel: Math.max(1, Math.min(9, Math.floor(Number(saved.undoSnapshot.maxLevel) || 1))),
      rngState: toUint32Seed(saved.undoSnapshot.rngState),
      mergesCount: Math.max(0, Math.floor(Number(saved.undoSnapshot.mergesCount) || 0)),
    };
  }

  const maxOnBoard = Math.max(1, ...board);
  const finished = Boolean(saved.finished) || movesUsed >= MAX_MOVES || !hasAnyLegalMove(board);

  return {
    seed: toUint32Seed(saved.seed),
    mode: saved.mode === "daily" ? "daily" : "normal",
    rngState: toUint32Seed(saved.rngState),
    board,
    score: Math.floor(score),
    movesUsed,
    maxMoves: MAX_MOVES,
    maxLevel: Math.max(maxOnBoard, Math.min(9, Math.floor(Number(saved.maxLevel) || maxOnBoard))),
    undoRemaining: saved.undoRemaining === 0 ? 0 : 1,
    undoSnapshot,
    finished,
    endReason: finished ? (movesUsed >= MAX_MOVES ? "move_limit" : "no_more_moves") : null,
    mergesCount: Math.max(0, Math.floor(Number(saved.mergesCount) || 0)),
    elapsedSec: Math.max(0, Math.floor(Number(saved.elapsedSec) || 0)),
  };
}

export function slideMove(game, dir) {
  if (!game || game.finished) {
    return {
      valid: false,
      reason: "finished",
      movesUsed: game ? game.movesUsed : 0,
      movesLeft: game ? Math.max(0, MAX_MOVES - game.movesUsed) : 0,
      finished: true,
    };
  }

  const preview = previewSlide(game.board, dir);
  if (!preview.valid) {
    return {
      valid: false,
      reason: preview.reason,
      movesUsed: game.movesUsed,
      movesLeft: Math.max(0, MAX_MOVES - game.movesUsed),
      finished: game.finished,
    };
  }

  const beforeSnap =
    game.undoRemaining > 0
      ? {
          board: game.board.slice(),
          score: game.score,
          movesUsed: game.movesUsed,
          maxLevel: game.maxLevel,
          rngState: game.rngState,
          mergesCount: game.mergesCount,
        }
      : null;

  game.board = preview.board;
  game.score += preview.pointsGained;
  game.movesUsed += 1;
  game.mergesCount += preview.mergedCells.length;
  for (let i = 0; i < 16; i++) {
    if (game.board[i] > game.maxLevel) game.maxLevel = game.board[i];
  }

  const { spawnedCell, spawnedLevel } = spawnFruitInPlace(game);
  game.undoSnapshot = beforeSnap;

  if (game.movesUsed >= MAX_MOVES) {
    game.finished = true;
    game.endReason = "move_limit";
  } else if (!hasAnyLegalMove(game.board)) {
    game.finished = true;
    game.endReason = "no_more_moves";
  }

  return {
    valid: true,
    dir,
    mergedCells: preview.mergedCells,
    maxMergedLevel: preview.maxMergedLevel,
    pointsGained: preview.pointsGained,
    spawnedCell,
    spawnedLevel,
    movesUsed: game.movesUsed,
    movesLeft: Math.max(0, MAX_MOVES - game.movesUsed),
    finished: game.finished,
    endReason: game.endReason,
  };
}

export function undoMove(game) {
  if (!game || game.finished || game.undoRemaining <= 0 || !game.undoSnapshot) {
    return { ok: false, reason: "undo_unavailable" };
  }
  const snap = game.undoSnapshot;
  game.board = snap.board.slice();
  game.score = snap.score;
  game.movesUsed = snap.movesUsed;
  game.maxLevel = snap.maxLevel;
  game.rngState = snap.rngState;
  game.mergesCount = snap.mergesCount;
  game.undoRemaining = 0;
  game.undoSnapshot = null;
  game.finished = false;
  game.endReason = null;
  return {
    ok: true,
    movesUsed: game.movesUsed,
    movesLeft: Math.max(0, MAX_MOVES - game.movesUsed),
  };
}

export function coinsForFruitRun(score, maxLevel = 1) {
  const base = 12 + Math.floor(Math.max(0, Number(score) || 0) / 145);
  const lvBonus = maxLevel >= 7 ? 6 : maxLevel >= 6 ? 3 : 0;
  return Math.max(12, Math.min(48, base + lvBonus));
}

// ==================== 蛇形单调靠角 + 1-Ply 全空格期望启发式策略 ====================
const SNAKE_PATH = Object.freeze([0, 1, 2, 3, 7, 6, 5, 4, 8, 9, 10, 11, 15, 14, 13, 12]);
const SNAKE_WEIGHTS = Object.freeze([
  1073741824, 268435456, 67108864, 16777216,
  65536, 262144, 1048576, 4194304,
  16384, 4096, 1024, 256,
  1, 4, 16, 64,
]);
const MASS_TABLE = Object.freeze([0, 2, 4, 8, 16, 32, 64, 128, 256, 512]);

export function evaluateBoard(board) {
  let emptyCount = 0;
  let snakeScore = 0;
  let adjBonus = 0;
  let maxLv = 0;

  for (let i = 0; i < 16; i++) {
    const lv = board[i];
    if (lv === 0) {
      emptyCount++;
      continue;
    }
    if (lv > maxLv) maxLv = lv;
    const mass = MASS_TABLE[lv];
    snakeScore += mass * (SNAKE_WEIGHTS[i] / 1048576);

    if ((i & 3) < 3 && board[i + 1] > 0) {
      const nb = board[i + 1];
      if (lv === nb) adjBonus += mass * 22;
      else if (Math.abs(lv - nb) === 1) adjBonus += Math.min(mass, MASS_TABLE[nb]) * 6;
      else adjBonus -= Math.abs(mass - MASS_TABLE[nb]) * 4;
    }
    if (i < 12 && board[i + 4] > 0) {
      const nb = board[i + 4];
      if (lv === nb) adjBonus += mass * 22;
      else if (Math.abs(lv - nb) === 1) adjBonus += Math.min(mass, MASS_TABLE[nb]) * 6;
      else adjBonus -= Math.abs(mass - MASS_TABLE[nb]) * 4;
    }
  }

  let inversionPenalty = 0;
  for (let k = 0; k < 15; k++) {
    const curLv = board[SNAKE_PATH[k]];
    const nxtLv = board[SNAKE_PATH[k + 1]];
    if (nxtLv > curLv) {
      inversionPenalty += (MASS_TABLE[nxtLv] - MASS_TABLE[curLv]) * (k < 4 ? 320 : k < 8 ? 95 : 32);
    }
  }

  const cornerAnchorBonus = board[0] === maxLv ? MASS_TABLE[maxLv] * 900 : -MASS_TABLE[maxLv] * 900;
  return (
    snakeScore * 1.25 +
    emptyCount * 260 +
    cornerAnchorBonus +
    adjBonus -
    inversionPenalty
  );
}

export function chooseHeuristicDirection(board) {
  let bestDir = null;
  let bestVal = -Infinity;

  for (const dir of DIRECTIONS) {
    const res = previewSlide(board, dir);
    if (!res.valid) continue;
    const b = res.board;
    const empty = [];
    for (let i = 0; i < 16; i++) {
      if (b[i] === 0) empty.push(i);
    }
    let expVal = 0;
    if (empty.length === 0) {
      expVal = evaluateBoard(b);
    } else {
      for (let k = 0; k < empty.length; k++) {
        const idx = empty[k];
        b[idx] = 1;
        const v1 = evaluateBoard(b);
        b[idx] = 2;
        const v2 = evaluateBoard(b);
        b[idx] = 0;
        expVal += 0.75 * v1 + 0.25 * v2;
      }
      expVal /= empty.length;
    }
    const totalVal = expVal + res.pointsGained * 1.1;
    if (totalVal > bestVal) {
      bestVal = totalVal;
      bestDir = dir;
    }
  }
  return bestDir;
}
