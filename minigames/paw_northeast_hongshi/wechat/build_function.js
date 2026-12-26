"use strict";

const cloud = require("wx-server-sdk");
const createService = require("./build_service.js");
const { appId } = require("./config.js");

cloud.init({ env: cloud.DYNAMIC_CURRENT_ENV });
const db = cloud.database();
const rooms = db.collection("paw_hongshi_rooms");
const store = {
  purge: now => rooms.where({ expiresAt: db.command.lte(now) }).remove(),
  async read(code) {
    return (await rooms.where({ _id: code }).get()).data[0];
  },
  async insert(code, doc) {
    try {
      await rooms.add({ data: { _id: code, ...doc } });
      return true;
    } catch (err) {
      if (await this.read(code)) return false;
      throw err;
    }
  },
  async replace(code, version, data) {
    const result = await rooms.where({ _id: code, version }).update({ data });
    return result.stats.updated === 1;
  }
};
const dispatch = createService(require("./hongshi_core.js"), store, () => Date.now());

exports.main = async function (event) {
  const { OPENID, APPID } = cloud.getWXContext();
  if (!appId || APPID !== appId || !OPENID) return { ok: false, message: "请用已关联的微信小程序进入" };
  try {
    return await dispatch(event, OPENID);
  } catch (err) {
    console.error("红十云端读写失败", err.errCode || err.code || err.name);
    return { ok: false, retry: true, message: "云端读写失败，请检查云环境和房间集合" };
  }
};
