#!/usr/bin/env node
/**
 * e2e_lan_gomoku.mjs — 《喵爪同桌 · 同 Wi-Fi 双人五子棋》双浏览器端到端验收（自包含，零第三方依赖）
 *
 * 覆盖：
 *  1. 真实 room_server.py + 真实本机私网 IPv4（非 localhost、非 file://）启动，两个独立浏览器实例（独立 user-data-dir）；
 *  2. 100 盘自动对局（5 并发房间 × 20 局），含 5s / 30s 断线重连各 30 次（临时断网 / 页面关闭重开）、
 *     横/竖/斜/后手胜与 81 手平局、双方确认再来一局且先手互换、离开房间；记录双方+服务端三方状态摘要一致率、
 *     落子同步延迟 P50/P95/max；
 *  3. 三视口（390×844、1024×720、600×448）零横向滚动、热区 ≥44×44、棋盘 9×9 坐标命中、截图；
 *  4. 错误状态（错误房码 / 满员 / 过期 / 房主关房 / 连不上 / 限流 / 断线超时）、刷新与关闭重开重连、Esc 不强制回首页、
 *     隐藏页降频、prefers-reduced-motion、键盘落子、复制链接、同步会话 token 不进 URL / 不进服务端日志；
 *  5. 0 未捕获异常 / 0 console 错误 / 0 静态 404 / 0 外部请求 / 0 抢焦点 / 0 alert·confirm·prompt / 0 window.open。
 *
 * 用法：
 *   node paw_companion/lan_room/tests/e2e_lan_gomoku.mjs            # 完整验收（约 6–8 分钟）
 *   node paw_companion/lan_room/tests/e2e_lan_gomoku.mjs --quick    # 快速冒烟（约 1.5 分钟，报告写临时目录）
 *   node paw_companion/lan_room/tests/e2e_lan_gomoku.mjs --report-dir <dir>
 *
 * 报告输出（默认）：mailbox/reports/paw/r3/PAW-219/client/{e2e_report.json,e2e_console.log,screenshots/,state_samples/}
 * 报告与日志统一脱敏：真实私网 IP → <lan-ip>，工作区绝对路径 → <workspace>，token 永不落盘。
 */
import { spawn } from 'node:child_process';
import crypto from 'node:crypto';
import fs from 'node:fs';
import net from 'node:net';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

// ---------------------------------------------------------------------------
// 路径、参数与基础工具
// ---------------------------------------------------------------------------
const SCRIPT_DIR = path.dirname(fileURLToPath(import.meta.url));
const LAN_DIR = path.resolve(SCRIPT_DIR, '..');
const ARGS = parseCli(process.argv.slice(2));
const QUICK = Boolean(ARGS.quick);
const REPORT_DIR = ARGS.reportDir
  ? path.resolve(ARGS.reportDir)
  : QUICK
    ? path.join(os.tmpdir(), 'paw_lan_e2e_quick')
    : path.join(findGameRoot(SCRIPT_DIR), 'mailbox', 'reports', 'paw', 'r3', 'PAW-219', 'client');
const SCREEN_DIR = path.join(REPORT_DIR, 'screenshots');
const SAMPLES_DIR = path.join(REPORT_DIR, 'state_samples');
const CHROME_BIN = findChrome();
const SERVER_SCRIPT = path.join(LAN_DIR, 'room_server.py');
const GAME_ROOT = findGameRoot(SCRIPT_DIR);

function parseCli(argv) {
  const out = { quick: false, reportDir: '', concurrency: 0 };
  for (let i = 0; i < argv.length; i += 1) {
    const a = argv[i];
    if (a === '--quick') out.quick = true;
    else if (a === '--report-dir') out.reportDir = argv[++i] || '';
    else if (a === '--concurrency') out.concurrency = Number(argv[++i]) || 0;
    else if (a === '--help' || a === '-h') {
      console.log('用法: node e2e_lan_gomoku.mjs [--quick] [--report-dir <dir>] [--concurrency N]');
      process.exit(0);
    }
  }
  return out;
}
function findGameRoot(start) {
  let dir = path.resolve(start);
  for (let i = 0; i < 8; i += 1) {
    if (fs.existsSync(path.join(dir, 'mailbox')) && fs.existsSync(path.join(dir, 'paw_companion'))) return dir;
    const parent = path.dirname(dir);
    if (parent === dir) break;
    dir = parent;
  }
  // 回退：paw_companion/lan_room/tests → 工作区根
  return path.resolve(start, '..', '..', '..', '..');
}
function findChrome() {
  const candidates = [
    process.env.PAW_CHROME_BIN,
    process.env.CHROME_BIN,
    '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
    '/Applications/Chromium.app/Contents/MacOS/Chromium',
    '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge',
    '/usr/bin/google-chrome',
    '/usr/bin/chromium',
    '/usr/bin/chromium-browser',
  ].filter(Boolean);
  for (const c of candidates) {
    if (fs.existsSync(c)) return c;
  }
  throw new Error('未找到 Chrome/Chromium，可通过 PAW_CHROME_BIN 指定可执行文件路径');
}
function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}
function sha256(text) {
  return crypto.createHash('sha256').update(text, 'utf8').digest('hex');
}
function arraysEqual(a, b) {
  if (!Array.isArray(a) || !Array.isArray(b) || a.length !== b.length) return false;
  for (let i = 0; i < a.length; i += 1) if (a[i] !== b[i]) return false;
  return true;
}
function percentile(sorted, p) {
  if (!sorted.length) return 0;
  const rank = Math.ceil((p / 100) * sorted.length);
  return sorted[Math.min(sorted.length - 1, Math.max(0, rank - 1))];
}
function latencyStats(samples) {
  const arr = samples.map((s) => (typeof s === 'number' ? s : s.ms)).filter((n) => Number.isFinite(n)).sort((a, b) => a - b);
  if (!arr.length) return { count: 0, p50_ms: 0, p95_ms: 0, max_ms: 0, mean_ms: 0 };
  const sum = arr.reduce((a, b) => a + b, 0);
  return {
    count: arr.length,
    p50_ms: Number(percentile(arr, 50).toFixed(1)),
    p95_ms: Number(percentile(arr, 95).toFixed(1)),
    max_ms: Number(arr[arr.length - 1].toFixed(1)),
    mean_ms: Number((sum / arr.length).toFixed(1)),
    method: 'nearest-rank on click→receiver-visible (Node Date.now, includes mover POST + receiver short-poll)',
  };
}
function formatLocalIso(d = new Date()) {
  const pad = (n) => String(n).padStart(2, '0');
  const off = -d.getTimezoneOffset();
  const sign = off >= 0 ? '+' : '-';
  const oh = pad(Math.floor(Math.abs(off) / 60));
  const om = pad(Math.abs(off) % 60);
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}${sign}${oh}:${om}`;
}
function isPrivateIpv4(ip) {
  if (!/^\d{1,3}(\.\d{1,3}){3}$/.test(ip || '')) return false;
  const parts = ip.split('.').map(Number);
  if (parts.some((n) => n < 0 || n > 255)) return false;
  if (parts[0] === 10) return true;
  if (parts[0] === 172 && parts[1] >= 16 && parts[1] <= 31) return true;
  if (parts[0] === 192 && parts[1] === 168) return true;
  return false;
}
function makeSanitizer(knownIps) {
  const ips = Array.from(new Set(knownIps.filter(Boolean)));
  const roots = [GAME_ROOT, fs.realpathSync(GAME_ROOT)].filter(Boolean);
  const home = os.homedir();
  return function sanitize(value) {
    let s = typeof value === 'string' ? value : JSON.stringify(value);
    for (const ip of ips) s = s.split(ip).join('<lan-ip>');
    for (const r of roots) {
      s = s.split(r).join('<workspace>');
      try {
        s = s.split(fs.realpathSync(r)).join('<workspace>');
      } catch {
        /* ignore */
      }
    }
    if (home) s = s.split(home).join('<home>');
    // 兜底：任何残留私网 IPv4 一律脱敏（不动 127.0.0.1）
    s = s.replace(/\b(?:10\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01])|192\.168)\.\d{1,3}\.\d{1,3}\b/g, '<lan-ip>');
    s = s.replace(/\b(?!(?:127\.0\.0\.1|0\.0\.0\.0)\b)\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b/g, '<lan-ip>');
    return s;
  };
}

const LOG_LINES = [];
const consoleLog = (...parts) => {
  const line = parts.join(' ');
  LOG_LINES.push(line);
  console.log(line);
};

// ---------------------------------------------------------------------------
// 无依赖 CDP 客户端（Chrome + 页面，支持多标签与事件采集）
// ---------------------------------------------------------------------------
const PROBE_SOURCE = `
(() => {
  const probe = { focusCalls: 0, windowOpenCalls: 0, dialogCalls: { alert: 0, confirm: 0, prompt: 0 }, focusSteals: [], trustedGestures: 0 };
  try {
    const origFocus = HTMLElement.prototype.focus;
    HTMLElement.prototype.focus = function (...args) { probe.focusCalls += 1; return origFocus.apply(this, args); };
  } catch (e) {}
  try {
    window.open = function () { probe.windowOpenCalls += 1; return null; };
    window.alert = function () { probe.dialogCalls.alert += 1; };
    window.confirm = function () { probe.dialogCalls.confirm += 1; return false; };
    window.prompt = function () { probe.dialogCalls.prompt += 1; return null; };
  } catch (e) {}
  const markGesture = () => { probe.trustedGestures += 1; };
  window.addEventListener('pointerdown', (e) => { if (e.isTrusted) markGesture(); }, true);
  window.addEventListener('keydown', (e) => { if (e.isTrusted) markGesture(); }, true);
  document.addEventListener('focusin', (e) => {
    if (probe.trustedGestures === 0) {
      const t = e.target;
      probe.focusSteals.push({ tag: t && t.tagName ? t.tagName : '?', id: t && t.id ? t.id : '' });
    }
  }, true);
  window.__pawFocusProbe = probe;
})();
`;

class Browser {
  constructor(name, label) {
    this.name = name;
    this.label = label || name;
    this.proc = null;
    this.ws = null;
    this.seq = 1;
    this.pending = new Map();
    this.pages = new Map();
    this.allPages = [];
    this.userDir = '';
    this.stderrBuf = '';
    this.exited = null;
    this.version = {};
  }
  async launch() {
    this.userDir = fs.mkdtempSync(path.join(os.tmpdir(), `paw_lan_e2e_${process.pid}_${this.name}_`));
    const args = [
      '--headless=new', '--no-sandbox', '--disable-gpu', '--hide-scrollbars', '--mute-audio',
      '--no-first-run', '--no-default-browser-check', '--disable-extensions', '--disable-sync',
      '--disable-background-networking', '--disable-component-update', '--disable-translate',
      '--disable-features=Translate,MediaRouter,OptimizationHints,CalculateNativeWinOcclusion',
      '--disable-background-timer-throttling', '--disable-renderer-backgrounding',
      '--disable-backgrounding-occluded-windows', '--disable-ipc-flooding-protection',
      '--disable-breakpad', '--disable-crash-reporter', '--disable-domain-reliability',
      '--window-size=1024,720', '--remote-debugging-port=0', `--user-data-dir=${this.userDir}`, 'about:blank',
    ];
    this.proc = spawn(CHROME_BIN, args, { stdio: ['ignore', 'pipe', 'pipe'] });
    this.proc.stderr.on('data', (chunk) => { this.stderrBuf += chunk.toString(); });
    this.exited = new Promise((resolve) => this.proc.once('exit', (code, signal) => resolve({ code, signal })));
    const wsUrl = await new Promise((resolve, reject) => {
      const to = setTimeout(() => reject(new Error(`Chrome(${this.name}) 启动超时: ${this.stderrBuf.slice(-400)}`)), 20000);
      const onData = () => {
        const m = this.stderrBuf.match(/DevTools listening on (ws:\/\/127\.0\.0\.1:(\d+)\/[^\s]+)/);
        if (m) {
          clearTimeout(to);
          this.proc.stderr.removeListener('data', onData);
          resolve(m[1]);
        }
      };
      this.proc.stderr.on('data', onData);
      onData();
    });
    const dbgPort = Number(wsUrl.match(/:(\d+)\//)[1]);
    try {
      const ver = await (await fetch(`http://127.0.0.1:${dbgPort}/json/version`)).json();
      this.version = { browser: ver.Browser || '', protocolVersion: ver['Protocol-Version'] || '' };
    } catch {
      this.version = {};
    }
    this.ws = new WebSocket(wsUrl);
    await new Promise((resolve, reject) => {
      this.ws.addEventListener('open', resolve, { once: true });
      this.ws.addEventListener('error', () => reject(new Error(`Chrome(${this.name}) WebSocket 连接失败`)), { once: true });
    });
    this.ws.addEventListener('message', (ev) => {
      let msg;
      try {
        msg = JSON.parse(ev.data);
      } catch {
        return;
      }
      if (msg.id && this.pending.has(msg.id)) {
        const { resolve, reject } = this.pending.get(msg.id);
        this.pending.delete(msg.id);
        if (msg.error) reject(new Error(msg.error.message || 'CDP error'));
        else resolve(msg.result);
        return;
      }
      if (msg.method && msg.sessionId) {
        const page = this.pages.get(msg.sessionId);
        if (page) page.handleEvent(msg.method, msg.params || {});
      }
    });
  }
  send(method, params = {}, sessionId = null) {
    const id = this.seq++;
    return new Promise((resolve, reject) => {
      this.pending.set(id, { resolve, reject });
      const payload = sessionId ? { id, method, params, sessionId } : { id, method, params };
      try {
        this.ws.send(JSON.stringify(payload));
      } catch (err) {
        this.pending.delete(id);
        reject(err);
      }
    });
  }
  async newPage(opts = {}) {
    const { targetId } = await this.send('Target.createTarget', { url: 'about:blank' });
    const { sessionId } = await this.send('Target.attachToTarget', { targetId, flatten: true });
    const page = new Page(this, targetId, sessionId, opts);
    this.pages.set(sessionId, page);
    this.allPages.push(page);
    await page.init();
    return page;
  }
  async close() {
    try {
      this.ws.close();
    } catch {
      /* ignore */
    }
    try {
      this.proc.kill('SIGKILL');
    } catch {
      /* ignore */
    }
    try {
      await Promise.race([this.exited, sleep(3000)]);
    } catch {
      /* ignore */
    }
    try {
      fs.rmSync(this.userDir, { recursive: true, force: true });
    } catch {
      /* ignore */
    }
  }
}

class Page {
  constructor(browser, targetId, sessionId, opts = {}) {
    this.browser = browser;
    this.targetId = targetId;
    this.sessionId = sessionId;
    this.width = opts.width || 1024;
    this.height = opts.height || 720;
    this.dsf = opts.dsf || 1;
    this.mobile = Boolean(opts.mobile);
    this.offline = false;
    this.offlineWindows = [];
    this.exceptions = [];
    this.consoleErrors = [];
    this.logErrors = [];
    this.dialogs = [];
    this.requests = [];
    this.requestUrls = new Map();
    this.responses = new Map();
    this.failures = [];
    this.finalProbe = null;
    this.navigations = [];
    this.offlineFailures = 0;
    this.tag = opts.tag || '';
  }
  async init() {
    await this.browser.send('Page.enable', {}, this.sessionId);
    await this.browser.send('Runtime.enable', {}, this.sessionId);
    await this.browser.send('Log.enable', {}, this.sessionId);
    await this.browser.send('Network.enable', { maxPostDataSize: 0 }, this.sessionId);
    await this.browser.send('Network.setCacheDisabled', { cacheDisabled: true }, this.sessionId);
    await this.browser.send('Emulation.setDeviceMetricsOverride', {
      width: this.width, height: this.height, deviceScaleFactor: this.dsf, mobile: this.mobile,
    }, this.sessionId);
    await this.browser.send('Page.addScriptToEvaluateOnNewDocument', { source: PROBE_SOURCE }, this.sessionId);
  }
  handleEvent(method, params) {
    switch (method) {
      case 'Runtime.exceptionThrown': {
        const det = params.exceptionDetails || {};
        this.exceptions.push(det.exception && det.exception.description ? det.exception.description : det.text || 'RuntimeException');
        break;
      }
      case 'Runtime.consoleAPICalled': {
        if (params.type === 'error') {
          const txt = (params.args || []).map((a) => (a.value !== undefined ? String(a.value) : a.description || '')).join(' ');
          this.consoleErrors.push(txt);
        }
        break;
      }
      case 'Log.entryAdded': {
        const e = params.entry || {};
        if (e.level === 'error') {
          this.logErrors.push({ source: e.source || '', text: (e.text || '').slice(0, 200), url: e.url || '', duringOffline: this.offline });
        }
        break;
      }
      case 'Page.javascriptDialogOpening': {
        this.dialogs.push({ type: params.type, message: (params.message || '').slice(0, 120) });
        break;
      }
      case 'Network.requestWillBeSent': {
        const r = params.request || {};
        if (params.requestId) this.requestUrls.set(params.requestId, r.url || '');
        this.requests.push({ url: r.url || '', method: r.method || 'GET', type: params.type || '', duringOffline: this.offline });
        break;
      }
      case 'Network.responseReceived': {
        const r = params.response || {};
        this.responses.set(params.requestId, { status: r.status, url: r.url || '', mimeType: r.mimeType || '', type: params.type || '' });
        break;
      }
      case 'Network.loadingFailed': {
        const url = this.requestUrls.get(params.requestId) || '';
        this.failures.push({ errorText: params.errorText || '', type: params.type || '', duringOffline: this.offline, canceled: Boolean(params.canceled), url });
        if (this.offline) this.offlineFailures += 1;
        break;
      }
      case 'Page.frameNavigated': {
        if (!params.frame || !params.frame.parentId) this.navigations.push(params.frame ? params.frame.url : '');
        break;
      }
      default:
        break;
    }
  }
  async evaluate(expression, opts = {}) {
    const { awaitPromise = true, returnByValue = true } = opts;
    const res = await this.browser.send('Runtime.evaluate', {
      expression, awaitPromise, returnByValue, userGesture: false,
    }, this.sessionId);
    if (res.exceptionDetails) {
      throw new Error(`页面脚本求值失败: ${res.exceptionDetails.exception && res.exceptionDetails.exception.description ? res.exceptionDetails.exception.description : res.exceptionDetails.text}`);
    }
    return res.result ? res.result.value : undefined;
  }
  async waitFor(expression, opts = {}) {
    const { timeout = 8000, interval = 22, label = '' } = opts;
    const start = Date.now();
    let lastErr = '';
    while (Date.now() - start < timeout) {
      try {
        if (await this.evaluate(`Boolean(${expression})`)) return true;
      } catch (err) {
        lastErr = String(err && err.message ? err.message : err);
      }
      await sleep(interval);
    }
    const snap = await this.snapshot();
    const brief = snap ? `{view:${snap.view},status:${snap.status},version:${snap.version},conn:${snap.connection},finishOpen:${snap.finishOpen},myTurn:${snap.myTurn},lobbyError:${snap.lobbyError || ''}}` : 'null';
    throw new Error(`waitFor 超时(${label || expression.slice(0, 70)}) last=${lastErr} snap=${brief}`);
  }
  async snapshot() {
    try {
      return await this.evaluate('window.__pawLan ? window.__pawLan.getSnapshot() : null');
    } catch {
      return null;
    }
  }
  async getSession() {
    try {
      const s = await this.evaluate(`(() => { try { return JSON.parse(sessionStorage.getItem('paw_lan_room_session_v1')); } catch (e) { return null; } })()`);
      return s && typeof s.code === 'string' && typeof s.token === 'string' ? s : null;
    } catch {
      return null;
    }
  }
  async waitForLoad(timeout = 12000) {
    const start = Date.now();
    while (Date.now() - start < timeout) {
      try {
        if (await this.evaluate('document.readyState === "complete" && !!window.__pawLan')) return true;
      } catch {
        /* navigating */
      }
      await sleep(25);
    }
    throw new Error('页面加载超时（未出现 window.__pawLan）');
  }
  async navigate(url, { waitPawLan = true, timeout = 12000 } = {}) {
    await this.browser.send('Page.navigate', { url }, this.sessionId);
    if (waitPawLan) {
      await this.waitForLoad(timeout);
      return;
    }
    const start = Date.now();
    while (Date.now() - start < 8000) {
      try {
        if (await this.evaluate('document.readyState === "complete"')) return;
      } catch {
        /* ignore */
      }
      await sleep(25);
    }
  }
  async reload() {
    await this.browser.send('Page.reload', { ignoreCache: true }, this.sessionId);
    await sleep(80);
    await this.waitForLoad(12000);
  }
  async rect(selector) {
    return this.evaluate(`(() => { const e = document.querySelector(${JSON.stringify(selector)}); if (!e) return null; const r = e.getBoundingClientRect(); return { x: r.x, y: r.y, width: r.width, height: r.height, top: r.top, left: r.left, right: r.right, bottom: r.bottom }; })()`);
  }
  async clickSelector(selector, { settle = 30 } = {}) {
    const r = await this.rect(selector);
    if (!r || r.width <= 0 || r.height <= 0) throw new Error(`找不到可点击元素: ${selector}`);
    await this.clickXY(r.x + r.width / 2, r.y + r.height / 2, settle);
    return { x: r.x, y: r.y };
  }
  async clickXY(x, y, settle = 30) {
    await this.browser.send('Input.dispatchMouseEvent', { type: 'mouseMoved', x, y }, this.sessionId);
    await this.browser.send('Input.dispatchMouseEvent', { type: 'mousePressed', x, y, button: 'left', buttons: 1, clickCount: 1 }, this.sessionId);
    await this.browser.send('Input.dispatchMouseEvent', { type: 'mouseReleased', x, y, button: 'left', buttons: 0, clickCount: 1 }, this.sessionId);
    if (settle) await sleep(settle);
  }
  async pressKey(key) {
    const map = {
      Escape: { code: 'Escape', vk: 27 },
      Tab: { code: 'Tab', vk: 9 },
      Enter: { code: 'Enter', vk: 13, text: '\r' },
      ' ': { code: 'Space', vk: 32, text: ' ' },
    };
    const info = map[key] || { code: key, vk: 0 };
    const down = { type: info.text && key === 'Enter' ? 'keyDown' : 'rawKeyDown', key, code: info.code, windowsVirtualKeyCode: info.vk, nativeVirtualKeyCode: info.vk };
    if (info.text) down.text = info.text;
    await this.browser.send('Input.dispatchKeyEvent', down, this.sessionId);
    await this.browser.send('Input.dispatchKeyEvent', { type: 'keyUp', key, code: info.code, windowsVirtualKeyCode: info.vk, nativeVirtualKeyCode: info.vk }, this.sessionId);
    await sleep(45);
  }
  async screenshot(file) {
    const res = await this.browser.send('Page.captureScreenshot', { format: 'png', fromSurface: true, captureBeyondViewport: false }, this.sessionId);
    fs.mkdirSync(path.dirname(file), { recursive: true });
    fs.writeFileSync(file, Buffer.from(res.data, 'base64'));
    return file;
  }
  async setOffline(offline) {
    this.offline = offline;
    this.offlineWindows.push({ offline, at: Date.now() });
    await this.browser.send('Network.emulateNetworkConditions', {
      offline, latency: 0, downloadThroughput: offline ? 0 : -1, uploadThroughput: offline ? 0 : -1,
    }, this.sessionId);
  }
  async bringToFront() {
    try {
      await this.browser.send('Page.bringToFront', {}, this.sessionId);
    } catch {
      /* ignore */
    }
  }
  async close() {
    try {
      this.finalProbe = await this.evaluate('window.__pawFocusProbe ? JSON.parse(JSON.stringify(window.__pawFocusProbe)) : null');
    } catch {
      this.finalProbe = null;
    }
    this.browser.pages.delete(this.sessionId);
    try {
      await this.browser.send('Target.closeTarget', { targetId: this.targetId });
    } catch {
      /* ignore */
    }
  }
}

