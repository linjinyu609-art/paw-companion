#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
独立单机小游戏原型 A（棱核脉冲 PRISM PULSE）与 B（序乘矩阵 ORDERFLUX）
各 10,000 局蒙特卡洛数值平衡与心流节奏校验脚本（纯标准库）。
"""
from __future__ import annotations

import json
import math
import random
import statistics
from pathlib import Path


def simulate_game_a(n_runs: int = 10000, seed: int = 20261222) -> dict:
    rng = random.Random(seed)
    # 15 Waves Demo (Waves 5, 10, 15 are Geometric Bosses with Prism Shields)
    # 14 Upgrade Nodes (multi-level or branching tiers, total 22 purchasable levels)
    clear_times = []
    mean_upgrade_intervals = []
    boss3_clear_count = 0

    node_defs = [
        # (id, max_lv, base_cost, cost_growth)
        ("dmg_amp", 4, 14, 1.55),       # +38% pulse dmg per lv
        ("pulse_hz", 3, 18, 1.65),      # +28% fire rate per lv
        ("field_rad", 3, 16, 1.60),     # +22px radius -> hits more polygons simultaneously
        ("crit_core", 3, 28, 1.75),     # +12% crit chance, crit mult 2.6x
        ("chain_arc", 2, 45, 1.90),     # crits bounce to +2 targets at 65% dmg
        ("orbit_drone", 3, 35, 1.75),   # +1 autonomous drone (40% core single-target DPS each)
        ("split_blast", 2, 52, 1.85),   # kill shatters into micro-shards dealing AoE 45% dmg
        ("shield_pierce", 2, 40, 1.80), # Boss shield dmg penalty 0.35 -> 0.75 -> 1.25
        ("magnet_yield", 2, 22, 1.65),  # +22% shard value & magnet speed
    ]

    for _ in range(n_runs):
        levels = {nid: 0 for nid, _, _, _ in node_defs}
        crystals = 0.0
        t = 0.0
        upgrade_timestamps = [0.0]
        cleared_all = True

        for w in range(1, 16):
            is_boss = (w % 5 == 0)
            base_hp = 68.0 * (1.29 ** (w - 1))
            poly_crystal = 2.3 * (1.16 ** (w - 1))
            if not is_boss:
                n_enemies = 8 + (w // 2)
                wave_hp = base_hp * n_enemies
                wave_crystal_pool = poly_crystal * n_enemies
                shield_hp = 0.0
            else:
                # Boss: single giant prism + 35% prism shield
                total_b = base_hp * (14.0 + w * 0.6)
                shield_hp = total_b * 0.35
                wave_hp = total_b * 0.65
                wave_crystal_pool = poly_crystal * 14.0
            initial_total_hp = wave_hp + shield_hp

            wave_elapsed = 0.0
            dt = 0.5
            while (wave_hp > 0 or shield_hp > 0) and wave_elapsed < 60.0:
                # Greedy-smart player buys affordable upgrades during combat!
                bought = True
                while bought:
                    bought = False
                    affordable = []
                    for nid, mlv, bcost, growth in node_defs:
                        lv = levels[nid]
                        if lv < mlv:
                            cost = round(bcost * (growth ** lv))
                            if crystals >= cost:
                                # Prioritize shield_pierce near boss waves
                                prio = cost * (0.45 if (nid == "shield_pierce" and w >= 4) else 1.0)
                                affordable.append((prio, cost, nid))
                    if affordable:
                        affordable.sort()
                        _, cost, chosen = affordable[0]
                        crystals -= cost
                        levels[chosen] += 1
                        upgrade_timestamps.append(t)
                        bought = True

                # Compute effective DPS
                dmg = 6.5 * (1.38 ** levels["dmg_amp"])
                hz = 4.2 * (1.28 ** levels["pulse_hz"])
                cc = 0.06 + 0.12 * levels["crit_core"]
                cd = 2.6 if levels["crit_core"] > 0 else 1.8
                crit_factor = 1.0 + cc * (cd - 1.0)
                single_dps = dmg * hz * crit_factor

                # Multi-target coverage factor from radius + chain_arc + split_blast + drones
                aoe_targets = 1.35 + 0.38 * levels["field_rad"] if not is_boss else 1.0
                if rng.random() < 0.15:
                    aoe_targets *= 0.85  # occasional mouse movement miss
                chain_mult = 1.0 + (cc * 0.65 * 2.0 * levels["chain_arc"] if not is_boss else cc * 0.25 * levels["chain_arc"])
                blast_mult = 1.0 + (0.28 * levels["split_blast"] if not is_boss else 0.10 * levels["split_blast"])
                drone_dps = single_dps * 0.42 * levels["orbit_drone"]

                eff_dps = single_dps * aoe_targets * chain_mult * blast_mult + drone_dps
                yield_mult = (1.0 + 0.22 * levels["magnet_yield"]) * (1.0 + min(0.8, max(0.0, wave_elapsed - 16.0) * 0.06))

                step_dmg = eff_dps * dt
                if shield_hp > 0:
                    pierce = [0.42, 0.88, 1.35][levels["shield_pierce"]]
                    s_dealt = min(shield_hp, step_dmg * pierce)
                    shield_hp -= s_dealt
                    crystals += (s_dealt / initial_total_hp) * wave_crystal_pool * yield_mult
                else:
                    h_dealt = min(wave_hp, step_dmg)
                    wave_hp -= h_dealt
                    crystals += (h_dealt / initial_total_hp) * wave_crystal_pool * yield_mult

                t += dt
                wave_elapsed += dt

            if wave_hp > 0 or shield_hp > 0:
                cleared_all = False
                break
            # Wave clear bonus
            crystals += (6 + w * 2.5) * (1.5 if is_boss else 1.0)

        if cleared_all:
            boss3_clear_count += 1
            clear_times.append(t)
            if len(upgrade_timestamps) > 2:
                diffs = [upgrade_timestamps[i] - upgrade_timestamps[i - 1] for i in range(1, len(upgrade_timestamps))]
                mean_upgrade_intervals.append(statistics.mean(diffs))

    clear_times.sort()
    return {
        "n_runs": n_runs,
        "demo_15wave_clear_rate": round(boss3_clear_count / n_runs, 4),
        "median_clear_time_sec": round(statistics.median(clear_times), 1) if clear_times else None,
        "p10_p90_clear_time_sec": [round(clear_times[int(0.1 * len(clear_times))], 1), round(clear_times[int(0.9 * len(clear_times))], 1)] if clear_times else None,
        "median_upgrade_interval_sec": round(statistics.median(mean_upgrade_intervals), 2) if mean_upgrade_intervals else None,
    }


def eval_board_game_b(grid: list[dict | None], chips: list[str], floor: int, swap_smart: bool, rng: random.Random) -> tuple[int, list[dict | None]]:
    """
    4x4 grid (indices 0..15).
    Floor 3 Boss: top row (0..3) frozen!
    Floor 6 Boss: red operators suppressed!
    """
    # Optional 1 tactical swap before resolution
    if swap_smart:
        if floor == 3:
            # Swap strongest non-white operator out of frozen row 0..3 into rows 4..15
            frozen_good = [i for i in range(4) if grid[i] and grid[i]["id"] != "white"]
            active_weak = [i for i in range(4, 16) if (not grid[i] or grid[i]["id"] == "white")]
            if frozen_good and active_weak:
                a, b = frozen_good[0], active_weak[0]
                grid[a], grid[b] = grid[b], grid[a]
        else:
            # Try putting 'echo' right after high-value operator ('devour', 'blast', 'crimson', 'furnace')
            echo_idx = [i for i in range(16) if grid[i] and grid[i]["id"] == "echo" and (i % 4 == 0 or not grid[i - 1] or grid[i - 1]["id"] == "white")]
            high_idx = [i for i in range(16) if grid[i] and grid[i]["id"] in ("blast", "devour", "furnace", "crimson") and (i % 4 < 3)]
            if echo_idx and high_idx:
                e = echo_idx[0]
                target_slot = high_idx[0] + 1
                if e != target_slot:
                    grid[e], grid[target_slot] = grid[target_slot], grid[e]

    def is_active(idx: int) -> bool:
        if idx < 0 or idx >= 16 or grid[idx] is None:
            return False
        if floor == 3 and idx < 4:
            return False
        if floor == 6 and grid[idx]["color"] == "red":
            return False
        return True

    S = 0.0
    M = 1.0
    retriggers = 0
    destroys = 0
    triggered_count = 0

    def trigger_cell(idx: int, allow_retrigger: bool = True) -> None:
        nonlocal S, M, retriggers, destroys, triggered_count
        if not is_active(idx):
            return
        op = grid[idx]
        assert op is not None
        r, c = divmod(idx, 4)
        neighbors = []
        for nr, nc in ((r - 1, c), (r + 1, c), (r, c - 1), (r, c + 1)):
            if 0 <= nr < 4 and 0 <= nc < 4 and is_active(nr * 4 + nc):
                neighbors.append(nr * 4 + nc)

        oid = op["id"]
        triggered_count += 1
        if oid == "white":
            S += 10
        elif oid == "crimson":
            S += 22
        elif oid == "tide":
            row_cnt = sum(1 for cc in range(4) if is_active(r * 4 + cc))
            S += 8 * row_cnt
        elif oid == "sprout":
            S += 10 + 6 * len(neighbors)
        elif oid == "twin":
            same_row = any(cc != c and is_active(r * 4 + cc) and grid[r * 4 + cc]["id"] == "twin" for cc in range(4))
            S += 34 if same_row else 13
        elif oid == "charge":
            S += 4 * triggered_count
        elif oid == "devour":
            # Permanently devours an adjacent white/basic node if present!
            victim = next((nb for nb in neighbors if grid[nb] and grid[nb]["id"] in ("white", "sprout", "crimson")), None)
            if victim is not None:
                op["perm_base"] = op.get("perm_base", 16) + 12
                grid[victim] = None
                destroys += 1
            S += op.get("perm_base", 16)
        elif oid == "blast":
            M *= 1.80
            op["_self_destruct"] = True
            destroys += 1
        elif oid == "furnace":
            M *= (1.0 + 0.16 * len(neighbors))
            S += 10
        elif oid == "terminal":
            S += 18
            if c == 3:
                M *= 1.45
        elif oid == "prism_amp":
            M += 0.55
            S += 8
        elif oid == "echo" and allow_retrigger:
            S += 6
            if c > 0 and is_active(idx - 1):
                retriggers += 1
                trigger_cell(idx - 1, allow_retrigger=False)
        elif oid == "mirror" and allow_retrigger:
            S += 6
            if r > 0 and is_active(idx - 4):
                retriggers += 1
                trigger_cell(idx - 4, allow_retrigger=False)

    for i in range(16):
        trigger_cell(i, allow_retrigger=True)

    active_n = sum(1 for i in range(16) if is_active(i))
    X = S * M
    # Apply Relic Chips in EXACT left-to-right user order!
    for ch in chips:
        if ch == "base_pad":
            X += 75
        elif ch == "dense_pad":
            X += 7 * active_n
        elif ch == "echo_pad":
            X += 40 * retriggers
        elif ch == "ash_pad":
            X += 55 * destroys
        elif ch == "amp_mult":
            X *= 1.35
        elif ch == "full_mult":
            if active_n >= 12:
                X *= 1.45
        elif ch == "quake_mult":
            X *= (1.0 + 0.22 * retriggers)
        elif ch == "sac_mult":
            X *= (1.0 + 0.30 * destroys)
        elif ch == "gate_mult":
            if X >= 320:
                X *= 1.50

    surviving = [op for op in grid if op is not None and not op.get("_self_destruct")]
    return int(X), surviving


def simulate_game_b_policy(policy: str, n_runs: int = 5000, seed: int = 20261222) -> dict:
    rng = random.Random(seed + (0 if policy == "random" else 999))
    targets = [480, 740, 960, 1520, 2250, 3200]
    op_pool = [
        ("crimson", "red"), ("tide", "blue"), ("sprout", "green"), ("twin", "blue"),
        ("charge", "gold"), ("devour", "purple"), ("blast", "red"), ("furnace", "red"),
        ("terminal", "cyan"), ("prism_amp", "cyan"), ("echo", "gold"), ("mirror", "gold"),
    ]
    add_chips = {"base_pad", "dense_pad", "echo_pad", "ash_pad"}
    all_chips = ["base_pad", "dense_pad", "echo_pad", "ash_pad", "amp_mult", "full_mult", "quake_mult", "sac_mult", "gate_mult"]

    floor_reaches = [0] * 7
    floor6_scores = []

    for _ in range(n_runs):
        deck = [{"id": "white", "color": "white"} for _ in range(14)] + [
            {"id": "crimson", "color": "red"},
            {"id": "prism_amp", "color": "cyan"},
        ]
        chips: list[str] = []
        coins = 4
        won_run = True

        for f_idx, target in enumerate(targets, start=1):
            floor_reaches[f_idx - 1] += 1
            total_score = 0
            used_throws = 0
            for throw in range(4):
                used_throws += 1
                sample = list(deck)
                rng.shuffle(sample)
                board_cards = [dict(c) for c in sample[:16]]
                while len(board_cards) < 16:
                    board_cards.append(None)
                rng.shuffle(board_cards)

                sc, survivors = eval_board_game_b(board_cards, chips, f_idx, swap_smart=(policy == "smart"), rng=rng)
                # Sync permanent growth / blast destruction back to deck
                if len(deck) <= 16:
                    deck = survivors + [c for c in deck[16:]]
                total_score += sc
                if total_score >= target:
                    break

            if f_idx == 6:
                floor6_scores.append(total_score)

            if total_score < target:
                won_run = False
                break

            coins += 5 + (4 - used_throws) * 2
            # Draft 1 of 3 operators
            choices = rng.sample(op_pool, 3)
            if policy == "smart":
                # Prefer non-red before Floor 6 Boss (Red Silence!), prefer mult/echo/devour
                prio_order = {"prism_amp": 9, "echo": 9, "mirror": 8, "terminal": 8, "devour": 8, "tide": 7, "furnace": 6, "blast": 5, "twin": 5, "sprout": 5, "charge": 5, "crimson": 4}
                choices.sort(key=lambda x: prio_order[x[0]] - (4 if f_idx >= 4 and x[1] == "red" else 0), reverse=True)
                pick = choices[0]
            else:
                pick = rng.choice(choices)
            deck.append({"id": pick[0], "color": pick[1]})

            # Shop: purge white card (3 coins) & buy relic chip (6 coins)
            if policy == "smart":
                whites = [i for i, c in enumerate(deck) if c["id"] == "white"]
                if coins >= 3 and whites and len(deck) > 13:
                    deck.pop(whites[0])
                    coins -= 3
            shop_chips = rng.sample([c for c in all_chips if c not in chips], min(3, len(all_chips) - len(chips)))
            if shop_chips and coins >= 6 and len(chips) < 5:
                if policy == "smart":
                    # Pick 1-2 add chips early, then mult chips, AND sort +Add LEFT, xMult RIGHT!
                    has_add = any(c in add_chips for c in chips)
                    shop_chips.sort(key=lambda c: (10 if (not has_add and c in add_chips) else (9 if c not in add_chips else 6)), reverse=True)
                    chips.append(shop_chips[0])
                    coins -= 6
                    chips.sort(key=lambda c: (0 if c in add_chips else 1))
                else:
                    chips.append(rng.choice(shop_chips))
                    coins -= 6
                    rng.shuffle(chips)

        if won_run:
            floor_reaches[6] += 1

    return {
        "policy": policy,
        "n_runs": n_runs,
        "demo_6floor_clear_rate": round(floor_reaches[6] / n_runs, 4),
        "floor_survival_curve": [round(x / n_runs, 4) for x in floor_reaches],
        "median_floor6_score": int(statistics.median(floor6_scores)) if floor6_scores else 0,
    }


def main() -> None:
    out_dir = Path(__file__).resolve().parent
    res_a = simulate_game_a(10000)
    res_b_rand = simulate_game_b_policy("random", 5000)
    res_b_smart = simulate_game_b_policy("smart", 5000)
    report = {
        "game_a_prism_pulse_10k": res_a,
        "game_b_orderflux_random_5k": res_b_rand,
        "game_b_orderflux_smart_synergy_5k": res_b_smart,
    }
    (out_dir / "monte_carlo_balance_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
