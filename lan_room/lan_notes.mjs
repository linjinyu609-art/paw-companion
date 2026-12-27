// lan_notes.mjs — 《喵爪同桌》本地「同桌小记」陪伴记录（纯函数、零 DOM、零网络、零第三方依赖）
//
// 设计红线：
//   - 只存在浏览器 localStorage（键名 NOTES_STORAGE_KEY），不上传、不联网；
//   - 只记：日期、局数、胜/负/和、连续同桌天数（由日期键推导）、本地「竹庭同桌」徽章（累计≥1 局点亮）、公开对局结果的短哈希指纹；
//   - 绝不存：房码、房间链接/IP/端口、token、对手昵称/头像、棋盘内容、聊天或任何身份信息；
//   - 只在「正常终局」写入：status=finished 且 endReason ∈ {win, draw}；disconnect / abandoned / 关闭 / 刷新中断一律不记；
//   - 幂等：同一局（由 非敏感指纹 判定）重复触发/重渲染/刷新只记一次；
//   - 用户可随时关闭记录；关闭后不再写入（已有统计保留，可再开启）。
//
// 该模块可被 Node 直接 import 测试（tests/test_lan_notes.mjs），不依赖任何浏览器全局对象。

export const NOTES_STORAGE_KEY = 'paw_lan_room_notes_v1';
export const NOTES_VERSION = 1;
export const NOTES_MAX_RECENT = 48;

export const NOTE_SAVED_LINE = '📝 已写入今日同桌小记（仅存本机）';
export const NOTE_DISABLED_LINE = '📝 同桌小记已关闭，本局不记录（仅存本机）';
export const NOTE_STORAGE_ERROR_LINE = '📝 本机存储不可用，本局小记没写进去（不影响对局）';

export const NOTE_COPY = Object.freeze({
  win: Object.freeze({
    outcome: 'win',
    label: '胜',
    title: '五爪连珠 · 妙手生花',
    line: '好漂亮的一手五连！这一局的欢喜，小记替你收好啦～',
    short: '赢下这一局 · 妙手生花',
  }),
  lose: Object.freeze({
    outcome: 'lose',
    label: '负',
    title: '棋逢对手 · 茶还温着',
    line: '输赢都是竹庭的一盏茶，下一局我们再慢慢下～',
    short: '这局惜败 · 茶还温着',
  }),
  draw: Object.freeze({
    outcome: 'draw',
    label: '和',
    title: '满盘和气 · 棋逢对手',
    line: '81 格落满，谁也没抢走谁的月光；这一局和棋值得记一笔～',
    short: '满盘和棋 · 棋逢对手',
  }),
});

export const BADGE_LABEL = '竹庭同桌';
export const BADGE_UNLOCK_GAMES = 1;

// R2：终局胜/负/平各 4 条不重复温暖短句（标题 + 副句）；{name} 为胜者昵称占位（客户端替换，小记不存昵称）
export const FINISH_WARM_LINES = Object.freeze({
  win: Object.freeze([
    Object.freeze({ title: '五爪连珠 · 你赢啦！', sub: '好漂亮的一手五连！茶还温着，再来一局可好？' }),
    Object.freeze({ title: '妙手生花 · 你赢啦！', sub: '这一局你下得又稳又亮，竹庭的竹叶都在替你鼓掌～' }),
    Object.freeze({ title: '茶香正好 · 你赢啦！', sub: '连成五爪啦！先喝口茶歇一歇，下一局对手可要认真了～' }),
    Object.freeze({ title: '春风得意 · 你赢啦！', sub: '好手感别停！把这份欢喜收进小记，再来一局继续？' }),
  ]),
  lose: Object.freeze([
    Object.freeze({ title: '{name} 五爪连珠获胜', sub: '胜负皆风雅，喝口茶再来一局，把场子找回来～' }),
    Object.freeze({ title: '{name} 险胜半子 · 本轮获胜', sub: '这一局对手抢先半步，下一局换你落子生风～' }),
    Object.freeze({ title: '{name} 连珠获胜 · 茶还温着', sub: '好棋！只差一口气，小记替你把这份认真收好啦～' }),
    Object.freeze({ title: '{name} 妙手获胜 · 再来一局', sub: '输赢都是竹庭的一盏茶，下一局我们再慢慢下～' }),
  ]),
  draw: Object.freeze([
    Object.freeze({ title: '满盘和气 · 平局！', sub: '81 格落满啦，棋逢对手将遇良才～喝口茶再来一局，分个高下吧。' }),
    Object.freeze({ title: '势均力敌 · 平局！', sub: '谁也不肯让谁半步，这份旗鼓相当值得记进小记～' }),
    Object.freeze({ title: '81 格星河 · 平局！', sub: '棋盘满满当当，和气收场；下一局再分个高下吧～' }),
    Object.freeze({ title: '麦浪平分 · 平局！', sub: '你守得稳，我攻得巧，这一局平得漂亮～' }),
  ]),
});

