import * as flip from "../paw_reversi/game_core.mjs";
import { ColorCardsSession, chooseHeuristicAction, mulberry32 } from "../paw_color_cards/game_core.mjs";
import { GardenTeaSession } from "../paw_garden_tea/game_core.mjs";
import { check, end, finish, seed, turn } from "./build_match.mjs";

const side = i => i ? -1 : 1;
const spots = (g, i) => flip.getLegalMoves(g.board, side(i));
const index = m => m.r * 6 + m.c;
function place(t, move, now) {
  const g = t.game;
  const i = g.turn;
  g.board = flip.applyMoveOnClone(g.board, move, side(i));
  g.last = index(move);
  const { player, ai } = flip.countPieces(g.board);
  g.scores = [player, ai];
  if (spots(g, 1 - i).length) turn(t, 1 - i, now);
  else if (spots(g, i).length) turn(t, i, now);
  else finish(t, g.scores);
}
export const reversi = {
  start(t, now) {
    t.game = { phase: "FLIP", board: flip.createInitialBoard(), last: -1, scores: [2, 2] };
    turn(t, 0, now);
  },
  move(t, i, q, now) {
    check(t.game.turn === i, "请等对手落子");
    const move = spots(t.game, i).find(m => index(m) === q.cell);
    check(q.action === "place" && move, "请落在亮点上");
    place(t, move, now);
  },
  expire(t, now) {
    place(t, flip.choosePositionalHeuristicMove(t.game.board, side(t.game.turn)), now);
  },
  view(t, i) {
    const g = t.game;
    return { board: g.board.flat(), last: g.last, counts: g.scores, turn: g.turn,
      legal: g.turn === i && g.phase !== end ? spots(g, i).map(index) : [] };
  }
};

const who = ["player", "ai"];
function restore(g) {
  // 快照只存 JSON。补回原型和重洗弃牌堆时所需的随机数函数。
  const session = Object.assign(Object.create(ColorCardsSession.prototype), g.session);
  session.rng = mulberry32(session.seed ^ session.plyCount);
  return session;
}
function cardAction(t, i, action, now) {
  const g = t.game;
  check(g.turn === i, "还没轮到你");
  const s = restore(g);
  const ids = action.uids;
  if (action.type === "play") {
    check(Array.isArray(ids) && ids.length > 0 && new Set(ids).size === ids.length, "请选择不同的手牌");
    check([0, 1, 2, 3].includes(action.wildSuit ?? 0), "花色无效");
    check(s.playTurnCards(who[i], ids, action.wildSuit).accepted, "首张要能接上，连打必须同点，彩爪只能单出");
  } else {
    check(action.type === "draw" && s.drawTurnCard(who[i]).accepted, "当前不能摸牌");
  }
  g.session = s;
  g.last = { seat: i, count: ids?.length ?? 0 };
  if (s.finished) finish(t, who.map(id => Number(id === s.winner)));
  else turn(t, who.indexOf(s.turn), now);
}
export const colors = {
  start(t, now) {
    t.game = { phase: "COLOR", session: new ColorCardsSession(seed()) };
    turn(t, 0, now);
  },
  move(t, i, q, now) {
    cardAction(t, i, { type: q.action, uids: q.action === "play" ? q.cards : null, wildSuit: q.suit }, now);
  },
  expire(t, now) {
    const i = t.game.turn;
    cardAction(t, i, chooseHeuristicAction(restore(t.game), who[i]), now);
  },
  view(t, i) {
    const g = t.game, s = restore(g);
    const hint = g.turn === i && !s.finished ? chooseHeuristicAction(s, who[i], mulberry32(s.plyCount)) : null;
    return { turn: g.turn, hand: i < 0 ? [] : i ? s.aiHand : s.playerHand, hint, last: g.last,
      counts: [s.playerHand.length, s.aiHand.length], suit: s.activeSuit, top: s.getTopDiscard(),
      playable: g.turn === i ? s.getPlayableLeads(who[i]).map(c => c.uid) : [], left: s.drawPile.length };
  }
};

// 配方中有 Map 和随机数闭包。最多 24 步，从种子回放比序列化闭包更简单可靠。
function brew(g) {
  const s = new GardenTeaSession(g.seed);
  for (const slot of g.picks) {
    s.toggleTraySlot(slot);
    if (s.getSelectedSlots().length === 3) s.brewCurrentOrder();
  }
  return s;
}
function pick(t, slot, now) {
  const g = t.game;
  g.picks.push(slot);
  const s = brew(g);
  if (s.finished) finish(t, [s.score, s.score]);
  else turn(t, 1 - g.turn, now);
}
export const tea = {
  start(t, now) {
    t.game = { phase: "TEA", seed: seed(), picks: [] };
    turn(t, 0, now);
  },
  move(t, i, q, now) {
    const g = t.game;
    check(g.turn === i, "等伙伴选一枚花果");
    const item = brew(g).tray[q.slot];
    check(q.action === "pick" && Number.isInteger(q.slot) && item && !item.inLeftCup, "请选择托盘上的花果");
    pick(t, q.slot, now);
  },
  expire(t, now) {
    const s = brew(t.game);
    pick(t, s.tray.find(item => !item.inLeftCup).slotIdx, now);
  },
  view(t) {
    const s = brew(t.game);
    return { turn: t.game.turn, tray: s.tray, order: Math.min(8, s.orderIndex + 1),
      goal: [...s.leftTarget], perfect: s.perfectCount, score: s.score };
  }
};

// 三款休闲游戏通过现有桥接 SDK 上报分数。仅用于本桌娱乐，不产生公共奖励。
export const challenge = {
  start(t, now) {
    t.game = { phase: "CHALLENGE", seed: seed() & 0x7fffffff || 1, scores: t.members.map(() => null) };
    t.deadline = now + 300000;
  },
  move(t, seat, req) {
    const g = t.game;
    check(req.action === "score" && Number.isInteger(req.score) && req.score >= 0 && req.score <= 999999,
      "挑战分数无效");
    check(g.scores[seat] === null && req.challenge === g.seed, "本轮成绩已锁定");
    g.scores[seat] = req.score;
    if (g.scores.every(n => n !== null)) finish(t, g.scores);
  },
  expire(t) { finish(t, t.game.scores.map(n => n ?? 0)); },
  view(t) { return { challenge: t.game.seed, submitted: t.game.scores }; }
};
