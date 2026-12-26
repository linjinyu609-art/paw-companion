import { randomInt } from "node:crypto";
import * as cards from "../paw_northeast_hongshi/game_core.mjs";
import createRules from "../paw_northeast_hongshi/multiplayer/build_room.js";

export const red = createRules(cards);
export const { check, RuleError } = red;
export const seed = () => randomInt(1, 2 ** 32);
export const end = "ROUND_END";

// 每个适配器只负责本局，不读 Cookie 或账号。用绝对时间防止重连延长回合。
export function turn(t, seat, now) {
  t.game.turn = seat;
  t.deadline = now + t.turnMs;
}
export function finish(t, scores) {
  t.game.phase = end;
  t.game.scores = scores;
  t.deadline = 0;
}

export const hongshi = {
  start(t, now) { red.change(t, 0, { type: "start" }, now); },
  move(t, seat, req, now) {
    check(["pass", "play", "reveal"].includes(req.action), "请选择亮牌或出牌");
    red.change(t, seat, { type: req.action, choice: req.choice, cards: req.cards }, now);
  },
  expire: red.expireTurn,
  view(t, seat) {
    const { seats, reveal, turn, first, lead, hand, multiplier, recent, hints, mode } = red.view(t, seat);
    return { seats, reveal, turn, first, lead, hand, multiplier, recent, hints, mode };
  }
};
