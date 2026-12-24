"use strict";

const core = require("../../cores/cloud_hop_core.js");
const saveStore = require("../../../../shared/save_store.js");
const wxCanvas = require("../../../../shared/wx_canvas.js");
const wxAudio = require("../../../../shared/wx_audio.js");

Page({
  data: {
    headerBadge: "☁️ 顺风摘星 0/8 · 体力 30",
    primaryLabel: "⭐ 顺风寻路跳一步",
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
    this.session = new core.CloudHopSession(this.seed);
    this.settled = false;
    this.setData({ settlementTitle: "", settlementText: "" });
    this.syncHeader();
    this.render();
  },
  syncHeader() {
    this.setData({
      headerBadge: "☁️ 摘星 " + this.session.starsCollected + "/8 · 体力 " + this.session.energy
    });
    if (this.session.finished && !this.settled) {
      this.settled = true;
      const payload = this.session.getSettlement(true);
      payload.gameId = core.GAME_ID;
      const res = saveStore.settleMinigameResult(payload);
      wxAudio.playWinChord();
      this.setData({
        settlementTitle: "⭐ 云端星光漫游完成！摘星 " + this.session.starsCollected + " 颗",
        settlementText: "获得 +" + res.coinsGain + "🪙 · +" + res.fishGain + "🍚 · 解锁【云端摘星旅行贴纸】"
      });
    }
  },
  render() {
    if (!this.surface || !this.session) return;
    const { ctx, width: W, height: H } = this.surface;
    this.hitRegions = [];
    ctx.fillStyle = "#1E1B4B";
    ctx.fillRect(0, 0, W, H);

    const gridW = Math.min(W - 32, H - 48);
    const cell = gridW / 5;
    const ox = (W - gridW) * 0.5;
    const oy = (H - gridW) * 0.5;

    for (let r = 0; r < 5; r++) {
      for (let c = 0; c < 5; c++) {
        const x = ox + c * cell;
        const y = oy + r * cell;
        const isMe = r === this.session.playerR && c === this.session.playerC;
        const isStar = r === this.session.starR && c === this.session.starC;
        const isBreeze = this.session.hasBreeze(r, c);
        const canStep = this.session.canMoveTo(r, c);
        wxCanvas.roundRect(ctx, x + 3, y + 3, cell - 6, cell - 6, 12);
        ctx.fillStyle = isMe ? "#F43F5E" : (canStep ? "#312E81" : "#1E293B");
        ctx.fill();
        ctx.font = "bold 16px sans-serif";
        ctx.textAlign = "center";
        ctx.fillStyle = "#FEF08A";
        if (isMe) ctx.fillText("🐾", x + cell * 0.5, y + cell * 0.58);
        else if (isStar) ctx.fillText("⭐", x + cell * 0.5, y + cell * 0.58);
        else if (isBreeze) ctx.fillText("🍃", x + cell * 0.5, y + cell * 0.58);
        if (canStep) this.hitRegions.push({ r, c, x, y, w: cell, h: cell });
      }
    }
  },
  onCanvasTouch(ev) {
    if (!this.surface || !this.session || this.session.finished) return;
    const pt = wxCanvas.extractTouchPoint(ev, this.surface.rectLeft, this.surface.rectTop);
    const hit = wxCanvas.hitTestRegions(this.hitRegions, pt);
    if (!hit) return;
    wxAudio.playTap();
    this.session.stepTo(hit.r, hit.c);
    this.syncHeader();
    this.render();
  },
  onSmartHint() {
    if (!this.session || this.session.finished) return;
    wxAudio.playTap();
    const nb = core.chooseTailwindShortestStep(this.session, Math.random);
    if (nb) this.session.stepTo(nb.r, nb.c);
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
