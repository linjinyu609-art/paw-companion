"use strict";

const PRIMARY_KEY = "paw_save_v16";
const BACKUP_KEY = "paw_save_v16_bak";
const LEGACY_KEYS = ["paw_companion_v15_slotA", "paw_companion_v14_slotA"];

const SAFETY_CAPS = {
  maxCoinsPerRound: 80,
  minConsolationCoins: 5,
  maxFishPerRound: 5,
  maxLoveDeltaPerRound: 25
};

function todayLabel() {
  const d = new Date();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return d.getFullYear() + "-" + m + "-" + day;
}

function createDefaultSave() {
  return {
    v: 16,
    updatedAt: Date.now(),
    charId: "whale",
    coins: 180,
    fish: 5,
    loveLv: 1,
    loveExp: 20,
    muted: false,
    equippedHat: "hat_none",
    shopOwned: ["hat_none"],
    ambientVolumes: { rain: 0, waves: 0, fire: 0 },
    ambientEnabled: false,
    nestVases: ["daisy", "hydrangea", null, null],
    aquariumFish: ["crucian", "koi"],
    gramophoneOn: false,
    gardenPlots: [
      { flowerId: "daisy", stage: 2 },
      { flowerId: "tulip", stage: 1 },
      { flowerId: null, stage: 0 },
      { flowerId: null, stage: 0 }
    ],
    answeredQuizIndices: [],
    quizCombo: 0,
    unlockedStickers: [],
    codex: {
      flowers: { daisy: todayLabel() },
      fish: { crucian: todayLabel() },
      stickers: {}
    },
    minigameRecords: {},
    settledResultIds: [],
    focusCustomMin: 35,
    focusTimer: {
      status: "idle",
      sessionId: "",
      durationMin: 25,
      totalDurationMs: 1500000,
      targetEndTs: 0,
      pausedRemainingMs: 0,
      soundMode: "silent"
    },
    focusLedger: {
      settledSessionIds: [],
      dailyMinutesByDate: {},
      dailySessionsByDate: {},
      totalMinutes: 0,
      totalSessions: 0
    }
  };
}

function normalizeSave(raw) {
  const base = createDefaultSave();
  if (!raw || typeof raw !== "object") return base;
  const out = Object.assign({}, base, raw);
  out.v = 16;
  out.coins = Math.max(0, Math.round(Number(out.coins) || 0));
  out.fish = Math.max(0, Math.round(Number(out.fish) || 0));
  out.loveLv = Math.max(1, Math.round(Number(out.loveLv) || 1));
  out.loveExp = Math.max(0, Math.min(99, Math.round(Number(out.loveExp) || 0)));
  out.shopOwned = Array.isArray(out.shopOwned) ? out.shopOwned.slice() : ["hat_none"];
  if (!out.shopOwned.includes("hat_none")) out.shopOwned.unshift("hat_none");
  out.unlockedStickers = Array.isArray(out.unlockedStickers) ? out.unlockedStickers.slice() : [];
  out.settledResultIds = Array.isArray(out.settledResultIds) ? out.settledResultIds.slice(-100) : [];
  out.codex = Object.assign({ flowers: {}, fish: {}, stickers: {} }, out.codex || {});
  out.codex.flowers = Object.assign({}, out.codex.flowers || {});
  out.codex.fish = Object.assign({}, out.codex.fish || {});
  out.codex.stickers = Object.assign({}, out.codex.stickers || {});
  for (const sid of out.unlockedStickers) {
    if (sid && !out.codex.stickers[sid]) out.codex.stickers[sid] = todayLabel();
  }
  out.minigameRecords = Object.assign({}, out.minigameRecords || {});
  out.focusCustomMin = Math.max(5, Math.min(120, Math.round(Number(out.focusCustomMin) || 35)));
  out.focusTimer = Object.assign({
    status: "idle", sessionId: "", durationMin: 25, totalDurationMs: 1500000, targetEndTs: 0, pausedRemainingMs: 0, soundMode: "silent"
  }, out.focusTimer || {});
  out.focusLedger = Object.assign({
    settledSessionIds: [], dailyMinutesByDate: {}, dailySessionsByDate: {}, totalMinutes: 0, totalSessions: 0
  }, out.focusLedger || {});
  out.focusLedger.settledSessionIds = Array.isArray(out.focusLedger.settledSessionIds)
    ? out.focusLedger.settledSessionIds.slice(-200)
    : [];
  out.focusLedger.dailyMinutesByDate = Object.assign({}, out.focusLedger.dailyMinutesByDate || {});
  out.focusLedger.dailySessionsByDate = Object.assign({}, out.focusLedger.dailySessionsByDate || {});
  const curDay = todayLabel();
  const cr = Object.assign({}, out.careReminders || {});
  const rawPrefs = Object.assign({}, cr.preferences || {});
  const defMins = { water: 45, eyes: 30, stretch: 60 };
  const cleanPrefs = {};
  for (const t of ["water", "eyes", "stretch"]) {
    const rp = Object.assign({}, rawPrefs[t] || {});
    const en = rp.enabled === true;
    const iv = Math.max(30, Math.min(180, Math.round(Number(rp.intervalMin) || defMins[t])));
    cleanPrefs[t] = {
      enabled: en,
      intervalMin: iv,
      nextDueTs: en ? (Number(rp.nextDueTs) > 0 ? Number(rp.nextDueTs) : Date.now() + iv * 60000) : null,
      snoozeUntilTs: (en && Number(rp.snoozeUntilTs) > 0) ? Number(rp.snoozeUntilTs) : null
    };
  }
  const sameCareDay = cr.day === curDay;
  out.careReminders = {
    preferences: cleanPrefs,
    deferredTypes: Array.isArray(cr.deferredTypes) ? ["water", "eyes", "stretch"].filter((t) => cr.deferredTypes.includes(t) && cleanPrefs[t].enabled) : [],
    activeBubble: (!sameCareDay || cr.dndDate === curDay || !cr.activeBubble || !cr.activeBubble.eventId) ? null : cr.activeBubble,
    dndDate: cr.dndDate === curDay ? curDay : null,
    day: curDay,
    todayCounts: sameCareDay ? Object.assign({ water: 0, eyes: 0, stretch: 0 }, cr.todayCounts || {}) : { water: 0, eyes: 0, stretch: 0 },
    dailyRewardedCheckIns: sameCareDay ? Math.max(0, Math.min(8, Math.round(Number(cr.dailyRewardedCheckIns) || 0))) : 0,
    completedIds: Array.isArray(cr.completedIds) ? cr.completedIds.slice(-200) : [],
    sequence: Math.max(0, Math.round(Number(cr.sequence) || 0))
  };
  const gh = Object.assign({}, out.gardenHelper || {});
  const ghHid = ["whale", "cat", "fox"].includes(gh.helperId) ? gh.helperId : "whale";
  const ghClaimed = Array.isArray(gh.claimedWindowIds) ? gh.claimedWindowIds.slice(-200) : [];
  out.gardenHelper = {
    enabled: Boolean(gh.enabled),
    helperId: ghHid,
    helperAssignedAt: Math.max(0, Math.round(Number(gh.helperAssignedAt) || 0)),
    lastHarvestTs: Math.max(0, Math.round(Number(gh.lastHarvestTs) || Number(gh.helperAssignedAt) || 0)),
    pendingReport: (gh.pendingReport && gh.pendingReport.harvestWindowId && !ghClaimed.includes(gh.pendingReport.harvestWindowId)) ? gh.pendingReport : null,
    claimedWindowIds: ghClaimed,
    totalFlowersHarvested: Math.max(0, Math.round(Number(gh.totalFlowersHarvested) || 0)),
    totalCoinsHarvested: Math.max(0, Math.round(Number(gh.totalCoinsHarvested) || 0)),
    harvestedBySpecies: Object.assign({ daisy: 0, tulip: 0, hydrangea: 0, lily: 0, snowlotus: 0, starrose: 0 }, gh.harvestedBySpecies || {})
  };
  const td = Object.assign({}, out.dailyTodos || {});
  const tdDay = (typeof td.day === "string" && /^\d{4}-\d{2}-\d{2}$/.test(td.day)) ? td.day : curDay;
  out.dailyTodos = {
    day: tdDay,
    sequence: Math.max(0, Math.round(Number(td.sequence) || 0)),
    items: Array.isArray(td.items) ? td.items.slice(0, 3) : [],
    carryoverCandidates: Array.isArray(td.carryoverCandidates) ? td.carryoverCandidates.slice(0, 3) : [],
    rewardedTodoIds: (td.rewardedTodoIds && typeof td.rewardedTodoIds === "object") ? Object.assign({}, td.rewardedTodoIds) : {},
    rewardedCardDates: (td.rewardedCardDates && typeof td.rewardedCardDates === "object") ? Object.assign({}, td.rewardedCardDates) : {},
    activeFocusTodoId: typeof td.activeFocusTodoId === "string" ? td.activeFocusTodoId : null,
    dailyCard: (td.dailyCard && typeof td.dailyCard === "object") ? td.dailyCard : null,
    archive: Array.isArray(td.archive) ? td.archive.slice(0, 7) : [],
    careDailyByDate: (td.careDailyByDate && typeof td.careDailyByDate === "object") ? Object.assign({}, td.careDailyByDate) : {},
    gardenDailyByDate: (td.gardenDailyByDate && typeof td.gardenDailyByDate === "object") ? Object.assign({}, td.gardenDailyByDate) : {},
    gamesDailyByDate: (td.gamesDailyByDate && typeof td.gamesDailyByDate === "object") ? Object.assign({}, td.gamesDailyByDate) : {}
  };
  const vs = Object.assign({}, out.visitors || {});
  out.visitors = {
    unlocked: (vs.unlocked && typeof vs.unlocked === "object") ? Object.assign({}, vs.unlocked) : {},
    rewardedIds: (vs.rewardedIds && typeof vs.rewardedIds === "object") ? Object.assign({}, vs.rewardedIds) : {},
    lastLines: (vs.lastLines && typeof vs.lastLines === "object") ? Object.assign({}, vs.lastLines) : {},
    lastPassiveAt: (vs.lastPassiveAt && typeof vs.lastPassiveAt === "object") ? Object.assign({}, vs.lastPassiveAt) : {},
    recent5: Array.isArray(vs.recent5) ? vs.recent5.slice(-5) : [],
    consecutiveMisses: Math.max(0, Math.round(Number(vs.consecutiveMisses) || 0)),
    rain: Math.max(0, Math.min(100, Number(vs.rain) || 0)),
    waves: Math.max(0, Math.min(100, Number(vs.waves) || 0)),
    fire: Math.max(0, Math.min(100, Number(vs.fire) || 0)),
    timeMood: ["morning", "afternoon", "dusk", "night"].includes(vs.timeMood) ? vs.timeMood : "dusk",
    flowerId: typeof vs.flowerId === "string" ? vs.flowerId : "hydrangea"
  };
  const qd = Object.assign({}, out.quietDesk || {});
  out.quietDesk = {
    dockMode: ["right_thumb", "left_thumb", "bottom_peek"].includes(qd.dockMode) ? qd.dockMode : "right_thumb",
    intensityTier: ["silent_still", "gentle_micro", "lively"].includes(qd.intensityTier) ? qd.intensityTier : "gentle_micro",
    touchAvoidanceOn: qd.touchAvoidanceOn !== false,
    ghostPassthrough: Boolean(qd.ghostPassthrough),
    activeMicroId: typeof qd.activeMicroId === "string" ? qd.activeMicroId : "gentle_blink",
    noParkZones: Array.isArray(qd.noParkZones) ? qd.noParkZones.slice(0, 8) : []
  };
  const mb = Object.assign({}, out.memoryBook || {});
  out.memoryBook = {
    seq: Math.max(0, Math.round(Number(mb.seq) || 0)),
    readTodoTextAllowed: false,
    lastProactiveWhisperDay: typeof mb.lastProactiveWhisperDay === "string" ? mb.lastProactiveWhisperDay : "",
    lastCitedByMemId: (mb.lastCitedByMemId && typeof mb.lastCitedByMemId === "object") ? Object.assign({}, mb.lastCitedByMemId) : {},
    todayWhisper: (mb.todayWhisper && typeof mb.todayWhisper === "object") ? mb.todayWhisper : null,
    entries: Array.isArray(mb.entries) ? mb.entries.slice(0, 600) : []
  };
  const pw = Object.assign({}, out.patchwork || {});
  out.patchwork = {
    seq: Math.max(1, Math.round(Number(pw.seq) || 1)),
    activeTemplateId: typeof pw.activeTemplateId === "string" ? pw.activeTemplateId : "quilt_tpl_01",
    coActionId: typeof pw.coActionId === "string" ? pw.coActionId : "whale_thread",
    unlockedSwatches: (pw.unlockedSwatches && typeof pw.unlockedSwatches === "object") ? Object.assign({}, pw.unlockedSwatches) : { fab_paw_doudizhu_1: { day: todayLabel(), sourceId: "paw_doudizhu", count: 1 } },
    dailySourceCounts: (pw.dailySourceCounts && typeof pw.dailySourceCounts === "object") ? Object.assign({}, pw.dailySourceCounts) : {},
    settledNonces: Array.isArray(pw.settledNonces) ? pw.settledNonces.slice(-300) : [],
    placements: Array.isArray(pw.placements) ? pw.placements.slice(0, 12) : [],
    undoStack: Array.isArray(pw.undoStack) ? pw.undoStack.slice(-30) : [],
    savedWorks: Array.isArray(pw.savedWorks) ? pw.savedWorks.slice(0, 24) : [],
    nestHungWorkId: typeof pw.nestHungWorkId === "string" ? pw.nestHungWorkId : ""
  };
  return out;
}

