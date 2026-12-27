#!/usr/bin/env node
// tests/test_lan_notes.mjs — 「同桌小记」纯函数验收（Node 24，零第三方依赖；不启动浏览器/服务）
// 运行：node paw_companion/lan_room/tests/test_lan_notes.mjs
import assert from 'node:assert/strict';
import {
  NOTES_STORAGE_KEY,
  NOTE_COPY,
  NOTE_SAVED_LINE,
  NOTE_DISABLED_LINE,
  NOTE_STORAGE_ERROR_LINE,
  dateKeyOf,
  readNotes,
  loadSummary,
  setNotesEnabled,
  notesOutcome,
  fingerprintGame,
  recordFinishedGame,
  clearNotes,
  formatSummaryLine,
  formatBadgeLine,
  formatBaseSummaryLine,
  finishWarmCopy,
  FINISH_WARM_LINES,
  computeStreak,
  BADGE_LABEL,
} from '../lan_notes.mjs';

const results = [];
let failed = 0;
function test(name, fn) {
  try {
    fn();
    results.push({ name, pass: true });
    console.log(`  ✅ ${name}`);
  } catch (err) {
    failed += 1;
    results.push({ name, pass: false, error: err && err.message ? err.message : String(err) });
    console.log(`  ❌ ${name}: ${err && err.message ? err.message : err}`);
  }
}
function memoryStorage(initial = {}) {
  const map = new Map(Object.entries(initial));
  return {
    getItem: (k) => (map.has(k) ? map.get(k) : null),
    setItem: (k, v) => { map.set(k, String(v)); },
    removeItem: (k) => { map.delete(k); },
    _dump: () => Object.fromEntries(map.entries()),
  };
}
const DAY1 = '2026-12-27';
const DAY2 = '2026-12-28';
const NOW1 = new Date(2026, 11, 27, 15, 30, 0).getTime();
const NOW2 = new Date(2026, 11, 28, 10, 0, 0).getTime();
const FAKE_IP = ['10', '20', '30', '40'].join('.');
const ROOM_CODE = '482913';
const OPPONENT = '隔壁王叔叔';
const TOKEN = 'tok_should_never_be_stored_9f8e7d';
const LINK = `http://${FAKE_IP}:8977/lan_room/index.html?room=${ROOM_CODE}`;

function baseInput(over = {}) {
  return {
    endReason: 'win',
    winner: 1,
    myColor: 1,
    movesCount: 9,
    version: 10,
    lastMoveIdx: 4,
    nonce: 'roomnonceA1',
    ...over,
  };
}

console.log('「同桌小记」纯函数验收 test_lan_notes.mjs');
console.log('[1] 文案与正常终局判定');
test('胜/负/平三种文案齐全且温暖（含标题、短句、一行提示）', () => {
  for (const outcome of ['win', 'lose', 'draw']) {
    const c = NOTE_COPY[outcome];
    assert.ok(c, `缺少 ${outcome} 文案`);
    assert.equal(c.outcome, outcome);
    assert.ok(c.title.length >= 6 && c.line.length >= 16 && c.short.length >= 8);
    assert.match(c.title, /·/);
  }
  assert.ok(NOTE_COPY.win.line.includes('欢喜'));
  assert.ok(NOTE_COPY.lose.line.includes('茶') && !/菜|笨|输光|没用/.test(NOTE_COPY.lose.line));
  assert.ok(NOTE_COPY.draw.line.includes('和棋'));
  assert.equal(NOTE_SAVED_LINE, '📝 已写入今日同桌小记（仅存本机）');
  assert.ok(NOTE_SAVED_LINE.includes('已写入今日同桌小记（仅存本机）'));
  assert.ok(NOTE_DISABLED_LINE.includes('仅存本机'));
  assert.ok(NOTE_STORAGE_ERROR_LINE.includes('不影响对局'));
});
test('notesOutcome：win/lose/draw 判定正确，disconnect/abandoned/未终局返回 null', () => {
  assert.equal(notesOutcome('win', 1, 1), 'win');
  assert.equal(notesOutcome('win', 2, 1), 'lose');
  assert.equal(notesOutcome('win', 2, 2), 'win');
  assert.equal(notesOutcome('win', 1, 2), 'lose');
  assert.equal(notesOutcome('draw', 0, 1), 'draw');
  assert.equal(notesOutcome('draw', null, 2), 'draw');
  assert.equal(notesOutcome('disconnect', 1, 2), null);
  assert.equal(notesOutcome('abandoned', null, 1), null);
  assert.equal(notesOutcome(null, null, 1), null);
  assert.equal(notesOutcome('win', null, 1), null);
  assert.equal(notesOutcome('win', 1, null), null);
  assert.equal(notesOutcome('weird', 1, 1), null);
});

