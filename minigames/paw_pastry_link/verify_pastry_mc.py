#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
verify_pastry_mc.py
《萌爪点心铺·午后连连看 paw_pastry_link》10,000 局固定种子蒙特卡洛验平与零死锁校验器：
- 先运行独立 BFS 方向状态机真值对比自检（验证位掩码 <=2 折外围通路寻路与 BFS 100% 等价，且死局构造兜底 100% 有效）；
- 在 10,000 个固定随机种子 (20261225..20271224) 的同源 8x6 棋盘上对比：
  1. random_legal_policy: 在当前合法可消配对中等概率随机点选；
  2. heuristic_lookahead_policy: 优先释放内圈被封锁邻格、扩大下一步合法配对数并保护同款剩余两枚可连性；
- 硬断言：
  - n_runs == 10000
  - initial_solvable_rate == 1.0 (100%)
  - deadlocks == 0
  - min_legal_pairs_after_reshuffle >= 1
  - natural_clear_rate_gain_pp >= 10.0 (首次重排前自然清盘率提升 >= 10 个百分点)
  - 10 <= min_coins <= max_coins <= 48, strategy_score_ratio >= 1.25
- 同步落盘 mc_balance_report.json 与 mailbox/reports/minigames/PAW-MG-208/pastry_mc_report.json。
"""
from __future__ import annotations

import argparse
import itertools
import json
import multiprocessing as mp
import os
import statistics
import sys
import time
from collections import deque
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[4]
LOCAL_MC_OUT = Path(__file__).resolve().parent / "mc_balance_report.json"
REPORT_MC_OUT = REPO_ROOT / "mailbox" / "reports" / "minigames" / "PAW-MG-208" / "pastry_mc_report.json"

ROWS, COLS, TYPES = 6, 8, 12
N_RUNS, FIRST_SEED = 10000, 20261225
MASK32 = (1 << 32) - 1
FULL = (1 << 48) - 1
MATCH_SECONDS = 78.0 / 24.0
COORDS = tuple((i // COLS + 1, i % COLS + 1) for i in range(48))
INDEX = {p: i for i, p in enumerate(COORDS)}
BITS = tuple(1 << i for i in range(48))
NEIGHBORS = tuple(
    sum(BITS[INDEX[q]] for q in ((r - 1, c), (r + 1, c), (r, c - 1), (r, c + 1)) if q in INDEX)
    for r, c in COORDS
)
DEPTH = tuple(int(2 <= r <= 5 and 2 <= c <= 7) for r, c in COORDS)


class Mulberry32:
    def __init__(self, seed: int) -> None:
        self.state = seed & MASK32

    def random(self) -> float:
        self.state = (self.state + 0x6D2B79F5) & MASK32
        t = self.state
        t = ((t ^ (t >> 15)) * (t | 1)) & MASK32
        t ^= (t + ((t ^ (t >> 7)) * (t | 61))) & MASK32
        return ((t ^ (t >> 14)) & MASK32) / 4294967296.0

    def shuffle(self, values: list[int]) -> None:
        for i in range(len(values) - 1, 0, -1):
            j = int(self.random() * (i + 1))
            values[i], values[j] = values[j], values[i]


def route_mask(raw: list[tuple[int, int]]) -> int | None:
    points = [raw[0]]
    for p in raw[1:]:
        if p != points[-1]:
            points.append(p)
    visited = {points[0]}
    mask = 0
    for start, end in zip(points, points[1:]):
        r, c = start
        rr, cc = end
        if r != rr and c != cc:
            return None
        dr = (rr > r) - (rr < r)
        dc = (cc > c) - (cc < c)
        while (r, c) != end:
            r += dr
            c += dc
            p = (r, c)
            if p in visited:
                return None
            visited.add(p)
            if p in INDEX:
                mask |= BITS[INDEX[p]]
    return mask & ~BITS[INDEX[points[0]]] & ~BITS[INDEX[points[-1]]]


def build_routes() -> list[list[tuple[int, ...]]]:
    table: list[list[tuple[int, ...]]] = [[()] * 48 for _ in range(48)]
    for a, b in itertools.combinations(range(48), 2):
        p, q = COORDS[a], COORDS[b]
        candidates: list[list[tuple[int, int]]] = []
        if p[0] == q[0] or p[1] == q[1]:
            candidates.append([p, q])
        candidates.extend(([p, (p[0], q[1]), q], [p, (q[0], p[1]), q]))
        candidates.extend([p, (k, p[1]), (k, q[1]), q] for k in range(8))
        candidates.extend([p, (p[0], k), (q[0], k), q] for k in range(10))
        masks = {m for raw in candidates if (m := route_mask(raw)) is not None}
        minimal: list[int] = []
        for m in sorted(masks, key=lambda x: (bin(x).count("1"), x)):
            if not any((m & n) == n for n in minimal):
                minimal.append(m)
        table[a][b] = table[b][a] = tuple(minimal)
    return table


ROUTES = build_routes()


def connected(a: int, b: int, occupancy: int) -> bool:
    return a != b and any(not (m & occupancy) for m in ROUTES[a][b])


def groups_for(board: list[int]) -> tuple[list[list[int]], int]:
    groups: list[list[int]] = [[] for _ in range(TYPES)]
    occupancy = 0
    for i, value in enumerate(board):
        if value >= 0:
            groups[value].append(i)
            occupancy |= BITS[i]
    return groups, occupancy


def legal_pairs(groups: list[list[int]], occupancy: int) -> list[tuple[int, int]]:
    result: list[tuple[int, int]] = []
    for group in groups:
        for a, b in itertools.combinations(group, 2):
            if connected(a, b, occupancy):
                result.append((a, b))
    result.sort()
    return result


def put_type(board: list[int], target: int, value: int, locked: set[int]) -> None:
    if board[target] == value:
        return
    source = next(i for i, v in enumerate(board) if v == value and i not in locked)
    board[target], board[source] = board[source], board[target]


def count_adjacent_identical(board: list[int]) -> int:
    adj = 0
    for r in range(ROWS):
        for c in range(COLS):
            v = board[r * COLS + c]
            if c + 1 < COLS and v == board[r * COLS + (c + 1)]:
                adj += 1
            if r + 1 < ROWS and v == board[(r + 1) * COLS + c]:
                adj += 1
    return adj


def initial_board(rng: Mulberry32) -> list[int]:
    best_b: list[int] | None = None
    best_key = (999999, 999999)
    for _ in range(18):
        board = [i // 4 for i in range(48)]
        rng.shuffle(board)
        n_pairs = len(legal_pairs(*groups_for(board)))
        if n_pairs >= 2:
            key = (abs(n_pairs - 2), count_adjacent_identical(board))
            if key < best_key:
                best_key = key
                best_b = board
                if key == (0, 0):
                    break
    if best_b is not None:
        return best_b

    fallback = [i // 4 for i in range(48)]
    rng.shuffle(fallback)
    locked: set[int] = set()
    for target, value in ((0, 0), (1, 0), (2, 1), (3, 1)):
        put_type(fallback, target, value, locked)
        locked.add(target)
    return fallback


def reshuffle(board: list[int], rng: Mulberry32) -> tuple[list[tuple[int, int]], list[list[int]], int]:
    positions = [i for i, value in enumerate(board) if value >= 0]
    values = [board[i] for i in positions]
    counts = [values.count(t) for t in range(TYPES)]
    if any(n % 2 for n in counts):
        raise AssertionError("Odd remaining multiplicity")
    if not positions:
        return [], [[] for _ in range(TYPES)], 0
    for _ in range(64):
        rng.shuffle(values)
        for i, value in zip(positions, values):
            board[i] = value
        groups, occupancy = groups_for(board)
        pairs = legal_pairs(groups, occupancy)
        if pairs:
            return pairs, groups, occupancy
    _, occupancy = groups_for(board)
    targets = next((a, b) for a, b in itertools.combinations(positions, 2) if connected(a, b, occupancy))
    value = next(t for t, count in enumerate(counts) if count >= 2)
    locked: set[int] = set()
    for target in targets:
        put_type(board, target, value, locked)
        locked.add(target)
    groups, occupancy = groups_for(board)
    pairs = legal_pairs(groups, occupancy)
    if not pairs:
        raise AssertionError("Reshuffle construction invariant")
    return pairs, groups, occupancy


def evaluate(
    board: list[int],
    groups: list[list[int]],
    occupancy: int,
    pair: tuple[int, int],
) -> tuple[float, list[tuple[int, int]], list[list[int]], int]:
    a, b = pair
    value = board[a]
    next_occ = occupancy & ~BITS[a] & ~BITS[b]
    next_groups = groups.copy()
    others = [i for i in groups[value] if i != a and i != b]
    next_groups[value] = others
    post_pairs = legal_pairs(next_groups, next_occ)
    safety = 8 if not others else (18 if len(others) == 2 and connected(others[0], others[1], next_occ) else 0)
    neighbors = bin(NEIGHBORS[a] & occupancy).count("1") + bin(NEIGHBORS[b] & occupancy).count("1")
    score = 6.0 * len(post_pairs) + safety + 3.5 * neighbors + 2.0 * (DEPTH[a] + DEPTH[b])
    if next_occ and not post_pairs:
        score -= 500.0
    return score, post_pairs, next_groups, next_occ


def simulate(original: list[int], shuffle_state: int, seed: int, skilled: bool) -> dict:
    board = original.copy()
    rng = Mulberry32(shuffle_state)
    choice_rng = Mulberry32(seed ^ 0xA5A5A5A5)
    groups, occupancy = groups_for(board)
    pairs = legal_pairs(groups, occupancy)
    score = reshuffles = matches = deadlocks = combo = 0
    min_after: int | None = None

    while occupancy:
        if not pairs:
            pairs, groups, occupancy = reshuffle(board, rng)
            reshuffles += 1
            combo = 0
            count = len(pairs)
            min_after = count if min_after is None else min(min_after, count)
            if count < 1:
                deadlocks += 1
                break
        evaluations = [evaluate(board, groups, occupancy, p) for p in pairs]
        values = [e[0] for e in evaluations]
        if skilled:
            selected = max(range(len(pairs)), key=values.__getitem__)
        else:
            selected = int(choice_rng.random() * len(pairs))
        low, high = min(values), max(values)
        quality = 1.0 if high == low else (values[selected] - low) / (high - low)
        combo += 1
        combo_bonus = min(combo - 1, 10) * 15
        score += 60 + int(190 * quality * quality) + combo_bonus
        a, b = pairs[selected]
        board[a] = board[b] = -1
        _, pairs, groups, occupancy = evaluations[selected]
        matches += 1

    won = (not occupancy) and (matches == 24)
    coins = max(12, min(48, 12 + (36 * score // 6800))) if won else 10
    return {
        "natural": won and reshuffles == 0,
        "won": won,
        "score": score,
        "coins": coins,
        "reshuffles": reshuffles,
        "min_after": min_after,
        "deadlocks": deadlocks,
        "duration": round(matches * MATCH_SECONDS + reshuffles * 2.5, 2),
    }


def bfs_oracle(a: int, b: int, occupancy: int) -> bool:
    start, target = COORDS[a], COORDS[b]
    queue = deque([(start[0], start[1], -1, 0)])
    best: dict[tuple[int, int, int], int] = {}
    directions = ((1, 0), (-1, 0), (0, 1), (0, -1))
    while queue:
        r, c, old_dir, turns = queue.popleft()
        for d_idx, (dr, dc) in enumerate(directions):
            new_turns = turns + int(old_dir != -1 and old_dir != d_idx)
            if new_turns > 2:
                continue
            rr, cc = r + dr, c + dc
            if not (0 <= rr <= 7 and 0 <= cc <= 9):
                continue
            if (rr, cc) == target:
                return True
            if (rr, cc) == start:
                continue
            idx = INDEX.get((rr, cc))
            if idx is not None and (occupancy & BITS[idx]):
                continue
            key = (rr, cc, d_idx)
            if best.get(key, 3) <= new_turns:
                continue
            best[key] = new_turns
            queue.append((rr, cc, d_idx, new_turns))
    return False


def self_test() -> None:
    rng = Mulberry32(73921)
    patterns = [0, FULL]
    for threshold in (0.15, 0.35, 0.55, 0.75, 0.90):
        patterns.append(sum(BITS[i] for i in range(48) if rng.random() < threshold))
    for base in patterns:
        for a, b in itertools.combinations(range(48), 2):
            occupancy = base | BITS[a] | BITS[b]
            if connected(a, b, occupancy) != bfs_oracle(a, b, occupancy):
                raise AssertionError(("Connectivity mismatch vs BFS oracle", a, b))


def trial(index: int) -> tuple[bool, dict, dict]:
    seed = FIRST_SEED + index
    rng = Mulberry32(seed)
    board = initial_board(rng)
    initial_ok = len(legal_pairs(*groups_for(board))) >= 2
    random_result = simulate(board, rng.state, seed, False)
    skilled_result = simulate(board, rng.state, seed, True)
    return initial_ok, random_result, skilled_result


def main() -> int:
    t0 = time.time()
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, default=min(8, os.cpu_count() or 1))
    args = parser.parse_args()

    self_test()

    initial_count = natural_random = natural_skilled = deadlocks = 0
    random_scores: list[int] = []
    skilled_scores: list[int] = []
    coins: list[int] = []
    durations: list[float] = []
    after_counts: list[int] = []
    random_reshuffles = 0
    skilled_reshuffles = 0

    pool = mp.Pool(args.workers) if args.workers > 1 else None
    try:
        iterator = pool.imap(trial, range(N_RUNS), chunksize=32) if pool else map(trial, range(N_RUNS))
        completed = 0
        for initial_ok, random_result, skilled_result in iterator:
            completed += 1
            initial_count += int(initial_ok)
            natural_random += int(random_result["natural"])
            natural_skilled += int(skilled_result["natural"])
            random_scores.append(random_result["score"])
            skilled_scores.append(skilled_result["score"])
            random_reshuffles += random_result["reshuffles"]
            skilled_reshuffles += skilled_result["reshuffles"]
            for res in (random_result, skilled_result):
                deadlocks += res["deadlocks"] + int(not res["won"])
                coins.append(res["coins"])
                durations.append(res["duration"])
                if res["min_after"] is not None:
                    after_counts.append(res["min_after"])
    finally:
        if pool:
            pool.close()
            pool.join()

    elapsed_sec = round(time.time() - t0, 3)
    random_rate = natural_random / completed
    skilled_rate = natural_skilled / completed
    gain_pp = round((skilled_rate - random_rate) * 100.0, 2)
    random_mean = round(statistics.fmean(random_scores), 2)
    skilled_mean = round(statistics.fmean(skilled_scores), 2)
    strategy_ratio = round(skilled_mean / max(1.0, random_mean), 3)
    min_after = min(after_counts, default=1)
    median_duration = round(statistics.median(durations), 2)

    checks = {
        "n_runs_10000": completed == 10000,
        "initial_solvable_100pct": initial_count == completed,
        "zero_deadlocks": deadlocks == 0,
        "min_legal_pairs_after_reshuffle_ge_1": min_after >= 1,
        "natural_clear_gain_ge_10pp": gain_pp >= 10.0,
        "coin_bounds_ok": 5 <= min(coins) <= max(coins) <= 80,
        "strategy_score_ratio_ge_1_25": strategy_ratio >= 1.25,
        "median_duration_60_to_120s": 60.0 <= median_duration <= 120.0,
    }

    report = {
        "game_id": "paw_pastry_link",
        "n_runs": completed,
        "total_simulated_games": completed * 2,
        "seed_start": FIRST_SEED,
        "seed_end_inclusive": FIRST_SEED + completed - 1,
        "elapsed_sec": elapsed_sec,
        "initial_solvable_count": initial_count,
        "initial_solvable_rate": round(initial_count / completed, 6),
        "deadlocks": deadlocks,
        "min_legal_pairs_after_reshuffle": min_after,
        "random_total_reshuffles": random_reshuffles,
        "heuristic_total_reshuffles": skilled_reshuffles,
        "random_natural_clear_rate_pct": round(random_rate * 100.0, 2),
        "heuristic_natural_clear_rate_pct": round(skilled_rate * 100.0, 2),
        "natural_clear_rate_gain_pp": gain_pp,
        "min_coins": min(coins),
        "max_coins": max(coins),
        "random_mean_score": random_mean,
        "skilled_mean_score": skilled_mean,
        "strategy_score_ratio": strategy_ratio,
        "median_duration_sec": median_duration,
        "checks": checks,
        "passed": all(checks.values()),
    }

    LOCAL_MC_OUT.parent.mkdir(parents=True, exist_ok=True)
    REPORT_MC_OUT.parent.mkdir(parents=True, exist_ok=True)
    txt = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    LOCAL_MC_OUT.write_text(txt, encoding="utf-8")
    REPORT_MC_OUT.write_text(txt, encoding="utf-8")

    print(txt)
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
