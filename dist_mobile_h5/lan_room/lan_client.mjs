// 喵爪同桌 · 同 Wi-Fi 双人五子棋 —— 局域网同桌前端逻辑
// 原生 ES Module，零第三方依赖、零外部网络请求。
// 规则：服务端权威（room_server.py），客户端只发意图 + 短轮询快照；token 仅存 sessionStorage，绝不进 URL。
// 约定：不主动抢占输入焦点、不弹系统对话框、不打开新窗口；所有关键操作可键盘完成，Esc 可回首页但不强制。

import { PawSynthAudio } from './assets/paw_audio_juice.mjs';
import {
  NOTE_SAVED_LINE,
  NOTE_DISABLED_LINE,
  NOTE_STORAGE_ERROR_LINE,
  dateKeyOf,
  loadSummary,
  setNotesEnabled,
  recordFinishedGame,
  formatSummaryLine,
  finishWarmCopy,
} from './lan_notes.mjs';

const NOTES_NONCE_KEY = 'paw_lan_room_nonce_v1';

// ---------------------------------------------------------------------------
// 常量
// ---------------------------------------------------------------------------
const SESSION_KEY = 'paw_lan_room_session_v1';
const SOUND_KEY = 'paw_lan_room_sound_v1';
const POLL_VISIBLE_MS = 250; // 页面可见：短轮询 250ms（≤1s，保证落子同步低延迟）
const POLL_HIDDEN_MS = 700; // 页面不可见：降频到 700ms（仍 < 在线判定窗口 5s）
const POLL_RETRY_MIN_MS = 350;
const POLL_RETRY_MAX_MS = 1500;
const POLL_HIDDEN_RETRY_MS = 2500;
const STATE_TIMEOUT_MS = 5000;
const ACTION_TIMEOUT_MS = 8000;
const TOAST_MS = 2600;
const DEFAULT_NAMES = ['汐汐', '奶橘'];
const AVATAR_SRC = ['./assets/avatar_whale.png', './assets/avatar_cat.png', './assets/avatar_fox.png'];
const STONE_SRC = { 1: './assets/stone_black_paw.png', 2: './assets/stone_white_paw.png' };
const STICKER_SRC = './assets/sticker_bamboo_gomoku.png';
const TEACUP_SRC = './assets/bamboo_teacup_badge.png';
const ROOM_PATH = '/lan_room/index.html';

const ERROR_TEXT = {
  ROOM_NOT_FOUND: '没有找到这个房码，请核对一下 6 位数字哦（也可能房主重新开过房）。',
  ROOM_FULL: '这间房已经坐满两位同桌啦，自己开一间新的吧～',
  ROOM_EXPIRED: '这个房码已经过期啦（5 分钟内没人入座），请房主重新开一间房。',
  ROOM_CLOSED: '房间已经关闭啦，请房主重新开一间房。',
  RATE_LIMITED: '操作有点频繁，先喝口茶歇几秒再试吧～',
  BAD_TOKEN: '房间凭证失效了，请重新加入房间。',
  BAD_ORIGIN: '请通过房间服务打印的局域网地址打开页面，不要从别的网页跳转过来。',
  BAD_HOST: '请通过房间服务打印的局域网地址打开页面。',
  ROOM_NOT_READY: '对手还没入座，稍等一下下～',
  GAME_OVER: '本局已经结束啦，看看结果吧～',
  GAME_NOT_OVER: '本局还没结束，先下完这一局吧～',
  NOT_YOUR_TURN: '还没轮到你哦，等对手落子吧～',
  STALE_VERSION: '棋盘刚刚更新啦，已经同步到最新棋局～',
  CELL_OCCUPIED: '这格已经有爪子啦，换一格试试～',
  INVALID_CODE: '房码要 6 位数字哦，再核对一下吧～',
  NETWORK: '连不上房间服务：请确认电脑上的房间服务已启动，并与房主连在同一个 Wi-Fi。',
};

// ---------------------------------------------------------------------------
// DOM 引用
// ---------------------------------------------------------------------------
const $ = (id) => document.getElementById(id);
const el = {
  app: $('app'),
  topbar: $('topbar'),
  main: $('main'),
  connPill: $('connPill'),
  connText: $('connText'),
  connBanner: $('connBanner'),
  connBannerText: $('connBannerText'),
  btnSound: $('btnSound'),
  soundIcon: $('soundIcon'),
  viewLobby: $('viewLobby'),
  viewRestoring: $('viewRestoring'),
  viewRoom: $('viewRoom'),
  viewGame: $('viewGame'),
  btnCreate: $('btnCreate'),
  joinForm: $('joinForm'),
  codeInput: $('codeInput'),
  prefillHint: $('prefillHint'),
  prefillHintText: $('prefillHintText'),
  lobbyError: $('lobbyError'),
  lobbyErrorText: $('lobbyErrorText'),
  btnJoin: $('btnJoin'),
  btnRules: $('btnRules'),
  rulesPanel: $('rulesPanel'),
  restoreCode: $('restoreCode'),
  restoreHint: $('restoreHint'),
  btnRestoreHome: $('btnRestoreHome'),
  roomStatusTag: $('roomStatusTag'),
  roomCodeBig: $('roomCodeBig'),
  inviteLinkText: $('inviteLinkText'),
  btnCopy: $('btnCopy'),
  roomNotice: $('roomNotice'),
  roomNoticeText: $('roomNoticeText'),
  roomSeats: $('roomSeats'),
  waitingText: $('waitingText'),
  btnLeaveRoom: $('btnLeaveRoom'),
  board: $('board'),
  boardCells: $('boardCells'),
  winLineSvg: $('winLineSvg'),
  winGlowLine: $('winGlowLine'),
  seatsBar: $('seatsBar'),
  turnBanner: $('turnBanner'),
  turnStone: $('turnStone'),
  turnMain: $('turnMain'),
  turnSub: $('turnSub'),
  turnMoveNo: $('turnMoveNo'),
  lastMoveChip: $('lastMoveChip'),
  miniCode: $('miniCode'),
  firstMoverText: $('firstMoverText'),
  ruleHint: $('ruleHint'),
  btnLeaveGame: $('btnLeaveGame'),
  btnHelp: $('btnHelp'),
  helpPanel: $('helpPanel'),
  btnCopyCode: $('btnCopyCode'),
  btnCopyInvite: $('btnCopyInvite'),
  notesCard: $('notesCard'),
  notesText: $('notesText'),
  notesSub: $('notesSub'),
  notesBadge: $('notesBadge'),
  notesStreak: $('notesStreak'),
  btnNotesToggle: $('btnNotesToggle'),
  notesToggleIcon: $('notesToggleIcon'),
  notesToggleText: $('notesToggleText'),
  finishNoteLine: $('finishNoteLine'),
  finishOverlay: $('finishOverlay'),
  finishCard: $('finishCard'),
  finishSticker: $('finishSticker'),
  finishBadgeImg: $('finishBadgeImg'),
  finishKicker: $('finishKicker'),
  finishTitle: $('finishTitle'),
  finishSub: $('finishSub'),
  finishMeta: $('finishMeta'),
  finishRematchHint: $('finishRematchHint'),
  btnRematch: $('btnRematch'),
  btnLeaveFinish: $('btnLeaveFinish'),
  finishNote: $('finishNote'),
  leaveOverlay: $('leaveOverlay'),
  leaveBody: $('leaveBody'),
  btnStay: $('btnStay'),
  btnConfirmLeave: $('btnConfirmLeave'),
  toast: $('toast'),
  toastText: $('toastText'),
};

// ---------------------------------------------------------------------------
// 客户端状态（不包含 token；token 只从 sessionStorage 读取并直接放进请求头）
// ---------------------------------------------------------------------------
const S = {
  view: 'lobby', // lobby | restoring | room | game
  session: null, // { code, token, seat, name }
  seat: null,
  room: null,
  connection: 'idle', // idle | online | reconnecting
  failedPolls: 0,
  optimistic: null, // { idx, version, color }
  lastOwnMoveIdx: -1,
  finishKey: null,
  closedInfo: null, // { kind: 'closed' | 'ended' | 'gone' }
  rulesOpen: false,
  helpOpen: false,
  leaveOpen: false,
  roomNotice: '',
  noteInfo: null, // 当前终局的小记写入结果（不落盘敏感信息）
  notesSummary: null,
  copyCodeResetTimer: 0,
  copyInviteResetTimer: 0,
  rematchBusy: false,
  busyAction: '',
  leaving: false,
  lastRenderSig: '',
  copyResetTimer: 0,
  restoreStart: 0,
  pollCount: 0,
  pollVisibleCount: 0,
  pollHiddenCount: 0,
  lastSyncAt: 0,
  soundMuted: false,
};

const poll = { timer: 0, inFlight: false, generation: 0 };
let toastTimer = 0;
let cells = [];

