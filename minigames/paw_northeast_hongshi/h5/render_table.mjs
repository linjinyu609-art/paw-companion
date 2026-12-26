import { getCard } from "./game_core.mjs";
import { PawSynthAudio } from "./audio.mjs";

const $ = id => document.getElementById(id);
const names = ["奶橘", "汐汐", "雪团", "小橘王"];
const art = ["avatar_cat", "avatar_whale", "avatar_fox", "joker_cat_king"];
const icon = name => '<svg aria-hidden="true"><use href="#' + name + '"/></svg>';
const avatar = seat => '<img alt="" src="./' + art[seat] + '.png">';
const validRoom = code => /^[1-9]\d{5}$/.test(code);
const stored = key => { try { return localStorage.getItem("paw.hs." + key); } catch { return null; } };
function save(key, value) {
  try { localStorage.setItem("paw.hs." + key, value); } catch { /* 禁用存储时仍可手动输入房号 */ }
}
const audio = new PawSynthAudio(stored("mute") === "1");
let session, table, poll, syncRequest, toastTimer, busy = false, failures = 0;
let offset = 0, selected = new Set(), hintIndex = 0;
const myTurn = () => table && table.turn === table.seat;
const inGame = () => table && ["PLAY_PHASE", "REVEAL_PHASE"].includes(table.phase);
const secondsLeft = () => Math.max(0, Math.ceil((table.deadline - Date.now() - offset) / 1000));
const badge = (s, i) => i === table.seat ? "我" : s.human ? "好友" : "AI";
const nickname = i => i === table.seat ? "你" : names[i];

function notify(message) {
  clearTimeout(toastTimer);
  $("toast").textContent = message;
  $("toast").hidden = false;
  toastTimer = setTimeout(() => { $("toast").hidden = true; }, 2600);
}
function dialog(title, markup) {
  $("modalTitle").textContent = title;
  $("modalBody").innerHTML = markup;
  $("modal").showModal();
}
$("close").onclick = () => $("modal").close();
$("modal").onclick = e => {
  if (e.target !== $("modal")) return;
  const r = e.target.getBoundingClientRect();
  if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom) $("modal").close();
};
$("rules").onclick = () => dialog("玩法说明", '<div class="rules">' +
  '<p><b>找朋友</b>四人一桌，至少两位真人。拿到 ♥10 和 ♦10 的人同队，一人拿到两张则单挑三家。</p>' +
  '<p><b>亮牌</b>有红十可选择亮牌或暗打。每亮一家翻一倍，所有人选完再公开。超时默认暗打。</p>' +
  '<p><b>出牌</b>首手必须带 ♥3。可出单张、对子或至少五张的连续顺子。顺子不含 2、王或红十。跟牌需同型、等长且更大，也可出炸弹或不出。</p>' +
  '<p><b>大小</b>红十 ＞ 大王 ＞ 小王 ＞ 2 ＞ A 到 3。双红十 ＞ 双王 ＞ 四张炸弹 ＞ 三张炸弹 ＞ 普通牌型。</p>' +
  '<p><b>操作</b>点牌选中或取消，提示只选牌。每步 45 秒，超时由 AI 代打一步。先出完有利，按队伍名次计分。</p></div>');
function soundUI() {
  $("mute").innerHTML = icon(audio.muted ? "silent" : "volume");
  $("mute").setAttribute("aria-label", audio.muted ? "打开音效" : "关闭音效");
}
$("mute").onclick = () => {
  audio.setMuted(!audio.muted);
  save("mute", audio.muted ? "1" : "0");
  soundUI();
  audio.playBubble();
};
soundUI();

async function post(data, controller = new AbortController()) {
  const timeout = setTimeout(() => controller.abort(), 12000);
  try {
    const response = await fetch("./api", {
      method: "POST", credentials: "same-origin", signal: controller.signal,
      headers: { "Content-Type": "application/json", "X-Paw-Client": "h5" },
      body: JSON.stringify(data)
    });
    const result = await response.json();
    if (response.status === 401) return { ...result, gone: true, reset: true };
    if (response.status >= 500 || result.retry) throw Error("retry");
    return result;
  } finally { clearTimeout(timeout); }
}

