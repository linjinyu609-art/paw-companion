"use strict";

const catalog = require("../../../../shared/catalog.js");
const saveStore = require("../../../../shared/save_store.js");
const wxCanvas = require("../../../../shared/wx_canvas.js");
const wxAudio = require("../../../../shared/wx_audio.js");

Page({
  data: {
    coins: 0,
    ghEnabled: false,
    ghHelperId: "whale",
    ghPending: null,
    statusMsg: "🌱 轻触花圃播种/浇水/收获 6 种水彩花卉，或点击木栈桥荷塘垂钓 8 种珍稀鱼类！"
  },
  onLoad() {
    this.hitRegions = [];
    this.selectedSeedIdx = 0;
    this.fishingTension = 0;
    this.syncGh();
  },
  onShow() {
    this.syncGh();
  },
  syncGh() {
    saveStore.evaluateGardenHelper(Date.now());
    const st = saveStore.loadState();
    const gh = saveStore.getGardenHelperStats();
    this.setData({
      coins: st.coins,
      ghEnabled: Boolean(gh.enabled),
      ghHelperId: gh.helperId,
      ghPending: gh.pendingReport || null
    });
  },
  onAssignGh(e) {
    const cid = (e && e.currentTarget && e.currentTarget.dataset && e.currentTarget.dataset.id) || "whale";
    saveStore.assignGardenHelper(cid, Date.now());
    wxAudio.playTap();
    this.setData({ statusMsg: "🌱 已指派小帮手温柔照看花田（24h封顶·永不枯萎）～" });
    this.syncGh();
  },
  onPauseGh() {
    saveStore.pauseGardenHelper();
    this.setData({ statusMsg: "🌱 小帮手已暂停歇息～" });
    this.syncGh();
  },
  onClaimGh() {
    const res = saveStore.claimOfflineGardenHarvest("", Date.now());
    if (res.claimed) {
      wxAudio.playWinChord();
      this.setData({ statusMsg: "🧺 已收下离线看护的 " + res.extraFlowers + " 朵鲜花与 +" + res.extraCoins + "🪙！" });
    }
    this.syncGh();
    this.drawGarden();
  },
  onReady() {
    wxCanvas.bindCanvas2D(this, "#gardenCanvas", (surface) => {
      this.surface = surface;
      this.drawGarden();
    });
  },
  drawGarden() {
    if (!this.surface) return;
    const { ctx, width: W, height: H } = this.surface;
    const st = saveStore.loadState();
    this.hitRegions = [];

    const bg = ctx.createLinearGradient(0, 0, 0, H);
    bg.addColorStop(0, "#1e3a2f");
    bg.addColorStop(0.54, "#1f4037");
    bg.addColorStop(1, "#0f3443");
    ctx.fillStyle = bg;
    ctx.fillRect(0, 0, W, H);

    // Seed selector pill
    const curFl = catalog.FLOWERS[this.selectedSeedIdx % catalog.FLOWERS.length];
    wxCanvas.roundRect(ctx, 16, 14, W - 32, 42, 12);
    ctx.fillStyle = "rgba(255, 251, 235, 0.92)";
    ctx.fill();
    ctx.fillStyle = "#166534";
    ctx.font = "bold 12px sans-serif";
    ctx.textAlign = "center";
    ctx.fillText("🌸 当前花种：" + curFl.name + " (" + curFl.cost + "🪙 · 轻触切换6种花籽)", W * 0.5, 39);
    this.hitRegions.push({ id: "SWITCH_SEED", x: 16, y: 14, w: W - 32, h: 42 });

    // 4 Botanical Flower Plots
    const pw = (W - 44) * 0.5;
    const ph = 86;
    const stageNames = ["空花畦(点此播种)", "🌱 破土嫩芽(点此浇水)", "🌷 含苞待放(点此催花)", "💐 盛放可收获!"];
    for (let i = 0; i < 4; i++) {
      const px = 16 + (i % 2) * (pw + 12);
      const py = 68 + Math.floor(i / 2) * (ph + 10);
      const plot = st.gardenPlots[i] || { flowerId: null, stage: 0 };
      const fl = catalog.FLOWERS.find((f) => f.id === plot.flowerId);
      wxCanvas.roundRect(ctx, px, py, pw, ph, 14);
      ctx.fillStyle = plot.stage >= 3 ? "rgba(254, 240, 138, 0.95)" : "rgba(236, 253, 245, 0.9)";
      ctx.fill();
      ctx.fillStyle = "#14532d";
      ctx.font = "bold 12px sans-serif";
      ctx.textAlign = "center";
      ctx.fillText(fl ? fl.name : "水彩花畦 #" + (i + 1), px + pw * 0.5, py + 32);
      ctx.fillStyle = "#15803d";
      ctx.font = "11px sans-serif";
      ctx.fillText(stageNames[plot.stage || 0], px + pw * 0.5, py + 58);
      this.hitRegions.push({ id: "PLOT_" + i, slot: i, x: px, y: py, w: pw, h: ph });
    }

    // Wooden Pier Lotus Pond Fishing Zone
    const pondY = 272;
    const pondH = H - pondY - 16;
    wxCanvas.roundRect(ctx, 16, pondY, W - 32, pondH, 18);
    ctx.fillStyle = "rgba(12, 74, 110, 0.85)";
    ctx.fill();
    ctx.strokeStyle = "#38bdf8";
    ctx.lineWidth = 2;
    ctx.stroke();
    ctx.fillStyle = "#e0f2fe";
    ctx.font = "bold 14px sans-serif";
    ctx.textAlign = "center";
    ctx.fillText("🎣 木栈桥荷塘张力垂钓（轻触抛竿/溜鱼收竿）", W * 0.5, pondY + 34);
    ctx.font = "12px sans-serif";
    ctx.fillStyle = "#bae6fd";
    ctx.fillText("已收录荷塘鱼种：" + Object.keys(st.codex.fish).length + " / 8 种", W * 0.5, pondY + 62);

    wxCanvas.roundRect(ctx, W * 0.5 - 88, pondY + pondH - 54, 176, 38, 19);
    ctx.fillStyle = "#0284c7";
    ctx.fill();
    ctx.fillStyle = "#ffffff";
    ctx.font = "bold 13px sans-serif";
    ctx.fillText("🐟 抛竿提鱼 (+萌爪币)", W * 0.5, pondY + pondH - 31);
    this.hitRegions.push({ id: "POND_FISH", x: 16, y: pondY, w: W - 32, h: pondH });
  },
  onCanvasTouch(ev) {
    if (!this.surface) return;
    const pt = wxCanvas.extractTouchPoint(ev, this.surface.rectLeft, this.surface.rectTop);
    const hit = wxCanvas.hitTestRegions(this.hitRegions, pt);
    if (!hit) return;
    const st = saveStore.loadState();
    wxAudio.playTap();

    if (hit.id === "SWITCH_SEED") {
      this.selectedSeedIdx = (this.selectedSeedIdx + 1) % catalog.FLOWERS.length;
      const fl = catalog.FLOWERS[this.selectedSeedIdx];
      this.setData({ statusMsg: "🌸 已切换花籽为【" + fl.name + "】" });
    } else if (hit.id.startsWith("PLOT_")) {
      const plot = st.gardenPlots[hit.slot] || { flowerId: null, stage: 0 };
      if (!plot.flowerId) {
        const fl = catalog.FLOWERS[this.selectedSeedIdx % catalog.FLOWERS.length];
        if (st.coins >= fl.cost) st.coins -= fl.cost;
        plot.flowerId = fl.id;
        plot.stage = 1;
        this.setData({ coins: st.coins, statusMsg: "🌱 已播下【" + fl.name + "】花籽！" });
      } else if (plot.stage < 3) {
        plot.stage += 1;
        this.setData({ statusMsg: "💧 细心浇水照料，花苞更饱满啦！" });
      } else {
        const fl = catalog.FLOWERS.find((f) => f.id === plot.flowerId) || catalog.FLOWERS[0];
        st.coins += fl.sellCoins;
        st.codex.flowers[fl.id] = saveStore.todayLabel();
        if (!st.nestVases.includes(fl.id)) st.nestVases[0] = fl.id;
        plot.flowerId = null;
        plot.stage = 0;
        saveStore.unlockSticker("stk_garden_first_bloom");
        wxAudio.playWinChord();
        this.setData({ coins: st.coins, statusMsg: "💐 收获水彩【" + fl.name + "】！+" + fl.sellCoins + "🪙 并录入花语手账！" });
      }
      st.gardenPlots[hit.slot] = plot;
      saveStore.saveState(st);
    } else if (hit.id === "POND_FISH") {
      const idx = (Object.keys(st.codex.fish).length + Math.floor(Math.random() * catalog.FISH_CATALOG.length)) % catalog.FISH_CATALOG.length;
      const sp = catalog.FISH_CATALOG[idx];
      st.coins += sp.coins;
      st.fish += 1;
      st.codex.fish[sp.id] = saveStore.todayLabel();
      if (!st.aquariumFish.includes(sp.id)) st.aquariumFish.push(sp.id);
      saveStore.unlockSticker("stk_pond_first_catch");
      saveStore.saveState(st);
      wxAudio.playWinChord();
      this.setData({ coins: st.coins, statusMsg: "🎣 钓起【" + sp.name + "】(" + sp.rarity + ")！+" + sp.coins + "🪙 · +1🍚 并放入小窝鱼缸！" });
    }
    this.drawGarden();
  }
});
