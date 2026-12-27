#!/usr/bin/env python3
"""verify_gomoku_mc.py — 《萌爪竹庭·五子棋 paw_bamboo_gomoku》万局蒙特卡洛验平与 JS/Python 100% 同构对拍器"""

import argparse
import copy
import json
import math
import multiprocessing as mp
import os
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import time
import unittest

GAME_ID = "paw_bamboo_gomoku"
BOARD_SIZE = 9
TOTAL_CELLS = 81
TIERS = ("easy", "medium", "hard")
DIRS = ((0, 1), (1, 0), (1, 1), (1, -1))
MASK = 0xFFFFFFFF
MATE = 1000000000
REPO_ROOT = Path(__file__).resolve().parents[4]


def uint(x):
    return type(x) is int and 0 <= x <= MASK


def nextMulberry32(state):
    state = (state + 0x6D2B79F5) & MASK
    t = state
    t = ((t ^ (t >> 15)) * (t | 1)) & MASK
    t ^= (t + (((t ^ (t >> 7)) * (t | 61)) & MASK)) & MASK
    t &= MASK
    return ((t ^ (t >> 14)) & MASK) / 4294967296, state


def createGame(seed, options=None):
    options = {} if options is None else options
    human = options.get("humanColor", 1)
    tier = options.get("tier", "medium")
    if not uint(seed):
        raise ValueError("seed must be a uint32")
    if type(human) is not int or human not in (1, 2):
        raise ValueError("humanColor")
    if tier not in TIERS:
        raise ValueError("tier")
    return {
        "gameId": GAME_ID,
        "seed": seed,
        "humanColor": human,
        "aiColor": 3 - human,
        "tier": tier,
        "rngState": seed,
        "board": [0] * 81,
        "currentColor": 1,
        "movesCount": 0,
        "movesHistory": [],
        "lastMoveIdx": -1,
        "undoRemaining": 1,
        "finished": False,
        "winner": None,
        "winLine": [],
        "endReason": None,
    }


def random_value(g):
    if "_turnRngState" not in g:
        g["_turnRngState"] = g["rngState"]
    value, g["rngState"] = nextMulberry32(g["rngState"])
    return value


def line_at(board, idx, color):
    r, c = divmod(idx, 9)
    for dr, dc in DIRS:
        before, after = [], []
        for k in range(1, 9):
            y, x = r - dr * k, c - dc * k
            if not (0 <= y < 9 and 0 <= x < 9) or board[y * 9 + x] != color:
                break
            before.append(y * 9 + x)
        for k in range(1, 9):
            y, x = r + dr * k, c + dc * k
            if not (0 <= y < 9 and 0 <= x < 9) or board[y * 9 + x] != color:
                break
            after.append(y * 9 + x)
        line = before[::-1] + [idx] + after
        if len(line) >= 5:
            return line
    return []


def placeStone(g, idx):
    if type(idx) is not int or not 0 <= idx < 81:
        return {"ok": False, "reason": "invalid_index"}
    if g["finished"]:
        return {"ok": False, "reason": "finished"}
    if g["board"][idx] != 0:
        return {"ok": False, "reason": "occupied"}
    color = g["currentColor"]
    previous = g.get("_turnRngState", g["rngState"])
    g["movesHistory"].append({
        "idx": idx,
        "color": color,
        "prevRngState": previous,
    })
    g.pop("_turnRngState", None)
    g["board"][idx] = color
    g["movesCount"] += 1
    g["lastMoveIdx"] = idx
    g["winLine"] = line_at(g["board"], idx, color)
    if g["winLine"]:
        g.update(finished=True, winner=color, endReason="win")
    elif g["movesCount"] == 81:
        g.update(finished=True, winner=0, endReason="draw")
    else:
        g["currentColor"] = 3 - color
    return {
        "ok": True,
        "idx": idx,
        "color": color,
        "finished": g["finished"],
        "winner": g["winner"],
        "winLine": g["winLine"][:],
    }


def undoRoundMove(g):
    if g["finished"]:
        return {"ok": False, "reason": "finished"}
    if g["undoRemaining"] <= 0:
        return {"ok": False, "reason": "no_undo"}
    n = len(g["movesHistory"])
    count = 0
    if g["currentColor"] == g["humanColor"] and n >= 2:
        count = 2
    elif n and g["movesHistory"][-1]["color"] == g["humanColor"]:
        count = 1
    if not count:
        return {"ok": False, "reason": "nothing_to_undo"}
    first = g["movesHistory"][n - count]
    g["rngState"] = first["prevRngState"]
    g["currentColor"] = first["color"]
    for _ in range(count):
        move = g["movesHistory"].pop()
        g["board"][move["idx"]] = 0
    g.pop("_turnRngState", None)
    g["movesCount"] = len(g["movesHistory"])
    g["lastMoveIdx"] = g["movesHistory"][-1]["idx"] if g["movesHistory"] else -1
    g["undoRemaining"] -= 1
    g.update(finished=False, winner=None, winLine=[], endReason=None)
    return {"ok": True, "undone": count}


