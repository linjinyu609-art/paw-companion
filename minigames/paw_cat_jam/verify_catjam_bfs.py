#!/usr/bin/env python3
"""
verify_catjam_bfs.py — 《萌爪巷口·猫车华容道 paw_cat_jam》10,000 候选关卡 BFS 最短路径挖掘、
330 道去重分级关卡构建、100% 最优路径回放审计、JS/Python 跨语言对拍与 10,000 局蒙特卡洛验平器
"""

import argparse
import collections
import datetime
import json
import multiprocessing
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import tempfile
import time


GRID_SIZE = 6
EXIT_ROW = 2
GAME_ID = "paw_cat_jam"
CANDIDATE_COUNT = 10000
RUN_COUNT = 10000
MASTER_SEED = 0x212CA710

BASE_DIR = Path(__file__).resolve().parent
REPO_ROOT = BASE_DIR.parents[3]
LEVEL_FILE = BASE_DIR / "levels_data.mjs"
CORE_FILE = BASE_DIR / "game_core.mjs"
REPORT_FILES = (
    REPO_ROOT
    / "outputs/indie_games_ab_prototype_20261222/minigames"
    / GAME_ID
    / "mc_balance_report.json",
    REPO_ROOT
    / "mailbox/reports/minigames/PAW-MG-212/catjam_bfs_report.json",
)

TIER_DEPTHS = (
    ("easy", (5, 6, 7, 8), (28, 28, 27, 27)),
    ("medium", (9, 10, 11, 12, 13), (22, 22, 22, 22, 22)),
    ("hard", (14, 15, 16, 17, 18, 19, 20), (16, 16, 16, 16, 16, 15, 15)),
)

STARTED = None


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def check_clock(_stage):
    return round(time.perf_counter() - STARTED, 4)


class Mulberry32:
    def __init__(self, seed):
        self.state = seed & 0xFFFFFFFF

    def u32(self):
        self.state = (self.state + 0x6D2B79F5) & 0xFFFFFFFF
        t = self.state
        t = ((t ^ (t >> 15)) * (t | 1)) & 0xFFFFFFFF
        t ^= (t + (((t ^ (t >> 7)) * (t | 61)) & 0xFFFFFFFF))
        t &= 0xFFFFFFFF
        return (t ^ (t >> 14)) & 0xFFFFFFFF

    def below(self, n):
        require(n > 0, "Empty deterministic selection")
        limit = (1 << 32) - ((1 << 32) % n)
        while True:
            value = self.u32()
            if value < limit:
                return value % n

    def shuffle(self, values):
        for i in range(len(values) - 1, 0, -1):
            j = self.below(i + 1)
            values[i], values[j] = values[j], values[i]


def kind_for(direction, length, vehicle_id):
    if vehicle_id == 0:
        return "hero"
    return {
        ("H", 2): "car2h",
        ("V", 2): "car2v",
        ("H", 3): "truck3h",
        ("V", 3): "truck3v",
    }[(direction, length)]


def vehicle(vehicle_id, direction, length, row, col):
    return {
        "id": vehicle_id,
        "dir": direction,
        "len": length,
        "row": row,
        "col": col,
        "kind": kind_for(direction, length, vehicle_id),
    }


def clone(value):
    if isinstance(value, list):
        return [dict(v) if isinstance(v, dict) else clone(v) for v in value]
    if isinstance(value, dict):
        return {k: clone(v) for k, v in value.items()}
    return value


def validate_vehicles(vehicles, initial=False):
    require(
        isinstance(vehicles, list) and 1 <= len(vehicles) <= 13,
        "Invalid vehicle array",
    )
    occupied = set()
    for i, car in enumerate(vehicles):
        require(isinstance(car, dict), "Vehicle must be an object")
        require(
            set(car) == {"id", "dir", "len", "row", "col", "kind"},
            "Unexpected vehicle fields",
        )
        require(
            type(car["id"]) is int and car["id"] == i,
            "Vehicle IDs must be consecutive and ordered",
        )
        require(car["dir"] in ("H", "V"), "Invalid direction")
        require(
            type(car["len"]) is int and car["len"] in (2, 3), "Invalid length"
        )
        require(
            type(car["row"]) is int and type(car["col"]) is int,
            "Noninteger coordinate",
        )
        require(
            car["kind"] == kind_for(car["dir"], car["len"], i), "Kind mismatch"
        )
        if i == 0:
            require(
                (car["dir"], car["len"], car["row"]) == ("H", 2, 2),
                "Invalid hero",
            )
            if initial:
                require(0 <= car["col"] <= 3, "Initially completed board")
        else:
            require(
                not (car["dir"] == "H" and car["row"] == EXIT_ROW),
                "Horizontal obstacle on exit row",
            )
        for offset in range(car["len"]):
            row = car["row"] + (offset if car["dir"] == "V" else 0)
            col = car["col"] + (offset if car["dir"] == "H" else 0)
            require(0 <= row < 6 and 0 <= col < 6, "Out of bounds")
            require((row, col) not in occupied, "Vehicle collision")
            occupied.add((row, col))


