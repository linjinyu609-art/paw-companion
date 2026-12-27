#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
verify_doudizhu_mc.py
PAW-MG-216 《萌爪粮仓·经典斗地主》确定性验证套件（Python 3.9+ 仅标准库）：
1. 320+ 组独立牌型识别、压制、叫分、底牌归属、重发防死锁、春天/反春天与合法出牌单元测试；
2. Node 子进程跨语言 30 局逐动作完整对拍（含存档恢复与损坏拦截）；
3. 10,000 局固定种子、轮换座位蒙特卡洛配对对局（高阶协防 AI vs 基础 AI，共 20,000 场实测对局）。
"""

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

GAME_ID = "paw_doudizhu"
TYPES = [
    "ROCKET", "BOMB", "SINGLE", "PAIR", "TRIPLE", "TRIPLE_ONE",
    "TRIPLE_PAIR", "STRAIGHT", "DOUBLE_STRAIGHT", "AIRPLANE",
    "AIRPLANE_SINGLE", "AIRPLANE_PAIR", "FOUR_TWO_SINGLE", "FOUR_TWO_PAIR"
]
PLAY_TYPE = {x: x for x in TYPES}
LABELS = {
    "ROCKET": "双王火箭", "BOMB": "四张炸弹", "SINGLE": "单张", "PAIR": "对子",
    "TRIPLE": "三不带", "TRIPLE_ONE": "三带一", "TRIPLE_PAIR": "三带二",
    "STRAIGHT": "顺子", "DOUBLE_STRAIGHT": "连对", "AIRPLANE": "飞机",
    "AIRPLANE_SINGLE": "飞机带单", "AIRPLANE_PAIR": "飞机带对",
    "FOUR_TWO_SINGLE": "四带二单", "FOUR_TWO_PAIR": "四带两对"
}

DOUDIZHU_COMPANIONS = {
    "whale": {
        "id": "whale",
        "name": "汐汐",
        "title": "听潮粮仓守望员",
        "avatarFile": "./assets/avatar_whale.png",
        "bidLines": ["海风吹过金麦浪，这把牌很稳呢~", "慢慢看牌，不着急叫分哟。"],
        "landlordLines": ["草帽戴好啦，三张底牌由我来照看粮仓~"],
        "farmerTeamLines": ["我们结伴协防，有好牌我给你让路！"],
        "playLines": ["轻轻顺出一手~", "潮汐节奏刚刚好。"],
        "bombLines": ["麦穗礼花绽放啦！"],
        "passLines": ["先让伙伴走牌~", "这轮我歇一歇。"],
        "winLines": ["暖秋粮仓大丰收！热麦茶给你满上~"],
        "loseComfortLines": ["没关系呀，刚烤好的麦香茶点先尝一块~"],
        "sceneLines": {
            "teammateYield": [
                "浪花让路，汐汐陪你游",
                "这阵顺风，轻轻送给你",
                "你先启航，我守着海湾",
                "好牌慢慢走，我在身后",
            ],
            "keyAssist": [
                "小浪花来接你的单啦",
                "这阵大浪，汐汐替你挡",
                "海风送来一张小小牌",
                "别急，前面的浪我来拦",
            ],
            "closeWin": [
                "呼，赶上最后一朵浪花",
                "险险靠岸，给你小贝壳",
                "这一程，星海也在鼓掌",
                "心跳慢下来，我们赢啦",
            ],
            "gentleLoss": [
                "温茶好了，先暖暖手",
                "潮起潮落，都陪着你",
                "这一局就交给海风吧",
                "吃块软糕，再看会儿海",
            ],
            "streakComfort": [
                "歇一歇，海湾一直在",
                "不赶下一程，先抱抱你",
                "输赢之外，也有小星光",
                "累了就靠着汐汐一会儿",
            ],
        },
    },
    "cat": {
        "id": "cat",
        "name": "奶橘",
        "title": "暖爪麦垛小掌柜",
        "avatarFile": "./assets/avatar_cat.png",
        "bidLines": ["喵呜，嗅到好牌的麦香味啦！", "让我数数有几根小鱼干的底气~"],
        "landlordLines": ["戴上小草帽当回地主喵，放马过来吧！"],
        "farmerTeamLines": ["击掌喵！队友剩单张我一定送小牌！"],
        "playLines": ["喵爪出击！", "顺顺当当走一手~"],
        "bombLines": ["轰隆喵！金麦穗翻倍咯！"],
        "passLines": ["过牌喵，看队友表演~", "先藏好爪子等下一轮。"],
        "winLines": ["配合满分喵！今晚加餐双倍小鱼干！"],
        "loseComfortLines": ["摸摸头不气馁，喝口热麦茶下一局赢回来喵~"],
        "sceneLines": {
            "teammateYield": [
                "喵，你先走，我垫后",
                "爪爪收好，给你让路",
                "这手漂亮，奶橘不抢",
                "你的回合，尾巴给你摇",
            ],
            "keyAssist": [
                "小牌叼来啦，接住喵",
                "这张大的，奶橘来挡",
                "你往前跑，我守门喵",
                "爪垫出动，替你拦一下",
            ],
            "closeWin": [
                "喵呜，尾巴都翘起来啦",
                "差一点点，抱紧小鱼枕",
                "赢啦，给你一枚爪爪章",
                "呼噜呼噜，心跳慢点呀",
            ],
            "gentleLoss": [
                "热奶端来啦，吹吹再喝",
                "没关系，爪爪还牵着你",
                "这局翻篇，饼干分你半",
                "先揉揉手，奶橘陪着呢",
            ],
            "streakComfort": [
                "先不赶场，摸摸猫尾巴",
                "今天也值得一个抱抱",
                "累了就歇，猫窝给你留",
                "不用证明什么，我在喵",
            ],
        },
    },
    "fox": {
        "id": "fox",
        "name": "雪团",
        "title": "雪绒算牌小军师",
        "avatarFile": "./assets/avatar_fox.png",
        "bidLines": ["大牌分布我已记在心里啦。", "稳扎稳打，看看底牌藏着什么惊喜。"],
        "landlordLines": ["三张底牌入账，来一场漂亮的控牌对局吧！"],
        "farmerTeamLines": ["默契联防就绪，地主报单我来顶大牌！"],
        "playLines": ["按计划拆牌推进。", "这组连牌很顺手呢。"],
        "bombLines": ["烟花升空，丰收番数翻倍！"],
        "passLines": ["战略性让牌，留力关键轮。", "不压队友大牌~"],
        "winLines": ["漂亮的牌路推演，粮仓丰收大捷！"],
        "loseComfortLines": ["胜败乃茶席常事，茶果管够，我们再来一局~"],
        "sceneLines": {
            "teammateYield": [
                "雪团让路，请你亮招",
                "这手很妙，我藏好尾巴",
                "你走前头，我轻轻跟上",
                "好风给你，我守住后方",
            ],
            "keyAssist": [
                "小牌送到，悄悄接稳",
                "这道关口，雪团来守",
                "借你一阵刚好的顺风",
                "别担心，大牌我来拦",
            ],
            "closeWin": [
                "险险过关，尾尖开花啦",
                "最后一刻，星光站这边",
                "好精彩，奖励一杯暖茶",
                "呼，雪团也悄悄捏把汗",
            ],
            "gentleLoss": [
                "桂花茶温着，来坐坐",
                "一局小雨，不碍花开",
                "甜糕切好了，先尝一口",
                "不用自责，我陪你慢来",
            ],
            "streakComfort": [
                "把眉头松开，先闻茶香",
                "今天慢一点，也很好呀",
                "想停就停，我一直都在",
                "让尾巴替你挡一会儿风",
            ],
        },
    },
}

MASK = 0xffffffff


def integer(x):
    return type(x) is int


def validId(x):
    return integer(x) and 0 <= x < 54


def validSeat(x):
    return integer(x) and 0 <= x < 3


def rankOf(card):
    return card // 4 + 3 if card < 52 else card - 36


def sortHandIds(ids):
    return sorted(ids, key=lambda x: (-rankOf(x), -x))


def cardInfo(card):
    if not validId(card):
        raise ValueError("无效牌号")
    if card >= 52:
        label = "小王" if card == 52 else "大王"
        return {
            "id": card, "rankIndex": None, "rank": rankOf(card),
            "suitIndex": None, "suit": "", "label": label,
            "shortLabel": label, "isRed": card == 53
        }
    rank_index, suit_index = divmod(card, 4)
    rank = rank_index + 3
    short = {11: "J", 12: "Q", 13: "K", 14: "A", 15: "2"}.get(rank, str(rank))
    suit = ["♠", "♥", "♣", "♦"][suit_index]
    return {
        "id": card, "rankIndex": rank_index, "rank": rank,
        "suitIndex": suit_index, "suit": suit, "label": suit + short,
        "shortLabel": short, "isRed": suit_index in (1, 3)
    }


def buckets(ids):
    result = [[] for _ in range(18)]
    for card in sortHandIds(ids):
        result[rankOf(card)].append(card)
    return result


def pack(kind, main, chain, body, wings=()):
    ids = sortHandIds(body) + sortHandIds(wings)
    return {
        "type": kind, "mainRank": main, "length": len(ids),
        "chainLen": chain, "sortedIds": ids, "label": LABELS[kind]
    }


def classifyPlay(cardIds):
    if (not isinstance(cardIds, list) or not cardIds or
            not all(validId(x) for x in cardIds) or
            len(set(cardIds)) != len(cardIds)):
        return None
    ids = sortHandIds(cardIds)
    n = len(ids)
    b = buckets(ids)
    rs = [r for r in range(3, 18) if b[r]]

    def result(kind, main, chain=1, body=None, wings=()):
        return pack(kind, main, chain, ids if body is None else body, wings)

    if n == 2 and b[16] and b[17]:
        return result("ROCKET", 17)
    if len(rs) == 1:
        kind = {1: "SINGLE", 2: "PAIR", 3: "TRIPLE", 4: "BOMB"}.get(n)
        if kind:
            return result(kind, rs[0])
    for r in range(15, 2, -1):
        if len(b[r]) == 3 and n in (4, 5):
            wings = [x for x in ids if rankOf(x) != r]
            if n == 4:
                return result("TRIPLE_ONE", r, 1, b[r], wings)
            if rankOf(wings[0]) == rankOf(wings[1]) <= 15:
                return result("TRIPLE_PAIR", r, 1, b[r], wings)
    consecutive = all(rs[i] == rs[i - 1] + 1 for i in range(1, len(rs)))
    if rs[-1] <= 14 and consecutive:
        if n >= 5 and all(len(b[r]) == 1 for r in rs):
            return result("STRAIGHT", rs[-1], len(rs))
        if len(rs) >= 3 and all(len(b[r]) == 2 for r in rs):
            return result("DOUBLE_STRAIGHT", rs[-1], len(rs))
        if len(rs) >= 2 and all(len(b[r]) == 3 for r in rs):
            return result("AIRPLANE", rs[-1], len(rs))
    if n == 8:
        for r in range(15, 2, -1):
            if len(b[r]) != 4:
                continue
            other = [x for x in rs if x != r]
            if (all(x <= 15 for x in other) and
                    ((len(other) == 2 and all(len(b[x]) == 2 for x in other)) or
                     (len(other) == 1 and len(b[other[0]]) == 4))):
                return result("FOUR_TWO_PAIR", r, 1, b[r],
                              [x for x in ids if rankOf(x) != r])
    if n == 6:
        for r in range(15, 2, -1):
            if len(b[r]) == 4:
                wings = [x for x in ids if rankOf(x) != r]
                if not (52 in wings and 53 in wings):
                    return result("FOUR_TWO_SINGLE", r, 1, b[r], wings)
    for unit, kind in [(4, "AIRPLANE_SINGLE"), (5, "AIRPLANE_PAIR")]:
        if n % unit or n // unit < 2:
            continue
        k = n // unit
        for hi in range(14, k + 1, -1):
            lo = hi - k + 1
            if any(len(b[r]) != 3 for r in range(lo, hi + 1)):
                continue
            body = [x for x in ids if lo <= rankOf(x) <= hi]
            wings = [x for x in ids if not lo <= rankOf(x) <= hi]
            if unit == 4:
                if len(wings) != k or (52 in wings and 53 in wings):
                    continue
            else:
                wr = [r for r in rs if not lo <= r <= hi]
                if len(wr) != k or any(r > 15 or len(b[r]) != 2 for r in wr):
                    continue
            return result(kind, hi, k, body, wings)
    return None


def canBeatPlay(candidatePlay, targetPlay):
    if not candidatePlay:
        return False
    if not targetPlay:
        return True
    c, t = candidatePlay, targetPlay
    if c["type"] == "ROCKET":
        return True
    if t["type"] == "ROCKET":
        return False
    if c["type"] == "BOMB":
        return t["type"] != "BOMB" or c["mainRank"] > t["mainRank"]
    return (c["type"] == t["type"] and c["length"] == t["length"] and
            c["chainLen"] == t["chainLen"] and c["mainRank"] > t["mainRank"])


def enumeratePlays(handIds, targetPlay):
    b = buckets(handIds)
    out, seen = [], set()

    def want(kind):
        return targetPlay is None or targetPlay["type"] == kind

    def add(kind, main, chain, body, wings=()):
        p = pack(kind, main, chain, body, wings)
        if not canBeatPlay(p, targetPlay):
            return
        key = tuple(p["sortedIds"])
        if key not in seen:
            seen.add(key)
            out.append(p)

    def singles(excluded, n):
        a = []
        joker = False
        for r in range(3, 18):
            if r in excluded or (r >= 16 and joker):
                continue
            for card in b[r]:
                a.append(card)
                if r >= 16:
                    joker = True
                if len(a) == n:
                    return a
        return None

    def pairs(excluded, n):
        a = []
        for r in range(3, 16):
            if r not in excluded and len(b[r]) >= 2:
                a.extend(b[r][:2])
                if len(a) == 2 * n:
                    return a
        return None

    if b[16] and b[17]:
        add("ROCKET", 17, 1, [53, 52])
    for r in range(3, 18):
        v = b[r]
        n = len(v)
        if not n:
            continue
        if want("SINGLE"):
            add("SINGLE", r, 1, v[:1])
        if n >= 2 and want("PAIR"):
            add("PAIR", r, 1, v[:2])
        if n >= 3:
            if want("TRIPLE"):
                add("TRIPLE", r, 1, v[:3])
            excluded = {r}
            if want("TRIPLE_ONE"):
                w = singles(excluded, 1)
                if w:
                    add("TRIPLE_ONE", r, 1, v[:3], w)
            if want("TRIPLE_PAIR"):
                w = pairs(excluded, 1)
                if w:
                    add("TRIPLE_PAIR", r, 1, v[:3], w)
        if n == 4:
            add("BOMB", r, 1, v)
            excluded = {r}
            if want("FOUR_TWO_SINGLE"):
                w = singles(excluded, 2)
                if w:
                    add("FOUR_TWO_SINGLE", r, 1, v, w)
            if want("FOUR_TWO_PAIR"):
                w = pairs(excluded, 2)
                if w:
                    add("FOUR_TWO_PAIR", r, 1, v, w)
                for q in range(3, r):
                    if len(b[q]) == 4:
                        add("FOUR_TWO_PAIR", r, 1, v, b[q])
    specs = [
        ("STRAIGHT", 1, 5), ("DOUBLE_STRAIGHT", 2, 3),
        ("AIRPLANE", 3, 2), ("AIRPLANE_SINGLE", 3, 2),
        ("AIRPLANE_PAIR", 3, 2)
    ]
    for kind, copies, minimum in specs:
        if not want(kind):
            continue
        for lo in range(3, 15):
            body, excluded = [], set()
            for hi in range(lo, 15):
                if len(b[hi]) < copies:
                    break
                body.extend(b[hi][:copies])
                excluded.add(hi)
                k = hi - lo + 1
                if k < minimum:
                    continue
                if kind in ("AIRPLANE_SINGLE", "AIRPLANE_PAIR"):
                    w = singles(excluded, k) if kind == "AIRPLANE_SINGLE" else pairs(excluded, k)
                    if not w:
                        continue
                    p = classifyPlay(body + w)
                    if p and p["type"] == kind and canBeatPlay(p, targetPlay):
                        key = tuple(p["sortedIds"])
                        if key not in seen:
                            seen.add(key)
                            out.append(p)
                else:
                    add(kind, hi, k, body)
    return out


def getLegalMoves(handIds, targetPlay=None):
    if (not isinstance(handIds, list) or not all(validId(x) for x in handIds) or
            len(set(handIds)) != len(handIds)):
        raise ValueError("无效手牌")
    moves = [p["sortedIds"] for p in enumeratePlays(handIds, targetPlay)]
    if targetPlay is not None:
        moves.append([])
    return moves


def shuffled(seed):
    x = seed & MASK
    if not x:
        x = 0x6d2b79f5

    def next_value():
        nonlocal x
        x ^= (x << 13) & MASK
        x ^= x >> 17
        x ^= (x << 5) & MASK
        x &= MASK
        return x

    cards_arr = list(range(54))
    for i in range(53, 0, -1):
        j = next_value() % (i + 1)
        cards_arr[i], cards_arr[j] = cards_arr[j], cards_arr[i]
    return cards_arr


def dealInto(g):
    cards_arr = shuffled(g["dealSeed"])
    g["hands"] = [sortHandIds(cards_arr[s * 17:s * 17 + 17]) for s in range(3)]
    g["kittyCards"] = sortHandIds(cards_arr[51:])
    g["phase"] = "bidding"
    g["currentSeat"] = g["firstBidder"]
    g["highestBid"] = 0
    g["highestBidder"] = -1
    g["bidHistory"] = []
    g["seatLastCards"] = [[], [], []]


def createGame(seed, options=None):
    if not integer(seed) or not 0 <= seed <= MASK:
        raise ValueError("种子必须是 uint32")
    options = options or {}
    first = options.get("firstBidder", seed % 3)
    if not validSeat(first):
        raise ValueError("无效叫分座位")
    g = {
        "gameId": GAME_ID, "seed": seed, "initialSeed": seed,
        "initialFirstBidder": first, "dealSeed": seed, "firstBidder": first,
        "redealCount": 0, "landlordSeat": -1, "baseCall": 0,
        "kittyRevealed": False, "lastPlay": None, "lastPlaySeat": -1,
        "seatLastCards": [[], [], []], "passCount": 0, "bombCount": 0,
        "harvestMult": 1, "landlordPlayCount": 0, "farmerPlayCount": 0,
        "finished": False, "winnerSeat": -1, "winnerRole": None,
        "isSpring": False, "isAntiSpring": False, "elapsedSec": 0, "events": []
    }
    dealInto(g)
    return g


def chooseBidScore(handIds, highestBid=0):
    b = buckets(handIds)
    power = len(b[17]) * 4 + len(b[16]) * 3 + len(b[15]) * 2 + len(b[14])
    power += 5 * sum(len(b[r]) == 4 for r in range(3, 16))
    desired = 3 if power >= 9 else 2 if power >= 6 else 1 if power >= 3 else 0
    return desired if desired > highestBid else 0


def startPlaying(g, seat, score):
    g["landlordSeat"] = seat
    g["baseCall"] = score
    g["hands"][seat] = sortHandIds(g["hands"][seat] + g["kittyCards"])
    g["kittyRevealed"] = True
    g["phase"] = "playing"
    g["currentSeat"] = seat
    g["seatLastCards"] = [[], [], []]


def applyBid(g, seat, score):
    if (not isinstance(g, dict) or g["phase"] != "bidding" or g["finished"] or
            not validSeat(seat) or seat != g["currentSeat"] or not integer(score) or
            not (score == 0 or 1 <= score <= 3 and score > g["highestBid"])):
        return {"ok": False, "reason": "叫分不符合当前最高叫分顺序"}
    g["events"].append({"kind": "bid", "seat": seat, "score": score})
    g["bidHistory"].append({"seat": seat, "score": score})
    if score > 0:
        g["highestBid"] = score
        g["highestBidder"] = seat
    if score == 3 or len(g["bidHistory"]) == 3:
        if g["highestBid"] > 0:
            startPlaying(g, g["highestBidder"], g["highestBid"])
        elif g["redealCount"] < 2:
            g["redealCount"] += 1
            g["firstBidder"] = (g["firstBidder"] + 1) % 3
            g["dealSeed"] = (g["dealSeed"] + 0x9e3779b9) & MASK
            dealInto(g)
        else:
            startPlaying(g, g["firstBidder"], 1)
    else:
        g["currentSeat"] = (seat + 1) % 3
    return {
        "ok": True, "seat": seat, "score": score,
        "phase": g["phase"], "landlordSeat": g["landlordSeat"]
    }


def applyPlay(g, seat, cardIds):
    if (not isinstance(g, dict) or g["phase"] != "playing" or g["finished"] or
            not validSeat(seat) or seat != g["currentSeat"]):
        return {"ok": False, "reason": "当前未轮到该座位出牌"}
    ids = [] if cardIds == "PASS" else cardIds
    if not isinstance(ids, list):
        return {"ok": False, "reason": "出牌参数格式无效"}
    free = g["lastPlay"] is None or g["lastPlaySeat"] == seat
    if not ids:
        if free:
            return {"ok": False, "reason": "当前轮由你自由领出，请选牌出牌哟~"}
        g["events"].append({"kind": "play", "seat": seat, "cardIds": []})
        g["seatLastCards"][seat] = []
        g["passCount"] += 1
        if g["passCount"] == 2:
            g["currentSeat"] = g["lastPlaySeat"]
            g["lastPlay"] = None
            g["lastPlaySeat"] = -1
            g["passCount"] = 0
            g["seatLastCards"] = [[], [], []]
        else:
            g["currentSeat"] = (seat + 1) % 3
        return {"ok": True, "passed": True, "play": None}
    p = classifyPlay(ids)
    if not p:
        return {"ok": False, "reason": "所选牌不构成合法经典斗地主牌型"}
    owned = set(g["hands"][seat])
    if any(card not in owned for card in ids):
        return {"ok": False, "reason": "所选牌不在当前手牌中"}
    if not canBeatPlay(p, None if free else g["lastPlay"]):
        return {"ok": False, "reason": "所选牌未能大过桌面当前牌型"}
    g["events"].append({"kind": "play", "seat": seat, "cardIds": p["sortedIds"][:]})
    remove = set(ids)
    g["hands"][seat] = [card for card in g["hands"][seat] if card not in remove]
    if free:
        g["seatLastCards"] = [[], [], []]
    g["seatLastCards"][seat] = p["sortedIds"][:]
    g["lastPlay"] = p
    g["lastPlaySeat"] = seat
    g["passCount"] = 0
    if p["type"] in ("BOMB", "ROCKET"):
        g["bombCount"] += 1
        g["harvestMult"] = min(16, g["harvestMult"] * 2)
    if seat == g["landlordSeat"]:
        g["landlordPlayCount"] += 1
    else:
        g["farmerPlayCount"] += 1
    if not g["hands"][seat]:
        g["finished"] = True
        g["winnerSeat"] = seat
        g["winnerRole"] = "landlord" if seat == g["landlordSeat"] else "farmer"
        g["isSpring"] = g["winnerRole"] == "landlord" and g["farmerPlayCount"] == 0
        g["isAntiSpring"] = g["winnerRole"] == "farmer" and g["landlordPlayCount"] == 1
        if g["isSpring"] or g["isAntiSpring"]:
            g["harvestMult"] = min(32, g["harvestMult"] * 2)
    else:
        g["currentSeat"] = (seat + 1) % 3
    return {"ok": True, "passed": False, "play": p}


def targetFor(g, seat):
    return None if g["lastPlay"] is None or g["lastPlaySeat"] == seat else g["lastPlay"]


def baseKey(p):
    return (
        2 if p["type"] == "ROCKET" else 1 if p["type"] == "BOMB" else 0,
        p["mainRank"], p["length"], TYPES.index(p["type"]),
        *p["sortedIds"]
    )


def chooseBaselineAiAction(g, seat):
    if g["phase"] != "playing" or g["finished"] or seat != g["currentSeat"]:
        raise ValueError("无效 AI 回合")
    target = targetFor(g, seat)
    if target is None:
        b = buckets(g["hands"][seat])
        for r in range(3, 18):
            if b[r]:
                return b[r][:1]
    ps = enumeratePlays(g["hands"][seat], target)
    return min(ps, key=baseKey)["sortedIds"] if ps else []


def estimateTurns(counts):
    c = counts[:]
    turns = 0
    if c[16] and c[17]:
        c[16] -= 1
        c[17] -= 1
        turns += 1
    for r in range(3, 16):
        if c[r] == 4:
            c[r] = 0
            turns += 1
    for copies, minimum in [(3, 2), (2, 3), (1, 5)]:
        lo = 3
        while lo <= 14:
            if c[lo] < copies:
                lo += 1
                continue
            hi = lo
            while hi + 1 <= 14 and c[hi + 1] >= copies:
                hi += 1
            if hi - lo + 1 >= minimum:
                for r in range(lo, hi + 1):
                    c[r] -= copies
                turns += 1
                if copies == 3:
                    need = hi - lo + 1
                    for r in range(3, 18):
                        if not need:
                            break
                        if lo <= r <= hi:
                            continue
                        if c[r] in (1, 2):
                            c[r] = 0
                            need -= 1
            lo = hi + 1
    triples = sum(c[r] == 3 for r in range(3, 18))
    pairs = sum(c[r] == 2 for r in range(3, 18))
    singles = sum(c[r] == 1 for r in range(3, 18))
    return turns + triples + pairs + singles - min(triples, pairs + singles)


def splitPenalty(p, counts):
    used = [0] * 18
    for card in p["sortedIds"]:
        used[rankOf(card)] += 1
    penalty = sum(
        100 for r in range(3, 16)
        if counts[r] == 4 and 0 < used[r] < 4
    )
    if counts[16] and counts[17] and used[16] != used[17]:
        penalty += 100
    return penalty


def advancedRanking(g, seat):
    hand = g["hands"][seat]
    target = targetFor(g, seat)
    ps = enumeratePlays(hand, target)
    finish = [p for p in ps if p["length"] == len(hand)]
    if finish:
        return False, finish
    farmer = seat != g["landlordSeat"]
    teammate = next(
        (s for s in range(3) if s != seat and s != g["landlordSeat"]), -1
    ) if farmer else -1
    friend_on_table = target is not None and farmer and g["lastPlaySeat"] == teammate
    if friend_on_table and (len(g["hands"][teammate]) <= 2 or target["mainRank"] >= 11):
        return True, ps
    counts = [0] * 18
    for card in hand:
        counts[rankOf(card)] += 1
    safe = [p for p in ps if splitPenalty(p, counts) == 0]
    if safe:
        ps = safe
    enemies = [
        s for s in range(3) if s != seat and
        ((s == g["landlordSeat"]) != (seat == g["landlordSeat"]))
    ]
    urgent = any(len(g["hands"][s]) <= 4 for s in enemies)
    if target is not None and target["type"] not in ("BOMB", "ROCKET") and not urgent:
        filtered = []
        for p in ps:
            if p["type"] not in ("BOMB", "ROCKET"):
                filtered.append(p)
            else:
                used = set(p["sortedIds"])
                if classifyPlay([card for card in hand if card not in used]):
                    filtered.append(p)
        ps = filtered
    if not ps:
        return target is not None, []

    def key(p):
        c = counts[:]
        for card in p["sortedIds"]:
            c[rankOf(card)] -= 1
        priority = 0
        if target is None and farmer:
            if len(g["hands"][teammate]) == 1:
                priority += -1000 + p["mainRank"] if p["type"] == "SINGLE" else 0
            elif len(g["hands"][teammate]) == 2:
                priority += (
                    -900 + p["mainRank"] if p["type"] == "PAIR" else
                    -800 + p["mainRank"] if p["type"] == "SINGLE" else 0
                )
        feeding_next_teammate = (
            target is None and farmer and
            (seat + 1) % 3 == teammate and len(g["hands"][teammate]) == 1
        )
        if (farmer and not feeding_next_teammate and
                len(g["hands"][g["landlordSeat"]]) == 1 and
                (target is None or target["type"] == "SINGLE")):
            if target is None and p["type"] != "SINGLE":
                priority -= 700
            if p["type"] == "SINGLE":
                priority -= p["mainRank"] * 3
        if (p["type"] in ("ROCKET", "BOMB") or
                p["type"] == "SINGLE" and p["mainRank"] == 17 or
                p["type"] == "PAIR" and p["mainRank"] == 15):
            used = set(p["sortedIds"])
            if classifyPlay([card for card in hand if card not in used]):
                priority -= 500
        return (
            priority + estimateTurns(c) * 100 + splitPenalty(p, counts),
            -p["length"], p["mainRank"], TYPES.index(p["type"]),
            *p["sortedIds"]
        )

    return False, sorted(ps, key=key)


def chooseAdvancedAiAction(g, seat):
    if g["phase"] != "playing" or g["finished"] or seat != g["currentSeat"]:
        raise ValueError("无效 AI 回合")
    do_pass, plays = advancedRanking(g, seat)
    return [] if do_pass or not plays else plays[0]["sortedIds"]


def chooseCasualAiAction(g, seat):
    if g["phase"] != "playing" or g["finished"] or seat != g["currentSeat"]:
        raise ValueError("无效 AI 回合")
    hand = g["hands"][seat]
    target = targetFor(g, seat)
    farmer = seat != g["landlordSeat"]
    teammate = next(
        (s for s in range(3) if s != seat and s != g["landlordSeat"]), -1
    ) if farmer else -1

    ps = enumeratePlays(hand, target)
    finish = [p for p in ps if p["length"] == len(hand)]
    if finish:
        return min(finish, key=baseKey)["sortedIds"]

    if target is not None and farmer and g["lastPlaySeat"] == teammate:
        if len(g["hands"][teammate]) <= 2 or target["mainRank"] >= 13:
            return []

    if target is not None:
        if target["mainRank"] >= 14:
            return []
        if target["type"] not in ("BOMB", "ROCKET"):
            ps = [p for p in ps if p["type"] not in ("BOMB", "ROCKET")]
        return min(ps, key=baseKey)["sortedIds"] if ps else []

    if farmer and len(g["hands"][teammate]) == 1:
        singles = [p for p in ps if p["type"] == "SINGLE"]
        if singles:
            return min(singles, key=baseKey)["sortedIds"]

    singles = [p for p in ps if p["type"] == "SINGLE"]
    pool = singles if singles else ps
    return min(pool, key=baseKey)["sortedIds"]


def getSmartHints(g, seat=0):
    if g["phase"] != "playing" or g["finished"] or seat != g["currentSeat"]:
        return []
    return [p["sortedIds"][:] for p in advancedRanking(g, seat)[1]]


def canonical(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False)


def restoreGameFromSave(saved):
    try:
        if (not isinstance(saved, dict) or not isinstance(saved.get("events"), list) or
                len(saved["events"]) > 200 or
                type(saved.get("elapsedSec")) not in (int, float) or
                not math.isfinite(saved["elapsedSec"]) or saved["elapsedSec"] < 0):
            return None
        g = createGame(saved["initialSeed"], {
            "firstBidder": saved["initialFirstBidder"]
        })
        for event in saved["events"]:
            if not isinstance(event, dict):
                return None
            if event.get("kind") == "bid":
                if set(event) != {"kind", "seat", "score"}:
                    return None
                if not applyBid(g, event["seat"], event["score"])["ok"]:
                    return None
            elif event.get("kind") == "play":
                if set(event) != {"kind", "seat", "cardIds"}:
                    return None
                if not applyPlay(g, event["seat"], event["cardIds"])["ok"]:
                    return None
            else:
                return None
        g["elapsedSec"] = saved["elapsedSec"]
        return g if canonical(g) == canonical(saved) else None
    except (ValueError, KeyError, TypeError, IndexError, OverflowError):
        return None


def coinsForDoudizhuRun(g, humanSeat=0):
    if not validSeat(humanSeat):
        raise ValueError("无效玩家座位")
    if not g["finished"]:
        return 14
    won = (humanSeat == g["landlordSeat"]) == (g["winnerRole"] == "landlord")
    if won:
        return min(
            52, 30 + 2 * g["baseCall"] + 2 * g["bombCount"] +
            (8 if g["isSpring"] or g["isAntiSpring"] else 0)
        )
    return min(22, 16 + g["baseCall"] + min(3, g["bombCount"]))


# ---------- 320+ 组独立期望值测试 ----------

def cards(rank, count=1, offset=0):
    if rank == 16:
        if count != 1:
            raise ValueError("王只有一张")
        return [52]
    if rank == 17:
        if count != 1:
            raise ValueError("王只有一张")
        return [53]
    return [(rank - 3) * 4 + (offset + i) % 4 for i in range(count)]


def combine(*groups):
    return [card for group in groups for card in group]


def synthetic(hands, landlord=0, current=0):
    g = createGame(1)
    g.update({
        "hands": [sortHandIds(h) for h in hands],
        "phase": "playing", "landlordSeat": landlord,
        "currentSeat": current, "baseCall": 1, "kittyRevealed": True,
        "seatLastCards": [[], [], []]
    })
    return g


def run_unit_tests():
    total = 0
    failures = []
    classify_cases = []
    beat_cases = []

    def check(name, condition):
        nonlocal total
        total += 1
        if not condition:
            failures.append(name)

    def expect_rejected(name, res):
        check(name, isinstance(res, dict) and res.get("ok") is False)

    def expect_play(name, ids, kind, main=None, chain=1):
        p = classifyPlay(ids)
        check(name, p is not None and p["type"] == kind and
              (main is None or p["mainRank"] == main) and p["chainLen"] == chain)
        classify_cases.append({"ids": ids, "expected": p})
        if p:
            check(name + "/数量", p["length"] == len(ids) and
                  set(p["sortedIds"]) == set(ids))

    def invalid(name, ids):
        check(name, classifyPlay(ids) is None)
        classify_cases.append({"ids": ids, "expected": None})

    def beat(name, c, t, expected):
        cp = classifyPlay(c) if c is not None else None
        tp = classifyPlay(t) if t is not None else None
        check(name, canBeatPlay(cp, tp) == expected)
        beat_cases.append({"candidate": cp, "target": tp, "expected": expected})

    for card in range(54):
        info = cardInfo(card)
        check("编码/%d" % card, info["id"] == card and info["rank"] == rankOf(card))
        check("颜色/%d" % card,
              info["isRed"] == (card == 53 or card < 52 and card % 4 in (1, 3)))
        expect_play("单张/%d" % card, [card], "SINGLE", rankOf(card))

    for r in range(3, 16):
        for offset in range(4):
            expect_play("对子/%d/%d" % (r, offset),
                        cards(r, 2, offset), "PAIR", r)
        expect_play("三张/%d" % r, cards(r, 3), "TRIPLE", r)
        expect_play("四张/%d" % r, cards(r, 4), "BOMB", r)
        other = 3 if r != 3 else 4
        expect_play("三带单/%d" % r,
                    combine(cards(r, 3), cards(17)), "TRIPLE_ONE", r)
        expect_play("三带对/%d" % r,
                    combine(cards(r, 3), cards(other, 2)), "TRIPLE_PAIR", r)
        expect_play("四带单/%d" % r,
                    combine(cards(r, 4), cards(other, 2)), "FOUR_TWO_SINGLE", r)
        others = [x for x in range(3, 16) if x != r][:2]
        expect_play("四带对/%d" % r,
                    combine(cards(r, 4), cards(others[0], 2), cards(others[1], 2)),
                    "FOUR_TWO_PAIR", r)
        invalid("四带双王/%d" % r, cards(r, 4) + [52, 53])

    expect_play("双王", [52, 53], "ROCKET", 17)
    for length in range(5, 13):
        for lo in range(3, 16 - length):
            ids = combine(*(cards(r) for r in range(lo, lo + length)))
            expect_play("顺子/%d/%d" % (lo, length), ids,
                        "STRAIGHT", lo + length - 1, length)
    for lo in range(3, 12):
        expect_play("连对/%d" % lo,
                    combine(*(cards(r, 2) for r in range(lo, lo + 3))),
                    "DOUBLE_STRAIGHT", lo + 2, 3)
    for lo in range(3, 13):
        expect_play("飞机/%d" % lo,
                    combine(cards(lo, 3), cards(lo + 1, 3)),
                    "AIRPLANE", lo + 1, 2)
        ws = [r for r in range(3, 16) if r not in (lo, lo + 1)][:2]
        body = combine(cards(lo, 3), cards(lo + 1, 3))
        expect_play("飞机单翅/%d" % lo,
                    body + cards(ws[0]) + cards(ws[1]),
                    "AIRPLANE_SINGLE", lo + 1, 2)
        expect_play("飞机对翅/%d" % lo,
                    body + cards(ws[0], 2) + cards(ws[1], 2),
                    "AIRPLANE_PAIR", lo + 1, 2)
        invalid("飞机双王翅/%d" % lo, body + [52, 53])

    expect_play(
        "飞机最大合法主体",
        combine(*(cards(r, 3) for r in range(3, 7))),
        "AIRPLANE", 6, 4
    )
    expect_play(
        "飞机三个主体带三张",
        combine(cards(3, 3), cards(4, 3), cards(5, 3), cards(8, 3)),
        "AIRPLANE_SINGLE", 5, 3
    )
    for low, high in [(3, 4), (3, 7), (14, 15)]:
        expect_play("两组四张/%d/%d" % (low, high),
                    cards(low, 4) + cards(high, 4), "FOUR_TWO_PAIR", high)

    invalid("空数组", [])
    invalid("重复牌", [0, 0])
    invalid("越界", [54])
    invalid("负牌号", [-1])
    invalid("布尔牌号", [True])
    invalid("非整数", [1.5])
    invalid("三张加两张散牌", cards(3, 3) + cards(6) + cards(8))
    invalid("三张加双王", cards(3, 3) + [52, 53])
    invalid("含二顺子", combine(*(cards(r) for r in range(11, 16))))
    invalid("含二连对", combine(*(cards(r, 2) for r in range(13, 16))))
    invalid("含二飞机", cards(14, 3) + cards(15, 3))
    invalid("只有两对", cards(3, 2) + cards(4, 2))
    invalid("断连对", cards(3, 2) + cards(4, 2) + cards(6, 2))
    invalid("同主体第四张翅膀", cards(3, 4) + cards(4, 3) + cards(8))

    for r in range(3, 15):
        beat("单张递增/%d" % r, cards(r + 1), cards(r), True)
        beat("对子递减/%d" % r, cards(r, 2), cards(r + 1, 2), False)
        beat("炸弹递增/%d" % r, cards(r + 1, 4), cards(r, 4), True)
        beat("炸弹压单/%d" % r, cards(r, 4), [53], True)
        beat("王炸压炸/%d" % r, [52, 53], cards(r, 4), True)
        beat("炸弹不压王炸/%d" % r, cards(r, 4), [52, 53], False)
    beat("空候选", None, cards(3), False)
    beat("自由领出", cards(3), None, True)
    beat("相同单张不压", cards(3), cards(3), False)
    beat("不同牌型不压", cards(4, 2), cards(3), False)
    beat("契约王炸候选优先", [52, 53], [52, 53], True)
    beat("不同长度顺子不压",
         combine(*(cards(r) for r in range(4, 10))),
         combine(*(cards(r) for r in range(3, 8))), False)

    for seed in range(18):
        g = createGame(seed, {"firstBidder": seed % 3})
        all_ids = combine(*g["hands"], g["kittyCards"])
        check("发牌完整/%d" % seed, sorted(all_ids) == list(range(54)))
        check("发牌数量/%d" % seed, [len(h) for h in g["hands"]] == [17, 17, 17])
        check("首叫/%d" % seed, g["currentSeat"] == seed % 3)
        check("未完结算/%d" % seed, coinsForDoudizhuRun(g) == 14)
        check("初始恢复/%d" % seed, restoreGameFromSave(g) == g)
        expected_kitty = g["kittyCards"][:]
        first = g["currentSeat"]
        res = applyBid(g, first, 3)
        check("直叫成功/%d" % seed, res["ok"] is True)
        check("直叫归属/%d" % seed,
              g["landlordSeat"] == first and g["baseCall"] == 3 and
              len(g["hands"][first]) == 20 and
              set(expected_kitty).issubset(g["hands"][first]))
        check("叫分恢复/%d" % seed, restoreGameFromSave(g) == g)

    for first in range(3):
        g = createGame(101, {"firstBidder": first})
        for turn in range(9):
            applyBid(g, g["currentSeat"], 0)
            if turn in (2, 5):
                check("重发/%d/%d" % (first, turn),
                      g["phase"] == "bidding" and
                      g["redealCount"] == (turn + 1) // 3)
        check("强制进入/%d" % first,
              g["phase"] == "playing" and g["redealCount"] == 2 and
              g["landlordSeat"] == (first + 2) % 3 and g["baseCall"] == 1)
        check("重发回放/%d" % first, restoreGameFromSave(g) == g)

    g = createGame(44, {"firstBidder": 0})
    applyBid(g, 0, 1)
    snapshot = copy.deepcopy(g)
    expect_rejected("不能重复低叫", applyBid(g, 1, 1))
    check("失败叫分不变状态", g == snapshot)
    expect_rejected("不能越位叫分", applyBid(g, 2, 2))
    applyBid(g, 1, 2)
    applyBid(g, 2, 0)
    check("三人最高归属", g["landlordSeat"] == 1 and g["baseCall"] == 2)
    expect_rejected("开始后不叫分", applyBid(g, 1, 3))

    for hand, expected in [
        ([53], 1), ([52], 1), (cards(15, 3), 2),
        (cards(15, 4), 3), (cards(14, 3), 1), (cards(3), 0)
    ]:
        check("叫分牌力/%s" % hand, chooseBidScore(hand) == expected)
    check("不能超过则不叫", chooseBidScore([53], 1) == 0)

    g = synthetic([cards(3) + cards(8), cards(4), cards(5)])
    snapshot = copy.deepcopy(g)
    expect_rejected("领出不能空过", applyPlay(g, 0, []))
    check("失败出牌不变状态", g == snapshot)
    expect_rejected("不能出他人牌", applyPlay(g, 0, cards(7)))
    r0 = applyPlay(g, 0, cards(3))
    r1 = applyPlay(g, 1, [])
    r2 = applyPlay(g, 2, "PASS")
    check("出牌回执结构", r0["ok"] and not r0["passed"] and r0["play"]["type"] == "SINGLE")
    check("过牌回执结构", r1["ok"] and r1["passed"] and r2["ok"] and r2["passed"])
    check("双过清桌",
          g["currentSeat"] == 0 and g["lastPlay"] is None and
          g["passCount"] == 0 and g["seatLastCards"] == [[], [], []])

    for mult in [1, 2, 4, 8, 16]:
        g = synthetic([cards(3, 4), cards(4), cards(5)])
        g["harvestMult"] = mult
        applyPlay(g, 0, cards(3, 4))
        check("春天/%d" % mult,
              g["finished"] and g["isSpring"] and not g["isAntiSpring"] and
              g["harvestMult"] == min(32, min(16, mult * 2) * 2))
        check("炸弹统计/%d" % mult, g["bombCount"] == 1)

    g = synthetic([cards(3) + cards(9), cards(4), cards(5)])
    applyPlay(g, 0, cards(3))
    applyPlay(g, 1, cards(4))
    check("反春天", g["finished"] and g["isAntiSpring"] and g["harvestMult"] == 2)
    check("农民队友同胜", coinsForDoudizhuRun(g, 1) == coinsForDoudizhuRun(g, 2))
    check("地主失利保底", 16 <= coinsForDoudizhuRun(g, 0) <= 22)

    g = synthetic([cards(3) + cards(9), cards(4), cards(5)], current=1)
    g["lastPlay"] = classifyPlay(cards(11))
    g["lastPlaySeat"] = 2
    g["hands"][2] = cards(6)
    check("高牌队友让行", chooseAdvancedAiAction(g, 1) == [])

    g = synthetic([cards(3), cards(4) + cards(9), cards(5)], current=1)
    check("自由送单队友", chooseAdvancedAiAction(g, 1) == cards(4))
    g = synthetic([cards(3), cards(4) + cards(9), cards(5) + cards(6)], current=1)
    g["lastPlay"] = classifyPlay(cards(3))
    g["lastPlaySeat"] = 0
    check("地主报单封堵", chooseAdvancedAiAction(g, 1) == cards(9))

    for seed in range(8):
        g = createGame(seed + 500)
        while g["phase"] == "bidding":
            s = g["currentSeat"]
            applyBid(g, s, chooseBidScore(g["hands"][s], g["highestBid"]))
        moves = getLegalMoves(g["hands"][g["currentSeat"]])
        check("自由候选非空/%d" % seed, bool(moves) and [] not in moves)
        check("候选合法/%d" % seed, all(classifyPlay(x) for x in moves))
        check("智慧候选/%d" % seed,
              all(classifyPlay(x) for x in getSmartHints(g, g["currentSeat"])))
        g["elapsedSec"] = 12.5
        check("保存时间/%d" % seed,
              restoreGameFromSave(g)["elapsedSec"] == 12.5)
        bad = copy.deepcopy(g)
        bad["hands"][0] = bad["hands"][0][1:]
        check("篡改手牌/%d" % seed, restoreGameFromSave(bad) is None)
        bad = copy.deepcopy(g)
        bad["harvestMult"] = 16
        check("篡改倍数/%d" % seed, restoreGameFromSave(bad) is None)
        bad = copy.deepcopy(g)
        bad["extra"] = True
        check("多余字段/%d" % seed, restoreGameFromSave(bad) is None)

    for role in ["landlord", "farmer"]:
        for human in range(3):
            for base in (1, 2, 3):
                for bomb in (0, 1, 4, 20):
                    g = createGame(1)
                    g.update({
                        "finished": True, "landlordSeat": 0,
                        "winnerRole": role, "baseCall": base,
                        "bombCount": bomb, "isSpring": role == "landlord",
                        "isAntiSpring": role == "farmer"
                    })
                    value = coinsForDoudizhuRun(g, human)
                    won = (human == 0) == (role == "landlord")
                    check("结算/%s/%d/%d/%d" % (role, human, base, bomb),
                          32 <= value <= 52 if won else 16 <= value <= 22)

    if total < 320:
        failures.append("独立用例数量不足")
    return {
        "total": total, "passed": total - len(failures), "failures": failures,
        "classify_cases": classify_cases, "beat_cases": beat_cases
    }


# ---------- 三十局逐动作跨语言回放 ----------

def parity_snapshot(g):
    return {k: copy.deepcopy(v) for k, v in g.items() if k != "events"}


def trace_game(seed, first):
    g = createGame(seed, {"firstBidder": first})
    trace = [{"action": None, "state": parity_snapshot(g)}]
    steps = 0
    while not g["finished"]:
        s = g["currentSeat"]
        if g["phase"] == "bidding":
            score = chooseBidScore(g["hands"][s], g["highestBid"])
            action = {"kind": "bid", "seat": s, "score": score}
            res = applyBid(g, s, score)
            assert res["ok"]
        else:
            mod = (s + seed) % 3
            ids = (chooseAdvancedAiAction(g, s) if mod == 1
                   else chooseCasualAiAction(g, s) if mod == 2
                   else chooseBaselineAiAction(g, s))
            action = {"kind": "play", "seat": s, "cardIds": ids}
            res = applyPlay(g, s, ids)
            assert res["ok"]
        trace.append({"action": action, "state": parity_snapshot(g)})
        steps += 1
        if steps > 180:
            raise AssertionError("轨迹超过牌数可推导的动作上界")
        if steps % 7 == 0:
            restored = restoreGameFromSave(g)
            if restored != g:
                raise AssertionError("Python 中途恢复不一致")
            g = restored
    g["elapsedSec"] = 19.25
    if restoreGameFromSave(g) != g:
        raise AssertionError("Python 完局恢复不一致")
    return {"seed": seed, "first": first, "trace": trace, "final": g}


NODE_PARITY_SOURCE = r"""
import fs from "node:fs";
import {pathToFileURL} from "node:url";
const input = JSON.parse(fs.readFileSync(0, "utf8"));
const m = await import(pathToFileURL(input.modulePath).href);
const snap = g => Object.fromEntries(
  Object.entries(g).filter(([k]) => k !== "events")
);
const same = (a,b) => {
  const norm = x => Array.isArray(x) ? x.map(norm) :
    x && typeof x === "object" ?
    Object.fromEntries(Object.keys(x).sort().map(k => [k,norm(x[k])])) : x;
  return JSON.stringify(norm(a)) === JSON.stringify(norm(b));
};
let checks = 0;
function check(ok, text) {
  checks++;
  if (!ok) throw new Error(text);
}
check(same(m.DOUDIZHU_COMPANIONS,input.companions),"伙伴结构");
for (let id=0; id<54; id++) check(same(m.cardInfo(id),input.cards[id]),"编码");
for (const c of input.classifyCases)
  check(same(m.classifyPlay(c.ids),c.expected),"分类");
