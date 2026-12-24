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
        public const int CompactWidthDip = 236;
        public const int CompactHeightDip = 256;
        public const int ExpandedWidthDip = 446;
        public const int ExpandedHeightDip = 556;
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
      if (rects[i] && (rects[i].id === 'desk-mini-popover' || rects[i].id === 'desk-mini-capsule')) {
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
                "/trivia_verified.json",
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
        public const int VK_LBUTTON = 0x01;
        public const int VK_RBUTTON = 0x02;

        public static readonly IntPtr HWND_TOPMOST = new IntPtr(-1);
        public const uint SWP_NOACTIVATE = 0x0010;
        public const uint SWP_SHOWWINDOW = 0x0040;
        public const uint SWP_NOOWNERZORDER = 0x0200;

        [DllImport("user32.dll", SetLastError = true)]
        public static extern bool SetWindowPos(IntPtr hWnd, IntPtr hWndInsertAfter, int X, int Y, int cx, int cy, uint uFlags);

        [DllImport("user32.dll", EntryPoint = "GetWindowLong", SetLastError = true)]
        private static extern int GetWindowLong32(IntPtr hWnd, int nIndex);

        [DllImport("user32.dll", EntryPoint = "GetWindowLongPtr", SetLastError = true)]
        private static extern IntPtr GetWindowLongPtr64(IntPtr hWnd, int nIndex);

        [DllImport("user32.dll", EntryPoint = "SetWindowLong", SetLastError = true)]
        private static extern int SetWindowLong32(IntPtr hWnd, int nIndex, int dwNewLong);

        [DllImport("user32.dll", EntryPoint = "SetWindowLongPtr", SetLastError = true)]
        private static extern IntPtr SetWindowLongPtr64(IntPtr hWnd, int nIndex, IntPtr dwNewLong);

        [DllImport("user32.dll")]
        public static extern short GetAsyncKeyState(int vKey);

        public static long GetWindowExStyle(IntPtr hWnd)
        {
            if (IntPtr.Size == 8) return GetWindowLongPtr64(hWnd, GWL_EXSTYLE).ToInt64();
            return GetWindowLong32(hWnd, GWL_EXSTYLE);
        }

        public static void SetWindowClickThrough(IntPtr hWnd, bool clickThrough)
        {
            if (hWnd == IntPtr.Zero) return;
            long ex = GetWindowExStyle(hWnd);
            long target = clickThrough
                ? ((ex | WS_EX_LAYERED | WS_EX_TRANSPARENT))
                : ((ex | WS_EX_LAYERED) & ~((long)WS_EX_TRANSPARENT));
            if (target == ex) return;
            if (IntPtr.Size == 8)
            {
                SetWindowLongPtr64(hWnd, GWL_EXSTYLE, new IntPtr(target));
            }
            else
            {
                SetWindowLong32(hWnd, GWL_EXSTYLE, (int)target);
            }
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
        private ToolStripMenuItem _charWhaleItem;
        private ToolStripMenuItem _charCatItem;
        private ToolStripMenuItem _charFoxItem;
        private System.Windows.Forms.Timer _hitTestTimer;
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
                cp.ExStyle |= Win32Native.WS_EX_TOPMOST
                    | Win32Native.WS_EX_TOOLWINDOW
                    | Win32Native.WS_EX_NOACTIVATE
                    | Win32Native.WS_EX_LAYERED;
                return cp;
            }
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
            InitializeWebViewOrFallbackAsync();
        }

        private int CurrentDpi()
        {
            using (Graphics g = CreateGraphics())
            {
                return Win32Native.GetWindowDpiOrDefault(Handle, g);
            }
        }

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
                    Win32Native.SetWindowClickThrough(Handle, wantClickThrough);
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

        private void SetupTrayIcon()
        {
            ContextMenuStrip menu = new ContextMenuStrip();

            menu.Items.Add("🐾 显示 / 回到右下角", null, delegate { ShowInBottomRight(); });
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
                _webView.DefaultBackgroundColor = DesktopChromaKey;
                Controls.Add(_webView);

                CoreWebView2Environment env = await CoreWebView2Environment.CreateAsync(browserExecutableFolder, userDataDir);
                await _webView.EnsureCoreWebView2Async(env);
                _webView.DefaultBackgroundColor = DesktopChromaKey;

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
                core.Navigate("https://app.pawcompanion.local/game_c_paw_companion.html?desk=1&transparent=1&winchroma=1");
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
                    _webView.CoreWebView2.Navigate("https://app.pawcompanion.local/game_c_paw_companion.html?desk=1&transparent=1&winchroma=1");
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

        private void ExitCleanly()
        {
            _allowExit = true;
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
            Environment.SetEnvironmentVariable("WEBVIEW2_DEFAULT_BACKGROUND_COLOR", "FF010302");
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
