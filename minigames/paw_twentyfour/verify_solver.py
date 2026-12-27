#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
verify_solver.py — 《萌爪算数屋·二十四点 paw_twentyfour》独立 Python 精确有理数验证器
本文件是**独立实现**（Python fractions.Fraction + 自写规范表达式枚举/解析器/状态机参考模型），
不复制 JS 源码；通过 core_probe.mjs 调用 game_core.mjs 做跨语言对拍。

验证内容：
1. 独立穷举全部 715 种无序可重复 1–10 四数组合：可解性、规范解数、整数中间值解、分数依赖、括号深度；
   与 JS 求解器逐题比对（715/715，可解性/解数/规范解集合完全一致）；
2. 题库全量核验（108 题、3 档各 36、互不重复、分层判据、每题至少 1 条精确解且全部规范解可验证）；
3. 非法表达式拒绝（除零/重复/遗漏/非法字符/小数/一元负号/括号不匹配/前导零/非目标值等）；
4. 200 组固定种子随机题 JS/Python 一致（可解性/解数/解法/非法扰动）；
5. 500 组固定操作序列：逐步对比中间状态（含除零拒绝、同牌/坏牌/坏运算符、撤销/重做/清空、提示、
   序列化往返、自动跟随提示合并获胜、奖励公式与安全限幅），验证撤销恢复错误 0、提示不产生无解后继 0；
6. 10,000 次求解/提示延迟压测（P95 ≤ 100ms）。

