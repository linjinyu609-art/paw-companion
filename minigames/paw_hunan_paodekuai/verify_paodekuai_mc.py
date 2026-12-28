#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
paw_hunan_paodekuai/verify_paodekuai_mc.py
《萌爪湘味·十六张跑得快》确定性规则单测 (>= 110 条) + Node <-> Python 跨语言逐手一致性校验 + 10,000 局轮换座位蒙特卡洛验平。
"""
from __future__ import annotations

import argparse
import concurrent.futures
import copy
import itertools
import json
import math
import os
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import time

GAME_ID = "paw_hunan_paodekuai"
SUITS = ("S", "H", "C", "D")
SUIT_POWER = {"S": 4, "H": 3, "C": 2, "D": 1}
RANK_TEXT = {
    3: "3",
    4: "4",
    5: "5",
    6: "6",
    7: "7",
    8: "8",
    9: "9",
    10: "10",
    11: "J",
    12: "Q",
    13: "K",
    14: "A",
    15: "2",
}
POW5 = tuple(5 ** i for i in range(13))
MASK32 = 0xFFFFFFFF

LEAD_ORDER = {
    "STRAIGHT": 0,
    "CONSECUTIVE_PAIRS": 1,
    "AIRPLANE": 2,
    "AIRPLANE_TAIL": 2,
    "TRIPLE_WITH_TWO": 3,
    "TRIPLE_TAIL": 3,
    "PAIR": 4,
    "SINGLE": 5,
    "BOMB": 6,
}

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[3]


def create_deck():
    result = []
    for power in range(3, 16):
        for suit in SUITS:
            if power == 14 and suit == "S":
                continue
            if power == 15 and suit != "S":
                continue
            rank = RANK_TEXT.get(power, str(power))
            result.append({
                "id": suit + rank,
                "suit": suit,
                "rank": rank,
                "power": power,
            })
    return result


DECK = create_deck()
CARD_MAP = {c["id"]: c for c in DECK}


class Mulberry32:
    def __init__(self, seed):
        self.a = int(seed) & MASK32

    def __call__(self):
        self.a = (self.a + 0x6D2B79F5) & MASK32
        t = self.a
        t = ((t ^ (t >> 15)) * (t | 1)) & MASK32
        t = (t ^ ((t + (((t ^ (t >> 7)) * (t | 61)) & MASK32)) & MASK32)) & MASK32
        return ((t ^ (t >> 14)) & MASK32) / 4294967296


def normalize_cards(cards):
    if not isinstance(cards, list):
        return None
    ids = []
    for card in cards:
        if isinstance(card, str):
            card_id = card
        elif isinstance(card, dict):
            card_id = card.get("id")
        else:
            return None
        if not isinstance(card_id, str) or card_id not in CARD_MAP:
            return None
        ids.append(card_id)
    if len(ids) != len(set(ids)):
        return None
    return [CARD_MAP[card_id] for card_id in ids]


def sort_cards(cards):
    normalized = normalize_cards(cards)
    if normalized is None:
        raise ValueError("牌集合无效")
    return [
        dict(c)
        for c in sorted(normalized, key=lambda c: (-c["power"], -SUIT_POWER[c["suit"]]))
    ]


def counts_of(cards):
    result = [0] * 13
    for card in cards:
        result[card["power"] - 3] += 1
    return result


def encode_counts(counts):
    return sum(n * POW5[i] for i, n in enumerate(counts))


def decode_counts(code):
    result = []
    for _ in range(13):
        result.append(code % 5)
        code //= 5
    return result


def play_label(kind, power, size, main_length):
    r_text = RANK_TEXT.get(power, str(power))
    if kind == "SINGLE":
        return f"单{r_text}"
    if kind == "PAIR":
        return f"对{r_text}"
    if kind == "CONSECUTIVE_PAIRS":
        return f"{main_length}连对"
    if kind == "STRAIGHT":
        return f"{size}张顺子"
    if kind == "TRIPLE_WITH_TWO":
        return "三带二"
    if kind == "TRIPLE_TAIL":
        return "尾手三不带" if size == 3 else "尾手三带一"
    if kind == "AIRPLANE":
        return f"{main_length}连飞机"
    if kind == "AIRPLANE_TAIL":
        return "尾手飞机"
    if kind == "BOMB":
        return "三A王牌炸" if power == 14 else f"四{r_text}炸弹"
    return kind


def descriptor(kind, power, size, main_length=1):
    return {
        "type": kind,
        "power": power,
        "size": size,
        "mainLength": main_length,
        "bombPower": power if kind == "BOMB" else 0,
        "label": play_label(kind, power, size, main_length),
    }


def consecutive(indices):
    return all(index == 0 or value == indices[index - 1] + 1 for index, value in enumerate(indices))


def classify_counts(counts, is_last_hand=False, is_free_lead=True):
    n = sum(counts)
    if not n:
        return None
    occupied = [i for i, amount in enumerate(counts) if amount]

    if n == 4 and len(occupied) == 1 and occupied[0] <= 10:
        return descriptor("BOMB", occupied[0] + 3, n)
    if n == 3 and counts[11] == 3:
        return descriptor("BOMB", 14, n)
    if n == 1:
        return descriptor("SINGLE", occupied[0] + 3, n)
    if n == 2 and len(occupied) == 1:
        return descriptor("PAIR", occupied[0] + 3, n)
    if (
        n >= 4
        and n % 2 == 0
        and len(occupied) == n // 2
        and all(i <= 11 and counts[i] == 2 for i in occupied)
        and consecutive(occupied)
    ):
        return descriptor("CONSECUTIVE_PAIRS", occupied[-1] + 3, n, len(occupied))
    if (
        n >= 5
        and len(occupied) == n
        and all(i <= 11 for i in occupied)
        and consecutive(occupied)
    ):
        return descriptor("STRAIGHT", occupied[-1] + 3, n, len(occupied))

    if 4 in counts or counts[11] == 3:
        return None

    tail_allowed = is_last_hand and is_free_lead
    candidates = []
    for k in range(2, 6):
        regular = n == 5 * k
        tail = tail_allowed and 3 * k <= n < 5 * k
        if not regular and not tail:
            continue
        for start in range(0, 12 - k):
            if all(counts[i] == 3 for i in range(start, start + k)):
                candidates.append(
                    descriptor("AIRPLANE" if regular else "AIRPLANE_TAIL", start + k + 2, n, k)
                )
    if candidates:
        candidates.sort(key=lambda p: (-p["mainLength"], -p["power"]))
        return candidates[0]

    triples = [i for i in occupied if i <= 10 and counts[i] == 3]
    if len(triples) == 1:
        if n == 5:
            return descriptor("TRIPLE_WITH_TWO", triples[0] + 3, n)
        if tail_allowed and n in (3, 4):
            return descriptor("TRIPLE_TAIL", triples[0] + 3, n)
    return None


def classify_play(cards, isLastHand=False, isFreeLead=True):
    normalized = normalize_cards(cards)
    if normalized is None:
        return None
    result = classify_counts(counts_of(normalized), isLastHand, isFreeLead)
    if result is None:
        return None
    result["cardIds"] = sorted(c["id"] for c in normalized)
    return result


def can_beat(candidate, target):
    if candidate is None:
        return False
    if target is None:
        return True
    if candidate["type"] in ("TRIPLE_TAIL", "AIRPLANE_TAIL"):
        return False
    if candidate["type"] == "BOMB":
        return target["type"] != "BOMB" or candidate["bombPower"] > target["bombPower"]
    if target["type"] == "BOMB":
        return False
    return (
        candidate["type"] == target["type"]
        and candidate["size"] == target["size"]
        and candidate["mainLength"] == target["mainLength"]
        and candidate["power"] > target["power"]
    )


def rank_templates(hand_counts, include_tails):
    found = {}

    def emit(counts):
        code = encode_counts(counts)
        if code in found:
            return
        play = classify_counts(counts, False, True)
        tail = False
        if play is None and include_tails:
            play = classify_counts(counts, True, True)
            tail = play is not None
        if play is not None:
            found[code] = {
                "counts": tuple(counts),
                "code": code,
                "play": play,
                "tail": tail,
                "size": sum(counts),
            }

    for i in range(13):
        for amount in (1, 2, 4):
            if hand_counts[i] >= amount:
                counts = [0] * 13
                counts[i] = amount
                emit(counts)

    if hand_counts[11] == 3:
        counts = [0] * 13
        counts[11] = 3
        emit(counts)

    for amount in (1, 2):
        minimum = 5 if amount == 1 else 2
        for start in range(12):
            counts = [0] * 13
            for end in range(start, 12):
                if hand_counts[end] < amount:
                    break
                counts[end] = amount
                if end - start + 1 >= minimum:
                    emit(counts)

    total = sum(hand_counts)
    for k in range(1, 6):
        if 3 * k > total:
            break
        for start in range(0, 12 - k):
            core = [0] * 13
            if any(hand_counts[i] < 3 for i in range(start, start + k)):
                continue
            for i in range(start, start + k):
                core[i] = 3
            caps = [
                0 if core[i] else min(hand_counts[i], 2 if i == 11 else 3)
                for i in range(13)
            ]
            suffix = [0] * 14
            for i in range(12, -1, -1):
                suffix[i] = suffix[i + 1] + caps[i]

            def wings(index, left):
                if left < 0 or left > suffix[index]:
                    return
                if index == 13:
                    if left == 0:
                        emit(core)
                    return
                base = core[index]
                for amount in range(min(caps[index], left) + 1):
                    core[index] = base + amount
                    wings(index + 1, left - amount)
                core[index] = base

            low = 0 if include_tails else 2 * k
            for wing_count in range(low, 2 * k + 1):
                if 3 * k + wing_count <= total:
                    wings(0, wing_count)

    return list(found.values())


def play_key(play):
    return play["type"] + ":" + ",".join(play["cardIds"])


def legal_from_view(view, compact=False):
    if view["winnerSeat"] is not None or view["currentSeat"] != view["seat"]:
        return []
    hand = normalize_cards(view["hand"])
    if not hand:
        return []
    counts = counts_of(hand)
    groups = [[] for _ in range(13)]
    for card in hand:
        groups[card["power"] - 3].append(card["id"])
    for group in groups:
        group.sort()

    free = view["trickLead"] is None
    target = None if free else view["trickLead"]["play"]
    next_single = view["handCounts"][(view["seat"] + 1) % 3] == 1
    max_power = max(c["power"] for c in hand)
    first = view["isFirstPlayOfRound"]
    result = []

    for template in rank_templates(counts, free):
        play = classify_counts(template["counts"], template["size"] == len(hand), free)
        if play is None or not can_beat(play, target):
            continue
        if play["type"] == "SINGLE" and next_single and play["power"] != max_power:
            continue
        if first and template["counts"][0] == 0:
            continue

        choices = []
        valid = True
        for i in range(13):
            amount = template["counts"][i]
            if not amount:
                continue
            variants = list(itertools.combinations(groups[i], amount))
            if first and i == 0:
                variants = [v for v in variants if "S3" in v]
            if compact:
                variants = variants[:1]
            if not variants:
                valid = False
            choices.append(variants)
        if not valid:
            continue

        for selected in itertools.product(*choices):
            ids = sorted(card_id for variant in selected for card_id in variant)
            item = dict(play)
            item["cardIds"] = ids
            result.append(item)

    result.sort(key=play_key)
    return result


def game_view(game, seat):
    return {
        "seat": seat,
        "hand": game["players"][seat]["hand"],
        "handCounts": [len(p["hand"]) for p in game["players"]],
        "trickLead": game["trickLead"],
        "isFirstPlayOfRound": game["isFirstPlayOfRound"],
        "currentSeat": game["currentSeat"],
        "winnerSeat": game["winnerSeat"],
    }


def get_legal_plays(game, seat, compact=False):
    if type(seat) is not int or seat not in range(3):
        return []
    return legal_from_view(game_view(game, seat), compact)


def create_game(seed, human_char_id="whale"):
    ids = ["whale", "cat", "fox"]
    human = human_char_id if human_char_id in ids else "whale"
    chars = [human] + [value for value in ids if value != human]
    deck = create_deck()
    rng = Mulberry32(seed)
    for i in range(len(deck) - 1, 0, -1):
        j = int(rng() * (i + 1))
        deck[i], deck[j] = deck[j], deck[i]
    players = [
        {
            "seat": seat,
            "characterId": chars[seat],
            "hand": sort_cards(deck[seat * 16:(seat + 1) * 16]),
        }
        for seat in range(3)
    ]
    current = next(p["seat"] for p in players if any(c["id"] == "S3" for c in p["hand"]))
    return {
        "gameId": GAME_ID,
        "players": players,
        "currentSeat": current,
        "isFirstPlayOfRound": True,
        "trickLead": None,
        "consecutivePasses": 0,
        "playedHistory": [],
        "actionCount": 0,
        "winnerSeat": None,
        "winnerScore": 0,
        "remainingScores": [0, 0, 0],
    }


def build_observation(game, seat, compact=False):
    if type(seat) is not int or seat not in range(3):
        raise ValueError("座位无效")
    view = copy.deepcopy(game_view(game, seat))
    view["playedHistory"] = copy.deepcopy(game["playedHistory"])
    view["legalPlays"] = legal_from_view(view, compact)
    return view


def remaining_score(n):
    if n <= 1:
        return 0
    return 32 if n == 16 else n


def apply_action(game, seat, action):
    def reject(reason):
        return {"ok": False, "reason": reason}

    if not isinstance(action, dict):
        return reject("行动格式无效")
    if game["winnerSeat"] is not None:
        return reject("本局已结束")
    if seat != game["currentSeat"]:
        return reject("尚未轮到该座位")

    if action.get("type") == "PASS":
        if game["trickLead"] is None:
            return reject("自由领出时不能要不起")
        if legal_from_view(game_view(game, seat), True):
            return reject("有可压制的牌，须接牌")
        game["actionCount"] += 1
        game["consecutivePasses"] += 1
        if game["consecutivePasses"] == 2:
            leader = game["trickLead"]["seat"]
            game["trickLead"] = None
            game["consecutivePasses"] = 0
            game["currentSeat"] = leader
        else:
            game["currentSeat"] = (seat + 1) % 3
        return {"ok": True}

    if action.get("type") != "PLAY" or not isinstance(action.get("cardIds"), list):
        return reject("行动格式无效")
    ids = list(action["cardIds"])
    if any(not isinstance(card_id, str) for card_id in ids):
        return reject("牌标识无效")
    if not ids or len(ids) != len(set(ids)):
        return reject("牌集合为空或重复")

    hand = game["players"][seat]["hand"]
    held = {c["id"] for c in hand}
    if any(card_id not in held for card_id in ids):
        return reject("所选牌不在手中")
    free = game["trickLead"] is None
    play = classify_play(
        ids,
        isLastHand=len(ids) == len(hand),
        isFreeLead=free,
    )
    if play is None:
        return reject("所选牌型不合法")
    if game["isFirstPlayOfRound"] and "S3" not in ids:
        return reject("首手须含黑桃3")
    if (
        len(game["players"][(seat + 1) % 3]["hand"]) == 1
        and play["type"] == "SINGLE"
        and play["power"] != max(c["power"] for c in hand)
    ):
        return reject("下家报单时须顶最大单张")
    if not can_beat(play, None if free else game["trickLead"]["play"]):
        return reject("这手牌不能压制桌面")

    removed = set(ids)
    game["players"][seat]["hand"] = [c for c in hand if c["id"] not in removed]
    game["trickLead"] = {"seat": seat, "play": play}
    game["isFirstPlayOfRound"] = False
    game["consecutivePasses"] = 0
    game["actionCount"] += 1
    game["playedHistory"].append({
        "seat": seat,
        "cardIds": list(play["cardIds"]),
        "play": copy.deepcopy(play),
    })

    if not game["players"][seat]["hand"]:
        game["winnerSeat"] = seat
        game["remainingScores"] = [
            0 if i == seat else remaining_score(len(p["hand"]))
            for i, p in enumerate(game["players"])
        ]
        game["winnerScore"] = sum(game["remainingScores"])
        game["currentSeat"] = seat
    else:
        game["currentSeat"] = (seat + 1) % 3
    return {"ok": True}


def to_action(play):
    if play is None:
        return {"type": "PASS"}
    return {"type": "PLAY", "cardIds": list(play["cardIds"])}


def choose_random(obs, rng):
    plays = obs["legalPlays"]
    if not plays:
        return {"type": "PASS"}
    value = rng()
    return to_action(plays[int(value * len(plays))])


def play_counts(play):
    return counts_of([CARD_MAP[card_id] for card_id in play["cardIds"]])


def split_bomb_count(hand_counts, selected):
    result = 0
    for i in range(13):
        bomb = hand_counts[i] == 4 or (i == 11 and hand_counts[i] == 3)
        if bomb and 0 < selected[i] < hand_counts[i]:
            result += 1
    return result


def choose_baseline(obs):
    if not obs["legalPlays"]:
        return {"type": "PASS"}
    counts = counts_of(normalize_cards(obs["hand"]))
    free = obs["trickLead"] is None
    next_single = obs["handCounts"][(obs["seat"] + 1) % 3] == 1

    def rank(play):
        split = split_bomb_count(counts, play_counts(play))
        if not free:
            same = play["type"] == obs["trickLead"]["play"]["type"]
            return (split, 0 if same else 1, play["power"], play["size"], play_key(play))
        return (
            -1 if play["size"] == len(obs["hand"]) else 0,
            split,
            1 if next_single and play["size"] == 1 else 0,
            LEAD_ORDER[play["type"]],
            -play["size"],
            play["power"],
            play_key(play),
        )

    return to_action(min(obs["legalPlays"], key=rank))


class Planner:
    def __init__(self, hand_counts):
        self.templates = rank_templates(hand_counts, True)
        self.templates.sort(key=lambda t: (-t["size"], t["code"]))
        self.by_rank = [[] for _ in range(13)]
        for template in self.templates:
            for i in range(13):
                if template["counts"][i]:
                    self.by_rank[i].append(template)
        self.memo = {}

    def solve(self, code, tail_allowed=True):
        if code == 0:
            return 0
        key = code * 2 + int(tail_allowed)
        if key in self.memo:
            return self.memo[key]
        counts = decode_counts(code)
        first = next(i for i, n in enumerate(counts) if n)
        n = sum(counts)
        candidates = [
            t
            for t in self.by_rank[first]
            if (not t["tail"] or tail_allowed)
            and all(v <= counts[i] for i, v in enumerate(t["counts"]))
        ]
        best = n
        max_size = max(t["size"] for t in candidates)
        lower = (n + max_size - 1) // max_size
        for template in candidates:
            next_value = 1 + self.solve(
                code - template["code"],
                tail_allowed and not template["tail"],
            )
            if next_value < best:
                best = next_value
            if best == lower:
                break
        self.memo[key] = best
        return best


def master_powers(obs, own_counts):
    seen = [0] * 13
    for entry in obs["playedHistory"]:
        for card_id in entry["cardIds"]:
            seen[CARD_MAP[card_id]["power"] - 3] += 1
    total = [4] * 11 + [3, 1]
    result = set()
    higher_outside = 0
    for i in range(12, -1, -1):
        if own_counts[i] and higher_outside == 0:
            result.add(i + 3)
        higher_outside += max(0, total[i] - seen[i] - own_counts[i])
    return result


def skilled_ranked(obs):
    if not obs["legalPlays"]:
        return []
    own = counts_of(normalize_cards(obs["hand"]))
    own_code = encode_counts(own)
    planner = Planner(own)
    masters = master_powers(obs, own)
    free = obs["trickLead"] is None
    next_count = obs["handCounts"][(obs["seat"] + 1) % 3]
    danger = next_count <= 3
    rank_cache = {}

    def rank(play):
        selected = play_counts(play)
        code = encode_counts(selected)
        if code not in rank_cache:
            rest = own_code - code
            if rest == 0:
                rank_cache[code] = (-1000000, 0, 0)
            else:
                turns = planner.solve(rest)
                split = split_bomb_count(own, selected)
                bomb = play["type"] == "BOMB"
                master = play["type"] == "SINGLE" and play["power"] in masters
                secure = bomb or master
                value = turns * 100 + split * 180

                if free:
                    value -= play["size"] * 3
                    value += 16 if secure else 0
                    value += 10 if play["power"] >= 14 and not secure else 0
                    if turns == 1 and secure:
                        value -= 125
                    if danger:
                        if play["size"] > next_count:
                            value -= 50
                        if play["type"] == "SINGLE":
                            value += 70 - play["power"] * 6
                        if bomb:
                            value -= 20
                else:
                    value += play["power"] * 0.3 + (28 if bomb else 0)
                    if turns <= 1 and secure:
                        value -= 90
                    if danger:
                        value -= play["power"] * 3
                        if bomb:
                            value -= 55

                rank_cache[code] = (value, turns, -play["size"])
        return rank_cache[code] + (play["power"], play_key(play))

    return sorted(obs["legalPlays"], key=rank)


def choose_skilled(obs):
    ranked = skilled_ranked(obs)
    return to_action(ranked[0] if ranked else None)


def coins_for_run(game, seat=0):
    if game["winnerSeat"] == seat:
        return min(50, 28 + game["winnerScore"] // 2)
    return max(14, 22 - len(game["players"][seat]["hand"]) // 2)


class Checks:
    def __init__(self):
        self.total = 0
        self.passed = 0
        self.failures = []

    def check(self, condition, name):
        self.total += 1
        if condition:
            self.passed += 1
        else:
            self.failures.append(name)

    def equal(self, actual, expected, name):
        self.check(actual == expected, name)


def rank_ids(power, amount):
    cards = [c["id"] for c in DECK if c["power"] == power]
    return cards[:amount]


def sequence_ids(start, length, amount=1):
    return [
        card_id
        for power in range(start, start + length)
        for card_id in rank_ids(power, amount)
    ]


def fixture(hands, current=0, lead=None, first=False):
    game = create_game(1)
    game["players"] = [
        {
            "seat": seat,
            "characterId": ("whale", "cat", "fox")[seat],
            "hand": sort_cards(list(ids)),
        }
        for seat, ids in enumerate(hands)
    ]
    game["currentSeat"] = current
    game["trickLead"] = copy.deepcopy(lead)
    game["isFirstPlayOfRound"] = first
    game["playedHistory"] = []
    game["consecutivePasses"] = 0
    game["actionCount"] = 0
    game["winnerSeat"] = None
    game["winnerScore"] = 0
    game["remainingScores"] = [0, 0, 0]
    return game


def lead_of(ids, seat=2):
    return {"seat": seat, "play": classify_play(list(ids))}


def rejected_without_change(checks, game, seat, action, name):
    before = copy.deepcopy(game)
    result = apply_action(game, seat, action)
    checks.check(not result["ok"] and game == before, name)


def unit_tests():
    checks = Checks()
    cases = []

    def classify_case(ids, expected_type, name, **options):
        result = classify_play(list(ids), **options)
        checks.equal(None if result is None else result["type"], expected_type, name)
        cases.append({"cards": list(ids), "options": options, "expected": result})
        return result

    checks.equal(len(DECK), 48, "牌堆张数")
    checks.equal(len(CARD_MAP), 48, "牌标识唯一")
    checks.equal({c["id"] for c in DECK if c["power"] == 15}, {"S2"}, "唯一的2")
    checks.equal({c["id"] for c in DECK if c["power"] == 14}, {"HA", "CA", "DA"}, "三张A")
    checks.check("SA" not in CARD_MAP, "移除黑桃A")

    for power in range(3, 14):
        checks.equal(len(rank_ids(power, 4)), 4, "普通点数完整-" + str(power))

    for card in DECK:
        result = classify_case([card["id"]], "SINGLE", "单张-" + card["id"])
        checks.equal(result["power"], card["power"], "单张点数-" + card["id"])

    for power in range(3, 15):
        cards = rank_ids(power, 4)
        for pair in itertools.combinations(cards, 2):
            classify_case(pair, "PAIR", "对子-" + "-".join(pair))

    for length in range(2, 7):
        for start in range(3, 16 - length):
            classify_case(
                sequence_ids(start, length, 2),
                "CONSECUTIVE_PAIRS",
                f"连对-{start}-{length}",
            )

    for length in range(5, 13):
        for start in range(3, 16 - length):
            classify_case(sequence_ids(start, length), "STRAIGHT", f"顺子-{start}-{length}")

    classify_case(["SJ", "SQ", "SK", "HA", "S2"], None, "含2顺子无效")
    classify_case(["S3", "S4", "S5", "S7", "S8"], None, "断顺无效")
    classify_case(["S3", "S4", "S5", "S6"], None, "四张不成顺")
    classify_case(["SK", "HK", "HA", "CA", "S2"], None, "含2连对无效")
    classify_case(["S3", "H3", "S5", "H5"], None, "断连对无效")
    classify_case(["S3", "S3"], None, "重复牌无效")
    classify_case(["SA"], None, "不在牌堆无效")
    classify_case([], None, "空牌无效")

    for power in range(3, 14):
        main = rank_ids(power, 3)
        others = [c["id"] for c in DECK if c["power"] != power]
        classify_case(main + others[:2], "TRIPLE_WITH_TWO", f"三带二-{power}")
        classify_case(main, None, f"非尾手三张-{power}")
        classify_case(main, "TRIPLE_TAIL", f"尾手三张-{power}", isLastHand=True, isFreeLead=True)
        classify_case(main + others[:1], "TRIPLE_TAIL", f"尾手四张-{power}", isLastHand=True, isFreeLead=True)
        classify_case(main, None, f"跟牌三张-{power}", isLastHand=True, isFreeLead=False)
        classify_case(main + others[:1], None, f"跟牌四张-{power}", isLastHand=True, isFreeLead=False)

    for power in range(3, 14):
        bomb = classify_case(rank_ids(power, 4), "BOMB", f"四张炸-{power}")
        checks.equal(bomb["bombPower"], power, f"炸弹点数-{power}")

    aaa = rank_ids(14, 3)
    biggest = classify_case(aaa, "BOMB", "三A最大")
    checks.equal(biggest["label"], "三A王牌炸", "三A标签")
    for power in range(3, 14):
        checks.check(can_beat(biggest, classify_play(rank_ids(power, 4))), f"三A压炸-{power}")
    classify_case(aaa + ["S3"], None, "三A不带一", isLastHand=True)
    classify_case(aaa + ["S3", "H3"], None, "三A不带二", isLastHand=True)
    classify_case(rank_ids(3, 4) + ["S4"], None, "四张不能作三带二")

    for k in (2, 3):
        for start in (3, 6, 9):
            if start + k - 1 > 13:
                continue
            core = sequence_ids(start, k, 3)
            wings = [c["id"] for c in DECK if c["power"] not in range(start, start + k)]
            picked = []
            per_rank = {}
            for card_id in wings:
                p = CARD_MAP[card_id]["power"]
                limit = 2 if p == 14 else 3
                if per_rank.get(p, 0) < limit:
                    picked.append(card_id)
                    per_rank[p] = per_rank.get(p, 0) + 1
                if len(picked) == 2 * k:
                    break
            classify_case(core + picked, "AIRPLANE", f"完整飞机-{start}-{k}")

    plane_core = sequence_ids(7, 2, 3)
    for amount in range(4):
        wings = ["S3", "H3", "S4"][:amount]
        classify_case(plane_core + wings, "AIRPLANE_TAIL", f"尾手飞机-{amount}", isLastHand=True, isFreeLead=True)
        classify_case(plane_core + wings, None, f"跟牌不能短飞机-{amount}", isLastHand=True, isFreeLead=False)

    classify_case(plane_core + rank_ids(3, 4), None, "飞机整手不能含四张")
    classify_case(plane_core + aaa + ["S3"], None, "飞机不能携带三A")
    long_tail = classify_case(sequence_ids(3, 4, 3), "AIRPLANE_TAIL", "尾手飞机最长解释", isLastHand=True)
    checks.equal(long_tail["mainLength"], 4, "飞机主牌组数")
    ambiguous = classify_case(sequence_ids(3, 3, 3) + ["S9"], "AIRPLANE", "多飞机解释选最高")
    checks.equal(ambiguous["power"], 5, "飞机主牌最高")

    low = classify_play(["S3"])
    equal = classify_play(["H3"])
    high = classify_play(["S4"])
    checks.check(not can_beat(equal, low), "同点单牌无花色压制")
    checks.check(can_beat(high, low), "高单压低单")
    checks.check(not can_beat(low, high), "低单不能压高单")
    checks.check(not can_beat(classify_play(sequence_ids(4, 6)), classify_play(sequence_ids(3, 5))), "顺子须同长度")
    checks.check(can_beat(classify_play(rank_ids(3, 4)), classify_play(["S2"])), "炸弹压单牌")
    checks.check(
        not can_beat(classify_play(rank_ids(5, 3), isLastHand=True), classify_play(rank_ids(4, 3) + ["S8", "H8"])),
        "短三张不能压三带二",
    )

    for seed in (0, 1, 2, 99, 123456789, MASK32):
        game = create_game(seed)
        checks.equal([len(p["hand"]) for p in game["players"]], [16, 16, 16], f"发牌数量-{seed}")
        checks.equal(len({c["id"] for p in game["players"] for c in p["hand"]}), 48, f"发牌无重复-{seed}")
        checks.check(any(c["id"] == "S3" for c in game["players"][game["currentSeat"]]["hand"]), f"黑桃3先行-{seed}")
        checks.check(all("S3" in p["cardIds"] for p in get_legal_plays(game, game["currentSeat"])), f"首手列表含黑桃3-{seed}")

    game = fixture([["S3", "H3", "S4"], ["S5", "H5"], ["S6", "H6"]], first=True)
    rejected_without_change(checks, game, 0, {"type": "PLAY", "cardIds": ["S4"]}, "首手缺黑桃3原子拒绝")
    checks.check(apply_action(game, 0, {"type": "PLAY", "cardIds": ["S3"]})["ok"], "黑桃3首出通过")

    game = fixture([["S5", "S7"], ["S8", "H8"], ["S9", "H9"]], lead=lead_of(["S4"]))
    rejected_without_change(checks, game, 0, {"type": "PASS"}, "有大必压")

    game = fixture([rank_ids(3, 4), ["S8", "H8"], ["S9", "H9"]], lead=lead_of(["S2"]))
    rejected_without_change(checks, game, 0, {"type": "PASS"}, "仅炸弹可压也不能过")
    checks.equal({p["type"] for p in get_legal_plays(game, 0)}, {"BOMB"}, "仅炸弹合法列表")

    game = fixture([["S3", "S4"], ["S5", "S6"], ["S2", "H8"]], lead=lead_of(["HA"]))
    checks.equal(get_legal_plays(game, 0), [], "无大牌空列表")
    checks.check(apply_action(game, 0, {"type": "PASS"})["ok"], "第一家过")
    checks.check(apply_action(game, 1, {"type": "PASS"})["ok"], "第二家过")
    checks.check(game["trickLead"] is None and game["currentSeat"] == 2, "两过清桌回领出者")

    for following in (False, True):
        game = fixture(
            [["S3", "S8", "S2"], ["S4"], ["S6", "H6"]],
            lead=lead_of(["S5"]) if following else None,
        )
        rejected_without_change(checks, game, 0, {"type": "PLAY", "cardIds": ["S8"]}, f"报单禁小单-{following}")
        singles = [p for p in get_legal_plays(game, 0) if p["type"] == "SINGLE"]
        checks.equal([p["power"] for p in singles], [15], f"报单合法最大单-{following}")
        checks.check(apply_action(game, 0, {"type": "PLAY", "cardIds": ["S2"]})["ok"], f"报单顶大通过-{following}")

    game = fixture([["S3", "H3", "S8"], ["S4"], ["S6", "H6"]])
    checks.check(apply_action(game, 0, {"type": "PLAY", "cardIds": ["S3", "H3"]})["ok"], "报单允许对子")
    game = fixture([sequence_ids(3, 5) + ["S2"], ["S9"], ["SJ", "HJ"]])
    checks.check(apply_action(game, 0, {"type": "PLAY", "cardIds": sequence_ids(3, 5)})["ok"], "报单允许顺子")

    for n in range(1, 17):
        checks.equal(remaining_score(n), 0 if n == 1 else 32 if n == 16 else n, f"剩余果子-{n}")

    game = fixture([["S2"], ["HA"], [c["id"] for c in DECK if c["power"] <= 6]])
    checks.check(apply_action(game, 0, {"type": "PLAY", "cardIds": ["S2"]})["ok"], "出空即时终局")
    checks.equal(game["winnerSeat"], 0, "获胜座位")
    checks.equal(game["remainingScores"], [0, 0, 32], "终局计分")
    checks.equal(game["winnerScore"], 32, "终局总果子")
    checks.equal(coins_for_run(game, 0), 44, "获胜萌爪币")
    checks.equal(coins_for_run(game, 1), 22, "报单萌爪币")
    checks.equal(coins_for_run(game, 2), 14, "全手保底")
    rejected_without_change(checks, game, 0, {"type": "PASS"}, "终局不再行动")

    checks.check(checks.total >= 110, "测试数量门槛")
    return checks, cases


NODE_DRIVER = r"""
import fs from "node:fs";
import {
  createGame, buildPublicObservation, applyAction,
  chooseRandomLegalAction, chooseBaselineAiAction,
  chooseSkilledControlAction, getSmartHints,
  mulberry32, classifyPlay, coinsForPaodekuaiRun
} from "./game_core.mjs";

