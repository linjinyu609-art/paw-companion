"use strict";

const catalog = require("../../shared/catalog.js");
const saveStore = require("../../shared/save_store.js");
const h5OnlyTitles = catalog.H5_ONLY_GAME_TITLES || [];
const h5OnlyExample = h5OnlyTitles.length
  ? (h5OnlyTitles.slice(0, 2).join("、") + (h5OnlyTitles.length > 2 ? " 等" : ""))
  : "更多新游";

Page({
  data: {
    coins: 0,
    games: [],
    nativeCount: catalog.NATIVE_GAME_COUNT,
    registryTotal: catalog.REGISTRY_TOTAL_GAMES,
    h5OnlyCount: catalog.H5_ONLY_GAME_COUNT,
    h5OnlyExample: h5OnlyExample
  },
  onLoad() {
    this.refreshList();
  },
  onShow() {
    this.refreshList();
  },
  refreshList() {
    const st = saveStore.loadState();
    const list = catalog.GAMES.map((g) => {
      const rec = st.minigameRecords[g.gameId] || {};
      const hasSticker = Boolean(st.codex.stickers[g.stickerId] || st.unlockedStickers.includes(g.stickerId));
      return Object.assign({}, g, {
        highScore: Number(rec.highScore || 0),
        hasSticker
      });
    });
    this.setData({ coins: st.coins, games: list });
  },
  onOpenGame(e) {
    const url = e && e.currentTarget && e.currentTarget.dataset && e.currentTarget.dataset.url;
    const target = catalog.GAMES.find((g) => g.wxRoute === url);
    if (target) wx.navigateTo({ url });
  }
});