输出：mailbox/reports/minigames/r3/PAW-MG-222/solver_report.json 与 python_oracle_715.json
"""
from __future__ import annotations

import datetime
import hashlib
import json
import math
import random
import re
import subprocess
import sys
import time
from collections import Counter
from copy import deepcopy
from fractions import Fraction
from pathlib import Path

HERE = Path(__file__).resolve().parent
GAME_ROOT = HERE
PAW_ROOT = HERE.parents[1]
REPO_ROOT = HERE.parents[3]
REPORT_DIR = REPO_ROOT / "mailbox" / "reports" / "minigames" / "r3" / "PAW-MG-222"
ORACLE_PATH = REPORT_DIR / "python_oracle_715.json"
SOLVER_REPORT_PATH = REPORT_DIR / "solver_report.json"
DISPATCH_PATH = REPO_ROOT / "mailbox" / "control" / "dispatch" / "r3" / "PAW-MG-222.md"
ANCHOR_DATE = "2026-12-27"
PROBE = GAME_ROOT / "core_probe.mjs"
OPS = ["+", "-", "*", "/"]
STICKER_ID = "sticker_paw_twentyfour"

# ===========================================================================
# 一、独立 Python 精确有理数求解器（规范表达式树 + 两数合并 DFS）
# ===========================================================================


def canonicalize(expr):
    """规范形式：+ 与 * 展平后按规范键字典序排序并左结合重建；- 与 / 保留有序二元结构。"""
    if expr[0] == "n":
        return expr
    op, left, right = expr
    if op in ("+", "*"):
        items = []

        def collect(node):
            if node[0] == op:
                collect(node[1])
                collect(node[2])
            else:
                items.append(canonicalize(node))

        collect(expr)
        items.sort(key=canonical_key)
        cur = items[0]
        for it in items[1:]:
            cur = (op, cur, it)
        return cur
    return (op, canonicalize(left), canonicalize(right))


def canonical_key(expr):
    if expr[0] == "n":
        return str(expr[1])
    return f"({expr[0]} {canonical_key(expr[1])} {canonical_key(expr[2])})"


def expr_depth(expr):
    if expr[0] == "n":
        return 0
    return 1 + max(expr_depth(expr[1]), expr_depth(expr[2]))


def ascii_expression(expr):
    if expr[0] == "n":
        return str(expr[1])
    return f"({ascii_expression(expr[1])} {expr[0]} {ascii_expression(expr[2])})"


def enumerate_solutions_py(numbers, target=24):
    """独立实现：两数合并 DFS，收集全部规范解。返回 dict: canonical_key -> {intOnly, depth, ascii}。"""
    found = {}
    init = [(Fraction(n), ("n", int(n)), True) for n in numbers]

    def rec(cards):
        if len(cards) == 1:
            value, tree, int_ok = cards[0]
            if value == target:
                norm = canonicalize(tree)
                key = canonical_key(norm)
                if key not in found:
                    found[key] = {
                        "intOnly": bool(int_ok),
                        "depth": expr_depth(norm),
                        "ascii": ascii_expression(norm),
                    }
            return
        k = len(cards)
        for i in range(k):
            for j in range(i + 1, k):
                av, at, ai = cards[i]
                bv, bt, bi = cards[j]
                rest = [cards[t] for t in range(k) if t != i and t != j]
                cands = [
                    ("+", at, bt, av + bv),
                    ("*", at, bt, av * bv),
                    ("-", at, bt, av - bv),
                    ("-", bt, at, bv - av),
                ]
                if bv != 0:
                    cands.append(("/", at, bt, av / bv))
                if av != 0:
                    cands.append(("/", bt, at, bv / av))
                for op, lt, rt, value in cands:
                    int_ok = ai and bi and value.denominator == 1
                    rec(rest + [(value, (op, lt, rt), int_ok)])

    rec(init)
    return found


def analyze_py(numbers, target=24):
    nums = sorted(int(n) for n in numbers)
    found = enumerate_solutions_py(nums, target)
    entries = sorted(found.items(), key=lambda kv: kv[0])
    solutions = [v["ascii"] for _, v in entries]
    int_entries = [v for _, v in entries if v["intOnly"]]
    solvable = len(entries) > 0
    has_integer = len(int_entries) > 0
    return {
        "numbers": nums,
        "target": target,
        "solvable": solvable,
        "solutionCount": len(entries),
        "hasIntegerSolution": has_integer,
        "fractionRequired": bool(solvable and not has_integer),
        "fractionSolutionCount": len(entries) - len(int_entries),
        "integerSolutionCount": len(int_entries),
        "minParenthesisDepth": min((v["depth"] for _, v in entries), default=0),
        "maxParenthesisDepth": max((v["depth"] for _, v in entries), default=0),
        "canonicalKeys": [k for k, _ in entries],
        "solutions": solutions,
        "tier": classify_tier_py(
            {
                "solvable": solvable,
                "fractionRequired": bool(solvable and not has_integer),
                "solutionCount": len(entries),
            }
        ),
    }


def classify_tier_py(analysis):
    if not analysis.get("solvable"):
        return None
    if analysis.get("fractionRequired") or analysis.get("solutionCount") == 1:
        return "clever"
    if analysis.get("solutionCount", 0) >= 5:
        return "starter"
    return "advanced"


def can_reach(values, target=24):
    """值域记忆化可解性判定（sorted tuple of Fraction）。"""
    vals = tuple(sorted(Fraction(v) for v in values))
    return _can_reach_cached(vals, Fraction(target))


_MEMO = {}


def _can_reach_cached(vals, target):
    if len(vals) == 1:
        return vals[0] == target
    key = (vals, target)
    if key in _MEMO:
        return _MEMO[key]
    k = len(vals)
    ok = False
    for i in range(k):
        for j in range(i + 1, k):
            a, b = vals[i], vals[j]
            rest = [vals[t] for t in range(k) if t != i and t != j]
            cands = [a + b, a * b, a - b, b - a]
            if b != 0:
                cands.append(a / b)
            if a != 0:
                cands.append(b / a)
            for v in cands:
                if _can_reach_cached(tuple(sorted(rest + [v])), target):
                    ok = True
                    break
            if ok:
                break
        if ok:
            break
    _MEMO[key] = ok
    return ok


# ===========================================================================
# 二、独立 Python 表达式解析 / 验证
# ===========================================================================

TOKEN_OK = set("0123456789+-*/() ")


def normalize_op(op):
    if not isinstance(op, str):
        return None
    s = op.strip()
    if s in ("+", "＋", "add", "plus"):
        return "+"
    if s in ("-", "−", "–", "—", "－", "sub", "minus"):
        return "-"
    if s in ("*", "×", "✕", "x", "mul", "times"):
        return "*"
    if s in ("/", "÷", "div", "divide"):
        return "/"
    return None


def apply_op_py(a, b, op):
    op_id = normalize_op(op)
    if op_id is None:
        return None
    if op_id == "+":
        return a + b
    if op_id == "-":
        return a - b
    if op_id == "*":
        return a * b
    if b == 0:
        return None
    return a / b


def rat_text(value):
    return str(value.numerator) if value.denominator == 1 else f"{value.numerator}/{value.denominator}"


def evaluate_py(raw):
    """独立递归下降解析器；错误码与 JS 侧约定一致：EMPTY/BAD_CHAR/BAD_NUMBER/SYNTAX/DIV_ZERO。"""
    if not isinstance(raw, str):
        return {"ok": False, "error": "SYNTAX"}
    s = raw.strip()
    if not s:
        return {"ok": False, "error": "EMPTY"}
    s = s.replace("×", "*").replace("✕", "*").replace("÷", "/")
    for ch in "−–—":
        s = s.replace(ch, "-")
    s = s.replace("（", "(").replace("）", ")")
    s = re.sub(r"\s+", " ", s)
    for ch in s:
        if ch not in TOKEN_OK:
            return {"ok": False, "error": "BAD_CHAR"}

    tokens = []
    i = 0
    while i < len(s):
        ch = s[i]
        if ch == " ":
            i += 1
            continue
        if ch.isdigit():
            j = i
            while j < len(s) and s[j].isdigit():
                j += 1
            literal = s[i:j]
            if len(literal) > 1 and literal[0] == "0":
                return {"ok": False, "error": "BAD_NUMBER"}
            tokens.append(("num", int(literal)))
            i = j
            continue
        if ch in "+-*/()":
            tokens.append((ch, None))
            i += 1
            continue
        return {"ok": False, "error": "BAD_CHAR"}
    if not tokens:
        return {"ok": False, "error": "EMPTY"}

    pos = [0]
    used = []
    div_zero = [False]

    def peek():
        return tokens[pos[0]] if pos[0] < len(tokens) else None

    def parse_factor():
        tk = peek()
        if tk is None:
            return None
        if tk[0] == "num":
            pos[0] += 1
            used.append(tk[1])
            return Fraction(tk[1])
        if tk[0] == "(":
            pos[0] += 1
            inner = parse_sum()
            if inner is None:
                return None
            close = peek()
            if close is None or close[0] != ")":
                return None
            pos[0] += 1
            return inner
        return None

    def parse_product():
        left = parse_factor()
        if left is None:
            return None
        while peek() is not None and peek()[0] in ("*", "/"):
            op = peek()[0]
            pos[0] += 1
            right = parse_factor()
            if right is None:
                return None
            if op == "*":
                left = left * right
            else:
                if right == 0:
                    div_zero[0] = True
                    return None
                left = left / right
        return left

    def parse_sum():
        left = parse_product()
        if left is None:
            return None
        while peek() is not None and peek()[0] in ("+", "-"):
            op = peek()[0]
            pos[0] += 1
            right = parse_product()
            if right is None:
                return None
            left = left + right if op == "+" else left - right
        return left

    value = parse_sum()
    if div_zero[0]:
        return {"ok": False, "error": "DIV_ZERO", "numbers": used}
    if value is None or pos[0] != len(tokens):
        return {"ok": False, "error": "SYNTAX", "numbers": used}
    return {"ok": True, "value": value, "valueText": rat_text(value), "numbers": used}


def validate_py(expr, numbers, target=24):
    nums = [int(n) for n in numbers]
    res = evaluate_py(expr)
    if not res["ok"]:
        return {"valid": False, "error": res["error"], "valueText": None, "used": res.get("numbers", []), "expected": nums}
    if sorted(res["numbers"]) != sorted(nums):
        return {"valid": False, "error": "NUMBER_MISMATCH", "valueText": res["valueText"], "used": res["numbers"], "expected": nums}
    if res["value"] != Fraction(target):
        return {"valid": False, "error": "NOT_TARGET", "valueText": res["valueText"], "used": res["numbers"], "expected": nums}
    return {"valid": True, "error": None, "valueText": res["valueText"], "used": res["numbers"], "expected": nums}


# ===========================================================================
# 三、独立 Python 状态机参考模型（两数合并 + 撤销/重做/清空 + 提示记账 + 奖励）
# ===========================================================================


class RefState:
    def __init__(self, numbers, display, tier="starter", puzzle_id="seq"):
        self.numbers = sorted(int(n) for n in numbers)
        self.display = [int(n) for n in display]
        self.tier = tier
        self.puzzle_id = puzzle_id
        self.cards = [
            {"id": f"c{i}", "value": Fraction(n), "expr": str(n), "origin": [i], "merged": False}
            for i, n in enumerate(self.display)
        ]
        self.initial_cards = deepcopy(self.cards)
        self.history = []
        self.future = []
        self.steps = 0
        self.attempts = 0
        self.hints_used = 0
        self.next_id = len(self.display)
        self.next_merge_seq = 1
        self.status = "playing"

    def _snapshot(self):
        return {
            "cards": deepcopy(self.cards),
            "nextId": self.next_id,
            "nextMergeSeq": self.next_merge_seq,
            "status": self.status,
        }

    def _restore(self, snap):
        self.cards = deepcopy(snap["cards"])
        self.next_id = snap["nextId"]
        self.next_merge_seq = snap["nextMergeSeq"]
        self.status = snap["status"]

    def merge(self, left_id, right_id, op):
        if self.status == "won":
            return False, "ROUND_WON"
        if self.status == "stuck":
            return False, "ROUND_STUCK"
        op_id = normalize_op(op)
        if op_id is None:
            return False, "BAD_OP"
        if left_id == right_id:
            return False, "SAME_CARD"
        ids = [c["id"] for c in self.cards]
        if left_id not in ids or right_id not in ids:
            return False, "BAD_CARD"
        li = ids.index(left_id)
        ri = ids.index(right_id)
        left = self.cards[li]
        right = self.cards[ri]
        value = apply_op_py(left["value"], right["value"], op_id)
        if value is None:
            return False, "DIV_ZERO"
        expr = f"({left['expr']} {op_id} {right['expr']})"
        new_card = {
            "id": f"m{self.next_id}",
            "value": value,
            "expr": expr,
            "origin": sorted(left["origin"] + right["origin"]),
            "merged": True,
        }
        insert_at = min(li, ri)
        next_cards = []
        for k in range(len(self.cards)):
            if k == li or k == ri:
                if k == insert_at:
                    next_cards.append(new_card)
                continue
            next_cards.append(self.cards[k])
        self.history.append(self._snapshot())
        self.future = []
        self.cards = next_cards
        self.next_id += 1
        self.next_merge_seq += 1
        self.steps = len(self.history)
        self.attempts += 1
        if len(next_cards) == 1:
            self.status = "won" if value == Fraction(24) else "stuck"
        else:
            self.status = "playing"
        return True, None

    def undo(self):
        if not self.history:
            return False, "NO_HISTORY"
        prev = self.history.pop()
        self.future.append(self._snapshot())
        self._restore(prev)
        self.steps = len(self.history)
        return True, None

    def redo(self):
        if not self.future:
            return False, "NO_FUTURE"
        nxt = self.future.pop()
        self.history.append(self._snapshot())
        self._restore(nxt)
        self.steps = len(self.history)
        return True, None

    def reset(self):
        self.cards = deepcopy(self.initial_cards)
        self.history = []
        self.future = []
        self.steps = 0
        self.next_id = len(self.initial_cards)
        self.next_merge_seq = 1
        self.status = "playing"
        return True, None

    def legal_move_count(self):
        if self.status != "playing":
            return 0
        count = 0
        for i in range(len(self.cards)):
            for j in range(len(self.cards)):
                if i == j:
                    continue
                for op in OPS:
                    if apply_op_py(self.cards[i]["value"], self.cards[j]["value"], op) is not None:
                        count += 1
        return count

    def condensed(self):
        return {
            "cards": [
                {
                    "id": c["id"],
                    "value": [c["value"].numerator, c["value"].denominator],
                    "expr": c["expr"],
                    "origin": list(c["origin"]),
                    "merged": bool(c["merged"]),
                }
                for c in self.cards
            ],
            "status": self.status,
            "steps": self.steps,
            "attempts": self.attempts,
            "hintsUsed": self.hints_used,
            "historyLen": len(self.history),
            "futureLen": len(self.future),
            "nextId": self.next_id,
            "nextMergeSeq": self.next_merge_seq,
            "settled": False,
            "puzzleId": self.puzzle_id,
            "tier": self.tier,
        }


def py_reward(elapsed_sec, hints_used, attempts, tier):
    tier_bonus = {"starter": 0, "advanced": 6, "clever": 12}[tier]
    time_bonus = 18 if elapsed_sec <= 20 else 12 if elapsed_sec <= 40 else 7 if elapsed_sec <= 70 else 3 if elapsed_sec <= 120 else 0
    hint_bonus = 14 if hints_used == 0 else 8 if hints_used == 1 else 3 if hints_used == 2 else 0
    clean_bonus = 6 if attempts <= 3 else 3 if attempts <= 5 else 0
    coins = max(5, min(80, 14 + tier_bonus + time_bonus + hint_bonus + clean_bonus))
    fish = max(0, min(5, 1 + (1 if hints_used == 0 else 0) + (1 if elapsed_sec <= 45 else 0) + (1 if tier == "clever" else 0)))
    love = max(1, min(25, 5 + coins // 12))
    return {"coins": coins, "fish": fish, "loveDelta": love, "score": coins * 10, "unlockedStickerId": STICKER_ID}


# ===========================================================================
# 四、JS 探针调用
# ===========================================================================


def call_probe(payload, timeout=300):
    proc = subprocess.run(
        ["node", str(PROBE)],
        input=json.dumps(payload, ensure_ascii=False),
        capture_output=True,
        text=True,
        cwd=str(GAME_ROOT),
        timeout=timeout,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"core_probe failed rc={proc.returncode}: {proc.stderr[:2000]} {proc.stdout[:2000]}")
    try:
        data = json.loads(proc.stdout)
    except Exception as exc:
        raise RuntimeError(f"core_probe bad JSON: {exc}: {proc.stdout[:1000]}")
    if not data.get("ok"):
        raise RuntimeError(f"core_probe error: {data.get('error')}")
    return data


def sha256_text(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def all_combos():
    out = []
    for a in range(1, 11):
        for b in range(a, 11):
            for c in range(b, 11):
                for d in range(c, 11):
                    out.append([a, b, c, d])
    return out


def pct(sorted_vals, p):
    if not sorted_vals:
        return 0.0
    idx = min(len(sorted_vals) - 1, int((len(sorted_vals) - 1) * p))
    return round(float(sorted_vals[idx]), 4)


# ===========================================================================
# 五、检查项实现
# ===========================================================================


def check_715(combos):
    t0 = time.time()
    py_map = {}
    for nums in combos:
        py_map[tuple(nums)] = analyze_py(nums)
    py_elapsed = round(time.time() - t0, 3)

    js = call_probe({"cmd": "analyze_combos", "combos": combos})
    js_rows = js["results"]
    mismatches = []
    field_mismatches = Counter()
    for nums, jr in zip(combos, js_rows):
        pr = py_map[tuple(nums)]
        for field in (
            "solvable",
            "solutionCount",
            "hasIntegerSolution",
            "fractionRequired",
            "fractionSolutionCount",
            "integerSolutionCount",
            "minParenthesisDepth",
            "maxParenthesisDepth",
            "canonicalKeys",
            "solutions",
            "tier",
        ):
            if pr[field] != jr[field]:
                field_mismatches[field] += 1
                if len(mismatches) < 10:
                    mismatches.append({"numbers": nums, "field": field, "python": pr[field], "js": jr[field]})
    solvable = [n for n in combos if py_map[tuple(n)]["solvable"]]
    int_only = [n for n in combos if py_map[tuple(n)]["hasIntegerSolution"]]
    frac_only = [n for n in combos if py_map[tuple(n)]["fractionRequired"]]
    dist = Counter(py_map[tuple(n)]["solutionCount"] for n in combos)
    py_digest = sha256_text(json.dumps([[n, py_map[tuple(n)]["solvable"], py_map[tuple(n)]["solutionCount"], py_map[tuple(n)]["canonicalKeys"]] for n in combos], ensure_ascii=False))
    js_digest = sha256_text(json.dumps([[n, jr["solvable"], jr["solutionCount"], jr["canonicalKeys"]] for n, jr in zip(combos, js_rows)], ensure_ascii=False))
    return {
        "combos": len(combos),
        "python_elapsed_sec": py_elapsed,
        "solvable": len(solvable),
        "unsolvable": len(combos) - len(solvable),
        "integerOnlySolvable": len(int_only),
        "fractionRequired": len(frac_only),
        "fractionRequiredCombos": frac_only,
        "solutionCountHistogram": {str(k): dist[k] for k in sorted(dist)},
        "js_python_mismatch": len(mismatches),
        "field_mismatch_counts": dict(field_mismatches),
        "mismatch_samples": mismatches,
        "python_digest_sha256": py_digest,
        "js_digest_sha256": js_digest,
        "digest_match": py_digest == js_digest,
        "oracle": py_map,
    }


def check_bank(combos):
    exported = call_probe({"cmd": "export_bank"})
    bank_meta = exported["bankMeta"]
    puzzles = exported["puzzles"]
    errors = []
    if len(puzzles) != 108:
        errors.append(f"bank size {len(puzzles)} != 108")
    ids = set()
    combos_used = set()
    tier_counts = Counter()
    tier_rule_counts = Counter()
    all_solution_valid = 0
    solution_checks = 0
    puzzles_python = []
    for p in puzzles:
        pid = p["id"]
        nums = p["numbers"]
        if pid in ids:
            errors.append(f"duplicate id {pid}")
        ids.add(pid)
        key = tuple(nums)
        if key in combos_used:
            errors.append(f"duplicate combo {nums}")
        combos_used.add(key)
        if key not in {tuple(c) for c in combos}:
            errors.append(f"combo out of 715 range {nums}")
        tier_counts[p["tier"]] += 1
        analysis = analyze_py(nums)
        puzzles_python.append({"id": pid, "numbers": nums, "tier": p["tier"], "analysis": analysis})
        for field in (
            "solutionCount",
            "hasIntegerSolution",
            "fractionRequired",
            "integerSolutionCount",
            "fractionSolutionCount",
            "minParenthesisDepth",
            "maxParenthesisDepth",
        ):
            if p.get(field) != analysis[field]:
                errors.append(f"{pid} field {field} mismatch: bank={p.get(field)} python={analysis[field]}")
        if p["tier"] != analysis["tier"]:
            errors.append(f"{pid} tier mismatch: {p['tier']} vs {analysis['tier']}")
        exp_tier = classify_tier_py(analysis)
        if exp_tier != p["tier"]:
            errors.append(f"{pid} classify mismatch")
        # 分层判据复核
        if p["tier"] == "starter":
            if not (analysis["hasIntegerSolution"] and analysis["solutionCount"] >= 5):
                errors.append(f"{pid} violates starter rule")
        elif p["tier"] == "advanced":
            if not (analysis["hasIntegerSolution"] and 2 <= analysis["solutionCount"] <= 4):
                errors.append(f"{pid} violates advanced rule")
        elif p["tier"] == "clever":
            if not (analysis["fractionRequired"] or analysis["solutionCount"] == 1):
                errors.append(f"{pid} violates clever rule")
            if analysis["fractionRequired"]:
                tier_rule_counts["cleverFractionRequired"] += 1
            if analysis["solutionCount"] == 1:
                tier_rule_counts["cleverUniqueSolution"] += 1
        else:
            errors.append(f"{pid} unknown tier {p['tier']}")
        # 解法校验
        if not p.get("solutions"):
            errors.append(f"{pid} has no solutions")
        for sol in p.get("solutions", []):
            solution_checks += 1
            vr = validate_py(sol, nums)
            if not vr["valid"]:
                errors.append(f"{pid} solution invalid: {sol} -> {vr['error']}")
            else:
                all_solution_valid += 1
        sv = validate_py(p.get("sampleSolution"), nums)
        if not sv["valid"]:
            errors.append(f"{pid} sampleSolution invalid: {sv}")
        if p.get("integerSampleSolution"):
            iv = validate_py(p["integerSampleSolution"], nums)
            if not iv["valid"]:
                errors.append(f"{pid} integerSampleSolution invalid")
        if set(analysis["canonicalKeys"]) != set(p.get("canonicalKeys", [])) if "canonicalKeys" in p else False:
            pass
        if set(analysis["solutions"]) != set(p.get("solutions", [])):
            errors.append(f"{pid} solutions set mismatch")

    # 必用分数 10 题必须全部在巧思
    frac_combos = {tuple(c) for c in check_715_cache["fractionRequiredCombos"]}
    clever_combos = {tuple(p["numbers"]) for p in puzzles if p["tier"] == "clever"}
    missing_frac = sorted(frac_combos - clever_combos)
    if missing_frac:
        errors.append(f"fractionRequired combos missing from clever tier: {missing_frac}")
    # 各档 >= 36
    for tier in ("starter", "advanced", "clever"):
        if tier_counts[tier] < 36:
            errors.append(f"tier {tier} count {tier_counts[tier]} < 36")

    # JS 侧重算 + 验证
    js = call_probe({"cmd": "verify_bank", "puzzles": puzzles})
    js_rows = js["results"]
    js_mismatch = 0
    for p, jr in zip(puzzles, js_rows):
        py_an = analyze_py(p["numbers"])
        if (
            jr["recomputedSolutionCount"] != py_an["solutionCount"]
            or jr["recomputedTier"] != p["tier"]
            or jr["canonicalKeys"] != py_an["canonicalKeys"]
            or not jr["sampleValid"]
            or not jr["allSolutionsValid"]
            or jr["solutionValidCount"] != len(p["solutions"])
        ):
            js_mismatch += 1
            errors.append(f"{p['id']} JS bank verification mismatch")
        if p.get("integerSampleSolution") and jr.get("integerSampleValid") is not True:
            errors.append(f"{p['id']} JS integerSampleValid false")

    summary = {
        "bankTotal": len(puzzles),
        "tierCounts": dict(tier_counts),
        "uniqueIds": len(ids),
        "uniqueCombos": len(combos_used),
        "allSolutionsValidated": solution_checks,
        "allSolutionsValidCount": all_solution_valid,
        "tierRuleCounts": dict(tier_rule_counts),
        "fractionRequiredInClever": len(frac_combos & clever_combos),
        "cleverFractionRequired": tier_rule_counts["cleverFractionRequired"],
        "cleverUniqueSolution": tier_rule_counts["cleverUniqueSolution"],
        "jsBankVerificationMismatch": js_mismatch,
        "bankMetaCounts": {
            "totalCombinations": bank_meta.get("totalCombinations"),
            "solvableCombinations": bank_meta.get("solvableCombinations"),
            "integerOnlyCombinations": bank_meta.get("integerOnlyCombinations"),
            "fractionRequiredCombinations": bank_meta.get("fractionRequiredCombinations"),
            "totalPuzzles": bank_meta.get("totalPuzzles"),
        },
        "errors": errors,
    }
    return summary, puzzles_python, bank_meta


def check_expressions():
    cases = [
        ("6/(1-3/4)", [1, 3, 4, 6], True, None),
        ("6÷(1−3÷4)", [1, 3, 4, 6], True, None),
        ("( 6 / ( 1 - ( 3 / 4 ) ) )", [1, 3, 4, 6], True, None),
        ("8/(3-8/3)", [3, 3, 8, 8], True, None),
        ("(3*8)*(2-1)", [1, 2, 3, 8], True, None),
        ("6/(1-3/4)+0", [1, 3, 4, 6], False, "NUMBER_MISMATCH"),
        ("6/(1-3/4)*1", [1, 3, 4, 6], False, "NUMBER_MISMATCH"),
        ("6/(1-3)", [1, 3, 4, 6], False, "NUMBER_MISMATCH"),
        ("3*8", [2, 3, 6, 8], False, "NUMBER_MISMATCH"),
        ("6/(3-3)", [3, 3, 6, 8], False, "DIV_ZERO"),
        ("8/(3-3)", [3, 3, 8, 8], False, "DIV_ZERO"),
        ("6/(1-3/4)", [1, 3, 4, 7], False, "NUMBER_MISMATCH"),
        ("6*(1-3/4)", [1, 3, 4, 6], False, "NOT_TARGET"),
        ("6/(1+3/4)", [1, 3, 4, 6], False, "NOT_TARGET"),
        ("1.5*16", [1, 3, 4, 6], False, "BAD_CHAR"),
        ("6/(1-3/4.0)", [1, 3, 4, 6], False, "BAD_CHAR"),
        ("06/(1-3/4)", [1, 3, 4, 6], False, "BAD_NUMBER"),
        ("01+2+3+18", [1, 2, 3, 4], False, "BAD_NUMBER"),
        ("-(6)+30", [1, 3, 4, 6], False, "SYNTAX"),
        ("6/(1-3/4", [1, 3, 4, 6], False, "SYNTAX"),
        ("6/(1-3/4))", [1, 3, 4, 6], False, "SYNTAX"),
        ("6/((1-3/4)", [1, 3, 4, 6], False, "SYNTAX"),
        ("6(1-3/4)", [1, 3, 4, 6], False, "SYNTAX"),
        ("6**2", [1, 3, 4, 6], False, "SYNTAX"),
        ("6/(1-3/4);", [1, 3, 4, 6], False, "BAD_CHAR"),
        ("6/(1-3/4)abc", [1, 3, 4, 6], False, "BAD_CHAR"),
        ("", [1, 3, 4, 6], False, "EMPTY"),
        ("   ", [1, 3, 4, 6], False, "EMPTY"),
        ("()", [1, 3, 4, 6], False, "SYNTAX"),
        ("24", [1, 3, 4, 6], False, "NUMBER_MISMATCH"),
        ("6/(1-3/4)+2-2", [1, 3, 4, 6], False, "NUMBER_MISMATCH"),
        ("6/(1-(3/4))", [1, 3, 4, 6], True, None),
    ]
    js = call_probe({"cmd": "validate_exprs", "cases": [{"expr": e, "numbers": n} for e, n, _, _ in cases]})
    rows = []
    py_invalid_accepted = 0
    js_invalid_accepted = 0
    error_mismatch = 0
    validity_mismatch = 0
    for (expr, nums, expect_valid, expect_err), jr in zip(cases, js["results"]):
        pr = validate_py(expr, nums)
        if pr["valid"] != expect_valid:
            py_invalid_accepted += 0 if expect_valid else 1
        if jr["valid"] != expect_valid:
            js_invalid_accepted += 0 if expect_valid else 1
        if pr["valid"] != jr["valid"]:
            validity_mismatch += 1
        if not expect_valid and pr["error"] != jr["error"]:
            error_mismatch += 1
        rows.append(
            {
                "expr": expr,
                "numbers": nums,
                "expectValid": expect_valid,
                "expectError": expect_err,
                "python": {"valid": pr["valid"], "error": pr["error"]},
                "js": {"valid": jr["valid"], "error": jr["error"]},
            }
        )
    return {
        "cases": len(cases),
        "validCases": sum(1 for c in cases if c[2]),
        "invalidCases": sum(1 for c in cases if not c[2]),
        "pythonInvalidAccepted": py_invalid_accepted,
        "jsInvalidAccepted": js_invalid_accepted,
        "validityMismatch": validity_mismatch,
        "errorMismatch": error_mismatch,
        "rows": rows,
    }


def check_random_200(combos, rng):
    picked = rng.sample(combos, 200)
    js = call_probe({"cmd": "analyze_combos", "combos": picked})
    research = []
    valid_solution_checked = 0
    invalid_cases = []
    invalid_kinds = ["extra_one", "div_zero", "truncated", "implicit_mul", "unary_minus", "decimal"]
    for idx, (nums, jr) in enumerate(zip(picked, js["results"])):
        pr = analyze_py(nums)
        ok = (
            pr["solvable"] == jr["solvable"]
            and pr["solutionCount"] == jr["solutionCount"]
            and pr["hasIntegerSolution"] == jr["hasIntegerSolution"]
            and pr["fractionRequired"] == jr["fractionRequired"]
            and pr["canonicalKeys"] == jr["canonicalKeys"]
            and pr["solutions"] == jr["solutions"]
        )
        research.append({"numbers": nums, "agree": ok, "solvable": pr["solvable"], "solutionCount": pr["solutionCount"]})
        if pr["solvable"]:
            sol = rng.choice(pr["solutions"])
            vr_py = validate_py(sol, nums)
            vr_js = call_probe({"cmd": "validate_exprs", "cases": [{"expr": sol, "numbers": nums}]})["results"][0]
            valid_solution_checked += 1
            if not vr_py["valid"] or not vr_js["valid"]:
                research[-1]["solution_valid"] = False
        # 构造非法扰动（即使原题无解也测试拒绝）
        sample_sol = pr["solutions"][0] if pr["solutions"] else "+".join(str(x) for x in nums)
        kind = invalid_kinds[idx % len(invalid_kinds)]
        if kind == "extra_one":
            bad = f"({sample_sol}) + 1"
        elif kind == "div_zero":
            bad = f"({sample_sol}) / 0"
        elif kind == "truncated":
            bad = sample_sol[:-1] if len(sample_sol) > 1 else sample_sol + "("
        elif kind == "implicit_mul":
            bad = "2(" + sample_sol + ")"
        elif kind == "unary_minus":
            bad = f"-({sample_sol})"
        else:
            bad = f"({sample_sol}) + 0.5"
        invalid_cases.append({"expr": bad, "numbers": nums, "kind": kind})
    js_bad = call_probe({"cmd": "validate_exprs", "cases": invalid_cases})["results"]
    py_invalid_accepted = 0
    js_invalid_accepted = 0
    invalid_rows = []
    for case, jr in zip(invalid_cases, js_bad):
        pr = validate_py(case["expr"], case["numbers"])
        if pr["valid"]:
            py_invalid_accepted += 1
        if jr["valid"]:
            js_invalid_accepted += 1
        invalid_rows.append({"expr": case["expr"], "numbers": case["numbers"], "kind": case["kind"], "pythonValid": pr["valid"], "pythonError": pr["error"], "jsValid": jr["valid"], "jsError": jr["error"]})
    return {
        "sampledPuzzles": len(picked),
        "agreeCount": sum(1 for r in research if r["agree"]),
        "solutionValidated": valid_solution_checked,
        "invalidCases": len(invalid_cases),
        "pythonInvalidAccepted": py_invalid_accepted,
        "jsInvalidAccepted": js_invalid_accepted,
        "invalidRows": invalid_rows,
    }


def validate_hint_against_state(state, hint, original_numbers, counts):
    counts["hintSteps"] += 1
    if hint is None:
        counts["hintMissing"] += 1
        return
    t = hint.get("type")
    if state.status == "won":
        if t != "won":
            counts["hintBadType"] += 1
        return
    if t == "undo":
        counts["hintUndo"] += 1
        vals = tuple(sorted(c["value"] for c in state.cards))
        if state.status != "stuck" and _can_reach_cached(vals, Fraction(24)):
            counts["hintUnsolvableViolation"] += 1
        return
    if t != "move":
        counts["hintBadType"] += 1
        return
    counts["hintMove"] += 1
    if hint.get("revealedSolution"):
        counts["hintRevealedSolution"] += 1
    ids = [c["id"] for c in state.cards]
    lid, rid = hint.get("leftId"), hint.get("rightId")
    if lid not in ids or rid not in ids or lid == rid:
        counts["hintBadIds"] += 1
        return
    li, ri = ids.index(lid), ids.index(rid)
    expected = apply_op_py(state.cards[li]["value"], state.cards[ri]["value"], hint.get("op"))
    if expected is None or rat_text(expected) != hint.get("resultText"):
        counts["hintBadValue"] += 1
    rest = [state.cards[k]["value"] for k in range(len(state.cards)) if k not in (li, ri)]
    next_vals = tuple(sorted(rest + [expected] if expected is not None else rest))
    if not _can_reach_cached(next_vals, Fraction(24)):
        counts["hintUnsolvableViolation"] += 1
    full = hint.get("fullExpression")
    if not validate_py(full, original_numbers)["valid"]:
        counts["hintBadExpression"] += 1
    if hint.get("stepsRemaining") != len(state.cards) - 1:
        counts["hintBadSteps"] += 1
    if hint.get("isFraction") != (expected is not None and expected.denominator != 1):
        counts["hintBadFractionFlag"] += 1


def build_sequences(rng, puzzles, n=500):
    seqs = []
    for idx in range(n):
        p = rng.choice(puzzles)
        nums = list(p["numbers"])
        display = list(nums)
        rng.shuffle(display)
        elapsed = 18 + (idx % 45)
        if idx < 120:
            # 提示驱动完整获胜路径 + 获胜后的撤销/重做/清空/提示/再次合并
            actions = []
            if idx % 2 == 0:
                actions.append({"type": "roundtrip"})
            for _ in range(3):
                actions.append({"type": "auto_hint_merge"})
            actions.append({"type": "hint"})
            actions.append({"type": "undo"})
            actions.append({"type": "redo"})
            actions.append({"type": "roundtrip"})
            actions.append({"type": "reset"})
            actions.append({"type": "merge", "leftId": "c0", "rightId": "c1", "op": "+"})
            actions.append({"type": "undo"})
            actions.append({"type": "redo"})
            if idx % 3 == 0:
                actions.append({"type": "auto_hint_merge"})
            seqs.append(
                {
                    "puzzleId": p["id"],
                    "numbers": nums,
                    "displayNumbers": display,
                    "tier": p["tier"],
                    "elapsedSec": elapsed,
                    "mode": "hint_win_chain",
                    "actions": actions,
                }
            )
            continue
        scratch = RefState(nums, display, p["tier"], p["id"])
        actions = []
        length = rng.randint(6, 12)
        for _ in range(length):
            r = rng.random()
            if r < 0.50 and scratch.status == "playing" and len(scratch.cards) >= 2:
                ids = [c["id"] for c in scratch.cards]
                q = rng.random()
                if q < 0.68:
                    li, ri = rng.sample(range(len(ids)), 2)
                    act = {"type": "merge", "leftId": ids[li], "rightId": ids[ri], "op": rng.choice(OPS)}
                elif q < 0.78:
                    zids = [c["id"] for c in scratch.cards if c["value"] == 0]
                    if zids:
                        right = zids[0]
                        left = rng.choice([x for x in ids if x != right])
                        act = {"type": "merge", "leftId": left, "rightId": right, "op": "/"}
                    else:
                        li, ri = rng.sample(range(len(ids)), 2)
                        act = {"type": "merge", "leftId": ids[li], "rightId": ids[ri], "op": "/"}
                elif q < 0.85:
                    aid = rng.choice(ids)
                    act = {"type": "merge", "leftId": aid, "rightId": aid, "op": "+"}
                elif q < 0.92:
                    act = {"type": "merge", "leftId": rng.choice(ids), "rightId": "zz_missing", "op": "*"}
                else:
                    li, ri = rng.sample(range(len(ids)), 2)
                    act = {"type": "merge", "leftId": ids[li], "rightId": ids[ri], "op": rng.choice(["%", "^", "", "x2"])}
                actions.append(act)
                scratch.merge(act["leftId"], act["rightId"], act["op"])
            elif r < 0.58:
                actions.append({"type": "hint"})
                if scratch.status != "won":
                    scratch.hints_used += 1
            elif r < 0.72:
                actions.append({"type": "undo"})
                scratch.undo()
            elif r < 0.82:
                actions.append({"type": "redo"})
                scratch.redo()
            elif r < 0.90:
                actions.append({"type": "reset"})
                scratch.reset()
            elif r < 0.96:
                actions.append({"type": "roundtrip"})
            else:
                ids = [c["id"] for c in scratch.cards]
                act = {"type": "merge", "leftId": ids[0], "rightId": ids[1] if len(ids) > 1 else ids[0], "op": "+"}
                actions.append(act)
                scratch.merge(act["leftId"], act["rightId"], act["op"])
        seqs.append(
            {
                "puzzleId": p["id"],
                "numbers": nums,
                "displayNumbers": display,
                "tier": p["tier"],
                "elapsedSec": elapsed,
                "mode": "random_actions",
                "actions": actions,
            }
        )
    return seqs


def check_sequences(seqs):
    js = call_probe({"cmd": "run_sequences", "sequences": seqs}, timeout=300)
    js_results = js["results"]
    counts = Counter()
    mismatches = []
    reward_checks = 0
    reward_mismatch = 0
    legal_move_checks = 0
    for seq, js_seq in zip(seqs, js_results):
        state = RefState(seq["numbers"], seq["displayNumbers"], seq["tier"], seq["puzzleId"])
        if len(seq["actions"]) != len(js_seq["steps"]):
            counts["stepCountMismatch"] += 1
            continue
        counts["sequences"] += 1
        for idx, (act, js_step) in enumerate(zip(seq["actions"], js_seq["steps"])):
            counts["steps"] += 1
            hint = js_step.get("hint")
            expected_ok, expected_err = None, None
            if act["type"] == "merge":
                counts["mergeSteps"] += 1
                expected_ok, expected_err = state.merge(act["leftId"], act["rightId"], act["op"])
                if not expected_ok:
                    counts["mergeRejected"] += 1
                    counts[f"mergeErr_{expected_err}"] += 1
            elif act["type"] == "undo":
                counts["undoSteps"] += 1
                expected_ok, expected_err = state.undo()
                if expected_ok:
                    counts["undoOk"] += 1
            elif act["type"] == "redo":
                counts["redoSteps"] += 1
                expected_ok, expected_err = state.redo()
                if expected_ok:
                    counts["redoOk"] += 1
            elif act["type"] == "reset":
                counts["resetSteps"] += 1
                expected_ok, expected_err = state.reset()
            elif act["type"] == "hint":
                validate_hint_against_state(state, hint, seq["numbers"], counts)
                if state.status == "won":
                    expected_ok, expected_err = False, "ROUND_WON"
                else:
                    expected_ok, expected_err = True, None
                    state.hints_used += 1
            elif act["type"] == "auto_hint_merge":
                validate_hint_against_state(state, hint, seq["numbers"], counts)
                if state.status == "won":
                    expected_ok, expected_err = False, "ROUND_WON"
                else:
                    state.hints_used += 1
                    if hint is not None and hint.get("type") == "move":
                        ok, err = state.merge(hint["leftId"], hint["rightId"], hint["op"])
                        if not ok:
                            counts["hintMoveMergeFailed"] += 1
                        expected_ok, expected_err = ok, err
                        if ok:
                            counts["autoHintMergeOk"] += 1
                    else:
                        expected_ok, expected_err = False, "HINT_UNDO"
            elif act["type"] == "roundtrip":
                counts["roundtripSteps"] += 1
                if js_step.get("roundtripOk"):
                    counts["roundtripOk"] += 1
                else:
                    counts["roundtripFail"] += 1
                expected_ok, expected_err = True, None
            else:
                expected_ok, expected_err = False, "BAD_ACTION"

            got_ok = bool(js_step.get("ok"))
            got_err = js_step.get("error") or None
            if got_ok != expected_ok or got_err != (expected_err or None):
                counts["resultMismatch"] += 1
                if len(mismatches) < 12:
                    mismatches.append(
                        {
                            "seq": seq["puzzleId"],
                            "step": idx,
                            "type": act["type"],
                            "action": act,
                            "expected": {"ok": expected_ok, "error": expected_err},
                            "js": {"ok": got_ok, "error": got_err},
                        }
                    )
            if got_ok and not expected_ok:
                counts["unexpectedAccept"] += 1
            elif expected_ok and not got_ok:
                counts["unexpectedReject"] += 1

            # 状态逐步比对
            py_state = state.condensed()
            js_state = js_step.get("state")
            if py_state != js_state:
                counts["stateMismatch"] += 1
                if len(mismatches) < 12:
                    mismatches.append({"seq": seq["puzzleId"], "step": idx, "type": act["type"], "py": py_state, "js": js_state})
            else:
                counts["stateMatch"] += 1
            if act["type"] == "undo" and expected_ok and py_state != js_state:
                counts["undoRestoreErrors"] += 1
            if act["type"] == "undo" and expected_ok:
                counts["undoRestoreChecked"] += 1

            # 合法动作数量核对（无死锁证据）
            py_legal = state.legal_move_count()
            legal_move_checks += 1
            if js_step.get("legalMoveCount") != py_legal:
                counts["legalMoveMismatch"] += 1
            if state.status == "playing" and py_legal == 0:
                counts["deadlockStates"] += 1

            # 完成态与奖励
            if state.status == "won":
                counts["wonStates"] += 1
                if js_step.get("completedValid") is not True:
                    counts["completedInvalid"] += 1
                final = state.cards[0]
                if not validate_py(final["expr"], seq["numbers"])["valid"]:
                    counts["finalExpressionInvalid"] += 1
                expected_reward = py_reward(seq["elapsedSec"], state.hints_used, state.attempts, state.tier)
                js_reward = js_step.get("reward") or {}
                reward_checks += 1
                ok_reward = all(js_reward.get(k) == expected_reward[k] for k in ("coins", "fish", "loveDelta", "score", "unlockedStickerId"))
                if not ok_reward:
                    reward_mismatch += 1
                    counts["rewardMismatch"] += 1
                if not (5 <= int(js_reward.get("coins", -1)) <= 80):
                    counts["rewardCoinsOutOfCap"] += 1
                if not (0 <= int(js_reward.get("fish", -1)) <= 5):
                    counts["rewardFishOutOfCap"] += 1
                if not (1 <= int(js_reward.get("loveDelta", -1)) <= 25):
                    counts["rewardLoveOutOfCap"] += 1

    return {
        "counts": dict(counts),
        "rewardChecks": reward_checks,
        "rewardMismatch": reward_mismatch,
        "legalMoveChecks": legal_move_checks,
        "mismatchSamples": mismatches,
        "winningSequences": sum(1 for s in seqs if s["mode"] == "hint_win_chain"),
        "randomSequences": sum(1 for s in seqs if s["mode"] == "random_actions"),
    }


def check_perf():
    data = call_probe({"cmd": "perf", "iters": 10000, "seed": 20261227}, timeout=300)
    return data


def main():
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    t_start = time.time()
    failures = []
    rng = random.Random(20261227)
    combos = all_combos()
    assert len(combos) == 715

    dispatch_sha = hashlib.sha256(DISPATCH_PATH.read_bytes()).hexdigest() if DISPATCH_PATH.exists() else None
    print("== [1/6] 全量 715 组合：独立 Python 精确有理数枚举 vs JS 求解器 ==")
    global check_715_cache
    check_715_cache = check_715(combos)
    oracle = check_715_cache["oracle"]
    c715 = {k: v for k, v in check_715_cache.items() if k != "oracle"}
    print(f"   combos={c715['combos']} solvable={c715['solvable']} intOnly={c715['integerOnlySolvable']} fracOnly={c715['fractionRequired']} mismatches={c715['js_python_mismatch']} digest_match={c715['digest_match']} python={c715['python_elapsed_sec']}s")
    if c715["js_python_mismatch"] != 0 or not c715["digest_match"]:
        failures.append(f"715 组合 JS/Python 不一致: mismatches={c715['js_python_mismatch']}")
    if c715["solvable"] != 566 or c715["integerOnlySolvable"] != 556 or c715["fractionRequired"] != 10:
        failures.append(f"715 统计与契约口径不符: {c715['solvable']}/{c715['integerOnlySolvable']}/{c715['fractionRequired']}")

    # Python oracle 落盘（供 G0–G4 同源比选基准读取）
    oracle_rows = []
    for nums in combos:
        an = oracle[tuple(nums)]
        oracle_rows.append(
            {
                "n": nums,
                "s": an["solvable"],
                "c": an["solutionCount"],
                "i": an["hasIntegerSolution"],
                "f": an["fractionRequired"],
                "k": an["canonicalKeys"],
            }
        )
    ORACLE_PATH.write_text(
        json.dumps({"anchorDate": ANCHOR_DATE, "count": len(oracle_rows), "rows": oracle_rows}, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )

    print("== [2/6] 题库 108 题全量核验 ==")
    bank_summary, puzzles_py, bank_meta = check_bank(combos)
    print(f"   bank={bank_summary['bankTotal']} tiers={bank_summary['tierCounts']} solutionsValid={bank_summary['allSolutionsValidCount']}/{bank_summary['allSolutionsValidated']} cleverFrac={bank_summary['cleverFractionRequired']} errors={len(bank_summary['errors'])}")
    if bank_summary["errors"]:
        failures.extend(bank_summary["errors"][:10])

    print("== [3/6] 非法表达式拒绝 ==")
    expr_summary = check_expressions()
    print(f"   cases={expr_summary['cases']} invalid={expr_summary['invalidCases']} jsAccepted={expr_summary['jsInvalidAccepted']} pyAccepted={expr_summary['pythonInvalidAccepted']} validityMismatch={expr_summary['validityMismatch']} errorMismatch={expr_summary['errorMismatch']}")
    if expr_summary["jsInvalidAccepted"] or expr_summary["pythonInvalidAccepted"] or expr_summary["validityMismatch"]:
        failures.append("非法表达式被错误接受或 JS/Python 判定不一致")

    print("== [4/6] 200 组固定种子随机题一致 ==")
    random_summary = check_random_200(combos, rng)
    print(f"   sampled={random_summary['sampledPuzzles']} agree={random_summary['agreeCount']} solutionsValidated={random_summary['solutionValidated']} invalid={random_summary['invalidCases']} jsBadAccepted={random_summary['jsInvalidAccepted']} pyBadAccepted={random_summary['pythonInvalidAccepted']}")
    if random_summary["agreeCount"] != 200 or random_summary["jsInvalidAccepted"] or random_summary["pythonInvalidAccepted"]:
        failures.append("200 组随机题 JS/Python 不一致或非法扰动被接受")

    print("== [5/6] 500 组固定操作序列逐步对拍 ==")
    puzzles = call_probe({"cmd": "export_bank"})["puzzles"]
    seqs = build_sequences(rng, puzzles, 500)
    seq_summary = check_sequences(seqs)
    sc = seq_summary["counts"]
    print(
        "   seqs=%s steps=%s stateMatch=%s stateMismatch=%s resultMismatch=%s undoOk=%s undoRestoreErrors=%s hintSteps=%s hintMove=%s hintUnsolvable=%s won=%s rewardChecks=%s deadlocks=%s"
        % (
            sc.get("sequences", 0),
            sc.get("steps", 0),
            sc.get("stateMatch", 0),
            sc.get("stateMismatch", 0),
            sc.get("resultMismatch", 0),
            sc.get("undoOk", 0),
            sc.get("undoRestoreErrors", 0),
            sc.get("hintSteps", 0),
            sc.get("hintMove", 0),
            sc.get("hintUnsolvableViolation", 0),
            sc.get("wonStates", 0),
            seq_summary["rewardChecks"],
            sc.get("deadlockStates", 0),
        )
    )
    hard_seq_errors = [
        "stateMismatch",
        "resultMismatch",
        "undoRestoreErrors",
        "hintUnsolvableViolation",
        "hintBadExpression",
        "hintBadIds",
        "hintBadValue",
        "hintBadSteps",
        "hintBadType",
        "hintMissing",
        "hintMoveMergeFailed",
        "completedInvalid",
        "finalExpressionInvalid",
        "rewardMismatch",
        "rewardCoinsOutOfCap",
        "rewardFishOutOfCap",
        "rewardLoveOutOfCap",
        "deadlockStates",
        "legalMoveMismatch",
        "roundtripFail",
        "unexpectedAccept",
        "unexpectedReject",
        "stepCountMismatch",
    ]
    for key in hard_seq_errors:
        if sc.get(key, 0) != 0:
            failures.append(f"序列对拍失败: {key}={sc.get(key)}")

    print("== [6/6] 10,000 次求解/提示延迟压测 ==")
    perf = check_perf()
    print(f"   solve P50={perf['solveMs']['p50']}ms P95={perf['solveMs']['p95']}ms P99={perf['solveMs']['p99']}ms | hint P50={perf['hintMs']['p50']}ms P95={perf['hintMs']['p95']}ms P99={perf['hintMs']['p99']}ms | total={perf['totalMs']}ms")
    if perf["solveMs"]["p95"] > 100 or perf["hintMs"]["p95"] > 100:
        failures.append("P95 超过 100ms 性能红线")

    verdict = "PASS" if not failures else "FAIL"
    report = {
        "report": "paw_twentyfour solver / core verification report",
        "dispatch_id": "PAW-MG-222",
        "game_id": "paw_twentyfour",
        "anchor_date": ANCHOR_DATE,
        "generated_at": datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).isoformat(timespec="seconds"),
        "prereg_sha256": dispatch_sha,
        "verdict": verdict,
        "failures": failures,
        "summary": {
            "combos715": {"solvable": c715["solvable"], "integerOnlySolvable": c715["integerOnlySolvable"], "fractionRequired": c715["fractionRequired"], "jsPythonMismatch": c715["js_python_mismatch"], "digestMatch": c715["digest_match"]},
            "bank": {
                "total": bank_summary["bankTotal"],
                "tierCounts": bank_summary["tierCounts"],
                "uniqueCombos": bank_summary["uniqueCombos"],
                "solutionsValidated": bank_summary["allSolutionsValidated"],
                "solutionsValid": bank_summary["allSolutionsValidCount"],
                "cleverFractionRequired": bank_summary["cleverFractionRequired"],
                "cleverUniqueSolution": bank_summary["cleverUniqueSolution"],
            },
            "invalidExpressionRejection": {
                "cases": expr_summary["cases"],
                "invalidCases": expr_summary["invalidCases"],
                "jsInvalidAccepted": expr_summary["jsInvalidAccepted"],
                "pythonInvalidAccepted": expr_summary["pythonInvalidAccepted"],
            },
            "random200": {
                "agree": random_summary["agreeCount"],
                "total": random_summary["sampledPuzzles"],
                "invalidTested": random_summary["invalidCases"],
                "invalidAccepted": random_summary["jsInvalidAccepted"] + random_summary["pythonInvalidAccepted"],
            },
            "sequences500": {
                "sequences": sc.get("sequences", 0),
                "steps": sc.get("steps", 0),
                "stateMatch": sc.get("stateMatch", 0),
                "stateMismatch": sc.get("stateMismatch", 0),
                "undoOk": sc.get("undoOk", 0),
                "undoRestoreErrors": sc.get("undoRestoreErrors", 0),
                "redoOk": sc.get("redoOk", 0),
                "hintSteps": sc.get("hintSteps", 0),
                "hintMove": sc.get("hintMove", 0),
                "hintUnsolvableViolation": sc.get("hintUnsolvableViolation", 0),
                "wonStates": sc.get("wonStates", 0),
                "deadlockStates": sc.get("deadlockStates", 0),
                "roundtripOk": sc.get("roundtripOk", 0),
                "rewardChecks": seq_summary["rewardChecks"],
                "rewardMismatch": seq_summary["rewardMismatch"],
            },
            "performance": {
                "iters": perf["iters"],
                "solveP50Ms": perf["solveMs"]["p50"],
                "solveP95Ms": perf["solveMs"]["p95"],
                "solveP99Ms": perf["solveMs"]["p99"],
                "hintP50Ms": perf["hintMs"]["p50"],
                "hintP95Ms": perf["hintMs"]["p95"],
                "hintP99Ms": perf["hintMs"]["p99"],
                "targetP95Ms": 100,
            },
        },
        "checks": {
            "combos715": c715,
            "bank": bank_summary,
            "invalidExpressions": expr_summary,
            "random200": random_summary,
            "sequences500": seq_summary,
            "performance": perf,
        },
        "bank_meta_echo": {
            "totalCombinations": bank_meta.get("totalCombinations"),
            "solvableCombinations": bank_meta.get("solvableCombinations"),
            "integerOnlyCombinations": bank_meta.get("integerOnlyCombinations"),
            "fractionRequiredCombinations": bank_meta.get("fractionRequiredCombinations"),
            "totalPuzzles": bank_meta.get("totalPuzzles"),
            "tierCounts": bank_meta.get("tierCounts"),
        },
        "artifacts": {
            "python_oracle_715": "mailbox/reports/minigames/r3/PAW-MG-222/python_oracle_715.json",
            "verify_solver": "paw_companion/minigames/paw_twentyfour/verify_solver.py",
            "game_core": "paw_companion/minigames/paw_twentyfour/game_core.mjs",
            "core_probe": "paw_companion/minigames/paw_twentyfour/core_probe.mjs",
        },
        "elapsed_sec": round(time.time() - t_start, 2),
    }
    SOLVER_REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"\nVERDICT: {verdict}  (report: {SOLVER_REPORT_PATH.relative_to(REPO_ROOT)})  elapsed={report['elapsed_sec']}s")
    if failures:
        for f in failures:
            print("  FAIL:", f)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