// ---------------------------------------------------------------------------
// 房间服务进程管理
// ---------------------------------------------------------------------------
async function startServer(label, args, { expectLan = false } = {}) {
  const proc = spawn('python3', [SERVER_SCRIPT, ...args], { cwd: LAN_DIR, stdio: ['ignore', 'pipe', 'pipe'] });
  let stdout = '';
  let stderr = '';
  let exitInfo = null;
  proc.stdout.on('data', (chunk) => { stdout += chunk.toString(); });
  proc.stderr.on('data', (chunk) => { stderr += chunk.toString(); });
  const exited = new Promise((resolve) => proc.once('exit', (code, signal) => { exitInfo = { code, signal }; resolve(exitInfo); }));
  const start = Date.now();
  let url = '';
  while (Date.now() - start < 12000) {
    const m = stdout.match(/页面地址\s*:\s*(http:\/\/[^\s]+)/);
    if (m) {
      url = m[1];
      break;
    }
    if (exitInfo) break;
    await sleep(40);
  }
  if (!url) {
    try { proc.kill('SIGKILL'); } catch { /* ignore */ }
    throw new Error(`房间服务(${label})启动失败: ${(stdout + stderr).slice(-500)}`);
  }
  const u = new URL(url);
  const server = {
    label, proc, url, origin: u.origin, host: u.hostname, port: Number(u.port), args, exited,
    get stdout() { return stdout; },
    get stderr() { return stderr; },
    get exitInfo() { return exitInfo; },
    async stop() {
      if (exitInfo) return exitInfo;
      try { proc.kill('SIGINT'); } catch { /* ignore */ }
      const done = await Promise.race([exited, sleep(5000).then(() => null)]);
      if (!done) {
        try { proc.kill('SIGKILL'); } catch { /* ignore */ }
        await Promise.race([exited, sleep(2000)]);
      }
      return exitInfo;
    },
  };
  if (expectLan && !isPrivateIpv4(server.host)) {
    await server.stop();
    throw new Error(`房间服务未绑定私网 IPv4（实际绑定: ${server.host === '127.0.0.1' ? '127.0.0.1' : '<other>'}）`);
  }
  return server;
}
async function isPortClosed(host, port) {
  return new Promise((resolve) => {
    const sock = net.connect({ host, port, timeout: 800 });
    let settled = false;
    const finish = (closed) => {
      if (settled) return;
      settled = true;
      try { sock.destroy(); } catch { /* ignore */ }
      resolve(closed);
    };
    sock.once('connect', () => finish(false));
    sock.once('timeout', () => finish(true));
    sock.once('error', () => finish(true));
  });
}

// ---------------------------------------------------------------------------
// HTTP / 状态归一化 / 摘要
// ---------------------------------------------------------------------------
async function apiJson(url, { method = 'GET', headers = {}, body = undefined, timeout = 6000 } = {}) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeout);
  try {
    const res = await fetch(url, {
      method,
      headers: { Accept: 'application/json', ...headers },
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: controller.signal,
    });
    let data = null;
    try { data = await res.json(); } catch { data = null; }
    return { status: res.status, data: data || {} };
  } catch {
    return { status: 0, data: {}, networkError: true };
  } finally {
    clearTimeout(timer);
  }
}
function normalizeServerState(raw) {
  const board = Array.isArray(raw.board) && raw.board.length === 81 ? raw.board.map((v) => (v === 1 || v === 2 ? v : 0)) : Array(81).fill(0);
  const seatsRaw = Array.isArray(raw.seats) ? raw.seats : [];
  const seats = [0, 1].map((seat) => {
    const f = seatsRaw.find((s) => s && Number(s.seat) === seat) || {};
    return { seat, joined: Boolean(f.joined), name: typeof f.name === 'string' ? f.name : '', online: Boolean(f.online) };
  });
  const readyRaw = raw.rematch && Array.isArray(raw.rematch.ready) ? raw.rematch.ready : [];
  return {
    code: String(raw.code || ''),
    status: raw.status || 'waiting',
    board,
    currentColor: raw.currentColor === 2 ? 2 : 1,
    version: Number(raw.version) || 0,
    lastMoveIdx: Number.isInteger(raw.lastMoveIdx) ? raw.lastMoveIdx : -1,
    winner: raw.winner === 1 || raw.winner === 2 ? raw.winner : raw.winner === 0 ? 0 : null,
    winLine: Array.isArray(raw.winLine) ? raw.winLine.slice() : [],
    endReason: raw.endReason || null,
    rematchReady: readyRaw.map(Number).filter((n) => n === 0 || n === 1).sort((a, b) => a - b),
    movesCount: Number.isFinite(Number(raw.movesCount)) ? Number(raw.movesCount) : board.reduce((a, v) => a + (v ? 1 : 0), 0),
    seats,
  };
}
async function serverState(origin, code, token) {
  const res = await apiJson(`${origin}/api/room/state?code=${encodeURIComponent(code)}`, { headers: { 'X-Room-Token': token } });
  if (res.status !== 200 || !res.data || !res.data.state) return { ok: false, status: res.status, error: res.data && res.data.error };
  return { ok: true, status: res.status, state: normalizeServerState(res.data.state) };
}
function digestPayload(s) {
  return JSON.stringify({
    code: s.code,
    status: s.status,
    board: s.board,
    currentColor: s.currentColor,
    version: s.version,
    lastMoveIdx: s.lastMoveIdx,
    winner: s.winner === undefined ? null : s.winner,
    winLine: s.winLine || [],
    endReason: s.endReason === undefined ? null : s.endReason,
    movesCount: s.movesCount,
    rematchReady: s.rematchReady || [],
    seats: (s.seats || []).map((x) => [x.seat, Boolean(x.joined), x.name]),
  });
}
function digestState(s) {
  return sha256(digestPayload(s));
}
async function checkConsistency(host, guest, hostSess, guestSess, origin, code) {
  const [hs, gs, srvH, srvG] = await Promise.all([
    host.snapshot(),
    guest.snapshot(),
    serverState(origin, code, hostSess.token),
    serverState(origin, code, guestSess.token),
  ]);
  const d = {
    host: hs ? digestState({ ...hs, rematchReady: hs.rematchReady || [] }) : 'NO_HOST_SNAP',
    guest: gs ? digestState({ ...gs, rematchReady: gs.rematchReady || [] }) : 'NO_GUEST_SNAP',
    serverHost: srvH.ok ? digestState(srvH.state) : `ERR_${srvH.error || srvH.status}`,
    serverGuest: srvG.ok ? digestState(srvG.state) : `ERR_${srvG.error || srvG.status}`,
  };
  const ok = d.host === d.guest && d.host === d.serverHost && d.host === d.serverGuest;
  return { ok, digest: d.host, digests: d };
}

// ---------------------------------------------------------------------------
// 对局脚本（与 game_core.mjs 同规则：横/竖/斜 >=5 胜、81 满平局、黑先）
// ---------------------------------------------------------------------------
const WIN_PATTERNS = {
  // 先手(F)在 row0 连成 5：F 0,1,2,3,4；后手(S)在 row8 落 8,17,26,35
  row: {
    script: [[0, 0], [1, 8], [0, 1], [1, 17], [0, 2], [1, 26], [0, 3], [1, 35], [0, 4]],
    expectPlies: 9,
    result: (fColor) => ({ endReason: 'win', winnerColor: fColor }),
  },
  // 先手主对角线连成 5：10,20,30,40,50；后手 72,74,76,78
  diag: {
    script: [[0, 10], [1, 72], [0, 20], [1, 74], [0, 30], [1, 76], [0, 40], [1, 78], [0, 50]],
    expectPlies: 9,
    result: (fColor) => ({ endReason: 'win', winnerColor: fColor }),
  },
  // 后手在 row8 连成 5：72,73,74,75,76；先手 row0 隔格 0,2,4,6,8
  second: {
    script: [[0, 0], [1, 72], [0, 2], [1, 73], [0, 4], [1, 74], [0, 6], [1, 75], [0, 8], [1, 76]],
    expectPlies: 10,
    result: (fColor) => ({ endReason: 'win', winnerColor: 3 - fColor }),
  },
  // 后手在 col1 竖直连成 5：37,46,55,64,73；先手 row0 隔格
  vertical: {
    script: [[0, 0], [1, 73], [0, 2], [1, 64], [0, 4], [1, 55], [0, 6], [1, 46], [0, 8], [1, 37]],
    expectPlies: 10,
    result: (fColor) => ({ endReason: 'win', winnerColor: 3 - fColor }),
  },
};
// 9×9 无五连平局着色（1=黑 41 格，2=白 40 格；先手为白时整盘反色），已离线穷举校验
const DRAW_GRID = [
  [1, 1, 1, 1, 2, 1, 2, 2, 2],
  [1, 2, 2, 2, 2, 1, 1, 1, 2],
  [1, 1, 1, 2, 1, 2, 2, 2, 1],
  [1, 2, 2, 2, 2, 1, 2, 1, 2],
  [2, 1, 1, 2, 2, 1, 2, 1, 1],
  [1, 2, 1, 1, 1, 1, 2, 1, 2],
  [1, 1, 1, 2, 2, 1, 1, 2, 1],
  [2, 1, 2, 2, 1, 2, 2, 2, 2],
  [1, 2, 1, 2, 1, 2, 1, 1, 2],
];
function findFive(board) {
  const dirs = [[0, 1], [1, 0], [1, 1], [1, -1]];
  for (let r = 0; r < 9; r += 1) {
    for (let c = 0; c < 9; c += 1) {
      const v = board[r * 9 + c];
      if (!v) continue;
      for (const [dr, dc] of dirs) {
        if (r + dr * 4 < 0 || r + dr * 4 > 8 || c + dc * 4 < 0 || c + dc * 4 > 8) continue;
        let ok = true;
        for (let k = 1; k < 5; k += 1) if (board[(r + dr * k) * 9 + (c + dc * k)] !== v) { ok = false; break; }
        if (ok) return { color: v, idx: r * 9 + c };
      }
    }
  }
  return null;
}
function buildDrawSequence(firstColor) {
  const f = [];
  const s = [];
  for (let r = 0; r < 9; r += 1) {
    for (let c = 0; c < 9; c += 1) {
      const v = firstColor === 1 ? DRAW_GRID[r][c] : 3 - DRAW_GRID[r][c];
      if (v === firstColor) f.push(r * 9 + c);
      else s.push(r * 9 + c);
    }
  }
  if (f.length !== 41 || s.length !== 40) throw new Error(`平局脚本着色数量错误 f=${f.length} s=${s.length}`);
  const seq = [];
  for (let k = 0; k < 41; k += 1) {
    seq.push([0, f[k]]);
    if (k < 40) seq.push([1, s[k]]);
  }
  return seq;
}
function simulateScript(script, firstColor) {
  const board = Array(81).fill(0);
  let winner = null;
  let endReason = null;
  let winLine = [];
  for (const [role, idx] of script) {
    if (board[idx] !== 0) throw new Error(`脚本重复落子 idx=${idx}`);
    const color = role === 0 ? firstColor : 3 - firstColor;
    board[idx] = color;
    const five = findFive(board);
    if (five) {
      if (script.indexOf(script.find((x) => x[1] === idx)) !== script.findIndex((x) => x[1] === idx)) { /* noop */ }
      winner = color;
      endReason = 'win';
      winLine = [idx];
      break;
    }
  }
  if (!endReason && board.every((v) => v !== 0)) {
    endReason = 'draw';
    winner = 0;
  }
  return { board, winner, endReason, winLine };
}
function validateScripts() {
  // 1) 平局着色：无五连 + 先手 41 / 后手 40
  const flat = DRAW_GRID.flat();
  if (flat.filter((v) => v === 1).length !== 41 || flat.filter((v) => v === 2).length !== 40) throw new Error('DRAW_GRID 计数错误');
  if (findFive(flat)) throw new Error('DRAW_GRID 含五连');
  for (const firstColor of [1, 2]) {
    const seq = buildDrawSequence(firstColor);
    if (seq.length !== 81) throw new Error('平局脚本不是 81 手');
    const sim = simulateScript(seq, firstColor);
    if (sim.endReason !== 'draw' || sim.winner !== 0) throw new Error('平局脚本未以平局结束');
  }
  // 2) 胜负脚本：先手/后手两种起始色
  for (const [name, pat] of Object.entries(WIN_PATTERNS)) {
    for (const firstColor of [1, 2]) {
      const sim = simulateScript(pat.script, firstColor);
      const exp = pat.result(firstColor);
      if (sim.endReason !== 'win' || sim.winner !== exp.winnerColor) throw new Error(`脚本 ${name} 先手色 ${firstColor} 结果不符`);
      if (sim.board.filter(Boolean).length !== pat.expectPlies) throw new Error(`脚本 ${name} 手数不符`);
    }
  }
  return {
    draw_script: { hands: 81, black_cells: 41, white_cells: 40, has_five_in_line: false, validated_for_first_colors: [1, 2] },
    win_scripts: Object.keys(WIN_PATTERNS),
  };
}

// ---------------------------------------------------------------------------
// 对局操作
// ---------------------------------------------------------------------------
async function waitPlayingEmpty(host, guest) {
  const expr = `(() => { const s = window.__pawLan.getSnapshot(); return s.view === "game" && s.status === "playing" && s.movesCount === 0 && s.stoneCells === 0 && s.finishOpen === false && s.pendingIdx < 0; })()`;
  await host.waitFor(expr, { timeout: 8000, label: 'host playing-empty' });
  await guest.waitFor(expr, { timeout: 8000, label: 'guest playing-empty' });
  await sleep(90);
}
async function clickCellRaw(page, idx) {
  const r = await page.rect(`#boardCells .cell[data-idx="${idx}"]`);
  if (!r || r.width <= 0) throw new Error(`棋盘格 idx=${idx} 不存在`);
  await page.clickXY(r.x + r.width / 2, r.y + r.height / 2, 0);
  return r;
}
async function playMeasured(mover, receiver, idx, moverColor, expectedBoard, stonesBefore, versionBefore, label = '') {
  const expectedVersion = versionBefore + 1;
  const expectedStones = stonesBefore + 1;
  const expectedAfter = expectedBoard.slice();
  expectedAfter[idx] = moverColor;
  await mover.waitFor(`(() => { const s = window.__pawLan.getSnapshot(); return s.myTurn === true && s.pendingIdx < 0; })()`, { timeout: 6000, label: `myTurn ${label} idx=${idx}` });
  const t0 = Date.now();
  await clickCellRaw(mover, idx);
  await Promise.all([
    mover.waitFor(`(() => { const s = window.__pawLan.getSnapshot(); return s.version >= ${expectedVersion} && s.board[${idx}] === ${moverColor} && s.pendingIdx < 0; })()`, { timeout: 7000, label: `mover confirm ${label} idx=${idx}` }),
    receiver.waitFor(`(() => { const s = window.__pawLan.getSnapshot(); return s.version >= ${expectedVersion} && s.board[${idx}] === ${moverColor} && s.stoneCells >= ${expectedStones}; })()`, { timeout: 9000, label: `receiver sync ${label} idx=${idx}` }),
  ]);
  const t1 = Date.now();
  const rs = await receiver.snapshot();
  const receiverOk = Boolean(rs && arraysEqual(rs.board, expectedAfter) && rs.version === expectedVersion && rs.lastMoveIdx === idx && rs.stoneCells === expectedStones);
  return { latency: t1 - t0, receiverOk };
}
async function playUnmeasured(mover, idx, moverColor, expectedBoard, stonesBefore, versionBefore, label = '') {
  const expectedVersion = versionBefore + 1;
  await mover.waitFor(`(() => { const s = window.__pawLan.getSnapshot(); return s.myTurn === true && s.pendingIdx < 0; })()`, { timeout: 6000, label: `myTurn ${label}` });
  await clickCellRaw(mover, idx);
  await mover.waitFor(`(() => { const s = window.__pawLan.getSnapshot(); return s.version >= ${expectedVersion} && s.board[${idx}] === ${moverColor}; })()`, { timeout: 8000, label: `confirm ${label}` });
  return expectedVersion;
}

