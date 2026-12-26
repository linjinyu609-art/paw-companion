"use strict";

const { getCard } = require("../../cores/hongshi_core.js");
const audio = require("../../../../shared/wx_audio.js");
const { env } = require("./config.js");
const LAST = "paw_hongshi_last_room";
const ROOM = /^[1-9]\d{5}$/;
const names = ["奶橘", "汐汐", "雪团", "小莓"];
const icons = ["/assets/pets/cat.png", "/assets/pets/whale.png", "/assets/pets/fox.png",
  "/assets/covers/paw_northeast_hongshi.png"];
let initialized = false;

function card(id) {
  const c = getCard(id);
  return { id, rank: c.rankLabel, suit: c.suitSymbol, ten: c.isRedTen,
    red: c.suit === "H" || c.suit === "D" || id === "RJ" };
}

function describe(t) {
  const seats = t.seats.map((s, i) => ({
    ...s, i, name: names[i], icon: icons[i],
    badge: i === t.seat ? "我" : s.human ? "好友" : t.phase === "WAIT" ? "空位" : "AI",
    detail: s.rank ? "第 " + s.rank + " 名" : s.count + " 张",
    role: s.red ? "红十方" : "联手方",
    points: s.score > 0 ? "+" + s.score : String(s.score),
    shownCards: s.shown.map(id => getCard(id).suitSymbol + "10").join(" ")
  }));
  const mine = seats[t.seat];
  const myTurn = t.turn === t.seat;
  const title = t.phase === "REVEAL_PHASE" ? (t.reveal ? "要亮红十吗？" : "等待亮牌决定")
    : t.phase === "ROUND_END" ? (mine.score > 0 ? "本局获胜" : mine.score < 0 ? "惜败一局" : "本局平手")
    : myTurn ? "轮到你出牌" : t.turn >= 0 ? "等待" + names[t.turn] + "出牌" : "等待好友";
  return {
    table: t, seats, mine, title, myTurn, isHost: t.host === t.seat,
    count: seats.filter(s => s.human).length,
    hand: (t.hand || []).map(card), selected: [], lead: t.lead ? t.lead.cards.map(card) : [],
    leader: t.lead ? names[t.lead.seat] : "",
    recent: (t.recent || []).map((a, i) => {
      const cards = a.cards.map(id => {
        const c = getCard(id);
        return c.joker ? c.rankLabel : c.suitSymbol + c.rankLabel;
      }).join(" ");
      return { i, text: names[a.seat] + (a.timedOut ? "代打 " : " ") + (cards || "不出") };
    })
  };
}

