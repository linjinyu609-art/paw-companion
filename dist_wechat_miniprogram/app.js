"use strict";

const saveStore = require("./shared/save_store.js");

App({
  globalData: {
    version: "1.2.0",
    save: null
  },
  onLaunch() {
    this.globalData.save = saveStore.loadState();
  },
  onShow() {
    this.globalData.save = saveStore.loadState();
  }
});