console.log('[2] 正常对局写入 / 30 次连续结算');
test('单局胜/负/平分别写入一次并累计', () => {
  const st = memoryStorage();
  const w = recordFinishedGame(st, baseInput({ endReason: 'win', winner: 1, myColor: 1, movesCount: 9, version: 10 }), { dateKey: DAY1, now: NOW1 });
  assert.equal(w.recorded, true);
  assert.equal(w.reason, 'stored');
  assert.equal(w.outcome, 'win');
  assert.equal(w.copy.title, NOTE_COPY.win.title);
  assert.equal(w.line, NOTE_SAVED_LINE);
  assert.deepEqual(w.summary.today, { games: 1, wins: 1, losses: 0, draws: 0 });
  const l = recordFinishedGame(st, baseInput({ endReason: 'win', winner: 2, myColor: 1, movesCount: 10, version: 11 }), { dateKey: DAY1, now: NOW1 + 1 });
  assert.equal(l.recorded, true);
  assert.equal(l.outcome, 'lose');
  assert.equal(l.copy.title, NOTE_COPY.lose.title);
  const d = recordFinishedGame(st, baseInput({ endReason: 'draw', winner: 0, myColor: 2, movesCount: 81, version: 82 }), { dateKey: DAY1, now: NOW1 + 2 });
  assert.equal(d.recorded, true);
  assert.equal(d.outcome, 'draw');
  assert.equal(d.copy.title, NOTE_COPY.draw.title);
  const s = loadSummary(st, DAY1);
  assert.deepEqual(s.today, { games: 3, wins: 1, losses: 1, draws: 1 });
  assert.deepEqual(s.total, { games: 3, wins: 1, losses: 1, draws: 1 });
  assert.equal(s.enabled, true);
  assert.equal(s.hasAny, true);
});
test('30 次连续结算写入准确（20 局 DAY1 + 10 局 DAY2；14 胜 10 负 6 和）', () => {
  const st = memoryStorage();
  // 固定 30 局序列：胜 14、负 10、和 6
  const seq = [];
  for (let i = 0; i < 14; i += 1) seq.push('win');
  for (let i = 0; i < 10; i += 1) seq.push('lose');
  for (let i = 0; i < 6; i += 1) seq.push('draw');
  assert.equal(seq.length, 30);
  const expected = { games: 0, wins: 0, losses: 0, draws: 0 };
  const expectedDay1 = { games: 0, wins: 0, losses: 0, draws: 0 };
  const expectedDay2 = { games: 0, wins: 0, losses: 0, draws: 0 };
  let prev = null;
  for (let i = 0; i < 30; i += 1) {
    const outcome = seq[i];
    const isDay2 = i >= 20;
    const dayKey = isDay2 ? DAY2 : DAY1;
    const version = 10 + i; // 同一房间连续再来一局：version 单调递增
    const input = baseInput({
      endReason: outcome === 'draw' ? 'draw' : 'win',
      winner: outcome === 'win' ? 1 : outcome === 'lose' ? 2 : 0,
      myColor: 1,
      movesCount: outcome === 'draw' ? 81 : outcome === 'win' ? 9 : 10,
      version,
      lastMoveIdx: outcome === 'win' ? 4 : outcome === 'lose' ? 76 : 80,
      nonce: 'roomnonceSeq',
    });
    const res = recordFinishedGame(st, input, { dateKey: dayKey, now: (isDay2 ? NOW2 : NOW1) + i });
    assert.equal(res.recorded, true, `第 ${i + 1} 局应写入: ${res.reason}`);
    assert.equal(res.outcome, outcome);
    expected.games += 1;
    expected[outcome === 'win' ? 'wins' : outcome === 'lose' ? 'losses' : 'draws'] += 1;
    const target = isDay2 ? expectedDay2 : expectedDay1;
    target.games += 1;
    target[outcome === 'win' ? 'wins' : outcome === 'lose' ? 'losses' : 'draws'] += 1;
    assert.deepEqual(res.summary.total, expected, `第 ${i + 1} 局累计不符`);
    if (prev) assert.notEqual(prev, res.key, '不同局的指纹必须不同');
    prev = res.key;
  }
  const s1 = loadSummary(st, DAY1);
  const s2 = loadSummary(st, DAY2);
  assert.deepEqual(s1.today, expectedDay1);
  assert.deepEqual(s2.today, expectedDay2);
  assert.deepEqual(s1.total, { games: 30, wins: 14, losses: 10, draws: 6 });
  assert.deepEqual(s2.total, { games: 30, wins: 14, losses: 10, draws: 6 });
  assert.equal(s1.total.games, s1.total.wins + s1.total.losses + s1.total.draws);
  assert.equal(formatSummaryLine(s2), '今日 10 盘 · 累计 30 盘 · 赢 14/负 10/和 6 · 连续 2 天');
  assert.equal(formatSummaryLine(s1), '今日 20 盘 · 累计 30 盘 · 赢 14/负 10/和 6 · 连续 1 天');
  assert.equal(formatBaseSummaryLine(s2), '今日 10 盘 · 累计 30 盘 · 赢 14/负 10/和 6');
  assert.equal(readNotes(st).recent.length, 30);
  assert.ok(readNotes(st).recent.length <= 48);
});

