#!/usr/bin/env node
/**
 * paw_shanxi_koudian/simulate_mc.mjs
 * 《晋韵萌爪·山西硬扣点》5,000 局同源配对四人蒙特卡洛与四条硬红线零违规验平脚本
 * - 对照实验：南家(Seat 0) 采用 sloppy_random vs heuristic (留6~10高点与风字刻+高点宽口报听+见报听扣6~10生张防包三家)
 * - 严格核验：
 *   1. deadlocks === 0, invariant_violations === 0, zero_sum_errors === 0
 *   2. unbaoting_wins === 0, pts_1_2_wins === 0, pts_3_5_discard_wins === 0, dead_1_2_only_baoting === 0
 *   3. 启发式胡牌胜率较随手基线净提升 >= +18 个百分点，且启发式局均净茶点积分为正 (净分提升 >= +6.0 茶点分/局)
 *   4. 总耗时 <= 25 秒，输出 mc_balance_report.json
 */

import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

import { mulberry32, getKoudianPoints } from "../shared/mahjong/tiles.mjs";
import { assertMahjongInvariants } from "../shared/mahjong/invariants.mjs";
import {
  TOTAL_SHANXI_TILES,
  createShanxiGame,
  applySelfAction,
  submitRobKongResponse,
  submitDiscardResponse,
  inspectKoudianTenpai13,
  chooseAiSelfAction,
  chooseAiReaction,
  buildShanxiBridgeResult,
} from "./game_core.mjs";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const OUT_PATH = path.join(__dirname, "mc_balance_report.json");

const N_RUNS = 5000;
const MAX_STEPS_GUARD = 650;

function playOneShanxiGame(seed, southPolicy) {
  const aiRng = mulberry32(seed ^ 0x85ebca6b);
  const state = createShanxiGame({ seed, dealerSeat: seed & 3 });
  const seatPolicies = [southPolicy, "cat", "fox", "whale"];

  let guard = 0;
  while (state.phase !== "ROUND_END") {
    if (++guard > MAX_STEPS_GUARD) {
      return { deadlock: true, state };
    }

    if (state.phase === "SELF_TURN") {
      const s = state.turnSeat;
      const act = chooseAiSelfAction(state, s, seatPolicies[s], aiRng);
      applySelfAction(state, s, act);
      continue;
    }

    if (state.phase === "ROB_KONG_WINDOW") {
      const seats = Object.keys(state.pendingKong.eligibleMap).map(Number);
      for (const s of seats) {
        if (state.pendingKong && state.pendingKong.choices[s] === undefined) {
          const ch = chooseAiReaction(state, s, seatPolicies[s], aiRng);
          submitRobKongResponse(state, s, ch);
        }
      }
      continue;
    }

    if (state.phase === "REACTION_WINDOW") {
      const seats = Object.keys(state.pendingDiscard.eligibleMap).map(Number);
      for (const s of seats) {
        if (state.pendingDiscard && state.pendingDiscard.choices[s] === undefined) {
          const ch = chooseAiReaction(state, s, seatPolicies[s], aiRng);
          submitDiscardResponse(state, s, ch);
        }
      }
      continue;
    }

    return { deadlock: true, state };
  }

  assertMahjongInvariants(state, TOTAL_SHANXI_TILES);
  return { deadlock: false, state };
}

