"use strict";

const core = require("../../cores/hongshi_core.js");
const saveStore = require("../../../../shared/save_store.js");
const wxCanvas = require("../../../../shared/wx_canvas.js");
const wxAudio = require("../../../../shared/wx_audio.js");

Page({
  data: {
    headerBadge: "🍓 54张红十比王大 · 倍率 ×1",
    primaryLabel: "🐾 出牌",
    settlementTitle: "",
    settlementText: ""
  },
  onLoad() {
    this.hitRegions = [];
    this.selectedIds = new Set();
    this.seed = (Date.now() & 0x7fffffff) || 20261223;
    this.startRound(this.seed);
  },
  onReady() {
    wxCanvas.bindCanvas2D(this, "#gameCanvas", (surface) => {
      this.surface = surface;
      this.sprites = wxCanvas.loadCanvasImages(surface.canvas, {
        crown: "/subpackages/board_mahjong/assets/red_ten_ruby_crown.png",
        whale: "/assets/avatars/avatar_whale.png",
        cat: "/assets/avatars/avatar_cat.png",
        fox: "/assets/avatars/avatar_fox.png"
      }, () => this.render());
      this.render();
    });
  },
  startRound(seed) {
    this.seed = (Number(seed) >>> 0) || 20261223;
    this.rng = core.mulberry32(this.seed);
    this.state = core.createHongshiGame({ seed: this.seed });
    this.selectedIds = new Set();
    this.roundSettled = false;
    this.pumpAiSync();
    this.syncUiLabels();
    this.render();
  },
  pumpAiSync() {
    let guard = 0;
    while (this.state && this.state.phase !== "ROUND_END" && guard < 120) {
      guard += 1;
      if (this.state.phase === "REVEAL_PHASE") {
        let progressed = false;
        for (let s = 1; s < 4; s++) {
          if (this.state.players[s].revealChoice === null) {
            const obs = core.buildAiObservation(this.state, s);
            const ch = core.chooseAiRevealFromObs(obs, "heuristic", this.rng);
            core.submitRevealDecision(this.state, s, ch);
            progressed = true;
          }
        }
        if (!progressed) break;
      } else if (this.state.phase === "PLAY_PHASE" && this.state.turnSeat !== 0) {
        const s = this.state.turnSeat;
        const obs = core.buildAiObservation(this.state, s);
        const act = core.chooseAiPlayFromObs(obs, "heuristic", this.rng);
        core.applyPlayAction(this.state, s, act);
      } else {
        break;
      }
    }
    if (this.state && this.state.phase === "ROUND_END" && !this.roundSettled) {
      this.finishAndSettle();
    }
  },
  finishAndSettle() {
    this.roundSettled = true;
    const bridgePayload = core.buildHongshiBridgeResult(this.state, 68);
    const res = saveStore.settleMinigameResult(bridgePayload);
    wxAudio.playWinChord();
    const myDelta = this.state.scores[0];
    this.setData({
      settlementTitle: (myDelta >= 0 ? "🎉 阵营胜利/保本！" : "🍵 暖炕切磋收官") + " (茶点 " + (myDelta >= 0 ? "+" + myDelta : myDelta) + ")",
      settlementText: "获得 +" + res.coinsGain + " 萌爪币 · +" + res.fishGain + " 米饭 · 好感 +" + res.loveGain + (res.unlockedStickerId ? " · 解锁【东北冰糖红十贴纸】！" : "")
    });
  },
  syncUiLabels() {
    if (!this.state) return;
    const mult = this.state.multiplier || 1;
    let pLabel = "🐾 出牌";
    if (this.state.phase === "REVEAL_PHASE" && this.state.players[0].revealChoice === null) {
      pLabel = "🔥 亮红十翻倍";
    }
    this.setData({
      headerBadge: "🍓 红十比王大 · 倍率 ×" + mult,
      primaryLabel: pLabel
    });
  },
  render() {
    if (!this.surface || !this.state) return;
    const { ctx, width: W, height: H } = this.surface;
    this.hitRegions = [];

    // Warm Northeast candied-hawthorn table felt
    const grad = ctx.createLinearGradient(0, 0, 0, H);
    grad.addColorStop(0, "#5f3543");
    grad.addColorStop(1, "#311821");
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, W, H);

    // 3 Moe-Girl opponent badges
    const seats = [
      { seat: 2, name: "🐱奶橘(北)", x: W * 0.5 - 58, y: 10 },
      { seat: 3, name: "🦊雪团(西)", x: 10, y: 58 },
      { seat: 1, name: "🐳汐汐(东)", x: W - 126, y: 58 }
    ];
    for (const s of seats) {
      const p = this.state.players[s.seat];
      const role = this.state.publicInfo.knownRoleBySeat[s.seat];
      wxCanvas.roundRect(ctx, s.x, s.y, 116, 40, 10);
      ctx.fillStyle = this.state.turnSeat === s.seat ? "rgba(225, 29, 72, 0.55)" : "rgba(30, 15, 24, 0.82)";
      ctx.fill();
      ctx.fillStyle = "#fff8f6";
      ctx.font = "bold 11px sans-serif";
      ctx.textAlign = "left";
      ctx.fillText(s.name, s.x + 8, s.y + 16);
      ctx.fillStyle = "#fde68a";
      ctx.fillText((p.finishRank ? "👑" + p.finishRank + "游" : p.hand.length + "张") + " · " + (role === "UNKNOWN" ? "暗打" : "红十"), s.x + 8, s.y + 32);
    }

    // Center last trick lead
    if (this.state.trickLead && this.state.trickLead.play) {
      const lead = this.state.trickLead.play;
      ctx.fillStyle = "#fecdd3";
      ctx.font = "bold 12px sans-serif";
      ctx.textAlign = "center";
      ctx.fillText("桌面牌型：" + lead.label + " (" + lead.cards.map((c) => c.suitSymbol + c.rankLabel).join(" ") + ")", W * 0.5, 138);
    } else {
      ctx.fillStyle = "#fbcfe8";
      ctx.font = "bold 12px sans-serif";
      ctx.textAlign = "center";
      ctx.fillText(this.state.isFirstPlayOfRound ? "✨ 首轮持 ♥3 先出" : "✨ 新一轮自由领出", W * 0.5, 138);
    }

    // Action buttons on canvas
    const p0 = this.state.players[0];
    const btns = [];
    if (this.state.phase === "REVEAL_PHASE" && p0.revealChoice === null) {
      btns.push({ id: "REV_YES", label: "🔥亮红十(×2)", bg: "#e11d48" });
      btns.push({ id: "REV_NO", label: "🤫暗打藏身份", bg: "#6d28d9" });
    } else if (this.state.phase === "PLAY_PHASE" && this.state.turnSeat === 0) {
      btns.push({ id: "HINT", label: "💡提示", bg: "#d97706" });
      if (this.state.trickLead) btns.push({ id: "PASS", label: "不出", bg: "#475569" });
      btns.push({ id: "PLAY", label: "🐾出牌", bg: "#e11d48" });
    }
    const btnY = 178;
    const bw = 92, gap = 8;
    let bx = (W - (btns.length * bw + Math.max(0, btns.length - 1) * gap)) * 0.5;
    for (const b of btns) {
      wxCanvas.roundRect(ctx, bx, btnY, bw, 32, 16);
      ctx.fillStyle = b.bg;
      ctx.fill();
      ctx.fillStyle = "#ffffff";
      ctx.font = "bold 12px sans-serif";
      ctx.textAlign = "center";
      ctx.fillText(b.label, bx + bw * 0.5, btnY + 20);
      this.hitRegions.push({ kind: "BTN", id: b.id, x: bx, y: btnY, w: bw, h: 32 });
      bx += bw + gap;
    }

    // South player 2-row big Kawaii Cream-Jelly Poker Cards (zero clip on 375px portrait!)
    const hand = p0.hand;
    const split = Math.ceil(hand.length / 2);
    const rows = [hand.slice(0, split), hand.slice(split)];
    const cw = 46, ch = 66;
    rows.forEach((items, rIdx) => {
      if (!items.length) return;
      const step = items.length > 1 ? Math.min(40, Math.floor((W - 24 - cw) / (items.length - 1))) : 0;
      const totalW = cw + (items.length - 1) * step;
      let cx = (W - totalW) * 0.5;
      const cy = 232 + rIdx * 78;
      items.forEach((card, idx) => {
        const sel = this.selectedIds.has(card.id);
        const dy = cy - (sel ? 8 : 0);
        wxCanvas.roundRect(ctx, cx, dy, cw, ch, 9);
        ctx.fillStyle = card.isRedTen ? "#FFF5E4" : "#FFFDF9";
        ctx.fill();
        ctx.strokeStyle = sel ? "#E11D48" : (card.isRedTen ? "#F59E0B" : "#BC8A85");
        ctx.lineWidth = sel ? 2.2 : 1.2;
        ctx.stroke();
        const red = card.suit === "H" || card.suit === "D" || card.id === "RJ";
        ctx.fillStyle = red ? "#DC2626" : "#1E293B";
        ctx.font = "bold 12px sans-serif";
        ctx.textAlign = "left";
        ctx.fillText(card.rankLabel, cx + 4, dy + 15);
        ctx.fillText(card.suitSymbol || "★", cx + 4, dy + 30);
        if (card.isRedTen) {
          ctx.fillStyle = "#E11D48";
          ctx.font = "bold 10px sans-serif";
          ctx.fillText("皇十", cx + 10, dy + 52);
        }
        const hitW = idx === items.length - 1 ? cw : step;
        this.hitRegions.push({ kind: "CARD", cardId: card.id, x: cx, y: cy, w: hitW, h: ch });
        cx += step;
      });
    });
  },
  onCanvasTouch(ev) {
    if (!this.surface || !this.state) return;
    const pt = wxCanvas.extractTouchPoint(ev, this.surface.rectLeft, this.surface.rectTop);
    const hit = wxCanvas.hitTestRegions(this.hitRegions, pt);
    if (!hit) return;
    wxAudio.playCardTile();
    if (hit.kind === "CARD") {
      if (this.selectedIds.has(hit.cardId)) this.selectedIds.delete(hit.cardId);
      else this.selectedIds.add(hit.cardId);
      this.render();
      return;
    }
    if (hit.id === "REV_YES") core.submitRevealDecision(this.state, 0, "REVEAL");
    else if (hit.id === "REV_NO") core.submitRevealDecision(this.state, 0, "HIDE");
    else if (hit.id === "HINT") {
      this.onSmartHint();
      return;
    } else if (hit.id === "PASS" && this.state.trickLead) {
      core.applyPlayAction(this.state, 0, { type: "PASS" });
      this.selectedIds.clear();
    } else if (hit.id === "PLAY") {
      this.playSelectedOrHint();
    }
    this.pumpAiSync();
    this.syncUiLabels();
    this.render();
  },
  playSelectedOrHint() {
    const p0 = this.state.players[0];
    const picked = p0.hand.filter((c) => this.selectedIds.has(c.id));
    if (picked.length > 0) {
      try {
        const res = core.applyPlayAction(this.state, 0, { type: "PLAY", cardIds: picked.map((c) => c.id) });
        if (res && res.ok !== false) {
          this.selectedIds.clear();
          return true;
        }
      } catch (_) {}
    }
    const obs0 = core.buildAiObservation(this.state, 0);
    const smartAct = core.chooseAiPlayFromObs(obs0, "heuristic", this.rng);
    core.applyPlayAction(this.state, 0, smartAct);
    this.selectedIds.clear();
    return true;
  },
  onSmartHint() {
    if (!this.state || this.state.phase === "ROUND_END") return;
    wxAudio.playCardTile();
    if (this.state.phase === "REVEAL_PHASE" && this.state.players[0].revealChoice === null) {
      const obs0 = core.buildAiObservation(this.state, 0);
      core.submitRevealDecision(this.state, 0, core.chooseAiRevealFromObs(obs0, "heuristic", this.rng));
    } else if (this.state.phase === "PLAY_PHASE" && this.state.turnSeat === 0) {
      this.playSelectedOrHint();
    }
    this.pumpAiSync();
    this.syncUiLabels();
    this.render();
  },
  onPrimaryAction() {
    this.onSmartHint();
  },
  onNewRound() {
    this.setData({ settlementTitle: "", settlementText: "" });
    this.startRound((this.seed + 104729) >>> 0);
  }
});
