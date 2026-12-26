import { PawSynthAudio } from "./solo/minigames/shared/paw_audio_juice.mjs";
import { games, findGame, avatars, defaultNames, roomHint, clocks, modes } from "./catalog.mjs";
import { avatar, icon, esc, person, resetPicks, tableHTML, drawTiles, interact, logbook } from "./games.mjs";

const $ = id => document.getElementById(id);
const storage = {
  get(key, fallback = "") {
    try { return JSON.parse(localStorage.getItem("paw.party." + key)) ?? fallback; } catch { return fallback; }
  },
  set(key, value) {
    try { localStorage.setItem("paw.party." + key, JSON.stringify(value)); } catch {}
  }
};
const audio = new PawSynthAudio(!!storage.get("mute", false));
let user = storage.get("user", { name: defaultNames[0], avatar: avatars[0] });
if (!avatars.includes(user?.avatar)) user = { name: defaultNames[0], avatar: avatars[0] };
let session, t, mode = "friends", selected = findGame(storage.get("selected"))?.id || "red";
let data, pending, offline, reconnect, offset = 0, poll, toast, solo, scorePacket;
const selfHost = () => t && t.host === t.slot;
const current = () => findGame(t?.config.id ?? selected);
const playing = () => t && !["WAIT", "ROUND_END"].includes(t.phase);
const roomCode = s => /^[1-9]\d{5}$/.test(s);
const inviteCode = () => new URLSearchParams(location.hash.slice(1)).get("room");
function notify(s) {
  clearTimeout(toast);
  $("toast").hidden = false;
  $("toast").textContent = s;
  toast = setTimeout(() => { $("toast").hidden = true; }, 2700);
}
function dialog(id, title, html) {
  $("popup").dataset.kind = id;
  $("dialogTitle").textContent = title;
  $("content").innerHTML = html;
  if (!$("popup").open) $("popup").showModal();
  $("popup").scrollTop = 0;
  drawTiles($("content"));
}
function close() { $("popup").close(); $("content").replaceChildren(); delete $("popup").dataset.kind; }
$("close").onclick = close;
$("popup").oncancel = close;
function sound() {
  $("soundBtn").innerHTML = icon(audio.muted ? "silent" : "audio");
  $("soundBtn").setAttribute("aria-label", audio.muted ? "打开声音" : "关闭声音");
}
$("soundBtn").onclick = () => {
  audio.setMuted(!audio.muted);
  storage.set("mute", audio.muted);
  sound();
  audio.playBubble();
};
document.addEventListener("pointerdown", () => audio.ensureContext(), { passive: true });
function connection() {
  $("connection").textContent = offline ? "连接中断 · 重试中" : !session ? "连接中" :
    t?.practice ? "AI 练习" : t ? "房号 " + t.code : session.hosted ? "好友内测" : session.localHost && !session.lan ? "仅本机" : "局域网";
  $("connection").className = offline ? "offline" : session ? "online" : "";
}
function tick() {
  if (!playing()) return;
  const n = Math.max(0, Math.ceil((t.deadline - Date.now() - offset) / 1000));
  const label = n >= 60 ? Math.floor(n / 60) + ":" + String(n % 60).padStart(2, "0") : n + "s";
  if ($("seconds")) {
    $("seconds").textContent = label;
    $("seconds").parentNode.classList.toggle("urgent", n <= 8);
  }
  $("soloTime").textContent = label;
}
function schedule(delay) {
  clearTimeout(poll);
  if (pending || document.hidden) return;
  if (!session || offline) poll = setTimeout(wake, 2200);
  else if (t) poll = setTimeout(wake, delay ?? (t.phase === "WAIT" || t.phase === "ROUND_END" ? 1400 : 900));
}
function wake() {
  if (pending || document.hidden) return;
  if (!session) send("hello");
  else if (scorePacket && t) send("move", scorePacket);
  else if (t) send("sync");
  else if (reconnect) send("sync", { code: reconnect });
  else if (offline) send("hello");
}
function home() {
  hideSolo();
  close();
  scorePacket = null;
  reconnect = null;
  t = null;
  storage.set("room", "");
  render();
}
function receive(body, type) {
  if (body.now) offset = body.now - Date.now();
  if (body.gone || body.left) home();
  else if (body.table) {
    const prev = t;
    t = body.table;
    reconnect = null;
    storage.set("room", t.code);
    if (!prev || t.phase !== prev.phase || ["practice", "create", "settings", "join", "leave", "again", "start", "remove"].includes(type)) close();

    if (t.phase !== "CHALLENGE" || t.match.submitted[t.seat] !== null) scorePacket = null;
    if (t.phase === "ROUND_END" && prev?.phase !== t.phase) audio.playVictoryChord();
    else if (playing() && (t.match.turn === t.seat || t.match.reveal || t.match.options?.length)) audio.playMarimba();
    else if (type !== "sync") audio.playBubble();
    if (t.phase === "ROUND_END" || (type === "move" && body.ok)) $("toast").hidden = true;
    if (!prev || t.version !== prev.version) resetPicks();
    render();
  }
  if (body.message && !scorePacket) ($("popup").open ? formError : notify)(body.message);
}
async function send(type, extra = {}) {
  // 用户点按钮时让路给出牌。同步请求只读，超时推进仍由版本号保护。
  if (pending) {
    if (pending.type === "sync" && type !== "sync") pending.controller.abort();
    else return;
  }
  clearTimeout(poll);
  const job = { type, controller: new AbortController() };
  pending = job;
  const timeout = setTimeout(() => job.controller.abort(), 8000);
  if (type !== "sync") document.body.setAttribute("aria-busy", "true");
  try {
    const response = await fetch("./api", { method: "POST", credentials: "same-origin",
      signal: job.controller.signal, headers: { "Content-Type": "application/json", "X-Paw-Client": "h5" },
      body: JSON.stringify({ type, code: t?.code, version: t?.version, epoch: t?.epoch, ...extra }) });
    const body = await response.json();
    if (pending !== job) return;
    if (body.retry || response.status >= 500) throw Error("retry");
    offline = false;
    if (response.status === 401) { home(); session = null; }
    if (type === "hello" && body.ok) {
      session = body;
      render();
      const code = inviteCode();
      if (roomCode(code)) {
        history.replaceState(null, "", location.pathname + location.search);
        if (!t) join(code);
      }
    } else receive(body, type);
  } catch (e) {
    if (pending !== job) return;
    offline = true;
    if (type === "sync" && extra.code) reconnect = extra.code;
    if (!["sync", "hello"].includes(type)) notify("连接中断，请核对房间状态后重试");
  } finally {
    clearTimeout(timeout);
    if (pending === job) {
      pending = null;
      document.body.removeAttribute("aria-busy");
      connection();
      schedule();
    }
  }
}
window.addEventListener("online", wake);
document.addEventListener("visibilitychange", () => document.hidden ? clearTimeout(poll) : wake());
window.addEventListener("hashchange", () => {
  if (!t && session && roomCode(inviteCode())) {
    join(inviteCode());
    history.replaceState(null, "", location.pathname + location.search);
  }
});
function image(g) {
  return `<img class="cover" alt="" src="./solo/${data[g.gameId].coverIcon.slice(2)}">`;
}
const button = (id, label, css = "light") => `<button id="${id}" class="${css}">${label}</button>`;
const head = text => `<h2>${text}</h2>`;
const card = html => `<section class="paper">${html}</section>`;
const row = (...items) => `<div class="row">${items.join("")}</div>`;
function gameChoices(value, single = false) {
  return `<div class="choices">${games.map(g => `<button data-game="${g.id}" ${single ? "" : `aria-pressed="${g.id === value}"`}>
    ${image(g)}<strong>${g.title}</strong><small>${single ? g.tagline.split(" · ")[0] :
      g.challenge ? "同题挑战" : g.id === "tea" ? "双人合作" : g.size === 4 ? "2–4 人" : "2 人"}</small></button>`).join("")}</div>`;
}
function lobby() {
  const single = mode === "solo", resume = storage.get("room");
  const tabs = `<div class="tabs">
    <button data-mode="friends" aria-pressed="${!single}">${icon("group")}好友联机</button>
    <button data-mode="solo" aria-pressed="${single}">${icon("paw")}单人游戏</button></div>`;
  const cta = single ? button("nest", icon("paw") + " 打开桌伴小窝", "light wide") :
    row(button("create", icon("plus") + "创建房间", "hot"), button("join", icon("door") + "输入房号"));
  return card(`<div class="identity"><button id="profile">${person(user)}${icon("edit")}</button>
    ${roomCode(resume) ? button("resume", "回到房间 " + resume + " ›", "bare") :
      button("help", icon("book") + " 怎么玩", "bare")}</div>${tabs}${gameChoices(selected, single)}${cta}`);
}
function profileForm() {
  dialog("profile", "我的名片", `<form id="userForm"><div class="avatars">${avatars.map((a, i) =>
    `<label><input type="radio" name="avatar" value="${a}" ${a === user.avatar ? "checked" : ""}>${avatar({ avatar: a })}<small>${defaultNames[i]}</small></label>`).join("")}</div>
    <label>昵称 <input name="nickname" value="${esc(user.name)}" maxlength="10" autocomplete="off" required></label>
    <button class="hot wide">保存名片</button></form>`);
  $("userForm").onsubmit = e => {
    e.preventDefault();
    const f = new FormData(e.target);
    const name = f.get("nickname").trim().replace(/[\p{Cc}\p{Cf}<>]/gu, "");
    if (!name) return formError("请填写昵称");
    user = { name, avatar: f.get("avatar") };
    storage.set("user", user);
    close(); render();
  };
}
function formError(message) {
  let box = $("formError");
  if (!box && $("popup").open) {
    box = document.createElement("p");
    box.id = "formError"; $("content").append(box);
  }
  if (box) box.textContent = message;
  else notify(message);
}
function join(code = "") {
  dialog("join", "加入好友房", `<form id="entry"><p>使用 ${esc(user.name)} 的名片入座</p>
    <input id="code" aria-label="六位房号" inputmode="numeric" maxlength="6" pattern="[1-9][0-9]{5}" required placeholder="六位房号" value="${code}">
    <button class="hot wide" id="enter">加入房间</button></form>`);
  $("entry").onsubmit = e => {
    e.preventDefault(); send("join", { ...user, code: $("code").value });
  };
}
function settings() {
  const options = { id: selected, seconds: 45, mode: "xuezhan", bots: true, ...t?.config };
  const pick = (key, values, getLabel) => `<div class="seg">${values.map(v =>
    `<button type="button" data-field="${key}" data-value="${v}" aria-pressed="${options[key] === v}">${getLabel(v)}</button>`).join("")}</div>`;
  function update() {
    const g = findGame(options.id);
    $("variants").innerHTML = `<div class="selected-game">${image(g)}<div><h3>${g.title}</h3>${roomHint(g)}</div></div>
      <p>${g.rules}</p>` +
      (g.id === "chuan" ? pick("mode", Object.keys(modes), m => modes[m]) : "") +
      (g.size === 4 && !g.challenge ? pick("bots", [true, false], b => b ? "空位 AI 补齐" : "四人到齐再开") : "") +
      (g.challenge ? "<p>限时 5 分钟，未提交记 0 分。</p>" : pick("seconds", clocks, s => "每步 " + s + " 秒"));
  }
  dialog("settings", t ? "换游戏或改规则" : "创建房间", `<form id="settingsForm">
    ${t ? `<select id="selectGame" aria-label="选择游戏">${games.map(g =>
      `<option value="${g.id}" ${g.id === options.id ? "selected" : ""}>${g.title}</option>`).join("")}</select>` : ""}
    <div id="variants"></div>
    ${!t && session.hosted ? '<input id="pin" type="password" placeholder="内测开桌口令" required maxlength="128" autocomplete="off">' : ""}
    <button class="hot wide" id="confirm">${t ? "保存并重新准备" : "确认开桌"}</button>
    ${!t && !session.hosted && current().size === 4 && !current().challenge ?
      '<button id="practice" class="bare wide" type="button">先和三位 AI 试打一局</button>' : ""}</form>`);
  if ($("practice")) $("practice").onclick = () => send("practice", { ...user, config: { ...options, bots: true } });
  update();
  if (t) $("selectGame").onchange = e => { options.id = e.target.value; update(); };
  $("variants").onclick = e => {
    const el = e.target.closest("[data-field]");
    if (!el) return;
    const { field, value } = el.dataset;
    options[field] = field === "mode" ? value : JSON.parse(value);
    update();
  };
  $("settingsForm").onsubmit = e => {
    e.preventDefault();
    send(t ? "settings" : "create", { ...user, config: options, pin: $("pin")?.value });
  };
}
async function invite() {
  const base = session.localHost ? session.lan : new URL("./", location.href).href;
  if (!base) return notify("请连接 Wi-Fi 后用局域网模式启动");
  const link = base + (t ? "#room=" + t.code : "");
  dialog("invite", t ? "邀请好友" : "手机扫码", `<p>${session.hosted ? "仅将链接发给受邀的朋友" : "请让手机和电脑连接同一 Wi-Fi"}${t ? "<br>房号 " + t.code : ""}</p>
    <div id="qrBox"></div><input aria-label="邀请链接" id="link" readonly>${button("copy", "复制链接", "hot wide")}`);
  $("link").value = link;
  $("link").onclick = e => e.target.select();
  $("copy").onclick = async () => {
    const el = $("copy");
    try { await navigator.clipboard.writeText(link); el.textContent = "已复制"; }
    catch {
      $("link").select();
      try { el.textContent = document.execCommand("copy") ? "已复制" : "请长按链接复制"; }
      catch { el.textContent = "请长按链接复制"; }
    }
  };
  const box = $("qrBox");
  try {
    const qr = (await import("./qr.mjs")).default(0, "M");
    qr.addData(link); qr.make();
    box.innerHTML = qr.createSvgTag({ scalable: true, cellSize: 5, title: "邀请二维码" });
  } catch { box.textContent = "请使用下方链接"; }
}
$("qrBtn").onclick = invite;
$("rulesBtn").onclick = () => dialog("rules", current().title, `<p>${current().rules}</p><p>${current().challenge ?
  "五分钟内取首次提交的成绩，重新加载会从本题开头继续挑战。" : "每步 " + t.config.seconds + " 秒。计时结束后系统代走一步，切到后台时仍继续计时。"}</p>`);