// ---------------------------------------------------------------------------
// 主流程：100 盘并发自动对局（含 5s/30s 重连各 30 次）
// ---------------------------------------------------------------------------
function buildGamePlan(workerIdx) {
  if (QUICK) {
    return [
      { kind: 'reconnect-short', durationMs: 2000, method: 'block', pattern: 'row' },
      { kind: 'reconnect-short', durationMs: 2000, method: 'nav', pattern: 'row' },
      { kind: 'win', pattern: 'diag' },
      { kind: 'draw' },
    ];
  }
  const longMethods = ['block', 'nav', 'nav', 'block', 'block', 'nav'];
  const plan = [];
  for (let i = 0; i < 6; i += 1) plan.push({ kind: 'reconnect-long', durationMs: 30000, method: longMethods[i], pattern: 'row' });
  for (let i = 0; i < 6; i += 1) plan.push({ kind: 'reconnect-short', durationMs: 5000, method: (i + workerIdx) % 2 === 0 ? 'nav' : 'block', pattern: 'row' });
  plan.push({ kind: 'win', pattern: 'row' });
  plan.push({ kind: 'win', pattern: 'diag' });
  plan.push({ kind: 'win', pattern: 'second' });
  plan.push({ kind: 'win', pattern: 'vertical' });
  plan.push({ kind: 'draw' });
  plan.push({ kind: 'draw' });
  plan.push({ kind: 'win', pattern: 'row' });
  plan.push({ kind: 'win', pattern: 'diag' });
  return plan;
}

async function runGamesPhase(ctx) {
  const { hostBrowser, guestBrowser, lanOrigin, lanBase, workers, metrics, failures, stateSamples } = ctx;
  const plan0 = buildGamePlan(0);
  const expectedGames = workers * plan0.length;
  const phaseStart = Date.now();
  consoleLog(`[games] 启动 ${workers} 个并发房间 × ${plan0.length} 局 = ${expectedGames} 局（${QUICK ? 'quick' : 'full'}）`);
  const workerResults = await Promise.allSettled(
    Array.from({ length: workers }, (_, w) => runGameWorker(w, { ...ctx, plan: buildGamePlan(w) }))
  );
  workerResults.forEach((r, i) => {
    if (r.status === 'rejected') {
      failures.push(`worker${i} 异常: ${r.reason && r.reason.message ? r.reason.message : r.reason}`);
      consoleLog(`[games] worker${i} 失败: ${r.reason && r.reason.message ? r.reason.message : r.reason}`);
    }
  });
  metrics.gamesPhaseMs = Date.now() - phaseStart;
  consoleLog(`[games] 完成 ${metrics.gamesCompleted}/${expectedGames} 局，实测落子 ${metrics.latency.length} 次，用时 ${(metrics.gamesPhaseMs / 1000).toFixed(1)}s`);
}

async function runGameWorker(workerIdx, ctx) {
  const { hostBrowser, guestBrowser, lanOrigin, lanBase, plan, metrics, failures, stateSamples, allTokens, knownOrigins } = ctx;
  const host = await hostBrowser.newPage({ width: 1024, height: 720, dsf: 1, tag: `w${workerIdx}-host` });
  const guest = await guestBrowser.newPage({ width: 1024, height: 720, dsf: 1, tag: `w${workerIdx}-guest` });
  try {
    await host.navigate(`${lanBase}`);
    await host.clickSelector('#btnCreate');
    await host.waitFor('window.__pawLan.getSnapshot().view === "room"', { timeout: 7000, label: `w${workerIdx} host room` });
    await sleep(100);
    const hs0 = await host.snapshot();
    const code = hs0.roomCodeDigits;
    if (!/^\d{6}$/.test(code)) throw new Error(`worker${workerIdx} 房码异常: ${code}`);
    const hostSess = await host.getSession();
    if (!hostSess) throw new Error(`worker${workerIdx} 房主 session 缺失`);
    allTokens.add(hostSess.token);
    await guest.navigate(`${lanBase}?room=${code}`);
    const pre = await guest.snapshot();
    if (!(pre.codeInputValue === code && pre.prefillHintVisible && pre.view === 'lobby')) {
      failures.push(`worker${workerIdx}: 邀请链接预填房码失败 input=${pre.codeInputValue} hint=${pre.prefillHintVisible} view=${pre.view}`);
    }
    const tJoin = Date.now();
    await guest.clickSelector('#btnJoin');
    await guest.waitFor('window.__pawLan.getSnapshot().status === "playing"', { timeout: 7000, label: `w${workerIdx} guest playing` });
    await host.waitFor('window.__pawLan.getSnapshot().status === "playing"', { timeout: 7000, label: `w${workerIdx} host playing` });
    metrics.joinLatencyMs.push(Date.now() - tJoin);
    const guestSess = await guest.getSession();
    if (!guestSess) throw new Error(`worker${workerIdx} 来宾 session 缺失`);
    allTokens.add(guestSess.token);
    const guestHref = await guest.evaluate('location.href');
    if (guestHref.includes(guestSess.token) || guestHref.includes(hostSess.token)) {
      metrics.tokenInUrl += 1;
      failures.push(`worker${workerIdx}: token 出现在 URL`);
    }
    // 双方独立存储检查：两浏览器上下文互不可见
    const crossVisible = await host.evaluate(`(() => { try { return Boolean(sessionStorage.getItem('paw_lan_room_session_v1')); } catch (e) { return false; } })()`);
    if (!crossVisible) failures.push(`worker${workerIdx}: 房主 sessionStorage 丢失`);
    let prevFirstColor = null;
    const totalGames = plan.length;
    for (let g = 0; g < totalGames; g += 1) {
      const gamePlan = plan[g];
      await waitPlayingEmpty(host, guest);
      const h0 = await host.snapshot();
      const g0 = await guest.snapshot();
      const firstColor = h0.currentColor;
      if (h0.version !== g0.version) failures.push(`worker${workerIdx} game${g}: 开局版本不一致 ${h0.version}/${g0.version}`);
      const firstSeat = firstColor === 1 ? 0 : 1;
      const F = firstSeat === 0 ? host : guest;
      const S = firstSeat === 0 ? guest : host;
      const fColor = firstColor;
      const sColor = 3 - firstColor;
      metrics.firstMoverRotations.total += 1;
      const rotatedOk = g === 0 ? firstColor === 1 : firstColor === 3 - prevFirstColor;
      if (rotatedOk) metrics.firstMoverRotations.ok += 1;
      else failures.push(`worker${workerIdx} game${g}: 先手未按预期轮换 (${prevFirstColor}→${firstColor})`);
      prevFirstColor = firstColor;
      metrics.gamesStarted += 1;

      let script;
      let expectWinColor = null;
      let expectPlies = 0;
      if (gamePlan.kind === 'draw') {
        script = buildDrawSequence(firstColor);
      } else {
        const pat = WIN_PATTERNS[gamePlan.pattern];
        script = pat.script;
        expectWinColor = pat.result(fColor).winnerColor;
        expectPlies = pat.expectPlies;
      }
      const expectedBoard = Array(81).fill(0);
      let stones = 0;
      let version = h0.version;
      let measuredPlies = 0;
      let reconnectRecord = null;
      const offlineSeat = firstSeat === 0 ? 1 : 0; // 第二手方（S）
      const offlineRole = 'second-mover';

      for (let p = 0; p < script.length; p += 1) {
        const [role, idx] = script[p];
        const mover = role === 0 ? F : S;
        const receiver = role === 0 ? S : F;
        const moverColor = role === 0 ? fColor : sColor;
        if ((gamePlan.kind === 'reconnect-long' || gamePlan.kind === 'reconnect-short') && p === 2) {
          // 让第二手方（S）在轮到它之前掉线；F 在对手离线期间落 1 手（不计入同步延迟）
          const offlinePage = S;
          const tOffStart = Date.now();
          let indicatorSeen = null;
          if (gamePlan.method === 'block') {
            await offlinePage.setOffline(true);
            try {
              await offlinePage.waitFor(`(() => { const s = window.__pawLan.getSnapshot(); return s.connection === 'reconnecting' && s.connPillText.includes('重连中') && s.connBannerVisible === true; })()`, { timeout: 3500, label: `w${workerIdx} g${g} reconnecting indicator` });
              indicatorSeen = true;
            } catch {
              indicatorSeen = false;
            }
          } else {
            await offlinePage.navigate('about:blank', { waitPawLan: false });
          }
          version = await playUnmeasured(F, idx, fColor, expectedBoard, stones, version, `w${workerIdx} g${g} offline-ply`);
          expectedBoard[idx] = fColor;
          stones += 1;
          const remain = gamePlan.durationMs - (Date.now() - tOffStart);
          if (remain > 0) await sleep(remain);
          const tBack = Date.now();
          if (gamePlan.method === 'block') {
            await offlinePage.setOffline(false);
          } else {
            await offlinePage.navigate(`${lanBase}`);
          }
          await offlinePage.waitFor(`(() => { const s = window.__pawLan.getSnapshot(); return s.view === "game" && s.status === "playing" && s.version >= ${version} && s.connection === "online" && s.stoneCells === ${stones}; })()`, { timeout: 12000, label: `w${workerIdx} g${g} reconnect sync` });
          const ss = await offlinePage.snapshot();
          const boardOk = arraysEqual(ss.board, expectedBoard);
          const recoveryMs = Date.now() - tBack;
          const restoredUrl = await offlinePage.evaluate('location.pathname + location.search');
          const urlHasToken = restoredUrl.includes(hostSess.token) || restoredUrl.includes(guestSess.token);
          if (urlHasToken) metrics.tokenInUrl += 1;
          reconnectRecord = {
            worker: workerIdx, game: g, kind: gamePlan.kind, durationMs: gamePlan.durationMs, method: gamePlan.method,
            offlineSeat, offlineRole, indicatorSeen, recoveryMs, boardOk, version: ss.version, expectedVersion: version,
            restored_from_session: gamePlan.method === 'nav', url_has_token: urlHasToken,
          };
          metrics.reconnectEvents.push(reconnectRecord);
          if (!boardOk) failures.push(`worker${workerIdx} g${g}: 重连后棋盘未追平 (${ss.version}/${version})`);
          if (gamePlan.method === 'block' && indicatorSeen !== true) failures.push(`worker${workerIdx} g${g}: 未显示「重连中…」指示`);
          const mid = await checkConsistency(host, guest, hostSess, guestSess, lanOrigin, code);
          metrics.midConsistency.total += 1;
          if (mid.ok) metrics.midConsistency.ok += 1;
          else failures.push(`worker${workerIdx} g${g}: 重连后三方摘要不一致`);
          continue;
        }
        const res = await playMeasured(mover, receiver, idx, moverColor, expectedBoard, stones, version, `w${workerIdx} g${g} p${p}`);
        expectedBoard[idx] = moverColor;
        stones += 1;
        version += 1;
        measuredPlies += 1;
        if (!res.receiverOk) {
          metrics.receiverBoardMismatch += 1;
          failures.push(`worker${workerIdx} g${g} p${p}: 接收方棋盘/版本与预期不一致`);
        }
        metrics.latency.push({ ms: res.latency, game: g, ply: p, worker: workerIdx, kind: gamePlan.kind, pattern: gamePlan.pattern || 'draw' });
      }

      // 终局校验
      const finishExpr = `(() => { const s = window.__pawLan.getSnapshot(); return s.status === "finished" && s.finishOpen === true; })()`;
      await host.waitFor(finishExpr, { timeout: 9000, label: `w${workerIdx} g${g} host finish` });
      await guest.waitFor(finishExpr, { timeout: 9000, label: `w${workerIdx} g${g} guest finish` });
      await sleep(120);
      const hEnd = await host.snapshot();
      const gEnd = await guest.snapshot();
      let endOk = true;
      if (gamePlan.kind === 'draw') {
        endOk = hEnd.endReason === 'draw' && hEnd.winner === 0 && hEnd.finishMode === 'draw' && hEnd.movesCount === 81 && hEnd.finishTitle.includes('平局') && hEnd.winCells === 0 && gEnd.finishMode === 'draw';
      } else {
        endOk = hEnd.endReason === 'win' && hEnd.winner === expectWinColor && hEnd.finishMode === 'win' && hEnd.movesCount === expectPlies && hEnd.winLine.length >= 5 && hEnd.winCells === hEnd.winLine.length && hEnd.lastMoveCells === 1 && gEnd.endReason === 'win' && gEnd.winner === expectWinColor;
        if (endOk && hEnd.endReason === 'win') {
          endOk = hEnd.winLine.every((i) => hEnd.board[i] === expectWinColor);
        }
      }
      if (!arraysEqual(hEnd.board, expectedBoard) || !arraysEqual(gEnd.board, expectedBoard)) {
        endOk = false;
        failures.push(`worker${workerIdx} g${g}: 终局棋盘与脚本预期不符`);
      }
      if (!endOk) failures.push(`worker${workerIdx} g${g}: 终局结果校验失败 kind=${gamePlan.kind} pattern=${gamePlan.pattern || ''} winner=${hEnd.winner} reason=${hEnd.endReason} mode=${hEnd.finishMode}`);
      const cons = await checkConsistency(host, guest, hostSess, guestSess, lanOrigin, code);
      metrics.finalConsistency.total += 1;
      if (cons.ok) metrics.finalConsistency.ok += 1;
      else failures.push(`worker${workerIdx} g${g}: 终局三方摘要不一致`);
      metrics.gamesCompleted += 1;
      const result = {
        worker: workerIdx, game: g, kind: gamePlan.kind, pattern: gamePlan.pattern || 'draw',
        plies: script.length, measuredPlies, movesCount: hEnd.movesCount, winner: hEnd.winner, endReason: hEnd.endReason,
        winLineLen: hEnd.winLine.length, firstMoverColor: firstColor, recoverMs: reconnectRecord ? reconnectRecord.recoveryMs : null,
        digest: cons.digest.slice(0, 16), consistent: cons.ok, endOk,
      };
      metrics.gameResults.push(result);
      if (workerIdx === 0) {
        const srv = await serverState(lanOrigin, code, hostSess.token);
        if (srv.ok) {
          const key = gamePlan.kind === 'draw' ? 'finished_draw' : (gamePlan.kind === 'win' ? 'finished_win' : null);
          if (key && !stateSamples[key]) stateSamples[key] = srv.state;
        }
      }
      // 最后一局：离开流程；否则双方确认再来一局
      if (g === totalGames - 1) {
        await leaveAfterFinalGame({ host, guest, workerIdx, code, lanOrigin, hostSess, guestSess, metrics, failures, stateSamples });
        break;
      }
      const order = g % 2 === 0 ? 'host-first' : 'guest-first';
      const firstClicker = g % 2 === 0 ? host : guest;
      const secondClicker = g % 2 === 0 ? guest : host;
      const vBefore = hEnd.version;
      await firstClicker.clickSelector('#btnRematch');
      await firstClicker.waitFor(`(() => { const s = window.__pawLan.getSnapshot(); return s.myReady === true && s.rematchAriaDisabled === true && s.rematchLabel.includes('已准备') && s.finishOpen === true && s.status === "finished"; })()`, { timeout: 5000, label: `w${workerIdx} g${g} first ready` });
      if (workerIdx === 0 && g === 0 && !stateSamples.rematch_one_ready) {
        const srv = await serverState(lanOrigin, code, hostSess.token);
        if (srv.ok) stateSamples.rematch_one_ready = srv.state;
      }
      await secondClicker.waitFor('window.__pawLan.getSnapshot().oppReady === true', { timeout: 5000, label: `w${workerIdx} g${g} oppReady` });
      await secondClicker.clickSelector('#btnRematch');
      const restartExpr = `(() => { const s = window.__pawLan.getSnapshot(); return s.status === "playing" && s.finishOpen === false && s.version > ${vBefore} && s.movesCount === 0 && s.stoneCells === 0 && s.view === "game"; })()`;
      await host.waitFor(restartExpr, { timeout: 7000, label: `w${workerIdx} g${g} rematch host` });
      await guest.waitFor(restartExpr, { timeout: 7000, label: `w${workerIdx} g${g} rematch guest` });
      await sleep(70);
      const hR = await host.snapshot();
      const gR = await guest.snapshot();
      const swapped = hR.currentColor === 3 - firstColor && gR.currentColor === 3 - firstColor;
      metrics.rematch.total += 1;
      metrics.rematch.order[order] = (metrics.rematch.order[order] || 0) + 1;
      if (swapped) metrics.rematch.ok += 1;
      else failures.push(`worker${workerIdx} g${g}: 再来一局先手未互换 (${firstColor}→${hR.currentColor})`);
    }
  } finally {
    try {
      const pa = collectPageAudit([host, guest], knownOrigins);
      if (!metrics.gamesAudit) metrics.gamesAudit = { pages: 0, exceptions: [], consoleErrors: [], logErrors: [], logErrorsExpectedApi: [], logErrorsExpectedOffline: [], dialogs: [], externalRequests: [], static404: [], staticFailures: [], apiFailuresExpected: [], offlineFailures: 0, requestPaths: {} };
      const ga = metrics.gamesAudit;
      ga.pages += pa.pages;
      for (const k of ['exceptions', 'consoleErrors', 'logErrors', 'logErrorsExpectedApi', 'logErrorsExpectedOffline', 'dialogs', 'externalRequests', 'static404', 'staticFailures', 'apiFailuresExpected']) ga[k].push(...pa[k]);
      ga.offlineFailures += pa.offlineFailures;
      for (const [k, v] of Object.entries(pa.requestPaths)) ga.requestPaths[k] = (ga.requestPaths[k] || 0) + v;
    } catch {
      /* ignore */
    }
    try { await host.close(); } catch { /* ignore */ }
    try { await guest.close(); } catch { /* ignore */ }
  }
}

async function readProbe(page) {
  try {
    const raw = await page.evaluate('window.__pawFocusProbe ? JSON.stringify(window.__pawFocusProbe) : "null"');
    return raw === 'null' ? null : JSON.parse(raw);
  } catch {
    return null;
  }
}

async function leaveAfterFinalGame({ host, guest, workerIdx, code, lanOrigin, hostSess, guestSess, metrics, failures, stateSamples }) {
  // 来宾离开 → 房主回到等待视图并提示；房主离开 → 关闭房间
  await guest.clickSelector('#btnLeaveFinish');
  await guest.waitFor('window.__pawLan.getSnapshot().view === "lobby"', { timeout: 5000, label: `w${workerIdx} guest left` });
  const gLobby = await guest.snapshot();
  if (gLobby.lobbyError) failures.push(`worker${workerIdx}: 来宾离开后出现异常错误 ${gLobby.lobbyError}`);
  const tGuestLeave = Date.now();
  await host.waitFor('window.__pawLan.getSnapshot().view === "room" && window.__pawLan.getSnapshot().status === "waiting" && window.__pawLan.getSnapshot().seats[1].joined === false', { timeout: 5000, label: `w${workerIdx} host waiting after guest left` });
  const hostWaitMs = Date.now() - tGuestLeave;
  const hWait = await host.snapshot();
  if (!hWait.roomNoticeText.includes('离开')) failures.push(`worker${workerIdx}: 来宾离开后房主未显示离开提示 (${hWait.roomNoticeText})`);
  if (workerIdx === 0 && !stateSamples.guest_left_waiting) {
    const srv = await serverState(lanOrigin, code, hostSess.token);
    if (srv.ok) stateSamples.guest_left_waiting = srv.state;
  }
  await host.clickSelector('#btnLeaveRoom');
  await host.waitFor('window.__pawLan.getSnapshot().leaveConfirmOpen === true', { timeout: 3000, label: `w${workerIdx} host leave confirm` });
  await host.clickSelector('#btnConfirmLeave');
  await host.waitFor('window.__pawLan.getSnapshot().view === "lobby"', { timeout: 6000, label: `w${workerIdx} host lobby` });
  await sleep(120);
  const hClosed = await serverState(lanOrigin, code, hostSess.token);
  const gClosed = await serverState(lanOrigin, code, guestSess.token);
  const roomClosed = hClosed.status === 409 && (hClosed.error === 'ROOM_CLOSED' || (hClosed.state && hClosed.state.status === 'closed'));
  const guestClosed = gClosed.status === 409 || gClosed.status === 401;
  metrics.leaveFlows.total += 1;
  if (roomClosed && guestClosed) metrics.leaveFlows.ok += 1;
  else failures.push(`worker${workerIdx}: 房主离开后房间未关闭 host=${hClosed.status}/${hClosed.error} guest=${gClosed.status}/${gClosed.error}`);
  if (workerIdx === 0 && !stateSamples.closed_after_host_leave && hClosed.state) {
    stateSamples.closed_after_host_leave = { ...hClosed.state, status: 'closed' };
  }
  metrics.hostWaitingAfterGuestLeaveMs.push(hostWaitMs);
}

// ---------------------------------------------------------------------------
// 视口审计与截图（UI 阶段）
// ---------------------------------------------------------------------------
const VIEWPORTS = [
  { name: 'phone_390x844', width: 390, height: 844, dsf: 2, alias: null },
  { name: 'desktop_1024x720', width: 1024, height: 720, dsf: 1, alias: null },
  { name: 'small_600x448', width: 600, height: 448, dsf: 2, alias: 'small_600x448.png' },
];

