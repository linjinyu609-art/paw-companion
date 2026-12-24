"use strict";

const catalog = require("../../shared/catalog.js");
const saveStore = require("../../shared/save_store.js");

Page({
  data: {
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
    this.setData({
      stickers,
      flowers,
      fishList,
      stCount: stickers.filter((x) => Boolean(x.got)).length,
      flCount: flowers.filter((x) => Boolean(x.got)).length,
      fiCount: fishList.filter((x) => Boolean(x.got)).length
    });
  },
  onTab(e) {
    const tab = (e && e.currentTarget && e.currentTarget.dataset && e.currentTarget.dataset.tab) || "stickers";
    this.setData({ tab });
  },
  onJump(e) {
    const url = e && e.currentTarget && e.currentTarget.dataset && e.currentTarget.dataset.url;
    if (!url) return;
    if (url.startsWith("/pages/")) wx.switchTab({ url });
    else wx.navigateTo({ url });
  }
});
