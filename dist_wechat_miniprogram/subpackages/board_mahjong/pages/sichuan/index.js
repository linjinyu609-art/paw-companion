"use strict";

const core = require("../../cores/sichuan_core.js");
const tiles = require("../../cores/mahjong_tiles.js");
const renderer = require("../../cores/mahjong_tile_renderer.js");
const saveStore = require("../../../../shared/save_store.js");
const wxCanvas = require("../../../../shared/wx_canvas.js");
const wxAudio = require("../../../../shared/wx_audio.js");

Page({
  data: {
    mode: "xuezhan",
    headerBadge: "🀄 108张软萌川麻 · 血战到底",
    primaryLabel: "🀄 智能出牌",
    settlementTitle: "",
    settlementText: ""
  },
  onLoad() {
    this.hitRegions = [];
    this.seed = (Date.now() & 0x7fffffff) || 20261223;
    this.startRound("xuezhan", this.seed);
  },
  onReady() {
    wxCanvas.bindCanvas2D(this, "#gameCanvas", (surface) => {
      this.surface = surface;
      this.sprites = wxCanvas.loadCanvasImages(surface.canvas, {
        tongOnePaw: "/subpackages/board_mahjong/assets/tong_one_sakura_paw.png",
        birdChubby: "/subpackages/board_mahjong/assets/bird_chubby_sparrow.png",
        tileBackPeach: "/subpackages/board_mahjong/assets/tile_back_peach_paw.png"
      }, () => this.render());
      this.render();
    });
  },
  startRound(mode, seed) {
    this.seed = (Number(seed) >>> 0) || 20261223;
    this.rng = tiles.mulberry32(this.seed);
    this.state = core.createSichuanGame({ mode, seed: this.seed, dealerSeat: 0 });
    this.roundSettled = false;
    this.setData({
      mode,
      headerBadge: mode === "xueliu" ? "🌊 108张软萌川麻 · 血流成河" : "🔥 108张软萌川麻 · 血战到底",
      settlementTitle: "",
      settlementText: ""
    });
    this.pumpAiSync();
    this.render();
  },
  pumpAiSync() {
    let guard = 0;
    while (this.state && this.state.phase !== "ROUND_END" && guard < 240) {
      guard += 1;
      if (this.state.phase === "CHOOSE_MISSING") {
        let progressed = false;
        for (let s = 1; s < 4; s++) {
          if (this.state.players[s].missingSuit < 0) {
            const suit = core.chooseAiMissingSuit(this.state, s, "heuristic", this.rng);
            core.submitMissingSuit(this.state, s, suit);
            progressed = true;
          }
        }
        if (!progressed) break;
      } else if (this.state.phase === "SELF_TURN" && this.state.turnSeat !== 0) {
        const s = this.state.turnSeat;
        const act = core.chooseAiSelfAction(this.state, s, "heuristic", this.rng);
        core.applySelfAction(this.state, s, act);
      } else if (this.state.phase === "ROB_KONG_WINDOW" && this.state.pendingKong) {
        const pk = this.state.pendingKong;
        let acted = false;
        for (const k of Object.keys(pk.eligibleMap)) {
          const s = Number(k);
          if (s !== 0 && pk.choices[s] === undefined) {
            core.submitRobKongResponse(this.state, s, core.chooseAiReaction(this.state, s, "heuristic", this.rng));
            acted = true;
          }
        }
        if (!acted) break;
      } else if (this.state.phase === "REACTION_WINDOW" && this.state.pendingDiscard) {
        const pd = this.state.pendingDiscard;
        let acted = false;
        for (const k of Object.keys(pd.eligibleMap)) {
          const s = Number(k);
          if (s !== 0 && pd.choices[s] === undefined) {
            core.submitDiscardResponse(this.state, s, core.chooseAiReaction(this.state, s, "heuristic", this.rng));
            acted = true;
          }
        }
        if (!acted) break;
      } else {
        break;
      }
    }
    if (this.state && this.state.phase === "ROUND_END" && !this.roundSettled) {
      this.roundSettled = true;
      const payload = core.buildSichuanBridgeResult(this.state, 65);
      const res = saveStore.settleMinigameResult(payload);
      wxAudio.playWinChord();
      const sc = this.state.scores[0];
      this.setData({
        settlementTitle: "🍵 川麻茶会收官 (茶点 " + (sc >= 0 ? "+" + sc : sc) + ")",
        settlementText: "获得 +" + res.coinsGain + " 萌爪币 · +" + res.fishGain + " 米饭 · 好感 +" + res.loveGain + " · 解锁【巴蜀盖碗川麻贴纸】"
      });
    }
  },
  render() {
    if (!this.surface || !this.state) return;
    const { ctx, width: W, height: H } = this.surface;
    this.hitRegions = [];
    renderer.drawWarmKawaiiTeaTable(ctx, W, H, "sichuan");

    ctx.fillStyle = "#fde68a";
    ctx.font = "bold 12px sans-serif";
    ctx.textAlign = "center";
    ctx.fillText("余牌 " + this.state.wall.length + " 张 · 你的茶点 " + this.state.scores[0], W * 0.5, 28);

    // Opponent summaries & rivers
    const opps = [
      { seat: 2, label: "🐱奶橘", x: W * 0.5 - 55, y: 40 },
      { seat: 3, label: "🦊雪团", x: 10, y: 82 },
      { seat: 1, label: "🐳汐汐", x: W - 120, y: 82 }
    ];
    for (const o of opps) {
      const p = this.state.players[o.seat];
      wxCanvas.roundRect(ctx, o.x, o.y, 110, 34, 10);
      ctx.fillStyle = "rgba(42, 20, 29, 0.82)";
      ctx.fill();
      ctx.fillStyle = "#fff8f6";
      ctx.font = "bold 11px sans-serif";
      ctx.textAlign = "left";
      const missTxt = p.missingSuit >= 0 ? "缺" + tiles.SUIT_META[p.missingSuit].name : "选缺";
      ctx.fillText(o.label + " · " + missTxt, o.x + 8, o.y + 21);
    }

    // Missing suit or Reaction buttons
    const p0 = this.state.players[0];
    if (this.state.phase === "CHOOSE_MISSING" && p0.missingSuit < 0) {
      ["万", "筒", "条"].forEach((nm, idx) => {
        const bx = (W - 268) * 0.5 + idx * 92;
        const by = 165;
        wxCanvas.roundRect(ctx, bx, by, 84, 34, 17);
        ctx.fillStyle = p0.recommendedMissing === idx ? "#e11d48" : "#d97706";
        ctx.fill();
        ctx.fillStyle = "#ffffff";
        ctx.font = "bold 12px sans-serif";
        ctx.textAlign = "center";
        ctx.fillText("定缺" + nm, bx + 42, by + 21);
        this.hitRegions.push({ kind: "MISS", suitId: idx, x: bx, y: by, w: 84, h: 34 });
      });
    } else if (this.state.phase === "REACTION_WINDOW" && this.state.pendingDiscard && this.state.pendingDiscard.eligibleMap[0]) {
      const elig = this.state.pendingDiscard.eligibleMap[0];
      const acts = [];
      if (elig.canHu) acts.push({ id: "HU", label: "胡!", bg: "#e11d48" });
      if (elig.canKong) acts.push({ id: "KONG", label: "杠", bg: "#0284c7" });
      if (elig.canPeng) acts.push({ id: "PENG", label: "碰", bg: "#d97706" });
      acts.push({ id: "PASS", label: "过", bg: "#475569" });
      acts.forEach((a, idx) => {
        const bx = 24 + idx * 76;
        wxCanvas.roundRect(ctx, bx, 165, 68, 32, 16);
        ctx.fillStyle = a.bg;
        ctx.fill();
        ctx.fillStyle = "#ffffff";
        ctx.font = "bold 12px sans-serif";
        ctx.textAlign = "center";
        ctx.fillText(a.label, bx + 34, 185);
        this.hitRegions.push({ kind: "REACT", choice: a.id, x: bx, y: 165, w: 68, h: 32 });
      });
    }

    // 7+7 Double-Row Kawaii Jelly Tiles for Mobile Touch!
    const hand = p0.hand;
    const split = Math.min(7, Math.ceil(hand.length / 2));
    const rows = [hand.slice(0, split), hand.slice(split)];
    const tw = Math.min(44, Math.floor((W - 36) / 7));
    const th = Math.round(tw * 1.36);
    rows.forEach((rItems, rIdx) => {
      if (!rItems.length) return;
      const rw = rItems.length * tw + (rItems.length - 1) * 4;
      let tx = (W - rw) * 0.5;
      const ty = H - (2 - rIdx) * (th + 8) - 4;
      rItems.forEach((uid) => {
        const tType = uid >> 2;
        const isMiss = p0.missingSuit >= 0 && tiles.typeToSuit(tType) === p0.missingSuit;
        renderer.drawTileFace(ctx, tx, ty, tw, th, tType, this.sprites || {}, { isMissingSuit: isMiss });
        this.hitRegions.push({ kind: "TILE", uid, x: tx, y: ty, w: tw, h: th });
        tx += tw + 4;
      });
    });
  },
  onCanvasTouch(ev) {
    if (!this.surface || !this.state) return;
    const pt = wxCanvas.extractTouchPoint(ev, this.surface.rectLeft, this.surface.rectTop);
    const hit = wxCanvas.hitTestRegions(this.hitRegions, pt);
    if (!hit) return;
    wxAudio.playCardTile();
    if (hit.kind === "MISS") {
      core.submitMissingSuit(this.state, 0, hit.suitId);
    } else if (hit.kind === "REACT") {
      core.submitDiscardResponse(this.state, 0, hit.choice);
    } else if (hit.kind === "TILE" && this.state.phase === "SELF_TURN" && this.state.turnSeat === 0) {
      const legal = core.getLegalSelfActions(this.state, 0);
      if (legal.canHu) core.applySelfAction(this.state, 0, { type: "SELF_HU" });
      else if (legal.legalDiscardUids.includes(hit.uid)) {
        core.applySelfAction(this.state, 0, { type: "DISCARD", tileUid: hit.uid });
      } else if (legal.legalDiscardUids.length > 0) {
        core.applySelfAction(this.state, 0, { type: "DISCARD", tileUid: legal.legalDiscardUids[0] });
      }
    }
    this.pumpAiSync();
    this.render();
  },
  onSmartHint() {
    if (!this.state || this.state.phase === "ROUND_END") return;
    wxAudio.playCardTile();
    const p0 = this.state.players[0];
    if (this.state.phase === "CHOOSE_MISSING" && p0.missingSuit < 0) {
      core.submitMissingSuit(this.state, 0, p0.recommendedMissing >= 0 ? p0.recommendedMissing : 0);
    } else if (this.state.phase === "SELF_TURN" && this.state.turnSeat === 0) {
      const act = core.chooseAiSelfAction(this.state, 0, "heuristic", this.rng);
      core.applySelfAction(this.state, 0, act);
    } else if (this.state.phase === "REACTION_WINDOW") {
      core.submitDiscardResponse(this.state, 0, core.chooseAiReaction(this.state, 0, "heuristic", this.rng));
    } else if (this.state.phase === "ROB_KONG_WINDOW") {
      core.submitRobKongResponse(this.state, 0, core.chooseAiReaction(this.state, 0, "heuristic", this.rng));
    }
    this.pumpAiSync();
    this.render();
  },
  onPrimaryAction() {
    this.onSmartHint();
  },
  onToggleMode() {
    const next = this.data.mode === "xuezhan" ? "xueliu" : "xuezhan";
    this.startRound(next, (this.seed + 7919) >>> 0);
  },
  onNewRound() {
    this.startRound(this.data.mode, (this.seed + 104729) >>> 0);
  }
});