function readRawKey(key) {
  try {
    const val = wx.getStorageSync(key);
    if (!val) return null;
    if (typeof val === "string") return JSON.parse(val);
    if (typeof val === "object") return val;
  } catch (_) {}
  return null;
}

let cachedState = null;

function loadState() {
  if (cachedState) return cachedState;
  let loaded = readRawKey(PRIMARY_KEY);
  if (!loaded) loaded = readRawKey(BACKUP_KEY);
  if (!loaded) {
    for (const lk of LEGACY_KEYS) {
      loaded = readRawKey(lk);
      if (loaded) break;
    }
  }
  cachedState = normalizeSave(loaded);
  saveState(cachedState);
  return cachedState;
}

function saveState(nextState) {
  cachedState = normalizeSave(nextState || cachedState);
  cachedState.updatedAt = Date.now();
  try {
    const payload = JSON.stringify(cachedState);
    wx.setStorageSync(PRIMARY_KEY, payload);
    wx.setStorageSync(BACKUP_KEY, payload);
  } catch (_) {}
  return cachedState;
}

function addLove(state, delta) {
  const gain = Math.max(0, Math.round(Number(delta) || 0));
  state.loveExp += gain;
  while (state.loveExp >= 100) {
    state.loveExp -= 100;
    state.loveLv += 1;
  }
}

function unlockSticker( stickerId ) {
  const st = loadState();
  if (!stickerId || typeof stickerId !== "string") return false;
  const clean = stickerId.trim();
  if (!clean) return false;
  let isNew = false;
  if (!st.unlockedStickers.includes(clean)) {
    st.unlockedStickers.push(clean);
    isNew = true;
  }
  if (!st.codex.stickers[clean]) {
    st.codex.stickers[clean] = todayLabel();
    isNew = true;
  }
  saveState(st);
  return isNew;
}

function settleMinigameResult(raw) {
  const st = loadState();
  const p = raw && typeof raw === "object" ? raw : {};
  const gid = String(p.gameId || "minigame").slice(0, 64);
  const rid = typeof p.resultId === "string" ? p.resultId.trim().slice(0, 96) : "";
  if (rid) {
    if (st.settledResultIds.includes(rid)) {
      return { deduplicated: true, gameId: gid, coinsGain: 0, fishGain: 0, loveGain: 0, unlockedStickerId: null };
    }
    st.settledResultIds.push(rid);
    if (st.settledResultIds.length > 100) st.settledResultIds.shift();
  }
  const completed = p.completed !== undefined ? Boolean(p.completed) : true;
  const minC = completed ? SAFETY_CAPS.minConsolationCoins : 0;
  const coinsGain = Math.min(SAFETY_CAPS.maxCoinsPerRound, Math.max(minC, Math.round(Number(p.coins) || 0)));
  const fishGain = Math.min(SAFETY_CAPS.maxFishPerRound, Math.max(0, Math.round(Number(p.fish) || 0)));
  const loveGain = Math.min(SAFETY_CAPS.maxLoveDeltaPerRound, Math.max(0, Math.round(Number(p.loveDelta) || 0)));
  const score = Math.max(0, Math.round(Number(p.score) || 0));

  st.coins += coinsGain;
  st.fish += fishGain;
  addLove(st, loveGain);

  let unlocked = null;
  if (typeof p.unlockedStickerId === "string" && p.unlockedStickerId.trim()) {
    const stk = p.unlockedStickerId.trim();
    if (!st.unlockedStickers.includes(stk)) st.unlockedStickers.push(stk);
    if (!st.codex.stickers[stk]) {
      st.codex.stickers[stk] = todayLabel();
      unlocked = stk;
    } else {
      unlocked = stk;
    }
  }

  const prev = st.minigameRecords[gid] || { plays: 0, highScore: 0 };
  st.minigameRecords[gid] = {
    plays: Number(prev.plays || 0) + 1,
    highScore: Math.max(Number(prev.highScore || 0), score),
    lastScore: score,
    updatedAt: Date.now()
  };
  const gDay = todayLabel();
  if (st.dailyTodos) {
    const gmPrev = (st.dailyTodos.gamesDailyByDate || {})[gDay] || { played: 0, coins: 0, bestTitle: "" };
    st.dailyTodos.gamesDailyByDate[gDay] = {
      played: Number(gmPrev.played || 0) + 1,
      coins: Number(gmPrev.coins || 0) + coinsGain,
      bestTitle: String(p.title || gid)
    };
  }
  if (completed) {
    grantPatchworkSwatchInState(st, gid, "完成" + String(p.title || gid) + "有效对局", gDay, rid ? "wxmg_pw:" + rid : "");
  }
  saveState(st);
  return {
    deduplicated: false,
    gameId: gid,
    score,
    coinsGain,
    fishGain,
    loveGain,
    unlockedStickerId: unlocked
  };
}

function settleFocusSession(sessionId, durationMin, nowMs) {
  const st = loadState();
  const sid = typeof sessionId === "string" ? sessionId.trim().slice(0, 96) : "";
  if (!sid) {
    return { deduplicated: false, completed: false, coinsGain: 0, loveGain: 0, minutesAdded: 0 };
  }
  if (!Array.isArray(st.focusLedger.settledSessionIds)) st.focusLedger.settledSessionIds = [];
  if (st.focusLedger.settledSessionIds.includes(sid)) {
    return { deduplicated: true, completed: false, coinsGain: 0, loveGain: 0, minutesAdded: 0 };
  }
  st.focusLedger.settledSessionIds.push(sid);
  if (st.focusLedger.settledSessionIds.length > 200) {
    st.focusLedger.settledSessionIds = st.focusLedger.settledSessionIds.slice(-200);
  }
  const mins = Math.max(5, Math.min(120, Math.round(Number(durationMin) || 25)));
  const coinsGain = Math.min(60, Math.max(12, mins));
  const loveGain = Math.min(25, Math.max(6, Math.round(mins * 0.4)));
  const d = new Date(Number(nowMs) || Date.now());
  const day = d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0");
  st.focusLedger.dailyMinutesByDate[day] = Number(st.focusLedger.dailyMinutesByDate[day] || 0) + mins;
  st.focusLedger.dailySessionsByDate[day] = Number(st.focusLedger.dailySessionsByDate[day] || 0) + 1;
  st.focusLedger.totalMinutes = Number(st.focusLedger.totalMinutes || 0) + mins;
  st.focusLedger.totalSessions = Number(st.focusLedger.totalSessions || 0) + 1;
  st.coins += coinsGain;
  addLove(st, loveGain);
  if (!st.unlockedStickers.includes("stk_quiet_desk_companion")) st.unlockedStickers.push("stk_quiet_desk_companion");
  if (!st.codex.stickers["stk_quiet_desk_companion"]) st.codex.stickers["stk_quiet_desk_companion"] = day;
  st.focusTimer = {
    status: "idle",
    sessionId: "",
    durationMin: mins,
    totalDurationMs: mins * 60000,
    targetEndTs: 0,
    pausedRemainingMs: 0,
    soundMode: (st.focusTimer && st.focusTimer.soundMode) || "silent"
  };
  if (st.dailyTodos && st.dailyTodos.activeFocusTodoId) {
    const linked = (st.dailyTodos.items || []).find((x) => x.id === st.dailyTodos.activeFocusTodoId);
    if (linked) linked.focusMinutes = Number(linked.focusMinutes || 0) + mins;
    st.dailyTodos.activeFocusTodoId = null;
  }
  const mergedCare = flushCareAfterFocus(st, Number(nowMs) || Date.now());
  saveState(st);
  return { deduplicated: false, completed: true, coinsGain, loveGain, minutesAdded: mins, unlockedStickerId: "stk_quiet_desk_companion", mergedCare };
}

function getFocusStats(nowMs) {
  const st = loadState();
  const fl = st.focusLedger || {};
  const ts = Number(nowMs) || Date.now();
  const d0 = new Date(ts);
  const day = d0.getFullYear() + "-" + String(d0.getMonth() + 1).padStart(2, "0") + "-" + String(d0.getDate()).padStart(2, "0");
  const mon = new Date(ts);
  mon.setHours(12, 0, 0, 0);
  mon.setDate(mon.getDate() - ((mon.getDay() + 6) % 7));
  let weekMinutes = 0;
  for (let i = 0; i < 7; i++) {
    const di = new Date(mon.getTime());
    di.setDate(mon.getDate() + i);
    const ki = di.getFullYear() + "-" + String(di.getMonth() + 1).padStart(2, "0") + "-" + String(di.getDate()).padStart(2, "0");
    weekMinutes += Number((fl.dailyMinutesByDate || {})[ki] || 0);
  }
  const badge = weekMinutes >= 300 ? "🏡 星海小屋" : (weekMinutes >= 180 ? "🏮 冬樱暖灯" : (weekMinutes >= 90 ? "🐾 暖阳软垫" : (weekMinutes >= 25 ? "🐚 微光贝壳" : "🌱 静心启程")));
  const nextTarget = weekMinutes < 25 ? 25 : (weekMinutes < 90 ? 90 : (weekMinutes < 180 ? 180 : 300));
  return {
    todaySessions: Number((fl.dailySessionsByDate || {})[day] || 0),
    todayMinutes: Number((fl.dailyMinutesByDate || {})[day] || 0),
    weekMinutes,
    totalMinutes: Number(fl.totalMinutes || 0),
    totalSessions: Number(fl.totalSessions || 0),
    badge,
    nextTarget
  };
}

const WX_CARE_TYPES = ["water", "eyes", "stretch"];
const WX_CARE_META = {
  water: { icon: "💧", label: "温柔喝水", doneBtn: "✓ 已喝水", phrase: "喝一小口温水", defMin: 45 },
  eyes: { icon: "🌿", label: "远眺护眼", doneBtn: "✓ 已护眼", phrase: "望望远处歇歇眼", defMin: 30 },
  stretch: { icon: "🧘", label: "久坐舒展", doneBtn: "✓ 已舒展", phrase: "起身伸个小懒腰", defMin: 60 }
};

function emitWxCareBubble(st, types, nowMs, merged) {
  const c = st.careReminders;
  const ord = WX_CARE_TYPES.filter((t) => types.includes(t) && c.preferences[t] && c.preferences[t].enabled);
  if (!ord.length) return null;
  for (const t of ord) {
    c.preferences[t].nextDueTs = nowMs + c.preferences[t].intervalMin * 60000;
    c.preferences[t].snoozeUntilTs = null;
  }
  c.sequence = Number(c.sequence || 0) + 1;
  const ph = ord.map((t) => WX_CARE_META[t].phrase).join("、");
  const text = (merged || ord.length > 1)
    ? "✨ 专注时光告一段落，若此刻方便，可以" + ph + "，按自己的节奏歇一歇～"
    : WX_CARE_META[ord[0]].icon + " 桌边暖光轻轻提醒：有空时可以" + WX_CARE_META[ord[0]].phrase + "，不完成也零扣分无压力～";
  const doneBtn = "✓ " + ord.map((t) => WX_CARE_META[t].doneBtn.replace("✓ ", "")).join("/") + " (+小鼓励)";
  c.activeBubble = {
    eventId: "wxcare_" + c.sequence + "_" + nowMs,
    types: ord,
    merged: Boolean(merged || ord.length > 1),
    text,
    doneBtn
  };
  return c.activeBubble;
}

