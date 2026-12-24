"use strict";
/**
 * game_core.mjs
 * 《萌爪森林·翻转棋 paw_reversi》6x6 确定性核心规则、三档萌娘性格 AI 与万局蒙特卡洛同源模拟器
 * - 严格遵守 PAW-MG-C01 契约：
 *   * 6x6 棋盘，玩家执 1（🐾 奶油橘粉猫爪肉垫棋，先手），萌娘 AI 执 -1（🫧 海蓝星光水滴棋）
 *   * 无倒计时催促压力；一方无合法步自动跳过，双方无步终局数子判胜负；支持 1 步或多步悔棋
 *   * 三档萌娘陪玩 AI：
 *     - whale (🐳 汐汐 · 温柔入门档)：呆萌直觉派，礼让四角、偏好小翻子，新手随机落子胜率 >= 50%
 *     - cat   (🐱 奶橘 · 贪吃进阶档)：贪心多翻子，位置启发式玩家胜率比随机玩家高出 >= 25 个百分点且 >= 70%
 *     - fox   (🦊 雪团 · 深思高手档)：四角位置权重 + 3 层 Alpha-Beta Minimax 前瞻搜索
 *   * 零涉赌治愈结算：coins 8..42（惜败 8..14 保底安慰币，平局 22，获胜 28..42），fish = 获胜 ? 2 : 1，
 *     loveDelta = 获胜 ? 16 : (平局 ? 12 : 8)，赢棋解锁 "sticker_paw_forest_reversi"，携带唯一 resultId
 */

const GAME_ID = "paw_reversi";
const GAME_VERSION = "1.0.0";
const GAME_TITLE = "萌爪森林·翻转棋";
const STICKER_ID = "sticker_paw_forest_reversi";

const BOARD_SIZE = 6;
const EMPTY = 0;
const PLAYER = 1;
const AI = -1;

const DIRS = [
  [-1, -1], [-1, 0], [-1, 1],
  [0, -1],           [0, 1],
  [1, -1],  [1, 0],  [1, 1],
];

// 6x6 翻转棋经典位置启发式权重矩阵（四角 +120，角邻 X-square -48，角边 C-square -20，中边 +16）
const POS_WEIGHTS_6X6 = [
  [120, -20,  16,  16, -20, 120],
  [-20, -48,  -4,  -4, -48, -20],
  [ 16,  -4,   6,   6,  -4,  16],
  [ 16,  -4,   6,   6,  -4,  16],
  [-20, -48,  -4,  -4, -48, -20],
  [120, -20,  16,  16, -20, 120],
];

