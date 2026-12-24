#!/usr/bin/env node
/**
 * paw_sichuan_mahjong/simulate_mc.mjs
 * 《萌爪川麻·血战血流》5,000 局（血战 2,500 局 + 血流 2,500 局）四人完整对局蒙特卡洛与五大不变量验平脚本
 * - 对照实验：南家(Seat 0) 采用 sloppy_random (仅守优先打缺门的随机基线) vs heuristic (智能定缺+向听进张+避铳)
 * - 东/北/西三家固定为 🐱奶橘(cat)、🦊雪团(fox)、🐳汐汐(whale)
 * - 严格核验：
 *   1. deadlocks === 0, invariant_violations === 0, zero_sum_errors === 0, illegal_missing_suit_wins === 0
 *   2. 启发式胡牌率相比随机基线净提升 >= +20 个百分点，且启发式局均净茶点积分为正 (差值 >= +3.0 分/局)
 *   3. 总耗时 <= 12 秒 (硬门 <= 25 秒)，输出同目录 mc_balance_report.json
 */

import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

import { mulberry32 } from "../shared/mahjong/tiles.mjs";
import { assertMahjongInvariants } from "../shared/mahjong/invariants.mjs";
import {
  TOTAL_SICHUAN_TILES,
  createSichuanGame,
  submitMissingSuit,
  applySelfAction,
  submitRobKongResponse,
  submitDiscardResponse,
  chooseAiMissingSuit,
  chooseAiSelfAction,
  chooseAiReaction,
  buildSichuanBridgeResult,
} from "./game_core.mjs";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const OUT_PATH = path.join(__dirname, "mc_balance_report.json");

const RUNS_PER_MODE = 1250; // 2 modes * 2 policies * 1250 = 5,000 完整四人整局 (或每策略 2500 局对照 -> 共 5000 局!)
// 为让每个策略都拥有完整 5,000 局 (血战 2,500 + 血流 2,500)，我们跑:
// - heuristic: 2,500 血战 + 2,500 血流 = 5,000 局
// - sloppy_random: 2,500 血战 + 2,500 血流 = 5,000 局 (同源种子配对!)

const GAMES_PER_MODE_PER_POLICY = 2500;
const MAX_STEPS_GUARD = 600;

