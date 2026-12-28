"use strict";

const { randomInt } = require("crypto");
const TURN_MS = 45000;

class RuleError extends Error {}
function check(ok, message) {
  if (!ok) throw new RuleError(message);
}

function newRoom(user) {
  return { members: [user, null, null, null], round: 0, game: null, deadline: 0, recent: [] };
}

function record(room, seat, action, timedOut) {
  const play = action.type === "PLAY";
  room.recent.unshift({ seat, cards: play ? action.cardIds : [], timedOut });
  room.recent.length = Math.min(room.recent.length, 4);
}

// H5 传入原生 ESM 内核，微信传入同源编译的 CommonJS 内核。
module.exports = function createRules(core) {
  function autoPlay(room, timedOut) {
    const game = room.game;
    const seat = game.turnSeat;
    const action = core.chooseAiPlayFromObs(core.buildAiObservation(game, seat));
    core.applyPlayAction(game, seat, action);
    record(room, seat, action, timedOut);
  }

  // 只在云端推进。一次请求处理连续 AI 回合，直到需要真人决策。
  function advance(room, now) {
    const game = room.game;
    if (game.phase === "REVEAL_PHASE") {
      for (const p of game.players) {
        if (p.revealChoice === null && !room.members[p.seat]) {
          const choice = core.chooseAiRevealFromObs(core.buildAiObservation(game, p.seat));
          core.submitRevealDecision(game, p.seat, choice);
        }
      }
      if (game.phase === "REVEAL_PHASE") return; // 另一人先做决定不会重置倒计时
    }
    let steps = 0;
    while (game.phase === "PLAY_PHASE" && !room.members[game.turnSeat]) {
      if (++steps > 216) throw new Error("AI 回合异常");
      autoPlay(room, false);
    }
    room.deadline = game.phase === "ROUND_END" ? 0 : now + (room.turnMs || TURN_MS);
  }

  // 无需常驻进程。只有已入座的用户可触发超时推进。
  function expireTurn(room, now) {
    if (!room.deadline || now < room.deadline) return false;
    const game = room.game;
    if (game.phase === "REVEAL_PHASE") {
      for (const p of game.players) {
        if (p.revealChoice === null) core.submitRevealDecision(game, p.seat, "HIDE");
      }
    } else {
      autoPlay(room, true);
    }
    advance(room, now);
    return true;
  }

  function change(room, seat, req, now) {
    const game = room.game;
    const host = room.members.findIndex(Boolean) === seat;
    switch (req.type) {
      case "leave":
        check(!game || game.phase === "ROUND_END", "本局还在进行，可返回后重连");
        room.members[seat] = null;
        return;
      case "again":
        check(host && game && game.phase === "ROUND_END", "请等房主重新开桌");
        room.game = null;
        room.recent = [];
        if (room.practice) change(room, seat, { type: "start" }, now);
        return;
      case "start":
        check(host && !game, "只有房主可以开局");
        check(room.practice || room.members.filter(Boolean).length >= 2, "请至少邀请一位朋友");
        room.round++;
        room.game = core.createHongshiGame({ seed: randomInt(1, 2 ** 32), startSeat: randomInt(4) });
        room.deadline = now + (room.turnMs || TURN_MS);
        break;
      case "reveal":
        check(game && game.phase === "REVEAL_PHASE" && game.players[seat].revealChoice === null,
          "当前不需要亮牌");
        check(req.choice === "REVEAL" || req.choice === "HIDE", "请选择亮牌或暗打");
        core.submitRevealDecision(game, seat, req.choice);
        break;
      case "play":
      case "pass": {
        check(game && game.phase === "PLAY_PHASE" && game.turnSeat === seat, "还没轮到你");
        const cards = req.cards;
        if (req.type === "play") {
          check(Array.isArray(cards) && cards.length > 0 && cards.length <= 14 &&
            new Set(cards).size === cards.length &&
            cards.every(id => game.players[seat].hand.some(c => c.id === id)), "请选择自己的手牌");
        }
        const action = req.type === "play" ? { type: "PLAY", cardIds: cards } : { type: "PASS" };
        try {
          core.applyPlayAction(game, seat, action);
        } catch (error) {
          throw new RuleError(error.message);
        }
        record(room, seat, action, false);
        break;
      }
      default:
        throw new RuleError("不支持此操作");
    }
    advance(room, now);
  }

  // 逐字段构造可见信息。洗牌种子、未公开的选择、其他手牌和用户标识均留在云端。
  function view(room, seat) {
    const g = room.game;
    const ended = g && g.phase === "ROUND_END";
    const seats = room.members.map((member, i) => ({
      human: !!member, count: g ? g.players[i].hand.length : 0,
      rank: g ? g.players[i].finishRank : null,
      red: ended ? g.settlement.redSeats.includes(i) : !!(g && g.publicInfo.revealedRedCardsBySeat[i].length),
      shown: g ? g.publicInfo.revealedRedCardsBySeat[i] : [],
      score: ended ? g.scores[i] : 0
    }));
    const base = { seat, seats, practice: !!room.practice, host: room.members.findIndex(Boolean), round: room.round,
      phase: g ? g.phase : "WAIT", deadline: room.deadline };
    if (!g) return base;
    const lead = g.trickLead;
    return {
      ...base, hand: g.players[seat].hand.map(c => c.id),
      reveal: g.phase === "REVEAL_PHASE" && g.players[seat].revealChoice === null,
      multiplier: g.multiplier, turn: g.phase === "PLAY_PHASE" ? g.turnSeat : -1,
      first: g.isFirstPlayOfRound, recent: room.recent,
      lead: lead ? { seat: lead.seat, cards: lead.play.cards.map(c => c.id) } : null,
      hints: core.getPlayerSmartHints(g, seat).map(play => play.cards.map(c => c.id)),
      mode: ended ? g.settlement.mode : ""
    };
  }

  return { RuleError, check, newRoom, change, expireTurn, view };

};
