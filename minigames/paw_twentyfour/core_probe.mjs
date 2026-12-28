#!/usr/bin/env node
// core_probe.mjs
// JSON stdin/stdout 探针：供独立 Python 验证器（verify_solver.py）与比选基准调用 game_core.mjs。
// 不含任何 DOM / 网络访问；只做确定性的函数调用与状态回放。

import {
  analyzeNumbers,
  validateSolution,
  createSessionState,
  mergeCards,
  undo,
  redo,
  resetRound,
  useHint,
  serializeState,
  deserializeState,
  validateCompletedState,
  computeReward,
  getLegalMoves,
  findSolutionSequence,
  canReachTarget,
  makeRational,
  isSolvableNumbers,
  classifyTier,
  ratToString,
} from "./game_core.mjs";
import { PUZZLES, BANK_META } from "./puzzles_bank.mjs";

function percentile(sorted, p) {
  if (!sorted.length) return 0;
  const idx = Math.min(sorted.length - 1, Math.floor((sorted.length - 1) * p));
  return Number(sorted[idx].toFixed(4));
}

function stableValue(v) {
  return { n: v.n, d: v.d };
}

function condensedState(state) {
  return {
    cards: state.cards.map((c) => ({
      id: c.id,
      value: [c.value.n, c.value.d],
      expr: c.expr,
      origin: [...c.origin],
      merged: Boolean(c.merged),
    })),
    status: state.status,
    steps: state.steps,
    attempts: state.attempts,
    hintsUsed: state.hintsUsed,
    historyLen: state.history.length,
    futureLen: state.future.length,
    nextId: state.nextId,
    nextMergeSeq: state.nextMergeSeq,
    settled: Boolean(state.settled),
    puzzleId: state.puzzleId,
    tier: state.tier,
  };
}

function sanitizeHint(hint) {
  if (!hint) return null;
  return {
    type: hint.type,
    solvable: hint.solvable,
    leftId: hint.leftId,
    rightId: hint.rightId,
    op: hint.op,
    resultText: hint.resultText,
    isFraction: hint.isFraction,
    stepsRemaining: hint.stepsRemaining,
    fullExpression: hint.fullExpression,
    fullExpressionPretty: hint.fullExpressionPretty,
    revealedSolution: hint.revealedSolution,
    message: hint.message,
  };
}

function cmdExportBank() {
  return { bankMeta: BANK_META, puzzles: PUZZLES };
}

function cmdAnalyzeCombos(payload) {
  const combos = Array.isArray(payload.combos) ? payload.combos : [];
  const results = combos.map((nums) => {
    const a = analyzeNumbers(nums);
    return {
      numbers: a.numbers,
      solvable: a.solvable,
      solutionCount: a.solutionCount,
      hasIntegerSolution: a.hasIntegerSolution,
      fractionRequired: a.fractionRequired,
      fractionSolutionCount: a.fractionSolutionCount,
      integerSolutionCount: a.integerSolutionCount,
      minParenthesisDepth: a.minParenthesisDepth,
      maxParenthesisDepth: a.maxParenthesisDepth,
      canonicalKeys: a.canonicalKeys,
      solutions: a.solutions,
      tier: a.tier,
    };
  });
  return { results };
}

function cmdValidateExprs(payload) {
  const cases = Array.isArray(payload.cases) ? payload.cases : [];
  const results = cases.map((c) => {
    const r = validateSolution(c.expr, c.numbers, c.target ?? 24);
    return {
      valid: r.valid,
      error: r.error || null,
      valueText: r.valueText || null,
      used: r.used || [],
      expected: r.expected || [],
    };
  });
  return { results };
}

function cmdVerifyBank(payload) {
  const puzzles = Array.isArray(payload.puzzles) ? payload.puzzles : [];
  const results = puzzles.map((p) => {
    const a = analyzeNumbers(p.numbers);
    const sample = validateSolution(p.sampleSolution, p.numbers);
    const perSolution = (p.solutions || []).map((s) => validateSolution(s, p.numbers));
    return {
      id: p.id,
      numbers: a.numbers,
      recomputedSolutionCount: a.solutionCount,
      recomputedTier: classifyTier(a),
      solvable: a.solvable,
      hasIntegerSolution: a.hasIntegerSolution,
      fractionRequired: a.fractionRequired,
      minParenthesisDepth: a.minParenthesisDepth,
      maxParenthesisDepth: a.maxParenthesisDepth,
      canonicalKeys: a.canonicalKeys,
      solutions: a.solutions,
      sampleValid: sample.valid,
      sampleValueText: sample.valueText,
      allSolutionsValid: perSolution.every((r) => r.valid),
      solutionValidCount: perSolution.filter((r) => r.valid).length,
      integerSampleValid: p.integerSampleSolution ? validateSolution(p.integerSampleSolution, p.numbers).valid : null,
    };
  });
  return { results };
}

