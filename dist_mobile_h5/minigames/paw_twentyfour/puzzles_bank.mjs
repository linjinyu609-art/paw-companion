// puzzles_bank.mjs — 《萌爪算数屋·二十四点 paw_twentyfour》确定性题库（自动生成，请勿手改）
// 由 build_bank.mjs 基于 game_core.mjs 的精确有理数规范解枚举器生成；共 108 题（入门/进阶/巧思各 36 题）。
// 分层口径：入门=存在整数中间值解且规范解数≥5；进阶=存在整数中间值解且规范解数 2–4；巧思=规范解数=1（含全部 10 道必须分数中间值题）。
// 全量权威统计：715 种无序可重复 1–10 四数组合中，可解 566、有整数中间值解 556、必须分数中间值 10、无解 149。

export const BANK_META = {
  "gameId": "paw_twentyfour",
  "version": "1.0.0",
  "generatedAt": "2026-12-27T07:38:28.392Z",
  "anchorDate": "2026-12-27",
  "generator": "minigames/paw_twentyfour/build_bank.mjs（穷举全部 715 组合 + 规范解枚举）",
  "totalCombinations": 715,
  "solvableCombinations": 566,
  "unsolvableCombinations": 149,
  "integerOnlyCombinations": 556,
  "fractionRequiredCombinations": 10,
  "fractionRequiredCombos": [
    [
      1,
      3,
      4,
      6
    ],
    [
      1,
      4,
      5,
      6
    ],
    [
      1,
      5,
      5,
      5
    ],
    [
      1,
      6,
      6,
      8
    ],
    [
      2,
      4,
      10,
      10
    ],
    [
      2,
      5,
      5,
      10
    ],
    [
      2,
      7,
      7,
      10
    ],
    [
      3,
      3,
      7,
      7
    ],
    [
      3,
      3,
      8,
      8
    ],
    [
      4,
      4,
      7,
      7
    ]
  ],
  "totalPuzzles": 108,
  "tierCounts": {
    "starter": 36,
    "advanced": 36,
    "clever": 36
  },
  "uniqueness": "108 道题的无序可重复四数组合两两不同；与全部 715 组合索引一致",
  "canonicalSolutionDefinition": "把 4 张牌两两合并为表达式二叉树（+ − × ÷，减法/除法按左右顺序），对 + 与 × 做结合律展平并按规范键字典序排序重建（交换律+结合律规范化），− 与 / 保留有序结构；规范键为 S 表达式，如 (/ 6 (- 1 (/ 3 4)))。solutionCount = 去重后精确等于 24 的规范表达式个数。",
  "tierRule": {
    "starter": "存在整数中间值解，且规范解数 ≥ 5",
    "advanced": "存在整数中间值解，且规范解数为 2–4",
    "clever": "必须使用分数中间值，或规范解数 = 1（唯一解法）",
    "note": "穷举证明：715 组合中仅 10 组必须使用分数中间值（其余可解题均存在整数中间值解），无法单独支撑 36 题一档；故进阶=整数中间值解且规范解数 2–4，巧思=规范解数=1（含全部 10 道必用分数题）。"
  },
  "starterPoolSize": 352,
  "starterSelection": "5≤solutionCount≤20 的整数解题池中，12 道含重复数字（等距）+ 24 道四数互异（等距），交错排列；第 1 题固定为含重复数字题",
  "advancedPoolSize": 117,
  "advancedSelection": "规范解数 2–4 的整数解题池（117 题）按（解数、括号深度、数字和、四元组）排序后等距抽 36 题",
  "cleverPoolSize": 97,
  "cleverSelection": "全部 10 道分数必用题（按四元组排序）+ 87 道唯一解整数题中按（数字和、四元组）排序等距抽 26 题"
};

export const TIER_ORDER = ["starter", "advanced", "clever"];

