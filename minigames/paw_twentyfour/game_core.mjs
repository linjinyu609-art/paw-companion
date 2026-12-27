// game_core.mjs
// 《萌爪算数屋·二十四点 paw_twentyfour》纯逻辑核心（100% 无浏览器 DOM 对象，可多端复用）
// 规则：4 张 1–10 的整数牌（可重复）各用一次，仅用 + − × ÷ 与括号，精确等于 24；除零非法；中间结果允许分数。
// 数值一律使用精确有理数 { n, d }（d > 0，gcd(|n|, d) = 1），全流程零浮点近似。
// 本文件提供：有理数运算、规范解枚举求解器、表达式解析/验证、两数合并状态机（撤销/重做/清空/提示）、
// 计分与安全限幅、状态序列化/反序列化。

export const GAME_ID = "paw_twentyfour";
export const VERSION = "1.0.0";
export const TARGET = 24;
export const STICKER_ID = "sticker_paw_twentyfour";
export const STATE_SCHEMA = "paw_twentyfour_state/v1";

export const OPS = Object.freeze(["+", "-", "*", "/"]);

export const OP_META = Object.freeze({
  "+": Object.freeze({ id: "+", glyph: "＋", ascii: "+", pretty: "+", word: "加" }),
  "-": Object.freeze({ id: "-", glyph: "−", ascii: "-", pretty: "−", word: "减" }),
  "*": Object.freeze({ id: "*", glyph: "×", ascii: "*", pretty: "×", word: "乘" }),
  "/": Object.freeze({ id: "/", glyph: "÷", ascii: "/", pretty: "÷", word: "除" }),
});

export const TIER_META = Object.freeze({
  starter: Object.freeze({
    id: "starter",
    label: "入门",
    tab: "入门·热身",
    desc: "整数热身 · 多种解法",
    rule: "存在整数中间值解，且规范解数 ≥ 5",
    awardBonus: 0,
  }),
  advanced: Object.freeze({
    id: "advanced",
    label: "进阶",
    tab: "进阶·巧思",
    desc: "解法精炼 · 需一步巧思",
    rule: "存在整数中间值解，且规范解数为 2–4",
    awardBonus: 6,
  }),
  clever: Object.freeze({
    id: "clever",
    label: "巧思",
    tab: "巧思·妙解",
    desc: "唯一解法 / 分数妙解",
    rule: "必须使用分数中间值，或规范解数 = 1（唯一解法）",
    awardBonus: 12,
  }),
});

export const REWARD_CAPS = Object.freeze({
  minCoins: 5,
  maxCoins: 80,
  maxFish: 5,
  minLove: 1,
  maxLove: 25,
  baseCoins: 14,
  maxTierBonus: 12,
  maxTimeBonus: 18,
  maxHintBonus: 14,
  maxCleanBonus: 6,
});

// ---------------------------------------------------------------------------
// 精确有理数
// ---------------------------------------------------------------------------

export function gcd(a, b) {
  let x = Math.abs(Math.trunc(Number(a) || 0));
  let y = Math.abs(Math.trunc(Number(b) || 0));
  while (y !== 0) {
    const t = x % y;
    x = y;
    y = t;
  }
  return x || 1;
}

/** 构造最简有理数；分母为 0 返回 null。 */
export function makeRational(n, d = 1) {
  let num = Math.trunc(Number(n));
  let den = Math.trunc(Number(d));
  if (!Number.isFinite(num) || !Number.isFinite(den) || den === 0) return null;
  if (den < 0) {
    num = -num;
    den = -den;
  }
  if (num === 0) return { n: 0, d: 1 };
  const g = gcd(num, den);
  return { n: num / g, d: den / g };
}

export function isRational(v) {
  return Boolean(v) && Number.isInteger(v.n) && Number.isInteger(v.d) && v.d > 0;
}

export function ratAdd(a, b) {
  return makeRational(a.n * b.d + b.n * a.d, a.d * b.d);
}

export function ratSub(a, b) {
  return makeRational(a.n * b.d - b.n * a.d, a.d * b.d);
}

export function ratMul(a, b) {
  return makeRational(a.n * b.n, a.d * b.d);
}

/** 精确除法；除数为 0 返回 null（规则禁止除以零）。 */
export function ratDiv(a, b) {
  if (!b || b.n === 0) return null;
  return makeRational(a.n * b.d, a.d * b.n);
}

export function ratEqual(a, b) {
  return Boolean(a && b) && a.n === b.n && a.d === b.d;
}

export function ratIsInteger(v) {
  return Boolean(v) && v.d === 1;
}

export function ratToNumber(v) {
  return v.n / v.d;
}

export function ratToString(v) {
  if (!v) return "?";
  return v.d === 1 ? String(v.n) : `${v.n}/${v.d}`;
}

export function ratKey(v) {
  return `${v.n}/${v.d}`;
}

export function normalizeOp(op) {
  const raw = String(op == null ? "" : op).trim();
  if (raw === "+" || raw === "＋" || raw === "add" || raw === "plus") return "+";
  if (raw === "-" || raw === "−" || raw === "–" || raw === "—" || raw === "－" || raw === "sub" || raw === "minus") return "-";
  if (raw === "*" || raw === "×" || raw === "✕" || raw === "x" || raw === "mul" || raw === "times") return "*";
  if (raw === "/" || raw === "÷" || raw === "div" || raw === "divide") return "/";
  return null;
}

/** 对两个有理数做精确四则运算；op 非法或除零返回 null。 */
export function applyOp(a, b, op) {
  const opId = normalizeOp(op);
  if (!opId || !isRational(a) || !isRational(b)) return null;
  if (opId === "+") return ratAdd(a, b);
  if (opId === "-") return ratSub(a, b);
  if (opId === "*") return ratMul(a, b);
  return ratDiv(a, b);
}

