using System;
using System.Collections;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Reflection;
using System.Runtime.CompilerServices;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using Microsoft.Win32;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

[assembly: AssemblyTitle("喵爪桌伴 Paw Companion")]
[assembly: AssemblyDescription("喵爪桌伴 Windows 10/11 右下角零打扰桌宠与休闲棋牌挂件")]
[assembly: AssemblyProduct("PawCompanion")]
[assembly: AssemblyVersion("1.2.0")]

namespace PawCompanionWin
{
    // =========================================================================
    // 1. Pure Cross-Platform High-DPI Bottom-Right Layout Calculator
    // =========================================================================
    public struct DipRect
    {
        public int X;
        public int Y;
        public int Width;
        public int Height;

        public int Right { get { return X + Width; } }
        public int Bottom { get { return Y + Height; } }

        public DipRect(int x, int y, int w, int h)
        {
            X = x;
            Y = y;
            Width = w;
            Height = h;
        }
    }

    public enum PopoverWindowTier
    {
        CompactIdle = 0,
        StandardPopover = 1,
        WideMahjong = 2
    }

    public static class DpiLayoutCalculator
    {
        public const int CompactWidthDip = 282;
        public const int CompactHeightDip = 298;
        public const int ExpandedWidthDip = 486;
        public const int ExpandedHeightDip = 566;
        public const int WideMahjongWidthDip = 656;
        public const int WideMahjongHeightDip = 586;
        public const int InsetRightDip = 14;
        public const int InsetBottomDip = 12;

        public static int ScaleDip(int dip, int dpi)
        {
            if (dpi <= 0) dpi = 96;
            return (int)Math.Round(dip * (dpi / 96.0));
        }

        public static DipRect ComputeBottomRightBounds(DipRect workingArea, int dpi, PopoverWindowTier tier)
        {
            if (dpi <= 0) dpi = 96;
            int targetWDip;
            int targetHDip;
            if (tier == PopoverWindowTier.WideMahjong)
            {
                targetWDip = WideMahjongWidthDip;
                targetHDip = WideMahjongHeightDip;
            }
            else if (tier == PopoverWindowTier.StandardPopover)
            {
                targetWDip = ExpandedWidthDip;
                targetHDip = ExpandedHeightDip;
            }
            else
            {
                targetWDip = CompactWidthDip;
                targetHDip = CompactHeightDip;
            }

            int insetR = ScaleDip(InsetRightDip, dpi);
            int insetB = ScaleDip(InsetBottomDip, dpi);
            int maxW = Math.Max(160, workingArea.Width - insetR * 2);
            int maxH = Math.Max(180, workingArea.Height - insetB * 2);

            int wPx = Math.Min(ScaleDip(targetWDip, dpi), maxW);
            int hPx = Math.Min(ScaleDip(targetHDip, dpi), maxH);

            int xPx = workingArea.Right - wPx - insetR;
            int yPx = workingArea.Bottom - hPx - insetB;

            if (xPx < workingArea.X) xPx = workingArea.X;
            if (yPx < workingArea.Y) yPx = workingArea.Y;

            return new DipRect(xPx, yPx, wPx, hPx);
        }

        public static DipRect ComputeBottomRightBounds(DipRect workingArea, int dpi, bool expanded)
        {
            return ComputeBottomRightBounds(
                workingArea,
                dpi,
                expanded ? PopoverWindowTier.StandardPopover : PopoverWindowTier.CompactIdle
            );
        }
    }

    // =========================================================================
    // 2. Atomic Native JSON Save Persistence (%LOCALAPPDATA%\PawCompanion\Saves)
    // =========================================================================
    public sealed class PawSaveStore
    {
        private readonly object _sync = new object();
        private readonly string _saveDir;
        private Dictionary<string, string> _cached = new Dictionary<string, string>(StringComparer.Ordinal);

        public string SaveDir { get { return _saveDir; } }
        public string PrimaryPath { get { return Path.Combine(_saveDir, "paw_save_v15.json"); } }
        public string BackupPath { get { return Path.Combine(_saveDir, "paw_save_v15.json.bak"); } }
        public string LastLoadSource { get; private set; }

        public PawSaveStore(string saveDir)
        {
            _saveDir = saveDir;
            LastLoadSource = "uninitialized";
        }