// ---------------------------------------------------------------------------
// 小工具
// ---------------------------------------------------------------------------
function esc(value) {
  return String(value).replace(/[&<>"']/g, (ch) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch]));
}
function clampInt(n, lo, hi, fallback) {
  const v = Number(n);
  return Number.isInteger(v) && v >= lo && v <= hi ? v : fallback;
}
function colorOfSeat(seat) {
  return seat === 0 ? 1 : 2;
}
function seatOfColor(color) {
  return color === 1 ? 0 : 1;
}
function colorWord(color) {
  return color === 1 ? '黑' : '白';
}
function colorName(color) {
  return color === 1 ? '黑爪' : '白爪';
}
function seatName(seat) {
  const s = S.room && S.room.seats ? S.room.seats[seat] : null;
  const name = s && typeof s.name === 'string' ? s.name.trim() : '';
  return name || DEFAULT_NAMES[seat] || (seat === 0 ? '汐汐' : '奶橘');
}
function playerLabel(seat) {
  return seatName(seat);
}
function readSession() {
  try {
    const raw = sessionStorage.getItem(SESSION_KEY);
    if (!raw) return null;
    const data = JSON.parse(raw);
    if (!data || typeof data !== 'object') return null;
    const code = String(data.code || '');
    const token = typeof data.token === 'string' ? data.token : '';
    const seat = data.seat === 0 || data.seat === 1 ? data.seat : null;
    if (!/^\d{6}$/.test(code) || !token || seat === null) return null;
    return { code, token, seat, name: typeof data.name === 'string' ? data.name : '' };
  } catch {
    return null;
  }
}
function writeSession(session) {
  try {
    sessionStorage.setItem(SESSION_KEY, JSON.stringify(session));
  } catch {
    /* 隐私模式等场景下忽略：内存态仍可继续本局 */
  }
}
function clearSession() {
  try {
    sessionStorage.removeItem(SESSION_KEY);
  } catch {
    /* ignore */
  }
}
function buildInviteLink(code) {
  return `${location.origin}${ROOM_PATH}?room=${encodeURIComponent(code)}`;
}
function parseRoomFromUrl() {
  try {
    const params = new URLSearchParams(location.search);
    const raw = params.get('room') || '';
    const digitsOnly = raw.trim();
    if (/^\d{6}$/.test(digitsOnly)) return digitsOnly;
    const digits = raw.replace(/\D/g, '');
    return digits.length >= 6 ? digits.slice(0, 6) : '';
  } catch {
    return '';
  }
}
function setUrlRoom(code) {
  try {
    const target = code ? `${location.pathname}?room=${encodeURIComponent(code)}` : location.pathname;
    if (`${location.pathname}${location.search}` !== target) history.replaceState(null, '', target);
  } catch {
    /* 某些内嵌浏览器禁止 replaceState，忽略即可（token 不进 URL） */
  }
}

// ---------------------------------------------------------------------------
// R1：本地「同桌小记」接入（只存 localStorage；不含房码/IP/对手身份）
// ---------------------------------------------------------------------------
function getNotesStorage() {
  try {
    return window.localStorage || null;
  } catch {
    return null;
  }
}
function getRoomNonce(code) {
  // 房间会话随机 nonce（非房码/非 token），仅存 sessionStorage：用于小记幂等指纹；刷新保留、换房更换
  try {
    const raw = sessionStorage.getItem(NOTES_NONCE_KEY);
    if (raw) {
      const data = JSON.parse(raw);
      if (data && data.code === code && typeof data.nonce === 'string' && data.nonce.length >= 6) return data.nonce;
    }
  } catch {
    /* ignore */
  }
  let nonce = '';
  try {
    if (window.crypto && typeof window.crypto.getRandomValues === 'function') {
      const buf = new Uint8Array(6);
      window.crypto.getRandomValues(buf);
      nonce = Array.from(buf, (b) => b.toString(16).padStart(2, '0')).join('');
    }
  } catch {
    nonce = '';
  }
  if (!nonce) nonce = `n${Date.now().toString(36)}${Math.floor(Math.random() * 0xffffff).toString(36)}`;
  try {
    sessionStorage.setItem(NOTES_NONCE_KEY, JSON.stringify({ code, nonce }));
  } catch {
    /* ignore */
  }
  return nonce;
}
function clearRoomNonce() {
  try {
    sessionStorage.removeItem(NOTES_NONCE_KEY);
  } catch {
    /* ignore */
  }
}
function recordNoteForFinish(room) {
  if (!room || !S.session || S.seat === null) return null;
  const storage = getNotesStorage();
  let result;
  try {
    result = recordFinishedGame(storage, {
      nonce: getRoomNonce(room.code),
      version: room.version,
      movesCount: room.movesCount,
      endReason: room.endReason,
      winner: room.winner,
      lastMoveIdx: room.lastMoveIdx,
      myColor: colorOfSeat(S.seat),
    });
  } catch {
    result = { recorded: false, reason: 'storage-error', outcome: null, copy: null, line: NOTE_STORAGE_ERROR_LINE, key: null, summary: loadSummary(storage, dateKeyOf()) };
  }
  S.noteInfo = {
    key: finishKeyOf(room),
    recorded: Boolean(result.recorded),
    reason: result.reason || '',
    outcome: result.outcome || null,
    line: result.line || null,
    copyTitle: result.copy && result.copy.title ? result.copy.title : '',
  };
  S.notesSummary = result.summary || loadSummary(storage, dateKeyOf());
  return result;
}
function renderNotesCard() {
  if (!el.notesCard) return;
  if (!S.notesSummary) S.notesSummary = loadSummary(getNotesStorage(), dateKeyOf());
  const sum = S.notesSummary;
  const on = sum.enabled !== false;
  el.notesText.textContent = formatSummaryLine(sum);
  const badgeOn = sum.badgeUnlocked === true || (sum.total && sum.total.games >= 1);
  const streak = Number.isFinite(Number(sum.streakDays)) ? Math.max(0, Math.trunc(Number(sum.streakDays))) : 0;
  if (el.notesBadge) {
    el.notesBadge.textContent = badgeOn ? '🏅 竹庭同桌已点亮' : '🏅 竹庭同桌待点亮';
    el.notesBadge.classList.toggle('is-on', badgeOn);
    el.notesBadge.classList.toggle('is-off', !badgeOn);
  }
  if (el.notesStreak) {
    el.notesStreak.textContent = badgeOn && streak >= 1
      ? `连续同桌 ${streak} 天`
      : on
        ? '今天开一局点亮它吧'
        : '记录已关闭';
  }
  el.notesCard.classList.toggle('is-off', !on);
  el.btnNotesToggle.setAttribute('aria-pressed', String(on));
  el.btnNotesToggle.setAttribute('aria-label', on ? '关闭同桌小记记录' : '开启同桌小记记录');
  el.btnNotesToggle.title = on ? '同桌小记只存这台设备，点此可关闭' : '点此重新开启同桌小记（仅存本机）';
  el.notesToggleIcon.textContent = on ? '📝' : '🚫';
  el.notesToggleText.textContent = on ? '记录中' : '已关闭';
}
function refreshNotesSummary() {
  S.notesSummary = loadSummary(getNotesStorage(), dateKeyOf());
  renderNotesCard();
}
function onNotesToggle() {
  const wasOn = !S.notesSummary || S.notesSummary.enabled !== false;
  const next = !wasOn;
  setNotesEnabled(getNotesStorage(), next);
  refreshNotesSummary();
  sound(next ? 'success' : 'tap');
  showToast(next ? '已开启同桌小记（仅存本机，不记房码/网络/对手）' : '已关闭同桌小记记录：本局起不再写入（仅存本机）', next ? 'success' : 'info');
}
function copyTextViaSelection(text) {
  // 局域网明文 HTTP（非 secure context）回退：临时离屏节点 + 选区 + execCommand；不移动焦点
  let holder = null;
  try {
    holder = document.createElement('span');
    holder.textContent = text;
    holder.style.cssText = 'position:fixed;left:-9999px;top:0;opacity:0;white-space:pre;pointer-events:none;';
    document.body.appendChild(holder);
    const selection = window.getSelection();
    const range = document.createRange();
    range.selectNodeContents(holder);
    if (selection) {
      selection.removeAllRanges();
      selection.addRange(range);
    }
    const ok = document.execCommand('copy');
    if (selection) selection.removeAllRanges();
    return Boolean(ok);
  } catch {
    return false;
  } finally {
    if (holder && holder.parentNode) holder.parentNode.removeChild(holder);
  }
}
function buildInviteMessage(code) {
  const link = buildInviteLink(code);
  return `来喵爪同桌下五子棋呀～打开 ${link} 或输入 6 位房码 ${code}（同一 Wi-Fi）`;
}
async function onCopyInviteClick() {
  const code = S.room ? S.room.code : S.session ? S.session.code : '';
  if (!/^\d{6}$/.test(code)) return;
  const message = buildInviteMessage(code);
  let copied = false;
  try {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(message);
      copied = true;
    }
  } catch {
    copied = false;
  }
  if (!copied) copied = copyTextViaSelection(message);
  if (copied) {
    el.btnCopyInvite.textContent = '✅ 已复制邀请';
    sound('success');
    showToast('邀请已复制，发给同桌就能来下棋啦～', 'success');
  } else {
    sound('error');
    showToast('没能自动复制，请点「复制链接」或「复制房码」手动发送～', 'info');
  }
  clearTimeout(S.copyInviteResetTimer);
  S.copyInviteResetTimer = setTimeout(() => {
    el.btnCopyInvite.textContent = '📋 复制邀请';
  }, 1800);
}
function setHelpOpen(open) {
  S.helpOpen = Boolean(open);
  el.btnHelp.setAttribute('aria-expanded', String(S.helpOpen));
  el.helpPanel.hidden = !S.helpOpen;
}
function onHelpToggle() {
  setHelpOpen(!S.helpOpen);
  sound('tap');
}
async function onCopyCodeClick() {
  const code = S.room ? S.room.code : S.session ? S.session.code : '';
  if (!/^\d{6}$/.test(code)) return;
  let copied = false;
  try {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(code);
      copied = true;
    }
  } catch {
    copied = false;
  }
  if (!copied) {
    // 回退：选中 6 个房码数字并复制（不移动焦点）
    try {
      const selection = window.getSelection();
      const range = document.createRange();
      range.selectNodeContents(el.roomCodeBig);
      if (selection) {
        selection.removeAllRanges();
        selection.addRange(range);
      }
      copied = document.execCommand('copy');
    } catch {
      copied = false;
    }
  }
  if (copied) {
    el.btnCopyCode.textContent = '✅ 已复制房码';
    sound('success');
    showToast(`房码 ${code} 已复制，发给同桌或念给 TA 听吧～`, 'success');
  } else {
    sound('error');
    showToast(`房码已选中（${code}），请按 Ctrl/⌘+C 或长按复制～`, 'info');
  }
  clearTimeout(S.copyCodeResetTimer);
  S.copyCodeResetTimer = setTimeout(() => {
    el.btnCopyCode.textContent = '🔢 复制房码';
  }, 1800);
}

// ---------------------------------------------------------------------------
// 音效（离线 WebAudio；尊重静音开关；任何失败静默降级）
// ---------------------------------------------------------------------------
let audio = null;
try {
  audio = new PawSynthAudio(false);
} catch {
  audio = null;
}
function readSoundMuted() {
  try {
    return sessionStorage.getItem(SOUND_KEY) === '0';
  } catch {
    return false;
  }
}
function persistSoundMuted() {
  try {
    sessionStorage.setItem(SOUND_KEY, S.soundMuted ? '0' : '1');
  } catch {
    /* ignore */
  }
}
function applySoundUi() {
  if (audio) {
    try {
      audio.setMuted(S.soundMuted);
    } catch {
      /* ignore */
    }
  }
  el.btnSound.setAttribute('aria-pressed', String(!S.soundMuted));
  el.btnSound.setAttribute('aria-label', S.soundMuted ? '开启音效' : '关闭音效');
  el.btnSound.title = S.soundMuted ? '音效已关 · 点击开启' : '音效已开 · 点击静音';
  el.soundIcon.textContent = S.soundMuted ? '🔇' : '🔊';
}
function sound(name, arg) {
  if (S.soundMuted || !audio) return;
  try {
    switch (name) {
      case 'tap':
        audio.playBubble(430, 0.36);
        break;
      case 'place': {
        const scale = [523.25, 587.33, 659.25, 783.99, 880.0, 1046.5];
        const n = typeof arg === 'number' && arg >= 0 ? arg : 0;
        audio.playMarimba(scale[n % scale.length], 0.58);
        break;
      }
      case 'opp':
        audio.playBubble(338, 0.42);
        break;
      case 'start':
        audio.playComboNote(2);
        audio.playBubble(523.25, 0.32);
        break;
      case 'win':
        audio.playVictoryChord();
        break;
      case 'lose':
        audio.playSoftBump();
        audio.playMarimba(392.0, 0.42);
        break;
      case 'draw':
        audio.playSparkle();
        audio.playComboNote(4);
        break;
      case 'success':
        audio.playSparkle();
        break;
      case 'error':
        audio.playSoftBump();
        break;
      default:
        audio.playBubble(420, 0.34);
    }
  } catch {
    /* 音效失败不影响对局 */
  }
}

