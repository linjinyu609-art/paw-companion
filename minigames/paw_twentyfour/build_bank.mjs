#!/usr/bin/env node
// build_bank.mjs
// 确定性生成《萌爪算数屋·二十四点》题库 puzzles_bank.mjs：
// 1) 用 game_core 的规范解枚举器穷举全部 715 种无序可重复 1–10 四数组合；
// 2) 按确定性分层判据（入门/进阶/巧思各 36 题，共 108 题）均匀抽样并校验互不重复；
// 3) 输出题库元数据、全部规范解与统一口径说明，便于独立复核。
// 用法：node build_bank.mjs

import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import {
  analyzeNumbers,
  TIER_META,
  GAME_ID,
  VERSION,
} from "./game_core.mjs";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const OUT_PATH = path.join(__dirname, "puzzles_bank.mjs");

const PER_TIER = 36;

function allCombos() {
  const out = [];
  for (let a = 1; a <= 10; a += 1) {
    for (let b = a; b <= 10; b += 1) {
      for (let c = b; c <= 10; c += 1) {
        for (let d = c; d <= 10; d += 1) out.push([a, b, c, d]);
      }
    }
  }
  return out;
}

function sumOf(nums) {
  return nums.reduce((s, v) => s + v, 0);
}

function hasDuplicate(nums) {
  return new Set(nums).size < nums.length;
}

function compareTuples(a, b) {
  for (let i = 0; i < Math.max(a.length, b.length); i += 1) {
    const x = a[i] ?? 0;
    const y = b[i] ?? 0;
    if (x !== y) return x - y;
  }
  return 0;
}

/** 从有序数组里确定性地等距抽样 k 个（不重复）。 */
function pickEvenly(list, k) {
  if (list.length <= k) return list.slice();
  const out = [];
  const used = new Set();
  for (let i = 0; i < k; i += 1) {
    let idx = Math.round((i * (list.length - 1)) / (k - 1));
    while (used.has(idx)) idx = (idx + 1) % list.length;
    used.add(idx);
    out.push(list[idx]);
  }
  return out;
}

function makePuzzle(id, tier, analysis) {
  return {
    id,
    tier,
    tierLabel: TIER_META[tier].label,
    numbers: [...analysis.numbers],
    solutionCount: analysis.solutionCount,
    hasIntegerSolution: analysis.hasIntegerSolution,
    fractionRequired: analysis.fractionRequired,
    integerSolutionCount: analysis.integerSolutionCount,
    fractionSolutionCount: analysis.fractionSolutionCount,
    minParenthesisDepth: analysis.minParenthesisDepth,
    maxParenthesisDepth: analysis.maxParenthesisDepth,
    solutions: analysis.solutions,
    sampleSolution: analysis.sampleSolution,
    integerSampleSolution: analysis.integerSampleSolution,
  };
}