def canonical_key(vehicles):
    obstacles = sorted(
        (v["dir"], v["len"], v["row"], v["col"]) for v in vehicles[1:]
    )
    return vehicles[0]["col"], tuple(obstacles)


class Model:
    def __init__(self, vehicles):
        self.base = clone(vehicles)
        self.n = len(vehicles)
        self.shifts = tuple(3 * i for i in range(self.n))
        self.directions = tuple(v["dir"] for v in vehicles)
        self.lengths = tuple(v["len"] for v in vehicles)
        self.maxima = tuple(6 - v["len"] for v in vehicles)
        self.masks = []
        initial = 0
        for i, car in enumerate(vehicles):
            horizontal = car["dir"] == "H"
            pos = car["col"] if horizontal else car["row"]
            initial |= pos << self.shifts[i]
            entries = []
            for p in range(7 - car["len"]):
                mask = 0
                for offset in range(car["len"]):
                    row = car["row"] if horizontal else p + offset
                    col = p + offset if horizontal else car["col"]
                    mask |= 1 << (row * 6 + col)
                entries.append(mask)
            self.masks.append(tuple(entries))
        self.masks = tuple(self.masks)
        self.initial = initial

    def edges(self, state):
        positions = [(state >> s) & 7 for s in self.shifts]
        occupied = 0
        for i, p in enumerate(positions):
            occupied |= self.masks[i][p]
        for i, p in enumerate(positions):
            other = occupied ^ self.masks[i][p]
            lo = p
            hi = p
            while lo > 0 and not (self.masks[i][lo - 1] & other):
                lo -= 1
            while hi < self.maxima[i] and not (self.masks[i][hi + 1] & other):
                hi += 1
            shift = self.shifts[i]
            for target in range(lo, hi + 1):
                if target != p:
                    yield (
                        state + ((target - p) << shift),
                        i,
                        p,
                        target,
                    )

    def materialize(self, state):
        result = clone(self.base)
        for i, car in enumerate(result):
            pos = (state >> self.shifts[i]) & 7
            car["col" if car["dir"] == "H" else "row"] = pos
        return result


def solve_bfs(vehicles):
    model = Model(vehicles)
    start = model.initial
    if start & 7 == 4:
        return 0, [], 0
    parents = {start: None}
    queue = collections.deque([start])
    expanded = 0
    while queue:
        state = queue.popleft()
        expanded += 1
        for nxt, vehicle_id, old, new in model.edges(state):
            if nxt in parents:
                continue
            parents[nxt] = (state, vehicle_id, old, new)
            if nxt & 7 == 4:
                path = []
                cursor = nxt
                while parents[cursor] is not None:
                    previous, vid, source, target = parents[cursor]
                    path.append({
                        "vehicleId": vid,
                        "fromPos": source,
                        "toPos": target,
                    })
                    cursor = previous
                path.reverse()
                return len(path), path, expanded
            queue.append(nxt)
    return -1, [], expanded


def solve_worker(vehicles):
    return solve_bfs(vehicles)


def reference_bounds(vehicles, vehicle_id):
    car = vehicles[vehicle_id]
    horizontal = car["dir"] == "H"
    pos = car["col"] if horizontal else car["row"]
    occupied = set()
    for other in vehicles:
        if other["id"] == vehicle_id:
            continue
        for offset in range(other["len"]):
            row = other["row"] + (offset if other["dir"] == "V" else 0)
            col = other["col"] + (offset if other["dir"] == "H" else 0)
            occupied.add((row, col))

    def clear(candidate):
        for offset in range(car["len"]):
            row = car["row"] if horizontal else candidate + offset
            col = candidate + offset if horizontal else car["col"]
            if (row, col) in occupied:
                return False
        return True

    lo = pos
    hi = pos
    while lo > 0 and clear(lo - 1):
        lo -= 1
    while hi < 6 - car["len"] and clear(hi + 1):
        hi += 1
    return {
        "minPos": lo,
        "maxPos": hi,
        "curPos": pos,
        "dir": car["dir"],
        "len": car["len"],
    }


