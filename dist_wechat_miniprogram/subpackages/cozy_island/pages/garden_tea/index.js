"use strict";

const core = require("../../cores/garden_tea_core.js");
const saveStore = require("../../../../shared/save_store.js");
const wxCanvas = require("../../../../shared/wx_canvas.js");
const wxAudio = require("../../../../shared/wx_audio.js");

Page({
  data: {
    headerBadge: "🫖 骨瓷双杯花果茶 · 订单 1/8",
    primaryLabel: "🫖 按配方冲泡本单",
    settlementTitle: "",
    settlementText: ""
  },
  onLoad() {
    this.hitRegions = [];
    this.seed = (Date.now() & 0x7fffffff) || 20261223;
    this.startRound(this.seed);
  },
  onReady() {
    wxCanvas.bindCanvas2D(this, "#gameCanvas", (surface) => {
      this.surface = surface;
      this.render();
    });
  },
  startRound(seed) {
    this.seed = (Number(seed) >>> 0) || 20261223;
    this.session = new core.GardenTeaSession(this.seed);
    this.settled = false;
    this.setData({ settlementTitle: "", settlementText: "" });
    this.syncHeader();
    this.render();
  },
  syncHeader() {
    this.setData({
      headerBadge: "🫖 订单 " + Math.min(8, this.session.orderIndex + 1) + "/8 · 茶韵分 " + this.session.score
    });
    if (this.session.finished && !this.settled) {
      this.settled = true;
      const payload = this.session.getSettlement(true);
      payload.gameId = core.GAME_ID;
      const res = saveStore.settleMinigameResult(payload);
      wxAudio.playWinChord();
      this.setData({
        settlementTitle: "🫖 花园午后茶席圆满收官！得分 " + this.session.score,
        settlementText: "获得 +" + res.coinsGain + "🪙 · +" + res.fishGain + "🍚 · 解锁【花园午后茶会贴纸】"
      });
    }
  },
  render() {
    if (!this.surface || !this.session) return;
    const { ctx, width: W, height: H } = this.surface;
    this.hitRegions = [];
    ctx.fillStyle = "#3B2330";
    ctx.fillRect(0, 0, W, H);

    const recipes = this.session.getRecipeList ? this.session.getRecipeList("left") : [];
    ctx.fillStyle = "#FEF3C7";
    ctx.font = "bold 13px sans-serif";
    ctx.textAlign = "center";
    const recTxt = recipes.map((r) => (r.info ? r.info.name : "花果") + "×" + r.count).join(" + ") || "任选3味花果调配左杯";
    ctx.fillText("🌸 左杯目标配方：" + recTxt, W * 0.5, 42);

    this.session.tray.forEach((slot, idx) => {
      const c = idx % 3;
      const r = Math.floor(idx / 3);
      const cw = (W - 56) / 3;
      const ch = 82;
      const x = 16 + c * (cw + 12);
      const y = 78 + r * (ch + 14);
      const info = core.INGREDIENTS[slot.ingId] || { name: "花果" };
      wxCanvas.roundRect(ctx, x, y, cw, ch, 14);
      ctx.fillStyle = slot.inLeftCup ? "#FDE68A" : "#FFF1F2";
      ctx.fill();
      ctx.fillStyle = "#881337";
      ctx.font = "bold 13px sans-serif";
      ctx.textAlign = "center";
      ctx.fillText(info.name, x + cw * 0.5, y + 36);
      ctx.font = "11px sans-serif";
      ctx.fillText(slot.inLeftCup ? "★左杯" : "右杯(轻触移入左杯)", x + cw * 0.5, y + 60);
      this.hitRegions.push({ kind: "TRAY", idx, x, y, w: cw, h: ch });
    });

    wxCanvas.roundRect(ctx, W * 0.5 - 86, H - 64, 172, 42, 21);
    ctx.fillStyle = "#E11D48";
    ctx.fill();
    ctx.fillStyle = "#FFFFFF";
    ctx.font = "bold 13px sans-serif";
    ctx.textAlign = "center";
    ctx.fillText("🫖 注入骨瓷双杯冲泡", W * 0.5, H - 38);
    this.hitRegions.push({ kind: "BREW", x: W * 0.5 - 86, y: H - 64, w: 172, h: 42 });
  },
  onCanvasTouch(ev) {
    if (!this.surface || !this.session || this.session.finished) return;
    const pt = wxCanvas.extractTouchPoint(ev, this.surface.rectLeft, this.surface.rectTop);
    const hit = wxCanvas.hitTestRegions(this.hitRegions, pt);
    if (!hit) return;
    wxAudio.playTap();
    if (hit.kind === "TRAY") {
      this.session.toggleTraySlot(hit.idx);
    } else if (hit.kind === "BREW") {
      this.session.brewCurrentOrder(Math.random);
    }
    this.syncHeader();
    this.render();
  },
  onSmartHint() {
    if (!this.session || this.session.finished) return;
    wxAudio.playTap();
    for (const t of this.session.tray) {
      if (t.inLeftCup) this.session.toggleTraySlot(t.slotIdx);
    }
    const needed = new Map(this.session.leftTarget);
    for (let k = 0; k < 3; k++) {
      const avail = this.session.tray.filter((t) => !t.inLeftCup);
      const match = avail.find((t) => (needed.get(t.ingId) || 0) > 0) || avail[0];
      if (match) {
        this.session.toggleTraySlot(match.slotIdx);
        needed.set(match.ingId, Math.max(0, (needed.get(match.ingId) || 0) - 1));
      }
    }
    this.session.brewCurrentOrder(Math.random);
    this.syncHeader();
    this.render();
  },
  onPrimaryAction() {
    this.onSmartHint();
  },
  onNewRound() {
    this.startRound((this.seed + 104729) >>> 0);
  }
});