console.log('[3] 幂等防重复');
test('同一局重复触发/重渲染只记一次（第二次 duplicate，累计不变）', () => {
  const st = memoryStorage();
  const input = baseInput({ endReason: 'win', winner: 1, myColor: 1, movesCount: 9, version: 10 });
  const a = recordFinishedGame(st, input, { dateKey: DAY1, now: NOW1 });
  const b = recordFinishedGame(st, input, { dateKey: DAY1, now: NOW1 });
  const c = recordFinishedGame(st, input, { dateKey: DAY1, now: NOW1 });
  const d = recordFinishedGame(st, input, { dateKey: DAY2, now: NOW2 }); // 跨日重复触发也只记一次
  assert.equal(a.recorded, true);
  assert.equal(b.recorded, false);
  assert.equal(b.reason, 'duplicate');
  assert.equal(b.line, NOTE_SAVED_LINE); // 重复触发仍显示「已写入今日同桌小记」
  assert.equal(c.reason, 'duplicate');
  assert.equal(d.reason, 'duplicate');
  const s = loadSummary(st, DAY1);
  assert.deepEqual(s.total, { games: 1, wins: 1, losses: 0, draws: 0 });
  assert.deepEqual(s.today, { games: 1, wins: 1, losses: 0, draws: 0 });
  assert.equal(readNotes(st).recent.length, 1);
});
test('同房间再来一局（version 变化）记为新的一局；换房间会话（nonce 变化）也记为新局', () => {
  const st = memoryStorage();
  const a = recordFinishedGame(st, baseInput({ version: 10, nonce: 'nonceA' }), { dateKey: DAY1, now: NOW1 });
  const b = recordFinishedGame(st, baseInput({ version: 11, nonce: 'nonceA' }), { dateKey: DAY1, now: NOW1 + 1 });
  const c = recordFinishedGame(st, baseInput({ version: 10, nonce: 'nonceB' }), { dateKey: DAY1, now: NOW1 + 2 });
  assert.equal(a.recorded, true);
  assert.equal(b.recorded, true);
  assert.equal(c.recorded, true);
  assert.equal(new Set([a.key, b.key, c.key]).size, 3);
  assert.deepEqual(loadSummary(st, DAY1).total, { games: 3, wins: 3, losses: 0, draws: 0 });
});
test('显式 gameId 幂等（测试/迁移用）；指纹只含非敏感字段', () => {
  const st = memoryStorage();
  const r1 = recordFinishedGame(st, { ...baseInput(), gameId: 'g-fixed-001' }, { dateKey: DAY1, now: NOW1 });
  const r2 = recordFinishedGame(st, { ...baseInput(), gameId: 'g-fixed-001' }, { dateKey: DAY1, now: NOW1 });
  assert.equal(r1.recorded, true);
  assert.equal(r2.reason, 'duplicate');
  const k = fingerprintGame({ nonce: 'n1', version: 5, movesCount: 9, endReason: 'win', winner: 1, lastMoveIdx: 4 });
  assert.match(k, /^g[0-9a-f]{8}$/);
  assert.equal(k, fingerprintGame({ nonce: 'n1', version: 5, movesCount: 9, endReason: 'win', winner: 1, lastMoveIdx: 4 }));
  assert.notEqual(k, fingerprintGame({ nonce: 'n2', version: 5, movesCount: 9, endReason: 'win', winner: 1, lastMoveIdx: 4 }));
});