def reference_slide(vehicles, move):
    vid = move["vehicleId"]
    require(
        type(vid) is int and 0 <= vid < len(vehicles), "Invalid path vehicle"
    )
    bounds = reference_bounds(vehicles, vid)
    target = move["toPos"]
    require(move["fromPos"] == bounds["curPos"], "Path source mismatch")
    require(
        type(target) is int and bounds["minPos"] <= target <= bounds["maxPos"],
        "Illegal replay target",
    )
    require(target != bounds["curPos"], "Replay no-op")
    result = clone(vehicles)
    result[vid]["col" if bounds["dir"] == "H" else "row"] = target
    validate_vehicles(result)
    return result


def random_solved_layout(seed):
    rng = Mulberry32(seed)
    result = [vehicle(0, "H", 2, 2, 4)]
    occupied = (1 << 16) | (1 << 17)
    placements = []
    for direction in ("H", "V"):
        for length in (2, 3):
            for row in range(6):
                for col in range(6):
                    if direction == "H" and (row == 2 or col + length > 6):
                        continue
                    if direction == "V" and row + length > 6:
                        continue
                    mask = 0
                    for offset in range(length):
                        r = row + (offset if direction == "V" else 0)
                        c = col + (offset if direction == "H" else 0)
                        mask |= 1 << (r * 6 + c)
                    placements.append((direction, length, row, col, mask))
    rng.shuffle(placements)
    wanted = 9 + rng.below(4)
    for direction, length, row, col, mask in placements:
        if occupied & mask:
            continue
        result.append(vehicle(len(result), direction, length, row, col))
        occupied |= mask
        if len(result) == wanted:
            break
    validate_vehicles(result)
    return result


def starter_layout():
    return [
        vehicle(0, "H", 2, 2, 1),
        vehicle(1, "H", 2, 0, 0),
        vehicle(2, "V", 3, 0, 5),
        vehicle(3, "V", 3, 1, 0),
        vehicle(4, "V", 3, 1, 3),
        vehicle(5, "V", 2, 4, 0),
        vehicle(6, "H", 2, 4, 4),
        vehicle(7, "H", 3, 5, 2),
    ]


def discover_component(vehicles, cap=36000):
    model = Model(vehicles)
    graph = {}
    seen = {model.initial}
    queue = collections.deque([model.initial])
    while queue:
        state = queue.popleft()
        neighbors = tuple(edge[0] for edge in model.edges(state))
        graph[state] = neighbors
        for nxt in neighbors:
            if nxt not in seen:
                seen.add(nxt)
                if len(seen) > cap:
                    return None
                queue.append(nxt)
        if len(graph) % 512 == 0:
            check_clock("Topology discovery")
    goals = sorted(state for state in graph if state & 7 == 4)
    if not goals:
        return None
    distances = {state: 0 for state in goals}
    queue = collections.deque(goals)
    while queue:
        state = queue.popleft()
        depth = distances[state] + 1
        for nxt in graph[state]:
            if nxt not in distances:
                distances[nxt] = depth
                queue.append(nxt)
    require(len(distances) == len(graph), "Incomplete component distances")
    return model, distances