// ---------------------------------------------------------------------------
// 表达式解析与验证（供解法校验、非法表达式拒绝与提示文本使用）
// ---------------------------------------------------------------------------

/**
 * 解析并精确求值表达式。仅允许正整数、+ - * /、括号与空白；不接受小数、正负号前缀、隐式乘法。
 * 返回 { ok, value?, valueText?, numbers?, error? }，error ∈ EMPTY|BAD_CHAR|BAD_NUMBER|SYNTAX|DIV_ZERO。
 */
export function evaluateExpression(raw) {
  if (typeof raw !== "string") return { ok: false, error: "SYNTAX" };
  let s = raw.trim();
  if (!s) return { ok: false, error: "EMPTY" };
  s = s
    .replace(/[×✕]/g, "*")
    .replace(/÷/g, "/")
    .replace(/[−–—]/g, "-")
    .replace(/（/g, "(")
    .replace(/）/g, ")")
    .replace(/\s+/g, " ");
  if (/[^0-9+\-*/() ]/.test(s)) return { ok: false, error: "BAD_CHAR" };

  const tokens = [];
  let i = 0;
  while (i < s.length) {
    const ch = s[i];
    if (ch === " ") {
      i += 1;
      continue;
    }
    if (ch >= "0" && ch <= "9") {
      let j = i;
      while (j < s.length && s[j] >= "0" && s[j] <= "9") j += 1;
      const literal = s.slice(i, j);
      if (literal.length > 1 && literal[0] === "0") return { ok: false, error: "BAD_NUMBER" };
      const value = Number(literal);
      if (!Number.isSafeInteger(value)) return { ok: false, error: "BAD_NUMBER" };
      tokens.push({ type: "num", value });
      i = j;
      continue;
    }
    if ("+-*/()".includes(ch)) {
      tokens.push({ type: ch });
      i += 1;
      continue;
    }
    return { ok: false, error: "BAD_CHAR" };
  }
  if (tokens.length === 0) return { ok: false, error: "EMPTY" };

  let pos = 0;
  let divZero = false;
  const used = [];
  const peek = () => (pos < tokens.length ? tokens[pos] : null);

  function parseFactor() {
    const tk = peek();
    if (!tk) return null;
    if (tk.type === "num") {
      pos += 1;
      used.push(tk.value);
      return makeRational(tk.value, 1);
    }
    if (tk.type === "(") {
      pos += 1;
      const inner = parseSum();
      if (!inner) return null;
      const close = peek();
      if (!close || close.type !== ")") return null;
      pos += 1;
      return inner;
    }
    return null;
  }

  function parseProduct() {
    let left = parseFactor();
    if (!left) return null;
    while (peek() && (peek().type === "*" || peek().type === "/")) {
      const op = peek().type;
      pos += 1;
      const right = parseFactor();
      if (!right) return null;
      if (op === "*") {
        left = ratMul(left, right);
      } else {
        if (right.n === 0) {
          divZero = true;
          return null;
        }
        left = ratDiv(left, right);
      }
    }
    return left;
  }

  function parseSum() {
    let left = parseProduct();
    if (!left) return null;
    while (peek() && (peek().type === "+" || peek().type === "-")) {
      const op = peek().type;
      pos += 1;
      const right = parseProduct();
      if (!right) return null;
      left = op === "+" ? ratAdd(left, right) : ratSub(left, right);
    }
    return left;
  }

  const value = parseSum();
  if (divZero) return { ok: false, error: "DIV_ZERO", numbers: used };
  if (!value || pos !== tokens.length) return { ok: false, error: "SYNTAX", numbers: used };
  return { ok: true, value, valueText: ratToString(value), numbers: used };
}

/**
 * 校验一个表达式是否为指定题目的合法 24 点解：
 * 必须语法合法、不得除零、数字多重集合与题目 4 个数完全一致（不重不漏）、精确等于目标值。
 */
export function validateSolution(expr, puzzleOrNumbers, target = TARGET) {
  const numbers = Array.isArray(puzzleOrNumbers)
    ? puzzleOrNumbers.map(Number)
    : puzzleOrNumbers && Array.isArray(puzzleOrNumbers.numbers)
      ? puzzleOrNumbers.numbers.map(Number)
      : [];
  const expected = [...numbers].sort((a, b) => a - b);
  const res = evaluateExpression(expr);
  if (!res.ok) {
    return { valid: false, error: res.error, value: null, valueText: null, used: res.numbers || [], expected: numbers };
  }
  const usedSorted = [...res.numbers].sort((a, b) => a - b);
  const sameMultiset =
    usedSorted.length === expected.length && usedSorted.every((v, idx) => v === expected[idx]);
  if (!sameMultiset) {
    return { valid: false, error: "NUMBER_MISMATCH", value: res.value, valueText: res.valueText, used: res.numbers, expected: numbers };
  }
  if (!ratEqual(res.value, makeRational(target, 1))) {
    return { valid: false, error: "NOT_TARGET", value: res.value, valueText: res.valueText, used: res.numbers, expected: numbers };
  }
  return { valid: true, error: null, value: res.value, valueText: res.valueText, used: res.numbers, expected: numbers };
}

// ---------------------------------------------------------------------------
// 规范表达式树与全解枚举
// 规范形式：+ 与 * 满足交换律/结合律，展平后按规范键字典序排序并左结合重建；
// - 与 / 保持有序二元结构。规范键采用 S 表达式：叶子 "6"，节点 "(op 左 右)"。
// 该规范同时用于去重与 JS/Python 跨语言逐题比对。
// ---------------------------------------------------------------------------

function leafNode(n) {
  return { op: null, n };
}

function opNode(op, l, r) {
  return { op, l, r };
}

