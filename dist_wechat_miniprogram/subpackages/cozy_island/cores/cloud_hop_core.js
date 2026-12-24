"use strict";
/**
 * game_core.mjs
 * 《云端星光跳跳岛 paw_cloud_hop》确定性核心规则与双策略同源模拟器
 * - 浏览器运行态 (index.html) 与 Node.js 万局蒙特卡洛验平 (simulate_mc.mjs) 100% 共用同一状态机
 * - 严格实现 PAW-MG-M03 契约：
 *   * 5x5 浮空祥云棋盘，起点中心 (2,2)，初始 30 步云朵能量，总限时 50 秒（零坠崖死亡、零扣分）
 *   * 常亮 1 盏星光许愿灯（每次在距当前格曼哈顿距离 >= 3 处刷新，上限 8 盏满分收官）
 *   * 每次刷星同步在其余空格刷新 3 朵「顺风微风云」（踩中消耗微风并返还 +1 步能量）
 *   * 结算：摘星数 K in [0..8]，得分 S = 100 * K，K >= 5 通关
 *           coins = 5 + 3*K + (K >= 5 ? 6 : 0) [5..35]，fish = K >= 5 ? (K === 8 ? 2 : 1) : 0，
 *           loveDelta = 5 + 2*K [5..21]，K >= 5 解锁 "sticker_starlight_cloud_hop"
 */

const GAME_ID = "paw_cloud_hop";
const GAME_VERSION = "1.0.0";
const GAME_TITLE = "云端星光跳跳岛";
const STICKER_ID = "sticker_starlight_cloud_hop";

const GRID_SIZE = 5;
const INITIAL_ENERGY = 30;
const MAX_STARS = 8;
const BREEZES_PER_STAR = 3;
const MIN_STAR_MANHATTAN = 3;
const TOTAL_TIME_SEC = 50.0;