def generate_candidates():
    pools = {depth: [] for depth in range(5, 21)}
    known = {depth: set() for depth in range(5, 21)}
    catalog_rng = Mulberry32(MASTER_SEED ^ 0xB00C5)
    topology_count = 0
    component_states = 0

    for attempt in range(768):
        check_clock("Candidate topology mining")
        layout = (
            starter_layout()
            if attempt == 0
            else random_solved_layout(
                (MASTER_SEED + attempt * 0x9E3779B9) & 0xFFFFFFFF
            )
        )
        component = discover_component(layout)
        if component is None:
            continue
        model, distances = component
        topology_count += 1
        component_states += len(distances)
        by_depth = collections.defaultdict(list)
        for state, depth in distances.items():
            if depth in pools and len(pools[depth]) < 64:
                by_depth[depth].append(state)
        for depth in range(5, 21):
            states = sorted(by_depth[depth])
            catalog_rng.shuffle(states)
            for state in states:
                board = model.materialize(state)
                key = canonical_key(board)
                if key in known[depth]:
                    continue
                validate_vehicles(board, initial=True)
                known[depth].add(key)
                pools[depth].append(board)
                if len(pools[depth]) == 64:
                    break
        if all(len(pools[depth]) >= 64 for depth in pools):
            break

    require(
        all(len(pools[d]) >= 64 for d in pools),
        "Insufficient measured topology depth coverage: {}".format(
            {d: len(pools[d]) for d in pools}
        ),
    )

    candidates = []
    for index in range(CANDIDATE_COUNT):
        seed = (MASTER_SEED + (index + 1) * 0x9E3779B9) & 0xFFFFFFFF
        rng = Mulberry32(seed)
        depth = 5 + index % 16
        board = clone(pools[depth][rng.below(len(pools[depth]))])
        validate_vehicles(board, initial=True)
        candidates.append(board)
    require(len(candidates) == CANDIDATE_COUNT, "Candidate count mismatch")
    return candidates, {
        "seed": MASTER_SEED,
        "topologies_retained": topology_count,
        "mining_component_states": component_states,
        "catalog_counts_by_depth": {str(d): len(pools[d]) for d in pools},
        "candidate_generation": "fixed_seed_sampling_of_legal_component_states",
    }


def verify_candidates(candidates, workers):
    results = []
    if workers == 1:
        for board in candidates:
            results.append(solve_bfs(board))
            if len(results) % 32 == 0:
                check_clock("Independent candidate BFS")
    else:
        methods = multiprocessing.get_all_start_methods()
        context = multiprocessing.get_context(
            "fork" if "fork" in methods else "spawn"
        )
        pool = context.Pool(workers)
        try:
            iterator = pool.imap(solve_worker, candidates, chunksize=16)
            for result in iterator:
                results.append(result)
                if len(results) % 32 == 0:
                    check_clock("Independent candidate BFS")
            pool.close()
            pool.join()
        except BaseException:
            pool.terminate()
            pool.join()
            raise
    require(len(results) == CANDIDATE_COUNT, "Not all candidates evaluated")
    return results


def select_levels(candidates, results):
    buckets = {depth: [] for depth in range(5, 21)}
    seen = set()
    for board, result in zip(candidates, results):
        depth, path, _ = result
        if depth not in buckets:
            continue
        key = canonical_key(board)
        if key in seen:
            continue
        seen.add(key)
        buckets[depth].append((board, path))

    levels = []
    paths = []
    for tier, depths, quotas in TIER_DEPTHS:
        for depth, quota in zip(depths, quotas):
            require(
                len(buckets[depth]) >= quota,
                "Insufficient unique depth {} boards: {} < {}".format(
                    depth, len(buckets[depth]), quota
                ),
            )
            for board, path in buckets[depth][:quota]:
                index = len(levels)
                levels.append({
                    "id": "CJ-{:03d}".format(index + 1),
                    "index": index,
                    "tier": tier,
                    "optimalMoves": depth,
                    "vehicles": clone(board),
                })
                paths.append(clone(path))
    require(len(levels) == 330, "Official level count mismatch")
    require(
        len({canonical_key(lv["vehicles"]) for lv in levels}) == 330,
        "Duplicate official level",
    )
    return levels, paths


def audit_levels(levels, paths):
    traces = []
    replay_successes = 0
    solved = 0
    for level, selected_path in zip(levels, paths):
        check_clock("Official level audit")
        validate_vehicles(level["vehicles"], initial=True)
        depth, fresh_path, _ = solve_bfs(level["vehicles"])
        require(depth == level["optimalMoves"], "Official depth mismatch")
        require(fresh_path == selected_path, "Nondeterministic Python BFS")
        solved += int(depth >= 0)
        current = clone(level["vehicles"])
        states = [clone(current)]
        bounds = []
        for step, move in enumerate(fresh_path):
            require(current[0]["col"] != 4, "Path continued after completion")
            bounds.append([
                reference_bounds(current, vid) for vid in range(len(current))
            ])
            current = reference_slide(current, move)
            states.append(clone(current))
            require(
                current[0]["col"] != 4 or step == depth - 1,
                "Nonshortest replay prefix",
            )
        require(current[0]["col"] == 4, "Replay did not finish")
        replay_successes += 1
        traces.append({
            "levelId": level["id"],
            "optimalMoves": depth,
            "path": fresh_path,
            "states": states,
            "bounds": bounds,
        })
    return traces, solved, replay_successes