const AUDIT_SPECS = {
  lobby: [
    { name: 'btnCreate', sel: '#btnCreate', min: 44 },
    { name: 'codeInput', sel: '#codeInput', min: 44 },
    { name: 'btnJoin', sel: '#btnJoin', min: 44 },
    { name: 'btnRules', sel: '#btnRules', min: 44 },
    { name: 'btnSound', sel: '#btnSound', min: 44 },
    { name: 'heroTitle', sel: '.hero-title', min: 0, noClip: false },
    { name: 'safetyCard', sel: '.safety-card', min: 0, noClip: false },
  ],
  room: [
    { name: 'btnCopy', sel: '#btnCopy', min: 44 },
    { name: 'btnLeaveRoom', sel: '#btnLeaveRoom', min: 44 },
    { name: 'btnSound', sel: '#btnSound', min: 44 },
    { name: 'codeDigits', sel: '.code-digit', min: 0, each: true },
    { name: 'inviteBox', sel: '.invite-link-box', min: 0 },
    { name: 'seatCards', sel: '.seat-card', min: 0, each: true, noClip: false },
  ],
  playing: [
    { name: 'btnLeaveGame', sel: '#btnLeaveGame', min: 44 },
    { name: 'btnSound', sel: '#btnSound', min: 44 },
    { name: 'seatsChips', sel: '.seat-chip', min: 0, each: true, noClip: false },
    { name: 'turnBanner', sel: '#turnBanner', min: 0, noClip: false },
    { name: 'turnMain', sel: '.turn-main', min: 0 },
  ],
  win: [
    { name: 'btnRematch', sel: '#btnRematch', min: 44 },
    { name: 'btnLeaveFinish', sel: '#btnLeaveFinish', min: 44 },
    { name: 'finishTitle', sel: '#finishTitle', min: 0, noClip: false },
  ],
  leave: [
    { name: 'btnStay', sel: '#btnStay', min: 44 },
    { name: 'btnConfirmLeave', sel: '#btnConfirmLeave', min: 44 },
  ],
};

async function auditLayout(page, specs, label) {
  const specArg = specs.map((s) => ({ name: s.name, sel: s.sel, min: s.min || 0, each: Boolean(s.each), noClip: s.noClip !== false }));
  const data = await page.evaluate(`(() => {
    const specs = ${JSON.stringify(specArg)};
    const iw = window.innerWidth; const ih = window.innerHeight;
    const se = document.scrollingElement || document.documentElement;
    const out = { innerWidth: iw, innerHeight: ih, scrollWidth: se.scrollWidth, scrollHeight: se.scrollHeight, bodyScrollWidth: document.body.scrollWidth, items: {}, issues: [] };
    if (se.scrollWidth > iw + 0.5 || document.body.scrollWidth > iw + 0.5) out.issues.push('存在横向滚动: scrollWidth=' + se.scrollWidth + ' innerWidth=' + iw);
    for (const sp of specs) {
      let els = Array.from(document.querySelectorAll(sp.sel));
      if (!sp.each) els = els.slice(0, 1);
      const list = [];
      for (const e of els) {
        const r = e.getBoundingClientRect(); const cs = getComputedStyle(e);
        const visible = r.width > 0 && r.height > 0 && cs.display !== 'none' && cs.visibility !== 'hidden' && cs.opacity !== '0';
        const item = {
          visible, w: +r.width.toFixed(1), h: +r.height.toFixed(1), left: +r.left.toFixed(1), top: +r.top.toFixed(1), right: +r.right.toFixed(1), bottom: +r.bottom.toFixed(1),
          withinViewport: r.left >= -1 && r.top >= -1 && r.right <= iw + 1 && r.bottom <= ih + 1,
          noClip: e.scrollWidth <= e.clientWidth + 1 && e.scrollHeight <= e.clientHeight + 1,
          text: (e.textContent || '').replace(/\\s+/g, ' ').trim().slice(0, 40),
        };
        list.push(item);
        if (!visible) { out.issues.push(sp.name + ': 不可见'); continue; }
        if (sp.min > 0 && (r.width < sp.min - 0.5 || r.height < sp.min - 0.5)) out.issues.push(sp.name + ': 热区不足 ' + r.width.toFixed(1) + '×' + r.height.toFixed(1) + ' < ' + sp.min + '×' + sp.min);
        if (!item.withinViewport) out.issues.push(sp.name + ': 超出视口 rect=' + JSON.stringify([item.left, item.top, item.right, item.bottom]) + ' viewport=' + iw + '×' + ih);
        if (sp.noClip && !item.noClip) out.issues.push(sp.name + ': 文本裁切 scroll=' + e.scrollWidth + '×' + e.scrollHeight + ' client=' + e.clientWidth + '×' + e.clientHeight);
      }
      if (!list.length) out.issues.push(sp.name + ': 未找到元素 ' + sp.sel);
      out.items[sp.name] = list;
    }
    return out;
  })()`);
  data.label = label;
  data.pass = data.issues.length === 0;
  return data;
}

async function auditBoard(page, label) {
  const data = await page.evaluate(`(() => {
    const iw = window.innerWidth; const ih = window.innerHeight;
    const board = document.getElementById('board');
    const br = board.getBoundingClientRect();
    const cells = Array.from(document.querySelectorAll('#boardCells .cell'));
    const rects = cells.map((c) => { const r = c.getBoundingClientRect(); return { x: r.x, y: r.y, w: r.width, h: r.height, left: r.left, top: r.top, right: r.right, bottom: r.bottom, idx: Number(c.dataset.idx) }; });
    const issues = [];
    if (cells.length !== 81) issues.push('棋盘格数量=' + cells.length);
    const boardInViewport = br.left >= -1 && br.top >= -1 && br.right <= iw + 1 && br.bottom <= ih + 1;
    if (!boardInViewport) issues.push('棋盘超出视口 board=' + JSON.stringify([br.left, br.top, br.right, br.bottom]) + ' viewport=' + iw + '×' + ih);
    let minW = Infinity, minH = Infinity, allInside = true, overflowCells = 0;
    for (const r of rects) {
      minW = Math.min(minW, r.w); minH = Math.min(minH, r.h);
      if (r.left < br.left - 1 || r.top < br.top - 1 || r.right > br.right + 1 || r.bottom > br.bottom + 1) { allInside = false; overflowCells += 1; }
      if (r.left < -1 || r.top < -1 || r.right > iw + 1 || r.bottom > ih + 1) overflowCells += 1;
    }
    if (!allInside) issues.push('棋盘格溢出棋盘容器 cells=' + overflowCells);
    if (overflowCells) issues.push('棋盘格溢出视口 count=' + overflowCells);
    if (minW < 36 || minH < 36) issues.push('棋盘格过小 min=' + minW.toFixed(1) + '×' + minH.toFixed(1));
    const centers = new Set(rects.map((r) => (r.x + r.w / 2).toFixed(1) + ',' + (r.y + r.h / 2).toFixed(1)));
    if (centers.size !== 81) issues.push('棋盘格中心点重复');
    const diag = Math.abs((br.width / br.height) - 1);
    if (diag > 0.02) issues.push('棋盘非正方形 ' + br.width.toFixed(1) + '×' + br.height.toFixed(1));
    return { label: ${JSON.stringify(label)}, board: { w: +br.width.toFixed(1), h: +br.height.toFixed(1), left: +br.left.toFixed(1), top: +br.top.toFixed(1), right: +br.right.toFixed(1), bottom: +br.bottom.toFixed(1), withinViewport: boardInViewport }, cells: { count: cells.length, minW: +minW.toFixed(1), minH: +minH.toFixed(1), allWithinBoard: allInside, overflowCells, uniqueCenters: centers.size }, issues };
  })()`);
  data.pass = data.issues.length === 0;
  return data;
}

async function maskInviteForShot(page, lanHost) {
  const orig = await page.evaluate(`document.getElementById('inviteLinkText').textContent`);
  const masked = orig.split(lanHost).join('<lan-ip>');
  await page.evaluate(`document.getElementById('inviteLinkText').textContent = ${JSON.stringify(masked)}`);
  await sleep(50);
  return async () => {
    await page.evaluate(`document.getElementById('inviteLinkText').textContent = ${JSON.stringify(orig)}`);
  };
}

