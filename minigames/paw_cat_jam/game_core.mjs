// game_core.mjs
// 《萌爪巷口·猫车华容道 paw_cat_jam》6x6 街巷滑块核心引擎与确定性 BFS 最短路径求解器
import { CATJAM_LEVELS } from "./levels_data.mjs";

export { CATJAM_LEVELS } from "./levels_data.mjs";

export const GAME_ID = "paw_cat_jam";
export const GRID_SIZE = 6;
export const EXIT_ROW = 2;

function clone(value) {
  return JSON.parse(JSON.stringify(value));
}

function isRecord(value) {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

function same(a, b) {
  if (a === b) return true;
  if (a === null || b === null || typeof a !== typeof b) return false;
  if (typeof a !== "object") return false;
  if (Array.isArray(a) !== Array.isArray(b)) return false;
  const ka = Object.keys(a).sort();
  const kb = Object.keys(b).sort();
  if (ka.length !== kb.length) return false;
  for (let i = 0; i < ka.length; i++) {
    if (ka[i] !== kb[i] || !same(a[ka[i]], b[kb[i]])) return false;
  }
  return true;
}

function nonnegativeInteger(value) {
  return Number.isSafeInteger(value) && value >= 0;
}

export const CATJAM_TIERS = Object.freeze({
  easy: Object.freeze({
    id: "easy",
    label: "入门街巷",
    stepRange: "5-8步",
  }),
  medium: Object.freeze({
    id: "medium",
    label: "进阶街巷",
    stepRange: "9-13步",
  }),
  hard: Object.freeze({
    id: "hard",
    label: "巧思街巷",
    stepRange: "14-20步",
  }),
  daily: Object.freeze({
    id: "daily",
    label: "今日挑战",
    stepRange: "每日新题",
  }),
});

export const CATJAM_COMPANIONS = Object.freeze({
  whale: Object.freeze({
    id: "whale",
    name: "汐汐",
    title: "温柔海风街巷领航员",
    avatarFile: "./assets/avatar_whale.png",
    welcomeLines: [
      "把红草莓猫巴士向右滑出第3行猫耳拱门吧，像海浪一样慢慢理顺~",
      "不赶时间零惩罚，单辆车顺向滑一次记1步，随时可以撤回哦~",
      "先看看哪辆竖着的小车挡住了第3行车道，轻轻挪开它就好啦~",
    ],
    slideLines: [
      "啵~ 轻轻挪一下，暖阳石板街巷又宽敞了一点！",
      "这一步很稳呀，离右侧猫耳拱门更近一步啦~",
      "小猫司机们都在摇尾巴耐心等路呢~",
      "顺着空位腾挪，路线渐渐清晰起来咯！",
    ],
    hintLines: [
      "我用海浪雷达算好最短一步啦，跟着绿虚线框滑过去试试~",
      "先把挡路的小车让一让，后面的出口就豁然开朗啦！",
    ],
    undoLines: [
      "轻轻退回上一步~ 换个顺序推推看说不定更省步数哦！",
      "撤回好啦，不扣分不限次数，放心尝试新路线吧~",
    ],
    win3StarLines: [
      "哇！一步不差达成最短路径三星满贯，草莓猫巴士准点出巷啦！",
      "每一步腾挪都严丝合缝，汐汐为你鼓掌欢呼~",
      "三颗闪亮小金星收入囊中，观察力太惊艳啦！",
    ],
    win2StarLines: [
      "猫耳拱门小金铃响起来啦，草莓猫巴士顺顺当当出巷咯！",
      "多绕两步也顺路欣赏了街巷风景，二星佳绩很棒哟~",
      "配合默契平安到站！想冲三星随时可以重刷一轮~",
    ],
    win1StarLines: [
      "顺利驶出猫耳拱门就是最棒的好消息，辛苦啦！",
      "耐心挪开重重街巷堵车，这份坚持值得热茶与小鱼干奖励~",
      "每一次尝试都算数，草莓猫巴士安全到家咯！",
    ],
  }),
  cat: Object.freeze({
    id: "cat",
    name: "奶橘",
    title: "巷口草莓巴士小站长",
    avatarFile: "./assets/avatar_cat.png",
    welcomeLines: [
      "喵呜~ 帮第3行的红草莓猫巴士挪开挡路小车，一路向右滑出拱门吧！",
      "拖拽或轻点小车都能顺向滑动，卡壳了点『最优提示』我来指路~",
      "330道街巷谜题等咱们慢慢解，先瞄准挡在车头前的竖车下手吧！",
    ],
    slideLines: [
      "喵~ 漂亮的腾挪！街巷豁口一下子打开啦~",
      "叮铃铃~ 小猫餐车乖乖让出车道咯！",
      "干脆利落的一滑，继续保持这个节奏~",
      "横车左右滑、竖车上下滑，出口就在正前方！",
    ],
    hintLines: [
      "喵呜参谋就位！按最短路线，先把高亮小车滑到绿框位置吧~",
      "找到破局关键手啦，腾出这格就能连环解套咯！",
    ],
    undoLines: [
      "喵~ 已帮你倒车退回上一步，咱们换条更巧的路线！",
      "无限次免费倒车撤回，怎么试都没压力~",
    ],
    win3StarLines: [
      "喵呜满分！用最少步数一把通关，巷口最佳调度员非你莫属！",
      "太丝滑啦！草莓猫巴士连刹车都没踩就冲出猫耳拱门咯~",
      "三星金章闪闪发亮，连长长烘焙电车都被你安排得明明白白！",
    ],
    win2StarLines: [
      "叮铃铃出巷成功！草莓猫巴士摇着耳朵向你道谢啦~",
      "稳稳拿下二星通关，离最短纪录只差一两步哟！",
      "街巷疏通完毕，奖励热乎乎的萌爪币与小鱼干~",
    ],
    win1StarLines: [
      "耶！九曲十八弯也挡不住你，草莓猫巴士顺利出巷啦！",
      "慢慢摸索解开复杂街巷最有成就感，快来领暖心奖励吧~",
      "平安出巷一星达成！喝口奶茶歇一歇再战下一关~",
    ],
  }),
  fox: Object.freeze({
    id: "fox",
    name: "雪团",
    title: "巧思街巷路线规划师",
    avatarFile: "./assets/avatar_fox.png",
    welcomeLines: [
      "街巷如棋局，先从出口倒推哪辆长车锁住了第3行要道吧~",
      "一步滑到底也只算1步哦，善用长距离滑行能省下不少步数~",
      "今日巷口也有专属新题，陪你静心解开每一处连锁机关。",
    ],
    slideLines: [
      "腾笼换鸟，这一手为长车留出了恰到好处的转身位。",
      "脉络渐明，关键阻挡已经松动啦~",
      "轻盈一滑，整条石板巷的气口都活起来了。",
      "不急不躁，再挪开最后一重屏障就能直通拱门。",
    ],
    hintLines: [
      "雪团已推演完最短路径，先挪动这辆关键车即可破阵~",
      "此处正是连锁锁扣所在，滑至绿框位便能迎刃而解。",
    ],
    undoLines: [
      "回溯一步重新审视全局，往往能一眼看穿捷径~",
      "已平稳退回上一手，尽情推演你的最优解吧。",
    ],
    win3StarLines: [
      "妙手天成！与最短路径求解器步数分毫不差，三星实至名归！",
      "一眼洞穿连锁关键，草莓猫巴士优雅驶出拱门~",
      "行云流水般的三星完美解，雪团由衷佩服！",
    ],
    win2StarLines: [
      "章法井然，猫巴士顺畅驶过暖砖拱门，二星佳绩达成~",
      "思路非常清晰，若再省下一两处往返便是完美三星啦！",
      "街巷恢复畅通，收下这份暖阳下午茶谢礼吧~",
    ],
    win1StarLines: [
      "百转千回终出巷！能解开重重交错本就是了不起的巧思~",
      "不疾不徐圆满破局，雪团为你备好了暖茶与小鱼干。",
      "顺利通关！熟悉了车辆联动规律，下一关定会更从容~",
    ],
  }),
});

const LEVELS_BY_ID = new Map(CATJAM_LEVELS.map((level) => [level.id, level]));
const TIER_LISTS = new Map(
  ["easy", "medium", "hard"].map((tier) => [
    tier,
    CATJAM_LEVELS.filter((level) => level.tier === tier),
  ])
);

export function getLevelsByTier(tier) {
  return (TIER_LISTS.get(tier) || []).slice();
}

function parseDateKey(dateStr) {
  if (typeof dateStr !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(dateStr)) {
    return null;
  }
  const year = Number(dateStr.slice(0, 4));
  const month = Number(dateStr.slice(5, 7));
  const day = Number(dateStr.slice(8, 10));
  if (year < 1 || month < 1 || month > 12 || day < 1 || day > 31) {
    return null;
  }
  const date = new Date(0);
  date.setUTCHours(0, 0, 0, 0);
  date.setUTCFullYear(year, month - 1, day);
  if (
    date.getUTCFullYear() !== year ||
    date.getUTCMonth() !== month - 1 ||
    date.getUTCDate() !== day
  ) {
    return null;
  }
  return date.getTime();
}

const DAILY_EPOCH = Date.UTC(2026, 0, 1);
const DAILY_POOL = Object.freeze([
  ...getLevelsByTier("medium").slice(0, 90),
  ...getLevelsByTier("hard").slice(0, 90),
]);

export function getDailyLevelInfo(dateStr) {
  const timestamp = parseDateKey(dateStr);
  if (timestamp === null) {
    throw new TypeError("dateStr must be a valid YYYY-MM-DD date");
  }
  if (DAILY_POOL.length !== 180) {
    throw new Error("Daily selection requires 180 distinct formal levels");
  }
  const dayOffset = Math.floor((timestamp - DAILY_EPOCH) / 86400000);
  const position =
    ((dayOffset % DAILY_POOL.length) + DAILY_POOL.length) % DAILY_POOL.length;
  return {
    dateKey: dateStr,
    level: DAILY_POOL[position],
    dailyNumber: dayOffset + 1,
  };
}

function expectedKind(direction, length, id) {
  if (id === 0) return "hero";
  if (direction === "H") return length === 2 ? "car2h" : "truck3h";
  return length === 2 ? "car2v" : "truck3v";
}

function validateVehicles(vehicles) {
  if (!Array.isArray(vehicles) || vehicles.length < 1 || vehicles.length > 13) {
    throw new TypeError("Expected between one and thirteen vehicles");
  }
  const occupied = new Uint8Array(36);

  for (let id = 0; id < vehicles.length; id++) {
    const car = vehicles[id];
    if (
      !isRecord(car) ||
      car.id !== id ||
      !Number.isInteger(car.id) ||
      !["H", "V"].includes(car.dir) ||
      ![2, 3].includes(car.len) ||
      !Number.isInteger(car.row) ||
      !Number.isInteger(car.col) ||
      car.kind !== expectedKind(car.dir, car.len, id)
    ) {
      throw new TypeError("Invalid vehicle descriptor");
    }

    if (
      id === 0 &&
      (car.dir !== "H" || car.len !== 2 || car.row !== EXIT_ROW)
    ) {
      throw new TypeError("Invalid hero descriptor");
    }
    if (id !== 0 && car.dir === "H" && car.row === EXIT_ROW) {
      throw new TypeError("Horizontal obstacle on exit row");
    }

    for (let offset = 0; offset < car.len; offset++) {
      const row = car.row + (car.dir === "V" ? offset : 0);
      const col = car.col + (car.dir === "H" ? offset : 0);
      if (row < 0 || row >= 6 || col < 0 || col >= 6) {
        throw new RangeError("Vehicle is outside the board");
      }
      const cell = row * 6 + col;
      if (occupied[cell]) throw new Error("Vehicle collision");
      occupied[cell] = 1;
    }
  }
}

export function createGameFromLevel(level, options = {}) {
  if (
    !isRecord(level) ||
    typeof level.id !== "string" ||
    !nonnegativeInteger(level.index) ||
    !["easy", "medium", "hard"].includes(level.tier) ||
    !nonnegativeInteger(level.optimalMoves)
  ) {
    throw new TypeError("Invalid level descriptor");
  }
  if (!isRecord(options)) throw new TypeError("Invalid game options");

  validateVehicles(level.vehicles);
  if (level.vehicles[0].col > 3) {
    throw new Error("A new level must not already be complete");
  }

  return {
    gameId: GAME_ID,
    levelId: level.id,
    levelIndex: level.index,
    tier: level.tier,
    mode: options.mode || level.tier,
    dateKey: options.dateKey || null,
    optimalMoves: level.optimalMoves,
    initialVehicles: clone(level.vehicles),
    vehicles: clone(level.vehicles),
    movesCount: 0,
    moveHistory: [],
    usedHintCount: 0,
    finished: false,
    stars: 0,
  };
}

export function getVehicleBounds(game, vehicleId) {
  if (!game || !Array.isArray(game.vehicles) || !Number.isInteger(vehicleId)) {
    return null;
  }

  const car = game.vehicles.find((item) => item.id === vehicleId);
  if (!car) return null;

  const horizontal = car.dir === "H";
  const curPos = horizontal ? car.col : car.row;
  const occupied = new Uint8Array(36);

  for (const other of game.vehicles) {
    if (other.id === vehicleId) continue;
    for (let offset = 0; offset < other.len; offset++) {
      const row = other.row + (other.dir === "V" ? offset : 0);
      const col = other.col + (other.dir === "H" ? offset : 0);
      occupied[row * 6 + col] = 1;
    }
  }

  function clear(position) {
    for (let offset = 0; offset < car.len; offset++) {
      const row = horizontal ? car.row : position + offset;
      const col = horizontal ? position + offset : car.col;
      if (occupied[row * 6 + col]) return false;
    }
    return true;
  }

  let minPos = curPos;
  let maxPos = curPos;
  while (minPos > 0 && clear(minPos - 1)) minPos--;
  while (maxPos < GRID_SIZE - car.len && clear(maxPos + 1)) maxPos++;

  return {
    minPos,
    maxPos,
    curPos,
    dir: car.dir,
    len: car.len,
  };
}

function starCount(movesCount, optimalMoves) {
  return movesCount <= optimalMoves
    ? 3
    : movesCount <= optimalMoves + 3
    ? 2
    : 1;
}

export function applySlideMove(game, vehicleId, targetPos) {
  if (!game || game.finished) {
    return { ok: false, reason: "当前不能继续滑动。" };
  }
  if (!Number.isInteger(vehicleId)) {
    return { ok: false, reason: "没有找到这辆小车。" };
  }
  if (!Number.isInteger(targetPos)) {
    return { ok: false, reason: "请把小车停在完整的格子上。" };
  }

  const bounds = getVehicleBounds(game, vehicleId);
  if (!bounds) return { ok: false, reason: "没有找到这辆小车。" };
  if (targetPos < bounds.minPos || targetPos > bounds.maxPos) {
    return { ok: false, reason: "这条路暂时还没有让开。" };
  }
  if (targetPos === bounds.curPos) {
    return { ok: false, reason: "小车还在原来的位置。" };
  }

  const car = game.vehicles.find((item) => item.id === vehicleId);
  const fromPos = bounds.curPos;
  car[bounds.dir === "H" ? "col" : "row"] = targetPos;
  game.moveHistory.push({ vehicleId, fromPos, toPos: targetPos });
  game.movesCount += 1;

  const hero = game.vehicles.find((item) => item.id === 0);
  if (hero && hero.row === EXIT_ROW && hero.col === 4) {
    game.finished = true;
    game.stars = starCount(game.movesCount, game.optimalMoves);
  }

  return {
    ok: true,
    vehicleId,
    fromPos,
    toPos: targetPos,
    movesCount: game.movesCount,
    finished: game.finished,
    stars: game.stars,
  };
}

export function undoMove(game) {
  if (
    !game ||
    game.finished ||
    !Array.isArray(game.moveHistory) ||
    game.moveHistory.length === 0
  ) {
    return { ok: false, reason: "现在没有可以退回的一步。" };
  }

  const last = game.moveHistory[game.moveHistory.length - 1];
  const car = game.vehicles.find((item) => item.id === last.vehicleId);
  if (!car) return { ok: false, reason: "没有找到需要退回的小车。" };

  game.moveHistory.pop();
  car[car.dir === "H" ? "col" : "row"] = last.fromPos;
  game.movesCount = game.moveHistory.length;
  return { ok: true, undone: last };
}

export function resetLevel(game) {
  game.vehicles = clone(game.initialVehicles);
  game.moveHistory = [];
  game.movesCount = 0;
  game.finished = false;
  game.stars = 0;
  return { ok: true };
}

function makeSolverModel(vehicles) {
  const n = vehicles.length;
  const powers = [];
  const limits = [];
  const lowMasks = [];
  const highMasks = [];
  let initial = 0;

  for (let id = 0; id < n; id++) {
    const car = vehicles[id];
    const power = 8 ** id;
    powers.push(power);
    limits.push(6 - car.len);
    const pos = car.dir === "H" ? car.col : car.row;
    initial += pos * power;

    const lows = [];
    const highs = [];
    for (let p = 0; p <= 6 - car.len; p++) {
      let low = 0;
      let high = 0;
      for (let offset = 0; offset < car.len; offset++) {
        const row = car.dir === "H" ? car.row : p + offset;
        const col = car.dir === "H" ? p + offset : car.col;
        const cell = row * 6 + col;
        if (cell < 18) low |= 1 << cell;
        else high |= 1 << (cell - 18);
      }
      lows.push(low);
      highs.push(high);
    }
    lowMasks.push(lows);
    highMasks.push(highs);
  }

  return { n, powers, limits, lowMasks, highMasks, initial };
}

export function solveBfsShortestPath(vehicles) {
  validateVehicles(vehicles);
  const model = makeSolverModel(vehicles);
  const { n, powers, limits, lowMasks, highMasks, initial } = model;

  if (initial % 8 === 4) {
    return { solvable: true, optimalMoves: 0, path: [] };
  }

  const visited = new Map([[initial, 0]]);
  const states = [initial];
  const parents = [-1];
  const movedIds = [-1];
  const sources = [-1];
  const targets = [-1];
  const positions = new Array(n);

  function finish(index) {
    const path = [];
    let cur = index;
    while (parents[cur] !== -1) {
      path.push({
        vehicleId: movedIds[cur],
        fromPos: sources[cur],
        toPos: targets[cur],
      });
      cur = parents[cur];
    }
    path.reverse();
    return {
      solvable: true,
      optimalMoves: path.length,
      path,
    };
  }

  for (let head = 0; head < states.length; head++) {
    const state = states[head];
    let occupiedLow = 0;
    let occupiedHigh = 0;

    for (let id = 0; id < n; id++) {
      const p = Math.floor(state / powers[id]) % 8;
      positions[id] = p;
      occupiedLow |= lowMasks[id][p];
      occupiedHigh |= highMasks[id][p];
    }

    for (let id = 0; id < n; id++) {
      const current = positions[id];
      const otherLow = occupiedLow ^ lowMasks[id][current];
      const otherHigh = occupiedHigh ^ highMasks[id][current];

      let minPos = current;
      let maxPos = current;

      while (
        minPos > 0 &&
        (lowMasks[id][minPos - 1] & otherLow) === 0 &&
        (highMasks[id][minPos - 1] & otherHigh) === 0
      ) {
        minPos--;
      }
      while (
        maxPos < limits[id] &&
        (lowMasks[id][maxPos + 1] & otherLow) === 0 &&
        (highMasks[id][maxPos + 1] & otherHigh) === 0
      ) {
        maxPos++;
      }

      for (let target = minPos; target <= maxPos; target++) {
        if (target === current) continue;
        const next = state + (target - current) * powers[id];
        if (visited.has(next)) continue;

        const index = states.length;
        visited.set(next, index);
        states.push(next);
        parents.push(head);
        movedIds.push(id);
        sources.push(current);
        targets.push(target);

        if (next % 8 === 4) return finish(index);
      }
    }
  }

  return {
    solvable: false,
    optimalMoves: -1,
    path: [],
  };
}

export function getBfsHint(game) {
  if (!game || game.finished) return null;
  const result = solveBfsShortestPath(game.vehicles);
  if (!result.solvable || result.path.length === 0) return null;

  const first = result.path[0];
  const car = game.vehicles.find((item) => item.id === first.vehicleId);
  let reason;

  if (first.vehicleId === 0 && first.toPos === 4) {
    reason = "出口已畅通！把红草莓猫巴士一路向右滑出拱门吧~";
  } else {
    const forward = first.toPos > first.fromPos;
    const direction =
      car.dir === "H" ? (forward ? "右" : "左") : forward ? "下" : "上";
    const distance = Math.abs(first.toPos - first.fromPos);
    const name =
      car.id === 0
        ? "红草莓猫巴士"
        : `第${car.id}号${car.len === 3 ? "长长猫车" : "小猫车"}`;
    reason = `先把${name}向${direction}滑${distance}格，给街巷腾出空间吧~`;
  }

  return {
    vehicleId: first.vehicleId,
    fromPos: first.fromPos,
    toPos: first.toPos,
    remainingMoves: result.optimalMoves,
    reason,
  };
}

const SAVE_REQUIRED_KEYS = Object.freeze([
  "gameId",
  "levelId",
  "levelIndex",
  "tier",
  "mode",
  "dateKey",
  "optimalMoves",
  "initialVehicles",
  "vehicles",
  "movesCount",
  "moveHistory",
  "finished",
  "stars",
]);

const SAVE_ALLOWED_KEYS = new Set([
  ...SAVE_REQUIRED_KEYS,
  "usedHintCount",
  "elapsedSec",
]);

function validSavedMode(saved, level) {
  if (saved.mode === level.tier) return saved.dateKey === null;
  if (saved.mode !== "daily" || parseDateKey(saved.dateKey) === null) {
    return false;
  }
  return getDailyLevelInfo(saved.dateKey).level.id === level.id;
}

export function restoreGameFromSave(saved) {
  try {
    if (!isRecord(saved)) return null;

    for (const key of SAVE_REQUIRED_KEYS) {
      if (!Object.prototype.hasOwnProperty.call(saved, key)) return null;
    }
    for (const key of Object.keys(saved)) {
      if (!SAVE_ALLOWED_KEYS.has(key)) return null;
    }

    if (saved.gameId !== GAME_ID || typeof saved.levelId !== "string") {
      return null;
    }
    const level = LEVELS_BY_ID.get(saved.levelId);
    if (!level) return null;

    if (
      saved.levelIndex !== level.index ||
      saved.tier !== level.tier ||
      saved.optimalMoves !== level.optimalMoves ||
      !same(saved.initialVehicles, level.vehicles) ||
      !validSavedMode(saved, level)
    ) {
      return null;
    }

    if (
      !Array.isArray(saved.moveHistory) ||
      !nonnegativeInteger(saved.movesCount) ||
      saved.movesCount !== saved.moveHistory.length ||
      typeof saved.finished !== "boolean" ||
      !Number.isInteger(saved.stars) ||
      saved.stars < 0 ||
      saved.stars > 3
    ) {
      return null;
    }

    const hasHints = Object.prototype.hasOwnProperty.call(
      saved,
      "usedHintCount"
    );
    const hasElapsed = Object.prototype.hasOwnProperty.call(
      saved,
      "elapsedSec"
    );
    if (hasHints && !nonnegativeInteger(saved.usedHintCount)) return null;
    if (hasElapsed && !nonnegativeInteger(saved.elapsedSec)) return null;

    validateVehicles(saved.vehicles);

    const replay = createGameFromLevel(level, {
      mode: saved.mode,
      dateKey: saved.dateKey,
    });

    for (const move of saved.moveHistory) {
      if (
        !isRecord(move) ||
        Object.keys(move).length !== 3 ||
        !Object.prototype.hasOwnProperty.call(move, "vehicleId") ||
        !Object.prototype.hasOwnProperty.call(move, "fromPos") ||
        !Object.prototype.hasOwnProperty.call(move, "toPos") ||
        !Number.isInteger(move.vehicleId) ||
        !Number.isInteger(move.fromPos) ||
        !Number.isInteger(move.toPos)
      ) {
        return null;
      }

      const bounds = getVehicleBounds(replay, move.vehicleId);
      if (!bounds || bounds.curPos !== move.fromPos) return null;
      const result = applySlideMove(replay, move.vehicleId, move.toPos);
      if (!result.ok) return null;
    }

    if (
      !same(replay.vehicles, saved.vehicles) ||
      !same(replay.moveHistory, saved.moveHistory) ||
      replay.movesCount !== saved.movesCount ||
      replay.finished !== saved.finished ||
      replay.stars !== saved.stars
    ) {
      return null;
    }

    replay.usedHintCount = hasHints ? saved.usedHintCount : 0;
    if (hasElapsed) replay.elapsedSec = saved.elapsedSec;
    return clone(replay);
  } catch {
    return null;
  }
}

export function coinsForCatJamRun(game) {
  if (!game || !game.finished) return 14;

  const base = { easy: 30, medium: 38, hard: 46 }[game.tier] ?? 30;
  const adjustment = game.stars === 3 ? 2 : game.stars === 2 ? -4 : -10;
  let amount = base + adjustment;

  if (game.usedHintCount === 0 && game.stars === 3) {
    amount = Math.min(48, amount);
  }
  return Math.max(16, Math.min(48, amount));
}
