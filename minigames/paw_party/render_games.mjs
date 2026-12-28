import { getCard } from "./solo/minigames/paw_northeast_hongshi/game_core.mjs";
import { SUITS } from "./solo/minigames/paw_color_cards/game_core.mjs";
import { INGREDIENTS } from "./solo/minigames/paw_garden_tea/game_core.mjs";
import { drawTileFace, drawTileBack } from "./solo/minigames/shared/mahjong/tile_renderer.mjs";
import { tileName } from "./solo/minigames/shared/mahjong/tiles.mjs";
import { suits, modes, findGame } from "./catalog.mjs";

export const esc = s => String(s).replaceAll("&", "&amp;").replaceAll("<", "&lt;")
  .replaceAll(">", "&gt;").replaceAll('"', "&quot;").replaceAll("'", "&#39;");
export const icon = id => `<svg aria-hidden="true"><use href="#${id}"/></svg>`;
export const avatar = p => `<img class="avatar" alt="" src="./solo/minigames/paw_northeast_hongshi/assets/${p.avatar === "king" ? "joker_cat_king" : "avatar_" + p.avatar}.png">`;
export const person = (p, you = false) => `${avatar(p)}<span class="name">${esc(p.name)}${you ? " · 我" : p.bot ? " · AI" : ""}</span>`;
const btn = (key, label, style = "light", disabled = false) =>
  `<button class="${style}" data-act="${key}" ${disabled ? "disabled" : ""}>${label}</button>`;
const msg = label => `<div class="prompt">${label}</div>`;
const hands = (items, extra = "") => `<div class="hand ${extra}">${items.join("")}</div>`;
const controls = items => `<div class="actions">${items.join("")}</div>`;
const name = (t, i) => i === t.seat ? "你" : esc(t.players[i].name);
const score = n => n > 0 ? "+" + n : String(n);
const seats = (t, label) => `<div class="seats">${t.players.map((p, i) =>
  `<div class="seat ${t.match.turn === i ? "current" : ""}">${person(p, i === t.seat)}<small>${label(i)}</small></div>`).join("")}</div>`;
let picks = [], suit = 0, hintIndex = 0;
export function resetPicks() { picks = []; suit = 0; hintIndex = 0; }