function flushCareAfterFocus(st, nowMs) {
  const c = st.careReminders;
  if (!c) return null;
  const due = WX_CARE_TYPES.filter((t) => {
    const p = c.preferences[t];
    return p && p.enabled && Math.max(Number(p.nextDueTs || Infinity), Number(p.snoozeUntilTs || 0)) <= nowMs;
  });
  const set = new Set((c.deferredTypes || []).concat(due));
  const pend = WX_CARE_TYPES.filter((t) => set.has(t) && c.preferences[t] && c.preferences[t].enabled);
  c.deferredTypes = [];
  if (c.dndDate !== c.day && pend.length > 0) {
    return emitWxCareBubble(st, pend, nowMs, true);
  }
  return null;
}

function reconcileCareReminders(nowMs) {
  const ts = Number(nowMs) || Date.now();
  const st = loadState();
  const c = st.careReminders;
  const focusBusy = Boolean(st.focusTimer && (st.focusTimer.status === "running" || st.focusTimer.status === "paused"));
  const due = WX_CARE_TYPES.filter((t) => {
    const p = c.preferences[t];
    return p && p.enabled && Math.max(Number(p.nextDueTs || Infinity), Number(p.snoozeUntilTs || 0)) <= ts;
  });
  if (focusBusy) {
    const set = new Set((c.deferredTypes || []).concat(due));
    if (c.activeBubble && Array.isArray(c.activeBubble.types)) {
      c.activeBubble.types.forEach((t) => set.add(t));
    }
    c.activeBubble = null;
    c.deferredTypes = WX_CARE_TYPES.filter((t) => set.has(t) && c.preferences[t].enabled);
    due.forEach((t) => {
      c.preferences[t].nextDueTs = ts + c.preferences[t].intervalMin * 60000;
      c.preferences[t].snoozeUntilTs = null;
    });
    saveState(st);
    return null;
  }
  if (c.dndDate === c.day) {
    c.activeBubble = null;
    saveState(st);
    return null;
  }
  if (!c.activeBubble) {
    const pend = WX_CARE_TYPES.filter((t) => ((c.deferredTypes || []).includes(t) || due.includes(t)) && c.preferences[t].enabled);
    if (pend.length) {
      const wasDef = (c.deferredTypes || []).length > 0;
      c.deferredTypes = [];
      emitWxCareBubble(st, pend, ts, wasDef || pend.length > 1);
      saveState(st);
    }
  }
  return c.activeBubble;
}

function setCarePreference(type, patch, nowMs) {
  const ts = Number(nowMs) || Date.now();
  const st = loadState();
  if (!WX_CARE_META[type]) return null;
  const c = st.careReminders;
  const p = c.preferences[type];
  const wasEn = p.enabled;
  const prevIv = p.intervalMin;
  if (patch && "enabled" in patch) p.enabled = Boolean(patch.enabled);
  if (patch && "intervalMin" in patch) {
    p.intervalMin = Math.max(30, Math.min(180, Math.round(Number(patch.intervalMin) || WX_CARE_META[type].defMin)));
  }
  if (!p.enabled) {
    p.nextDueTs = null;
    p.snoozeUntilTs = null;
    c.deferredTypes = (c.deferredTypes || []).filter((t) => t !== type);
    if (c.activeBubble && Array.isArray(c.activeBubble.types)) {
      c.activeBubble.types = c.activeBubble.types.filter((t) => t !== type);
      if (!c.activeBubble.types.length) c.activeBubble = null;
    }
  } else if (!wasEn || prevIv !== p.intervalMin) {
    const dueInMs = (patch && Number(patch._testDueInMs) >= 50) ? Math.round(Number(patch._testDueInMs)) : p.intervalMin * 60000;
    p.nextDueTs = ts + dueInMs;
    p.snoozeUntilTs = null;
  }
  saveState(st);
  reconcileCareReminders(ts);
  return st.careReminders.preferences[type];
}

function completeCareReminder(eventId, nowMs) {
  const ts = Number(nowMs) || Date.now();
  const st = loadState();
  const c = st.careReminders;
  const eid = typeof eventId === "string" && eventId.trim() ? eventId.trim() : (c.activeBubble ? c.activeBubble.eventId : "");
  if (!eid) return { deduplicated: false, completed: false, coinsGain: 0, loveGain: 0 };
  if (c.completedIds.includes(eid)) return { deduplicated: true, completed: false, coinsGain: 0, loveGain: 0 };
  reconcileCareReminders(ts);
  if (!c.activeBubble || c.activeBubble.eventId !== eid) return { deduplicated: false, completed: false, coinsGain: 0, loveGain: 0 };
  c.completedIds.push(eid);
  if (c.completedIds.length > 200) c.completedIds = c.completedIds.slice(-200);
  const types = c.activeBubble.types.slice();
  types.forEach((t) => { c.todayCounts[t] = Number(c.todayCounts[t] || 0) + 1; });
  if (st.dailyTodos) {
    st.dailyTodos.careDailyByDate[c.day] = Object.assign({}, c.todayCounts);
  }
  const reward = Number(c.dailyRewardedCheckIns || 0) < 8;
  const coinsGain = reward ? 4 : 0;
  const loveGain = reward ? 3 : 0;
  if (reward) {
    c.dailyRewardedCheckIns = Number(c.dailyRewardedCheckIns || 0) + 1;
    st.coins += coinsGain;
    addLove(st, loveGain);
  }
  c.activeBubble = null;
  saveState(st);
  return { deduplicated: false, completed: true, eventId: eid, coinsGain, loveGain, todayCounts: Object.assign({}, c.todayCounts) };
}

function snoozeCareReminder(minutes, nowMs) {
  const ts = Number(nowMs) || Date.now();
  const mins = Math.max(5, Math.min(60, Math.round(Number(minutes) || 15)));
  const st = loadState();
  const c = st.careReminders;
  if (!c.activeBubble) return { snoozed: false };
  c.activeBubble.types.forEach((t) => {
    c.preferences[t].snoozeUntilTs = ts + mins * 60000;
    c.preferences[t].nextDueTs = c.preferences[t].snoozeUntilTs;
  });
  c.activeBubble = null;
  saveState(st);
  return { snoozed: true, snoozeMin: mins };
}

function enableCareTodayDnd(nowMs) {
  const ts = Number(nowMs) || Date.now();
  const st = loadState();
  const c = st.careReminders;
  c.dndDate = c.day;
  c.activeBubble = null;
  saveState(st);
  reconcileCareReminders(ts);
  return { dndToday: true, dndDate: c.dndDate };
}

function getCareStats() {
  const st = loadState();
  const c = st.careReminders || {};
  const prefs = c.preferences || {};
  const anyEnabled = WX_CARE_TYPES.some((t) => Boolean(prefs[t] && prefs[t].enabled));
  return {
    anyEnabled,
    dndToday: c.dndDate === c.day,
    todayCounts: Object.assign({ water: 0, eyes: 0, stretch: 0 }, c.todayCounts || {}),
    preferences: prefs,
    activeBubble: c.activeBubble || null,
    deferredTypes: (c.deferredTypes || []).slice()
  };
}

// PAW-204 WeChat Mini Program Deterministic Offline Garden Helper (24h Cap, 0 Wilting, Clock-Rollback Safe, 100x Idempotent)
const WX_GH_FLOWERS = ["daisy", "tulip", "hydrangea", "lily", "snowlotus", "starrose"];
const WX_GH_COINS = { daisy: 6, tulip: 9, hydrangea: 12, lily: 12, snowlotus: 15, starrose: 22 };
const WX_GH_MIN_MS = 5 * 60 * 1000;
const WX_GH_MAX_MS = 24 * 60 * 60 * 1000;
const WX_GH_HOUR_MS = 60 * 60 * 1000;
const WX_GH_FIRST4 = {
  whale: ["hydrangea", "daisy", "snowlotus", "starrose"],
  cat: ["lily", "tulip", "hydrangea", "starrose"],
  fox: ["snowlotus", "starrose", "daisy", "tulip"]
};
const WX_GH_NEXT20 = [
  "lily", "tulip", "daisy", "hydrangea", "snowlotus", "starrose", "daisy", "tulip", "hydrangea", "lily",
  "daisy", "tulip", "hydrangea", "lily", "daisy", "tulip", "hydrangea", "lily", "tulip", "tulip"
];
const WX_GH_KNOTS = [
  { ms: WX_GH_MIN_MS, flowers: 1, love: 2 },
  { ms: WX_GH_HOUR_MS, flowers: 4, love: 6 },
  { ms: 8 * WX_GH_HOUR_MS, flowers: 14, love: 15 },
  { ms: WX_GH_MAX_MS, flowers: 24, love: 25 }
];

function interpWxGh(effMs, key) {
  if (effMs < WX_GH_MIN_MS) return 0;
  for (let i = 1; i < WX_GH_KNOTS.length; i++) {
    const l = WX_GH_KNOTS[i - 1], r = WX_GH_KNOTS[i];
    if (effMs <= r.ms) return l[key] + Math.floor(((effMs - l.ms) * (r[key] - l[key])) / (r.ms - l.ms));
  }
  return WX_GH_KNOTS[WX_GH_KNOTS.length - 1][key];
}

function computeOfflineGardenYield(helperId, lastHarvestTs, nowMs) {
  const cid = WX_GH_FIRST4[helperId] ? helperId : "whale";
  const anchor = Math.max(0, Math.round(Number(lastHarvestTs) || 0));
  const now = Math.max(0, Math.round(Number(nowMs) || 0));
  const clockRollbackProtected = anchor > 0 && now < anchor;
  const rawDeltaMs = (anchor <= 0 || clockRollbackProtected) ? 0 : (now - anchor);
  const effectiveMs = Math.min(rawDeltaMs, WX_GH_MAX_MS);
  const totalFlowers = interpWxGh(effectiveMs, "flowers");
  const flowers = { daisy: 0, tulip: 0, hydrangea: 0, lily: 0, snowlotus: 0, starrose: 0 };
  const seq = WX_GH_FIRST4[cid].concat(WX_GH_NEXT20);
  for (let i = 0; i < totalFlowers; i++) flowers[seq[i]] += 1;
  const baseVal = WX_GH_FLOWERS.reduce((s, f) => s + flowers[f] * WX_GH_COINS[f], 0);
  const bucket = Math.floor(effectiveMs / WX_GH_MIN_MS);
  return {
    helperId: cid,
    lastHarvestTs: anchor,
    harvestWindowId: "gh_" + cid + "_" + anchor + "_" + bucket,
    rawDeltaMs,
    effectiveMs,
    clockRollbackProtected,
    cappedAt24h: rawDeltaMs >= WX_GH_MAX_MS,
    eligible: effectiveMs >= WX_GH_MIN_MS,
    flowers,
    totalFlowers,
    coinsGain: Math.round((baseVal * 4) / 5),
    loveGain: interpWxGh(effectiveMs, "love"),
    wiltedCount: 0,
    penaltyCoins: 0
  };
}

function assignGardenHelper(helperId, nowMs) {
  const ts = Number(nowMs) || Date.now();
  const st = loadState();
  const cid = ["whale", "cat", "fox"].includes(helperId) ? helperId : "whale";
  st.gardenHelper.enabled = true;
  st.gardenHelper.helperId = cid;
  st.gardenHelper.helperAssignedAt = ts;
  if (!st.gardenHelper.pendingReport) st.gardenHelper.lastHarvestTs = ts;
  saveState(st);
  return st.gardenHelper;
}

function pauseGardenHelper() {
  const st = loadState();
  st.gardenHelper.enabled = false;
  saveState(st);
  return st.gardenHelper;
}

