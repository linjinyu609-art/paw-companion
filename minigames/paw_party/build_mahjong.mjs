import * as chuan from "../paw_sichuan_mahjong/game_core.mjs";
import * as jin from "../paw_shanxi_koudian/game_core.mjs";
import { check, end, seed } from "./build_match.mjs";

const pending = g => g.pendingKong || g.pendingDiscard;
function waiting(g) {
  if (g.phase === end) return [];
  if (g.phase === "SELF_TURN") return [g.turnSeat];
  if (g.phase === "CHOOSE_MISSING") return g.players.filter(p => p.missingSuit < 0).map(p => p.seat);
  const w = pending(g);
  return Object.keys(w.eligibleMap).map(Number).filter(i => w.choices[i] === undefined);
}

// 只让服务器生成合法动作。响应资格、可胡番数及听口不能发给其他座位。
function actions(core, g, i) {
  if (!waiting(g).includes(i)) return [];
  if (g.phase === "CHOOSE_MISSING") return [0, 1, 2].map(suit => ({ type: "MISSING", suit }));
  if (g.phase === "SELF_TURN") {
    const a = core.getLegalSelfActions(g, i);
    const list = a.legalDiscardUids.map(tileUid => ({ type: "DISCARD", tileUid }));
    for (const c of a.baotingCandidates || []) {
      list.push({ type: "DISCARD", tileUid: c.discardUid, declareBaoting: true });
    }
    if (a.canHu) list.push({ type: "SELF_HU" });
    for (const k of a.kongActions) list.push({ type: k.kind, tileType: k.tileType });
    return list;
  }
  const e = pending(g).eligibleMap[i];
  const list = [{ type: "PASS" }];
  if (e.canPeng) list.push({ type: "PENG" });
  if (e.canKong) list.push({ type: "KONG" });
  if (e.canHu || g.phase === "ROB_KONG_WINDOW") list.push({ type: "HU" });
  return list;
}
function robot(core, g, i) {
  if (g.phase === "CHOOSE_MISSING") return { type: "MISSING", suit: core.chooseAiMissingSuit(g, i) };
  if (g.phase === "SELF_TURN") return core.chooseAiSelfAction(g, i);
  return { type: core.chooseAiReaction(g, i) };
}
function submit(core, g, i, a) {
  switch (g.phase) {
    case "CHOOSE_MISSING": return core.submitMissingSuit(g, i, a.suit);
    case "SELF_TURN": return core.applySelfAction(g, i, a);
    case "ROB_KONG_WINDOW": return core.submitRobKongResponse(g, i, a.type);
    case "REACTION_WINDOW": return core.submitDiscardResponse(g, i, a.type);
  }
}

// 定缺、碰杠胡都有多人选择窗口。只结算未答复的座位，不因另一个人提交而延长倒计时。
function advance(core, t, now, keepDeadline = false) {
  const g = t.game;
  for (let n = 0; n < 900; n++) {
    if (g.phase === end) { t.deadline = 0; return; }
    const seats = waiting(g);
    if (!seats.length) throw Error("麻将响应窗口无人可操作");
    const ai = seats.filter(i => !t.members[i]);
    for (const i of ai) submit(core, g, i, robot(core, g, i));
    if (ai.length < seats.length) {
      if (!keepDeadline) t.deadline = now + t.turnMs;
      return;
    }
    keepDeadline = false;
  }
  throw Error("麻将自动推进异常");
}

function seats(g, viewer) {
  return g.players.map((p, i) => ({
    count: p.hand.length, score: g.scores[i], wins: p.winHistory.length,
    exited: !!p.exited, ready: !!p.isBaoting,
    missing: g.phase === "CHOOSE_MISSING" && i !== viewer ? -1 : p.missingSuit ?? -1,
    river: p.river.map(uid => uid >> 2),
    melds: p.melds.map(m => ({ kind: m.kind, tile: i !== viewer && m.kind === "kong_concealed" ? -1 : m.tileType }))
  }));
}

export function mahjong(sichuan) {
  const core = sichuan ? chuan : jin;
  return {
    start(t, now) {
      const options = { seed: seed(), dealerSeat: seed() % 4, mode: t.mode };
      t.game = sichuan ? chuan.createSichuanGame(options) : jin.createShanxiGame(options);
      advance(core, t, now);
    },
    move(t, i, req, now) {
      const g = t.game;
      const list = actions(core, g, i);
      const a = list[req.index];
      check(req.action === "tile" && Number.isInteger(req.index) && a, "这一步不可用，请重新选牌");
      const sameWindow = waiting(g).length > 1;
      submit(core, g, i, a);
      advance(core, t, now, sameWindow);
    },
    expire(t, now) {
      const g = t.game;
      for (const i of waiting(g)) submit(core, g, i, robot(core, g, i));
      advance(core, t, now);
    },
    view(t, i) {
      const g = t.game, w = pending(g);
      const options = actions(core, g, i);
      const hint = options.length ? robot(core, g, i) : null;
      return { turn: g.phase === "SELF_TURN" ? g.turnSeat : -1, dealer: g.dealerSeat,
        hand: g.players[i].hand, seats: seats(g, i), left: g.wall.length,
        pending: w ? { from: w.fromSeat ?? w.seat, tile: w.tileType } : null,
        options, hint: hint && options.findIndex(a => a.type === hint.type && a.tileUid === hint.tileUid &&
          a.tileType === hint.tileType && a.suit === hint.suit && !!a.declareBaoting === !!hint.declareBaoting) };
    }
  };
}