export const PUZZLES = [
  {
    "id": "tf_s01",
    "tier": "starter",
    "tierLabel": "入门",
    "numbers": [
      1,
      1,
      3,
      6
    ],
    "solutionCount": 11,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 9,
    "fractionSolutionCount": 2,
    "minParenthesisDepth": 2,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((1 + 3) * 1) * 6)",
      "(((1 * 1) + 3) * 6)",
      "(((1 * 3) + 1) * 6)",
      "(((1 + 1) + 6) * 3)",
      "(((1 / 1) + 3) * 6)",
      "(((3 / 1) + 1) * 6)",
      "((1 + 3) * (6 / 1))",
      "(((1 + 3) / 1) * 6)",
      "(((1 + 3) * 6) / 1)",
      "((1 + 3) / (1 / 6))",
      "(6 / (1 / (1 + 3)))"
    ],
    "sampleSolution": "(((1 + 3) * 1) * 6)",
    "integerSampleSolution": "(((1 + 3) * 1) * 6)"
  },
  {
    "id": "tf_s02",
    "tier": "starter",
    "tierLabel": "入门",
    "numbers": [
      3,
      4,
      5,
      6
    ],
    "solutionCount": 5,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 5,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 3,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((3 - 4) + 5) * 6)",
      "(((5 - 4) + 3) * 6)",
      "(((3 + 5) - 4) * 6)",
      "((3 - (4 - 5)) * 6)",
      "((5 - (4 - 3)) * 6)"
    ],
    "sampleSolution": "(((3 - 4) + 5) * 6)",
    "integerSampleSolution": "(((3 - 4) + 5) * 6)"
  },
  {
    "id": "tf_s03",
    "tier": "starter",
    "tierLabel": "入门",
    "numbers": [
      1,
      1,
      4,
      8
    ],
    "solutionCount": 13,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 11,
    "fractionSolutionCount": 2,
    "minParenthesisDepth": 2,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((4 - 1) * 1) * 8)",
      "((1 + 1) * (4 + 8))",
      "(((1 * 4) - 1) * 8)",
      "(((8 - 1) - 1) * 4)",
      "(((4 / 1) - 1) * 8)",
      "((4 - (1 * 1)) * 8)",
      "((4 - (1 / 1)) * 8)",
      "((4 - 1) * (8 / 1))",
      "((8 - (1 + 1)) * 4)",
      "(((4 - 1) / 1) * 8)",
      "(((4 - 1) * 8) / 1)",
      "((4 - 1) / (1 / 8))",
      "(8 / (1 / (4 - 1)))"
    ],
    "sampleSolution": "(((4 - 1) * 1) * 8)",
    "integerSampleSolution": "(((4 - 1) * 1) * 8)"
  },
  {
    "id": "tf_s04",
    "tier": "starter",
    "tierLabel": "入门",
    "numbers": [
      4,
      5,
      6,
      8
    ],
    "solutionCount": 5,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 5,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 3,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((4 - 6) + 5) * 8)",
      "(((5 - 6) + 4) * 8)",
      "(((4 + 5) - 6) * 8)",
      "((4 - (6 - 5)) * 8)",
      "((5 - (6 - 4)) * 8)"
    ],
    "sampleSolution": "(((4 - 6) + 5) * 8)",
    "integerSampleSolution": "(((4 - 6) + 5) * 8)"
  },
  {
    "id": "tf_s05",
    "tier": "starter",
    "tierLabel": "入门",
    "numbers": [
      1,
      4,
      4,
      7
    ],
    "solutionCount": 11,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 9,
    "fractionSolutionCount": 2,
    "minParenthesisDepth": 2,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((4 * 7) - 4) * 1)",
      "(((4 * 4) + 1) + 7)",
      "(((1 * 4) * 7) - 4)",
      "(((4 / 1) * 7) - 4)",
      "(((7 / 1) * 4) - 4)",
      "((4 * 7) - (1 * 4))",
      "((4 * 7) - (4 / 1))",
      "(((4 * 7) / 1) - 4)",
      "((4 / (1 / 7)) - 4)",
      "((7 / (1 / 4)) - 4)",
      "(((4 * 7) - 4) / 1)"
    ],
    "sampleSolution": "(((4 * 7) - 4) * 1)",
    "integerSampleSolution": "(((4 * 7) - 4) * 1)"
  },
  {
    "id": "tf_s06",
    "tier": "starter",
    "tierLabel": "入门",
    "numbers": [
      3,
      7,
      8,
      9
    ],
    "solutionCount": 5,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 5,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 3,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((7 - 8) + 9) * 3)",
      "(((9 - 8) + 7) * 3)",
      "(((7 + 9) - 8) * 3)",
      "((7 - (8 - 9)) * 3)",
      "((9 - (8 - 7)) * 3)"
    ],
    "sampleSolution": "(((7 - 8) + 9) * 3)",
    "integerSampleSolution": "(((7 - 8) + 9) * 3)"
  },
  {
    "id": "tf_s07",
    "tier": "starter",
    "tierLabel": "入门",
    "numbers": [
      1,
      5,
      6,
      6
    ],
    "solutionCount": 10,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 8,
    "fractionSolutionCount": 2,
    "minParenthesisDepth": 2,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((5 * 6) - 6) * 1)",
      "(((1 * 5) * 6) - 6)",
      "(((5 / 1) * 6) - 6)",
      "(((6 / 1) * 5) - 6)",
      "((5 * 6) - (1 * 6))",
      "((5 * 6) - (6 / 1))",
      "(((5 * 6) / 1) - 6)",
      "((5 / (1 / 6)) - 6)",
      "((6 / (1 / 5)) - 6)",
      "(((5 * 6) - 6) / 1)"
    ],
    "sampleSolution": "(((5 * 6) - 6) * 1)",
    "integerSampleSolution": "(((5 * 6) - 6) * 1)"
  },
  {
    "id": "tf_s08",
    "tier": "starter",
    "tierLabel": "入门",
    "numbers": [
      1,
      2,
      4,
      7
    ],
    "solutionCount": 6,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 6,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 3,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((1 + 4) + 7) * 2)",
      "(((1 - 2) + 7) * 4)",
      "(((7 - 2) + 1) * 4)",
      "(((1 + 7) - 2) * 4)",
      "((1 - (2 - 7)) * 4)",
      "((7 - (2 - 1)) * 4)"
    ],
    "sampleSolution": "(((1 + 4) + 7) * 2)",
    "integerSampleSolution": "(((1 + 4) + 7) * 2)"
  },
  {
    "id": "tf_s09",
    "tier": "starter",
    "tierLabel": "入门",
    "numbers": [
      4,
      5,
      5,
      5
    ],
    "solutionCount": 6,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 6,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 2,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((5 / 5) + 5) * 4)",
      "((5 * 5) + (4 - 5))",
      "(((5 * 5) - 5) + 4)",
      "((5 * 5) - (5 - 4))",
      "(((5 * 5) + 4) - 5)",
      "(4 - (5 - (5 * 5)))"
    ],
    "sampleSolution": "(((5 / 5) + 5) * 4)",
    "integerSampleSolution": "(((5 / 5) + 5) * 4)"
  },
  {
    "id": "tf_s10",
    "tier": "starter",
    "tierLabel": "入门",
    "numbers": [
      1,
      2,
      7,
      9
    ],
    "solutionCount": 6,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 6,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 2,
    "maxParenthesisDepth": 3,
    "solutions": [
      "((2 * 9) + (7 - 1))",
      "(((2 * 7) + 1) + 9)",
      "(((2 * 9) - 1) + 7)",
      "((2 * 9) - (1 - 7))",
      "(((2 * 9) + 7) - 1)",
      "(7 - (1 - (2 * 9)))"
    ],
    "sampleSolution": "((2 * 9) + (7 - 1))",
    "integerSampleSolution": "((2 * 9) + (7 - 1))"
  },
  {
    "id": "tf_s11",
    "tier": "starter",
    "tierLabel": "入门",
    "numbers": [
      3,
      3,
      5,
      10
    ],
    "solutionCount": 7,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 6,
    "fractionSolutionCount": 1,
    "minParenthesisDepth": 3,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((10 - 5) + 3) * 3)",
      "(((3 - 5) + 10) * 3)",
      "(((10 + 3) - 5) * 3)",
      "((10 - (5 - 3)) * 3)",
      "((3 - (5 - 10)) * 3)",
      "((3 - (3 / 5)) * 10)",
      "(((3 * 3) + 10) + 5)"
    ],
    "sampleSolution": "(((10 - 5) + 3) * 3)",
    "integerSampleSolution": "(((10 - 5) + 3) * 3)"
  },
  {
    "id": "tf_s12",
    "tier": "starter",
    "tierLabel": "入门",
    "numbers": [
      2,
      3,
      8,
      9
    ],
    "solutionCount": 6,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 4,
    "fractionSolutionCount": 2,
    "minParenthesisDepth": 2,
    "maxParenthesisDepth": 3,
    "solutions": [
      "((9 - (2 * 3)) * 8)",
      "((9 - 3) * (8 / 2))",
      "(((9 - 3) / 2) * 8)",
      "(((9 - 3) * 8) / 2)",
      "((9 - 3) / (2 / 8))",
      "(8 / (2 / (9 - 3)))"
    ],
    "sampleSolution": "((9 - (2 * 3)) * 8)",
    "integerSampleSolution": "((9 - (2 * 3)) * 8)"
  },
  {
    "id": "tf_s13",
    "tier": "starter",
    "tierLabel": "入门",
    "numbers": [
      4,
      4,
      6,
      8
    ],
    "solutionCount": 6,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 6,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 2,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((4 - 6) + 8) * 4)",
      "(((8 - 6) + 4) * 4)",
      "((4 + 8) * (6 - 4))",
      "(((4 + 8) - 6) * 4)",
      "((4 - (6 - 8)) * 4)",
      "((8 - (6 - 4)) * 4)"
    ],
    "sampleSolution": "(((4 - 6) + 8) * 4)",
    "integerSampleSolution": "(((4 - 6) + 8) * 4)"
  },
  {
    "id": "tf_s14",
    "tier": "starter",
    "tierLabel": "入门",
    "numbers": [
      2,
      6,
      7,
      8
    ],
    "solutionCount": 6,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 6,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 3,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((2 - 6) + 7) * 8)",
      "(((7 - 6) + 2) * 8)",
      "(((2 + 7) - 6) * 8)",
      "((2 - (6 - 7)) * 8)",
      "((7 - (6 - 2)) * 8)",
      "(((7 + 8) * 2) - 6)"
    ],
    "sampleSolution": "(((2 - 6) + 7) * 8)",
    "integerSampleSolution": "(((2 - 6) + 7) * 8)"
  },
  {
    "id": "tf_s15",
    "tier": "starter",
    "tierLabel": "入门",
    "numbers": [
      4,
      4,
      8,
      8
    ],
    "solutionCount": 9,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 7,
    "fractionSolutionCount": 2,
    "minParenthesisDepth": 2,
    "maxParenthesisDepth": 3,
    "solutions": [
      "((4 + 8) * (8 / 4))",
      "((8 - (8 / 4)) * 4)",
      "(((4 + 8) / 4) * 8)",
      "(((8 - 4) * 4) + 8)",
      "(((4 + 4) + 8) + 8)",
      "(8 - ((4 - 8) * 4))",
      "(((4 + 8) * 8) / 4)",
      "((4 + 8) / (4 / 8))",
      "(8 / (4 / (4 + 8)))"
    ],
    "sampleSolution": "((4 + 8) * (8 / 4))",
    "integerSampleSolution": "((4 + 8) * (8 / 4))"
  },
  {
    "id": "tf_s16",
    "tier": "starter",
    "tierLabel": "入门",
    "numbers": [
      2,
      3,
      4,
      7
    ],
    "solutionCount": 7,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 7,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 2,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((2 - 3) + 7) * 4)",
      "(((7 - 3) + 2) * 4)",
      "((2 + 4) * (7 - 3))",
      "(((2 + 7) - 3) * 4)",
      "((2 - (3 - 7)) * 4)",
      "((7 - (3 - 2)) * 4)",
      "(((3 + 7) * 2) + 4)"
    ],
    "sampleSolution": "(((2 - 3) + 7) * 4)",
    "integerSampleSolution": "(((2 - 3) + 7) * 4)"
  },
  {
    "id": "tf_s17",
    "tier": "starter",
    "tierLabel": "入门",
    "numbers": [
      2,
      8,
      8,
      8
    ],
    "solutionCount": 5,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 4,
    "fractionSolutionCount": 1,
    "minParenthesisDepth": 3,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((8 / 8) + 2) * 8)",
      "(((8 + 8) * 2) - 8)",
      "(((8 / 2) * 8) - 8)",
      "(((8 * 8) / 2) - 8)",
      "((8 / (2 / 8)) - 8)"
    ],
    "sampleSolution": "(((8 / 8) + 2) * 8)",
    "integerSampleSolution": "(((8 / 8) + 2) * 8)"
  },
  {
    "id": "tf_s18",
    "tier": "starter",
    "tierLabel": "入门",
    "numbers": [
      2,
      4,
      5,
      9
    ],
    "solutionCount": 7,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 7,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 2,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((2 - 5) + 9) * 4)",
      "(((9 - 5) + 2) * 4)",
      "((2 + 4) * (9 - 5))",
      "(((2 + 9) - 5) * 4)",
      "((2 - (5 - 9)) * 4)",
      "((9 - (5 - 2)) * 4)",
      "(((5 + 9) * 2) - 4)"
    ],
    "sampleSolution": "(((2 - 5) + 9) * 4)",
    "integerSampleSolution": "(((2 - 5) + 9) * 4)"
  },
  {
    "id": "tf_s19",
    "tier": "starter",
    "tierLabel": "入门",
    "numbers": [
      6,
      6,
      6,
      9
    ],
    "solutionCount": 9,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 4,
    "fractionSolutionCount": 5,
    "minParenthesisDepth": 2,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((6 / 9) * 6) * 6)",
      "(((6 * 6) / 9) * 6)",
      "((6 / (9 / 6)) * 6)",
      "(((9 - 6) * 6) + 6)",
      "(6 - ((6 - 9) * 6))",
      "(((6 * 6) * 6) / 9)",
      "((6 * 6) / (9 / 6))",
      "(6 / ((9 / 6) / 6))",
      "(6 / (9 / (6 * 6)))"
    ],
    "sampleSolution": "(((6 / 9) * 6) * 6)",
    "integerSampleSolution": "(((6 * 6) / 9) * 6)"
  },
  {
    "id": "tf_s20",
    "tier": "starter",
    "tierLabel": "入门",
    "numbers": [
      3,
      5,
      9,
      10
    ],
    "solutionCount": 7,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 4,
    "fractionSolutionCount": 3,
    "minParenthesisDepth": 2,
    "maxParenthesisDepth": 3,
    "solutions": [
      "((3 + 9) * (10 / 5))",
      "(((3 + 9) / 5) * 10)",
      "(((10 - 5) * 3) + 9)",
      "(9 - ((5 - 10) * 3))",
      "(((3 + 9) * 10) / 5)",
      "((3 + 9) / (5 / 10))",
      "(10 / (5 / (3 + 9)))"
    ],
    "sampleSolution": "((3 + 9) * (10 / 5))",
    "integerSampleSolution": "((3 + 9) * (10 / 5))"
  },
  {
    "id": "tf_s21",
    "tier": "starter",
    "tierLabel": "入门",
    "numbers": [
      3,
      9,
      9,
      9
    ],
    "solutionCount": 9,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 9,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 2,
    "maxParenthesisDepth": 3,
    "solutions": [
      "((9 - (9 / 9)) * 3)",
      "(((9 - 3) + 9) + 9)",
      "(((9 + 9) - 3) + 9)",
      "((9 - (3 - 9)) + 9)",
      "(((9 + 9) + 9) - 3)",
      "((9 + 9) - (3 - 9))",
      "(9 - ((3 - 9) - 9))",
      "(9 - (3 - (9 + 9)))",
      "(((9 * 9) - 9) / 3)"
    ],
    "sampleSolution": "((9 - (9 / 9)) * 3)",
    "integerSampleSolution": "((9 - (9 / 9)) * 3)"
  },
  {
    "id": "tf_s22",
    "tier": "starter",
    "tierLabel": "入门",
    "numbers": [
      1,
      3,
      6,
      9
    ],
    "solutionCount": 8,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 8,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 2,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((9 / 3) + 1) * 6)",
      "((1 - 9) * (3 - 6))",
      "((6 - 3) * (9 - 1))",
      "(((3 - 1) * 9) + 6)",
      "(((6 - 1) * 3) + 9)",
      "(((1 + 9) * 3) - 6)",
      "(6 - ((1 - 3) * 9))",
      "(9 - ((1 - 6) * 3))"
    ],
    "sampleSolution": "(((9 / 3) + 1) * 6)",
    "integerSampleSolution": "(((9 / 3) + 1) * 6)"
  },
  {
    "id": "tf_s23",
    "tier": "starter",
    "tierLabel": "入门",
    "numbers": [
      6,
      10,
      10,
      10
    ],
    "solutionCount": 7,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 7,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 2,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((10 - 6) + 10) + 10)",
      "(((10 + 10) - 6) + 10)",
      "((10 - (6 - 10)) + 10)",
      "(((10 + 10) + 10) - 6)",
      "((10 + 10) - (6 - 10))",
      "(10 - ((6 - 10) - 10))",
      "(10 - (6 - (10 + 10)))"
    ],
    "sampleSolution": "(((10 - 6) + 10) + 10)",
    "integerSampleSolution": "(((10 - 6) + 10) + 10)"
  },
  {
    "id": "tf_s24",
    "tier": "starter",
    "tierLabel": "入门",
    "numbers": [
      2,
      6,
      7,
      9
    ],
    "solutionCount": 8,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 8,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 2,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((9 - 7) * 2) * 6)",
      "(((2 - 7) + 9) * 6)",
      "(((9 - 7) + 2) * 6)",
      "(((2 + 9) - 7) * 6)",
      "((2 - (7 - 9)) * 6)",
      "((9 - (7 - 2)) * 6)",
      "(((2 + 6) + 7) + 9)",
      "((6 * 7) - (2 * 9))"
    ],
    "sampleSolution": "(((9 - 7) * 2) * 6)",
    "integerSampleSolution": "(((9 - 7) * 2) * 6)"
  },
  {
    "id": "tf_s25",
    "tier": "starter",
    "tierLabel": "入门",
    "numbers": [
      1,
      2,
      4,
      9
    ],
    "solutionCount": 9,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 9,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 3,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((4 - 1) + 9) * 2)",
      "(((9 - 1) + 4) * 2)",
      "(((4 + 9) - 1) * 2)",
      "(((9 - 1) - 2) * 4)",
      "(((9 - 2) - 1) * 4)",
      "((4 - (1 - 9)) * 2)",
      "((9 - (1 + 2)) * 4)",
      "((9 - (1 - 4)) * 2)",
      "(((1 + 9) * 2) + 4)"
    ],
    "sampleSolution": "(((4 - 1) + 9) * 2)",
    "integerSampleSolution": "(((4 - 1) + 9) * 2)"
  },
  {
    "id": "tf_s26",
    "tier": "starter",
    "tierLabel": "入门",
    "numbers": [
      1,
      2,
      7,
      10
    ],
    "solutionCount": 10,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 8,
    "fractionSolutionCount": 2,
    "minParenthesisDepth": 2,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((2 * 7) + 10) * 1)",
      "(((1 * 2) * 7) + 10)",
      "(((2 / 1) * 7) + 10)",
      "(((7 / 1) * 2) + 10)",
      "((1 * 10) + (2 * 7))",
      "((2 * 7) + (10 / 1))",
      "(((2 * 7) / 1) + 10)",
      "((2 / (1 / 7)) + 10)",
      "((7 / (1 / 2)) + 10)",
      "(((2 * 7) + 10) / 1)"
    ],
    "sampleSolution": "(((2 * 7) + 10) * 1)",
    "integerSampleSolution": "(((2 * 7) + 10) * 1)"
  },
  {
    "id": "tf_s27",
    "tier": "starter",
    "tierLabel": "入门",
    "numbers": [
      3,
      4,
      8,
      10
    ],
    "solutionCount": 10,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 7,
    "fractionSolutionCount": 3,
    "minParenthesisDepth": 2,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((10 - 8) * 3) * 4)",
      "((10 + 8) * (4 / 3))",
      "(((10 - 3) - 4) * 8)",
      "(((10 - 4) - 3) * 8)",
      "((10 - (3 + 4)) * 8)",
      "((10 - (8 / 4)) * 3)",
      "(((10 + 8) / 3) * 4)",
      "(((10 + 8) * 4) / 3)",
      "((10 + 8) / (3 / 4))",
      "(4 / (3 / (10 + 8)))"
    ],
    "sampleSolution": "(((10 - 8) * 3) * 4)",
    "integerSampleSolution": "(((10 - 8) * 3) * 4)"
  },
  {
    "id": "tf_s28",
    "tier": "starter",
    "tierLabel": "入门",
    "numbers": [
      2,
      3,
      4,
      10
    ],
    "solutionCount": 11,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 11,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 2,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((10 - 4) + 2) * 3)",
      "(((2 - 4) + 10) * 3)",
      "(((10 + 2) - 4) * 3)",
      "((10 - (4 - 2)) * 3)",
      "((10 - (4 / 2)) * 3)",
      "((2 - (4 - 10)) * 3)",
      "(((3 + 4) * 2) + 10)",
      "(((3 * 4) + 10) + 2)",
      "((10 * 3) - (2 + 4))",
      "(((10 * 3) - 2) - 4)",
      "(((10 * 3) - 4) - 2)"
    ],
    "sampleSolution": "(((10 - 4) + 2) * 3)",
    "integerSampleSolution": "(((10 - 4) + 2) * 3)"
  },
  {
    "id": "tf_s29",
    "tier": "starter",
    "tierLabel": "入门",
    "numbers": [
      3,
      7,
      9,
      10
    ],
    "solutionCount": 11,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 11,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 2,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((10 - 9) + 7) * 3)",
      "(((7 - 9) + 10) * 3)",
      "(((10 + 7) - 9) * 3)",
      "((10 - (9 - 7)) * 3)",
      "((7 - (9 - 10)) * 3)",
      "((3 * 9) + (7 - 10))",
      "(((3 * 9) - 10) + 7)",
      "(((10 - 7) * 9) - 3)",
      "((3 * 9) - (10 - 7))",
      "(((3 * 9) + 7) - 10)",
      "(7 - (10 - (3 * 9)))"
    ],
    "sampleSolution": "(((10 - 9) + 7) * 3)",
    "integerSampleSolution": "(((10 - 9) + 7) * 3)"
  },
  {
    "id": "tf_s30",
    "tier": "starter",
    "tierLabel": "入门",
    "numbers": [
      1,
      6,
      8,
      9
    ],
    "solutionCount": 12,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 9,
    "fractionSolutionCount": 3,
    "minParenthesisDepth": 2,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((9 - 6) * 1) * 8)",
      "(((1 * 9) - 6) * 8)",
      "(((9 / 1) - 6) * 8)",
      "((9 - (1 * 6)) * 8)",
      "((9 - (6 / 1)) * 8)",
      "((9 - 6) * (8 / 1))",
      "(((9 - 6) / 1) * 8)",
      "(((1 + 6) + 8) + 9)",
      "(((9 - 6) * 8) / 1)",
      "((9 - 6) / (1 / 8))",
      "(8 / (1 - (6 / 9)))",
      "(8 / (1 / (9 - 6)))"
    ],
    "sampleSolution": "(((9 - 6) * 1) * 8)",
    "integerSampleSolution": "(((9 - 6) * 1) * 8)"
  },
  {
    "id": "tf_s31",
    "tier": "starter",
    "tierLabel": "入门",
    "numbers": [
      1,
      2,
      4,
      10
    ],
    "solutionCount": 13,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 11,
    "fractionSolutionCount": 2,
    "minParenthesisDepth": 2,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((10 * 2) + 4) * 1)",
      "(((10 / 2) + 1) * 4)",
      "((1 - 4) * (2 - 10))",
      "((10 - 2) * (4 - 1))",
      "(((1 * 10) * 2) + 4)",
      "(((10 / 1) * 2) + 4)",
      "(((2 / 1) * 10) + 4)",
      "((1 * 4) + (10 * 2))",
      "((10 * 2) + (4 / 1))",
      "(((10 * 2) / 1) + 4)",
      "((10 / (1 / 2)) + 4)",
      "((2 / (1 / 10)) + 4)",
      "(((10 * 2) + 4) / 1)"
    ],
    "sampleSolution": "(((10 * 2) + 4) * 1)",
    "integerSampleSolution": "(((10 * 2) + 4) * 1)"
  },
  {
    "id": "tf_s32",
    "tier": "starter",
    "tierLabel": "入门",
    "numbers": [
      4,
      5,
      6,
      10
    ],
    "solutionCount": 13,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 13,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 2,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((10 - 6) * 5) + 4)",
      "((4 * 5) + (10 - 6))",
      "((5 * 6) + (4 - 10))",
      "(((4 * 5) - 6) + 10)",
      "(((5 * 6) - 10) + 4)",
      "(((10 - 4) * 5) - 6)",
      "((4 * 5) - (6 - 10))",
      "((5 * 6) - (10 - 4))",
      "(((4 * 5) + 10) - 6)",
      "(((5 * 6) + 4) - 10)",
      "(10 - (6 - (4 * 5)))",
      "(4 - ((6 - 10) * 5))",
      "(4 - (10 - (5 * 6)))"
    ],
    "sampleSolution": "(((10 - 6) * 5) + 4)",
    "integerSampleSolution": "(((10 - 6) * 5) + 4)"
  },
  {
    "id": "tf_s33",
    "tier": "starter",
    "tierLabel": "入门",
    "numbers": [
      1,
      2,
      6,
      9
    ],
    "solutionCount": 15,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 11,
    "fractionSolutionCount": 4,
    "minParenthesisDepth": 2,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((2 * 9) + 6) * 1)",
      "((9 - 1) * (6 / 2))",
      "(((9 - 1) / 2) * 6)",
      "(((1 * 2) * 9) + 6)",
      "(((2 / 1) * 9) + 6)",
      "(((9 / 1) * 2) + 6)",
      "((1 * 6) + (2 * 9))",
      "((2 * 9) + (6 / 1))",
      "(((2 * 9) / 1) + 6)",
      "((2 / (1 / 9)) + 6)",
      "((9 / (1 / 2)) + 6)",
      "(((9 - 1) * 6) / 2)",
      "(((2 * 9) + 6) / 1)",
      "((9 - 1) / (2 / 6))",
      "(6 / (2 / (9 - 1)))"
    ],
    "sampleSolution": "(((2 * 9) + 6) * 1)",
    "integerSampleSolution": "(((2 * 9) + 6) * 1)"
  },
  {
    "id": "tf_s34",
    "tier": "starter",
    "tierLabel": "入门",
    "numbers": [
      1,
      4,
      7,
      8
    ],
    "solutionCount": 16,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 14,
    "fractionSolutionCount": 2,
    "minParenthesisDepth": 2,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((7 - 4) * 1) * 8)",
      "(((1 * 7) - 4) * 8)",
      "(((7 / 1) - 4) * 8)",
      "((1 - 7) * (4 - 8))",
      "((7 - (1 * 4)) * 8)",
      "((7 - (4 / 1)) * 8)",
      "((7 - 1) * (8 - 4))",
      "((7 - 4) * (8 / 1))",
      "(((7 - 4) / 1) * 8)",
      "(((1 + 7) * 4) - 8)",
      "((4 * 8) - (1 + 7))",
      "(((4 * 8) - 1) - 7)",
      "(((4 * 8) - 7) - 1)",
      "(((7 - 4) * 8) / 1)",
      "((7 - 4) / (1 / 8))",
      "(8 / (1 / (7 - 4)))"
    ],
    "sampleSolution": "(((7 - 4) * 1) * 8)",
    "integerSampleSolution": "(((7 - 4) * 1) * 8)"
  },
  {
    "id": "tf_s35",
    "tier": "starter",
    "tierLabel": "入门",
    "numbers": [
      2,
      3,
      4,
      6
    ],
    "solutionCount": 18,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 16,
    "fractionSolutionCount": 2,
    "minParenthesisDepth": 2,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((3 - 2) * 4) * 6)",
      "(((6 - 3) * 2) * 4)",
      "(((4 - 2) + 6) * 3)",
      "(((6 - 2) + 4) * 3)",
      "(((4 / 2) + 6) * 3)",
      "(((6 / 2) + 3) * 4)",
      "(((2 * 6) - 4) * 3)",
      "(((4 + 6) - 2) * 3)",
      "((4 - (2 - 6)) * 3)",
      "((6 - (2 - 4)) * 3)",
      "((4 / (3 - 2)) * 6)",
      "((6 / (3 - 2)) * 4)",
      "(((2 + 4) * 3) + 6)",
      "((2 * 6) + (3 * 4))",
      "(((3 * 6) + 2) + 4)",
      "((4 * 6) / (3 - 2))",
      "(4 / ((3 - 2) / 6))",
      "(6 / ((3 - 2) / 4))"
    ],
    "sampleSolution": "(((3 - 2) * 4) * 6)",
    "integerSampleSolution": "(((3 - 2) * 4) * 6)"
  },
  {
    "id": "tf_s36",
    "tier": "starter",
    "tierLabel": "入门",
    "numbers": [
      1,
      7,
      8,
      9
    ],
    "solutionCount": 19,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 19,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 3,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((7 + 8) + 9) * 1)",
      "(((1 - 7) + 9) * 8)",
      "(((9 - 7) + 1) * 8)",
      "(((1 + 9) - 7) * 8)",
      "((1 - (7 - 9)) * 8)",
      "((9 - (7 - 1)) * 8)",
      "(((7 + 8) * 1) + 9)",
      "(((7 + 9) * 1) + 8)",
      "(((8 + 9) * 1) + 7)",
      "(((1 * 7) + 8) + 9)",
      "(((1 * 8) + 7) + 9)",
      "(((1 * 9) + 7) + 8)",
      "(((7 / 1) + 8) + 9)",
      "(((8 / 1) + 7) + 9)",
      "(((9 / 1) + 7) + 8)",
      "(((7 + 8) / 1) + 9)",
      "(((7 + 9) / 1) + 8)",
      "(((8 + 9) / 1) + 7)",
      "(((7 + 8) + 9) / 1)"
    ],
    "sampleSolution": "(((7 + 8) + 9) * 1)",
    "integerSampleSolution": "(((7 + 8) + 9) * 1)"
  },
  {
    "id": "tf_a01",
    "tier": "advanced",
    "tierLabel": "进阶",
    "numbers": [
      1,
      1,
      4,
      9
    ],
    "solutionCount": 2,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 2,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 2,
    "maxParenthesisDepth": 2,
    "solutions": [
      "((1 - 4) * (1 - 9))",
      "((4 - 1) * (9 - 1))"
    ],
    "sampleSolution": "((1 - 4) * (1 - 9))",
    "integerSampleSolution": "((1 - 4) * (1 - 9))"
  },
  {
    "id": "tf_a02",
    "tier": "advanced",
    "tierLabel": "进阶",
    "numbers": [
      1,
      4,
      7,
      9
    ],
    "solutionCount": 2,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 2,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 2,
    "maxParenthesisDepth": 2,
    "solutions": [
      "((1 - 9) * (4 - 7))",
      "((7 - 4) * (9 - 1))"
    ],
    "sampleSolution": "((1 - 9) * (4 - 7))",
    "integerSampleSolution": "((1 - 9) * (4 - 7))"
  },
  {
    "id": "tf_a03",
    "tier": "advanced",
    "tierLabel": "进阶",
    "numbers": [
      1,
      1,
      2,
      6
    ],
    "solutionCount": 2,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 2,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 3,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((1 + 1) * 2) * 6)",
      "(((1 + 1) + 2) * 6)"
    ],
    "sampleSolution": "(((1 + 1) * 2) * 6)",
    "integerSampleSolution": "(((1 + 1) * 2) * 6)"
  },
  {
    "id": "tf_a04",
    "tier": "advanced",
    "tierLabel": "进阶",
    "numbers": [
      2,
      2,
      3,
      4
    ],
    "solutionCount": 2,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 2,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 3,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((2 * 2) + 4) * 3)",
      "(((2 + 2) + 4) * 3)"
    ],
    "sampleSolution": "(((2 * 2) + 4) * 3)",
    "integerSampleSolution": "(((2 * 2) + 4) * 3)"
  },
  {
    "id": "tf_a05",
    "tier": "advanced",
    "tierLabel": "进阶",
    "numbers": [
      2,
      2,
      4,
      4
    ],
    "solutionCount": 2,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 2,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 3,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((2 * 4) + 4) * 2)",
      "(((2 * 4) - 2) * 4)"
    ],
    "sampleSolution": "(((2 * 4) + 4) * 2)",
    "integerSampleSolution": "(((2 * 4) + 4) * 2)"
  },
  {
    "id": "tf_a06",
    "tier": "advanced",
    "tierLabel": "进阶",
    "numbers": [
      1,
      1,
      2,
      10
    ],
    "solutionCount": 2,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 2,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 2,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((1 + 1) + 10) * 2)",
      "((1 + 1) * (10 + 2))"
    ],
    "sampleSolution": "(((1 + 1) + 10) * 2)",
    "integerSampleSolution": "(((1 + 1) + 10) * 2)"
  },
  {
    "id": "tf_a07",
    "tier": "advanced",
    "tierLabel": "进阶",
    "numbers": [
      3,
      3,
      4,
      4
    ],
    "solutionCount": 2,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 2,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 2,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((3 * 4) - 4) * 3)",
      "((3 * 4) + (3 * 4))"
    ],
    "sampleSolution": "(((3 * 4) - 4) * 3)",
    "integerSampleSolution": "(((3 * 4) - 4) * 3)"
  },
  {
    "id": "tf_a08",
    "tier": "advanced",
    "tierLabel": "进阶",
    "numbers": [
      1,
      3,
      5,
      6
    ],
    "solutionCount": 2,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 2,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 3,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((1 + 5) * 3) + 6)",
      "(((3 * 6) + 1) + 5)"
    ],
    "sampleSolution": "(((1 + 5) * 3) + 6)",
    "integerSampleSolution": "(((1 + 5) * 3) + 6)"
  },
  {
    "id": "tf_a09",
    "tier": "advanced",
    "tierLabel": "进阶",
    "numbers": [
      2,
      2,
      6,
      7
    ],
    "solutionCount": 2,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 2,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 3,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((2 + 7) * 2) + 6)",
      "(((6 + 7) * 2) - 2)"
    ],
    "sampleSolution": "(((2 + 7) * 2) + 6)",
    "integerSampleSolution": "(((2 + 7) * 2) + 6)"
  },
  {
    "id": "tf_a10",
    "tier": "advanced",
    "tierLabel": "进阶",
    "numbers": [
      3,
      5,
      5,
      6
    ],
    "solutionCount": 2,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 2,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 3,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((5 / 5) + 3) * 6)",
      "(((5 + 5) * 3) - 6)"
    ],
    "sampleSolution": "(((5 / 5) + 3) * 6)",
    "integerSampleSolution": "(((5 / 5) + 3) * 6)"
  },
  {
    "id": "tf_a11",
    "tier": "advanced",
    "tierLabel": "进阶",
    "numbers": [
      1,
      2,
      8,
      10
    ],
    "solutionCount": 2,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 2,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 3,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((8 - 1) * 2) + 10)",
      "(10 - ((1 - 8) * 2))"
    ],
    "sampleSolution": "(((8 - 1) * 2) + 10)",
    "integerSampleSolution": "(((8 - 1) * 2) + 10)"
  },
  {
    "id": "tf_a12",
    "tier": "advanced",
    "tierLabel": "进阶",
    "numbers": [
      3,
      5,
      5,
      9
    ],
    "solutionCount": 2,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 1,
    "fractionSolutionCount": 1,
    "minParenthesisDepth": 3,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((9 / 5) + 3) * 5)",
      "((9 - (5 / 5)) * 3)"
    ],
    "sampleSolution": "(((9 / 5) + 3) * 5)",
    "integerSampleSolution": "((9 - (5 / 5)) * 3)"
  },
  {
    "id": "tf_a13",
    "tier": "advanced",
    "tierLabel": "进阶",
    "numbers": [
      1,
      5,
      8,
      10
    ],
    "solutionCount": 2,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 2,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 3,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((10 / 5) + 1) * 8)",
      "(((1 + 10) + 5) + 8)"
    ],
    "sampleSolution": "(((10 / 5) + 1) * 8)",
    "integerSampleSolution": "(((10 / 5) + 1) * 8)"
  },
  {
    "id": "tf_a14",
    "tier": "advanced",
    "tierLabel": "进阶",
    "numbers": [
      3,
      3,
      8,
      10
    ],
    "solutionCount": 2,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 1,
    "fractionSolutionCount": 1,
    "minParenthesisDepth": 3,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((10 + 3) + 3) + 8)",
      "(8 / ((10 / 3) - 3))"
    ],
    "sampleSolution": "(((10 + 3) + 3) + 8)",
    "integerSampleSolution": "(((10 + 3) + 3) + 8)"
  },
  {
    "id": "tf_a15",
    "tier": "advanced",
    "tierLabel": "进阶",
    "numbers": [
      2,
      3,
      10,
      10
    ],
    "solutionCount": 2,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 2,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 3,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((10 - 3) * 2) + 10)",
      "(10 - ((3 - 10) * 2))"
    ],
    "sampleSolution": "(((10 - 3) * 2) + 10)",
    "integerSampleSolution": "(((10 - 3) * 2) + 10)"
  },
  {
    "id": "tf_a16",
    "tier": "advanced",
    "tierLabel": "进阶",
    "numbers": [
      4,
      5,
      7,
      10
    ],
    "solutionCount": 2,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 2,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 3,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((7 - 5) * 10) + 4)",
      "(4 - ((5 - 7) * 10))"
    ],
    "sampleSolution": "(((7 - 5) * 10) + 4)",
    "integerSampleSolution": "(((7 - 5) * 10) + 4)"
  },
  {
    "id": "tf_a17",
    "tier": "advanced",
    "tierLabel": "进阶",
    "numbers": [
      5,
      7,
      7,
      10
    ],
    "solutionCount": 2,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 2,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 3,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((7 - 5) * 7) + 10)",
      "(10 - ((5 - 7) * 7))"
    ],
    "sampleSolution": "(((7 - 5) * 7) + 10)",
    "integerSampleSolution": "(((7 - 5) * 7) + 10)"
  },
  {
    "id": "tf_a18",
    "tier": "advanced",
    "tierLabel": "进阶",
    "numbers": [
      5,
      7,
      9,
      10
    ],
    "solutionCount": 2,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 2,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 3,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((10 - 7) * 5) + 9)",
      "(9 - ((7 - 10) * 5))"
    ],
    "sampleSolution": "(((10 - 7) * 5) + 9)",
    "integerSampleSolution": "(((10 - 7) * 5) + 9)"
  },
  {
    "id": "tf_a19",
    "tier": "advanced",
    "tierLabel": "进阶",
    "numbers": [
      8,
      8,
      8,
      10
    ],
    "solutionCount": 2,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 2,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 3,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((10 - 8) * 8) + 8)",
      "(8 - ((8 - 10) * 8))"
    ],
    "sampleSolution": "(((10 - 8) * 8) + 8)",
    "integerSampleSolution": "(((10 - 8) * 8) + 8)"
  },
  {
    "id": "tf_a20",
    "tier": "advanced",
    "tierLabel": "进阶",
    "numbers": [
      2,
      2,
      3,
      3
    ],
    "solutionCount": 3,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 3,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 2,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((3 + 3) * 2) * 2)",
      "(((2 * 3) + 2) * 3)",
      "((2 + 2) * (3 + 3))"
    ],
    "sampleSolution": "(((3 + 3) * 2) * 2)",
    "integerSampleSolution": "(((3 + 3) * 2) * 2)"
  },
  {
    "id": "tf_a21",
    "tier": "advanced",
    "tierLabel": "进阶",
    "numbers": [
      1,
      4,
      4,
      6
    ],
    "solutionCount": 3,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 3,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 3,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((6 - 1) * 4) + 4)",
      "(((1 + 6) * 4) - 4)",
      "(4 - ((1 - 6) * 4))"
    ],
    "sampleSolution": "(((6 - 1) * 4) + 4)",
    "integerSampleSolution": "(((6 - 1) * 4) + 4)"
  },
  {
    "id": "tf_a22",
    "tier": "advanced",
    "tierLabel": "进阶",
    "numbers": [
      1,
      4,
      6,
      6
    ],
    "solutionCount": 3,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 3,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 3,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((4 - 1) * 6) + 6)",
      "(((1 + 4) * 6) - 6)",
      "(6 - ((1 - 4) * 6))"
    ],
    "sampleSolution": "(((4 - 1) * 6) + 6)",
    "integerSampleSolution": "(((4 - 1) * 6) + 6)"
  },
  {
    "id": "tf_a23",
    "tier": "advanced",
    "tierLabel": "进阶",
    "numbers": [
      2,
      2,
      7,
      7
    ],
    "solutionCount": 3,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 3,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 3,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((7 - 2) + 7) * 2)",
      "(((7 + 7) - 2) * 2)",
      "((7 - (2 - 7)) * 2)"
    ],
    "sampleSolution": "(((7 - 2) + 7) * 2)",
    "integerSampleSolution": "(((7 - 2) + 7) * 2)"
  },
  {
    "id": "tf_a24",
    "tier": "advanced",
    "tierLabel": "进阶",
    "numbers": [
      2,
      5,
      6,
      6
    ],
    "solutionCount": 3,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 3,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 3,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((2 * 5) - 6) * 6)",
      "(((5 - 2) * 6) + 6)",
      "(6 - ((2 - 5) * 6))"
    ],
    "sampleSolution": "(((2 * 5) - 6) * 6)",
    "integerSampleSolution": "(((2 * 5) - 6) * 6)"
  },
  {
    "id": "tf_a25",
    "tier": "advanced",
    "tierLabel": "进阶",
    "numbers": [
      2,
      4,
      8,
      9
    ],
    "solutionCount": 3,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 3,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 3,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((9 - 2) - 4) * 8)",
      "(((9 - 4) - 2) * 8)",
      "((9 - (2 + 4)) * 8)"
    ],
    "sampleSolution": "(((9 - 2) - 4) * 8)",
    "integerSampleSolution": "(((9 - 2) - 4) * 8)"
  },
  {
    "id": "tf_a26",
    "tier": "advanced",
    "tierLabel": "进阶",
    "numbers": [
      4,
      4,
      5,
      10
    ],
    "solutionCount": 3,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 3,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 3,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((10 / 5) + 4) * 4)",
      "(((10 - 5) * 4) + 4)",
      "(4 - ((5 - 10) * 4))"
    ],
    "sampleSolution": "(((10 / 5) + 4) * 4)",
    "integerSampleSolution": "(((10 / 5) + 4) * 4)"
  },
  {
    "id": "tf_a27",
    "tier": "advanced",
    "tierLabel": "进阶",
    "numbers": [
      4,
      4,
      6,
      10
    ],
    "solutionCount": 3,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 3,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 3,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((6 - 4) * 10) + 4)",
      "(((10 + 4) + 4) + 6)",
      "(4 - ((4 - 6) * 10))"
    ],
    "sampleSolution": "(((6 - 4) * 10) + 4)",
    "integerSampleSolution": "(((6 - 4) * 10) + 4)"
  },
  {
    "id": "tf_a28",
    "tier": "advanced",
    "tierLabel": "进阶",
    "numbers": [
      2,
      6,
      9,
      10
    ],
    "solutionCount": 3,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 3,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 2,
    "maxParenthesisDepth": 3,
    "solutions": [
      "((10 - 2) * (9 - 6))",
      "((2 - 10) * (6 - 9))",
      "((9 - (10 / 2)) * 6)"
    ],
    "sampleSolution": "((10 - 2) * (9 - 6))",
    "integerSampleSolution": "((10 - 2) * (9 - 6))"
  },
  {
    "id": "tf_a29",
    "tier": "advanced",
    "tierLabel": "进阶",
    "numbers": [
      5,
      8,
      8,
      8
    ],
    "solutionCount": 3,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 3,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 2,
    "maxParenthesisDepth": 3,
    "solutions": [
      "((5 * 8) - (8 + 8))",
      "((8 * 8) - (5 * 8))",
      "(((5 * 8) - 8) - 8)"
    ],
    "sampleSolution": "((5 * 8) - (8 + 8))",
    "integerSampleSolution": "((5 * 8) - (8 + 8))"
  },
  {
    "id": "tf_a30",
    "tier": "advanced",
    "tierLabel": "进阶",
    "numbers": [
      2,
      2,
      2,
      4
    ],
    "solutionCount": 4,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 4,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 2,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((2 + 4) * 2) * 2)",
      "(((2 * 2) + 2) * 4)",
      "(((2 + 2) + 2) * 4)",
      "((2 + 2) * (2 + 4))"
    ],
    "sampleSolution": "(((2 + 4) * 2) * 2)",
    "integerSampleSolution": "(((2 + 4) * 2) * 2)"
  },
  {
    "id": "tf_a31",
    "tier": "advanced",
    "tierLabel": "进阶",
    "numbers": [
      2,
      2,
      3,
      6
    ],
    "solutionCount": 4,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 4,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 3,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((6 - 2) * 2) * 3)",
      "(((2 * 3) + 6) * 2)",
      "(((2 / 2) + 3) * 6)",
      "(((2 * 3) - 2) * 6)"
    ],
    "sampleSolution": "(((6 - 2) * 2) * 3)",
    "integerSampleSolution": "(((6 - 2) * 2) * 3)"
  },
  {
    "id": "tf_a32",
    "tier": "advanced",
    "tierLabel": "进阶",
    "numbers": [
      1,
      3,
      7,
      8
    ],
    "solutionCount": 4,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 3,
    "fractionSolutionCount": 1,
    "minParenthesisDepth": 3,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((7 - 1) - 3) * 8)",
      "(((7 - 3) - 1) * 8)",
      "((7 - (1 + 3)) * 8)",
      "(3 / (1 - (7 / 8)))"
    ],
    "sampleSolution": "(((7 - 1) - 3) * 8)",
    "integerSampleSolution": "(((7 - 1) - 3) * 8)"
  },
  {
    "id": "tf_a33",
    "tier": "advanced",
    "tierLabel": "进阶",
    "numbers": [
      1,
      5,
      6,
      10
    ],
    "solutionCount": 4,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 4,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 2,
    "maxParenthesisDepth": 3,
    "solutions": [
      "((1 + 5) * (10 - 6))",
      "(((10 - 1) - 5) * 6)",
      "(((10 - 5) - 1) * 6)",
      "((10 - (1 + 5)) * 6)"
    ],
    "sampleSolution": "((1 + 5) * (10 - 6))",
    "integerSampleSolution": "((1 + 5) * (10 - 6))"
  },
  {
    "id": "tf_a34",
    "tier": "advanced",
    "tierLabel": "进阶",
    "numbers": [
      4,
      5,
      7,
      7
    ],
    "solutionCount": 4,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 4,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 2,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((7 / 7) + 5) * 4)",
      "((5 * 7) - (4 + 7))",
      "(((5 * 7) - 4) - 7)",
      "(((5 * 7) - 7) - 4)"
    ],
    "sampleSolution": "(((7 / 7) + 5) * 4)",
    "integerSampleSolution": "(((7 / 7) + 5) * 4)"
  },
  {
    "id": "tf_a35",
    "tier": "advanced",
    "tierLabel": "进阶",
    "numbers": [
      4,
      7,
      7,
      8
    ],
    "solutionCount": 4,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 4,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 3,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((7 - 8) + 7) * 4)",
      "(((7 + 7) - 8) * 4)",
      "((4 - (7 / 7)) * 8)",
      "((7 - (8 - 7)) * 4)"
    ],
    "sampleSolution": "(((7 - 8) + 7) * 4)",
    "integerSampleSolution": "(((7 - 8) + 7) * 4)"
  },
  {
    "id": "tf_a36",
    "tier": "advanced",
    "tierLabel": "进阶",
    "numbers": [
      4,
      5,
      10,
      10
    ],
    "solutionCount": 4,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 3,
    "fractionSolutionCount": 1,
    "minParenthesisDepth": 3,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((10 / 10) + 5) * 4)",
      "(((10 / 5) * 10) + 4)",
      "(((10 * 10) / 5) + 4)",
      "((10 / (5 / 10)) + 4)"
    ],
    "sampleSolution": "(((10 / 10) + 5) * 4)",
    "integerSampleSolution": "(((10 / 10) + 5) * 4)"
  },
  {
    "id": "tf_c01",
    "tier": "clever",
    "tierLabel": "巧思",
    "numbers": [
      1,
      3,
      4,
      6
    ],
    "solutionCount": 1,
    "hasIntegerSolution": false,
    "fractionRequired": true,
    "integerSolutionCount": 0,
    "fractionSolutionCount": 1,
    "minParenthesisDepth": 3,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(6 / (1 - (3 / 4)))"
    ],
    "sampleSolution": "(6 / (1 - (3 / 4)))",
    "integerSampleSolution": null
  },
  {
    "id": "tf_c02",
    "tier": "clever",
    "tierLabel": "巧思",
    "numbers": [
      1,
      4,
      5,
      6
    ],
    "solutionCount": 2,
    "hasIntegerSolution": false,
    "fractionRequired": true,
    "integerSolutionCount": 0,
    "fractionSolutionCount": 2,
    "minParenthesisDepth": 3,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(4 / (1 - (5 / 6)))",
      "(6 / ((5 / 4) - 1))"
    ],
    "sampleSolution": "(4 / (1 - (5 / 6)))",
    "integerSampleSolution": null
  },
  {
    "id": "tf_c03",
    "tier": "clever",
    "tierLabel": "巧思",
    "numbers": [
      1,
      5,
      5,
      5
    ],
    "solutionCount": 1,
    "hasIntegerSolution": false,
    "fractionRequired": true,
    "integerSolutionCount": 0,
    "fractionSolutionCount": 1,
    "minParenthesisDepth": 3,
    "maxParenthesisDepth": 3,
    "solutions": [
      "((5 - (1 / 5)) * 5)"
    ],
    "sampleSolution": "((5 - (1 / 5)) * 5)",
    "integerSampleSolution": null
  },
  {
    "id": "tf_c04",
    "tier": "clever",
    "tierLabel": "巧思",
    "numbers": [
      1,
      6,
      6,
      8
    ],
    "solutionCount": 1,
    "hasIntegerSolution": false,
    "fractionRequired": true,
    "integerSolutionCount": 0,
    "fractionSolutionCount": 1,
    "minParenthesisDepth": 3,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(6 / (1 - (6 / 8)))"
    ],
    "sampleSolution": "(6 / (1 - (6 / 8)))",
    "integerSampleSolution": null
  },
  {
    "id": "tf_c05",
    "tier": "clever",
    "tierLabel": "巧思",
    "numbers": [
      2,
      4,
      10,
      10
    ],
    "solutionCount": 1,
    "hasIntegerSolution": false,
    "fractionRequired": true,
    "integerSolutionCount": 0,
    "fractionSolutionCount": 1,
    "minParenthesisDepth": 3,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((4 / 10) + 2) * 10)"
    ],
    "sampleSolution": "(((4 / 10) + 2) * 10)",
    "integerSampleSolution": null
  },
  {
    "id": "tf_c06",
    "tier": "clever",
    "tierLabel": "巧思",
    "numbers": [
      2,
      5,
      5,
      10
    ],
    "solutionCount": 1,
    "hasIntegerSolution": false,
    "fractionRequired": true,
    "integerSolutionCount": 0,
    "fractionSolutionCount": 1,
    "minParenthesisDepth": 3,
    "maxParenthesisDepth": 3,
    "solutions": [
      "((5 - (2 / 10)) * 5)"
    ],
    "sampleSolution": "((5 - (2 / 10)) * 5)",
    "integerSampleSolution": null
  },
  {
    "id": "tf_c07",
    "tier": "clever",
    "tierLabel": "巧思",
    "numbers": [
      2,
      7,
      7,
      10
    ],
    "solutionCount": 1,
    "hasIntegerSolution": false,
    "fractionRequired": true,
    "integerSolutionCount": 0,
    "fractionSolutionCount": 1,
    "minParenthesisDepth": 3,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((10 / 7) + 2) * 7)"
    ],
    "sampleSolution": "(((10 / 7) + 2) * 7)",
    "integerSampleSolution": null
  },
  {
    "id": "tf_c08",
    "tier": "clever",
    "tierLabel": "巧思",
    "numbers": [
      3,
      3,
      7,
      7
    ],
    "solutionCount": 1,
    "hasIntegerSolution": false,
    "fractionRequired": true,
    "integerSolutionCount": 0,
    "fractionSolutionCount": 1,
    "minParenthesisDepth": 3,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((3 / 7) + 3) * 7)"
    ],
    "sampleSolution": "(((3 / 7) + 3) * 7)",
    "integerSampleSolution": null
  },
  {
    "id": "tf_c09",
    "tier": "clever",
    "tierLabel": "巧思",
    "numbers": [
      3,
      3,
      8,
      8
    ],
    "solutionCount": 1,
    "hasIntegerSolution": false,
    "fractionRequired": true,
    "integerSolutionCount": 0,
    "fractionSolutionCount": 1,
    "minParenthesisDepth": 3,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(8 / (3 - (8 / 3)))"
    ],
    "sampleSolution": "(8 / (3 - (8 / 3)))",
    "integerSampleSolution": null
  },
  {
    "id": "tf_c10",
    "tier": "clever",
    "tierLabel": "巧思",
    "numbers": [
      4,
      4,
      7,
      7
    ],
    "solutionCount": 1,
    "hasIntegerSolution": false,
    "fractionRequired": true,
    "integerSolutionCount": 0,
    "fractionSolutionCount": 1,
    "minParenthesisDepth": 3,
    "maxParenthesisDepth": 3,
    "solutions": [
      "((4 - (4 / 7)) * 7)"
    ],
    "sampleSolution": "((4 - (4 / 7)) * 7)",
    "integerSampleSolution": null
  },
  {
    "id": "tf_c11",
    "tier": "clever",
    "tierLabel": "巧思",
    "numbers": [
      1,
      1,
      3,
      4
    ],
    "solutionCount": 1,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 1,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 3,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((1 + 1) * 3) * 4)"
    ],
    "sampleSolution": "(((1 + 1) * 3) * 4)",
    "integerSampleSolution": "(((1 + 1) * 3) * 4)"
  },
  {
    "id": "tf_c12",
    "tier": "clever",
    "tierLabel": "巧思",
    "numbers": [
      1,
      1,
      3,
      5
    ],
    "solutionCount": 1,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 1,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 2,
    "maxParenthesisDepth": 2,
    "solutions": [
      "((1 + 3) * (1 + 5))"
    ],
    "sampleSolution": "((1 + 3) * (1 + 5))",
    "integerSampleSolution": "((1 + 3) * (1 + 5))"
  },
  {
    "id": "tf_c13",
    "tier": "clever",
    "tierLabel": "巧思",
    "numbers": [
      2,
      2,
      2,
      5
    ],
    "solutionCount": 1,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 1,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 3,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((2 * 5) + 2) * 2)"
    ],
    "sampleSolution": "(((2 * 5) + 2) * 2)",
    "integerSampleSolution": "(((2 * 5) + 2) * 2)"
  },
  {
    "id": "tf_c14",
    "tier": "clever",
    "tierLabel": "巧思",
    "numbers": [
      1,
      1,
      2,
      9
    ],
    "solutionCount": 1,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 1,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 2,
    "maxParenthesisDepth": 2,
    "solutions": [
      "((1 + 2) * (9 - 1))"
    ],
    "sampleSolution": "((1 + 2) * (9 - 1))",
    "integerSampleSolution": "((1 + 2) * (9 - 1))"
  },
  {
    "id": "tf_c15",
    "tier": "clever",
    "tierLabel": "巧思",
    "numbers": [
      2,
      2,
      2,
      9
    ],
    "solutionCount": 1,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 1,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 3,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((2 + 9) * 2) + 2)"
    ],
    "sampleSolution": "(((2 + 9) * 2) + 2)",
    "integerSampleSolution": "(((2 + 9) * 2) + 2)"
  },
  {
    "id": "tf_c16",
    "tier": "clever",
    "tierLabel": "巧思",
    "numbers": [
      2,
      2,
      5,
      7
    ],
    "solutionCount": 1,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 1,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 2,
    "maxParenthesisDepth": 2,
    "solutions": [
      "((2 * 5) + (2 * 7))"
    ],
    "sampleSolution": "((2 * 5) + (2 * 7))",
    "integerSampleSolution": "((2 * 5) + (2 * 7))"
  },
  {
    "id": "tf_c17",
    "tier": "clever",
    "tierLabel": "巧思",
    "numbers": [
      1,
      1,
      6,
      9
    ],
    "solutionCount": 1,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 1,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 3,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((1 + 1) * 9) + 6)"
    ],
    "sampleSolution": "(((1 + 1) * 9) + 6)",
    "integerSampleSolution": "(((1 + 1) * 9) + 6)"
  },
  {
    "id": "tf_c18",
    "tier": "clever",
    "tierLabel": "巧思",
    "numbers": [
      2,
      2,
      5,
      8
    ],
    "solutionCount": 1,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 1,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 3,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((5 + 8) * 2) - 2)"
    ],
    "sampleSolution": "(((5 + 8) * 2) - 2)",
    "integerSampleSolution": "(((5 + 8) * 2) - 2)"
  },
  {
    "id": "tf_c19",
    "tier": "clever",
    "tierLabel": "巧思",
    "numbers": [
      3,
      3,
      5,
      7
    ],
    "solutionCount": 1,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 1,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 3,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((3 * 5) - 7) * 3)"
    ],
    "sampleSolution": "(((3 * 5) - 7) * 3)",
    "integerSampleSolution": "(((3 * 5) - 7) * 3)"
  },
  {
    "id": "tf_c20",
    "tier": "clever",
    "tierLabel": "巧思",
    "numbers": [
      1,
      4,
      7,
      7
    ],
    "solutionCount": 1,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 1,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 2,
    "maxParenthesisDepth": 2,
    "solutions": [
      "((1 + 7) * (7 - 4))"
    ],
    "sampleSolution": "((1 + 7) * (7 - 4))",
    "integerSampleSolution": "((1 + 7) * (7 - 4))"
  },
  {
    "id": "tf_c21",
    "tier": "clever",
    "tierLabel": "巧思",
    "numbers": [
      2,
      4,
      4,
      9
    ],
    "solutionCount": 1,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 1,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 3,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((9 - 2) * 4) - 4)"
    ],
    "sampleSolution": "(((9 - 2) * 4) - 4)",
    "integerSampleSolution": "(((9 - 2) * 4) - 4)"
  },
  {
    "id": "tf_c22",
    "tier": "clever",
    "tierLabel": "巧思",
    "numbers": [
      2,
      5,
      5,
      8
    ],
    "solutionCount": 1,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 1,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 3,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((5 / 5) + 2) * 8)"
    ],
    "sampleSolution": "(((5 / 5) + 2) * 8)",
    "integerSampleSolution": "(((5 / 5) + 2) * 8)"
  },
  {
    "id": "tf_c23",
    "tier": "clever",
    "tierLabel": "巧思",
    "numbers": [
      1,
      5,
      5,
      10
    ],
    "solutionCount": 1,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 1,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 3,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((10 - 5) * 5) - 1)"
    ],
    "sampleSolution": "(((10 - 5) * 5) - 1)",
    "integerSampleSolution": "(((10 - 5) * 5) - 1)"
  },
  {
    "id": "tf_c24",
    "tier": "clever",
    "tierLabel": "巧思",
    "numbers": [
      3,
      3,
      7,
      8
    ],
    "solutionCount": 1,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 1,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 3,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((3 * 3) + 7) + 8)"
    ],
    "sampleSolution": "(((3 * 3) + 7) + 8)",
    "integerSampleSolution": "(((3 * 3) + 7) + 8)"
  },
  {
    "id": "tf_c25",
    "tier": "clever",
    "tierLabel": "巧思",
    "numbers": [
      2,
      5,
      7,
      8
    ],
    "solutionCount": 1,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 1,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 3,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((2 * 5) - 7) * 8)"
    ],
    "sampleSolution": "(((2 * 5) - 7) * 8)",
    "integerSampleSolution": "(((2 * 5) - 7) * 8)"
  },
  {
    "id": "tf_c26",
    "tier": "clever",
    "tierLabel": "巧思",
    "numbers": [
      5,
      6,
      6,
      6
    ],
    "solutionCount": 1,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 1,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 3,
    "maxParenthesisDepth": 3,
    "solutions": [
      "((5 - (6 / 6)) * 6)"
    ],
    "sampleSolution": "((5 - (6 / 6)) * 6)",
    "integerSampleSolution": "((5 - (6 / 6)) * 6)"
  },
  {
    "id": "tf_c27",
    "tier": "clever",
    "tierLabel": "巧思",
    "numbers": [
      1,
      5,
      9,
      9
    ],
    "solutionCount": 1,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 1,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 3,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((1 + 5) + 9) + 9)"
    ],
    "sampleSolution": "(((1 + 5) + 9) + 9)",
    "integerSampleSolution": "(((1 + 5) + 9) + 9)"
  },
  {
    "id": "tf_c28",
    "tier": "clever",
    "tierLabel": "巧思",
    "numbers": [
      2,
      4,
      9,
      9
    ],
    "solutionCount": 1,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 1,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 3,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((2 + 4) + 9) + 9)"
    ],
    "sampleSolution": "(((2 + 4) + 9) + 9)",
    "integerSampleSolution": "(((2 + 4) + 9) + 9)"
  },
  {
    "id": "tf_c29",
    "tier": "clever",
    "tierLabel": "巧思",
    "numbers": [
      5,
      5,
      6,
      8
    ],
    "solutionCount": 1,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 1,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 3,
    "maxParenthesisDepth": 3,
    "solutions": [
      "(((5 + 5) + 6) + 8)"
    ],
    "sampleSolution": "(((5 + 5) + 6) + 8)",
    "integerSampleSolution": "(((5 + 5) + 6) + 8)"
  },
  {
    "id": "tf_c30",
    "tier": "clever",
    "tierLabel": "巧思",
    "numbers": [
      4,
      7,
      7,
      7
    ],
    "solutionCount": 1,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 1,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 3,
    "maxParenthesisDepth": 3,
    "solutions": [
      "((7 - (7 / 7)) * 4)"
    ],
    "sampleSolution": "((7 - (7 / 7)) * 4)",
    "integerSampleSolution": "((7 - (7 / 7)) * 4)"
  },
  {
    "id": "tf_c31",
    "tier": "clever",
    "tierLabel": "巧思",
    "numbers": [
      5,
      5,
      8,
      8
    ],
    "solutionCount": 1,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 1,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 2,
    "maxParenthesisDepth": 2,
    "solutions": [
      "((5 * 5) - (8 / 8))"
    ],
    "sampleSolution": "((5 * 5) - (8 / 8))",
    "integerSampleSolution": "((5 * 5) - (8 / 8))"
  },
  {
    "id": "tf_c32",
    "tier": "clever",
    "tierLabel": "巧思",
    "numbers": [
      3,
      5,
      10,
      10
    ],
    "solutionCount": 1,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 1,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 3,
    "maxParenthesisDepth": 3,
    "solutions": [
      "((10 - (10 / 5)) * 3)"
    ],
    "sampleSolution": "((10 - (10 / 5)) * 3)",
    "integerSampleSolution": "((10 - (10 / 5)) * 3)"
  },
  {
    "id": "tf_c33",
    "tier": "clever",
    "tierLabel": "巧思",
    "numbers": [
      6,
      6,
      6,
      10
    ],
    "solutionCount": 1,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 1,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 2,
    "maxParenthesisDepth": 2,
    "solutions": [
      "((10 * 6) - (6 * 6))"
    ],
    "sampleSolution": "((10 * 6) - (6 * 6))",
    "integerSampleSolution": "((10 * 6) - (6 * 6))"
  },
  {
    "id": "tf_c34",
    "tier": "clever",
    "tierLabel": "巧思",
    "numbers": [
      4,
      8,
      9,
      9
    ],
    "solutionCount": 1,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 1,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 3,
    "maxParenthesisDepth": 3,
    "solutions": [
      "((4 - (9 / 9)) * 8)"
    ],
    "sampleSolution": "((4 - (9 / 9)) * 8)",
    "integerSampleSolution": "((4 - (9 / 9)) * 8)"
  },
  {
    "id": "tf_c35",
    "tier": "clever",
    "tierLabel": "巧思",
    "numbers": [
      4,
      7,
      10,
      10
    ],
    "solutionCount": 1,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 1,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 3,
    "maxParenthesisDepth": 3,
    "solutions": [
      "((7 - (10 / 10)) * 4)"
    ],
    "sampleSolution": "((7 - (10 / 10)) * 4)",
    "integerSampleSolution": "((7 - (10 / 10)) * 4)"
  },
  {
    "id": "tf_c36",
    "tier": "clever",
    "tierLabel": "巧思",
    "numbers": [
      7,
      8,
      8,
      10
    ],
    "solutionCount": 1,
    "hasIntegerSolution": true,
    "fractionRequired": false,
    "integerSolutionCount": 1,
    "fractionSolutionCount": 0,
    "minParenthesisDepth": 2,
    "maxParenthesisDepth": 2,
    "solutions": [
      "((10 * 8) - (7 * 8))"
    ],
    "sampleSolution": "((10 * 8) - (7 * 8))",
    "integerSampleSolution": "((10 * 8) - (7 * 8))"
  }
];

export const PUZZLES_BY_TIER = Object.freeze({
  starter: PUZZLES.filter((p) => p.tier === "starter"),
  advanced: PUZZLES.filter((p) => p.tier === "advanced"),
  clever: PUZZLES.filter((p) => p.tier === "clever"),
});

export default { BANK_META, TIER_ORDER, PUZZLES, PUZZLES_BY_TIER };