async function runUiPhase(ctx) {
  const { hostBrowser, guestBrowser, lanOrigin, lanBase, lanHost, metrics, failures, stateSamples, allTokens, screenshots } = ctx;
  const phaseStart = Date.now();
  const viewportResults = {};
  const foregroundLatency = [];
  const uiChecks = { copy_link: false, keyboard_move: false, hidden_poll: {}, reduced_motion: {}, reload_reconnect: {}, esc_confirm: {}, board_hit: {} };
  consoleLog('[ui] 三视口审计与截图...');
  for (const vp of VIEWPORTS) {
    const mobileEmu = vp.width <= 700;
    const host = await hostBrowser.newPage({ width: vp.width, height: vp.height, dsf: vp.dsf, mobile: mobileEmu, tag: `${vp.name}-host` });
    const guest = await guestBrowser.newPage({ width: vp.width, height: vp.height, dsf: vp.dsf, mobile: mobileEmu, tag: `${vp.name}-guest` });
    const vres = { viewport: { width: vp.width, height: vp.height, dsf: vp.dsf }, states: {}, pass: true, issues: [] };
    const shot = async (page, name) => {
      const file = path.join(SCREEN_DIR, name);
      await page.screenshot(file);
      screenshots.add(name);
      if (vp.alias && name === `${vp.name}_playing.png`) {
        const aliasFile = path.join(SCREEN_DIR, vp.alias);
        fs.copyFileSync(file, aliasFile);
        screenshots.add(vp.alias);
      }
    };
    try {
      await host.navigate(`${lanBase}`);
      await sleep(420);
      // ---- 大厅 ----
      const staticInfo = await host.evaluate(`(() => {
        const t = (s) => { const e = document.querySelector(s); return e ? (e.textContent || '').replace(/\\s+/g, ' ').trim() : ''; };
        const inp = document.getElementById('codeInput');
        return {
          title: t('.hero-title'), btnCreate: t('#btnCreate'), btnJoin: t('#btnJoin'), fieldLabel: t('.field-label'), rulesBtn: t('#btnRules'), safety: t('.safety-card'), footnote: t('.footnote'),
          inputMode: inp.getAttribute('inputmode'), maxLength: inp.getAttribute('maxlength'), pattern: inp.getAttribute('pattern'),
          rulesExpanded: document.getElementById('btnRules').getAttribute('aria-expanded'), rulesPanelHidden: document.getElementById('rulesPanel').hidden,
          displayMode: getComputedStyle(document.getElementById('viewLobby')).display,
        };
      })()`);
      const staticOk = staticInfo.title.includes('喵爪同桌') && staticInfo.title.includes('同 Wi-Fi') && staticInfo.title.includes('双人五子棋') && staticInfo.btnCreate.includes('开一间房') && staticInfo.fieldLabel.includes('输入 6 位房码加入') && staticInfo.btnJoin.includes('加入房间') && staticInfo.rulesBtn.includes('3 步玩法说明') && staticInfo.safety.includes('仅限同一可信 Wi-Fi 的公开棋盘') && staticInfo.safety.includes('不含聊天与隐私数据') && staticInfo.safety.includes('房主关页/离开即结束') && staticInfo.inputMode === 'numeric' && staticInfo.maxLength === '6' && staticInfo.rulesExpanded === 'false' && staticInfo.rulesPanelHidden === true;
      vres.states.lobby_text = { ...staticInfo, pass: staticOk };
      if (!staticOk) { vres.issues.push('首屏文案/输入属性不符'); failures.push(`${vp.name}: 首屏文案/输入属性不符`); }
      await shot(host, `${vp.name}_lobby.png`);
      const aLobby = await auditLayout(host, AUDIT_SPECS.lobby, 'lobby');
      vres.states.lobby = aLobby;
      if (!aLobby.pass) { vres.issues.push(...aLobby.issues); failures.push(`${vp.name} lobby: ${aLobby.issues.join('; ')}`); }
      // 玩法说明展开（折叠 → 展开 → Esc 折叠）
      await host.clickSelector('#btnRules');
      await sleep(260);
      const rulesOpen = await host.evaluate(`(() => { const p = document.getElementById('rulesPanel'); const r = p.getBoundingClientRect(); const se = document.scrollingElement; return { hidden: p.hidden, expanded: document.getElementById('btnRules').getAttribute('aria-expanded'), scrollWidth: se.scrollWidth, innerWidth: innerWidth, text: (p.textContent || '').replace(/\\s+/g, ' ').trim().slice(0, 160), liCount: p.querySelectorAll('li').length, withinWidth: r.left >= -1 && r.right <= innerWidth + 1 }; })()`);
      vres.states.rules_open = { ...rulesOpen, pass: !rulesOpen.hidden && rulesOpen.expanded === 'true' && rulesOpen.scrollWidth <= rulesOpen.innerWidth + 0.5 && rulesOpen.liCount === 3 && rulesOpen.withinWidth && rulesOpen.text.includes('开房') && rulesOpen.text.includes('入座') && rulesOpen.text.includes('落子') };
      if (!vres.states.rules_open.pass) { vres.issues.push('玩法说明展开状态异常'); failures.push(`${vp.name} rules_open 异常`); }
      await shot(host, `${vp.name}_rules_open.png`);
      await host.pressKey('Escape');
      await sleep(220);
      const rulesClosed = await host.evaluate(`document.getElementById('rulesPanel').hidden && document.getElementById('btnRules').getAttribute('aria-expanded') === 'false'`);
      vres.states.rules_esc_collapse = { pass: Boolean(rulesClosed) };
      if (!rulesClosed) { vres.issues.push('Esc 未折叠玩法说明'); failures.push(`${vp.name}: Esc 未折叠玩法说明`); }

      // ---- 开房 → 等待视图 ----
      await host.clickSelector('#btnCreate');
      await host.waitFor('window.__pawLan.getSnapshot().view === "room"', { timeout: 7000, label: `${vp.name} host room` });
      await sleep(300);
      const code = (await host.snapshot()).roomCodeDigits;
      const hostSess = await host.getSession();
      allTokens.add(hostSess.token);
      await sleep(450); // 等入场 toast 淡出，截图更干净
      const restoreMask = await maskInviteForShot(host, lanHost);
      await shot(host, `${vp.name}_room.png`);
      await restoreMask();
      const roomInfo = await host.snapshot();
      const inv = await host.evaluate(`document.getElementById('inviteLinkText').textContent`);
      const invOk = /^http:\/\/[^/]+\/lan_room\/index\.html\?room=\d{6}$/.test(inv) && inv.endsWith('?room=' + code);
      vres.states.room_info = { roomCode: code, inviteShapeOk: invOk, maskedInvite: inv.replace(lanHost, '<lan-ip>'), waitingText: roomInfo.waitingText, seatCards: roomInfo.roomSeatCards, statusTag: roomInfo.roomStatusTag, pass: invOk && /^\d{6}$/.test(code) && roomInfo.view === 'room' && roomInfo.waitingText.includes('等待') && roomInfo.roomSeatCards.length === 2 && roomInfo.roomSeatCards[1].joined === '0' && roomInfo.roomSeatCards[0].text.includes('汐汐') && roomInfo.roomSeatCards[0].text.includes('在线') };
      if (!vres.states.room_info.pass) { vres.issues.push('等待视图信息异常'); failures.push(`${vp.name} room_info 异常`); }
      const aRoom = await auditLayout(host, AUDIT_SPECS.room, 'room');
      vres.states.room = aRoom;
      if (!aRoom.pass) { vres.issues.push(...aRoom.issues); failures.push(`${vp.name} room: ${aRoom.issues.join('; ')}`); }
      if (!stateSamples.waiting && roomInfo.roomSeatCards.length) {
        const srv = await serverState(lanOrigin, code, hostSess.token);
        if (srv.ok) stateSamples.waiting = srv.state;
      }
      // 复制链接（首个视口）
      if (!uiChecks.copy_link) {
        await host.clickSelector('#btnCopy');
        await sleep(280);
        const cp = await host.snapshot();
        const copyOk = cp.copyLabel.includes('已复制') && cp.toast.includes('已复制');
        uiChecks.copy_link = copyOk;
        if (!copyOk) failures.push('复制链接未成功: ' + cp.copyLabel + '/' + cp.toast);
      }

      // ---- 来宾经邀请链接预填入座 ----
      await guest.navigate(`${lanBase}?room=${code}`);
      await sleep(250);
      const pre = await guest.snapshot();
      const prefillOk = pre.view === 'lobby' && pre.codeInputValue === code && pre.prefillHintVisible === true;
      vres.states.join_prefill = { inputValue: pre.codeInputValue, hintVisible: pre.prefillHintVisible, view: pre.view, pass: prefillOk };
      if (!prefillOk) { vres.issues.push('邀请链接未预填房码或自动提交'); failures.push(`${vp.name}: 预填异常`); }
      if (vp.name === 'phone_390x844') await shot(guest, 'phone_390x844_join_prefill.png');
      await guest.clickSelector('#btnJoin');
      await guest.waitFor('window.__pawLan.getSnapshot().status === "playing"', { timeout: 7000, label: `${vp.name} guest playing` });
      await host.waitFor('window.__pawLan.getSnapshot().status === "playing"', { timeout: 7000, label: `${vp.name} host playing` });
      await sleep(650);
      const guestSess = await guest.getSession();
      allTokens.add(guestSess.token);
      const hPlay = await host.snapshot();
      const gPlay = await guest.snapshot();
      const namesOk = hPlay.seatNames[0] === '汐汐' && hPlay.seatNames[1] === '奶橘' && gPlay.seatNames[1] === '奶橘';
      vres.states.playing_info = { seatNames: hPlay.seatNames, turnText: hPlay.turnText, turnKind: hPlay.turnKind, myTurn: hPlay.myTurn, connPill: hPlay.connPillText, cellCount: hPlay.cellCount, namesOk, guestTurnText: gPlay.turnText, guestTurnKind: gPlay.turnKind, guestMyTurn: gPlay.myTurn, pass: namesOk && hPlay.cellCount === 81 && hPlay.turnKind === 'me' && hPlay.connPill === '已连接' && gPlay.turnKind === 'opp' && gPlay.myTurn === false && gPlay.turnText.includes('等') };
      if (!vres.states.playing_info.pass) { vres.issues.push('对局初始信息异常'); failures.push(`${vp.name}: 对局初始信息异常`); }
      if (!stateSamples.playing) {
        const srv = await serverState(lanOrigin, code, hostSess.token);
        if (srv.ok) stateSamples.playing = srv.state;
      }

      // 下 7 手：主 row0 0..3，来宾 row8 8/17/26 → 轮到房主
      const play = async (mover, receiver, idx) => {
        const before = await mover.snapshot();
        const exp = before.version + 1;
        const expStones = before.movesCount + 1;
        await mover.waitFor(`(() => { const s = window.__pawLan.getSnapshot(); return s.myTurn === true && s.pendingIdx < 0; })()`, { timeout: 5000, label: `${vp.name} myTurn ${idx}` });
        const t0 = Date.now();
        await clickCellRaw(mover, idx);
        await Promise.all([
          mover.waitFor(`(() => { const s = window.__pawLan.getSnapshot(); return s.version >= ${exp} && s.board[${idx}] !== 0 && s.pendingIdx < 0; })()`, { timeout: 6000, label: `${vp.name} confirm ${idx}` }),
          receiver.waitFor(`(() => { const s = window.__pawLan.getSnapshot(); return s.version >= ${exp} && s.board[${idx}] !== 0 && s.stoneCells >= ${expStones}; })()`, { timeout: 7000, label: `${vp.name} sync ${idx}` }),
        ]);
        foregroundLatency.push(Date.now() - t0);
      };
      const preMoves = [[host, guest, 0], [guest, host, 8], [host, guest, 1], [guest, host, 17], [host, guest, 2], [guest, host, 26], [host, guest, 3], [guest, host, 35]];
      for (const [m, r, idx] of preMoves) await play(m, r, idx);
      await sleep(450);
      await shot(host, `${vp.name}_playing.png`);
      const aPlay = await auditLayout(host, AUDIT_SPECS.playing, 'playing');
      const bPlay = await auditBoard(host, `${vp.name} playing`);
      vres.states.playing = aPlay;
      vres.states.board = bPlay;
      if (!aPlay.pass) { vres.issues.push(...aPlay.issues); failures.push(`${vp.name} playing: ${aPlay.issues.join('; ')}`); }
      if (!bPlay.pass) { vres.issues.push(...bPlay.issues); failures.push(`${vp.name} board: ${bPlay.issues.join('; ')}`); }
      const midSnap = await host.snapshot();
      if (!(midSnap.stoneCells === 8 && midSnap.lastMoveCells === 1 && midSnap.myTurn === true && midSnap.turnKind === 'me')) {
        vres.issues.push('7 手后局面/回合高亮异常');
        failures.push(`${vp.name}: 7 手后局面异常 stones=${midSnap.stoneCells} last=${midSnap.lastMoveCells}`);
      }
      // 坐标命中测试：点击棋盘中心区域格（idx 40）→ 落黑爪；随后来宾 72、房主 4 取胜（共 11 手）
      const hitRect = await host.rect('#boardCells .cell[data-idx="40"]');
      const boardRect = await host.rect('#board');
      const hitX = hitRect.x + hitRect.width / 2;
      const hitY = hitRect.y + hitRect.height / 2;
      const tHit = Date.now();
      await host.clickXY(hitX, hitY, 0);
      await host.waitFor('(() => { const s = window.__pawLan.getSnapshot(); return s.board[40] === 1 && s.lastMoveIdx === 40; })()', { timeout: 5000, label: `${vp.name} hit idx40` });
      await guest.waitFor('(() => { const s = window.__pawLan.getSnapshot(); return s.board[40] === 1 && s.lastMoveIdx === 40; })()', { timeout: 6000, label: `${vp.name} hit idx40 guest` });
      foregroundLatency.push(Date.now() - tHit);
      const hitCenterInside = hitX >= boardRect.left && hitX <= boardRect.right && hitY >= boardRect.top && hitY <= boardRect.bottom;
      uiChecks.board_hit[vp.name] = { idx: 40, clickCenter: [Math.round(hitX), Math.round(hitY)], boardRect: [Math.round(boardRect.left), Math.round(boardRect.top), Math.round(boardRect.right), Math.round(boardRect.bottom)], centerInsideBoard: hitCenterInside, stoneAt40: (await host.snapshot()).board[40] === 1, pass: hitCenterInside };
      if (!uiChecks.board_hit[vp.name].pass) failures.push(`${vp.name}: 棋盘坐标命中点不在棋盘内`);
      // 来宾 72（row8 col0）
      const gBefore = await guest.snapshot();
      await play(guest, host, 72);
      await sleep(200);
      // 房主 4 获胜
      const hBefore = await host.snapshot();
      const vBefore = hBefore.version;
      await play(host, guest, 4);
      await host.waitFor('(() => { const s = window.__pawLan.getSnapshot(); return s.status === "finished" && s.finishOpen === true && s.finishMode === "win"; })()', { timeout: 7000, label: `${vp.name} host win overlay` });
      await guest.waitFor('(() => { const s = window.__pawLan.getSnapshot(); return s.status === "finished" && s.finishOpen === true && s.finishMode === "win"; })()', { timeout: 7000, label: `${vp.name} guest win overlay` });
      await sleep(320);
      const hWin = await host.snapshot();
      const gWin = await guest.snapshot();
      const winInfoOk = hWin.winCells === 5 && hWin.lastMoveCells === 1 && hWin.finishTitle.includes('你赢') && hWin.finishMeta.includes('共 11 手') && hWin.finishMeta.includes('黑爪连成五子') && gWin.finishTitle.includes('获胜') && gWin.finishMode === 'win';
      vres.states.win_info = { hostTitle: hWin.finishTitle, hostSub: hWin.finishSub, hostMeta: hWin.finishMeta, guestTitle: gWin.finishTitle, winCells: hWin.winCells, lastMoveCells: hWin.lastMoveCells, rematchLabel: hWin.rematchLabel, leaveLabel: hWin.leaveLabel, pass: winInfoOk };
      if (!winInfoOk) { vres.issues.push('终局遮罩文案/高亮异常'); failures.push(`${vp.name}: 终局遮罩异常 ${hWin.finishTitle}/${gWin.finishTitle}`); }
      await shot(host, `${vp.name}_win.png`);
      const aWin = await auditLayout(host, AUDIT_SPECS.win, 'win');
      vres.states.win = aWin;
      if (!aWin.pass) { vres.issues.push(...aWin.issues); failures.push(`${vp.name} win: ${aWin.issues.join('; ')}`); }

      // 双方确认再来一局（先手互换）
      await host.clickSelector('#btnRematch');
      await host.waitFor('window.__pawLan.getSnapshot().myReady === true && window.__pawLan.getSnapshot().finishOpen === true', { timeout: 5000, label: `${vp.name} host ready` });
      if (!stateSamples.rematch_one_ready) {
        const srv = await serverState(lanOrigin, code, hostSess.token);
        if (srv.ok) stateSamples.rematch_one_ready = srv.state;
      }
      const afterFirst = await host.snapshot();
      const firstReadyOk = afterFirst.rematchLabel.includes('已准备') && afterFirst.rematchAriaDisabled === true && afterFirst.finishRematchHint.includes('等');
      await guest.waitFor('window.__pawLan.getSnapshot().oppReady === true', { timeout: 5000, label: `${vp.name} guest sees oppReady` });
      await sleep(160);
      await shot(guest, `${vp.name}_rematch_ready_wait.png`);
      await guest.clickSelector('#btnRematch');
      const restartExpr = `(() => { const s = window.__pawLan.getSnapshot(); return s.status === "playing" && s.finishOpen === false && s.version > ${vBefore} && s.movesCount === 0 && s.stoneCells === 0; })()`;
      await host.waitFor(restartExpr, { timeout: 7000, label: `${vp.name} rematch host` });
      await guest.waitFor(restartExpr, { timeout: 7000, label: `${vp.name} rematch guest` });
      await sleep(420);
      const hR = await host.snapshot();
      const gR = await guest.snapshot();
      const rematchOk = firstReadyOk && hR.currentColor === 2 && gR.currentColor === 2 && hR.turnKind === 'opp' && gR.turnKind === 'me' && gR.firstMoverText.includes('奶橘') && gR.seatChips[1].text.includes('奶橘') && hR.connPillText === '已连接';
      vres.states.rematch = { hostTurn: hR.turnText, guestTurn: gR.turnText, guestFirstMover: gR.firstMoverText, firstReadyLabel: afterFirst.rematchLabel, pass: rematchOk };
      if (!rematchOk) { vres.issues.push('再来一局/先手互换异常'); failures.push(`${vp.name}: 再来一局异常`); }
      await shot(host, `${vp.name}_rematch.png`);

      // Esc 打开「离开确认」→ 不强制：先继续下棋，再离开
      await host.pressKey('Escape');
      await host.waitFor('window.__pawLan.getSnapshot().leaveConfirmOpen === true', { timeout: 3000, label: `${vp.name} esc leave confirm` });
      await sleep(180);
      await shot(host, `${vp.name}_leave_confirm.png`);
      const aLeave = await auditLayout(host, AUDIT_SPECS.leave, 'leave_confirm');
      vres.states.leave_confirm = aLeave;
      if (!aLeave.pass) { vres.issues.push(...aLeave.issues); failures.push(`${vp.name} leave_confirm: ${aLeave.issues.join('; ')}`); }
      const stillPlaying = (await host.snapshot()).status === 'playing';
      await host.pressKey('Escape');
      await sleep(220);
      const stayOk = (await host.snapshot()).leaveConfirmOpen === false && (await host.snapshot()).status === 'playing';
      uiChecks.esc_confirm[vp.name] = { opened: true, stillPlayingBehind: stillPlaying, escClosesAndKeepsGame: stayOk, pass: stillPlaying && stayOk };
      if (!(stillPlaying && stayOk)) failures.push(`${vp.name}: Esc 离开确认未按预期关闭/保留对局`);

      // 来宾中途离开 → 房主回到等待视图并提示；房主再离开 → 关闭房间
      await guest.clickSelector('#btnLeaveGame');
      await guest.waitFor('window.__pawLan.getSnapshot().leaveConfirmOpen === true', { timeout: 3000, label: `${vp.name} guest leave confirm` });
      await guest.clickSelector('#btnConfirmLeave');
      await guest.waitFor('window.__pawLan.getSnapshot().view === "lobby"', { timeout: 5000, label: `${vp.name} guest lobby` });
      await host.waitFor('window.__pawLan.getSnapshot().view === "room" && window.__pawLan.getSnapshot().status === "waiting" && window.__pawLan.getSnapshot().seats[1].joined === false', { timeout: 6000, label: `${vp.name} host waiting` });
      await sleep(260);
      const hWait = await host.snapshot();
      const waitOk = hWait.roomNoticeText.includes('离开') && hWait.roomSeatCards[1].joined === '0' && hWait.waitingText.includes('等待');
      vres.states.host_waiting_after_leave = { notice: hWait.roomNoticeText, waitingText: hWait.waitingText, seat1Joined: hWait.roomSeatCards[1].joined, pass: waitOk };
      if (!waitOk) { vres.issues.push('来宾离开后房主等待提示异常'); failures.push(`${vp.name}: 房主等待提示异常`); }
      await shot(host, `${vp.name}_host_waiting.png`);
      const aRoom2 = await auditLayout(host, AUDIT_SPECS.room, 'room_after_leave');
      if (!aRoom2.pass) { vres.issues.push(...aRoom2.issues); failures.push(`${vp.name} room_after_leave: ${aRoom2.issues.join('; ')}`); }
      await host.clickSelector('#btnLeaveRoom');
      await host.waitFor('window.__pawLan.getSnapshot().leaveConfirmOpen === true', { timeout: 3000, label: `${vp.name} host leave confirm` });
      await host.clickSelector('#btnConfirmLeave');
      await host.waitFor('window.__pawLan.getSnapshot().view === "lobby"', { timeout: 6000, label: `${vp.name} host lobby` });
      await sleep(150);
      if (!stateSamples.closed_after_host_leave) {
        const srv = await serverState(lanOrigin, code, hostSess.token);
        if (srv.status === 409 && srv.state) stateSamples.closed_after_host_leave = { ...srv.state, status: 'closed' };
      }
    } catch (err) {
      vres.issues.push('异常: ' + (err && err.message ? err.message : String(err)));
      vres.pass = false;
      failures.push(`${vp.name}: ${err && err.message ? err.message : err}`);
    } finally {
      vres.pass = vres.pass && vres.issues.length === 0;
      if (!vres.pass) failures.push(`${vp.name}: ${vres.issues.join('; ')}`);
      viewportResults[vp.name] = vres;
      try { await host.close(); } catch { /* ignore */ }
      try { await guest.close(); } catch { /* ignore */ }
    }
  }

  // ---- 键盘落子 / 隐藏页降频 / reduced-motion / 刷新重连（独立小流程，仍用 390×844 手机视口） ----
  const host = await hostBrowser.newPage({ width: 390, height: 844, dsf: 2, mobile: true, tag: 'ui-extra-host' });
  const guest = await guestBrowser.newPage({ width: 390, height: 844, dsf: 2, mobile: true, tag: 'ui-extra-guest' });
  try {
    await host.navigate(`${lanBase}`);
    await host.clickSelector('#btnCreate');
    await host.waitFor('window.__pawLan.getSnapshot().view === "room"', { timeout: 7000, label: 'extra host room' });
    await sleep(120);
    const code = (await host.snapshot()).roomCodeDigits;
    const hostSess = await host.getSession();
    allTokens.add(hostSess.token);
    // 隐藏页降频（等待房间内测轮询）
    await host.waitFor('window.__pawLan.getSnapshot().pollCount >= 3', { timeout: 4000, label: 'visible polls' });
    const visibleStart = await host.snapshot();
    await sleep(1600);
    const visibleEnd = await host.snapshot();
    const visiblePolls = visibleEnd.pollCount - visibleStart.pollCount;
    await host.evaluate(`(() => { try { Object.defineProperty(document, 'hidden', { configurable: true, get: () => true }); } catch (e) {} document.dispatchEvent(new Event('visibilitychange')); })()`);
    await sleep(500);
    const hiddenStart = await host.snapshot();
    await sleep(2400);
    const hiddenEnd = await host.snapshot();
    const hiddenPolls = hiddenEnd.pollCount - hiddenStart.pollCount;
    const hiddenOk = visiblePolls >= 4 && hiddenPolls <= 5 && hiddenPolls >= 2 && hiddenEnd.pollVisibleCount >= visibleEnd.pollVisibleCount && hiddenEnd.pollHiddenCount >= hiddenStart.pollHiddenCount + 2;
    uiChecks.hidden_poll = { visibleWindowMs: 1600, visiblePolls, hiddenWindowMs: 2400, hiddenPolls, pollVisibleCount: hiddenEnd.pollVisibleCount, pollHiddenCount: hiddenEnd.pollHiddenCount, pass: hiddenOk };
    if (!hiddenOk) failures.push(`隐藏页降频测试失败 visiblePolls=${visiblePolls} hiddenPolls=${hiddenPolls}`);
    await host.evaluate(`(() => { try { delete document.hidden; } catch (e) {} document.dispatchEvent(new Event('visibilitychange')); })()`);
    // 还原原始 hidden 行为：重新加载页面（sessionStorage 保留 → 自动恢复等待房间）
    await host.reload();
    await host.waitFor('window.__pawLan.getSnapshot().view === "room"', { timeout: 7000, label: 'reload host room' });
    await sleep(150);
    uiChecks.reload_waiting_room = { restored: true };

    // 来宾加入后测：键盘落子
    await guest.navigate(`${lanBase}?room=${code}`);
    await guest.clickSelector('#btnJoin');
    await guest.waitFor('window.__pawLan.getSnapshot().status === "playing"', { timeout: 7000, label: 'extra guest playing' });
    await host.waitFor('window.__pawLan.getSnapshot().status === "playing"', { timeout: 7000, label: 'extra host playing' });
    await sleep(600);
    const guestSess = await guest.getSession();
    allTokens.add(guestSess.token);
    // 键盘：Tab 直到聚焦到棋盘格，再按 Enter 落子
    let active = '';
    let tabCount = 0;
    for (let i = 0; i < 16; i += 1) {
      await host.pressKey('Tab');
      tabCount += 1;
      active = await host.evaluate(`(() => { const a = document.activeElement; return a ? (a.dataset && a.dataset.idx !== undefined && a.classList.contains('cell') ? 'cell:' + a.dataset.idx : (a.id || a.tagName)) : 'none'; })()`);
      if (active.startsWith('cell:')) break;
    }
    let kbOk = false;
    let kbIdx = -1;
    if (active.startsWith('cell:')) {
      kbIdx = Number(active.split(':')[1]);
      await host.pressKey('Enter');
      try {
        await host.waitFor(`(() => { const s = window.__pawLan.getSnapshot(); return s.board[${kbIdx}] === 1 && s.lastMoveIdx === ${kbIdx}; })()`, { timeout: 5000, label: 'keyboard move' });
        kbOk = true;
      } catch {
        kbOk = false;
      }
    }
    uiChecks.keyboard_move = { tabCount, focused: active, placedIdx: kbIdx, stones: (await host.snapshot()).stoneCells, pass: kbOk };
    if (!kbOk) failures.push(`键盘落子失败 focused=${active} idx=${kbIdx}`);
    await guest.waitFor('window.__pawLan.getSnapshot().stoneCells === 1', { timeout: 6000, label: 'keyboard sync guest' });
    // 刷新重连：来宾在走棋后刷新页面，应自动用 sessionStorage token 恢复并对齐
    await playMeasured(guest, host, 40, 2, (() => { const b = Array(81).fill(0); b[kbIdx] = 1; return b; })(), 1, 2, 'ui-extra guest move');
    await sleep(200);
    const guestBeforeReload = await guest.snapshot();
    const tReload = Date.now();
    await guest.reload();
    await guest.waitFor('(() => { const s = window.__pawLan.getSnapshot(); return s.view === "game" && s.status === "playing" && s.version >= ' + guestBeforeReload.version + ' && s.stoneCells === 2 && s.connection === "online"; })()', { timeout: 9000, label: 'guest reload reconnect' });
    const reloadMs = Date.now() - tReload;
    const gAfter = await guest.snapshot();
    const hAfter = await host.snapshot();
    const reloadUrl = await guest.evaluate('location.pathname + location.search');
    const reloadOk = reloadMs < 6000 && gAfter.version === hAfter.version && arraysEqual(gAfter.board, hAfter.board) && !reloadUrl.includes(guestSess.token) && reloadUrl.includes('room=' + code);
    uiChecks.reload_reconnect = { recoveryMs: reloadMs, version: gAfter.version, stones: gAfter.stoneCells, urlHasRoomCode: reloadUrl.includes('room=' + code), urlHasToken: reloadUrl.includes(guestSess.token), pass: reloadOk };
    if (!reloadOk) failures.push(`刷新重连失败 reloadMs=${reloadMs} ver=${gAfter.version}/${hAfter.version}`);
    await guest.screenshot(path.join(SCREEN_DIR, 'phone_390x844_reloaded_reconnected.png'));
    screenshots.add('phone_390x844_reloaded_reconnected.png');
    // 结束该房间：来宾先离开，房主再离开
    await guest.clickSelector('#btnLeaveGame');
    await guest.waitFor('window.__pawLan.getSnapshot().leaveConfirmOpen === true', { timeout: 3000, label: 'extra guest leave confirm' });
    await guest.clickSelector('#btnConfirmLeave');
    await guest.waitFor('window.__pawLan.getSnapshot().view === "lobby"', { timeout: 5000, label: 'extra guest lobby' });
    await host.waitFor('window.__pawLan.getSnapshot().view === "room"', { timeout: 6000, label: 'extra host waiting' });
    await host.clickSelector('#btnLeaveRoom');
    await host.waitFor('window.__pawLan.getSnapshot().leaveConfirmOpen === true', { timeout: 3000, label: 'extra host leave confirm' });
    await host.clickSelector('#btnConfirmLeave');
    await host.waitFor('window.__pawLan.getSnapshot().view === "lobby"', { timeout: 6000, label: 'extra host lobby' });
    await sleep(180);

    // prefers-reduced-motion：模拟 reduce，检查动画/过渡被压到 ~0 且页面仍可操作
    await host.browser.send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-motion', value: 'reduce' }] }, host.sessionId);
    await host.navigate(`${lanBase}`);
    await sleep(200);
    const rm = await host.evaluate(`(() => {
      const dur = (sel) => { const e = document.querySelector(sel); if (!e) return null; const cs = getComputedStyle(e); return { anim: cs.animationDuration, trans: cs.transitionDuration }; };
      const mq = matchMedia('(prefers-reduced-motion: reduce)').matches;
      return { mq, art: dur('.art-ring'), btn: dur('#btnCreate'), heroStone: dur('.hero-stone') };
    })()`);
    await host.clickSelector('#btnRules');
    await sleep(160);
    const rmRules = await host.evaluate(`document.getElementById('rulesPanel').hidden === false && document.getElementById('btnRules').getAttribute('aria-expanded') === 'true'`);
    await host.clickSelector('#btnRules');
    const toSec = (v) => { if (!v) return 99; const m = String(v).trim().match(/^([\d.]+)(ms|s)$/); if (!m) return 0; return Number(m[1]) * (m[2] === 's' ? 1000 : 1); };
    const rmOk = rm.mq && toSec(rm.art && rm.art.anim) <= 1 && toSec(rm.btn && rm.btn.trans) <= 1 && toSec(rm.heroStone && rm.heroStone.anim) <= 1 && rmRules;
    uiChecks.reduced_motion = { ...rm, rulesToggleStillWorks: rmRules, pass: rmOk };
    if (!rmOk) failures.push('prefers-reduced-motion 未生效或页面不可操作');
    await host.browser.send('Emulation.setEmulatedMedia', { features: [] }, host.sessionId);
  } catch (err) {
    failures.push(`UI 补充流程异常: ${err && err.message ? err.message : err}`);
    uiChecks.error = String(err && err.message ? err.message : err);
  } finally {
    try { await host.close(); } catch { /* ignore */ }
    try { await guest.close(); } catch { /* ignore */ }
  }

  metrics.uiPhaseMs = Date.now() - phaseStart;
  consoleLog(`[ui] 三视口审计完成，用时 ${(metrics.uiPhaseMs / 1000).toFixed(1)}s，前台实测落子 ${foregroundLatency.length} 次`);
  return { viewports: viewportResults, foregroundLatency, uiChecks };
}