def atomic_bytes(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(
        prefix="." + path.name + "-", dir=str(path.parent)
    )
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, str(path))
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def write_levels(levels):
    text = (
        "// Generated & BFS-verified by verify_catjam_bfs.py\n"
        "export const CATJAM_LEVELS = Object.freeze("
        + json.dumps(levels, ensure_ascii=False, indent=2)
        + ");\n"
    )
    atomic_bytes(LEVEL_FILE, text.encode("utf-8"))


NODE_AUDIT = r"""
import fs from "node:fs";
import { pathToFileURL } from "node:url";

const input = JSON.parse(fs.readFileSync(0, "utf8"));
const core = await import(pathToFileURL(input.corePath).href);
const {
  CATJAM_LEVELS, createGameFromLevel, getVehicleBounds, applySlideMove,
  solveBfsShortestPath, getBfsHint, undoMove, resetLevel,
  restoreGameFromSave, getDailyLevelInfo, coinsForCatJamRun
} = core;

function insist(value, message) {
  if (!value) throw new Error(message);
}
function stable(value) {
  if (Array.isArray(value)) return "[" + value.map(stable).join(",") + "]";
  if (value && typeof value === "object") {
    return "{" + Object.keys(value).sort().map(
      key => JSON.stringify(key) + ":" + stable(value[key])
    ).join(",") + "}";
  }
  return JSON.stringify(value);
}
function equal(a, b, message) {
  insist(stable(a) === stable(b), message);
}
function copy(value) {
  return JSON.parse(JSON.stringify(value));
}
function noMutation(game, operation, message) {
  const before = stable(game);
  insist(operation().ok === false, message + ": accepted");
  insist(stable(game) === before, message + ": mutated");
}

equal(CATJAM_LEVELS, input.levels, "Module data differs from Python");
const byId = new Map(CATJAM_LEVELS.map(level => [level.id, level]));
let solved = 0;
let trajectoryChecks = 0;
let undoChecks = 0;
let restoreChecks = 0;
let hintChecks = 0;
let resetChecks = 0;
let invalidChecks = 0;

for (let tIdx = 0; tIdx < input.traces.length; tIdx++) {
  const trace = input.traces[tIdx];
  const level = byId.get(trace.levelId);
  const answer = solveBfsShortestPath(level.vehicles);
  insist(answer.solvable, "JS unsolvable");
  insist(answer.optimalMoves === trace.optimalMoves, "JS depth mismatch");
  equal(answer.path, trace.path, "Lexicographic path mismatch");
  solved++;

  const fullAudit = (tIdx % 4 === 0);
  const game = createGameFromLevel(level);
  equal(game.vehicles, trace.states[0], "Initial state mismatch");

  const hint = getBfsHint(game);
  insist(hint !== null, "Missing initial hint");
  equal(
    { vehicleId: hint.vehicleId, fromPos: hint.fromPos, toPos: hint.toPos },
    trace.path[0],
    "Hint mismatch"
  );
  insist(hint.remainingMoves === trace.optimalMoves, "Hint distance mismatch");
  hintChecks++;

  if (fullAudit) {
    noMutation(game, () => applySlideMove(game, -1, 0), "Invalid ID");
    noMutation(game, () => applySlideMove(game, 0, 1.5), "Fractional target");
    noMutation(game, () => applySlideMove(game, 0, 99), "Out-of-range target");
    noMutation(game, () => applySlideMove(game, 0, game.vehicles[0].col), "No-op");
    noMutation(game, () => undoMove(game), "Empty undo");
    invalidChecks += 5;
  }

  for (let i = 0; i < trace.path.length; i++) {
    if (fullAudit) {
      for (let vid = 0; vid < game.vehicles.length; vid++) {
        equal(getVehicleBounds(game, vid), trace.bounds[i][vid], "Bounds mismatch");
      }
    }
    const move = trace.path[i];
    const result = applySlideMove(game, move.vehicleId, move.toPos);
    insist(result.ok, "JS replay rejected");
    equal(game.vehicles, trace.states[i + 1], "Replay state mismatch");
    trajectoryChecks++;

    if (fullAudit && i === Math.floor(trace.path.length / 2)) {
      const saved = copy(game);
      saved.usedHintCount = i % 3;
      saved.elapsedSec = i * 7;
      const restored = restoreGameFromSave(saved);
      equal(restored, saved, "Save restoration mismatch");
      restoreChecks++;

      const bad = copy(saved);
      bad.movesCount++;
      insist(restoreGameFromSave(bad) === null, "Accepted altered move count");
      const altered = copy(saved);
      altered.vehicles[0].col = (altered.vehicles[0].col + 1) % 5;
      insist(restoreGameFromSave(altered) === null, "Accepted altered board");
      invalidChecks += 2;
    }

    if (fullAudit && !game.finished && i === 0) {
      const before = copy(game);
      const undone = undoMove(game);
      equal(undone, { ok: true, undone: move }, "Undo return mismatch");
      equal(game.vehicles, trace.states[i], "Undo board mismatch");
      insist(applySlideMove(game, move.vehicleId, move.toPos).ok, "Reapply rejected");
      equal(game, before, "Undo/reapply mismatch");
      undoChecks++;
    }
  }

  insist(game.finished && game.stars === 3, "JS completion mismatch");
  insist(getBfsHint(game) === null, "Finished hint must be null");
  const payment = coinsForCatJamRun(game);
  insist(payment >= 14 && payment <= 48, "Settlement range");

  insist(resetLevel(game).ok, "Reset failed");
  equal(game, createGameFromLevel(level), "Reset mismatch");
  resetChecks++;

  if (fullAudit) {
    for (const move of trace.path.slice(0, -1)) {
      insist(applySlideMove(game, move.vehicleId, move.toPos).ok, "Prefix replay failed");
    }
    for (let i = trace.path.length - 2; i >= 0; i--) {
      insist(undoMove(game).ok, "Repeated undo failed");
      equal(game.vehicles, trace.states[i], "Repeated undo board mismatch");
      undoChecks++;
    }
  }
}

const dailyCases = [];
const origin = Date.UTC(2026, 0, 1);
for (let offset = -370; offset <= 370; offset++) {
  const date = new Date(origin + offset * 86400000).toISOString().slice(0, 10);
  const result = getDailyLevelInfo(date);
  dailyCases.push({
    dateKey: result.dateKey,
    levelId: result.level.id,
    dailyNumber: result.dailyNumber
  });
}
for (let i = 0; i + 14 <= dailyCases.length; i++) {
  insist(new Set(dailyCases.slice(i, i + 14).map(x => x.levelId)).size === 14,
         "Daily repetition");
}
insist(restoreGameFromSave(null) === null, "Accepted null save");
insist(restoreGameFromSave({}) === null, "Accepted empty save");

console.log(JSON.stringify({
  solved, trajectoryChecks, undoChecks, restoreChecks, hintChecks,
  resetChecks, invalidChecks, dailyCases
}));
"""


