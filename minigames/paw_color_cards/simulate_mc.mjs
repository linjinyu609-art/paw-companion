#!/usr/bin/env node
/**
 * simulate_mc.mjs
 * 《小窝茶会·彩爪接龙牌 paw_color_cards》16,000 局同源蒙特卡洛验平器：
 * 1) 随机单张策略 vs 汐汐(新手友好档 whale) 4,000 局 -> 验证胜率 >= 48%
 * 2) 连打控色策略 vs 汐汐(新手友好档 whale) 4,000 局 -> 验证胜率 >= 72% 且较随机净增 >= +20%
 * 3) 随机单张策略 vs 奶橘(进阶档 cat) 4,000 局 -> 记录基线
 * 4) 连打控色策略 vs 奶橘(进阶档 cat) 4,000 局 -> 验证较随机单张净增 >= +20%，全程 0 死锁
 */
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { simulateSingleGame, GAME_ID, GAME_VERSION } from "./game_core.mjs";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const N_SEEDS = 4000;
const BASE_SEED = 42;

function summarize(runs) {
  const scores = runs.map((r) => r.score).sort((a, b) => a - b);
  const coins = runs.map((r) => r.coins).sort((a, b) => a - b);
  const durs = runs.map((r) => r.durationSec).sort((a, b) => a - b);
  const sum = (arr) => arr.reduce((a, b) => a + b, 0);
  const wins = runs.filter((r) => r.won).length;
  const deadlocks = runs.filter((r) => r.deadlocked).length;

  return {
    runs: runs.length,
    win_rate: Number((wins / runs.length).toFixed(4)),
    deadlocks,
    mean_score: Number((sum(scores) / runs.length).toFixed(2)),
    median_score: scores[Math.floor(scores.length * 0.5)],
    mean_coins: Number((sum(coins) / runs.length).toFixed(2)),
    min_coins: coins[0],
    max_coins: coins[coins.length - 1],
    median_duration_sec: Number(durs[Math.floor(durs.length * 0.5)].toFixed(1)),
  };
}

const randWhale = [];
const heurWhale = [];
const randCat = [];
const heurCat = [];
const parityFixtures100 = [];

for (let i = 0; i < N_SEEDS; i++) {
  const seed = BASE_SEED + i;
  const rw = simulateSingleGame(seed, "random_single", "whale");
  const hw = simulateSingleGame(seed, "combo_heuristic", "whale");
  const rc = simulateSingleGame(seed, "random_single", "cat");
  const hc = simulateSingleGame(seed, "combo_heuristic", "cat");

  randWhale.push(rw);
  heurWhale.push(hw);
  randCat.push(rc);
  heurCat.push(hc);

  if (i < 100) {
    parityFixtures100.push({
      seed,
      rw_won: rw.won,
      hw_won: hw.won,
      rc_score: rc.score,
      hc_score: hc.score,
      hc_coins: hc.coins,
    });
  }
}

const stRW = summarize(randWhale);
const stHW = summarize(heurWhale);
const stRC = summarize(randCat);
const stHC = summarize(heurCat);

const allGroups = [stRW, stHW, stRC, stHC];
const totalRuns = allGroups.reduce((a, s) => a + s.runs, 0);
const totalDeadlocks = allGroups.reduce((a, s) => a + s.deadlocks, 0);
const minCoins = Math.min(...allGroups.map((s) => s.min_coins));
const maxCoins = Math.max(...allGroups.map((s) => s.max_coins));

const gainVsWhale = Number((stHW.win_rate - stRW.win_rate).toFixed(4));
const gainVsCat = Number((stHC.win_rate - stRC.win_rate).toFixed(4));
const scoreRatioVsCat = Number((stHC.mean_score / Math.max(0.01, stRC.mean_score)).toFixed(3));

const report = {
  game_id: GAME_ID,
  version: GAME_VERSION,
  generated_at: new Date().toISOString(),
  seed_start: BASE_SEED,
  shared_seeds: N_SEEDS,
  n_runs: totalRuns,
  min_coins: minCoins,
  max_coins: maxCoins,
  random_mean_score: stRC.mean_score,
  skilled_mean_score: stHC.mean_score,
  strategy_score_ratio: scoreRatioVsCat,
  win_rate_gain_vs_whale: gainVsWhale,
  win_rate_gain_vs_cat: gainVsCat,
  median_duration_sec: stHC.median_duration_sec,
  total_deadlocks: totalDeadlocks,
  matchups: {
    random_vs_whale_beginner: stRW,
    heuristic_vs_whale_beginner: stHW,
    random_vs_cat_intermediate: stRC,
    heuristic_vs_cat_intermediate: stHC,
  },
  thresholds_check: {
    total_runs_ge_10000: totalRuns >= 10000,
    random_vs_whale_ge_0_48: stRW.win_rate >= 0.48,
    heuristic_vs_whale_ge_0_72: stHW.win_rate >= 0.72,
    gain_vs_whale_ge_0_20: gainVsWhale >= 0.2,
    gain_vs_cat_ge_0_20: gainVsCat >= 0.2,
    score_ratio_ge_1_25: scoreRatioVsCat >= 1.25,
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
      n_runs: totalRuns,
      random_vs_whale: stRW.win_rate,
      heuristic_vs_whale: stHW.win_rate,
      gain_vs_whale: gainVsWhale,
      random_vs_cat: stRC.win_rate,
      heuristic_vs_cat: stHC.win_rate,
      gain_vs_cat: gainVsCat,
      strategy_score_ratio: scoreRatioVsCat,
      coins_range: [minCoins, maxCoins],
      total_deadlocks: totalDeadlocks,
      all_thresholds_passed: allPassed,
    },
    null,
    2
  )
);

if (!allPassed) process.exit(1);