Page({
  data: { code: "", last: "", table: null, busy: false, error: "", setup: "", seconds: 0 },
  onLoad(options) {
    const last = wx.getStorageSync(LAST);
    const invite = options && options.room;
    this.setData({ last: ROOM.test(last) ? last : "", code: ROOM.test(invite) ? invite : "" });
    if (!env || !wx.cloud) {
      this.setData({ setup: !env ? "尚未关联微信云开发环境。请先完成体验版配置。" : "请更新微信后再试。" });
      return;
    }
    try {
      if (!initialized) wx.cloud.init({ env });
      initialized = true;
    } catch (_) {
      this.setData({ setup: "云开发初始化失败，请检查环境 ID。" });
    }
  },
  onShow() {
    this.active = true;
    if (this.data.table) {
      this.startClock();
      this.send("sync");
    }
  },
  onHide() {
    this.active = false;
    clearTimeout(this.poll);
    clearInterval(this.clock);
  },
  onUnload() {
    this.onHide();
    this.disposed = true;
  },
  startClock() {
    clearInterval(this.clock);
    const tick = () => {
      const t = this.data.table;
      if (!t || !t.deadline) return;
      const seconds = Math.max(0, Math.ceil((t.deadline - Date.now() - this.offset) / 1000));
      if (seconds !== this.data.seconds) this.setData({ seconds });
    };
    tick();
    if (this.active && this.data.table && this.data.table.deadline) this.clock = setInterval(tick, 500);
  },
  schedule() {
    const t = this.data.table;
    if (!this.active || !t) return;
    // 前台轻量轮询，自己操作阶段和等人时降频。只读云函数返回的个人视图。
    let delay = t.phase === "WAIT" || t.phase === "ROUND_END" ? 3000 : 1800;
    if (this.data.myTurn || t.reveal) delay = 8000;
    if (t.deadline) delay = Math.min(delay, Math.max(500, t.deadline - Date.now() - this.offset + 200));
    if (this.failures) delay = Math.min(15000, 2000 * 2 ** this.failures);
    this.poll = setTimeout(() => this.send("sync"), delay);
  },
  async send(type, extra = {}) {
    if (this.disposed || this.data.setup || this.data.busy) return;
    if (this.syncing) {
      if (type !== "sync" && !this.queued) {
        this.queued = { type, extra, version: this.data.table.version };
        this.setData({ busy: true });
      }
      return;
    }
    clearTimeout(this.poll);
    this.syncing = !!this.data.table && type === "sync";
    if (!this.syncing) this.setData({ busy: true, error: "" });
    const t = this.data.table;
    const data = { type, ...extra };
    if (t) Object.assign(data, { code: t.code, version: t.version });
    try {
      const { result } = await wx.cloud.callFunction({ name: "hongshiRoom", data });
      if (this.disposed) return;
      if (!result || result.retry) throw new Error("cloud");
      this.failures = 0;
      if (result.now) this.offset = result.now - Date.now();
      if (result.left || result.gone) {
        if (t || data.code === this.data.last) {
          wx.removeStorageSync(LAST);
          this.setData({ last: "" });
        }
        this.setData({ table: null, hand: [], selected: [], code: "" });
        clearInterval(this.clock);
      } else if (result.table) {
        const next = result.table;
        this.hintIndex = 0;
        this.setData({ ...describe(next), last: next.code });
        this.startClock();
        if (!t) wx.setStorageSync(LAST, next.code);
        if (result.ok && type === "play") audio.playCardTile();
        if (t && t.phase !== "ROUND_END" && next.phase === "ROUND_END" && this.data.mine.score > 0) {
          audio.playWinChord();
        }
      }
      this.setData({ error: "" });
      if (!result.ok) wx.showToast({ title: result.message, icon: "none" });
    } catch (_) {
      if (this.disposed) return;
      this.failures = (this.failures || 0) + 1;
      this.setData({ error: t ? "连接中断，正在重连…" : "连接失败，请检查网络、云函数和房间集合。" });
    } finally {
      if (!this.disposed) {
        this.syncing = false;
        this.setData({ busy: false });
        const queued = this.queued;
        this.queued = null;
        if (queued && this.active && !this.failures && this.data.table) {
          if (this.data.table.version === queued.version) return this.send(queued.type, queued.extra);
          wx.showToast({ title: "牌桌有变化，请重新操作", icon: "none" });
        }
        this.schedule();
      }
    }
  },
  onInput(e) { this.setData({ code: e.detail.value }); },
  create() { return this.send("create"); },
  join() {
    if (!ROOM.test(this.data.code)) return wx.showToast({ title: "请输入六位房号", icon: "none" });
    return this.send("join", { code: this.data.code });
  },
  resume() { return this.send("sync", { code: this.data.last }); },
  copy() { wx.setClipboardData({ data: this.data.table.code }); },
  onShareAppMessage() {
    const t = this.data.table;
    const invite = t && t.phase === "WAIT";
    return {
      title: invite ? "一起打东北红十 · 房号 " + t.code : "东北红十 · 好友房",
      path: "/subpackages/board_mahjong/pages/hongshi_room/index" + (invite ? "?room=" + t.code : "")
    };
  },
  action(e) { return this.send(e.currentTarget.dataset.type); },
  reveal(e) { return this.send("reveal", { choice: e.currentTarget.dataset.choice }); },
  select(ids) {
    this.setData({ selected: ids, hand: this.data.hand.map(c => ({ ...c, picked: ids.includes(c.id) })) });
  },
  tapCard(e) {
    if (!this.data.myTurn || this.data.busy) return;
    const id = e.currentTarget.dataset.id;
    const ids = this.data.selected;
    this.select(ids.includes(id) ? ids.filter(x => x !== id) : ids.concat(id));
    audio.playTap();
  },
  hint() {
    const hints = this.data.table.hints;
    if (!hints.length) return wx.showToast({ title: "没有能压住的牌，可以不出", icon: "none" });
    this.select(hints[this.hintIndex++ % hints.length]);
  },
  play() { return this.send("play", { cards: this.data.selected }); }
});