function main() {
  const combos = allCombos();
  if (combos.length !== 715) throw new Error(`expected 715 combos, got ${combos.length}`);

  const rows = combos.map((nums) => ({ nums, analysis: analyzeNumbers(nums) }));
  const solvable = rows.filter((r) => r.analysis.solvable);
  const integerOnly = solvable.filter((r) => r.analysis.hasIntegerSolution);
  const fractionOnly = solvable.filter((r) => r.analysis.fractionRequired);
  const unsolvable = rows.filter((r) => !r.analysis.solvable);

  if (solvable.length !== 566 || integerOnly.length !== 556 || fractionOnly.length !== 10 || unsolvable.length !== 149) {
    throw new Error(
      `组合统计与契约口径不符: solvable=${solvable.length}, intOnly=${integerOnly.length}, fracOnly=${fractionOnly.length}, unsolvable=${unsolvable.length}`
    );
  }

  // --- 入门：整数中间值解且规范解数 5–20（避开过于送分的 20+ 解与过难的 4 解以下） ---
  const starterPoolAll = integerOnly.filter((r) => r.analysis.solutionCount >= 5);
  const starterCore = integerOnly.filter((r) => r.analysis.solutionCount >= 5 && r.analysis.solutionCount <= 20);
  const dupPool = starterCore
    .filter((r) => hasDuplicate(r.nums))
    .sort((x, y) => compareTuples([sumOf(x.nums), ...x.nums], [sumOf(y.nums), ...y.nums]));
  const distinctPool = starterCore
    .filter((r) => !hasDuplicate(r.nums))
    .sort((x, y) =>
      compareTuples(
        [x.analysis.solutionCount, sumOf(x.nums), ...x.nums],
        [y.analysis.solutionCount, sumOf(y.nums), ...y.nums]
      )
    );
  const dupPicked = pickEvenly(dupPool, 12);
  const distinctPicked = pickEvenly(distinctPool, 24);
  if (dupPicked.length < 12 || distinctPicked.length < 24) throw new Error("starter pool too small");
  // 第 1 题固定为含重复数字的入门题，便于 E2E 验证"相等两牌相减得 0 后再除零被拒"
  const starterRows = [];
  for (let i = 0; i < 12; i += 1) {
    starterRows.push(dupPicked[i]);
    starterRows.push(distinctPicked[i]);
  }
  for (let i = 12; i < 24; i += 1) starterRows.push(distinctPicked[i]);

  // --- 进阶：整数中间值解且规范解数 2–4 ---
  const advancedPool = integerOnly
    .filter((r) => r.analysis.solutionCount >= 2 && r.analysis.solutionCount <= 4)
    .sort((x, y) =>
      compareTuples(
        [x.analysis.solutionCount, x.analysis.maxParenthesisDepth, sumOf(x.nums), ...x.nums],
        [y.analysis.solutionCount, y.analysis.maxParenthesisDepth, sumOf(y.nums), ...y.nums]
      )
    );
  const advancedRows = pickEvenly(advancedPool, PER_TIER);

  // --- 巧思：全部 10 道"必须分数中间值"题 + 26 道"唯一解（规范解数=1）"整数题 ---
  const uniqueIntPool = integerOnly
    .filter((r) => r.analysis.solutionCount === 1)
    .sort((x, y) => compareTuples([sumOf(x.nums), ...x.nums], [sumOf(y.nums), ...y.nums]));
  const fracRows = [...fractionOnly].sort((x, y) => compareTuples(x.nums, y.nums));
  const uniquePicked = pickEvenly(uniqueIntPool, 26);
  const cleverRows = [...fracRows, ...uniquePicked];

  const tiers = {
    starter: starterRows,
    advanced: advancedRows,
    clever: cleverRows,
  };

  const usedCombos = new Set();
  const puzzles = [];
  for (const tier of ["starter", "advanced", "clever"]) {
    const rowsTier = tiers[tier];
    if (rowsTier.length !== PER_TIER) throw new Error(`${tier} expected ${PER_TIER}, got ${rowsTier.length}`);
    rowsTier.forEach((row, idx) => {
      const key = row.nums.join(",");
      if (usedCombos.has(key)) throw new Error(`duplicate combo across tiers: ${key}`);
      usedCombos.add(key);
      if (row.analysis.tier !== tier) throw new Error(`tier mismatch for ${key}: ${row.analysis.tier} != ${tier}`);
      const prefix = tier === "starter" ? "tf_s" : tier === "advanced" ? "tf_a" : "tf_c";
      puzzles.push(makePuzzle(`${prefix}${String(idx + 1).padStart(2, "0")}`, tier, row.analysis));
    });
  }

  const bankMeta = {
    gameId: GAME_ID,
    version: VERSION,
    generatedAt: new Date().toISOString(),
    anchorDate: "2026-12-27",
    generator: "minigames/paw_twentyfour/build_bank.mjs（穷举全部 715 组合 + 规范解枚举）",
    totalCombinations: 715,
    solvableCombinations: 566,
    unsolvableCombinations: 149,
    integerOnlyCombinations: 556,
    fractionRequiredCombinations: 10,
    fractionRequiredCombos: fractionOnly.map((r) => r.nums),
    totalPuzzles: puzzles.length,
    tierCounts: { starter: starterRows.length, advanced: advancedRows.length, clever: cleverRows.length },
    uniqueness: "108 道题的无序可重复四数组合两两不同；与全部 715 组合索引一致",
    canonicalSolutionDefinition:
      "把 4 张牌两两合并为表达式二叉树（+ − × ÷，减法/除法按左右顺序），对 + 与 × 做结合律展平并按规范键字典序排序重建（交换律+结合律规范化），− 与 / 保留有序结构；规范键为 S 表达式，如 (/ 6 (- 1 (/ 3 4)))。solutionCount = 去重后精确等于 24 的规范表达式个数。",
    tierRule: {
      starter: TIER_META.starter.rule,
      advanced: TIER_META.advanced.rule,
      clever: TIER_META.clever.rule,
      note: "穷举证明：715 组合中仅 10 组必须使用分数中间值（其余可解题均存在整数中间值解），无法单独支撑 36 题一档；故进阶=整数中间值解且规范解数 2–4，巧思=规范解数=1（含全部 10 道必用分数题）。",
    },
    starterPoolSize: starterPoolAll.length,
    starterSelection: "5≤solutionCount≤20 的整数解题池中，12 道含重复数字（等距）+ 24 道四数互异（等距），交错排列；第 1 题固定为含重复数字题",
    advancedPoolSize: advancedPool.length,
    advancedSelection: "规范解数 2–4 的整数解题池（117 题）按（解数、括号深度、数字和、四元组）排序后等距抽 36 题",
    cleverPoolSize: fractionOnly.length + uniqueIntPool.length,
    cleverSelection: "全部 10 道分数必用题（按四元组排序）+ 87 道唯一解整数题中按（数字和、四元组）排序等距抽 26 题",
  };

  const header = `// puzzles_bank.mjs — 《萌爪算数屋·二十四点 paw_twentyfour》确定性题库（自动生成，请勿手改）
// 由 build_bank.mjs 基于 game_core.mjs 的精确有理数规范解枚举器生成；共 ${puzzles.length} 题（入门/进阶/巧思各 ${PER_TIER} 题）。
// 分层口径：入门=存在整数中间值解且规范解数≥5；进阶=存在整数中间值解且规范解数 2–4；巧思=规范解数=1（含全部 10 道必须分数中间值题）。
// 全量权威统计：715 种无序可重复 1–10 四数组合中，可解 566、有整数中间值解 556、必须分数中间值 10、无解 149。

export const BANK_META = ${JSON.stringify(bankMeta, null, 2)};

export const TIER_ORDER = ["starter", "advanced", "clever"];

export const PUZZLES = ${JSON.stringify(puzzles, null, 2)};

export const PUZZLES_BY_TIER = Object.freeze({
  starter: PUZZLES.filter((p) => p.tier === "starter"),
  advanced: PUZZLES.filter((p) => p.tier === "advanced"),
  clever: PUZZLES.filter((p) => p.tier === "clever"),
});

export default { BANK_META, TIER_ORDER, PUZZLES, PUZZLES_BY_TIER };
`;
  fs.writeFileSync(OUT_PATH, header, "utf8");
  console.log(
    JSON.stringify(
      {
        written: OUT_PATH,
        totalPuzzles: puzzles.length,
        tierCounts: bankMeta.tierCounts,
        starterFirst: puzzles[0].numbers,
        advancedFirst: puzzles.find((p) => p.tier === "advanced").numbers,
        cleverFirst: puzzles.find((p) => p.tier === "clever").numbers,
        pools: { starter: starterPoolAll.length, advanced: advancedPool.length, clever: bankMeta.cleverPoolSize },
      },
      null,
      2
    )
  );
}

main();