console.log('[4] 关闭后不写 / 异常中断不写');
test('关闭记录后不写入；已有统计保留；重新开启后恢复写入', () => {
  const st = memoryStorage();
  const a = recordFinishedGame(st, baseInput({ version: 10 }), { dateKey: DAY1, now: NOW1 });
  assert.equal(a.recorded, true);
  setNotesEnabled(st, false);
  const before = loadSummary(st, DAY1);
  assert.equal(before.enabled, false);
  assert.deepEqual(before.total, { games: 1, wins: 1, losses: 0, draws: 0 });
  const blocked = recordFinishedGame(st, baseInput({ version: 11 }), { dateKey: DAY1, now: NOW1 + 1 });
  assert.equal(blocked.recorded, false);
  assert.equal(blocked.reason, 'disabled');
  assert.equal(blocked.line, NOTE_DISABLED_LINE);
  assert.equal(blocked.copy, null);
  const after = loadSummary(st, DAY1);
  assert.deepEqual(after.total, before.total);
  assert.deepEqual(after.today, before.today);
  assert.equal(formatSummaryLine(after), '同桌小记已关闭 · 本局不记录 · 点右侧可重新开启');
  setNotesEnabled(st, true);
  const again = recordFinishedGame(st, baseInput({ version: 12 }), { dateKey: DAY1, now: NOW1 + 2 });
  assert.equal(again.recorded, true);
  assert.deepEqual(loadSummary(st, DAY1).total, { games: 2, wins: 2, losses: 0, draws: 0 });
});
test('异常中断（disconnect / abandoned / 未终局 / 0 手）一律不记', () => {
  const st = memoryStorage();
  const cases = [
    { endReason: 'disconnect', winner: 1, myColor: 2 },
    { endReason: 'disconnect', winner: 2, myColor: 1 },
    { endReason: 'abandoned', winner: null, myColor: 1 },
    { endReason: null, winner: null, myColor: 1 },
    { endReason: 'win', winner: 1, myColor: 1, movesCount: 0 },
    { endReason: 'draw', winner: 0, myColor: 1, movesCount: 0 },
  ];
  cases.forEach((over, i) => {
    const res = recordFinishedGame(st, baseInput({ version: 30 + i, ...over }), { dateKey: DAY1, now: NOW1 + i });
    assert.equal(res.recorded, false, `异常用例 ${JSON.stringify(over)} 不应写入`);
    assert.ok(['abnormal', 'empty'].includes(res.reason), `异常原因应为 abnormal/empty，实际 ${res.reason}`);
    assert.equal(res.line, null);
  });
  const s = loadSummary(st, DAY1);
  assert.deepEqual(s.total, { games: 0, wins: 0, losses: 0, draws: 0 });
  assert.equal(s.hasAny, false);
  assert.equal(readNotes(st).recent.length, 0);
});

console.log('[5] 隐私：绝不存房码 / 网络地址 / 对手身份 / token');
test('输入里混入房码、IP、链接、token、对手昵称、棋盘，落盘内容零泄露', () => {
  const st = memoryStorage();
  const res = recordFinishedGame(
    st,
    baseInput({
      endReason: 'win', winner: 1, myColor: 1, movesCount: 11, version: 12,
      // 以下敏感字段必须被忽略
      roomCode: ROOM_CODE,
      code: ROOM_CODE,
      token: TOKEN,
      ip: FAKE_IP,
      lanIp: FAKE_IP,
      address: LINK,
      url: LINK,
      roomUrl: LINK,
      opponentName: OPPONENT,
      opponent: { name: OPPONENT, avatar: 'avatar_cat.png', seat: 1 },
      name: OPPONENT,
      board: Array.from({ length: 81 }, (_, i) => (i < 5 ? 1 : 0)),
      players: ['汐汐', OPPONENT],
    }),
    { dateKey: DAY1, now: NOW1 }
  );
  assert.equal(res.recorded, true);
  const raw = st._dump()[NOTES_STORAGE_KEY];
  assert.ok(typeof raw === 'string' && raw.length > 0);
  for (const secret of [ROOM_CODE, FAKE_IP, TOKEN, OPPONENT, 'lan_room/index.html', 'http://', '8977', '汐汐', '奶橘', 'avatar']) {
    assert.equal(raw.includes(secret), false, `localStorage 不应包含敏感串: ${secret}`);
  }
  const parsed = JSON.parse(raw);
  assert.deepEqual(Object.keys(parsed).sort(), ['badgeUnlocked', 'days', 'enabled', 'recent', 'total', 'updatedAt', 'version']);
  assert.equal(Object.keys(parsed.days[DAY1]).sort().join(','), 'draws,games,losses,wins');
  assert.equal(Object.keys(parsed.recent[0]).sort().join(','), 'at,dateKey,key,outcome');
  assert.match(parsed.recent[0].key, /^g[0-9a-f]{8}$/);
  assert.equal(res.key, parsed.recent[0].key);
  // 指纹也不包含房码/对手名
  assert.equal(res.key.includes(ROOM_CODE), false);
});
test('指纹由非敏感字段决定：房码/IP/对手昵称不同但局面相同 → 同一指纹（证明它们不进指纹）', () => {
  const a = fingerprintGame({ ...baseInput(), roomCode: '111111', token: 'abc', opponentName: '甲', ip: FAKE_IP });
  const b = fingerprintGame({ ...baseInput(), roomCode: '999999', token: 'xyz', opponentName: '乙', ip: '127.0.0.1' });
  assert.equal(a, b);
  assert.equal(a.includes('111111'), false);
});

