#!/usr/bin/env node
/**
 * simulate_mc.mjs
 * 《花园午后·双杯花果茶 paw_garden_tea》10,000 局（5,000 共享种子 × 随机选材 vs 按配方选材）同源蒙特卡洛验平器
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
  const sum = (arr) => arr.reduce((acc, v) => acc + v, 0);
  const clearedCount = runs.filter((r) => r.cleared).length;
  const full100Count = runs.filter((r) => r.score === 100).length;

  return {
    runs: runs.length,
    mean_score: Number((sum(scores) / runs.length).toFixed(2)),
    median_score: scores[Math.floor(scores.length * 0.5)],
    p10_p90_score: [scores[Math.floor(scores.length * 0.1)], scores[Math.floor(scores.length * 0.9)]],
    clear_rate_s80: Number((clearedCount / runs.length).toFixed(4)),
    perfect_rate_s100: Number((full100Count / runs.length).toFixed(4)),
    mean_coins: Number((sum(coins) / runs.length).toFixed(2)),
    min_coins: coins[0],
    max_coins: coins[coins.length - 1],
    median_duration_sec: Number(durs[Math.floor(durs.length * 0.5)].toFixed(1)),
  };
}

const randomRuns = [];
const skilledRuns = [];
const parityFixtures100 = [];

for (let i = 0; i < N_SEEDS; i++) {
  const seed = BASE_SEED + i;
  const rOut = simulateSingleGame(seed, "random");
  const sOut = simulateSingleGame(seed, "recipe_skilled");
  randomRuns.push(rOut);
  skilledRuns.push(sOut);

  if (i < 100) {
    parityFixtures100.push({
      seed,
      random_score: rOut.score,
      random_coins: rOut.coins,
      skilled_score: sOut.score,
      skilled_coins: sOut.coins,
    });
  }
}

const randStat = summarize(randomRuns);
const skillStat = summarize(skilledRuns);
const minCoins = Math.min(randStat.min_coins, skillStat.min_coins);
const maxCoins = Math.max(randStat.max_coins, skillStat.max_coins);
const strategyRatio = Number((skillStat.mean_score / Math.max(0.01, randStat.mean_score)).toFixed(3));

const report = {
  game_id: GAME_ID,
  version: GAME_VERSION,
  generated_at: new Date().toISOString(),
  seed_start: BASE_SEED,
  shared_seeds: N_SEEDS,
  n_runs: N_SEEDS * 2,
  min_coins: minCoins,
  max_coins: maxCoins,
  random_mean_score: randStat.mean_score,
  skilled_mean_score: skillStat.mean_score,
  strategy_score_ratio: strategyRatio,
  median_duration_sec: skillStat.median_duration_sec,
  policies: {
    random_pick3: randStat,
    recipe_skilled: skillStat,
  },
  thresholds_check: {
    random_mean_in_30_42: randStat.mean_score >= 30 && randStat.mean_score <= 42,
    random_clear_rate_le_0_02: randStat.clear_rate_s80 <= 0.02,
    skilled_mean_in_92_100: skillStat.mean_score >= 92 && skillStat.mean_score <= 100,
    skilled_clear_rate_ge_0_95: skillStat.clear_rate_s80 >= 0.95,
    strategy_ratio_ge_2_5: strategyRatio >= 2.5,
    min_coins_ge_5: minCoins >= 5,
    max_coins_le_80: maxCoins <= 80,
  },
  parity_fixtures_first_100: parityFixtures100,
};

fs.writeFileSync(path.join(__dirname, "mc_balance_report.json"), JSON.stringify(report, null, 2) + "\n", "utf-8");

const allPassed = Object.values(report.thresholds_check).every(Boolean);
console.log(
  JSON.stringify(
    {
      n_runs: report.n_runs,
      random_mean_score: report.random_mean_score,
      random_clear_rate: randStat.clear_rate_s80,
      skilled_mean_score: report.skilled_mean_score,
      skilled_clear_rate: skillStat.clear_rate_s80,
      skilled_perfect_rate: skillStat.perfect_rate_s100,
      strategy_score_ratio: report.strategy_score_ratio,
      coins_range: [report.min_coins, report.max_coins],
      median_duration_sec: report.median_duration_sec,
      all_thresholds_passed: allPassed,
    },
    null,
    2
  )
);

if (!allPassed) process.exit(1);