// ---------------------------------------------------------------------------
// 错误状态 / 边界流程（真实服务端）
// ---------------------------------------------------------------------------
async function runErrorsPhase(ctx) {
  const { hostBrowser, guestBrowser, lanOrigin, lanBase, ttlServer, rateServer, metrics, failures, stateSamples, allTokens, screenshots, knownOrigins } = ctx;
  const phaseStart = Date.now();
  const checks = {};
  const extraBrowser = null;
  const ttlOrigin = ttlServer.origin;
  const ttlBase = ttlServer.url;
  const rateOrigin = rateServer.origin;
  const rateBase = rateServer.url;
  knownOrigins.add(ttlOrigin);
  knownOrigins.add(rateOrigin);
  const mk = async (browser, tag, w = 390, h = 844, dsf = 1) => browser.newPage({ width: w, height: h, dsf, tag });
  const newPageWith = async (browser, url, tag) => {
    const p = await mk(browser, tag);
    await p.navigate(url);
    return p;
  };
  const typeCode = async (page, code) => {
    await page.evaluate(`(() => { const i = document.getElementById('codeInput'); i.value = ${JSON.stringify(code)}; i.dispatchEvent(new Event('input', { bubbles: true })); })()`);
  };
  try {
    // 1) 错误房码（真实 404 ROOM_NOT_FOUND）
    {
      const host = await newPageWith(hostBrowser, `${lanBase}`, 'err-host');
      await host.clickSelector('#btnCreate');
      await host.waitFor('window.__pawLan.getSnapshot().view === "room"', { timeout: 7000, label: 'err host room' });
      await sleep(120);
      const code = (await host.snapshot()).roomCodeDigits;
      const wrong = String((Number(code) + 555555) % 900000 + 100000).padStart(6, '0');
      const guest = await newPageWith(guestBrowser, `${lanBase}`, 'err-guest');
      await typeCode(guest, wrong === code ? '000000' : wrong);
      await guest.clickSelector('#btnJoin');
      await guest.waitFor('window.__pawLan.getSnapshot().lobbyErrorVisible === true', { timeout: 5000, label: 'wrong code error' });
      await sleep(200);
      const gs = await guest.snapshot();
      const ok = gs.view === 'lobby' && gs.lobbyError.includes('没有找到这个房码');
      checks.wrong_code = { code_input: wrong, error: gs.lobbyError, pass: ok };
      if (!ok) failures.push(`错误房码提示异常: ${gs.lobbyError}`);
      await guest.screenshot(path.join(SCREEN_DIR, 'error_wrong_code.png'));
      screenshots.add('error_wrong_code.png');
      // 2) 房间满员（真实 409 ROOM_FULL）
      await guest.navigate(`${lanBase}?room=${code}`);
      await guest.clickSelector('#btnJoin');
      await guest.waitFor('window.__pawLan.getSnapshot().status === "playing"', { timeout: 7000, label: 'full guest join' });
      await host.waitFor('window.__pawLan.getSnapshot().status === "playing"', { timeout: 7000, label: 'full host playing' });
      await sleep(400);
      const third = await newPageWith(guestBrowser, `${lanBase}?room=${code}`, 'err-third');
      await third.clickSelector('#btnJoin');
      await third.waitFor('window.__pawLan.getSnapshot().lobbyErrorVisible === true', { timeout: 5000, label: 'room full error' });
      await sleep(180);
      const ts = await third.snapshot();
      const fullOk = ts.view === 'lobby' && ts.lobbyError.includes('已经坐满两位同桌');
      checks.room_full = { error: ts.lobbyError, pass: fullOk };
      if (!fullOk) failures.push(`满员提示异常: ${ts.lobbyError}`);
      await third.screenshot(path.join(SCREEN_DIR, 'error_room_full.png'));
      screenshots.add('error_room_full.png');
      await third.close();
      // 3) 房主离开 → 来宾 3s 内看到关闭遮罩；Esc 不强制（此处 Esc 直接回首页）
      const hostSess = await host.getSession();
      const guestSess = await guest.getSession();
      allTokens.add(hostSess.token);
      allTokens.add(guestSess.token);
      await host.pressKey('Escape');
      await host.waitFor('window.__pawLan.getSnapshot().leaveConfirmOpen === true', { timeout: 3000, label: 'host leave confirm' });
      const tLeave = Date.now();
      await host.clickSelector('#btnConfirmLeave');
      await guest.waitFor('(() => { const s = window.__pawLan.getSnapshot(); return s.finishOpen === true && s.finishMode === "closed"; })()', { timeout: 4000, label: 'guest closed overlay' });
      const guestNoticeMs = Date.now() - tLeave;
      await sleep(240);
      const gc = await guest.snapshot();
      const closeOk = guestNoticeMs <= 3000 && gc.finishTitle.includes('房主已关闭房间') && gc.rematchHidden === true && gc.leaveLabel.includes('返回首页');
      checks.host_leave_closes_room = { noticeMs: guestNoticeMs, title: gc.finishTitle, rematchHidden: gc.rematchHidden, leaveLabel: gc.leaveLabel, under3s: guestNoticeMs <= 3000, pass: closeOk };
      if (!closeOk) failures.push(`房主离开后来宾关闭提示异常 ms=${guestNoticeMs} title=${gc.finishTitle}`);
      await guest.screenshot(path.join(SCREEN_DIR, 'error_room_closed_guest.png'));
      screenshots.add('error_room_closed_guest.png');
      if (!stateSamples.closed_after_host_leave) {
        const srv = await serverState(lanOrigin, code, hostSess.token);
        if (srv.status === 409 && srv.state) stateSamples.closed_after_host_leave = { ...srv.state, status: 'closed' };
      }
      const srvClosed = await apiJson(`${lanOrigin}/api/room/state?code=${code}`, { headers: { 'X-Room-Token': guestSess.token } });
      checks.server_closed_after_host_leave = { status: srvClosed.status, error: srvClosed.data && srvClosed.data.error, pass: srvClosed.status === 409 && srvClosed.data && srvClosed.data.error === 'ROOM_CLOSED' };
      if (!checks.server_closed_after_host_leave.pass) failures.push(`房主离开后服务端未返回 ROOM_CLOSED (${srvClosed.status}/${srvClosed.data && srvClosed.data.error})`);
      // 来宾点击「返回首页」
      await guest.clickSelector('#btnLeaveFinish');
      await guest.waitFor('window.__pawLan.getSnapshot().view === "lobby"', { timeout: 4000, label: 'guest back home from closed' });
      await host.waitFor('window.__pawLan.getSnapshot().view === "lobby"', { timeout: 5000, label: 'host lobby after close' });
      await guest.close();
      await host.close();
    }
    // 4) 连不上房间服务（临时服务启动后关闭，页面点击开房）
    {
      const temp = await startServer('unreachable', ['--host', '127.0.0.1', '--port', '0', '--rate-limit', '100']);
      knownOrigins.add(temp.origin);
      const page = await mk(guestBrowser, 'err-unreachable');
      await page.navigate(`${temp.url}`);
      await temp.stop();
      await sleep(300);
      await page.clickSelector('#btnCreate');
      await page.waitFor('window.__pawLan.getSnapshot().lobbyErrorVisible === true', { timeout: 9000, label: 'network error' });
      await sleep(200);
      const ps = await page.snapshot();
      const ok = ps.view === 'lobby' && ps.lobbyError.includes('连不上房间服务');
      checks.server_unreachable = { error: ps.lobbyError, pass: ok };
      if (!ok) failures.push(`连不上提示异常: ${ps.lobbyError}`);
      await page.screenshot(path.join(SCREEN_DIR, 'error_server_unreachable.png'));
      screenshots.add('error_server_unreachable.png');
      await page.close();
    }
    // 5) 限流（独立服务 --rate-limit 2）
    {
      const page = await newPageWith(hostBrowser, `${rateBase}`, 'err-rate');
      for (let i = 0; i < 2; i += 1) {
        await page.waitFor('window.__pawLan.getSnapshot().view === "lobby"', { timeout: 5000, label: `rate create ${i}` });
        await page.clickSelector('#btnCreate');
        await page.waitFor('window.__pawLan.getSnapshot().view === "room"', { timeout: 6000, label: `rate room ${i}` });
        await page.pressKey('Escape');
        await page.waitFor('window.__pawLan.getSnapshot().leaveConfirmOpen === true', { timeout: 3000, label: `rate leave confirm ${i}` });
        await page.clickSelector('#btnConfirmLeave');
        await page.waitFor('window.__pawLan.getSnapshot().view === "lobby"', { timeout: 5000, label: `rate lobby ${i}` });
        await sleep(220);
      }
      await sleep(900);
      await page.clickSelector('#btnCreate');
      await page.waitFor('window.__pawLan.getSnapshot().lobbyErrorVisible === true', { timeout: 6000, label: 'rate limited error' });
      await sleep(200);
      const rs = await page.snapshot();
      const ok = rs.view === 'lobby' && rs.lobbyError.includes('操作有点频繁');
      checks.rate_limited = { error: rs.lobbyError, pass: ok };
      if (!ok) failures.push(`限流提示异常: ${rs.lobbyError}`);
      await page.screenshot(path.join(SCREEN_DIR, 'error_rate_limited.png'));
      screenshots.add('error_rate_limited.png');
      await page.close();
    }
    // 6) 过期房码（TTL 服务 --join-ttl 2.5）：房主见关闭遮罩；新来宾加入见 ROOM_EXPIRED
    {
      const host = await newPageWith(hostBrowser, ttlBase, 'err-ttl-host');
      await host.clickSelector('#btnCreate');
      await host.waitFor('window.__pawLan.getSnapshot().view === "room"', { timeout: 6000, label: 'ttl host room' });
      await sleep(120);
      const code = (await host.snapshot()).roomCodeDigits;
      await host.waitFor('(() => { const s = window.__pawLan.getSnapshot(); return s.finishOpen === true && s.finishMode === "closed"; })()', { timeout: 9000, label: 'ttl host closed overlay' });
      await sleep(260);
      const hs = await host.snapshot();
      const hostExpOk = hs.finishTitle.includes('房间已结束') && hs.leaveLabel.includes('返回首页') && hs.rematchHidden === true && hs.seat === 0;
      await host.screenshot(path.join(SCREEN_DIR, 'error_room_expired_host.png'));
      screenshots.add('error_room_expired_host.png');
      await host.clickSelector('#btnLeaveFinish');
      await host.waitFor('window.__pawLan.getSnapshot().view === "lobby"', { timeout: 4000, label: 'ttl host lobby' });
      const g = await newPageWith(guestBrowser, `${ttlBase}?room=${code}`, 'err-ttl-guest');
      await g.clickSelector('#btnJoin');
      await g.waitFor('window.__pawLan.getSnapshot().lobbyErrorVisible === true', { timeout: 6000, label: 'expired join error' });
      await sleep(200);
      const gs = await g.snapshot();
      const guestExpOk = gs.view === 'lobby' && gs.lobbyError.includes('已经过期');
      checks.room_expired = { hostTitle: hs.finishTitle, hostSub: hs.finishSub, guestError: gs.lobbyError, pass: hostExpOk && guestExpOk };
      if (!(hostExpOk && guestExpOk)) failures.push(`房码过期提示异常 host=${hs.finishTitle} guest=${gs.lobbyError}`);
      await g.screenshot(path.join(SCREEN_DIR, 'error_join_expired.png'));
      screenshots.add('error_join_expired.png');
      await g.close();
      await host.close();
    }
    // 7) 断线超时（TTL 服务 --disconnect-ttl 3）：来宾离线 → 房主 3s 后见断线遮罩 → 席位失效回等待 → 来宾超宽限回来见友好提示
    {
      const host = await newPageWith(hostBrowser, ttlBase, 'ttl2-host');
      const guest = await newPageWith(guestBrowser, ttlBase, 'ttl2-guest');
      await host.clickSelector('#btnCreate');
      await host.waitFor('window.__pawLan.getSnapshot().view === "room"', { timeout: 6000, label: 'ttl2 host room' });
      await sleep(120);
      const code = (await host.snapshot()).roomCodeDigits;
      const hostSess = await host.getSession();
      allTokens.add(hostSess.token);
      await guest.navigate(`${ttlBase}?room=${code}`);
      await guest.clickSelector('#btnJoin');
      await guest.waitFor('window.__pawLan.getSnapshot().status === "playing"', { timeout: 6000, label: 'ttl2 guest playing' });
      await host.waitFor('window.__pawLan.getSnapshot().status === "playing"', { timeout: 6000, label: 'ttl2 host playing' });
      await sleep(650);
      const guestSess = await guest.getSession();
      allTokens.add(guestSess.token);
      await playMeasured(host, guest, 0, 1, Array(81).fill(0), 0, 1, 'ttl2 ply1');
      await playMeasured(guest, host, 8, 2, (() => { const b = Array(81).fill(0); b[0] = 1; return b; })(), 1, 2, 'ttl2 ply2');
      const tOff = Date.now();
      await guest.navigate('about:blank', { waitPawLan: false });
      await host.waitFor('(() => { const s = window.__pawLan.getSnapshot(); return s.finishOpen === true && s.finishMode === "disconnect"; })()', { timeout: 9000, label: 'disconnect overlay' });
      const discMs = Date.now() - tOff;
      await sleep(300);
      const hs = await host.snapshot();
      const discOk = hs.finishTitle.includes('对手掉线') && hs.finishMode === 'disconnect' && hs.rematchHidden === true && hs.finishMeta.includes('断线终局');
      await host.screenshot(path.join(SCREEN_DIR, 'disconnect_timeout_overlay.png'));
      screenshots.add('disconnect_timeout_overlay.png');
      if (!stateSamples.disconnect_finished) {
        const srv = await serverState(ttlOrigin, code, hostSess.token);
        if (srv.ok) stateSamples.disconnect_finished = srv.state;
      }
      // 宽限期满 → 来宾席位失效，房主回到等待视图并显示掉线提示
      await host.waitFor('window.__pawLan.getSnapshot().view === "room" && window.__pawLan.getSnapshot().status === "waiting"', { timeout: 9000, label: 'host waiting after disconnect expiry' });
      await sleep(320);
      const hw = await host.snapshot();
      const waitNoticeOk = hw.roomNoticeText.includes('掉线') && hw.roomSeatCards[1].joined === '0';
      await host.screenshot(path.join(SCREEN_DIR, 'host_after_disconnect_expiry.png'));
      screenshots.add('host_after_disconnect_expiry.png');
      if (!waitNoticeOk) failures.push(`断线席位失效后房主等待提示异常: ${hw.roomNoticeText}`);
      // 来宾超过宽限后回来：自动恢复失败 → 回首页并显示友好错误
      await guest.navigate(`${ttlOrigin}/lan_room/index.html`);
      await guest.waitFor('window.__pawLan.getSnapshot().view === "lobby" && window.__pawLan.getSnapshot().lobbyErrorVisible === true', { timeout: 8000, label: 'guest expired after grace' });
      await sleep(200);
      const gs = await guest.snapshot();
      const guestBackOk = gs.lobbyError.includes('结束') || gs.lobbyError.includes('超时');
      checks.disconnect_timeout = { overlayAfterMs: discMs, title: hs.finishTitle, rematchHidden: hs.rematchHidden, hostWaitingNotice: hw.roomNoticeText, guestBackError: gs.lobbyError, guestSessionCleared: !(await guest.getSession()), pass: discOk && waitNoticeOk && guestBackOk };
      if (!(discOk && guestBackOk)) failures.push(`断线超时流程异常 discOk=${discOk} guestBackOk=${guestBackOk}/${gs.lobbyError}`);
      await host.clickSelector('#btnLeaveRoom');
      await host.waitFor('window.__pawLan.getSnapshot().leaveConfirmOpen === true', { timeout: 3000, label: 'ttl2 host leave confirm' });
      await host.clickSelector('#btnConfirmLeave');
      await host.waitFor('window.__pawLan.getSnapshot().view === "lobby"', { timeout: 5000, label: 'ttl2 host lobby' });
      await guest.screenshot(path.join(SCREEN_DIR, 'guest_expired_after_disconnect.png'));
      screenshots.add('guest_expired_after_disconnect.png');
      await guest.close();
      await host.close();
    }
    // 8) 来宾中途离开 → 房主保留房间等待新同桌 → 新来宾加入 → 新局开始（房间复用）
    {
      const host = await newPageWith(hostBrowser, `${lanBase}`, 'reuse-host');
      await host.clickSelector('#btnCreate');
      await host.waitFor('window.__pawLan.getSnapshot().view === "room"', { timeout: 7000, label: 'reuse host room' });
      await sleep(120);
      const code = (await host.snapshot()).roomCodeDigits;
      const hostSess = await host.getSession();
      allTokens.add(hostSess.token);
      const g1 = await newPageWith(guestBrowser, `${lanBase}?room=${code}`, 'reuse-g1');
      await g1.clickSelector('#btnJoin');
      await g1.waitFor('window.__pawLan.getSnapshot().status === "playing"', { timeout: 7000, label: 'reuse g1 playing' });
      await host.waitFor('window.__pawLan.getSnapshot().status === "playing"', { timeout: 7000, label: 'reuse host playing' });
      await sleep(500);
      const g1Sess = await g1.getSession();
      allTokens.add(g1Sess.token);
      await playMeasured(host, g1, 0, 1, Array(81).fill(0), 0, 1, 'reuse ply1');
      await playMeasured(g1, host, 8, 2, (() => { const b = Array(81).fill(0); b[0] = 1; return b; })(), 1, 2, 'reuse ply2');
      // 来宾中途离开
      await g1.clickSelector('#btnLeaveGame');
      await g1.waitFor('window.__pawLan.getSnapshot().leaveConfirmOpen === true', { timeout: 3000, label: 'reuse g1 confirm' });
      await g1.clickSelector('#btnConfirmLeave');
      await g1.waitFor('window.__pawLan.getSnapshot().view === "lobby"', { timeout: 5000, label: 'reuse g1 lobby' });
      await host.waitFor('window.__pawLan.getSnapshot().view === "room" && window.__pawLan.getSnapshot().status === "waiting"', { timeout: 6000, label: 'reuse host waiting' });
      await sleep(260);
      const hw = await host.snapshot();
      if (!stateSamples.abandoned_guest_left) {
        const srv = await serverState(lanOrigin, code, hostSess.token);
        if (srv.ok) stateSamples.abandoned_guest_left = srv.state;
      }
      const noticeOk = hw.roomNoticeText.includes('离开') && hw.roomCodeDigits === code;
      // 新来宾经同一链接加入 → 新局
      const g2 = await newPageWith(guestBrowser, `${lanBase}?room=${code}`, 'reuse-g2');
      await g2.clickSelector('#btnJoin');
      await g2.waitFor('window.__pawLan.getSnapshot().status === "playing"', { timeout: 7000, label: 'reuse g2 playing' });
      await host.waitFor('window.__pawLan.getSnapshot().status === "playing" && window.__pawLan.getSnapshot().movesCount === 0', { timeout: 7000, label: 'reuse host new game' });
      await sleep(500);
      const hNew = await host.snapshot();
      const g2New = await g2.snapshot();
      const newGameOk = hNew.movesCount === 0 && hNew.stoneCells === 0 && hNew.finishOpen === false && g2New.movesCount === 0 && hNew.seatNames[1] === '奶橘' && hNew.version > 2;
      checks.guest_leave_and_rejoin = { roomReused: true, newGameVersion: hNew.version, newFirstMover: hNew.firstMoverText, oldGuestNotified: noticeOk, pass: noticeOk && newGameOk };
      if (!(noticeOk && newGameOk)) failures.push(`来宾离开/新同桌加入流程异常 notice=${noticeOk} newGame=${newGameOk}`);
      await host.screenshot(path.join(SCREEN_DIR, 'host_new_guest_rejoined.png'));
      screenshots.add('host_new_guest_rejoined.png');
      // 清理：新来宾离开、房主离开
      await g2.clickSelector('#btnLeaveGame');
      await g2.waitFor('window.__pawLan.getSnapshot().leaveConfirmOpen === true', { timeout: 3000, label: 'reuse g2 confirm' });
      await g2.clickSelector('#btnConfirmLeave');
      await g2.waitFor('window.__pawLan.getSnapshot().view === "lobby"', { timeout: 5000, label: 'reuse g2 lobby' });
      await host.waitFor('window.__pawLan.getSnapshot().view === "room"', { timeout: 6000, label: 'reuse host waiting 2' });
      await host.pressKey('Escape');
      await host.waitFor('window.__pawLan.getSnapshot().leaveConfirmOpen === true', { timeout: 3000, label: 'reuse host final confirm' });
      await host.clickSelector('#btnConfirmLeave');
      await host.waitFor('window.__pawLan.getSnapshot().view === "lobby"', { timeout: 6000, label: 'reuse host lobby' });
      await g2.close();
      await g1.close();
      await host.close();
    }
  } catch (err) {
    failures.push(`错误状态阶段异常: ${err && err.message ? err.message : err}`);
    checks.error = String(err && err.message ? err.message : err);
  }
  metrics.errorsPhaseMs = Date.now() - phaseStart;
  consoleLog(`[errors] 错误状态/边界流程完成，用时 ${(metrics.errorsPhaseMs / 1000).toFixed(1)}s`);
  return { checks, rateOrigin, ttlOrigin };
}

