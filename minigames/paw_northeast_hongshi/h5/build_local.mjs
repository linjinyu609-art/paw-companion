import { gameServer, lanAddresses } from "./build_server.mjs";
import { execFile } from "node:child_process";

const addresses = process.argv.includes("--lan") ? lanAddresses() : [];
const port = Number(process.env.PORT || 8787);
const server = gameServer({ addresses });
function openLobby() {
  if (process.platform === "darwin" && process.argv.includes("--open")) {
    execFile("open", ["http://localhost:" + port + "/"]);
  }
}
server.on("error", async err => {
  if (err.code === "EADDRINUSE" && process.argv.includes("--open")) {
    const response = await fetch("http://localhost:" + port + "/", {
      signal: AbortSignal.timeout(2000), redirect: "error"
    }).catch(() => null);
    if (response?.ok && (await response.text()).includes("<title>东北红十 · 喵爪桌伴</title>")) {
      console.log("好友房已启动，正在打开浏览器。");
      openLobby();
      return;
    }
  }
  console.error(err.code === "EADDRINUSE" ? "端口已在使用。若已启动，直接在浏览器打开下方地址。" : "启动失败：" + err.code);
  console.error("http://localhost:" + port + "/");
  process.exitCode = 1;
});
server.listen(port, addresses.length ? undefined : "localhost", () => {
  console.log("东北红十 · 好友房已启动，关闭此窗口会结束本机牌局。");
  console.log("电脑打开  http://localhost:" + server.address().port + "/");
  for (const ip of addresses) console.log("同一 Wi-Fi 的手机打开  http://" + ip + ":" + server.address().port + "/");
  if (!addresses.length) console.log("当前仅限本机访问。连接 Wi-Fi 后可使用 --lan 启动。");
  openLobby();
});
