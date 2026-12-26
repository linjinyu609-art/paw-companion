import { findGame, avatars, clocks, modes, defaultNames } from "./render_catalog.mjs";
import { check, end, RuleError, hongshi, seed } from "./build_match.mjs";
import { reversi, colors, tea, challenge } from "./build_duels.mjs";
import { mahjong } from "./build_mahjong.mjs";

const adapters = { red: hongshi, flip: reversi, color: colors, tea,
  chuan: mahjong(true), jin: mahjong(false), shell: challenge, hop: challenge, flower: challenge };
const initial = { id: "red", seconds: 45, mode: "xuezhan", bots: true };
const ai = i => ({ name: defaultNames[i], avatar: avatars[i], bot: true });
const game = r => findGame(r.config.id);
const finished = r => r.game?.game.phase === end;
const hostOnly = (r, i) => check(i === r.host, "只有房主可以操作");

function profile(q, i) {
  const name = typeof q.name === "string" ? q.name.trim().replace(/[\p{Cc}\p{Cf}<>]/gu, "") : "";
  return { name: [...name].slice(0, 10).join("") || defaultNames[i],
    avatar: avatars.includes(q.avatar) ? q.avatar : avatars[i] };
}
function config(options = {}) {
  const { id, seconds, mode, bots } = { ...initial, ...options };
  check(findGame(id) && clocks.includes(seconds) && typeof mode === "string" &&
    Object.hasOwn(modes, mode) && typeof bots === "boolean", "房间设置无效");
  return { id, seconds, mode, bots };
}
function join(r, i, q) {
  check(!r.practice, "练习房不接受邀请");
  const p = profile(q, i);
  if (r.people.some(other => other?.name === p.name)) {
    const free = defaultNames.findIndex(name => !r.people.some(other => other?.name === name));
    if (p.name === defaultNames[0] && free !== -1) {
      p.name = defaultNames[free]; p.avatar = avatars[free];
    } else {
      const base = [...p.name].slice(0, 8).join("");
      for (let n = 2; r.people.some(other => other?.name === p.name); n++) p.name = base + "·" + n;
    }
  }
  r.people[i] = p;
  r.ready[i] = false;
  r.order.push(i);
}
function newRoom(user, q) {
  const r = { epoch: seed(), config: config(q.config), members: [user, null, null, null], host: 0, round: 0, game: null,
    people: Array(4).fill(null), ready: Array(4).fill(false), order: [], history: [] };
  join(r, 0, q);
  return r;
}
function reset(r) { r.ready.fill(false); r.epoch = seed(); }
function lineup(r) { return r.order.slice(0, game(r).size); }
function blocked(r) {
  const line = lineup(r), g = game(r);
  if (line.length < 2) return "再邀请一位好友";
  if (g.size === 4 && !g.challenge && !r.config.bots && line.length < 4) return "等四位好友到齐";
  if (line.some(i => i !== r.host && !r.ready[i])) return "等好友准备";
  return "";
}
function start(r, now) {
  const g = game(r);
  if (r.practice) check(g.size === 4 && !g.challenge, "请从单人游戏开始练习");
  else check(!blocked(r), blocked(r));
  const line = lineup(r);
  const size = g.challenge ? line.length : g.size;
  const members = Array.from({ length: size }, (_, i) => i < line.length);
  const taken = new Set(r.people.filter(Boolean).map(p => p.name));
  const people = members.map((human, i) => {
    if (human) return r.people[line[i]];
    const bot = ai(i);
    if (taken.has(bot.name)) bot.name = "小助手" + (i + 1);
    return bot;
  });
  const desk = {
    line, members, practice: !!r.practice, recent: [], round: 0, game: null,
    people,
    turnMs: r.config.seconds * 1000, mode: r.config.mode
  };
  adapters[g.id].start(desk, now);
  r.epoch = seed();
  r.game = desk;
  r.round++;
}
function record(r) {
  if (!finished(r)) return;
  const t = r.game;
  const scores = t.game.scores;
  const report = { id: game(r).id, round: r.round,
    rows: t.people.map((p, i) => {
      const row = { ...p, score: scores[i] };
      if (r.config.id === "red") row.rank = t.game.players[i].finishRank;
      return row;
    }) };
  r.history.unshift(report);
  r.history.length = Math.min(8, r.history.length);
}
function remove(r, i) {
  r.members[i] = null;
  r.people[i] = null;
  r.ready[i] = false;
  r.order.splice(r.order.indexOf(i), 1);
  if (i === r.host) r.host = r.order[0] ?? -1;
}
// 只有相互独立的提交可以跨版本。服务器仍会核验身份、合法动作和本次是否已答复。
function canRebase(r, i, q) {
  if (q.epoch !== r.epoch) return false;
  if (!r.game) return q.type === "settings" || (q.type === "ready" && q.ready !== r.ready[i]);
  if (q.type !== "move" || finished(r)) return false;
  const s = r.game.line.indexOf(i), g = r.game.game;
  if (s < 0) return false;
  switch (g.phase) {
    case "CHOOSE_MISSING": return g.players[s].missingSuit < 0;
    case "REVEAL_PHASE": return g.players[s].revealChoice === null;
    case "CHALLENGE": return g.scores[s] === null;
    case "REACTION_WINDOW":
    case "ROB_KONG_WINDOW": {
      const w = g.pendingDiscard || g.pendingKong;
      return !!w.eligibleMap[s] && w.choices[s] === undefined;
    }
    default: return false;
  }
}
function change(r, i, q, now) {
  const t = r.game;
  switch (q.type) {
    case "leave":
      check(!t || r.practice || finished(r) || !t.line.includes(i), "正在对局，可以暂离后重连");
      return remove(r, i);
    case "again":
      hostOnly(r, i);
      check(finished(r), "对局还未结束");
      r.game = null;
      reset(r);
      if (r.practice) start(r, now);
      return;
    case "move": {
      check(t && !finished(r), "当前没有进行中的对局");
      const seat = t.line.indexOf(i);
      check(seat >= 0, "观战席不能出手");
      const before = t.game.phase, window = t.game.pendingDiscard || t.game.pendingKong;
      adapters[game(r).id].move(t, seat, q, now);
      if (t.game.phase !== before || window !== (t.game.pendingDiscard || t.game.pendingKong)) r.epoch = seed();
      record(r);
      return;
    }
  }
  check(!t, "请在下一局开始前操作");
  if (q.type === "ready") {
    check(i !== r.host && lineup(r).includes(i) && typeof q.ready === "boolean", "当前无需准备");
    r.ready[i] = q.ready;
    return;
  }
  hostOnly(r, i);
  switch (q.type) {
    case "settings":
      r.config = config(q.config);
      reset(r);
      return;
    case "rotate":
      check(game(r).size === 2 && r.order.length > 2, "没有候场玩家");
      r.order.push(r.order.shift());
      reset(r);
      return;
    case "remove":
      check(Number.isInteger(q.slot) && q.slot !== i && r.members[q.slot], "请选择其他玩家");
      remove(r, q.slot);
      reset(r);
      return;
    case "start": return start(r, now);
    default: throw new RuleError("不支持此操作");
  }
}
function expireTurn(r, now) {
  if (!r.game || finished(r) || now < r.game.deadline) return false;
  adapters[game(r).id].expire(r.game, now);
  r.epoch = seed();
  record(r);
  return true;
}
function view(r, i) {
  const t = r.game;
  const line = t ? t.line : lineup(r);
  const seat = line.indexOf(i);
  return {
    epoch: r.epoch, slot: i, seat, host: r.host, config: r.config, practice: !!r.practice, people: r.people,
    ready: r.ready, order: r.order, line, round: r.round, history: r.history,
    blocked: t ? "" : blocked(r), phase: t ? t.game.phase : "WAIT", deadline: t?.deadline ?? 0,
    players: t?.people, match: t ? adapters[game(r).id].view(t, seat) : null
  };
}
export const rules = { check, RuleError, newRoom, join, change, expireTurn, view, canRebase };