function poker(id) {
  const c = getCard(id);
  const red = c.suit === "H" || c.suit === "D" || id === "RJ";
  return `<span class="poker ${red ? "red" : ""} ${c.isRedTen ? "ten" : ""} ${c.joker ? "joker" : ""}"><b>${c.rankLabel}</b><i>${c.suitSymbol}</i></span>`;
}
const shortCard = id => {
  const c = getCard(id);
  return (c.joker ? "" : c.suitSymbol) + c.rankLabel;
};
function redTable(t, m, mine) {
  const people = seats(t, i => {
    const s = m.seats[i];
    return (s.red ? "♥ " : "") + (s.rank ? "第 " + s.rank + " 名" : s.count + " 张");
  });
  const last = m.recent[0];
  const lead = m.lead;
  const center = t.phase === "REVEAL_PHASE" ? "亮牌找朋友" : lead
    ? `<small>${name(t, lead.seat)}的牌</small><div class="lead">${lead.cards.map(poker).join("")}</div>`
    : (m.first ? "首手须带 ♥3" : "新一轮领出");
  const text = last ? name(t, last.seat) + (last.timedOut ? " · 托管" : "") +
    (last.cards.length ? " 出了 " + last.cards.map(shortCard).join(" ") : " 不出") : "";
  const board = `<div class="middle"><b>当前 ×${m.multiplier}</b><div>${center}</div>
    <button class="log" data-act="log">${text || "查看牌迹"}</button></div>`;
  const hand = hands(m.hand.map((id, n) => `<button data-card="${n}" aria-label="${getCard(id).displayName}" aria-pressed="${picks.includes(id)}" ${mine ? "" : "disabled"}>${poker(id)}</button>`));
  const act = m.reveal ? controls([btn("hide", "暗打"), btn("reveal", "亮牌加倍", "hot")]) :
    mine ? controls([btn("hint", "提示"), btn("pass", "不出", "light", !lead), btn("play", "出牌", "hot", !picks.length)]) :
    msg(t.phase === "REVEAL_PHASE" ? "等待其他玩家决定是否亮牌" : "等" + name(t, m.turn) + "出牌");
  return people + board + hand + act;
}
function flipTable(t, m, mine) {
  const people = seats(t, i => (i ? "白方" : "黑方") + " · " + m.counts[i] + " 子");
  const board = m.board.map((v, i) => `<button data-cell="${i}" aria-label="第 ${Math.floor(i / 6) + 1} 行第 ${i % 6 + 1} 列"
    class="${m.last === i ? "last" : ""}" ${m.legal.includes(i) ? "" : "disabled"}>${v ? `<i class="${v === 1 ? "black" : "white"}"></i>` : ""}</button>`).join("");
  return people + `<div class="board">${board}</div>` + msg(mine ? "轮到你了 · 点击亮点落子" : "等" + name(t, m.turn) + "落子");
}
function colorCard(c) {
  return `<span class="color-card suit${c.isWild ? 4 : c.suit}"><b>${c.isWild ? "★" : c.rank}</b>${c.isWild ? icon("paw") : SUITS[c.suit].symbol}</span>`;
}
function colorTable(t, m, mine) {
  const first = m.hand.find(c => c.uid === picks[0]);
  const people = seats(t, i => m.counts[i] + " 张");
  const center = `<div class="middle"><small>牌堆剩余 ${m.left} 张</small>${colorCard(m.top)}
    <b>接 ${SUITS[m.suit].shortName}${m.top.isWild ? "" : " 或 " + m.top.rank}</b><small>${m.last ? name(t, m.last.seat) + (m.last.count ? " 连出 " + m.last.count + " 张" : " 摸了一张") : "同点数可连打"}</small></div>`;
  if (t.seat < 0) return people + center + msg("正在观战");
  const choose = first?.isWild ? `<div class="suits">${SUITS.map((s, i) => `<button data-suit="${i}" aria-pressed="${i === suit}">${s.symbol} ${s.shortName}</button>`).join("")}</div>` : "";
  const hand = hands(m.hand.map((c, i) => {
    const legal = first ? picks.includes(c.uid) || (!first.isWild && c.rank === first.rank) : m.playable.includes(c.uid);
    return `<button data-card="${i}" aria-label="${c.isWild ? "彩爪" : SUITS[c.suit].shortName + c.rank}" aria-pressed="${picks.includes(c.uid)}" ${mine && legal ? "" : "disabled"}>${colorCard(c)}</button>`;
  }), "colors");
  return people + center + choose + hand + (mine ? controls([btn("hint", "提示"), btn("draw", "摸牌"),
    btn("play", "出牌", "hot", !picks.length)]) : msg("等" + name(t, m.turn) + "出牌"));
}
const ingredient = i => `<img alt="${INGREDIENTS[i].shortName}" src="./solo/minigames/paw_garden_tea/assets/${INGREDIENTS[i].spriteKey}.png">`;
function teaTable(t, m, mine) {
  const targets = m.goal.map(([id, n]) => `<div>${ingredient(id)}<b>× ${n}</b></div>`).join("");
  const tray = m.tray.map(item => `<button data-slot="${item.slotIdx}" ${mine && !item.inLeftCup ? "" : "disabled"}
    class="${item.inLeftCup ? "picked" : ""}">${ingredient(item.ingId)}${item.inLeftCup ? "已入杯" : INGREDIENTS[item.ingId].shortName}</button>`).join("");
  return seats(t, i => m.turn === i ? "选料中" : "搭档") +
    `<div class="middle"><b>第 ${m.order} / 8 壶 · 共享 ${m.score} 分</b>
      <small>左杯配方 · 剩下的自动放入右杯</small><div class="recipe">${targets}</div></div>
      <div class="tray">${tray}</div>` + msg(mine ? "轮到你了 · 选一枚放入左杯" : "等" + name(t, m.turn) + "选料");
}
const tile = type => `<canvas width="100" height="136" role="img" data-tile="${type}" aria-label="${type < 0 ? "暗杠" : tileName(type)}"></canvas>`;
export function drawTiles(root) {
  for (const c of root.querySelectorAll("[data-tile]")) {
    const type = Number(c.dataset.tile);
    const ctx = c.getContext("2d");
    if (type < 0) drawTileBack(ctx, 2, 1, 96, 130);
    else drawTileFace(ctx, 2, 1, 96, 130, type);
  }
}
const actionText = a => ({
  SELF_HU: "自摸", HU: "胡", PASS: "过", PENG: "碰", KONG: "杠",
  CONCEALED_KONG: "暗杠", ADDED_KONG: "补杠", DISCARD: a.declareBaoting ? "报听出牌" : "出牌",
  MISSING: "缺" + suits[a.suit]
})[a.type] + (a.tileType != null ? tileName(a.tileType) : "");
function mahjongTable(t, m, mine) {
  const people = seats(t, i => {
    const p = m.seats[i];
    return (m.dealer === i ? "庄 " : "") + (p.wins ? "胡" + p.wins : p.ready ? "听" : p.missing >= 0 ? "缺" + suits[p.missing] : "") +
      " " + score(p.score);
  });
  const chosen = picks[0];
  const buttons = [];
  const selected = m.options.findIndex(a => a.tileUid === chosen && a.type === "DISCARD");
  if (mine) buttons.push(btn("discard", "出牌", "hot", selected < 0));
  m.options.forEach((a, i) => {
    if (a.type === "DISCARD" && (!a.declareBaoting || a.tileUid !== chosen)) return;
    const bright = ["HU", "SELF_HU"].includes(a.type) || i === m.hint;
    buttons.push(`<button data-index="${i}" class="${bright ? "hot" : "light"}">${actionText(a)}</button>`);
  });
  if (mine) buttons.unshift(btn("hint", "提示"));
  const hand = hands(m.hand.map((u, i) => {
    const options = m.options.filter(a => a.tileUid === u);
    return `<button data-card="${i}" aria-label="${tileName(u >> 2)}" aria-pressed="${u === chosen}" ${options.length ? "" : "disabled"}>
      ${tile(u >> 2)}${options.some(a => a.declareBaoting) ? "<b>听</b>" : ""}</button>`;
  }), "tiles");
  const status = m.pending ? `${name(t, m.pending.from)}${t.phase === "ROB_KONG_WINDOW" ? " 补杠" : " 打出"} ${tile(m.pending.tile)}`
    : t.phase === "CHOOSE_MISSING" ? (buttons.length ? "选择一个花色定缺" : "等大家定缺") :
      mine ? "轮到你了 · 选牌后出牌" : "等" + name(t, m.turn) + "出牌";
  const river = m.seats.map((p, i) => `<button data-act="log" class="river">
    <b>${name(t, i)}</b><span>${p.melds.map(x => tile(x.tile)).join("")}</span>
    <span>${p.river.slice(-7).map(tile).join("") || "—"}</span></button>`).join("");
  return people + `<div class="rivers"><div class="river-title">余 ${m.left} 张　·　最近弃牌 <button data-act="log">全部牌迹 ›</button></div>${river}</div>
    <div class="status">${status}</div>` + hand + (buttons.length ? controls(buttons) : msg(m.pending ? "等待其他玩家回应" : "手牌 " + m.hand.length + " 张"));
}
export function logbook(t) {
  const m = t.match;
  if (t.config.id === "red") return m.recent.map(a =>
    `<p>${name(t, a.seat)} · ${a.cards.map(shortCard).join(" ") || "不出"}${a.timedOut ? "（托管）" : ""}</p>`).join("") || "还没有人出牌";
  return m.seats.map((p, i) => `<section class="logs"><b>${name(t, i)} · 手牌 ${p.count} 张</b>
    <div>${p.melds.map(x => (x.kind === "peng" ? "碰" : "杠") + tile(x.tile)).join("")}</div>
    <div>${p.river.map(tile).join("") || "暂无弃牌"}</div></section>`).join("");
}