function mulberry32(seed) {
  let a = (Number(seed) >>> 0) || 42;
  return function next() {
    let t = (a += 0x6d2b79f5);
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function createInitialBoard() {
  const b = Array.from({ length: BOARD_SIZE }, () => Array(BOARD_SIZE).fill(EMPTY));
  b[2][2] = AI;
  b[2][3] = PLAYER;
  b[3][2] = PLAYER;
  b[3][3] = AI;
  return b;
}

function cloneBoard(board) {
  return board.map((row) => row.slice());
}

function getFlipsForMove(board, r, c, side) {
  if (r < 0 || r >= BOARD_SIZE || c < 0 || c >= BOARD_SIZE || board[r][c] !== EMPTY) {
    return [];
  }
  const opp = -side;
  const allFlips = [];
  for (const [dr, dc] of DIRS) {
    const line = [];
    let nr = r + dr;
    let nc = c + dc;
    while (nr >= 0 && nr < BOARD_SIZE && nc >= 0 && nc < BOARD_SIZE && board[nr][nc] === opp) {
      line.push([nr, nc]);
      nr += dr;
      nc += dc;
    }
    if (line.length > 0 && nr >= 0 && nr < BOARD_SIZE && nc >= 0 && nc < BOARD_SIZE && board[nr][nc] === side) {
      for (const cell of line) allFlips.push(cell);
    }
  }
  return allFlips;
}

function getLegalMoves(board, side) {
  const moves = [];
  for (let r = 0; r < BOARD_SIZE; r++) {
    for (let c = 0; c < BOARD_SIZE; c++) {
      if (board[r][c] !== EMPTY) continue;
      const flips = getFlipsForMove(board, r, c, side);
      if (flips.length > 0) {
        moves.push({ r, c, flips });
      }
    }
  }
  return moves;
}

function applyMoveOnClone(board, move, side) {
  const next = cloneBoard(board);
  next[move.r][move.c] = side;
  for (const [fr, fc] of move.flips) {
    next[fr][fc] = side;
  }
  return next;
}

function countPieces(board) {
  let player = 0;
  let ai = 0;
  let empty = 0;
  for (let r = 0; r < BOARD_SIZE; r++) {
    for (let c = 0; c < BOARD_SIZE; c++) {
      const v = board[r][c];
      if (v === PLAYER) player++;
      else if (v === AI) ai++;
      else empty++;
    }
  }
  return { player, ai, empty };
}

function isCorner(r, c) {
  return (r === 0 || r === BOARD_SIZE - 1) && (c === 0 || c === BOARD_SIZE - 1);
}

function isXSquare(r, c) {
  return (r === 1 || r === BOARD_SIZE - 2) && (c === 1 || c === BOARD_SIZE - 2);
}

/**
 * 位置启发式评分（从 perspective 视角评估单个落子，供蒙特卡洛熟练策略与教学提示共用）
 */
function choosePositionalHeuristicMove(board, side, rng = Math.random) {
  const moves = getLegalMoves(board, side);
  if (moves.length === 0) return null;

  let bestScore = -Infinity;
  let bestMoves = [];
  for (const mv of moves) {
    const nextB = applyMoveOnClone(board, mv, side);
    // 静态位置权重 + 对手行动力压制 + 终盘实子加成
    let posDiff = 0;
    let pieceDiff = 0;
    let emptyCnt = 0;
    for (let r = 0; r < BOARD_SIZE; r++) {
      for (let c = 0; c < BOARD_SIZE; c++) {
        const v = nextB[r][c];
        if (v === EMPTY) {
          emptyCnt++;
        } else if (v === side) {
          posDiff += POS_WEIGHTS_6X6[r][c];
          pieceDiff += 1;
        } else {
          posDiff -= POS_WEIGHTS_6X6[r][c];
          pieceDiff -= 1;
        }
      }
    }
    const oppMoves = getLegalMoves(nextB, -side);
    const oppCanTakeCorner = oppMoves.some((om) => isCorner(om.r, om.c));
    let val = posDiff - oppMoves.length * 9 + (emptyCnt <= 8 ? pieceDiff * 10 : pieceDiff * 1.2);
    if (isCorner(mv.r, mv.c)) val += 85;
    if (oppCanTakeCorner) val -= 95;

    if (val > bestScore + 1e-6) {
      bestScore = val;
      bestMoves = [mv];
    } else if (Math.abs(val - bestScore) <= 1e-6) {
      bestMoves.push(mv);
    }
  }
  return bestMoves[Math.floor(rng() * bestMoves.length)];
}

function evalBoardForMinimax(board, aiSide) {
  const myMoves = getLegalMoves(board, aiSide);
  const oppMoves = getLegalMoves(board, -aiSide);
  let pos = 0;
  let myCnt = 0;
  let oppCnt = 0;
  for (let r = 0; r < BOARD_SIZE; r++) {
    for (let c = 0; c < BOARD_SIZE; c++) {
      const v = board[r][c];
      if (v === aiSide) {
        pos += POS_WEIGHTS_6X6[r][c];
        myCnt++;
      } else if (v === -aiSide) {
        pos -= POS_WEIGHTS_6X6[r][c];
        oppCnt++;
      }
    }
  }
  if (myMoves.length === 0 && oppMoves.length === 0) {
    return (myCnt - oppCnt) * 1000;
  }
  return pos + (myMoves.length - oppMoves.length) * 8 + (myCnt - oppCnt) * 2;
}

function minimaxSearch(board, depth, alpha, beta, turnSide, aiSide) {
  const moves = getLegalMoves(board, turnSide);
  if (depth <= 0) {
    return evalBoardForMinimax(board, aiSide);
  }
  if (moves.length === 0) {
    const otherMoves = getLegalMoves(board, -turnSide);
    if (otherMoves.length === 0) {
      return evalBoardForMinimax(board, aiSide);
    }
    return minimaxSearch(board, depth - 1, alpha, beta, -turnSide, aiSide);
  }

  if (turnSide === aiSide) {
    let v = -Infinity;
    for (const mv of moves) {
      const child = applyMoveOnClone(board, mv, turnSide);
      v = Math.max(v, minimaxSearch(child, depth - 1, alpha, beta, -turnSide, aiSide));
      alpha = Math.max(alpha, v);
      if (beta <= alpha) break;
    }
    return v;
  } else {
    let v = Infinity;
    for (const mv of moves) {
      const child = applyMoveOnClone(board, mv, turnSide);
      v = Math.min(v, minimaxSearch(child, depth - 1, alpha, beta, -turnSide, aiSide));
      beta = Math.min(beta, v);
      if (beta <= alpha) break;
    }
    return v;
  }
}

/**
 * 三角色陪玩 AI 决策器
 * @param {"whale"|"cat"|"fox"} charId
 *   - whale (汐汐 · 温柔入门档): 礼让四角、偏好轻柔单翻或内圈星位，对新手极友好
 *   - cat   (奶橘 · 贪吃进阶档): 贪心选单步可翻转枚数最多的格子
 *   - fox   (雪团 · 深思高手档): 3 层 Alpha-Beta Minimax 位置+行动力前瞻
 */
function chooseCompanionAiMove(board, charId = "cat", side = AI, rng = Math.random) {
  const moves = getLegalMoves(board, side);
  if (moves.length === 0) return null;

  if (charId === "whale") {
    // 汐汐入门礼让：若有非角落步则 85% 礼让角落；温和偏好小翻子或内角邻格
    const nonCorners = moves.filter((m) => !isCorner(m.r, m.c));
    const pool = nonCorners.length > 0 && rng() < 0.85 ? nonCorners : moves;
    let totalW = 0;
    const weights = pool.map((m) => {
      let w = 1.0 / (0.8 + m.flips.length * 0.65);
      if (isXSquare(m.r, m.c)) w *= 1.9;
      totalW += w;
      return w;
    });
    let pick = rng() * totalW;
    for (let i = 0; i < pool.length; i++) {
      pick -= weights[i];
      if (pick <= 0) return pool[i];
    }
    return pool[pool.length - 1];
  }

  if (charId === "fox") {
    let bestVal = -Infinity;
    let bestList = [];
    for (const mv of moves) {
      const child = applyMoveOnClone(board, mv, side);
      const jitter = (rng() - 0.5) * 42;
      const val = minimaxSearch(child, 2, -Infinity, Infinity, -side, side) + jitter;
      if (val > bestVal + 1e-6) {
        bestVal = val;
        bestList = [mv];
      } else if (Math.abs(val - bestVal) <= 1e-6) {
        bestList.push(mv);
      }
    }
    return bestList[Math.floor(rng() * bestList.length)];
  }

  // 默认 cat (奶橘 · 贪吃进阶档)：最大化当步翻转棋子数
  let maxFlips = -1;
  let greedyBest = [];
  for (const mv of moves) {
    if (mv.flips.length > maxFlips) {
      maxFlips = mv.flips.length;
      greedyBest = [mv];
    } else if (mv.flips.length === maxFlips) {
      greedyBest.push(mv);
    }
  }
  return greedyBest[Math.floor(rng() * greedyBest.length)];
}

function computeSettlement(playerCount, aiCount, durationSec = 65.0, completed = true, resultId = "") {
  const p = Math.max(0, Math.round(Number(playerCount) || 0));
  const a = Math.max(0, Math.round(Number(aiCount) || 0));
  const total = Math.max(1, p + a);
  const outcome = p > a ? "win" : p === a ? "draw" : "loss";

  let coins = 10;
  if (outcome === "win") {
    coins = Math.max(28, Math.min(42, 28 + Math.round(((p - a) / 36) * 18)));
  } else if (outcome === "draw") {
    coins = 22;
  } else {
    coins = Math.max(8, Math.min(14, 8 + Math.round((p / total) * 8)));
  }

  const score = p * 10 + (outcome === "win" ? 80 : outcome === "draw" ? 30 : 0);
  const fish = outcome === "win" ? 2 : 1;
  const loveDelta = outcome === "win" ? 16 : outcome === "draw" ? 12 : 8;
  const unlockedStickerId = outcome === "win" ? STICKER_ID : null;

  const out = {
    gameId: GAME_ID,
    outcome,
    cleared: outcome === "win",
    playerCount: p,
    aiCount: a,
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

class ReversiSession {
  constructor(seed = 42, aiCharId = "whale") {
    this.reset(seed, aiCharId);
  }

  reset(seed = 42, aiCharId = "whale") {
    this.seed = Number(seed) >>> 0;
    this.rng = mulberry32(this.seed);
    this.aiCharId = ["whale", "cat", "fox"].includes(aiCharId) ? aiCharId : "whale";
    this.board = createInitialBoard();
    this.turn = PLAYER;
    this.finished = false;
    this.moveCount = 0;
    this.lastMove = null;
    this.undoStack = [];
    return this;
  }

  setAiCharId(charId) {
    if (["whale", "cat", "fox"].includes(charId)) {
      this.aiCharId = charId;
    }
  }

  getPlayerLegalMoves() {
    if (this.finished || this.turn !== PLAYER) return [];
    return getLegalMoves(this.board, PLAYER);
  }

  canUndo() {
    return this.undoStack.length > 0 && !this.finished;
  }

  undoLastPlayerTurn() {
    if (!this.canUndo()) return false;
    const snap = this.undoStack.pop();
    this.board = cloneBoard(snap.board);
    this.turn = PLAYER;
    this.finished = false;
    this.moveCount = snap.moveCount;
    this.lastMove = snap.lastMove;
    return true;
  }

  playPlayerMove(r, c) {
    if (this.finished || this.turn !== PLAYER) return { accepted: false };
    const flips = getFlipsForMove(this.board, r, c, PLAYER);
    if (flips.length === 0) return { accepted: false };

    this.undoStack.push({
      board: cloneBoard(this.board),
      moveCount: this.moveCount,
      lastMove: this.lastMove,
    });

    this.board[r][c] = PLAYER;
    for (const [fr, fc] of flips) this.board[fr][fc] = PLAYER;
    this.moveCount += 1;
    this.lastMove = { side: PLAYER, r, c, flips };

    return this._advanceTurnAfter(PLAYER, flips);
  }

  playAiMove() {
    if (this.finished || this.turn !== AI) return { accepted: false };
    const mv = chooseCompanionAiMove(this.board, this.aiCharId, AI, this.rng);
    if (!mv) {
      return this._advanceTurnAfter(AI, []);
    }
    this.board[mv.r][mv.c] = AI;
    for (const [fr, fc] of mv.flips) this.board[fr][fc] = AI;
    this.moveCount += 1;
    this.lastMove = { side: AI, r: mv.r, c: mv.c, flips: mv.flips };

    return {
      aiMove: mv,
      ...this._advanceTurnAfter(AI, mv.flips),
    };
  }

  _advanceTurnAfter(justMovedSide, flips) {
    const nextSide = -justMovedSide;
    const nextLegal = getLegalMoves(this.board, nextSide);
    if (nextLegal.length > 0) {
      this.turn = nextSide;
      return {
        accepted: true,
        flips,
        nextTurn: nextSide,
        passedSide: null,
        finished: false,
      };
    }
    const sameLegal = getLegalMoves(this.board, justMovedSide);
    if (sameLegal.length > 0) {
      this.turn = justMovedSide;
      return {
        accepted: true,
        flips,
        nextTurn: justMovedSide,
        passedSide: nextSide,
        finished: false,
      };
    }
    this.finished = true;
    return {
      accepted: true,
      flips,
      nextTurn: 0,
      passedSide: null,
      finished: true,
      counts: countPieces(this.board),
    };
  }

  getSettlement(durationSec = 65.0, completed = true, resultId = "") {
    const counts = countPieces(this.board);
    return computeSettlement(counts.player, counts.ai, durationSec, completed, resultId);
  }
}

/**
 * 同源单局自动对弈（供万局蒙特卡洛与无头浏览器 100 组共享种子一致性核验调用）
 * @param {number} seed - 对局种子
 * @param {"random"|"positional"} playerPolicy - 玩家策略
 * @param {"whale"|"cat"|"fox"} aiCharId - 萌娘 AI 档位
 */
function simulateSingleGame(seed, playerPolicy = "positional", aiCharId = "cat") {
  const session = new ReversiSession(seed, aiCharId);
  const playerRng = mulberry32(((Number(seed) >>> 0) ^ 0x9e3779b1) >>> 0);
  let plyGuard = 0;

  while (!session.finished && plyGuard < 120) {
    plyGuard++;
    if (session.turn === PLAYER) {
      const legal = session.getPlayerLegalMoves();
      if (legal.length === 0) {
        session._advanceTurnAfter(PLAYER, []);
        continue;
      }
      const chosen =
        playerPolicy === "random"
          ? legal[Math.floor(playerRng() * legal.length)]
          : choosePositionalHeuristicMove(session.board, PLAYER, playerRng);
      session.playPlayerMove(chosen.r, chosen.c);
    } else {
      session.playAiMove();
    }
  }

  const deadlocked = !session.finished;
  const simDuration = Number((28 + session.moveCount * 1.4).toFixed(1));
  return {
    seed: session.seed,
    playerPolicy,
    aiCharId,
    moveCount: session.moveCount,
    deadlocked,
    ...session.getSettlement(simDuration, true),
  };
}

module.exports = Object.assign(module.exports || {}, {
  GAME_ID,
  GAME_VERSION,
  GAME_TITLE,
  STICKER_ID,
  BOARD_SIZE,
  EMPTY,
  PLAYER,
  AI,
  POS_WEIGHTS_6X6,
  mulberry32,
  createInitialBoard,
  cloneBoard,
  getFlipsForMove,
  getLegalMoves,
  applyMoveOnClone,
  countPieces,
  isCorner,
  isXSquare,
  choosePositionalHeuristicMove,
  chooseCompanionAiMove,
  computeSettlement,
  ReversiSession,
  simulateSingleGame
});