function mulberry32(seed) {
  let a = (Number(seed) >>> 0) || 42;
  return function next() {
    let t = (a += 0x6d2b79f5);
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function cellKey(r, c) {
  return r * GRID_SIZE + c;
}

function keyToCell(k) {
  return { r: Math.floor(k / GRID_SIZE), c: k % GRID_SIZE };
}

function manhattan(r1, c1, r2, c2) {
  return Math.abs(r1 - r2) + Math.abs(c1 - c2);
}

function getNeighbors(r, c) {
  const out = [];
  if (r > 0) out.push({ r: r - 1, c, dir: "up" });
  if (r + 1 < GRID_SIZE) out.push({ r: r + 1, c, dir: "down" });
  if (c > 0) out.push({ r, c: c - 1, dir: "left" });
  if (c + 1 < GRID_SIZE) out.push({ r, c: c + 1, dir: "right" });
  return out;
}

function computeSettlement(starsCollected, durationSec = 32.0, completed = true, resultId = "") {
  const K = Math.max(0, Math.min(MAX_STARS, Math.round(Number(starsCollected) || 0)));
  const score = 100 * K;
  const cleared = K >= 5;
  const coins = 5 + 3 * K + (cleared ? 6 : 0);
  const fish = K >= 5 ? (K === 8 ? 2 : 1) : 0;
  const loveDelta = 5 + 2 * K;
  const unlockedStickerId = cleared ? STICKER_ID : null;
  const out = {
    gameId: GAME_ID,
    starsCollected: K,
    cleared,
    score,
    coins,
    fish,
    loveDelta,
    unlockedStickerId,
    durationSec: Math.max(1, Number(Number(durationSec).toFixed(1))),
    completed: Boolean(completed),
  };
  if (resultId) out.resultId = resultId;
  return out;
}

class CloudHopSession {
  constructor(seed = 42) {
    this.reset(seed);
  }

  reset(seed = 42) {
    this.seed = Number(seed) >>> 0;
    this.rng = mulberry32(this.seed);
    this.playerR = 2;
    this.playerC = 2;
    this.energy = INITIAL_ENERGY;
    this.starsCollected = 0;
    this.breezesUsed = 0;
    this.stepsTaken = 0;
    this.timeLeftSec = TOTAL_TIME_SEC;
    this.elapsedSec = 0;
    this.finished = false;
    this.finishReason = "";
    this.starR = 0;
    this.starC = 0;
    this.breezeKeys = new Set();
    this._spawnStarAndBreezes();
    return this;
  }

  _spawnStarAndBreezes() {
    const starCandidates = [];
    for (let r = 0; r < GRID_SIZE; r++) {
      for (let c = 0; c < GRID_SIZE; c++) {
        if (manhattan(this.playerR, this.playerC, r, c) >= MIN_STAR_MANHATTAN) {
          starCandidates.push({ r, c });
        }
      }
    }
    const chosenStar = starCandidates[Math.floor(this.rng() * starCandidates.length)];
    this.starR = chosenStar.r;
    this.starC = chosenStar.c;

    // 从除玩家当前格与星灯格之外的 23 个云朵格中无放回抽取 3 朵顺风微风云
    const breezePool = [];
    for (let r = 0; r < GRID_SIZE; r++) {
      for (let c = 0; c < GRID_SIZE; c++) {
        if ((r === this.playerR && c === this.playerC) || (r === this.starR && c === this.starC)) {
          continue;
        }
        breezePool.push(cellKey(r, c));
      }
    }
    for (let i = breezePool.length - 1; i > 0; i--) {
      const j = Math.floor(this.rng() * (i + 1));
      const tmp = breezePool[i];
      breezePool[i] = breezePool[j];
      breezePool[j] = tmp;
    }
    this.breezeKeys = new Set(breezePool.slice(0, BREEZES_PER_STAR));
  }

  hasBreeze(r, c) {
    return this.breezeKeys.has(cellKey(r, c));
  }

  canMoveTo(nr, nc) {
    if (this.finished || this.energy <= 0 || this.timeLeftSec <= 0) return false;
    if (nr < 0 || nr >= GRID_SIZE || nc < 0 || nc >= GRID_SIZE) return false;
    return manhattan(this.playerR, this.playerC, nr, nc) === 1;
  }

  stepTo(nr, nc) {
    if (!this.canMoveTo(nr, nc)) {
      return { accepted: false };
    }
    const fromR = this.playerR;
    const fromC = this.playerC;
    this.playerR = nr;
    this.playerC = nc;
    this.energy -= 1;
    this.stepsTaken += 1;

    let gotBreeze = false;
    const k = cellKey(nr, nc);
    if (this.breezeKeys.has(k)) {
      this.breezeKeys.delete(k);
      this.energy += 1;
      this.breezesUsed += 1;
      gotBreeze = true;
    }

    let gotStar = false;
    if (nr === this.starR && nc === this.starC) {
      gotStar = true;
      this.starsCollected += 1;
      if (this.starsCollected >= MAX_STARS) {
        this.breezeKeys.clear();
        this.finished = true;
        this.finishReason = "all_stars";
      } else {
        this._spawnStarAndBreezes();
      }
    }

    if (!this.finished && this.energy <= 0) {
      this.finished = true;
      this.finishReason = "out_of_energy";
    }

    return {
      accepted: true,
      from: { r: fromR, c: fromC },
      to: { r: nr, c: nc },
      gotBreeze,
      gotStar,
      starsCollected: this.starsCollected,
      energy: this.energy,
      finished: this.finished,
      finishReason: this.finishReason,
    };
  }

  stepDirection(dir) {
    const delta = {
      up: [-1, 0],
      down: [1, 0],
      left: [0, -1],
      right: [0, 1],
    }[dir];
    if (!delta) return { accepted: false };
    return this.stepTo(this.playerR + delta[0], this.playerC + delta[1]);
  }

  tickTimer(dtSec) {
    if (this.finished) return false;
    this.elapsedSec += dtSec;
    this.timeLeftSec = Math.max(0, this.timeLeftSec - dtSec);
    if (this.timeLeftSec <= 0) {
      this.finished = true;
      this.finishReason = "time_up";
      return true;
    }
    return false;
  }

  getSettlement(completed = true, resultId = "") {
    return computeSettlement(this.starsCollected, Math.max(8, this.elapsedSec), completed, resultId);
  }
}

/**
 * 计算顺风最短路径的下一步（在所有曼哈顿最短路径中用 DP 挑选顺路可踩最多顺风微风云的邻格）
 */
function chooseTailwindShortestStep(session, tieRng = Math.random) {
  const sr = session.starR;
  const sc = session.starC;
  const pr = session.playerR;
  const pc = session.playerC;

  const memo = new Map();
  function maxBreezesToStar(r, c) {
    if (r === sr && c === sc) return 0;
    const key = cellKey(r, c);
    if (memo.has(key)) return memo.get(key);
    const curDist = manhattan(r, c, sr, sc);
    let best = -1;
    for (const nb of getNeighbors(r, c)) {
      if (manhattan(nb.r, nb.c, sr, sc) === curDist - 1) {
        const gain = (session.hasBreeze(nb.r, nb.c) ? 1 : 0) + maxBreezesToStar(nb.r, nb.c);
        if (gain > best) best = gain;
      }
    }
    memo.set(key, best);
    return best;
  }

  const curDist = manhattan(pr, pc, sr, sc);
  let bestVal = -1;
  let bestCands = [];
  for (const nb of getNeighbors(pr, pc)) {
    if (manhattan(nb.r, nb.c, sr, sc) === curDist - 1) {
      const val = (session.hasBreeze(nb.r, nb.c) ? 1 : 0) + maxBreezesToStar(nb.r, nb.c);
      if (val > bestVal) {
        bestVal = val;
        bestCands = [nb];
      } else if (val === bestVal) {
        bestCands.push(nb);
      }
    }
  }
  return bestCands[Math.floor(tieRng() * bestCands.length)];
}

/**
 * 同源单局推演（供万局蒙特卡洛与无头浏览器 100 组共享种子一致性校验调用）
 * @param {number} seed - 局种子
 * @param {"random"|"tailwind_bfs"} policy - "random": 均匀随机走合法邻格; "tailwind_bfs": 顺风最短路径寻路
 */
function simulateSingleGame(seed, policy = "tailwind_bfs") {
  const session = new CloudHopSession(seed);
  const policyRng = mulberry32(((Number(seed) >>> 0) ^ 0x85ebca6b) >>> 0);
  let guard = 0;

  while (!session.finished && guard < 200) {
    guard += 1;
    let target = null;
    if (policy === "random") {
      const nbs = getNeighbors(session.playerR, session.playerC);
      target = nbs[Math.floor(policyRng() * nbs.length)];
    } else {
      target = chooseTailwindShortestStep(session, policyRng);
    }
    if (!target) break;
    session.stepTo(target.r, target.c);
  }

  session.elapsedSec = Math.min(TOTAL_TIME_SEC, Number((session.stepsTaken * 0.95 + 4.0).toFixed(1)));
  return {
    seed: session.seed,
    policy,
    stepsTaken: session.stepsTaken,
    breezesUsed: session.breezesUsed,
    ...session.getSettlement(true),
  };
}

module.exports = Object.assign(module.exports || {}, {
  GAME_ID,
  GAME_VERSION,
  GAME_TITLE,
  STICKER_ID,
  GRID_SIZE,
  INITIAL_ENERGY,
  MAX_STARS,
  BREEZES_PER_STAR,
  MIN_STAR_MANHATTAN,
  TOTAL_TIME_SEC,
  mulberry32,
  cellKey,
  keyToCell,
  manhattan,
  getNeighbors,
  computeSettlement,
  CloudHopSession,
  chooseTailwindShortestStep,
  simulateSingleGame
});