function evaluateGardenHelper(nowMs) {
  const ts = Number.isFinite(Number(nowMs)) ? Math.round(Number(nowMs)) : Date.now();
  const st = loadState();
  const g = st.gardenHelper;
  if (!g.enabled || g.lastHarvestTs <= 0 || ts < g.lastHarvestTs) return null;
  if (g.pendingReport && !g.claimedWindowIds.includes(g.pendingReport.harvestWindowId)) return g.pendingReport;
  const rep = computeOfflineGardenYield(g.helperId, g.lastHarvestTs, ts);
  if (!rep.eligible || g.claimedWindowIds.includes(rep.harvestWindowId)) return null;
  const mins = Math.max(5, Math.round(rep.effectiveMs / 60000));
  const durTxt = rep.cappedAt24h ? "24小时(满篮封顶)" : (mins >= 60 ? Math.floor(mins / 60) + "小时" : mins + "分钟");
  const names = { whale: "🐳汐汐", cat: "🐱奶橘", fox: "🦊雪团" };
  g.pendingReport = Object.assign({}, rep, {
    evaluatedAtMs: ts,
    durTxt,
    line: names[g.helperId] + "：离开" + durTxt + "期间已收好 " + rep.totalFlowers + " 朵鲜花，花田永不枯萎～"
  });
  saveState(st);
  return g.pendingReport;
}

function claimOfflineGardenHarvest(windowId, nowMs) {
  const ts = Number(nowMs) || Date.now();
  const st = loadState();
  const g = st.gardenHelper;
  const wid = (typeof windowId === "string" && windowId.trim()) ? windowId.trim() : (g.pendingReport ? g.pendingReport.harvestWindowId : "");
  if (!wid) return { deduplicated: false, claimed: false, extraFlowers: 0, extraCoins: 0 };
  if (g.claimedWindowIds.includes(wid)) return { deduplicated: true, claimed: false, extraFlowers: 0, extraCoins: 0 };
  if (!g.pendingReport || g.pendingReport.harvestWindowId !== wid) return { deduplicated: false, claimed: false, extraFlowers: 0, extraCoins: 0 };
  const rep = g.pendingReport;
  g.claimedWindowIds.push(wid);
  if (g.claimedWindowIds.length > 200) g.claimedWindowIds = g.claimedWindowIds.slice(-200);
  const d = new Date(ts);
  const day = d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0");
  WX_GH_FLOWERS.forEach((f) => {
    const cnt = Number(rep.flowers[f] || 0);
    if (cnt > 0) {
      g.harvestedBySpecies[f] = Number(g.harvestedBySpecies[f] || 0) + cnt;
      st.codex.flowers[f] = day;
    }
  });
  if (!st.unlockedStickers.includes("stk_garden_first_bloom")) st.unlockedStickers.push("stk_garden_first_bloom");
  if (!st.codex.stickers["stk_garden_first_bloom"]) st.codex.stickers["stk_garden_first_bloom"] = day;
  st.coins += rep.coinsGain;
  addLove(st, rep.loveGain);
  g.totalFlowersHarvested += rep.totalFlowers;
  g.totalCoinsHarvested += rep.coinsGain;
  g.lastHarvestTs = Math.max(g.lastHarvestTs, Number(rep.evaluatedAtMs) || ts);
  g.pendingReport = null;
  if (st.dailyTodos) {
    const pg = (st.dailyTodos.gardenDailyByDate || {})[day] || { flowers: 0, coins: 0 };
    st.dailyTodos.gardenDailyByDate[day] = {
      flowers: Number(pg.flowers || 0) + rep.totalFlowers,
      coins: Number(pg.coins || 0) + rep.coinsGain
    };
  }
  saveState(st);
  return { deduplicated: false, claimed: true, harvestWindowId: wid, extraFlowers: rep.totalFlowers, extraCoins: rep.coinsGain };
}

function getGardenHelperStats() {
  const st = loadState();
  return Object.assign({}, st.gardenHelper);
}

// PAW-205 WeChat Mini Program Minimal 3-Focus Daily Todos & 5-Module Healing Daily Summary Card (<=3 Local Todos, 0 Upload, 100x Idempotent)
const WX_TODO_STAMPS = { tier0: "静静被拥抱", tier1: "微光启程章", tier2: "稳稳前行章", tier3: "满载星光章" };
const WX_TODO_QUOTES = {
  whale: {
    tier0: "今天只是安静地度过也已经很棒，潮声陪你靠岸，明天再慢慢来吧🫧",
    tier1: "今天完成了一件事，像第一颗泡泡浮上海面，小小一步也闪着光呢🫧",
    tier2: "两件事稳稳抵达了港湾，你专注的样子真好，今晚让潮声陪你放松🫧",
    tier3: "今天三件事都圆满靠岸啦，汐汐送你满满微光泡泡，陪你暖暖庆祝🫧"
  },
  cat: {
    tier0: "今天只是安静窝着也已经很棒，奶橘把靠垫让给你，明天慢慢来就好🐾",
    tier1: "今天完成了一件事，像阳光落进小小爪印，你从容迈出的这步真亮呀🐾",
    tier2: "两件事都稳稳做好了，奶橘佩服你的专注，今晚把自己交给蓬松靠垫吧🐾",
    tier3: "今天三件事都圆满完成啦，奶橘的呼噜声暖暖响起，为你办场小小庆祝🐾"
  },
  fox: {
    tier0: "今天只是安静度过也已经很棒，雪团用大尾巴围住你，明天再慢慢来呀✨",
    tier1: "今天完成了一件事，像第一滴星露亮起，小小一步也有温柔而清楚的光✨",
    tier2: "两件事稳稳完成了，雪团看见你的专注与笃定，今晚让花茶陪你好好歇息✨",
    tier3: "今日三件事都圆满收官啦，雪团捧来一杯花茶，为满载而归的你暖暖庆祝✨"
  }
};

function fmtWxDay(ts) {
  const d = new Date(Number(ts) || Date.now());
  return d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0");
}

function cleanWxTodoText(raw) {
  return Array.from(String(raw == null ? "" : raw).replace(/<[^>]*>/g, "").replace(/[<>]/g, "").replace(/[ -]/g, "").replace(/\s+/g, " ").trim()).slice(0, 36).join("");
}

function buildWxDailyCard(st, targetDay) {
  const t = st.dailyTodos;
  const cid = ["whale", "cat", "fox"].includes(st.charId) ? st.charId : "whale";
  const items = Array.isArray(t.items) ? t.items : [];
  const done = Math.min(3, items.filter((x) => x && x.done).length);
  const tier = "tier" + done;
  const fl = st.focusLedger || {};
  const liveCare = (st.careReminders && st.careReminders.day === targetDay) ? st.careReminders.todayCounts : null;
  const stCare = (t.careDailyByDate || {})[targetDay] || { water: 0, eyes: 0, stretch: 0 };
  const careCounts = {
    water: Math.max(Number(stCare.water || 0), Number((liveCare && liveCare.water) || 0)),
    eyes: Math.max(Number(stCare.eyes || 0), Number((liveCare && liveCare.eyes) || 0)),
    stretch: Math.max(Number(stCare.stretch || 0), Number((liveCare && liveCare.stretch) || 0))
  };
  const gd = (t.gardenDailyByDate || {})[targetDay] || { flowers: 0, coins: 0 };
  const gm = (t.gamesDailyByDate || {})[targetDay] || { played: 0, coins: 0, bestTitle: "" };
  return {
    date: targetDay,
    charId: cid,
    stampTier: tier,
    stampTitle: WX_TODO_STAMPS[tier],
    quote: WX_TODO_QUOTES[cid][tier],
    focusMinutes: Number((fl.dailyMinutesByDate || {})[targetDay] || 0),
    focusSessions: Number((fl.dailySessionsByDate || {})[targetDay] || 0),
    todosDone: done,
    todosTotal: Math.min(3, items.length),
    todoItems: items.map((x) => ({ id: x.id, text: x.text, done: Boolean(x.done), focusMinutes: Number(x.focusMinutes || 0) })),
    careCounts,
    careTotal: careCounts.water + careCounts.eyes + careCounts.stretch,
    gardenFlowers: Number(gd.flowers || 0),
    gardenCoins: Number(gd.coins || 0),
    gamesPlayed: Number(gm.played || 0),
    bestGameTitle: String(gm.bestTitle || "")
  };
}

function reconcileWxDailyTodos(st, nowMs) {
  const curDay = fmtWxDay(nowMs);
  const t = st.dailyTodos;
  if (curDay > t.day) {
    const prevCard = buildWxDailyCard(st, t.day);
    t.archive = [prevCard].concat((t.archive || []).filter((c) => c && c.date !== prevCard.date)).slice(0, 7);
    t.carryoverCandidates = (t.items || []).filter((x) => !x.done).slice(0, 3);
    t.day = curDay;
    t.items = [];
    t.rewardedTodoIds = {};
    t.dailyCard = null;
    t.activeFocusTodoId = null;
  }
}

function addDailyTodo(rawText, nowMs) {
  const ts = Number(nowMs) || Date.now();
  const st = loadState();
  reconcileWxDailyTodos(st, ts);
  const t = st.dailyTodos;
  if (t.items.length >= 3) return { added: false, reason: "max_3_limit" };
  const text = cleanWxTodoText(rawText);
  if (!text) return { added: false, reason: "empty_text" };
  t.sequence = Number(t.sequence || 0) + 1;
  const item = { id: "wxtodo_" + t.day + "_" + t.sequence, text, done: false, createdAt: ts, doneAt: null, focusMinutes: 0 };
  t.items.push(item);
  saveState(st);
  return { added: true, item };
}

function toggleDailyTodo(todoId, nowMs) {
  const ts = Number(nowMs) || Date.now();
  const st = loadState();
  reconcileWxDailyTodos(st, ts);
  const t = st.dailyTodos;
  const item = t.items.find((x) => x.id === todoId);
  if (!item) return { changed: false, coinsGain: 0 };
  item.done = !item.done;
  item.doneAt = item.done ? ts : null;
  let coinsGain = 0;
  if (item.done && !t.rewardedTodoIds[item.id] && Object.keys(t.rewardedTodoIds).length < 3) {
    t.rewardedTodoIds[item.id] = true;
    coinsGain = 5;
    st.coins += 5;
    addLove(st, 3);
  }
  saveState(st);
  return { changed: true, done: item.done, coinsGain };
}

function removeDailyTodo(todoId, nowMs) {
  const ts = Number(nowMs) || Date.now();
  const st = loadState();
  reconcileWxDailyTodos(st, ts);
  st.dailyTodos.items = st.dailyTodos.items.filter((x) => x.id !== todoId);
  if (st.dailyTodos.activeFocusTodoId === todoId) st.dailyTodos.activeFocusTodoId = null;
  saveState(st);
  return { removed: true };
}

function carryoverYesterdayTodos(nowMs) {
  const ts = Number(nowMs) || Date.now();
  const st = loadState();
  reconcileWxDailyTodos(st, ts);
  const t = st.dailyTodos;
  const room = Math.max(0, 3 - t.items.length);
  const picked = t.carryoverCandidates.splice(0, room);
  picked.forEach((old) => {
    t.sequence = Number(t.sequence || 0) + 1;
    t.items.push({ id: "wxtodo_" + t.day + "_" + t.sequence, text: cleanWxTodoText(old.text), done: false, createdAt: ts, doneAt: null, focusMinutes: 0 });
  });
  saveState(st);
  return { addedCount: picked.length };
}

function linkTodoToActiveFocus(todoId) {
  const st = loadState();
  if (st.dailyTodos.items.some((x) => x.id === todoId)) {
    st.dailyTodos.activeFocusTodoId = todoId;
    saveState(st);
    return true;
  }
  return false;
}

function generateDailySummaryCard(nowMs) {
  const ts = Number(nowMs) || Date.now();
  const st = loadState();
  reconcileWxDailyTodos(st, ts);
  const t = st.dailyTodos;
  const card = buildWxDailyCard(st, t.day);
  t.dailyCard = card;
  t.archive = [card].concat((t.archive || []).filter((c) => c && c.date !== card.date)).slice(0, 7);
  let coinsGain = 0;
  if (!t.rewardedCardDates[t.day]) {
    t.rewardedCardDates[t.day] = true;
    coinsGain = 6;
    st.coins += 6;
    addLove(st, 4);
  }
  saveState(st);
  return { card, coinsGain };
}