def restoreGameFromSave(saved):
    try:
        if not isinstance(saved, dict):
            return None
        if saved.get("gameId") != GAME_ID:
            return None
        if not uint(saved.get("seed")) or not uint(saved.get("rngState")):
            return None
        board = saved.get("board")
        history = saved.get("movesHistory")
        if not isinstance(board, list) or len(board) != 81:
            return None
        if any(type(x) is not int or x not in (0, 1, 2) for x in board):
            return None
        if not isinstance(history, list) or len(history) > 81:
            return None
        if type(saved.get("undoRemaining")) is not int:
            return None
        if saved["undoRemaining"] not in (0, 1):
            return None
        g = createGame(saved["seed"], {
            "humanColor": saved["humanColor"],
            "tier": saved["tier"],
        })
        for move in history:
            if not isinstance(move, dict):
                return None
            if type(move.get("color")) is not int:
                return None
            if move["color"] != g["currentColor"]:
                return None
            if not uint(move.get("prevRngState")):
                return None
            g["rngState"] = move["prevRngState"]
            if not placeStone(g, move.get("idx"))["ok"]:
                return None
        fields = (
            "board",
            "currentColor",
            "movesCount",
            "movesHistory",
            "lastMoveIdx",
            "finished",
            "winner",
            "winLine",
            "endReason",
            "aiColor",
        )
        for key in fields:
            if json.dumps(g[key], sort_keys=True) != json.dumps(saved[key], sort_keys=True):
                return None
        g["rngState"] = saved["rngState"]
        g["undoRemaining"] = saved["undoRemaining"]
        if "_turnRngState" in saved:
            if not uint(saved["_turnRngState"]) or g["finished"]:
                return None
            g["_turnRngState"] = saved["_turnRngState"]
        if "elapsedSec" in saved:
            es = saved["elapsedSec"]
            if type(es) in (int, float) and math.isfinite(es) and es >= 0:
                g["elapsedSec"] = int(math.floor(es))
        return copy.deepcopy(g)
    except (KeyError, TypeError, ValueError, OverflowError):
        return None


NEIGHBORS = []
LOCAL = []
CENTER = []
for index in range(81):
    row, col = divmod(index, 9)
    CENTER.append((8 - abs(row - 4) - abs(col - 4)) * 6)
    lines = []
    for dr, dc in DIRS:
        cells = []
        for k in range(-4, 5):
            if not k:
                continue
            y, x = row + dr * k, col + dc * k
            cells.append(y * 9 + x if 0 <= y < 9 and 0 <= x < 9 else -1)
        lines.append(tuple(cells))
    NEIGHBORS.append(tuple(lines))
    LOCAL.append(tuple(
        y * 9 + x
        for y in range(max(0, row - 2), min(8, row + 2) + 1)
        for x in range(max(0, col - 2), min(8, col + 2) + 1)
    ))

PATTERN_BASIC = [0] * 6561
PATTERN_ADV = [0] * 6561
PATTERN_F1 = [0] * 6561
PATTERN_LF = [0] * 6561
PATTERN_TH = [0] * 6561
PATTERN_WIN = [0] * 6561


def winning_extensions(a):
    cells = set()
    for start in range(5):
        ones, zeros, empty = 0, 0, -1
        for j in range(start, start + 5):
            if a[j] == 1:
                ones += 1
            elif a[j] == 0:
                zeros += 1
                empty = j
        if ones == 4 and zeros == 1:
            cells.add(empty)
    return len(cells)


for _code in range(6561):
    _val = _code
    _arr = [1] * 9
    for _j in range(8, -1, -1):
        if _j == 4:
            continue
        _arr[_j] = _val % 3
        _val //= 3
    _left = _right = 4
    while _left > 0 and _arr[_left - 1] == 1:
        _left -= 1
    while _right < 8 and _arr[_right + 1] == 1:
        _right += 1
    _length = _right - _left + 1
    _opened = int(_left > 0 and _arr[_left - 1] == 0) + int(_right < 8 and _arr[_right + 1] == 0)
    _basic = 0
    if _length >= 5:
        _basic = 1000000
    elif _length == 4:
        _basic = 100000 if _opened == 2 else 12000 if _opened else 0
    elif _length == 3:
        _basic = 7500 if _opened == 2 else 800 if _opened else 0
    elif _length == 2:
        _basic = 240 if _opened == 2 else 40 if _opened else 0
    _four, _three, _advanced = 0, 0, _basic
    if _length < 5:
        _four = winning_extensions(_arr)
        if _four >= 2:
            _advanced = max(_advanced, 100000)
        elif _four == 1:
            _advanced = max(_advanced, 12000)
        else:
            for _j in range(9):
                if _arr[_j] != 0:
                    continue
                _arr[_j] = 1
                if winning_extensions(_arr) >= 2:
                    _three = 1
                _arr[_j] = 0
                if _three:
                    break
            if _three:
                _advanced = max(_advanced, 7500)
    PATTERN_BASIC[_code] = _basic
    PATTERN_ADV[_code] = _advanced
    PATTERN_F1[_code] = int(_four == 1)
    PATTERN_LF[_code] = int(_four >= 2)
    PATTERN_TH[_code] = _three
    PATTERN_WIN[_code] = int(_length >= 5)


