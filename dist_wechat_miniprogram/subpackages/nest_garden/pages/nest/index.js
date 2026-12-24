"use strict";

const catalog = require("../../../../shared/catalog.js");
const saveStore = require("../../../../shared/save_store.js");
const wxCanvas = require("../../../../shared/wx_canvas.js");
const wxAudio = require("../../../../shared/wx_audio.js");

Page({
  data: {
    coins: 0,
    statusMsg: "✨ 点击窗台花瓶换花、点击生态鱼缸喂食游鱼、点击黑胶留声机听摇篮曲～"
  },
  onLoad() {
    this.hitRegions = [];
    this.fishPhase = 0;
    const st = saveStore.loadState();
    this.setData({ coins: st.coins });
  },
  onReady() {
    wxCanvas.bindCanvas2D(this, "#nestCanvas", (surface) => {
      this.surface = surface;
      this.sprites = wxCanvas.loadCanvasImages(surface.canvas, {
        tea: "/subpackages/nest_garden/assets/prop_tea_table.png",
        gramo: "/subpackages/nest_garden/assets/prop_gramophone.png",
        bed: "/subpackages/nest_garden/assets/prop_plush_bed.png",
        vase: "/subpackages/nest_garden/assets/vase_rose.png",
        koi: "/subpackages/nest_garden/assets/fish_koi.png",
        jelly: "/subpackages/nest_garden/assets/fish_jellyfish.png"
      }, () => this.drawNest());
      this.drawNest();
    });
  },
  drawNest() {
    if (!this.surface) return;
    const { ctx, width: W, height: H } = this.surface;
    const st = saveStore.loadState();
    this.hitRegions = [];

    // Warm Ghibli wooden cottage background
    const bg = ctx.createLinearGradient(0, 0, 0, H);
    bg.addColorStop(0, "#4a2c3a");
    bg.addColorStop(0.62, "#35202c");
    bg.addColorStop(1, "#5c3832");
    ctx.fillStyle = bg;
    ctx.fillRect(0, 0, W, H);

    // Window & 4 Porcelain Vases
    wxCanvas.roundRect(ctx, 18, 18, W - 36, 118, 14);
    ctx.fillStyle = "rgba(186, 230, 253, 0.22)";
    ctx.fill();
    const vaseW = (W - 72) / 4;
    for (let i = 0; i < 4; i++) {
      const vx = 26 + i * (vaseW + 6);
      const vy = 32;
      wxCanvas.roundRect(ctx, vx, vy, vaseW, 92, 10);
      ctx.fillStyle = "rgba(255, 247, 237, 0.9)";
      ctx.fill();
      const fid = st.nestVases[i];
      const fl = catalog.FLOWERS.find((f) => f.id === fid);
      ctx.fillStyle = "#9f1239";
      ctx.font = "bold 11px sans-serif";
      ctx.textAlign = "center";
      ctx.fillText(fl ? "🌸" + fl.name.slice(0, 4) : "瓷瓶#" + (i + 1), vx + vaseW * 0.5, vy + 52);
      this.hitRegions.push({ id: "VASE_" + i, slot: i, x: vx, y: vy, w: vaseW, h: 92 });
    }

    // Ecological Glass Aquarium
    const aqX = 18, aqY = 154, aqW = W - 36, aqH = 122;
    wxCanvas.roundRect(ctx, aqX, aqY, aqW, aqH, 16);
    ctx.fillStyle = "rgba(14, 116, 144, 0.52)";
    ctx.fill();
    ctx.strokeStyle = "#7dd3fc";
    ctx.lineWidth = 2;
    ctx.stroke();
    ctx.fillStyle = "#e0f2fe";
    ctx.font = "bold 13px sans-serif";
    ctx.textAlign = "left";
    ctx.fillText("🐠 生态玻璃鱼缸（轻触投喂鱼食 · 游鱼 " + st.aquariumFish.length + " 尾）", aqX + 12, aqY + 24);
    st.aquariumFish.slice(0, 5).forEach((fid, idx) => {
      const fx = aqX + 34 + ((idx * 58 + this.fishPhase * 19) % Math.max(80, aqW - 72));
      const fy = aqY + 58 + (idx % 2) * 26;
      ctx.fillStyle = "#fde68a";
      ctx.fillText("🐟" + fid, fx, fy);
    });
    this.hitRegions.push({ id: "AQUARIUM", x: aqX, y: aqY, w: aqW, h: aqH });

    // Plush Bed, Tea Table, Gramophone
    const cards = [
      { id: "BED", title: "☁️ 云朵软睡窝", sub: "轻触午睡回满元气", x: 18, y: 294, w: (W - 48) * 0.5, h: 96 },
      { id: "TEA", title: "🍵 下午茶圆桌", sub: "品尝水彩花果茶点", x: 30 + (W - 48) * 0.5, y: 294, w: (W - 48) * 0.5, h: 96 },
      { id: "GRAMO", title: "🎵 黑胶留声机 " + (st.gramophoneOn ? "(播放中)" : "(轻触播放)"), sub: "五声音阶离线摇篮曲", x: 18, y: 404, w: W - 36, h: 64 }
    ];
    for (const c of cards) {
      wxCanvas.roundRect(ctx, c.x, c.y, c.w, c.h, 14);
      ctx.fillStyle = "rgba(255, 241, 242, 0.92)";
      ctx.fill();
      ctx.fillStyle = "#881337";
      ctx.font = "bold 13px sans-serif";
      ctx.textAlign = "left";
      ctx.fillText(c.title, c.x + 12, c.y + 30);
      ctx.fillStyle = "#64748b";
      ctx.font = "11px sans-serif";
      ctx.fillText(c.sub, c.x + 12, c.y + 54);
      this.hitRegions.push(c);
    }
  },
  onCanvasTouch(ev) {
    if (!this.surface) return;
    const pt = wxCanvas.extractTouchPoint(ev, this.surface.rectLeft, this.surface.rectTop);
    const hit = wxCanvas.hitTestRegions(this.hitRegions, pt);
    if (!hit) return;
    const st = saveStore.loadState();
    saveStore.unlockSticker("stk_cozy_nest_decorator");
    wxAudio.playTap();
    if (hit.id.startsWith("VASE_")) {
      const ownedFlowers = Object.keys(st.codex.flowers);
      const nextFl = ownedFlowers[(ownedFlowers.indexOf(st.nestVases[hit.slot]) + 1) % Math.max(1, ownedFlowers.length)] || "daisy";
      st.nestVases[hit.slot] = nextFl;
      saveStore.saveState(st);
      this.setData({ statusMsg: "🌸 已在窗台瓷瓶插好水彩鲜花，点亮【暖窝筑梦纪念章】！" });
    } else if (hit.id === "AQUARIUM") {
      this.fishPhase += 1;
      saveStore.addLove(st, 6);
      saveStore.saveState(st);
      this.setData({ statusMsg: "🐠 小鱼开心地吐着泡泡抢食啦！好感度 +6" });
    } else if (hit.id === "GRAMO") {
      st.gramophoneOn = !st.gramophoneOn;
      saveStore.saveState(st);
      if (st.gramophoneOn) wxAudio.playWinChord();
      this.setData({ statusMsg: st.gramophoneOn ? "🎵 留声机缓缓流淌出温暖五声音阶～" : "🔇 留声机已轻声停下" });
    } else {
      st.coins += 5;
      saveStore.addLove(st, 8);
      saveStore.saveState(st);
      this.setData({ coins: st.coins, statusMsg: "🍵 在小窝享受了治愈午后时光！萌爪币 +5 · 好感 +8" });
    }
    this.drawNest();
  }
});