function schedule() {
  clearTimeout(poll);
  if (!table || busy || document.hidden || !$("paused").hidden) return;
  let delay = inGame() ? 1200 : 2000;
  if (myTurn() || table.reveal) delay = 6500;
  if (table.deadline) delay = Math.min(delay, Math.max(400, table.deadline - Date.now() - offset + 150));
  if (failures) delay = Math.min(15000, 1200 * 2 ** failures);
  poll = setTimeout(sync, delay);
}
function disconnected() {
  failures++;
  if (table) {
    $("network").textContent = "正在重连 · 请保留当前页面";
    $("network").hidden = false;
  } else {
    $("connection").textContent = "连接失败";
    $("connection").classList.remove("online");
    $("retry").hidden = false;
    notify("连接失败，请检查网络与房间服务");
  }
}

function receive(result) {
  failures = 0;
  $("network").hidden = true;
  if (result.now) offset = result.now - Date.now();
  if (result.gone || result.left) {
    $("toast").hidden = true;
    if (table ? !table.practice : stored("room") === $("code").value) save("room", "");
    table = null;
    if ($("modal").open) $("modal").close();
    $("code").value = "";
    history.replaceState(null, "", location.pathname);
    render();
  } else if (result.table) {
    $("toast").hidden = true;
    const prev = table;
    table = result.table;
    if (prev?.phase !== table.phase || prev?.turn !== table.turn) {
      if ($("modal").open) $("modal").close();
    }
    selected.clear();
    hintIndex = 0;
    if (!table.practice) save("room", table.code);
    if (location.hash) history.replaceState(null, "", location.pathname);
    render();
    if (prev && table.phase === "ROUND_END" && prev.phase !== "ROUND_END" && table.seats[table.seat].score > 0) {
      audio.playVictoryChord();
    } else if (myTurn() && prev?.turn !== table.seat) audio.playBubble(480);
    else if (!prev) audio.playMarimba();
  }
  if (!result.ok && result.message) { audio.playSoftBump(); notify(result.message); }
  if (result.reset) session = null;
}

// 轮询只读版本。用户点按钮时停止旧轮询，防止慢响应把新牌局盖回去。
async function sync() {
  if (!table || busy || syncRequest || document.hidden || !$("paused").hidden) return;
  const req = new AbortController();
  syncRequest = req;
  try {
    const result = await post({ type: "sync", code: table.code, version: table.version }, req);
    if (req === syncRequest) receive(result);
  } catch {
    if (req === syncRequest) disconnected();
  } finally {
    if (req === syncRequest) { syncRequest = null; schedule(); }
  }
}
function stopSync() {
  clearTimeout(poll);
  syncRequest?.abort();
  syncRequest = null;
}
async function send(type, args = {}) {
  if (busy || !session) return;
  stopSync();
  audio.ensureContext();
  busy = true;
  document.body.setAttribute("aria-busy", "true");
  try {
    const command = table ? { type, code: table.code, version: table.version, ...args } : { type, ...args };
    const result = await post(command);
    receive(result);
    if (type === "play" && result.ok) audio.playMarimba(650);
  } catch { disconnected(); }
  finally {
    busy = false;
    document.body.removeAttribute("aria-busy");
    if (!session) boot();
    else schedule();
  }
}

