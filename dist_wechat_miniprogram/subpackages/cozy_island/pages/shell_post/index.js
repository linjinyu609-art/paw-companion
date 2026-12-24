"use strict";

const core = require("../../cores/shell_post_core.js");
const saveStore = require("../../../../shared/save_store.js");
const wxCanvas = require("../../../../shared/wx_canvas.js");
const wxAudio = require("../../../../shared/wx_audio.js");

Page({
  data: {
    headerBadge: "🐚 月光贝壳邮票配对 · 第1轮",
    primaryLabel: "🐚 智能翻贝配对",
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
    this.session = new core.ShellPostSession(this.seed);
    this.settled = false;
    this.setData({ settlementTitle: "", settlementText: "" });
    this.syncHeader();
    this.render();
  },
  syncHeader() {
    this.setData({
      headerBadge: "🐚 第 " + (this.session.roundIndex + 1) + "/3 轮 · 已配对 " + this.session.totalMatchedPairs + " 组"
    });
    if (this.session.finished && !this.settled) {
      this.settled = true;
      const payload = this.session.getSettlement(true);
      payload.gameId = core.GAME_ID;
      const res = saveStore.settleMinigameResult(payload);
      wxAudio.playWinChord();
      this.setData({
        settlementTitle: "🐚 贝壳邮局投递圆满完成！",
        settlementText: "累计配对 " + this.session.totalMatchedPairs + " 组 · +" + res.coinsGain + "🪙 · 解锁【月光贝壳邮戳】"
      });
    }
  },
  render() {
    if (!this.surface || !this.session) return;
    const { ctx, width: W, height: H } = this.surface;
    this.hitRegions = [];
    ctx.fillStyle = "#172554";
    ctx.fillRect(0, 0, W, H);

    const cols = 4;
    const cw = Math.min(72, (W - 52) / cols);
    const ch = cw * 1.18;
    const ox = (W - (cols * cw + 3 * 10)) * 0.5;
    const oy = (H - (2 * ch + 14)) * 0.5;

    this.session.cards.forEach((card, idx) => {
      const c = idx % cols;
      const r = Math.floor(idx / cols);
      const x = ox + c * (cw + 10);
      const y = oy + r * (ch + 14);
      const open = card.matched || card.revealed || idx === this.session.firstPick || idx === this.session.secondPick;
      wxCanvas.roundRect(ctx, x, y, cw, ch, 12);
      ctx.fillStyle = card.matched ? "#A7F3D0" : (open ? "#FFFBEB" : "#38BDF8");
      ctx.fill();
      ctx.fillStyle = "#1E3A8A";
      ctx.font = "bold 14px sans-serif";
      ctx.textAlign = "center";
      ctx.fillText(open ? "邮#" + card.stampId : "🐚", x + cw * 0.5, y + ch * 0.55);
      this.hitRegions.push({ idx, x, y, w: cw, h: ch });
    });
  },
  onCanvasTouch(ev) {
    if (!this.surface || !this.session || this.session.finished) return;
    const pt = wxCanvas.extractTouchPoint(ev, this.surface.rectLeft, this.surface.rectTop);
    const hit = wxCanvas.hitTestRegions(this.hitRegions, pt);
    if (!hit || !this.session.canPickCard(hit.idx)) return;
    wxAudio.playTap();
    const res = this.session.pickCard(hit.idx);
    if (res && res.phase === "match" && res.roundDone) {
      this.session.advanceRoundOrFinish();
    } else if (res && res.phase === "mismatch") {
      this.session.finishResolveTurn();
    }
    this.syncHeader();
    this.render();
  },
  onSmartHint() {
    if (!this.session || this.session.finished) return;
    wxAudio.playTap();
    const closed = this.session.cards.map((c, i) => ({ c, i })).filter((x) => !x.c.matched);
    if (closed.length >= 2) {
      const a = closed[0];
      const pair = closed.find((x) => x.i !== a.i && x.c.stampId === a.c.stampId) || closed[1];
      if (this.session.canPickCard(a.i)) this.session.pickCard(a.i);
      if (this.session.canPickCard(pair.i)) {
        const r2 = this.session.pickCard(pair.i);
        if (r2 && r2.phase === "match" && r2.roundDone) this.session.advanceRoundOrFinish();
        else if (r2 && r2.phase === "mismatch") this.session.finishResolveTurn();
      }
    }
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