function canonicalKey(node) {
  if (!node.op) return String(node.n);
  return `(${node.op} ${canonicalKey(node.l)} ${canonicalKey(node.r)})`;
}

function canonicalize(node) {
  if (!node.op) return { op: null, n: node.n };
  if (node.op === "+" || node.op === "*") {
    const items = [];
    const collect = (nd) => {
      if (nd.op === node.op) {
        collect(nd.l);
        collect(nd.r);
      } else {
        items.push(canonicalize(nd));
      }
    };
    collect(node);
    const keyed = items.map((it) => ({ it, k: canonicalKey(it) }));
    keyed.sort((a, b) => (a.k < b.k ? -1 : a.k > b.k ? 1 : 0));
    let cur = keyed[0].it;
    for (let idx = 1; idx < keyed.length; idx += 1) cur = { op: node.op, l: cur, r: keyed[idx].it };
    return cur;
  }
  return { op: node.op, l: canonicalize(node.l), r: canonicalize(node.r) };
}

function treeDepth(node) {
  if (!node.op) return 0;
  return 1 + Math.max(treeDepth(node.l), treeDepth(node.r));
}

function nodeToAscii(node) {
  if (!node.op) return String(node.n);
  return `(${nodeToAscii(node.l)} ${node.op} ${nodeToAscii(node.r)})`;
}