function playOneFullGame(mode, seed, southPolicy) {
  const aiRng = mulberry32(seed ^ 0x9e3779b9);
  const state = createSichuanGame({ mode, seed, dealerSeat: seed & 3 });
  const seatPolicies = [southPolicy, "cat", "fox", "whale"];

  let guard = 0;
  while (state.phase !== "ROUND_END") {
    if (++guard > MAX_STEPS_GUARD) {
      return { deadlock: true, state };
    }

    if (state.phase === "CHOOSE_MISSING") {
      for (let s = 0; s < 4; s++) {
        if (state.players[s].missingSuit < 0) {
          const suit = chooseAiMissingSuit(state, s, seatPolicies[s], aiRng);
          submitMissingSuit(state, s, suit);
        }
      }
      continue;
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

  assertMahjongInvariants(state, TOTAL_SICHUAN_TILES);
  return { deadlock: false, state };
}

function runSuite() {
  const t0 = performance.now();

  let deadlocks = 0;
  let invariantViolations = 0;
  let zeroSumErrors = 0;
  let illegalMissingSuitWins = 0;

  let minCoins = Infinity;
  let maxCoins = -Infinity;
  const durations = [];

  const stats = {
    sloppy_random: { games: 0, huGames: 0, totalWins: 0, sumNetPts: 0, sumPerfScore: 0, sumCoins: 0, byMode: { xuezhan: { games: 0, huGames: 0, sumNetPts: 0 }, xueliu: { games: 0, huGames: 0, sumNetPts: 0 } } },
    heuristic: { games: 0, huGames: 0, totalWins: 0, sumNetPts: 0, sumPerfScore: 0, sumCoins: 0, byMode: { xuezhan: { games: 0, huGames: 0, sumNetPts: 0 }, xueliu: { games: 0, huGames: 0, sumNetPts: 0 } } },
  };

  let featureHits = {
    peng: 0,
    directKong: 0,
    addedKong: 0,
    concealedKong: 0,
    robKongHu: 0,
    multiHu: 0,
    callTransfer: 0,
    chaHuaZhu: 0,
    chaDaJiao: 0,
    kongRefund: 0,
    xueliuMultiWinPlayers: 0,
  };

  const modes = ["xuezhan", "xueliu"];
  for (const mode of modes) {
    for (let i = 0; i < GAMES_PER_MODE_PER_POLICY; i++) {
      const seed = (mode === "xuezhan" ? 100000 : 500000) + i * 17 + 7;

      for (const pol of ["sloppy_random", "heuristic"]) {
        let outcome;
        try {
          outcome = playOneFullGame(mode, seed, pol);
        } catch (err) {
          invariantViolations++;
          console.error(`Invariant error on mode=${mode} seed=${seed} pol=${pol}:`, err);
          continue;
        }
        if (outcome.deadlock) {
          deadlocks++;
          continue;
        }
        const st = outcome.state;
        const sumScores = st.scores[0] + st.scores[1] + st.scores[2] + st.scores[3];
        if (sumScores !== 0) zeroSumErrors++;
        illegalMissingSuitWins += st.illegalMissingSuitWins;

        const estDur = Math.max(35, Math.min(135, Math.round(st.stepCount * 0.68)));
        durations.push(estDur);
        const res = buildSichuanBridgeResult(st, estDur);
        if (res.coins < minCoins) minCoins = res.coins;
        if (res.coins > maxCoins) maxCoins = res.coins;

        const bucket = stats[pol];
        bucket.games++;
        const won = st.players[0].winHistory.length > 0;
        if (won) bucket.huGames++;
        bucket.totalWins += st.players[0].winHistory.length;
        bucket.sumNetPts += st.scores[0];
        bucket.sumPerfScore += res.score;
        bucket.sumCoins += res.coins;

        bucket.byMode[mode].games++;
        if (won) bucket.byMode[mode].huGames++;
        bucket.byMode[mode].sumNetPts += st.scores[0];

        // 统计特色规则命中频次
        for (const kev of st.kongEvents) {
          if (kev.kind === "DIRECT_KONG") featureHits.directKong++;
          if (kev.kind === "ADDED_KONG") featureHits.addedKong++;
          if (kev.kind === "CONCEALED_KONG") featureHits.concealedKong++;
        }
        for (const p of st.players) {
          for (const m of p.melds) {
            if (m.kind === "peng") featureHits.peng++;
          }
          if (mode === "xueliu" && p.winHistory.length >= 2) {
            featureHits.xueliuMultiWinPlayers++;
          }
        }
        const stepDiscardWins = new Map();
        for (const entry of st.ledger) {
          if (entry.reason === "ROB_KONG_HU") featureHits.robKongHu++;
          if (entry.reason === "CALL_TRANSFER") featureHits.callTransfer++;
          if (entry.reason === "CHA_HUA_ZHU") featureHits.chaHuaZhu++;
          if (entry.reason === "CHA_DA_JIAO") featureHits.chaDaJiao++;
          if (entry.reason === "KONG_REFUND") featureHits.kongRefund++;
          if (entry.reason === "DISCARD_HU") {
            stepDiscardWins.set(entry.step, (stepDiscardWins.get(entry.step) || 0) + 1);
          }
        }
        for (const cnt of stepDiscardWins.values()) {
          if (cnt >= 2) featureHits.multiHu++;
        }
      }
    }
  }

  durations.sort((a, b) => a - b);
  const medianDur = durations[Math.floor(durations.length / 2)] || 68;
  const elapsedSec = Number(((performance.now() - t0) / 1000).toFixed(3));

  const randHuRate = stats.sloppy_random.huGames / stats.sloppy_random.games;
  const heurHuRate = stats.heuristic.huGames / stats.heuristic.games;
  const huRateGainPctPts = Number(((heurHuRate - randHuRate) * 100).toFixed(2));

  const randMeanNetPts = Number((stats.sloppy_random.sumNetPts / stats.sloppy_random.games).toFixed(3));
  const heurMeanNetPts = Number((stats.heuristic.sumNetPts / stats.heuristic.games).toFixed(3));
  const netPtsGain = Number((heurMeanNetPts - randMeanNetPts).toFixed(3));

  const randMeanScore = Number((stats.sloppy_random.sumPerfScore / stats.sloppy_random.games).toFixed(2));
  const skilledMeanScore = Number((stats.heuristic.sumPerfScore / stats.heuristic.games).toFixed(2));

  const report = {
    game_id: "paw_sichuan_mahjong",
    protocol: "PawMiniGameBridge/v1",
    n_runs: stats.heuristic.games, // 每个策略各 5,000 完整局 (血战 2,500 + 血流 2,500)，总计模拟 10,000 整局
    total_simulated_games: stats.heuristic.games + stats.sloppy_random.games,
    xuezhan_runs_per_policy: GAMES_PER_MODE_PER_POLICY,
    xueliu_runs_per_policy: GAMES_PER_MODE_PER_POLICY,
    elapsed_sec: elapsedSec,
    deadlocks,
    invariant_violations: invariantViolations,
    zero_sum_errors: zeroSumErrors,
    illegal_missing_suit_wins: illegalMissingSuitWins,
    min_coins: minCoins,
    max_coins: maxCoins,
    random_mean_score: randMeanScore,
    skilled_mean_score: skilledMeanScore,
    strategy_score_ratio: Number((skilledMeanScore / Math.max(1, randMeanScore)).toFixed(3)),
    median_duration_sec: medianDur,
    sichuan_metrics: {
      random_hu_rate: Number((randHuRate * 100).toFixed(2)),
      heuristic_hu_rate: Number((heurHuRate * 100).toFixed(2)),
      hu_rate_gain_pct_points: huRateGainPctPts,
      random_mean_net_tea_points: randMeanNetPts,
      heuristic_mean_net_tea_points: heurMeanNetPts,
      net_tea_points_gain: netPtsGain,
      xuezhan_heuristic_hu_rate: Number(((stats.heuristic.byMode.xuezhan.huGames / stats.heuristic.byMode.xuezhan.games) * 100).toFixed(2)),
      xueliu_heuristic_hu_rate: Number(((stats.heuristic.byMode.xueliu.huGames / stats.heuristic.byMode.xueliu.games) * 100).toFixed(2)),
      xuezhan_heuristic_mean_net_pts: Number((stats.heuristic.byMode.xuezhan.sumNetPts / stats.heuristic.byMode.xuezhan.games).toFixed(3)),
      xueliu_heuristic_mean_net_pts: Number((stats.heuristic.byMode.xueliu.sumNetPts / stats.heuristic.byMode.xueliu.games).toFixed(3)),
    },
    feature_coverage_hits: featureHits,
  };

  fs.writeFileSync(OUT_PATH, JSON.stringify(report, null, 2) + "\n", "utf-8");
  console.log(JSON.stringify(report, null, 2));

  if (
    deadlocks > 0 ||
    invariantViolations > 0 ||
    zeroSumErrors > 0 ||
    illegalMissingSuitWins > 0 ||
    huRateGainPctPts < 20.0 ||
    heurMeanNetPts <= 0 ||
    netPtsGain < 3.0 ||
    elapsedSec > 25.0
  ) {
    console.error("MC_GATE_FAIL: 未满足川麻 5,000 局蒙特卡洛硬门阈值!");
    process.exit(1);
  }
}

runSuite();