/**
 * 取一条终局温暖短句：按 index 轮换（客户端用 total.games + version + seat 计算 index，保证连续对局轮换）。
 * 返回 { title, sub }；outcome 非 win/lose/draw 或缺失时返回 null；index 自动取整/取模，负数与超大值安全。
 */
export function finishWarmCopy(outcome, index = 0) {
  const arr = FINISH_WARM_LINES[outcome];
  if (!arr || !arr.length) return null;
  const n = Number(index);
  const i = Number.isFinite(n) ? Math.abs(Math.trunc(n)) : 0;
  const item = arr[i % arr.length];
  return { title: item.title, sub: item.sub };
}

function prevDateKey(key) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(key || ''));
  if (!m) return '';
  const d = new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
  if (Number.isNaN(d.getTime())) return '';
  d.setDate(d.getDate() - 1);
  return `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`;
}

/**
 * 连续同桌天数：以 todayKey 为锚点。
 *  - 今天有记录：从今天往前数连续有对局的自然日；
 *  - 今天还没下、昨天有记录：连续记录保持到昨天（不算断签），从昨天往前数；
 *  - 今天与昨天都没有记录：0（断签）。
 * 只读 days（本地 YYYY-MM-DD 键），不存任何额外敏感信息。
 */
export function computeStreak(days, todayKey = dateKeyOf()) {
  const map = days && typeof days === 'object' ? days : {};
  const has = (key) => Boolean(key && map[key] && count(map[key].games) > 0);
  let anchor = '';
  if (has(todayKey)) anchor = todayKey;
  else {
    const y = prevDateKey(todayKey);
    if (has(y)) anchor = y;
    else return 0;
  }
  let streak = 0;
  let cursor = anchor;
  let guard = 0;
  while (cursor && has(cursor) && guard < 4000) {
    streak += 1;
    cursor = prevDateKey(cursor);
    guard += 1;
  }
  return streak;
}

const ZERO_COUNTS = Object.freeze({ games: 0, wins: 0, losses: 0, draws: 0 });

function zeroCounts() {
  return { games: 0, wins: 0, losses: 0, draws: 0 };
}

function emptyState() {
  return {
    version: NOTES_VERSION,
    enabled: true,
    total: zeroCounts(),
    days: {},
    recent: [],
    updatedAt: 0,
    badgeUnlocked: false,
  };
}

function pad2(n) {
  return String(n).padStart(2, '0');
}

/** 本地日期键 YYYY-MM-DD（按本机时区，避免跨时区/UTC 把「今日」算错）。 */
export function dateKeyOf(date = new Date()) {
  let d = date;
  if (!(d instanceof Date)) d = new Date(d);
  if (Number.isNaN(d.getTime())) d = new Date();
  return `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`;
}

function safeGet(storage, key) {
  if (!storage || typeof storage.getItem !== 'function') return null;
  try {
    return storage.getItem(key);
  } catch {
    return null;
  }
}

function safeSet(storage, key, value) {
  if (!storage || typeof storage.setItem !== 'function') return false;
  try {
    storage.setItem(key, value);
    return true;
  } catch {
    return false;
  }
}

function count(value) {
  const n = Number(value);
  return Number.isFinite(n) && n > 0 ? Math.trunc(n) : 0;
}

