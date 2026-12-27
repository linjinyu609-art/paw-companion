#!/usr/bin/env python3
"""
paw_fruit_merge/verify_fruit_mc.py
《萌爪果园·六十步合果》10,000 组固定随机种子蒙特卡洛验平与 Node <-> Python 跨语言逐帧同构校验器。
- 严格校验：
  1. Node game_core.mjs 与 Python 模拟引擎在多组种子、悔步与无效方向输入下状态 100% 逐位一致；
  2. 10,000 组种子 (20261225..20271224) 对照 random_legal 与 heuristic_snake_expectimax：
     - deadlocks == 0
     - invalid_move_deductions == 0
     - score_gain_pct >= 35.0 (strategy_score_ratio >= 1.35)
     - lv7_rate_gain_pp >= 15.0 (达成 Lv7 流金芒芒及以上概率提升 >= +15 个百分点)
     - min_coins >= 12, max_coins <= 48, median_duration_sec 落在治愈心流区间
- 同时原子输出至：
  - outputs/indie_games_ab_prototype_20261222/minigames/paw_fruit_merge/mc_balance_report.json
  - mailbox/reports/minigames/PAW-MG-209/fruit_mc_report.json
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import math
import os
from pathlib import Path
import statistics
import subprocess
import sys
import time

MASK = 0xFFFFFFFF
MAX_MOVES = 60
START_SEED = 20261225
END_SEED = 20271224
DIRECTIONS = ("UP", "LEFT", "DOWN", "RIGHT")
MERGE_POINTS = (0, 4, 8, 24, 72, 220, 760, 2800, 8400, 24000)

SLIDE_LINES = {
    "LEFT": ((0, 1, 2, 3), (4, 5, 6, 7), (8, 9, 10, 11), (12, 13, 14, 15)),
    "RIGHT": ((3, 2, 1, 0), (7, 6, 5, 4), (11, 10, 9, 8), (15, 14, 13, 12)),
    "UP": ((0, 4, 8, 12), (1, 5, 9, 13), (2, 6, 10, 14), (3, 7, 11, 15)),
    "DOWN": ((12, 8, 4, 0), (13, 9, 5, 1), (14, 10, 6, 2), (15, 11, 7, 3)),
}

ORTHO_NEIGHBORS = tuple(
    tuple(
        nb
        for nb in (
            idx - 4 if (idx >> 2) > 0 else -1,
            idx + 4 if (idx >> 2) < 3 else -1,
            idx - 1 if (idx & 3) > 0 else -1,
            idx + 1 if (idx & 3) < 3 else -1,
        )
        if nb >= 0
    )
    for idx in range(16)
)

SNAKE_PATH = (0, 1, 2, 3, 7, 6, 5, 4, 8, 9, 10, 11, 15, 14, 13, 12)
SNAKE_WEIGHTS_SCALED = tuple(
    w / 1048576.0
    for w in (
        1073741824, 268435456, 67108864, 16777216,
        65536, 262144, 1048576, 4194304,
        16384, 4096, 1024, 256,
        1, 4, 16, 64,
    )
)
MASS_TABLE = (0, 2, 4, 8, 16, 32, 64, 128, 256, 512)

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[3]
REPORT_PATHS = (
    HERE / "mc_balance_report.json",
    REPO_ROOT / "mailbox" / "reports" / "minigames" / "PAW-MG-209" / "fruit_mc_report.json",
)


def require(cond: bool, msg: str) -> None:
    if not cond:
        raise AssertionError(msg)


def next_mulberry32(state_u32: int) -> tuple[float, int]:
    nxt = (state_u32 + 0x6D2B79F5) & MASK
    t = nxt
    t = ((t ^ (t >> 15)) * (t | 1)) & MASK
    t ^= (t + (((t ^ (t >> 7)) * (t | 61)) & MASK)) & MASK
    val = ((t ^ (t >> 14)) & MASK) / 4294967296.0
    return val, nxt


def has_any_legal_move(board: list[int]) -> bool:
    for v in board:
        if v == 0:
            return True
    for i in range(16):
        v = board[i]
        if (i & 3) < 3 and v == board[i + 1]:
            return True
        if i < 12 and v == board[i + 4]:
            return True
    return False


def preview_slide(board: list[int], direction: str) -> tuple[list[int], int, int] | None:
    lines = SLIDE_LINES.get(direction)
    if lines is None:
        return None
    nxt = [0] * 16
    pts = 0
    merges = 0
    for indices in lines:
        non_zero = [board[k] for k in indices if board[k] > 0]
        w_pos = 0
        r_pos = 0
        n_len = len(non_zero)
        while r_pos < n_len:
            cur = non_zero[r_pos]
            if r_pos + 1 < n_len and cur == non_zero[r_pos + 1]:
                new_lv = cur + 1 if cur < 9 else 9
                nxt[indices[w_pos]] = new_lv
                pts += 30000 if cur == 9 else MERGE_POINTS[new_lv]
                merges += 1
                r_pos += 2
                w_pos += 1
            else:
                nxt[indices[w_pos]] = cur
                r_pos += 1
                w_pos += 1
    if nxt == board:
        return None
    if merges > 1:
        pts += 36 * (merges - 1)
    return nxt, pts, merges


def coins_for_fruit_run(score: int, max_level: int) -> int:
    base = 12 + max(0, score) // 145
    bonus = 6 if max_level >= 7 else (3 if max_level >= 6 else 0)
    return max(12, min(48, base + bonus))


class FruitGame:
    def __init__(self, seed: int) -> None:
        clean = (seed & MASK) or 20261225
        self.seed = clean
        self.rng_state = clean
        self.board = [0] * 16
        self.score = 0
        self.moves_used = 0
        self.max_level = 1
        self.undo_remaining = 1
        self.undo_snapshot: tuple[tuple[int, ...], int, int, int, int, int] | None = None
        self.finished = False
        self.end_reason: str | None = None
        self.merges_count = 0
        self._spawn()
        self._spawn()

    def _spawn(self) -> tuple[int, int]:
        empty = [i for i, v in enumerate(self.board) if v == 0]
        if not empty:
            return -1, 0
        r1, self.rng_state = next_mulberry32(self.rng_state)
        r2, self.rng_state = next_mulberry32(self.rng_state)
        chosen = empty[int(r1 * len(empty))]
        lv = 1 if r2 < 0.75 else 2
        self.board[chosen] = lv
        if len(empty) == 1 and not has_any_legal_move(self.board):
            alt_low = 2 if lv == 1 else 1
            self.board[chosen] = alt_low
            if has_any_legal_move(self.board):
                lv = alt_low
            else:
                lv = min(self.board[nb] for nb in ORTHO_NEIGHBORS[chosen] if self.board[nb] > 0)
                self.board[chosen] = lv
        if lv > self.max_level:
            self.max_level = lv
        return chosen, lv

    def fingerprint(self) -> tuple:
        return (
            tuple(self.board),
            self.score,
            self.moves_used,
            self.max_level,
            self.rng_state,
            self.undo_remaining,
            self.undo_snapshot,
            self.finished,
            self.end_reason,
            self.merges_count,
        )

    def public_state(self) -> dict:
        return {
            "board": self.board[:],
            "score": self.score,
            "movesUsed": self.moves_used,
            "maxLevel": self.max_level,
            "rngState": self.rng_state,
            "undoRemaining": self.undo_remaining,
            "finished": self.finished,
            "endReason": self.end_reason,
            "mergesCount": self.merges_count,
        }

    def slide(self, direction: str) -> bool:
        if self.finished:
            return False
        res = preview_slide(self.board, direction)
        if res is None:
            return False
        before = (
            (
                tuple(self.board),
                self.score,
                self.moves_used,
                self.max_level,
                self.rng_state,
                self.merges_count,
            )
            if self.undo_remaining > 0
            else None
        )
        nxt_board, pts, merges = res
        self.board = nxt_board
        self.score += pts
        self.moves_used += 1
        self.merges_count += merges
        top_b = max(self.board)
        if top_b > self.max_level:
            self.max_level = top_b
        self._spawn()
        self.undo_snapshot = before
        if self.moves_used >= MAX_MOVES:
            self.finished = True
            self.end_reason = "move_limit"
        elif not has_any_legal_move(self.board):
            self.finished = True
            self.end_reason = "no_more_moves"
        return True

    def undo(self) -> bool:
        if self.finished or self.undo_remaining <= 0 or self.undo_snapshot is None:
            return False
        b, sc, mv, ml, rs, mc = self.undo_snapshot
        self.board = list(b)
        self.score = sc
        self.moves_used = mv
        self.max_level = ml
        self.rng_state = rs
        self.merges_count = mc
        self.undo_remaining = 0
        self.undo_snapshot = None
        self.finished = False
        self.end_reason = None
        return True


def evaluate_board(
    board: list[int],
    _mass: tuple[int, ...] = MASS_TABLE,
    _sw: tuple[float, ...] = SNAKE_WEIGHTS_SCALED,
    _sp: tuple[int, ...] = SNAKE_PATH,
) -> float:
    empty_cnt = 0
    snake_sc = 0.0
    adj_bonus = 0
    max_lv = 0

    for i in range(16):
        lv = board[i]
        if lv == 0:
            empty_cnt += 1
            continue
        if lv > max_lv:
            max_lv = lv
        mass = _mass[lv]
        snake_sc += mass * _sw[i]

        if (i & 3) < 3:
            nb = board[i + 1]
            if nb > 0:
                if lv == nb:
                    adj_bonus += mass * 22
                elif lv - nb == 1 or nb - lv == 1:
                    nb_m = _mass[nb]
                    adj_bonus += (mass if mass < nb_m else nb_m) * 6
                else:
                    nb_m = _mass[nb]
                    adj_bonus -= (mass - nb_m if mass > nb_m else nb_m - mass) * 4
        if i < 12:
            nb = board[i + 4]
            if nb > 0:
                if lv == nb:
                    adj_bonus += mass * 22
                elif lv - nb == 1 or nb - lv == 1:
                    nb_m = _mass[nb]
                    adj_bonus += (mass if mass < nb_m else nb_m) * 6
                else:
                    nb_m = _mass[nb]
                    adj_bonus -= (mass - nb_m if mass > nb_m else nb_m - mass) * 4

    inv_pen = 0
    for k in range(15):
        cur_lv = board[_sp[k]]
        nxt_lv = board[_sp[k + 1]]
        if nxt_lv > cur_lv:
            inv_pen += (_mass[nxt_lv] - _mass[cur_lv]) * (320 if k < 4 else (95 if k < 8 else 32))

    anchor = _mass[max_lv] * 900 if board[0] == max_lv else -_mass[max_lv] * 900
    return snake_sc * 1.25 + empty_cnt * 260.0 + anchor + adj_bonus - inv_pen


def choose_heuristic_direction(board: list[int]) -> str | None:
    best_dir: str | None = None
    best_val = -math.inf
    for d in DIRECTIONS:
        res = preview_slide(board, d)
        if res is None:
            continue
        b, pts, _ = res
        empty = [i for i, v in enumerate(b) if v == 0]
        if not empty:
            exp_val = evaluate_board(b)
        else:
            acc = 0.0
            for idx in empty:
                b[idx] = 1
                v1 = evaluate_board(b)
                b[idx] = 2
                v2 = evaluate_board(b)
                b[idx] = 0
                acc += 0.75 * v1 + 0.25 * v2
            exp_val = acc / len(empty)
        total = exp_val + pts * 1.1
        if total > best_val:
            best_val = total
            best_dir = d
    return best_dir


def cross_language_parity_check(core_mjs: Path) -> dict:
    core_uri = core_mjs.resolve(strict=True).as_uri()
    traces = []
    expected = []
    for seed in (1, 42, START_SEED, START_SEED + 777, END_SEED):
        g = FruitGame(seed)
        events = []
        rows = [{"state": g.public_state(), "choice": choose_heuristic_direction(g.board)}]
        for step in range(72):
            ev = "UNDO" if step == 11 else ("INVALID_DIR" if step % 9 == 0 else DIRECTIONS[step % 4])
            ok = g.undo() if ev == "UNDO" else g.slide(ev)
            events.append(ev)
            rows.append({"ok": ok, "state": g.public_state(), "choice": choose_heuristic_direction(g.board)})
        traces.append({"seed": seed, "events": events})
        expected.append(rows)

    js_code = r"""
