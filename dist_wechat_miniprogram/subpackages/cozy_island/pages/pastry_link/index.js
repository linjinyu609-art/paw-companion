"use strict";

const core = require("../../cores/pastry_link_core.js");
const saveStore = require("../../../../shared/save_store.js");
const wxCanvas = require("../../../../shared/wx_canvas.js");
const wxAudio = require("../../../../shared/wx_audio.js");

Page({
  data: {
    headerBadge: "🍡 8×6 和菓子两折连线",
    primaryLabel: "🍡 智能牵线一对",
    settlementTitle: "",
    settlementText: ""
  },
  onLoad() {
    this.hitRegions = [];
    this.selectedCell = null;
    this.seed = (Date.now() & 0x7fffffff) || 20261225;
    this.startRound(this.seed);
  },
  onReady() {
    wxCanvas.bindCanvas2D(this, "#gameCanvas", (surface) => {
      this.surface = surface;
      this.render();
    });
  },
  startRound(seed) {
    this.seed = (Number(seed) >>> 0) || 20261225;
    this.game = core.createGame(this.seed);
    this.selectedCell = null;
    this.settled = false;
    this.setData({
      headerBadge: "🍡 剩余 " + this.game.remainingTiles + " 枚和菓子",
      primaryLabel: "🍡 智能牵线一对",
      settlementTitle: "",
      settlementText: ""
    });
    this.render();
  },
  checkSettle() {
    if (!this.game) return;
    this.setData({
      headerBadge: "🍡 得分 " + this.game.score + " · 剩余 " + this.game.remainingTiles + " 枚"
    });
    if (this.game.won && !this.settled) {
      this.settled = true;
      const res = saveStore.settleMinigameResult({
        gameId: "paw_pastry_link",
        resultId: "wx_pl_" + this.seed + "_" + Date.now(),
        score: this.game.score,
        coins: this.game.coins || 32,
        fish: 1,
        loveDelta: 9,
        unlockedStickerId: "sticker_pastry_link",
        completed: true
      });
      wxAudio.playWinChord();
      this.setData({
        settlementTitle: "🎉 24 对和菓子完美清盘！",
        settlementText: "获得 +" + res.coinsGain + " 萌爪币 · 好感 +" + res.loveGain + "（点亮【萌爪和菓子食盒贴纸】）"
      });
    }
  },
  render() {
    if (!this.surface || !this.game) return;
    const { ctx, width: W, height: H } = this.surface;
    this.hitRegions = [];

    const grad = ctx.createLinearGradient(0, 0, 0, H);
    grad.addColorStop(0, "#3b232e");
    grad.addColorStop(1, "#1e1420");
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, W, H);

    const cw = 40, ch = 46, gap = 3;
    const x0 = Math.max(6, Math.floor((W - (8 * cw + 7 * gap)) * 0.5));
    const y0 = 42;
    for (let r = 1; r <= 6; r++) {
      for (let c = 1; c <= 8; c++) {
        const val = this.game.grid[r][c];
        const x = x0 + (c - 1) * (cw + gap);
        const y = y0 + (r - 1) * (ch + gap);
        if (val >= 0) {
          const isSel = this.selectedCell && this.selectedCell[0] === r && this.selectedCell[1] === c;
          wxCanvas.roundRect(ctx, x, y, cw, ch, 7);
          ctx.fillStyle = isSel ? "#fde68a" : "#fff1f2";
          ctx.fill();
          ctx.fillStyle = "#881337";
          ctx.font = "bold 11px sans-serif";
          ctx.textAlign = "center";
          const nm = (core.PASTRY_CATALOG[val] && core.PASTRY_CATALOG[val].name) || ("菓" + val);
          ctx.fillText(nm.slice(0, 2), x + cw * 0.5, y + 27);
          this.hitRegions.push({ kind: "PASTRY", r, c, x, y, w: cw, h: ch });
        }
      }
    }
  },
  onCanvasTouch(ev) {
    if (!this.surface || !this.game || this.game.won) return;
    const pt = wxCanvas.extractTouchPoint(ev, this.surface.rectLeft, this.surface.rectTop);
    const hit = wxCanvas.hitTestRegions(this.hitRegions, pt);
    if (!hit || hit.kind !== "PASTRY") return;
    wxAudio.playTap();
    if (!this.selectedCell) {
      this.selectedCell = [hit.r, hit.c];
    } else {
      core.playMatch(this.game, this.selectedCell, [hit.r, hit.c]);
      this.selectedCell = null;
      this.checkSettle();
    }
    this.render();
  },
  onSmartHint() {
    if (!this.game || this.game.won) return;
    wxAudio.playTap();
    const pair = core.chooseHeuristicPair(this.game.grid);
    if (pair) {
      core.playMatch(this.game, pair.a, pair.b);
      this.selectedCell = null;
      this.checkSettle();
      this.render();
    }
  },
  onPrimaryAction() {
    this.onSmartHint();
  },
  onNewRound() {
    this.startRound((this.seed + 104729) >>> 0);
  }
});
