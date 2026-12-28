import test from "node:test";
import assert from "node:assert/strict";
import { once } from "node:events";
import { randomUUID } from "node:crypto";
import { gameServer } from "./build_server.mjs";
import { memoryStore, webStore } from "./build_store.mjs";

async function serve(t, options = {}) {
  const server = gameServer(options);
  server.listen(0, "localhost");
  await once(server, "listening");
  t.after(() => { server.close(); server.closeAllConnections(); });
  return "http://localhost:" + server.address().port + (options.hosted ? "/hongshi/" : "/");
}

async function guest(url, hosted = false) {
  let cookie = "";
  const request = async data => {
    const res = await fetch(url + "api", {
      method: "POST", headers: { "Content-Type": "application/json", "X-Paw-Client": "h5", cookie },
      body: JSON.stringify(data)
    });
    const next = res.headers.get("set-cookie");
    if (next) {
      assert.match(next, /HttpOnly/);
      assert.equal(next.includes("Secure"), hosted);
      cookie = next.split(";")[0];
    }
    const output = await res.json();
    assert(!JSON.stringify(output).includes(cookie.split("=")[1]));
    return output;
  };
  const info = await request({ type: "hello" });
  assert.equal(info.hosted, hosted);
  assert(cookie);
  return request;
}

async function snapshot(client, code) {
  const res = await client({ type: "sync", code });
  assert(res.ok, res.message);
  const table = res.table;
  assert(!/members|_secretTruth|players|seed|revealChoice|pendingResponders/.test(JSON.stringify(table)));
  for (const seat of table.seats) assert(!("hand" in seat));
  return table;
}

async function finish(guests, code) {
  for (let i = 0; i < 225; i++) {
    const state = await snapshot(guests[0], code);
    if (state.phase === "ROUND_END") {
      assert.equal(state.seats.reduce((n, s) => n + s.score, 0), 0);
      for (const guest of guests) assert.deepEqual((await snapshot(guest, code)).seats, state.seats);
      return state;
    }
    let seat = state.turn;
    if (state.phase === "REVEAL_PHASE") {
      const tables = await Promise.all(guests.map(g => snapshot(g, code)));
      seat = tables.findIndex(s => s.reveal);
    }
    assert(seat >= 0 && seat < guests.length);
    const g = guests[seat];
    const view = await snapshot(g, code);
    assert.equal(view.seat, seat);
    const action = view.reveal ? { type: "reveal", choice: "REVEAL" }
      : view.hints.length ? { type: "play", cards: view.hints[0] } : { type: "pass" };
    const response = await g({ code, version: view.version, ...action });
    assert(response.ok, response.message);
  }
  assert.fail("超过正常牌局的操作上限");
}