console.log('[6] 健壮性：坏数据 / 存储不可用 / 日期');
test('坏 JSON / 旧版本 / 非法字段回退为空状态且不抛异常', () => {
  const bad1 = memoryStorage({ [NOTES_STORAGE_KEY]: '{not-json' });
  assert.deepEqual(loadSummary(bad1, DAY1).total, { games: 0, wins: 0, losses: 0, draws: 0 });
  const bad2 = memoryStorage({ [NOTES_STORAGE_KEY]: JSON.stringify({ version: 999, total: { games: 99 } }) });
  assert.deepEqual(loadSummary(bad2, DAY1).total, { games: 0, wins: 0, losses: 0, draws: 0 });
  const bad3 = memoryStorage({ [NOTES_STORAGE_KEY]: JSON.stringify({ version: 1, enabled: true, total: { games: 5, wins: 2, losses: 1, draws: 1 }, days: { [DAY1]: { games: 5, wins: 2, losses: 1, draws: 1 }, bad: { games: 9 } }, recent: [{ key: 'safe1', outcome: 'win' }, { key: '<script>' }, null] }) });
  const s = loadSummary(bad3, DAY1);
  assert.deepEqual(s.total, { games: 5, wins: 2, losses: 1, draws: 1 });
  assert.equal(Object.keys(readNotes(bad3).days).join(','), DAY1);
  assert.equal(readNotes(bad3).recent.length, 1);
  // 统计不一致时 games 以胜负和为准
  const bad4 = memoryStorage({ [NOTES_STORAGE_KEY]: JSON.stringify({ version: 1, enabled: true, total: { games: 2, wins: 3, losses: 1, draws: 0 }, days: {}, recent: [] }) });
  assert.deepEqual(loadSummary(bad4, DAY1).total, { games: 4, wins: 3, losses: 1, draws: 0 });
});
test('localStorage 不可用 / 写入抛异常：不崩溃，返回 storage-error 并给出说明行', () => {
  assert.deepEqual(loadSummary(null, DAY1).total, { games: 0, wins: 0, losses: 0, draws: 0 });
  const throwRead = { getItem() { throw new Error('denied'); }, setItem() { throw new Error('quota'); } };
  assert.deepEqual(loadSummary(throwRead, DAY1).total, { games: 0, wins: 0, losses: 0, draws: 0 });
  const res = recordFinishedGame(throwRead, baseInput(), { dateKey: DAY1, now: NOW1 });
  assert.equal(res.recorded, false);
  assert.equal(res.reason, 'storage-error');
  assert.equal(res.line, NOTE_STORAGE_ERROR_LINE);
  assert.equal(res.summary.enabled, true);
  let called = 0;
  const quota = { getItem: () => null, setItem: () => { called += 1; throw new Error('QuotaExceededError'); } };
  const q = recordFinishedGame(quota, baseInput(), { dateKey: DAY1, now: NOW1 });
  assert.equal(called, 1);
  assert.equal(q.reason, 'storage-error');
});
test('日期键按本地时区 YYYY-MM-DD；clearNotes 清空', () => {
  assert.equal(dateKeyOf(new Date(2026, 11, 27, 0, 5, 0)), '2026-12-27');
  assert.equal(dateKeyOf(new Date(2026, 0, 1, 23, 59, 0)), '2026-01-01');
  assert.equal(dateKeyOf('2026-12-27T15:30:00'), '2026-12-27');
  assert.match(dateKeyOf(new Date()), /^\d{4}-\d{2}-\d{2}$/);
  const st = memoryStorage();
  recordFinishedGame(st, baseInput(), { dateKey: DAY1, now: NOW1 });
  clearNotes(st);
  assert.deepEqual(loadSummary(st, DAY1).total, { games: 0, wins: 0, losses: 0, draws: 0 });
});

