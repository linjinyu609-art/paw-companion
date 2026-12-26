import { createServer } from "node:http";
import { readFile } from "node:fs/promises";
import { createHash, randomBytes } from "node:crypto";
import { networkInterfaces } from "node:os";
import { BlockList } from "node:net";
import * as core from "../game_core.mjs";
import createService from "../multiplayer/build_service.js";
import { memoryStore } from "./build_store.mjs";

// 按白名单送出前端资源，绝不把云函数、配置或仓库作为静态根目录。
const files = new Map([
  ["", "render_index.html"], ["index.html", "render_index.html"], ["table.css", "render_table.css"],
  ["table.mjs", "render_table.mjs"], ["teahouse.webp", "render_teahouse.webp"], ["qr.mjs", "build_qr.mjs"],
  ["game_core.mjs", "../game_core.mjs"], ["audio.mjs", "../../shared/paw_audio_juice.mjs"]
]);
for (const asset of ["avatar_cat", "avatar_fox", "avatar_whale", "joker_cat_king",
  "red_ten_ruby_crown", "card_back_tanghulu_paw"]) {
  files.set(asset + ".png", "../assets/" + asset + ".png");
}
const types = { html: "text/html; charset=utf-8", mjs: "text/javascript; charset=utf-8",
  css: "text/css; charset=utf-8", png: "image/png", json: "application/json", webmanifest: "application/manifest+json", webp: "image/webp" };

export function lanAddresses() {
  return Object.entries(networkInterfaces())
    .filter(([name]) => !/^(utun|docker|veth|bridge|awdl|llw)/.test(name))
    .sort(([a], [b]) => Number(b === "en0") - Number(a === "en0"))
    .flatMap(([, list]) => list.filter(info => !info.internal && info.family === "IPv4").map(info => info.address));
}

// 只放行本机和启动时选出的局域网网段，避免在其他网卡上对外提供试玩服务。
function localAccess(addresses) {
  const subnet = new BlockList();
  const hosts = new Set(["localhost", ...addresses]);
  for (const info of Object.values(networkInterfaces()).flat()) {
    if (info.internal) hosts.add(info.family === "IPv6" ? "[" + info.address + "]" : info.address);
    if (addresses.includes(info.address) && info.cidr) {
      const prefix = Number(info.cidr.split("/")[1]);
      if (prefix > 0) subnet.addSubnet(info.address, prefix);
    }
  }
  return (host, socket) => {
    const from = socket.remoteAddress?.replace(/^::ffff:/, "");
    const to = socket.localAddress?.replace(/^::ffff:/, "");
    if (!from || !host.endsWith(":" + socket.localPort) || !hosts.has(host.slice(0, host.lastIndexOf(":")))) return false;
    return from === to || (addresses.includes(to) && subnet.check(from));
  };
}

async function requestData(req) {
  let raw = "";
  req.setEncoding("utf8");
  for await (const part of req) {
    raw += part;
    if (raw.length > 2048) return null;
  }
  try {
    const obj = JSON.parse(raw);
    return obj && typeof obj.type === "string" ? obj : null;
  } catch { return null; }
}

// 云端还应设置网关限频。这里限制单实例的连续尝试，不保留长期访问记录。
function attemptLimit() {
  const clients = new Map();
  return key => {
    const now = Date.now();
    if (clients.size >= 2048) {
      for (const [id, value] of clients) if (value.until < now) clients.delete(id);
      if (clients.size >= 2048 && !clients.has(key)) return false;
    }
    if (!clients.has(key) || clients.get(key).until < now) clients.set(key, { count: 0, until: now + 30000 });
    return ++clients.get(key).count <= 18;
  };
}