// ---------------------------------------------------------------------------
// 轻提示 / 连接状态 / 遮罩
// ---------------------------------------------------------------------------
function showToast(message, kind = 'info', duration = TOAST_MS) {
  el.toastText.textContent = message;
  el.toast.dataset.kind = kind;
  el.toast.classList.add('is-show');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {
    el.toast.classList.remove('is-show');
  }, duration);
}
function hideToast() {
  clearTimeout(toastTimer);
  el.toast.classList.remove('is-show');
}
function setConnection(next) {
  if (S.connection === next) {
    updateConnUi();
    return;
  }
  S.connection = next;
  updateConnUi();
  if (S.view === 'restoring') updateRestoreHint();
}
function updateConnUi() {
  const active = Boolean(S.session) && (S.view === 'room' || S.view === 'game');
  const online = S.connection === 'online';
  el.connPill.hidden = !active;
  el.connPill.dataset.state = online ? 'online' : 'reconnecting';
  el.connText.textContent = online ? '已连接' : '重连中…';
  el.connBanner.hidden = !(active && !online);
  if (active && !online) {
    el.connBannerText.textContent = S.view === 'game'
      ? '网络断开了，正在重连… 棋局已为你保留，请稍等'
      : '网络断开了，正在重连… 房间和房码都为你保留着';
  }
  el.app.dataset.conn = S.connection;
}
function updateRestoreHint() {
  if (S.view !== 'restoring') return;
  const elapsed = Date.now() - S.restoreStart;
  if (S.failedPolls === 0) {
    el.restoreHint.textContent = '稍等片刻，正在连接房间服务…';
  } else if (elapsed < 8000) {
    el.restoreHint.textContent = '网络有点慢，正在重试连接…';
  } else {
    el.restoreHint.textContent = '暂时连不上房间服务，正在继续重试… 请确认和房主连在同一个 Wi-Fi，且房间服务仍在运行。';
  }
}
function syncInert() {
  const modalOpen = el.finishOverlay.classList.contains('open') || el.leaveOverlay.classList.contains('open');
  try {
    el.main.inert = modalOpen;
    el.topbar.inert = modalOpen;
  } catch {
    /* 老浏览器无 inert，遮罩仍覆盖视觉与点击 */
  }
}
function openLeaveConfirm() {
  if (!S.session) return;
  const room = S.room;
  const host = S.seat === 0;
  let body = '离开后会回到首页，可以重新开一间房或加入别的房间。';
  if (room && room.status === 'playing') {
    body = host
      ? '你是房主，离开会直接关闭房间，对手会立刻收到通知，本局也会结束。'
      : '离开后你的席位会空出来，本局会结束；房主可以邀请新同桌重新入座。';
  } else if (room && room.status === 'waiting') {
    body = host ? '房间会被关闭，已经发出去的房码和链接都会失效。' : '离开后你的席位会空出来。';
  } else if (room && room.status === 'finished') {
    body = '离开房间后，这一局的棋席就收好啦；回首页可以再开一间房。';
  } else if (S.closedInfo) {
    body = '房间已经结束啦，离开后会回到首页。';
  }
  el.leaveBody.textContent = `${body} 按 Esc 或点「继续下棋」可以留在棋盘旁。`;
  el.leaveOverlay.classList.add('open');
  S.leaveOpen = true;
  syncInert();
}
function closeLeaveConfirm() {
  el.leaveOverlay.classList.remove('open');
  S.leaveOpen = false;
  syncInert();
}
function closeFinishOverlay() {
  el.finishOverlay.classList.remove('open');
  syncInert();
}

// ---------------------------------------------------------------------------
// 请求封装
// ---------------------------------------------------------------------------
async function apiFetch(path, options = {}) {
  const { method = 'GET', body = null, token = null, timeout = STATE_TIMEOUT_MS } = options;
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeout);
  try {
    const headers = { Accept: 'application/json' };
    if (token) headers['X-Room-Token'] = token;
    if (body !== null) headers['Content-Type'] = 'application/json';
    const res = await fetch(path, {
      method,
      headers,
      body: body !== null ? JSON.stringify(body) : undefined,
      cache: 'no-store',
      credentials: 'same-origin',
      signal: controller.signal,
    });
    let data = null;
    try {
      data = await res.json();
    } catch {
      data = null;
    }
    return { ok: res.ok && Boolean(data && data.ok === true), status: res.status, data: data || {}, networkError: false };
  } catch (err) {
    return { ok: false, status: 0, data: {}, networkError: true, aborted: Boolean(err && err.name === 'AbortError') };
  } finally {
    clearTimeout(timer);
  }
}
function describeError(code, status, fallbackMessage = '') {
  if (code && ERROR_TEXT[code]) return ERROR_TEXT[code];
  if (status === 429) return ERROR_TEXT.RATE_LIMITED;
  if (status === 0) return ERROR_TEXT.NETWORK;
  if (fallbackMessage) return fallbackMessage;
  return `操作没有成功（${code || `HTTP ${status}`}），请稍后再试～`;
}

// ---------------------------------------------------------------------------
// 房间状态归一化
// ---------------------------------------------------------------------------
function normalizeRoom(raw) {
  if (!raw || typeof raw !== 'object') return null;
  const boardRaw = Array.isArray(raw.board) && raw.board.length === 81 ? raw.board : null;
  const board = boardRaw ? boardRaw.map((v) => (v === 1 || v === 2 ? v : 0)) : Array(81).fill(0);
  const status = ['waiting', 'playing', 'finished', 'closed'].includes(raw.status) ? raw.status : 'waiting';
  const winner = raw.winner === 1 || raw.winner === 2 ? raw.winner : raw.winner === 0 ? 0 : null;
  const seatsRaw = Array.isArray(raw.seats) ? raw.seats : [];
  const seats = [0, 1].map((seat) => {
    const found = seatsRaw.find((s) => s && Number(s.seat) === seat) || {};
    return {
      seat,
      joined: Boolean(found.joined),
      name: typeof found.name === 'string' ? found.name : '',
      online: Boolean(found.online),
      lastSeenAgoMs: typeof found.lastSeenAgoMs === 'number' ? found.lastSeenAgoMs : null,
    };
  });
  const readyRaw = raw.rematch && Array.isArray(raw.rematch.ready) ? raw.rematch.ready : [];
  const rematchReady = readyRaw.map(Number).filter((n) => n === 0 || n === 1).sort((a, b) => a - b);
  const winLine = Array.isArray(raw.winLine) ? raw.winLine.map(Number).filter((n) => Number.isInteger(n) && n >= 0 && n < 81) : [];
  const lastMoveIdx = clampInt(raw.lastMoveIdx, -1, 80, -1);
  const currentColor = raw.currentColor === 2 ? 2 : 1;
  const version = Number.isFinite(Number(raw.version)) ? Math.max(0, Math.trunc(Number(raw.version))) : 0;
  const movesCount = Number.isFinite(Number(raw.movesCount))
    ? Math.max(0, Math.trunc(Number(raw.movesCount)))
    : board.reduce((acc, v) => acc + (v ? 1 : 0), 0);
  return {
    code: String(raw.code || ''),
    status,
    board,
    currentColor,
    version,
    lastMoveIdx,
    winner,
    winLine,
    endReason: typeof raw.endReason === 'string' ? raw.endReason : null,
    seats,
    rematchReady,
    createdAt: Number(raw.createdAt) || 0,
    finished: status === 'finished' || Boolean(raw.finished),
    movesCount,
  };
}
function deriveFirstColor(room) {
  // 依据「最后一手颜色 + 总手数奇偶」反推本局先手颜色；终局时服务端不切换 currentColor，故不能只看 currentColor。
  if (!room) return 1;
  const stones = room.board.reduce((acc, v) => acc + (v ? 1 : 0), 0);
  if (room.lastMoveIdx >= 0 && room.board[room.lastMoveIdx]) {
    const lastColor = room.board[room.lastMoveIdx];
    return stones % 2 === 1 ? lastColor : 3 - lastColor;
  }
  return room.currentColor;
}
function finishKeyOf(room) {
  return `${room.version}:${room.endReason || ''}:${room.winner === null || room.winner === undefined ? 'x' : room.winner}`;
}
function myTurnNow() {
  const room = S.room;
  return Boolean(room && room.status === 'playing' && S.seat !== null && room.currentColor === colorOfSeat(S.seat));
}

// ---------------------------------------------------------------------------
// 轮询（可见 250ms / 隐藏 700ms；失败指数退避并显示「重连中…」）
// ---------------------------------------------------------------------------
function stopPolling() {
  poll.generation += 1;
  if (poll.timer) {
    clearTimeout(poll.timer);
    poll.timer = 0;
  }
  poll.inFlight = false;
}
function schedulePoll(delay) {
  if (poll.timer) clearTimeout(poll.timer);
  poll.timer = setTimeout(() => {
    poll.timer = 0;
    pollTick();
  }, Math.max(0, delay));
}
function nextPollDelay() {
  if (S.failedPolls > 0) {
    if (document.hidden) return POLL_HIDDEN_RETRY_MS;
    return Math.min(POLL_RETRY_MAX_MS, POLL_RETRY_MIN_MS * Math.pow(2, Math.min(3, S.failedPolls - 1)));
  }
  return document.hidden ? POLL_HIDDEN_MS : POLL_VISIBLE_MS;
}
function startPolling(immediate = true) {
  stopPolling();
  schedulePoll(immediate ? 0 : nextPollDelay());
}
async function pollTick() {
  if (poll.inFlight) return;
  const session = S.session;
  if (!session || S.leaving) return;
  const gen = poll.generation;
  poll.inFlight = true;
  if (document.hidden) S.pollHiddenCount += 1;
  else S.pollVisibleCount += 1;
  S.pollCount += 1;
  const res = await apiFetch(`/api/room/state?code=${encodeURIComponent(session.code)}`, {
    token: session.token,
    timeout: STATE_TIMEOUT_MS,
  });
  if (gen !== poll.generation || S.leaving) {
    poll.inFlight = false;
    return;
  }
  poll.inFlight = false;
  if (res.ok && res.data && res.data.state) {
    S.failedPolls = 0;
    S.lastSyncAt = Date.now();
    setConnection('online');
    applyState(normalizeRoom(res.data.state), 'poll');
    schedulePoll(nextPollDelay());
    return;
  }
  if (res.networkError) {
    S.failedPolls += 1;
    setConnection('reconnecting');
    if (S.view === 'restoring') updateRestoreHint();
    schedulePoll(nextPollDelay());
    return;
  }
  const code = res.data && res.data.error ? res.data.error : '';
  if (code === 'ROOM_CLOSED') {
    handleRoomClosed('closed');
    return;
  }
  if (code === 'BAD_TOKEN' || code === 'ROOM_NOT_FOUND' || code === 'ROOM_EXPIRED' || res.status === 401 || res.status === 404) {
    handleRoomClosed(code === 'ROOM_NOT_FOUND' ? 'gone' : 'ended');
    return;
  }
  // 其他服务端错误：温和重试，不丢当前画面
  S.failedPolls += 1;
  setConnection('reconnecting');
  schedulePoll(nextPollDelay());
}

