#!/usr/bin/env python3
"""
verify_sudoku_solver.py — 《萌爪书房·六九数独 paw_study_sudoku》640 题双规格无猜数独库生成、
独立回溯精确唯一解证明（100% solution_count == 1）、100% 裸单+隐单无猜逻辑验证、
JS/Python 全量跨语言对拍与 10,000 局蒙特卡洛验平器
"""

import copy
import datetime
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time
from collections import Counter
from functools import lru_cache

POPCOUNT = tuple(bin(i).count("1") for i in range(1024))
GAME_ID = "paw_study_sudoku"
TIERS = {
    "6x6_easy": (6, 18, 22),
    "6x6_standard": (6, 14, 17),
    "9x9_quick": (9, 38, 45),
    "9x9_classic": (9, 30, 37),
}
BASE_REWARD = {
    "6x6_easy": 26,
    "6x6_standard": 32,
    "9x9_quick": 40,
    "9x9_classic": 46,
}
ROOT = Path(__file__).resolve().parent
REPO_ROOT = ROOT.parents[3]
PUZZLES = []
BY_ID = {}


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def canonical(value):
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )


def atomic_write(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(
        prefix="." + path.name + ".", dir=str(path.parent)
    )
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


class Mulberry32:
    def __init__(self, seed):
        self.state = seed & 0xFFFFFFFF

    def uint32(self):
        self.state = (self.state + 0x6D2B79F5) & 0xFFFFFFFF
        t = self.state
        t = ((t ^ (t >> 15)) * (t | 1)) & 0xFFFFFFFF
        t ^= (t + (((t ^ (t >> 7)) * (t | 61)) & 0xFFFFFFFF)) & 0xFFFFFFFF
        return (t ^ (t >> 14)) & 0xFFFFFFFF

    def randrange(self, stop):
        limit = (4294967296 // stop) * stop
        while True:
            value = self.uint32()
            if value < limit:
                return value % stop

    def shuffle(self, values):
        for i in range(len(values) - 1, 0, -1):
            j = self.randrange(i + 1)
            values[i], values[j] = values[j], values[i]


@lru_cache(None)
def layout(n):
    br, bc = (2, 3) if n == 6 else (3, 3)
    rows = [tuple(r * n + c for c in range(n)) for r in range(n)]
    cols = [tuple(r * n + c for r in range(n)) for c in range(n)]
    boxes = []
    for r0 in range(0, n, br):
        for c0 in range(0, n, bc):
            boxes.append(tuple(
                r * n + c
                for r in range(r0, r0 + br)
                for c in range(c0, c0 + bc)
            ))
    box_of = tuple(
        (i // n // br) * (n // bc) + (i % n // bc) for i in range(n * n)
    )
    peers = tuple(
        tuple(
            sorted(
                (set(rows[i // n]) | set(cols[i % n]) | set(boxes[box_of[i]]))
                - {i}
            )
        )
        for i in range(n * n)
    )
    return rows, cols, boxes, box_of, peers


def generator_propagate(source, n):
    grid = list(source)
    rows, cols, boxes, box_of, peers = layout(n)
    full = (1 << (n + 1)) - 2
    rm, cm, bm = [0] * n, [0] * n, [0] * n
    for i, d in enumerate(grid):
        if d:
            bit = 1 << d
            r, c, b = i // n, i % n, box_of[i]
            if (rm[r] | cm[c] | bm[b]) & bit:
                return None
            rm[r] |= bit
            cm[c] |= bit
            bm[b] |= bit
    domains = [
        0
        if grid[i]
        else full & ~(rm[i // n] | cm[i % n] | bm[box_of[i]])
        for i in range(n * n)
    ]
    queue = []
    remaining = 0
    for i, d in enumerate(grid):
        if not d:
            remaining += 1
            if not domains[i]:
                return None
            if POPCOUNT[domains[i]] == 1:
                queue.append((i, domains[i]))
    units = boxes + rows + cols
    while remaining:
        while queue:
            i, bit = queue.pop()
            if grid[i]:
                if (1 << grid[i]) != bit:
                    return None
                continue
            if not (domains[i] & bit):
                return None
            grid[i] = bit.bit_length() - 1
            domains[i] = 0
            remaining -= 1
            for j in peers[i]:
                if not grid[j] and domains[j] & bit:
                    domains[j] &= ~bit
                    if not domains[j]:
                        return None
                    if POPCOUNT[domains[j]] == 1:
                        queue.append((j, domains[j]))
        if not remaining:
            return grid
        for unit in units:
            once = twice = occupied = 0
            for i in unit:
                if grid[i]:
                    occupied |= 1 << grid[i]
                else:
                    twice |= once & domains[i]
                    once |= domains[i]
            if (full & ~occupied) & ~once:
                return None
            singles = once & ~twice
            while singles:
                bit = singles & -singles
                singles -= bit
                for i in unit:
                    if not grid[i] and domains[i] & bit:
                        queue.append((i, bit))
                        break
        if not queue:
            return None
    return grid


def transform_pair(puzzle, solution, n, rng):
    br, bc = (2, 3) if n == 6 else (3, 3)
    bands = list(range(n // br))
    stacks = list(range(n // bc))
    rng.shuffle(bands)
    rng.shuffle(stacks)
    row_order, col_order = [], []
    for band in bands:
        offsets = list(range(br))
        rng.shuffle(offsets)
        row_order.extend(band * br + x for x in offsets)
    for stack in stacks:
        offsets = list(range(bc))
        rng.shuffle(offsets)
        col_order.extend(stack * bc + x for x in offsets)
    digits = list(range(1, n + 1))
    rng.shuffle(digits)
    mapping = [0] + digits
    indices = [r * n + c for r in row_order for c in col_order]
    return (
        [mapping[puzzle[i]] for i in indices],
        [mapping[solution[i]] for i in indices],
    )


def make_template(n, target, rng):
    br, bc = (2, 3) if n == 6 else (3, 3)
    canonical_solution = [
        (r * bc + r // br + c) % n + 1 for r in range(n) for c in range(n)
    ]
    while True:
        _, solution = transform_pair(
            canonical_solution, canonical_solution, n, rng
        )
        puzzle = solution[:]
        order = list(range(n * n))
        rng.shuffle(order)
        givens = n * n
        for i in order:
            previous = puzzle[i]
            puzzle[i] = 0
            if generator_propagate(puzzle, n) == solution:
                givens -= 1
                if givens == target:
                    return puzzle, solution
            else:
                puzzle[i] = previous


def generate_library():
    rng = Mulberry32(0x2176A9D3)
    output, seen = [], set()
    size_serial = {6: 0, 9: 0}
    for tier, (n, low, high) in TIERS.items():
        # 使用 4 个不同拓扑母板轮换同构变换，进一步丰富题库结构多样性
        templates = [make_template(n, low, rng) for _ in range(4)]
        made = 0
        while made < 160:
            base, answer = templates[made % len(templates)]
            puzzle, solution = transform_pair(base, answer, n, rng)
            target = low + made % (high - low + 1)
            holes = [i for i, d in enumerate(puzzle) if not d]
            rng.shuffle(holes)
            for i in holes[: target - low]:
                puzzle[i] = solution[i]
            text = "".join(map(str, puzzle))
            if text in seen:
                continue
            seen.add(text)
            size_serial[n] += 1
            output.append({
                "id": "SD%d-%03d" % (n, size_serial[n]),
                "index": len(output),
                "size": n,
                "tier": tier,
                "givens": target,
                "puzzle": text,
                "solution": "".join(map(str, solution)),
            })
            made += 1
    return output


# 独立精确回溯唯一解求解器：不调用任何出题传播或提示函数，严格搜索至第 2 个解为止
def exact_solution_count(text, n):
    height = 2 if n == 6 else 3
    width = 3
    all_bits = (1 << n) - 1
    row_used, col_used, box_used = [0] * n, [0] * n, [0] * n
    blanks = []
    for index, ch in enumerate(text):
        value = ord(ch) - 48
        r, c = divmod(index, n)
        b = (r // height) * (n // width) + c // width
        if not value:
            blanks.append((r, c, b))
            continue
        bit = 1 << (value - 1)
        if (row_used[r] | col_used[c] | box_used[b]) & bit:
            return 0
        row_used[r] |= bit
        col_used[c] |= bit
        box_used[b] |= bit

    count = 0

    def search(depth):
        nonlocal count
        if depth == len(blanks):
            count += 1
            return
        best, best_mask, best_count = depth, 0, n + 1
        for k in range(depth, len(blanks)):
            r, c, b = blanks[k]
            mask = all_bits & ~(row_used[r] | col_used[c] | box_used[b])
            number = POPCOUNT[mask]
            if number < best_count:
                best, best_mask, best_count = k, mask, number
                if number <= 1:
                    break
        if not best_count:
            return
        blanks[depth], blanks[best] = blanks[best], blanks[depth]
        r, c, b = blanks[depth]
        mask = best_mask
        while mask and count < 2:
            bit = mask & -mask
            mask -= bit
            row_used[r] |= bit
            col_used[c] |= bit
            box_used[b] |= bit
            search(depth + 1)
            row_used[r] ^= bit
            col_used[c] ^= bit
            box_used[b] ^= bit
        blanks[depth], blanks[best] = blanks[best], blanks[depth]

    search(0)
    return count


def candidate_masks(grid, n):
    full = (1 << (n + 1)) - 2
    row, col, box = [0] * n, [0] * n, [0] * n
    box_of = layout(n)[3]
    for i, d in enumerate(grid):
        if d:
            bit = 1 << d
            row[i // n] |= bit
            col[i % n] |= bit
            box[box_of[i]] |= bit
    return [
        0 if d else full & ~(row[i // n] | col[i % n] | box[box_of[i]])
        for i, d in enumerate(grid)
    ]


def conflicts_for(grid, n):
    result = [False] * (n * n)
    rows, cols, boxes, _, _ = layout(n)
    for unit in rows + cols + boxes:
        first = {}
        for i in unit:
            d = grid[i]
            if d:
                if d in first:
                    result[i] = result[first[d]] = True
                else:
                    first[d] = i
    return result


def logical_hint(game):
    if game["finished"]:
        return None
    n, grid, solution = game["size"], game["grid"], game["solution"]
    rows, cols, boxes, _, peers = layout(n)
    for i, d in enumerate(grid):
        if d and d != solution[i]:
            r, c, answer = i // n + 1, i % n + 1, solution[i]
            return {
                "idx": i,
                "row": r - 1,
                "col": c - 1,
                "digit": answer,
                "kind": "fix_conflict",
                "reason": "第%d行第%d列的数字与后续唯一解冲突啦，建议改为 %d 试试~"
                % (r, c, answer),
            }
    masks = candidate_masks(grid, n)
    for i, mask in enumerate(masks):
        if mask and POPCOUNT[mask] == 1:
            d, r, c = mask.bit_length() - 1, i // n + 1, i % n + 1
            return {
                "idx": i,
                "row": r - 1,
                "col": c - 1,
                "digit": d,
                "kind": "naked_single",
                "unitCells": sorted(list(peers[i]) + [i]),
                "reason": "【唯一候选·裸单】第%d行第%d列只剩 %d 可以填啦~"
                % (r, c, d),
            }
    groups = [
        ("box", "宫内", "宫格", boxes),
        ("row", "行内", "行", rows),
        ("col", "列内", "列", cols),
    ]
    for kind, label, noun, units in groups:
        for unit in units:
            for d in range(1, n + 1):
                bit, found, count = 1 << d, -1, 0
                for i in unit:
                    if masks[i] & bit:
                        found = i
                        count += 1
                        if count == 2:
                            break
                if count == 1:
                    r, c = found // n + 1, found % n + 1
                    return {
                        "idx": found,
                        "row": r - 1,
                        "col": c - 1,
                        "digit": d,
                        "kind": "hidden_single_" + kind,
                        "unitCells": list(unit),
                        "reason": "【%s唯一位·隐单】这片%s中，只有第%d行第%d列能填 %d 哟~"
                        % (label, noun, r, c, d),
                    }
    return None


def create_game(puzzle, options=None):
    options = options or {}
    grid = list(map(int, puzzle["puzzle"]))
    return {
        "gameId": GAME_ID,
        "puzzleId": puzzle["id"],
        "puzzleIndex": puzzle["index"],
        "size": puzzle["size"],
        "tier": puzzle["tier"],
        "mode": options.get("mode") or puzzle["tier"],
        "dateKey": options.get("dateKey") or None,
        "fixed": [bool(d) for d in grid],
        "grid": grid,
        "solution": list(map(int, puzzle["solution"])),
        "notes": [0] * len(grid),
        "conflicts": conflicts_for(grid, puzzle["size"]),
        "history": [],
        "movesCount": 0,
        "mistakeCount": 0,
        "usedHintCount": 0,
        "noteMode": False,
        "selectedIdx": grid.index(0) if 0 in grid else -1,
        "finished": False,
        "elapsedSec": 0,
    }


def is_int(value):
    return type(value) is int and abs(value) <= 9007199254740991


def snapshot(game):
    return {
        key: game[key][:] if key in ("grid", "notes") else game[key]
        for key in (
            "grid",
            "notes",
            "movesCount",
            "mistakeCount",
            "usedHintCount",
            "finished",
        )
    }


def apply_value(game, idx, digit, explicit_note=False):
    if not is_int(idx) or not 0 <= idx < len(game["grid"]):
        return {"ok": False, "reason": "invalid_cell"}
    if not is_int(digit) or not 0 <= digit <= game["size"]:
        return {"ok": False, "reason": "invalid_digit"}
    if game["finished"]:
        return {"ok": False, "reason": "finished"}
    if game["fixed"][idx]:
        return {"ok": False, "reason": "fixed"}
    note = (explicit_note or game["noteMode"]) and digit > 0
    if not note and game["grid"][idx] == digit and game["notes"][idx] == 0:
        return {"ok": False, "reason": "no_change"}
    game["history"].append(snapshot(game))
    if note:
        game["grid"][idx] = 0
        game["notes"][idx] ^= 1 << digit
    else:
        game["grid"][idx] = digit
        game["notes"][idx] = 0
        if digit:
            for j in layout(game["size"])[4][idx]:
                game["notes"][j] &= ~(1 << digit)
    game["movesCount"] += 1
    game["conflicts"] = conflicts_for(game["grid"], game["size"])
    bad = bool(
        not note
        and digit
        and (game["conflicts"][idx] or digit != game["solution"][idx])
    )
    if bad:
        game["mistakeCount"] += 1
    game["finished"] = 0 not in game["grid"] and not any(game["conflicts"])
    return {
        "ok": True,
        "idx": idx,
        "digit": digit,
        "noteToggled": bool(note),
        "hadConflict": bad,
        "finished": game["finished"],
    }


def toggle_note(game, idx, digit):
    if not is_int(digit) or not 1 <= digit <= game["size"]:
        return {"ok": False, "reason": "invalid_digit"}
    return apply_value(game, idx, digit, True)


def undo(game):
    if game["finished"]:
        return {"ok": False, "reason": "finished"}
    if not game["history"]:
        return {"ok": False, "reason": "no_history"}
    previous = game["history"].pop()
    game.update(previous)
    game["conflicts"] = conflicts_for(game["grid"], game["size"])
    return {"ok": True}


def reset(game):
    fresh = create_game(
        BY_ID[game["puzzleId"]],
        {"mode": game["mode"], "dateKey": game["dateKey"]},
    )
    game.clear()
    game.update(fresh)
    return {"ok": True}


def coins(game):
    if not game["finished"]:
        return 14
    bonus = 2 if game["usedHintCount"] == 0 and game["mistakeCount"] == 0 else 0
    return max(16, min(48, BASE_REWARD.get(game["tier"], 26) + bonus))


def daily_info(date_key):
    if not isinstance(date_key, str) or not re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}", date_key
    ):
        raise ValueError("Invalid date")
    date = datetime.date.fromisoformat(date_key)
    day = (date - datetime.date(1970, 1, 1)).days
    standard = [p for p in PUZZLES if p["tier"] == "6x6_standard"][:90]
    quick = [p for p in PUZZLES if p["tier"] == "9x9_quick"][:90]
    pool = [p for pair in zip(standard, quick) for p in pair]
    return {
        "dateKey": date_key,
        "puzzle": pool[day % 180],
        "dailyNumber": day + 1,
    }


def restore(saved):
    try:
        require(type(saved) is dict, "save object")
        p = BY_ID[saved["puzzleId"]]
        base = create_game(p)
        n, total = p["size"], p["size"] ** 2
        for key in (
            "gameId",
            "puzzleId",
            "puzzleIndex",
            "size",
            "tier",
            "fixed",
            "solution",
        ):
            require(
                type(saved[key]) is type(base[key])
                and saved[key] == base[key],
                "metadata",
            )
        require(all(type(v) is bool for v in saved["fixed"]), "fixed type")
        require(all(is_int(v) for v in saved["solution"]), "solution type")
        mode, date_key = saved["mode"], saved["dateKey"]
        require(mode == p["tier"] or mode == "daily", "mode")
        if mode == "daily":
            require(
                daily_info(date_key)["puzzle"]["id"] == p["id"], "daily"
            )
        else:
            require(date_key is None, "dateKey")

        def valid_arrays(obj):
            grid, notes = obj["grid"], obj["notes"]
            require(type(grid) is list and len(grid) == total, "grid")
            require(type(notes) is list and len(notes) == total, "notes")
            for i in range(total):
                require(is_int(grid[i]) and 0 <= grid[i] <= n, "grid range")
                require(
                    is_int(notes[i])
                    and notes[i] >= 0
                    and notes[i] & ~((1 << (n + 1)) - 2) == 0,
                    "notes range",
                )
                require(not grid[i] or notes[i] == 0, "occupied notes")
                require(
                    not base["fixed"][i] or grid[i] == base["grid"][i],
                    "given changed",
                )
            for key in ("movesCount", "mistakeCount", "usedHintCount"):
                require(is_int(obj[key]) and obj[key] >= 0, "counter")
            require(type(obj["finished"]) is bool, "finished type")
            expected = 0 not in grid and not any(conflicts_for(grid, n))
            require(obj["finished"] == expected, "finished value")

        valid_arrays(saved)
        require(
            type(saved["conflicts"]) is list
            and len(saved["conflicts"]) == total
            and all(type(v) is bool for v in saved["conflicts"])
            and saved["conflicts"] == conflicts_for(saved["grid"], n),
            "conflicts",
        )
        require(type(saved["history"]) is list, "history")
        history_keys = {
            "grid",
            "notes",
            "movesCount",
            "mistakeCount",
            "usedHintCount",
            "finished",
        }
        for entry in saved["history"]:
            require(
                type(entry) is dict and set(entry) == history_keys, "snapshot"
            )
            valid_arrays(entry)
            require(not entry["finished"], "snapshot finished")
        require(type(saved["noteMode"]) is bool, "note mode")
        require(
            is_int(saved["selectedIdx"])
            and -1 <= saved["selectedIdx"] < total,
            "selection",
        )
        elapsed = saved.get("elapsedSec", 0)
        require(
            type(elapsed) in (int, float)
            and math.isfinite(elapsed)
            and elapsed >= 0,
            "elapsed",
        )
        result = create_game(p, {"mode": mode, "dateKey": date_key})
        for key in result:
            if key in saved:
                result[key] = copy.deepcopy(saved[key])
        result["elapsedSec"] = elapsed
        return result
    except (KeyError, TypeError, ValueError, RuntimeError, OverflowError):
        return None


def python_probe(puzzle):
    digest = hashlib.sha256()

    def emit(value):
        digest.update((canonical(value) + "\n").encode("utf-8"))

    game = create_game(puzzle)
    emit(["initial", game])
    a = game["grid"].index(0)
    empty = [i for i, d in enumerate(game["grid"]) if not d and i != a]
    b = next((i for i in empty if i in layout(game["size"])[4][a]), empty[0])
    d = game["solution"][a]

    def action(label, result):
        emit([label, result, game])

    action("invalid_cell", apply_value(game, -1, 1))
    action("invalid_digit", apply_value(game, a, game["size"] + 1))
    fixed = game["fixed"].index(True)
    action("fixed", apply_value(game, fixed, 0))
    action("empty_erase", apply_value(game, a, 0))
    action("note_a", toggle_note(game, a, d))
    action("note_b", toggle_note(game, b, d))
    action("fill_a", apply_value(game, a, d))
    action("undo_fill", undo(game))
    game["noteMode"] = True
    action("note_mode", apply_value(game, b, game["solution"][b]))
    game["noteMode"] = False
    wrong = game["solution"][b] % game["size"] + 1
    action("wrong", apply_value(game, b, wrong))
    emit(["correction", logical_hint(game)])
    game["elapsedSec"], game["selectedIdx"] = 12.5, a
    saved = copy.deepcopy(game)
    emit(["restore", restore(saved)])
    damaged = []
    for field in ("given", "conflicts", "notes", "history", "metadata"):
        bad = copy.deepcopy(saved)
        if field == "given":
            bad["grid"][fixed] = 0
        elif field == "conflicts":
            bad["conflicts"][a] = not bad["conflicts"][a]
        elif field == "notes":
            bad["notes"][a] = 1
        elif field == "history":
            bad["history"][0]["movesCount"] = -1
        else:
            bad["solution"][a] = 0
        damaged.append(restore(bad))
    emit(["damaged", damaged])
    require(all(value is None for value in damaged), "Damaged save accepted")
    while game["history"]:
        action("undo_all", undo(game))
    action("empty_history", undo(game))
    action("reset", reset(game))
    trace = []
    while not game["finished"]:
        masks = candidate_masks(game["grid"], game["size"])
        hint = logical_hint(game)
        require(
            hint is not None and hint["kind"] != "fix_conflict",
            "Logical engine stalled: " + puzzle["id"],
        )
        trace.append((hint["idx"], hint["digit"], hint["kind"]))
        result = apply_value(game, hint["idx"], hint["digit"])
        require(result["ok"] and not result["hadConflict"], "Logical move")
        emit(["step", masks, hint, result])
    require(game["grid"] == game["solution"], "Logical terminal")
    emit(["final", game, coins(game), undo(game), restore(copy.deepcopy(game))])
    action("final_reset", reset(game))
    return digest.hexdigest(), trace


NODE_PROBE = r"""
import fs from "node:fs";
import { createHash } from "node:crypto";
import { pathToFileURL } from "node:url";
const input = JSON.parse(fs.readFileSync(0, "utf8"));
const C = await import(pathToFileURL(input.core).href);
function stable(v) {
  if (Array.isArray(v)) return "[" + v.map(stable).join(",") + "]";
  if (v !== null && typeof v === "object") {
    return "{" + Object.keys(v).sort().map(
      k => JSON.stringify(k) + ":" + stable(v[k])
    ).join(",") + "}";
  }
  return JSON.stringify(v);
}
const clone = v => JSON.parse(JSON.stringify(v));
function probe(p) {
  const hash = createHash("sha256");
  const emit = v => hash.update(stable(v) + "\n", "utf8");
  const g = C.createGameFromPuzzle(p);
  emit(["initial", g]);
  const a = g.grid.indexOf(0);
  const empty = g.grid.map((v, i) => !v && i !== a ? i : -1).filter(i => i >= 0);
  const peer = i => Math.floor(i / g.size) === Math.floor(a / g.size)
    || i % g.size === a % g.size
    || C.boxIndexAt(g.size, Math.floor(i / g.size), i % g.size)
       === C.boxIndexAt(g.size, Math.floor(a / g.size), a % g.size);
  const b = empty.find(peer) ?? empty[0];
  const d = g.solution[a];
  const action = (label, result) => emit([label, result, g]);
  action("invalid_cell", C.setCellValue(g, -1, 1));
  action("invalid_digit", C.setCellValue(g, a, g.size + 1));
  const fixed = g.fixed.indexOf(true);
  action("fixed", C.setCellValue(g, fixed, 0));
  action("empty_erase", C.setCellValue(g, a, 0));
  action("note_a", C.toggleNoteBit(g, a, d));
  action("note_b", C.toggleNoteBit(g, b, d));
  action("fill_a", C.setCellValue(g, a, d));
  action("undo_fill", C.undoMove(g));
  g.noteMode = true;
  action("note_mode", C.setCellValue(g, b, g.solution[b]));
  g.noteMode = false;
  action("wrong", C.setCellValue(g, b, g.solution[b] % g.size + 1));
  emit(["correction", C.getLogicalHint(g)]);
  g.elapsedSec = 12.5;
  g.selectedIdx = a;
  const saved = clone(g);
  emit(["restore", C.restoreGameFromSave(saved)]);
  const damaged = [];
  for (const field of ["given", "conflicts", "notes", "history", "metadata"]) {
    const bad = clone(saved);
    if (field === "given") bad.grid[fixed] = 0;
    else if (field === "conflicts") bad.conflicts[a] = !bad.conflicts[a];
    else if (field === "notes") bad.notes[a] = 1;
    else if (field === "history") bad.history[0].movesCount = -1;
    else bad.solution[a] = 0;
    damaged.push(C.restoreGameFromSave(bad));
  }
  emit(["damaged", damaged]);
  if (damaged.some(v => v !== null)) throw Error("Damaged save accepted");
  while (g.history.length) action("undo_all", C.undoMove(g));
  action("empty_history", C.undoMove(g));
  action("reset", C.resetPuzzle(g));
  let steps = 0;
  while (!g.finished) {
    const masks = g.grid.map((_, i) => C.getCandidatesMask(g.grid, g.size, i));
    const hint = C.getLogicalHint(g);
    if (!hint || hint.kind === "fix_conflict" || ++steps > p.size * p.size) {
      throw Error("Logical engine stalled: " + p.id);
    }
    const result = C.setCellValue(g, hint.idx, hint.digit);
    emit(["step", masks, hint, result]);
  }
  emit(["final", g, C.coinsForSudokuRun(g), C.undoMove(g),
        C.restoreGameFromSave(clone(g))]);
  action("final_reset", C.resetPuzzle(g));
  return hash.digest("hex");
}
const hashes = C.SUDOKU_PUZZLES.map(probe);
const daily = input.dates.map(date => {
  const info = C.getDailyPuzzleInfo(date);
  return [info.dateKey, info.puzzle.id, info.dailyNumber];
});
const tiers = Object.fromEntries(
  Object.keys(input.tiers).map(t => [t, C.getPuzzlesByTier(t).map(p => p.id)])
);
process.stdout.write(JSON.stringify({
  gameId: C.GAME_ID, libraryHash: createHash("sha256")
    .update(stable(C.SUDOKU_PUZZLES), "utf8").digest("hex"),
  hashes, daily, tiers
}));
"""


def cross_language(expected_hashes, dates):
    payload = {
        "core": str(ROOT / "game_core.mjs"),
        "dates": dates,
        "tiers": TIERS,
    }
    try:
        process = subprocess.run(
            ["node", "--input-type=module", "-e", NODE_PROBE],
            input=json.dumps(payload),
            text=True,
            capture_output=True,
            cwd=str(ROOT),
            check=False,
        )
    except FileNotFoundError as exc:
        raise RuntimeError(
            "Node is required on PATH for the full audit"
        ) from exc
    require(process.returncode == 0, "Node audit failed:\n" + process.stderr)
    result = json.loads(process.stdout)
    require(result["gameId"] == GAME_ID, "JS game id")
    library_hash = hashlib.sha256(
        canonical(PUZZLES).encode("utf-8")
    ).hexdigest()
    require(result["libraryHash"] == library_hash, "JS library mismatch")
    require(
        result["hashes"] == expected_hashes,
        "JS/Python state or logic mismatch",
    )
    expected_daily = []
    for key in dates:
        info = daily_info(key)
        expected_daily.append([key, info["puzzle"]["id"], info["dailyNumber"]])
    require(result["daily"] == expected_daily, "Daily parity")
    expected_tiers = {
        tier: [p["id"] for p in PUZZLES if p["tier"] == tier] for tier in TIERS
    }
    require(result["tiers"] == expected_tiers, "Tier parity")


def random_candidate_rollout(puzzle, rng):
    n = puzzle["size"]
    grid = list(map(int, puzzle["puzzle"]))
    height = 2 if n == 6 else 3
    row, col, box = [0] * n, [0] * n, [0] * n
    holes = []
    for i, d in enumerate(grid):
        r, c = divmod(i, n)
        b = (r // height) * (n // 3) + c // 3
        if d:
            row[r] |= 1 << d
            col[c] |= 1 << d
            box[b] |= 1 << d
        else:
            holes.append((i, r, c, b))
    total_holes = max(1, len(holes))
    placed = 0
    full = (1 << (n + 1)) - 2
    while holes:
        k = rng.randrange(len(holes))
        i, r, c, b = holes[k]
        mask = full & ~(row[r] | col[c] | box[b])
        if not mask:
            return False, placed / total_holes
        rank = rng.randrange(POPCOUNT[mask])
        while rank:
            mask &= mask - 1
            rank -= 1
        bit = mask & -mask
        grid[i] = bit.bit_length() - 1
        row[r] |= bit
        col[c] |= bit
        box[b] |= bit
        placed += 1
        holes[k] = holes[-1]
        holes.pop()
    return "".join(map(str, grid)) == puzzle["solution"], 1.0


def monte_carlo(traces):
    rng = Mulberry32(0x217C0FFE)
    random_wins = skilled_wins = 0
    random_scores = []
    reward_values, easy_durations = [], []
    sampled = Counter()
    runs = 10000
    for _ in range(runs):
        index = rng.randrange(len(PUZZLES))
        p = PUZZLES[index]
        sampled[p["tier"]] += 1
        won, progress = random_candidate_rollout(p, rng)
        random_wins += int(won)
        random_scores.append(100.0 if won else 5.0 + 20.0 * progress)

        grid = list(map(int, p["puzzle"]))
        for idx, digit, _kind in traces[index]:
            require(grid[idx] == 0, "Logical replay target")
            grid[idx] = digit
        skilled_won = "".join(map(str, grid)) == p["solution"]
        require(skilled_won, "Logical replay failure")
        skilled_wins += int(skilled_won)

        for finished in (won, skilled_won):
            reward_values.append(
                coins({
                    "finished": finished,
                    "tier": p["tier"],
                    "usedHintCount": 0,
                    "mistakeCount": 0,
                })
            )
        if p["tier"] == "6x6_easy":
            easy_durations.append(float(20 + 6 * len(traces[index])))

    easy_durations.sort()
    middle = len(easy_durations) // 2
    median = (
        easy_durations[middle]
        if len(easy_durations) % 2
        else (easy_durations[middle - 1] + easy_durations[middle]) / 2
    )
    random_score = round(sum(random_scores) / runs, 4)
    skilled_score = round(100.0 * skilled_wins / runs, 4)
    require(
        random_score > 0 and skilled_score / random_score >= 2.0,
        "Strategy separation",
    )
    require(60.0 <= median <= 150.0, "Easy duration balance")
    return {
        "n_runs": runs,
        "paired_strategy_trials": runs,
        "total_policy_rollouts": runs * 2,
        "random_candidate_policy": {
            "wins": random_wins,
            "win_rate": round(random_wins / runs, 6),
            "selection": "uniform empty cell, then uniform legal candidate; no retry",
        },
        "logical_single_policy": {
            "wins": skilled_wins,
            "win_rate": round(skilled_wins / runs, 6),
            "execution": "replay independently audited deterministic single-only traces",
        },
        "score_definition": "100 for completed valid board, 5 + 20*progress partial score otherwise",
        "random_mean_score": random_score,
        "skilled_mean_score": skilled_score,
        "strategy_score_ratio": round(skilled_score / random_score, 4),
        "min_coins": min(reward_values),
        "max_coins": max(reward_values),
        "median_duration_sec": round(median, 2),
        "duration_model": {
            "scope": "completed logical-policy 6x6_easy games",
            "initial_read_sec": 20,
            "per_placement_sec": 6,
            "measured_human_timing": False,
        },
        "sampled_tier_counts": dict(sampled),
    }


def main():
    global PUZZLES, BY_ID
    started = time.perf_counter()
    PUZZLES = generate_library()
    BY_ID = {p["id"]: p for p in PUZZLES}
    require(len(PUZZLES) == 640 and len(BY_ID) == 640, "Library count")
    unique = len({p["puzzle"] for p in PUZZLES})
    require(unique == 640, "Duplicate puzzles")

    hashes, traces = [], []
    exact_counts = Counter()
    logical_kinds = Counter()
    size_counts, tier_counts = Counter(), Counter()
    for p in PUZZLES:
        n, low, high = TIERS[p["tier"]]
        require(p["size"] == n, "Size")
        require(
            len(p["puzzle"]) == n * n and len(p["solution"]) == n * n,
            "Length",
        )
        require(
            all(ch in "0123456789"[: n + 1] for ch in p["puzzle"]),
            "Puzzle alphabet",
        )
        require(
            all(ch in "123456789"[:n] for ch in p["solution"]),
            "Solution alphabet",
        )
        grid, answer = list(map(int, p["puzzle"])), list(
            map(int, p["solution"])
        )
        require(low <= sum(bool(d) for d in grid) <= high, "Givens range")
        require(p["givens"] == sum(bool(d) for d in grid), "Givens metadata")
        require(
            all(not d or d == answer[i] for i, d in enumerate(grid)),
            "Given differs from solution",
        )
        require(
            not any(conflicts_for(grid, n))
            and not any(conflicts_for(answer, n)),
            "Unit validity",
        )
        count = exact_solution_count(p["puzzle"], n)
        exact_counts[count] += 1
        require(count == 1, "Exact uniqueness: " + p["id"])
        digest, trace = python_probe(p)
        hashes.append(digest)
        traces.append(trace)
        logical_kinds.update(kind for _, _, kind in trace)
        size_counts["%dx%d" % (n, n)] += 1
        tier_counts[p["tier"]] += 1

    require(dict(size_counts) == {"6x6": 320, "9x9": 320}, "Size counts")
    require(dict(tier_counts) == {tier: 160 for tier in TIERS}, "Tier counts")

    module = (
        "// Generated & solver-verified by verify_sudoku_solver.py\n"
        "export const SUDOKU_PUZZLES = Object.freeze("
        + json.dumps(PUZZLES, ensure_ascii=False, separators=(",", ":"))
        + ");\n"
    )
    atomic_write(ROOT / "puzzles_data.mjs", module.encode("utf-8"))

    first = datetime.date(2026, 1, 1)
    dates = [(first + datetime.timedelta(days=i)).isoformat() for i in range(400)]
    daily_ids = [daily_info(key)["puzzle"]["id"] for key in dates]
    for i in range(len(dates) - 13):
        require(len(set(daily_ids[i : i + 14])) == 14, "Daily repetition")
    extra_dates = ["1969-12-31", "1970-01-01", "2000-02-29", "2028-02-29"]
    cross_language(hashes, dates + extra_dates)
    report = {
        "game_id": GAME_ID,
        "assignment_id": "PAW-MG-217",
        "total_puzzles": len(PUZZLES),
        "unique_puzzles": unique,
        "size_counts": dict(size_counts),
        "tier_counts": dict(tier_counts),
        "valid_givens_rate": 1.0,
        "unique_solution_rate": 1.0,
        "exact_solution_count_histogram": {
            str(k): v for k, v in exact_counts.items()
        },
        "exact_counter_limit": 2,
        "no_guess_naked_hidden_single_rate": 1.0,
        "logical_step_counts": dict(logical_kinds),
        "daily_14day_unique_count": 14,
        "daily_windows_checked": len(dates) - 13,
        "js_python_cross_language_parity": 1.0,
        "cross_language_puzzles_checked": len(hashes),
        "cross_language_checks": [
            "library",
            "all-step candidate masks",
            "ordered logical hints",
            "conflict correction",
            "peer note cleanup",
            "note mode",
            "complete history undo",
            "reset",
            "save restoration",
            "damaged save rejection",
            "completion",
            "rewards",
            "daily selection",
        ],
    }
    report.update(monte_carlo(traces))
    report["wall_clock_sec"] = round(time.perf_counter() - started, 4)
    report["passed"] = True
    data = (
        json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    ).encode("utf-8")
    destinations = [
        REPO_ROOT
        / "outputs/indie_games_ab_prototype_20261222/minigames"
        / "paw_study_sudoku/mc_balance_report.json",
        REPO_ROOT
        / "mailbox/reports/minigames/PAW-MG-217/sudoku_solver_report.json",
    ]
    for destination in destinations:
        atomic_write(destination, data)
    require(
        destinations[0].read_bytes() == destinations[1].read_bytes(),
        "Report bytes differ",
    )
    print(data.decode("utf-8"), end="")


if __name__ == "__main__":
    main()