function lobbyControls() {
  const last = stored("room");
  $("resume").hidden = !validRoom(last);
  $("resume").textContent = "回到上桌 · " + last;
  $("create").disabled = !session;
  $("join").disabled = !session || !validRoom($("code").value);
}
async function boot() {
  $("retry").hidden = true;
  $("connection").textContent = "正在连接";
  try {
    const info = await post({ type: "hello" });
    if (!info.ok) throw Error("offline");
    session = info;
    $("connection").textContent = info.hosted ? "云端好友场" : info.localHost && !info.lan ? "本机试玩" : "局域网试玩";
    $("connection").classList.add("online");
    $("solo").hidden = info.hosted;
    $("mobile").hidden = info.localHost && !info.lan;
    lobbyControls();
  } catch { disconnected(); }
}
$("retry").onclick = boot;
$("solo").onclick = () => send("practice");
$("create").onclick = () => {
  if (!session.hosted) return send("create");
  dialog("创建房间", '<form id="unlock"><p>本次内测仅限受邀房主开桌</p><input id="pin" type="password" placeholder="请输入开桌口令" maxlength="128" required autocomplete="off"><button class="primary wide">确定开桌</button></form>');
  $("unlock").onsubmit = e => {
    e.preventDefault();
    const pin = $("pin").value;
    $("pin").value = "";
    $("modal").close();
    send("create", { pin });
  };
};
$("resume").onclick = () => {
  $("code").value = stored("room");
  send("sync", { code: stored("room") });
};
$("code").oninput = () => {
  $("code").value = $("code").value.replace(/\D/g, "").slice(0,6);
  lobbyControls();
};
$("joinForm").onsubmit = e => {
  e.preventDefault();
  if (validRoom($("code").value)) send("join", { code: $("code").value });
};
$("start").onclick = () => send("start");
$("again").onclick = () => send("again");
$("return").onclick = () => {
  if (table.practice) {
    stopSync();
    table = null;
    render();
    return;
  }
  if (inGame()) {
    dialog("暂离牌桌", '<p>你的座位会保留。用同一浏览器点「回到上桌」即可继续。倒计时不会暂停。</p><button class="primary wide" id="confirm">暂离</button>');
    $("confirm").onclick = () => {
      stopSync();
      table = null;
      $("modal").close();
      render();
    };
  } else send("leave");
};

async function copy(value, field) {
  try { await navigator.clipboard.writeText(value); }
  catch {
    const input = field || document.createElement("input");
    if (!field) { input.value = value; document.body.append(input); }
    input.select();
    input.setSelectionRange(0, value.length);
    const copied = document.execCommand("copy");
    if (!field) input.remove();
    if (!copied) return false;
  }
  return true;
}
$("roomCode").onclick = async () => {
  notify(await copy(table.code) ? "房号已复制" : "请直接告诉朋友房号 " + table.code);
};
async function invite(withRoom) {
  const code = withRoom ? table.code : "";
  const base = session.localHost ? session.lan : new URL("./", location.href).href;
  if (!base) return notify("请连接 Wi-Fi，重新启动局域网模式");
  const link = base + (code ? "#room=" + code : "");
  dialog(code ? "邀请好友" : "手机扫码", '<p>' +
    (session.hosted ? "扫码或在手机浏览器打开链接" : "请让手机和电脑连接同一个 Wi-Fi") +
    (code ? "<br>房号 <b>" + code + "</b> · 扫码自动填写" : "") +
    '</p><div id="qrBox" class="qr"></div><input id="link" aria-label="邀请链接" readonly><button class="primary wide" id="copy">复制链接</button>');
  $("link").value = link;
  $("link").onclick = e => e.target.select();
  $("copy").onclick = async () => {
    $("copy").textContent = await copy(link, $("link")) ? "已复制" : "长按上方链接复制";
  };
  const box = $("qrBox");
  try {
    const qr = (await import("./qr.mjs")).default(0, "M");
    qr.addData(link);
    qr.make();
    box.innerHTML = qr.createSvgTag({ scalable: true, cellSize: 5, title: "好友房二维码" });
  } catch { box.textContent = "请使用下方链接"; }
}
$("mobile").onclick = () => invite(false);
$("invite").onclick = () => invite(true);

function waiting() {
  const host = table.host === table.seat;
  const count = table.seats.filter(s => s.human).length;
  $("roomCode").querySelector("strong").textContent = table.code;
  $("seating").innerHTML = table.seats.map((s,i) => s.human
    ? '<div class="seat"><div class="portrait">' + avatar(i) + '</div><b>' + names[i] +
      '</b><small>' + (i === table.host ? "房主" : "好友") + (i === table.seat ? " · 我" : "") + '</small></div>'
    : '<div class="seat"><div class="empty-seat">' + icon("paw") + '</div><span>空位</span><small>待加入</small></div>').join("");
  $("start").disabled = count < 2 || !host;
  $("start").textContent = !host ? "等待房主开局" : count < 2 ? "还差 1 位好友" :
    count === 4 ? "四人开局" : "开始游戏 · AI 补 " + (4 - count) + " 位";
  $("invite").hidden = count === 4;
  $("waitNote").textContent = count === 4 ? "四人已到齐" : "已入座 " + count + " / 4 · 两人即可开局";
}