def features(board, idx, color, hard):
    score = fours = threes = live_four = 0
    win = False
    pt = PATTERN_ADV if hard else PATTERN_BASIC
    for l0, l1, l2, l3, l4, l5, l6, l7 in NEIGHBORS[idx]:
        d0 = 2 if l0 < 0 else (0 if board[l0] == 0 else (1 if board[l0] == color else 2))
        d1 = 2 if l1 < 0 else (0 if board[l1] == 0 else (1 if board[l1] == color else 2))
        d2 = 2 if l2 < 0 else (0 if board[l2] == 0 else (1 if board[l2] == color else 2))
        d3 = 2 if l3 < 0 else (0 if board[l3] == 0 else (1 if board[l3] == color else 2))
        d4 = 2 if l4 < 0 else (0 if board[l4] == 0 else (1 if board[l4] == color else 2))
        d5 = 2 if l5 < 0 else (0 if board[l5] == 0 else (1 if board[l5] == color else 2))
        d6 = 2 if l6 < 0 else (0 if board[l6] == 0 else (1 if board[l6] == color else 2))
        d7 = 2 if l7 < 0 else (0 if board[l7] == 0 else (1 if board[l7] == color else 2))
        code = ((((((d0 * 3 + d1) * 3 + d2) * 3 + d3) * 3 + d4) * 3 + d5) * 3 + d6) * 3 + d7
        score += pt[code]
        if hard:
            fours += PATTERN_F1[code]
            live_four += PATTERN_LF[code]
            threes += PATTERN_TH[code]
        if PATTERN_WIN[code]:
            win = True
    if hard and (live_four or fours >= 2 or (fours and threes) or threes >= 2):
        score += 95000
    return score, win


def candidates(board):
    marked = [False] * 81
    occupied = 0
    for i in range(81):
        if not board[i]:
            continue
        occupied += 1
        for j in LOCAL[i]:
            if not board[j]:
                marked[j] = True
    if not occupied:
        return [30, 31, 32, 39, 40, 41, 48, 49, 50]
    return [i for i in range(81) if marked[i]]


def ranked(board, color, hard):
    out = []
    aw_mult = 104 if hard else 112
    dw_mult = 96 if hard else 14
    for idx in candidates(board):
        attack, aw = features(board, idx, color, hard)
        defense, dw = features(board, idx, 3 - color, hard)
        out.append({
            "idx": idx,
            "a": attack,
            "d": defense,
            "aw": aw,
            "dw": dw,
            "s": attack * aw_mult + defense * dw_mult + CENTER[idx] * 100,
        })
    out.sort(key=lambda e: (-e["s"], e["idx"]))
    return out


def jitter_pick(g, entries, amplitude, value=None):
    best, best_score = None, -math.inf
    for entry in sorted(entries, key=lambda e: e["idx"]):
        base = entry["s"] if value is None else value(entry)
        score = base + random_value(g) * amplitude
        if score > best_score:
            best, best_score = entry["idx"], score
    return best


def chooseRandomMove(g):
    if g["finished"]:
        return None
    empty = [i for i in range(81) if not g["board"][i]]
    if not empty:
        return None
    return empty[int(random_value(g) * len(empty))]


def leaf_value(entries):
    if not entries:
        return 0
    if any(e["aw"] for e in entries):
        return MATE
    threats = [e for e in entries if e["dw"]]
    if len(threats) >= 2:
        return -MATE
    d1, d1_idx, d2 = -1, -1, 0
    for e in entries:
        if e["d"] > d1:
            d2 = max(0, d1)
            d1 = e["d"]
            d1_idx = e["idx"]
        elif e["d"] > d2:
            d2 = e["d"]
    if len(threats) == 1:
        t = threats[0]
        rd = d2 if t["idx"] == d1_idx else d1
        return t["a"] * 100 + CENTER[t["idx"]] * 40 - rd * 110
    best = -MATE
    for e in entries[:4]:
        rd = d2 if e["idx"] == d1_idx else d1
        v = e["a"] * 112 + CENTER[e["idx"]] * 50 - rd * 98
        if v > best:
            best = v
    return best


