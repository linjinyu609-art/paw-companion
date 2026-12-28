"use strict";

const catalog = require("../../shared/catalog.js");
const saveStore = require("../../shared/save_store.js");

Page({
  data: {
    nativeCount: catalog.NATIVE_GAME_COUNT,
    tab: "stickers",
    stCount: 0,
    flCount: 0,
    fiCount: 0,
    stickers: [],
    flowers: [],
    fishList: []
  },
  onLoad() {
    this.syncCodex();
  },
  onShow() {
    this.syncCodex();
  },
  syncCodex() {
    const st = saveStore.loadState();
    const stickers = catalog.STICKERS.map((s) => Object.assign({}, s, {
      got: st.codex.stickers[s.stickerId] || (st.unlockedStickers.includes(s.stickerId) ? "已收录" : "")
    }));
    const flowers = catalog.FLOWERS.map((f) => Object.assign({}, f, {
      got: st.codex.flowers[f.id] || ""
    }));
    const fishList = catalog.FISH_CATALOG.map((f) => Object.assign({}, f, {
      got: st.codex.fish[f.id] || ""
    }));
    const visUnlocked = (st.visitors && st.visitors.unlocked) || {};
    const visitors = (catalog.HIDDEN_VISITORS || []).map((v) => Object.assign({}, v, {
      got: visUnlocked[v.id] || ""
    }));
    this.setData({
      stickers,
      flowers,
      fishList,
      visitors,
      focusStats: saveStore.getFocusStats(Date.now()),
      careStats: saveStore.getCareStats(),
      ghStats: saveStore.getGardenHelperStats(),
      todoStats: saveStore.getDailyTodoStats(Date.now()),
      memoryStats: saveStore.getMemoryBookStats(Date.now()),
      patchworkStats: saveStore.getPatchworkStats(),
      stTotal: stickers.length,
      stCount: stickers.filter((x) => Boolean(x.got)).length,
      flCount: flowers.filter((x) => Boolean(x.got)).length,
      fiCount: fishList.filter((x) => Boolean(x.got)).length,
      visCount: visitors.filter((x) => Boolean(x.got)).length
    });
  },
  onTab(e) {
    const tab = (e && e.currentTarget && e.currentTarget.dataset && e.currentTarget.dataset.tab) || "stickers";
    this.setData({ tab });
  },
  onClearMemories() {
    saveStore.clearAllMemories();
    this.syncCodex();
  },
  onJump(e) {
    const url = e && e.currentTarget && e.currentTarget.dataset && e.currentTarget.dataset.url;
    if (!url) return;
    if (url.startsWith("/pages/")) wx.switchTab({ url });
    else wx.navigateTo({ url });
  }
});