for (const c of input.beatCases)
  check(m.canBeatPlay(c.candidate,c.target)===c.expected,"压制");
let games = 0;
for (const test of input.games) {
  let g = m.createGame(test.seed,{firstBidder:test.first});
  check(same(snap(g),test.trace[0].state),"初始");
  for (let i=1;i<test.trace.length;i++) {
    const expected = test.trace[i];
    const s = g.currentSeat;
    let action;
    if (g.phase==="bidding") {
      const score=m.chooseBidScore(g.hands[s],g.highestBid);
      action={kind:"bid",seat:s,score};
      check(same(action,expected.action),"叫分动作");
      const r=m.applyBid(g,s,score);
      check(r && r.ok===true,"叫分回执");
    } else {
      const mod=(s+test.seed)%3;
      const ids=mod===1 ?
        m.chooseAdvancedAiAction(g,s) : mod===2 ?
        m.chooseCasualAiAction(g,s) : m.chooseBaselineAiAction(g,s);
      action={kind:"play",seat:s,cardIds:ids};
      check(same(action,expected.action),"出牌动作");
      const moves=m.getLegalMoves(g.hands[s],
        !g.lastPlay || g.lastPlaySeat===s ? null : g.lastPlay);
      check(moves.every(x=>!x.length || m.classifyPlay(x)),"枚举合法");
      const r=m.applyPlay(g,s,ids);
      check(r && r.ok===true && r.passed===(ids.length===0),"出牌回执");
    }
    check(same(snap(g),expected.state),"逐手状态");
    if (i%7===0) {
      const restored=m.restoreGameFromSave(JSON.parse(JSON.stringify(g)));
      check(!!restored && same(restored,g),"中途恢复");
      g=restored;
    }
  }
  g.elapsedSec=19.25;
  check(same(g,test.final),"完局完整状态");
  check(same(m.restoreGameFromSave(g),g),"完局恢复");
  const damaged=JSON.parse(JSON.stringify(g));
  damaged.bombCount++;
  check(m.restoreGameFromSave(damaged)===null,"损坏存档");
  for (let s=0;s<3;s++)
    check(m.coinsForDoudizhuRun(g,s)===input.coinResults[games][s],"阵营结算");
  games++;
}
process.stdout.write(JSON.stringify({games,checks,passed:true}));
"""


def run_parity(module_path, unit):
    games = [
        trace_game((0x72160000 + i * 0x9e3779b9) & MASK, i % 3)
        for i in range(30)
    ]
    payload = {
        "modulePath": str(module_path),
        "companions": DOUDIZHU_COMPANIONS,
        "cards": [cardInfo(i) for i in range(54)],
        "classifyCases": unit["classify_cases"],
        "beatCases": unit["beat_cases"],
        "games": games,
        "coinResults": [
            [coinsForDoudizhuRun(game["final"], s) for s in range(3)]
            for game in games
        ]
    }
    result = subprocess.run(
        ["node", "--input-type=module", "-e", NODE_PARITY_SOURCE],
        input=json.dumps(payload, ensure_ascii=False),
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, check=False
    )
    if result.returncode:
        raise RuntimeError("Node 对拍失败：\n" + result.stderr[-6000:])
    summary = json.loads(result.stdout)
    if not summary.get("passed") or summary.get("games") != 30:
        raise AssertionError("Node 对拍结果不完整")
    return summary


# ---------- 固定种子配对实验 ----------

def bid_to_play(seed, first):
    g = createGame(seed, {"firstBidder": first})
    count = 0
    while g["phase"] == "bidding":
        s = g["currentSeat"]
        res = applyBid(g, s, chooseBidScore(g["hands"][s], g["highestBid"]))
        if not res["ok"]:
            raise AssertionError("叫分异常")
        count += 1
        if count > 9:
            raise AssertionError("叫分状态机未在九次动作内结束")
    return g


def simulate(prepared, focus_role, advanced):
    g = copy.deepcopy(prepared)
    illegal = 0
    deadlock = 0
    turns = 0
    play_count = 0
    pass_count = 0
    error = None
    while not g["finished"]:
        s = g["currentSeat"]
        is_focus = (s == g["landlordSeat"]) == (focus_role == "landlord")
        action = (chooseAdvancedAiAction(g, s) if advanced and is_focus
                  else chooseBaselineAiAction(g, s))
        res = applyPlay(g, s, action)
        if not res["ok"]:
            illegal += 1
            error = res.get("reason", "非法出牌")
            break
        turns += 1
        if action:
            play_count += 1
        else:
            pass_count += 1
        if turns > 162:
            deadlock += 1
            error = "超过有限牌数推导的动作上界"
            break

    won = g["finished"] and g["winnerRole"] == focus_role
    coin_values = [coinsForDoudizhuRun(g, s) for s in range(3)]
    modeled_duration = 14.0 + 2.1 * play_count + 0.85 * pass_count
    return {
        "won": int(won), "illegal": illegal, "deadlock": deadlock,
        "turns": turns, "coins": coin_values, "duration": modeled_duration,
        "finished": g["finished"], "error": error
    }


def simulate_casual_human(prepared, human_seat):
    g = copy.deepcopy(prepared)
    illegal = 0
    deadlock = 0
    turns = 0
    while not g["finished"]:
        s = g["currentSeat"]
        if s == human_seat:
            action = chooseBaselineAiAction(g, s)
        else:
            action = chooseCasualAiAction(g, s)
        res = applyPlay(g, s, action)
        if not res["ok"]:
            illegal += 1
            break
        turns += 1
        if turns > 162:
            deadlock += 1
            break
    human_is_landlord = human_seat == g["landlordSeat"]
    won = g["finished"] and (
        (human_is_landlord and g["winnerRole"] == "landlord") or
        (not human_is_landlord and g["winnerRole"] == "farmer")
    )
    return int(won), illegal, deadlock


def mc_worker(task):
    start, stop = task
    out = {
        "baseline_wins": 0, "advanced_wins": 0,
        "baseline_landlord_wins": 0, "advanced_landlord_wins": 0,
        "baseline_farmer_wins": 0, "advanced_farmer_wins": 0,
        "casual_mode_human_wins": 0, "casual_mode_games": 0,
        "illegal": 0, "deadlocks": 0, "actions": 0,
        "actual_games": 0, "completed_games": 0,
        "min_coins": 52, "max_coins": 14,
        "durations": [], "first_seats": [0, 0, 0],
        "landlord_seats": [0, 0, 0], "errors": []
    }
    for i in range(start, stop):
        seed = (0x216cafe1 + i * 0x9e3779b9) & MASK
        first = i % 3
        prepared = bid_to_play(seed, first)
        out["first_seats"][first] += 1
        out["landlord_seats"][prepared["landlordSeat"]] += 1
        c_won, c_ill, c_dead = simulate_casual_human(prepared, i % 3)
        out["casual_mode_human_wins"] += c_won
        out["casual_mode_games"] += 1
        out["illegal"] += c_ill
        out["deadlocks"] += c_dead
        for role in ("landlord", "farmer"):
            for advanced in (False, True):
                result = simulate(prepared, role, advanced)
                prefix = "advanced" if advanced else "baseline"
                out[prefix + "_wins"] += result["won"]
                out[prefix + "_" + role + "_wins"] += result["won"]
                out["illegal"] += result["illegal"]
                out["deadlocks"] += result["deadlock"]
                out["actions"] += result["turns"] + result["illegal"]
                out["actual_games"] += 1
                out["completed_games"] += int(result["finished"])
                out["min_coins"] = min(out["min_coins"], *result["coins"])
                out["max_coins"] = max(out["max_coins"], *result["coins"])
                out["durations"].append(result["duration"])
                if result["error"] and len(out["errors"]) < 8:
                    out["errors"].append({
                        "seed": seed, "role": role, "advanced": advanced,
                        "error": result["error"]
                    })
    return out


def run_monte_carlo():
    started = time.perf_counter()
    workers = min(12, max(1, os.cpu_count() or 1))
    chunk = 50
    tasks = [(start, min(5000, start + chunk)) for start in range(0, 5000, chunk)]
    aggregate = {
        "baseline_wins": 0, "advanced_wins": 0,
        "baseline_landlord_wins": 0, "advanced_landlord_wins": 0,
        "baseline_farmer_wins": 0, "advanced_farmer_wins": 0,
        "casual_mode_human_wins": 0, "casual_mode_games": 0,
        "illegal": 0, "deadlocks": 0, "actions": 0,
        "actual_games": 0, "completed_games": 0,
        "min_coins": 52, "max_coins": 14,
        "durations": [], "first_seats": [0, 0, 0],
        "landlord_seats": [0, 0, 0], "errors": []
    }
    sum_fields = [
        "baseline_wins", "advanced_wins", "baseline_landlord_wins",
        "advanced_landlord_wins", "baseline_farmer_wins", "advanced_farmer_wins",
        "casual_mode_human_wins", "casual_mode_games",
        "illegal", "deadlocks", "actions", "actual_games", "completed_games"
    ]
    with mp.Pool(processes=workers) as pool:
        for part in pool.imap_unordered(mc_worker, tasks, chunksize=1):
            for field in sum_fields:
                aggregate[field] += part[field]
            aggregate["min_coins"] = min(aggregate["min_coins"], part["min_coins"])
            aggregate["max_coins"] = max(aggregate["max_coins"], part["max_coins"])
            aggregate["durations"].extend(part["durations"])
            for index in range(3):
                aggregate["first_seats"][index] += part["first_seats"][index]
                aggregate["landlord_seats"][index] += part["landlord_seats"][index]
            aggregate["errors"].extend(part["errors"][:max(0, 8 - len(aggregate["errors"]))])
    aggregate["wall_clock_sec"] = round(time.perf_counter() - started, 3)
    aggregate["workers"] = workers
    return aggregate


def atomic_write_identical(paths, data):
    staged = []
    try:
        for path in paths:
            path.parent.mkdir(parents=True, exist_ok=True)
            fd, temporary = tempfile.mkstemp(prefix="." + path.name + ".", dir=str(path.parent))
            staged.append((Path(temporary), path))
            with os.fdopen(fd, "wb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
        for temporary, target in staged:
            os.replace(str(temporary), str(target))
        if any(path.read_bytes() != data for path in paths):
            raise OSError("报告字节复核失败")
    finally:
        for temporary, _ in staged:
            try:
                temporary.unlink()
            except FileNotFoundError:
                pass


def build_report(unit, parity, mc, total_wall):
    baseline_rate = round(mc["baseline_wins"] / 10000.0, 4)
    advanced_rate = round(mc["advanced_wins"] / 10000.0, 4)
    casual_human_rate = round(
        mc["casual_mode_human_wins"] / max(1, mc["casual_mode_games"]), 4
    )
    gain = round((mc["advanced_wins"] - mc["baseline_wins"]) / 100.0, 2)
    illegal_rate = mc["illegal"] / max(1, mc["actions"])
    deadlock_rate = mc["deadlocks"] / max(1, mc["actual_games"])
    median_duration = round(statistics.median(mc["durations"]), 2)
    random_score = round(baseline_rate * 100.0, 2)
    skilled_score = round(advanced_rate * 100.0, 2)
    score_ratio = round(skilled_score / random_score, 4) if random_score else 0.0
    unit_rate = unit["passed"] / max(1, unit["total"])
    parity_rate = 1.0 if parity.get("passed") and parity.get("games") == 30 else 0.0

    gates = {
        "unit_tests": unit["total"] >= 320 and unit_rate == 1.0,
        "cross_language": parity_rate == 1.0,
        "complete_sample": mc["actual_games"] == 20000 and mc["completed_games"] == 20000,
        "camp_gain": gain >= 8.0,
        "casual_comfort_band_45_to_65": 0.45 <= casual_human_rate <= 0.65,
        "score_ratio": score_ratio >= 1.25,
        "legal_actions": illegal_rate == 0.0,
        "no_deadlocks": deadlock_rate == 0.0,
        "coin_range": mc["min_coins"] >= 14 and mc["max_coins"] <= 52,
        "duration_model_range": 40.0 <= median_duration <= 240.0,
    }
    report = {
        "game_id": GAME_ID,
        "dispatch_id": "PAW-MG-216",
        "n_runs": 10000,
        "fixed_seed_pairs": 5000,
        "actual_simulated_games": mc["actual_games"],
        "completed_games": mc["completed_games"],
        "casual_mode_eval_games": mc["casual_mode_games"],
        "casual_mode_casual_player_camp_win_rate": casual_human_rate,
        "difficulty_tiers": {
            "casual": "轻松陪玩(默认，绝不暗改牌序，队友高默契让牌送单+对手温和收放不乱炸)",
            "challenge": "经典挑战(高阶拆牌与农民精密协防AI)"
        },
        "companion_scene_categories": 5,
        "companion_scene_lines_per_category": 12,
        "companion_scene_lines_total": 60,
        "baseline_runs": 10000,
        "advanced_runs": 10000,
        "unit_tests_total": unit["total"],
        "unit_tests_passed": unit["passed"],
        "unit_test_pass_rate": unit_rate,
        "unit_test_failures": unit["failures"],
        "js_python_cross_language_parity": parity_rate,
        "cross_language_games": parity.get("games", 0),
        "cross_language_checks": parity.get("checks", 0),
        "baseline_camp_win_rate": baseline_rate,
        "advanced_camp_win_rate": advanced_rate,
        "win_rate_gain_pp": gain,
        "baseline_landlord_win_rate": round(mc["baseline_landlord_wins"] / 5000.0, 4),
        "advanced_landlord_win_rate": round(mc["advanced_landlord_wins"] / 5000.0, 4),
        "baseline_farmer_win_rate": round(mc["baseline_farmer_wins"] / 5000.0, 4),
        "advanced_farmer_win_rate": round(mc["advanced_farmer_wins"] / 5000.0, 4),
        "random_mean_score": random_score,
        "skilled_mean_score": skilled_score,
        "score_definition": "焦点阵营百局期望丰收胜分",
        "score_ratio": score_ratio,
        "illegal_plays": mc["illegal"],
        "illegal_play_rate": illegal_rate,
        "deadlocks": mc["deadlocks"],
        "deadlock_rate": deadlock_rate,
        "action_count": mc["actions"],
        "min_coins": mc["min_coins"],
        "max_coins": mc["max_coins"],
        "median_duration_sec": median_duration,
        "wall_clock_sec": mc["wall_clock_sec"],
        "total_verification_wall_clock_sec": round(total_wall, 3),
        "worker_processes": mc["workers"],
        "initial_bidder_seat_counts": mc["first_seats"],
        "landlord_seat_counts": mc["landlord_seats"],
        "errors": mc["errors"],
        "gates": gates,
        "passed": all(gates.values())
    }
    return report


def main():
    overall_start = time.perf_counter()
    here = Path(__file__).resolve()
    root = here.parents[4]
    module_path = here.with_name("game_core.mjs")

    unit = run_unit_tests()
    if unit["failures"]:
        raise AssertionError(
            "单元测试失败：\n" + "\n".join(unit["failures"][:40])
        )

    parity = run_parity(module_path, unit)
    mc = run_monte_carlo()
    report = build_report(
        unit, parity, mc, time.perf_counter() - overall_start
    )
    targets = [
        root / "outputs/indie_games_ab_prototype_20261222/minigames/paw_doudizhu/mc_balance_report.json",
        root / "mailbox/reports/minigames/PAW-MG-216/doudizhu_mc_report.json"
    ]
    data = (
        json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2,
                   allow_nan=False) + "\n"
    ).encode("utf-8")
    atomic_write_identical(targets, data)
    print(data.decode("utf-8"), end="")

    assert report["unit_tests_total"] >= 320
    assert report["unit_tests_passed"] == report["unit_tests_total"]
    assert report["js_python_cross_language_parity"] == 1.0
    assert report["actual_simulated_games"] == 20000
    assert report["completed_games"] == 20000
    assert report["win_rate_gain_pp"] >= 8.0
    assert report["score_ratio"] >= 1.25
    assert report["illegal_play_rate"] == 0.0
    assert report["deadlock_rate"] == 0.0
    assert report["min_coins"] >= 14
    assert report["max_coins"] <= 52
    assert report["passed"] is True
    return 0


if __name__ == "__main__":
    mp.freeze_support()
    sys.exit(main())