function scores() {
  const score = table.seats[table.seat].score;
  $("verdict").textContent = score > 0 ? "本局获胜" : score === 0 ? "平局" : "本局惜败";
  $("resultNote").textContent = "第 " + table.round + " 局 · " + (table.mode === "1v3" ? "一打三" : "二对二") + " · 倍率 ×" + table.multiplier;
  $("scores").innerHTML = table.seats.map((s,i) => '<div class="score">' + avatar(i) +
    '<span>' + names[i] + " · " + badge(s,i) + '</span><small class="' + (s.red ? "red" : "") + '">' +
    (s.red ? "红十方" : "联手方") + '</small><b>' + (s.score > 0 ? "+" : "") + s.score + '</b></div>').join("");
  const host = table.host === table.seat;
  $("again").disabled = !host;
  $("again").textContent = table.practice ? "再试打一局" : host ? "回到等候室 · 再来一局" : "等待房主重新开桌";
}

function face(id) {
  const c = getCard(id);
  const red = c.suit === "H" || c.suit === "D" || id === "RJ";
  return '<span class="face' + (red ? " red" : "") + (c.joker ? " joker" : "") + (c.isRedTen ? " ten" : "") +
    '"><b>' + c.rankLabel + '</b><i>' + c.suitSymbol + '</i></span>';
}
function cardText(id) {
  const c = getCard(id);
  return (c.joker ? "" : c.suitSymbol) + c.rankLabel;
}
function opponent(relativeSeat) {
  const i = (table.seat + relativeSeat) % 4;
  const s = table.seats[i];
  const latest = table.recent.find(a => a.seat === i);
  const marked = s.shown.map(cardText).join(" ");
  const status = s.rank ? "第 " + s.rank + " 名" : table.turn === i ? "出牌中" :
    latest && !latest.cards.length ? "不出" : "";
  return '<div class="player op' + relativeSeat + (table.turn === i ? " active" : "") +
    '"><div class="avatar">' + avatar(i) + '<span>' + s.count + ' 张</span></div><b>' +
    names[i] + '</b> <small>' + badge(s,i) + '</small><div class="mark">' + [status, marked].filter(Boolean).join(" ") + '</div></div>';
}
function match() {
  $("roomLabel").textContent = table.practice ? "单人试打" : "房 " + table.code;
  $("roundLabel").textContent = "第" + table.round + "局 ×" + table.multiplier;
  $("opponents").innerHTML = [1, 2, 3].map(opponent).join("");
  const own = table.seats[table.seat];
  const side = (own.shown.length || table.hand.some(id => getCard(id).isRedTen)) ? "红十方" : "联手方";
  $("self").innerHTML = avatar(table.seat) + "<strong>" + names[table.seat] + " · 我</strong><small>" +
    side + " · " + (own.rank ? "第 " + own.rank + " 名" : own.count + " 张") + "</small>";
  const revealing = table.phase === "REVEAL_PHASE";
  $("turn").textContent = revealing ? (table.reveal ? "要亮红十吗？" : "等待亮牌决定")
    : myTurn() ? "轮到你出牌" : "等待" + names[table.turn] + "出牌";
  const lead = table.lead;
  $("leader").textContent = lead ? nickname(lead.seat) + "的牌" : "";
  $("lead").innerHTML = revealing ? (table.reveal ? "每亮一家翻一倍 · 超时暗打" : "所有人选完后一起公开")
    : lead ? '<div class="table-cards' + (lead.cards.length > 7 ? " many" : "") + '" aria-label="' +
      nickname(lead.seat) + '出的牌">' + lead.cards.map(face).join("") + '</div>'
    : table.first ? "首手必须带 ♥3" : "新一轮 · 自由领出";
  $("hand").innerHTML = table.hand.map(id => '<button class="play-card" aria-pressed="false" aria-label="' +
    getCard(id).displayName + '" data-id="' + id + '"' + (myTurn() ? "" : " disabled") + '>' + face(id) + '</button>').join("");
  if (table.reveal) {
    $("choices").innerHTML = '<button class="secondary" id="hide">暗打</button><button class="primary" id="show">亮红十 ×2</button>';
    $("hide").onclick = () => send("reveal", { choice: "HIDE" });
    $("show").onclick = () => send("reveal", { choice: "REVEAL" });
  } else if (myTurn()) {
    $("choices").innerHTML = '<button class="secondary" id="pass">不出</button><button class="gold" id="hint">提示</button><button class="primary" id="play" disabled>出牌</button>';
    $("pass").disabled = !lead;
    $("pass").onclick = () => send("pass");
    $("hint").onclick = () => {
      if (!table.hints.length) return notify("没有能压住的牌，可以不出");
      selected = new Set(table.hints[hintIndex++ % table.hints.length]);
      selection();
    };
    $("play").onclick = () => send("play", { cards: [...selected] });
  } else {
    $("choices").innerHTML = "<span>" + (own.rank ? "已出完 · 等待本局结算" : lead ?
      nickname(lead.seat) + "领牌 · " + (table.recent[0]?.timedOut ? "上一步由 AI 代打" : "请稍候") : "请等候其他玩家") + "</span>";
  }
  tick();
}

