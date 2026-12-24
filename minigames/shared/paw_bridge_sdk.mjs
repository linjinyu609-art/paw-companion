/**
 * paw_bridge_sdk.mjs
 * 《喵爪桌伴 PAW COMPANION》零冲突微游戏沙盒桥接 SDK (PawMiniGameBridge/v1)
 * - 严格对齐 mailbox/specs/paw/loop_contract.json 通信字段与安全限幅 (coins: 5..80, fish: 0..5, loveDelta: 1..25)
 * - 同时支持独立全屏试玩与宿主 iframe 嵌入双模消息收发
 * - 内置 visibilitychange 后台零绘制休眠、Tab 老板键极速收起与确定性随机种子 (mulberry32)
 */

export const PROTOCOL_VERSION = "PawMiniGameBridge/v1";

export const SAFETY_CAPS = Object.freeze({
  minConsolationCoins: 5,
  maxCoinsPerRound: 80,
  maxFishPerRound: 5,
  minLoveDeltaPerRound: 1,
  maxLoveDeltaPerRound: 25,
});

export const CHAR_PROFILES = Object.freeze({
  whale: {
    id: "whale",
    name: "汐汐",
    badge: "🐳 小蓝鲸娘·汐汐",
    accent: "#38bdf8",
    accentSoft: "rgba(56, 189, 248, 0.22)",
    perkLabel: "海盐水泡磁吸 · 容错判定放宽 +15%",
  },
  cat: {
    id: "cat",
    name: "奶橘",
    badge: "🐱 暖阳橘猫娘·奶橘",
    accent: "#fb923c",
    accentSoft: "rgba(251, 146, 60, 0.22)",
    perkLabel: "猫爪连击暴击 · 满连美味加分 +15%",
  },
  fox: {
    id: "fox",
    name: "雪团",
    badge: "🦊 极光雪狐娘·雪团",
    accent: "#e879f9",
    accentSoft: "rgba(232, 121, 249, 0.22)",
    perkLabel: "极光雪绒护盾 · 每局温和免失误 1 次",
  },
});

export function clampInt(val, min, max) {
  const n = Number.isFinite(Number(val)) ? Math.round(Number(val)) : min;
  return Math.max(min, Math.min(max, n));
}