function normalizeCounts(raw) {
  const src = raw && typeof raw === 'object' ? raw : {};
  const wins = count(src.wins);
  const losses = count(src.losses);
  const draws = count(src.draws);
  const gamesRaw = count(src.games);
  // 不一致的旧数据以胜负和为准，保证展示恒等（games = wins + losses + draws）
  const games = Math.max(gamesRaw, wins + losses + draws);
  return { games, wins, losses, draws };
}

function normalizeState(raw) {
  if (!raw || typeof raw !== 'object' || raw.version !== NOTES_VERSION) return emptyState();
  const state = emptyState();
  state.enabled = raw.enabled !== false;
  state.total = normalizeCounts(raw.total);
  const days = raw.days && typeof raw.days === 'object' ? raw.days : {};
  for (const [key, val] of Object.entries(days)) {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(key)) continue;
    state.days[key] = normalizeCounts(val);
  }
  const recent = Array.isArray(raw.recent) ? raw.recent : [];
  state.recent = recent
    .filter((r) => r && typeof r === 'object' && typeof r.key === 'string' && /^[a-z0-9_-]{4,40}$/i.test(r.key))
    .slice(0, NOTES_MAX_RECENT)
    .map((r) => ({
      key: String(r.key),
      dateKey: typeof r.dateKey === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(r.dateKey) ? r.dateKey : '',
      outcome: r.outcome === 'win' || r.outcome === 'lose' || r.outcome === 'draw' ? r.outcome : 'draw',
      at: count(r.at),
    }));
  state.updatedAt = count(raw.updatedAt);
  state.badgeUnlocked = raw.badgeUnlocked === true || state.total.games >= BADGE_UNLOCK_GAMES;
  return state;
}

function summarize(state, dateKey) {
  const day = state.days[dateKey] || zeroCounts();
  const streakDays = computeStreak(state.days, dateKey);
  const badgeUnlocked = state.badgeUnlocked === true || state.total.games >= BADGE_UNLOCK_GAMES;
  return {
    enabled: state.enabled !== false,
    dateKey,
    today: { ...day },
    total: { ...state.total },
    hasAny: state.total.games > 0,
    lastNote: state.recent.length ? { ...state.recent[0] } : null,
    streakDays,
    badgeUnlocked,
    badgeLabel: BADGE_LABEL,
    badgeText: badgeUnlocked ? `🏅 ${BADGE_LABEL}已点亮` : `🏅 ${BADGE_LABEL}待点亮`,
  };
}

/** 读取并规范化为内部状态（永不抛异常；坏数据/版本不符回退为空状态）。 */
export function readNotes(storage) {
  const raw = safeGet(storage, NOTES_STORAGE_KEY);
  if (!raw) return emptyState();
  try {
    return normalizeState(JSON.parse(raw));
  } catch {
    return emptyState();
  }
}

function saveState(storage, state) {
  const text = JSON.stringify(state);
  return safeSet(storage, NOTES_STORAGE_KEY, text);
}

/** 大厅小卡所需的摘要：今日 N 盘 / 累计 M 盘 / 赢 W / 负 L / 和 D / 是否开启。 */
export function loadSummary(storage, dateKey = dateKeyOf()) {
  return summarize(readNotes(storage), dateKey);
}

/** 开/关记录。关闭只影响后续写入，不删除已有统计；返回最新状态。 */
export function setNotesEnabled(storage, enabled) {
  const state = readNotes(storage);
  state.enabled = Boolean(enabled);
  state.updatedAt = Date.now();
  saveState(storage, state);
  return state;
}

/**
 * 正常终局判定：只有 finished + endReason ∈ {win, draw} 才算正常终局。
 * disconnect / abandoned / null / 其他 → 返回 null（异常中断不记）。
 */
export function notesOutcome(endReason, winner, myColor) {
  if (endReason === 'draw') return 'draw';
  if (endReason !== 'win') return null;
  const w = winner === 1 || winner === 2 ? winner : null;
  const me = myColor === 1 || myColor === 2 ? myColor : null;
  if (w === null || me === null) return null;
  return w === me ? 'win' : 'lose';
}