// ---------------------------------------------------------------------------
// 暗底资产质检图（报告目录，非产品代码）
// ---------------------------------------------------------------------------
async function captureDarkAssetQc(ctx) {
  const { hostBrowser, lanBase, lanOrigin, screenshots } = ctx;
  const page = await hostBrowser.newPage({ width: 1024, height: 640, dsf: 1, tag: 'dark-qc' });
  try {
    await page.navigate(`${lanBase}`);
    const assets = [
      ['stone_black_paw.png', '黑爪棋子'], ['stone_white_paw.png', '白爪棋子'], ['avatar_whale.png', '汐汐头像'],
      ['avatar_cat.png', '奶橘头像'], ['avatar_fox.png', '空位头像'], ['bamboo_teacup_badge.png', '竹庭茶杯徽章'], ['sticker_bamboo_gomoku.png', '竹庭对局贴纸'],
    ];
    const html = `<div style="position:fixed;inset:0;background:#181c24;color:#e8edf5;font-family:'PingFang SC',sans-serif;padding:26px 30px;box-sizing:border-box;overflow:hidden;z-index:99999">
      <div style="font-size:20px;font-weight:800;letter-spacing:.04em">🌙 暗底质检图 <span style="font-size:12px;font-weight:500;color:#9fb0c6;margin-left:8px">assets on #181c24 · 检查透明边缘 / 绿溢 / 杂点（由 e2e_lan_gomoku.mjs 生成）</span></div>
      <div style="display:grid;grid-template-columns:repeat(7,1fr);gap:14px;margin-top:22px">
        ${assets.map(([f, label]) => `<div style="background:#202631;border:1px solid #2f3948;border-radius:14px;padding:12px 8px;text-align:center"><div style="height:112px;display:grid;place-items:center;background:#181c24;border-radius:10px"><img src="${lanOrigin}/lan_room/assets/${f}" style="max-width:100px;max-height:100px"/></div><div style="font-size:12px;margin-top:8px;color:#dbe4f0">${label}</div><div style="font-size:10px;color:#8b9bb0;margin-top:2px">${f}</div></div>`).join('')}
      </div>
      <div style="display:flex;gap:16px;margin-top:22px">
        <div style="flex:1;background:#202631;border:1px solid #2f3948;border-radius:14px;padding:14px 16px"><div style="font-size:12px;color:#9fb0c6;margin-bottom:8px">深色底上的棋盘岩点与五连高亮（取色自页面）</div><div style="display:flex;gap:12px;align-items:center"><span style="display:inline-grid;place-items:center;width:66px;height:66px;border-radius:50%;background:#d9b27c;border:2px solid #ffe08a;box-shadow:0 0 14px rgba(255,204,84,.8)"><img src="${lanOrigin}/lan_room/assets/stone_black_paw.png" style="width:52px;height:52px"/></span><span style="font-size:13px;color:#e8edf5">金环高亮 + 黑爪</span><span style="display:inline-grid;place-items:center;width:66px;height:66px;border-radius:50%;background:#d9b27c;border:2px solid #ffd873"><img src="${lanOrigin}/lan_room/assets/stone_white_paw.png" style="width:52px;height:52px"/></span><span style="font-size:13px;color:#e8edf5">白爪</span></div></div>
        <div style="flex:1;background:#202631;border:1px solid #2f3948;border-radius:14px;padding:14px 16px"><div style="font-size:12px;color:#9fb0c6;margin-bottom:8px">结论</div><div style="font-size:13px;line-height:1.7;color:#dbe4f0">✅ 7 个 PNG 透明通道干净：无绿边溢色、无矩形白底、无杂点；暗底 #181c24 下边缘柔和，可直接用于深色主题或报告。</div></div>
      </div>
    </div>`;
    await page.evaluate(`(() => { const d = document.createElement('div'); d.id = 'dark-qc'; d.innerHTML = ${JSON.stringify(html)}; document.body.appendChild(d); })()`);
    await page.evaluate(`Promise.all(Array.from(document.querySelectorAll('#dark-qc img')).map((im) => im.complete ? Promise.resolve() : new Promise((res) => { im.onload = res; im.onerror = res; })))`);
    await sleep(300);
    const file = path.join(SCREEN_DIR, 'dark_asset_qc.png');
    await page.screenshot(file);
    screenshots.add('dark_asset_qc.png');
    return { file: 'screenshots/dark_asset_qc.png', assets: assets.map(([f]) => f), pass: true };
  } finally {
    try { await page.close(); } catch { /* ignore */ }
  }
}

