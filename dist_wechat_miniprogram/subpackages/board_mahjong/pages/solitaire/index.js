"use strict";

const core = require("../../cores/solitaire_core.js");
const saveStore = require("../../../../shared/save_store.js");
const wxCanvas = require("../../../../shared/wx_canvas.js");
const wxAudio = require("../../../../shared/wx_audio.js");

Page({
  data: {
    headerBadge: "🌸 四季双茶碟接龙 · 连击 ×0",
    primaryLabel: "🌸 智能接龙一步",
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
    this.session = new core.SolitaireSession(this.seed);
    this.settled = false;
    this.setData({ settlementTitle: "", settlementText: "" });
    this.render();
  },
  checkEnd() {
    this.setData({
      headerBadge: "🌸 已消 " + this.session.clearedCount + "/18 · 连击 ×" + this.session.combo
    });
    if (this.session.finished && !this.settled) {
      this.settled = true;
      const payload = this.session.getSettlement(48, true);
      payload.gameId = core.GAME_ID;
      const res = saveStore.settleMinigameResult(payload);
      wxAudio.playWinChord();
      this.setData({
        settlementTitle: "🌸 花果茶席接龙完成！得分 " + this.session.score,
        settlementText: "获得 +" + res.coinsGain + "🪙 · +" + res.fishGain + "🍚 · 解锁【四季花牌接龙贴纸】"
      });
    }
  },
  render() {
    if (!this.surface || !this.session) return;
    const { ctx, width: W, height: H } = this.surface;
    this.hitRegions = [];
    ctx.fillStyle = "#2d2236";
    ctx.fillRect(0, 0, W, H);

    const playableMap = new Map();
    for (const mv of this.session.getPlayableMoves()) playableMap.set(mv.slotId, mv);

    this.session.tableau.forEach((slot, idx) => {
      if (!slot || slot.cleared) return;
      const open = this.session.isSlotUncovered(idx);
      const col = idx % 6;
      const row = Math.floor(idx / 6);
      const cw = 46, ch = 64;
      const x = (W - (6 * cw + 5 * 6)) * 0.5 + col * (cw + 6);
      const y = 26 + row * 74;
      wxCanvas.roundRect(ctx, x, y, cw, ch, 9);
      ctx.fillStyle = open ? "#FFFDF8" : "#7E5266";
      ctx.fill();
      ctx.strokeStyle = playableMap.has(idx) ? "#F43F5E" : "#CBD5E1";
      ctx.lineWidth = playableMap.has(idx) ? 2 : 1;
      ctx.stroke();
      if (open && slot.card) {
        ctx.fillStyle = "#9F1239";
        ctx.font = "bold 13px sans-serif";
        ctx.textAlign = "center";
        ctx.fillText(String(slot.card.rank), x + cw * 0.5, y + 36);
        this.hitRegions.push({ kind: "SLOT", slotId: idx, mv: playableMap.get(idx), x, y, w: cw, h: ch });
      }
    });

    // Left / Right Saucers + Stock + Wild buttons
    const sy = H - 104;
    const leftR = this.session.leftSaucer ? this.session.leftSaucer.rank : "-";
    const rightR = this.session.rightSaucer ? this.session.rightSaucer.rank : "-";
    wxCanvas.roundRect(ctx, 20, sy, 92, 68, 12);
    ctx.fillStyle = "#FEF3C7";
    ctx.fill();
    ctx.fillStyle = "#92400E";
    ctx.font = "bold 13px sans-serif";
    ctx.textAlign = "center";
    ctx.fillText("左碟: " + leftR, 66, sy + 40);

    wxCanvas.roundRect(ctx, 122, sy, 92, 68, 12);
    ctx.fillStyle = "#FCE7F3";
    ctx.fill();
    ctx.fillStyle = "#9D174D";
    ctx.fillText("右碟: " + rightR, 168, sy + 40);

    wxCanvas.roundRect(ctx, W - 122, sy, 102, 32, 16);
    ctx.fillStyle = "#0284C7";
    ctx.fill();
    ctx.fillStyle = "#FFFFFF";
    ctx.font = "bold 11px sans-serif";
    ctx.fillText("翻备牌(" + this.session.stock.length + ")", W - 71, sy + 20);
    this.hitRegions.push({ kind: "STOCK", x: W - 122, y: sy, w: 102, h: 32 });

    wxCanvas.roundRect(ctx, W - 122, sy + 38, 102, 30, 15);
    ctx.fillStyle = "#D97706";
    ctx.fill();
    ctx.fillStyle = "#FFFFFF";
    ctx.fillText("万能花茶(" + this.session.wildCharges + ")", W - 71, sy + 57);
    this.hitRegions.push({ kind: "WILD", x: W - 122, y: sy + 38, w: 102, h: 30 });
  },
  onCanvasTouch(ev) {
    if (!this.surface || !this.session || this.session.finished) return;
    const pt = wxCanvas.extractTouchPoint(ev, this.surface.rectLeft, this.surface.rectTop);
    const hit = wxCanvas.hitTestRegions(this.hitRegions, pt);
    if (!hit) return;
    wxAudio.playCardTile();
    if (hit.kind === "SLOT" && hit.mv) {
      this.session.playSlot(hit.slotId, hit.mv.matchL ? "left" : "right");
    } else if (hit.kind === "STOCK" && this.session.stock.length > 0) {
      this.session.drawStock("left");
    } else if (hit.kind === "WILD" && this.session.wildCharges > 0) {
      this.session.useWildTea("left");
    }
    this.checkEnd();
    this.render();
  },
  onSmartHint() {
    if (!this.session || this.session.finished) return;
    wxAudio.playCardTile();
    const act = this.session.getRecommendedAction();
    if (!act) {
      this.session.finished = true;
    } else if (act.type === "play") this.session.playSlot(act.slotId, act.side);
    else if (act.type === "stock") this.session.drawStock(act.side);
    else if (act.type === "wild") this.session.useWildTea(act.side);
    this.checkEnd();
    this.render();
  },
  onPrimaryAction() {
    this.onSmartHint();
  },
  onNewRound() {
    this.startRound((this.seed + 104729) >>> 0);
  }
});