export function exprToPretty(expr) {
  return String(expr)
    .replace(/\*/g, "×")
    .replace(/\//g, "÷")
    .replace(/-/g, "−");
}

/**
 * 穷举全部规范解：递归合并两张牌（有序减法/除法两个方向），保留精确有理数值与规范表达式键。
 * 返回按规范键升序去重的数组 [{ key, intOnly, depth, tree, ascii }]。
 */
export function enumerateCanonicalSolutions(numbers, target = TARGET) {
  const nums = (Array.isArray(numbers) ? numbers : []).map(Number);
  if (nums.length < 1 || nums.some((n) => !Number.isInteger(n) || n < 1 || n > 10)) return [];
  const targetRat = makeRational(target, 1);
  const found = new Map();

  function dfs(cards) {
    if (cards.length === 1) {
      const c = cards[0];
      if (ratEqual(c.value, targetRat)) {
        const norm = canonicalize(c.tree);
        const key = canonicalKey(norm);
        if (!found.has(key)) {
          found.set(key, { key, intOnly: c.intOnly, depth: treeDepth(norm), tree: norm, ascii: nodeToAscii(norm) });
        }
      }
      return;
    }
    const n = cards.length;
    for (let i = 0; i < n; i += 1) {
      for (let j = i + 1; j < n; j += 1) {
        const a = cards[i];
        const b = cards[j];
        if (i > 0 && j > i + 1 && cards[i - 1].signature === a.signature && cards[i - 1].signature === b.signature) {
          // 完全相同的两张牌与前面重复，跳过冗余枚举（结果写回 Map 时仍会去重）
        }
        const rest = [];
        for (let k = 0; k < n; k += 1) if (k !== i && k !== j) rest.push(cards[k]);
        const candidates = [];
        const push = (op, left, right) => {
          const value = applyOp(left.value, right.value, op);
          if (!value) return;
          candidates.push({ op, left, right, value });
        };
        push("+", a, b);
        push("*", a, b);
        push("-", a, b);
        push("-", b, a);
        push("/", a, b);
        push("/", b, a);
        for (const cand of candidates) {
          const value = cand.value;
          const intOnly = a.intOnly && b.intOnly && value.d === 1;
          const tree = opNode(cand.op, cand.left.tree, cand.right.tree);
          dfs(rest.concat([{ value, tree, intOnly }]));
        }
      }
    }
  }

  dfs(nums.map((n) => ({ value: makeRational(n, 1), tree: leafNode(n), intOnly: true })));
  return [...found.values()].sort((a, b) => (a.key < b.key ? -1 : a.key > b.key ? 1 : 0));
}

/**
 * 题目全量分析：可解性、规范解数、整数中间值解、分数依赖、括号深度与全部规范解。
 * 分层判据（确定性可复核）：
 *   clever   = 必须使用分数中间值（无任何整数中间值解）或规范解数 = 1
 *   starter  = 存在整数中间值解且规范解数 ≥ 5
 *   advanced = 存在整数中间值解且规范解数 2–4
 */
export function analyzeNumbers(numbers, target = TARGET) {
  const nums = (Array.isArray(numbers) ? numbers : []).map(Number).sort((a, b) => a - b);
  const entries = enumerateCanonicalSolutions(nums, target);
  const solvable = entries.length > 0;
  const intOnlyEntries = entries.filter((e) => e.intOnly);
  const hasIntegerSolution = intOnlyEntries.length > 0;
  const fractionSolutionCount = entries.length - intOnlyEntries.length;
  const fractionRequired = solvable && !hasIntegerSolution;
  const solutions = entries.map((e) => e.ascii);
  const analysis = {
    numbers: nums,
    target,
    solvable,
    solutionCount: entries.length,
    hasIntegerSolution,
    fractionRequired,
    fractionSolutionCount,
    integerSolutionCount: intOnlyEntries.length,
    minParenthesisDepth: entries.length ? Math.min(...entries.map((e) => e.depth)) : 0,
    maxParenthesisDepth: entries.length ? Math.max(...entries.map((e) => e.depth)) : 0,
    canonicalKeys: entries.map((e) => e.key),
    solutions,
    sampleSolution: solutions[0] || null,
    integerSampleSolution: intOnlyEntries.length ? intOnlyEntries[0].ascii : null,
  };
  analysis.tier = classifyTier(analysis);
  return analysis;
}

/** 按确定性分层判据给题目归类；无解返回 null。 */
export function classifyTier(analysis) {
  if (!analysis || !analysis.solvable) return null;
  if (analysis.fractionRequired || analysis.solutionCount === 1) return "clever";
  if (analysis.solutionCount >= 5) return "starter";
  return "advanced";
}

// ---------------------------------------------------------------------------
// 值域记忆化求解（提示/可解性判定加速）
// ---------------------------------------------------------------------------

function rationalValuesKey(values) {
  return values
    .map((v) => `${v.n}/${v.d}`)
    .sort()
    .join(",");
}

/** 仅按牌面数值判断能否精确到达目标值（记忆化 DFS）。 */
export function canReachTarget(values, target = TARGET) {
  const targetRat = makeRational(target, 1);
  const memo = new Map();
  function rec(vals) {
    if (vals.length === 1) return ratEqual(vals[0], targetRat);
    const key = rationalValuesKey(vals);
    if (memo.has(key)) return memo.get(key);
    const n = vals.length;
    let ok = false;
    for (let i = 0; i < n && !ok; i += 1) {
      for (let j = i + 1; j < n && !ok; j += 1) {
        const a = vals[i];
        const b = vals[j];
        const rest = [];
        for (let k = 0; k < n; k += 1) if (k !== i && k !== j) rest.push(vals[k]);
        const results = [ratAdd(a, b), ratMul(a, b), ratSub(a, b), ratSub(b, a)];
        if (b.n !== 0) results.push(ratDiv(a, b));
        if (a.n !== 0) results.push(ratDiv(b, a));
        for (const v of results) {
          if (v && rec(rest.concat([v]))) {
            ok = true;
            break;
          }
        }
      }
    }
    memo.set(key, ok);
    return ok;
  }
  return rec(values.map((v) => makeRational(v.n, v.d)));
}

/** 给定 4 个整数是否可解（值域记忆化）。 */
export function isSolvableNumbers(numbers, target = TARGET) {
  const nums = (Array.isArray(numbers) ? numbers : []).map(Number);
  return canReachTarget(nums.map((n) => makeRational(n, 1)), target);
}

/**
 * 求一条从当前牌面出发的完整解法（贪心：每步选择"后继仍可解"的合并，优先整数结果与 + × − ÷ 顺序）。
 * 返回 { steps: [{ leftId, rightId, op, leftValue, rightValue, result, resultExpr }], expression, expressionPretty } 或 null。
 */
export function findSolutionSequence(cards, target = TARGET) {
  if (!Array.isArray(cards) || cards.length === 0) return null;
  if (cards.length === 1) {
    if (ratEqual(cards[0].value, makeRational(target, 1))) {
      return { steps: [], expression: cards[0].expr, expressionPretty: exprToPretty(cards[0].expr) };
    }
    return null;
  }
  if (!canReachTarget(cards.map((c) => c.value), target)) return null;

  let cur = cards.map((c) => ({ ...c }));
  const steps = [];
  while (cur.length > 1) {
    const n = cur.length;
    const candidates = [];
    const pairs = [];
    for (let i = 0; i < n; i += 1) {
      for (let j = i + 1; j < n; j += 1) {
        pairs.push([i, j, "+"]);
        pairs.push([i, j, "*"]);
        pairs.push([i, j, "-"]);
        pairs.push([j, i, "-"]);
        pairs.push([i, j, "/"]);
        pairs.push([j, i, "/"]);
      }
    }
    for (const [li, ri, op] of pairs) {
      const left = cur[li];
      const right = cur[ri];
      const value = applyOp(left.value, right.value, op);
      if (!value) continue;
      const rest = [];
      for (let k = 0; k < n; k += 1) if (k !== li && k !== ri) rest.push(cur[k]);
      const ok = canReachTarget(rest.map((c) => c.value).concat([value]), target);
      if (!ok) continue;
      candidates.push({ li, ri, op, left, right, value, integerResult: value.d === 1 });
    }
    if (candidates.length === 0) return null;
    // 稳定排序：整数结果优先，其余保持 + × − ÷ 与牌序的确定性顺序
    candidates.sort((a, b) => Number(b.integerResult) - Number(a.integerResult));
    const pick = candidates[0];
    const resultExpr = `(${pick.left.expr} ${pick.op} ${pick.right.expr})`;
    const newCard = {
      id: "~",
      value: pick.value,
      expr: resultExpr,
      origin: [...(pick.left.origin || []), ...(pick.right.origin || [])],
      merged: true,
    };
    steps.push({
      leftId: pick.left.id,
      rightId: pick.right.id,
      op: pick.op,
      leftValue: pick.left.value,
      rightValue: pick.right.value,
      result: pick.value,
      resultExpr,
    });
    const insertAt = Math.min(pick.li, pick.ri);
    const next = [];
    for (let k = 0; k < n; k += 1) {
      if (k === pick.li || k === pick.ri) {
        if (k === insertAt) next.push(newCard);
        continue;
      }
      next.push(cur[k]);
    }
    cur = next;
  }
  const finalExpr = cur[0].expr;
  return { steps, expression: finalExpr, expressionPretty: exprToPretty(finalExpr) };
}

// ---------------------------------------------------------------------------
// 对局状态机（两数合并交互）
// ---------------------------------------------------------------------------

function cloneCard(card) {
  return {
    id: card.id,
    value: { n: card.value.n, d: card.value.d },
    expr: card.expr,
    origin: Array.isArray(card.origin) ? [...card.origin] : [],
    merged: Boolean(card.merged),
  };
}

function cloneCards(cards) {
  return cards.map(cloneCard);
}

function snapshotOf(state) {
  return {
    cards: state.cards,
    nextId: state.nextId,
    nextMergeSeq: state.nextMergeSeq,
    status: state.status,
    finishedAt: state.finishedAt ?? null,
  };
}

/**
 * 创建一局游戏状态。puzzle 可为 { id, numbers, tier } 或数字数组；displayNumbers 可指定出牌顺序（必须是原数字的排列）。
 */
export function createSessionState(puzzle, opts = {}) {
  const numbers = (Array.isArray(puzzle) ? puzzle : puzzle && puzzle.numbers ? puzzle.numbers : []).map(Number);
  if (numbers.length !== 4 || numbers.some((n) => !Number.isInteger(n) || n < 1 || n > 10)) {
    throw new Error("paw_twentyfour: 题目必须是 4 个 1–10 的整数");
  }
  const display = (Array.isArray(opts.displayNumbers) ? opts.displayNumbers : numbers).map(Number);
  const a = [...numbers].sort((x, y) => x - y);
  const b = [...display].sort((x, y) => x - y);
  if (a.length !== b.length || a.some((v, idx) => v !== b[idx])) {
    throw new Error("paw_twentyfour: displayNumbers 必须是题目数字的排列");
  }
  const cards = display.map((n, idx) => ({
    id: `c${idx}`,
    value: makeRational(n, 1),
    expr: String(n),
    origin: [idx],
    merged: false,
  }));
  const tier = (puzzle && puzzle.tier) || opts.tier || "starter";
  return {
    schema: STATE_SCHEMA,
    gameId: GAME_ID,
    version: VERSION,
    puzzleId: (puzzle && puzzle.id) || opts.puzzleId || null,
    tier,
    target: TARGET,
    numbers: a,
    displayNumbers: display,
    cards,
    initialCards: cloneCards(cards),
    history: [],
    future: [],
    steps: 0,
    attempts: 0,
    hintsUsed: 0,
    nextId: display.length,
    nextMergeSeq: 1,
    status: "playing",
    lastHint: null,
    lastError: null,
    settled: false,
    elapsedMs: 0,
    startedAt: opts.startedAt ?? 0,
    finishedAt: null,
  };
}

/** 所有合法合并动作（有序左右牌 + 运算符，排除除零）。 */
export function getLegalMoves(state) {
  const out = [];
  if (!state || state.status !== "playing") return out;
  const cards = state.cards;
  for (let i = 0; i < cards.length; i += 1) {
    for (let j = 0; j < cards.length; j += 1) {
      if (i === j) continue;
      for (const op of OPS) {
        const value = applyOp(cards[i].value, cards[j].value, op);
        if (value) out.push({ leftId: cards[i].id, rightId: cards[j].id, op, result: value });
      }
    }
  }
  return out;
}

/**
 * 执行一次两数合并（第一张为左操作数，第二张为右操作数）。
 * 纯函数：不修改入参 state；非法操作返回 { ok:false, error, state } 且状态不变。
 * error ∈ BAD_CARD|SAME_CARD|BAD_OP|DIV_ZERO|ROUND_WON|ROUND_STUCK|ALREADY_SETTLED。
 */
export function mergeCards(state, leftId, rightId, op, opts = {}) {
  if (!state) return { ok: false, error: "BAD_STATE", state };
  if (state.settled) return { ok: false, error: "ALREADY_SETTLED", state };
  if (state.status === "won") return { ok: false, error: "ROUND_WON", state };
  if (state.status === "stuck") return { ok: false, error: "ROUND_STUCK", state };
  const opId = normalizeOp(op);
  if (!opId) return { ok: false, error: "BAD_OP", state };
  if (leftId === rightId) return { ok: false, error: "SAME_CARD", state };
  const li = state.cards.findIndex((c) => c.id === leftId);
  const ri = state.cards.findIndex((c) => c.id === rightId);
  if (li < 0 || ri < 0) return { ok: false, error: "BAD_CARD", state };
  const left = state.cards[li];
  const right = state.cards[ri];
  const value = applyOp(left.value, right.value, opId);
  if (!value) return { ok: false, error: "DIV_ZERO", state };

  const expr = `(${left.expr} ${opId} ${right.expr})`;
  const newCard = {
    id: `m${state.nextId}`,
    value,
    expr,
    origin: [...left.origin, ...right.origin].sort((x, y) => x - y),
    merged: true,
  };
  const insertAt = Math.min(li, ri);
  const nextCards = [];
  for (let k = 0; k < state.cards.length; k += 1) {
    if (k === li || k === ri) {
      if (k === insertAt) nextCards.push(newCard);
      continue;
    }
    nextCards.push(state.cards[k]);
  }
  const snapshot = snapshotOf(state);
  const history = [...state.history, snapshot];
  let status = "playing";
  if (nextCards.length === 1) {
    status = ratEqual(value, makeRational(state.target ?? TARGET, 1)) ? "won" : "stuck";
  }
  const finishedAt = status === "playing" ? null : opts.now ?? null;
  const nextState = {
    ...state,
    cards: nextCards,
    history,
    future: [],
    steps: history.length,
    attempts: state.attempts + 1,
    nextId: state.nextId + 1,
    nextMergeSeq: state.nextMergeSeq + 1,
    status,
    lastHint: null,
    lastError: null,
    finishedAt,
  };
  return {
    ok: true,
    state: nextState,
    move: { leftId, rightId, op: opId, result: value, resultText: ratToString(value), expr, card: newCard },
  };
}

/** 撤销一步（不可撤销已结算/已获胜对局；失败返回原状态）。 */
export function undo(state) {
  if (!state) return { ok: false, error: "BAD_STATE", state };
  if (state.settled) return { ok: false, error: "ALREADY_SETTLED", state };
  if (!state.history.length) return { ok: false, error: "NO_HISTORY", state };
  const prev = state.history[state.history.length - 1];
  const history = state.history.slice(0, -1);
  const future = [...state.future, snapshotOf(state)];
  const restored = {
    ...state,
    cards: prev.cards,
    nextId: prev.nextId,
    nextMergeSeq: prev.nextMergeSeq,
    status: prev.status,
    history,
    future,
    steps: history.length,
    lastHint: null,
    lastError: null,
    finishedAt: prev.status === "playing" ? null : prev.finishedAt ?? null,
  };
  return { ok: true, state: restored };
}

/** 重做一步（已结算时不可重做）。 */
export function redo(state) {
  if (!state) return { ok: false, error: "BAD_STATE", state };
  if (state.settled) return { ok: false, error: "ALREADY_SETTLED", state };
  if (!state.future.length) return { ok: false, error: "NO_FUTURE", state };
  const next = state.future[state.future.length - 1];
  const future = state.future.slice(0, -1);
  const history = [...state.history, snapshotOf(state)];
  const restored = {
    ...state,
    cards: next.cards,
    nextId: next.nextId,
    nextMergeSeq: next.nextMergeSeq,
    status: next.status,
    history,
    future,
    steps: history.length,
    lastHint: null,
    lastError: null,
    finishedAt: next.finishedAt ?? null,
  };
  return { ok: true, state: restored };
}

/** 清空本局合并路径（回到初始 4 张牌；保留尝试次数与提示次数；已结算后不可清空）。 */
export function resetRound(state) {
  if (!state) return { ok: false, error: "BAD_STATE", state };
  if (state.settled) return { ok: false, error: "ALREADY_SETTLED", state };
  return {
    ok: true,
    state: {
      ...state,
      cards: cloneCards(state.initialCards),
      history: [],
      future: [],
      steps: 0,
      nextId: state.initialCards.length,
      nextMergeSeq: 1,
      status: "playing",
      lastHint: null,
      lastError: null,
      finishedAt: null,
    },
  };
}

/**
 * 使用一次提示：不修改牌面，仅返回一个"后继仍可解"的合法下一步（或死局时的撤销建议 / 完整思路）。
 * 同一局面重复按提示会切换为展示完整解法；每次调用 hintsUsed + 1。
 */
export function useHint(state) {
  if (!state) return { ok: false, error: "BAD_STATE", state };
  if (state.status === "won") {
    return { ok: false, error: "ROUND_WON", state, hint: { type: "won", message: "这一局已经解开啦~" } };
  }
  if (state.status === "stuck") {
    const hint = {
      type: "undo",
      solvable: false,
      message: "这一组数字凑不到 24 啦，点『撤销』退一步，我陪你重新看~",
    };
    return { ok: true, state: { ...state, hintsUsed: state.hintsUsed + 1, lastHint: hint }, hint };
  }
  const sol = findSolutionSequence(state.cards, state.target ?? TARGET);
  if (!sol || !sol.steps.length) {
    const hint = {
      type: "undo",
      solvable: false,
      message: "现在这几张牌已经走远啦，点『撤销』退一步，我们再换条路~",
    };
    return { ok: true, state: { ...state, hintsUsed: state.hintsUsed + 1, lastHint: hint }, hint };
  }
  const first = sol.steps[0];
  const revealKey = state.cards.map((c) => `${c.id}:${ratKey(c.value)}`).join("|");
  const repeated = Boolean(
    state.lastHint && state.lastHint.type === "move" && state.lastHint.revealKey === revealKey
  );
  const leftText = ratToString(first.leftValue);
  const rightText = ratToString(first.rightValue);
  const opPretty = OP_META[first.op].pretty;
  const resultText = ratToString(first.result);
  const moveLine = `${leftText} ${opPretty} ${rightText} = ${resultText}`;
  const hint = {
    type: "move",
    solvable: true,
    leftId: first.leftId,
    rightId: first.rightId,
    op: first.op,
    leftValue: first.leftValue,
    rightValue: first.rightValue,
    result: first.result,
    resultText,
    leftText,
    rightText,
    isFraction: first.result.d !== 1,
    stepsRemaining: sol.steps.length,
    fullExpression: sol.expression,
    fullExpressionPretty: sol.expressionPretty,
    revealKey,
    revealedSolution: repeated,
    message: repeated
      ? `完整思路：${sol.expressionPretty} = 24`
      : `先合并 ${moveLine} 试试吧！${
          first.result.d !== 1 ? "别怕分数，它会是关键一步哟~" : "两张牌点好，再点运算符就行~"
        }`,
  };
  return { ok: true, state: { ...state, hintsUsed: state.hintsUsed + 1, lastHint: hint }, hint };
}

/** 极简错误文案（UI 也可自行覆盖）。 */
export function describeError(error) {
  switch (error) {
    case "DIV_ZERO":
      return "不能除以 0 哟，换一个运算符试试~";
    case "SAME_CARD":
      return "要选两张不同的牌才能合体啦~";
    case "BAD_CARD":
      return "这张牌已经合并过啦，重新点一张吧~";
    case "BAD_OP":
      return "先选好运算符再合并哟~";
    case "ROUND_WON":
      return "这一局已经达成 24 啦~";
    case "ROUND_STUCK":
      return "最后一张不是 24 呢，撤销一步再试试~";
    case "ALREADY_SETTLED":
      return "这一局已经结算啦，换一题继续吧~";
    case "NO_HISTORY":
      return "还没有可以撤销的步骤哟~";
    case "NO_FUTURE":
      return "还没有可以重做的步骤哟~";
    default:
      return "这一步没合上，再试一次吧~";
  }
}

// ---------------------------------------------------------------------------
// 计分与安全限幅（与 SDK 上限对齐：coins 5..80，fish 0..5，love 1..25）
// ---------------------------------------------------------------------------

/**
 * 结算奖励（确定性公式）：
 *   coins = clamp(14 + 档位(0/6/12) + 用时(18/12/7/3/0) + 提示(14/8/3/0) + 干净尝试(6/3/0), 5, 80)
 *   fish  = clamp(1 + 零提示(1) + 用时≤45s(1) + 巧思档(1), 0, 5)
 *   score = coins × 10
 * 未完成对局不结算（score 0），若调用则只保留保底 5 币的安慰值。
 */
export function computeReward(input = {}) {
  const completed = Boolean(input.completed);
  const elapsedSec = Math.max(0, Number(input.elapsedSec) || 0);
  const hintsUsed = Math.max(0, Math.trunc(Number(input.hintsUsed) || 0));
  const attempts = Math.max(0, Math.trunc(Number(input.attempts) || 0));
  const tier = TIER_META[input.tier] ? input.tier : "starter";
  const tierBonus = TIER_META[tier].awardBonus;
  const timeBonus = elapsedSec <= 20 ? 18 : elapsedSec <= 40 ? 12 : elapsedSec <= 70 ? 7 : elapsedSec <= 120 ? 3 : 0;
  const hintBonus = hintsUsed === 0 ? 14 : hintsUsed === 1 ? 8 : hintsUsed === 2 ? 3 : 0;
  const cleanBonus = attempts <= 3 ? 6 : attempts <= 5 ? 3 : 0;

  if (!completed) {
    return {
      completed: false,
      score: 0,
      coins: REWARD_CAPS.minCoins,
      fish: 0,
      loveDelta: REWARD_CAPS.minLove,
      unlockedStickerId: null,
      elapsedSec,
      breakdown: { baseCoins: REWARD_CAPS.baseCoins, tierBonus: 0, timeBonus: 0, hintBonus: 0, cleanBonus: 0, settled: false },
    };
  }

  const rawCoins = REWARD_CAPS.baseCoins + tierBonus + timeBonus + hintBonus + cleanBonus;
  const coins = Math.max(REWARD_CAPS.minCoins, Math.min(REWARD_CAPS.maxCoins, rawCoins));
  const fish = Math.max(
    0,
    Math.min(REWARD_CAPS.maxFish, 1 + (hintsUsed === 0 ? 1 : 0) + (elapsedSec <= 45 ? 1 : 0) + (tier === "clever" ? 1 : 0))
  );
  const loveDelta = Math.max(REWARD_CAPS.minLove, Math.min(REWARD_CAPS.maxLove, 5 + Math.floor(coins / 12)));
  return {
    completed: true,
    score: coins * 10,
    coins,
    fish,
    loveDelta,
    unlockedStickerId: STICKER_ID,
    elapsedSec,
    breakdown: { baseCoins: REWARD_CAPS.baseCoins, tierBonus, timeBonus, hintBonus, cleanBonus, settled: true },
  };
}

/**
 * 复核已完成对局：最终一张牌恰为 24，且其表达式恰好使用题目 4 个数字各一次。
 */
export function validateCompletedState(state) {
  if (!state) return { valid: false, error: "BAD_STATE" };
  if (state.status !== "won") return { valid: false, error: "NOT_WON" };
  if (!state.cards || state.cards.length !== 1) return { valid: false, error: "CARD_COUNT" };
  const finalCard = state.cards[0];
  if (!ratEqual(finalCard.value, makeRational(state.target ?? TARGET, 1))) {
    return { valid: false, error: "NOT_TARGET", value: finalCard.value };
  }
  const check = validateSolution(finalCard.expr, state.numbers, state.target ?? TARGET);
  if (!check.valid) return { valid: false, error: check.error, value: finalCard.value, expression: finalCard.expr };
  return {
    valid: true,
    value: finalCard.value,
    valueText: ratToString(finalCard.value),
    expression: finalCard.expr,
    expressionPretty: exprToPretty(finalCard.expr),
  };
}

// ---------------------------------------------------------------------------
// 状态序列化 / 反序列化
// ---------------------------------------------------------------------------

function serializeCard(card) {
  return {
    id: card.id,
    value: { n: card.value.n, d: card.value.d },
    expr: card.expr,
    origin: [...card.origin],
    merged: Boolean(card.merged),
  };
}

function deserializeCard(raw) {
  if (!raw || typeof raw !== "object") return null;
  const value = makeRational(raw.value && raw.value.n, raw.value && raw.value.d);
  if (!value || typeof raw.id !== "string" || typeof raw.expr !== "string") return null;
  return {
    id: raw.id,
    value,
    expr: raw.expr,
    origin: Array.isArray(raw.origin) ? raw.origin.map(Number) : [],
    merged: Boolean(raw.merged),
  };
}

function serializeSnapshot(snap) {
  return {
    cards: snap.cards.map(serializeCard),
    nextId: snap.nextId,
    nextMergeSeq: snap.nextMergeSeq,
    status: snap.status,
    finishedAt: snap.finishedAt ?? null,
  };
}

/** 将完整对局状态转为可 JSON 化对象（含历史与重做栈）。 */
export function serializeState(state) {
  return {
    schema: state.schema || STATE_SCHEMA,
    gameId: state.gameId || GAME_ID,
    version: state.version || VERSION,
    puzzleId: state.puzzleId ?? null,
    tier: state.tier,
    target: state.target ?? TARGET,
    numbers: [...state.numbers],
    displayNumbers: [...state.displayNumbers],
    cards: state.cards.map(serializeCard),
    initialCards: state.initialCards.map(serializeCard),
    history: state.history.map(serializeSnapshot),
    future: state.future.map(serializeSnapshot),
    steps: state.steps,
    attempts: state.attempts,
    hintsUsed: state.hintsUsed,
    nextId: state.nextId,
    nextMergeSeq: state.nextMergeSeq,
    status: state.status,
    lastHint: state.lastHint ? JSON.parse(JSON.stringify(state.lastHint)) : null,
    lastError: state.lastError ?? null,
    settled: Boolean(state.settled),
    elapsedMs: state.elapsedMs ?? 0,
    startedAt: state.startedAt ?? 0,
    finishedAt: state.finishedAt ?? null,
  };
}

/** 从 JSON 对象恢复对局状态；结构非法返回 { ok:false, error }。 */
export function deserializeState(raw) {
  if (!raw || typeof raw !== "object") return { ok: false, error: "BAD_PAYLOAD" };
  if (raw.schema && raw.schema !== STATE_SCHEMA) return { ok: false, error: "BAD_SCHEMA" };
  const cards = Array.isArray(raw.cards) ? raw.cards.map(deserializeCard) : null;
  if (!cards || cards.length < 1 || cards.some((c) => !c)) return { ok: false, error: "BAD_CARDS" };
  const initialCards = Array.isArray(raw.initialCards) ? raw.initialCards.map(deserializeCard) : null;
  if (!initialCards || initialCards.length !== 4 || initialCards.some((c) => !c)) return { ok: false, error: "BAD_INITIAL_CARDS" };
  const history = Array.isArray(raw.history)
    ? raw.history.map((s) => {
        const sc = Array.isArray(s.cards) ? s.cards.map(deserializeCard) : null;
        if (!sc || sc.some((c) => !c)) return null;
        return {
          cards: sc,
          nextId: Number(s.nextId) || sc.length,
          nextMergeSeq: Number(s.nextMergeSeq) || 1,
          status: typeof s.status === "string" ? s.status : "playing",
          finishedAt: s.finishedAt ?? null,
        };
      })
    : [];
  if (history.some((s) => !s)) return { ok: false, error: "BAD_HISTORY" };
  const future = Array.isArray(raw.future)
    ? raw.future.map((s) => {
        const sc = Array.isArray(s.cards) ? s.cards.map(deserializeCard) : null;
        if (!sc || sc.some((c) => !c)) return null;
        return {
          cards: sc,
          nextId: Number(s.nextId) || sc.length,
          nextMergeSeq: Number(s.nextMergeSeq) || 1,
          status: typeof s.status === "string" ? s.status : "playing",
          finishedAt: s.finishedAt ?? null,
        };
      })
    : [];
  if (future.some((s) => !s)) return { ok: false, error: "BAD_FUTURE" };
  const status = ["playing", "won", "stuck"].includes(raw.status) ? raw.status : null;
  if (!status) return { ok: false, error: "BAD_STATUS" };
  const numbers = (Array.isArray(raw.numbers) ? raw.numbers : []).map(Number);
  if (numbers.length !== 4 || numbers.some((n) => !Number.isInteger(n) || n < 1 || n > 10)) {
    return { ok: false, error: "BAD_NUMBERS" };
  }
  const state = {
    schema: STATE_SCHEMA,
    gameId: GAME_ID,
    version: VERSION,
    puzzleId: raw.puzzleId ?? null,
    tier: TIER_META[raw.tier] ? raw.tier : "starter",
    target: Number(raw.target) || TARGET,
    numbers: [...numbers].sort((a, b) => a - b),
    displayNumbers: (Array.isArray(raw.displayNumbers) ? raw.displayNumbers : numbers).map(Number),
    cards,
    initialCards,
    history,
    future,
    steps: history.length,
    attempts: Math.max(0, Math.trunc(Number(raw.attempts) || 0)),
    hintsUsed: Math.max(0, Math.trunc(Number(raw.hintsUsed) || 0)),
    nextId: Math.max(4, Math.trunc(Number(raw.nextId) || 4)),
    nextMergeSeq: Math.max(1, Math.trunc(Number(raw.nextMergeSeq) || 1)),
    status,
    lastHint: raw.lastHint ?? null,
    lastError: raw.lastError ?? null,
    settled: Boolean(raw.settled),
    elapsedMs: Math.max(0, Number(raw.elapsedMs) || 0),
    startedAt: Number(raw.startedAt) || 0,
    finishedAt: raw.finishedAt ?? null,
  };
  return { ok: true, state };
}

// ---------------------------------------------------------------------------
// 展示辅助
// ---------------------------------------------------------------------------

export function formatElapsed(totalSec) {
  const sec = Math.max(0, Math.floor(Number(totalSec) || 0));
  const mm = String(Math.floor(sec / 60)).padStart(2, "0");
  const ss = String(sec % 60).padStart(2, "0");
  return `${mm}:${ss}`;
}

/** 确定性出牌顺序：用题号字符串做稳定散列，得到非降序感的固定排列（题目数字不变）。 */
export function deterministicDisplayOrder(numbers, seed = "") {
  const arr = (Array.isArray(numbers) ? numbers : []).map(Number);
  const key = String(seed || arr.join("-"));
  let h = 2166136261 >>> 0;
  for (let i = 0; i < key.length; i += 1) {
    h ^= key.charCodeAt(i);
    h = Math.imul(h, 16777619) >>> 0;
  }
  const idx = arr.map((_, i) => i);
  for (let i = idx.length - 1; i > 0; i -= 1) {
    h = (Math.imul(h, 1664525) + 1013904223) >>> 0;
    const j = h % (i + 1);
    const tmp = idx[i];
    idx[i] = idx[j];
    idx[j] = tmp;
  }
  return idx.map((i) => arr[i]);
}

export default {
  GAME_ID,
  VERSION,
  TARGET,
  STICKER_ID,
  OPS,
  OP_META,
  TIER_META,
  REWARD_CAPS,
  makeRational,
  applyOp,
  evaluateExpression,
  validateSolution,
  enumerateCanonicalSolutions,
  analyzeNumbers,
  classifyTier,
  canReachTarget,
  isSolvableNumbers,
  findSolutionSequence,
  createSessionState,
  getLegalMoves,
  mergeCards,
  undo,
  redo,
  resetRound,
  useHint,
  describeError,
  computeReward,
  validateCompletedState,
  serializeState,
  deserializeState,
  formatElapsed,
  deterministicDisplayOrder,
};
