"use strict";

const core = require("../../cores/color_cards_core.js");
const saveStore = require("../../../../shared/save_store.js");
const wxCanvas = require("../../../../shared/wx_canvas.js");
const wxAudio = require("../../../../shared/wx_audio.js");

Page({
  data: {
    headerBadge: "🎴 四色萌爪同点连打",
    primaryLabel: "🐾 智能连打",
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
    const st = saveStore.loadState();
    this.session = new core.ColorCardsSession(this.seed, st.charId || "whale");
    this.settled = false;
    this.setData({ settlementTitle: "", settlementText: "" });
    this.pumpAiAndCheck();
    this.render();
  },
  pumpAiAndCheck() {
    let guard = 0;
    while (!this.session.finished && this.session.turn === "ai" && guard < 40) {
      guard += 1;
      this.session.playAiStep();
    }
    this.setData({
      headerBadge: "🎴 你余 " + this.session.playerHand.length + " 张 · 萌娘余 " + this.session.aiHand.length + " 张"
    });
    if (this.session.finished && !this.settled) {
      this.settled = true;
      const payload = this.session.getSettlement(45, true);
      payload.gameId = core.GAME_ID;
      const res = saveStore.settleMinigameResult(payload);
      wxAudio.playWinChord();
      this.setData({
        settlementTitle: this.session.winner === "player" ? "🎉 彩爪接龙获胜！" : "🍵 茶会牌局完成",
        settlementText: "获得 +" + res.coinsGain + "🪙 · +" + res.fishGain + "🍚 · 解锁【小窝彩爪茶会贴纸】"
      });
    }
  },
  render() {
    if (!this.surface || !this.session) return;
    const { ctx, width: W, height: H } = this.surface;
    this.hitRegions = [];
    ctx.fillStyle = "#2b1e34";
    ctx.fillRect(0, 0, W, H);

    const suitColors = ["#FB7185", "#38BDF8", "#34D399", "#FBBF24"];
    const suitNames = ["粉爪", "蓝鲸", "薄荷", "暖橘"];
    wxCanvas.roundRect(ctx, W * 0.5 - 64, 70, 128, 86, 14);
    ctx.fillStyle = suitColors[this.session.activeSuit] || "#E2E8F0";
    ctx.fill();
    ctx.fillStyle = "#1E1B4B";
    ctx.font = "bold 15px sans-serif";
    ctx.textAlign = "center";
    ctx.fillText("当前花色：" + (suitNames[this.session.activeSuit] || "任意"), W * 0.5, 108);
    ctx.fillText("点数：" + this.session.activeRank, W * 0.5, 134);

    // Draw button
    wxCanvas.roundRect(ctx, W * 0.5 - 52, 174, 104, 34, 17);
    ctx.fillStyle = "#0284C7";
    ctx.fill();
    ctx.fillStyle = "#FFFFFF";
    ctx.font = "bold 12px sans-serif";
    ctx.fillText("摸牌过手", W * 0.5, 195);
    this.hitRegions.push({ kind: "DRAW", x: W * 0.5 - 52, y: 174, w: 104, h: 34 });

    const hand = this.session.playerHand;
    const cw = 46, ch = 66;
    const step = hand.length > 1 ? Math.min(44, Math.floor((W - 24 - cw) / (hand.length - 1))) : 0;
    let cx = (W - (cw + Math.max(0, hand.length - 1) * step)) * 0.5;
    const cy = H - 96;
    hand.forEach((card, idx) => {
      const playable = core.isCardPlayableLead(card, this.session.activeSuit, this.session.activeRank);
      wxCanvas.roundRect(ctx, cx, cy - (playable ? 6 : 0), cw, ch, 10);
      ctx.fillStyle = suitColors[card.suit] || "#F3E8FF";
      ctx.fill();
      ctx.fillStyle = "#0F172A";
      ctx.font = "bold 14px sans-serif";
      ctx.textAlign = "center";
      ctx.fillText(card.isWild ? "★彩" : String(card.rank), cx + cw * 0.5, cy + 36);
      this.hitRegions.push({ kind: "CARD", card, playable, x: cx, y: cy - 6, w: idx === hand.length - 1 ? cw : step, h: ch + 6 });
      cx += step;
    });
  },
  onCanvasTouch(ev) {
    if (!this.surface || !this.session || this.session.finished) return;
    const pt = wxCanvas.extractTouchPoint(ev, this.surface.rectLeft, this.surface.rectTop);
    const hit = wxCanvas.hitTestRegions(this.hitRegions, pt);
    if (!hit) return;
    wxAudio.playCardTile();
    if (hit.kind === "DRAW") {
      this.session.drawTurnCard("player", "smart", Math.random);
    } else if (hit.kind === "CARD" && hit.playable) {
      const grp = this.session.getSameRankGroup("player", hit.card.rank);
      const uids = [hit.card.uid].concat(grp.filter((x) => x.uid !== hit.card.uid).map((x) => x.uid));
      this.session.playTurnCards("player", uids, 0);
    }
    this.pumpAiAndCheck();
    this.render();
  },
  onSmartHint() {
    if (!this.session || this.session.finished) return;
    wxAudio.playCardTile();
    const act = core.chooseHeuristicAction(this.session, "player", Math.random, -1);
    if (act.type === "draw") this.session.drawTurnCard("player", "smart", Math.random);
    else this.session.playTurnCards("player", act.uids, act.wildSuit || 0);
    this.pumpAiAndCheck();
    this.render();
  },
  onPrimaryAction() {
    this.onSmartHint();
  },
  onNewRound() {
    this.startRound((this.seed + 104729) >>> 0);
  }
});
