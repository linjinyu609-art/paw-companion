// 运行打包后的页面与云函数，微信身份、数据库和时钟在本地隔离。
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";
import vm from "node:vm";

const project = path.resolve(process.argv[2]);
const fn = path.join(project, "cloudfunctions/hongshiRoom/index.js");
const route = "subpackages/board_mahjong/pages/hongshi_room/index";
const pageFile = path.join(project, "miniprogram", route + ".js");
const load = file => readFileSync(file, "utf8");
const requireFn = createRequire(fn);
const core = requireFn("./hongshi_core.js");
assert.equal(load(path.join(path.dirname(fn), "hongshi_core.js")),
  load(path.join(project, "miniprogram/subpackages/board_mahjong/cores/hongshi_core.js")));
const cfg = JSON.parse(load(path.join(project, "project.config.json")));
assert.equal(cfg.miniprogramRoot, "miniprogram/");
assert.equal(cfg.cloudfunctionRoot, "cloudfunctions/");
assert.equal(requireFn("./config.js").appId || "touristappid", cfg.appid);

const docs = new Map();
let conflicts = 0;
const db = {
  command: { lte: n => n },
  collection(name) {
    assert.equal(name, "paw_hongshi_rooms");
    return {
      async add({ data }) {
        if (docs.has(data._id)) throw Error("duplicate");
        docs.set(data._id, { ...data });
      },
      where({ _id, version, expiresAt }) {
        return {
          async get() { return { data: docs.has(_id) ? [{ ...docs.get(_id) }] : [] }; },
          async update({ data }) {
            if (docs.get(_id)?.version !== version) {
              conflicts++;
              return { stats: { updated: 0 } };
            }
            docs.set(_id, { _id, ...data });
            return { stats: { updated: 1 } };
          },
          async remove() {
            for (const [id, doc] of docs) if (doc.expiresAt <= expiresAt) docs.delete(id);
          }
        };
      }
    };
  }
};

let now = Date.now();
const appId = "test-app";
function endpoint(OPENID, APPID = appId) {
  const cloud = { init() {}, database: () => db, getWXContext: () => ({ OPENID, APPID }) };
  const exports = {};
  vm.runInNewContext(load(fn), {
    exports, console, Date: { now: () => now },
    require: id => id === "wx-server-sdk" ? cloud : id === "./config.js" ? { appId } : requireFn(id)
  });
  return async data => JSON.parse(JSON.stringify(await exports.main(data)));
}
const users = ["test-a", "test-b", "test-c", "test-d", "test-e"];
const call = users.map(user => endpoint(user));
assert.equal((await endpoint("")({ type: "create", OPENID: users[0] })).ok, false);
assert.equal((await endpoint("user", "wrong")({ type: "create" })).ok, false);
assert.equal(docs.size, 0);

const privateRoom = code => JSON.parse(docs.get(code).body);
function checkVisible(t, user) {
  const room = privateRoom(t.code);
  assert.equal(room.members[t.seat], user);
  assert(!/test-|_secretTruth|members|revealChoice|seed|players|pendingResponders/.test(JSON.stringify(t)));
  if (!room.game) return;
  const g = room.game;
  assert.deepEqual(t.hand, g.players[t.seat].hand.map(c => c.id));
  assert.equal(t.seats.length, 4);
  for (const seat of t.seats) assert(!("hand" in seat));
  const visible = new Set([...t.hand, ...g.publicInfo.revealedRedCardsBySeat.flat(),
    ...g.publicInfo.playedCardsHistory.flatMap(p => p.cardIds)]);
  for (const c of core.STANDARD_DECK_54) {
    if (!visible.has(c.id)) assert(!JSON.stringify(t).includes(JSON.stringify(c.id)));
  }
}