export function mulberry32(seed) {
  let a = (Number(seed) >>> 0) || 20261223;
  return function nextRandom() {
    let t = (a += 0x6d2b79f5);
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export function createPawBridge(options = {}) {
  const gameId = String(options.gameId || "paw_sdk_template");
  const version = String(options.version || "1.0.0");
  const title = String(options.title || "萌爪治愈微游戏");

  const state = {
    gameId,
    version,
    title,
    charId: CHAR_PROFILES[options.defaultCharId] ? options.defaultCharId : "whale",
    muted: Boolean(options.defaultMuted ?? false),
    loveLv: clampInt(options.defaultLoveLv ?? 1, 1, 99),
    highScore: Math.max(0, Math.round(Number(options.defaultHighScore || 0))),
    seed: Number(options.defaultSeed || Date.now() & 0x7fffffff),
    isEmbedded: typeof window !== "undefined" && window.parent && window.parent !== window,
    paused: false,
    bossHidden: false,
    hostConnected: false,
    hostInitApplied: false,
    lastResult: null,
  };

  let rng = mulberry32(state.seed);
  const initListeners = new Set();
  const muteListeners = new Set();
  const bossListeners = new Set();

  if (typeof options.onInit === "function") initListeners.add(options.onInit);
  if (typeof options.onMuteChange === "function") muteListeners.add(options.onMuteChange);
  if (typeof options.onBossToggle === "function") bossListeners.add(options.onBossToggle);

  function postProtocolMessage(type, payload) {
    const packet = {
      type,
      protocol: PROTOCOL_VERSION,
      payload,
    };
    if (typeof window !== "undefined") {
      // 同窗广播（支持无头 CDP 探针或单页监听）
      window.postMessage(packet, "*");
      // 宿主 iframe 父窗口广播
      if (window.parent && window.parent !== window) {
        window.parent.postMessage(packet, "*");
      }
    }
    return packet;
  }

  function sendReady(extra = {}) {
    const extraObj = extra && typeof extra === "object" ? extra : {};
    return postProtocolMessage("PAW_MINIGAME_READY", {
      gameId: state.gameId,
      version: state.version,
      title: state.title,
      ...extraObj,
    });
  }

  function setMuted(nextMuted) {
    state.muted = Boolean(nextMuted);
    for (const fn of muteListeners) {
      try {
        fn(state.muted, { ...state });
      } catch (_) {}
    }
    return state.muted;
  }

  function setCharId(nextCharId) {
    if (CHAR_PROFILES[nextCharId]) {
      state.charId = nextCharId;
      for (const fn of initListeners) {
        try {
          fn({ ...state }, CHAR_PROFILES[state.charId]);
        } catch (_) {}
      }
    }
    return CHAR_PROFILES[state.charId];
  }

  function applyHostInit(payload = {}) {
    const safePayload = payload && typeof payload === "object" ? payload : {};
    const isFirstOrForced = !state.hostInitApplied || safePayload.forceReset === true;
    const prevMuted = state.muted;
    let mutedChanged = false;

    if (safePayload.charId && CHAR_PROFILES[safePayload.charId]) {
      state.charId = safePayload.charId;
    }
    if (typeof safePayload.muted === "boolean") {
      state.muted = safePayload.muted;
      mutedChanged = state.muted !== prevMuted;
    }
    if (safePayload.loveLv !== undefined) {
      state.loveLv = clampInt(safePayload.loveLv, 1, 99);
    }
    if (safePayload.highScore !== undefined) {
      state.highScore = Math.max(0, Math.round(Number(safePayload.highScore) || 0));
    }

    state.hostConnected = true;

    if (isFirstOrForced || mutedChanged) {
      for (const fn of muteListeners) {
        try {
          fn(state.muted, { ...state });
        } catch (_) {}
      }
    }

    // 单次初始化幂等锁：阻断重复 PAW_HOST_INIT <-> PAW_MINIGAME_READY 乒乓死循环与手牌被冲刷重发
    if (!isFirstOrForced) {
      return;
    }

    state.hostInitApplied = true;
    if (safePayload.seed !== undefined && Number.isFinite(Number(safePayload.seed))) {
      state.seed = Number(safePayload.seed) >>> 0;
      rng = mulberry32(state.seed);
    }

    for (const fn of initListeners) {
      try {
        fn({ ...state }, CHAR_PROFILES[state.charId]);
      } catch (_) {}
    }
    sendReady({ ackHostInit: true });
  }

  function clampResultPayload(raw = {}) {
    const score = Math.max(0, Math.round(Number(raw.score) || 0));
    const coins = clampInt(
      raw.coins ?? SAFETY_CAPS.minConsolationCoins,
      SAFETY_CAPS.minConsolationCoins,
      SAFETY_CAPS.maxCoinsPerRound
    );
    const fish = clampInt(raw.fish ?? 0, 0, SAFETY_CAPS.maxFishPerRound);
    const loveDelta = clampInt(
      raw.loveDelta ?? SAFETY_CAPS.minLoveDeltaPerRound,
      SAFETY_CAPS.minLoveDeltaPerRound,
      SAFETY_CAPS.maxLoveDeltaPerRound
    );
    const durationSec = Math.max(1, Number((Number(raw.durationSec) || 1).toFixed(1)));
    const unlockedStickerId =
      typeof raw.unlockedStickerId === "string" && raw.unlockedStickerId.trim()
        ? raw.unlockedStickerId.trim()
        : null;
    const completed = raw.completed !== undefined ? Boolean(raw.completed) : true;
    const resultId =
      typeof raw.resultId === "string" && raw.resultId.trim()
        ? raw.resultId.trim()
        : `${state.gameId}_${Date.now()}_${Math.floor(rng() * 1e9).toString(36)}`;

    return {
      resultId,
      gameId: state.gameId,
      score,
      coins,
      fish,
      loveDelta,
      unlockedStickerId,
      durationSec,
      completed,
    };
  }

  function submitResult(raw = {}) {
    const safePayload = clampResultPayload(raw);
    if (safePayload.score > state.highScore) {
      state.highScore = safePayload.score;
    }
    state.lastResult = safePayload;
    return postProtocolMessage("PAW_MINIGAME_RESULT", safePayload);
  }

  // 主循环休眠托管器（后台隐藏或老板键收起时 0 WebGL/Canvas 绘制）
  let rafId = 0;
  let activeTick = null;
  let lastTs = 0;

  function shouldSleep() {
    const docHidden = typeof document !== "undefined" && document.hidden;
    return Boolean(docHidden || state.paused || state.bossHidden);
  }

  function pump(now) {
    if (shouldSleep() || !activeTick) {
      rafId = 0;
      return;
    }
    const rawDt = lastTs > 0 ? (now - lastTs) / 1000 : 1 / 60;
    lastTs = now;
    const dt = Math.min(0.05, Math.max(0.001, rawDt));
    activeTick(dt, now);
    if (!shouldSleep() && activeTick) {
      rafId = window.requestAnimationFrame(pump);
    } else {
      rafId = 0;
    }
  }

  function syncLoopWakeState() {
    if (typeof window === "undefined") return;
    if (shouldSleep()) {
      if (rafId) {
        window.cancelAnimationFrame(rafId);
        rafId = 0;
      }
    } else if (activeTick && !rafId) {
      lastTs = performance.now();
      rafId = window.requestAnimationFrame(pump);
    }
  }

  function startLoop(tickFn) {
    activeTick = tickFn;
    syncLoopWakeState();
    return () => {
      activeTick = null;
      if (rafId && typeof window !== "undefined") {
        window.cancelAnimationFrame(rafId);
        rafId = 0;
      }
    };
  }

  function toggleBossKey(forceValue) {
    state.bossHidden = typeof forceValue === "boolean" ? forceValue : !state.bossHidden;
    syncLoopWakeState();
    for (const fn of bossListeners) {
      try {
        fn(state.bossHidden, { ...state });
      } catch (_) {}
    }
    if (typeof window !== "undefined" && window.parent && window.parent !== window) {
      window.parent.postMessage(
        {
          type: "PAW_MINIGAME_BOSS_TOGGLE",
          protocol: PROTOCOL_VERSION,
          payload: { gameId: state.gameId, bossHidden: state.bossHidden },
        },
        "*"
      );
    }
    return state.bossHidden;
  }

  if (typeof window !== "undefined") {
    window.addEventListener("message", (ev) => {
      const data = ev?.data;
      if (!data || typeof data !== "object") return;
      if (data.protocol !== PROTOCOL_VERSION) return;
      if (data.type === "PAW_HOST_INIT") {
        applyHostInit(data.payload || {});
      }
    });

    if (typeof document !== "undefined") {
      document.addEventListener("visibilitychange", () => {
        syncLoopWakeState();
      });
    }

    if (options.enableTabBossKey !== false) {
      window.addEventListener("keydown", (ev) => {
        if (ev.key === "Tab") {
          ev.preventDefault();
          toggleBossKey();
        }
      });
    }
  }

  const bridge = {
    protocol: PROTOCOL_VERSION,
    safetyCaps: SAFETY_CAPS,
    getState: () => ({ ...state }),
    getCharProfile: () => CHAR_PROFILES[state.charId] || CHAR_PROFILES.whale,
    setCharId,
    setMuted,
    setPaused(flag) {
      state.paused = Boolean(flag);
      syncLoopWakeState();
      return state.paused;
    },
    toggleBossKey,
    reseed(seed) {
      state.seed = Number(seed) >>> 0;
      rng = mulberry32(state.seed);
    },
    random: () => rng(),
    randRange: (min, max) => min + (max - min) * rng(),
    sendReady,
    clampResultPayload,
    submitResult,
    startLoop,
    onInit(fn) {
      initListeners.add(fn);
      return () => initListeners.delete(fn);
    },
    onMuteChange(fn) {
      muteListeners.add(fn);
      return () => muteListeners.delete(fn);
    },
    onBossToggle(fn) {
      bossListeners.add(fn);
      return () => bossListeners.delete(fn);
    },
  };

  if (typeof window !== "undefined") {
    window.PawMiniGameBridge = bridge;
    // 首次加载主动发送一次 READY 握手
    queueMicrotask(() => sendReady());
  }

  return bridge;
}