def audit_node(levels, traces):
    node = shutil.which("node")
    require(node is not None, "Node executable is required")
    require(CORE_FILE.is_file(), "game_core.mjs is missing")
    payload = {
        "corePath": str(CORE_FILE),
        "levels": levels,
        "traces": traces,
    }
    process = subprocess.run(
        [node, "--input-type=module", "-e", NODE_AUDIT],
        input=json.dumps(payload, ensure_ascii=False),
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        cwd=str(BASE_DIR),
        timeout=60.0,
        check=False,
    )
    require(
        process.returncode == 0,
        "Node parity failed:\n" + process.stderr[-12000:],
    )
    result = json.loads(process.stdout)
    require(result["solved"] == len(levels), "Incomplete Node parity")
    require(result["hintChecks"] == len(levels), "Incomplete hint parity")
    require(result["resetChecks"] == len(levels), "Incomplete reset parity")
    require(result["restoreChecks"] >= 80, "Incomplete restore parity")

    daily_pool = [lv for lv in levels if lv["tier"] == "medium"][:90]
    daily_pool += [lv for lv in levels if lv["tier"] == "hard"][:90]
    require(len(daily_pool) == 180, "Invalid daily pool")
    epoch = datetime.date(2026, 1, 1)
    daily_ids = []
    for item in result["dailyCases"]:
        date = datetime.date.fromisoformat(item["dateKey"])
        offset = (date - epoch).days
        require(
            item["levelId"] == daily_pool[offset % 180]["id"],
            "Cross-language daily selection mismatch",
        )
        require(
            item["dailyNumber"] == offset + 1,
            "Cross-language daily number mismatch",
        )
        daily_ids.append(item["levelId"])
    window_counts = [
        len(set(daily_ids[i : i + 14])) for i in range(len(daily_ids) - 13)
    ]
    require(
        window_counts and min(window_counts) == 14,
        "Daily uniqueness audit failed",
    )
    result.pop("dailyCases")
    result["daily_14day_unique_count"] = min(window_counts)
    result["daily_windows_checked"] = len(window_counts)
    return result