        public static string DefaultSaveDirectory()
        {
            string localAppData = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
            if (string.IsNullOrEmpty(localAppData))
            {
                localAppData = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile), "AppData", "Local");
            }
            return Path.Combine(Path.Combine(localAppData, "PawCompanion"), "Saves");
        }

        private static JavaScriptSerializer CreateSerializer()
        {
            JavaScriptSerializer ser = new JavaScriptSerializer();
            ser.MaxJsonLength = 16 * 1024 * 1024;
            return ser;
        }

        private static Dictionary<string, string> TryParseSaveFile(string path)
        {
            if (!File.Exists(path)) return null;
            try
            {
                string raw = File.ReadAllText(path, Encoding.UTF8);
                if (string.IsNullOrWhiteSpace(raw)) return null;
                JavaScriptSerializer ser = CreateSerializer();
                Dictionary<string, object> root = ser.Deserialize<Dictionary<string, object>>(raw);
                if (root == null) return null;
                object schemaObj;
                if (!root.TryGetValue("schema", out schemaObj) || !string.Equals(schemaObj as string, "PawNativeSave/v1", StringComparison.Ordinal))
                {
                    return null;
                }
                object entriesObj;
                if (!root.TryGetValue("entries", out entriesObj)) return null;
                IDictionary dict = entriesObj as IDictionary;
                if (dict == null) return null;

                Dictionary<string, string> clean = new Dictionary<string, string>(StringComparer.Ordinal);
                foreach (DictionaryEntry de in dict)
                {
                    string k = de.Key as string;
                    string v = de.Value as string;
                    if (!string.IsNullOrEmpty(k) && k.StartsWith("paw_", StringComparison.Ordinal) && v != null)
                    {
                        if (k.StartsWith("paw_companion_v15_slot", StringComparison.Ordinal))
                        {
                            Dictionary<string, object> slotParsed = ser.Deserialize<Dictionary<string, object>>(v);
                            if (slotParsed == null || !slotParsed.ContainsKey("v"))
                            {
                                return null;
                            }
                        }
                        clean[k] = v;
                    }
                }
                return clean;
            }
            catch
            {
                return null;
            }
        }

        public Dictionary<string, string> LoadInitialEntries()
        {
            lock (_sync)
            {
                Directory.CreateDirectory(_saveDir);
                Dictionary<string, string> primary = TryParseSaveFile(PrimaryPath);
                if (primary != null)
                {
                    _cached = new Dictionary<string, string>(primary, StringComparer.Ordinal);
                    LastLoadSource = "primary";
                    return new Dictionary<string, string>(_cached, StringComparer.Ordinal);
                }

                Dictionary<string, string> backup = TryParseSaveFile(BackupPath);
                if (backup != null)
                {
                    _cached = new Dictionary<string, string>(backup, StringComparer.Ordinal);
                    LastLoadSource = "backup_recovered";
                    WriteLocked(_cached);
                    return new Dictionary<string, string>(_cached, StringComparer.Ordinal);
                }

                _cached = new Dictionary<string, string>(StringComparer.Ordinal);
                LastLoadSource = "empty_new";
                return new Dictionary<string, string>(StringComparer.Ordinal);
            }
        }

        public void SaveEntries(IDictionary<string, string> incoming)
        {
            if (incoming == null) return;
            lock (_sync)
            {
                Dictionary<string, string> filtered = new Dictionary<string, string>(StringComparer.Ordinal);
                foreach (KeyValuePair<string, string> kv in incoming)
                {
                    if (!string.IsNullOrEmpty(kv.Key) && kv.Key.StartsWith("paw_", StringComparison.Ordinal) && kv.Value != null)
                    {
                        filtered[kv.Key] = kv.Value;
                    }
                }
                if (filtered.Count == 0 && _cached.Count == 0) return;
                _cached = filtered;
                WriteLocked(_cached);
            }
        }

        public void FlushCached()
        {
            lock (_sync)
            {
                if (_cached.Count > 0)
                {
                    WriteLocked(_cached);
                }
            }
        }

        private void WriteLocked(Dictionary<string, string> entries)
        {
            Directory.CreateDirectory(_saveDir);
            Dictionary<string, object> payload = new Dictionary<string, object>();
            payload["schema"] = "PawNativeSave/v1";
            payload["updatedAt"] = DateTime.UtcNow.ToString("o");
            payload["entries"] = entries;

            JavaScriptSerializer ser = CreateSerializer();
            string json = ser.Serialize(payload);
            byte[] bytes = new UTF8Encoding(false).GetBytes(json);

            string tmpPath = PrimaryPath + ".tmp." + Process.GetCurrentProcess().Id.ToString();
            using (FileStream fs = new FileStream(tmpPath, FileMode.Create, FileAccess.Write, FileShare.None))
            {
                fs.Write(bytes, 0, bytes.Length);
                fs.Flush(true);
            }

            if (TryParseSaveFile(PrimaryPath) != null)
            {
                File.Copy(PrimaryPath, BackupPath, true);
            }

            if (File.Exists(PrimaryPath))
            {
                File.Delete(PrimaryPath);
            }
            File.Move(tmpPath, PrimaryPath);

            if (!File.Exists(BackupPath))
            {
                File.Copy(PrimaryPath, BackupPath, true);
            }
        }

        public string BuildSeedAndBridgeScript()
        {
            Dictionary<string, string> initial = LoadInitialEntries();
            string seedJson = CreateSerializer().Serialize(initial);
            return @"(() => {
  const seed = " + seedJson + @";
  const rawSet = Storage.prototype.setItem;
  const rawRemove = Storage.prototype.removeItem;
  const rawClear = Storage.prototype.clear;
  const postNative = (obj) => {
    try {
      if (window.chrome && window.chrome.webview && typeof window.chrome.webview.postMessage === 'function') {
        window.chrome.webview.postMessage(JSON.stringify(obj));
      }
    } catch (_) {}
  };
  try {
    if (window === window.top && seed && typeof seed === 'object') {
      for (const k of Object.keys(seed)) {
        if (k.indexOf('paw_') === 0 && typeof seed[k] === 'string') {
          rawSet.call(window.localStorage, k, seed[k]);
        }
      }
    }
  } catch (_) {}
  const collectPawSnapshot = () => {
    const out = {};
    try {
      for (let i = 0; i < window.localStorage.length; i++) {
        const k = window.localStorage.key(i);
        if (k && k.indexOf('paw_') === 0) {
          const v = window.localStorage.getItem(k);
          if (typeof v === 'string') out[k] = v;
        }
      }
    } catch (_) {}
    return out;
  };
  const syncSave = () => postNative({ type: 'save', entries: collectPawSnapshot() });
  Storage.prototype.setItem = function(k, v) {
    rawSet.call(this, k, v);
    if (this === window.localStorage && typeof k === 'string' && k.indexOf('paw_') === 0) syncSave();
  };
  Storage.prototype.removeItem = function(k) {
    rawRemove.call(this, k);
    if (this === window.localStorage && typeof k === 'string' && k.indexOf('paw_') === 0) syncSave();
  };
  Storage.prototype.clear = function() {
    rawClear.call(this);
    if (this === window.localStorage) syncSave();
  };
  window.__PAW_FLUSH_NATIVE_SAVE = syncSave;
  window.addEventListener('beforeunload', syncSave);
  window.addEventListener('pagehide', syncSave);

  let lastLayoutKey = '';
  const pushLayout = (force) => {
    if (window !== window.top) return;
    if (typeof window.__PAW_GET_INTERACTIVE_RECTS !== 'function') return;
    const rects = window.__PAW_GET_INTERACTIVE_RECTS() || [];
    const st = typeof window.__PAW_W05_MINI_STATUS === 'function' ? window.__PAW_W05_MINI_STATUS() : {};
    let hasExpandedOverlay = Boolean(st.popoverOpen || st.capsuleOpen);
    for (let i = 0; i < rects.length; i++) {
      if (rects[i] && (rects[i].id === 'desk-mini-popover' || rects[i].id === 'desk-mini-capsule' || rects[i].id === 'desk-focus-microbar' || rects[i].id === 'desk-focus-drawer' || rects[i].id === 'desk-care-drawer' || rects[i].id === 'desk-care-bubble' || rects[i].id === 'desk-garden-helper-drawer' || rects[i].id === 'desk-garden-harvest-card' || rects[i].id === 'desk-todo-drawer' || rects[i].id === 'desk-visitor-arrival-card' || rects[i].id === 'desk-quiet-workstation-drawer' || rects[i].id === 'desk-memory-book-drawer' || rects[i].id === 'desk-patchwork-drawer')) {
        hasExpandedOverlay = true;
      }
    }
    const tierStr = (st.popoverTier === 'wide')
      ? 'wide'
      : (hasExpandedOverlay ? 'compact' : 'closed');
    const payload = {
      type: 'layout',
      tier: tierStr,
      expanded: hasExpandedOverlay,
      popoverOpen: Boolean(st.popoverOpen),
      capsuleOpen: Boolean(st.capsuleOpen),
      charId: st.charId || 'whale',
      sizeTier: st.sizeTier || 'M',
      rects: rects
    };
    const key = JSON.stringify(payload);
    if (!force && key === lastLayoutKey) return;
    lastLayoutKey = key;
    postNative(payload);
  };
  window.__PAW_NATIVE_PUSH_STATE = () => pushLayout(true);
  window.addEventListener('load', () => setTimeout(() => pushLayout(true), 70));
  window.addEventListener('resize', () => {
    setTimeout(() => pushLayout(true), 14);
    setTimeout(() => pushLayout(false), 70);
  });
  window.addEventListener('mouseup', () => setTimeout(() => pushLayout(false), 35), true);
  window.addEventListener('keyup', () => setTimeout(() => pushLayout(false), 35), true);
  document.addEventListener('mouseenter', () => setTimeout(() => pushLayout(false), 25), true);
  document.addEventListener('mouseleave', () => setTimeout(() => pushLayout(false), 25), true);
  setTimeout(() => pushLayout(true), 260);
})();";
        }
    }

    // =========================================================================
    // 3. Zero-Admin Read-Only Loopback Static HTTP Server (Fallback & SelfTest)
    // =========================================================================
    public sealed class PawStaticHttpServer : IDisposable
    {
        public const int DefaultPreferredPort = 18973;

        private readonly string _rootDir;
        private readonly int _preferredPort;
        private readonly object _missingLock = new object();
        private readonly List<string> _missingPaths = new List<string>();
        private TcpListener _listener;
        private volatile bool _running;

        public int Port { get; private set; }
        public bool UsedFallbackPort { get; private set; }

        public List<string> MissingPaths
        {
            get
            {
                lock (_missingLock)
                {
                    return new List<string>(_missingPaths);
                }
            }
        }

        public PawStaticHttpServer(string rootDir, int preferredPort)
        {
            _rootDir = Path.GetFullPath(rootDir);
            _preferredPort = preferredPort;
        }

        public bool Start()
        {
            if (_preferredPort > 0)
            {
                try
                {
                    TcpListener primary = new TcpListener(IPAddress.Loopback, _preferredPort);
                    primary.Start(64);
                    _listener = primary;
                    Port = ((IPEndPoint)_listener.LocalEndpoint).Port;
                    UsedFallbackPort = false;
                }
                catch
                {
                    _listener = null;
                }
            }

            if (_listener == null)
            {
                try
                {
                    TcpListener fallback = new TcpListener(IPAddress.Loopback, 0);
                    fallback.Start(64);
                    _listener = fallback;
                    Port = ((IPEndPoint)_listener.LocalEndpoint).Port;
                    UsedFallbackPort = (_preferredPort > 0);
                }
                catch
                {
                    return false;
                }
            }

            _running = true;
            Thread acceptThread = new Thread(AcceptLoop);
            acceptThread.IsBackground = true;
            acceptThread.Name = "PawLoopbackHttpAccept";
            acceptThread.Start();
            return true;
        }

        public void Stop()
        {
            _running = false;
            try
            {
                if (_listener != null) _listener.Stop();
            }
            catch { }
        }

        public void Dispose()
        {
            Stop();
        }

        private void AcceptLoop()
        {
            while (_running)
            {
                TcpClient client = null;
                try
                {
                    client = _listener.AcceptTcpClient();
                    ThreadPool.QueueUserWorkItem(HandleClient, client);
                }
                catch
                {
                    if (client != null)
                    {
                        try { client.Close(); } catch { }
                    }
                    if (!_running) break;
                }
            }
        }

        private static string GetMimeType(string ext)
        {
            switch ((ext ?? string.Empty).ToLowerInvariant())
            {
                case ".html": return "text/html; charset=utf-8";
                case ".js":
                case ".mjs": return "text/javascript; charset=utf-8";
                case ".css": return "text/css; charset=utf-8";
                case ".json": return "application/json; charset=utf-8";
                case ".png": return "image/png";
                case ".jpg":
                case ".jpeg": return "image/jpeg";
                case ".webp": return "image/webp";
                case ".svg": return "image/svg+xml";
                case ".glb": return "model/gltf-binary";
                case ".ico": return "image/x-icon";
                default: return "application/octet-stream";
            }
        }

        private static void WriteHttpResponse(NetworkStream stream, string status, string contentType, byte[] body, bool headOnly)
        {
            int len = body != null ? body.Length : 0;
            string header = "HTTP/1.1 " + status + "\r\n" +
                            "Content-Type: " + contentType + "\r\n" +
                            "Content-Length: " + len.ToString() + "\r\n" +
                            "Cache-Control: no-store, no-cache, must-revalidate\r\n" +
                            "Access-Control-Allow-Origin: *\r\n" +
                            "Connection: close\r\n\r\n";
            byte[] hBytes = Encoding.ASCII.GetBytes(header);
            stream.Write(hBytes, 0, hBytes.Length);
            if (!headOnly && len > 0)
            {
                stream.Write(body, 0, len);
            }
            stream.Flush();
        }

        private void HandleClient(object state)
        {
            using (TcpClient client = (TcpClient)state)
            {
                try
                {
                    client.ReceiveTimeout = 4000;
                    client.SendTimeout = 8000;
                    using (NetworkStream stream = client.GetStream())
                    {
                        byte[] buf = new byte[8192];
                        int n = stream.Read(buf, 0, buf.Length);
                        if (n <= 0) return;
                        string req = Encoding.UTF8.GetString(buf, 0, n);
                        int lineEnd = req.IndexOf("\r\n", StringComparison.Ordinal);
                        string firstLine = lineEnd >= 0 ? req.Substring(0, lineEnd) : req;
                        string[] parts = firstLine.Split(' ');
                        if (parts.Length < 2) return;

                        string method = parts[0].ToUpperInvariant();
                        bool headOnly = (method == "HEAD");
                        if (method != "GET" && !headOnly)
                        {
                            WriteHttpResponse(stream, "405 Method Not Allowed", "text/plain", Encoding.UTF8.GetBytes("405"), headOnly);
                            return;
                        }

                        string rawTarget = parts[1];
                        int qIdx = rawTarget.IndexOf('?');
                        string pathOnly = qIdx >= 0 ? rawTarget.Substring(0, qIdx) : rawTarget;
                        string decoded = Uri.UnescapeDataString(pathOnly);
                        if (decoded == "/favicon.ico")
                        {
                            WriteHttpResponse(stream, "204 No Content", "text/plain", new byte[0], true);
                            return;
                        }

                        string rel = decoded.TrimStart('/');
                        if (string.IsNullOrEmpty(rel)) rel = "game_c_paw_companion.html";
                        if (rel.Contains(".."))
                        {
                            WriteHttpResponse(stream, "403 Forbidden", "text/plain", Encoding.UTF8.GetBytes("403"), headOnly);
                            return;
                        }

                        string osRel = rel.Replace('/', Path.DirectorySeparatorChar);
                        string fullPath = Path.GetFullPath(Path.Combine(_rootDir, osRel));
                        string rootWithSep = _rootDir.EndsWith(Path.DirectorySeparatorChar.ToString(), StringComparison.Ordinal)
                            ? _rootDir
                            : (_rootDir + Path.DirectorySeparatorChar);
                        if (!fullPath.StartsWith(rootWithSep, StringComparison.Ordinal))
                        {
                            WriteHttpResponse(stream, "403 Forbidden", "text/plain", Encoding.UTF8.GetBytes("403"), headOnly);
                            return;
                        }

                        if (File.Exists(fullPath))
                        {
                            byte[] data = File.ReadAllBytes(fullPath);
                            WriteHttpResponse(stream, "200 OK", GetMimeType(Path.GetExtension(fullPath)), data, headOnly);
                        }
                        else
                        {
                            lock (_missingLock)
                            {
                                if (!_missingPaths.Contains(decoded)) _missingPaths.Add(decoded);
                            }
                            WriteHttpResponse(stream, "404 Not Found", "text/plain", Encoding.UTF8.GetBytes("404"), headOnly);
                        }
                    }
                }
                catch { }
            }
        }
    }

    // =========================================================================
    // 4. Headless CLI Self-Test Runner (Runs under Mono on macOS & .NET on Win!)
    // =========================================================================
    public static class SelfTestRunner
    {
        public static int Run(string baseDir)
        {
            List<string> failures = new List<string>();
            Dictionary<string, object> report = new Dictionary<string, object>();

            // Test A: SaveStore atomic write + primary read + corruption .bak auto-recovery
            string tempSaveDir = Path.Combine(Path.GetTempPath(), "paw_win_selftest_" + Guid.NewGuid().ToString("N"));
            try
            {
                PawSaveStore store1 = new PawSaveStore(tempSaveDir);
                Dictionary<string, string> seed = new Dictionary<string, string>();
                seed["paw_companion_v15_slotA"] = "{\"v\":15,\"coins\":888,\"unlockedStickers\":[\"sticker_paw_forest_reversi\"]}";
                seed["paw_companion_v15_slotB"] = "{\"v\":15,\"coins\":888,\"unlockedStickers\":[\"sticker_paw_forest_reversi\"]}";
                seed["paw_reversi_sticker_v1"] = "1";
                store1.SaveEntries(seed);

                PawSaveStore store2 = new PawSaveStore(tempSaveDir);
                Dictionary<string, string> loadedPrimary = store2.LoadInitialEntries();
                bool primaryOk = store2.LastLoadSource == "primary"
                    && loadedPrimary.ContainsKey("paw_companion_v15_slotA")
                    && loadedPrimary["paw_companion_v15_slotA"].Contains("888")
                    && File.Exists(store2.BackupPath);
                if (!primaryOk) failures.Add("SaveStore primary atomic write/read check failed");

                // Intentionally corrupt primary JSON and verify .bak recovery + auto-heal!
                File.WriteAllText(store2.PrimaryPath, "{corrupt_json_payload!!!", Encoding.UTF8);
                PawSaveStore store3 = new PawSaveStore(tempSaveDir);
                Dictionary<string, string> loadedRecovered = store3.LoadInitialEntries();
                bool backupOk = store3.LastLoadSource == "backup_recovered"
                    && loadedRecovered.ContainsKey("paw_companion_v15_slotA")
                    && loadedRecovered["paw_companion_v15_slotA"].Contains("888");
                if (!backupOk) failures.Add("SaveStore .bak corruption recovery check failed");

                report["save_store"] = new Dictionary<string, object>
                {
                    { "primary_write_read_ok", primaryOk },
                    { "backup_corruption_recovery_ok", backupOk },
                    { "recovered_source", store3.LastLoadSource }
                };
            }
            catch (Exception ex)
            {
                failures.Add("SaveStore exception: " + ex.Message);
            }
            finally
            {
                try { if (Directory.Exists(tempSaveDir)) Directory.Delete(tempSaveDir, true); } catch { }
            }

            // Test B: High-DPI WorkingArea Bottom-Right 3-Tier Bounds (CompactIdle, StandardPopover, WideMahjong) across 100%, 125%, 150%, 200% DPI
            int[] dpis = new int[] { 96, 120, 144, 192 };
            List<Dictionary<string, object>> dpiResults = new List<Dictionary<string, object>>();
            foreach (int dpi in dpis)
            {
                DipRect wa = new DipRect(0, 0, DpiLayoutCalculator.ScaleDip(1536, dpi), DpiLayoutCalculator.ScaleDip(824, dpi));
                DipRect compact = DpiLayoutCalculator.ComputeBottomRightBounds(wa, dpi, PopoverWindowTier.CompactIdle);
                DipRect expanded = DpiLayoutCalculator.ComputeBottomRightBounds(wa, dpi, PopoverWindowTier.StandardPopover);
                DipRect wideMj = DpiLayoutCalculator.ComputeBottomRightBounds(wa, dpi, PopoverWindowTier.WideMahjong);
                int expectedInsetR = DpiLayoutCalculator.ScaleDip(DpiLayoutCalculator.InsetRightDip, dpi);
                int expectedInsetB = DpiLayoutCalculator.ScaleDip(DpiLayoutCalculator.InsetBottomDip, dpi);

                bool inBounds = compact.X >= wa.X && compact.Y >= wa.Y && compact.Right <= wa.Right && compact.Bottom <= wa.Bottom
                    && expanded.X >= wa.X && expanded.Y >= wa.Y && expanded.Right <= wa.Right && expanded.Bottom <= wa.Bottom
                    && wideMj.X >= wa.X && wideMj.Y >= wa.Y && wideMj.Right <= wa.Right && wideMj.Bottom <= wa.Bottom
                    && wideMj.Width > expanded.Width && expanded.Width > compact.Width
                    && (wa.Right - compact.Right) == expectedInsetR
                    && (wa.Bottom - compact.Bottom) == expectedInsetB
                    && compact.Right == expanded.Right && compact.Right == wideMj.Right
                    && compact.Bottom == expanded.Bottom && compact.Bottom == wideMj.Bottom;
                if (!inBounds)
                {
                    failures.Add("3-Tier DPI bounds out-of-range at DPI=" + dpi.ToString());
                }
                dpiResults.Add(new Dictionary<string, object>
                {
                    { "dpi", dpi },
                    { "scale_pct", (int)Math.Round(dpi * 100.0 / 96.0) },
                    { "compact_px", new int[] { compact.X, compact.Y, compact.Width, compact.Height } },
                    { "expanded_px", new int[] { expanded.X, expanded.Y, expanded.Width, expanded.Height } },
                    { "wide_mahjong_px", new int[] { wideMj.X, wideMj.Y, wideMj.Width, wideMj.Height } },
                    { "in_bounds_and_anchored", inBounds }
                });
            }
            report["dpi_matrix"] = dpiResults;

            // Test C: Embedded Loopback Static HTTP Server 200 OK against web/ (or parent fallback during dev build)
            string webRoot = Path.Combine(baseDir, "web");
            if (!File.Exists(Path.Combine(webRoot, "game_c_paw_companion.html")))
            {
                string parentCand = Path.GetFullPath(Path.Combine(baseDir, ".."));
                if (File.Exists(Path.Combine(parentCand, "game_c_paw_companion.html")))
                {
                    webRoot = parentCand;
                }
            }

            string[] probePaths = new string[]
            {
                "/game_c_paw_companion.html",
                "/assistant_nlu.mjs",
                "/trivia_verified.json",
                "/swings_clean/manifest_swings.json",
                "/swings_clean/swing_whale_xmas.png",
                "/swings_clean/swing_cat_halloween.png",
                "/swings_clean/swing_fox_aurora.png",
                "/swings_clean/ground_xmas.png",
                "/minigames/registry.json",
                "/minigames/shared/mahjong/tiles.mjs",
                "/minigames/shared/mahjong/assets/avatar_whale.png",
                "/minigames/shared/mahjong/assets/avatar_cat.png",
                "/minigames/shared/mahjong/assets/avatar_fox.png",
                "/minigames/shared/mahjong/assets/tong_one_sakura_paw.png",
                "/minigames/shared/mahjong/assets/tile_back_peach_paw.png",
                "/minigames/shared/mahjong/assets/kawaii_zhong_bell.png",
                "/minigames/shared/mahjong/assets/kawaii_fa_clover_bell.png",
                "/minigames/shared/mahjong/assets/kawaii_bai_catear_frame.png",
                "/minigames/paw_northeast_hongshi/index.html",
                "/minigames/paw_northeast_hongshi/assets/red_ten_ruby_crown.png",
                "/minigames/paw_sichuan_mahjong/index.html",
                "/minigames/paw_shanxi_koudian/index.html",
                "/minigames/paw_reversi/index.html",
                "/minigames/paw_solitaire/index.html",
                "/minigames/paw_color_cards/index.html",
                "/minigames/paw_shell_post/index.html",
                "/minigames/paw_cloud_hop/index.html",
                "/minigames/paw_garden_tea/index.html"
            };

            if (!File.Exists(Path.Combine(webRoot, "game_c_paw_companion.html")))
            {
                failures.Add("Missing web root game_c_paw_companion.html at " + webRoot);
            }
            else
            {
                using (PawStaticHttpServer srv = new PawStaticHttpServer(webRoot, 0))
                {
                    if (!srv.Start())
                    {
                        failures.Add("Failed to start PawStaticHttpServer on IPAddress.Loopback");
                    }
                    else
                    {
                        List<Dictionary<string, object>> httpChecks = new List<Dictionary<string, object>>();
                        foreach (string relUrl in probePaths)
                        {
                            string fullUrl = "http://" + IPAddress.Loopback.ToString() + ":" + srv.Port.ToString() + relUrl;
                            try
                            {
                                HttpWebRequest req = (HttpWebRequest)WebRequest.Create(fullUrl);
                                req.Method = "GET";
                                req.Timeout = 4000;
                                using (HttpWebResponse resp = (HttpWebResponse)req.GetResponse())
                                using (Stream rs = resp.GetResponseStream())
                                using (MemoryStream ms = new MemoryStream())
                                {
                                    rs.CopyTo(ms);
                                    int code = (int)resp.StatusCode;
                                    long len = ms.Length;
                                    bool ok = (code == 200 && len > 32);
                                    if (!ok) failures.Add("HTTP check failed for " + relUrl + " status=" + code.ToString());
                                    httpChecks.Add(new Dictionary<string, object>
                                    {
                                        { "path", relUrl },
                                        { "status", code },
                                        { "bytes", len }
                                    });
                                }
                            }
                            catch (Exception ex)
                            {
                                failures.Add("HTTP GET exception on " + relUrl + ": " + ex.Message);
                            }
                        }
                        if (srv.MissingPaths.Count != 0)
                        {
                            failures.Add("Unexpected 404 paths recorded: " + string.Join(",", srv.MissingPaths.ToArray()));
                        }
                        report["http_loopback_probe"] = new Dictionary<string, object>
                        {
                            { "web_root", webRoot },
                            { "port", srv.Port },
                            { "endpoints_checked", httpChecks.Count },
                            { "missing_404_count", srv.MissingPaths.Count },
                            { "endpoints", httpChecks }
                        };
                    }
                }
            }

            bool passed = (failures.Count == 0);
            report["passed"] = passed;
            report["failures"] = failures;
            report["verdict"] = passed ? "PASS" : "FAIL";

            JavaScriptSerializer outSer = new JavaScriptSerializer();
            Console.WriteLine(outSer.Serialize(report));
            Console.WriteLine(passed ? "SELF_TEST_VERDICT: PASS" : "SELF_TEST_VERDICT: FAIL");
            return passed ? 0 : 1;
        }
    }

    // =========================================================================
    // 5. Win32 Native Interop (Isolated so Mono --self-test never touches user32)
    // =========================================================================
    internal static class Win32Native
    {
        public const int GWL_EXSTYLE = -20;
        public const int WS_EX_TOPMOST = 0x00000008;
        public const int WS_EX_TRANSPARENT = 0x00000020;
        public const int WS_EX_TOOLWINDOW = 0x00000080;
        public const int WS_EX_LAYERED = 0x00080000;
        public const int WS_EX_NOACTIVATE = 0x08000000;
        public const uint LWA_COLORKEY = 0x00000001;
        public const int VK_LBUTTON = 0x01;
        public const int VK_RBUTTON = 0x02;
        public const int WM_HOTKEY = 0x0312;
        public const uint MOD_ALT = 0x0001;
        public const uint VK_SPACE = 0x20;
        public const int HOTKEY_ID_ASSISTANT = 9001;

        public const byte VK_VOLUME_MUTE = 0xAD;
        public const byte VK_VOLUME_DOWN = 0xAE;
        public const byte VK_VOLUME_UP = 0xAF;
        public const byte VK_MEDIA_NEXT_TRACK = 0xB0;
        public const byte VK_MEDIA_PREV_TRACK = 0xB1;
        public const byte VK_MEDIA_PLAY_PAUSE = 0xB3;
        public const uint KEYEVENTF_KEYUP = 0x0002;

        public static readonly IntPtr HWND_TOPMOST = new IntPtr(-1);
        public const uint SWP_NOACTIVATE = 0x0010;
        public const uint SWP_SHOWWINDOW = 0x0040;
        public const uint SWP_NOOWNERZORDER = 0x0200;

        [DllImport("user32.dll", SetLastError = true)]
        public static extern bool SetWindowPos(IntPtr hWnd, IntPtr hWndInsertAfter, int X, int Y, int cx, int cy, uint uFlags);

        [DllImport("user32.dll", SetLastError = true)]
        public static extern bool RegisterHotKey(IntPtr hWnd, int id, uint fsModifiers, uint vk);

        [DllImport("user32.dll", SetLastError = true)]
        public static extern bool UnregisterHotKey(IntPtr hWnd, int id);

        [DllImport("user32.dll")]
        public static extern bool SetForegroundWindow(IntPtr hWnd);

        [DllImport("user32.dll")]
        public static extern void keybd_event(byte bVk, byte bScan, uint dwFlags, UIntPtr dwExtraInfo);

        public static void TapVirtualKey(byte vk)
        {
            try
            {
                keybd_event(vk, 0, 0, UIntPtr.Zero);
                keybd_event(vk, 0, KEYEVENTF_KEYUP, UIntPtr.Zero);
            }
            catch { }
        }

        [DllImport("user32.dll", EntryPoint = "GetWindowLong", SetLastError = true)]
        private static extern int GetWindowLong32(IntPtr hWnd, int nIndex);

        [DllImport("user32.dll", EntryPoint = "GetWindowLongPtr", SetLastError = true)]
        private static extern IntPtr GetWindowLongPtr64(IntPtr hWnd, int nIndex);

        [DllImport("user32.dll", EntryPoint = "SetWindowLong", SetLastError = true)]
        private static extern int SetWindowLong32(IntPtr hWnd, int nIndex, int dwNewLong);

        [DllImport("user32.dll", EntryPoint = "SetWindowLongPtr", SetLastError = true)]
        private static extern IntPtr SetWindowLongPtr64(IntPtr hWnd, int nIndex, IntPtr dwNewLong);

        [DllImport("user32.dll", SetLastError = true)]
        public static extern bool SetLayeredWindowAttributes(IntPtr hwnd, uint crKey, byte bAlpha, uint dwFlags);

        [DllImport("user32.dll")]
        public static extern short GetAsyncKeyState(int vKey);

        public static uint ColorToWin32ColorRef(Color c)
        {
            return (uint)(c.R | (c.G << 8) | (c.B << 16));
        }

        public static void EnforceColorKeyTransparency(IntPtr hWnd, Color chromaKey)
        {
            if (hWnd == IntPtr.Zero) return;
            long ex = GetWindowExStyle(hWnd);
            if ((ex & WS_EX_LAYERED) == 0)
            {
                long next = ex | WS_EX_LAYERED;
                if (IntPtr.Size == 8) SetWindowLongPtr64(hWnd, GWL_EXSTYLE, new IntPtr(next));
                else SetWindowLong32(hWnd, GWL_EXSTYLE, (int)next);
            }
            SetLayeredWindowAttributes(hWnd, ColorToWin32ColorRef(chromaKey), 255, LWA_COLORKEY);
        }

        public static long GetWindowExStyle(IntPtr hWnd)
        {
            if (IntPtr.Size == 8) return GetWindowLongPtr64(hWnd, GWL_EXSTYLE).ToInt64();
            return GetWindowLong32(hWnd, GWL_EXSTYLE);
        }

        public static void SetWindowClickThrough(IntPtr hWnd, bool clickThrough, Color chromaKey)
        {
            if (hWnd == IntPtr.Zero) return;
            long ex = GetWindowExStyle(hWnd);
            long target = clickThrough
                ? ((ex | WS_EX_LAYERED | WS_EX_TRANSPARENT))
                : ((ex | WS_EX_LAYERED) & ~((long)WS_EX_TRANSPARENT));
            if (target != ex)
            {
                if (IntPtr.Size == 8)
                {
                    SetWindowLongPtr64(hWnd, GWL_EXSTYLE, new IntPtr(target));
                }
                else
                {
                    SetWindowLong32(hWnd, GWL_EXSTYLE, (int)target);
                }
            }
            // Re-assert LWA_COLORKEY so Win32 never drops GDI color-key transparency after GWL_EXSTYLE toggle!
            SetLayeredWindowAttributes(hWnd, ColorToWin32ColorRef(chromaKey), 255, LWA_COLORKEY);
        }

        [DllImport("user32.dll")]
        public static extern uint GetDpiForWindow(IntPtr hwnd);

        [DllImport("user32.dll")]
        public static extern bool SetProcessDpiAwarenessContext(IntPtr dpiFlag);

        [DllImport("shcore.dll")]
        public static extern int SetProcessDpiAwareness(int awareness);

        [DllImport("user32.dll")]
        public static extern bool SetProcessDPIAware();

        public static void TryEnablePerMonitorV2Dpi()
        {
            try
            {
                // DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = (IntPtr)(-4)
                if (SetProcessDpiAwarenessContext(new IntPtr(-4))) return;
            }
            catch { }
            try
            {
                if (SetProcessDpiAwareness(2) == 0) return;
            }
            catch { }
            try
            {
                SetProcessDPIAware();
            }
            catch { }
        }

        public static int GetWindowDpiOrDefault(IntPtr hwnd, Graphics fallbackGraphics)
        {
            try
            {
                if (hwnd != IntPtr.Zero)
                {
                    uint d = GetDpiForWindow(hwnd);
                    if (d >= 72 && d <= 480) return (int)d;
                }
            }
            catch { }
            try
            {
                if (fallbackGraphics != null && fallbackGraphics.DpiX >= 72)
                {
                    return (int)Math.Round(fallbackGraphics.DpiX);
                }
            }
            catch { }
            return 96;
        }
    }

    // =========================================================================
    // 6. Bottom-Right Non-Activating Desktop Pet Form + WebView2 + NotifyIcon
    // =========================================================================
    // =========================================================================
    // 5B. Reflection-Loaded Windows Offline Speech Bridge (System.Speech GAC)
    //     Zero extra DLLs in portable ZIP; cross-compiles cleanly under Mono!
    // =========================================================================
    public sealed class WinOfflineSpeechBridge : IDisposable
    {
        private object _engine;
        private Type _engineType;
        private string[] _wakeWords = new string[] { "你好汐汐", "嘿汐汐", "你好奶橘", "你好雪团" };
        public bool IsListening { get; private set; }

        public Action<string, bool> OnTranscript;
        public Action<bool, string, string> OnStateChanged;

        public void UpdateWakeWords(string[] words)
        {
            if (words != null && words.Length > 0)
            {
                _wakeWords = words;
                if (IsListening)
                {
                    StartListening();
                }
            }
        }

        public void StartListening()
        {
            StopListening(true);
            try
            {
                Assembly speechAsm = Assembly.Load("System.Speech, Version=4.0.0.0, Culture=neutral, PublicKeyToken=31bf3856ad364e35");
                if (speechAsm == null)
                {
                    EmitState(false, "unavailable", "未找到 Windows 内置 System.Speech 组件，可使用 Alt+Space 指令框");
                    return;
                }
                _engineType = speechAsm.GetType("System.Speech.Recognition.SpeechRecognitionEngine", false);
                Type choicesType = speechAsm.GetType("System.Speech.Recognition.Choices", false);
                Type gbType = speechAsm.GetType("System.Speech.Recognition.GrammarBuilder", false);
                Type grammarType = speechAsm.GetType("System.Speech.Recognition.Grammar", false);
                Type asyncModeType = speechAsm.GetType("System.Speech.Recognition.RecognizeMode", false);
                if (_engineType == null || choicesType == null || gbType == null || grammarType == null || asyncModeType == null)
                {
                    EmitState(false, "unavailable", "当前系统语音引擎接口不完整，可直接打字下指令");
                    return;
                }

                // Locate zh-CN installed recognizer
                object zhRecognizerInfo = null;
                MethodInfo installedMethod = _engineType.GetMethod("InstalledRecognizers", BindingFlags.Public | BindingFlags.Static);
                IEnumerable recognizers = installedMethod != null ? (installedMethod.Invoke(null, null) as IEnumerable) : null;
                if (recognizers != null)
                {
                    foreach (object info in recognizers)
                    {
                        PropertyInfo cultProp = info.GetType().GetProperty("Culture");
                        System.Globalization.CultureInfo ci = cultProp != null ? (cultProp.GetValue(info, null) as System.Globalization.CultureInfo) : null;
                        if (ci != null && ci.Name.StartsWith("zh", StringComparison.OrdinalIgnoreCase))
                        {
                            zhRecognizerInfo = info;
                            break;
                        }
                    }
                }
                if (zhRecognizerInfo == null)
                {
                    EmitState(false, "unavailable", "Windows 尚未安装中文离线语音识别包（设置→时间和语言→语音 添加中文），可直接按 Alt+Space 打字发指令");
                    return;
                }

                object eng = Activator.CreateInstance(_engineType, new object[] { zhRecognizerInfo });
                MethodInfo setMic = _engineType.GetMethod("SetInputToDefaultAudioDevice", Type.EmptyTypes);
                setMic.Invoke(eng, null);

                // Build high-recall Chinese wake + desktop shortcut grammar (includes homophones!)
                List<string> wakePool = new List<string>(_wakeWords);
                foreach (string extra in new string[] { "你好汐汐", "你好西西", "你好希希", "嘿汐汐", "嘿西西", "你好奶橘", "你好雪团" })
                {
                    if (!wakePool.Contains(extra)) wakePool.Add(extra);
                }
                string[] cmdPool = new string[]
                {
                    "打开QQ音乐", "帮我打开QQ音乐", "打开网易云音乐", "打开酷狗音乐",
                    "打开微信", "帮我打开微信", "打开飞书", "打开腾讯会议",
                    "打开浏览器", "打开VSCode", "打开代码编辑器", "打开计算器", "打开资源管理器", "打开终端",
                    "下一首歌", "播放下一首歌", "切歌", "上一首歌", "暂停播放", "继续播放", "继续放歌",
                    "开启番茄钟", "定个五分钟倒计时", "定个十分钟倒计时", "定个十五分钟倒计时", "取消倒计时",
                    "来一把东北红十", "打开四川麻将", "玩山西扣点麻将", "切换成奶橘", "切换成雪团", "切换成汐汐"
                };

                List<string> fullPhrases = new List<string>();
                foreach (string w in wakePool)
                {
                    fullPhrases.Add(w);
                    foreach (string c in cmdPool)
                    {
                        fullPhrases.Add(w + c);
                    }
                }
                foreach (string c in cmdPool)
                {
                    fullPhrases.Add(c);
                }

                object choices = Activator.CreateInstance(choicesType, new object[] { fullPhrases.ToArray() });
                object gb = Activator.CreateInstance(gbType);
                PropertyInfo gbCulture = gbType.GetProperty("Culture");
                PropertyInfo riCulture = zhRecognizerInfo.GetType().GetProperty("Culture");
                if (gbCulture != null && riCulture != null)
                {
                    gbCulture.SetValue(gb, riCulture.GetValue(zhRecognizerInfo, null), null);
                }
                gbType.GetMethod("Append", new Type[] { choicesType }).Invoke(gb, new object[] { choices });
                object grammar = Activator.CreateInstance(grammarType, new object[] { gb });
                _engineType.GetMethod("LoadGrammar", new Type[] { grammarType }).Invoke(eng, new object[] { grammar });

                EventInfo recEvt = _engineType.GetEvent("SpeechRecognized");
                if (recEvt != null)
                {
                    MethodInfo handlerMethod = typeof(WinOfflineSpeechBridge).GetMethod("HandleSpeechRecognized", BindingFlags.Instance | BindingFlags.NonPublic);
                    Delegate del = Delegate.CreateDelegate(recEvt.EventHandlerType, this, handlerMethod);
                    recEvt.AddEventHandler(eng, del);
                }

                object multipleMode = Enum.Parse(asyncModeType, "Multiple");
                _engineType.GetMethod("RecognizeAsync", new Type[] { asyncModeType }).Invoke(eng, new object[] { multipleMode });

                _engine = eng;
                IsListening = true;
                EmitState(true, "listening", "Windows 本地离线语音监听中（录音不出本机）");
            }
            catch
            {
                StopListening(true);
                EmitState(false, "unavailable", "未检测到可用麦克风设备，可直接使用 Alt+Space 快捷指令框");
            }
        }

        private void HandleSpeechRecognized(object sender, EventArgs e)
        {
            try
            {
                if (!IsListening || e == null) return;
                PropertyInfo resProp = e.GetType().GetProperty("Result");
                object res = resProp != null ? resProp.GetValue(e, null) : null;
                if (res == null) return;
                PropertyInfo confProp = res.GetType().GetProperty("Confidence");
                float conf = confProp != null ? Convert.ToSingle(confProp.GetValue(res, null)) : 1.0f;
                if (conf < 0.42f) return;
                PropertyInfo txtProp = res.GetType().GetProperty("Text");
                string txt = txtProp != null ? (txtProp.GetValue(res, null) as string) : null;
                if (!string.IsNullOrEmpty(txt) && OnTranscript != null)
                {
                    OnTranscript(txt, true);
                }
            }
            catch { }
        }

        public void StopListening(bool silent)
        {
            IsListening = false;
            if (_engine != null && _engineType != null)
            {
                try
                {
                    MethodInfo cancelMethod = _engineType.GetMethod("RecognizeAsyncCancel", Type.EmptyTypes);
                    if (cancelMethod != null) cancelMethod.Invoke(_engine, null);
                    IDisposable disp = _engine as IDisposable;
                    if (disp != null) disp.Dispose();
                }
                catch { }
            }
            _engine = null;
            if (!silent)
            {
                EmitState(false, "off", "本地语音监听已关闭（可随时重新开启或按 Alt+Space 输入指令）");
            }
        }

        private void EmitState(bool listening, string status, string detail)
        {
            if (OnStateChanged != null) OnStateChanged(listening, status, detail);
        }

        public void Dispose()
        {
            StopListening(true);
        }
    }

    public struct WinHitRect
    {
        public string Id;
        public double X;
        public double Y;
        public double Width;
        public double Height;
    }

    public sealed class PawDesktopForm : Form
    {
        // Exact dark chroma key #010302 verified to have 0 collisions across all 102 game PNG sprites & UI panels
        private static readonly Color DesktopChromaKey = Color.FromArgb(1, 3, 2);

        private readonly string _appDir;
        private readonly string _webDir;
        private readonly PawSaveStore _saveStore;
        private readonly JavaScriptSerializer _json = new JavaScriptSerializer();

        private WebView2 _webView;
        private bool _webViewReady;
        private PawStaticHttpServer _fallbackServer;
        private Process _fallbackBrowserProc;

        private NotifyIcon _trayIcon;
        private ToolStripMenuItem _muteMenuItem;
        private ToolStripMenuItem _voiceMenuItem;
        private ToolStripMenuItem _charWhaleItem;
        private ToolStripMenuItem _charCatItem;
        private ToolStripMenuItem _charFoxItem;
        private System.Windows.Forms.Timer _hitTestTimer;
        private readonly WinOfflineSpeechBridge _speechBridge = new WinOfflineSpeechBridge();
        private bool _hotKeyRegistered;
        private List<WinHitRect> _interactiveRects = new List<WinHitRect>();
        private PopoverWindowTier _currentTier = PopoverWindowTier.CompactIdle;
        private bool _popoverOpen;
        private bool _capsuleOpen;
        private string _currentCharId = "whale";
        private bool _isClickThrough;
        private bool _wasMouseButtonDown;
        private bool _isMuted;
        private bool _allowExit;

        protected override bool ShowWithoutActivation
        {
            get { return true; }
        }

        protected override CreateParams CreateParams
        {
            get
            {
                CreateParams cp = base.CreateParams;
                // Do NOT set WS_EX_LAYERED manually before WinForms OnHandleCreated runs TransparencyKey setup!
                cp.ExStyle |= Win32Native.WS_EX_TOPMOST
                    | Win32Native.WS_EX_TOOLWINDOW
                    | Win32Native.WS_EX_NOACTIVATE;
                return cp;
            }
        }

        protected override void OnHandleCreated(EventArgs e)
        {
            base.OnHandleCreated(e);
            Win32Native.EnforceColorKeyTransparency(Handle, DesktopChromaKey);
        }

        public PawDesktopForm(string appDir, string webDir)
        {
            _appDir = appDir;
            _webDir = webDir;
            _saveStore = new PawSaveStore(PawSaveStore.DefaultSaveDirectory());
            _json.MaxJsonLength = 16 * 1024 * 1024;

            Text = "喵爪桌伴";
            FormBorderStyle = FormBorderStyle.None;
            ShowInTaskbar = false;
            StartPosition = FormStartPosition.Manual;
            TopMost = true;
            BackColor = DesktopChromaKey;
            TransparencyKey = DesktopChromaKey;

            try
            {
                Icon exeIcon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
                if (exeIcon != null) Icon = exeIcon;
            }
            catch { }

            SetupTrayIcon();
            ReanchorBottomRight(PopoverWindowTier.CompactIdle);

            _hitTestTimer = new System.Windows.Forms.Timer();
            _hitTestTimer.Interval = 50;
            _hitTestTimer.Tick += OnHitTestTimerTick;
            _hitTestTimer.Start();

            Microsoft.Win32.SystemEvents.DisplaySettingsChanged += OnDisplaySettingsChanged;
        }

        private void OnDisplaySettingsChanged(object sender, EventArgs e)
        {
            if (!IsDisposed)
            {
                BeginInvoke(new Action(delegate { ReanchorBottomRight(_currentTier); }));
            }
        }

        protected override void OnLoad(EventArgs e)
        {
            base.OnLoad(e);
            ReanchorBottomRight(PopoverWindowTier.CompactIdle);
            SetupSpeechAndGlobalHotKey();
            InitializeWebViewOrFallbackAsync();
        }

        protected override void WndProc(ref Message m)
        {
            if (m.Msg == Win32Native.WM_HOTKEY && m.WParam.ToInt32() == Win32Native.HOTKEY_ID_ASSISTANT)
            {
                OpenAssistantFromTrayOrHotKey();
                return;
            }
            base.WndProc(ref m);
        }

        private int CurrentDpi()
        {
            using (Graphics g = CreateGraphics())
            {
                return Win32Native.GetWindowDpiOrDefault(Handle, g);
            }
        }

        private int _dragOffsetX = 0;
        private int _dragOffsetY = 0;

        private void ReanchorBottomRight(PopoverWindowTier tier)
        {
            _currentTier = tier;
            Rectangle wa = Screen.PrimaryScreen != null
                ? Screen.PrimaryScreen.WorkingArea
                : new Rectangle(0, 0, 1920, 1040);
            int dpi = CurrentDpi();
            double scale = dpi > 0 ? (dpi / 96.0) : 1.0;
            DipRect target = DpiLayoutCalculator.ComputeBottomRightBounds(
                new DipRect(wa.X, wa.Y, wa.Width, wa.Height),
                dpi,
                tier
            );
            if (_dragOffsetX != 0 || _dragOffsetY != 0)
            {
                int minX = wa.Left - target.Width + (int)Math.Round(180 * scale);
                int maxX = wa.Right - (int)Math.Round(48 * scale);
                int minY = wa.Top - target.Height + (int)Math.Round(150 * scale);
                int maxY = wa.Bottom - (int)Math.Round(40 * scale);
                int nx = Math.Min(maxX, Math.Max(minX, target.X + _dragOffsetX));
                int ny = Math.Min(maxY, Math.Max(minY, target.Y + _dragOffsetY));
                target = new DipRect(nx, ny, target.Width, target.Height);
            }

            Rectangle oldBounds = Bounds;
            if (oldBounds.Width > 0 && oldBounds.Height > 0 && (oldBounds.Width != target.Width || oldBounds.Height != target.Height))
            {
                double dxDip = (target.Width - oldBounds.Width) / scale;
                double dyDip = (target.Height - oldBounds.Height) / scale;
                for (int i = 0; i < _interactiveRects.Count; i++)
                {
                    WinHitRect r = _interactiveRects[i];
                    r.X = Math.Max(0.0, r.X + dxDip);
                    r.Y = Math.Max(0.0, r.Y + dyDip);
                    _interactiveRects[i] = r;
                }
            }

            if (IsHandleCreated)
            {
                Win32Native.SetWindowPos(
                    Handle,
                    Win32Native.HWND_TOPMOST,
                    target.X,
                    target.Y,
                    target.Width,
                    target.Height,
                    Win32Native.SWP_NOACTIVATE | Win32Native.SWP_NOOWNERZORDER | (Visible ? Win32Native.SWP_SHOWWINDOW : 0u)
                );
                if (_webViewReady && _webView != null && _webView.CoreWebView2 != null)
                {
                    _webView.CoreWebView2.ExecuteScriptAsync("setTimeout(() => { window.__PAW_NATIVE_PUSH_STATE && window.__PAW_NATIVE_PUSH_STATE(); }, 16);");
                }
            }
            else
            {
                Bounds = new Rectangle(target.X, target.Y, target.Width, target.Height);
            }
        }

        private bool IsCursorOverInteractiveElement(Point screenPt)
        {
            Rectangle b = Bounds;
            if (!b.Contains(screenPt)) return false;
            int dpi = CurrentDpi();
            double scale = dpi > 0 ? (dpi / 96.0) : 1.0;
            double vx = (screenPt.X - b.Left) / scale;
            double vy = (screenPt.Y - b.Top) / scale;
            double pw = b.Width / scale;
            double ph = b.Height / scale;

            // Invariant bottom-right 30x30px 🐾 launcher zone (right:10, bottom:16) + 4px margin — never drops 2nd click!
            if (vx >= (pw - 44.0) && vx <= (pw - 6.0) && vy >= (ph - 50.0) && vy <= (ph - 12.0))
            {
                return true;
            }
            // Fallback before initial DOM rects arrive: keep bottom-right pet area interactive
            if (_interactiveRects.Count == 0)
            {
                return (vx >= (pw - 170.0) && vy >= (ph - 180.0));
            }
            const double pad = 4.0;
            for (int i = 0; i < _interactiveRects.Count; i++)
            {
                WinHitRect r = _interactiveRects[i];
                if (vx >= (r.X - pad) && vx <= (r.X + r.Width + pad) &&
                    vy >= (r.Y - pad) && vy <= (r.Y + r.Height + pad))
                {
                    return true;
                }
            }
            return false;
        }

        private void OnHitTestTimerTick(object sender, EventArgs e)
        {
            if (IsDisposed || !IsHandleCreated || !Visible) return;
            try
            {
                Point pt = Cursor.Position;
                bool overInteractive = IsCursorOverInteractiveElement(pt);
                bool wantClickThrough = !overInteractive;
                if (wantClickThrough != _isClickThrough)
                {
                    _isClickThrough = wantClickThrough;
                    Win32Native.SetWindowClickThrough(Handle, wantClickThrough, DesktopChromaKey);
                }

                bool mouseDown = ((Win32Native.GetAsyncKeyState(Win32Native.VK_LBUTTON) & 0x8000) != 0)
                    || ((Win32Native.GetAsyncKeyState(Win32Native.VK_RBUTTON) & 0x8000) != 0);
                if (mouseDown && !_wasMouseButtonDown && !overInteractive && (_popoverOpen || _capsuleOpen))
                {
                    if (_webViewReady && _webView != null && _webView.CoreWebView2 != null)
                    {
                        _webView.CoreWebView2.ExecuteScriptAsync("window.PET && window.PET.dismissMiniOverlays && window.PET.dismissMiniOverlays();");
                    }
                }
                _wasMouseButtonDown = mouseDown;
            }
            catch { }
        }

        private void SyncCharacterTrayMarks()
        {
            if (_charWhaleItem != null) _charWhaleItem.Checked = (_currentCharId == "whale");
            if (_charCatItem != null) _charCatItem.Checked = (_currentCharId == "cat");
            if (_charFoxItem != null) _charFoxItem.Checked = (_currentCharId == "fox");
        }

        private void SwitchCharacterFromTray(string cid)
        {
            _currentCharId = cid;
            SyncCharacterTrayMarks();
            if (_webViewReady && _webView != null && _webView.CoreWebView2 != null)
            {
                if (!Visible) Show();
                _webView.CoreWebView2.ExecuteScriptAsync("window.PET && window.PET.switchChar && window.PET.switchChar('" + cid + "'); window.__PAW_NATIVE_PUSH_STATE && window.__PAW_NATIVE_PUSH_STATE();");
            }
        }

        private void SetSwingFromTray(string mode)
        {
            if (_webViewReady && _webView != null && _webView.CoreWebView2 != null)
            {
                if (!Visible) Show();
                _webView.CoreWebView2.ExecuteScriptAsync("window.PET && window.PET.setSwingTheme && window.PET.setSwingTheme('" + mode + "'); window.__PAW_NATIVE_PUSH_STATE && window.__PAW_NATIVE_PUSH_STATE();");
            }
        }

        private void ToggleSwingGroundFromTray()
        {
            if (_webViewReady && _webView != null && _webView.CoreWebView2 != null)
            {
                if (!Visible) Show();
                _webView.CoreWebView2.ExecuteScriptAsync("window.PET && window.PET.toggleSwingGround && window.PET.toggleSwingGround(); window.__PAW_NATIVE_PUSH_STATE && window.__PAW_NATIVE_PUSH_STATE();");
            }
        }

        private void SetupTrayIcon()
        {
            ContextMenuStrip menu = new ContextMenuStrip();

            menu.Items.Add("🐾 显示 / 回到右下角", null, delegate { ShowInBottomRight(); });
            menu.Items.Add("🎙️ 唤出汐汐桌面助手 (Alt+Space)", null, delegate { OpenAssistantFromTrayOrHotKey(); });
            _voiceMenuItem = new ToolStripMenuItem("🗣️ 开启本地离线语音唤醒 (“你好汐汐”)");
            _voiceMenuItem.Click += delegate { ToggleOfflineVoiceFromTray(); };
            menu.Items.Add(_voiceMenuItem);
            menu.Items.Add("🙈 隐藏桌宠到托盘", null, delegate { Hide(); });
            menu.Items.Add(new ToolStripSeparator());

            _charWhaleItem = new ToolStripMenuItem("🐳 切换角色：汐汐（小蓝鲸）");
            _charWhaleItem.Checked = true;
            _charWhaleItem.Click += delegate { SwitchCharacterFromTray("whale"); };
            menu.Items.Add(_charWhaleItem);

            _charCatItem = new ToolStripMenuItem("🐱 切换角色：奶橘（小橘猫）");
            _charCatItem.Click += delegate { SwitchCharacterFromTray("cat"); };
            menu.Items.Add(_charCatItem);

            _charFoxItem = new ToolStripMenuItem("🦊 切换角色：雪团（小雪狐）");
            _charFoxItem.Click += delegate { SwitchCharacterFromTray("fox"); };
            menu.Items.Add(_charFoxItem);

            menu.Items.Add(new ToolStripSeparator());
            menu.Items.Add("🎄 桌面装扮：圣诞松枝铃铛秋千（通用）", null, delegate { SetSwingFromTray("xmas"); });
            menu.Items.Add("✨ 桌面装扮：角色本命色系秋千（星海/万圣/极光）", null, delegate { SetSwingFromTray("signature"); });
            menu.Items.Add("🌸 桌面装扮：春日森系花藤秋千（通用）", null, delegate { SetSwingFromTray("floral"); });
            menu.Items.Add("🏝️ 桌面装扮：开/关脚下角落主题小地景", null, delegate { ToggleSwingGroundFromTray(); });
            menu.Items.Add("🐾 桌面装扮：下秋千（恢复日常站立）", null, delegate { SetSwingFromTray("off"); });

            menu.Items.Add(new ToolStripSeparator());
            menu.Items.Add("♥️ 玩《萌爪东北红十·亮牌找朋友》", null, delegate { OpenBoardCardGame("paw_northeast_hongshi", "萌爪东北红十·亮牌找朋友", true); });
            menu.Items.Add("🀄 玩《萌爪川麻·血战血流》", null, delegate { OpenBoardCardGame("paw_sichuan_mahjong", "萌爪川麻·血战血流", true); });
            menu.Items.Add("🀅 玩《晋韵萌爪·山西硬扣点》", null, delegate { OpenBoardCardGame("paw_shanxi_koudian", "晋韵萌爪·山西硬扣点", true); });
            menu.Items.Add("♟️ 玩《萌爪森林·翻转棋》", null, delegate { OpenBoardCardGame("paw_reversi", "萌爪森林·翻转棋", false); });
            menu.Items.Add("🌸 玩《四季花园·花果纸牌接龙》", null, delegate { OpenBoardCardGame("paw_solitaire", "四季花园·花果纸牌接龙", false); });
            menu.Items.Add("🫖 玩《小窝茶会·彩爪接龙牌》", null, delegate { OpenBoardCardGame("paw_color_cards", "小窝茶会·彩爪接龙牌", false); });
            menu.Items.Add("🖥️ 浏览器打开全屏温馨小窝", null, delegate { OpenFullNestInSystemBrowser(); });
            menu.Items.Add(new ToolStripSeparator());

            _muteMenuItem = new ToolStripMenuItem("🔇 静音 / 恢复声音");
            _muteMenuItem.Click += delegate { ToggleMute(); };
            menu.Items.Add(_muteMenuItem);

            menu.Items.Add("✕ 退出喵爪桌伴", null, delegate { ExitCleanly(); });

            _trayIcon = new NotifyIcon();
            _trayIcon.Text = "喵爪桌伴 Paw Companion（右下角桌宠 · 休闲棋牌）";
            _trayIcon.Icon = Icon != null ? Icon : SystemIcons.Application;
            _trayIcon.ContextMenuStrip = menu;
            _trayIcon.Visible = true;
            _trayIcon.DoubleClick += delegate { ShowInBottomRight(); };
        }

        private async void InitializeWebViewOrFallbackAsync()
        {
            try
            {
                string localAppData = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
                string userDataDir = Path.Combine(Path.Combine(localAppData, "PawCompanion"), "WebView2Data");
                Directory.CreateDirectory(userDataDir);

                string fixedRuntime = Path.Combine(_appDir, "WebView2Runtime");
                string browserExecutableFolder = Directory.Exists(fixedRuntime) ? fixedRuntime : null;

                _webView = new WebView2();
                _webView.Dock = DockStyle.Fill;
                _webView.BackColor = DesktopChromaKey;
                // CRITICAL: WebView2 DirectComposition visual MUST use Color.Transparent (alpha=0), NOT opaque DesktopChromaKey!
                // DWM applies LWA_COLORKEY to Form's GDI surface underneath WebView2's alpha=0 DirectComposition visual.
                _webView.DefaultBackgroundColor = Color.Transparent;
                Controls.Add(_webView);

                CoreWebView2EnvironmentOptions envOpts = new CoreWebView2EnvironmentOptions("--disable-gpu", null, null, false, null);
                CoreWebView2Environment env = await CoreWebView2Environment.CreateAsync(browserExecutableFolder, userDataDir, envOpts);
                await _webView.EnsureCoreWebView2Async(env);
                _webView.DefaultBackgroundColor = Color.Transparent;
                Win32Native.EnforceColorKeyTransparency(Handle, DesktopChromaKey);

                CoreWebView2 core = _webView.CoreWebView2;
                core.Settings.AreDefaultContextMenusEnabled = false;
                core.Settings.IsStatusBarEnabled = false;
                core.Settings.IsZoomControlEnabled = false;

                core.WebMessageReceived += OnWebMessageReceived;
                core.NavigationStarting += OnMainFrameNavigationStarting;
                await core.AddScriptToExecuteOnDocumentCreatedAsync(_saveStore.BuildSeedAndBridgeScript());

                // Virtual host mapping -> 0 local TCP port opened = 0 Windows Firewall prompt + fixed Origin!
                core.SetVirtualHostNameToFolderMapping(
                    "app.pawcompanion.local",
                    _webDir,
                    CoreWebView2HostResourceAccessKind.Allow
                );
                _webViewReady = true;
                core.Navigate("https://app.pawcompanion.local/game_c_paw_companion.html?desk=1&transparent=1&build=131");
            }
            catch
            {
                // Graceful fallback for stripped Windows 10 systems without WebView2 Evergreen Runtime
                StartBrowserAppFallback();
            }
        }

        private void OnWebMessageReceived(object sender, CoreWebView2WebMessageReceivedEventArgs e)
        {
            try
            {
                string msgJson = e.TryGetWebMessageAsString();
                if (string.IsNullOrEmpty(msgJson)) return;
                Dictionary<string, object> msg = _json.Deserialize<Dictionary<string, object>>(msgJson);
                if (msg == null) return;

                object typeObj;
                if (!msg.TryGetValue("type", out typeObj)) return;
                string type = typeObj as string;

                if (type == "save")
                {
                    object entriesObj;
                    if (msg.TryGetValue("entries", out entriesObj) && entriesObj is IDictionary)
                    {
                        IDictionary raw = (IDictionary)entriesObj;
                        Dictionary<string, string> clean = new Dictionary<string, string>(StringComparer.Ordinal);
                        foreach (DictionaryEntry de in raw)
                        {
                            string k = de.Key as string;
                            string v = de.Value as string;
                            if (!string.IsNullOrEmpty(k) && v != null) clean[k] = v;
                        }
                        _saveStore.SaveEntries(clean);
                    }
                }
                else if (type == "layout")
                {
                    object popObj;
                    if (msg.TryGetValue("popoverOpen", out popObj) && popObj is bool)
                    {
                        _popoverOpen = (bool)popObj;
                    }
                    object capObj;
                    if (msg.TryGetValue("capsuleOpen", out capObj) && capObj is bool)
                    {
                        _capsuleOpen = (bool)capObj;
                    }
                    object charObj;
                    if (msg.TryGetValue("charId", out charObj) && charObj is string)
                    {
                        _currentCharId = (string)charObj;
                        SyncCharacterTrayMarks();
                    }
                    object rectsObj;
                    if (msg.TryGetValue("rects", out rectsObj) && rectsObj is IList)
                    {
                        IList rawList = (IList)rectsObj;
                        List<WinHitRect> parsed = new List<WinHitRect>();
                        foreach (object item in rawList)
                        {
                            IDictionary rd = item as IDictionary;
                            if (rd == null) continue;
                            double rx = rd.Contains("x") && rd["x"] != null ? Convert.ToDouble(rd["x"]) : 0.0;
                            double ry = rd.Contains("y") && rd["y"] != null ? Convert.ToDouble(rd["y"]) : 0.0;
                            double rw = rd.Contains("width") && rd["width"] != null ? Convert.ToDouble(rd["width"]) : 0.0;
                            double rh = rd.Contains("height") && rd["height"] != null ? Convert.ToDouble(rd["height"]) : 0.0;
                            if (rw > 1.0 && rh > 1.0)
                            {
                                WinHitRect hr = new WinHitRect();
                                hr.Id = rd.Contains("id") && rd["id"] != null ? Convert.ToString(rd["id"]) : "rect";
                                hr.X = rx;
                                hr.Y = ry;
                                hr.Width = rw;
                                hr.Height = rh;
                                parsed.Add(hr);
                            }
                        }
                        _interactiveRects = parsed;
                    }

                    PopoverWindowTier wantTier = PopoverWindowTier.CompactIdle;
                    object tierObj;
                    if (msg.TryGetValue("tier", out tierObj) && tierObj is string)
                    {
                        string ts = (string)tierObj;
                        if (ts == "wide") wantTier = PopoverWindowTier.WideMahjong;
                        else if (ts == "compact") wantTier = PopoverWindowTier.StandardPopover;
                    }
                    else
                    {
                        object expObj;
                        if (msg.TryGetValue("expanded", out expObj) && expObj is bool && (bool)expObj)
                        {
                            wantTier = PopoverWindowTier.StandardPopover;
                        }
                    }
                    if (wantTier != _currentTier)
                    {
                        ReanchorBottomRight(wantTier);
                    }
                }
                else if (type == "quitApp")
                {
                    Application.Exit();
                }
                else if (type == "moveWindowBy")
                {
                    int dpi = CurrentDpi();
                    double sc = dpi > 0 ? (dpi / 96.0) : 1.0;
                    double dx = msg.ContainsKey("dx") && msg["dx"] != null ? Convert.ToDouble(msg["dx"]) : 0.0;
                    double dy = msg.ContainsKey("dy") && msg["dy"] != null ? Convert.ToDouble(msg["dy"]) : 0.0;
                    _dragOffsetX += (int)Math.Round(dx * sc);
                    _dragOffsetY += (int)Math.Round(dy * sc);
                    ReanchorBottomRight(_currentTier);
                }
                else if (type == "resetWindowCorner")
                {
                    _dragOffsetX = 0;
                    _dragOffsetY = 0;
                    ReanchorBottomRight(_currentTier);
                }
                else if (type == "openFullNest")
                {
                    OpenFullNestInSystemBrowser();
                }
                else if (type == "openExternalPath")
                {
                    object pathObj;
                    if (msg.TryGetValue("path", out pathObj) && pathObj is string)
                    {
                        OpenRelativePathInSystemBrowser((string)pathObj);
                    }
                }
                else if (type == "assistantFocusInput")
                {
                    object actObj;
                    if (msg.TryGetValue("active", out actObj) && actObj is bool && (bool)actObj)
                    {
                        Win32Native.SetForegroundWindow(Handle);
                        if (_webView != null) _webView.Focus();
                    }
                }
                else if (type == "assistantSyncWakeWords")
                {
                    _speechBridge.UpdateWakeWords(ExtractStringArray(msg, "wakeWords"));
                }
                else if (type == "assistantSetVoice")
                {
                    _speechBridge.UpdateWakeWords(ExtractStringArray(msg, "wakeWords"));
                    object enObj;
                    bool wantEn = msg.TryGetValue("enabled", out enObj) && enObj is bool && (bool)enObj;
                    if (wantEn) _speechBridge.StartListening();
                    else _speechBridge.StopListening(false);
                }
                else if (type == "assistantExec")
                {
                    ExecuteWhitelistedAssistantAction(msg);
                }
            }
            catch { }
        }

        private void OnMainFrameNavigationStarting(object sender, CoreWebView2NavigationStartingEventArgs e)
        {
            try
            {
                string uri = e.Uri ?? string.Empty;
                if (uri.Length > 0 && uri.IndexOf("game_c_paw_companion.html", StringComparison.OrdinalIgnoreCase) < 0)
                {
                    e.Cancel = true;
                    OpenFullNestInSystemBrowser();
                }
            }
            catch { }
        }

        private void EnsureLoopbackServerStarted()
        {
            if (_fallbackServer == null)
            {
                _fallbackServer = new PawStaticHttpServer(_webDir, PawStaticHttpServer.DefaultPreferredPort);
                _fallbackServer.Start();
            }
        }

        private static string FindEdgeOrChromePath()
        {
            string[] roots = new string[]
            {
                Environment.GetEnvironmentVariable("ProgramFiles(x86)"),
                Environment.GetEnvironmentVariable("ProgramFiles"),
                Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData)
            };
            string[] rels = new string[]
            {
                @"Microsoft\Edge\Application\msedge.exe",
                @"Google\Chrome\Application\chrome.exe"
            };
            foreach (string r in roots)
            {
                if (string.IsNullOrEmpty(r)) continue;
                foreach (string rel in rels)
                {
                    string cand = Path.Combine(r, rel);
                    if (File.Exists(cand)) return cand;
                }
            }
            return null;
        }

        private void StartBrowserAppFallback()
        {
            try
            {
                Hide();
                EnsureLoopbackServerStarted();
                string url = "http://" + IPAddress.Loopback.ToString() + ":" + _fallbackServer.Port.ToString() + "/game_c_paw_companion.html?desk=1";
                string browserExe = FindEdgeOrChromePath();
                if (!string.IsNullOrEmpty(browserExe))
                {
                    string localAppData = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
                    string profileDir = Path.Combine(Path.Combine(localAppData, "PawCompanion"), "BrowserAppProfile");
                    Directory.CreateDirectory(profileDir);

                    Rectangle wa = Screen.PrimaryScreen != null ? Screen.PrimaryScreen.WorkingArea : new Rectangle(0, 0, 1920, 1040);
                    int w = 436;
                    int h = 512;
                    int x = Math.Max(0, wa.Right - w - 16);
                    int y = Math.Max(0, wa.Bottom - h - 16);

                    ProcessStartInfo psi = new ProcessStartInfo();
                    psi.FileName = browserExe;
                    psi.Arguments = "--app=\"" + url + "\" --user-data-dir=\"" + profileDir + "\" --window-size=" + w + "," + h + " --window-position=" + x + "," + y;
                    psi.UseShellExecute = false;
                    _fallbackBrowserProc = Process.Start(psi);
                }
                else
                {
                    Process.Start(url);
                }
            }
            catch { }
        }

        private void ShowInBottomRight()
        {
            if (_webViewReady)
            {
                if (!Visible) Show();
                ReanchorBottomRight(PopoverWindowTier.CompactIdle);
                string cur = (_webView.Source != null) ? _webView.Source.ToString() : string.Empty;
                if (cur.IndexOf("game_c_paw_companion.html", StringComparison.OrdinalIgnoreCase) < 0 || cur.IndexOf("desk=1", StringComparison.OrdinalIgnoreCase) < 0)
                {
                    _webView.CoreWebView2.Navigate("https://app.pawcompanion.local/game_c_paw_companion.html?desk=1&transparent=1&build=131");
                    return;
                }
                _webView.CoreWebView2.ExecuteScriptAsync("window.PET && window.PET.setMiniMode && window.PET.setMiniMode(true); window.__PAW_NATIVE_PUSH_STATE && window.__PAW_NATIVE_PUSH_STATE();");
            }
            else
            {
                StartBrowserAppFallback();
            }
        }

        private void OpenBoardCardGame(string gameId, string title, bool wide)
        {
            string entryOnDisk = Path.Combine(Path.Combine(Path.Combine(_webDir, "minigames"), gameId), "index.html");
            if (_webViewReady)
            {
                if (!Visible) Show();
                if (!File.Exists(entryOnDisk))
                {
                    ReanchorBottomRight(PopoverWindowTier.StandardPopover);
                    _webView.CoreWebView2.ExecuteScriptAsync("window.PET && window.PET.openMiniPopover && window.PET.openMiniPopover('minigames'); window.__PAW_NATIVE_PUSH_STATE && window.__PAW_NATIVE_PUSH_STATE();");
                    return;
                }
                ReanchorBottomRight(wide ? PopoverWindowTier.WideMahjong : PopoverWindowTier.StandardPopover);
                string optArg = wide ? ", { preferredPopoverSize: 'wide' }" : string.Empty;
                string js = "window.PawMiniGameHost && window.PawMiniGameHost.openSandboxGame('" + gameId + "', './minigames/" + gameId + "/index.html', '" + title + "'" + optArg + "); window.__PAW_NATIVE_PUSH_STATE && window.__PAW_NATIVE_PUSH_STATE();";
                _webView.CoreWebView2.ExecuteScriptAsync(js);
            }
            else
            {
                OpenRelativePathInSystemBrowser(File.Exists(entryOnDisk) ? ("minigames/" + gameId + "/index.html") : "game_c_paw_companion.html");
            }
        }

        private void OpenRelativePathInSystemBrowser(string relPath)
        {
            string clean = (relPath ?? string.Empty).Trim().TrimStart('.', '/');
            if (string.IsNullOrEmpty(clean) || clean.Contains("..")) clean = "game_c_paw_companion.html";
            EnsureLoopbackServerStarted();
            string url = "http://" + IPAddress.Loopback.ToString() + ":" + _fallbackServer.Port.ToString() + "/" + clean;
            try
            {
                ProcessStartInfo psi = new ProcessStartInfo();
                psi.FileName = url;
                psi.UseShellExecute = true;
                Process.Start(psi);
            }
            catch { }
        }

        private void OpenFullNestInSystemBrowser()
        {
            OpenRelativePathInSystemBrowser("game_c_paw_companion.html");
        }

        private void ToggleMute()
        {
            _isMuted = !_isMuted;
            _muteMenuItem.Text = _isMuted ? "🔊 恢复声音（当前已静音）" : "🔇 静音 / 恢复声音";
            if (_webViewReady)
            {
                _webView.CoreWebView2.ExecuteScriptAsync("window.PET && window.PET.toggleMute && window.PET.toggleMute();");
            }
        }

        private static string[] ExtractStringArray(Dictionary<string, object> msg, string key)
        {
            object arrObj;
            if (!msg.TryGetValue(key, out arrObj) || !(arrObj is IList)) return new string[0];
            List<string> list = new List<string>();
            foreach (object item in (IList)arrObj)
            {
                string s = item as string;
                if (!string.IsNullOrEmpty(s)) list.Add(s.Trim());
            }
            return list.ToArray();
        }

        private void SetupSpeechAndGlobalHotKey()
        {
            _speechBridge.OnStateChanged = delegate(bool listening, string status, string detail)
            {
                if (IsDisposed) return;
                BeginInvoke(new Action(delegate
                {
                    if (_voiceMenuItem != null)
                    {
                        _voiceMenuItem.Checked = listening;
                        _voiceMenuItem.Text = listening
                            ? "🔇 关闭本地语音唤醒（当前正在监听）"
                            : "🗣️ 开启本地离线语音唤醒 (“你好汐汐”)";
                    }
                    if (_webViewReady && _webView != null && _webView.CoreWebView2 != null)
                    {
                        Dictionary<string, object> st = new Dictionary<string, object>();
                        st["listening"] = listening;
                        st["status"] = status;
                        st["detail"] = detail;
                        string j = _json.Serialize(st);
                        _webView.CoreWebView2.ExecuteScriptAsync("window.__PAW_ON_NATIVE_VOICE_STATE && window.__PAW_ON_NATIVE_VOICE_STATE(" + j + ");");
                    }
                }));
            };

            _speechBridge.OnTranscript = delegate(string text, bool isFinal)
            {
                if (IsDisposed) return;
                BeginInvoke(new Action(delegate
                {
                    if (_webViewReady && _webView != null && _webView.CoreWebView2 != null)
                    {
                        string jTxt = _json.Serialize(text);
                        string fStr = isFinal ? "true" : "false";
                        _webView.CoreWebView2.ExecuteScriptAsync("window.__PAW_ON_NATIVE_SPEECH && window.__PAW_ON_NATIVE_SPEECH(" + jTxt + ", " + fStr + ");");
                    }
                }));
            };

            try
            {
                if (IsHandleCreated)
                {
                    _hotKeyRegistered = Win32Native.RegisterHotKey(Handle, Win32Native.HOTKEY_ID_ASSISTANT, Win32Native.MOD_ALT, Win32Native.VK_SPACE);
                }
            }
            catch { }
        }

        private void OpenAssistantFromTrayOrHotKey()
        {
            if (_webViewReady && _webView != null && _webView.CoreWebView2 != null)
            {
                if (!Visible) Show();
                ReanchorBottomRight(PopoverWindowTier.StandardPopover);
                Win32Native.SetForegroundWindow(Handle);
                _webView.Focus();
                _webView.CoreWebView2.ExecuteScriptAsync("window.__PAW_OPEN_ASSISTANT_HOTKEY && window.__PAW_OPEN_ASSISTANT_HOTKEY();");
            }
            else
            {
                OpenFullNestInSystemBrowser();
            }
        }

        private void ToggleOfflineVoiceFromTray()
        {
            if (_speechBridge.IsListening) _speechBridge.StopListening(false);
            else _speechBridge.StartListening();
        }

        private static string TryResolveWindowsAppPath(string[] appPathExeNames, string[] candidateRelPaths)
        {
            foreach (string exeName in appPathExeNames)
            {
                string subKey = @"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\" + exeName;
                try
                {
                    using (RegistryKey k = Registry.CurrentUser.OpenSubKey(subKey))
                    {
                        string val = k != null ? (k.GetValue(null) as string) : null;
                        if (!string.IsNullOrEmpty(val))
                        {
                            string clean = val.Trim('"');
                            if (File.Exists(clean)) return clean;
                        }
                    }
                }
                catch { }
                try
                {
                    using (RegistryKey k = Registry.LocalMachine.OpenSubKey(subKey))
                    {
                        string val = k != null ? (k.GetValue(null) as string) : null;
                        if (!string.IsNullOrEmpty(val))
                        {
                            string clean = val.Trim('"');
                            if (File.Exists(clean)) return clean;
                        }
                    }
                }
                catch { }
            }

            string[] roots = new string[]
            {
                Environment.GetEnvironmentVariable("ProgramFiles"),
                Environment.GetEnvironmentVariable("ProgramFiles(x86)"),
                Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                Environment.GetEnvironmentVariable("WINDIR")
            };
            foreach (string root in roots)
            {
                if (string.IsNullOrEmpty(root)) continue;
                foreach (string rel in candidateRelPaths)
                {
                    try
                    {
                        string full = Path.Combine(root, rel);
                        if (File.Exists(full)) return full;
                    }
                    catch { }
                }
            }
            return null;
        }

        private static string BuildSafeHttpsSearchUrl(string engine, string rawQuery)
        {
            string q = (rawQuery ?? string.Empty).Trim();
            if (q.Length > 64) q = q.Substring(0, 64);
            if (string.IsNullOrEmpty(q)) return null;
            string enc = Uri.EscapeDataString(q);
            switch (engine)
            {
                case "qq_music": return "https://y.qq.com/n/ryqq/search?w=" + enc;
                case "netease_music": return "https://music.163.com/#/search/m/?s=" + enc;
                case "baidu": return "https://www.baidu.com/s?wd=" + enc;
                case "bilibili": return "https://search.bilibili.com/all?keyword=" + enc;
                case "github": return "https://github.com/search?q=" + enc;
                default: return "https://cn.bing.com/search?q=" + enc;
            }
        }

        private static void OpenSafeTargetDirect(string targetPathOrHttpsUrl)
        {
            ProcessStartInfo psi = new ProcessStartInfo();
            psi.FileName = targetPathOrHttpsUrl;
            psi.UseShellExecute = true;
            Process.Start(psi);
        }

        private void EmitAssistantActionFeedback(bool ok, string mode, string summary, string rawCmd, string appId)
        {
            if (!_webViewReady || _webView == null || _webView.CoreWebView2 == null) return;
            Dictionary<string, object> res = new Dictionary<string, object>();
            res["ok"] = ok;
            res["mode"] = mode;
            res["summary"] = summary;
            res["rawCmd"] = rawCmd;
            res["appId"] = appId;
            string j = _json.Serialize(res);
            _webView.CoreWebView2.ExecuteScriptAsync("window.__PAW_ON_NATIVE_ACTION_RESULT && window.__PAW_ON_NATIVE_ACTION_RESULT(" + j + ");");
        }

        private void ExecuteWhitelistedAssistantAction(Dictionary<string, object> msg)
        {
            string intent = msg.ContainsKey("intent") ? (msg["intent"] as string ?? string.Empty) : string.Empty;
            string appId = msg.ContainsKey("appId") ? (msg["appId"] as string ?? string.Empty) : string.Empty;
            string mediaOp = msg.ContainsKey("mediaOp") ? (msg["mediaOp"] as string ?? string.Empty) : string.Empty;
            string searchEngine = msg.ContainsKey("searchEngine") ? (msg["searchEngine"] as string ?? "bing") : "bing";
            string query = msg.ContainsKey("query") ? (msg["query"] as string ?? string.Empty) : string.Empty;
            string rawCmd = msg.ContainsKey("rawCmd") ? (msg["rawCmd"] as string ?? string.Empty) : string.Empty;

            try
            {
                if (intent == "media_ctrl")
                {
                    if (mediaOp == "play" || mediaOp == "pause")
                    {
                        Win32Native.TapVirtualKey(Win32Native.VK_MEDIA_PLAY_PAUSE);
                        EmitAssistantActionFeedback(true, "media_key", "⏯️ 已为你发送系统播放/暂停键！", rawCmd, "media");
                    }
                    else if (mediaOp == "next")
                    {
                        Win32Native.TapVirtualKey(Win32Native.VK_MEDIA_NEXT_TRACK);
                        EmitAssistantActionFeedback(true, "media_key", "⏭️ 已为你切到下一首歌！", rawCmd, "media");
                    }
                    else if (mediaOp == "prev")
                    {
                        Win32Native.TapVirtualKey(Win32Native.VK_MEDIA_PREV_TRACK);
                        EmitAssistantActionFeedback(true, "media_key", "⏮️ 已为你切回上一首歌！", rawCmd, "media");
                    }
                    else if (mediaOp == "vol_up")
                    {
                        Win32Native.TapVirtualKey(Win32Native.VK_VOLUME_UP);
                        EmitAssistantActionFeedback(true, "media_key", "🔊 已为你调高系统音量～", rawCmd, "media");
                    }
                    else if (mediaOp == "vol_down")
                    {
                        Win32Native.TapVirtualKey(Win32Native.VK_VOLUME_DOWN);
                        EmitAssistantActionFeedback(true, "media_key", "🔉 已为你调低系统音量～", rawCmd, "media");
                    }
                    return;
                }

                if (intent == "web_search")
                {
                    string u = BuildSafeHttpsSearchUrl(searchEngine, query);
                    if (!string.IsNullOrEmpty(u))
                    {
                        OpenSafeTargetDirect(u);
                        EmitAssistantActionFeedback(true, "web_search", "🔎 已在默认浏览器为你搜索「" + query + "」！", rawCmd, searchEngine);
                    }
                    return;
                }

                if (intent == "open_app" || intent == "music_search")
                {
                    if (appId == "finder")
                    {
                        string desk = Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory);
                        OpenSafeTargetDirect(string.IsNullOrEmpty(desk) ? "explorer.exe" : desk);
                        EmitAssistantActionFeedback(true, "native_app", "📂 已为你打开文件资源管理器！", rawCmd, appId);
                        return;
                    }
                    if (appId == "browser")
                    {
                        OpenSafeTargetDirect("https://cn.bing.com");
                        EmitAssistantActionFeedback(true, "native_app", "🌐 已为你打开默认浏览器！", rawCmd, appId);
                        return;
                    }

                    string label = appId;
                    string[] exeNames = new string[0];
                    string[] relPaths = new string[0];
                    string fallbackUrl = null;

                    switch (appId)
                    {
                        case "qq_music":
                            label = "QQ音乐";
                            exeNames = new string[] { "QQMusic.exe" };
                            relPaths = new string[] { @"Tencent\QQMusic\QQMusic.exe" };
                            fallbackUrl = "https://y.qq.com/";
                            break;
                        case "netease_music":
                            label = "网易云音乐";
                            exeNames = new string[] { "cloudmusic.exe" };
                            relPaths = new string[] { @"Netease\CloudMusic\cloudmusic.exe" };
                            fallbackUrl = "https://music.163.com/";
                            break;
                        case "kugou_music":
                            label = "酷狗音乐";
                            exeNames = new string[] { "KuGou.exe" };
                            relPaths = new string[] { @"KuGou\KGMusic\KuGou.exe" };
                            fallbackUrl = "https://www.kugou.com/";
                            break;
                        case "apple_music":
                            label = "Apple Music";
                            fallbackUrl = "https://music.apple.com/";
                            break;
                        case "wechat":
                            label = "微信";
                            exeNames = new string[] { "WeChat.exe", "Weixin.exe" };
                            relPaths = new string[] { @"Tencent\WeChat\WeChat.exe", @"Tencent\Weixin\Weixin.exe" };
                            fallbackUrl = "https://wx.qq.com/";
                            break;
                        case "lark":
                            label = "飞书";
                            exeNames = new string[] { "Feishu.exe", "Lark.exe" };
                            relPaths = new string[] { @"Feishu\Feishu.exe", @"Lark\Lark.exe" };
                            fallbackUrl = "https://www.feishu.cn/";
                            break;
                        case "tencent_meeting":
                            label = "腾讯会议";
                            exeNames = new string[] { "wemeetapp.exe" };
                            relPaths = new string[] { @"Tencent\WeMeet\wemeetapp.exe" };
                            fallbackUrl = "https://meeting.tencent.com/";
                            break;
                        case "vscode":
                            label = "VS Code";
                            exeNames = new string[] { "Code.exe" };
                            relPaths = new string[] { @"Programs\Microsoft VS Code\Code.exe", @"Microsoft VS Code\Code.exe" };
                            fallbackUrl = "https://vscode.dev/";
                            break;
                        case "terminal":
                            label = "终端";
                            exeNames = new string[] { "wt.exe" };
                            relPaths = new string[] { @"System32\WindowsPowerShell\v1.0\powershell.exe" };
                            break;
                        case "calculator":
                            label = "计算器";
                            relPaths = new string[] { @"System32\calc.exe" };
                            break;
                        case "calendar":
                            label = "日历";
                            fallbackUrl = "https://outlook.live.com/calendar/";
                            break;
                        default:
                            EmitAssistantActionFeedback(false, "rejected", "🛡️ 该应用不在安全启动白名单内", rawCmd, appId);
                            return;
                    }

                    string exePath = TryResolveWindowsAppPath(exeNames, relPaths);
                    if (intent == "music_search" && !string.IsNullOrEmpty(query))
                    {
                        if (!string.IsNullOrEmpty(exePath))
                        {
                            try { OpenSafeTargetDirect(exePath); } catch { }
                        }
                        string sUrl = BuildSafeHttpsSearchUrl(appId, query);
                        if (!string.IsNullOrEmpty(sUrl)) OpenSafeTargetDirect(sUrl);
                        EmitAssistantActionFeedback(true, "music_search", "🎵 已为你打开【" + label + "】并搜索「" + query + "」～", rawCmd, appId);
                        return;
                    }

                    if (!string.IsNullOrEmpty(exePath))
                    {
                        OpenSafeTargetDirect(exePath);
                        EmitAssistantActionFeedback(true, "native_app", "🚀 已为你启动本机【" + label + "】客户端！", rawCmd, appId);
                        return;
                    }

                    if (!string.IsNullOrEmpty(fallbackUrl))
                    {
                        OpenSafeTargetDirect(fallbackUrl);
                        EmitAssistantActionFeedback(true, "web_fallback", "🎵 本机未安装【" + label + "】客户端，已自动为你打开官方网页版啦～", rawCmd, appId);
                    }
                    else
                    {
                        EmitAssistantActionFeedback(false, "missing", "💡 本机暂未安装【" + label + "】哦～", rawCmd, appId);
                    }
                }
            }
            catch
            {
                EmitAssistantActionFeedback(false, "error", "⚠️ 启动应用时遇到系统限制，请重试", rawCmd, appId);
            }
        }

        private void ExitCleanly()
        {
            _allowExit = true;
            if (_hotKeyRegistered && IsHandleCreated)
            {
                try { Win32Native.UnregisterHotKey(Handle, Win32Native.HOTKEY_ID_ASSISTANT); } catch { }
                _hotKeyRegistered = false;
            }
            _speechBridge.Dispose();
            if (_hitTestTimer != null)
            {
                _hitTestTimer.Stop();
                _hitTestTimer.Dispose();
                _hitTestTimer = null;
            }
            _saveStore.FlushCached();
            if (_trayIcon != null)
            {
                _trayIcon.Visible = false;
                _trayIcon.Dispose();
                _trayIcon = null;
            }
            if (_fallbackServer != null)
            {
                _fallbackServer.Stop();
                _fallbackServer = null;
            }
            try
            {
                if (_fallbackBrowserProc != null && !_fallbackBrowserProc.HasExited)
                {
                    _fallbackBrowserProc.CloseMainWindow();
                }
            }
            catch { }
            Microsoft.Win32.SystemEvents.DisplaySettingsChanged -= OnDisplaySettingsChanged;
            Application.Exit();
        }

        protected override void OnFormClosing(FormClosingEventArgs e)
        {
            if (!_allowExit && e.CloseReason == CloseReason.UserClosing)
            {
                e.Cancel = true;
                Hide();
                return;
            }
            _saveStore.FlushCached();
            if (_trayIcon != null) _trayIcon.Visible = false;
            if (_fallbackServer != null) _fallbackServer.Stop();
            base.OnFormClosing(e);
        }
    }

    // =========================================================================
    // 7. Entry Point (Headless --self-test First, Then GUI Guards & Single Mutex)
    // =========================================================================
    public static class Program
    {
        [STAThread]
        public static int Main(string[] args)
        {
            string baseDir = AppDomain.CurrentDomain.BaseDirectory;
            if (args != null)
            {
                for (int i = 0; i < args.Length; i++)
                {
                    if (string.Equals(args[i], "--self-test", StringComparison.OrdinalIgnoreCase))
                    {
                        return SelfTestRunner.Run(baseDir);
                    }
                }
            }

            return LaunchWindowsGui(baseDir);
        }

        [MethodImpl(MethodImplOptions.NoInlining)]
        private static int LaunchWindowsGui(string baseDir)
        {
            // "0" = ARGB(0,0,0,0) transparent WebView2 backing + "--disable-gpu" forces GDI compositing so Win32 LWA_COLORKEY punches 100% transparent background!
            Environment.SetEnvironmentVariable("WEBVIEW2_DEFAULT_BACKGROUND_COLOR", "0");
            Environment.SetEnvironmentVariable("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS", "--disable-gpu");
            Win32Native.TryEnablePerMonitorV2Dpi();
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);

            string webDir = Path.Combine(baseDir, "web");
            string entryHtml = Path.Combine(webDir, "game_c_paw_companion.html");
            if (!File.Exists(entryHtml))
            {
                string devParent = Path.GetFullPath(Path.Combine(baseDir, ".."));
                if (File.Exists(Path.Combine(devParent, "game_c_paw_companion.html")))
                {
                    webDir = devParent;
                    entryHtml = Path.Combine(webDir, "game_c_paw_companion.html");
                }
            }
            if (!File.Exists(entryHtml))
            {
                MessageBox.Show(
                    "未找到同目录下的游戏资源文件夹（web\\game_c_paw_companion.html）。\n\n" +
                    "您可能正直接在压缩包预览窗口中双击运行！\n" +
                    "请先将【喵爪桌伴_Windows_免安装绿色版.zip】完整解压到任意文件夹后，再双击「喵爪桌伴.exe」即可正常启动。",
                    "喵爪桌伴 · 请先完整解压后再运行",
                    MessageBoxButtons.OK,
                    MessageBoxIcon.Information
                );
                return 1;
            }

            bool createdNew = false;
            using (Mutex singleMutex = new Mutex(true, @"Local\PawCompanion_DesktopPet_SingleInstance", out createdNew))
            {
                if (!createdNew)
                {
                    return 0;
                }
                Application.Run(new PawDesktopForm(baseDir, webDir));
                GC.KeepAlive(singleMutex);
            }
            return 0;
        }
    }
}
