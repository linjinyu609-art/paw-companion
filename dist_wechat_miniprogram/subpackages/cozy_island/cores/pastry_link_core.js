"use strict";
/**
 * paw_pastry_link/game_core.mjs
 * 《萌爪点心铺·午后连连看》纯 JS 零 DOM 依赖核心规则引擎、最多两折外围通路寻路器与启发式策略评估器
 * - 8×6 治愈和菓子棋盘 (ROWS=6, COLS=8, 12 种点心 × 4 枚 = 48 格)，外围一圈虚拟空走廊 (8×10 含边网格: r in 0..7, c in 0..9)
 * - 支持 0 折 / 1 折 / 2 折正交连线，严格拒绝折返与端点穿越，返回最短曼哈顿距离且最少拐弯折线坐标序列
 * - 100% 初始可解保证 + 死局零死锁原位柔和重排 (重排后合法配对 >= 1)
 */

const ROWS = 6;
const COLS = 8;
const EMPTY = -1;
const TYPE_COUNT = 12;
const TOTAL_TILES = ROWS * COLS; // 48
const TOTAL_PAIRS = TOTAL_TILES / 2; // 24
const MATCH_SECONDS = 78 / 24;

const PASTRY_RAW = [
  ["sakura_daifuku", "樱花猫大福", "樱花轻香，软糯如云"],
  ["matcha_paw", "宇治抹茶爪糕", "茶香清雅，爪印软萌"],
  ["strawberry_roll", "草莓奶油卷", "草莓微酸，奶油轻甜"],
  ["caramel_pudding", "焦糖布丁盅", "焦糖温润，布丁细滑"],
  ["cheddar_biscuit", "芝士猫饼干", "芝士浓香，酥脆可口"],
  ["blueberry_macaron", "蓝莓马卡龙", "蓝莓果香，外酥内柔"],
  ["taiyaki_waffle", "红豆鲷鱼烧", "红豆绵密，饼皮金黄"],
  ["tricolor_dango", "花见三色团", "三色春意，糯香悠悠"],
  ["yuzu_tart", "蜜柚金果挞", "柚香清新，挞皮松酥"],
  ["peach_bunny", "白桃雪兔冻", "白桃清甜，晶莹轻盈"],
  ["chestnut_montblanc", "栗香蒙布朗", "栗蓉醇厚，柔滑细腻"],
  ["sesame_catbun", "黑芝麻喵包", "芝麻醇香，面皮松软"],
];

const PASTRY_CATALOG = Object.freeze(
  PASTRY_RAW.map(([key, name, flavorNote], id) =>
    Object.freeze({
      id,
      key,
      name,
      spriteFile: `./assets/pastry_${String(id + 1).padStart(2, "0")}_${key}.png`,
      flavorNote,
    })
  )
);

function makeCompanion(id, name, avatarFile, missLines, comboLines, shuffleLines, winLines) {
  return Object.freeze({
    id,
    name,
    avatarFile,
    missLines: Object.freeze(missLines),
    comboLines: Object.freeze(comboLines),
    shuffleLines: Object.freeze(shuffleLines),
    winLines: Object.freeze(winLines),
  });
}