function cmdRunSequences(payload) {
  const sequences = Array.isArray(payload.sequences) ? payload.sequences : [];
  const out = [];
  for (const seq of sequences) {
    let state = createSessionState(
      { id: seq.puzzleId || "seq", numbers: seq.numbers, tier: seq.tier || "starter" },
      { displayNumbers: seq.displayNumbers }
    );
    const steps = [];
    for (let idx = 0; idx < seq.actions.length; idx += 1) {
      const action = seq.actions[idx];
      let result = { ok: false, error: null };
      let hint = null;
      let roundtripOk = null;
      if (action.type === "merge") {
        const r = mergeCards(state, action.leftId, action.rightId, action.op);
        result = { ok: r.ok, error: r.error || null };
        if (r.ok) state = r.state;
      } else if (action.type === "undo") {
        const r = undo(state);
        result = { ok: r.ok, error: r.error || null };
        if (r.ok) state = r.state;
      } else if (action.type === "redo") {
        const r = redo(state);
        result = { ok: r.ok, error: r.error || null };
        if (r.ok) state = r.state;
      } else if (action.type === "reset") {
        const r = resetRound(state);
        result = { ok: r.ok, error: r.error || null };
        if (r.ok) state = r.state;
      } else if (action.type === "hint") {
        const r = useHint(state);
        result = { ok: r.ok, error: r.error || null };
        hint = sanitizeHint(r.hint);
        if (r.ok) state = r.state;
      } else if (action.type === "auto_hint_merge") {
        const r = useHint(state);
        result = { ok: r.ok, error: r.error || null };
        hint = sanitizeHint(r.hint);
        if (r.ok) {
          state = r.state;
          if (r.hint.type === "move") {
            const m = mergeCards(state, r.hint.leftId, r.hint.rightId, r.hint.op);
            result = { ok: m.ok, error: m.error || null };
            if (m.ok) state = m.state;
          } else {
            result = { ok: false, error: r.hint.type === "undo" ? "HINT_UNDO" : "HINT_NONE" };
          }
        }
      } else if (action.type === "roundtrip") {
        const payloadState = serializeState(state);
        const parsed = deserializeState(JSON.parse(JSON.stringify(payloadState)));
        roundtripOk = Boolean(parsed.ok);
        if (parsed.ok) state = parsed.state;
        result = { ok: roundtripOk, error: roundtripOk ? null : parsed.error || "BAD_ROUNDTRIP" };
      } else {
        result = { ok: false, error: "BAD_ACTION" };
      }
      const completedCheck = state.status === "won" ? validateCompletedState(state) : null;
      const reward = state.status === "won"
        ? computeReward({ completed: true, elapsedSec: seq.elapsedSec ?? 36, hintsUsed: state.hintsUsed, attempts: state.attempts, tier: state.tier })
        : null;
      steps.push({
        index: idx,
        type: action.type,
        ok: result.ok,
        error: result.error,
        hint,
        roundtripOk,
        legalMoveCount: getLegalMoves(state).length,
        completedValid: completedCheck ? completedCheck.valid : null,
        reward,
        state: condensedState(state),
      });
    }
    out.push({ puzzleId: seq.puzzleId || "seq", steps });
  }
  return { results: out };
}

