"use strict";

const catalog = require("../../shared/catalog.js");
const saveStore = require("../../shared/save_store.js");

Page({
  data: {
    coins: 0,
    games: []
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
    if (url) wx.navigateTo({ url });
  }
});