function selection() {
  for (const btn of $("hand").children) btn.setAttribute("aria-pressed", String(selected.has(btn.dataset.id)));
  $("play").disabled = !selected.size;
  audio.playMarimba(440 + Math.min(7, selected.size) * 35, .38);
}
$("hand").onclick = e => {
  const btn = e.target.closest(".play-card");
  if (!btn || !myTurn() || busy) return;
  const id = btn.dataset.id;
  if (selected.has(id)) selected.delete(id);
  else selected.add(id);
  selection();
};
$("history").onclick = () => {
  const rows = table.recent.map(a => '<p><b>' + nickname(a.seat) + (a.timedOut ? " · 代打" : "") +
    "</b>　" + (a.cards.map(cardText).join(" ") || "不出") + "</p>");
  dialog("最近四步", rows.join("") || "<p>还没有人出牌</p>");
};
function render() {
  const playing = inGame();
  document.body.classList.toggle("playing", !!playing);
  $("hall").hidden = playing;
  $("match").hidden = !playing;
  $("lobby").hidden = !!table;
  $("waiting").hidden = table?.phase !== "WAIT";
  $("end").hidden = table?.phase !== "ROUND_END";
  $("return").hidden = !table;
  const back = table?.practice ? "结束试打" : playing ? "暂离牌桌" : "离开房间";
  $("return").setAttribute("aria-label", back);
  $("return").querySelector("span").textContent = back;
  if (!playing) {
    $("hand").replaceChildren();
    $("choices").replaceChildren();
  }
  if (!table) lobbyControls();
  else if (table.phase === "WAIT") waiting();
  else if (table.phase === "ROUND_END") scores();
  else match();
}

function tick() {
  if (!inGame() || document.hidden || !$("paused").hidden) return;
  const left = secondsLeft();
  if ($("seconds").textContent !== left + " 秒") $("seconds").textContent = left + " 秒";
  $("seconds").parentElement.classList.toggle("urgent", left <= 10);
}
setInterval(tick, 500);
document.addEventListener("visibilitychange", () => {
  if (document.hidden) stopSync();
  else { tick(); sync(); }
});
window.addEventListener("pagehide", stopSync);
window.addEventListener("pageshow", () => sync());
window.addEventListener("online", () => table ? sync() : boot());
function togglePause() {
  $("paused").hidden = !$("paused").hidden;
  if ($("paused").hidden) { tick(); sync(); }
  else stopSync();
}
$("paused").onclick = togglePause;
window.addEventListener("keydown", e => {
  if (e.key === "Tab" && inGame() && !$("modal").open && e.target === document.body) {
    e.preventDefault();
    togglePause();
  }
});

const invited = new URLSearchParams(location.hash.slice(1)).get("room");
if (validRoom(invited)) $("code").value = invited;
boot();