function cmdPerf(payload) {
  const iters = Math.max(1, Math.min(100000, Math.trunc(Number(payload.iters) || 10000)));
  const seed = (Number(payload.seed) || 20261227) >>> 0;
  let s = seed || 1;
  const nextRand = () => {
    s = (Math.imul(s, 1664525) + 1013904223) >>> 0;
    return s / 4294967296;
  };
  // 预计算全部可解组合，避免把枚举统计时间混入单次求解/提示耗时
  const solvableCombos = [];
  for (let a = 1; a <= 10; a += 1) {
    for (let b = a; b <= 10; b += 1) {
      for (let c = b; c <= 10; c += 1) {
        for (let d = c; d <= 10; d += 1) {
          if (isSolvableNumbers([a, b, c, d])) solvableCombos.push([a, b, c, d]);
        }
      }
    }
  }
  const solveSamples = [];
  const hintSamples = [];
  const tStart = performance.now();
  for (let i = 0; i < iters; i += 1) {
    const nums = solvableCombos[Math.floor(nextRand() * solvableCombos.length)];
    const cards = nums.map((n, idx) => ({
      id: `c${idx}`,
      value: makeRational(n, 1),
      expr: String(n),
      origin: [idx],
      merged: false,
    }));
    const t0 = performance.now();
    const seq = findSolutionSequence(cards);
    const t1 = performance.now();
    solveSamples.push(t1 - t0);
    if (!seq) throw new Error(`solver failed on solvable combo ${nums.join(",")}`);
    const order = [...nums];
    for (let k = order.length - 1; k > 0; k -= 1) {
      const j = Math.floor(nextRand() * (k + 1));
      const tmp = order[k];
      order[k] = order[j];
      order[j] = tmp;
    }
    const st = createSessionState({ id: `perf_${i}`, numbers: nums, tier: "starter" }, { displayNumbers: order });
    const h0 = performance.now();
    const res = useHint(st);
    const h1 = performance.now();
    hintSamples.push(h1 - h0);
    if (!res.ok || res.hint.type !== "move") throw new Error(`hint failed on ${nums.join(",")}`);
    // 校验提示后继可解
    const next = mergeCards(res.state, res.hint.leftId, res.hint.rightId, res.hint.op);
    if (!next.ok) throw new Error(`hint move rejected on ${nums.join(",")}`);
  }
  const totalMs = Number((performance.now() - tStart).toFixed(2));
  solveSamples.sort((a, b) => a - b);
  hintSamples.sort((a, b) => a - b);
  const mean = (arr) => Number((arr.reduce((x, y) => x + y, 0) / arr.length).toFixed(4));
  return {
    iters,
    seed,
    solvableCombos: solvableCombos.length,
    totalMs,
    solveMs: {
      mean: mean(solveSamples),
      p50: percentile(solveSamples, 0.5),
      p95: percentile(solveSamples, 0.95),
      p99: percentile(solveSamples, 0.99),
      max: Number(solveSamples[solveSamples.length - 1].toFixed(4)),
    },
    hintMs: {
      mean: mean(hintSamples),
      p50: percentile(hintSamples, 0.5),
      p95: percentile(hintSamples, 0.95),
      p99: percentile(hintSamples, 0.99),
      max: Number(hintSamples[hintSamples.length - 1].toFixed(4)),
    },
  };
}

function cmdMeta() {
  return {
    gameId: "paw_twentyfour",
    node: process.version,
    exports: ["analyzeNumbers", "enumerateCanonicalSolutions", "findSolutionSequence", "validateSolution", "useHint"],
    ratSample: ratToString(makeRational(3, 4)),
    sample: validateSolution("6/(1-3/4)", [1, 3, 4, 6]),
    canReach: canReachTarget([1, 3, 4, 6].map((n) => makeRational(n, 1))),
    stableValueSample: stableValue(makeRational(3, 4)),
    puzzleCount: PUZZLES.length,
  };
}

function main() {
  const chunks = [];
  process.stdin.setEncoding("utf8");
  process.stdin.on("data", (c) => chunks.push(c));
  process.stdin.on("end", () => {
    try {
      const payload = JSON.parse(chunks.join("") || "{}");
      const cmd = payload.cmd || "meta";
      const handlers = {
        meta: () => cmdMeta(),
        export_bank: () => cmdExportBank(),
        analyze_combos: () => cmdAnalyzeCombos(payload),
        validate_exprs: () => cmdValidateExprs(payload),
        verify_bank: () => cmdVerifyBank(payload),
        run_sequences: () => cmdRunSequences(payload),
        perf: () => cmdPerf(payload),
      };
      if (!handlers[cmd]) {
        process.stdout.write(JSON.stringify({ ok: false, error: `unknown cmd: ${cmd}` }));
        process.exitCode = 2;
        return;
      }
      const result = handlers[cmd]();
      process.stdout.write(JSON.stringify({ ok: true, ...result }));
    } catch (err) {
      process.stdout.write(JSON.stringify({ ok: false, error: String(err && err.stack ? err.stack : err) }));
      process.exitCode = 1;
    }
  });
}

main();
