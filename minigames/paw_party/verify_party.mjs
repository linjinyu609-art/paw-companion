import { test } from "node:test";
import assert from "node:assert/strict";
import { randomBytes } from "node:crypto";
import { readFile } from "node:fs/promises";
import { once } from "node:events";
import createService from "../paw_northeast_hongshi/multiplayer/build_service.js";
import { memoryStore } from "../paw_northeast_hongshi/h5/build_store.mjs";
import { app, partyServer } from "./build_server.mjs";
import { games } from "./render_catalog.mjs";
import { rules } from "./build_rooms.mjs";

const users = Array.from({ length: 6 }, () => randomBytes(16).toString("hex"));
function valid(res) {
  assert.equal(res.ok, true, res.message);
  const text = JSON.stringify(res.table);
  for (const user of users) assert(!text.includes(user));
  assert(!/"(?:seed|wall|drawPile|session|eligibleMap|pendingKong|members|aiHand|playerHand|lockedWaits|choices)":/.test(text));
  return res.table;
}
async function room(id, count = 2, opt = {}) {
  let now = 100;
  const db = memoryStore();
  const servers = users.map(() => createService(null, db, () => now, true, rules));
  const request = (i, args) => servers[i](args, users[i]);
  const a = valid(await request(0, { type: "create", config: { id, ...opt }, name: "奶橘" }));
  const code = a.code;
  const sync = async (i = 0) => valid(await request(i, { type: "sync", code }));
  const all = () => Promise.all(users.slice(0, count).map((_, i) => sync(i)));
  const act = (v, type, data = {}) => request(v.slot, { type, code, version: v.version, epoch: v.epoch, ...data });
  const send = async (v, type, data) => valid(await act(v, type, data));
  const joins = await Promise.all(users.slice(1, count).map((_, n) =>
    request(n + 1, { type: "join", code, name: "奶橘", avatar: "unknown" })));
  assert.deepEqual(joins.map(r => valid(r).slot).sort(), Array.from({ length: count - 1 }, (_, i) => i + 1));
  async function start() {
    const tabs = await all();
    await Promise.all(tabs.filter(v => v.seat >= 0 && v.slot !== v.host)
      .map(v => send(v, "ready", { ready: true })));
    const host = await sync(tabs[0].host);
    return send(host, "start");
  }
  return { code, sync, all, act, send, request, start, setTime(value) { now = value; } };
}
function decide(v) {
  const m = v.match, i = v.seat;
  if (i < 0) return null;
  if (m.options?.length) {
    assert(m.hint >= 0);
    return { action: "tile", index: m.hint };
  }
  if (m.reveal) return { action: "reveal", choice: "REVEAL" };
  if (v.phase === "CHALLENGE" && m.submitted[i] === null) return { action: "score", score: i * 42, challenge: m.challenge };
  if (m.turn !== i) return null;
  switch (v.config.id) {
    case "red": return m.hints.length ? { action: "play", cards: m.hints[0] } : { action: "pass" };
    case "flip": return { action: "place", cell: m.legal[0] };
    case "color": return { action: m.hint.type, cards: m.hint.uids, suit: m.hint.wildSuit };
    case "tea": return { action: "pick", slot: m.tray.find(x => !x.inLeftCup).slotIdx };
  }
}
async function finish(r) {
  for (let k = 0; k < 600; k++) {
    const tabs = await r.all();
    if (tabs[0].phase === "ROUND_END") {
      const result = tabs[0].history[0];
      tabs.forEach(v => assert.deepEqual(v.history[0], result));
      const scores = result.rows.map(p => p.score);
      assert(scores.every(Number.isFinite));
      if (["red", "chuan", "jin"].includes(result.id)) assert.equal(scores.reduce((x, y) => x + y), 0);
      return result;
    }
    const actions = tabs.map(v => [v, decide(v)]).filter(([, a]) => a);
    assert(actions.length, "必须有真人可操作");
    await Promise.all(actions.map(([v, a]) => r.send(v, "move", a)));
  }
  assert.fail("牌局没有结束");
}