export function gameServer({ store = memoryStore(), hosted = false, hostPin, clock, addresses = [], app } = {}) {
  if (hosted && (!hostPin || hostPin.length < 8 || hostPin.length > 128)) throw Error("请在云端配置 8 至 128 位开桌口令 PAW_HOST_PIN");
  const dispatch = createService(core, store, clock, !hosted, app?.rules);
  const assets = app?.files ?? files;
  const prefix = app?.prefix ?? "/hongshi";
  const allow = attemptLimit();
  const local = hosted ? null : localAccess(addresses);
  return createServer(async (req, res) => {
    res.setHeader("X-Content-Type-Options", "nosniff");
    res.setHeader("Content-Security-Policy", "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; style-src 'self' 'unsafe-inline'");
    res.setHeader("Referrer-Policy", "no-referrer");
    res.setHeader("Cache-Control", "no-store");
    const json = (status, result) => {
      res.writeHead(status, { "Content-Type": "application/json; charset=utf-8" });
      res.end(JSON.stringify(result));
    };
    try {
      const host = req.headers.host || "";
      const port = req.socket.localPort;
      if (local && !local(host, req.socket)) {
        return json(403, { message: "请使用启动器显示的地址" });
      }
      const path = req.url.split("?")[0];
      if (path === prefix) {
        res.writeHead(302, { Location: prefix + "/" });
        return res.end();
      }
      const key = path.startsWith(prefix + "/") ? path.slice(prefix.length + 1) : path.slice(1);
      if (req.method === "GET" && assets.has(key)) {
        const name = assets.get(key);
        const ext = name.split(".").pop();
        const file = await readFile(new URL(name, import.meta.url));
        if (app?.framePolicy && key.startsWith("solo/")) res.setHeader("Content-Security-Policy", app.framePolicy);
        if (ext === "png" || ext === "webp") res.setHeader("Cache-Control", "public, max-age=3600");
        else res.setHeader("Cache-Control", "no-cache");
        res.writeHead(200, { "Content-Type": types[ext] });
        return res.end(file);
      }
      if (req.method !== "POST" || key !== "api") return json(404, { message: "找不到该页面" });
      if (req.headers["x-paw-client"] !== "h5" || !/^application\/json\b/i.test(req.headers["content-type"] || "") ||
          req.headers["sec-fetch-site"] === "cross-site") return json(403, { message: "请从好友房内操作" });
      const data = await requestData(req);
      if (!data) return json(400, { message: "请求无效" });

      const cookie = /(?:^|;\s*)paw_hs=([a-f0-9]{64})(?:;|$)/.exec(req.headers.cookie || "")?.[1];
      if (data.type === "hello") {
        if (!cookie) res.setHeader("Set-Cookie", "paw_hs=" + randomBytes(32).toString("hex") +
          "; Path=/; SameSite=Lax; HttpOnly; Max-Age=604800" + (hosted ? "; Secure" : ""));
        // 回环地址不能发给手机，优先替换为本机 Wi-Fi 地址。
        const localHost = !hosted && !addresses.some(ip => host === ip + ":" + port);
        return json(200, { ok: true, hosted, localHost, lan: localHost && addresses.length
          ? "http://" + addresses[0] + ":" + port + "/" : "" });
      }
      if (!cookie) return json(401, { message: "浏览器身份已失效，请允许 Cookie 并刷新" });
      const user = createHash("sha256").update(cookie).digest("hex");
      if (["create", "join", "practice"].includes(data.type)) {
        if (!allow(hosted ? user : req.socket.remoteAddress)) {
          return json(429, { message: "尝试太频繁，请稍后再试" });
        }
        if (hosted && data.type === "create" && data.pin !== hostPin) {
          return json(403, { message: "开桌口令不正确" });
        }
      }
      return json(200, await dispatch(data, user));
    } catch (err) {
      if (err.code === "ENOENT") return json(404, { message: "资源不存在" });
      console.error("房间服务暂不可用", err.code || err.name);
      if (!res.headersSent) json(503, { retry: true, message: "连接中断，正在重连" });
      else res.end();
    }
  });
}
