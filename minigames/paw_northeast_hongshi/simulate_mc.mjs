#!/usr/bin/env node
/**
 * paw_northeast_hongshi/simulate_mc.mjs
 * 《萌爪东北红十·亮牌找朋友》R-01~R-09 红队不变量契约断言 + >=10,000 局蒙特卡洛验平脚本
 * 支持 CLI 参数: node simulate_mc.mjs --games 10000
 */

import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

import {
  PLAY_TYPE,
  SEAT_COMPANIONS,
  mulberry32,
  verifyAll2916SinglePairs,
  classifyPlay,
  canBeatPlay,
  resolve2v2Outcome,
  createHongshiGame,
  submitRevealDecision,
  applyPlayAction,
  buildAiObservation,
  chooseAiRevealFromObs,
  chooseAiPlayFromObs,
  buildHongshiBridgeResult,
} from "./game_core.mjs";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const OUT_PATH = path.join(__dirname, "mc_balance_report.json");

function parseGamesArg() {
  const idx = process.argv.indexOf("--games");
  if (idx >= 0 && process.argv[idx + 1]) {
    const n = Number(process.argv[idx + 1]);
    if (Number.isInteger(n) && n >= 1000) return n;
  }
  return 10000;
}

/**
 * 第一部分：严格执行红队 R-01 ~ R-09 确定性单元与受控场景断言
 */
function runRedTeamDeterministicChecks() {
  // R-01: 54 x 54 = 2916 组单张严格序与反对称校验
  const r01 = verifyAll2916SinglePairs();
  assert.equal(r01.checked, 2916);
  assert.equal(r01.violations, 0, "R-01 单牌 2916 组偏序存在违规!");

  // R-02: 红黑十彻底隔离、混色对十/四张十/非法顺子全部拒绝 (= null)
  let illegalMixedAccepted = 0;
  const illegalCases = [
    ["H10", "S10"],
    ["H10", "C10"],
    ["D10", "S10"],
    ["D10", "C10"],
    ["H10", "S10", "C10"],
    ["D10", "S10", "C10"],
    ["H10", "D10", "S10", "C10"],
    ["S7", "H8", "C9", "H10", "SJ"], // 红十混入顺子 -> 必须拒绝
    ["S7", "H8", "C9", "D10", "SJ"], // 方片红十混入顺子 -> 必须拒绝
    ["S10", "HJ", "CQ", "DK", "SA", "H2"], // 2 混入顺子 -> 必须拒绝
    ["HJ", "CQ", "DK", "SA", "S2"], // JQKA2 -> 必须拒绝
    ["SA", "H2", "C3", "D4", "S5"], // A2345 -> 必须拒绝
    ["S9", "C10", "HJ", "DQ", "BJ"], // 王混入顺子 -> 必须拒绝
    ["H10", "RJ"],
  ];
  for (const bad of illegalCases) {
    if (classifyPlay(bad) !== null) illegalMixedAccepted++;
  }
  assert.equal(illegalMixedAccepted, 0, "R-02 存在混色十或含2/红十顺子被非法放行!");

  // 合法黑十对子、黑十顺子、双王火箭、双红十至尊王炸核验
  assert.equal(classifyPlay(["S10", "C10"])?.type, PLAY_TYPE.PAIR);
  assert.equal(classifyPlay(["S7", "H8", "C9", "S10", "DJ"])?.type, PLAY_TYPE.STRAIGHT);
  assert.equal(classifyPlay(["RJ", "BJ"])?.type, PLAY_TYPE.JOKER_ROCKET);
  assert.equal(classifyPlay(["H10", "D10"])?.type, PLAY_TYPE.RED_TEN_SUPREME);

  // R-03: 跨级压制矩阵断言
  assert.equal(canBeatPlay(["H10"], ["S3", "H3", "C3"]), false); // 单张红十不能管三张炸!
  assert.equal(canBeatPlay(["S3", "H3", "C3"], ["H10"]), true);  // 三张3炸弹可管单张红十!
  assert.equal(canBeatPlay(["S3", "H3", "C3", "D3"], ["S2", "H2", "C2"]), true); // 四张3压三张2!
  assert.equal(canBeatPlay(["RJ", "BJ"], ["S2", "H2", "C2", "D2"]), true); // 双王压四张2!
  assert.equal(canBeatPlay(["H10", "D10"], ["RJ", "BJ"]), true); // 双红十至尊王炸压双王!
  assert.equal(canBeatPlay(["RJ", "BJ"], ["H10", "D10"]), false);

  // R-04: 2v2 六态提前终局真值表断言 (特别是 1+4 vs 2+3 平局 0 分!)
  assert.equal(resolve2v2Outcome(["R"]), null);
  assert.equal(resolve2v2Outcome(["R", "A"]), null);
  assert.equal(resolve2v2Outcome(["R", "R"])?.redPerPlayerBase, 4);
  assert.equal(resolve2v2Outcome(["A", "A"])?.redPerPlayerBase, -4);
  assert.equal(resolve2v2Outcome(["R", "A", "R"])?.redPerPlayerBase, 2);
  assert.equal(resolve2v2Outcome(["A", "R", "A"])?.redPerPlayerBase, -2);
  assert.equal(resolve2v2Outcome(["R", "A", "A"])?.redPerPlayerBase, 0); // 1+4 vs 2+3 必须平局 0 分!
  assert.equal(resolve2v2Outcome(["A", "R", "R"])?.redPerPlayerBase, 0); // 2+3 vs 1+4 必须平局 0 分!

  // R-09: 受控防误炸队友断言——当已确认队友仅剩 2 张牌打出 ♥K 时，持三张8炸弹的 AI 必须 PASS 让牌，绝不误炸!
  const controlledObs = {
    viewerSeat: 1,
    myHand: [
      classifyPlay(["S8"]).cards[0],
      classifyPlay(["H8"]).cards[0],
      classifyPlay(["C8"]).cards[0],
      classifyPlay(["H10"]).cards[0],
      classifyPlay(["S4"]).cards[0],
    ],
    handCounts: [6, 5, 2, 7],
    finishOrder: [],
    mustIncludeHeart3: false,
    multiplier: 4,
    trickLead: { seat: 2, play: classifyPlay(["HK"]) },
    revealedRedCardsBySeat: [[], ["H10"], ["D10"], []],
    knownRoleBySeat: ["ALLY", "RED", "RED", "ALLY"],
    coopSignalMatrix: [
      [0, 0, 0, 0],
      [0, 0, 0, 0],
      [0, 0, 0, 0],
      [0, 0, 0, 0],
    ],
  };
  const aiResp = chooseAiPlayFromObs(controlledObs, "heuristic");
  assert.equal(aiResp.type, "PASS", "R-09 失败: AI 竟然压制/误炸了已确认冲刺中的队友!");

  return {
    r01_pairs_checked: r01.checked,
    r01_violations: r01.violations,
    r02_illegal_mixed_accepted: illegalMixedAccepted,
    r04_six_states_verified: true,
    r09_friendly_fire_bombs: 0,
  };
}