// ---------------------------------------------------------------------------
// 状态应用与视图切换
// ---------------------------------------------------------------------------
function applyState(next, source = 'poll') {
  if (!next || typeof next !== 'object') return;
  if (S.session && next.code && S.session.code !== next.code) return;
  const prev = S.room;
  const prevView = S.view;
  const prevStatus = prev ? prev.status : null;
  const wasRestoring = prevView === 'restoring';
  const prevBoard = prev ? prev.board : Array(81).fill(0);
  const mySeat = S.seat;
  const myColor = mySeat === null ? 0 : colorOfSeat(mySeat);

  // 找出新落下的棋子（用于音效与提示）
  const newStones = [];
  for (let i = 0; i < 81; i += 1) {
    if (next.board[i] && !prevBoard[i]) newStones.push(i);
  }

  S.room = next;

  // 乐观落子确认/失效
  if (S.optimistic) {
    if (next.version !== S.optimistic.version || next.board[S.optimistic.idx] !== 0) S.optimistic = null;
  }
  if (!next || next.status !== 'playing') {
    if (next.status !== 'finished') S.optimistic = null;
  }

  // 终局 key（用于判断是否刚刚进入终局 / 弹遮罩）
  let finishJustOpened = false;
  if (next.status === 'finished') {
    const key = finishKeyOf(next);
    if (S.finishKey !== key) {
      S.finishKey = key;
      finishJustOpened = true;
    }
  } else {
    if (S.finishKey && next.status === 'playing') {
      // 双方确认再来一局，新一局开始
      S.finishKey = null;
      S.noteInfo = null;
    } else if (next.status === 'waiting') {
      S.finishKey = null;
      S.noteInfo = null;
    }
  }
  if (finishJustOpened && (next.endReason === 'win' || next.endReason === 'draw')) {
    // 正常终局（win/draw）写入一次「同桌小记」；disconnect/abandoned 等异常中断不记
    recordNoteForFinish(next);
  }
  if (next.status === 'playing') S.closedInfo = null;

  // 视图
  let nextView = S.view;
  if (next.status === 'waiting') nextView = 'room';
  else if (next.status === 'playing' || next.status === 'finished') nextView = 'game';
  else if (next.status === 'closed') {
    handleRoomClosed('closed');
    return;
  }
  S.view = nextView;

  let toastMsg = '';
  let toastKind = 'info';
  if (wasRestoring) {
    toastMsg = nextView === 'game' ? '欢迎回来，棋局已经为你恢复好啦～' : '已回到房间，等同桌入座就能开局～';
    toastKind = 'success';
    S.failedPolls = 0;
    S.roomNotice = '';
    setConnection('online');
    sound('start');
  } else if (prevView === 'room' && nextView === 'game') {
    const firstColor = deriveFirstColor(next);
    const firstSeat = seatOfColor(firstColor);
    toastMsg = next.board.some((v) => v) || next.finished
      ? '对局开始！'
      : `${seatName(1)} 入座啦，对局开始 · 本局 ${playerLabel(firstSeat)}（${colorName(firstColor)}）先手`;
    toastKind = 'success';
    S.roomNotice = '';
    sound('start');
  } else if (prevView === 'game' && nextView === 'room') {
    if (prev && prev.endReason === 'disconnect') {
      S.roomNotice = '对手掉线离开了房间，本局判你获胜；把房码分享给新同桌，或等对手重新加入吧～';
      toastMsg = '对手掉线离开了房间，本局你获胜啦！';
      toastKind = 'success';
      sound('win');
    } else {
      S.roomNotice = '对手中途离开了房间，本局结束啦；把房码分享给新同桌就能继续对弈～';
      toastMsg = '对手离开了房间，房间继续为你保留～';
      sound('opp');
    }
  } else if (prevStatus === 'finished' && next.status === 'playing') {
    const firstColor = deriveFirstColor(next);
    const firstSeat = seatOfColor(firstColor);
    toastMsg = `新一局开始！本局 ${playerLabel(firstSeat)}（${colorName(firstColor)}）先手，先手已互换～`;
    toastKind = 'success';
    S.roomNotice = '';
    sound('start');
  }

  // 落子音效：自己的落子在点击时已响过；对手落子 / 追帧时轻响一次
  if (source !== 'optimistic' && next.status === 'playing' && newStones.length > 0) {
    const ownConfirmed = S.lastOwnMoveIdx >= 0 && newStones.length === 1 && newStones[0] === S.lastOwnMoveIdx && next.board[S.lastOwnMoveIdx] === myColor;
    if (!ownConfirmed) sound('opp');
  }
  if (next.status !== 'playing') S.lastOwnMoveIdx = -1;

  if (next.code && S.session && S.session.code === next.code) setUrlRoom(next.code);

  renderAll();

  if (finishJustOpened) {
    hideToast();
    playFinishSound(next);
  }
  if (toastMsg) showToast(toastMsg, toastKind);
}

function playFinishSound(room) {
  if (!room) return;
  if (room.endReason === 'draw') {
    sound('draw');
    return;
  }
  const myColor = S.seat === null ? 0 : colorOfSeat(S.seat);
  if (room.winner === myColor) sound('win');
  else sound('lose');
}

// ---------------------------------------------------------------------------
// 房间关闭 / 离开
// ---------------------------------------------------------------------------
function handleRoomClosed(kind) {
  stopPolling();
  hideToast();
  const wasView = S.view;
  const wasSeat = S.seat;
  clearSession();
  S.session = null;
  S.seat = null;
  S.optimistic = null;
  S.finishKey = null;
  S.rematchBusy = false;
  S.leaving = false;
  S.roomNotice = '';
  S.noteInfo = null;
  S.connection = 'idle';
  clearRoomNonce();
  el.btnCopyInvite.textContent = '📋 复制邀请';
  el.btnCopyCode.textContent = '🔢 复制房码';
  setUrlRoom('');
  updateConnUi();
  if (wasView === 'restoring' || wasView === 'lobby') {
    S.room = null;
    S.closedInfo = null;
    S.view = 'lobby';
    S.lastRenderSig = '';
    renderAll();
    resetLobbyInputs();
    setLobbyError(
      kind === 'closed'
        ? '房主已经关闭房间啦，回首页可以自己开一间房～'
        : '这间房已经结束或超时关闭啦，回首页重新开一间房就能继续下棋～'
    );
    sound('error');
    showToast('房间已结束，已回到首页', 'info');
    return;
  }
  // 正在对局 / 等待：用遮罩说明情况，背景保留上一帧
  S.closedInfo = { kind, wasHost: wasSeat === 0 };
  S.lastRenderSig = '';
  renderAll();
  sound('opp');
}
function goHomeFromClosed() {
  closeFinishOverlay();
  closeLeaveConfirm();
  S.closedInfo = null;
  S.room = null;
  S.session = null;
  S.seat = null;
  S.finishKey = null;
  S.noteInfo = null;
  S.optimistic = null;
  S.roomNotice = '';
  S.view = 'lobby';
  S.connection = 'idle';
  S.failedPolls = 0;
  S.lastRenderSig = '';
  clearRoomNonce();
  setUrlRoom('');
  resetLobbyInputs();
  setLobbyError('');
  refreshNotesSummary();
  renderAll();
  showToast('已回到首页，可以重新开一间房啦～', 'success');
}
function resetLobbyInputs() {
  el.codeInput.value = '';
  el.codeInput.classList.remove('is-filled', 'is-invalid');
  el.codeInput.removeAttribute('aria-invalid');
  el.prefillHint.hidden = true;
}
async function leaveRoom() {
  if (S.leaving) return;
  closeLeaveConfirm();
  const session = S.session;
  const wasHost = S.seat === 0;
  S.leaving = true;
  stopPolling();
  if (session) {
    try {
      await apiFetch('/api/room/leave', {
        method: 'POST',
        token: session.token,
        body: { code: session.code },
        timeout: 2500,
      });
    } catch {
      /* 离开失败（如房间已关闭/断网）也回首页，服务端会按 TTL 自清理 */
    }
  }
  clearSession();
  S.session = null;
  S.seat = null;
  S.room = null;
  S.optimistic = null;
  S.finishKey = null;
  S.closedInfo = null;
  S.rematchBusy = false;
  S.leaveOpen = false;
  S.roomNotice = '';
  S.noteInfo = null;
  S.view = 'lobby';
  S.connection = 'idle';
  S.failedPolls = 0;
  S.lastRenderSig = '';
  S.leaving = false;
  clearRoomNonce();
  closeFinishOverlay();
  closeLeaveConfirm();
  setUrlRoom('');
  resetLobbyInputs();
  setLobbyError('');
  el.btnCopyCode.textContent = '🔢 复制房码';
  el.btnCopyInvite.textContent = '📋 复制邀请';
  refreshNotesSummary();
  updateConnUi();
  renderAll();
  showToast(wasHost ? '房间已关闭，欢迎再开一间～' : '已离开房间，欢迎再来～', 'success');
  sound('tap');
}
function onRestoreHome() {
  stopPolling();
  clearSession();
  S.session = null;
  S.seat = null;
  S.room = null;
  S.optimistic = null;
  S.finishKey = null;
  S.noteInfo = null;
  S.closedInfo = null;
  S.roomNotice = '';
  S.view = 'lobby';
  S.connection = 'idle';
  S.failedPolls = 0;
  S.lastRenderSig = '';
  clearRoomNonce();
  setUrlRoom('');
  resetLobbyInputs();
  setLobbyError('');
  refreshNotesSummary();
  updateConnUi();
  renderAll();
  showToast('已返回首页，可以重新开一间房或加入别的房间～', 'info');
}

// ---------------------------------------------------------------------------
// 大厅：开房 / 加入 / 错误
// ---------------------------------------------------------------------------
function setLobbyError(message) {
  if (message) {
    el.lobbyErrorText.textContent = message;
    el.lobbyError.hidden = false;
  } else {
    el.lobbyErrorText.textContent = '';
    el.lobbyError.hidden = true;
  }
}
function setBusy(action) {
  S.busyAction = action;
  if (action === 'create') {
    el.btnCreate.classList.add('is-busy');
    el.btnCreate.setAttribute('aria-busy', 'true');
    el.btnCreate.textContent = '🏠 正在铺开茶席…';
  } else {
    el.btnCreate.classList.remove('is-busy');
    el.btnCreate.removeAttribute('aria-busy');
    el.btnCreate.textContent = '🏠 开一间房';
  }
  if (action === 'join') {
    el.btnJoin.classList.add('is-busy');
    el.btnJoin.setAttribute('aria-busy', 'true');
    el.btnJoin.textContent = '🚪 正在入座…';
  } else {
    el.btnJoin.classList.remove('is-busy');
    el.btnJoin.removeAttribute('aria-busy');
    el.btnJoin.textContent = '🚪 加入房间';
  }
}
async function onCreateClick() {
  if (S.busyAction) return;
  setLobbyError('');
  setBusy('create');
  sound('tap');
  const res = await apiFetch('/api/room/create', {
    method: 'POST',
    body: { name: DEFAULT_NAMES[0] },
    timeout: ACTION_TIMEOUT_MS,
  });
  setBusy('');
  if (res.ok && res.data && res.data.code && res.data.token) {
    const session = {
      code: String(res.data.code),
      token: String(res.data.token),
      seat: 0,
      name: DEFAULT_NAMES[0],
    };
    writeSession(session);
    S.session = session;
    S.seat = 0;
    S.room = normalizeRoom(res.data.state);
    S.optimistic = null;
    S.finishKey = null;
    S.closedInfo = null;
    S.roomNotice = '';
    S.failedPolls = 0;
    S.leaving = false;
    S.lastRenderSig = '';
    S.view = S.room && (S.room.status === 'playing' || S.room.status === 'finished') ? 'game' : 'room';
    S.connection = 'online';
    S.lastSyncAt = Date.now();
    setUrlRoom(session.code);
    sound('start');
    updateConnUi();
    renderAll();
    startPolling(false);
    showToast('房间开好啦！把房码或链接分享给同桌吧～', 'success');
    return;
  }
  if (res.networkError) {
    setConnection('idle');
    const msg = ERROR_TEXT.NETWORK;
    setLobbyError(msg);
    showToast('连不上房间服务，请检查服务是否已启动～', 'error');
    sound('error');
    return;
  }
  const code = res.data && res.data.error ? res.data.error : '';
  const msg = describeError(code, res.status, res.data && typeof res.data.message === 'string' ? res.data.message : '');
  setLobbyError(msg);
  showToast(msg, 'error');
  sound('error');
}
async function onJoinSubmit(event) {
  if (event) event.preventDefault();
  if (S.busyAction) return;
  const code = el.codeInput.value.trim();
  if (!/^\d{6}$/.test(code)) {
    el.codeInput.classList.add('is-invalid');
    el.codeInput.setAttribute('aria-invalid', 'true');
    setLobbyError(ERROR_TEXT.INVALID_CODE);
    showToast('房码要 6 位数字哦～', 'info');
    sound('error');
    return;
  }
  setLobbyError('');
  el.codeInput.classList.remove('is-invalid');
  el.codeInput.removeAttribute('aria-invalid');
  setBusy('join');
  sound('tap');
  const res = await apiFetch('/api/room/join', {
    method: 'POST',
    body: { code, name: DEFAULT_NAMES[1] },
    timeout: ACTION_TIMEOUT_MS,
  });
  setBusy('');
  if (res.ok && res.data && res.data.code && res.data.token) {
    const session = {
      code: String(res.data.code),
      token: String(res.data.token),
      seat: 1,
      name: DEFAULT_NAMES[1],
    };
    writeSession(session);
    S.session = session;
    S.seat = 1;
    S.room = normalizeRoom(res.data.state);
    S.optimistic = null;
    S.finishKey = null;
    S.closedInfo = null;
    S.roomNotice = '';
    S.failedPolls = 0;
    S.leaving = false;
    S.lastRenderSig = '';
    S.view = S.room && S.room.status === 'waiting' ? 'room' : 'game';
    S.connection = 'online';
    S.lastSyncAt = Date.now();
    setUrlRoom(session.code);
    el.prefillHint.hidden = true;
    sound('start');
    updateConnUi();
    renderAll();
    startPolling(false);
    showToast('入座成功！对局开始 · 黑方先手，请多指教～', 'success');
    return;
  }
  if (res.networkError) {
    const msg = ERROR_TEXT.NETWORK;
    setLobbyError(msg);
    el.codeInput.classList.add('is-invalid');
    showToast('连不上房间服务，请检查服务是否已启动～', 'error');
    sound('error');
    return;
  }
  const errCode = res.data && res.data.error ? res.data.error : '';
  const msg = describeError(errCode, res.status, res.data && typeof res.data.message === 'string' ? res.data.message : '');
  setLobbyError(msg);
  el.codeInput.classList.add('is-invalid');
  el.codeInput.setAttribute('aria-invalid', 'true');
  showToast(msg, 'error');
  sound('error');
}