const req = JSON.parse(fs.readFileSync(0, "utf8"));
const classifications = req.cases.map(
  c => classifyPlay(c.cards, c.options)
);
const rngSamples = req.rngSeeds.map(seed => {
  const r = mulberry32(seed);
  return Array.from({length: 20}, () => r());
});
const trials = [];

for (const spec of req.trials) {
  const g = createGame(spec.seed);
  const initialHands = g.players.map(
    p => p.hand.map(c => c.id)
  );
  const rng = mulberry32((spec.seed ^ 0xA5A5A5A5) >>> 0);
  const turns = [];
  for (let step = 0; step < 200 && g.winnerSeat === null; step++) {
    const seat = g.currentSeat;
    const obs = buildPublicObservation(g, seat);
    let action;
    if (spec.mode === "mixed" && seat === step % 3) {
      action = chooseSkilledControlAction(obs);
      const hints = getSmartHints(g, seat);
      const first = hints.length
        ? {type: "PLAY", cardIds: hints[0].cardIds}
        : {type: "PASS"};
      if (JSON.stringify(action) !== JSON.stringify(first)) {
        throw new Error("提示首项不一致");
      }
    } else if (spec.mode === "mixed") {
      action = chooseBaselineAiAction(obs);
    } else {
      action = chooseRandomLegalAction(obs, rng);
    }
    const result = applyAction(g, seat, action);
    if (!result.ok) throw new Error(result.reason);
    turns.push({
      legal: obs.legalPlays,
      action,
      counts: g.players.map(p => p.hand.length),
      current: g.currentSeat,
      winner: g.winnerSeat,
      lead: g.trickLead
    });
  }
  if (g.winnerSeat === null) throw new Error("对局未终结");
  trials.push({
    initialHands, turns,
    winnerScore: g.winnerScore,
    remainingScores: g.remainingScores,
    coins: [0, 1, 2].map(s => coinsForPaodekuaiRun(g, s))
  });
}
process.stdout.write(JSON.stringify({
  classifications, rngSamples, trials
}));
"""


def cross_language_validation(cases, directory):
    specs = [
        {"seed": 8100 + i, "mode": "random" if i < 20 else "mixed"}
        for i in range(24)
    ]
    rng_seeds = [0, 1, 2, 987654321, MASK32]
    payload = {"cases": cases, "rngSeeds": rng_seeds, "trials": specs}
    result = subprocess.run(
        ["node", "--input-type=module", "-e", NODE_DRIVER],
        input=json.dumps(payload, ensure_ascii=False),
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        cwd=str(directory),
        check=False,
    )
    if result.returncode:
        raise RuntimeError("Node 校验执行失败：\n" + result.stderr[-4000:])
    node = json.loads(result.stdout)

    for index, case in enumerate(cases):
        if node["classifications"][index] != case["expected"]:
            raise AssertionError(f"跨语言牌型不一致：{index}")

    for index, seed in enumerate(rng_seeds):
        rng = Mulberry32(seed)
        expected = [rng() for _ in range(20)]
        if node["rngSamples"][index] != expected:
            raise AssertionError(f"跨语言随机序列不一致：{seed}")

    checked_turns = 0
    checked_legal_sets = 0
    for trial_index, spec in enumerate(specs):
        game = create_game(spec["seed"])
        expected_trial = node["trials"][trial_index]
        initial = [[c["id"] for c in p["hand"]] for p in game["players"]]
        if initial != expected_trial["initialHands"]:
            raise AssertionError(f"跨语言发牌不一致：{trial_index}")

        rng = Mulberry32(spec["seed"] ^ 0xA5A5A5A5)
        for step, expected in enumerate(expected_trial["turns"]):
            seat = game["currentSeat"]
            obs = build_observation(game, seat)
            if obs["legalPlays"] != expected["legal"]:
                raise AssertionError(f"跨语言合法集合不一致：{trial_index}/{step}")
            checked_legal_sets += 1

            if spec["mode"] == "mixed" and seat == step % 3:
                action = choose_skilled(obs)
            elif spec["mode"] == "mixed":
                action = choose_baseline(obs)
            else:
                action = choose_random(obs, rng)
            if action != expected["action"]:
                raise AssertionError(f"跨语言策略不一致：{trial_index}/{step}")
            res = apply_action(game, seat, action)
            if not res["ok"]:
                raise AssertionError("Python 拒绝跨语言行动")
            checked_turns += 1

        if game["winnerSeat"] is None:
            raise AssertionError("Python 对局未终结")

    return {
        "games": len(specs),
        "turns": checked_turns,
        "legal_sets_checked": checked_legal_sets,
        "classification_cases": len(cases),
        "passed": True,
        "consistency_rate": 1.0,
    }


def simulate_one(initial_game, test_seat, skilled, random_seed):
    game = copy.deepcopy(initial_game)
    rng = Mulberry32(random_seed)
    illegal = 0
    deadlocks = 0

    for _ in range(200):
        if game["winnerSeat"] is not None:
            break
        seat = game["currentSeat"]
        is_random_turn = seat == test_seat and not skilled
        obs = build_observation(game, seat, compact=not is_random_turn)

        if seat == test_seat:
            action = choose_skilled(obs) if skilled else choose_random(obs, rng)
        else:
            action = choose_baseline(obs)

        if action["type"] == "PLAY":
            action_ids = sorted(action["cardIds"])
            if not any(p["cardIds"] == action_ids for p in obs["legalPlays"]):
                illegal += 1
                break
        elif obs["legalPlays"]:
            illegal += 1
            break

        result = apply_action(game, seat, action)
        if not result["ok"]:
            illegal += 1
            break

    if game["winnerSeat"] is None:
        deadlocks += 1

    if illegal or deadlocks:
        return (illegal, deadlocks, False, game["actionCount"], (), 0)

    return (
        0,
        0,
        game["winnerSeat"] == test_seat,
        game["actionCount"],
        tuple(coins_for_run(game, s) for s in range(3)),
        game["winnerScore"],
    )


def run_paired_index(game_idx: int) -> tuple:
    test_seat = game_idx % 3
    seed = (0x20716 + game_idx * 0x9E3779B1) & MASK32
    random_seed = seed ^ 0xD1B54A35
    initial = create_game(seed)
    r_res = simulate_one(initial, test_seat, False, random_seed)
    s_res = simulate_one(initial, test_seat, True, random_seed)
    return test_seat, r_res, s_res


def wilson_interval(wins, count):
    if not count:
        return [0.0, 0.0]
    z = 1.959963984540054
    rate = wins / count
    denominator = 1 + z * z / count
    center = (rate + z * z / (2 * count)) / denominator
    half = z * math.sqrt(rate * (1 - rate) / count + z * z / (4 * count * count)) / denominator
    return [round(center - half, 4), round(center + half, 4)]


def monte_carlo(n_runs=10000, workers=8):
    if workers <= 1:
        rows = [run_paired_index(i) for i in range(n_runs)]
    else:
        with concurrent.futures.ProcessPoolExecutor(max_workers=workers) as pool:
            rows = list(pool.map(run_paired_index, range(n_runs), chunksize=100))

    random_wins = 0
    skilled_wins = 0
    deadlocks = 0
    illegal_plays = 0
    all_coins = []
    random_durations = []
    skilled_durations = []
    random_seat_wins = [0, 0, 0]
    skilled_seat_wins = [0, 0, 0]
    seat_runs = [0, 0, 0]
    paired_better = 0
    paired_worse = 0
    both_win = 0
    neither_win = 0

    for test_seat, r_res, s_res in rows:
        seat_runs[test_seat] += 1
        illegal_plays += r_res[0] + s_res[0]
        deadlocks += r_res[1] + s_res[1]
        all_coins.extend(r_res[4])
        all_coins.extend(s_res[4])

        rw = int(r_res[2])
        sw = int(s_res[2])
        random_wins += rw
        skilled_wins += sw
        random_seat_wins[test_seat] += rw
        skilled_seat_wins[test_seat] += sw

        if sw and not rw:
            paired_better += 1
        elif rw and not sw:
            paired_worse += 1
        elif rw and sw:
            both_win += 1
        else:
            neither_win += 1

        random_durations.append(r_res[3] * 3.2)
        skilled_durations.append(s_res[3] * 3.2)

    random_rate = random_wins / n_runs
    skilled_rate = skilled_wins / n_runs
    random_mean_score = round(100.0 * random_rate, 2)
    skilled_mean_score = round(100.0 * skilled_rate, 2)
    ratio = round(skilled_mean_score / random_mean_score, 4) if random_mean_score > 0 else 0.0
    durations = random_durations + skilled_durations

    return {
        "n_runs": n_runs,
        "simulated_games_total": 2 * n_runs,
        "seat_rotation": "game_idx % 3",
        "random_wins": random_wins,
        "skilled_wins": skilled_wins,
        "random_win_rate": round(random_rate, 4),
        "skilled_win_rate": round(skilled_rate, 4),
        "win_rate_improvement": round(skilled_rate - random_rate, 4),
        "win_rate_gain_pp": round((skilled_rate - random_rate) * 100.0, 2),
        "random_win_rate_ci95": wilson_interval(random_wins, n_runs),
        "skilled_win_rate_ci95": wilson_interval(skilled_wins, n_runs),
        "random_mean_score": random_mean_score,
        "skilled_mean_score": skilled_mean_score,
        "mean_score_ratio": ratio,
        "min_coins": min(all_coins) if all_coins else 0,
        "max_coins": max(all_coins) if all_coins else 0,
        "deadlocks": deadlocks,
        "illegal_plays": illegal_plays,
        "median_duration_sec": round(statistics.median(durations), 2),
        "random_median_duration_sec": round(statistics.median(random_durations), 2),
        "skilled_median_duration_sec": round(statistics.median(skilled_durations), 2),
        "seat_runs": seat_runs,
        "random_seat_wins": random_seat_wins,
        "skilled_seat_wins": skilled_seat_wins,
        "paired_results": {
            "skilled_only_win": paired_better,
            "random_only_win": paired_worse,
            "both_win": both_win,
            "neither_win": neither_win,
        },
    }


def atomic_write_identical(paths, report):
    payload = (json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8")
    for path in paths:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            mode="wb",
            prefix="." + path.name + ".",
            suffix=".tmp",
            dir=str(path.parent),
            delete=False,
        ) as handle:
            tmp_path = Path(handle.name)
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(str(tmp_path), str(path))


def evaluate_gates(report):
    ratio = report.get("mean_score_ratio", 0.0)
    return {
        "unit_tests": (
            report["unit_tests_total"] >= 110
            and report["unit_tests_passed"] == report["unit_tests_total"]
        ),
        "cross_language": (
            report["cross_language"]["passed"]
            and report["cross_language"]["games"] >= 20
        ),
        "run_count": report["n_runs"] == 10000,
        "no_deadlocks": report["deadlocks"] == 0,
        "no_illegal_plays": report["illegal_plays"] == 0,
        "coin_lower_bound": report["min_coins"] >= 14,
        "coin_upper_bound": report["max_coins"] <= 50,
        "win_rate_improvement_at_least_15pp": report["win_rate_improvement"] >= 0.15,
        "mean_score_ratio": ratio >= 1.25,
        "duration": 60.0 <= report["median_duration_sec"] <= 150.0,
    }


def main():
    parser = argparse.ArgumentParser(description="十六张跑得快规则单测、跨语言校验与10,000局轮换座位验平")
    parser.add_argument("--workers", type=int, default=max(1, min(8, os.cpu_count() or 4)))
    args = parser.parse_args()

    started = time.perf_counter()
    checks, cases = unit_tests()
    unit_summary = {
        "unit_tests_total": checks.total,
        "unit_tests_passed": checks.passed,
        "unit_test_failures": checks.failures,
    }
    if checks.passed != checks.total:
        print(json.dumps(unit_summary, ensure_ascii=False, indent=2), file=sys.stderr)
        return 1

    cross = cross_language_validation(cases, HERE)
    report = monte_carlo(10000, workers=args.workers)
    report.update(unit_summary)
    report.update({
        "game_id": GAME_ID,
        "title": "萌爪湘味·十六张跑得快",
        "cross_language": cross,
        "elapsed_verification_sec": round(time.perf_counter() - started, 2),
    })
    report["gates"] = evaluate_gates(report)
    report["all_gates_passed"] = all(report["gates"].values())

    paths = [
        HERE / "mc_balance_report.json",
        REPO_ROOT / "mailbox" / "reports" / "minigames" / "PAW-MG-207" / "paodekuai_mc_report.json",
    ]
    atomic_write_identical(paths, report)
    print(json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2))
    return 0 if report["all_gates_passed"] else 2


if __name__ == "__main__":
    sys.exit(main())