function getDailyTodoStats(nowMs) {
  const ts = Number(nowMs) || Date.now();
  const st = loadState();
  reconcileWxDailyTodos(st, ts);
  const t = st.dailyTodos;
  const liveCard = buildWxDailyCard(st, t.day);
  const archive7d = [liveCard].concat((t.archive || []).filter((c) => c && c.date !== liveCard.date)).slice(0, 7);
  return {
    day: t.day,
    items: t.items.slice(),
    todosDone: liveCard.todosDone,
    todosTotal: liveCard.todosTotal,
    carryoverCount: (t.carryoverCandidates || []).length,
    dailyCard: t.dailyCard || null,
    liveCard,
    archive7d
  };
}

// PAW-206 WeChat Mini Program Atmosphere Combinations & 6 Hidden Watercolor Visitors + R1 24 Contextual Lines & 30m Cooldown
const WX_VISITOR_IDS = ["rainbell_frog", "hearth_hedgehog", "foam_otter", "starlight_owl", "dew_bunny", "shiba_finch"];
const WX_VIS_CONTEXTUAL = {
  rainbell_frog: [
    "小帮手收好{flowers}朵花，滴答也把清润轻轻摇进今晚的黄铜雨铃里。",
    "今天先让花篮留白，滴答披着鹅黄雨披，陪你听一阵不赶路的雨。",
    "此刻是{moodLabel}，滴答替窗边的绣球接住细雨，留一小片清凉。",
    "六位老友又围坐窗边，滴答把新收的{flowers}朵花摆好，雨铃多了花香。",
    "滴答轻晃黄铜小铃，把窗边的一滴细雨摇成了问候呢♪",
    "鹅黄雨披鼓起圆圆一角，里面藏着刚收好的暮色呀♡"
  ],
  hearth_hedgehog: [
    "专注攒下{focusMin}分钟，团栗把烤甜栗的暖香轻轻分你一半。",
    "今天的专注与小事都可以留白，团栗坐在炉边陪你过得松软。",
    "此刻是{moodLabel}，团栗拢好莓红围巾，让炉火陪你安静坐一会儿。",
    "六位老友都熟悉这处炉边了，团栗听你说起今日的{focusMin}分钟。",
    "团栗把烤甜栗捧高一点，让香甜的热气先来问候你♡",
    "莓红围巾轻轻晃了晃，它已经选好今晚陪读的位置☆"
  ],
  foam_otter: [
    "旅行留下{stickersCount}枚贴纸，泡泡抱着粉贝壳陪你翻看新故事。",
    "今天没有新的鱼影或贴纸也很好，泡泡把粉贝壳贴近耳边陪你听海呼吸。",
    "此刻是{moodLabel}，泡泡理了理天蓝领巾，让一阵海风停在桌边。",
    "六位老友重聚的午后，泡泡摊开{stickersCount}枚旅行贴纸聊海边小事。",
    "泡泡拍拍圆肚皮，粉色贝壳就在柔软绒毛上轻轻发亮✧",
    "它把小爪搭在胸前，邀请你和午后的海浪一起摇晃♪"
  ],
  starlight_owl: [
    "近七日已有{journalDays}天收进手账，星羽把暖金星灯挪近一点。",
    "今天的手账可以先空着，星羽把星灯调得柔柔的，留白也有温度。",
    "此刻是{moodLabel}，星羽扶正星月睡帽，让暖光陪你守着这一页安静。",
    "图鉴亮着{visitorsCount}/6位老友的灯，星羽翻到今晚这一页。",
    "星羽把小提灯抬高一点，让暖金光刚好落在书页边✧",
    "星月睡帽轻轻歪向一旁，它眨眼送来一枚圆圆月亮☾"
  ],
  dew_bunny: [
    "花语也点亮了{flowerDexCount}种，绒雪捧着暖茶，陪你慢慢回味。",
    "今天的小关怀记录先留白也很好，绒雪捧稳暖瓷茶杯陪你静坐。",
    "此刻是{moodLabel}，绒雪的洋甘菊花环沾着薄雾，暖茶香飘过窗台。",
    "六位老友又来窗边喝茶，绒雪翻开已亮起{flowerDexCount}种的花语标本。",
    "绒雪把暖瓷茶杯捧近一点，让清甜茶香先绕着你坐下♡",
    "两只垂耳随着点头轻轻摇晃，花环也跟着问候晨光✿"
  ],
  shiba_finch: [
    "亲密来到Lv.{loveLv}，暖啾衔来一片郁金香花瓣轻轻放在棋盘旁。",
    "今天棋盘空着也很自在，暖啾把花瓣摆在茶杯旁陪你分享窗边暖意。",
    "此刻是{moodLabel}，暖啾的樱蜜桃丝带轻轻晃动，茶香慢慢散开。",
    "六位老友围着熟悉的茶桌，暖啾又把新花瓣放进你手边的小碟。",
    "暖啾把蜜桃花瓣放在桌边，再用圆圆胸脯轻轻行礼✿",
    "樱花丝带随着小脑袋一晃，像有一阵微风路过窗前♡"
  ]
};

function evaluateHiddenVisitors(ov, nowMs, opts) {
  const ts = Number(nowMs) || Date.now();
  const isPassive = Boolean(opts && opts.passive);
  const st = loadState();
  const v = st.visitors;
  if (!v.lastPassiveAt || typeof v.lastPassiveAt !== "object") v.lastPassiveAt = {};
  if (!v.recent5 || !Array.isArray(v.recent5)) v.recent5 = [];
  if (ov && typeof ov === "object") {
    if ("rain" in ov) v.rain = Math.max(0, Math.min(100, Number(ov.rain) || 0));
    if ("waves" in ov) v.waves = Math.max(0, Math.min(100, Number(ov.waves) || 0));
    if ("fire" in ov) v.fire = Math.max(0, Math.min(100, Number(ov.fire) || 0));
    if ("timeMood" in ov && ["morning", "afternoon", "dusk", "night"].includes(ov.timeMood)) v.timeMood = ov.timeMood;
    if ("flowerId" in ov && typeof ov.flowerId === "string") v.flowerId = ov.flowerId;
  }
  const day = fmtWxDay(ts);
  const focusReady = Boolean(
    (ov && ov.focusActive) ||
    (st.focusTimer && (st.focusTimer.status === "running" || st.focusTimer.status === "paused")) ||
    Number(((st.focusLedger || {}).dailyMinutesByDate || {})[day] || 0) > 0
  );
  const matches = [];
  if (v.rain >= 20 && v.fire >= 20 && v.timeMood === "night" && v.flowerId === "starrose") matches.push("starlight_owl");
  if (v.waves >= 20 && v.fire >= 20 && (v.timeMood === "afternoon" || v.timeMood === "dusk") && v.flowerId === "tulip") matches.push("shiba_finch");
  if (v.rain >= 20 && v.timeMood === "dusk" && v.flowerId === "hydrangea") matches.push("rainbell_frog");
  if (v.fire >= 20 && v.timeMood === "night" && focusReady) matches.push("hearth_hedgehog");
  if (v.waves >= 20 && v.timeMood === "afternoon" && v.flowerId === "lily") matches.push("foam_otter");
  if ((v.rain >= 20 || v.waves >= 20) && v.timeMood === "morning" && v.flowerId === "daisy") matches.push("dew_bunny");
  if (!matches.length) {
    if (!isPassive) v.consecutiveMisses = Math.max(0, Number(v.consecutiveMisses || 0)) + 1;
    saveState(st);
    return { matched: false, visitorId: null, coinsGain: 0, consecutiveMisses: Number(v.consecutiveMisses || 0) };
  }
  v.consecutiveMisses = 0;
  const chosenId = matches.find((id) => !v.unlocked[id]) || matches[0];
  const isNew = !v.unlocked[chosenId];
  if (isNew) v.unlocked[chosenId] = day;
  let coinsGain = 0;
  if (!v.rewardedIds[chosenId]) {
    v.rewardedIds[chosenId] = true;
    coinsGain = 18;
    st.coins += 18;
    addLove(st, 10);
  }
  const lastP = Number(v.lastPassiveAt[chosenId] || 0);
  const passiveBlocked = Boolean(isPassive && !isNew && lastP > 0 && (ts - lastP) < 30 * 60 * 1000);
  if (!passiveBlocked && isPassive) v.lastPassiveAt[chosenId] = ts;
  saveState(st);
  return {
    matched: true,
    visitorId: chosenId,
    isFirstUnlock: isNew,
    passiveCooldownBlocked: passiveBlocked,
    coinsGain,
    unlockedCount: Object.keys(v.unlocked).length
  };
}

function tapHiddenVisitorContextual(vid, nowMs) {
  const ts = Number(nowMs) || Date.now();
  const st = loadState();
  const v = st.visitors;
  if (!v.unlocked || !v.unlocked[vid] || !WX_VIS_CONTEXTUAL[vid]) return null;
  if (!Array.isArray(v.recent5)) v.recent5 = [];
  const day = fmtWxDay(ts);
  const moodMap = { morning: "清晨", afternoon: "午后", dusk: "黄昏", night: "星夜" };
  const ctx = {
    moodLabel: moodMap[v.timeMood] || "窗边",
    flowers: Number((st.gardenHelper && st.gardenHelper.todayHarvestedFlowers) || 0),
    focusMin: Number(((st.focusLedger || {}).dailyMinutesByDate || {})[day] || 0),
    stickersCount: (st.unlockedStickers || []).length,
    journalDays: ((st.dailyTodos && st.dailyTodos.archive) || []).length || 1,
    visitorsCount: Object.keys(v.unlocked).length,
    flowerDexCount: Object.keys(st.flowersUnlocked || {}).length || 1,
    loveLv: Math.max(1, Number(st.loveLv || 1))
  };
  const pool = WX_VIS_CONTEXTUAL[vid].map((tpl) => tpl.replace(/\{([a-zA-Z0-9_]+)\}/g, (_, k) => String(ctx[k] !== undefined ? ctx[k] : "")));
  const chosen = pool.find((ln) => !v.recent5.includes(ln)) || pool[0];
  v.recent5.push(chosen);
  while (v.recent5.length > 5) v.recent5.shift();
  saveState(st);
  return { visitorId: vid, line: chosen };
}

function getVisitorsStats() {
  const st = loadState();
  return Object.assign({}, st.visitors, {
    unlockedCount: Object.keys((st.visitors && st.visitors.unlocked) || {}).length,
    totalCount: WX_VISITOR_IDS.length
  });
}

// PAW-215 WeChat Mini Program Quiet Companion Workstation (One-Handed Edge Dock, Touch Hotzone Avoidance, <=8 No-Park Zones, 3 Tiers & 12 Silent Micro-Actions)
const WX_MICRO_ACTIONS_12 = [
  "gentle_blink", "head_tilt_listen", "soft_tail_sway", "warm_tea_steam",
  "mini_stretch", "chin_rest", "ear_tip_twitch", "cozy_doze",
  "window_gaze", "page_turn", "hug_cushion", "paw_wave"
];

function setQuietDeskPref(patch) {
  const st = loadState();
  const q = st.quietDesk;
  if (patch && typeof patch === "object") {
    if (["right_thumb", "left_thumb", "bottom_peek"].includes(patch.dockMode)) q.dockMode = patch.dockMode;
    if (["silent_still", "gentle_micro", "lively"].includes(patch.intensityTier)) q.intensityTier = patch.intensityTier;
    if ("touchAvoidanceOn" in patch) q.touchAvoidanceOn = Boolean(patch.touchAvoidanceOn);
    if ("ghostPassthrough" in patch) q.ghostPassthrough = Boolean(patch.ghostPassthrough);
    if (Array.isArray(patch.noParkZones)) q.noParkZones = patch.noParkZones.slice(0, 8);
  }
  saveState(st);
  return Object.assign({}, q);
}