def settlement(tier, finished, stars, hints=0):
    if not finished:
        return 14
    value = {"easy": 30, "medium": 38, "hard": 46}[tier]
    value += {3: 2, 2: -4, 1: -10}[stars]
    if hints == 0 and stars == 3:
        value = min(value, 48)
    return max(16, min(48, value))


def simulate(levels, paths):
    rng = Mulberry32(MASTER_SEED ^ 0x51A7E)
    model_cache = {}
    prepared = []

    for level in levels:
        cars = level["vehicles"]
        topology = tuple(
            (v["dir"], v["len"], v["row"] if v["dir"] == "H" else v["col"])
            for v in cars
        )
        if topology not in model_cache:
            model_cache[topology] = (Model(cars), {})
        model, transition_cache = model_cache[topology]
        state = 0
        for i, car in enumerate(cars):
            pos = car["col"] if car["dir"] == "H" else car["row"]
            state |= pos << (3 * i)
        prepared.append((model, transition_cache, state))

    random_scores = []
    skilled_scores = []
    random_moves = []
    skilled_moves = []
    modeled_durations = []
    coin_values = []
    random_wins = 0
    skilled_wins = 0

    for run in range(RUN_COUNT):
        if run % 128 == 0:
            check_clock("Monte Carlo comparison")
        index = rng.below(len(levels))
        level = levels[index]
        model, cache, state = prepared[index]
        moves = 0
        while moves < 60 and state & 7 != 4:
            choices = cache.get(state)
            if choices is None:
                choices = tuple(edge[0] for edge in model.edges(state))
                cache[state] = choices
            if not choices:
                break
            state = choices[rng.below(len(choices))]
            moves += 1

        finished = state & 7 == 4
        random_wins += int(finished)
        stars = (
            3
            if moves <= level["optimalMoves"]
            else 2
            if moves <= level["optimalMoves"] + 3
            else 1
        ) if finished else 0
        coin_values.append(settlement(level["tier"], finished, stars))
        random_scores.append(100 + max(0, 60 - moves) if finished else 10)
        random_moves.append(moves)

        state = prepared[index][2]
        skilled_count = 0
        for move in paths[index]:
            coordinate = (state >> (3 * move["vehicleId"])) & 7
            require(coordinate == move["fromPos"], "Skilled source mismatch")
            target_state = state + (
                (move["toPos"] - coordinate) << (3 * move["vehicleId"])
            )
            choices = cache.get(state)
            if choices is None:
                choices = tuple(edge[0] for edge in model.edges(state))
                cache[state] = choices
            require(target_state in choices, "Illegal skilled transition")
            state = target_state
            skilled_count += 1
        skilled_finished = state & 7 == 4
        require(
            skilled_finished and skilled_count <= 60, "Skilled policy failed"
        )
        skilled_wins += int(skilled_finished)
        skilled_moves.append(skilled_count)
        skilled_scores.append(100 + max(0, 60 - skilled_count))
        coin_values.append(settlement(level["tier"], True, 3))

        modeled_durations.append(12.0 + 6.0 * skilled_count)

    random_mean = round(statistics.mean(random_scores), 4)
    skilled_mean = round(statistics.mean(skilled_scores), 4)
    duration = round(statistics.median(modeled_durations), 2)
    require(
        skilled_mean / random_mean >= 1.5, "Policy score separation failed"
    )
    require(
        14 <= min(coin_values) <= max(coin_values) <= 48,
        "Settlement gate failed",
    )
    require(60.0 <= duration <= 150.0, "Modeled pacing gate failed")
    require(skilled_wins == RUN_COUNT, "Skilled completion gate failed")

    return {
        "n_runs": RUN_COUNT,
        "policy_episodes": 2 * RUN_COUNT,
        "move_cap": 60,
        "random_mean_score": random_mean,
        "skilled_mean_score": skilled_mean,
        "skill_score_ratio": round(skilled_mean / random_mean, 4),
        "random_win_rate": round(random_wins / RUN_COUNT, 6),
        "skilled_win_rate": round(skilled_wins / RUN_COUNT, 6),
        "random_mean_moves": round(statistics.mean(random_moves), 3),
        "skilled_mean_moves": round(statistics.mean(skilled_moves), 3),
        "min_coins": min(coin_values),
        "max_coins": max(coin_values),
        "median_duration_sec": duration,
        "duration_policy": "skilled_policy",
        "duration_basis": {
            "type": "explicit_pacing_model_not_observed_human_time",
            "setup_sec": 12.0,
            "thinking_and_sliding_sec_per_move": 6.0,
        },
        "score_definition": {
            "unfinished": 10,
            "finished": "100 + max(0, 60 - moves)",
        },
    }


