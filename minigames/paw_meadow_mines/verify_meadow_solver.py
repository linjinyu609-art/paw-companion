#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
paw_meadow_mines/verify_meadow_solver.py
《萌爪草甸·扫雷寻花》10,000 盘独立纯逻辑无猜求解器校验 + Node <-> Python 256 盘全操作同构校验 + 10,000 局蒙特卡洛策略收益对照。
"""
from __future__ import annotations

import datetime
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import time

GAME_ID = "paw_meadow_mines"
GRID_SIZE = 8
TOTAL_CELLS = 64
U32 = 0xFFFFFFFF
ALL = (1 << 64) - 1
BITS = tuple(1 << i for i in range(64))

DIFFICULTY_CONFIG = {
    "easy": {"id": "easy", "label": "轻松草甸", "hedgehogs": 8},
    "dense": {"id": "dense", "label": "茂密花原", "hedgehogs": 12},
    "daily": {"id": "daily", "label": "今日挑战", "hedgehogs": 12},
}

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[3]


def neighbors_of(i):
    r, c = i >> 3, i & 7
    return tuple(
        rr * 8 + cc
        for rr in range(max(0, r - 1), min(7, r + 1) + 1)
        for cc in range(max(0, c - 1), min(7, c + 1) + 1)
        if rr * 8 + cc != i
    )


NEIGHBORS = tuple(neighbors_of(i) for i in range(64))
NEIGHBOR_MASKS = tuple(sum(BITS[j] for j in ns) for ns in NEIGHBORS)


def check_idx(i):
    if type(i) is not int or not 0 <= i < 64:
        raise ValueError("idx must be an integer in [0, 63]")


def check_count(n):
    if type(n) is not int or n not in (8, 12):
        raise ValueError("hedgehogCount must be 8 or 12")


def pc(mask):
    return bin(mask).count("1")


def indices(mask):
    while mask:
        bit = mask & -mask
        yield bit.bit_length() - 1
        mask ^= bit


def bool_mask(values):
    return sum(BITS[i] for i, value in enumerate(values) if value)


def imul(a, b):
    return (a * b) & U32


def mulberry32(seed):
    state = int(seed) & U32

    def next_value():
        nonlocal state
        state = (state + 0x6D2B79F5) & U32
        t = state
        t = imul(t ^ (t >> 15), t | 1)
        t = (t ^ ((t + imul(t ^ (t >> 7), t | 61)) & U32)) & U32
        return ((t ^ (t >> 14)) & U32) / 4294967296

    return next_value


def mix_seed(seed, count, first):
    x = (int(seed) & U32) ^ imul(count, 0x9E3779B9)
    x ^= imul(first + 1, 0x85EBCA6B)
    x ^= x >> 16
    x = imul(x, 0x7FEB352D)
    x ^= x >> 15
    x = imul(x, 0x846CA68B)
    x ^= x >> 16
    return x & U32


def formatLocalDateKey(date_obj):
    if not isinstance(date_obj, (datetime.date, datetime.datetime)):
        raise TypeError("A date or datetime is required")
    return "{:04d}-{:02d}-{:02d}".format(date_obj.year, date_obj.month, date_obj.day)


def dailySeedFromDateKey(date_key):
    if (
        not isinstance(date_key, str)
        or len(date_key) != 10
        or date_key[4] != "-"
        or date_key[7] != "-"
        or any(not ("0" <= ch <= "9") for i, ch in enumerate(date_key) if i not in (4, 7))
    ):
        raise ValueError("Expected YYYY-MM-DD")

    y = int(date_key[:4])
    m = int(date_key[5:7])
    d = int(date_key[8:])
    leap = y % 4 == 0 and (y % 100 != 0 or y % 400 == 0)
    days = (31, 29 if leap else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)
    if not 1 <= m <= 12 or not 1 <= d <= days[m - 1]:
        raise ValueError("Invalid calendar date")

    h = 0x811C9DC5
    for b in date_key.encode("ascii"):
        h = imul(h ^ b, 0x01000193)
    return h


def numbers_for(hedgehogs):
    return [
        -1 if hedgehogs[i] else sum(hedgehogs[j] for j in NEIGHBORS[i])
        for i in range(64)
    ]


def infer_bits(opened, known, numbers, count):
    unknown = ALL & ~(opened | known)
    remaining = count - pc(known)
    size = pc(unknown)

    if remaining < 0 or remaining > size:
        raise AssertionError("Inconsistent public observations")
    if not unknown:
        return 0, 0, "L3"
    if remaining == 0:
        return unknown, 0, "L3"
    if remaining == size:
        return 0, unknown, "L3"

    safe = 0
    mines = 0
    constraints = []
    seen = {}

    for i in indices(opened):
        k = numbers[i]
        if k < 0:
            raise AssertionError("A revealed hedgehog is not a clue")
        u = NEIGHBOR_MASKS[i] & unknown
        r = k - pc(NEIGHBOR_MASKS[i] & known)
        n = pc(u)
        if r < 0 or r > n:
            raise AssertionError("Inconsistent clue")
        if not u:
            continue
        if r == 0:
            safe |= u
        elif r == n:
            mines |= u

        if u in seen:
            if seen[u] != r:
                raise AssertionError("Conflicting constraints")
        else:
            seen[u] = r
            constraints.append((u, r))

    if safe or mines:
        return safe, mines, "L1"

    for a, (u1, r1) in enumerate(constraints):
        for u2, r2 in constraints[a + 1:]:
            only1 = u1 & ~u2
            only2 = u2 & ~u1
            if not (only1 or only2):
                continue
            delta = r2 - r1
            if delta == pc(only2):
                safe |= only1
                mines |= only2
            if -delta == pc(only1):
                safe |= only2
                mines |= only1

    if safe & mines:
        raise AssertionError("Conflicting deductions")
    return safe, mines, "L2"


def open_for_solver(opened, cells, hedgehogs, numbers):
    queue = list(indices(cells & ~opened))
    head = 0
    while head < len(queue):
        i = queue[head]
        head += 1
        if opened & BITS[i]:
            continue
        if hedgehogs[i]:
            return None
        opened |= BITS[i]
        if numbers[i] == 0:
            for j in NEIGHBORS[i]:
                if not opened & BITS[j]:
                    queue.append(j)
    return opened


def canSolveWithoutGuess(hedgehogs, numbers, hedgehog_count, first_click_idx):
    check_idx(first_click_idx)
    check_count(hedgehog_count)
    opened = open_for_solver(0, BITS[first_click_idx], hedgehogs, numbers)
    if opened is None:
        return False
    known = 0
    for _ in range(128):
        if pc(opened) == 64 - hedgehog_count:
            return True
        safe, mines, _ = infer_bits(opened, known, numbers, hedgehog_count)
        if not (safe or mines):
            return False
        known |= mines
        opened = open_for_solver(opened, safe, hedgehogs, numbers)
        if opened is None:
            return False
    return False


def fallback_layout(count, first):
    hedgehogs = [False] * 64
    top = (first >> 3) >= 3
    outer, inner = (0, 1) if top else (7, 6)
    for c in range(8):
        hedgehogs[outer * 8 + c] = True
    if count == 12:
        for c in range(4):
            hedgehogs[inner * 8 + c] = True
    numbers = numbers_for(hedgehogs)
    if not canSolveWithoutGuess(hedgehogs, numbers, count, first):
        raise AssertionError("Fallback invariant failed")
    return {"hedgehogs": hedgehogs, "numbers": numbers}


def generateNoGuessLayout(seed, hedgehog_count, first_click_idx):
    check_count(hedgehog_count)
    check_idx(first_click_idx)

    excluded = NEIGHBOR_MASKS[first_click_idx] | BITS[first_click_idx]
    candidates = list(indices(ALL & ~excluded))
    rng = mulberry32(mix_seed(seed, hedgehog_count, first_click_idx))

    for _ in range(512):
        shuffled = candidates[:]
        for i in range(len(shuffled) - 1, 0, -1):
            j = int(rng() * (i + 1))
            shuffled[i], shuffled[j] = shuffled[j], shuffled[i]

        hedgehogs = [False] * 64
        for i in shuffled[:hedgehog_count]:
            hedgehogs[i] = True
        numbers = numbers_for(hedgehogs)
        if canSolveWithoutGuess(hedgehogs, numbers, hedgehog_count, first_click_idx):
            return {"hedgehogs": hedgehogs, "numbers": numbers}

    return fallback_layout(hedgehog_count, first_click_idx)


def createGame(seed, mode="easy"):
    if mode not in DIFFICULTY_CONFIG:
        raise ValueError("Unknown mode")
    return {
        "gameId": GAME_ID,
        "seed": int(seed) & U32,
        "mode": mode,
        "hedgehogCount": DIFFICULTY_CONFIG[mode]["hedgehogs"],
        "generated": False,
        "firstClickIdx": None,
        "hedgehogs": [False] * 64,
        "numbers": [0] * 64,
        "revealed": [False] * 64,
        "flagged": [False] * 64,
        "revealedSafeCount": 0,
        "shieldRemaining": 1,
        "shieldSaves": 0,
        "finished": False,
        "won": False,
        "endReason": None,
        "wokeCell": None,
    }


def finish_if_won(game):
    if game["revealedSafeCount"] != 64 - game["hedgehogCount"]:
        return
    for i in range(64):
        if game["hedgehogs"][i]:
            game["flagged"][i] = True
    game["finished"] = True
    game["won"] = True
    game["endReason"] = "all_flowers_bloomed"


def bloom(game, start):
    queue = [start]
    changed = []
    head = 0
    while head < len(queue):
        i = queue[head]
        head += 1
        if game["revealed"][i] or game["hedgehogs"][i]:
            continue

        game["flagged"][i] = False
        game["revealed"][i] = True
        game["revealedSafeCount"] += 1
        changed.append(i)

        if game["numbers"][i] == 0:
            for j in NEIGHBORS[i]:
                if not game["revealed"][j] and not game["hedgehogs"][j]:
                    queue.append(j)

    finish_if_won(game)
    return changed


def revealCell(game, idx):
    check_idx(idx)
    if game["finished"]:
        return {"changed": False, "reason": "finished"}
    if game["flagged"][idx]:
        return {"changed": False, "reason": "flagged"}
    if game["revealed"][idx]:
        return {"changed": False, "reason": "revealed"}

    if not game["generated"]:
        layout = generateNoGuessLayout(game["seed"], game["hedgehogCount"], idx)
        game["hedgehogs"] = layout["hedgehogs"]
        game["numbers"] = layout["numbers"]
        game["generated"] = True
        game["firstClickIdx"] = idx

    if game["hedgehogs"][idx]:
        if game["shieldRemaining"] > 0:
            game["shieldRemaining"] -= 1
            game["shieldSaves"] += 1
            game["flagged"][idx] = True
            return {
                "changed": True,
                "hitHedgehog": True,
                "shieldSaved": True,
                "shieldedCell": idx,
                "finished": False,
            }

        game["revealed"][idx] = True
        game["finished"] = True
        game["won"] = False
        game["endReason"] = "hedgehog_woke"
        game["wokeCell"] = idx
        return {
            "changed": True,
            "hitHedgehog": True,
            "shieldSaved": False,
            "wokeCell": idx,
            "finished": True,
            "won": False,
        }

    revealed = bloom(game, idx)
    return {
        "changed": bool(revealed),
        "revealed": revealed,
        "finished": game["finished"],
        "won": game["won"],
    }


def toggleFlag(game, idx):
    check_idx(idx)
    if game["finished"]:
        return {"changed": False, "reason": "finished"}
    if game["revealed"][idx]:
        return {"changed": False, "reason": "revealed"}
    game["flagged"][idx] = not game["flagged"][idx]
    return {"changed": True, "flagged": game["flagged"][idx], "idx": idx}


def chordCell(game, idx):
    check_idx(idx)
    if game["finished"]:
        return {"changed": False, "reason": "finished"}
    if not game["generated"] or not game["revealed"][idx] or game["numbers"][idx] <= 0:
        return {"changed": False, "reason": "not_number"}

    ns = NEIGHBORS[idx]
    flag_count = sum(game["flagged"][j] for j in ns)
    hidden = [j for j in ns if not game["revealed"][j] and not game["flagged"][j]]
    if flag_count != game["numbers"][idx] or not hidden:
        return {"changed": False, "reason": "flag_count_mismatch"}

    results = []
    changed = False
    for j in hidden:
        if game["finished"]:
            break
        result = revealCell(game, j)
        results.append(result)
        changed = changed or result["changed"]

    return {
        "changed": changed,
        "results": results,
        "finished": game["finished"],
        "won": game["won"],
    }


def getLogicalHint(game):
    if game["finished"]:
        return None
    if not game["generated"]:
        return {
            "action": "REVEAL",
            "idx": 27,
            "reason": "首击草甸中心任意一格，九宫格 100% 安全绽放野花~",
        }

    opened = bool_mask(game["revealed"])
    known = 0
    safe = 0
    rule = "L1"

    for _ in range(65):
        ds, dm, rule = infer_bits(opened, known, game["numbers"], game["hedgehogCount"])
        safe |= ds
        fresh = dm & ~known
        known |= dm
        if not fresh:
            break

    for i in indices(safe):
        if game["flagged"][i]:
            return {
                "action": "UNFLAG",
                "idx": i,
                "reason": "公开数字已证明这里安全，先收起小木牌吧。",
            }

    for i in range(64):
        if game["flagged"][i] and not known & BITS[i]:
            return {
                "action": "UNFLAG",
                "idx": i,
                "reason": "这块木牌尚无公开数字依据，先收起，避免影响判断。",
            }

    for i in indices(known):
        if not game["flagged"][i]:
            return {
                "action": "FLAG",
                "idx": i,
                "reason": rule + "：这些公开约束已确定这里有沉睡小刺猬，先插上小木牌吧~",
            }
    for i in indices(safe):
        if not game["revealed"][i]:
            return {
                "action": "REVEAL",
                "idx": i,
                "reason": rule + "：根据公开数字与木牌约束，这里一定是安全野花~",
            }
    return None


def coinsForMeadowRun(game):
    if game["won"]:
        dense = game["hedgehogCount"] == 12
        return (40 if dense else 30) + ((8 if dense else 6) if game["shieldSaves"] == 0 else 0)
    return 14 + min(12, game["revealedSafeCount"] // 4)


def restoreGameFromSave(saved):
    if not isinstance(saved, dict):
        return None
    s = json.loads(json.dumps(saved))
    g = createGame(s["seed"], s.get("mode"))
    return {key: s[key] for key in g}


class IndependentSolver:
    def __init__(self, total_hedgehogs):
        self.total = total_hedgehogs
        self.known = set()

    def deduce(self, visible):
        opened = set(visible)
        unknown = set(range(64)) - opened - self.known
        remainder = self.total - len(self.known)

        if not 0 <= remainder <= len(unknown):
            raise AssertionError("Independent solver: inconsistent total")
        if not unknown:
            return set(), set(), "L3"
        if remainder == 0:
            return unknown, set(), "L3"
        if remainder == len(unknown):
            return set(), unknown, "L3"

        safe = set()
        mines = set()
        constraints = {}
        for i, value in visible.items():
            if not 0 <= value <= 8:
                raise AssertionError("Independent solver: invalid clue")
            adjacent = set(NEIGHBORS[i])
            cells = frozenset(adjacent & unknown)
            left = value - len(adjacent & self.known)
            if not 0 <= left <= len(cells):
                raise AssertionError("Independent solver: inconsistent clue")
            if not cells:
                continue
            old = constraints.get(cells)
            if old is not None and old != left:
                raise AssertionError("Independent solver: conflicting clues")
            constraints[cells] = left

            if left == 0:
                safe.update(cells)
            elif left == len(cells):
                mines.update(cells)

        if safe or mines:
            return safe, mines, "L1"

        items = list(constraints.items())
        for a, (one, r1) in enumerate(items):
            for two, r2 in items[a + 1:]:
                only_one = one.difference(two)
                only_two = two.difference(one)
                delta = r2 - r1
                if delta == len(only_two):
                    safe.update(only_one)
                    mines.update(only_two)
                if -delta == len(only_one):
                    safe.update(only_two)
                    mines.update(only_one)

        if safe & mines:
            raise AssertionError("Independent solver: conflicting deduction")
        return safe, mines, "L2"


def public_observations(game):
    return {i: game["numbers"][i] for i in range(64) if game["revealed"][i]}


def game_with_layout(seed, count, first, layout):
    game = createGame(seed, "easy" if count == 8 else "dense")
    game["generated"] = True
    game["firstClickIdx"] = first
    game["hedgehogs"] = layout["hedgehogs"][:]
    game["numbers"] = layout["numbers"][:]
    return game


def skilled_logic_policy(seed, count, first, layout):
    game = game_with_layout(seed, count, first, layout)
    revealCell(game, first)
    solver = IndependentSolver(count)

    operations = 1
    chord_inputs = 0
    deduction_rounds = 0
    rule_counts = {"L1": 0, "L2": 0, "L3": 0}

    while not game["finished"]:
        safe, mines, rule = solver.deduce(public_observations(game))
        if not safe and not mines:
            raise AssertionError(f"Independent solver stalled: seed={seed}, count={count}, first={first}")
        operations += 1
        deduction_rounds += 1
        rule_counts[rule] += 1

        fresh_mines = mines - solver.known
        solver.known.update(mines)
        for i in sorted(fresh_mines):
            result = toggleFlag(game, i)
            if result["changed"]:
                operations += 1

        for i, value in list(public_observations(game).items()):
            if game["finished"]:
                break
            if value <= 0:
                continue
            ns = NEIGHBORS[i]
            hidden = [j for j in ns if not game["revealed"][j] and not game["flagged"][j]]
            if hidden and sum(game["flagged"][j] for j in ns) == value:
                result = chordCell(game, i)
                if result["changed"]:
                    operations += 1
                    chord_inputs += 1

        for i in sorted(safe):
            if game["finished"]:
                break
            if not game["revealed"][i]:
                if game["flagged"][i]:
                    raise AssertionError("Safe cell was logically flagged")
                result = revealCell(game, i)
                if result["changed"]:
                    operations += 1

        if game["shieldSaves"] != 0 or (game["finished"] and not game["won"]):
            raise AssertionError("Independent solver made an unsafe move")

    if not game["won"]:
        raise AssertionError("Independent solver did not win")
    return game, {
        "operations": operations,
        "chord_inputs": chord_inputs,
        "deduction_rounds": deduction_rounds,
        "rule_counts": rule_counts,
        "duration_sec": operations * 2.6,
    }


def random_click_policy(seed, count, first, layout):
    game = game_with_layout(seed, count, first, layout)
    revealCell(game, first)
    rng = mulberry32((seed ^ 0xD1B54A35 ^ (first << 8) ^ count) & U32)

    while not game["finished"]:
        candidates = [
            i for i in range(64)
            if not game["revealed"][i] and not game["flagged"][i]
        ]
        if not candidates:
            raise AssertionError("Random policy stalled")
        revealCell(game, candidates[int(rng() * len(candidates))])
    return game


def run_score(game):
    return (
        game["revealedSafeCount"] * 10
        + (300 if game["won"] else 0)
        + (80 if game["shieldRemaining"] == 1 else 0)
    )


def deep_copy(value):
    return json.loads(json.dumps(value, ensure_ascii=False))


def apply_operation(game, operation):
    name = operation[0]
    if name == "reveal":
        return revealCell(game, operation[1])
    if name == "flag":
        return toggleFlag(game, operation[1])
    if name == "chord":
        return chordCell(game, operation[1])
    if name == "hint":
        return getLogicalHint(game)
    if name == "restore":
        restored = restoreGameFromSave(game)
        game.clear()
        game.update(restored)
        return {"restored": True}
    if name == "coins":
        return coinsForMeadowRun(game)
    raise ValueError("Unknown operation")


def build_parity_cases():
    cases = []
    coverage = {
        "preclick_flags": 0,
        "zero_unflags": 0,
        "successful_chords": 0,
        "wrong_flag_chords": 0,
        "shield_saves": 0,
        "wake_endings": 0,
        "victories": 0,
        "restores": 0,
    }

    for count in (8, 12):
        for first in range(64):
            for scenario in ("finish", "wake"):
                seed = (
                    0xA341316C
                    + first * 0x9E3779B9
                    + count * 0x85EBCA6B
                    + (0 if scenario == "finish" else 0x31415927)
                ) & U32
                mode = "easy" if count == 8 else ("daily" if first & 1 else "dense")
                game = createGame(seed, mode)
                operations = []
                expected = []

                def add(name, idx=None):
                    op = [name] if idx is None else [name, idx]
                    result = apply_operation(game, op)
                    operations.append(op)
                    expected.append({"result": deep_copy(result), "state": deep_copy(game)})
                    return result

                add("hint")
                add("flag", first)
                add("reveal", first)
                assert not game["generated"]
                add("flag", first)
                coverage["preclick_flags"] += 1

                near = NEIGHBORS[first][0]
                add("flag", near)
                add("reveal", first)
                assert game["revealed"][near]
                assert not game["flagged"][near]
                coverage["zero_unflags"] += 1
                add("restore")
                coverage["restores"] += 1

                if scenario == "finish":
                    for _ in range(256):
                        if game["finished"]:
                            break
                        hint = add("hint")
                        if hint is None:
                            raise AssertionError("Hint policy stalled")
                        action, idx = hint["action"], hint["idx"]
                        if action in ("FLAG", "UNFLAG"):
                            add("flag", idx)
                        else:
                            add("reveal", idx)

                        for u in range(64):
                            if game["finished"]:
                                break
                            if game["revealed"][u] and game["numbers"][u] > 0:
                                ns = NEIGHBORS[u]
                                if (
                                    sum(game["flagged"][j] for j in ns) == game["numbers"][u]
                                    and any(not game["revealed"][j] and not game["flagged"][j] for j in ns)
                                ):
                                    result = add("chord", u)
                                    if result["changed"]:
                                        coverage["successful_chords"] += 1
                                    break

                    assert game["won"]
                    assert game["shieldSaves"] == 0
                    coverage["victories"] += 1
                else:
                    if not game["finished"]:
                        target = None
                        for u in range(64):
                            if not game["revealed"][u] or game["numbers"][u] <= 0:
                                continue
                            hidden = [j for j in NEIGHBORS[u] if not game["revealed"][j]]
                            mines = [j for j in hidden if game["hedgehogs"][j]]
                            safes = [j for j in hidden if not game["hedgehogs"][j]]
                            if mines and safes:
                                target = (u, mines, safes[0])
                                break

                        if target is not None:
                            u, mines, safe = target
                            for j in mines[1:]:
                                add("flag", j)
                            add("flag", safe)
                            result = add("chord", u)
                            assert result["changed"]
                            assert game["shieldSaves"] == 1
                            coverage["wrong_flag_chords"] += 1

                        if game["shieldSaves"] == 0:
                            mine = next(
                                i for i in range(64)
                                if game["hedgehogs"][i] and not game["flagged"][i]
                            )
                            result = add("reveal", mine)
                            assert result["shieldSaved"]

                        coverage["shield_saves"] += 1
                        add("restore")
                        coverage["restores"] += 1

                        if not game["finished"]:
                            mine = next(
                                i for i in range(64)
                                if game["hedgehogs"][i] and not game["flagged"][i]
                            )
                            result = add("reveal", mine)
                            assert not result["shieldSaved"]

                        assert game["finished"] and not game["won"]
                        coverage["wake_endings"] += 1

                add("coins")
                add("restore")
                coverage["restores"] += 1
                add("reveal", first)
                add("flag", first)
                add("chord", first)

                cases.append({
                    "seed": seed,
                    "mode": mode,
                    "first": first,
                    "operations": operations,
                    "expected": expected,
                })

    for key, value in coverage.items():
        if value <= 0:
            raise AssertionError("Parity scenario not exercised: " + key)
    return cases, coverage


NODE_RUNNER = r"""
import fs from "node:fs";
import { pathToFileURL } from "node:url";