function triggerQuietMicroAction(explicitId) {
  const st = loadState();
  const q = st.quietDesk;
  if (!explicitId && q.intensityTier === "silent_still") return null;
  const nxt = WX_MICRO_ACTIONS_12.includes(explicitId)
    ? explicitId
    : WX_MICRO_ACTIONS_12[(WX_MICRO_ACTIONS_12.indexOf(q.activeMicroId) + 1) % WX_MICRO_ACTIONS_12.length];
  q.activeMicroId = nxt;
  saveState(st);
  return { id: nxt, totalActions: WX_MICRO_ACTIONS_12.length };
}

function resetQuietDeskDefaults() {
  const st = loadState();
  st.quietDesk = {
    dockMode: "right_thumb",
    intensityTier: "gentle_micro",
    touchAvoidanceOn: true,
    ghostPassthrough: false,
    activeMicroId: "gentle_blink",
    noParkZones: []
  };
  saveState(st);
  return Object.assign({}, st.quietDesk);
}

function getQuietDeskStats() {
  const st = loadState();
  return Object.assign({}, st.quietDesk, {
    microActionsTotal: WX_MICRO_ACTIONS_12.length,
    silentZeroDisturbance: st.quietDesk.intensityTier === "silent_still"
  });
}

// PAW-213 WeChat Mini Program 180-Day Old-Friend Memory Book & Cross-Day Whispers (8 Categories, 14d Cooldown, 0 Todo-Text Read)
const WX_MEM_CATS = ["first_meet", "focus_milestone", "gentle_care", "garden_harvest", "aquarium_fish", "minigame_highlight", "visitor_reunion", "dress_companion_pref"];
function wxEpochDay(ms) {
  const d = new Date(Number(ms) || Date.now());
  return Math.floor(Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()) / 86400000);
}
function recordSharedMemory(cat, rawDetail, nowMs, opts) {
  if (!WX_MEM_CATS.includes(cat)) return null;
  const ts = Number(nowMs) || Date.now();
  const st = loadState();
  const mb = st.memoryBook;
  let detail = String(rawDetail || "").trim().slice(0, 90);
  ((st.dailyTodos && st.dailyTodos.items) || []).forEach((it) => {
    if (it && it.text && it.text.length >= 2 && detail.includes(it.text)) {
      detail = detail.split(it.text).join("安静专注时光");
    }
  });
  if (!detail) return null;
  const ep = wxEpochDay(ts);
  mb.seq = Number(mb.seq || 0) + 1;
  const entry = {
    id: "wxmem_" + ep + "_" + mb.seq,
    cat,
    date: fmtWxDay(ts),
    epochDay: ep,
    ts,
    charId: st.charId || "whale",
    detail,
    starred: Boolean(opts && opts.starred),
    isFirstOfCat: !mb.entries.some((e) => e.cat === cat)
  };
  mb.entries.unshift(entry);
  mb.entries = mb.entries.filter((e) => e.starred || (ep - e.epochDay) <= 180);
  saveState(st);
  return entry;
}
function triggerProactiveMemoryWhisper(nowMs) {
  const ts = Number(nowMs) || Date.now();
  const st = loadState();
  if (st.focusTimer && (st.focusTimer.status === "running" || st.focusTimer.status === "paused")) {
    return { shown: false, reason: "focus_active" };
  }
  if (st.quietDesk && st.quietDesk.intensityTier === "silent_still") {
    return { shown: false, reason: "quiet_mode" };
  }
  const mb = st.memoryBook;
  const curDay = fmtWxDay(ts);
  const curEp = wxEpochDay(ts);
  if (mb.lastProactiveWhisperDay === curDay) {
    return { shown: false, reason: "daily_limit_1", todayWhisper: mb.todayWhisper };
  }
  mb.entries = mb.entries.filter((e) => e.starred || (curEp - e.epochDay) <= 180);
  const cand = mb.entries.find((e) => (curEp - e.epochDay) >= 1 && (mb.lastCitedByMemId[e.id] === undefined || (curEp - mb.lastCitedByMemId[e.id]) >= 14));
  if (!cand) return { shown: false, reason: "no_eligible_prior_memory" };
  mb.lastCitedByMemId[cand.id] = curEp;
  mb.lastProactiveWhisperDay = curDay;
  mb.todayWhisper = {
    memId: cand.id,
    cat: cand.cat,
    date: cand.date,
    detail: cand.detail,
    text: "💌 还记得 " + cand.date + " 那天我们" + cand.detail + "吗？这份温暖一直留在老友记忆簿里呢。"
  };
  saveState(st);
  return { shown: true, whisper: mb.todayWhisper };
}
function toggleStarMemory(memId) {
  const st = loadState();
  const hit = st.memoryBook.entries.find((e) => e.id === memId);
  if (!hit) return null;
  hit.starred = !hit.starred;
  saveState(st);
  return { id: hit.id, starred: hit.starred };
}
function forgetMemoryEntry(memId) {
  const st = loadState();
  const mb = st.memoryBook;
  mb.entries = mb.entries.filter((e) => e.id !== memId);
  delete mb.lastCitedByMemId[memId];
  if (mb.todayWhisper && mb.todayWhisper.memId === memId) mb.todayWhisper = null;
  saveState(st);
  return { remainingCount: mb.entries.length };
}
function clearAllMemories() {
  const st = loadState();
  st.memoryBook = { seq: 0, readTodoTextAllowed: false, lastProactiveWhisperDay: "", lastCitedByMemId: {}, todayWhisper: null, entries: [] };
  saveState(st);
  return { remainingCount: 0 };
}
function getMemoryBookStats(nowMs) {
  const ts = Number(nowMs) || Date.now();
  const st = loadState();
  const curEp = wxEpochDay(ts);
  const entries = (st.memoryBook.entries || []).filter((e) => e.starred || (curEp - e.epochDay) <= 180);
  return {
    totalEntries: entries.length,
    starredCount: entries.filter((e) => e.starred).length,
    readTodoTextAllowed: false,
    todayWhisper: st.memoryBook.todayWhisper || null,
    entries: entries.slice(0, 20)
  };
}