export function tableHTML(t) {
  const g = findGame(t.config.id), m = t.match;
  const render = { red: redTable, flip: flipTable, color: colorTable, tea: teaTable, chuan: mahjongTable, jin: mahjongTable }[g.id];
  const body = g.challenge ? seats(t, i => m.submitted[i] === null ? "挑战中" : m.submitted[i] + " 分") +
    `<div class="middle"><h2>已提交 ${m.submitted[t.seat]} 分</h2>等好友完成后揭晓排名</div>` :
    render(t, m, t.seat >= 0 && m.turn === t.seat);
  return `<article class="felt ${g.id}"><header><span>${g.id === "chuan" ? modes[t.config.mode] : g.title}</span>
    第 ${t.round} 局${t.seat < 0 ? " · 观战" : ""}<span class="timer">${icon("clock")}<b id="seconds"></b></span></header>${body}</article>`;
}

export function interact(t, button, send, refresh, notify) {
  const m = t.match, id = t.config.id, d = button.dataset;
  const mj = id === "chuan" || id === "jin";
  if (d.card != null) {
    const card = m.hand[+d.card];
    const key = id === "color" ? card.uid : card;
    if (picks.includes(key)) picks = id === "color" && picks[0] === key ? [] : picks.filter(k => k !== key);
    else if (mj) picks = [key];
    else picks.push(key);
    refresh();
  } else if (d.suit != null) { suit = +d.suit; refresh(); }
  else if (d.cell != null) send({ action: "place", cell: +d.cell });
  else if (d.index != null) send({ action: "tile", index: +d.index });
  else if (d.slot != null) send({ action: "pick", slot: +d.slot });
  else switch (d.act) {
    case "reveal": case "hide": send({ action: "reveal", choice: d.act.toUpperCase() }); break;
    case "pass": case "draw": send({ action: d.act }); break;
    case "play": send({ action: "play", cards: picks, suit }); break;
    case "discard": send({ action: "tile", index: m.options.findIndex(a => a.tileUid === picks[0]) }); break;
    case "hint":
      if (mj) {
        const a = m.options[m.hint];
        if (!a) return;
        if (a.tileUid != null) picks = [a.tileUid];
        if (a.type !== "DISCARD" || a.declareBaoting) notify("建议" + actionText(a));
      } else if (id === "red") {
        if (!m.hints.length) return notify("没有合适的牌，可以选择不出");
        picks = [...m.hints[hintIndex++ % m.hints.length]];
      } else {
        if (m.hint.type === "draw") return notify("建议摸牌");
        picks = [...m.hint.uids]; suit = m.hint.wildSuit ?? 0;
      }
      refresh();
  }
}