const PASTRY_COMPANIONS = Object.freeze({
  whale: makeCompanion(
    "whale",
    "汐汐",
    "./assets/avatar_whale.png",
    [
      "这两枚点心中间要拐超过两次弯啦，先消旁边挡路的小可爱啵~",
      "慢慢看，海风陪着你，盘子外圈的空走廊也能牵线哦~",
      "点心认对啦！只是小路暂时被堵住，换一对先牵手吧~",
      "不扣分不限时，深呼吸喝口花茶再找找甜点路线~",
    ],
    [
      "啵啵~ 连击像浪花一样顺滑！",
      "好亮眼的路线！点心香气飘满茶席啦~",
      "甜甜的五声音阶连奏来咯✨",
      "外围走廊用得真妙，汐汐为你鼓掌！",
    ],
    [
      "🍵 海风轻轻转一下点心盘，新通路出现啦~",
      "🍵 汐汐帮你把剩下的和菓子重新摆好咯，继续开心连线吧~",
      "🍵 托盘整理完毕！新的甜蜜配对已经就位啦~",
    ],
    [
      "哇！24 对和菓子全部打包完成，汐汐送你一朵海盐浪花✨",
      "整盘点心都找到好朋友啦，午后茶会大圆满！",
      "清盘达成！点心图鉴与萌爪币都收进手账咯~",
    ]
  ),
  cat: makeCompanion(
    "cat",
    "奶橘",
    "./assets/avatar_cat.png",
    [
      "喵呜~ 这两块要拐三次弯才够得着，先清掉旁边的点心开路吧！",
      "小爪子不急喵，走错零惩罚，看看盘边有没有直通的好机会~",
      "眼神很准喵！只是中间还隔着小点心，换一对先出击~",
      "卡住也不怕喵，点一下提示本喵帮你嗅出香味路线！",
    ],
    [
      "连击喵！小肉垫啪啪拍手✨",
      "比猫眼还敏锐！点心积分蹭蹭涨喵~",
      "这一手开路太漂亮啦，内圈点心全活咯！",
      "嘎嘎顺滑喵！连击甜度拉满~",
    ],
    [
      "🍵 本喵小爪轻推整理点心盘，新配对刷出来啦喵~",
      "🍵 点心们换个新队形，继续大快朵颐连起来喵~",
      "🍵 托盘转一圈，香味又连成一线咯！",
    ],
    [
      "喵呜！48 枚和菓子一扫而空，小鱼干和萌爪币统统归你✨",
      "神速点心师！本喵宣布今天的下午茶满分收官~",
      "太治愈啦喵！纪念贴纸已经盖进手账本咯~",
    ]
  ),
  fox: makeCompanion(
    "fox",
    "雪团",
    "./assets/avatar_fox.png",
    [
      "这两枚连线需要超过两次转折，先解放内圈相邻点心会更顺畅哦~",
      "雪团陪你推演：试试借助棋盘四周的外围走廊绕过去吧~",
      "同款和菓子锁定正确，不过当前走廊受阻，先拆外围封锁线~",
      "零压力午后茶歇，随时换一块点心重选即可~",
    ],
    [
      "连击闪闪发亮！这步腾出了大片走廊✨",
      "算路精妙，连隐藏的两折外廊都一眼看穿啦~",
      "节奏越来越稳，盘面空间完全打开咯！",
      "优雅利落！连击泛音真好听~",
    ],
    [
      "🍵 雪团轻轻为你重排托盘，新的可连对子已铺好~",
      "🍵 局面自动舒展重排，零扣分继续破局吧~",
      "🍵 点心重新落座完毕，新通路已经亮起思路咯~",
    ],
    [
      "算无遗策✨ 整盘和菓子完美收官，雪团为你轻轻鼓掌！",
      "清雅茶席清空啦，今天也是闪耀的首席点心师~",
      "完美通关！12 款水彩和菓子图鉴尽收囊中✨",
    ]
  ),
});