console.log('[7] R2：连续同桌天数 / 竹庭同桌徽章 / 轮换结局文案');
const DAY3 = '2026-12-29';
const DAY4 = '2026-12-30';
const DAY5 = '2026-12-31';
const DAY7 = '2027-01-02';
function dayNow(dayKey) {
  const [y, m, d] = dayKey.split('-').map(Number);
  return new Date(y, m - 1, d, 12, 0, 0).getTime();
}
test('连续同桌 1 / 2 / 3 天逐日累加；今天未下但昨天有记录不算断签', () => {
  const st = memoryStorage();
  assert.equal(loadSummary(st, DAY1).streakDays, 0);
  assert.equal(loadSummary(st, DAY1).badgeUnlocked, false);
  const r1 = recordFinishedGame(st, baseInput({ version: 10 }), { dateKey: DAY1, now: dayNow(DAY1) });
  assert.equal(r1.recorded, true);
  let s = loadSummary(st, DAY1);
  assert.equal(s.streakDays, 1);
  assert.equal(s.badgeUnlocked, true);
  assert.equal(r1.badgeUnlocked, true);
  assert.equal(r1.badgeNew, true);
  // 今天还没下（DAY2 无记录），DAY1 有记录 → 连续保持 1 天
  assert.equal(loadSummary(st, DAY2).streakDays, 1);
  const r2 = recordFinishedGame(st, baseInput({ version: 11 }), { dateKey: DAY2, now: dayNow(DAY2) });
  assert.equal(r2.badgeNew, false);
  s = loadSummary(st, DAY2);
  assert.equal(s.streakDays, 2);
  assert.equal(formatSummaryLine(s), '今日 1 盘 · 累计 2 盘 · 赢 2/负 0/和 0 · 连续 2 天');
  assert.equal(formatBadgeLine(s), '🏅 竹庭同桌已点亮 · 连续同桌 2 天 · 仅存本机');
  recordFinishedGame(st, baseInput({ version: 12 }), { dateKey: DAY3, now: dayNow(DAY3) });
  s = loadSummary(st, DAY3);
  assert.equal(s.streakDays, 3);
  assert.equal(formatSummaryLine(s), '今日 1 盘 · 累计 3 盘 · 赢 3/负 0/和 0 · 连续 3 天');
  assert.equal(finishWarmCopy('win', 0).title.length > 4, true);
  assert.equal(BADGE_LABEL, '竹庭同桌');
});
test('断签：漏一天后连续归 1；连续多天未下归 0；历史日期的连续天数仍可回看', () => {
  const st = memoryStorage();
  recordFinishedGame(st, baseInput({ version: 10 }), { dateKey: DAY1, now: dayNow(DAY1) });
  recordFinishedGame(st, baseInput({ version: 11 }), { dateKey: DAY2, now: dayNow(DAY2) });
  recordFinishedGame(st, baseInput({ version: 12 }), { dateKey: DAY3, now: dayNow(DAY3) });
  // 漏掉 DAY4，DAY5 才再下 → 昨日(DAY4)无记录 → 断签；DAY5 重新从 1 开始
  assert.equal(loadSummary(st, DAY4).streakDays, 3); // DAY4 当天还没下，昨日 DAY3 连续 3 天保持
  const r = recordFinishedGame(st, baseInput({ version: 13 }), { dateKey: DAY5, now: dayNow(DAY5) });
  assert.equal(r.recorded, true);
  let s = loadSummary(st, DAY5);
  assert.equal(s.streakDays, 1);
  assert.equal(s.total.games, 4);
  assert.equal(formatBadgeLine(s), '🏅 竹庭同桌已点亮 · 连续同桌 1 天 · 仅存本机');
  // 之后连续两天未下（DAY6、DAY7 均无记录，DAY6 也缺席）→ 断签归 0
  assert.equal(loadSummary(st, DAY7).streakDays, 0);
  // 回看历史：DAY3 当时是连续 3 天；DAY2 是 2 天；DAY1 是 1 天
  assert.equal(loadSummary(st, DAY3).streakDays, 3);
  assert.equal(loadSummary(st, DAY2).streakDays, 2);
  assert.equal(loadSummary(st, DAY1).streakDays, 1);
  // computeStreak 直接输入 days 映射
  assert.equal(computeStreak({ [DAY1]: { games: 1 }, [DAY2]: { games: 0 }, [DAY3]: { games: 2 } }, DAY3), 1);
  assert.equal(computeStreak({}, DAY1), 0);
  assert.equal(computeStreak(null, DAY1), 0);
});
test('徽章：0 局待点亮、>=1 局点亮且单调保留；关闭记录后仍保留历史徽章；异常中断不点亮', () => {
  const st = memoryStorage();
  let s = loadSummary(st, DAY1);
  assert.equal(s.badgeUnlocked, false);
  assert.equal(s.streakDays, 0);
  assert.equal(formatBadgeLine(s), '🏅 竹庭同桌待点亮 · 今天开一局点亮它吧 · 仅存本机');
  assert.equal(formatSummaryLine(s), '今日 0 盘 · 累计 0 盘 · 赢 0/负 0/和 0 · 连续 0 天');
  // 异常中断不点亮
  recordFinishedGame(st, baseInput({ endReason: 'disconnect', winner: 1, myColor: 2 }), { dateKey: DAY1, now: dayNow(DAY1) });
  recordFinishedGame(st, baseInput({ endReason: 'abandoned', winner: null, myColor: 1 }), { dateKey: DAY1, now: dayNow(DAY1) + 1 });
  assert.equal(loadSummary(st, DAY1).badgeUnlocked, false);
  // 首局正常终局 → 点亮
  const first = recordFinishedGame(st, baseInput({ endReason: 'draw', winner: 0, myColor: 1, version: 20, movesCount: 81 }), { dateKey: DAY1, now: dayNow(DAY1) + 2 });
  assert.equal(first.recorded, true);
  assert.equal(first.badgeUnlocked, true);
  assert.equal(first.badgeNew, true);
  assert.equal(loadSummary(st, DAY1).badgeUnlocked, true);
  // 关闭记录：已有徽章/连续保留，不写新局
  setNotesEnabled(st, false);
  s = loadSummary(st, DAY1);
  assert.equal(s.badgeUnlocked, true);
  assert.equal(s.streakDays, 1);
  assert.equal(s.enabled, false);
  assert.equal(formatSummaryLine(s), '同桌小记已关闭 · 本局不记录 · 点右侧可重新开启');
  assert.equal(formatBadgeLine(s), '🏅 竹庭同桌已点亮 · 连续同桌 1 天 · 仅存本机');
  const blocked = recordFinishedGame(st, baseInput({ version: 21 }), { dateKey: DAY1, now: dayNow(DAY1) + 3 });
  assert.equal(blocked.reason, 'disabled');
  assert.equal(blocked.badgeNew, false);
  assert.equal(blocked.badgeUnlocked, true);
  // 再开启后写新局，徽章不重复「新点亮」
  setNotesEnabled(st, true);
  const again = recordFinishedGame(st, baseInput({ version: 22 }), { dateKey: DAY2, now: dayNow(DAY2) });
  assert.equal(again.recorded, true);
  assert.equal(again.badgeNew, false);
  assert.equal(again.badgeUnlocked, true);
  assert.equal(loadSummary(st, DAY2).streakDays, 2);
});
test('finishWarmCopy：胜/负/平各 ≥3 条不重复温暖短句；当前 R1 文案保留为其中一条；({name}) 占位可替换', () => {
  for (const outcome of ['win', 'lose', 'draw']) {
    const arr = FINISH_WARM_LINES[outcome];
    assert.ok(Array.isArray(arr) && arr.length >= 3, `${outcome} 至少 3 条`);
    const titles = arr.map((x) => x.title);
    const subs = arr.map((x) => x.sub);
    assert.equal(new Set(titles).size, titles.length, `${outcome} 标题不可重复`);
    assert.equal(new Set(subs).size, subs.length, `${outcome} 副句不可重复`);
    for (const item of arr) {
      assert.ok(item.title.length >= 6 && item.sub.length >= 12, `${outcome} 文案过短`);
      assert.equal((item.sub.match(/[，。！～？]/g) || []).length >= 1, true);
    }
    assert.equal(new Set([...titles, ...subs]).size, titles.length + subs.length, '标题与副句全局不重复');
  }
  // 当前 R1 文案保留
  assert.ok(FINISH_WARM_LINES.win.some((x) => x.title === '五爪连珠 · 你赢啦！' && x.sub.includes('茶还温着')));
  assert.ok(FINISH_WARM_LINES.lose.some((x) => x.title.includes('五爪连珠获胜') && x.sub.includes('胜负皆风雅')));
  assert.ok(FINISH_WARM_LINES.draw.some((x) => x.title === '满盘和气 · 平局！' && x.sub.includes('81 格落满啦')));
  // 分类关键词与占位（供 lead E2E 的既有断言兼容）
  for (const item of FINISH_WARM_LINES.win) assert.ok(item.title.includes('你赢'), '胜局标题保留「你赢」');
  for (const item of FINISH_WARM_LINES.lose) {
    assert.ok(item.title.includes('{name}') && item.title.includes('获胜'), '负局标题含 {name} 且保留「获胜」');
    assert.equal(item.title.replaceAll('{name}', '奶橘').includes('奶橘'), true);
    assert.equal(item.sub.includes('{name}'), false);
  }
  for (const item of FINISH_WARM_LINES.draw) assert.ok(item.title.includes('平局'), '平局标题保留「平局」');
  // 轮换与边界
  for (const outcome of ['win', 'lose', 'draw']) {
    const n = FINISH_WARM_LINES[outcome].length;
    const seenTitles = new Set();
    for (let i = 0; i < n; i += 1) {
      const a = finishWarmCopy(outcome, i);
      assert.ok(a && a.title && a.sub);
      seenTitles.add(a.title);
      assert.deepEqual(finishWarmCopy(outcome, i + n), finishWarmCopy(outcome, i), '按周期轮换');
      assert.deepEqual(finishWarmCopy(outcome, i + n * 7), finishWarmCopy(outcome, i), '大 index 取模');
    }
    assert.equal(seenTitles.size, n, '一个周期内全部不同');
    assert.deepEqual(finishWarmCopy(outcome, -1), finishWarmCopy(outcome, 1), '负数 index 安全');
    assert.deepEqual(finishWarmCopy(outcome, 'x'), finishWarmCopy(outcome, 0), '非数字 index 回退 0');
  }
  assert.equal(finishWarmCopy('disconnect', 0), null);
  assert.equal(finishWarmCopy('', 0), null);
  assert.equal(finishWarmCopy(null, 0), null);
});
test('轮换规则：连续对局按 (total.games + 2 × version) 至少轮出 3 条不同结局文案（一个周期 4 条全轮换）', () => {
  // 模拟同一房间连续 6 局：version 递增、notes total.games 递增，index = total.games + 2 * version（每局 +3，与 4 互素）
  for (const outcome of ['win', 'lose', 'draw']) {
    const seen = new Set();
    for (let g = 0; g < 6; g += 1) {
      const index = (g + 1) + 2 * (10 + g);
      const copy = finishWarmCopy(outcome, index);
      seen.add(copy.title + '|' + copy.sub);
    }
    assert.equal(seen.size, 4, `${outcome} 6 局内应轮出全部 4 条文案，实际 ${seen.size}`);
  }
  // 30 局连续结算后：轮换仍稳定、徽章保持点亮、连续天数正确、统计准确
  const st = memoryStorage();
  const outcomes = ['win', 'lose', 'draw', 'win', 'win', 'lose'];
  const seenTitles = new Set();
  for (let i = 0; i < 30; i += 1) {
    const outcome = outcomes[i % outcomes.length];
    const res = recordFinishedGame(st, baseInput({
      endReason: outcome === 'draw' ? 'draw' : 'win',
      winner: outcome === 'win' ? 1 : outcome === 'lose' ? 2 : 0,
      myColor: 1,
      movesCount: outcome === 'draw' ? 81 : 9,
      version: 100 + i,
      lastMoveIdx: outcome === 'draw' ? 80 : 4,
      nonce: 'roomnonceR2',
    }), { dateKey: i < 15 ? DAY1 : DAY2, now: (i < 15 ? dayNow(DAY1) : dayNow(DAY2)) + i });
    assert.equal(res.recorded, true);
    assert.equal(res.badgeUnlocked, true);
    const copy = finishWarmCopy(outcome, res.summary.total.games + (100 + i) * 2);
    seenTitles.add(copy.title);
    assert.equal(copy.sub.includes('{name}'), false);
  }
  const sum = loadSummary(st, DAY2);
  assert.deepEqual(sum.total, { games: 30, wins: 15, losses: 10, draws: 5 });
  assert.equal(sum.streakDays, 2);
  assert.equal(sum.badgeUnlocked, true);
  assert.ok(seenTitles.size >= 3);
});
test('隐私（R2）：badgeUnlocked / streakDays 只由日期键与局数推导；落盘仍不含房码/IP/对手名/token', () => {
  const st = memoryStorage();
  recordFinishedGame(st, baseInput({ roomCode: ROOM_CODE, token: TOKEN, ip: FAKE_IP, opponentName: OPPONENT, address: LINK, version: 30 }), { dateKey: DAY1, now: dayNow(DAY1) });
  recordFinishedGame(st, baseInput({ roomCode: ROOM_CODE, token: TOKEN, ip: FAKE_IP, opponentName: OPPONENT, address: LINK, version: 31 }), { dateKey: DAY2, now: dayNow(DAY2) });
  recordFinishedGame(st, baseInput({ roomCode: ROOM_CODE, token: TOKEN, ip: FAKE_IP, opponentName: OPPONENT, address: LINK, version: 32 }), { dateKey: DAY3, now: dayNow(DAY3) });
  const raw = st._dump()[NOTES_STORAGE_KEY];
  for (const secret of [ROOM_CODE, FAKE_IP, TOKEN, OPPONENT, 'lan_room/index.html', 'http://', '8977', '汐汐', '奶橘', 'avatar', '竹庭']) {
    assert.equal(raw.includes(secret), false, `落盘不应包含: ${secret}`);
  }
  const parsed = JSON.parse(raw);
  assert.equal(parsed.badgeUnlocked, true);
  assert.equal(parsed.streakDays, undefined, 'streakDays 为派生值，不额外落盘');
  assert.deepEqual(Object.keys(parsed.days).sort(), [DAY1, DAY2, DAY3].sort());
  const s = loadSummary(st, DAY3);
  assert.equal(s.streakDays, 3);
  assert.equal(s.badgeUnlocked, true);
  assert.equal(s.badgeLabel, '竹庭同桌');
  assert.equal(s.badgeText, '🏅 竹庭同桌已点亮');
  assert.equal(formatBadgeLine(s), '🏅 竹庭同桌已点亮 · 连续同桌 3 天 · 仅存本机');
  // 旧数据（无 badgeUnlocked 字段）按 total.games 自动补点亮
  const legacy = memoryStorage({ [NOTES_STORAGE_KEY]: JSON.stringify({ version: 1, enabled: true, total: { games: 2, wins: 2, losses: 0, draws: 0 }, days: { [DAY1]: { games: 2, wins: 2, losses: 0, draws: 0 } }, recent: [], updatedAt: 0 }) });
  const ls = loadSummary(legacy, DAY1);
  assert.equal(ls.badgeUnlocked, true);
  assert.equal(ls.streakDays, 1);
  assert.equal(formatBadgeLine(ls), '🏅 竹庭同桌已点亮 · 连续同桌 1 天 · 仅存本机');
});

const passed = results.filter((r) => r.pass).length;
console.log(`\n结果: ${passed}/${results.length} 通过${failed ? `，${failed} 失败` : ''}`);
if (failed) process.exit(1);
process.exit(0);