const WX_PW_SWATCHES = [{"id": "fab_paw_doudizhu_1", "sourceType": "minigame", "sourceId": "paw_doudizhu", "sourceTitle": "萌爪粮仓·经典斗地主", "name": "春芽粮仓格", "season": "spring"}, {"id": "fab_paw_doudizhu_2", "sourceType": "minigame", "sourceId": "paw_doudizhu", "sourceTitle": "萌爪粮仓·经典斗地主", "name": "夏风爪印浪", "season": "summer"}, {"id": "fab_paw_doudizhu_3", "sourceType": "minigame", "sourceId": "paw_doudizhu", "sourceTitle": "萌爪粮仓·经典斗地主", "name": "秋仓橡果纹", "season": "autumn"}, {"id": "fab_paw_doudizhu_4", "sourceType": "minigame", "sourceId": "paw_doudizhu", "sourceTitle": "萌爪粮仓·经典斗地主", "name": "冬灯守仓菱", "season": "winter"}, {"id": "fab_paw_study_sudoku_1", "sourceType": "minigame", "sourceId": "paw_study_sudoku", "sourceTitle": "萌爪书房·六九数独", "name": "春窗数格花", "season": "spring"}, {"id": "fab_paw_study_sudoku_2", "sourceType": "minigame", "sourceId": "paw_study_sudoku", "sourceTitle": "萌爪书房·六九数独", "name": "夏叶九宫格", "season": "summer"}, {"id": "fab_paw_study_sudoku_3", "sourceType": "minigame", "sourceId": "paw_study_sudoku", "sourceTitle": "萌爪书房·六九数独", "name": "秋茶书页线", "season": "autumn"}, {"id": "fab_paw_study_sudoku_4", "sourceType": "minigame", "sourceId": "paw_study_sudoku", "sourceTitle": "萌爪书房·六九数独", "name": "冬星数独绣", "season": "winter"}, {"id": "fab_paw_cat_jam_1", "sourceType": "minigame", "sourceId": "paw_cat_jam", "sourceTitle": "萌爪巷口·猫车华容道", "name": "春巷爪印径", "season": "spring"}, {"id": "fab_paw_cat_jam_2", "sourceType": "minigame", "sourceId": "paw_cat_jam", "sourceTitle": "萌爪巷口·猫车华容道", "name": "夏潮猫车道", "season": "summer"}, {"id": "fab_paw_cat_jam_3", "sourceType": "minigame", "sourceId": "paw_cat_jam", "sourceTitle": "萌爪巷口·猫车华容道", "name": "秋叶错车菱", "season": "autumn"}, {"id": "fab_paw_cat_jam_4", "sourceType": "minigame", "sourceId": "paw_cat_jam", "sourceTitle": "萌爪巷口·猫车华容道", "name": "冬灯归车线", "season": "winter"}, {"id": "fab_paw_bamboo_gomoku_1", "sourceType": "minigame", "sourceId": "paw_bamboo_gomoku", "sourceTitle": "萌爪竹庭·五子棋", "name": "春竹落子格", "season": "spring"}, {"id": "fab_paw_bamboo_gomoku_2", "sourceType": "minigame", "sourceId": "paw_bamboo_gomoku", "sourceTitle": "萌爪竹庭·五子棋", "name": "夏茶连珠点", "season": "summer"}, {"id": "fab_paw_bamboo_gomoku_3", "sourceType": "minigame", "sourceId": "paw_bamboo_gomoku", "sourceTitle": "萌爪竹庭·五子棋", "name": "秋庭橡果绣", "season": "autumn"}, {"id": "fab_paw_bamboo_gomoku_4", "sourceType": "minigame", "sourceId": "paw_bamboo_gomoku", "sourceTitle": "萌爪竹庭·五子棋", "name": "冬雪棋盘菱", "season": "winter"}, {"id": "fab_paw_meadow_mines_1", "sourceType": "minigame", "sourceId": "paw_meadow_mines", "sourceTitle": "萌爪草甸·扫雷寻花", "name": "春甸寻花绽", "season": "spring"}, {"id": "fab_paw_meadow_mines_2", "sourceType": "minigame", "sourceId": "paw_meadow_mines", "sourceTitle": "萌爪草甸·扫雷寻花", "name": "夏草探路格", "season": "summer"}, {"id": "fab_paw_meadow_mines_3", "sourceType": "minigame", "sourceId": "paw_meadow_mines", "sourceTitle": "萌爪草甸·扫雷寻花", "name": "秋莓寻径点", "season": "autumn"}, {"id": "fab_paw_meadow_mines_4", "sourceType": "minigame", "sourceId": "paw_meadow_mines", "sourceTitle": "萌爪草甸·扫雷寻花", "name": "冬星花甸绣", "season": "winter"}, {"id": "fab_paw_hunan_paodekuai_1", "sourceType": "minigame", "sourceId": "paw_hunan_paodekuai", "sourceTitle": "萌爪湘味·十六张跑得快", "name": "春湘爪步格", "season": "spring"}, {"id": "fab_paw_hunan_paodekuai_2", "sourceType": "minigame", "sourceId": "paw_hunan_paodekuai", "sourceTitle": "萌爪湘味·十六张跑得快", "name": "夏湘快步浪", "season": "summer"}, {"id": "fab_paw_hunan_paodekuai_3", "sourceType": "minigame", "sourceId": "paw_hunan_paodekuai", "sourceTitle": "萌爪湘味·十六张跑得快", "name": "秋茶十六线", "season": "autumn"}, {"id": "fab_paw_hunan_paodekuai_4", "sourceType": "minigame", "sourceId": "paw_hunan_paodekuai", "sourceTitle": "萌爪湘味·十六张跑得快", "name": "冬灯跑牌菱", "season": "winter"}, {"id": "fab_paw_fruit_merge_1", "sourceType": "minigame", "sourceId": "paw_fruit_merge", "sourceTitle": "萌爪果园·六十步合果", "name": "春花合果枝", "season": "spring"}, {"id": "fab_paw_fruit_merge_2", "sourceType": "minigame", "sourceId": "paw_fruit_merge", "sourceTitle": "萌爪果园·六十步合果", "name": "夏莓合果点", "season": "summer"}, {"id": "fab_paw_fruit_merge_3", "sourceType": "minigame", "sourceId": "paw_fruit_merge", "sourceTitle": "萌爪果园·六十步合果", "name": "秋叶六十格", "season": "autumn"}, {"id": "fab_paw_fruit_merge_4", "sourceType": "minigame", "sourceId": "paw_fruit_merge", "sourceTitle": "萌爪果园·六十步合果", "name": "冬雪果枝绣", "season": "winter"}, {"id": "fab_paw_pastry_link_1", "sourceType": "minigame", "sourceId": "paw_pastry_link", "sourceTitle": "萌爪点心铺·午后连连看", "name": "春花双糕绽", "season": "spring"}, {"id": "fab_paw_pastry_link_2", "sourceType": "minigame", "sourceId": "paw_pastry_link", "sourceTitle": "萌爪点心铺·午后连连看", "name": "夏茶连点浪", "season": "summer"}, {"id": "fab_paw_pastry_link_3", "sourceType": "minigame", "sourceId": "paw_pastry_link", "sourceTitle": "萌爪点心铺·午后连连看", "name": "秋莓夹心菱", "season": "autumn"}, {"id": "fab_paw_pastry_link_4", "sourceType": "minigame", "sourceId": "paw_pastry_link", "sourceTitle": "萌爪点心铺·午后连连看", "name": "冬暖双心线", "season": "winter"}, {"id": "fab_paw_daily_puzzle_1", "sourceType": "minigame", "sourceId": "paw_daily_puzzle", "sourceTitle": "每日一分钟·萌爪残局", "name": "春爪解局格", "season": "spring"}, {"id": "fab_paw_daily_puzzle_2", "sourceType": "minigame", "sourceId": "paw_daily_puzzle", "sourceTitle": "每日一分钟·萌爪残局", "name": "夏贝片刻浪", "season": "summer"}, {"id": "fab_paw_daily_puzzle_3", "sourceType": "minigame", "sourceId": "paw_daily_puzzle", "sourceTitle": "每日一分钟·萌爪残局", "name": "秋叶残局绣", "season": "autumn"}, {"id": "fab_paw_daily_puzzle_4", "sourceType": "minigame", "sourceId": "paw_daily_puzzle", "sourceTitle": "每日一分钟·萌爪残局", "name": "冬星一分钟", "season": "winter"}, {"id": "fab_paw_northeast_hongshi_1", "sourceType": "minigame", "sourceId": "paw_northeast_hongshi", "sourceTitle": "萌爪东北红十·亮牌找朋友", "name": "春桃红十相逢", "season": "spring"}, {"id": "fab_paw_northeast_hongshi_2", "sourceType": "minigame", "sourceId": "paw_northeast_hongshi", "sourceTitle": "萌爪东北红十·亮牌找朋友", "name": "夏野同心亮牌", "season": "summer"}, {"id": "fab_paw_northeast_hongshi_3", "sourceType": "minigame", "sourceId": "paw_northeast_hongshi", "sourceTitle": "萌爪东北红十·亮牌找朋友", "name": "秋穗爪印结伴", "season": "autumn"}, {"id": "fab_paw_northeast_hongshi_4", "sourceType": "minigame", "sourceId": "paw_northeast_hongshi", "sourceTitle": "萌爪东北红十·亮牌找朋友", "name": "冬灯红十暖友", "season": "winter"}, {"id": "fab_paw_shell_post_1", "sourceType": "minigame", "sourceId": "paw_shell_post", "sourceTitle": "月光贝壳邮局", "name": "春汐贝笺初寄", "season": "spring"}, {"id": "fab_paw_shell_post_2", "sourceType": "minigame", "sourceId": "paw_shell_post", "sourceTitle": "月光贝壳邮局", "name": "夏潮月邮轻漾", "season": "summer"}, {"id": "fab_paw_shell_post_3", "sourceType": "minigame", "sourceId": "paw_shell_post", "sourceTitle": "月光贝壳邮局", "name": "秋星邮路拾光", "season": "autumn"}, {"id": "fab_paw_shell_post_4", "sourceType": "minigame", "sourceId": "paw_shell_post", "sourceTitle": "月光贝壳邮局", "name": "冬雪贝函安眠", "season": "winter"}, {"id": "fab_paw_cloud_hop_1", "sourceType": "minigame", "sourceId": "paw_cloud_hop", "sourceTitle": "云端星光跳跳岛", "name": "春云花岛轻跃", "season": "spring"}, {"id": "fab_paw_cloud_hop_2", "sourceType": "minigame", "sourceId": "paw_cloud_hop", "sourceTitle": "云端星光跳跳岛", "name": "夏夜星阶漫跳", "season": "summer"}, {"id": "fab_paw_cloud_hop_3", "sourceType": "minigame", "sourceId": "paw_cloud_hop", "sourceTitle": "云端星光跳跳岛", "name": "秋叶浮岛小憩", "season": "autumn"}, {"id": "fab_paw_cloud_hop_4", "sourceType": "minigame", "sourceId": "paw_cloud_hop", "sourceTitle": "云端星光跳跳岛", "name": "冬绒云爪踏雪", "season": "winter"}, {"id": "fab_paw_garden_tea_1", "sourceType": "minigame", "sourceId": "paw_garden_tea", "sourceTitle": "花园午后·双杯花果茶", "name": "春樱双杯轻语", "season": "spring"}, {"id": "fab_paw_garden_tea_2", "sourceType": "minigame", "sourceId": "paw_garden_tea", "sourceTitle": "花园午后·双杯花果茶", "name": "夏莓茶庭微凉", "season": "summer"}, {"id": "fab_paw_garden_tea_3", "sourceType": "minigame", "sourceId": "paw_garden_tea", "sourceTitle": "花园午后·双杯花果茶", "name": "秋叶暖盏相依", "season": "autumn"}, {"id": "fab_paw_garden_tea_4", "sourceType": "minigame", "sourceId": "paw_garden_tea", "sourceTitle": "花园午后·双杯花果茶", "name": "冬窗雪茶慢暖", "season": "winter"}, {"id": "fab_paw_reversi_1", "sourceType": "minigame", "sourceId": "paw_reversi", "sourceTitle": "萌爪森林·翻转棋", "name": "春芽翻叶棋语", "season": "spring"}, {"id": "fab_paw_reversi_2", "sourceType": "minigame", "sourceId": "paw_reversi", "sourceTitle": "萌爪森林·翻转棋", "name": "夏荫双爪落子", "season": "summer"}, {"id": "fab_paw_reversi_3", "sourceType": "minigame", "sourceId": "paw_reversi", "sourceTitle": "萌爪森林·翻转棋", "name": "秋实棋林拾趣", "season": "autumn"}, {"id": "fab_paw_reversi_4", "sourceType": "minigame", "sourceId": "paw_reversi", "sourceTitle": "萌爪森林·翻转棋", "name": "冬星棋径归巢", "season": "winter"}, {"id": "fab_paw_solitaire_1", "sourceType": "minigame", "sourceId": "paw_solitaire", "sourceTitle": "四季花园·花果纸牌接龙", "name": "春花牌径初绽", "season": "spring"}, {"id": "fab_paw_solitaire_2", "sourceType": "minigame", "sourceId": "paw_solitaire", "sourceTitle": "四季花园·花果纸牌接龙", "name": "夏莓纸叶成行", "season": "summer"}, {"id": "fab_paw_solitaire_3", "sourceType": "minigame", "sourceId": "paw_solitaire", "sourceTitle": "四季花园·花果纸牌接龙", "name": "秋叶叠牌成诗", "season": "autumn"}, {"id": "fab_paw_solitaire_4", "sourceType": "minigame", "sourceId": "paw_solitaire", "sourceTitle": "四季花园·花果纸牌接龙", "name": "冬雪牌园静候", "season": "winter"}, {"id": "fab_paw_color_cards_1", "sourceType": "minigame", "sourceId": "paw_color_cards", "sourceTitle": "小窝茶会·彩爪接龙牌", "name": "春爪彩牌相邀", "season": "spring"}, {"id": "fab_paw_color_cards_2", "sourceType": "minigame", "sourceId": "paw_color_cards", "sourceTitle": "小窝茶会·彩爪接龙牌", "name": "夏盏彩序微风", "season": "summer"}, {"id": "fab_paw_color_cards_3", "sourceType": "minigame", "sourceId": "paw_color_cards", "sourceTitle": "小窝茶会·彩爪接龙牌", "name": "秋心接彩入窝", "season": "autumn"}, {"id": "fab_paw_color_cards_4", "sourceType": "minigame", "sourceId": "paw_color_cards", "sourceTitle": "小窝茶会·彩爪接龙牌", "name": "冬灯茶牌暖聚", "season": "winter"}, {"id": "fab_paw_sichuan_mahjong_1", "sourceType": "minigame", "sourceId": "paw_sichuan_mahjong", "sourceTitle": "萌爪川麻·血战血流", "name": "春竹花牌轻叙", "season": "spring"}, {"id": "fab_paw_sichuan_mahjong_2", "sourceType": "minigame", "sourceId": "paw_sichuan_mahjong", "sourceTitle": "萌爪川麻·血战血流", "name": "夏江牌浪清和", "season": "summer"}, {"id": "fab_paw_sichuan_mahjong_3", "sourceType": "minigame", "sourceId": "paw_sichuan_mahjong", "sourceTitle": "萌爪川麻·血战血流", "name": "秋巷茶牌慢聚", "season": "autumn"}, {"id": "fab_paw_sichuan_mahjong_4", "sourceType": "minigame", "sourceId": "paw_sichuan_mahjong", "sourceTitle": "萌爪川麻·血战血流", "name": "冬炉爪牌守暖", "season": "winter"}, {"id": "fab_paw_shanxi_koudian_1", "sourceType": "minigame", "sourceId": "paw_shanxi_koudian", "sourceTitle": "晋韵萌爪·山西硬扣点", "name": "春杏晋院点芳", "season": "spring"}, {"id": "fab_paw_shanxi_koudian_2", "sourceType": "minigame", "sourceId": "paw_shanxi_koudian", "sourceTitle": "晋韵萌爪·山西硬扣点", "name": "夏槐窗格数点", "season": "summer"}, {"id": "fab_paw_shanxi_koudian_3", "sourceType": "minigame", "sourceId": "paw_shanxi_koudian", "sourceTitle": "晋韵萌爪·山西硬扣点", "name": "秋灯晋巷扣月", "season": "autumn"}, {"id": "fab_paw_shanxi_koudian_4", "sourceType": "minigame", "sourceId": "paw_shanxi_koudian", "sourceTitle": "晋韵萌爪·山西硬扣点", "name": "冬雪爪点归院", "season": "winter"}, {"id": "fab_focus_timer_1", "sourceType": "daily", "sourceId": "focus_timer", "sourceTitle": "喵伴专注钟", "name": "春窗爪影", "season": "spring"}, {"id": "fab_focus_timer_2", "sourceType": "daily", "sourceId": "focus_timer", "sourceTitle": "喵伴专注钟", "name": "夏潮静读", "season": "summer"}, {"id": "fab_focus_timer_3", "sourceType": "daily", "sourceId": "focus_timer", "sourceTitle": "喵伴专注钟", "name": "秋茶慢针", "season": "autumn"}, {"id": "fab_focus_timer_4", "sourceType": "daily", "sourceId": "focus_timer", "sourceTitle": "喵伴专注钟", "name": "冬夜星绗", "season": "winter"}, {"id": "fab_focus_timer_5", "sourceType": "daily", "sourceId": "focus_timer", "sourceTitle": "喵伴专注钟", "name": "花间缓息", "season": "spring"}, {"id": "fab_care_reminder_1", "sourceType": "daily", "sourceId": "care_reminder", "sourceTitle": "温柔喝水护眼关怀", "name": "清夏茶露", "season": "summer"}, {"id": "fab_care_reminder_2", "sourceType": "daily", "sourceId": "care_reminder", "sourceTitle": "温柔喝水护眼关怀", "name": "秋叶远眺", "season": "autumn"}, {"id": "fab_care_reminder_3", "sourceType": "daily", "sourceId": "care_reminder", "sourceTitle": "温柔喝水护眼关怀", "name": "雪窗暖盏", "season": "winter"}, {"id": "fab_care_reminder_4", "sourceType": "daily", "sourceId": "care_reminder", "sourceTitle": "温柔喝水护眼关怀", "name": "春心柔格", "season": "spring"}, {"id": "fab_care_reminder_5", "sourceType": "daily", "sourceId": "care_reminder", "sourceTitle": "温柔喝水护眼关怀", "name": "贝湾润目", "season": "summer"}, {"id": "fab_garden_helper_1", "sourceType": "daily", "sourceId": "garden_helper", "sourceTitle": "后花园与离线小帮手", "name": "橡果秋眠", "season": "autumn"}, {"id": "fab_garden_helper_2", "sourceType": "daily", "sourceId": "garden_helper", "sourceTitle": "后花园与离线小帮手", "name": "冬圃小灯", "season": "winter"}, {"id": "fab_garden_helper_3", "sourceType": "daily", "sourceId": "garden_helper", "sourceTitle": "后花园与离线小帮手", "name": "春圃花信", "season": "spring"}, {"id": "fab_garden_helper_4", "sourceType": "daily", "sourceId": "garden_helper", "sourceTitle": "后花园与离线小帮手", "name": "夏叶轻织", "season": "summer"}, {"id": "fab_garden_helper_5", "sourceType": "daily", "sourceId": "garden_helper", "sourceTitle": "后花园与离线小帮手", "name": "莓枝暮秋", "season": "autumn"}, {"id": "fab_daily_summary_1", "sourceType": "daily", "sourceId": "daily_summary", "sourceTitle": "喵爪治愈日结手账", "name": "雪页微星", "season": "winter"}, {"id": "fab_daily_summary_2", "sourceType": "daily", "sourceId": "daily_summary", "sourceTitle": "喵爪治愈日结手账", "name": "春页爪印", "season": "spring"}, {"id": "fab_daily_summary_3", "sourceType": "daily", "sourceId": "daily_summary", "sourceTitle": "喵爪治愈日结手账", "name": "夏笺潮声", "season": "summer"}, {"id": "fab_daily_summary_4", "sourceType": "daily", "sourceId": "daily_summary", "sourceTitle": "喵爪治愈日结手账", "name": "秋笺心暖", "season": "autumn"}, {"id": "fab_daily_summary_5", "sourceType": "daily", "sourceId": "daily_summary", "sourceTitle": "喵爪治愈日结手账", "name": "冬灯缝晚", "season": "winter"}, {"id": "fab_bond_aquarium_memory_1", "sourceType": "daily", "sourceId": "bond_aquarium_memory", "sourceTitle": "老友记忆与生态鱼缸陪伴", "name": "春水旧友", "season": "spring"}, {"id": "fab_bond_aquarium_memory_2", "sourceType": "daily", "sourceId": "bond_aquarium_memory", "sourceTitle": "老友记忆与生态鱼缸陪伴", "name": "夏湾贝梦", "season": "summer"}, {"id": "fab_bond_aquarium_memory_3", "sourceType": "daily", "sourceId": "bond_aquarium_memory", "sourceTitle": "老友记忆与生态鱼缸陪伴", "name": "秋水叶舟", "season": "autumn"}, {"id": "fab_bond_aquarium_memory_4", "sourceType": "daily", "sourceId": "bond_aquarium_memory", "sourceTitle": "老友记忆与生态鱼缸陪伴", "name": "冬澜雪忆", "season": "winter"}];
const WX_PW_TEMPLATES = [{"id": "quilt_tpl_01", "season": "spring", "name": "樱风桌旗", "displayTarget": "nest_tea_table"}, {"id": "quilt_tpl_02", "season": "spring", "name": "春雨茶杯垫", "displayTarget": "nest_tea_table"}, {"id": "quilt_tpl_03", "season": "spring", "name": "新芽窗边挂幅", "displayTarget": "nest_wall"}, {"id": "quilt_tpl_04", "season": "summer", "name": "荷塘茶席垫", "displayTarget": "nest_tea_table"}, {"id": "quilt_tpl_05", "season": "summer", "name": "潮汐贝壳风帘", "displayTarget": "nest_wall"}, {"id": "quilt_tpl_06", "season": "summer", "name": "星夏野餐方巾", "displayTarget": "nest_tea_table"}, {"id": "quilt_tpl_07", "season": "autumn", "name": "枫叶软抱枕", "displayTarget": "nest_wall"}, {"id": "quilt_tpl_08", "season": "autumn", "name": "金桂书衣卷", "displayTarget": "nest_tea_table"}, {"id": "quilt_tpl_09", "season": "autumn", "name": "暖秋粮仓壁挂", "displayTarget": "nest_wall"}, {"id": "quilt_tpl_10", "season": "winter", "name": "雪夜壁炉挂毯", "displayTarget": "nest_wall"}, {"id": "quilt_tpl_11", "season": "winter", "name": "绒雪暖膝毯", "displayTarget": "nest_tea_table"}, {"id": "quilt_tpl_12", "season": "winter", "name": "星愿迎春织幅", "displayTarget": "nest_wall"}];
const WX_PW_CO_ACTIONS = [{"id": "whale_thread", "charId": "whale", "title": "汐汐轻递彩线"}, {"id": "cat_knead", "charId": "cat", "title": "奶橘踩奶抚角"}, {"id": "fox_star_patch", "charId": "fox", "title": "雪团轻缀星芒"}, {"id": "trio_cheer", "charId": "all", "title": "三萌围坐装订"}];
const WX_PW_DAILY_CAP = 3;