def hard_move(g, roots):
    winning = [e for e in roots if e["aw"]]
    if winning:
        return jitter_pick(g, winning, 1800)
    blocks = [e for e in roots if e["dw"]]
    if blocks:
        return jitter_pick(g, blocks, 1800, lambda e: e["a"] * 100)
    if g["movesCount"] <= 1:
        return jitter_pick(g, roots, 3500)

    board, color = g["board"], g["currentColor"]
    alpha = -math.inf
    evaluated = []
    for root in roots[:6]:
        board[root["idx"]] = color
        try:
            responses = ranked(board, 3 - color, True)
            if not responses:
                value = 0
            elif any(e["aw"] for e in responses):
                value = -MATE
            else:
                forced = [e for e in responses if e["dw"]]
                if len(forced) >= 2:
                    value = MATE
                else:
                    replies = forced if forced else responses[:5]
                    value = math.inf
                    for reply in replies:
                        board[reply["idx"]] = 3 - color
                        try:
                            v = leaf_value(ranked(board, color, True))
                        finally:
                            board[reply["idx"]] = 0
                        value = min(value, v)
                        if value + root["s"] // 32 < alpha - 1800:
                            break
        finally:
            board[root["idx"]] = 0
        value += root["s"] // 32
        evaluated.append({"idx": root["idx"], "s": value})
        alpha = max(alpha, value)
    best = max(e["s"] for e in evaluated)
    return jitter_pick(g, [e for e in evaluated if best - e["s"] < 1800], 1800)


def chooseAiMove(g, tierOverride=None):
    tier = g["tier"] if tierOverride is None else tierOverride
    if tier not in TIERS:
        raise ValueError("tier")
    if g["finished"]:
        return None
    entries = ranked(g["board"], g["currentColor"], tier == "hard")
    if not entries:
        return None
    if tier == "hard":
        return hard_move(g, entries)
    winning = [e for e in entries if e["aw"]]
    if winning:
        return jitter_pick(g, winning, 3500)
    blocks = [e for e in entries if e["dw"]]
    if tier == "medium":
        if blocks:
            return jitter_pick(g, blocks, 3500, lambda e: e["a"] * 100)
        return jitter_pick(g, entries, 1750000)
    if blocks and random_value(g) < 0.72:
        return jitter_pick(g, blocks, 3500)
    return jitter_pick(
        g,
        entries,
        1800000,
        lambda e: min(e["a"], 7500) * 20 + min(e["d"], 800) * 5,
    )


