"use strict";

const core = require("../../cores/reversi_core.js");
const saveStore = require("../../../../shared/save_store.js");
const wxCanvas = require("../../../../shared/wx_canvas.js");
const wxAudio = require("../../../../shared/wx_audio.js");

Page({
  data: {
    headerBadge: "♟️ 6×6 猫爪肉垫翻转棋",
    primaryLabel: "🐾 智能落子",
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
    this.session = new core.ReversiSession(this.seed, st.charId || "whale");
    this.settled = false;
    this.setData({ settlementTitle: "", settlementText: "" });
    this.render();
  },
  pumpAiAndCheckEnd() {
    let guard = 0;
    while (!this.session.finished && this.session.turn === core.AI && guard < 40) {
      guard += 1;
      this.session.playAiMove();
      if (!this.session.finished && this.session.turn === core.PLAYER && this.session.getPlayerLegalMoves().length === 0) {
        this.session._advanceTurnAfter(core.PLAYER, []);
      }
    }
    const counts = core.countPieces(this.session.board);
    this.setData({ headerBadge: "♟️ 你(奶油爪) " + counts.player + " : " + counts.ai + " 萌娘" });
    if (this.session.finished && !this.settled) {
      this.settled = true;
      const payload = this.session.getSettlement(55, true);
      payload.gameId = core.GAME_ID;
      const res = saveStore.settleMinigameResult(payload);
      wxAudio.playWinChord();
      this.setData({
        settlementTitle: counts.player >= counts.ai ? "🎉 森林棋局获胜！" : "🍵 温馨对弈完成",
        settlementText: "比分 " + counts.player + ":" + counts.ai + " · +" + res.coinsGain + "🪙 · 解锁【森林翻转棋纪念贴纸】"
      });
    }
  },
  render() {
    if (!this.surface || !this.session) return;
    const { ctx, width: W, height: H } = this.surface;
    this.hitRegions = [];
    ctx.fillStyle = "#243b2f";
    ctx.fillRect(0, 0, W, H);

    const gridW = Math.min(W - 28, H - 56);
    const cell = gridW / 6;
    const ox = (W - gridW) * 0.5;
    const oy = (H - gridW) * 0.5;
    const legal = new Set(this.session.getPlayerLegalMoves().map((m) => m.r + "," + m.c));

    for (let r = 0; r < 6; r++) {
      for (let c = 0; c < 6; c++) {
        const x = ox + c * cell;
        const y = oy + r * cell;
        wxCanvas.roundRect(ctx, x + 2, y + 2, cell - 4, cell - 4, 8);
        ctx.fillStyle = (r + c) % 2 === 0 ? "#365946" : "#2d4c3b";
        ctx.fill();
        const v = this.session.board[r][c];
        if (v !== 0) {
          ctx.beginPath();
          ctx.arc(x + cell * 0.5, y + cell * 0.5, cell * 0.36, 0, Math.PI * 2);
          ctx.fillStyle = v === core.PLAYER ? "#FFF7ED" : "#4C1D95";
          ctx.fill();
          ctx.fillStyle = v === core.PLAYER ? "#FB7185" : "#FDE68A";
          ctx.font = "bold 13px sans-serif";
          ctx.textAlign = "center";
          ctx.fillText("🐾", x + cell * 0.5, y + cell * 0.5 + 5);
        } else if (legal.has(r + "," + c)) {
          ctx.beginPath();
          ctx.arc(x + cell * 0.5, y + cell * 0.5, 5, 0, Math.PI * 2);
          ctx.fillStyle = "rgba(253, 230, 138, 0.72)";
          ctx.fill();
          this.hitRegions.push({ r, c, x, y, w: cell, h: cell });
        }
      }
    }
  },
  onCanvasTouch(ev) {
    if (!this.surface || !this.session || this.session.finished) return;
    const pt = wxCanvas.extractTouchPoint(ev, this.surface.rectLeft, this.surface.rectTop);
    const hit = wxCanvas.hitTestRegions(this.hitRegions, pt);
    if (!hit) return;
    wxAudio.playCardTile();
    this.session.playPlayerMove(hit.r, hit.c);
    this.pumpAiAndCheckEnd();
    this.render();
  },
  onSmartHint() {
    if (!this.session || this.session.finished) return;
    wxAudio.playCardTile();
    const mv = core.choosePositionalHeuristicMove(this.session.board, core.PLAYER, Math.random);
    if (mv) this.session.playPlayerMove(mv.r, mv.c);
    else this.session._advanceTurnAfter(core.PLAYER, []);
    this.pumpAiAndCheckEnd();
    this.render();
  },
  onPrimaryAction() {
    this.onSmartHint();
  },
  onNewRound() {
    this.startRound((this.seed + 104729) >>> 0);
  }
});
