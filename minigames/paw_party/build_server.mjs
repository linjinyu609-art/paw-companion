import { readdirSync, readFileSync } from "node:fs";
import { gameServer, lanAddresses } from "../paw_northeast_hongshi/h5/build_server.mjs";
import { rules } from "./build_rooms.mjs";
import { games } from "./render_catalog.mjs";

export { lanAddresses };
const files = new Map();
const add = (route, path) => files.set(route, new URL(path, import.meta.url).href);
add("", "render_index.html");
add("index.html", "render_index.html");
for (const name of ["lobby.mjs", "games.mjs", "catalog.mjs", "party.css", "table.css"])
  add(name, "render_" + name);
add("teahouse.webp", "../paw_northeast_hongshi/h5/render_teahouse.webp");
add("qr.mjs", "../paw_northeast_hongshi/h5/build_qr.mjs");

// 原 H5 已经压缩了图片。仅读取发行目录中的游戏运行资源，开发脚本和服务端代码不对外开放。
const dist = new URL("../../dist_mobile_h5/", import.meta.url);
const registry = JSON.parse(readFileSync(new URL("minigames/registry.json", dist))).games;
for (const g of games) {
  const entry = registry.find(row => row.gameId === g.gameId);
  if (entry?.entryUrl !== "./minigames/" + g.gameId + "/index.html") throw Error("缺少游戏入口 " + g.title);
}
function mount(dir) {
  for (const item of readdirSync(new URL(dir, dist), { withFileTypes: true })) {
    const path = dir + item.name;
    if (item.isDirectory()) mount(path + "/");
    else if (item.isFile() && /^(?:index\.html|registry\.json|[\w-]+\.(?:mjs|png))$/.test(item.name) &&
      !/^(?:build_|render_|verify_|simulate_)/.test(item.name)) add("solo/" + path, new URL(path, dist));
  }
}
// 小窝展示的是发行版的完整单机目录，不能用好友房支持的游戏列表裁掉其他入口。
for (const dir of ["assets/", "assets_clean/", "visitors_clean/", "minigames/shared/"]) mount(dir);
for (const { gameId } of registry) {
  if (!/^paw_[a-z0-9_]+$/.test(gameId)) throw Error("单机游戏目录无效");
  mount("minigames/" + gameId + "/");
}
for (const file of ["index.html", "minigames/registry.json", "trivia_verified.json", "manifest.webmanifest"])
  add("solo/" + file, new URL(file, dist));

export const app = {
  prefix: "/party", rules, files,
  // 仅旧版单机页内嵌了脚本，不能放宽最外层大厅的 CSP。
  framePolicy: "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'self'; " +
    "style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; img-src 'self' data: blob:"
};
export function partyServer(options = {}) { return gameServer({ ...options, app }); }