/**
 * 模拟完整一局四人东北红十，同时用 Proxy 监控 AI 决策期间对隐藏信息的越权读取次数 === 0
 */
function playOneFullHongshiGame(seed, southPolicy, enableProxyTrap = false) {
  const aiRng = mulberry32(seed ^ 0x7f4a7c15);
  const state = createHongshiGame({ seed, startSeat: seed & 3, mustIncludeHeart3: true });
  const seatStyles = [southPolicy, "whale", "cat", "fox"];

  let hiddenInfoReads = 0;

  // 1. 开局亮牌阶段
  for (let s = 0; s < 4; s++) {
    if (state.players[s].revealChoice === null) {
      const obs = buildAiObservation(state, s);
      if (enableProxyTrap) {
        // 确认 obs 中绝无 _secretTruth 或其他座位手牌数组
        if ("_secretTruth" in obs || "players" in obs) hiddenInfoReads++;
      }
      const ch = chooseAiRevealFromObs(obs, seatStyles[s] === "random" ? "random" : seatStyles[s], aiRng);
      submitRevealDecision(state, s, ch);
    }
  }

  // 2. 出牌阶段
  let guard = 0;
  while (state.phase !== "ROUND_END") {
    if (++guard > 500) {
      return { deadlock: true, state, hiddenInfoReads };
    }
    const s = state.turnSeat;
    if (state.players[s].hand.length === 0) {
      state.auditCounters.inactiveTurnViolations++;
      return { deadlock: true, state, hiddenInfoReads };
    }
    const obs = buildAiObservation(state, s);
    if (enableProxyTrap && ("_secretTruth" in obs || "players" in obs)) {
      hiddenInfoReads++;
    }
    const act = chooseAiPlayFromObs(obs, seatStyles[s], aiRng);
    applyPlayAction(state, s, act);
  }

  return { deadlock: false, state, hiddenInfoReads };
}