/**
 * 非敏感对局指纹（FNV-1a 32-bit → 8 位十六进制）。
 * 只吃：随机房间会话 nonce、version、movesCount、endReason、winner、lastMoveIdx。
 * 不含房码、IP/端口、URL、token、昵称。用于幂等去重（随机会话 nonce 保证不同房间/不同局不撞）。
 */
export function fingerprintGame(input = {}) {
  const parts = [
    String(input.nonce || ''),
    count(input.version),
    count(input.movesCount),
    String(input.endReason || ''),
    input.winner === 0 ? '0' : input.winner === 1 || input.winner === 2 ? String(input.winner) : 'x',
    Number.isInteger(input.lastMoveIdx) ? String(input.lastMoveIdx) : '-1',
  ].join('|');
  let h = 0x811c9dc5;
  for (let i = 0; i < parts.length; i += 1) {
    h ^= parts.charCodeAt(i);
    h = Math.imul(h, 0x01000193) >>> 0;
  }
  return `g${h.toString(16).padStart(8, '0')}`;
}

/**
 * 结算一局并尝试写入同桌小记。
 *
 * @param {Storage|null} storage  localStorage 或测试用内存 storage
 * @param {object} input
 *   - endReason: 'win' | 'draw' | 'disconnect' | 'abandoned' | null
 *   - winner: 1 | 2 | 0 | null       （颜色：1=黑/房主，2=白/来宾）
 *   - myColor: 1 | 2
 *   - movesCount: number
 *   - version: number                （服务端对局版本号，参与指纹）
 *   - lastMoveIdx: number
 *   - nonce: string                  （房间会话随机 nonce，非房码；参与指纹）
 *   - gameId?: string                （测试可显式指定指纹；客户端不传）
 *   - 其它字段（roomCode/token/ip/opponent/url…）一律忽略、绝不落盘
 * @param {object} [options] { dateKey?, now? }
 * @returns {{recorded:boolean, reason:string, outcome:string|null, copy:object|null, line:string|null, key:string|null, summary:object}}
 */
export function recordFinishedGame(storage, input = {}, options = {}) {
  const nowMs = options.now !== undefined ? Number(options.now) : Date.now();
  const dateKey = options.dateKey || dateKeyOf(Number.isFinite(nowMs) ? new Date(nowMs) : new Date());
  const state = readNotes(storage);
  const baseSummary = () => summarize(state, dateKey);
  if (state.enabled === false) {
    return { recorded: false, reason: 'disabled', outcome: null, copy: null, line: NOTE_DISABLED_LINE, key: null, badgeUnlocked: state.badgeUnlocked === true || state.total.games >= BADGE_UNLOCK_GAMES, badgeNew: false, summary: baseSummary() };
  }
  const endReason = typeof input.endReason === 'string' ? input.endReason : null;
  const outcome = notesOutcome(endReason, input.winner, input.myColor);
  const movesCount = count(input.movesCount);
  if (!outcome) {
    // 异常中断（掉线/离开/房主关房/未终局）不记
    return { recorded: false, reason: 'abnormal', outcome: null, copy: null, line: null, key: null, summary: baseSummary() };
  }
  if (movesCount <= 0) {
    // 0 手「终局」视为异常数据，不记
    return { recorded: false, reason: 'empty', outcome, copy: NOTE_COPY[outcome], line: null, key: null, summary: baseSummary() };
  }
  const key = typeof input.gameId === 'string' && input.gameId
    ? String(input.gameId)
    : fingerprintGame(input);
  if (state.recent.some((r) => r.key === key)) {
    return { recorded: false, reason: 'duplicate', outcome, copy: NOTE_COPY[outcome], line: NOTE_SAVED_LINE, key, badgeUnlocked: state.badgeUnlocked === true || state.total.games >= BADGE_UNLOCK_GAMES, badgeNew: false, summary: baseSummary() };
  }
  // 通过所有校验后才写入
  const wasBadgeUnlocked = state.badgeUnlocked === true || state.total.games >= BADGE_UNLOCK_GAMES;
  const delta = outcome === 'win' ? { wins: 1 } : outcome === 'lose' ? { losses: 1 } : { draws: 1 };
  state.total.games += 1;
  state.total.wins += delta.wins || 0;
  state.total.losses += delta.losses || 0;
  state.total.draws += delta.draws || 0;
  const day = state.days[dateKey] || zeroCounts();
  day.games += 1;
  day.wins += delta.wins || 0;
  day.losses += delta.losses || 0;
  day.draws += delta.draws || 0;
  state.days[dateKey] = day;
  state.recent.unshift({ key, dateKey, outcome, at: Number.isFinite(nowMs) ? Math.trunc(nowMs) : 0 });
  state.recent = state.recent.slice(0, NOTES_MAX_RECENT);
  state.updatedAt = Number.isFinite(nowMs) ? Math.trunc(nowMs) : 0;
  state.badgeUnlocked = state.badgeUnlocked === true || state.total.games >= BADGE_UNLOCK_GAMES;
  const badgeNew = !wasBadgeUnlocked && state.badgeUnlocked === true;
  const saved = saveState(storage, state);
  if (!saved) {
    return { recorded: false, reason: 'storage-error', outcome, copy: NOTE_COPY[outcome], line: NOTE_STORAGE_ERROR_LINE, key, badgeUnlocked: wasBadgeUnlocked, badgeNew: false, summary: loadSummary(storage, dateKey) };
  }
  return { recorded: true, reason: 'stored', outcome, copy: NOTE_COPY[outcome], line: NOTE_SAVED_LINE, key, badgeUnlocked: state.badgeUnlocked, badgeNew, summary: summarize(state, dateKey) };
}