// ---------------------------------------------------------------------------
// 落子 / 再来一局 / 复制 / 音效 / 规则
// ---------------------------------------------------------------------------
function onCellClick(idx) {
  const room = S.room;
  if (!room || !S.session || S.leaving) return;
  if (room.status !== 'playing') {
    showToast('本局已经结束啦，看看结果吧～', 'info');
    return;
  }
  if (S.optimistic) {
    showToast('上一步还在路上，稍等一下下～', 'info');
    return;
  }
  const myColor = colorOfSeat(S.seat);
  if (room.currentColor !== myColor) {
    showToast(`还没轮到你哦，等 ${seatName(1 - S.seat)} 落子吧～`, 'info');
    sound('error');
    return;
  }
  if (idx < 0 || idx > 80 || !Number.isInteger(idx)) return;
  if (room.board[idx] !== 0) {
    showToast('这格已经有爪子啦，换一格试试～', 'info');
    sound('error');
    return;
  }
  // 乐观反馈：先落一颗半透明爪印，再以服务端快照为准
  S.optimistic = { idx, version: room.version, color: myColor };
  S.lastOwnMoveIdx = idx;
  sound('place', room.movesCount);
  renderAll();
  submitMove(idx, room.version, myColor);
}
async function submitMove(idx, version, myColor) {
  const session = S.session;
  if (!session) return;
  const res = await apiFetch('/api/room/move', {
    method: 'POST',
    token: session.token,
    body: { code: session.code, idx, version },
    timeout: ACTION_TIMEOUT_MS,
  });
  if (S.leaving || !S.session || S.session.token !== session.token) return;
  if (res.ok && res.data && res.data.state) {
    S.lastOwnMoveIdx = idx;
    applyState(normalizeRoom(res.data.state), 'move-ok');
    schedulePoll(40);
    return;
  }
  if (res.networkError) {
    S.optimistic = null;
    S.lastOwnMoveIdx = -1;
    showToast('网络有点晃，这一步没发出去，已帮你对齐最新棋局～', 'info');
    sound('error');
    renderAll();
    schedulePoll(0);
    return;
  }
  const code = res.data && res.data.error ? res.data.error : '';
  S.optimistic = null;
  S.lastOwnMoveIdx = -1;
  if (res.data && res.data.state) applyState(normalizeRoom(res.data.state), 'move-err');
  else renderAll();
  if (code === 'ROOM_CLOSED') {
    handleRoomClosed('closed');
    return;
  }
  if (code === 'BAD_TOKEN' || code === 'ROOM_NOT_FOUND' || code === 'ROOM_EXPIRED') {
    handleRoomClosed(code === 'ROOM_NOT_FOUND' ? 'gone' : 'ended');
    return;
  }
  let msg = describeError(code, res.status, res.data && typeof res.data.message === 'string' ? res.data.message : '');
  if (code === 'NOT_YOUR_TURN') msg = '还没轮到你哦，等对手落子吧～';
  else if (code === 'STALE_VERSION') msg = '棋盘刚刚更新啦，已经同步到最新棋局～';
  else if (code === 'CELL_OCCUPIED') msg = '这格已经有爪子啦，换一格试试～';
  else if (code === 'GAME_OVER') msg = '本局已经结束啦，看看结果吧～';
  showToast(msg, 'info');
  sound('error');
  schedulePoll(40);
}
async function onRematchClick() {
  if (S.closedInfo) {
    goHomeFromClosed();
    return;
  }
  const room = S.room;
  const session = S.session;
  if (!room || !session || room.status !== 'finished' || S.rematchBusy) return;
  const mySeat = S.seat;
  const oppSeat = 1 - mySeat;
  if (room.rematchReady.includes(mySeat)) {
    showToast('你已经准备好啦，等对手确认后自动开局～', 'info');
    return;
  }
  S.rematchBusy = true;
  el.btnRematch.setAttribute('aria-busy', 'true');
  sound('tap');
  const res = await apiFetch('/api/room/rematch', {
    method: 'POST',
    token: session.token,
    body: { code: session.code },
    timeout: ACTION_TIMEOUT_MS,
  });
  S.rematchBusy = false;
  el.btnRematch.removeAttribute('aria-busy');
  if (S.leaving || !S.session || S.session.token !== session.token) return;
  if (res.ok && res.data && res.data.state) {
    const next = normalizeRoom(res.data.state);
    applyState(next, 'rematch');
    schedulePoll(40);
    if (next.status === 'finished' && next.rematchReady.includes(mySeat) && !next.rematchReady.includes(oppSeat)) {
      sound('success');
      showToast('已准备！等对手确认后自动开局～', 'success');
    }
    return;
  }
  if (res.networkError) {
    showToast('网络有点晃，再来一局没发出去，请再点一次～', 'info');
    sound('error');
    schedulePoll(0);
    return;
  }
  const code = res.data && res.data.error ? res.data.error : '';
  if (res.data && res.data.state) applyState(normalizeRoom(res.data.state), 'rematch-err');
  if (code === 'ROOM_CLOSED') {
    handleRoomClosed('closed');
    return;
  }
  if (code === 'BAD_TOKEN' || code === 'ROOM_NOT_FOUND') {
    handleRoomClosed(code === 'ROOM_NOT_FOUND' ? 'gone' : 'ended');
    return;
  }
  showToast(describeError(code, res.status, res.data && typeof res.data.message === 'string' ? res.data.message : ''), 'info');
  sound('error');
  schedulePoll(40);
}
async function onCopyClick() {
  const code = S.room ? S.room.code : S.session ? S.session.code : '';
  if (!/^\d{6}$/.test(code)) return;
  const link = buildInviteLink(code);
  let copied = false;
  try {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(link);
      copied = true;
    }
  } catch {
    copied = false;
  }
  if (!copied) {
    // 局域网明文 HTTP 通常不是 secure context：退回选区 + 复制命令，不移动焦点
    try {
      const selection = window.getSelection();
      const range = document.createRange();
      range.selectNodeContents(el.inviteLinkText);
      if (selection) {
        selection.removeAllRanges();
        selection.addRange(range);
      }
      copied = document.execCommand('copy');
    } catch {
      copied = false;
    }
  }
  if (copied) {
    el.btnCopy.textContent = '✅ 已复制';
    sound('success');
    showToast('邀请链接已复制，发给同桌就能入座～', 'success');
  } else {
    sound('error');
    showToast('没能自动复制，链接已选中，请按 Ctrl/⌘+C 或长按复制～', 'info');
  }
  clearTimeout(S.copyResetTimer);
  S.copyResetTimer = setTimeout(() => {
    el.btnCopy.textContent = '📋 复制链接';
  }, 1800);
}
function setRulesOpen(open) {
  S.rulesOpen = Boolean(open);
  el.btnRules.setAttribute('aria-expanded', String(S.rulesOpen));
  el.rulesPanel.hidden = !S.rulesOpen;
}
function onRulesToggle() {
  setRulesOpen(!S.rulesOpen);
  sound('tap');
}
function onSoundToggle() {
  S.soundMuted = !S.soundMuted;
  applySoundUi();
  persistSoundMuted();
  if (!S.soundMuted) sound('tap');
}

// ---------------------------------------------------------------------------
// 渲染：大厅 / 恢复 / 房间
// ---------------------------------------------------------------------------
function renderAll() {
  const sig = JSON.stringify({
    view: S.view,
    conn: S.connection,
    seat: S.seat,
    status: S.room ? S.room.status : null,
    version: S.room ? S.room.version : null,
    board: S.room ? S.room.board : null,
    currentColor: S.room ? S.room.currentColor : null,
    lastMoveIdx: S.room ? S.room.lastMoveIdx : null,
    winner: S.room ? S.room.winner : null,
    winLine: S.room ? S.room.winLine : null,
    endReason: S.room ? S.room.endReason : null,
    movesCount: S.room ? S.room.movesCount : null,
    seats: S.room ? S.room.seats.map((s) => [s.seat, s.joined, s.name, s.online]) : null,
    ready: S.room ? S.room.rematchReady : null,
    optimistic: S.optimistic ? S.optimistic.idx : -1,
    finishKey: S.finishKey,
    closed: S.closedInfo ? S.closedInfo.kind : null,
    note: S.noteInfo ? [S.noteInfo.key, S.noteInfo.reason, S.noteInfo.recorded, S.noteInfo.line] : null,
    notes: S.notesSummary ? [S.notesSummary.enabled, S.notesSummary.today.games, S.notesSummary.total.games, S.notesSummary.total.wins, S.notesSummary.total.losses, S.notesSummary.total.draws] : null,
  });
  if (sig === S.lastRenderSig) {
    updateConnUi();
    return;
  }
  S.lastRenderSig = sig;
  el.app.dataset.view = S.view;
  el.viewLobby.hidden = S.view !== 'lobby';
  el.viewRestoring.hidden = S.view !== 'restoring';
  el.viewRoom.hidden = S.view !== 'room';
  el.viewGame.hidden = S.view !== 'game';
  updateConnUi();
  renderNotesCard();
  if (S.view === 'restoring') {
    el.restoreCode.textContent = S.session ? S.session.code : '------';
    updateRestoreHint();
  }
  if (S.view === 'room') renderRoom();
  if (S.view === 'game') renderGame();
  if (S.view === 'lobby') renderFinishOverlay();
  else renderFinishOverlay();
}

