"use strict";

const { randomInt, randomBytes } = require("crypto");
const createRules = require("./build_room.js");
const TTL = 4 * 60 * 60 * 1000;

function encode(room, now) {
  return {
    version: randomBytes(12).toString("hex"),
    expiresAt: room.members.some(Boolean) ? now + TTL : now,
    body: JSON.stringify(room)
  };
}

// 身份由各平台的入口提供。请求中的 seat、user、seed 等字段不能指定身份或发牌结果。
module.exports = function createService(core, store, clock = Date.now, allowPractice = false, rules = createRules(core)) {
  const { RuleError, check, newRoom, change, expireTurn, view, join } = rules;

  function response(code, version, room, seat, message = "") {
    return { ok: !message, message, table: { code, version, ...view(room, seat) }, now: clock() };
  }

  async function create(user, now, req, practice = false) {
    await store.purge(now);
    const room = newRoom(user, req);
    if (practice) {
      room.practice = true;
      change(room, 0, { type: "start" }, now);
    }
    for (let i = 0; i < 5; i++) {
      const code = String(randomInt(100000, 1000000));
      const doc = encode(room, now);
      if (await store.insert(code, doc)) return response(code, doc.version, room, 0);
    }
    throw new RuleError("暂时无法分配房号，请重试");
  }

  async function dispatch(req, user) {
    check(typeof user === "string" && user, "请重新进入好友房");
    if (req.type === "create") return create(user, clock(), req);
    if (allowPractice && req.type === "practice") return create(user, clock(), req, true);
    const code = req.code;
    check(typeof code === "string" && /^[1-9]\d{5}$/.test(code), "请输入六位房号");

    for (let i = 0; i < 5; i++) {
      const doc = await store.read(code);
      const now = clock();
      if (!doc || doc.expiresAt <= now) return { ok: false, gone: true, message: "房间不存在或已过期" };
      const room = JSON.parse(doc.body);
      let seat = room.members.indexOf(user);
      let message = "";
      if (seat === -1) {
        if (req.type !== "join") return { ok: false, gone: true, message: "请先加入房间" };
        check(!room.game, "已经开局，请等下一局");
        seat = room.members.indexOf(null);
        check(seat !== -1, "这桌已坐满");
        room.members[seat] = user;
        if (join) join(room, seat, req);
      } else if (expireTurn(room, now)) {
        if (req.type !== "sync" && req.type !== "join") message = "本回合已超时，牌桌已同步";
      } else if (req.type === "sync" || req.type === "join") {
        if (req.type === "sync" && req.version === doc.version) return { ok: true, unchanged: true, now };
        return response(code, doc.version, room, seat);
      } else {
        if (req.version !== doc.version && !rules.canRebase?.(room, seat, req)) {
          return response(code, doc.version, room, seat, "牌桌已更新，请重新操作");
        }
        change(room, seat, req, now);
      }

      // 冲突时重读房间。单人出牌必须匹配版本，多人同时选择只允许当前窗口内未答复的座位操作。
      const next = encode(room, now);
      if (!await store.replace(code, doc.version, next)) continue;
      if (!room.members[seat]) return { ok: true, left: true };
      return response(code, next.version, room, seat, message);
    }
    throw new RuleError("牌桌繁忙，请重试");
  }

  return async (req, user) => {
    try {
      return await dispatch(req || {}, user);
    } catch (err) {
      if (err instanceof RuleError) return { ok: false, message: err.message };
      throw err;
    }
  };
};