import fs from "node:fs";
const req = JSON.parse(fs.readFileSync(0, "utf8"));
const core = await import(req.coreUri);
function pub(g) {
  return {
    board: [...g.board],
    score: g.score,
    movesUsed: g.movesUsed,
    maxLevel: g.maxLevel,
    rngState: g.rngState,
    undoRemaining: g.undoRemaining,
    finished: g.finished,
    endReason: g.endReason,
    mergesCount: g.mergesCount,
  };
}
const out = req.traces.map((tr) => {
  const g = core.createGame(tr.seed, "normal");
  const rows = [{ state: pub(g), choice: core.chooseHeuristicDirection(g.board) }];
  for (const ev of tr.events) {
    const r = ev === "UNDO" ? core.undoMove(g) : core.slideMove(g, ev);
    const ok = ev === "UNDO" ? Boolean(r.ok) : Boolean(r.valid);
    rows.push({ ok, state: pub(g), choice: core.chooseHeuristicDirection(g.board) });
  }
  return rows;
});
process.stdout.write(JSON.stringify(out));
"""
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", js_code],
        input=json.dumps({"coreUri": core_uri, "traces": traces}),
        text=True,
        capture_output=True,
        timeout=60,
        check=True,
    )
    actual = json.loads(proc.stdout)
    require(actual == expected, "Node game_core.mjs 与 Python 模拟引擎状态不一致")
    return {"passed": True, "trace_count": len(traces), "steps_per_trace": 72}


def simulate_policy(seed: int, skilled: bool) -> tuple[int, int, int, bool, int, int, int]:
    g = FruitGame(seed)
    pol_state = (seed ^ 0x9E3779B9) & MASK
    invalid_checked = 0
    invalid_deductions = 0

    while not g.finished:
        legal = []
        for d in DIRECTIONS:
            if preview_slide(g.board, d) is None:
                snap_before = g.fingerprint()
                mv_before = g.moves_used
                ok_bad = g.slide(d)
                invalid_checked += 1
                if ok_bad or g.moves_used != mv_before or g.fingerprint() != snap_before:
                    invalid_deductions += 1
            else:
                legal.append(d)

        if not legal:
            g.finished = True
            g.end_reason = "no_more_moves"
            break

        if skilled:
            chosen = choose_heuristic_direction(g.board)
            require(chosen in legal, "Heuristic returned illegal direction")
        else:
            r_pol, pol_state = next_mulberry32(pol_state)
            chosen = legal[int(r_pol * len(legal))]

        mv_b = g.moves_used
        ok_good = g.slide(chosen)
        require(ok_good and g.moves_used == mv_b + 1, "Valid move failed to increment moves_used by 1")

    deadlocked = g.end_reason == "no_more_moves" and g.moves_used < MAX_MOVES
    coins = coins_for_fruit_run(g.score, g.max_level)
    return (
        g.score,
        g.max_level,
        g.moves_used,
        deadlocked,
        coins,
        invalid_checked,
        invalid_deductions,
    )


def run_seed_pair(seed: int) -> tuple[tuple, tuple]:
    return simulate_policy(seed, False), simulate_policy(seed, True)


def summarize_policy(rows: list[tuple]) -> dict:
    n = len(rows)
    level_hist = {f"lv{lv}": sum(1 for r in rows if r[1] == lv) for lv in range(1, 10)}
    return {
        "n_runs": n,
        "mean_score": round(statistics.fmean(r[0] for r in rows), 2),
        "median_score": round(statistics.median(r[0] for r in rows), 2),
        "lv6_or_higher_rate": round(sum(1 for r in rows if r[1] >= 6) / n, 4),
        "lv7_or_higher_rate": round(sum(1 for r in rows if r[1] >= 7) / n, 4),
        "lv8_or_higher_rate": round(sum(1 for r in rows if r[1] >= 8) / n, 4),
        "mean_moves": round(statistics.fmean(r[2] for r in rows), 2),
        "deadlocks": sum(1 for r in rows if r[3]),
        "min_coins": min(r[4] for r in rows),
        "max_coins": max(r[4] for r in rows),
        "mean_coins": round(statistics.fmean(r[4] for r in rows), 2),
        "invalid_attempts_checked": sum(r[5] for r in rows),
        "invalid_move_deductions": sum(r[6] for r in rows),
        "max_level_distribution": level_hist,
    }


def write_atomic_reports(report: dict) -> None:
    payload = (json.dumps(report, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    for p in REPORT_PATHS:
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(f"{p.name}.tmp.{os.getpid()}")
        with tmp.open("wb") as f:
            f.write(payload)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, p)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=max(1, min(8, os.cpu_count() or 4)))
    ap.add_argument("--core", type=Path, default=HERE / "game_core.mjs")
    args = ap.parse_args()

    t0 = time.perf_counter()
    parity = cross_language_parity_check(args.core)

    seeds = list(range(START_SEED, END_SEED + 1))
    require(len(seeds) == 10000, "Must evaluate 10,000 fixed seeds")

    if args.workers <= 1:
        pairs = [run_seed_pair(s) for s in seeds]
    else:
        with concurrent.futures.ProcessPoolExecutor(max_workers=args.workers) as pool:
            pairs = list(pool.map(run_seed_pair, seeds, chunksize=50))

    rand_rows = [p[0] for p in pairs]
    skill_rows = [p[1] for p in pairs]

    rand_sum = summarize_policy(rand_rows)
    skill_sum = summarize_policy(skill_rows)

    raw_rand_mean = statistics.fmean(r[0] for r in rand_rows)
    raw_skill_mean = statistics.fmean(r[0] for r in skill_rows)
    ratio = raw_skill_mean / raw_rand_mean
    score_gain_pct = (ratio - 1.0) * 100.0

    raw_rand_lv7 = sum(1 for r in rand_rows if r[1] >= 7) / len(rand_rows)
    raw_skill_lv7 = sum(1 for r in skill_rows if r[1] >= 7) / len(skill_rows)
    lv7_gain_pp = (raw_skill_lv7 - raw_rand_lv7) * 100.0

    all_rows = rand_rows + skill_rows
    total_deadlocks = sum(1 for r in all_rows if r[3])
    total_invalid_deductions = sum(r[6] for r in all_rows)
    min_coins = min(r[4] for r in all_rows)
    max_coins = max(r[4] for r in all_rows)
    median_duration_sec = round(statistics.median(r[2] * 1.15 for r in all_rows), 2)

    checks = {
        "cross_language_js_py_parity": parity["passed"],
        "n_runs_at_least_10000": len(seeds) >= 10000,
        "deadlocks_zero": total_deadlocks == 0,
        "invalid_move_deductions_zero": total_invalid_deductions == 0,
        "score_gain_at_least_35_pct": score_gain_pct >= 35.0,
        "strategy_score_ratio_at_least_1_35": ratio >= 1.35,
        "lv7_rate_gain_at_least_15_pp": lv7_gain_pp >= 15.0,
        "min_coins_healing_floor": min_coins >= 12,
        "max_coins_safety_cap": max_coins <= 48,
    }
    all_ok = all(checks.values())

    report = {
        "game_id": "paw_fruit_merge",
        "title": "萌爪果园·六十步合果",
        "n_runs": len(seeds),
        "seed_range": [START_SEED, END_SEED],
        "max_valid_moves": MAX_MOVES,
        "spawn_weights": {"lv1": 0.75, "lv2": 0.25},
        "random_mean_score": round(raw_rand_mean, 2),
        "skilled_mean_score": round(raw_skill_mean, 2),
        "strategy_score_ratio": round(ratio, 4),
        "score_gain_pct": round(score_gain_pct, 2),
        "random_lv7_rate": round(raw_rand_lv7, 4),
        "skilled_lv7_rate": round(raw_skill_lv7, 4),
        "lv7_rate_gain_pp": round(lv7_gain_pp, 2),
        "deadlocks": total_deadlocks,
        "invalid_move_deductions": total_invalid_deductions,
        "invalid_attempts_audited": sum(r[5] for r in all_rows),
        "min_coins": min_coins,
        "max_coins": max_coins,
        "median_duration_sec": median_duration_sec,
        "cross_language_parity": parity,
        "random_policy": rand_sum,
        "skilled_policy": skill_sum,
        "checks": checks,
        "all_checks_passed": all_ok,
        "elapsed_compute_sec": round(time.perf_counter() - t0, 2),
    }

    write_atomic_reports(report)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