function renderRoom() {
  const room = S.room;
  const code = room ? room.code : S.session ? S.session.code : '';
  renderCodeDigits(code);
  el.miniCode.textContent = code || '------';
  el.inviteLinkText.textContent = /^\d{6}$/.test(code) ? buildInviteLink(code) : '';
  if (!room) return;
  const abandoned = room.endReason === 'abandoned';
  const notice = S.roomNotice || (abandoned ? '对手中途离开了房间，已经为你保留好房码；把链接或 6 位房码分享给新同桌就能继续对弈～' : '');
  el.roomStatusTag.textContent = notice ? '等待新同桌' : '等待入座';
  el.waitingText.textContent = notice ? '等待新同桌加入…' : '等待同桌加入…';
  el.roomNotice.hidden = !notice;
  if (notice) el.roomNoticeText.textContent = notice;
  el.roomSeats.innerHTML = [0, 1].map((seat) => roomSeatCardHtml(seat)).join('');
  el.btnLeaveRoom.setAttribute('aria-label', S.seat === 0 ? '离开房间并关闭房间' : '离开房间');
}
function buildCodeDigits() {
  const frag = document.createDocumentFragment();
  for (let i = 0; i < 6; i += 1) {
    const span = document.createElement('span');
    span.className = 'code-digit is-empty';
    span.textContent = '·';
    frag.appendChild(span);
  }
  el.roomCodeBig.replaceChildren(frag);
}
function renderCodeDigits(code) {
  const digits = /^\d{6}$/.test(code || '') ? code : '';
  const spans = el.roomCodeBig.querySelectorAll('.code-digit');
  for (let i = 0; i < 6; i += 1) {
    const span = spans[i];
    if (!span) continue;
    const ch = digits ? digits[i] : '·';
    if (span.textContent !== ch) span.textContent = ch;
    span.classList.toggle('is-empty', !digits);
  }
  el.roomCodeBig.setAttribute('aria-label', digits ? `6 位房间码：${digits.split('').join(' ')}` : '6 位房间码');
}
function avatarMarkup(seat, empty) {
  const avatar = empty ? AVATAR_SRC[2] : AVATAR_SRC[seat] || AVATAR_SRC[0];
  const stone = STONE_SRC[seat + 1];
  return `<span class="seat-avatar"><img class="avatar-img" src="${avatar}" alt="" draggable="false" /><img class="seat-stone" src="${stone}" alt="" draggable="false" /></span>`;
}
function roomSeatCardHtml(seat) {
  if (!S.room) return '';
  const s = S.room.seats[seat];
  const empty = !s.joined;
  const offline = s.joined && !s.online;
  const name = empty ? '等一位同桌' : seatName(seat);
  const role = seat === 0 ? '房主 · 黑爪' : '来宾 · 白爪';
  const stateText = empty ? '等待入座' : offline ? '离线' : '在线';
  const isMe = S.seat === seat;
  return `<div class="seat-card${empty ? ' is-waiting' : ''}${s.online ? ' is-online' : ''}" data-seat="${seat}" data-online="${s.online ? '1' : '0'}" data-joined="${s.joined ? '1' : '0'}">${avatarMarkup(seat, empty)}<span class="seat-text"><span class="seat-name">${esc(name)}${isMe && !empty ? '<span class="you-tag">你</span>' : ''}</span><span class="seat-role">${role} · ${stateText}</span></span></div>`;
}

// ---------------------------------------------------------------------------
// 渲染：对局
// ---------------------------------------------------------------------------
function buildBoard() {
  const frag = document.createDocumentFragment();
  cells = [];
  for (let i = 0; i < 81; i += 1) {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'cell';
    btn.dataset.idx = String(i);
    btn.dataset.stone = '';
    btn.dataset.pending = '';
    btn.tabIndex = -1;
    btn.setAttribute('aria-label', `第 ${Math.floor(i / 9) + 1} 行第 ${(i % 9) + 1} 列，空位`);
    btn.setAttribute('aria-disabled', 'true');
    btn.addEventListener('click', () => onCellClick(i));
    cells.push(btn);
    frag.appendChild(btn);
  }
  el.boardCells.replaceChildren(frag);
}
function seatChipHtml(seat) {
  if (!S.room) return '';
  const s = S.room.seats[seat];
  const empty = !s.joined;
  const offline = s.joined && !s.online;
  const isTurn = S.room.status === 'playing' && S.room.currentColor === seat + 1;
  const isMe = S.seat === seat;
  const name = empty ? '等一位同桌' : seatName(seat);
  const role = seat === 0 ? '房主 · 黑爪' : '来宾 · 白爪';
  const stateLabel = empty ? '等待入座' : offline ? '离线' : '在线';
  const aria = `${name}，${role}${isMe && !empty ? '，是你' : ''}，${stateLabel}${isTurn ? '，轮到落子' : ''}`;
  return `<div class="seat-chip${isTurn ? ' is-turn' : ''}${empty ? ' is-empty' : ''}${offline ? ' is-offline' : ''}" data-seat="${seat}" data-turn="${isTurn ? '1' : '0'}" data-online="${s.online ? '1' : '0'}" data-joined="${s.joined ? '1' : '0'}" aria-label="${esc(aria)}">${avatarMarkup(seat, empty)}<span class="seat-text"><span class="seat-name">${esc(name)}${isMe && !empty ? '<span class="you-tag">你</span>' : ''}</span><span class="seat-role">${role}</span></span>${offline ? '<span class="seat-offline-tag">离线</span>' : ''}<span class="seat-turn" aria-hidden="true"></span></div>`;
}
function renderGame() {
  const room = S.room;
  if (!room) return;
  const mySeat = S.seat;
  const myColor = mySeat === null ? 0 : colorOfSeat(mySeat);
  const playing = room.status === 'playing';
  const myTurn = playing && myColor !== 0 && room.currentColor === myColor;
  const pendingIdx = S.optimistic ? S.optimistic.idx : -1;
  const firstColor = deriveFirstColor(room);
  const firstSeat = seatOfColor(firstColor);
  const firstLabel = `${playerLabel(firstSeat)}（${colorName(firstColor)}）`;

  // 席位
  el.seatsBar.innerHTML = [0, 1].map((seat) => seatChipHtml(seat)).join('');
  el.miniCode.textContent = room.code || '------';
  el.firstMoverText.textContent = firstLabel;
  el.ruleHint.hidden = false;

  // 回合横幅
  if (playing) {
    const curColor = room.currentColor;
    const curSeat = seatOfColor(curColor);
    const moveNo = room.movesCount + 1;
    el.turnStone.src = STONE_SRC[curColor];
    el.turnMoveNo.textContent = `第 ${moveNo} 手`;
    if (myTurn) {
      el.turnBanner.dataset.turn = 'me';
      el.turnMain.textContent = `轮到你落子啦 · 落${colorName(myColor)}`;
      el.turnSub.textContent = `本局 ${firstLabel}先手`;
    } else {
      el.turnBanner.dataset.turn = 'opp';
      el.turnMain.textContent = `等 ${playerLabel(curSeat)} 落${colorName(curColor)}…`;
      el.turnSub.textContent = `本局 ${firstLabel}先手`;
    }
  } else if (room.status === 'finished') {
    el.turnBanner.dataset.turn = 'ended';
    el.turnStone.src = room.winner === 1 || room.winner === 2 ? STONE_SRC[room.winner] : TEACUP_SRC;
    el.turnMain.textContent = room.endReason === 'draw' ? '本局平局 · 满盘和气' : room.endReason === 'disconnect' ? '本局结束 · 对手掉线' : '本局结束啦 · 看看结果';
    el.turnSub.textContent = `共 ${room.movesCount} 手 · 本局 ${firstLabel}先手`;
    el.turnMoveNo.textContent = `共 ${room.movesCount} 手`;
  } else {
    el.turnBanner.dataset.turn = 'wait';
    el.turnStone.src = STONE_SRC[1];
    el.turnMain.textContent = '等待开局…';
    el.turnSub.textContent = '黑方先手 · 连成 5 爪即胜';
    el.turnMoveNo.textContent = '第 1 手';
  }

  // 棋盘
  el.board.classList.toggle('is-my-turn', myTurn && !S.optimistic);
  el.board.dataset.myTurn = myTurn && !S.optimistic ? 'true' : 'false';
  el.board.dataset.stones = String(room.board.reduce((acc, v) => acc + (v ? 1 : 0), 0));
  el.board.dataset.last = String(room.lastMoveIdx);
  el.board.setAttribute(
    'aria-label',
    `9×9 五子棋棋盘，当前第 ${room.movesCount} 手，${playing ? (myTurn ? '轮到你落子' : `等 ${playerLabel(seatOfColor(room.currentColor))} 落子`) : '本局已结束'}。Tab 选格，Enter 或空格落子`
  );
  const winSet = new Set(room.winLine);
  for (let i = 0; i < 81; i += 1) {
    const cell = cells[i];
    const stone = room.board[i];
    const isPending = pendingIdx === i && stone === 0;
    const isLast = room.lastMoveIdx === i && stone !== 0;
    const isWin = winSet.has(i);
    const canTab = playing && stone === 0 && myTurn && pendingIdx < 0 && !S.optimistic;
    const wantStone = stone ? String(stone) : '';
    const wantPending = isPending ? '1' : '';
    if (cell.dataset.stone !== wantStone || cell.dataset.pending !== wantPending) {
      cell.dataset.stone = wantStone;
      cell.dataset.pending = wantPending;
      if (stone) {
        cell.innerHTML = `<img class="stone stone-${stone === 1 ? 'black' : 'white'}" src="${STONE_SRC[stone]}" alt="" draggable="false" />`;
      } else if (isPending) {
        cell.innerHTML = `<img class="stone stone-${myColor === 1 ? 'black' : 'white'} is-pending" src="${STONE_SRC[myColor] || STONE_SRC[1]}" alt="" draggable="false" />`;
      } else {
        cell.replaceChildren();
      }
    }
    cell.classList.toggle('has-stone', stone !== 0);
    cell.classList.toggle('is-last', isLast);
    cell.classList.toggle('is-win', isWin);
    cell.dataset.last = isLast ? '1' : '';
    cell.dataset.win = isWin ? '1' : '';
    if (cell.tabIndex !== (canTab ? 0 : -1)) cell.tabIndex = canTab ? 0 : -1;
    cell.setAttribute('aria-disabled', canTab ? 'false' : 'true');
    const row = Math.floor(i / 9) + 1;
    const col = (i % 9) + 1;
    const label = stone ? `第 ${row} 行第 ${col} 列，${colorName(stone)}（${playerLabel(seatOfColor(stone))}）` : `第 ${row} 行第 ${col} 列，空位`;
    if (cell.getAttribute('aria-label') !== label) cell.setAttribute('aria-label', label);
  }
  updateWinLine(room.winLine, room.status === 'finished');

  // 最后一步
  if (room.lastMoveIdx >= 0 && room.board[room.lastMoveIdx]) {
    const idx = room.lastMoveIdx;
    const color = room.board[idx];
    el.lastMoveChip.textContent = `🕘 最后一步：${playerLabel(seatOfColor(color))} · ${colorName(color)} · 第 ${Math.floor(idx / 9) + 1} 行第 ${(idx % 9) + 1} 列`;
  } else {
    el.lastMoveChip.textContent = '🕘 最后一步：等待第一手落子';
  }
  el.btnLeaveGame.setAttribute('aria-label', '离开房间');
}
function updateWinLine(winLine, finished) {
  if (!finished || !Array.isArray(winLine) || winLine.length < 5) {
    el.winGlowLine.setAttribute('opacity', '0');
    el.winLineSvg.setAttribute('opacity', '0');
    return;
  }
  const pts = winLine.map((i) => ({ x: ((i % 9) + 0.5) * 100, y: (Math.floor(i / 9) + 0.5) * 100 }));
  let a = pts[0];
  let b = pts[pts.length - 1];
  let best = -1;
  for (let i = 0; i < pts.length; i += 1) {
    for (let j = i + 1; j < pts.length; j += 1) {
      const dx = pts[i].x - pts[j].x;
      const dy = pts[i].y - pts[j].y;
      const d = dx * dx + dy * dy;
      if (d > best) {
        best = d;
        a = pts[i];
        b = pts[j];
      }
    }
  }
  const len = Math.sqrt(best) || 1;
  const ux = (b.x - a.x) / len;
  const uy = (b.y - a.y) / len;
  const ext = 12;
  const x1 = a.x - ux * ext;
  const y1 = a.y - uy * ext;
  const x2 = b.x + ux * ext;
  const y2 = b.y + uy * ext;
  for (const line of [el.winGlowLine, el.winLineSvg]) {
    line.setAttribute('x1', x1.toFixed(1));
    line.setAttribute('y1', y1.toFixed(1));
    line.setAttribute('x2', x2.toFixed(1));
    line.setAttribute('y2', y2.toFixed(1));
  }
  el.winGlowLine.setAttribute('opacity', '0.46');
  el.winLineSvg.setAttribute('opacity', '0.96');
}