const request = JSON.parse(fs.readFileSync(0, "utf8"));
const core = await import(pathToFileURL(request.modulePath).href);

function canonical(value) {
  if (Array.isArray(value)) return value.map(canonical);
  if (value !== null && typeof value === "object") {
    const result = {};
    for (const key of Object.keys(value).sort()) {
      result[key] = canonical(value[key]);
    }
    return result;
  }
  return value;
}

function equal(a, b) {
  return JSON.stringify(canonical(a)) === JSON.stringify(canonical(b));
}

let checkedSteps = 0;
for (let ci = 0; ci < request.cases.length; ci++) {
  const item = request.cases[ci];
  let game = core.createGame(item.seed, item.mode);
  for (let step = 0; step < item.operations.length; step++) {
    const [name, idx] = item.operations[step];
    let result;
    switch (name) {
      case "reveal": result = core.revealCell(game, idx); break;
      case "flag": result = core.toggleFlag(game, idx); break;
      case "chord": result = core.chordCell(game, idx); break;
      case "hint": result = core.getLogicalHint(game); break;
      case "coins": result = core.coinsForMeadowRun(game); break;
      case "restore":
        game = core.restoreGameFromSave(game);
        result = { restored: true };
        break;
      default: throw new Error("Unknown test operation");
    }
    const actual = { result, state: game };
    if (!equal(actual, item.expected[step])) {
      process.stdout.write(JSON.stringify({
        ok: false, case: ci, step,
        operation: item.operations[step],
        expected: item.expected[step],
        actual,
      }));
      process.exit(1);
    }
    checkedSteps++;
  }
}