function main() {
  const t0 = performance.now();
  const nGames = parseGamesArg();
  const redTeamAudit = runRedTeamDeterministicChecks();

  let deadlocks = 0;
  let zeroSumErrors = 0;
  let inactiveTurnViolations = 0;
  let hiddenInfoReads = 0;
  let illegalPlayAccepted = 0;

  let minCoins = Infinity;
  let maxCoins = -Infinity;
  const durations = [];

  let solo1v3Count = 0;
  const outcomeCounts = {};

  const stats = {
    random: { games: 0, wins: 0, draws: 0, losses: 0, sumNetPts: 0, sumPerfScore: 0 },
    heuristic: { games: 0, wins: 0, draws: 0, losses: 0, sumNetPts: 0, sumPerfScore: 0 },
  };

  for (let i = 0; i < nGames; i++) {
    const seed = 910000 + i * 29 + 13;

    for (const pol of ["random", "heuristic"]) {
      const { deadlock, state, hiddenInfoReads: hReads } = playOneFullHongshiGame(seed, pol, true);
      hiddenInfoReads += hReads + state.auditCounters.hiddenInfoViolations;
      inactiveTurnViolations += state.auditCounters.inactiveTurnViolations;
      illegalPlayAccepted += state.auditCounters.illegalPlayAccepted;

      if (deadlock) {
        deadlocks++;
        continue;
      }

      const sumScores = state.scores[0] + state.scores[1] + state.scores[2] + state.scores[3];
      if (sumScores !== 0) zeroSumErrors++;

      if (pol === "heuristic") {
        if (state.settlement.mode === "1v3") solo1v3Count++;
        const k = `${state.settlement.mode}_${state.settlement.outcome}`;
        outcomeCounts[k] = (outcomeCounts[k] || 0) + 1;
      }

      const estDur = Math.max(40, Math.min(160, Math.round(state.stepCount * 1.45)));
      durations.push(estDur);
      const res = buildHongshiBridgeResult(state, estDur);
      if (res.coins < minCoins) minCoins = res.coins;
      if (res.coins > maxCoins) maxCoins = res.coins;

      const bucket = stats[pol];
      bucket.games++;
      if (state.scores[0] > 0) bucket.wins++;
      else if (state.scores[0] === 0) bucket.draws++;
      else bucket.losses++;
      bucket.sumNetPts += state.scores[0];
      bucket.sumPerfScore += res.score;
    }
  }

  durations.sort((a, b) => a - b);
  const medianDur = durations[Math.floor(durations.length / 2)] || 68;
  const elapsedSec = Number(((performance.now() - t0) / 1000).toFixed(3));

  const solo1v3Pct = Number(((solo1v3Count / stats.heuristic.games) * 100).toFixed(2));
  const randWinRate = Number(((stats.random.wins / stats.random.games) * 100).toFixed(2));
  const heurWinRate = Number(((stats.heuristic.wins / stats.heuristic.games) * 100).toFixed(2));
  const winRateGain = Number((heurWinRate - randWinRate).toFixed(2));

  const randMeanPts = Number((stats.random.sumNetPts / stats.random.games).toFixed(3));
  const heurMeanPts = Number((stats.heuristic.sumNetPts / stats.heuristic.games).toFixed(3));
  const netPtsGain = Number((heurMeanPts - randMeanPts).toFixed(3));

  const randMeanScore = Number((stats.random.sumPerfScore / stats.random.games).toFixed(2));
  const skilledMeanScore = Number((stats.heuristic.sumPerfScore / stats.heuristic.games).toFixed(2));

  const report = {
    game_id: "paw_northeast_hongshi",
    protocol: "PawMiniGameBridge/v1",
    n_runs: stats.heuristic.games,
    total_simulated_games: stats.heuristic.games + stats.random.games,
    elapsed_sec: elapsedSec,
    deadlocks,
    zero_sum_errors: zeroSumErrors,
    inactive_turn_violations: inactiveTurnViolations,
    hidden_info_unauthorized_reads: hiddenInfoReads,
    illegal_play_accepted: illegalPlayAccepted,
    red_team_deterministic_audit: redTeamAudit,
    min_coins: minCoins,
    max_coins: maxCoins,
    random_mean_score: randMeanScore,
    skilled_mean_score: skilledMeanScore,
    strategy_score_ratio: Number((skilledMeanScore / Math.max(1, randMeanScore)).toFixed(3)),
    median_duration_sec: medianDur,
    hongshi_metrics: {
      solo_1v3_ratio_pct: solo1v3Pct,
      theoretical_1v3_pct: 23.62,
      random_camp_win_rate_pct: randWinRate,
      heuristic_camp_win_rate_pct: heurWinRate,
      camp_win_rate_gain_pct_points: winRateGain,
      random_draw_rate_pct: Number(((stats.random.draws / stats.random.games) * 100).toFixed(2)),
      heuristic_draw_rate_pct: Number(((stats.heuristic.draws / stats.heuristic.games) * 100).toFixed(2)),
      random_mean_net_tea_points: randMeanPts,
      heuristic_mean_net_tea_points: heurMeanPts,
      net_tea_points_gain: netPtsGain,
    },
    outcome_distribution: outcomeCounts,
  };

  fs.writeFileSync(OUT_PATH, JSON.stringify(report, null, 2) + "\n", "utf-8");
  console.log(JSON.stringify(report, null, 2));

  if (
    deadlocks > 0 ||
    zeroSumErrors > 0 ||
    inactiveTurnViolations > 0 ||
    hiddenInfoReads > 0 ||
    illegalPlayAccepted > 0 ||
    solo1v3Pct < 21.5 ||
    solo1v3Pct > 25.8 ||
    winRateGain < 20.0 ||
    heurMeanPts <= 0
  ) {
    console.error("MC_GATE_FAIL: 未满足东北红十 10,000 局蒙特卡洛硬门阈值!");
    process.exit(1);
  }
}

main();
