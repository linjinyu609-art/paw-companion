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
    settledResultIds: []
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
  resetCacheForTest
};