for (const item of request.rngCases) {
  const rng = core.mulberry32(item.seed);
  const actual = Array.from({length: item.values.length}, () => rng());
  if (!equal(actual, item.values)) throw new Error("PRNG parity failure");
}

for (const item of request.dateCases) {
  if (core.dailySeedFromDateKey(item.key) !== item.seed) {
    throw new Error("Date seed parity failure");
  }
}

for (const item of request.directLayouts) {
  const actual = core.generateNoGuessLayout(item.seed, item.count, item.first);
  if (!equal(actual, item.layout)) throw new Error("Direct layout mismatch");
  if (!core.canSolveWithoutGuess(actual.hedgehogs, actual.numbers, item.count, item.first)) {
    throw new Error("JS logical solver rejected layout");
  }
}

process.stdout.write(JSON.stringify({
  ok: true,
  cases: request.cases.length,
  steps: checkedSteps,
  directLayouts: request.directLayouts.length,
}));
"""


def verify_cross_language(module_path):
    cases, coverage = build_parity_cases()
    rng_cases = []
    for seed in (0, 1, U32, 0x80000000, 0x12345678):
        rng = mulberry32(seed)
        rng_cases.append({"seed": seed, "values": [rng() for _ in range(32)]})

    date_cases = [
        {"key": key, "seed": dailySeedFromDateKey(key)}
        for key in ("2026-12-25", "2024-02-29", "2000-01-01", "1900-03-01")
    ]

    direct_layouts = []
    for i in range(256):
        count = 8 if i < 128 else 12
        first = i % 64
        seed = (0x1234ABCD + i * 0x9E3779B9) & U32
        direct_layouts.append({
            "seed": seed,
            "count": count,
            "first": first,
            "layout": generateNoGuessLayout(seed, count, first),
        })

    request = {
        "modulePath": str(module_path.resolve()),
        "cases": cases,
        "rngCases": rng_cases,
        "dateCases": date_cases,
        "directLayouts": direct_layouts,
    }
    completed = subprocess.run(
        ["node", "--input-type=module", "-e", NODE_RUNNER],
        input=json.dumps(request, ensure_ascii=False, separators=(",", ":")),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=180,
    )
    if completed.returncode != 0:
        raise AssertionError("Node parity failure:\n" + completed.stdout[:4000] + "\n" + completed.stderr[:4000])
    result = json.loads(completed.stdout)
    if not result.get("ok"):
        raise AssertionError("Node parity verification failed")
    result["scenario_coverage"] = coverage
    return result


def independently_check_numbers(layout):
    hedgehogs = layout["hedgehogs"]
    numbers = layout["numbers"]
    for i in range(64):
        if hedgehogs[i]:
            expected = -1
        else:
            r, c = divmod(i, 8)
            expected = 0
            for dr in (-1, 0, 1):
                for dc in (-1, 0, 1):
                    if dr == 0 and dc == 0:
                        continue
                    rr, cc = r + dr, c + dc
                    if 0 <= rr < 8 and 0 <= cc < 8:
                        expected += int(hedgehogs[rr * 8 + cc])
        if numbers[i] != expected:
            return False
    return True


def independently_check_first_square(layout, first):
    r, c = divmod(first, 8)
    for rr in range(max(0, r - 1), min(7, r + 1) + 1):
        for cc in range(max(0, c - 1), min(7, c + 1) + 1):
            if layout["hedgehogs"][rr * 8 + cc]:
                return False
    return layout["numbers"][first] == 0


def check_fallbacks():
    for count in (8, 12):
        for first in range(64):
            layout = fallback_layout(count, first)
            assert sum(layout["hedgehogs"]) == count
            assert independently_check_first_square(layout, first)
            assert independently_check_numbers(layout)
            game, _ = skilled_logic_policy(0, count, first, layout)
            assert game["won"] and game["shieldSaves"] == 0


def atomic_write(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix="." + path.name + ".", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_name, path)
    finally:
        if os.path.exists(temp_name):
            os.unlink(temp_name)


def assert_report_gates(report):
    for field in (
        "neighbor_number_accuracy_rate",
        "first_click_3x3_safe_rate",
        "no_guess_logic_solvable_rate",
        "same_seed_reproducibility_rate",
        "js_python_cross_language_parity",
    ):
        if report[field] != 1.0:
            raise AssertionError("Gate failed: " + field)

    if report["n_runs"] != 10000:
        raise AssertionError("Incorrect run count")
    if report["min_coins"] < 14 or report["max_coins"] > 48:
        raise AssertionError("Coin range gate failed")
    if report["skilled_random_score_ratio"] < 1.50:
        raise AssertionError("Strategy score ratio gate failed")
    if not 60.0 <= report["median_duration_sec"] <= 150.0:
        raise AssertionError("Duration model gate failed: " + str(report["median_duration_sec"]))


def main():
    started = time.perf_counter()
    module_path = HERE / "game_core.mjs"
    if not module_path.is_file():
        raise FileNotFoundError(str(module_path))

    check_fallbacks()

    counters = {
        "numbers": 0,
        "first": 0,
        "solved": 0,
        "reproduced": 0,
        "repro_samples": 0,
        "random_wins": 0,
        "skilled_chords": 0,
        "skilled_rounds": 0,
    }
    rule_totals = {"L1": 0, "L2": 0, "L3": 0}
    skilled_scores = []
    random_scores = []
    durations = []
    coins = []
    per_difficulty = {
        "8": {"n_runs": 0, "skilled_score_sum": 0, "random_score_sum": 0},
        "12": {"n_runs": 0, "skilled_score_sum": 0, "random_score_sum": 0},
    }
    first_histograms = {"8": [0] * 64, "12": [0] * 64}

    boards_started = time.perf_counter()
    for board_idx in range(10000):
        count = 8 if board_idx < 5000 else 12
        first = board_idx % 64
        seed = (0x243F6A88 + board_idx * 0x9E3779B9 + count * 0x85EBCA6B) & U32

        layout = generateNoGuessLayout(seed, count, first)
        if sum(layout["hedgehogs"]) != count:
            raise AssertionError("Wrong hedgehog count")
        if not independently_check_numbers(layout):
            raise AssertionError("Neighbor number mismatch")
        counters["numbers"] += 1

        if not independently_check_first_square(layout, first):
            raise AssertionError("First-click square is not safe")
        counters["first"] += 1
        first_histograms[str(count)][first] += 1

        if board_idx < 250 or 5000 <= board_idx < 5250:
            repeated = generateNoGuessLayout(seed, count, first)
            counters["repro_samples"] += 1
            if repeated != layout:
                raise AssertionError("Same-seed reproduction failure")
            counters["reproduced"] += 1

        skilled, stats = skilled_logic_policy(seed, count, first, layout)
        counters["solved"] += 1
        counters["skilled_chords"] += stats["chord_inputs"]
        counters["skilled_rounds"] += stats["deduction_rounds"]
        for rule in rule_totals:
            rule_totals[rule] += stats["rule_counts"][rule]

        random_game = random_click_policy(seed, count, first, layout)
        counters["random_wins"] += int(random_game["won"])

        skilled_score = run_score(skilled)
        random_score = run_score(random_game)
        skilled_scores.append(skilled_score)
        random_scores.append(random_score)
        durations.append(stats["duration_sec"])
        coins.extend((coinsForMeadowRun(skilled), coinsForMeadowRun(random_game)))

        bucket = per_difficulty[str(count)]
        bucket["n_runs"] += 1
        bucket["skilled_score_sum"] += skilled_score
        bucket["random_score_sum"] += random_score

    boards_seconds = time.perf_counter() - boards_started
    parity_started = time.perf_counter()
    parity = verify_cross_language(module_path)
    parity_seconds = time.perf_counter() - parity_started

    for bucket in per_difficulty.values():
        n = bucket["n_runs"]
        bucket["skilled_mean_score"] = round(bucket.pop("skilled_score_sum") / n, 2)
        bucket["random_mean_score"] = round(bucket.pop("random_score_sum") / n, 2)

    skilled_mean = round(statistics.mean(skilled_scores), 2)
    random_mean = round(statistics.mean(random_scores), 2)

    report = {
        "game_id": GAME_ID,
        "title": "萌爪草甸·扫雷寻花",
        "n_runs": 10000,
        "boards_verified": 10000,
        "difficulty_runs": {"8": 5000, "12": 5000},
        "daily_hedgehogs": 12,
        "neighbor_number_accuracy_rate": counters["numbers"] / 10000,
        "first_click_3x3_safe_rate": counters["first"] / 10000,
        "no_guess_logic_solvable_rate": counters["solved"] / 10000,
        "same_seed_reproducibility_rate": counters["reproduced"] / counters["repro_samples"],
        "reproducibility_sample_count": counters["repro_samples"],
        "js_python_cross_language_parity": 1.0 if parity["ok"] else 0.0,
        "cross_language": parity,
        "independent_solver": {
            "implementation": "set_constraints_public_observations_only",
            "rules": ["L1", "L2", "L3"],
            "guess_count": 0,
            "skilled_shield_saves": 0,
            "deduction_rounds": counters["skilled_rounds"],
            "rule_round_counts": rule_totals,
            "successful_chord_inputs": counters["skilled_chords"],
        },
        "min_coins": min(coins),
        "max_coins": max(coins),
        "random_mean_score": random_mean,
        "skilled_mean_score": skilled_mean,
        "skilled_random_score_ratio": round(skilled_mean / random_mean, 4),
        "random_win_rate": round(counters["random_wins"] / 10000, 4),
        "skilled_win_rate": round(counters["solved"] / 10000, 4),
        "median_duration_sec": round(statistics.median(durations), 2),
        "per_difficulty": per_difficulty,
        "timings": {
            "board_verification_and_monte_carlo_sec": round(boards_seconds, 2),
            "cross_language_verification_sec": round(parity_seconds, 2),
            "total_sec": round(time.perf_counter() - started, 2),
        },
        "all_gates_passed": True,
    }

    assert_report_gates(report)
    data = (json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8")

    destinations = [
        HERE / "mc_balance_report.json",
        REPO_ROOT / "mailbox" / "reports" / "minigames" / "PAW-MG-211" / "meadow_solver_report.json",
    ]
    for destination in destinations:
        atomic_write(destination, data)

    print(data.decode("utf-8"), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
