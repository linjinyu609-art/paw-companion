#!/usr/bin/env node
/**
 * simulate_mc.mjs
 * 《月光贝壳邮局 paw_shell_post》10,000 局（5,000 共享种子 × 随机策略 vs 记忆策略）同源蒙特卡洛验平器
 * 直接导入 ./game_core.mjs 逐局实跑并输出 mc_balance_report.json，同时固化前 100 组种子基准供无头浏览器 100% 一致性复核。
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
  const perfectCount = runs.filter((r) => r.totalPairs === 12).length;

  return {
    runs: runs.length,
    mean_score: Number((sum(scores) / runs.length).toFixed(2)),
    median_score: scores[Math.floor(scores.length * 0.5)],
    p10_p90_score: [scores[Math.floor(scores.length * 0.1)], scores[Math.floor(scores.length * 0.9)]],
    clear_rate_p11: Number((clearedCount / runs.length).toFixed(4)),
    perfect_rate_p12: Number((perfectCount / runs.length).toFixed(4)),
    mean_coins: Number((sum(coins) / runs.length).toFixed(2)),
    min_coins: coins[0],
    max_coins: coins[coins.length - 1],
    median_duration_sec: Number(durs[Math.floor(durs.length * 0.5)].toFixed(1)),
  };
}

const randomRuns = [];
const memoryRuns = [];
const parityFixtures100 = [];

for (let i = 0; i < N_SEEDS; i++) {
  const seed = BASE_SEED + i;
  const rOut = simulateSingleGame(seed, "random");
  const mOut = simulateSingleGame(seed, "memory");
  randomRuns.push(rOut);
  memoryRuns.push(mOut);

  if (i < 100) {
    parityFixtures100.push({
      seed,
      random_score: rOut.score,
      random_coins: rOut.coins,
      memory_score: mOut.score,
      memory_coins: mOut.coins,
    });
  }
}

const randStat = summarize(randomRuns);
const memStat = summarize(memoryRuns);
const allCoinsMin = Math.min(randStat.min_coins, memStat.min_coins);
const allCoinsMax = Math.max(randStat.max_coins, memStat.max_coins);
const strategyRatio = Number((memStat.mean_score / Math.max(0.01, randStat.mean_score)).toFixed(3));

const report = {
  game_id: GAME_ID,
  version: GAME_VERSION,
  generated_at: new Date().toISOString(),
  seed_start: BASE_SEED,
  shared_seeds: N_SEEDS,
  n_runs: N_SEEDS * 2,
  min_coins: allCoinsMin,
  max_coins: allCoinsMax,
  random_mean_score: randStat.mean_score,
  skilled_mean_score: memStat.mean_score,
  strategy_score_ratio: strategyRatio,
  median_duration_sec: memStat.median_duration_sec,
  policies: {
    random: randStat,
    memory_skilled: memStat,
  },
  thresholds_check: {
    random_mean_in_25_42: randStat.mean_score >= 25 && randStat.mean_score <= 42,
    random_clear_rate_le_0_015: randStat.clear_rate_p11 <= 0.015,
    skilled_mean_in_110_120: memStat.mean_score >= 110 && memStat.mean_score <= 120,
    skilled_clear_rate_ge_0_90: memStat.clear_rate_p11 >= 0.9,
    strategy_ratio_ge_2_8: strategyRatio >= 2.8,
    min_coins_ge_5: allCoinsMin >= 5,
    max_coins_le_80: allCoinsMax <= 80,
  },
  parity_fixtures_first_100: parityFixtures100,
};

const outPath = path.join(__dirname, "mc_balance_report.json");
fs.writeFileSync(outPath, JSON.stringify(report, null, 2) + "\n", "utf-8");

const allPassed = Object.values(report.thresholds_check).every(Boolean);
console.log(
  JSON.stringify(
    {
      n_runs: report.n_runs,
      random_mean_score: report.random_mean_score,
      random_clear_rate: randStat.clear_rate_p11,
      skilled_mean_score: report.skilled_mean_score,
      skilled_clear_rate: memStat.clear_rate_p11,
      skilled_perfect_rate: memStat.perfect_rate_p12,
      strategy_score_ratio: report.strategy_score_ratio,
      coins_range: [report.min_coins, report.max_coins],
      median_duration_sec: report.median_duration_sec,
      all_thresholds_passed: allPassed,
    },
    null,
    2
  )
);

if (!allPassed) {
  process.exit(1);
}