/** 清空同桌小记（保留开启状态）。仅测试/将来「清除记录」用；当前 UI 只做开关。 */
export function clearNotes(storage) {
  if (storage && typeof storage.removeItem === 'function') {
    try {
      storage.removeItem(NOTES_STORAGE_KEY);
    } catch {
      /* ignore */
    }
  }
  return emptyState();
}

/** 大厅小卡主行：今日 N 盘 · 累计 M 盘 · 赢 W/负 L/和 D · 连续 S 天（关闭时给出明确提示）。 */
export function formatSummaryLine(summary) {
  if (!summary || typeof summary !== 'object') return '今日 0 盘 · 累计 0 盘 · 赢 0/负 0/和 0 · 连续 0 天';
  if (summary.enabled === false) return '同桌小记已关闭 · 本局不记录 · 点右侧可重新开启';
  const t = summary.today || ZERO_COUNTS;
  const a = summary.total || ZERO_COUNTS;
  const streak = count(summary.streakDays);
  return `今日 ${count(t.games)} 盘 · 累计 ${count(a.games)} 盘 · 赢 ${count(a.wins)}/负 ${count(a.losses)}/和 ${count(a.draws)} · 连续 ${streak} 天`;
}

/** 大厅小卡副行：徽章 + 连续天数 + 仅存本机（纯本地、无弹窗、无奖励兑换）。 */
export function formatBadgeLine(summary) {
  if (!summary || typeof summary !== 'object') return '🏅 竹庭同桌待点亮 · 仅存本机';
  const lit = summary.badgeUnlocked === true;
  const streak = count(summary.streakDays);
  if (lit) return `🏅 ${BADGE_LABEL}已点亮 · 连续同桌 ${streak} 天 · 仅存本机`;
  return summary.enabled === false ? `🏅 ${BADGE_LABEL}待点亮 · 记录已关闭 · 仅存本机` : `🏅 ${BADGE_LABEL}待点亮 · 今天开一局点亮它吧 · 仅存本机`;
}

/** 兼容旧调用：仅主行（不含连续天数），保留给旧脚本/报告。 */
export function formatBaseSummaryLine(summary) {
  if (!summary || typeof summary !== 'object') return '今日 0 盘 · 累计 0 盘 · 赢 0/负 0/和 0';
  if (summary.enabled === false) return '同桌小记已关闭 · 本局不记录 · 点右侧可重新开启';
  const t = summary.today || ZERO_COUNTS;
  const a = summary.total || ZERO_COUNTS;
  return `今日 ${count(t.games)} 盘 · 累计 ${count(a.games)} 盘 · 赢 ${count(a.wins)}/负 ${count(a.losses)}/和 ${count(a.draws)}`;
}