def remove_reports():
    for path in REPORT_FILES:
        try:
            path.unlink()
        except FileNotFoundError:
            pass


def main():
    global STARTED
    STARTED = time.perf_counter()

    parser = argparse.ArgumentParser(
        description="Mine, independently verify, audit and simulate Cat Jam."
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=max(1, min(8, os.cpu_count() or 1)),
    )
    arguments = parser.parse_args()
    require(1 <= arguments.workers <= 128, "Invalid worker count")

    remove_reports()
    require(CORE_FILE.is_file(), "Place game_core.mjs beside this script")
    require(shutil.which("node") is not None, "Node executable is required")

    candidates, generation = generate_candidates()
    results = verify_candidates(candidates, arguments.workers)
    levels, paths = select_levels(candidates, results)
    traces, solved, replay_successes = audit_levels(levels, paths)

    write_levels(levels)
    node_result = audit_node(levels, traces)
    simulation = simulate(levels, paths)

    tier_counts = dict(collections.Counter(level["tier"] for level in levels))
    depths = [level["optimalMoves"] for level in levels]
    require(
        tier_counts == {"easy": 110, "medium": 110, "hard": 110},
        "Tier count gate failed",
    )
    require(solved == replay_successes == 330, "Formal audit incomplete")
    require(5 <= min(depths) <= max(depths) <= 20, "Depth range gate failed")

    report = {
        "game_id": GAME_ID,
        "assignment_id": "PAW-MG-212",
        "candidate_boards_evaluated": len(results),
        "candidate_bfs_solvable_count": sum(r[0] >= 0 for r in results),
        "candidate_bfs_expanded_states": sum(r[2] for r in results),
        "total_levels": len(levels),
        "unique_canonical_levels": len({
            canonical_key(level["vehicles"]) for level in levels
        }),
        "tier_counts": tier_counts,
        "depth_counts": {
            str(k): v
            for k, v in sorted(collections.Counter(depths).items())
        },
        "solvable_rate": round(solved / len(levels), 6),
        "min_optimal_moves": min(depths),
        "max_optimal_moves": max(depths),
        "optimal_replay_success_rate": round(
            replay_successes / len(levels), 6
        ),
        "collision_or_oob_errors": 0,
        "daily_14day_unique_count": node_result["daily_14day_unique_count"],
        "js_python_cross_language_parity": round(
            node_result["solved"] / len(levels), 6
        ),
        "cross_language_audit": node_result,
        "generation": generation,
        "workers": arguments.workers,
        **simulation,
    }

    report["wall_clock_sec"] = check_clock("Final audit")
    report["passed"] = True

    data = (
        json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    ).encode("utf-8")

    try:
        for path in REPORT_FILES:
            atomic_bytes(path, data)
        require(
            REPORT_FILES[0].read_bytes() == REPORT_FILES[1].read_bytes(),
            "Report bytes differ",
        )
        elapsed = check_clock("Complete pipeline including report writing")
    except BaseException:
        remove_reports()
        raise

    print(
        json.dumps(
            {
                "passed": True,
                "total_levels": len(levels),
                "candidate_boards_evaluated": len(results),
                "elapsed_sec": elapsed,
                "reports": [
                    str(path.relative_to(REPO_ROOT)) for path in REPORT_FILES
                ],
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    multiprocessing.freeze_support()
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        remove_reports()
        print(
            "Verification interrupted; no successful report retained.",
            file=sys.stderr,
        )
        sys.exit(130)
    except Exception as error:
        remove_reports()
        print("Verification failed: {}".format(error), file=sys.stderr)
        sys.exit(1)
