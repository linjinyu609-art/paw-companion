"use strict";

const catalog = require("../../shared/catalog.js");
const saveStore = require("../../shared/save_store.js");
const wxAudio = require("../../shared/wx_audio.js");

Page({
  data: {
    save: {},
    charList: Object.values(catalog.CHARS),
    nativeCount: catalog.NATIVE_GAME_COUNT,
    curChar: catalog.CHARS.whale,
    curHatSprite: "",
    hats: [],
    bubbleText: catalog.CHARS.whale.greet,
    pomoRunning: false,
    pomoPaused: false,
    focusDurMin: 25,
    pomoSec: 1500,
    pomoDisplay: "25:00",
    focusStats: { todaySessions: 0, todayMinutes: 0, weekMinutes: 0, badge: "🌱 静心启程", nextTarget: 25 },
    careStats: { anyEnabled: false, dndToday: false, todayCounts: { water: 0, eyes: 0, stretch: 0 }, activeBubble: null },
    careItems: [],
    carePanelOpen: false,
    todoStats: { items: [], todosDone: 0, todosTotal: 0, dailyCard: null },
    quietDesk: { dockMode: "right_thumb", intensityTier: "gentle_micro", touchAvoidanceOn: true, ghostPassthrough: false },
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
    const ft = st.focusTimer || { status: "idle", durationMin: 25 };
    const nowMs = Date.now();
    let remSec = Math.max(5, Math.round(Number(ft.durationMin) || 25)) * 60;
    let running = false;
    let paused = false;
    if (ft.status === "running") {
      const remMs = Math.max(0, Number(ft.targetEndTs || 0) - nowMs);
      if (remMs <= 0 && ft.sessionId) {
        saveStore.settleFocusSession(ft.sessionId, ft.durationMin, nowMs);
        return this.syncFromSave();
      }
      running = true;
      remSec = Math.ceil(remMs / 1000);
    } else if (ft.status === "paused") {
      paused = true;
      remSec = Math.ceil(Math.max(1000, Number(ft.pausedRemainingMs || 60000)) / 1000);
    }
    const mm = String(Math.floor(remSec / 60)).padStart(2, "0");
    const ss = String(remSec % 60).padStart(2, "0");
    saveStore.reconcileCareReminders(nowMs);
    const careStats = saveStore.getCareStats();
    const careItems = [
      { id: "water", icon: "💧", label: "温柔喝水", enabled: Boolean(careStats.preferences.water && careStats.preferences.water.enabled), intervalMin: (careStats.preferences.water && careStats.preferences.water.intervalMin) || 45 },
      { id: "eyes", icon: "🌿", label: "远眺护眼", enabled: Boolean(careStats.preferences.eyes && careStats.preferences.eyes.enabled), intervalMin: (careStats.preferences.eyes && careStats.preferences.eyes.intervalMin) || 30 },
      { id: "stretch", icon: "🧘", label: "久坐舒展", enabled: Boolean(careStats.preferences.stretch && careStats.preferences.stretch.enabled), intervalMin: (careStats.preferences.stretch && careStats.preferences.stretch.intervalMin) || 60 }
    ];
    this.setData({
      save: st,
      curChar,
      curHatSprite: hatObj ? hatObj.sprite : "",
      hats,
      pomoRunning: running,
      pomoPaused: paused,
      focusDurMin: Number(ft.durationMin || 25),
      pomoSec: remSec,
      pomoDisplay: mm + ":" + ss,
      focusStats: saveStore.getFocusStats(nowMs),
      careStats,
      careItems,
      todoStats: saveStore.getDailyTodoStats(nowMs),
      quietDesk: saveStore.getQuietDeskStats(),
      ambientOn: Boolean(st.ambientEnabled)
    });
  },
  onSetQuietDock(e) {
    const dm = (e && e.currentTarget && e.currentTarget.dataset && e.currentTarget.dataset.dock) || "right_thumb";
    saveStore.setQuietDeskPref({ dockMode: dm });
    this.syncFromSave();
  },
  onSetQuietTier(e) {
    const tr = (e && e.currentTarget && e.currentTarget.dataset && e.currentTarget.dataset.tier) || "gentle_micro";
    saveStore.setQuietDeskPref({ intensityTier: tr });
    this.syncFromSave();
  },
  onToggleQuietGhost() {
    const cur = saveStore.getQuietDeskStats();
    saveStore.setQuietDeskPref({ ghostPassthrough: !cur.ghostPassthrough });
    this.syncFromSave();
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
  startFocusByMinutes(mins) {
    wxAudio.playTap();
    if (this._pomoTimer) { clearInterval(this._pomoTimer); this._pomoTimer = null; }
    const durMin = Math.max(5, Math.min(120, Math.round(Number(mins) || 25)));
    const nowMs = Date.now();
    const sid = "wxft_" + nowMs + "_" + Math.floor(Math.random() * 1e6).toString(36);
    const st = saveStore.loadState();
    st.focusTimer = {
      status: "running",
      sessionId: sid,
      durationMin: durMin,
      totalDurationMs: durMin * 60000,
      targetEndTs: nowMs + durMin * 60000,
      pausedRemainingMs: 0,
      soundMode: st.ambientEnabled ? "ambient" : "silent"
    };
    saveStore.saveState(st);
    saveStore.unlockSticker("stk_quiet_desk_companion");
    const cur = catalog.CHARS[st.charId] || catalog.CHARS.whale;
    this.setData({ bubbleText: cur.emo + " 开启 " + durMin + " 分钟低打扰专注伴读啦～" });
    this.syncFromSave();
    this._pomoTimer = setInterval(() => {
      const sNow = saveStore.loadState();
      if (!sNow.focusTimer || sNow.focusTimer.status !== "running") {
        clearInterval(this._pomoTimer);
        this._pomoTimer = null;
        return;
      }
      const remMs = Math.max(0, Number(sNow.focusTimer.targetEndTs || 0) - Date.now());
      if (remMs <= 0) {
        clearInterval(this._pomoTimer);
        this._pomoTimer = null;
        this.completeActiveFocusSession();
        return;
      }
      this.syncFromSave();
    }, 1000);
    return sid;
  },
  completeActiveFocusSession() {
    const st = saveStore.loadState();
    const ft = st.focusTimer || {};
    if (!ft.sessionId) return { deduplicated: true, coinsGain: 0 };
    const res = saveStore.settleFocusSession(ft.sessionId, ft.durationMin, Date.now());
    if (!res.deduplicated) {
      wxAudio.playWinChord();
      const lines = {
        whale: "🌊 " + ft.durationMin + "分钟专注靠岸啦！喝口温水转转肩膀吧 (+" + res.coinsGain + "🪙)",
        cat: "🐾 " + ft.durationMin + "分钟专注完成喵！奶橘陪你伸个懒腰喝口水 (+" + res.coinsGain + "🪙)",
        fox: "❄️ " + ft.durationMin + "分钟专注化作星光收进手账啦，轻舒肩背歇息片刻吧 (+" + res.coinsGain + "🪙)"
      };
      this.setData({ bubbleText: lines[st.charId] || lines.whale });
    }
    this.syncFromSave();
    return res;
  },
  onStartFocusPreset(e) {
    const m = Number(e && e.currentTarget && e.currentTarget.dataset && e.currentTarget.dataset.min) || 25;
    this.startFocusByMinutes(m);
  },
  onCycleCustomFocus() {
    const st = saveStore.loadState();
    const cycle = [10, 20, 35, 60, 90, 120];
    const cur = Math.max(5, Math.min(120, Math.round(Number(st.focusCustomMin) || 35)));
    const nxt = cycle[(cycle.indexOf(cur) + 1) % cycle.length];
    st.focusCustomMin = nxt;
    saveStore.saveState(st);
    this.startFocusByMinutes(nxt);
  },
  onPauseResumeFocus() {
    const st = saveStore.loadState();
    const ft = st.focusTimer || { status: "idle" };
    const nowMs = Date.now();
    if (ft.status === "running") {
      ft.status = "paused";
      ft.pausedRemainingMs = Math.max(1000, Number(ft.targetEndTs || 0) - nowMs);
      ft.targetEndTs = 0;
      saveStore.saveState(st);
      this.setData({ bubbleText: "⏸ 专注钟已暂停，喝口水随时继续～" });
    } else if (ft.status === "paused") {
      ft.status = "running";
      ft.targetEndTs = nowMs + Math.max(1000, Number(ft.pausedRemainingMs || 60000));
      ft.pausedRemainingMs = 0;
      saveStore.saveState(st);
      this.setData({ bubbleText: "▶ 继续安静陪伴你专注啦～" });
    }
    this.syncFromSave();
  },
  onStopFocusEarly() {
    if (this._pomoTimer) { clearInterval(this._pomoTimer); this._pomoTimer = null; }
    const st = saveStore.loadState();
    const dur = Number((st.focusTimer && st.focusTimer.durationMin) || 25);
    st.focusTimer = { status: "idle", sessionId: "", durationMin: dur, totalDurationMs: dur * 60000, targetEndTs: 0, pausedRemainingMs: 0, soundMode: "silent" };
    saveStore.saveState(st);
    this.setData({ bubbleText: "🫧 提前结束零扣分、无压力，先歇口气喝杯温水吧～" });
    this.syncFromSave();
  },
  onTogglePomodoro() {
    const st = saveStore.loadState();
    if (st.focusTimer && (st.focusTimer.status === "running" || st.focusTimer.status === "paused")) {
      this.onStopFocusEarly();
      return;
    }
    this.startFocusByMinutes(25);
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
  onToggleCarePanel() {
    this.setData({ carePanelOpen: !this.data.carePanelOpen });
  },
  onToggleCareType(e) {
    const t = (e && e.currentTarget && e.currentTarget.dataset && e.currentTarget.dataset.type) || "water";
    const cur = saveStore.getCareStats();
    const curEn = Boolean(cur.preferences[t] && cur.preferences[t].enabled);
    saveStore.setCarePreference(t, { enabled: !curEn }, Date.now());
    this.syncFromSave();
  },
  onCycleCareInterval(e) {
    const t = (e && e.currentTarget && e.currentTarget.dataset && e.currentTarget.dataset.type) || "water";
    const cur = saveStore.getCareStats();
    const cycle = [30, 45, 60, 90];
    const curIv = (cur.preferences[t] && cur.preferences[t].intervalMin) || 45;
    const nxt = cycle[(cycle.indexOf(curIv) + 1) % cycle.length];
    saveStore.setCarePreference(t, { intervalMin: nxt }, Date.now());
    this.syncFromSave();
  },
  onCompleteCare() {
    const res = saveStore.completeCareReminder("", Date.now());
    if (res.completed) {
      wxAudio.playTap();
      this.setData({ bubbleText: "💧 谢谢你温柔照顾自己～" + (res.coinsGain > 0 ? " (+" + res.coinsGain + "🪙)" : "") });
    }
    this.syncFromSave();
  },
  onSnoozeCare() {
    saveStore.snoozeCareReminder(15, Date.now());
    this.setData({ bubbleText: "🫧 好哒，15分钟后再轻轻提醒你～" });
    this.syncFromSave();
  },
  onEnableCareDnd() {
    saveStore.enableCareTodayDnd(Date.now());
    this.setData({ bubbleText: "🌙 今日健康轻提醒已免打扰，明天自动恢复～" });
    this.syncFromSave();
  },
  onAddTodoPreset(e) {
    const txt = (e && e.currentTarget && e.currentTarget.dataset && e.currentTarget.dataset.text) || "推进核心工作25分钟";
    const res = saveStore.addDailyTodo(txt, Date.now());
    if (res.added) wxAudio.playTap();
    this.syncFromSave();
  },
  onToggleTodo(e) {
    const id = (e && e.currentTarget && e.currentTarget.dataset && e.currentTarget.dataset.id) || "";
    const res = saveStore.toggleDailyTodo(id, Date.now());
    if (res.changed && res.done) wxAudio.playTap();
    this.syncFromSave();
  },
  onRemoveTodo(e) {
    const id = (e && e.currentTarget && e.currentTarget.dataset && e.currentTarget.dataset.id) || "";
    saveStore.removeDailyTodo(id, Date.now());
    this.syncFromSave();
  },
  onFocusTodo(e) {
    const id = (e && e.currentTarget && e.currentTarget.dataset && e.currentTarget.dataset.id) || "";
    const sid = this.startFocusByMinutes(25);
    saveStore.linkTodoToActiveFocus(id);
    this.syncFromSave();
    return sid;
  },
  onGenerateDailyCard() {
    const res = saveStore.generateDailySummaryCard(Date.now());
    wxAudio.playWinChord();
    this.setData({ bubbleText: "💌 已生成今日喵爪治愈日结卡并存入手账！" + (res.coinsGain > 0 ? " (+" + res.coinsGain + "🪙)" : "") });
    this.syncFromSave();
    return res;
  },
  onGoAllGames() {
    wx.switchTab({ url: "/pages/games/index" });
  },
  onNav(e) {
    const url = e && e.currentTarget && e.currentTarget.dataset && e.currentTarget.dataset.url;
    if (url) wx.navigateTo({ url });
  }
});