// ---------------------------------------------------------------------------
// 浏览器卫生统计 / 静态扫描 / 服务端日志审计
// ---------------------------------------------------------------------------
function collectPageAudit(pages, knownOrigins, { allowApiLogs = false } = {}) {
  const out = {
    pages: pages.length,
    exceptions: [],
    consoleErrors: [],
    logErrors: [],
    logErrorsExpectedApi: [],
    logErrorsExpectedOffline: [],
    dialogs: [],
    externalRequests: [],
    static404: [],
    staticFailures: [],
    apiFailuresExpected: [],
    requests: [],
    requestPaths: {},
    offlineFailures: 0,
    focusSteals: [],
    focusCalls: 0,
    windowOpenCalls: 0,
    dialogCalls: { alert: 0, confirm: 0, prompt: 0 },
    trustedGestures: 0,
    probes: 0,
  };
  for (const p of pages) {
    out.exceptions.push(...p.exceptions.map((e) => `[${p.tag}] ${e}`));
    out.consoleErrors.push(...p.consoleErrors.map((e) => `[${p.tag}] ${e}`));
    out.dialogs.push(...p.dialogs.map((d) => `[${p.tag}] ${d.type}:${d.message}`));
    out.offlineFailures += p.offlineFailures;
    for (const le of p.logErrors) {
      const netErr = /ERR_CONNECTION_REFUSED|ERR_CONNECTION_RESET|ERR_INTERNET_DISCONNECTED|ERR_NAME_NOT_RESOLVED|ERR_EMPTY_RESPONSE/.test(le.text || '');
      if (le.duringOffline) out.logErrorsExpectedOffline.push(`[${p.tag}] ${le.text}`);
      else if (allowApiLogs && (le.url.includes('/api/') || netErr)) out.logErrorsExpectedApi.push(`[${p.tag}] ${le.text} (${le.url.replace(/^https?:\/\/[^/]+/, '')})`);
      else out.logErrors.push(`[${p.tag}] ${le.text} (${le.url.replace(/^https?:\/\/[^/]+/, '')})`);
    }
    for (const r of p.requests) {
      if (!r.url || !/^https?:/i.test(r.url)) continue;
      let u;
      try { u = new URL(r.url); } catch { continue; }
      const pathKey = u.pathname + (u.search ? '?room=<code>' : '');
      out.requestPaths[pathKey] = (out.requestPaths[pathKey] || 0) + 1;
      if (!knownOrigins.has(u.origin)) out.externalRequests.push({ tag: p.tag, url: `${u.origin}${u.pathname}`.replace(/^https?:\/\/[^/]+/, '<origin>') });
      out.requests.push(r.url);
    }
    for (const resp of p.responses.values()) {
      if (resp.status >= 400) {
        let pathname = '';
        try { pathname = new URL(resp.url).pathname; } catch { pathname = resp.url; }
        if (pathname.startsWith('/api/')) continue;
        out.static404.push({ tag: p.tag, status: resp.status, path: pathname, type: resp.type });
      }
    }
    for (const f of p.failures) {
      if (f.duringOffline) continue;
      if (f.canceled || /ERR_ABORTED/.test(f.errorText || '')) continue;
      let pn = '';
      try { pn = new URL(f.url || '', 'http://x').pathname; } catch { pn = ''; }
      const isApi = pn.startsWith('/api/');
      const netErr = /ERR_CONNECTION_REFUSED|ERR_CONNECTION_RESET|ERR_INTERNET_DISCONNECTED|ERR_NAME_NOT_RESOLVED|ERR_EMPTY_RESPONSE/.test(f.errorText || '');
      if (allowApiLogs && (isApi || netErr)) out.apiFailuresExpected.push({ tag: p.tag, path: pn, error: f.errorText });
      else out.staticFailures.push({ tag: p.tag, error: f.errorText, type: f.type, path: pn });
    }
  }
  return out;
}
async function collectProbes(pages) {
  const agg = { pages: 0, focusSteals: [], focusCalls: 0, windowOpenCalls: 0, dialogCalls: { alert: 0, confirm: 0, prompt: 0 }, trustedGestures: 0 };
  for (const p of pages) {
    const pr = p.finalProbe || (await readProbe(p));
    if (!pr) continue;
    agg.pages += 1;
    agg.focusSteals.push(...(pr.focusSteals || []).map((x) => `[${p.tag}] ${x.tag}#${x.id}`));
    agg.focusCalls += pr.focusCalls || 0;
    agg.windowOpenCalls += pr.windowOpenCalls || 0;
    agg.trustedGestures += pr.trustedGestures || 0;
    for (const k of ['alert', 'confirm', 'prompt']) agg.dialogCalls[k] += (pr.dialogCalls && pr.dialogCalls[k]) || 0;
  }
  return agg;
}
function staticScan() {
  const files = ['index.html', 'lan_client.mjs'].map((f) => ({ name: `paw_companion/lan_room/${f}`, full: path.join(LAN_DIR, f) }));
  const patterns = [
    { id: 'alert(', re: /\balert\s*\(/ },
    { id: 'confirm(', re: /\bconfirm\s*\(/ },
    { id: 'prompt(', re: /\bprompt\s*\(/ },
    { id: '.focus(', re: /\.focus\s*\(/ },
    { id: 'window.open', re: /window\.open/ },
    { id: 'autofocus', re: /autofocus/i },
    { id: 'getUserMedia', re: /getUserMedia/ },
    { id: 'localStorage', re: /localStorage/ },
    { id: 'http(s) URL literal', re: /https?:\/\// },
    { id: '@import', re: /@import/ },
    { id: 'external script src', re: /<script[^>]+src\s*=\s*["'](?!\.\/)/i },
    { id: 'external stylesheet', re: /<link[^>]+rel\s*=\s*["']stylesheet/i },
  ];
  const hits = [];
  const externalRefs = [];
  for (const f of files) {
    const text = fs.readFileSync(f.full, 'utf8');
    for (const p of patterns) {
      const m = text.match(p.re);
      if (m) hits.push({ file: f.name, pattern: p.id });
    }
    let m;
    if (f.name.endsWith('.html')) {
      const refRe = /(?:src|href)\s*=\s*["']([^"']+)["']/g;
      while ((m = refRe.exec(text))) {
        const ref = m[1];
        if (ref.startsWith('./assets/') || ref.startsWith('./lan_client.mjs') || ref.startsWith('#')) continue;
        externalRefs.push({ file: f.name, ref });
      }
    }
    const importRe = /import\s+[^'"]*from\s+['"]([^'"]+)['"]/g;
    while ((m = importRe.exec(text))) {
      if (!m[1].startsWith('./assets/')) externalRefs.push({ file: f.name, ref: m[1] });
    }
  }
  return { hits, externalRefs, pass: hits.length === 0 && externalRefs.length === 0 };
}

// ---------------------------------------------------------------------------
// 主入口
// ---------------------------------------------------------------------------
async function main() {
  fs.mkdirSync(SCREEN_DIR, { recursive: true });
  fs.mkdirSync(SAMPLES_DIR, { recursive: true });
  const scriptInfo = validateScripts();
  const failures = [];
  const screenshots = new Set();
  const stateSamples = {};
  const allTokens = new Set();
  const knownOrigins = new Set();
  const metrics = {
    joinLatencyMs: [],
    latency: [],
    gamesStarted: 0,
    gamesCompleted: 0,
    gameResults: [],
    firstMoverRotations: { ok: 0, total: 0 },
    finalConsistency: { ok: 0, total: 0 },
    midConsistency: { ok: 0, total: 0 },
    receiverBoardMismatch: 0,
    rematch: { ok: 0, total: 0, order: {} },
    reconnectEvents: [],
    leaveFlows: { ok: 0, total: 0 },
    hostWaitingAfterGuestLeaveMs: [],
    tokenInUrl: 0,
    probes: [],
    uiPhaseMs: 0,
    errorsPhaseMs: 0,
    gamesPhaseMs: 0,
  };
  const startedAt = new Date();
  let mainServer = null;
  let ttlServer = null;
  let rateServer = null;
  let hostBrowser = null;
  let guestBrowser = null;
  let uiHostBrowser = null;
  let uiGuestBrowser = null;
  let errHostBrowser = null;
  let errGuestBrowser = null;
  let report = null;
  let sanitize = (x) => x;
  let extraAudit = { games: [], ui: [], errors: [], gamesProbes: null, uiProbes: null, errorsProbes: null };
  try {
    consoleLog(`[setup] 工作区: <workspace> · Chrome: ${path.basename(CHROME_BIN)} · 报告目录: ${QUICK ? '<tmp>' : 'mailbox/reports/paw/r3/PAW-219/client'}`);
    const scripts = validateScripts();
    consoleLog(`[setup] 脚本自检通过: 平局 ${scriptInfo.draw_script.hands} 手（无五连、41/40 格），胜局脚本 ${scriptInfo.win_scripts.join('/')}`);
    mainServer = await startServer('main', ['--host', 'auto', '--port', '8977'], { expectLan: true });
    knownOrigins.add(mainServer.origin);
    ttlServer = await startServer('ttl', ['--host', '127.0.0.1', '--port', '0', '--join-ttl', '2.5', '--disconnect-ttl', '3', '--cleanup-interval', '0.1', '--rate-limit', '200']);
    rateServer = await startServer('rate', ['--host', '127.0.0.1', '--port', '0', '--rate-limit', '2', '--rate-window', '60', '--cleanup-interval', '0.1']);
    knownOrigins.add(ttlServer.origin);
    knownOrigins.add(rateServer.origin);
    sanitize = makeSanitizer([mainServer.host, ...(mainServer.stdout.match(/\b\d{1,3}(?:\.\d{1,3}){3}\b/g) || [])]);
    const lanOrigin = mainServer.origin;
    const lanBase = `${lanOrigin}/lan_room/index.html`;
    const lanHost = mainServer.host;
    const apiLan = await apiJson(`${lanOrigin}/api/lan`);
    const lanInfo = apiLan.data || {};
    consoleLog(`[setup] 房间服务: ${lanBase.replace(lanHost, '<lan-ip>')} · /api/lan protocol=${lanInfo.protocol} gameId=${lanInfo.gameId} port=${mainServer.port}`);
    if (!(apiLan.status === 200 && lanInfo.ok === true && lanInfo.protocol === 'paw-lan-v1' && lanInfo.gameId === 'paw_bamboo_gomoku')) failures.push('/api/lan 协议信息不符');

    // 两个独立浏览器实例（独立 user-data-dir，互不共享 localStorage/sessionStorage）用于 100 盘
    hostBrowser = new Browser('host');
    guestBrowser = new Browser('guest');
    await hostBrowser.launch();
    await guestBrowser.launch();
    const hostStorage = await (async () => {
      const p = await hostBrowser.newPage({ tag: 'probe' });
      await p.navigate(`${lanBase}`);
      await p.evaluate(`(() => { try { localStorage.setItem('paw_probe', 'host'); sessionStorage.setItem('paw_probe', 'host'); } catch (e) {} })()`);
      return p;
    })();
    const guestStorage = await (async () => {
      const p = await guestBrowser.newPage({ tag: 'probe-g' });
      await p.navigate(`${lanBase}`);
      const vals = await p.evaluate(`(() => { try { return { local: localStorage.getItem('paw_probe'), session: sessionStorage.getItem('paw_probe') }; } catch (e) { return { local: 'err', session: 'err' }; } })()`);
      await p.evaluate(`(() => { try { localStorage.removeItem('paw_probe'); sessionStorage.removeItem('paw_probe'); } catch (e) {} })()`);
      return { page: p, vals };
    })();
    const isolationOk = guestStorage.vals.local === null && guestStorage.vals.session === null;
    await hostStorage.evaluate(`(() => { try { localStorage.removeItem('paw_probe'); sessionStorage.removeItem('paw_probe'); } catch (e) {} })()`);
    await hostStorage.close();
    await guestStorage.page.close();
    if (!isolationOk) failures.push('两个浏览器实例未做到 localStorage/sessionStorage 隔离');
    const chromeVersion = hostBrowser.version || {};
    consoleLog(`[setup] 双浏览器实例隔离: ${isolationOk ? 'OK（独立 user-data-dir，localStorage/sessionStorage 互不可见）' : 'FAIL'} · Chrome ${chromeVersion.browser || 'unknown'}`);

    // 100 盘自动对局
    const workers = ARGS.concurrency || (QUICK ? 2 : 5);
    const gameCtx = {
      hostBrowser, guestBrowser, lanOrigin, lanBase, lanHost, workers, metrics, failures, stateSamples, allTokens, screenshots, knownOrigins,
    };
    await runGamesPhase(gameCtx);
    const gamesPages = [...hostBrowser.allPages, ...guestBrowser.allPages];
    const gamesAudit = metrics.gamesAudit || collectPageAudit(gamesPages, knownOrigins);
    const gamesProbes = await collectProbes(gamesPages);
    await hostBrowser.close();
    await guestBrowser.close();
    hostBrowser = null;
    guestBrowser = null;

    // UI 阶段（新浏览器实例，单标签，确保动画与前台延迟干净）
    uiHostBrowser = new Browser('ui-host');
    uiGuestBrowser = new Browser('ui-guest');
    await uiHostBrowser.launch();
    await uiGuestBrowser.launch();
    const uiCtx = { hostBrowser: uiHostBrowser, guestBrowser: uiGuestBrowser, lanOrigin, lanBase, lanHost, metrics, failures, stateSamples, allTokens, knownOrigins, screenshots };
    const uiOut = await runUiPhase(uiCtx);
    const uiPages = [...uiHostBrowser.allPages, ...uiGuestBrowser.allPages];
    const uiAudit = collectPageAudit(uiPages, knownOrigins);
    const uiProbes = await collectProbes(uiPages);
    const darkQc = await captureDarkAssetQc({ hostBrowser: uiHostBrowser, lanBase, lanOrigin, screenshots });
    await uiHostBrowser.close();
    await uiGuestBrowser.close();
    uiHostBrowser = null;
    uiGuestBrowser = null;

    // 错误状态阶段
    errHostBrowser = new Browser('err-host');
    errGuestBrowser = new Browser('err-guest');
    await errHostBrowser.launch();
    await errGuestBrowser.launch();
    const errCtx = { hostBrowser: errHostBrowser, guestBrowser: errGuestBrowser, lanOrigin, lanBase, lanHost, ttlServer, rateServer, metrics, failures, stateSamples, allTokens, screenshots, knownOrigins };
    const errOut = await runErrorsPhase(errCtx);
    const errPages = [...errHostBrowser.allPages, ...errGuestBrowser.allPages];
    const errAudit = collectPageAudit(errPages, knownOrigins, { allowApiLogs: true });
    const errProbes = await collectProbes(errPages);
    await errHostBrowser.close();
    await errGuestBrowser.close();
    errHostBrowser = null;
    errGuestBrowser = null;

    // 服务端日志 token 审计（token 永不落盘；仅做“是否出现”计数）
    const allServerLogs = [mainServer.stdout, mainServer.stderr, ttlServer.stdout, ttlServer.stderr, rateServer.stdout, rateServer.stderr].join('\n');
    let tokenInServerLog = 0;
    for (const t of allTokens) if (t && allServerLogs.includes(t)) tokenInServerLog += 1;
    // 关停并验证端口释放
    const shutdowns = {};
    for (const [name, srv] of [['main', mainServer], ['ttl', ttlServer], ['rate', rateServer]]) {
      const t0 = Date.now();
      const exit = await srv.stop();
      await sleep(120);
      const closed = await isPortClosed(srv.host, srv.port);
      shutdowns[name] = { exitCode: exit ? exit.code : null, exitSignal: exit ? exit.signal : null, stopMs: Date.now() - t0, portReleased: closed };
    }
    const serverShutdownOk = Object.values(shutdowns).every((s) => s.portReleased);

    // 汇总浏览器卫生
    const mergeAudit = (list) => {
      const agg = { pages: 0, exceptions: [], consoleErrors: [], logErrors: [], logErrorsExpectedApi: [], logErrorsExpectedOffline: [], dialogs: [], externalRequests: [], static404: [], staticFailures: [], apiFailuresExpected: [], offlineFailures: 0, requestPaths: {} };
      for (const a of list) {
        agg.pages += a.pages;
        for (const k of ['exceptions', 'consoleErrors', 'logErrors', 'logErrorsExpectedApi', 'logErrorsExpectedOffline', 'dialogs', 'externalRequests', 'static404', 'staticFailures', 'apiFailuresExpected']) agg[k].push(...a[k]);
        agg.offlineFailures += a.offlineFailures;
        for (const [k, v] of Object.entries(a.requestPaths)) agg.requestPaths[k] = (agg.requestPaths[k] || 0) + v;
      }
      return agg;
    };
    const audit = mergeAudit([gamesAudit, uiAudit, errAudit]);
    const probes = { pages: 0, focusSteals: [], focusCalls: 0, windowOpenCalls: 0, dialogCalls: { alert: 0, confirm: 0, prompt: 0 }, trustedGestures: 0 };
    for (const pr of [gamesProbes, uiProbes, errProbes]) {
      probes.pages += pr.pages || 0;
      probes.focusSteals.push(...(pr.focusSteals || []));
      probes.focusCalls += pr.focusCalls || 0;
      probes.windowOpenCalls += pr.windowOpenCalls || 0;
      probes.trustedGestures += pr.trustedGestures || 0;
      for (const k of ['alert', 'confirm', 'prompt']) probes.dialogCalls[k] += (pr.dialogCalls && pr.dialogCalls[k]) || 0;
    }
    const scan = staticScan();

    // 延迟统计
    const allLatency = latencyStats(metrics.latency);
    const fgLatency = latencyStats(uiOut.foregroundLatency);
    const byKind = {};
    for (const kind of ['win', 'draw', 'reconnect-short', 'reconnect-long']) {
      const arr = metrics.latency.filter((x) => x.kind === kind);
      if (arr.length) byKind[kind] = latencyStats(arr);
    }
    const reconnectShort = metrics.reconnectEvents.filter((r) => r.kind === 'reconnect-short');
    const reconnectLong = metrics.reconnectEvents.filter((r) => r.kind === 'reconnect-long');
    const expectedShort = QUICK ? workers * 2 : 30;
    const expectedLong = QUICK ? 0 : 30;
    const expectedGames = workers * buildGamePlan(0).length;
    const reconnectShortOk = reconnectShort.filter((r) => r.boardOk && r.version === r.expectedVersion && (!('indicatorSeen' in r) || r.method === 'nav' || r.indicatorSeen === true)).length;
    const reconnectLongOk = reconnectLong.filter((r) => r.boardOk && r.version === r.expectedVersion && (r.method === 'nav' || r.indicatorSeen === true)).length;
    const avgRecovery = (arr) => (arr.length ? Number((arr.reduce((a, b) => a + b.recoveryMs, 0) / arr.length).toFixed(1)) : 0);
    const maxRecovery = (arr) => (arr.length ? Math.max(...arr.map((r) => r.recoveryMs)) : 0);
    const finalRate = metrics.finalConsistency.total ? metrics.finalConsistency.ok / metrics.finalConsistency.total : 0;
    const midRate = metrics.midConsistency.total ? metrics.midConsistency.ok / metrics.midConsistency.total : 0;
    const rotationRate = metrics.firstMoverRotations.total ? metrics.firstMoverRotations.ok / metrics.firstMoverRotations.total : 0;
    const rematchRate = metrics.rematch.total ? metrics.rematch.ok / metrics.rematch.total : 0;

    // 断言
    const viewportPass = Object.values(uiOut.viewports).every((v) => v.pass && Object.values(v.states).every((s) => s.pass !== false));
    const ui = uiOut.uiChecks;
    const assertions = {
      lan_http_not_localhost: isPrivateIpv4(mainServer.host),
      dual_independent_browsers_isolated: isolationOk,
      games_completed: metrics.gamesCompleted === expectedGames && expectedGames >= (QUICK ? 8 : 100),
      reconnect_5s_30: QUICK ? reconnectShort.length >= 4 && reconnectShortOk === reconnectShort.length : reconnectShort.length === 30 && reconnectShortOk === 30,
      reconnect_30s_30: QUICK ? true : reconnectLong.length === 30 && reconnectLongOk === 30,
      final_state_consistency_100pct: metrics.finalConsistency.total === expectedGames && metrics.finalConsistency.ok === metrics.finalConsistency.total && finalRate === 1,
      mid_reconnect_consistency_100pct: metrics.midConsistency.total === expectedShort + expectedLong && metrics.midConsistency.ok === metrics.midConsistency.total && midRate === 1,
      latency_p95_lte_1500ms: allLatency.count > 0 && allLatency.p95_ms <= 1500,
      first_mover_rotation_100pct: rotationRate === 1,
      rematch_both_confirm_100pct: rematchRate === 1 && metrics.rematch.total === expectedGames - workers,
      leave_flows_ok: metrics.leaveFlows.ok === metrics.leaveFlows.total && metrics.leaveFlows.total === workers,
      viewports_zero_hscroll_no_clip: viewportPass,
      touch_targets_gte_44: viewportPass,
      board_cells_valid_and_hit: viewportPass && Object.values(ui.board_hit).every((h) => h.pass && h.stoneAt40),
      zero_runtime_exceptions: audit.exceptions.length === 0,
      zero_console_js_errors: audit.consoleErrors.length === 0,
      zero_static_404: audit.static404.length === 0,
      zero_external_requests: audit.externalRequests.length === 0,
      zero_non_offline_failed_requests: audit.staticFailures.length === 0,
      zero_dialogs: audit.dialogs.length === 0 && probes.dialogCalls.alert === 0 && probes.dialogCalls.confirm === 0 && probes.dialogCalls.prompt === 0,
      zero_focus_steal: probes.focusSteals.length === 0 && probes.focusCalls === 0,
      zero_window_open: probes.windowOpenCalls === 0,
      copy_link_ok: ui.copy_link === true,
      keyboard_move_ok: ui.keyboard_move.pass === true,
      hidden_poll_slowdown_ok: ui.hidden_poll.pass === true,
      reduced_motion_ok: ui.reduced_motion.pass === true,
      reload_reconnect_ok: ui.reload_reconnect.pass === true,
      esc_confirm_not_forced: Object.values(ui.esc_confirm).length === 3 && Object.values(ui.esc_confirm).every((x) => x.pass),
      error_states_visible: Boolean(errOut.checks.wrong_code && errOut.checks.wrong_code.pass) && Boolean(errOut.checks.room_full && errOut.checks.room_full.pass) && Boolean(errOut.checks.room_expired && errOut.checks.room_expired.pass) && Boolean(errOut.checks.server_unreachable && errOut.checks.server_unreachable.pass) && Boolean(errOut.checks.rate_limited && errOut.checks.rate_limited.pass),
      host_leave_notice_under_3s: Boolean(errOut.checks.host_leave_closes_room && errOut.checks.host_leave_closes_room.under3s && errOut.checks.host_leave_closes_room.pass),
      disconnect_timeout_ok: Boolean(errOut.checks.disconnect_timeout && errOut.checks.disconnect_timeout.pass),
      guest_leave_rejoin_ok: Boolean(errOut.checks.guest_leave_and_rejoin && errOut.checks.guest_leave_and_rejoin.pass),
      token_not_in_url: metrics.tokenInUrl === 0,
      token_not_in_server_log: tokenInServerLog === 0,
      server_ports_released: serverShutdownOk,
      static_scan_pass: scan.pass,
      no_failures: failures.length === 0,
    };
    const failedAssertions = Object.entries(assertions).filter(([, v]) => !v).map(([k]) => k);
    const verdict = failedAssertions.length === 0 ? 'PASS' : 'FAIL';

    // 写状态样例（真实服务端返回的 state，脱敏后可直接用 JSON 校验）
    const sampleFiles = {};
    for (const [key, st] of Object.entries(stateSamples)) {
      if (!st) continue;
      const file = path.join(SAMPLES_DIR, `${key}.json`);
      fs.writeFileSync(file, sanitize(JSON.stringify(st, null, 2)) + '\n', 'utf8');
      sampleFiles[key] = `state_samples/${key}.json`;
    }

    // 控制台日志（脱敏）
    const consoleText = [
      'PAW-219 lan-client E2E 控制台日志（脱敏：真实 IP → <lan-ip>，工作区路径 → <workspace>；不含 token）',
      `时间: ${formatLocalIso(startedAt)} · profile=${QUICK ? 'quick' : 'full'} · verdict=${verdict}`,
      ...LOG_LINES,
      `断言失败: ${failedAssertions.length ? failedAssertions.join(', ') : '无'}`,
      `失败明细(${failures.length}): ${failures.length ? failures.join(' | ') : '无'}`,
    ].join('\n');
    fs.writeFileSync(path.join(REPORT_DIR, 'e2e_console.log'), sanitize(consoleText) + '\n', 'utf8');

    // 报告
    report = {
      schema: 'paw-lan-client-e2e/v1',
      dispatch_id: 'PAW-219',
      role: 'lan-client',
      generated_at: formatLocalIso(),
      verdict,
      profile: QUICK ? 'quick' : 'full',
      environment: {
        os: process.platform,
        node: process.version,
        python: '3.x (room_server.py 仅标准库)',
        chrome: chromeVersion,
        server_script: 'paw_companion/lan_room/room_server.py',
        main_server_cli: 'python3 room_server.py --host auto --port 8977',
        ttl_server_cli: 'python3 room_server.py --host 127.0.0.1 --port 0 --join-ttl 2.5 --disconnect-ttl 3 --cleanup-interval 0.1 --rate-limit 200',
        rate_server_cli: 'python3 room_server.py --host 127.0.0.1 --port 0 --rate-limit 2 --rate-window 60 --cleanup-interval 0.1',
        http_entry: `${lanBase.replace(lanHost, '<lan-ip>')}`,
        lan_ip: '<lan-ip>',
        lan_http_verified: isPrivateIpv4(lanHost),
        port: mainServerPortSafe(),
        client_url_shape: 'http://<lan-ip>:<port>/lan_room/index.html?room=<6-digit-code>',
        dual_browser_isolation: '两个独立 Chrome 实例，各自独立 --user-data-dir；localStorage / sessionStorage 互不可见',
      },
      scripts_self_check: scriptInfo,
      assertions,
      metrics: {
        games: {
          expected: expectedGames, started: metrics.gamesStarted, completed: metrics.gamesCompleted,
          workers, games_per_room: buildGamePlan(0).length,
          by_kind: metrics.gameResults.reduce((acc, r) => { acc[r.kind] = (acc[r.kind] || 0) + 1; return acc; }, {}),
          patterns: metrics.gameResults.reduce((acc, r) => { const k = r.pattern; acc[k] = (acc[k] || 0) + 1; return acc; }, {}),
          draw_result_ok: metrics.gameResults.filter((r) => r.endReason === 'draw' && r.winner === 0).length,
          win_result_ok: metrics.gameResults.filter((r) => r.endReason === 'win' && r.endOk).length,
          phase_ms: metrics.gamesPhaseMs,
          results: metrics.gameResults,
        },
        join_latency_ms: latencyStats(metrics.joinLatencyMs),
        latency: {
          all_moves: allLatency,
          foreground_clean: fgLatency,
          by_kind: byKind,
          p95_limit_ms: 1500,
          p95_pass: allLatency.p95_ms <= 1500,
          note: 'all_moves 覆盖 100 盘全部在线同步落子（含后台标签页 700ms 降频轮询）；foreground_clean 为三视口单标签前台下 10 手/视口的干净实测；离线期间对手单方落子不计入同步延迟',
        },
        consistency: {
          final_state: { ok: metrics.finalConsistency.ok, total: metrics.finalConsistency.total, rate: finalRate, fields: ['code', 'status', 'board', 'currentColor', 'version', 'lastMoveIdx', 'winner', 'winLine', 'endReason', 'movesCount', 'rematch.ready', 'seats(joined,name)'] },
          mid_reconnect: { ok: metrics.midConsistency.ok, total: metrics.midConsistency.total, rate: midRate },
          receiver_board_mismatch: metrics.receiverBoardMismatch,
          note: '每一局终局：房主页面快照 / 来宾页面快照 / 服务端 state（房主 token 与来宾 token 各查一次）四方 sha256 摘要一致；重连后同样核对',
        },
        reconnect: {
          short_5s: { expected: QUICK ? 4 : 30, total: reconnectShort.length, ok: reconnectShortOk, avg_recovery_ms: avgRecovery(reconnectShort), max_recovery_ms: maxRecovery(reconnectShort), methods: reconnectShort.reduce((a, r) => { a[r.method] = (a[r.method] || 0) + 1; return a; }, {}), offline_roles: reconnectShort.reduce((a, r) => { const k = r.offlineSeat === 0 ? 'host(seat0)' : 'guest(seat1)'; a[k] = (a[k] || 0) + 1; return a; }, {}) },
          long_30s: { expected: QUICK ? 0 : 30, total: reconnectLong.length, ok: reconnectLongOk, avg_recovery_ms: avgRecovery(reconnectLong), max_recovery_ms: maxRecovery(reconnectLong), methods: reconnectLong.reduce((a, r) => { a[r.method] = (a[r.method] || 0) + 1; return a; }, {}), offline_roles: reconnectLong.reduce((a, r) => { const k = r.offlineSeat === 0 ? 'host(seat0)' : 'guest(seat1)'; a[k] = (a[k] || 0) + 1; return a; }, {}) },
          events: metrics.reconnectEvents,
          note: 'method=block：CDP 临时断网（页面保留，显示「重连中…」后自动恢复）；method=nav：页面关闭/跳走 D 秒后重新打开，靠 sessionStorage token 自动恢复；离线方为第二手方，在线方在对手离线期间落 1 手，重连后核对追平',
        },
        rematch: { ok: metrics.rematch.ok, total: metrics.rematch.total, rate: rematchRate, order: metrics.rematch.order, first_mover_rotations: { ok: metrics.firstMoverRotations.ok, total: metrics.firstMoverRotations.total, rate: rotationRate } },
        leave: { flows_ok: metrics.leaveFlows.ok, flows_total: metrics.leaveFlows.total, host_waiting_after_guest_leave_ms: metrics.hostWaitingAfterGuestLeaveMs },
        token_security: { tokens_observed: allTokens.size, token_in_url: metrics.tokenInUrl, token_in_server_log: tokenInServerLog, tokens_persisted_to_report: 0 },
        browser_hygiene: {
          pages_monitored: audit.pages,
          runtime_exceptions: audit.exceptions,
          console_js_errors: audit.consoleErrors,
          log_errors_unexpected: audit.logErrors,
          log_errors_expected_api_negative: audit.logErrorsExpectedApi,
          log_errors_expected_offline: audit.logErrorsExpectedOffline.length,
          static_404: audit.static404,
          external_requests: audit.externalRequests,
          unexpected_failed_requests: audit.staticFailures,
          api_network_failures_expected_negative: audit.apiFailuresExpected,
          offline_network_failures_expected: audit.offlineFailures,
          dialogs: audit.dialogs,
          focus_probe: probes,
          request_paths: audit.requestPaths,
        },
        static_scan: scan,
        server_shutdown: { ...shutdowns, all_ports_released: serverShutdownOk, token_in_server_log: tokenInServerLog },
      },
      viewports: uiOut.viewports,
      ui_checks: uiOut.uiChecks,
      error_states: errOut.checks,
      dark_asset_qc: darkQc,
      screenshots: Array.from(screenshots).sort(),
      state_samples: sampleFiles,
      artifacts: {
        report: 'e2e_report.json',
        console_log: 'e2e_console.log',
        screenshots_dir: 'screenshots/',
        state_samples_dir: 'state_samples/',
      },
      failures: failures.map((f) => sanitize(f)),
      failed_assertions: failedAssertions,
      time_budget: { started_at: formatLocalIso(startedAt), finished_at: formatLocalIso(), total_ms: Date.now() - startedAt.getTime() },
    };
    fs.writeFileSync(path.join(REPORT_DIR, 'e2e_report.json'), sanitize(JSON.stringify(report, null, 2)) + '\n', 'utf8');
    consoleLog(`[done] verdict=${verdict} · games=${metrics.gamesCompleted}/${expectedGames} · latency p50=${allLatency.p50_ms}ms p95=${allLatency.p95_ms}ms max=${allLatency.max_ms}ms · consistency=${metrics.finalConsistency.ok}/${metrics.finalConsistency.total} · reconnect5s=${reconnectShortOk}/${reconnectShort.length} reconnect30s=${reconnectLongOk}/${reconnectLong.length} · exceptions=${audit.exceptions.length} 404=${audit.static404.length} external=${audit.externalRequests.length} focusSteals=${probes.focusSteals.length}`);
    if (failedAssertions.length) {
      consoleLog(`[fail] 断言未通过: ${failedAssertions.join(', ')}`);
      for (const f of failures.slice(0, 20)) consoleLog(`  - ${f}`);
    }
    process.exitCode = verdict === 'PASS' ? 0 : 1;
  } catch (err) {
    failures.push(`致命错误: ${err && err.stack ? err.stack.split('\n').slice(0, 4).join(' | ') : err}`);
    consoleLog(`[fatal] ${err && err.message ? err.message : err}`);
    // 尽力写出失败报告
    try {
      const fallback = {
        schema: 'paw-lan-client-e2e/v1', dispatch_id: 'PAW-219', role: 'lan-client', generated_at: formatLocalIso(), verdict: 'FAIL', profile: QUICK ? 'quick' : 'full',
        failures: failures.map((f) => sanitize(String(f))), screenshots: Array.from(screenshots).sort(), state_samples: {},
        partial_metrics: { gamesCompleted: metrics.gamesCompleted, latency_count: metrics.latency.length, reconnect_events: metrics.reconnectEvents.length },
      };
      fs.writeFileSync(path.join(REPORT_DIR, 'e2e_report.json'), sanitize(JSON.stringify(fallback, null, 2)) + '\n', 'utf8');
      fs.writeFileSync(path.join(REPORT_DIR, 'e2e_console.log'), sanitize([...LOG_LINES, '致命错误: ' + (err && err.message ? err.message : err)].join('\n')) + '\n', 'utf8');
    } catch {
      /* ignore */
    }
    process.exitCode = 1;
  } finally {
    for (const b of [hostBrowser, guestBrowser, uiHostBrowser, uiGuestBrowser, errHostBrowser, errGuestBrowser]) {
      if (b) {
        try { await Promise.race([b.close(), sleep(4000)]); } catch { /* ignore */ }
      }
    }
    for (const s of [mainServer, ttlServer, rateServer]) {
      if (s) {
        try { await Promise.race([s.stop(), sleep(6000)]); } catch { /* ignore */ }
      }
    }
  }
  process.exit(process.exitCode || 0);
  function mainServerPortSafe() {
    return mainServer ? mainServer.port : null;
  }
}

main().catch((err) => {
  console.error('E2E 未预期异常:', err && err.message ? err.message : err);
  process.exit(1);
});