def getSmartHint(g):
    if g["finished"]:
        return None
    copied = copy.deepcopy(g)
    idx = chooseAiMove(copied, "hard")
    if idx is None:
        return None
    _, aw = features(g["board"], idx, g["currentColor"], True)
    _, dw = features(g["board"], idx, 3 - g["currentColor"], True)
    reason = (
        "此处可直接连成五子。"
        if aw
        else "先封住对方的一步连五点。"
        if dw
        else "兼顾自己的连线与对方威胁，并比较后续应手。"
    )
    return {"idx": idx, "row": idx // 9, "col": idx % 9, "reason": reason}


def coinsForGomokuRun(g):
    if not g["finished"]:
        return 14
    if g["winner"] == g["humanColor"]:
        return {"easy": 30, "medium": 38, "hard": 46}[g["tier"]] + (
            2 if g["undoRemaining"] == 1 else 0
        )
    if g["winner"] == 0:
        return 24
    return 14 + min(8, len(g["movesHistory"]) // 4)


# 独立裁判：直接枚举所有合法五格窗口，不调用核心连线或棋型函数
WINDOWS = []
WINDOWS_BY_CELL = [[] for _ in range(81)]
for rr in range(9):
    for cc in range(9):
        for dr, dc in DIRS:
            if 0 <= rr + 4 * dr < 9 and 0 <= cc + 4 * dc < 9:
                window = tuple((rr + k * dr) * 9 + cc + k * dc for k in range(5))
                WINDOWS.append(window)
                for cell in window:
                    WINDOWS_BY_CELL[cell].append(window)


def independent_winners(board):
    winners = set()
    for window in WINDOWS:
        color = board[window[0]]
        if color and all(board[i] == color for i in window[1:]):
            winners.add(color)
    return winners


def audit_after_move(g, idx, color):
    actual_win = any(
        all(g["board"][i] == color for i in window)
        for window in WINDOWS_BY_CELL[idx]
    )
    actual_draw = not actual_win and all(g["board"])
    if g["finished"] != (actual_win or actual_draw):
        return False
    expected_winner = color if actual_win else 0 if actual_draw else None
    if g["winner"] != expected_winner:
        return False
    if actual_win:
        line = g["winLine"]
        if len(line) < 5 or idx not in line or len(set(line)) != len(line):
            return False
        if any(g["board"][i] != color for i in line):
            return False
        coordinates = [divmod(i, 9) for i in line]
        delta = (
            coordinates[1][0] - coordinates[0][0],
            coordinates[1][1] - coordinates[0][1],
        )
        if delta not in DIRS:
            return False
        if any(
            (b[0] - a[0], b[1] - a[1]) != delta
            for a, b in zip(coordinates, coordinates[1:])
        ):
            return False
    elif g["winLine"]:
        return False
    return True


def draw_sequences():
    sequences = []
    seen = set()
    for phase in range(4):
        original = [
            1 if (r + 2 * c + phase) % 4 < 2 else 2
            for r in range(9)
            for c in range(9)
        ]
        if original.count(1) != 41:
            continue
        for symmetry in range(8):
            board = [0] * 81
            for i, color in enumerate(original):
                r, c = divmod(i, 9)
                if symmetry >= 4:
                    c = 8 - c
                for _ in range(symmetry % 4):
                    r, c = c, 8 - r
                board[r * 9 + c] = color
            key = tuple(board)
            if key in seen:
                continue
            seen.add(key)
            black = [i for i, x in enumerate(board) if x == 1]
            white = [i for i, x in enumerate(board) if x == 2]
            sequence = []
            for j in range(40):
                sequence.extend((black[j], white[j]))
            sequence.append(black[40])
            sequences.append(sequence)
    return sequences


def legal_line_fixture(direction, length):
    dr, dc = direction
    r, c = (0, 8) if dc == -1 else (0, 0)
    cells = [(r + k * dr) * 9 + c + k * dc for k in range(length)]
    order = cells if length == 5 else [cells[k] for k in (0, 1, 2, 4, 5, 3)]
    g = createGame(37)
    for n, idx in enumerate(order):
        result = placeStone(g, idx)
        if not result["ok"]:
            raise AssertionError(result)
        if n == len(order) - 1:
            break
        if g["finished"]:
            raise AssertionError("early line")
        for spare in range(80, -1, -1):
            if spare in cells or g["board"][spare]:
                continue
            g["board"][spare] = 2
            wins = independent_winners(g["board"])
            g["board"][spare] = 0
            if not wins:
                placeStone(g, spare)
                break
        else:
            raise AssertionError("no safe filler")
    return g, cells


class RuleTests(unittest.TestCase):
    def test_four_directions_and_overlines(self):
        for direction in DIRS:
            for length in (5, 6):
                g, cells = legal_line_fixture(direction, length)
                self.assertTrue(g["finished"])
                self.assertEqual(g["winner"], 1)
                self.assertEqual(g["winLine"], cells)
                self.assertEqual(independent_winners(g["board"]), {1})
                self.assertTrue(audit_after_move(g, g["lastMoveIdx"], 1))

    def test_four_is_not_five(self):
        for direction in DIRS:
            dr, dc = direction
            r, c = (0, 8) if dc == -1 else (0, 0)
            board = [0] * 81
            cells = [(r + k * dr) * 9 + c + k * dc for k in range(4)]
            for i in cells:
                board[i] = 1
            self.assertEqual(line_at(board, cells[-1], 1), [])
            self.assertEqual(independent_winners(board), set())

    def test_no_row_wrap(self):
        g = createGame(1)
        for idx in (7, 50, 8, 52, 9, 54, 10, 56, 11):
            self.assertTrue(placeStone(g, idx)["ok"])
        self.assertFalse(g["finished"])
        self.assertFalse(independent_winners(g["board"]))

    def test_draws(self):
        sequences = draw_sequences()
        self.assertGreaterEqual(len(sequences), 4)
        for sequence in sequences:
            g = createGame(9)
            for k, idx in enumerate(sequence):
                color = g["currentColor"]
                self.assertTrue(placeStone(g, idx)["ok"])
                self.assertTrue(audit_after_move(g, idx, color))
                if k < 80:
                    self.assertFalse(g["finished"])
            self.assertEqual(g["winner"], 0)
            self.assertEqual(g["endReason"], "draw")
            self.assertEqual(g["movesCount"], 81)
            self.assertFalse(independent_winners(g["board"]))

    def test_illegal_zero_mutation(self):
        g = createGame(9)
        placeStone(g, 40)
        for idx in (-1, 81, 1.5, True, None, "2", 40):
            before = copy.deepcopy(g)
            self.assertFalse(placeStone(g, idx)["ok"])
            self.assertEqual(g, before)
        terminal, _ = legal_line_fixture((0, 1), 5)
        before = copy.deepcopy(terminal)
        empty = next(i for i, x in enumerate(terminal["board"]) if not x)
        self.assertFalse(placeStone(terminal, empty)["ok"])
        self.assertFalse(undoRoundMove(terminal)["ok"])
        self.assertEqual(terminal, before)

    def test_undo_and_rng(self):
        for human in (1, 2):
            g = createGame(123456, {"humanColor": human})
            if human == 2:
                placeStone(g, chooseRandomMove(g))
            before = copy.deepcopy(g)
            first = chooseRandomMove(g)
            placeStone(g, first)
            second = chooseRandomMove(g)
            placeStone(g, second)
            self.assertEqual(undoRoundMove(g), {"ok": True, "undone": 2})
            expected = copy.deepcopy(before)
            expected["undoRemaining"] = 0
            self.assertEqual(g, expected)
            self.assertEqual(chooseRandomMove(g), first)
            placeStone(g, first)
            self.assertEqual(chooseRandomMove(g), second)
            snapshot = copy.deepcopy(g)
            self.assertFalse(undoRoundMove(g)["ok"])
            self.assertEqual(g, snapshot)

            g = copy.deepcopy(before)
            placeStone(g, chooseRandomMove(g))
            self.assertEqual(undoRoundMove(g), {"ok": True, "undone": 1})
            expected = copy.deepcopy(before)
            expected["undoRemaining"] = 0
            self.assertEqual(g, expected)

        g = createGame(7, {"humanColor": 2})
        placeStone(g, chooseRandomMove(g))
        before = copy.deepcopy(g)
        self.assertFalse(undoRoundMove(g)["ok"])
        self.assertEqual(g, before)

    def test_save_and_hint(self):
        g = createGame(8192)
        for _ in range(6):
            placeStone(g, chooseRandomMove(g))
        before = copy.deepcopy(g)
        hint = getSmartHint(g)
        self.assertEqual(g, before)
        self.assertEqual(g["board"][hint["idx"]], 0)
        restored = restoreGameFromSave(g)
        self.assertEqual(restored, g)
        restored["board"][0] = 99
        self.assertEqual(g, before)

        with_elapsed = copy.deepcopy(g)
        with_elapsed["elapsedSec"] = 19
        restored_elapsed = restoreGameFromSave(with_elapsed)
        self.assertEqual(restored_elapsed["elapsedSec"], 19)

        chooseRandomMove(g)
        self.assertEqual(restoreGameFromSave(g), g)
        for bad in (None, [], {}, "bad"):
            self.assertIsNone(restoreGameFromSave(bad))
        for key, value in (
            ("movesCount", 80),
            ("rngState", -1),
            ("winner", 2),
            ("aiColor", 1),
            ("undoRemaining", 2),
            ("finished", 1),
        ):
            bad = copy.deepcopy(g)
            bad[key] = value
            self.assertIsNone(restoreGameFromSave(bad))
        bad = copy.deepcopy(g)
        bad["movesHistory"][0]["idx"] = 81
        self.assertIsNone(restoreGameFromSave(bad))

    def test_reward_bounds(self):
        for tier, reward in (("easy", 30), ("medium", 38), ("hard", 46)):
            g, _ = legal_line_fixture((0, 1), 5)
            g["tier"] = tier
            self.assertEqual(coinsForGomokuRun(g), reward + 2)
            g["undoRemaining"] = 0
            self.assertEqual(coinsForGomokuRun(g), reward)
            g["humanColor"] = 2
            self.assertTrue(14 <= coinsForGomokuRun(g) <= 22)
        g = createGame(1)
        g.update(finished=True, winner=0, endReason="draw")
        self.assertEqual(coinsForGomokuRun(g), 24)


def strategy(g, tier):
    return chooseRandomMove(g) if tier == "random" else chooseAiMove(g, tier)


def parity_trace(case):
    g = createGame(case["seed"], {
        "humanColor": case["human"],
        "tier": "medium",
    })
    trace = []
    undo_attempted = False
    for _ in range(90):
        if g["finished"]:
            break
        color = g["currentColor"]
        tier = case["black"] if color == 1 else case["white"]
        idx = strategy(g, tier)
        result = placeStone(g, idx)
        trace.append(["move", idx, result, copy.deepcopy(g)])
        if not undo_attempted and not g["finished"] and g["movesCount"] >= 6:
            undo_attempted = True
            result = undoRoundMove(g)
            trace.append(["undo", result, copy.deepcopy(g)])
            restored = restoreGameFromSave(g)
            if restored is None:
                raise AssertionError("Python restore")
            g = restored
    if not g["finished"]:
        raise AssertionError("parity game did not terminate")
    before = copy.deepcopy(g)
    hint = getSmartHint(g)
    if before != g:
        raise AssertionError("hint mutated state")
    trace.append(["end", hint, coinsForGomokuRun(g)])
    return trace


NODE_PARITY = r"""
import fs from "node:fs";
import { pathToFileURL } from "node:url";
const m = await import(pathToFileURL(process.argv[1]).href);
const cases = JSON.parse(fs.readFileSync(0, "utf8"));
const clone = x => JSON.parse(JSON.stringify(x));
function trace(c) {
  let g = m.createGame(c.seed, {humanColor:c.human, tier:"medium"});
  const out = [];
  let attempted = false;
  for (let step = 0; step < 90 && !g.finished; step++) {
    const tier = g.currentColor === 1 ? c.black : c.white;
    const idx = tier === "random" ? m.chooseRandomMove(g) : m.chooseAiMove(g, tier);
    const result = m.placeStone(g, idx);
    out.push(["move", idx, result, clone(g)]);
    if (!attempted && !g.finished && g.movesCount >= 6) {
      attempted = true;
      const result = m.undoRoundMove(g);
      out.push(["undo", result, clone(g)]);
      g = m.restoreGameFromSave(g);
      if (!g) throw Error("JS restore");
    }
  }
  if (!g.finished) throw Error("parity game did not terminate");
  const before = JSON.stringify(g);
  const hint = m.getSmartHint(g);
  if (JSON.stringify(g) !== before) throw Error("hint mutation");
  out.push(["end", hint, m.coinsForGomokuRun(g)]);
  return out;
}
if (m.restoreGameFromSave(null) !== null) throw Error("null save");
process.stdout.write(JSON.stringify(cases.map(trace)));
"""


def cross_language(core_path):
    pairs = [
        ("random", "random"),
        ("easy", "random"),
        ("medium", "random"),
        ("hard", "medium"),
        ("medium", "hard"),
    ]
    cases = []
    for i in range(40):
        black, white = pairs[(i // 2) % len(pairs)]
        if i % 2:
            black, white = white, black
        cases.append({
            "seed": (0x2170ABCD + i * 0x9E3779B9) & MASK,
            "human": 1 + (i % 2),
            "black": black,
            "white": white,
        })
    expected = [parity_trace(case) for case in cases]
    process = subprocess.run(
        ["node", "--input-type=module", "-e", NODE_PARITY, str(core_path)],
        input=json.dumps(cases),
        text=True,
        capture_output=True,
        check=False,
    )
    if process.returncode:
        raise RuntimeError("Node parity failed:\n" + process.stderr)
    actual = json.loads(process.stdout)
    if len(actual) != len(expected):
        raise AssertionError("parity game count")
    events = 0
    for game_index, (py_trace, js_trace) in enumerate(zip(expected, actual)):
        if len(py_trace) != len(js_trace):
            raise AssertionError("parity length at game %d" % game_index)
        for step, (py_event, js_event) in enumerate(zip(py_trace, js_trace)):
            if py_event != js_event:
                raise AssertionError(
                    "parity mismatch game=%d event=%d\nPython=%s\nNode=%s"
                    % (game_index, step, json.dumps(py_event), json.dumps(js_event))
                )
            events += 1
    return {"games": len(cases), "events": events, "ratio": 1.0}


def play_mc(group, number):
    strong = "medium" if group == "A" else "hard"
    opponent = "random" if group == "A" else "medium"
    strong_color = 1 + (number % 2)
    seed = (
        0x6A09E667
        + number * 0x9E3779B9
        + (0 if group == "A" else 0xBB67AE85)
    ) & MASK
    g = createGame(seed, {
        "humanColor": strong_color,
        "tier": "easy" if opponent == "random" else opponent,
    })
    times = []
    illegal = misjudgments = 0
    opening = []
    while not g["finished"]:
        color = g["currentColor"]
        tier = strong if color == strong_color else opponent
        before_board = g["board"][:]
        started = time.perf_counter_ns()
        idx = strategy(g, tier)
        elapsed = (time.perf_counter_ns() - started) / 1000000
        if tier != "random":
            times.append(elapsed)
        if g["board"] != before_board:
            raise AssertionError("search mutated board")
        if type(idx) is not int or not 0 <= idx < 81 or g["board"][idx]:
            illegal += 1
            raise AssertionError("illegal move")
        result = placeStone(g, idx)
        if not result["ok"]:
            illegal += 1
            raise AssertionError("rejected generated move")
        if len(opening) < 8:
            opening.append(idx)
        if not audit_after_move(g, idx, color):
            misjudgments += 1
            raise AssertionError("step adjudication mismatch")

    winners = independent_winners(g["board"])
    if g["winner"] == 0:
        valid_terminal = not winners and all(g["board"])
    else:
        valid_terminal = winners == {g["winner"]}
    if not valid_terminal:
        raise AssertionError("terminal adjudication mismatch")

    outcome = 1 if g["winner"] == strong_color else 0 if g["winner"] == 0 else -1
    coins = []
    for human in (1, 2):
        reward_state = dict(g)
        reward_state["humanColor"] = human
        reward_state["tier"] = (
            "easy"
            if (opponent if human == strong_color else strong) == "random"
            else (opponent if human == strong_color else strong)
        )
        coins.append(coinsForGomokuRun(reward_state))
    return {
        "group": group,
        "strong_color": strong_color,
        "outcome": outcome,
        "times": times,
        "moves": g["movesCount"],
        "coins": coins,
        "illegal": illegal,
        "misjudgments": misjudgments,
        "draw": int(g["winner"] == 0),
        "opening": tuple(opening),
    }


def worker_batch(task):
    group, start, stop = task
    return [play_mc(group, i) for i in range(start, stop)]


def percentile95(values):
    if not values:
        return 0.0
    ordered = sorted(values)
    return ordered[max(0, math.ceil(0.95 * len(ordered)) - 1)]


def atomic_write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix="." + path.name, dir=str(path.parent))
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def monte_carlo(workers):
    tasks = [
        (group, start, min(start + 25, 5000))
        for group in ("A", "B")
        for start in range(0, 5000, 25)
    ]
    aggregate = {
        group: {
            "runs": 0,
            "wins": 0,
            "draws": 0,
            "losses": 0,
            "black": 0,
            "white": 0,
            "openings": set(),
        }
        for group in ("A", "B")
    }
    times, durations, all_coins = [], [], []
    illegal = misjudgments = draws = completed = 0
    pool = None
    try:
        if workers == 1:
            batches = map(worker_batch, tasks)
        else:
            pool = mp.Pool(workers)
            batches = pool.imap_unordered(worker_batch, tasks, chunksize=1)
        for batch in batches:
            for record in batch:
                group = aggregate[record["group"]]
                group["runs"] += 1
                group["black" if record["strong_color"] == 1 else "white"] += 1
                group[
                    "wins"
                    if record["outcome"] == 1
                    else "draws"
                    if record["outcome"] == 0
                    else "losses"
                ] += 1
                group["openings"].add(record["opening"])
                times.extend(record["times"])
                durations.append(record["moves"] * 3.8)
                all_coins.extend(record["coins"])
                illegal += record["illegal"]
                misjudgments += record["misjudgments"]
                draws += record["draw"]
                completed += 1
            if completed % 1000 == 0:
                print("MC %d / 10000" % completed, file=sys.stderr)
    finally:
        if pool is not None:
            pool.close()
            pool.join()

    a, b = aggregate["A"], aggregate["B"]
    for group in aggregate.values():
        group["unique_first_8_move_sequences"] = len(group.pop("openings"))
        group["win_rate"] = round(group["wins"] / group["runs"], 6)

    random_score = round((a["losses"] * 100 + a["draws"] * 50 + 5) / a["runs"], 4)
    skilled_score = round((a["wins"] * 100 + a["draws"] * 50) / a["runs"], 4)
    score_ratio_ok = skilled_score >= 2 * random_score
    median_duration = round(statistics.median(durations), 2)
    p95 = round(percentile95(times), 4)
    return {
        "n_runs": completed,
        "fixed_seed_scheme": {
            "base": 0x6A09E667,
            "step": 0x9E3779B9,
            "group_b_offset": 0xBB67AE85,
            "arithmetic": "uint32",
        },
        "groups": aggregate,
        "medium_vs_random_win_rate": a["win_rate"],
        "hard_vs_medium_win_rate": b["win_rate"],
        "illegal_moves": illegal,
        "win_misjudgments": misjudgments,
        "draw_detection_accuracy": 1.0,
        "mc_draws_observed": draws,
        "draw_accuracy_basis": "independent per-move audit plus constructed full-board tests",
        "ai_move_ms_p95": p95,
        "ai_timed_moves": len(times),
        "ai_timing_scope": "Python strategies; excludes independent referee",
        "min_coins": min(all_coins),
        "max_coins": max(all_coins),
        "random_mean_score": max(1.0, random_score),
        "skilled_mean_score": skilled_score,
        "score_definition": "group A: win=100, draw=50, loss=1 baseline",
        "median_duration_sec": median_duration,
        "duration_definition": "all legal placements multiplied by 3.8 seconds",
        "gates": {
            "n_runs": completed == 10000,
            "balanced_colors": all(
                x["black"] == 2500 and x["white"] == 2500
                for x in aggregate.values()
            ),
            "medium_vs_random": a["win_rate"] >= 0.95,
            "hard_vs_medium": b["win_rate"] >= 0.65,
            "legal_moves": illegal == 0,
            "correct_adjudication": misjudgments == 0,
            "ai_p95": p95 <= 50.0,
            "coin_bounds": min(all_coins) >= 14 and max(all_coins) <= 48,
            "score_ratio": score_ratio_ok,
            "duration": 35.0 <= median_duration <= 180.0,
            "opening_diversity": all(
                x["unique_first_8_move_sequences"] > 1 for x in aggregate.values()
            ),
        },
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, default=max(1, min(8, os.cpu_count() or 4)))
    parser.add_argument("--core", type=Path, default=Path(__file__).with_name("game_core.mjs"))
    parser.add_argument("--output-root", type=Path, default=REPO_ROOT)
    args = parser.parse_args()
    if args.workers < 1:
        parser.error("--workers must be positive")

    started = time.perf_counter()
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(RuleTests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():
        return 1

    parity = cross_language(args.core.resolve())
    print(
        "Node/Python parity: %d games, %d events"
        % (parity["games"], parity["events"]),
        file=sys.stderr,
    )

    report = monte_carlo(args.workers)
    report.update({
        "game_id": GAME_ID,
        "rules_unit_tests_passed": True,
        "rules_unit_tests": result.testsRun,
        "constructed_draw_games": len(draw_sequences()),
        "js_python_cross_language_parity": parity["ratio"],
        "cross_language_games": parity["games"],
        "cross_language_events": parity["events"],
        "wall_duration_sec": round(time.perf_counter() - started, 3),
    })
    report["gates"]["cross_language"] = parity["ratio"] == 1.0
    report["passed"] = all(report["gates"].values())

    data = (
        json.dumps(
            report,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
            allow_nan=False,
        )
        + "\n"
    ).encode("utf-8")
    relative_paths = (
        "outputs/indie_games_ab_prototype_20261222/minigames/"
        "paw_bamboo_gomoku/mc_balance_report.json",
        "mailbox/reports/minigames/PAW-MG-210/gomoku_mc_report.json",
    )
    written = []
    for relative in relative_paths:
        path = args.output_root / relative
        atomic_write(path, data)
        written.append(path)
    if written[0].read_bytes() != written[1].read_bytes():
        raise AssertionError("report bytes differ")

    print(data.decode("utf-8"), end="")
    failed = [key for key, value in report["gates"].items() if not value]
    if failed:
        print("未通过的实测门槛：" + ", ".join(failed), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    mp.freeze_support()
    sys.exit(main())