function mulberry32(seed = 20261225) {
  let state = (Number(seed) >>> 0) || 20261225;
  return function random() {
    state = (state + 0x6d2b79f5) >>> 0;
    let t = Math.imul(state ^ (state >>> 15), state | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function shuffleInPlace(values, rng) {
  for (let i = values.length - 1; i > 0; --i) {
    const j = Math.floor(rng() * (i + 1));
    const tmp = values[i];
    values[i] = values[j];
    values[j] = tmp;
  }
}

function validateGrid(grid) {
  if (!Array.isArray(grid) || grid.length !== ROWS + 2) {
    throw new TypeError("Expected 8 padded grid rows (0..7)");
  }
  for (let r = 0; r <= ROWS + 1; ++r) {
    if (!Array.isArray(grid[r]) || grid[r].length !== COLS + 2) {
      throw new TypeError("Expected 10 padded columns per row (0..9)");
    }
    for (let c = 0; c <= COLS + 1; ++c) {
      const v = grid[r][c];
      const border = r === 0 || r === ROWS + 1 || c === 0 || c === COLS + 1;
      if (!Number.isInteger(v) || v < EMPTY || v >= TYPE_COUNT || (border && v !== EMPTY)) {
        throw new TypeError("Invalid tile value or non-empty outer border");
      }
    }
  }
  return grid;
}

function cloneGrid(grid) {
  validateGrid(grid);
  return grid.map((row) => row.slice());
}

function isInteriorCell(p) {
  return (
    Array.isArray(p) &&
    p.length === 2 &&
    Number.isInteger(p[0]) &&
    Number.isInteger(p[1]) &&
    p[0] >= 1 &&
    p[0] <= ROWS &&
    p[1] >= 1 &&
    p[1] <= COLS
  );
}

const sameCoord = (a, b) => a[0] === b[0] && a[1] === b[1];

function getOccupiedCells(grid) {
  const out = [];
  for (let r = 1; r <= ROWS; ++r) {
    for (let c = 1; c <= COLS; ++c) {
      if (grid[r][c] >= 0) out.push([r, c]);
    }
  }
  return out;
}

/**
 * 枚举 0 折 / 1 折 / 2 折正交候选路径（含 r=0, r=7, c=0, c=9 外围走廊），返回最短曼哈顿距离且最少转折的连线路径
 */
function connectionInternal(grid, a, b, requireSameType = true) {
  if (!isInteriorCell(a) || !isInteriorCell(b) || sameCoord(a, b)) return null;
  if (grid[a[0]][a[1]] < 0 || grid[b[0]][b[1]] < 0) return null;
  if (requireSameType && grid[a[0]][a[1]] !== grid[b[0]][b[1]]) return null;

  let best = null;

  function consider(rawWaypoints) {
    const points = rawWaypoints.filter((p, i) => i === 0 || !sameCoord(p, rawWaypoints[i - 1]));
    const seen = new Set([a[0] * 10 + a[1]]);
    let length = 0;

    for (let i = 1; i < points.length; ++i) {
      const [r0, c0] = points[i - 1];
      const [r1, c1] = points[i];
      if (r0 !== r1 && c0 !== c1) return;
      const dr = Math.sign(r1 - r0);
      const dc = Math.sign(c1 - c0);
      let r = r0;
      let c = c0;
      while (r !== r1 || c !== c1) {
        r += dr;
        c += dc;
        ++length;
        const key = r * 10 + c;
        if (seen.has(key)) return;
        seen.add(key);
        const isTargetEnd = i === points.length - 1 && r === b[0] && c === b[1];
        if (!isTargetEnd && grid[r][c] !== EMPTY) return;
      }
    }

    // 合并共线中间点计算真实拐角次数
    const path = [];
    for (const p of points) {
      while (path.length >= 2) {
        const x = path[path.length - 2];
        const y = path[path.length - 1];
        if ((x[0] === y[0] && y[0] === p[0]) || (x[1] === y[1] && y[1] === p[1])) {
          path.pop();
        } else {
          break;
        }
      }
      path.push([p[0], p[1]]);
    }

    const turns = path.length - 2;
    if (turns < 0 || turns > 2) return;
    if (!best || length < best.length || (length === best.length && turns < best.turns)) {
      best = { turns, path, length };
    }
  }

  if (a[0] === b[0] || a[1] === b[1]) consider([a, b]);
  consider([a, [a[0], b[1]], b]);
  consider([a, [b[0], a[1]], b]);
  for (let k = 0; k <= ROWS + 1; ++k) {
    consider([a, [k, a[1]], [k, b[1]], b]);
  }
  for (let k = 0; k <= COLS + 1; ++k) {
    consider([a, [a[0], k], [b[0], k], b]);
  }
  return best ? { turns: best.turns, path: best.path } : null;
}

function findConnection(grid, a, b) {
  validateGrid(grid);
  return connectionInternal(grid, a, b, true);
}

function legalPairsInternal(grid) {
  const occupied = getOccupiedCells(grid);
  const out = [];
  for (let i = 0; i < occupied.length; ++i) {
    const a = occupied[i];
    for (let j = i + 1; j < occupied.length; ++j) {
      const b = occupied[j];
      if (grid[a[0]][a[1]] !== grid[b[0]][b[1]]) continue;
      const route = connectionInternal(grid, a, b, true);
      if (route) {
        out.push({ a: [a[0], a[1]], b: [b[0], b[1]], turns: route.turns, path: route.path });
      }
    }
  }
  return out;
}

function findAllLegalPairs(grid) {
  validateGrid(grid);
  return legalPairsInternal(grid);
}

function putTypeAt(grid, target, type, locked) {
  if (grid[target[0]][target[1]] === type) return;
  const source = getOccupiedCells(grid).find(
    (p) => grid[p[0]][p[1]] === type && !locked.some((q) => sameCoord(p, q))
  );
  if (!source) throw new Error("Cannot construct valid pair swap");
  const old = grid[target[0]][target[1]];
  grid[target[0]][target[1]] = type;
  grid[source[0]][source[1]] = old;
}

function countAdjacentIdentical(grid) {
  let adj = 0;
  for (let r = 1; r <= ROWS; ++r) {
    for (let c = 1; c <= COLS; ++c) {
      const v = grid[r][c];
      if (c < COLS && v === grid[r][c + 1]) ++adj;
      if (r < ROWS && v === grid[r + 1][c]) ++adj;
    }
  }
  return adj;
}

function createInitialGrid(rng = mulberry32(20261225)) {
  const positions = [];
  for (let r = 1; r <= ROWS; ++r) {
    for (let c = 1; c <= COLS; ++c) positions.push([r, c]);
  }

  let bestGrid = null;
  let bestPrimary = 999999;
  let bestSecondary = 999999;

  for (let cand = 0; cand < 18; ++cand) {
    const values = Array.from({ length: TOTAL_TILES }, (_, i) => Math.floor(i / 4));
    shuffleInPlace(values, rng);
    const grid = Array.from({ length: ROWS + 2 }, () => Array(COLS + 2).fill(EMPTY));
    positions.forEach(([r, c], i) => {
      grid[r][c] = values[i];
    });
    const nPairs = legalPairsInternal(grid).length;
    if (nPairs >= 2) {
      const pKey = Math.abs(nPairs - 2);
      const sKey = countAdjacentIdentical(grid);
      if (pKey < bestPrimary || (pKey === bestPrimary && sKey < bestSecondary)) {
        bestPrimary = pKey;
        bestSecondary = sKey;
        bestGrid = grid;
        if (pKey === 0 && sKey === 0) break;
      }
    }
  }
  if (bestGrid) return bestGrid;

  const fallback = Array.from({ length: ROWS + 2 }, () => Array(COLS + 2).fill(EMPTY));
  const values = Array.from({ length: TOTAL_TILES }, (_, i) => Math.floor(i / 4));
  shuffleInPlace(values, rng);
  positions.forEach(([r, c], i) => {
    fallback[r][c] = values[i];
  });
  const locked = [];
  for (const [target, type] of [
    [[1, 1], 0],
    [[1, 2], 0],
    [[1, 3], 1],
    [[1, 4], 1],
  ]) {
    putTypeAt(fallback, target, type, locked);
    locked.push(target);
  }
  return fallback;
}

/**
 * 死局原位柔和洗牌：保持所有已消除空位不变，仅重排剩余占格点心，100% 保证洗牌后 legalPairs >= 1
 */
function reshuffleRemaining(grid, rng = mulberry32(20261225)) {
  validateGrid(grid);
  const positions = getOccupiedCells(grid);
  if (positions.length === 0) {
    return { attempts: 0, legalPairs: 0, constructive: false };
  }
  const values = positions.map(([r, c]) => grid[r][c]);
  const counts = Array(TYPE_COUNT).fill(0);
  values.forEach((v) => ++counts[v]);
  if (counts.some((n) => n % 2 !== 0)) {
    throw new Error("Remaining tile counts per pastry type must be even");
  }

  for (let attempt = 1; attempt <= 64; ++attempt) {
    shuffleInPlace(values, rng);
    positions.forEach(([r, c], i) => {
      grid[r][c] = values[i];
    });
    const n = legalPairsInternal(grid).length;
    if (n >= 1) return { attempts: attempt, legalPairs: n, constructive: false };
  }

  // 几何确定性构造兜底：寻找任意两个在当前占位拓扑下几何可连的槽位，放入同款剩余点心
  let targets = null;
  for (let i = 0; i < positions.length && !targets; ++i) {
    for (let j = i + 1; j < positions.length; ++j) {
      if (connectionInternal(grid, positions[i], positions[j], false)) {
        targets = [positions[i], positions[j]];
        break;
      }
    }
  }
  if (!targets) throw new Error("Geometric connection invariant violated");
  const type = counts.findIndex((n) => n >= 2);
  const locked = [];
  for (const t of targets) {
    putTypeAt(grid, t, type, locked);
    locked.push(t);
  }
  const finalPairs = legalPairsInternal(grid).length;
  return { attempts: 64, legalPairs: finalPairs, constructive: true };
}

/**
 * 一步前瞻启发式评估：优先打开内圈封锁走廊、扩大下一步可连配对数并保护同款剩余两枚的可连配对安全性
 */
function evaluatePairInternal(grid, pair) {
  const { a, b } = pair;
  const type = grid[a[0]][a[1]];
  let neighbors = 0;
  let depth = 0;
  for (const [r, c] of [a, b]) {
    for (const [dr, dc] of [
      [1, 0],
      [-1, 0],
      [0, 1],
      [0, -1],
    ]) {
      if (grid[r + dr][c + dc] >= 0) ++neighbors;
    }
    if (r >= 2 && r <= 5 && c >= 2 && c <= 7) ++depth;
  }

  grid[a[0]][a[1]] = EMPTY;
  grid[b[0]][b[1]] = EMPTY;
  try {
    const occupied = getOccupiedCells(grid);
    const next = legalPairsInternal(grid);
    const others = occupied.filter(([r, c]) => grid[r][c] === type);
    const safety =
      others.length === 0
        ? 8
        : others.length === 2 && connectionInternal(grid, others[0], others[1], true)
        ? 18
        : 0;
    return (
      6 * next.length +
      safety +
      3.5 * neighbors +
      2 * depth -
      (occupied.length > 0 && next.length === 0 ? 500 : 0)
    );
  } finally {
    grid[a[0]][a[1]] = type;
    grid[b[0]][b[1]] = type;
  }
}

function scorePair(grid, pair) {
  validateGrid(grid);
  if (!pair || !connectionInternal(grid, pair.a, pair.b, true)) {
    throw new Error("Pair is not legally connectable");
  }
  return evaluatePairInternal(grid, pair);
}

function chooseHeuristicPair(grid) {
  validateGrid(grid);
  let best = null;
  let bestVal = -Infinity;
  for (const pair of legalPairsInternal(grid)) {
    const val = evaluatePairInternal(grid, pair);
    if (val > bestVal) {
      bestVal = val;
      best = pair;
    }
  }
  return best;
}

function coinsForScore(score, completed = true) {
  if (!completed) return 10;
  const safe = Math.max(0, Number(score) || 0);
  return Math.max(12, Math.min(48, 12 + Math.floor((36 * safe) / 6800)));
}

function createGame(seed = 20261225) {
  const cleanSeed = (Number(seed) >>> 0) || 20261225;
  const rng = mulberry32(cleanSeed);
  return {
    seed: cleanSeed,
    rng,
    grid: createInitialGrid(rng),
    remainingTiles: TOTAL_TILES,
    reshuffles: 0,
    score: 0,
    combo: 0,
    matches: 0,
    misses: 0,
    hintRemaining: 1,
    elapsedSec: 0,
    coins: 0,
    won: false,
  };
}

function playMatch(game, a, b) {
  if (game.won) return { accepted: false, reason: "finished" };
  if (!isInteriorCell(a) || !isInteriorCell(b) || sameCoord(a, b)) {
    return { accepted: false, reason: "invalid_cell" };
  }
  const typeA = game.grid[a[0]][a[1]];
  const typeB = game.grid[b[0]][b[1]];
  if (typeA < 0 || typeB < 0) return { accepted: false, reason: "empty_cell" };
  if (typeA !== typeB) return { accepted: false, reason: "different_type" };

  const route = findConnection(game.grid, a, b);
  if (!route) {
    game.combo = 0;
    ++game.misses;
    return { accepted: false, reason: "path_blocked" };
  }

  const pairs = legalPairsInternal(game.grid);
  const values = pairs.map((p) => evaluatePairInternal(game.grid, p));
  const idx = pairs.findIndex(
    (p) => (sameCoord(p.a, a) && sameCoord(p.b, b)) || (sameCoord(p.a, b) && sameCoord(p.b, a))
  );
  const lo = Math.min(...values);
  const hi = Math.max(...values);
  const quality = hi === lo ? 1 : (values[Math.max(0, idx)] - lo) / (hi - lo);

  game.grid[a[0]][a[1]] = EMPTY;
  game.grid[b[0]][b[1]] = EMPTY;
  game.remainingTiles -= 2;
  ++game.matches;
  ++game.combo;

  const comboBonus = Math.min(game.combo - 1, 10) * 15;
  const points = 60 + Math.floor(190 * quality * quality) + comboBonus;
  game.score += points;

  let shuffleResult = null;
  if (game.remainingTiles > 0 && legalPairsInternal(game.grid).length === 0) {
    shuffleResult = reshuffleRemaining(game.grid, game.rng);
    ++game.reshuffles;
  }

  game.won = game.remainingTiles === 0;
  if (game.won) {
    game.coins = coinsForScore(game.score, true);
  }

  return {
    accepted: true,
    pastryType: typeA,
    turns: route.turns,
    path: route.path,
    points,
    quality: Number(quality.toFixed(3)),
    combo: game.combo,
    autoReshuffled: shuffleResult !== null,
    shuffleResult,
    remainingTiles: game.remainingTiles,
    won: game.won,
    coins: game.coins,
  };
}

module.exports = Object.assign(module.exports || {}, {
  ROWS,
  COLS,
  EMPTY,
  TYPE_COUNT,
  TOTAL_TILES,
  TOTAL_PAIRS,
  MATCH_SECONDS,
  PASTRY_CATALOG,
  PASTRY_COMPANIONS,
  mulberry32,
  validateGrid,
  cloneGrid,
  getOccupiedCells,
  findConnection,
  findAllLegalPairs,
  createInitialGrid,
  reshuffleRemaining,
  scorePair,
  chooseHeuristicPair,
  coinsForScore,
  createGame,
  playMatch
});