function runSuite() {
  const t0 = performance.now();

  let deadlocks = 0;
  let invariantViolations = 0;
  let zeroSumErrors = 0;

  let unbaotingWins = 0;
  let pts12Wins = 0;
  let pts35DiscardWins = 0;
  let dead12OnlyBaoting = 0;

  let minCoins = Infinity;
  let maxCoins = -Infinity;
  const durations = [];

  const stats = {
    sloppy_random: { games: 0, wins: 0, baotings: 0, sumNetPts: 0, sumPerfScore: 0, baoPenaltiesPaid: 0 },
    heuristic: { games: 0, wins: 0, baotings: 0, sumNetPts: 0, sumPerfScore: 0, baoPenaltiesPaid: 0 },
  };

  const featureHits = {
    baotingTotal: 0,
    selfDraw3to5Wins: 0,
    selfDraw6to10Wins: 0,
    discard6to10BaoWins: 0,
    discard6to10SharedWins: 0,
    honor10PointWins: 0,
    drawsExhausted: 0,
    lockedConcealedKongs: 0,
  };

  for (let i = 0; i < N_RUNS; i++) {
    const seed = 700000 + i * 23 + 11;
    for (const pol of ["sloppy_random", "heuristic"]) {
      let outcome;
      try {
        outcome = playOneShanxiGame(seed, pol);
      } catch (err) {
        invariantViolations++;
        console.error(`Invariant error on seed=${seed} pol=${pol}:`, err);
        continue;
      }
      if (outcome.deadlock) {
        deadlocks++;
        continue;
      }
      const st = outcome.state;
      const sumScores = st.scores[0] + st.scores[1] + st.scores[2] + st.scores[3];
      if (sumScores !== 0) zeroSumErrors++;

      unbaotingWins += st.ruleViolations.unbaotingWins;
      pts12Wins += st.ruleViolations.pts12Wins;
      pts35DiscardWins += st.ruleViolations.pts35DiscardWins;
      dead12OnlyBaoting += st.ruleViolations.dead12OnlyBaoting;

      // 独立二次复算红线不变量（绝不盲信引擎内计数器！）
      for (let s = 0; s < 4; s++) {
        const p = st.players[s];
        if (p.isBaoting) {
          featureHits.baotingTotal++;
          // 复核已报听玩家的 13 张锁手基型确实包含至少 1 种 >= 3 点可胡听口
          const check = inspectKoudianTenpai13(p.hand, p.melds, null, s);
          if (!check.canBaoting) dead12OnlyBaoting++;
        }
        for (const w of p.winHistory) {
          if (!p.isBaoting) unbaotingWins++;
          const realPts = getKoudianPoints(w.tileType);
          if (realPts <= 2) pts12Wins++;
          if (!w.isSelfDraw && realPts <= 5) pts35DiscardWins++;
          if (w.isSelfDraw && realPts <= 5) featureHits.selfDraw3to5Wins++;
          if (w.isSelfDraw && realPts >= 6) featureHits.selfDraw6to10Wins++;
          if (!w.isSelfDraw && w.isBaoThree) featureHits.discard6to10BaoWins++;
          if (!w.isSelfDraw && !w.isBaoThree) featureHits.discard6to10SharedWins++;
          if (realPts === 10) featureHits.honor10PointWins++;
        }
      }
      if (st.endReason === "WALL_EXHAUSTED") featureHits.drawsExhausted++;

      const estDur = Math.max(38, Math.min(145, Math.round(st.stepCount * 0.65)));
      durations.push(estDur);
      const res = buildShanxiBridgeResult(st, estDur);
      if (res.coins < minCoins) minCoins = res.coins;
      if (res.coins > maxCoins) maxCoins = res.coins;

      const bucket = stats[pol];
      bucket.games++;
      if (st.players[0].winHistory.length > 0) bucket.wins++;
      if (st.players[0].isBaoting) bucket.baotings++;
      bucket.sumNetPts += st.scores[0];
      bucket.sumPerfScore += res.score;

      for (const entry of st.ledger) {
        if (entry.reason === "DISCARD_HU_BAO" && entry.from === 0) {
          bucket.baoPenaltiesPaid++;
        }
      }
    }
  }

  durations.sort((a, b) => a - b);
  const medianDur = durations[Math.floor(durations.length / 2)] || 64;
  const elapsedSec = Number(((performance.now() - t0) / 1000).toFixed(3));

  const randWinRate = stats.sloppy_random.wins / stats.sloppy_random.games;
  const heurWinRate = stats.heuristic.wins / stats.heuristic.games;
  const winRateGainPctPts = Number(((heurWinRate - randWinRate) * 100).toFixed(2));

  const randMeanNetPts = Number((stats.sloppy_random.sumNetPts / stats.sloppy_random.games).toFixed(3));
  const heurMeanNetPts = Number((stats.heuristic.sumNetPts / stats.heuristic.games).toFixed(3));
  const netPtsGain = Number((heurMeanNetPts - randMeanNetPts).toFixed(3));

  const randMeanScore = Number((stats.sloppy_random.sumPerfScore / stats.sloppy_random.games).toFixed(2));
  const skilledMeanScore = Number((stats.heuristic.sumPerfScore / stats.heuristic.games).toFixed(2));

  const report = {
    game_id: "paw_shanxi_koudian",
    protocol: "PawMiniGameBridge/v1",
    n_runs: stats.heuristic.games,
    total_simulated_games: stats.heuristic.games + stats.sloppy_random.games,
    elapsed_sec: elapsedSec,
    deadlocks,
    invariant_violations: invariantViolations,
    zero_sum_errors: zeroSumErrors,
    unbaoting_wins: unbaotingWins,
    pts_1_2_wins: pts12Wins,
    pts_3_5_discard_wins: pts35DiscardWins,
    dead_1_2_only_baoting: dead12OnlyBaoting,
    min_coins: minCoins,
    max_coins: maxCoins,
    random_mean_score: randMeanScore,
    skilled_mean_score: skilledMeanScore,
    strategy_score_ratio: Number((skilledMeanScore / Math.max(1, randMeanScore)).toFixed(3)),
    median_duration_sec: medianDur,
    koudian_metrics: {
      random_win_rate: Number((randWinRate * 100).toFixed(2)),
      heuristic_win_rate: Number((heurWinRate * 100).toFixed(2)),
      win_rate_gain_pct_points: winRateGainPctPts,
      random_baoting_rate: Number(((stats.sloppy_random.baotings / stats.sloppy_random.games) * 100).toFixed(2)),
      heuristic_baoting_rate: Number(((stats.heuristic.baotings / stats.heuristic.games) * 100).toFixed(2)),
      random_bao_three_penalties: stats.sloppy_random.baoPenaltiesPaid,
      heuristic_bao_three_penalties: stats.heuristic.baoPenaltiesPaid,
      random_mean_net_tea_points: randMeanNetPts,
      heuristic_mean_net_tea_points: heurMeanNetPts,
      net_tea_points_gain: netPtsGain,
    },
    feature_coverage_hits: featureHits,
  };

  fs.writeFileSync(OUT_PATH, JSON.stringify(report, null, 2) + "\n", "utf-8");
  console.log(JSON.stringify(report, null, 2));

  if (
    deadlocks > 0 ||
    invariantViolations > 0 ||
    zeroSumErrors > 0 ||
    unbaotingWins > 0 ||
    pts12Wins > 0 ||
    pts35DiscardWins > 0 ||
    dead12OnlyBaoting > 0 ||
    winRateGainPctPts < 18.0 ||
    heurMeanNetPts <= 0 ||
    netPtsGain < 6.0 ||
    elapsedSec > 25.0
  ) {
    console.error("MC_GATE_FAIL: 未满足山西硬扣点 5,000 局蒙特卡洛硬门阈值!");
    process.exit(1);
  }
}

runSuite();
