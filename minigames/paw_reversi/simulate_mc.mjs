#!/usr/bin/env node
/**
 * simulate_mc.mjs
 * 《萌爪森林·翻转棋 paw_reversi》15,000 局（3 组 5,000 共享种子）同源蒙特卡洛 AI 梯度与零死局验平器：
 * 1) 随机玩家 vs 汐汐(入门档 whale) 5,000 局 -> 验证新手胜率 >= 50%
 * 2) 随机玩家 vs 奶橘(进阶贪心档 cat) 5,000 局 -> 记录随机胜率与均分
 * 3) 位置启发式玩家 vs 奶橘(进阶贪心档 cat) 5,000 局 -> 验证启发式胜率 >= 70%，且胜率净提升 >= +25 个百分点
 * 4) 位置启发式玩家 vs 雪团(深思高手档 fox) 1,000 局 -> 验证高手档具备挑战深度且零死局
 */
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { simulateSingleGame, GAME_ID, GAME_VERSION } from "./game_core.mjs";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const N_SEEDS = 5000;
const BASE_SEED = 42;

function summarizeMatchup(runs) {
  const scores = runs.map((r) => r.score).sort((a, b) => a - b);
  const coins = runs.map((r) => r.coins).sort((a, b) => a - b);
  const durs = runs.map((r) => r.durationSec).sort((a, b) => a - b);
  const sum = (arr) => arr.reduce((a, b) => a + b, 0);
  const wins = runs.filter((r) => r.outcome === "win").length;
  const draws = runs.filter((r) => r.outcome === "draw").length;
  const losses = runs.filter((r) => r.outcome === "loss").length;
  const deadlocks = runs.filter((r) => r.deadlocked).length;

  return {
    runs: runs.length,
    win_rate: Number((wins / runs.length).toFixed(4)),
    draw_rate: Number((draws / runs.length).toFixed(4)),
    loss_rate: Number((losses / runs.length).toFixed(4)),
    deadlocks,
    mean_score: Number((sum(scores) / runs.length).toFixed(2)),
    median_score: scores[Math.floor(scores.length * 0.5)],
    mean_coins: Number((sum(coins) / runs.length).toFixed(2)),
    min_coins: coins[0],
    max_coins: coins[coins.length - 1],
    median_duration_sec: Number(durs[Math.floor(durs.length * 0.5)].toFixed(1)),
  };
}

const randVsWhale = [];
const randVsCat = [];
const heurVsCat = [];
const heurVsFox = [];
const parityFixtures100 = [];

for (let i = 0; i < N_SEEDS; i++) {
  const seed = BASE_SEED + i;
  const rw = simulateSingleGame(seed, "random", "whale");
  const rc = simulateSingleGame(seed, "random", "cat");
  const hc = simulateSingleGame(seed, "positional", "cat");
  randVsWhale.push(rw);
  randVsCat.push(rc);
  heurVsCat.push(hc);

  if (i < 1000) {
    heurVsFox.push(simulateSingleGame(seed, "positional", "fox"));
  }

  if (i < 100) {
    parityFixtures100.push({
      seed,
      rw_score: rw.score,
      rc_score: rc.score,
      hc_score: hc.score,
      hc_coins: hc.coins,
    });
  }
}

const stRandWhale = summarizeMatchup(randVsWhale);
const stRandCat = summarizeMatchup(randVsCat);
const stHeurCat = summarizeMatchup(heurVsCat);
const stHeurFox = summarizeMatchup(heurVsFox);

const allStats = [stRandWhale, stRandCat, stHeurCat, stHeurFox];
const minCoins = Math.min(...allStats.map((s) => s.min_coins));
const maxCoins = Math.max(...allStats.map((s) => s.max_coins));
const totalDeadlocks = allStats.reduce((acc, s) => acc + s.deadlocks, 0);
const totalRuns = allStats.reduce((acc, s) => acc + s.runs, 0);

const winRateDeltaVsCat = Number((stHeurCat.win_rate - stRandCat.win_rate).toFixed(4));
const strategyScoreRatio = Number((stHeurCat.mean_score / Math.max(0.01, stRandCat.mean_score)).toFixed(3));

const report = {
  game_id: GAME_ID,
  version: GAME_VERSION,
  generated_at: new Date().toISOString(),
  seed_start: BASE_SEED,
  shared_seeds: N_SEEDS,
  n_runs: totalRuns,
  min_coins: minCoins,
  max_coins: maxCoins,
  random_mean_score: stRandCat.mean_score,
  skilled_mean_score: stHeurCat.mean_score,
  strategy_score_ratio: strategyScoreRatio,
  win_rate_delta_vs_greedy_cat: winRateDeltaVsCat,
  median_duration_sec: stHeurCat.median_duration_sec,
  total_deadlocks: totalDeadlocks,
  matchups: {
    random_vs_whale_beginner: stRandWhale,
    random_vs_cat_greedy: stRandCat,
    positional_vs_cat_greedy: stHeurCat,
    positional_vs_fox_master: stHeurFox,
  },
  thresholds_check: {
    total_runs_ge_10000: totalRuns >= 10000,
    beginner_random_win_rate_ge_0_50: stRandWhale.win_rate >= 0.5,
    heuristic_vs_greedy_win_rate_ge_0_70: stHeurCat.win_rate >= 0.7,
    win_rate_gain_vs_greedy_ge_0_25: winRateDeltaVsCat >= 0.25,
    strategy_score_ratio_ge_1_25: strategyScoreRatio >= 1.25,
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
      random_vs_whale_win_rate: stRandWhale.win_rate,
      random_vs_cat_win_rate: stRandCat.win_rate,
      positional_vs_cat_win_rate: stHeurCat.win_rate,
      win_rate_gain_vs_cat: winRateDeltaVsCat,
      positional_vs_fox_win_rate: stHeurFox.win_rate,
      strategy_score_ratio: report.strategy_score_ratio,
      coins_range: [minCoins, maxCoins],
      total_deadlocks: totalDeadlocks,
      all_thresholds_passed: allPassed,
    },
    null,
    2
  )
);

if (!allPassed) process.exit(1);