const first = (await call[0]({ type: "create" })).table;
const code = first.code;
assert.match(code, /^[1-9]\d{5}$/);
assert(!(await call[0]({ type: "start", code, version: first.version })).ok);
const join = { type: "join", code };
const joins = await Promise.all(call.slice(1).map(run => run(join)));
assert.equal(joins.filter(r => r.ok).length, 3);
assert.equal(conflicts > 0, true);
assert.equal(new Set(joins.filter(r => r.ok).map(r => r.table.seat)).size, 3);
const members = privateRoom(code).members.map(u => call[users.indexOf(u)]);
const outsider = call[joins.findIndex(r => !r.ok) + 1];
assert(!(await outsider({ type: "sync", code, OPENID: users[0], seat: 0 })).table);
const version = docs.get(code).version;
assert(!(await members[1]({ type: "start", code, version, seat: 0 })).ok);
assert(!(await members[0]({ type: "start", code, version: first.version })).ok);
assert((await members[0]({ type: "start", code, version })).ok);
assert(!(await outsider(join)).ok);
const sync = { type: "sync", code };
for (let i = 0; i < 4; i++) {
  const a = (await members[i](sync)).table;
  checkVisible(a, privateRoom(code).members[i]);
  assert.deepEqual((await members[i](join)).table, a);
  assert.equal((await members[i]({ ...sync, version: a.version })).unchanged, true);
}
now += 46000;
let table = (await members[0](sync)).table;
assert.equal(table.phase, "PLAY_PHASE");
assert.equal(table.multiplier, 1);
const leadSeat = table.turn;
const leading = members[leadSeat];
const other = members[(leadSeat + 1) % 4];
const play = { type: "play", cards: ["H3"], version: table.version, code };
assert(!(await other({ ...play, seat: leadSeat })).ok);
assert(!(await leading({ ...play, type: "pass" })).ok);
assert(!(await leading({ ...play, cards: ["H3", "H3"] })).ok);
assert(!(await leading({ ...play, cards: [(await other(sync)).table.hand[0]] })).ok);
const twice = await Promise.all([leading(play), leading(play)]);
assert.equal(twice.filter(r => r.ok).length, 1);
assert.equal(privateRoom(code).game.publicInfo.playedCardsHistory.length, 1);
now += 46000;
table = (await leading(sync)).table;
assert.equal(table.recent[0].timedOut, true);
assert.equal(table.recent.length, 2);
now += 4 * 3600000;
assert((await leading(sync)).gone);

// 用真实的 Page 控制器走多部手机从建房到结算的流程，包括前后台与重连。
function phone(index) {
  let page;
  const storage = new Map();
  const timers = new Set();
  const schedule = () => { const id = Symbol(); timers.add(id); return id; };
  const clear = id => timers.delete(id);
  const wx = {
    cloud: {
      init({ env }) { assert.equal(env, "trial"); },
      async callFunction({ name, data }) {
        assert.equal(name, "hongshiRoom");
        return { result: await call[index](data) };
      }
    },
    getStorageSync: k => storage.get(k), setStorageSync: (k, v) => storage.set(k, v),
    removeStorageSync: k => storage.delete(k), showToast({ title }) { throw Error(title); }
  };
  vm.runInNewContext(load(pageFile), {
    Page: p => { page = p; }, wx, console, Date: { now: () => now },
    setTimeout: schedule, clearTimeout: clear, setInterval: schedule, clearInterval: clear,
    require: id => id === "./config.js" ? { env: "trial" } : id.endsWith("wx_audio.js")
      ? { playTap() {}, playCardTile() {}, playWinChord() {} } : createRequire(pageFile)(id)
  });
  page.setData = fields => Object.assign(page.data, fields);
  page.onLoad({});
  page.onShow();
  page.timers = timers;
  return page;
}

for (const count of [2, 3, 4]) {
  const phones = Array.from({ length: count }, (_, i) => phone(i));
  const host = phones[0];
  await host.create();
  assert(!host.data.error);
  const number = host.data.table.code;
  assert(host.onShareAppMessage().path.endsWith("?room=" + number));
  for (const guest of phones.slice(1)) {
    guest.onInput({ detail: { value: number } });
    await guest.join();
  }
  await host.send("sync");
  assert.equal(host.data.count, count);
  await host.send("start");
  const guest = phones[1];
  guest.onHide();
  assert.equal(guest.timers.size, 0);
  guest.onShow();
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(guest.data.table.seat, 1);
  let steps = 0;
  while (++steps < 220) {
    const game = privateRoom(number).game;
    if (game.phase === "ROUND_END") break;
    const seat = game.phase === "REVEAL_PHASE"
      ? game.players.findIndex(p => p.revealChoice === null) : game.turnSeat;
    const p = phones[seat];
    await p.send("sync");
    checkVisible(p.data.table, users[seat]);
    if (p.data.table.reveal) {
      await p.send("reveal", { choice: seat % 2 ? "HIDE" : "REVEAL" });
    } else if (p.data.table.hints.length) {
      p.hint();
      assert(p.data.selected.length);
      await p.play();
    } else {
      await p.send("pass");
    }
    assert.equal(p.data.error, "");
  }
  assert(steps < 220);
  for (const p of phones) {
    await p.send("sync");
    assert.equal(p.data.table.phase, "ROUND_END");
    assert.equal(p.data.seats.reduce((sum, s) => sum + s.score, 0), 0);
    assert.equal(p.data.table.version, host.data.table.version);
  }
  await host.send("again");
  assert.equal(host.data.table.phase, "WAIT");
  await host.send("leave");
  await guest.send("sync");
  assert(guest.data.isHost);
  for (const p of phones) { p.onUnload(); assert.equal(p.timers.size, 0); }
}
console.log("PASS · 云函数与模拟手机端 · 身份、并发、隐私、断线恢复、超时、2/3/4 人整局与重开");