// ---------------------------------------------------------------------------
// 渲染：终局遮罩
// ---------------------------------------------------------------------------
function renderFinishOverlay() {
  if (S.closedInfo) {
    const kind = S.closedInfo.kind;
    const iAmHost = S.closedInfo.wasHost === true || S.seat === 0;
    el.finishCard.dataset.mode = 'closed';
    el.finishKicker.textContent = '竹庭对弈 · 房间结束';
    el.finishTitle.textContent = kind === 'closed' ? (iAmHost ? '房间已结束啦' : '房主已关闭房间') : '这间房已经结束啦';
    el.finishTitle.classList.remove('is-win');
    el.finishSub.textContent = kind === 'closed'
      ? (iAmHost
        ? '房间已经自动收拾干净啦（长时间无人加入或已结束）；回首页可以重新开一间房。'
        : '谢谢你陪下这一局～回首页可以自己开一间房，或请房主重新开房。')
      : '房间可能已经超时或被关闭啦，回首页重新开一间房就能继续下棋。';
    el.finishMeta.hidden = false;
    el.finishMeta.textContent = '房间已结束';
    el.finishSticker.src = STICKER_SRC;
    el.finishBadgeImg.src = TEACUP_SRC;
    el.finishRematchHint.textContent = '';
    el.finishRematchHint.className = 'finish-rematch-hint';
    el.btnRematch.hidden = true;
    el.btnRematch.removeAttribute('aria-disabled');
    el.btnLeaveFinish.textContent = '🏠 返回首页';
    el.btnLeaveFinish.className = 'btn btn-amber btn-lg';
    el.finishNote.hidden = true;
    el.finishNoteLine.hidden = true;
    el.finishNoteLine.textContent = '';
    el.finishNoteLine.classList.remove('is-off');
    el.finishOverlay.classList.add('open');
    syncInert();
    return;
  }
  const room = S.room;
  if (!room || room.status !== 'finished' || !S.session) {
    closeFinishOverlay();
    return;
  }
  const mySeat = S.seat;
  const myColor = colorOfSeat(mySeat);
  const oppSeat = 1 - mySeat;
  const oppName = playerLabel(oppSeat);
  const oppJoined = room.seats[oppSeat].joined;
  const oppOnline = room.seats[oppSeat].online;
  const reason = room.endReason;
  const winner = room.winner === 1 || room.winner === 2 ? room.winner : null;
  const total = room.movesCount || room.board.reduce((acc, v) => acc + (v ? 1 : 0), 0);
  const winnerName = winner ? playerLabel(seatOfColor(winner)) : oppName;
  // R2：胜/负/平各 4 条温暖短句，按 (total.games + 2 × version) 轮换（每局 +3，与 4 互素 → 连续对局轮遍 4 条）
  const warmIndex = (S.notesSummary && S.notesSummary.total ? S.notesSummary.total.games : 0) + (room.version || 0) * 2;
  const warmFor = (o) => finishWarmCopy(o, warmIndex) || null;
  let mode = 'win';
  let title = '';
  let sub = '';
  let meta = '';
  let badge = STONE_SRC[winner || 1];
  let canRematch = false;
  let rematchHint = '';
  let note = '';

  if (reason === 'draw') {
    mode = 'draw';
    const warm = warmFor('draw');
    title = warm ? warm.title : '满盘和气 · 平局！';
    sub = warm ? warm.sub : '81 格落满啦，棋逢对手将遇良才～喝口茶再来一局，分个高下吧。';
    meta = `共 ${total} 手 · 满盘平局`;
    badge = TEACUP_SRC;
    canRematch = oppJoined;
    note = '再来一局需要双方都点「再来一局」，开局后先手自动互换。';
  } else if (reason === 'disconnect') {
    mode = 'disconnect';
    if (winner === myColor) {
      title = '对手掉线了 · 本局你获胜';
      sub = '对手掉线超时，本局判你获胜。等对手回到棋盘旁，就可以再来一局～';
    } else {
      title = '你掉线太久啦 · 本局判对手获胜';
      sub = '掉线超时，本局判对手获胜。回首页可以重新开一间房，再来过～';
    }
    meta = `共 ${total} 手 · 断线终局`;
    badge = winner ? STONE_SRC[winner] : TEACUP_SRC;
    canRematch = oppJoined && oppOnline;
    note = canRematch ? '对手已经回来啦，双方都点「再来一局」即可重开，先手自动互换。' : '对手暂时不在线；等对手回来，或先离开房间回首页。';
  } else if (reason === 'abandoned') {
    mode = 'abandoned';
    title = '对手离开了房间';
    sub = '对手中途离开，本局结束啦。回首页可以重新开一间房，或邀请新同桌～';
    meta = `共 ${total} 手 · 对手离开`;
    badge = TEACUP_SRC;
    canRematch = false;
  } else {
    mode = 'win';
    if (winner === myColor) {
      const warm = warmFor('win');
      title = warm ? warm.title : '五爪连珠 · 你赢啦！';
      sub = warm ? warm.sub : '好漂亮的一手五连！茶还温着，再来一局可好？';
    } else {
      const warm = warmFor('lose');
      title = warm ? warm.title.replaceAll('{name}', winnerName) : `${winnerName} 五爪连珠获胜`;
      sub = warm ? warm.sub : '胜负皆风雅，喝口茶再来一局，把场子找回来～';
    }
    meta = `共 ${total} 手 · ${winner ? `${colorName(winner)}连成五子` : '连成五子'}`;
    badge = winner ? STONE_SRC[winner] : STONE_SRC[1];
    canRematch = oppJoined;
    note = '再来一局需要双方都点「再来一局」，开局后先手自动互换。';
  }

  el.finishCard.dataset.mode = mode;
  el.finishKicker.textContent = '竹庭对弈 · 本局结束';
  el.finishTitle.textContent = title;
  el.finishTitle.classList.toggle('is-win', mode === 'win' && winner === myColor);
  el.finishSub.textContent = sub;
  el.finishMeta.hidden = false;
  el.finishMeta.textContent = meta;
  el.finishSticker.src = STICKER_SRC;
  el.finishBadgeImg.src = badge;

  // R1：正常终局（胜/负/平）的非弹窗式一行「小记已写入」提示；异常中断（掉线/离开）不显示
  {
    const info = S.noteInfo && S.noteInfo.key === S.finishKey ? S.noteInfo : null;
    let lineText = '';
    let offTone = false;
    if (info && (reason === 'win' || reason === 'draw')) {
      if (info.recorded || info.reason === 'duplicate') lineText = NOTE_SAVED_LINE;
      else if (info.reason === 'disabled') { lineText = NOTE_DISABLED_LINE; offTone = true; }
      else if (info.reason === 'storage-error') { lineText = NOTE_STORAGE_ERROR_LINE; offTone = true; }
      else lineText = info.line || '';
    }
    el.finishNoteLine.hidden = !lineText;
    el.finishNoteLine.textContent = lineText;
    el.finishNoteLine.classList.toggle('is-off', offTone);
  }

  if (canRematch) {
    el.btnRematch.hidden = false;
    const myReady = room.rematchReady.includes(mySeat);
    const oppReady = room.rematchReady.includes(oppSeat);
    el.btnLeaveFinish.textContent = '🚪 离开房间';
    el.btnLeaveFinish.className = 'btn btn-outline btn-lg';
    el.finishNote.hidden = true;
    el.finishNote.textContent = '';
    if (myReady) {
      el.btnRematch.textContent = '✅ 已准备 · 等对手确认…';
      el.btnRematch.setAttribute('aria-disabled', 'true');
      el.finishRematchHint.textContent = `你已点「再来一局」，等 ${oppName} 确认后就会自动开局（先手互换）。`;
      el.finishRematchHint.className = 'finish-rematch-hint is-waiting';
    } else if (oppReady) {
      el.btnRematch.textContent = '✅ 同意再来一局';
      el.btnRematch.removeAttribute('aria-disabled');
      el.finishRematchHint.textContent = `${oppName} 已准备好，点一下就能开始下一局（先手互换）。`;
      el.finishRematchHint.className = 'finish-rematch-hint is-ready';
    } else {
      el.btnRematch.textContent = '🔄 再来一局';
      el.btnRematch.removeAttribute('aria-disabled');
      el.finishRematchHint.textContent = '再来一局需要双方都点「再来一局」；双方确认后自动开局，先手互换。';
      el.finishRematchHint.className = 'finish-rematch-hint';
    }
    if (reason === 'disconnect') rematchHint = '';
  } else {
    el.btnRematch.hidden = true;
    el.btnRematch.removeAttribute('aria-disabled');
    el.btnLeaveFinish.textContent = '🚪 离开房间';
    el.btnLeaveFinish.className = 'btn btn-amber btn-lg';
    el.finishNote.hidden = true;
    el.finishRematchHint.textContent = reason === 'disconnect'
      ? '对手掉线中，暂时不能再来一局；等对手回来，或先离开房间回首页。'
      : '对手已不在房间，暂时不能再来一局；可以先离开房间回首页。';
    el.finishRematchHint.className = 'finish-rematch-hint';
  }
  el.finishOverlay.classList.add('open');
  syncInert();
}