function grantPatchworkSwatchInState(st, sourceId, summary, dayStr, nonce) {
  const pw = st.patchwork;
  const n = String(nonce || "").trim();
  if (n) {
    if (pw.settledNonces.includes(n)) return { granted: false, deduplicated: true };
    pw.settledNonces.push(n);
    if (pw.settledNonces.length > 300) pw.settledNonces.shift();
  }
  const pool = WX_PW_SWATCHES.filter((s) => s.sourceId === sourceId);
  if (!pool.length) return { granted: false, reason: "unknown_source" };
  const d = dayStr || todayLabel();
  if (!pw.dailySourceCounts[d]) pw.dailySourceCounts[d] = {};
  const used = Number(pw.dailySourceCounts[d][sourceId] || 0);
  if (used >= WX_PW_DAILY_CAP) return { granted: false, reason: "daily_cap" };
  const chosen = pool.find((s) => !pw.unlockedSwatches[s.id]) || pool[used % pool.length];
  pw.dailySourceCounts[d][sourceId] = used + 1;
  pw.unlockedSwatches[chosen.id] = {
    day: d,
    sourceId: chosen.sourceId,
    sourceTitle: chosen.sourceTitle,
    summary: String(summary || chosen.name).slice(0, 60),
    count: Number((pw.unlockedSwatches[chosen.id] && pw.unlockedSwatches[chosen.id].count) || 0) + 1
  };
  return { granted: true, swatchId: chosen.id, sourceId: chosen.sourceId, day: d };
}

function grantPatchworkSwatch(sourceId, summary, dayOverride, nonce) {
  const st = loadState();
  const res = grantPatchworkSwatchInState(st, sourceId, summary, dayOverride || todayLabel(), nonce);
  saveState(st);
  return res;
}

function placePatchworkCell(row, col, swatchId, rotationDeg) {
  const st = loadState();
  const pw = st.patchwork;
  const sw = WX_PW_SWATCHES.find((s) => s.id === swatchId) || WX_PW_SWATCHES[0];
  pw.undoStack.push(JSON.parse(JSON.stringify(pw.placements)));
  const r = Math.max(0, Math.min(2, Number(row) || 0));
  const c = Math.max(0, Math.min(3, Number(col) || 0));
  const rot = (((Math.round((Number(rotationDeg) || 0) / 90) * 90) % 360) + 360) % 360;
  const rec = pw.unlockedSwatches[sw.id] || { day: todayLabel(), summary: sw.name };
  const item = { row: r, col: c, swatchId: sw.id, rotationDeg: rot, acquiredDay: rec.day, sourceId: sw.sourceId, sourceTitle: sw.sourceTitle, summary: rec.summary };
  pw.placements = pw.placements.filter((p) => !(p.row === r && p.col === c)).concat([item]);
  saveState(st);
  return item;
}

function rotatePatchworkCell(row, col, deltaDeg) {
  const st = loadState();
  const pw = st.patchwork;
  const hit = pw.placements.find((p) => p.row === row && p.col === col);
  if (!hit) return null;
  pw.undoStack.push(JSON.parse(JSON.stringify(pw.placements)));
  hit.rotationDeg = (((hit.rotationDeg + (Number(deltaDeg) || 90)) % 360) + 360) % 360;
  saveState(st);
  return hit;
}

function movePatchworkCell(r1, c1, r2, c2) {
  const st = loadState();
  const pw = st.patchwork;
  const src = pw.placements.find((p) => p.row === r1 && p.col === c1);
  if (!src) return null;
  pw.undoStack.push(JSON.parse(JSON.stringify(pw.placements)));
  const dst = pw.placements.find((p) => p.row === r2 && p.col === c2);
  src.row = r2; src.col = c2;
  if (dst) { dst.row = r1; dst.col = c1; }
  saveState(st);
  return { moved: true };
}

function undoPatchworkEdit() {
  const st = loadState();
  const pw = st.patchwork;
  if (!pw.undoStack.length) return { undone: false };
  pw.placements = pw.undoStack.pop();
  saveState(st);
  return { undone: true, placementsCount: pw.placements.length };
}

function saveAndHangPatchwork(title, templateId, coActionId) {
  const st = loadState();
  const pw = st.patchwork;
  const tp = WX_PW_TEMPLATES.find((t) => t.id === (templateId || pw.activeTemplateId)) || WX_PW_TEMPLATES[0];
  const ca = WX_PW_CO_ACTIONS.find((a) => a.id === (coActionId || pw.coActionId)) || WX_PW_CO_ACTIONS[0];
  pw.seq = Number(pw.seq || 1) + 1;
  const wid = "wx_quilt_" + pw.seq;
  const work = {
    id: wid,
    title: String(title || tp.name).slice(0, 24),
    templateId: tp.id,
    coActionId: ca.id,
    createdDay: todayLabel(),
    boundInCodex: true,
    placements: JSON.parse(JSON.stringify(pw.placements))
  };
  pw.savedWorks.unshift(work);
  pw.nestHungWorkId = wid;
  saveState(st);
  return work;
}

function getPatchworkStats() {
  const st = loadState();
  const pw = st.patchwork;
  return {
    swatchesTotal: WX_PW_SWATCHES.length,
    templatesTotal: WX_PW_TEMPLATES.length,
    coActionsTotal: WX_PW_CO_ACTIONS.length,
    unlockedCount: Object.keys(pw.unlockedSwatches || {}).length,
    savedWorksCount: (pw.savedWorks || []).length,
    nestHungWorkId: pw.nestHungWorkId || "",
    dailyCap: WX_PW_DAILY_CAP
  };
}

function resetCacheForTest() {
  cachedState = null;
}

module.exports = {
  PRIMARY_KEY,
  BACKUP_KEY,
  SAFETY_CAPS,
  todayLabel,
  loadState,
  saveState,
  addLove,
  unlockSticker,
  settleMinigameResult,
  settleFocusSession,
  getFocusStats,
  reconcileCareReminders,
  setCarePreference,
  completeCareReminder,
  snoozeCareReminder,
  enableCareTodayDnd,
  getCareStats,
  computeOfflineGardenYield,
  assignGardenHelper,
  pauseGardenHelper,
  evaluateGardenHelper,
  claimOfflineGardenHarvest,
  getGardenHelperStats,
  addDailyTodo,
  toggleDailyTodo,
  removeDailyTodo,
  carryoverYesterdayTodos,
  linkTodoToActiveFocus,
  generateDailySummaryCard,
  getDailyTodoStats,
  evaluateHiddenVisitors,
  tapHiddenVisitorContextual,
  getVisitorsStats,
  setQuietDeskPref,
  triggerQuietMicroAction,
  resetQuietDeskDefaults,
  getQuietDeskStats,
  recordSharedMemory,
  triggerProactiveMemoryWhisper,
  toggleStarMemory,
  forgetMemoryEntry,
  clearAllMemories,
  getMemoryBookStats,
  grantPatchworkSwatch,
  placePatchworkCell,
  rotatePatchworkCell,
  movePatchworkCell,
  undoPatchworkEdit,
  saveAndHangPatchwork,
  getPatchworkStats,
  resetCacheForTest
};