test("本机静态资源、房号、非法操作和重复请求", async t => {
  let now = 1;
  const url = await serve(t, { clock: () => now });
  for (const name of ["", "table.mjs", "table.css", "game_core.mjs", "audio.mjs", "teahouse.webp", "avatar_cat.png"]) {
    const res = await fetch(url + name);
    assert.equal(res.status, 200, name);
    await res.arrayBuffer();
  }
  for (const path of ["build_server.mjs", "build_cloud.mjs", "package.json", ".env", "api"]) {
    assert.equal((await fetch(url + path)).status, 404);
  }
  assert.equal((await fetch(url + "api", { method: "POST" })).status, 403);
  const guests = await Promise.all(Array.from({ length:5 }, () => guest(url)));
  const first = (await guests[0]({ type: "create" })).table;
  const { code } = first;
  assert.match(code, /^[1-9]\d{5}$/);
  assert(!(await guests[0]({ type:"start", code, version:first.version })).ok);
  const entries = await Promise.all(guests.slice(1).map(g => g({ type:"join", code })));
  assert.equal(entries.filter(r => r.ok).length, 3);
  const bySeat = [guests[0]];
  for (const [i, result] of entries.entries()) {
    if (result.ok) bySeat[result.table.seat] = guests[i + 1];
    else assert(!(await guests[i + 1]({ type:"sync", seat:0, code })).table);
  }
  const { version } = await snapshot(bySeat[0], code);
  assert(!(await bySeat[1]({ type:"start", version, code, seat:0 })).ok);
  assert(!(await bySeat[0]({ type:"start", version:first.version, code })).ok);
  assert((await bySeat[0]({ type:"start", version, code })).ok);
  const views = await Promise.all(bySeat.map(g => snapshot(g, code)));
  assert.equal(new Set(views.flatMap(s => s.hand)).size, 54);
  for (const view of views) {
    for (const other of views) if (other !== view) {
      for (const id of other.hand) assert(!JSON.stringify(view).includes(JSON.stringify(id)));
    }
  }
  now += 46000;
  const lead = await snapshot(bySeat[0], code);
  assert.equal(lead.phase, "PLAY_PHASE");
  const g = bySeat[lead.turn];
  const play = { type:"play", code, version:lead.version, cards:["H3"] };
  assert(!(await bySeat[(lead.turn + 1) % 4]({ ...play, seat:lead.turn })).ok);
  assert(!(await g({ ...play, cards:["H3","H3"] })).ok);
  const twice = await Promise.all([g(play),g(play)]);
  assert.equal(twice.filter(r => r.ok).length, 1);
  assert.equal((await snapshot(g, code)).recent.length, 1);
  now += 46000;
  assert((await snapshot(g, code)).recent[0].timedOut);
  now += 4 * 3600000;
  assert((await g({ type:"sync", code })).gone);
});

for (const count of [1,2,3,4]) {
  test(count + " 人整局、AI、同一身份重连与再次开局", async t => {
    const url = await serve(t);
    const guests = await Promise.all(Array.from({length:count}, () => guest(url)));
    const host = guests[0];
    const { code } = (await host({ type: count === 1 ? "practice" : "create" })).table;
    for (const g of guests.slice(1)) assert((await g({type:"join",code})).ok);
    const {version} = await snapshot(host, code);
    if (count > 1) assert((await host({ type:"start", code, version })).ok);
    for (const [i,g] of guests.entries()) {
      const before = await snapshot(g, code);
      assert.equal(before.seat, i);
      assert.deepEqual((await g({ type:"join", code })).table, before);
      assert((await g({ type:"sync", code, version:before.version })).unchanged);
    }
    const end = await finish(guests, code);
    const next = (await host({ type:"again", code, version:end.version })).table;
    if (count === 1) assert.equal(next.round, 2);
    else {
      assert.equal(next.phase, "WAIT");
      assert((await host({ type:"leave", code, version:next.version })).left);
      assert.equal((await snapshot(guests[1], code)).host, 1);
    }
  });
}

// 模拟 Node SDK 的扁平参数和 updated 字段，验证两个独立 HTTP 实例共享同一存储。
test("云端入口、口令、跨实例并发入桌和完整对局", async t => {
  const docs = memoryStore();
  const db = {
    command: { lte: n => n },
    collection(name) {
      assert.equal(name, "paw_hongshi_web");
      return {
        async add(doc) {
          assert(doc._id && doc.body);
          if (!docs.insert(doc._id, doc)) throw Error("duplicate");
        },
        where({ _id, version, expiresAt }) {
          return {
            remove: () => docs.purge(expiresAt),
            get: async () => ({ data: [docs.read(_id)] }),
            update: async doc => ({ updated: Number(docs.replace(_id, version, doc)) })
          };
        }
      };
    }
  };
  assert.throws(() => gameServer({ hosted:true }));
  const pin = randomUUID();
  const options = { hosted:true, hostPin:pin, store:webStore(db) };
  const a = await guest(await serve(t, options), true);
  const b = await guest(await serve(t, options), true);
  assert(!(await a({ type:"practice" })).ok);
  assert(!(await a({ type:"create" })).ok);
  const { code } = (await a({ type:"create", pin })).table;
  const { version } = (await b({ type:"join", code })).table;
  assert((await a({ type:"start", code, version })).ok);
  await finish([a,b], code);
});