function waiting() {
  const g = current(), line = t.line;
  const note = g.challenge ? "同题挑战 · 5 分钟" :
    [g.id === "chuan" ? modes[t.config.mode] : g.tagline, "每步 " + t.config.seconds + " 秒",
     g.size === 4 ? t.config.bots ? "AI 补位" : "四人开局" : "2 人"].join(" · ");
  const rows = Array.from({ length: 4 }, (_, n) => {
    const i = t.order[n], p = t.people[i], watching = n >= g.size;
    const role = i === t.host ? "房主" : t.ready[i] ? "已准备" : "未准备";
    if (!p) return `<button class="join-seat" data-open="invite">${icon("plus")}${watching ? "邀请观战" : "邀请好友"}</button>`;
    const status = watching ? "观战" + (i === t.host ? " · 房主" : "") : role;
    return `<div class="player">${person(p, i === t.slot)}<span class="${watching ? "" : t.ready[i] || i === t.host ? "ready" : ""}">${status}</span>
      ${selfHost() && i !== t.slot ? `<button data-remove="${i}" aria-label="移出好友">×</button>` : ""}</div>`;
  });
  const options = [];
  if (selfHost()) options.push(button("settings", "换游戏 / 规则", "bare"));
  if (selfHost() && g.size === 2 && t.order.length > 2) options.push(button("rotate", "轮换选手", "bare"));
  if (t.history.length) options.push(button("records", "本桌战绩", "bare"));
  const start = selfHost() ? `<button class="hot" id="start" ${t.blocked ? "disabled" : ""}>${t.blocked || "开始游戏"}</button>` :
    t.seat < 0 ? "<span>观战席</span>" : button("ready", t.ready[t.slot] ? "取消准备" : "准备", t.ready[t.slot] ? "light" : "hot");
  return card(`<div class="room-id">房号 <strong>${t.code}</strong></div>${head(g.title)}<p>${note}</p>
    <div class="room-art">${image(g)}</div><div class="players">${rows.join("")}</div>
    <div class="links">${options.join("")}</div>${row(button("invite", icon("qr") + "邀请好友"), start)}`);
}
function scoreboard(report) {
  const unit = report.id === "flip" ? " 子" : " 分";
  const rows = [...report.rows].sort((a, b) => b.score - a.score);
  return rows.map(p => {
    const sign = p.score > 0 && ["red", "chuan", "jin"].includes(report.id) ? "+" : "";
    const value = report.id === "color" ? (p.score ? "胜出" : "惜败") : sign + p.score + unit;
    return `<div class="result">${person(p)}${p.rank ? "<small>第 " + p.rank + " 名</small>" : ""}<b>${value}</b></div>`;
  }).join("");
}
function results() {
  const report = t.history[0];
  const subtitle = report.id === "tea" ? "合作完成 · " + t.match.perfect + " 壶完美配方" :
    report.id === "red" ? t.match.seats.map((p, i) => p.red ? esc(t.players[i].name) : "").filter(Boolean).join("、") + " 持有红十" :
      current().challenge ? "本轮好友排名" : current().title;
  return card(`<div class="room-id">第 ${report.round} 局</div>${head("本局成绩")}<p>${subtitle}</p>
    <div class="scores">${scoreboard(report)}</div>
    <div class="links">${button("records", "本桌战绩", "bare")}</div>
    ${selfHost() ? button("again", t.practice ? "再来一局" : "返回房间 · 再玩或换游戏", "hot wide") :
      "<p>等待房主返回房间，或从左上角离开</p>"}`);
}
function back() {
  if (!t) return;
  if (t.practice && playing()) {
    dialog("practice", "结束练习", "<p>本次练习会结束，可以重新开桌。</p>" + button("endPractice", "结束并回大厅", "hot wide"));
    $("endPractice").onclick = () => send("leave");
    return;
  }
  if (!playing() || t.seat < 0) {
    if (t.phase === "WAIT") {
      dialog("leave", "离开房间", `<p>${selfHost() ? "如果还有朋友在桌，房主将自动交接。" : "本局开始前可通过原房号重新加入。"}</p>${button("leave", "确认离开", "hot wide")}`);
      $("leave").onclick = () => send("leave");
    } else send("leave");
    return;
  }
  dialog("pause", "暂离牌桌", `<p>计时仍在继续。回到大厅后可用同一浏览器恢复对局。超时会自动代走。</p>
    ${button("pause", "暂时回大厅", "light wide") + button("stay", "继续对局", "hot wide")}`);
  $("pause").onclick = () => {
    if (pending?.type === "sync") { pending.controller.abort(); pending = null; }
    storage.set("room", t.code);
    t = null; scorePacket = null; clearTimeout(poll);
    hideSolo(); close(); render();
  };
  $("stay").onclick = close;
}
$("backBtn").onclick = back;
function hideSolo() {
  solo = null;
  $("solo").hidden = true;
  $("frame").replaceChildren();
  $("shell").hidden = false;
  document.body.classList.remove("solo");
}
function openSolo(g, challenge = 0) {
  if (solo && challenge && solo.challenge === challenge) return;
  const frame = document.createElement("iframe");
  frame.title = g?.title || "喵爪桌伴";
  solo = { game: g, frame, challenge, initialized: false };
  $("solo").hidden = false;
  $("solo").querySelector("header").hidden = !!g && !challenge;
  $("shell").hidden = true;
  document.body.classList.add("solo");
  $("soloTitle").textContent = (challenge ? "好友挑战 · " : "") + frame.title;
  $("soloBack").innerHTML = icon("back") + (challenge ? "暂离" : "回大厅");
  $("soloTime").textContent = "";
  if (challenge) {
    frame.onload = () => {
      // 挑战局固定同一个开局，禁止游戏内另抽随机题。
      const restart = frame.contentDocument.getElementById("btn-restart");
      if (restart) restart.remove();
    };
    frame.src = "./solo/" + data[g.gameId].entryUrl.slice(2);
  }
  else {
    // 原手机端宿主负责单人游戏的握手、贴纸、存档和奖励。
    frame.src = "./solo/index.html";
    frame.onload = () => {
      if (solo?.frame !== frame) return;
      const host = frame.contentWindow;
      if (g) {
        const mute = host.document.getElementById("btn-mute");
        try {
          const s = JSON.parse(localStorage.getItem("paw_save_v16"));
          if (s && !!s.muted !== audio.muted) mute?.click();
        } catch {}
        host.openMobileGame(g.gameId, data[g.gameId].entryUrl, g.title);
        host.document.getElementById("btn-back-hall").addEventListener("click", hideSolo, { once: true });
      }
    };
  }
  $("frame").replaceChildren(frame);
}
$("soloBack").onclick = () => solo?.challenge ? back() : hideSolo();
window.addEventListener("message", e => {
  if (!solo?.challenge || e.origin !== location.origin || e.source !== solo.frame.contentWindow) return;
  const msg = e.data, p = msg?.payload;
  if (msg?.protocol !== "PawMiniGameBridge/v1" || p?.gameId !== solo.game.gameId) return;
  if (msg.type === "PAW_MINIGAME_READY" && !p.ackHostInit && !solo.initialized) {
    solo.initialized = true;
    e.source.postMessage({ protocol: msg.protocol, type: "PAW_HOST_INIT", payload: {
      seed: solo.challenge, muted: audio.muted, charId: "cat", highScore: 0, loveLv: 1
    } }, location.origin);
  } else if (msg.type === "PAW_MINIGAME_RESULT" && p.completed && solo.initialized && !scorePacket) {
    scorePacket = { action: "score", score: p.score, challenge: solo.challenge };
    send("move", scorePacket);
  }
});
function refreshTable() {
  $("main").innerHTML = tableHTML(t);
  drawTiles($("main"));
  tick();
}
function render() {
  connection();
  $("backBtn").hidden = !t;
  $("rulesBtn").hidden = !t;
  $("qrBtn").hidden = !!t || !session || (session.localHost && !session.lan);
  document.body.classList.toggle("playing", !!playing());
  document.body.classList.toggle("inside", !!t);
  if (!data) return;
  if (t?.phase === "CHALLENGE" && t.match.submitted[t.seat] === null) {
    openSolo(current(), t.match.challenge); tick(); return;
  }
  if (solo?.challenge) hideSolo();
  if (playing()) refreshTable();
  else {
    $("main").innerHTML = !t ? lobby() : t.phase === "WAIT" ? waiting() : results();
    if (!session && !t) for (const id of ["create", "join", "resume"]) if ($(id)) $(id).disabled = true;
  }
}
$("main").onclick = e => {
  const b = e.target.closest("button");
  if (!b || b.disabled || (pending && pending.type !== "sync")) return;
  const d = b.dataset;
  if (d.mode) { mode = d.mode; render(); return; }
  if (d.game) {
    if (mode === "solo") openSolo(findGame(d.game));
    else { selected = d.game; storage.set("selected", selected); render(); audio.playBubble(); }
    return;
  }
  if (d.open === "invite") return invite();
  if (d.remove) {
    const slot = +d.remove;
    dialog("remove", "移出房间", `<p>确认让 ${esc(t.people[slot].name)} 离开吗？</p>${button("kick", "确认移出", "hot wide")}`);
    $("kick").onclick = () => send("remove", { slot });
    return;
  }
  if (d.act === "log") return dialog("log", "本局牌迹", logbook(t));
  switch (b.id) {
    case "nest": return openSolo(null);
    case "profile": return profileForm();
    case "help": return dialog("help", "一起玩", "<p>点昵称换头像。选择游戏并创建房间，邀请好友扫码，准备好后由房主开局。</p><p>四人房也能换到双人游戏，其他好友可以观战，下一局由房主轮换选手。</p><p>单人游戏点图标即可开始，贴纸和成绩保存在当前浏览器。</p>");
    case "join": return join();
    case "resume": return send("sync", { code: storage.get("room") });
    case "invite": return invite();
    case "create": case "settings": return settings();
    case "records": return dialog("records", "最近八局", t.history.map(r =>
      `<h3>第 ${r.round} 局 · ${findGame(r.id).title}</h3>${scoreboard(r)}`).join(""));
    case "ready": return send("ready", { ready: !t.ready[t.slot] });
    case "start": case "again": case "rotate": return send(b.id);
  }
  if (playing()) interact(t, b, action => send("move", action), refreshTable, notify);
};
sound();
setInterval(tick, 300);
try {
  const reg = await (await fetch("./solo/minigames/registry.json")).json();
  data = Object.fromEntries(reg.games.map(g => [g.gameId, g]));
  render();
  send("hello");
} catch {
  $("loading").textContent = "游戏列表暂时无法读取，请检查网络后重新加载。";
}
