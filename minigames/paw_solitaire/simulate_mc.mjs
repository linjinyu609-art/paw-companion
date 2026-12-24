#!/usr/bin/env node
/**
 * simulate_mc.mjs
 * 《四季花园·花果纸牌接龙 paw_solitaire》10,000 局（5,000 共享种子 × 随手乱点基线 vs 双碟启发式规划策略）同源蒙特卡洛验平器
 */
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { simulateSingleGame, GAME_ID, GAME_VERSION } from "./game_core.mjs";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const N_SEEDS = 5000;
const BASE_SEED = 42;

function summarize(runs) {
  const scores = runs.map((r) => r.score).sort((a, b) => a - b);
  const coins = runs.map((r) => r.coins).sort((a, b) => a - b);
  const durs = runs.map((r) => r.durationSec).sort((a, b) => a - b);
  const clearedCards = runs.map((r) => r.clearedCount);
  const sum = (arr) => arr.reduce((a, b) => a + b, 0);
  const clearWins = runs.filter((r) => r.cleared).length;
  const deadlocks = runs.filter((r) => r.deadlocked).length;

  return {
    runs: runs.length,
    clear_rate: Number((clearWins / runs.length).toFixed(4)),
    mean_cleared_cards: Number((sum(clearedCards) / runs.length).toFixed(2)),
    deadlocks,
    mean_score: Number((sum(scores) / runs.length).toFixed(2)),
    median_score: scores[Math.floor(scores.length * 0.5)],
    mean_coins: Number((sum(coins) / runs.length).toFixed(2)),
    min_coins: coins[0],
    max_coins: coins[coins.length - 1],
    median_duration_sec: Number(durs[Math.floor(durs.length * 0.5)].toFixed(1)),
  };
}

const sloppyRuns = [];
const heuristicRuns = [];
const parityFixtures100 = [];

for (let i = 0; i < N_SEEDS; i++) {
  const seed = BASE_SEED + i;
  const rOut = simulateSingleGame(seed, "sloppy_random");
  const hOut = simulateSingleGame(seed, "heuristic_planner");
  sloppyRuns.push(rOut);
  heuristicRuns.push(hOut);

  if (i < 100) {
    parityFixtures100.push({
      seed,
      random_score: rOut.score,
      random_cleared: rOut.cleared,
      skilled_score: hOut.score,
      skilled_coins: hOut.coins,
      skilled_cleared: hOut.cleared,
    });
  }
}

const stSloppy = summarize(sloppyRuns);
const stHeur = summarize(heuristicRuns);
const minCoins = Math.min(stSloppy.min_coins, stHeur.min_coins);
const maxCoins = Math.max(stSloppy.max_coins, stHeur.max_coins);
const clearRateGain = Number((stHeur.clear_rate - stSloppy.clear_rate).toFixed(4));
const scoreRatio = Number((stHeur.mean_score / Math.max(0.01, stSloppy.mean_score)).toFixed(3));
const totalDeadlocks = stSloppy.deadlocks + stHeur.deadlocks;

const report = {
  game_id: GAME_ID,
  version: GAME_VERSION,
  generated_at: new Date().toISOString(),
  seed_start: BASE_SEED,
  shared_seeds: N_SEEDS,
  n_runs: N_SEEDS * 2,
  min_coins: minCoins,
  max_coins: maxCoins,
  random_mean_score: stSloppy.mean_score,
  skilled_mean_score: stHeur.mean_score,
  strategy_score_ratio: scoreRatio,
  clear_rate_gain: clearRateGain,
  median_duration_sec: stHeur.median_duration_sec,
  total_deadlocks: totalDeadlocks,
  policies: {
    sloppy_random: stSloppy,
    heuristic_planner: stHeur,
  },
  thresholds_check: {
    n_runs_ge_10000: N_SEEDS * 2 >= 10000,
    heuristic_clear_rate_ge_0_70: stHeur.clear_rate >= 0.7,
    clear_rate_gain_ge_0_25: clearRateGain >= 0.25,
    score_ratio_ge_1_50: scoreRatio >= 1.5,
    zero_deadlocks: totalDeadlocks === 0,
    coins_in_5_80: minCoins >= 5 && maxCoins <= 80,
  },
  parity_fixtures_first_100: parityFixtures100,
};

fs.writeFileSync(path.join(__dirname, "mc_balance_report.json"), JSON.stringify(report, null, 2) + "\n", "utf-8");

const allPassed = Object.values(report.thresholds_check).every(Boolean);
console.log(
  JSON.stringify(
    {
      n_runs: report.n_runs,
      sloppy_clear_rate: stSloppy.clear_rate,
      heuristic_clear_rate: stHeur.clear_rate,
      clear_rate_gain: clearRateGain,
      sloppy_mean_score: stSloppy.mean_score,
      heuristic_mean_score: stHeur.mean_score,
      strategy_score_ratio: scoreRatio,
      coins_range: [minCoins, maxCoins],
      total_deadlocks: totalDeadlocks,
      all_thresholds_passed: allPassed,
    },
    null,
    2
  )
);

if (!allPassed) process.exit(1);
