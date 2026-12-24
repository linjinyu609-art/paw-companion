"use strict";

const catalog = require("../../shared/catalog.js");
const saveStore = require("../../shared/save_store.js");
const wxAudio = require("../../shared/wx_audio.js");

Page({
  data: {
    save: {},
    charList: Object.values(catalog.CHARS),
    curChar: catalog.CHARS.whale,
    curHatSprite: "",
    hats: [],
    bubbleText: catalog.CHARS.whale.greet,
    pomoRunning: false,
    pomoSec: 1500,
    pomoDisplay: "25:00",
    ambientOn: false
  },
  onLoad() {
    this.syncFromSave();
  },
  onShow() {
    this.syncFromSave();
  },
  onUnload() {
    if (this._pomoTimer) clearInterval(this._pomoTimer);
  },
  syncFromSave() {
    const st = saveStore.loadState();
    const curChar = catalog.CHARS[st.charId] || catalog.CHARS.whale;
    const hatObj = catalog.SHOP_HATS.find((h) => h.id === st.equippedHat);
    const hats = catalog.SHOP_HATS.map((h) => Object.assign({}, h, { owned: st.shopOwned.includes(h.id) }));
    this.setData({
      save: st,
      curChar,
      curHatSprite: hatObj ? hatObj.sprite : "",
      hats,
      ambientOn: Boolean(st.ambientEnabled)
    });
  },
  onPetTap() {
    wxAudio.playTap();
    const st = saveStore.loadState();
    saveStore.addLove(st, 4);
    st.coins += 2;
    saveStore.saveState(st);
    const cur = catalog.CHARS[st.charId] || catalog.CHARS.whale;
    this.setData({
      bubbleText: cur.emo + " 呼噜噜～被摸头好开心！好感 +4 · 萌爪币 +2"
    });
    this.syncFromSave();
  },
  onSwitchChar(e) {
    const cid = (e && e.currentTarget && e.currentTarget.dataset && e.currentTarget.dataset.id) || "whale";
    if (!catalog.CHARS[cid]) return;
    wxAudio.playTap();
    const st = saveStore.loadState();
    st.charId = cid;
    saveStore.saveState(st);
    this.setData({ bubbleText: catalog.CHARS[cid].greet });
    this.syncFromSave();
  },
  onFeedRice() {
    const st = saveStore.loadState();
    if (st.fish <= 0) {
      if (st.coins >= 15) {
        st.coins -= 15;
        st.fish += 2;
      } else {
        this.setData({ bubbleText: "🍚 米饭吃光啦～去玩把东北红十或麻将赚点口粮吧！" });
        return;
      }
    }
    st.fish -= 1;
    saveStore.addLove(st, 12);
    saveStore.saveState(st);
    wxAudio.playWinChord();
    this.setData({ bubbleText: "🍚 香喷喷的大白米饭！好感度 +12～" });
    this.syncFromSave();
  },
  onEquipHat(e) {
    const hid = (e && e.currentTarget && e.currentTarget.dataset && e.currentTarget.dataset.id) || "hat_none";
    const hat = catalog.SHOP_HATS.find((h) => h.id === hid);
    if (!hat) return;
    const st = saveStore.loadState();
    if (!st.shopOwned.includes(hid)) {
      if (st.coins < hat.cost) {
        this.setData({ bubbleText: "🪙 还差 " + (hat.cost - st.coins) + " 萌爪币就能兑换【" + hat.name + "】啦！" });
        return;
      }
      st.coins -= hat.cost;
      st.shopOwned.push(hid);
    }
    st.equippedHat = hid;
    saveStore.saveState(st);
    wxAudio.playTap();
    this.setData({ bubbleText: "✨ 已换上可可爱爱的【" + hat.name + "】！" });
    this.syncFromSave();
  },
  onTogglePomodoro() {
    wxAudio.playTap();
    if (this.data.pomoRunning) {
      clearInterval(this._pomoTimer);
      this._pomoTimer = null;
      this.setData({ pomoRunning: false, pomoSec: 1500, pomoDisplay: "25:00" });
      return;
    }
    saveStore.unlockSticker("stk_quiet_desk_companion");
    this.setData({ pomoRunning: true, bubbleText: "👓 25分钟专注伴读开始！已点亮【静默伴读纪念章】" });
    this.syncFromSave();
    this._pomoTimer = setInterval(() => {
      const next = Math.max(0, this.data.pomoSec - 1);
      const m = String(Math.floor(next / 60)).padStart(2, "0");
      const s = String(next % 60).padStart(2, "0");
      this.setData({ pomoSec: next, pomoDisplay: m + ":" + s });
      if (next <= 0) {
        clearInterval(this._pomoTimer);
        this.setData({ pomoRunning: false });
      }
    }, 1000);
  },
  onToggleAmbient() {
    const st = saveStore.loadState();
    st.ambientEnabled = !st.ambientEnabled;
    saveStore.saveState(st);
    if (st.ambientEnabled) wxAudio.playTone(392, 523.25, 0.25, "sine", 0.04);
    this.setData({
      ambientOn: st.ambientEnabled,
      bubbleText: st.ambientEnabled ? "🎧 已开启离线雨夜轻音合成陪伴～" : "🔇 已切回安静模式～"
    });
  },
  onGoAllGames() {
    wx.switchTab({ url: "/pages/games/index" });
  },
  onNav(e) {
    const url = e && e.currentTarget && e.currentTarget.dataset && e.currentTarget.dataset.url;
    if (url) wx.navigateTo({ url });
  }
});