// ---------------------------------------------------------------------------
// 事件绑定
// ---------------------------------------------------------------------------
function bindEvents() {
  el.btnCreate.addEventListener('click', onCreateClick);
  el.joinForm.addEventListener('submit', onJoinSubmit);
  el.btnRules.addEventListener('click', onRulesToggle);
  el.btnSound.addEventListener('click', onSoundToggle);
  el.btnCopy.addEventListener('click', onCopyClick);
  el.btnCopyCode.addEventListener('click', onCopyCodeClick);
  el.btnCopyInvite.addEventListener('click', onCopyInviteClick);
  el.btnHelp.addEventListener('click', onHelpToggle);
  el.btnNotesToggle.addEventListener('click', onNotesToggle);
  el.btnLeaveRoom.addEventListener('click', openLeaveConfirm);
  el.btnLeaveGame.addEventListener('click', openLeaveConfirm);
  el.btnStay.addEventListener('click', () => {
    sound('tap');
    closeLeaveConfirm();
  });
  el.btnConfirmLeave.addEventListener('click', () => {
    sound('tap');
    leaveRoom();
  });
  el.btnRestoreHome.addEventListener('click', () => {
    sound('tap');
    onRestoreHome();
  });
  el.btnRematch.addEventListener('click', onRematchClick);
  el.btnLeaveFinish.addEventListener('click', () => {
    if (S.closedInfo) {
      sound('tap');
      goHomeFromClosed();
      return;
    }
    sound('tap');
    leaveRoom();
  });
  el.leaveOverlay.addEventListener('click', (event) => {
    if (event.target === el.leaveOverlay) closeLeaveConfirm();
  });

  el.codeInput.addEventListener('input', () => {
    const digits = el.codeInput.value.replace(/\D/g, '').slice(0, 6);
    if (el.codeInput.value !== digits) el.codeInput.value = digits;
    el.codeInput.classList.toggle('is-filled', digits.length === 6);
    el.codeInput.classList.remove('is-invalid');
    el.codeInput.removeAttribute('aria-invalid');
    el.prefillHint.hidden = true;
    if (!el.lobbyError.hidden) setLobbyError('');
  });
  el.codeInput.addEventListener('paste', (event) => {
    const text = event.clipboardData ? event.clipboardData.getData('text') : '';
    if (!text) return;
    event.preventDefault();
    const roomMatch = text.match(/room[=\s:]+(\d{6})/i);
    let digits = '';
    if (roomMatch) digits = roomMatch[1];
    else {
      const all = text.replace(/\D/g, '');
      digits = all.length > 6 ? all.slice(-6) : all;
    }
    el.codeInput.value = digits.slice(0, 6);
    el.codeInput.classList.toggle('is-filled', el.codeInput.value.length === 6);
    el.codeInput.classList.remove('is-invalid');
    el.codeInput.removeAttribute('aria-invalid');
    el.prefillHint.hidden = true;
    if (!el.lobbyError.hidden) setLobbyError('');
  });

  document.addEventListener('keydown', (event) => {
    if (event.key !== 'Escape' && event.key !== 'Esc') return;
    if (S.leaveOpen) {
      event.preventDefault();
      sound('tap');
      closeLeaveConfirm();
      return;
    }
    if (S.view === 'lobby') {
      if (S.helpOpen) {
        event.preventDefault();
        setHelpOpen(false);
      } else if (S.rulesOpen) {
        event.preventDefault();
        setRulesOpen(false);
      } else if (!el.lobbyError.hidden) {
        event.preventDefault();
        setLobbyError('');
      }
      return;
    }
    if (S.view === 'restoring') {
      event.preventDefault();
      onRestoreHome();
      return;
    }
    if (S.closedInfo) {
      event.preventDefault();
      goHomeFromClosed();
      return;
    }
    if (S.view === 'room' || S.view === 'game') {
      event.preventDefault();
      openLeaveConfirm();
    }
  });

  document.addEventListener('visibilitychange', () => {
    if (!S.session || S.leaving) return;
    if (S.view !== 'room' && S.view !== 'game' && S.view !== 'restoring') return;
    if (document.hidden) {
      schedulePoll(nextPollDelay());
    } else {
      schedulePoll(0);
    }
  });
  window.addEventListener('online', () => {
    if (S.session && !S.leaving) schedulePoll(0);
  });
  window.addEventListener('offline', () => {
    if (S.session && !S.leaving) setConnection('reconnecting');
  });
  window.addEventListener('pagehide', () => {
    poll.generation += 1;
    if (poll.timer) {
      clearTimeout(poll.timer);
      poll.timer = 0;
    }
  });
}

// ---------------------------------------------------------------------------
// 启动
// ---------------------------------------------------------------------------
function init() {
  S.soundMuted = readSoundMuted();
  applySoundUi();
  buildBoard();
  buildCodeDigits();
  bindEvents();
  renderCodeDigits('');
  S.notesSummary = loadSummary(getNotesStorage(), dateKeyOf());
  renderNotesCard();
  const saved = readSession();
  const urlCode = parseRoomFromUrl();
  if (saved && (!urlCode || urlCode === saved.code)) {
    S.session = saved;
    S.seat = saved.seat;
    S.view = 'restoring';
    S.connection = 'reconnecting';
    S.failedPolls = 0;
    S.restoreStart = Date.now();
    S.lastRenderSig = '';
    el.restoreCode.textContent = saved.code;
    updateRestoreHint();
    updateConnUi();
    renderAll();
    startPolling(true);
    return;
  }
  if (urlCode) {
    el.codeInput.value = urlCode;
    el.codeInput.classList.add('is-filled');
    el.prefillHint.hidden = false;
    el.prefillHintText.textContent = `已从链接带入房码 ${urlCode}，点一下「加入房间」就能入座`;
  } else {
    el.prefillHint.hidden = true;
  }
  S.view = 'lobby';
  S.connection = 'idle';
  S.lastRenderSig = '';
  updateConnUi();
  renderAll();
}

// 调试/验收探针：只读快照（不含 token），供 E2E 与独立复核读取页面真实状态
window.__pawLan = Object.freeze({
  protocol: 'paw-lan-v1',
  getSnapshot() {
    const room = S.room;
    const myColor = S.seat === null ? null : colorOfSeat(S.seat);
    const myTurn = myTurnNow();
    const myReady = Boolean(room && S.seat !== null && room.rematchReady.includes(S.seat));
    const oppSeat = S.seat === null ? null : 1 - S.seat;
    const oppReady = Boolean(room && oppSeat !== null && room.rematchReady.includes(oppSeat));
    const stoneCells = cells.filter((c) => c.dataset.stone === '1' || c.dataset.stone === '2');
    const winCells = cells.filter((c) => c.classList.contains('is-win'));
    const lastCells = cells.filter((c) => c.classList.contains('is-last'));
    return {
      protocol: 'paw-lan-v1',
      view: S.view,
      connection: S.connection,
      code: room ? room.code : S.session ? S.session.code : null,
      seat: S.seat,
      myColor,
      myTurn,
      status: room ? room.status : null,
      board: room ? room.board.slice() : null,
      currentColor: room ? room.currentColor : null,
      version: room ? room.version : null,
      lastMoveIdx: room ? room.lastMoveIdx : null,
      winner: room ? room.winner : null,
      winLine: room ? room.winLine.slice() : [],
      endReason: room ? room.endReason : null,
      movesCount: room ? room.movesCount : null,
      finished: room ? room.finished : null,
      seats: room ? room.seats.map((s) => ({ seat: s.seat, joined: s.joined, name: s.name, online: s.online })) : [],
      rematchReady: room ? room.rematchReady.slice() : [],
      myReady,
      oppReady,
      pendingIdx: S.optimistic ? S.optimistic.idx : -1,
      finishMode: el.finishCard.dataset.mode || null,
      finishOpen: el.finishOverlay.classList.contains('open'),
      finishTitle: el.finishTitle.textContent,
      finishSub: el.finishSub.textContent,
      finishMeta: el.finishMeta.textContent,
      finishRematchHint: el.finishRematchHint.textContent,
      rematchLabel: el.btnRematch.textContent,
      rematchHidden: Boolean(el.btnRematch.hidden),
      rematchAriaDisabled: el.btnRematch.getAttribute('aria-disabled') === 'true',
      leaveLabel: el.btnLeaveFinish.textContent,
      leaveConfirmOpen: S.leaveOpen,
      leaveBody: el.leaveBody.textContent,
      rulesOpen: S.rulesOpen,
      soundMuted: S.soundMuted,
      lobbyError: el.lobbyError.hidden ? '' : el.lobbyErrorText.textContent,
      lobbyErrorVisible: !el.lobbyError.hidden,
      prefillHintVisible: !el.prefillHint.hidden,
      prefillHintText: el.prefillHintText.textContent,
      codeInputValue: el.codeInput.value,
      connPillText: el.connPill.hidden ? '' : el.connText.textContent,
      connPillState: el.connPill.hidden ? 'hidden' : el.connPill.dataset.state,
      connBannerVisible: !el.connBanner.hidden,
      connBannerText: el.connBannerText.textContent,
      restoreCode: el.restoreCode.textContent,
      restoreHint: el.restoreHint.textContent,
      roomCodeDigits: Array.from(el.roomCodeBig.querySelectorAll('.code-digit')).map((d) => d.textContent).join(''),
      inviteLink: room && /^\d{6}$/.test(room.code) ? buildInviteLink(room.code) : '',
      displayedInvite: el.inviteLinkText.textContent,
      copyLabel: el.btnCopy.textContent,
      copyCodeLabel: el.btnCopyCode.textContent,
      copyInviteLabel: el.btnCopyInvite.textContent,
      notesSubText: el.notesSub ? el.notesSub.textContent.replace(/\s+/g, ' ').trim() : '',
      notesBadgeText: el.notesBadge ? el.notesBadge.textContent : '',
      notesBadgeUnlocked: S.notesSummary ? S.notesSummary.badgeUnlocked === true : false,
      notesStreakDays: S.notesSummary && Number.isFinite(Number(S.notesSummary.streakDays)) ? Number(S.notesSummary.streakDays) : 0,
      notesStreakText: el.notesStreak ? el.notesStreak.textContent : '',
      finishWarmIndex: (S.room && S.room.version ? (S.notesSummary && S.notesSummary.total ? S.notesSummary.total.games : 0) + S.room.version * 2 : null),
      helpOpen: S.helpOpen,
      helpPanelHidden: el.helpPanel.hidden,
      connectStepsText: (document.querySelector('.connect-steps') ? document.querySelector('.connect-steps').textContent.replace(/\s+/g, ' ').trim() : ''),
      notesText: el.notesText.textContent,
      notesEnabled: S.notesSummary ? S.notesSummary.enabled !== false : true,
      notesToggleText: el.notesToggleText.textContent,
      notesToggleAriaPressed: el.btnNotesToggle.getAttribute('aria-pressed'),
      noteLine: el.finishNoteLine.hidden ? '' : el.finishNoteLine.textContent,
      noteLineVisible: !el.finishNoteLine.hidden,
      noteRecorded: S.noteInfo ? Boolean(S.noteInfo.recorded) : false,
      noteReason: S.noteInfo ? S.noteInfo.reason : '',
      noteOutcome: S.noteInfo ? S.noteInfo.outcome : null,
      noteKey: S.noteInfo ? S.noteInfo.key : null,
      seatNames: room ? room.seats.map((s, i) => s.name || DEFAULT_NAMES[i]) : [],
      turnKind: el.turnBanner.dataset.turn,
      turnText: el.turnMain.textContent,
      turnSub: el.turnSub.textContent,
      lastMoveText: el.lastMoveChip.textContent,
      firstMoverText: el.firstMoverText.textContent,
      miniCode: el.miniCode.textContent,
      waitingText: el.waitingText.textContent,
      roomStatusTag: el.roomStatusTag.textContent,
      roomNoticeText: el.roomNotice.hidden ? '' : el.roomNoticeText.textContent,
      roomSeatCards: Array.from(el.roomSeats.querySelectorAll('.seat-card')).map((c) => ({ seat: c.dataset.seat, joined: c.dataset.joined, online: c.dataset.online, text: c.textContent.replace(/\s+/g, ' ').trim() })),
      seatChips: Array.from(el.seatsBar.querySelectorAll('.seat-chip')).map((c) => ({ seat: c.dataset.seat, turn: c.dataset.turn, online: c.dataset.online, joined: c.dataset.joined, text: c.textContent.replace(/\s+/g, ' ').trim() })),
      cellCount: cells.length,
      stoneCells: stoneCells.length,
      winCells: winCells.length,
      lastMoveCells: lastCells.length,
      pendingCells: cells.filter((c) => c.dataset.pending === '1').length,
      tabbableCells: cells.filter((c) => c.tabIndex === 0).length,
      boardMyTurn: el.board.dataset.myTurn,
      toast: el.toast.classList.contains('is-show') ? el.toastText.textContent : '',
      toastKind: el.toast.dataset.kind || '',
      pollCount: S.pollCount,
      pollVisibleCount: S.pollVisibleCount,
      pollHiddenCount: S.pollHiddenCount,
      lastSyncAt: S.lastSyncAt,
      busyAction: S.busyAction,
      hidden: document.hidden,
    };
  },
});

init();
