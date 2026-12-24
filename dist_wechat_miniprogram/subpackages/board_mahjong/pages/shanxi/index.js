"use strict";

const core = require("../../cores/shanxi_core.js");
const tiles = require("../../cores/mahjong_tiles.js");
const renderer = require("../../cores/mahjong_tile_renderer.js");
const saveStore = require("../../../../shared/save_store.js");
const wxCanvas = require("../../../../shared/wx_canvas.js");
const wxAudio = require("../../../../shared/wx_audio.js");

Page({
  data: {
    headerBadge: "🀅 136张无耗子硬扣点 · 必报听",
    primaryLabel: "🔔 智能报听/出牌",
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
      this.sprites = wxCanvas.loadCanvasImages(surface.canvas, {
        kawaiiZhong: "/subpackages/board_mahjong/assets/kawaii_zhong_bell.png",
        kawaiiFa: "/subpackages/board_mahjong/assets/kawaii_fa_clover_bell.png",
        kawaiiBai: "/subpackages/board_mahjong/assets/kawaii_bai_catear_frame.png",
        tongOnePaw: "/subpackages/board_mahjong/assets/tong_one_sakura_paw.png"
      }, () => this.render());
      this.render();
    });
  },
  startRound(seed) {
    this.seed = (Number(seed) >>> 0) || 20261223;
    this.rng = tiles.mulberry32(this.seed);
    this.state = core.createShanxiGame({ seed: this.seed, dealerSeat: 0 });
    this.roundSettled = false;
    this.setData({ settlementTitle: "", settlementText: "" });
    this.pumpAiSync();
    this.render();
  },
  pumpAiSync() {
    let guard = 0;
    while (this.state && this.state.phase !== "ROUND_END" && guard < 260) {
      guard += 1;
      if (this.state.phase === "SELF_TURN" && this.state.turnSeat !== 0) {
        const s = this.state.turnSeat;
        core.applySelfAction(this.state, s, core.chooseAiSelfAction(this.state, s, "heuristic", this.rng));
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
      const payload = core.buildShanxiBridgeResult(this.state, 70);
      const res = saveStore.settleMinigameResult(payload);
      wxAudio.playWinChord();
      const sc = this.state.scores[0];
      this.setData({
        settlementTitle: "🀅 晋韵硬扣点战报 (茶点 " + (sc >= 0 ? "+" + sc : sc) + ")",
        settlementText: "获得 +" + res.coinsGain + " 萌爪币 · +" + res.fishGain + " 米饭 · 好感 +" + res.loveGain + " · 解锁【晋韵茶院扣点贴纸】"
      });
    }
  },
  render() {
    if (!this.surface || !this.state) return;
    const { ctx, width: W, height: H } = this.surface;
    this.hitRegions = [];
    renderer.drawWarmKawaiiTeaTable(ctx, W, H, "shanxi");

    const p0 = this.state.players[0];
    ctx.fillStyle = "#fde68a";
    ctx.font = "bold 12px sans-serif";
    ctx.textAlign = "center";
    ctx.fillText("余牌 " + this.state.wall.length + " 张 · " + (p0.baoting ? "★你已报听" : "1-2禁胡 · 3-5自摸 · 6-10可捉铳"), W * 0.5, 28);

    const opps = [
      { seat: 2, label: "🐱奶橘", x: W * 0.5 - 55, y: 42 },
      { seat: 3, label: "🦊雪团", x: 10, y: 84 },
      { seat: 1, label: "🐳汐汐", x: W - 120, y: 84 }
    ];
    for (const o of opps) {
      const p = this.state.players[o.seat];
      wxCanvas.roundRect(ctx, o.x, o.y, 110, 34, 10);
      ctx.fillStyle = "rgba(42, 20, 29, 0.82)";
      ctx.fill();
      ctx.fillStyle = "#fff8f6";
      ctx.font = "bold 11px sans-serif";
      ctx.textAlign = "left";
      ctx.fillText(o.label + " · " + (p.baoting ? "★已报听" : "未报听"), o.x + 8, o.y + 21);
    }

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
        renderer.drawTileFace(ctx, tx, ty, tw, th, uid >> 2, this.sprites || {}, { isLocked: p0.baoting });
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
    if (hit.kind === "TILE" && this.state.phase === "SELF_TURN" && this.state.turnSeat === 0) {
      const legal = core.getLegalSelfActions(this.state, 0);
      if (legal.canHu) core.applySelfAction(this.state, 0, { type: "SELF_HU" });
      else {
        const btCands = core.getBaotingCandidates(this.state, 0) || [];
        const btHit = btCands.find((c) => c.discardUid === hit.uid);
        if (btHit && !this.state.players[0].baoting) {
          core.applySelfAction(this.state, 0, { type: "DISCARD", tileUid: hit.uid, declareBaoting: true });
        } else if (legal.legalDiscardUids.includes(hit.uid)) {
          core.applySelfAction(this.state, 0, { type: "DISCARD", tileUid: hit.uid });
        } else {
          this.onSmartHint();
          return;
        }
      }
      this.pumpAiSync();
      this.render();
    }
  },
  onSmartHint() {
    if (!this.state || this.state.phase === "ROUND_END") return;
    wxAudio.playCardTile();
    if (this.state.phase === "SELF_TURN" && this.state.turnSeat === 0) {
      core.applySelfAction(this.state, 0, core.chooseAiSelfAction(this.state, 0, "heuristic", this.rng));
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
  onNewRound() {
    this.startRound((this.seed + 104729) >>> 0);
  }
});