test("同一房间轮换九款游戏，重置准备、同步结算、保留最近八局", async () => {
  const r = await room("red", 4);
  for (const g of games) {
    const v = await r.send(await r.sync(), "settings", { config: { id: g.id } });
    assert(v.ready.every(x => !x));
    assert.equal((await r.act(v, "start")).ok, false);
    const round = await r.start();
    assert.equal(round.players.length, g.size);
    const result = await finish(r);
    assert.equal(result.id, g.id);
    assert.equal(result.rows.length, g.size);
    await r.send(await r.sync(), "again");
  }
  const after = await r.sync();
  assert.equal(after.round, 9);
  assert.equal(after.history.length, 8);
});
test("双人彩爪对局的手牌隔离、三人轮换、观战拒绝出牌、四人房满员", async () => {
  const r = await room("color", 4);
  const v = await r.sync();
  assert.equal(new Set(v.people.map(p => p.name)).size, 4);
  assert.equal((await r.request(4, { type: "join", code: r.code })).ok, false);
  await r.send(v, "rotate");
  const spectator = await r.start();
  assert.equal(spectator.seat, -1);
  assert.deepEqual(spectator.match.hand, []);
  assert.equal(spectator.match.hint, null);
  assert.equal((await r.act(spectator, "move", { action: "draw", seat: 0 })).ok, false);
  const a = await r.sync(1), b = await r.sync(2);
  assert(a.match.hand.every(c => !b.match.hand.some(d => d.uid === c.uid)));
  await finish(r);
});
test("同一步并发与重复操作只生效一次，离开交接房主，过期回收", async () => {
  const r = await room("flip");
  const v = await r.start();
  const dup = await Promise.all([0, 1].map(() => r.act(v, "move", decide(v))));
  assert.equal(dup.filter(x => x.ok).length, 1);
  assert.equal((await r.sync()).match.counts.reduce((a, b) => a + b), 5);
  assert.equal((await r.act(await r.sync(1), "move", { action: "place", cell: -1 })).ok, false);
  await finish(r);
  await r.send(await r.sync(), "again");
  assert.equal((await r.act(await r.sync(), "leave")).left, true);
  assert.equal((await r.sync(1)).host, 1);
  r.setTime(5 * 3600000);
  assert((await r.request(1, { type: "sync", code: r.code })).gone);
});
test("三人川麻血流，定缺互不可见，同窗各答一次，禁用 AI 时需满四人", async () => {
  const r = await room("chuan", 3, { bots: false });
  const v = await r.sync();
  assert.match(v.blocked, /四位/);
  assert(!(await r.act(await r.sync(1), "settings", { config: { id: "flip" } })).ok);
  await r.send(v, "settings", { config: { id: "chuan", mode: "xueliu", seconds: 30 } });
  await r.start();
  const [a, b, c] = await r.all();
  assert.equal(a.deadline, 30100);
  assert.equal(a.config.mode, "xueliu");
  assert(a.match.hand.every(u => !b.match.hand.includes(u)));
  r.setTime(5000);
  await r.send(b, "move", decide(b));
  assert.equal((await r.sync()).match.seats[1].missing, -1);
  assert.equal((await r.sync()).deadline, a.deadline);
  assert(!(await r.act(b, "move", decide(b))).ok);
  await Promise.all([a, c].map(x => r.send(x, "move", decide(x))));
  assert.notEqual((await r.sync()).phase, "CHOOSE_MISSING");
  await finish(r);
});
test("两人实战与 AI 补位，断线超时后可完成全部玩法", async () => {
  for (const g of games) {
    const r = await room(g.id);
    let v = await r.start();
    for (let i = 0; i < 600 && v.phase !== "ROUND_END"; i++) {
      assert(v.deadline > 0);
      r.setTime(v.deadline);
      v = await r.sync();
    }
    assert.equal(v.phase, "ROUND_END");
    assert.equal(v.history.length, 1);
  }
});
test("旧版每个单机入口和封面均可加载，云端入口只做本机模拟", async t => {
  const pin = randomBytes(24).toString("hex");
  const server = partyServer({ hosted: true, hostPin: pin });
  server.listen(0, "localhost");
  await once(server, "listening");
  t.after(() => server.close());
  const url = "http://localhost:" + server.address().port + "/party/";
  for (const file of new Set(app.files.values())) assert((await readFile(new URL(file))).length);
  const reg = await (await fetch(url + "solo/minigames/registry.json")).json();
  for (const g of games) {
    const row = reg.games.find(r => r.gameId === g.gameId);
    for (const key of ["entryUrl", "coverIcon"]) assert.equal((await fetch(new URL(row[key], url + "solo/"))).status, 200);
  }
  for (const file of ["build_cloud.mjs", "solo/build_server.mjs", "package.json", "solo/minigames/paw_party/build_rooms.mjs"])
    assert.equal((await fetch(url + file)).status, 404);
  const post = (data, cookie = "") => fetch(url + "api", { method: "POST",
    headers: { cookie, "content-type": "application/json", "x-paw-client": "h5" }, body: JSON.stringify(data) });
  const hello = await post({ type: "hello" });
  const auth = hello.headers.get("set-cookie");
  assert.match(auth, /HttpOnly.*Secure/);
  const cookie = auth.split(";")[0];
  assert.equal((await post({ type: "create" }, cookie)).status, 403);
  const table = valid(await (await post({ type: "create", pin }, cookie)).json());
  assert(!JSON.stringify(table).includes(pin));
});

test("本机三款四人牌桌可即时练习、恢复、再开和退出，练习房不可被别人加入", async () => {
  const request = createService(null, memoryStore(), () => 10, true, rules);
  for (const id of ["red", "chuan", "jin"]) {
    let v = valid(await request({ type: "practice", config: { id } }, users[0]));
    const { code } = v;
    assert(v.practice);
    assert.equal(v.players.filter(p => p.bot).length, 3);
    assert(!(await request({ type: "join", code }, users[1])).ok);
    for (let n = 0; n < 400 && v.phase !== "ROUND_END"; n++) {
      const next = decide(v);
      assert(next);
      v = valid(await request({ type: "move", code, version: v.version, ...next }, users[0]));
    }
    assert.equal(v.phase, "ROUND_END");
    const again = valid(await request({ type: "again", code, version: v.version }, users[0]));
    assert.equal(again.round, 2);
    assert.equal(valid(await request({ type: "sync", code }, users[0])).version, again.version);
    assert((await request({ type: "leave", code, version: again.version }, users[0])).left);
  }
});

test("朋友刚入座时可换游戏，旧规则下的准备不能跨到新牌桌", async () => {
  const r = await room("red");
  const before = await r.sync();
  valid(await r.request(2, { type: "join", code: r.code }));
  const stale = await r.sync(1);
  const after = await r.send(before, "settings", { config: { id: "flip" } });
  assert.equal(after.config.id, "flip");
  assert(!(await r.act(stale, "ready", { ready: true })).ok);
  const fresh = await r.sync(1);
  assert.equal(fresh.ready[1], false);
  await r.send(fresh, "ready", { ready: true });
  const next = await r.send(await r.sync(), "start");
  assert.equal(next.phase, "FLIP");
  assert.equal((await r.sync(2)).seat, -1);
});
