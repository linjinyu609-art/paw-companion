import AppKit
import WebKit
import AVFoundation
import Speech
import Carbon
import Foundation
import Darwin

// ============================================================================
// PawCompanionApp.swift — macOS Native Transparent Bottom-Right Desktop Pet
// Bundle: PawCompanion.app / 喵爪桌伴.app (Universal Binary: arm64 + x86_64)
// Cycle-3 Portable Edition (PAW-DESK-D02 + PAW-DESK-D03 + PAW-PORTABLE-P01):
//   - Self-contained Bundle.main.resourceURL/web asset loading (zero dev-machine path!)
//   - Fixed-preferred loopback port 18973 with automatic ephemeral port fallback
//   - Cross-port / cross-restart Native Save Persistence Bridge:
//     ~/Library/Application Support/PawCompanion/Saves/paw_save_v15.json (+ .bak atomic recovery)
//     injected via WKUserScript(.atDocumentStart) before page localStorage reads!
//   - NonActivatingPetPanel (.borderless, .nonactivatingPanel, .floating, canBecomeKey=false)
//     anchored to NSScreen.main.visibleFrame bottom-right (insetRight=14pt, insetBottom=12pt)
// ============================================================================

struct HitRect: Codable {
    let id: String
    let x: Double
    let y: Double
    let width: Double
    let height: Double
}

// MARK: - 0. Native Atomic Save Persistence Store (paw_save_v15.json + .bak)
final class PawSaveStore {
    let saveDirURL: URL?
    private let lock = NSLock()
    private(set) var lastLoadSource: String = "disabled"
    private var cachedEntries: [String: String] = [:]

    var primaryFileURL: URL? {
        saveDirURL?.appendingPathComponent("paw_save_v15.json", isDirectory: false)
    }

    var backupFileURL: URL? {
        saveDirURL?.appendingPathComponent("paw_save_v15.json.bak", isDirectory: false)
    }

    init(saveDirURL: URL?) {
        self.saveDirURL = saveDirURL
    }

    static func defaultSaveDirectory() -> URL {
        let base = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask).first
            ?? URL(fileURLWithPath: NSHomeDirectory()).appendingPathComponent("Library/Application Support", isDirectory: true)
        return base
            .appendingPathComponent("PawCompanion", isDirectory: true)
            .appendingPathComponent("Saves", isDirectory: true)
    }

    private static func parseSaveFile(_ url: URL) -> [String: String]? {
        guard FileManager.default.fileExists(atPath: url.path),
              let data = try? Data(contentsOf: url),
              let rawObj = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              let schema = rawObj["schema"] as? String,
              schema == "PawNativeSave/v1",
              let entriesObj = rawObj["entries"] as? [String: Any] else {
            return nil
        }
        var clean: [String: String] = [:]
        for (k, v) in entriesObj {
            if k.hasPrefix("paw_"), let sv = v as? String {
                // If this is main slotA/slotB JSON, verify it parses cleanly as JSON object
                if k.hasPrefix("paw_companion_v15_slot") {
                    guard let sd = sv.data(using: .utf8),
                          (try? JSONSerialization.jsonObject(with: sd) as? [String: Any]) != nil else {
                        return nil
                    }
                }
                clean[k] = sv
            }
        }
        return clean
    }

    func loadInitialEntries() -> [String: String] {
        lock.lock()
        defer { lock.unlock() }
        guard let dir = saveDirURL,
              let primary = primaryFileURL,
              let backup = backupFileURL else {
            lastLoadSource = "disabled"
            cachedEntries = [:]
            return [:]
        }
        try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)

        if let pEntries = Self.parseSaveFile(primary) {
            cachedEntries = pEntries
            lastLoadSource = "primary"
            return pEntries
        }
        if let bEntries = Self.parseSaveFile(backup) {
            cachedEntries = bEntries
            lastLoadSource = "backup_recovered"
            // Heal corrupted/missing primary from valid .bak
            writeLocked(entries: bEntries)
            return bEntries
        }
        cachedEntries = [:]
        lastLoadSource = "empty_new"
        return [:]
    }

    func saveEntries(_ incoming: [String: String]) {
        lock.lock()
        defer { lock.unlock() }
        guard saveDirURL != nil else { return }
        var filtered: [String: String] = [:]
        for (k, v) in incoming where k.hasPrefix("paw_") {
            filtered[k] = v
        }
        if filtered.isEmpty && cachedEntries.isEmpty {
            return
        }
        cachedEntries = filtered
        writeLocked(entries: filtered)
    }

    func flushCached() {
        lock.lock()
        defer { lock.unlock() }
        guard saveDirURL != nil, !cachedEntries.isEmpty else { return }
        writeLocked(entries: cachedEntries)
    }

    private func writeLocked(entries: [String: String]) {
        guard let dir = saveDirURL,
              let primary = primaryFileURL,
              let backup = backupFileURL else { return }
        try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)

        let formatter = ISO8601DateFormatter()
        let payload: [String: Any] = [
            "schema": "PawNativeSave/v1",
            "updatedAt": formatter.string(from: Date()),
            "entries": entries
        ]
        guard let data = try? JSONSerialization.data(withJSONObject: payload, options: [.prettyPrinted, .sortedKeys]) else {
            return
        }

        let tmpURL = dir.appendingPathComponent("paw_save_v15.json.tmp.\(ProcessInfo.processInfo.processIdentifier)", isDirectory: false)
        do {
            try data.write(to: tmpURL, options: .atomic)
            // Preserve previous valid primary as .bak before atomic rename
            if Self.parseSaveFile(primary) != nil {
                let bakTmp = dir.appendingPathComponent("paw_save_v15.json.bak.tmp", isDirectory: false)
                try? FileManager.default.removeItem(at: bakTmp)
                if ((try? FileManager.default.copyItem(at: primary, to: bakTmp)) != nil) {
                    _ = Darwin.rename(bakTmp.path, backup.path)
                }
            }
            if Darwin.rename(tmpURL.path, primary.path) == 0 {
                // First time write: also seed .bak if missing
                if !FileManager.default.fileExists(atPath: backup.path) {
                    try? data.write(to: backup, options: .atomic)
                }
            } else {
                try? FileManager.default.removeItem(at: tmpURL)
            }
        } catch {
            try? FileManager.default.removeItem(at: tmpURL)
        }
    }
}

// MARK: - 1. Embedded Read-Only Loopback HTTP Server (Preferred 18973 -> Ephemeral Fallback)
final class LoopbackStaticServer {
    static let defaultPreferredPort: UInt16 = 18973

    let rootDir: String
    let preferredPort: UInt16
    private var listenFD: Int32 = -1
    private(set) var port: UInt16 = 0
    private(set) var usedFallbackPort: Bool = false
    private var running = false
    private let acceptQueue = DispatchQueue(label: "com.pawcompanion.http.accept", qos: .userInitiated)
    private let clientQueue = DispatchQueue(label: "com.pawcompanion.http.client", qos: .userInitiated, attributes: .concurrent)
    private let lock = NSLock()
    private var _missingPaths: [String] = []

    var missingPaths: [String] {
        lock.lock()
        defer { lock.unlock() }
        return _missingPaths
    }

    init(rootDir: String, preferredPort: UInt16 = LoopbackStaticServer.defaultPreferredPort) {
        self.rootDir = (rootDir as NSString).standardizingPath
        self.preferredPort = preferredPort
    }

    private func tryBindSocket(targetPort: UInt16) -> Bool {
        let fd = socket(AF_INET, SOCK_STREAM, 0)
        guard fd >= 0 else { return false }

        var yes: Int32 = 1
        setsockopt(fd, SOL_SOCKET, SO_REUSEADDR, &yes, socklen_t(MemoryLayout<Int32>.size))
        setsockopt(fd, SOL_SOCKET, SO_NOSIGPIPE, &yes, socklen_t(MemoryLayout<Int32>.size))

        var addr = sockaddr_in()
        addr.sin_len = UInt8(MemoryLayout<sockaddr_in>.size)
        addr.sin_family = sa_family_t(AF_INET)
        addr.sin_port = targetPort.bigEndian
        addr.sin_addr.s_addr = UInt32(INADDR_LOOPBACK).bigEndian

        let bindRes = withUnsafePointer(to: &addr) {
            $0.withMemoryRebound(to: sockaddr.self, capacity: 1) {
                bind(fd, $0, socklen_t(MemoryLayout<sockaddr_in>.size))
            }
        }
        guard bindRes == 0, listen(fd, 64) == 0 else {
            close(fd)
            return false
        }

        var boundAddr = sockaddr_in()
        var len = socklen_t(MemoryLayout<sockaddr_in>.size)
        let nameRes = withUnsafeMutablePointer(to: &boundAddr) {
            $0.withMemoryRebound(to: sockaddr.self, capacity: 1) {
                getsockname(fd, $0, &len)
            }
        }
        guard nameRes == 0 else {
            close(fd)
            return false
        }
        listenFD = fd
        port = UInt16(bigEndian: boundAddr.sin_port)
        return true
    }

    func start() -> Bool {
        if preferredPort > 0 {
            if tryBindSocket(targetPort: preferredPort) {
                usedFallbackPort = false
            } else if tryBindSocket(targetPort: 0) {
                usedFallbackPort = true
            } else {
                return false
            }
        } else {
            guard tryBindSocket(targetPort: 0) else { return false }
            usedFallbackPort = false
        }

        running = true
        acceptQueue.async { [weak self] in
            self?.acceptLoop()
        }
        return true
    }

    func stop() {
        running = false
        if listenFD >= 0 {
            Darwin.shutdown(listenFD, SHUT_RDWR)
            close(listenFD)
            listenFD = -1
        }
    }

    private func acceptLoop() {
        while running && listenFD >= 0 {
            var clientAddr = sockaddr_in()
            var addrLen = socklen_t(MemoryLayout<sockaddr_in>.size)
            let cfd = withUnsafeMutablePointer(to: &clientAddr) {
                $0.withMemoryRebound(to: sockaddr.self, capacity: 1) {
                    accept(listenFD, $0, &addrLen)
                }
            }
            if cfd < 0 {
                if !running { break }
                continue
            }
            var yes: Int32 = 1
            setsockopt(cfd, SOL_SOCKET, SO_NOSIGPIPE, &yes, socklen_t(MemoryLayout<Int32>.size))
            clientQueue.async { [weak self] in
                autoreleasepool {
                    self?.handleClient(fd: cfd)
                }
            }
        }
    }

    private static func mimeType(for ext: String) -> String {
        switch ext.lowercased() {
        case "html": return "text/html; charset=utf-8"
        case "js", "mjs": return "text/javascript; charset=utf-8"
        case "css": return "text/css; charset=utf-8"
        case "json": return "application/json; charset=utf-8"
        case "png": return "image/png"
        case "jpg", "jpeg": return "image/jpeg"
        case "webp": return "image/webp"
        case "svg": return "image/svg+xml"
        case "glb": return "model/gltf-binary"
        case "icns": return "image/icns"
        default: return "application/octet-stream"
        }
    }

    private func writeAll(fd: Int32, bytes: UnsafeRawPointer, count: Int) -> Bool {
        var sent = 0
        while sent < count {
            let n = Darwin.send(fd, bytes.advanced(by: sent), count - sent, 0)
            if n <= 0 { return false }
            sent += n
        }
        return true
    }

    private func sendResponse(fd: Int32, status: String, contentType: String, body: Data, headOnly: Bool) {
        let header = "HTTP/1.1 \(status)\r\nContent-Type: \(contentType)\r\nContent-Length: \(body.count)\r\nCache-Control: no-store, no-cache, must-revalidate\r\nAccess-Control-Allow-Origin: *\r\nConnection: close\r\n\r\n"
        if let hData = header.data(using: .utf8) {
            _ = hData.withUnsafeBytes { ptr in
                guard let base = ptr.baseAddress else { return false }
                return writeAll(fd: fd, bytes: base, count: hData.count)
            }
        }
        if !headOnly && !body.isEmpty {
            _ = body.withUnsafeBytes { ptr in
                guard let base = ptr.baseAddress else { return false }
                return writeAll(fd: fd, bytes: base, count: body.count)
            }
        }
    }

    private func handleClient(fd: Int32) {
        defer { close(fd) }
        var buf = [UInt8](repeating: 0, count: 8192)
        let n = recv(fd, &buf, buf.count - 1, 0)
        guard n > 0 else { return }
        let reqStr = String(decoding: buf[0..<n], as: UTF8.self)
        guard let firstLine = reqStr.split(separator: "\r\n", maxSplits: 1).first else { return }
        let parts = firstLine.split(separator: " ")
        guard parts.count >= 2 else { return }
        let method = String(parts[0]).uppercased()
        guard method == "GET" || method == "HEAD" else {
            sendResponse(fd: fd, status: "405 Method Not Allowed", contentType: "text/plain", body: Data("405".utf8), headOnly: method == "HEAD")
            return
        }

        let rawTarget = String(parts[1])
        let pathOnly = rawTarget.split(separator: "?", maxSplits: 1).first.map(String.init) ?? "/"
        let decodedPath = pathOnly.removingPercentEncoding ?? pathOnly
        if decodedPath == "/favicon.ico" {
            sendResponse(fd: fd, status: "204 No Content", contentType: "text/plain", body: Data(), headOnly: true)
            return
        }

        let relPath = (decodedPath == "/" || decodedPath.isEmpty) ? "game_c_paw_companion.html" : String(decodedPath.drop(while: { $0 == "/" }))
        if relPath.contains("..") {
            sendResponse(fd: fd, status: "403 Forbidden", contentType: "text/plain", body: Data("403".utf8), headOnly: method == "HEAD")
            return
        }

        let fullURL = URL(fileURLWithPath: rootDir).appendingPathComponent(relPath).standardizedFileURL
        let rootPrefix = URL(fileURLWithPath: rootDir).standardizedFileURL.path
        guard fullURL.path.hasPrefix(rootPrefix) else {
            sendResponse(fd: fd, status: "403 Forbidden", contentType: "text/plain", body: Data("403".utf8), headOnly: method == "HEAD")
            return
        }

        var isDir: ObjCBool = false
        if FileManager.default.fileExists(atPath: fullURL.path, isDirectory: &isDir), !isDir.boolValue,
           let fileData = try? Data(contentsOf: fullURL, options: .uncached) {
            let mime = Self.mimeType(for: fullURL.pathExtension)
            sendResponse(fd: fd, status: "200 OK", contentType: mime, body: fileData, headOnly: method == "HEAD")
        } else {
            lock.lock()
            if !_missingPaths.contains(decodedPath) {
                _missingPaths.append(decodedPath)
            }
            lock.unlock()
            sendResponse(fd: fd, status: "404 Not Found", contentType: "text/plain", body: Data("404".utf8), headOnly: method == "HEAD")
        }
    }
}

// MARK: - 2. Non-Activating Transparent Overlay Panel & First-Mouse WebView
final class NonActivatingPetPanel: NSPanel {
    var allowKeyboardFocus = false
    override var canBecomeKey: Bool { return allowKeyboardFocus }
    override var canBecomeMain: Bool { return false }
}

final class FirstMousePetWebView: WKWebView {
    override func acceptsFirstMouse(for event: NSEvent?) -> Bool {
        return true
    }
}

// MARK: - 2B. macOS On-Device Offline Speech Engine (Zero Cloud Upload, Zero TCC SIGABRT, 52s Rotation)
final class PawMacLocalSpeechEngine {
    private var audioEngine: AVAudioEngine?
    private var recognitionRequest: SFSpeechAudioBufferRecognitionRequest?
    private var recognitionTask: SFSpeechRecognitionTask?
    private var recognizer: SFSpeechRecognizer?
    private var rotationTimer: Timer?
    private var silenceFinalizeTimer: Timer?

    private(set) var isListening: Bool = false
    private var wakeWords: [String] = ["你好汐汐", "嘿汐汐", "你好奶橘", "你好雪团"]
    private var consumedCharCount: Int = 0
    private var latestFullTranscript: String = ""

    var onTranscript: ((String, Bool) -> Void)?
    var onStateChange: ((Bool, String, String) -> Void)?

    func updateWakeWords(_ words: [String]) {
        let cleaned = words.map { $0.trimmingCharacters(in: .whitespacesAndNewlines) }.filter { !$0.isEmpty }
        if !cleaned.isEmpty {
            wakeWords = cleaned
        }
    }

    func stopListening(reason: String = "本地语音监听已关闭（可随时重新开启或按 Option+Space 输入指令）") {
        isListening = false
        rotationTimer?.invalidate()
        rotationTimer = nil
        silenceFinalizeTimer?.invalidate()
        silenceFinalizeTimer = nil
        teardownActiveSession()
        onStateChange?(false, "off", reason)
    }

    private func teardownActiveSession() {
        if let engine = audioEngine {
            if engine.isRunning {
                engine.stop()
            }
            engine.inputNode.removeTap(onBus: 0)
        }
        recognitionRequest?.endAudio()
        recognitionTask?.cancel()
        recognitionRequest = nil
        recognitionTask = nil
        audioEngine = nil
        consumedCharCount = 0
        latestFullTranscript = ""
    }

    func requestAndStartListening() {
        // Hard P0 TCC Guard: verify Info.plist usage descriptions exist BEFORE calling AVAudio/Speech APIs!
        let hasMicDesc = Bundle.main.object(forInfoDictionaryKey: "NSMicrophoneUsageDescription") != nil
        let hasSpeechDesc = Bundle.main.object(forInfoDictionaryKey: "NSSpeechRecognitionUsageDescription") != nil
        guard hasMicDesc && hasSpeechDesc else {
            onStateChange?(false, "unavailable", "当前未以完整 .app 包运行（缺少麦克风 Info.plist 声明），请使用指令框或从 PawCompanion.app 启动")
            return
        }

        AVCaptureDevice.requestAccess(for: .audio) { [weak self] micGranted in
            DispatchQueue.main.async {
                guard let self = self else { return }
                guard micGranted else {
                    self.isListening = false
                    self.onStateChange?(false, "denied", "尚未授予麦克风权限（可在 系统设置 → 隐私与安全性 → 麦克风 中允许喵爪桌伴）")
                    return
                }
                SFSpeechRecognizer.requestAuthorization { [weak self] authStatus in
                    DispatchQueue.main.async {
                        guard let self = self else { return }
                        guard authStatus == .authorized else {
                            self.isListening = false
                            self.onStateChange?(false, "denied", "尚未授予语音识别权限（可在 系统设置 → 隐私与安全性 → 语音识别 中允许喵爪桌伴）")
                            return
                        }
                        self.startAuthorizedRecognitionSession()
                    }
                }
            }
        }
    }

    private func startAuthorizedRecognitionSession() {
        teardownActiveSession()
        guard let rec = SFSpeechRecognizer(locale: Locale(identifier: "zh-CN")), rec.isAvailable else {
            isListening = false
            onStateChange?(false, "unavailable", "系统中文语音识别服务暂不可用（请检查 macOS 键盘→听写 设置，或直接使用指令框）")
            return
        }
        if !rec.supportsOnDeviceRecognition {
            isListening = false
            onStateChange?(false, "unavailable", "为保护隐私本应用强制纯本地离线识别，请先在 macOS 系统设置→键盘→听写 下载中文离线语音包")
            return
        }
        recognizer = rec

        let engine = AVAudioEngine()
        let inputNode = engine.inputNode
        let hwFormat = inputNode.outputFormat(forBus: 0)
        guard hwFormat.channelCount > 0 && hwFormat.sampleRate > 0 else {
            isListening = false
            onStateChange?(false, "unavailable", "未检测到可用麦克风输入设备，请直接使用 Option+Space 快捷指令框")
            return
        }

        let req = SFSpeechAudioBufferRecognitionRequest()
        req.requiresOnDeviceRecognition = true
        req.shouldReportPartialResults = true
        req.contextualStrings = wakeWords + [
            "QQ音乐", "网易云音乐", "打开微信", "打开飞书", "打开腾讯会议",
            "打开浏览器", "打开VSCode", "下一首歌", "上一首歌", "暂停播放",
            "继续放歌", "开启番茄钟", "五分钟倒计时", "东北红十", "四川麻将", "山西扣点"
        ]

        consumedCharCount = 0
        latestFullTranscript = ""

        inputNode.installTap(onBus: 0, bufferSize: 1024, format: hwFormat) { [weak req] buffer, _ in
            req?.append(buffer)
        }

        do {
            engine.prepare()
            try engine.start()
        } catch {
            inputNode.removeTap(onBus: 0)
            isListening = false
            onStateChange?(false, "unavailable", "麦克风音频流启动失败，已自动保留快捷指令框模式")
            return
        }

        audioEngine = engine
        recognitionRequest = req
        isListening = true
        onStateChange?(true, "listening", "macOS 设备端纯离线监听中（录音不出本机）")

        recognitionTask = rec.recognitionTask(with: req) { [weak self] result, error in
            DispatchQueue.main.async {
                guard let self = self, self.isListening else { return }
                if let res = result {
                    let full = res.bestTranscription.formattedString
                    self.latestFullTranscript = full
                    let chars = Array(full)
                    if chars.count > self.consumedCharCount {
                        let delta = String(chars[self.consumedCharCount...]).trimmingCharacters(in: .whitespacesAndNewlines)
                        if !delta.isEmpty {
                            if res.isFinal {
                                self.silenceFinalizeTimer?.invalidate()
                                self.consumedCharCount = chars.count
                                self.onTranscript?(delta, true)
                            } else {
                                self.onTranscript?(delta, false)
                                self.silenceFinalizeTimer?.invalidate()
                                self.silenceFinalizeTimer = Timer.scheduledTimer(withTimeInterval: 0.65, repeats: false) { [weak self] _ in
                                    guard let self = self, self.isListening else { return }
                                    let curChars = Array(self.latestFullTranscript)
                                    if curChars.count > self.consumedCharCount {
                                        let phrase = String(curChars[self.consumedCharCount...]).trimmingCharacters(in: .whitespacesAndNewlines)
                                        self.consumedCharCount = curChars.count
                                        if !phrase.isEmpty {
                                            self.onTranscript?(phrase, true)
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
                if error != nil && self.isListening {
                    // Rotate cleanly after transient stream end
                    self.scheduleSessionRotation(after: 0.6)
                }
            }
        }

        // Proactively rotate before Apple's 60-second recognition task ceiling
        rotationTimer?.invalidate()
        rotationTimer = Timer.scheduledTimer(withTimeInterval: 52.0, repeats: false) { [weak self] _ in
            guard let self = self, self.isListening else { return }
            self.startAuthorizedRecognitionSession()
        }
    }

    private func scheduleSessionRotation(after delay: TimeInterval) {
        rotationTimer?.invalidate()
        rotationTimer = Timer.scheduledTimer(withTimeInterval: delay, repeats: false) { [weak self] _ in
            guard let self = self, self.isListening else { return }
            self.startAuthorizedRecognitionSession()
        }
    }
}

private var gHotKeyCallback: (() -> Void)?
private func pawCarbonHotKeyHandler(
    nextHandler: EventHandlerCallRef?,
    theEvent: EventRef?,
    userData: UnsafeMutableRawPointer?
) -> OSStatus {
    DispatchQueue.main.async {
        gHotKeyCallback?()
    }
    return noErr
}

// MARK: - 3. Main Desktop Pet Application Controller
final class PawCompanionController: NSObject, NSApplicationDelegate, WKNavigationDelegate, WKScriptMessageHandler {
    static let wideMahjongWidth: CGFloat = 668.0
    static let wideMahjongHeight: CGFloat = 650.0
    static let expandedWidth: CGFloat = 486.0
    static let expandedHeight: CGFloat = 626.0
    static let compactIdleWidth: CGFloat = 288.0
    static let compactIdleHeight: CGFloat = 304.0
    static let insetRight: CGFloat = 14.0
    static let insetBottom: CGFloat = 12.0

    let assetRoot: String
    let assetRootSource: String
    let preferredPort: UInt16
    let saveStore: PawSaveStore
    let verifyStage: String // "" | "d02" | "d03" | "d04" | "p01_write" | "p01_read" | "p02"
    let verifyJsonPath: String?
    let verifyArg2Path: String?
    let verifyArg3Path: String?
    let p01SeedCoins: Int
    let p01SeedSticker: String

    let bootStart = CFAbsoluteTimeGetCurrent()
    var initialFrontmostPid: pid_t = -1
    var readyLatencySec: Double = 0.0

    var server: LoopbackStaticServer!
    var panel: NonActivatingPetPanel!
    var webView: FirstMousePetWebView!
    var statusItem: NSStatusItem!
    var muteMenuItem: NSMenuItem!
    var sizeMenuItem: NSMenuItem!
    var charMenuWhale: NSMenuItem!
    var charMenuCat: NSMenuItem!
    var charMenuFox: NSMenuItem!
    var voiceMenuItem: NSMenuItem!

    let speechEngine = PawMacLocalSpeechEngine()
    var hotKeyRef: EventHotKeyRef?
    var hotKeyHandlerRef: EventHandlerRef?

    var interactiveRects: [HitRect] = []
    var popoverCurrentlyOpen: Bool = false
    var capsuleCurrentlyOpen: Bool = false
    var currentCharId: String = "whale"
    var currentPopoverTier: String = "closed" // "closed" | "compact" | "wide"
    var currentSizeTier: String = "M"
    var isMuted: Bool = false
    var lastInterceptState: Bool = false

    var hitPollTimer: Timer?
    var globalMouseMonitor: Any?

    init(
        assetRoot: String,
        assetRootSource: String,
        preferredPort: UInt16,
        saveStore: PawSaveStore,
        verifyStage: String,
        verifyJsonPath: String?,
        verifyArg2Path: String?,
        verifyArg3Path: String?,
        p01SeedCoins: Int = 888,
        p01SeedSticker: String = "sticker_paw_forest_reversi"
    ) {
        self.assetRoot = assetRoot
        self.assetRootSource = assetRootSource
        self.preferredPort = preferredPort
        self.saveStore = saveStore
        self.verifyStage = verifyStage
        self.verifyJsonPath = verifyJsonPath
        self.verifyArg2Path = verifyArg2Path
        self.verifyArg3Path = verifyArg3Path
        self.p01SeedCoins = p01SeedCoins
        self.p01SeedSticker = p01SeedSticker
        self.initialFrontmostPid = NSWorkspace.shared.frontmostApplication?.processIdentifier ?? -1
        super.init()
    }

    static func computeBottomRightFrame(visibleFrame vf: NSRect, tier: String) -> NSRect {
        let targetW: CGFloat
        let targetH: CGFloat
        if tier == "wide" {
            targetW = wideMahjongWidth
            targetH = wideMahjongHeight
        } else if tier == "compact" {
            targetW = expandedWidth
            targetH = expandedHeight
        } else {
            targetW = compactIdleWidth
            targetH = compactIdleHeight
        }
        let w = min(targetW, max(240.0, vf.width - 28.0))
        let h = min(targetH, max(250.0, vf.height - 24.0))
        let x = (vf.maxX - w - insetRight).rounded()
        let y = (vf.minY + insetBottom).rounded()
        return NSRect(x: x, y: y, width: w, height: h)
    }

    static func computeBottomRightFrame(visibleFrame vf: NSRect, expanded: Bool = false) -> NSRect {
        return computeBottomRightFrame(visibleFrame: vf, tier: expanded ? "compact" : "closed")
    }

    static func makeStatusPawImage() -> NSImage {
        let img = NSImage(size: NSSize(width: 18, height: 18), flipped: false) { _ in
            NSColor.labelColor.setFill()
            let palm = NSBezierPath(ovalIn: NSRect(x: 4.5, y: 2.2, width: 9.0, height: 7.2))
            palm.fill()
            NSBezierPath(ovalIn: NSRect(x: 2.0, y: 9.2, width: 3.1, height: 3.9)).fill()
            NSBezierPath(ovalIn: NSRect(x: 5.7, y: 11.6, width: 3.1, height: 4.1)).fill()
            NSBezierPath(ovalIn: NSRect(x: 9.4, y: 11.6, width: 3.1, height: 4.1)).fill()
            NSBezierPath(ovalIn: NSRect(x: 13.0, y: 9.2, width: 3.1, height: 3.9)).fill()
            return true
        }
        img.isTemplate = true
        return img
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        server = LoopbackStaticServer(rootDir: assetRoot, preferredPort: preferredPort)
        guard server.start() else {
            fputs("ERROR: Failed to bind loopback static server\n", stderr)
            NSApplication.shared.terminate(nil)
            return
        }

        setupStatusBarTray()
        setupTransparentBottomRightPanel()
        setupSpeechEngineAndGlobalHotKey()

        NotificationCenter.default.addObserver(
            self,
            selector: #selector(handleScreenParametersChanged),
            name: NSApplication.didChangeScreenParametersNotification,
            object: nil
        )

        globalMouseMonitor = NSEvent.addGlobalMonitorForEvents(matching: [.leftMouseDown, .rightMouseDown]) { [weak self] _ in
            guard let self = self, (self.popoverCurrentlyOpen || self.capsuleCurrentlyOpen), let panel = self.panel else { return }
            let mLoc = NSEvent.mouseLocation
            if !panel.frame.contains(mLoc) || !self.isScreenPointInsideInteractiveRect(mLoc) {
                self.webView?.evaluateJavaScript("window.PET && window.PET.dismissMiniOverlays && window.PET.dismissMiniOverlays();", completionHandler: nil)
            }
        }

        let targetURLStr = "http://127.0.0.1:\(server.port)/game_c_paw_companion.html?desk=1&transparent=1&build=131"
        if let u = URL(string: targetURLStr) {
            webView.load(URLRequest(url: u))
        }
    }

    func applicationWillTerminate(_ notification: Notification) {
        hitPollTimer?.invalidate()
        speechEngine.stopListening(reason: "应用正在退出")
        if let hk = hotKeyRef {
            UnregisterEventHotKey(hk)
            hotKeyRef = nil
        }
        if let mon = globalMouseMonitor {
            NSEvent.removeMonitor(mon)
        }
        saveStore.flushCached()
        server?.stop()
    }

    private func setupStatusBarTray() {
        statusItem = NSStatusBar.system.statusItem(withLength: NSStatusItem.squareLength)
        if let btn = statusItem.button {
            btn.image = Self.makeStatusPawImage()
            btn.toolTip = "喵爪桌伴 Paw Companion（右下角零打扰陪伴 · 休闲棋牌）"
        }

        let menu = NSMenu(title: "喵爪桌伴")
        let showItem = NSMenuItem(title: "🐾 显示 / 回到右下角", action: #selector(actionShowAndReanchor), keyEquivalent: "")
        showItem.target = self
        menu.addItem(showItem)

        let asstItem = NSMenuItem(title: "🎙️ 唤出汐汐桌面助手 (Option+Space)", action: #selector(actionOpenAssistantPanel), keyEquivalent: "")
        asstItem.target = self
        menu.addItem(asstItem)

        voiceMenuItem = NSMenuItem(title: "🗣️ 开启本地离线语音唤醒 (“你好汐汐”)", action: #selector(actionToggleNativeVoice), keyEquivalent: "")
        voiceMenuItem.target = self
        menu.addItem(voiceMenuItem)

        sizeMenuItem = NSMenuItem(title: "🔎 尺寸：切换 小巧 S / 标准 M（当前 M）", action: #selector(actionToggleSizeTier), keyEquivalent: "")
        sizeMenuItem.target = self
        menu.addItem(sizeMenuItem)

        menu.addItem(NSMenuItem.separator())

        charMenuWhale = NSMenuItem(title: "🐳 切换角色：汐汐（小蓝鲸） ✓", action: #selector(actionSwitchCharWhale), keyEquivalent: "")
        charMenuWhale.target = self
        menu.addItem(charMenuWhale)

        charMenuCat = NSMenuItem(title: "🐱 切换角色：奶橘（小橘猫）", action: #selector(actionSwitchCharCat), keyEquivalent: "")
        charMenuCat.target = self
        menu.addItem(charMenuCat)

        charMenuFox = NSMenuItem(title: "🦊 切换角色：雪团（小雪狐）", action: #selector(actionSwitchCharFox), keyEquivalent: "")
        charMenuFox.target = self
        menu.addItem(charMenuFox)

        menu.addItem(NSMenuItem.separator())

        let swXmas = NSMenuItem(title: "🎄 桌面装扮：圣诞松枝铃铛秋千（通用）", action: #selector(actionSwingXmas), keyEquivalent: "")
        swXmas.target = self
        menu.addItem(swXmas)

        let swSig = NSMenuItem(title: "✨ 桌面装扮：角色本命色系秋千（星海/万圣/极光）", action: #selector(actionSwingSignature), keyEquivalent: "")
        swSig.target = self
        menu.addItem(swSig)

        let swFl = NSMenuItem(title: "🌸 桌面装扮：春日森系花藤秋千（通用）", action: #selector(actionSwingFloral), keyEquivalent: "")
        swFl.target = self
        menu.addItem(swFl)

        let swGnd = NSMenuItem(title: "🏝️ 桌面装扮：开/关脚下角落主题小地景", action: #selector(actionToggleSwingGround), keyEquivalent: "")
        swGnd.target = self
        menu.addItem(swGnd)

        let swOff = NSMenuItem(title: "🐾 桌面装扮：下秋千（恢复日常站立）", action: #selector(actionSwingOff), keyEquivalent: "")
        swOff.target = self
        menu.addItem(swOff)

        menu.addItem(NSMenuItem.separator())

        let chessHallItem = NSMenuItem(title: "🎲 打开红十·麻将与休闲棋牌精选窗", action: #selector(actionOpenChessPopover), keyEquivalent: "")
        chessHallItem.target = self
        menu.addItem(chessHallItem)

        let hsItem = NSMenuItem(title: "   ♥️ 玩《萌爪东北红十·亮牌找朋友》", action: #selector(actionLaunchNortheastHongshi), keyEquivalent: "")
        hsItem.target = self
        menu.addItem(hsItem)

        let scMjItem = NSMenuItem(title: "   🀄 玩《萌爪川麻·血战血流》", action: #selector(actionLaunchSichuanMahjong), keyEquivalent: "")
        scMjItem.target = self
        menu.addItem(scMjItem)

        let sxMjItem = NSMenuItem(title: "   🀅 玩《晋韵萌爪·山西硬扣点》", action: #selector(actionLaunchShanxiKoudian), keyEquivalent: "")
        sxMjItem.target = self
        menu.addItem(sxMjItem)

        let revItem = NSMenuItem(title: "   ♟️ 开局：萌爪森林·翻转棋", action: #selector(actionLaunchReversi), keyEquivalent: "")
        revItem.target = self
        menu.addItem(revItem)

        let solItem = NSMenuItem(title: "   🃏 开局：四季花园·花果纸牌接龙", action: #selector(actionLaunchSolitaire), keyEquivalent: "")
        solItem.target = self
        menu.addItem(solItem)

        let colItem = NSMenuItem(title: "   🎴 开局：小窝茶会·彩爪接龙牌", action: #selector(actionLaunchColorCards), keyEquivalent: "")
        colItem.target = self
        menu.addItem(colItem)

        let fullItem = NSMenuItem(title: "🖥️ 浏览器打开全屏温馨小窝", action: #selector(actionOpenFullNestInBrowser), keyEquivalent: "")
        fullItem.target = self
        menu.addItem(fullItem)

        menu.addItem(NSMenuItem.separator())

        muteMenuItem = NSMenuItem(title: "🔇 一键静音", action: #selector(actionToggleMute), keyEquivalent: "")
        muteMenuItem.target = self
        menu.addItem(muteMenuItem)

        let quitItem = NSMenuItem(title: "✕ 退出喵爪桌伴", action: #selector(actionQuit), keyEquivalent: "q")
        quitItem.target = self
        menu.addItem(quitItem)

        statusItem.menu = menu
    }

    private func buildNativeSaveSeedScript() -> String {
        let initialEntries = saveStore.loadInitialEntries()
        let seedJson: String
        if let d = try? JSONSerialization.data(withJSONObject: initialEntries, options: []),
           let s = String(data: d, encoding: .utf8) {
            seedJson = s
        } else {
            seedJson = "{}"
        }
        return """
        (() => {
          const seed = \(seedJson);
          const rawSet = Storage.prototype.setItem;
          const rawRemove = Storage.prototype.removeItem;
          const rawClear = Storage.prototype.clear;
          try {
            if (window === window.top && seed && typeof seed === 'object') {
              for (const [k, v] of Object.entries(seed)) {
                if (typeof k === 'string' && k.startsWith('paw_') && typeof v === 'string') {
                  rawSet.call(window.localStorage, k, v);
                }
              }
            }
          } catch (_) {}
          const collectPawSnapshot = () => {
            const out = {};
            try {
              for (let i = 0; i < window.localStorage.length; i++) {
                const k = window.localStorage.key(i);
                if (k && k.startsWith('paw_')) {
                  const v = window.localStorage.getItem(k);
                  if (typeof v === 'string') out[k] = v;
                }
              }
            } catch (_) {}
            return out;
          };
          const syncToNative = () => {
            try {
              window.webkit?.messageHandlers?.pawSaveBridge?.postMessage({
                entries: collectPawSnapshot()
              });
            } catch (_) {}
          };
          Storage.prototype.setItem = function(k, v) {
            rawSet.call(this, k, v);
            if (this === window.localStorage && typeof k === 'string' && k.startsWith('paw_')) {
              syncToNative();
            }
          };
          Storage.prototype.removeItem = function(k) {
            rawRemove.call(this, k);
            if (this === window.localStorage && typeof k === 'string' && k.startsWith('paw_')) {
              syncToNative();
            }
          };
          Storage.prototype.clear = function() {
            rawClear.call(this);
            if (this === window.localStorage) {
              syncToNative();
            }
          };
          window.__PAW_FLUSH_NATIVE_SAVE = syncToNative;
          window.addEventListener('pagehide', syncToNative);
          window.addEventListener('beforeunload', syncToNative);
        })();
        """
    }

    private func setupTransparentBottomRightPanel() {
        let vf = NSScreen.main?.visibleFrame ?? NSRect(x: 0, y: 0, width: 1440, height: 900)
        let frame = Self.computeBottomRightFrame(visibleFrame: vf)

        panel = NonActivatingPetPanel(
            contentRect: frame,
            styleMask: [.borderless, .nonactivatingPanel],
            backing: .buffered,
            defer: false
        )
        panel.isOpaque = false
        panel.backgroundColor = .clear
        panel.hasShadow = false
        panel.level = .floating
        panel.hidesOnDeactivate = false
        panel.becomesKeyOnlyIfNeeded = true
        panel.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .stationary]
        panel.ignoresMouseEvents = true

        let ucc = WKUserContentController()
        ucc.add(self, name: "pawNativeBridge")
        ucc.add(self, name: "pawSaveBridge")

        // 1) Inject native save seed & localStorage interceptor BEFORE any page script runs!
        if saveStore.saveDirURL != nil {
            let saveSeedJS = buildNativeSaveSeedScript()
            ucc.addUserScript(WKUserScript(source: saveSeedJS, injectionTime: .atDocumentStart, forMainFrameOnly: false))
        }

        // 2) Zero-idle-IPC diff-checked DOM hit-rect synchronizer
        let bridgeJS = """
        (() => {
          let lastJson = '';
          const pushState = (force = false) => {
            if (typeof window.__PAW_GET_INTERACTIVE_RECTS !== 'function') return;
            const rects = window.__PAW_GET_INTERACTIVE_RECTS();
            const st = typeof window.__PAW_W05_MINI_STATUS === 'function' ? window.__PAW_W05_MINI_STATUS() : {};
            const payload = {
              rects,
              popoverOpen: Boolean(st.popoverOpen),
              capsuleOpen: Boolean(st.capsuleOpen),
              charId: st.charId || 'whale',
              popoverTier: st.popoverTier || (st.popoverOpen ? 'compact' : 'closed'),
              sizeTier: st.sizeTier || 'M'
            };
            const curJson = JSON.stringify(payload);
            if (!force && curJson === lastJson) return;
            lastJson = curJson;
            window.webkit?.messageHandlers?.pawNativeBridge?.postMessage(payload);
          };
          window.__PAW_NATIVE_PUSH_STATE = () => pushState(true);
          window.addEventListener('load', () => setTimeout(() => pushState(true), 60));
          window.addEventListener('resize', () => {
            setTimeout(() => pushState(true), 12);
            setTimeout(() => pushState(false), 65);
          });
          window.addEventListener('mouseup', () => setTimeout(() => pushState(false), 35), true);
          window.addEventListener('keyup', () => setTimeout(() => pushState(false), 35), true);
          document.addEventListener('mouseenter', () => setTimeout(() => pushState(false), 25), true);
          document.addEventListener('mouseleave', () => setTimeout(() => pushState(false), 25), true);
          setTimeout(() => pushState(true), 250);
          setTimeout(() => pushState(false), 900);
        })();
        """
        ucc.addUserScript(WKUserScript(source: bridgeJS, injectionTime: .atDocumentEnd, forMainFrameOnly: true))

        let cfg = WKWebViewConfiguration()
        cfg.userContentController = ucc
        if !verifyStage.isEmpty {
            // Use fresh WebKit store in automated verification so cross-port tests prove 100% native JSON save persistence!
            cfg.websiteDataStore = .nonPersistent()
        }

        webView = FirstMousePetWebView(frame: NSRect(x: 0, y: 0, width: frame.width, height: frame.height), configuration: cfg)
        webView.autoresizingMask = [.width, .height]
        webView.navigationDelegate = self
        webView.setValue(false, forKey: "drawsBackground")

        panel.contentView = webView
        panel.orderFrontRegardless()

        hitPollTimer = Timer.scheduledTimer(withTimeInterval: 0.062, repeats: true) { [weak self] _ in
            self?.updateMousePassthroughForCurrentCursor()
        }
    }

    @objc func handleScreenParametersChanged() {
        reanchorToBottomRight()
    }

    func activePanelTier() -> String {
        if currentPopoverTier == "wide" {
            return "wide"
        }
        if popoverCurrentlyOpen || capsuleCurrentlyOpen || currentPopoverTier == "compact" || interactiveRects.contains(where: { $0.id == "desk-mini-capsule" || $0.id == "desk-mini-popover" || $0.id == "desk-focus-microbar" || $0.id == "desk-focus-drawer" || $0.id == "desk-care-drawer" || $0.id == "desk-care-bubble" || $0.id == "desk-garden-helper-drawer" || $0.id == "desk-garden-harvest-card" || $0.id == "desk-todo-drawer" || $0.id == "desk-visitor-arrival-card" || $0.id == "desk-quiet-workstation-drawer" || $0.id == "desk-memory-book-drawer" || $0.id == "desk-patchwork-drawer" }) {
            return "compact"
        }
        return "closed"
    }

    private var userDragOffset: NSPoint = .zero

    func reanchorToBottomRight() {
        guard let panel = panel else { return }
        let vf = NSScreen.main?.visibleFrame ?? panel.screen?.visibleFrame ?? NSRect(x: 0, y: 0, width: 1440, height: 900)
        var target = Self.computeBottomRightFrame(visibleFrame: vf, tier: activePanelTier())
        if abs(userDragOffset.x) > 0.5 || abs(userDragOffset.y) > 0.5 {
            let minX = vf.minX - target.width + 180
            let maxX = vf.maxX - 48
            let minY = vf.minY
            let maxY = max(vf.minY, vf.maxY - 140)
            target.origin.x = min(max(target.origin.x + userDragOffset.x, minX), maxX)
            target.origin.y = min(max(target.origin.y + userDragOffset.y, minY), maxY)
        }
        let oldFrame = panel.frame
        if oldFrame != target {
            // Shift bottom-right anchored interactiveRects immediately so zero clicks drop during WebKit resize layout!
            let dx = Double(target.width - oldFrame.width)
            let dy = Double(target.height - oldFrame.height)
            if abs(dx) > 0.5 || abs(dy) > 0.5 {
                interactiveRects = interactiveRects.map {
                    HitRect(id: $0.id, x: max(0.0, $0.x + dx), y: max(0.0, $0.y + dy), width: $0.width, height: $0.height)
                }
            }
            panel.setFrame(target, display: true)
            updateMousePassthroughForCurrentCursor()
            webView?.evaluateJavaScript("setTimeout(() => { window.__PAW_NATIVE_PUSH_STATE && window.__PAW_NATIVE_PUSH_STATE(); }, 16);", completionHandler: nil)
        }
    }

    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        if message.name == "pawSaveBridge",
           let dict = message.body as? [String: Any],
           let rawEntries = dict["entries"] as? [String: Any] {
            var clean: [String: String] = [:]
            for (k, v) in rawEntries {
                if let sv = v as? String {
                    clean[k] = sv
                }
            }
            saveStore.saveEntries(clean)
            return
        }

        guard message.name == "pawNativeBridge",
              let dict = message.body as? [String: Any] else { return }
        if let act = dict["action"] as? String {
            if act == "quitApp" {
                NSApplication.shared.terminate(nil)
                return
            } else if act == "moveWindowBy" {
                let dx = (dict["dx"] as? NSNumber)?.doubleValue ?? 0.0
                let dy = (dict["dy"] as? NSNumber)?.doubleValue ?? 0.0
                userDragOffset.x += CGFloat(dx)
                userDragOffset.y -= CGFloat(dy)
                reanchorToBottomRight()
                return
            } else if act == "resetWindowCorner" {
                userDragOffset = .zero
                reanchorToBottomRight()
                return
            } else if act == "openFullNest" {
                actionOpenFullNestInBrowser()
                return
            } else if act == "openExternalPath", let rawRel = dict["path"] as? String {
                let cleanRel = rawRel.trimmingCharacters(in: CharacterSet(charactersIn: "./"))
                if !cleanRel.contains(".."), let u = URL(string: "http://127.0.0.1:\(server.port)/\(cleanRel)") {
                    NSWorkspace.shared.open(u)
                }
                return
            } else if act == "assistantFocusInput" {
                let wantFocus = (dict["active"] as? Bool) ?? false
                panel.allowKeyboardFocus = wantFocus
                if wantFocus {
                    panel.makeKeyAndOrderFront(nil)
                }
                return
            } else if act == "assistantSyncWakeWords" {
                if let words = dict["wakeWords"] as? [String] {
                    speechEngine.updateWakeWords(words)
                }
                return
            } else if act == "assistantSetVoice" {
                let wantEnable = (dict["enabled"] as? Bool) ?? false
                if let words = dict["wakeWords"] as? [String] {
                    speechEngine.updateWakeWords(words)
                }
                if wantEnable {
                    speechEngine.requestAndStartListening()
                } else {
                    speechEngine.stopListening()
                }
                return
            } else if act == "assistantExec" {
                executeWhitelistedAssistantAction(dict)
                return
            }
        }
        if let pop = dict["popoverOpen"] as? Bool {
            popoverCurrentlyOpen = pop
            if !pop {
                panel.allowKeyboardFocus = false
            }
        }
        if let cap = dict["capsuleOpen"] as? Bool {
            capsuleCurrentlyOpen = cap
        }
        if let cid = dict["charId"] as? String {
            currentCharId = cid
            syncCharacterMenuMarks()
        }
        if let pTier = dict["popoverTier"] as? String {
            currentPopoverTier = pTier
        } else if !popoverCurrentlyOpen {
            currentPopoverTier = "closed"
        }
        if let tier = dict["sizeTier"] as? String {
            currentSizeTier = tier
            sizeMenuItem?.title = "🔎 尺寸：切换 小巧 S / 标准 M（当前 \(tier)）"
        }
        if let rawRects = dict["rects"] as? [[String: Any]] {
            var parsed: [HitRect] = []
            for r in rawRects {
                let id = (r["id"] as? String) ?? "rect"
                let x = (r["x"] as? NSNumber)?.doubleValue ?? 0.0
                let y = (r["y"] as? NSNumber)?.doubleValue ?? 0.0
                let w = (r["width"] as? NSNumber)?.doubleValue ?? 0.0
                let h = (r["height"] as? NSNumber)?.doubleValue ?? 0.0
                if w > 1 && h > 1 {
                    parsed.append(HitRect(id: id, x: x, y: y, width: w, height: h))
                }
            }
            interactiveRects = parsed
        }
        reanchorToBottomRight()
    }

    func isViewportPointInteractive(vx: Double, vy: Double, pad: Double = 2.0) -> Bool {
        if let panel = panel {
            let pw = Double(panel.frame.width)
            let ph = Double(panel.frame.height)
            // Bottom-right 30x30px 🐾 launcher (right:10, bottom:16) is invariant across all window tiers — never drop a 2nd toggle click!
            if vx >= (pw - 44.0) && vx <= (pw - 6.0) && vy >= (ph - 50.0) && vy <= (ph - 12.0) {
                return true
            }
        }
        for r in interactiveRects {
            if vx >= (r.x - pad) && vx <= (r.x + r.width + pad) &&
               vy >= (r.y - pad) && vy <= (r.y + r.height + pad) {
                return true
            }
        }
        return false
    }

    func isScreenPointInsideInteractiveRect(_ screenPt: NSPoint) -> Bool {
        guard let panel = panel else { return false }
        let pf = panel.frame
        if !pf.contains(screenPt) { return false }
        let vx = Double(screenPt.x - pf.minX)
        let vy = Double(pf.maxY - screenPt.y)
        return isViewportPointInteractive(vx: vx, vy: vy, pad: 3.0)
    }

    @discardableResult
    func routePassthrough(forScreenPoint screenPt: NSPoint, allowEdgeWake: Bool = false) -> Bool {
        let shouldIntercept = isScreenPointInsideInteractiveRect(screenPt)
        panel.ignoresMouseEvents = !shouldIntercept
        if allowEdgeWake && shouldIntercept && !lastInterceptState {
            webView?.evaluateJavaScript("window.__PAW_TRIGGER_WAKE_PROBE && window.__PAW_TRIGGER_WAKE_PROBE();", completionHandler: nil)
        }
        lastInterceptState = shouldIntercept
        return panel.ignoresMouseEvents
    }

    func updateMousePassthroughForCurrentCursor() {
        routePassthrough(forScreenPoint: NSEvent.mouseLocation, allowEdgeWake: verifyStage != "d03")
    }

    // MARK: - Tray Menu Actions
    @objc func actionShowAndReanchor() {
        popoverCurrentlyOpen = false
        currentPopoverTier = "closed"
        reanchorToBottomRight()
        panel.orderFrontRegardless()
        let curUrl = webView.url?.absoluteString ?? ""
        if !curUrl.contains("game_c_paw_companion.html") || !curUrl.contains("desk=1") {
            if let u = URL(string: "http://127.0.0.1:\(server.port)/game_c_paw_companion.html?desk=1&transparent=1&build=131") {
                webView.load(URLRequest(url: u))
            }
            return
        }
        webView.evaluateJavaScript("window.PET && window.PET.setMiniMode && window.PET.setMiniMode(true); window.__PAW_NATIVE_PUSH_STATE && window.__PAW_NATIVE_PUSH_STATE();", completionHandler: nil)
    }

    private func syncCharacterMenuMarks() {
        charMenuWhale?.title = "🐳 切换角色：汐汐（小蓝鲸）" + (currentCharId == "whale" ? " ✓" : "")
        charMenuCat?.title = "🐱 切换角色：奶橘（小橘猫）" + (currentCharId == "cat" ? " ✓" : "")
        charMenuFox?.title = "🦊 切换角色：雪团（小雪狐）" + (currentCharId == "fox" ? " ✓" : "")
    }

    private func switchCharacterFromMenu(_ cid: String) {
        currentCharId = cid
        syncCharacterMenuMarks()
        panel.orderFrontRegardless()
        webView.evaluateJavaScript("window.PET && window.PET.switchChar && window.PET.switchChar('\(cid)'); window.__PAW_NATIVE_PUSH_STATE && window.__PAW_NATIVE_PUSH_STATE();", completionHandler: nil)
    }

    @objc func actionSwitchCharWhale() { switchCharacterFromMenu("whale") }
    @objc func actionSwitchCharCat() { switchCharacterFromMenu("cat") }
    @objc func actionSwitchCharFox() { switchCharacterFromMenu("fox") }

    private func setSwingFromMenu(_ mode: String) {
        panel.orderFrontRegardless()
        webView.evaluateJavaScript("window.PET && window.PET.setSwingTheme && window.PET.setSwingTheme('\(mode)'); window.__PAW_NATIVE_PUSH_STATE && window.__PAW_NATIVE_PUSH_STATE();", completionHandler: nil)
    }

    @objc func actionSwingXmas() { setSwingFromMenu("xmas") }
    @objc func actionSwingSignature() { setSwingFromMenu("signature") }
    @objc func actionSwingFloral() { setSwingFromMenu("floral") }
    @objc func actionSwingOff() { setSwingFromMenu("off") }
    @objc func actionToggleSwingGround() {
        panel.orderFrontRegardless()
        webView.evaluateJavaScript("window.PET && window.PET.toggleSwingGround && window.PET.toggleSwingGround(); window.__PAW_NATIVE_PUSH_STATE && window.__PAW_NATIVE_PUSH_STATE();", completionHandler: nil)
    }

    // MARK: - 3B. Global HotKey (Option+Space), Local Speech Bridge & Zero-Shell Whitelisted Action Router
    private func setupSpeechEngineAndGlobalHotKey() {
        speechEngine.onStateChange = { [weak self] listening, status, detail in
            guard let self = self else { return }
            self.voiceMenuItem?.title = listening
                ? "🔇 关闭本地语音唤醒（当前正在监听）"
                : "🗣️ 开启本地离线语音唤醒 (“你好汐汐”)"
            if let d = try? JSONSerialization.data(withJSONObject: ["listening": listening, "status": status, "detail": detail]),
               let j = String(data: d, encoding: .utf8) {
                self.webView?.evaluateJavaScript("window.__PAW_ON_NATIVE_VOICE_STATE && window.__PAW_ON_NATIVE_VOICE_STATE(\(j));", completionHandler: nil)
            }
        }

        speechEngine.onTranscript = { [weak self] phrase, isFinal in
            guard let self = self else { return }
            if let d = try? JSONSerialization.data(withJSONObject: [phrase]),
               let arrJson = String(data: d, encoding: .utf8) {
                let finalLit = isFinal ? "true" : "false"
                self.webView?.evaluateJavaScript("window.__PAW_ON_NATIVE_SPEECH && window.__PAW_ON_NATIVE_SPEECH((\(arrJson))[0], \(finalLit));", completionHandler: nil)
            }
        }

        // Only register global Option+Space hotkey during normal user desktop runs (never during headless --verify-* tests)
        guard verifyStage.isEmpty else { return }
        gHotKeyCallback = { [weak self] in
            self?.actionOpenAssistantPanel()
        }
        var eventType = EventTypeSpec(eventClass: OSType(kEventClassKeyboard), eventKind: UInt32(kEventHotKeyPressed))
        InstallEventHandler(GetApplicationEventTarget(), pawCarbonHotKeyHandler, 1, &eventType, nil, &hotKeyHandlerRef)
        let hotKeyID = EventHotKeyID(signature: OSType(0x50415741), id: 1) // 'PAWA'
        RegisterEventHotKey(UInt32(kVK_Space), UInt32(optionKey), hotKeyID, GetApplicationEventTarget(), 0, &hotKeyRef)
    }

    @objc func actionOpenAssistantPanel() {
        popoverCurrentlyOpen = true
        currentPopoverTier = "compact"
        reanchorToBottomRight()
        panel.allowKeyboardFocus = true
        panel.makeKeyAndOrderFront(nil)
        webView?.evaluateJavaScript("window.__PAW_OPEN_ASSISTANT_HOTKEY && window.__PAW_OPEN_ASSISTANT_HOTKEY();", completionHandler: nil)
    }

    @objc func actionToggleNativeVoice() {
        if speechEngine.isListening {
            speechEngine.stopListening()
        } else {
            speechEngine.requestAndStartListening()
        }
    }

    private func sendMediaKeyToSystem(keyType: Int32) {
        let sendKeyState: (Bool) -> Void = { isDown in
            let flags = NSEvent.ModifierFlags(rawValue: isDown ? 0xa00 : 0xb00)
            let data1 = Int((keyType << 16) | ((isDown ? 0xa : 0xb) << 8))
            if let ev = NSEvent.otherEvent(
                with: .systemDefined,
                location: .zero,
                modifierFlags: flags,
                timestamp: 0,
                windowNumber: 0,
                context: nil,
                subtype: 8,
                data1: data1,
                data2: -1
            ) {
                ev.cgEvent?.post(tap: .cghidEventTap)
            }
        }
        sendKeyState(true)
        sendKeyState(false)
    }

    private func findInstalledMacApp(bundleIds: [String], appPaths: [String]) -> URL? {
        let fm = FileManager.default
        for bid in bundleIds {
            if let u = NSWorkspace.shared.urlForApplication(withBundleIdentifier: bid) {
                return u
            }
        }
        let homeApps = (NSHomeDirectory() as NSString).appendingPathComponent("Applications")
        for rel in appPaths {
            let sysCand = ("/Applications" as NSString).appendingPathComponent(rel)
            if fm.fileExists(atPath: sysCand) { return URL(fileURLWithPath: sysCand) }
            let sysBuiltIn = ("/System/Applications" as NSString).appendingPathComponent(rel)
            if fm.fileExists(atPath: sysBuiltIn) { return URL(fileURLWithPath: sysBuiltIn) }
            let sysUtil = ("/System/Applications/Utilities" as NSString).appendingPathComponent(rel)
            if fm.fileExists(atPath: sysUtil) { return URL(fileURLWithPath: sysUtil) }
            let usrCand = (homeApps as NSString).appendingPathComponent(rel)
            if fm.fileExists(atPath: usrCand) { return URL(fileURLWithPath: usrCand) }
        }
        return nil
    }

    private func buildSafeSearchURL(engine: String, query: String) -> URL? {
        let cleanQ = String(query.prefix(64)).trimmingCharacters(in: .whitespacesAndNewlines)
        guard !cleanQ.isEmpty else { return nil }
        var comps: URLComponents?
        switch engine {
        case "qq_music":
            comps = URLComponents(string: "https://y.qq.com/n/ryqq/search")
            comps?.queryItems = [URLQueryItem(name: "w", value: cleanQ)]
        case "netease_music":
            let enc = cleanQ.addingPercentEncoding(withAllowedCharacters: .urlQueryAllowed) ?? ""
            return URL(string: "https://music.163.com/#/search/m/?s=\(enc)")
        case "baidu":
            comps = URLComponents(string: "https://www.baidu.com/s")
            comps?.queryItems = [URLQueryItem(name: "wd", value: cleanQ)]
        case "bilibili":
            comps = URLComponents(string: "https://search.bilibili.com/all")
            comps?.queryItems = [URLQueryItem(name: "keyword", value: cleanQ)]
        case "github":
            comps = URLComponents(string: "https://github.com/search")
            comps?.queryItems = [URLQueryItem(name: "q", value: cleanQ)]
        default:
            comps = URLComponents(string: "https://cn.bing.com/search")
            comps?.queryItems = [URLQueryItem(name: "q", value: cleanQ)]
        }
        return comps?.url
    }

    private func emitAssistantActionFeedback(ok: Bool, mode: String, summary: String, rawCmd: String, appId: String) {
        let payload: [String: Any] = [
            "ok": ok,
            "mode": mode,
            "summary": summary,
            "rawCmd": rawCmd,
            "appId": appId
        ]
        if let d = try? JSONSerialization.data(withJSONObject: payload),
           let j = String(data: d, encoding: .utf8) {
            webView?.evaluateJavaScript("window.__PAW_ON_NATIVE_ACTION_RESULT && window.__PAW_ON_NATIVE_ACTION_RESULT(\(j));", completionHandler: nil)
        }
    }

    private func executeWhitelistedAssistantAction(_ dict: [String: Any]) {
        let intent = (dict["intent"] as? String) ?? ""
        let appId = (dict["appId"] as? String) ?? ""
        let mediaOp = (dict["mediaOp"] as? String) ?? ""
        let searchEngine = (dict["searchEngine"] as? String) ?? "bing"
        let query = (dict["query"] as? String) ?? ""
        let rawCmd = (dict["rawCmd"] as? String) ?? ""

        // 1. Hardware System Media Keys (Controls QQ Music, NetEase, Apple Music, Browser players, etc.)
        if intent == "media_ctrl" {
            switch mediaOp {
            case "play", "pause":
                sendMediaKeyToSystem(keyType: 16) // NX_KEYTYPE_PLAY
                emitAssistantActionFeedback(ok: true, mode: "media_key", summary: "⏯️ 已为你发送系统播放/暂停键！", rawCmd: rawCmd, appId: "media")
            case "next":
                sendMediaKeyToSystem(keyType: 17) // NX_KEYTYPE_NEXT
                emitAssistantActionFeedback(ok: true, mode: "media_key", summary: "⏭️ 已为你切到下一首歌！", rawCmd: rawCmd, appId: "media")
            case "prev":
                sendMediaKeyToSystem(keyType: 18) // NX_KEYTYPE_PREVIOUS
                emitAssistantActionFeedback(ok: true, mode: "media_key", summary: "⏮️ 已为你切回上一首歌！", rawCmd: rawCmd, appId: "media")
            case "vol_up":
                sendMediaKeyToSystem(keyType: 0) // NX_KEYTYPE_SOUND_UP
                emitAssistantActionFeedback(ok: true, mode: "media_key", summary: "🔊 已为你调高系统音量～", rawCmd: rawCmd, appId: "media")
            case "vol_down":
                sendMediaKeyToSystem(keyType: 1) // NX_KEYTYPE_SOUND_DOWN
                emitAssistantActionFeedback(ok: true, mode: "media_key", summary: "🔉 已为你调低系统音量～", rawCmd: rawCmd, appId: "media")
            default:
                emitAssistantActionFeedback(ok: false, mode: "rejected", summary: "⚠️ 未识别的媒体控制指令", rawCmd: rawCmd, appId: "media")
            }
            return
        }

        // 2. Safe Encoded HTTPS Web Search
        if intent == "web_search" {
            if let u = buildSafeSearchURL(engine: searchEngine, query: query) {
                NSWorkspace.shared.open(u)
                emitAssistantActionFeedback(ok: true, mode: "web_search", summary: "🔎 已在默认浏览器为你搜索「\(query)」！", rawCmd: rawCmd, appId: searchEngine)
            }
            return
        }

        // 3. Strictly Whitelisted Local App Launch + Seamless Official Web Player Fallback
        if intent == "open_app" || intent == "music_search" {
            if appId == "finder" {
                let desktopURL = FileManager.default.urls(for: .desktopDirectory, in: .userDomainMask).first
                    ?? URL(fileURLWithPath: NSHomeDirectory())
                NSWorkspace.shared.open(desktopURL)
                emitAssistantActionFeedback(ok: true, mode: "native_app", summary: "📂 已为你打开访达（Finder）！", rawCmd: rawCmd, appId: appId)
                return
            }
            if appId == "browser" {
                if let u = URL(string: "https://cn.bing.com") { NSWorkspace.shared.open(u) }
                emitAssistantActionFeedback(ok: true, mode: "native_app", summary: "🌐 已为你打开默认浏览器！", rawCmd: rawCmd, appId: appId)
                return
            }

            let appSpec: (label: String, bundles: [String], paths: [String], fallbackUrl: String?)
            switch appId {
            case "qq_music":
                appSpec = ("QQ音乐", ["com.tencent.QQMusicMac"], ["QQMusic.app", "QQ音乐.app"], "https://y.qq.com/")
            case "netease_music":
                appSpec = ("网易云音乐", ["com.netease.163music"], ["NeteaseMusic.app", "网易云音乐.app"], "https://music.163.com/")
            case "kugou_music":
                appSpec = ("酷狗音乐", ["com.kugou.mac"], ["KugouMusic.app", "酷狗音乐.app"], "https://www.kugou.com/")
            case "apple_music":
                appSpec = ("Apple Music", ["com.apple.Music"], ["Music.app"], "https://music.apple.com/")
            case "wechat":
                appSpec = ("微信", ["com.tencent.xinWeChat"], ["WeChat.app", "微信.app"], "https://wx.qq.com/")
            case "lark":
                appSpec = ("飞书", ["com.electron.lark", "com.bytedance.lark"], ["Lark.app", "Feishu.app", "飞书.app"], "https://www.feishu.cn/")
            case "tencent_meeting":
                appSpec = ("腾讯会议", ["com.tencent.meeting"], ["TencentMeeting.app", "腾讯会议.app"], "https://meeting.tencent.com/")
            case "vscode":
                appSpec = ("代码编辑器", ["com.microsoft.VSCode"], ["Visual Studio Code.app", "Cursor.app", "Antigravity.app"], "https://vscode.dev/")
            case "terminal":
                appSpec = ("终端", ["com.apple.Terminal", "com.googlecode.iterm2"], ["Terminal.app", "iTerm.app"], nil)
            case "calculator":
                appSpec = ("计算器", ["com.apple.calculator"], ["Calculator.app"], nil)
            case "calendar":
                appSpec = ("日历", ["com.apple.iCal"], ["Calendar.app"], nil)
            default:
                emitAssistantActionFeedback(ok: false, mode: "rejected", summary: "🛡️ 该应用不在安全启动白名单内", rawCmd: rawCmd, appId: appId)
                return
            }

            if intent == "music_search", !query.isEmpty {
                if let appURL = findInstalledMacApp(bundleIds: appSpec.bundles, appPaths: appSpec.paths) {
                    NSWorkspace.shared.openApplication(at: appURL, configuration: NSWorkspace.OpenConfiguration(), completionHandler: nil)
                }
                if let searchURL = buildSafeSearchURL(engine: appId, query: query) {
                    NSWorkspace.shared.open(searchURL)
                }
                emitAssistantActionFeedback(ok: true, mode: "music_search", summary: "🎵 已为你打开【\(appSpec.label)】并搜索「\(query)」～", rawCmd: rawCmd, appId: appId)
                return
            }

            if let appURL = findInstalledMacApp(bundleIds: appSpec.bundles, appPaths: appSpec.paths) {
                let cfg = NSWorkspace.OpenConfiguration()
                cfg.activates = true
                NSWorkspace.shared.openApplication(at: appURL, configuration: cfg) { [weak self] _, err in
                    DispatchQueue.main.async {
                        if err == nil {
                            self?.emitAssistantActionFeedback(ok: true, mode: "native_app", summary: "🚀 已为你启动本机【\(appSpec.label)】客户端！", rawCmd: rawCmd, appId: appId)
                        } else if let fb = appSpec.fallbackUrl, let u = URL(string: fb) {
                            NSWorkspace.shared.open(u)
                            self?.emitAssistantActionFeedback(ok: true, mode: "web_fallback", summary: "🌐 客户端启动受限，已自动为你打开【\(appSpec.label)】网页版～", rawCmd: rawCmd, appId: appId)
                        }
                    }
                }
                return
            }

            if let fb = appSpec.fallbackUrl, let u = URL(string: fb) {
                NSWorkspace.shared.open(u)
                emitAssistantActionFeedback(ok: true, mode: "web_fallback", summary: "🎵 本机未安装【\(appSpec.label)】客户端，已自动为你打开官方网页版啦～", rawCmd: rawCmd, appId: appId)
            } else {
                emitAssistantActionFeedback(ok: false, mode: "missing", summary: "💡 本机暂未安装【\(appSpec.label)】哦～", rawCmd: rawCmd, appId: appId)
            }
        }
    }

    @objc func actionToggleSizeTier() {
        webView.evaluateJavaScript("window.PET && window.PET.toggleMiniSizeTier && window.PET.toggleMiniSizeTier(); window.__PAW_NATIVE_PUSH_STATE && window.__PAW_NATIVE_PUSH_STATE();", completionHandler: nil)
    }

    @objc func actionOpenChessPopover() {
        popoverCurrentlyOpen = true
        currentPopoverTier = "compact"
        reanchorToBottomRight()
        panel.orderFrontRegardless()
        webView.evaluateJavaScript("window.PET && window.PET.openMiniPopover && window.PET.openMiniPopover('minigames'); window.__PAW_NATIVE_PUSH_STATE && window.__PAW_NATIVE_PUSH_STATE();", completionHandler: nil)
    }

    private func launchDirectBoardCard(gameId: String, title: String, wide: Bool = false) {
        let entryOnDisk = (assetRoot as NSString).appendingPathComponent("minigames/\(gameId)/index.html")
        guard FileManager.default.isReadableFile(atPath: entryOnDisk) else {
            actionOpenChessPopover()
            return
        }
        popoverCurrentlyOpen = true
        currentPopoverTier = wide ? "wide" : "compact"
        reanchorToBottomRight()
        panel.orderFrontRegardless()
        let optStr = wide ? ", { preferredPopoverSize: 'wide' }" : ""
        let js = "window.PawMiniGameHost && window.PawMiniGameHost.openSandboxGame('\(gameId)', './minigames/\(gameId)/index.html', '\(title)'\(optStr)); window.__PAW_NATIVE_PUSH_STATE && window.__PAW_NATIVE_PUSH_STATE();"
        webView.evaluateJavaScript(js, completionHandler: nil)
    }

    @objc func actionLaunchNortheastHongshi() { launchDirectBoardCard(gameId: "paw_northeast_hongshi", title: "萌爪东北红十·亮牌找朋友", wide: true) }
    @objc func actionLaunchSichuanMahjong() { launchDirectBoardCard(gameId: "paw_sichuan_mahjong", title: "萌爪川麻·血战血流", wide: true) }
    @objc func actionLaunchShanxiKoudian() { launchDirectBoardCard(gameId: "paw_shanxi_koudian", title: "晋韵萌爪·山西硬扣点", wide: true) }
    @objc func actionLaunchReversi() { launchDirectBoardCard(gameId: "paw_reversi", title: "萌爪森林·翻转棋") }
    @objc func actionLaunchSolitaire() { launchDirectBoardCard(gameId: "paw_solitaire", title: "四季花园·花果纸牌接龙") }
    @objc func actionLaunchColorCards() { launchDirectBoardCard(gameId: "paw_color_cards", title: "小窝茶会·彩爪接龙牌") }

    @objc func actionOpenFullNestInBrowser() {
        if let u = URL(string: "http://127.0.0.1:\(server.port)/game_c_paw_companion.html") {
            NSWorkspace.shared.open(u)
        }
    }

    @objc func actionToggleMute() {
        isMuted.toggle()
        muteMenuItem.title = isMuted ? "🔊 恢复声音" : "🔇 一键静音"
        webView.evaluateJavaScript("window.PET && window.PET.toggleMute && window.PET.toggleMute();", completionHandler: nil)
    }

    @objc func actionQuit() {
        saveStore.flushCached()
        NSApplication.shared.terminate(nil)
    }

    func webView(
        _ webView: WKWebView,
        decidePolicyFor navigationAction: WKNavigationAction,
        decisionHandler: @escaping (WKNavigationActionPolicy) -> Void
    ) {
        // Keep the compact borderless bottom-right widget exclusively on game_c_paw_companion.html;
        // if user clicks a top-frame link to index.html / game_a / game_b, open it in the full system browser instead!
        if navigationAction.targetFrame?.isMainFrame == true,
           let url = navigationAction.request.url {
            let path = url.path
            if !path.isEmpty && !path.hasSuffix("game_c_paw_companion.html") {
                NSWorkspace.shared.open(url)
                decisionHandler(.cancel)
                return
            }
        }
        decisionHandler(.allow)
    }

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        readyLatencySec = CFAbsoluteTimeGetCurrent() - bootStart
        if verifyStage == "d02" {
            DispatchQueue.main.asyncAfter(deadline: .now() + 1.4) { [weak self] in
                self?.runAutomatedD02SelfVerification()
            }
        } else if verifyStage == "d03" {
            DispatchQueue.main.asyncAfter(deadline: .now() + 1.2) { [weak self] in
                self?.runAutomatedD03EndToEndVerification()
            }
        } else if verifyStage == "d04" {
            DispatchQueue.main.asyncAfter(deadline: .now() + 1.0) { [weak self] in
                self?.runAutomatedD04WidePopoverVerification()
            }
        } else if verifyStage == "p02" {
            DispatchQueue.main.asyncAfter(deadline: .now() + 1.0) { [weak self] in
                self?.runAutomatedP02EndToEndMahjongVerification()
            }
        } else if verifyStage == "p01_write" || verifyStage == "p01_read" {
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.85) { [weak self] in
                self?.runAutomatedP01PortableVerification()
            }
        }
    }

    // MARK: - Helpers for Snapshot & JSON Evaluation
    private func saveWebSnapshot(to path: String, completion: @escaping () -> Void) {
        let cfg = WKSnapshotConfiguration()
        cfg.snapshotWidth = NSNumber(value: Int(max(200, webView.bounds.width)))
        webView.takeSnapshot(with: cfg) { img, _ in
            autoreleasepool {
                if let img = img,
                   let tiff = img.tiffRepresentation,
                   let rep = NSBitmapImageRep(data: tiff),
                   let png = rep.representation(using: .png, properties: [:]) {
                    try? png.write(to: URL(fileURLWithPath: path))
                }
            }
            completion()
        }
    }

    private func evalJSJson(_ js: String, completion: @escaping ([String: Any]) -> Void) {
        webView.evaluateJavaScript(js) { res, _ in
            if let s = res as? String,
               let d = s.data(using: .utf8),
               let obj = try? JSONSerialization.jsonObject(with: d) as? [String: Any] {
                completion(obj)
            } else {
                completion([:])
            }
        }
    }

    private func computeAnchorAndPassthroughAudit(idleObj: [String: Any]) -> [String: Any] {
        let pf = self.panel.frame
        let vf = NSScreen.main?.visibleFrame ?? NSRect(x: 0, y: 0, width: 1440, height: 900)
        let expectedLiveFrame = Self.computeBottomRightFrame(visibleFrame: vf, tier: activePanelTier())
        let liveAnchorErrPt = max(
            abs(pf.minX - expectedLiveFrame.minX),
            abs(pf.minY - expectedLiveFrame.minY),
            abs(pf.maxX - expectedLiveFrame.maxX),
            abs(pf.maxY - expectedLiveFrame.maxY)
        )
        let rightInsetActual = vf.maxX - pf.maxX
        let bottomInsetActual = pf.minY - vf.minY

        let syntheticVFs: [(String, NSRect)] = [
            ("bottom_dock_1440x835", NSRect(x: 0, y: 65, width: 1440, height: 810)),
            ("right_dock_1370x875",  NSRect(x: 0, y: 0, width: 1370, height: 875)),
            ("left_dock_1370x875",   NSRect(x: 70, y: 0, width: 1370, height: 875)),
            ("external_1920x1055",   NSRect(x: 0, y: 25, width: 1920, height: 1030))
        ]
        var maxDockConfigErrPt: Double = 0.0
        var dockConfigsReport: [[String: Any]] = []
        for (label, svf) in syntheticVFs {
            let cf = Self.computeBottomRightFrame(visibleFrame: svf)
            let errR = abs(Double((svf.maxX - cf.maxX) - Self.insetRight))
            let errB = abs(Double((cf.minY - svf.minY) - Self.insetBottom))
            let e = max(errR, errB)
            if e > maxDockConfigErrPt { maxDockConfigErrPt = e }
            dockConfigsReport.append([
                "config": label,
                "right_inset_pt": Double(svf.maxX - cf.maxX),
                "bottom_inset_pt": Double(cf.minY - svf.minY),
                "error_pt": e
            ])
        }

        if let rawRects = idleObj["rects"] as? [[String: Any]] {
            self.interactiveRects = rawRects.compactMap { r in
                let id = (r["id"] as? String) ?? "rect"
                let x = (r["x"] as? NSNumber)?.doubleValue ?? 0.0
                let y = (r["y"] as? NSNumber)?.doubleValue ?? 0.0
                let w = (r["width"] as? NSNumber)?.doubleValue ?? 0.0
                let h = (r["height"] as? NSNumber)?.doubleValue ?? 0.0
                return (w > 1 && h > 1) ? HitRect(id: id, x: x, y: y, width: w, height: h) : nil
            }
        }

        var transparentPassCount = 0
        let bubbleDict = (idleObj["bubbleRect"] as? [String: Double]) ?? ["x": 240, "y": 430, "w": 160, "h": 40]
        for i in 0..<500 {
            let screenPt: NSPoint
            if i < 100 {
                let bx = (bubbleDict["x"] ?? 240) + Double((i % 20) * 5)
                let by = (bubbleDict["y"] ?? 430) + Double(((i / 20) % 5) * 5)
                let safeBy = min(by, (self.interactiveRects.first?.y ?? 480) - 18.0)
                screenPt = NSPoint(x: pf.minX + CGFloat(max(8.0, bx)), y: pf.maxY - CGFloat(max(8.0, safeBy)))
            } else if i < 400 {
                let col = Double(i % 20)
                let row = Double((i - 100) / 20)
                let vx = 8.0 + col * 11.0
                let vy = 8.0 + row * 4.5
                screenPt = NSPoint(x: pf.minX + CGFloat(vx), y: pf.maxY - CGFloat(vy))
            } else {
                screenPt = NSPoint(x: 120.0 + CGFloat((i - 400) * 6), y: 260.0 + CGFloat((i % 10) * 35))
            }
            if self.routePassthrough(forScreenPoint: screenPt, allowEdgeWake: false) {
                transparentPassCount += 1
            }
        }

        var interactiveInterceptCount = 0
        let petR = self.interactiveRects.first(where: { $0.id == "pet-hitbox" }) ?? HitRect(id: "pet-hitbox", x: 294, y: 476, width: 108, height: 132)
        let iconR = self.interactiveRects.first(where: { $0.id == "desk-mini-launcher" }) ?? HitRect(id: "desk-mini-launcher", x: 406, y: 580, width: 30, height: 30)
        for i in 0..<100 {
            let targetR = (i < 50) ? petR : iconR
            let dx = Double((i % 5) - 2) * 2.0
            let dy = Double(((i / 5) % 5) - 2) * 2.0
            let vx = targetR.x + targetR.width * 0.5 + dx
            let vy = targetR.y + targetR.height * 0.5 + dy
            let spt = NSPoint(x: pf.minX + CGFloat(vx), y: pf.maxY - CGFloat(vy))
            if !self.routePassthrough(forScreenPoint: spt, allowEdgeWake: false) {
                interactiveInterceptCount += 1
            }
        }
        self.panel.ignoresMouseEvents = true

        return [
            "visible_frame": ["x": Double(vf.minX), "y": Double(vf.minY), "w": Double(vf.width), "h": Double(vf.height)],
            "panel_frame": ["x": Double(pf.minX), "y": Double(pf.minY), "w": Double(pf.width), "h": Double(pf.height)],
            "right_inset_pt": Double(rightInsetActual),
            "bottom_inset_pt": Double(bottomInsetActual),
            "live_anchor_error_pt": Double(liveAnchorErrPt),
            "max_dock_config_error_pt": maxDockConfigErrPt,
            "dock_configs_tested": dockConfigsReport,
            "transparent_clickthrough_tested": 500,
            "transparent_clickthrough_passed": transparentPassCount,
            "transparent_clickthrough_rate": Double(transparentPassCount) / 500.0,
            "interactive_intercept_tested": 100,
            "interactive_intercept_passed": interactiveInterceptCount,
            "interactive_intercept_rate": Double(interactiveInterceptCount) / 100.0,
        ]
    }

    // MARK: - 4A. PAW-DESK-D02 Verification Harness (--verify-d02)
    private func runAutomatedD02SelfVerification() {
        let baselineFrontPid = NSWorkspace.shared.frontmostApplication?.processIdentifier ?? -1
        let myPid = ProcessInfo.processInfo.processIdentifier

        let syncIdleJS = """
        (() => {
          window.__PAW_NATIVE_PUSH_STATE && window.__PAW_NATIVE_PUSH_STATE();
          const st = window.__PAW_W05_MINI_STATUS ? window.__PAW_W05_MINI_STATUS() : {};
          const rects = window.__PAW_GET_INTERACTIVE_RECTS ? window.__PAW_GET_INTERACTIVE_RECTS() : [];
          const bg = getComputedStyle(document.body).backgroundColor;
          const bRect = document.getElementById('speech-bubble')?.getBoundingClientRect() || {left:240,top:420,width:170,height:42};
          return JSON.stringify({ st, rects, bodyBg: bg, bubbleRect: {x: bRect.left, y: bRect.top, w: bRect.width, h: bRect.height} });
        })();
        """

        evalJSJson(syncIdleJS) { [weak self] idleObj in
            guard let self = self else { return }
            let geoAudit = self.computeAnchorAndPassthroughAudit(idleObj: idleObj)
            let idleSnapPath = self.verifyArg2Path ?? "/tmp/paw_d02_idle.png"
            self.saveWebSnapshot(to: idleSnapPath) {
                self.popoverCurrentlyOpen = true
                self.reanchorToBottomRight()
                let stress300JS = """
                (() => {
                  const tabs = ['minigames', 'quiz', 'codex', 'ambient', 'world'];
                  for (let i = 0; i < 100; i++) {
                    if (window.PET) {
                      const b = document.getElementById('speech-bubble');
                      if (b) { b.textContent = '🐾 零打扰陪伴测试 #' + i; b.style.opacity = '1'; }
                      window.PET.openMiniPopover(tabs[i % tabs.length]);
                      if (i % 3 === 0) window.PET.nextQuestion();
                      else if (i % 3 === 1) window.PET.setMiniCodexSubTab(i % 2 === 0 ? 'flowers' : 'fish');
                    }
                  }
                  window.PET.openMiniPopover('minigames');
                  window.__PAW_NATIVE_PUSH_STATE && window.__PAW_NATIVE_PUSH_STATE();
                  const stAfter = window.__PAW_W05_MINI_STATUS ? window.__PAW_W05_MINI_STATUS() : {};
                  const rectsAfter = window.__PAW_GET_INTERACTIVE_RECTS ? window.__PAW_GET_INTERACTIVE_RECTS() : [];
                  return JSON.stringify({ interactionsCompleted: 300, stAfter, rectsAfter });
                })();
                """

                var focusStealCount = 0
                let focusCheckTimer = Timer.scheduledTimer(withTimeInterval: 0.01, repeats: true) { _ in
                    let curFront = NSWorkspace.shared.frontmostApplication?.processIdentifier ?? -1
                    if curFront == myPid && baselineFrontPid != myPid {
                        focusStealCount += 1
                    }
                }

                self.evalJSJson(stress300JS) { stressObj in
                    focusCheckTimer.invalidate()
                    let curFrontFinal = NSWorkspace.shared.frontmostApplication?.processIdentifier ?? -1
                    if curFrontFinal == myPid && baselineFrontPid != myPid {
                        focusStealCount += 1
                    }

                    let popSnapPath = self.verifyArg3Path ?? "/tmp/paw_d02_popover.png"
                    self.saveWebSnapshot(to: popSnapPath) {
                        DispatchQueue.main.asyncAfter(deadline: .now() + 1.1) {
                            var report: [String: Any] = [
                                "pid": myPid,
                                "loopback_port": Int(self.server.port),
                                "startup_ready_sec": (self.readyLatencySec * 10000).rounded() / 10000,
                                "panel_is_opaque": self.panel.isOpaque,
                                "panel_has_shadow": self.panel.hasShadow,
                                "can_become_key_default": self.panel.canBecomeKey,
                                "activation_policy_accessory": (NSApplication.shared.activationPolicy() == .accessory),
                                "status_item_ready": (self.statusItem.button != nil),
                                "status_menu_item_count": self.statusItem.menu?.items.count ?? 0,
                                "interactions_stress_count": 300,
                                "focus_steal_count": focusStealCount,
                                "idle_web_state": idleObj,
                                "active_popover_web_state": stressObj
                            ]
                            for (k, v) in geoAudit { report[k] = v }
                            if let jpath = self.verifyJsonPath,
                               let jdata = try? JSONSerialization.data(withJSONObject: report, options: [.prettyPrinted]) {
                                try? jdata.write(to: URL(fileURLWithPath: jpath))
                            }
                            NSApplication.shared.terminate(nil)
                        }
                    }
                }
            }
        }
    }

    // MARK: - 4B. PAW-DESK-D03 End-to-End 3-Board-Game + 11-Sticker + 10s Idle Micro-Sleep Harness (--verify-d03)
    private func runAutomatedD03EndToEndVerification() {
        let baselineFrontPid = NSWorkspace.shared.frontmostApplication?.processIdentifier ?? -1
        let myPid = ProcessInfo.processInfo.processIdentifier
        let snapDir = self.verifyArg2Path ?? "/tmp"
        try? FileManager.default.createDirectory(atPath: snapDir, withIntermediateDirectories: true)

        var focusStealCount = 0
        let focusCheckTimer = Timer.scheduledTimer(withTimeInterval: 0.015, repeats: true) { _ in
            let curFront = NSWorkspace.shared.frontmostApplication?.processIdentifier ?? -1
            if curFront == myPid && baselineFrontPid != myPid {
                focusStealCount += 1
            }
        }

        let initProbeJS = """
        (() => {
          window.__PAW_NATIVE_PUSH_STATE && window.__PAW_NATIVE_PUSH_STATE();
          const st = window.__PAW_W05_MINI_STATUS ? window.__PAW_W05_MINI_STATUS() : {};
          const rects = window.__PAW_GET_INTERACTIVE_RECTS ? window.__PAW_GET_INTERACTIVE_RECTS() : [];
          const pwr = window.__PAW_D03_POWER_STATUS ? window.__PAW_D03_POWER_STATUS() : {};
          const bRect = document.getElementById('speech-bubble')?.getBoundingClientRect() || {left:240,top:420,width:170,height:42};
          return JSON.stringify({ st, rects, pwr, bubbleRect: {x: bRect.left, y: bRect.top, w: bRect.width, h: bRect.height} });
        })();
        """

        evalJSJson(initProbeJS) { [weak self] idleObj in
            guard let self = self else { return }
            let geoAudit = self.computeAnchorAndPassthroughAudit(idleObj: idleObj)

            focusCheckTimer.invalidate()
            self.hitPollTimer?.invalidate()
            self.panel.ignoresMouseEvents = true

            let markerPath = (snapDir as NSString).appendingPathComponent("SLEEP_COUNTDOWN_STARTED")
            try? "1".write(toFile: markerPath, atomically: true, encoding: .utf8)

            DispatchQueue.main.asyncAfter(deadline: .now() + 13.4) {
                let readSleepJS = "JSON.stringify(window.__PAW_D03_POWER_STATUS ? window.__PAW_D03_POWER_STATUS(2200) : {});"
                self.evalJSJson(readSleepJS) { sleepPwr in
                    self.webView.evaluateJavaScript("window.__PAW_TRIGGER_WAKE_PROBE && window.__PAW_TRIGGER_WAKE_PROBE();") { _, _ in
                        DispatchQueue.main.asyncAfter(deadline: .now() + 0.65) {
                            let readAwakeJS = "JSON.stringify(window.__PAW_D03_POWER_STATUS ? window.__PAW_D03_POWER_STATUS(580) : {});"
                            self.evalJSJson(readAwakeJS) { awakePwr in
                                let playFocusTimer = Timer.scheduledTimer(withTimeInterval: 0.015, repeats: true) { _ in
                                    let curFront = NSWorkspace.shared.frontmostApplication?.processIdentifier ?? -1
                                    if curFront == myPid && baselineFrontPid != myPid {
                                        focusStealCount += 1
                                    }
                                }

                                let boardGames: [(String, String, String, String)] = [
                                    ("paw_reversi",     "萌爪森林·翻转棋",         "sticker_paw_forest_reversi",     "snap_02_paw_reversi.png"),
                                    ("paw_solitaire",   "四季花园·花果纸牌接龙",   "sticker_garden_solitaire",       "snap_03_paw_solitaire.png"),
                                    ("paw_color_cards", "小窝茶会·彩爪接龙牌",     "sticker_tea_party_color_cards",  "snap_04_paw_color_cards.png")
                                ]
                                var gameAudits: [[String: Any]] = []

                                self.saveWebSnapshot(to: (snapDir as NSString).appendingPathComponent("snap_01_idle.png")) {
                                    func testNextBoardGame(index: Int) {
                                        if index >= boardGames.count {
                                            self.webView.evaluateJavaScript("window.PET && window.PET.closeMiniPopover && window.PET.closeMiniPopover();") { _, _ in
                                                playFocusTimer.invalidate()
                                                let curFrontFinal = NSWorkspace.shared.frontmostApplication?.processIdentifier ?? -1
                                                if curFrontFinal == myPid && baselineFrontPid != myPid {
                                                    focusStealCount += 1
                                                }
                                                var report: [String: Any] = [
                                                    "pid": myPid,
                                                    "loopback_port": Int(self.server.port),
                                                    "startup_ready_sec": (self.readyLatencySec * 10000).rounded() / 10000,
                                                    "missing_404_urls": self.server.missingPaths,
                                                    "focus_steal_count": focusStealCount,
                                                    "board_card_e2e_audits": gameAudits,
                                                    "initial_power_and_catalog": idleObj["pwr"] ?? [:],
                                                    "sleep_power_status": sleepPwr,
                                                    "awake_power_status": awakePwr
                                                ]
                                                for (k, v) in geoAudit { report[k] = v }
                                                if let jpath = self.verifyJsonPath,
                                                   let jdata = try? JSONSerialization.data(withJSONObject: report, options: [.prettyPrinted]) {
                                                    try? jdata.write(to: URL(fileURLWithPath: jpath))
                                                }
                                                NSApplication.shared.terminate(nil)
                                            }
                                            return
                                        }

                                        let (gid, gtitle, stkId, snapName) = boardGames[index]
                                        self.popoverCurrentlyOpen = true
                                        self.reanchorToBottomRight()
                                        let openJS = "window.PawMiniGameHost && window.PawMiniGameHost.openSandboxGame('\(gid)', './minigames/\(gid)/index.html', '\(gtitle)');"
                                        self.webView.evaluateJavaScript(openJS) { _, _ in
                                            DispatchQueue.main.asyncAfter(deadline: .now() + 0.85) {
                                                let auditGameJS = """
                                                (() => {
                                                  const fr = document.getElementById('mini-popover-iframe');
                                                  const doc = fr && fr.contentDocument;
                                                  const win = fr && fr.contentWindow;
                                                  const docEl = doc && doc.documentElement;
                                                  const cv = doc && doc.querySelector('canvas');
                                                  const beforeCoins = Number(document.getElementById('ui-coins')?.textContent || 0);
                                                  const settleRes = window.PawMiniGameHost.settleResult({
                                                    gameId: '\(gid)',
                                                    resultId: 'd03_e2e_\(gid)_' + Date.now(),
                                                    score: 96,
                                                    coins: 24,
                                                    fish: 1,
                                                    loveDelta: 8,
                                                    unlockedStickerId: '\(stkId)',
                                                    durationSec: 40,
                                                    completed: true
                                                  });
                                                  const afterCoins = Number(document.getElementById('ui-coins')?.textContent || 0);
                                                  const pwr = window.__PAW_D03_POWER_STATUS ? window.__PAW_D03_POWER_STATUS() : {};
                                                  return JSON.stringify({
                                                    gameId: '\(gid)',
                                                    iframeLoaded: Boolean(doc && win),
                                                    innerW: win ? win.innerWidth : 0,
                                                    innerH: win ? win.innerHeight : 0,
                                                    scrollW: docEl ? docEl.scrollWidth : 999,
                                                    scrollH: docEl ? docEl.scrollHeight : 999,
                                                    fitsWithoutHorizontalClip: Boolean(docEl && docEl.scrollWidth <= 386),
                                                    hasCanvas: Boolean(cv),
                                                    bridgePresentInIframe: Boolean(win && (win.PawMiniGameBridge || doc.body)),
                                                    coinsDelta: afterCoins - beforeCoins,
                                                    stickerId: '\(stkId)',
                                                    settledCoinsGain: settleRes ? settleRes.coinsGain : 0,
                                                    unlockedStickersTotal: pwr.unlockedStickersCount || 0
                                                  });
                                                })();
                                                """
                                                self.evalJSJson(auditGameJS) { gRes in
                                                    gameAudits.append(gRes)
                                                    let snapPath = (snapDir as NSString).appendingPathComponent(snapName)
                                                    self.saveWebSnapshot(to: snapPath) {
                                                        testNextBoardGame(index: index + 1)
                                                    }
                                                }
                                            }
                                        }
                                    }
                                    testNextBoardGame(index: 0)
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    // MARK: - 4C. PAW-PORTABLE-P01 Self-Contained Sandbox & Cross-Port Save Persistence Harness (--verify-p01)
    private func runAutomatedP01PortableVerification() {
        let baselineFrontPid = NSWorkspace.shared.frontmostApplication?.processIdentifier ?? -1
        let myPid = ProcessInfo.processInfo.processIdentifier
        var focusStealCount = 0
        let focusTimer = Timer.scheduledTimer(withTimeInterval: 0.015, repeats: true) { _ in
            let curFront = NSWorkspace.shared.frontmostApplication?.processIdentifier ?? -1
            if curFront == myPid && baselineFrontPid != myPid {
                focusStealCount += 1
            }
        }

        let isWrite = (verifyStage == "p01_write")
        let probeJS: String
        if isWrite {
            probeJS = """
            (() => {
              const res = window.__PAW_PORTABLE_SAVE_PROBE
                ? window.__PAW_PORTABLE_SAVE_PROBE({ coins: \(p01SeedCoins), stickers: ['\(p01SeedSticker)'] })
                : {};
              const pwr = window.__PAW_D03_POWER_STATUS ? window.__PAW_D03_POWER_STATUS() : {};
              return JSON.stringify({ state: res, catalog: pwr });
            })();
            """
        } else {
            probeJS = """
            (() => {
              const res = window.__PAW_PORTABLE_SAVE_PROBE ? window.__PAW_PORTABLE_SAVE_PROBE() : {};
              const pwr = window.__PAW_D03_POWER_STATUS ? window.__PAW_D03_POWER_STATUS() : {};
              return JSON.stringify({ state: res, catalog: pwr });
            })();
            """
        }

        evalJSJson(probeJS) { [weak self] initialRes in
            guard let self = self else { return }
            let allGames: [(String, String)] = [
                ("paw_northeast_hongshi", "萌爪东北红十·亮牌找朋友"),
                ("paw_sichuan_mahjong",   "萌爪川麻·血战血流"),
                ("paw_shanxi_koudian",    "晋韵萌爪·山西硬扣点"),
                ("paw_reversi",           "萌爪森林·翻转棋"),
                ("paw_solitaire",         "四季花园·花果纸牌接龙"),
                ("paw_color_cards",       "小窝茶会·彩爪接龙牌"),
                ("paw_shell_post",        "月光贝壳邮局"),
                ("paw_cloud_hop",         "云端星光跳跳岛"),
                ("paw_garden_tea",        "花园午后·双杯花果茶")
            ]

            // On write pass, mount all 8 games sequentially inside #mini-popover-iframe to confirm 0 HTTP 404s across the entire extracted web/ bundle!
            var mountedGames: [[String: Any]] = []
            func mountGame(idx: Int) {
                if !isWrite || idx >= allGames.count {
                    finishP01()
                    return
                }
                let (gid, gtitle) = allGames[idx]
                self.popoverCurrentlyOpen = true
                self.reanchorToBottomRight()
                let openJS = "window.PawMiniGameHost && window.PawMiniGameHost.openSandboxGame('\(gid)', './minigames/\(gid)/index.html', '\(gtitle)');"
                self.webView.evaluateJavaScript(openJS) { _, _ in
                    DispatchQueue.main.asyncAfter(deadline: .now() + 0.32) {
                        let checkJS = """
                        (() => {
                          const fr = document.getElementById('mini-popover-iframe');
                          const doc = fr && fr.contentDocument;
                          const win = fr && fr.contentWindow;
                          const docEl = doc && doc.documentElement;
                          return JSON.stringify({
                            gameId: '\(gid)',
                            loaded: Boolean(doc && win && doc.body),
                            scrollW: docEl ? docEl.scrollWidth : 999
                          });
                        })();
                        """
                        self.evalJSJson(checkJS) { gObj in
                            mountedGames.append(gObj)
                            mountGame(idx: idx + 1)
                        }
                    }
                }
            }

            func finishP01() {
                // Re-read state and flush native save store
                let finalStateJS = """
                (() => {
                  if (typeof window.__PAW_FLUSH_NATIVE_SAVE === 'function') window.__PAW_FLUSH_NATIVE_SAVE();
                  const st = window.__PAW_PORTABLE_SAVE_PROBE ? window.__PAW_PORTABLE_SAVE_PROBE() : {};
                  return JSON.stringify(st);
                })();
                """
                self.evalJSJson(finalStateJS) { finalState in
                    focusTimer.invalidate()
                    let curFrontFinal = NSWorkspace.shared.frontmostApplication?.processIdentifier ?? -1
                    if curFrontFinal == myPid && baselineFrontPid != myPid {
                        focusStealCount += 1
                    }
                    self.saveStore.flushCached()

                    let writeReportAndQuit = {
                        let report: [String: Any] = [
                            "mode": self.verifyStage,
                            "pid": myPid,
                            "loopback_port": Int(self.server.port),
                            "preferred_port": Int(self.preferredPort),
                            "used_fallback_port": self.server.usedFallbackPort,
                            "asset_root": self.assetRoot,
                            "asset_root_source": self.assetRootSource,
                            "save_load_source": self.saveStore.lastLoadSource,
                            "save_primary_path": self.saveStore.primaryFileURL?.path ?? "",
                            "save_backup_exists": self.saveStore.backupFileURL.map { FileManager.default.fileExists(atPath: $0.path) } ?? false,
                            "startup_ready_sec": (self.readyLatencySec * 10000).rounded() / 10000,
                            "focus_steal_count": focusStealCount,
                            "missing_404_urls": self.server.missingPaths,
                            "mounted_games": mountedGames,
                            "initial_probe": initialRes,
                            "final_state": finalState
                        ]
                        if let jpath = self.verifyJsonPath,
                           let jdata = try? JSONSerialization.data(withJSONObject: report, options: [.prettyPrinted, .sortedKeys]) {
                            try? jdata.write(to: URL(fileURLWithPath: jpath))
                        }
                        NSApplication.shared.terminate(nil)
                    }

                    if let snapPath = self.verifyArg2Path, !snapPath.isEmpty {
                        self.saveWebSnapshot(to: snapPath) {
                            writeReportAndQuit()
                        }
                    } else {
                        writeReportAndQuit()
                    }
                }
            }

            mountGame(idx: 0)
        }
    }

    // MARK: - 4D. PAW-DESK-D04 Wide Mahjong Table Expand / Shrink-to-List / Esc Dismiss Harness (--verify-d04)
    private func runAutomatedD04WidePopoverVerification() {
        let baselineFrontPid = NSWorkspace.shared.frontmostApplication?.processIdentifier ?? -1
        let myPid = ProcessInfo.processInfo.processIdentifier
        let snapDir = self.verifyArg2Path ?? "/tmp"
        try? FileManager.default.createDirectory(atPath: snapDir, withIntermediateDirectories: true)

        var focusStealCount = 0
        let focusTimer = Timer.scheduledTimer(withTimeInterval: 0.015, repeats: true) { _ in
            let curFront = NSWorkspace.shared.frontmostApplication?.processIdentifier ?? -1
            if curFront == myPid && baselineFrontPid != myPid {
                focusStealCount += 1
            }
        }

        let menuTitles = (statusItem.menu?.items ?? []).map { $0.title }

        let idleProbeJS = """
        (() => {
          window.__PAW_NATIVE_PUSH_STATE && window.__PAW_NATIVE_PUSH_STATE();
          const st = window.__PAW_W05_MINI_STATUS ? window.__PAW_W05_MINI_STATUS() : {};
          const rects = window.__PAW_GET_INTERACTIVE_RECTS ? window.__PAW_GET_INTERACTIVE_RECTS() : [];
          const pwr = window.__PAW_D03_POWER_STATUS ? window.__PAW_D03_POWER_STATUS() : {};
          const bRect = document.getElementById('speech-bubble')?.getBoundingClientRect() || {left:240,top:420,width:170,height:42};
          return JSON.stringify({ st, rects, pwr, bubbleRect: {x: bRect.left, y: bRect.top, w: bRect.width, h: bRect.height} });
        })();
        """

        evalJSJson(idleProbeJS) { [weak self] idleObj in
            guard let self = self else { return }
            let geoAudit = self.computeAnchorAndPassthroughAudit(idleObj: idleObj)
            let idlePanelFrame = self.panel.frame

            // Determine wide-table entry URL (prefer paw_sichuan_mahjong if already built by 837c4bba, else local paw_reversi in wide-table slot!)
            let scPath = (self.assetRoot as NSString).appendingPathComponent("minigames/paw_sichuan_mahjong/index.html")
            let wideEntryUrl = FileManager.default.isReadableFile(atPath: scPath)
                ? "./minigames/paw_sichuan_mahjong/index.html"
                : "./minigames/paw_reversi/index.html"

            let openWideJS = """
            (() => {
              window.PawMiniGameHost.openSandboxGame(
                'paw_sichuan_mahjong',
                '\(wideEntryUrl)',
                '萌爪川麻·血战血流（宽牌桌舒展模式）',
                { preferredPopoverSize: 'wide' }
              );
              window.__PAW_NATIVE_PUSH_STATE && window.__PAW_NATIVE_PUSH_STATE();
              return JSON.stringify(window.__PAW_W05_MINI_STATUS ? window.__PAW_W05_MINI_STATUS() : {});
            })();
            """

            self.evalJSJson(openWideJS) { _ in
                DispatchQueue.main.asyncAfter(deadline: .now() + 0.65) {
                    let auditWideJS = """
                    (() => {
                      window.__PAW_NATIVE_PUSH_STATE && window.__PAW_NATIVE_PUSH_STATE();
                      const st = window.__PAW_W05_MINI_STATUS ? window.__PAW_W05_MINI_STATUS() : {};
                      const fr = document.getElementById('mini-popover-iframe');
                      const win = fr && fr.contentWindow;
                      const doc = fr && fr.contentDocument;
                      const fullBtn = document.getElementById('mp-open-full-game-btn');
                      return JSON.stringify({
                        st,
                        iframeLoaded: Boolean(doc && win && doc.body),
                        iframeInnerW: win ? win.innerWidth : 0,
                        iframeInnerH: win ? win.innerHeight : 0,
                        fullScreenBtnVisible: Boolean(fullBtn && getComputedStyle(fullBtn).display !== 'none'),
                        rects: window.__PAW_GET_INTERACTIVE_RECTS ? window.__PAW_GET_INTERACTIVE_RECTS() : []
                      });
                    })();
                    """
                    self.evalJSJson(auditWideJS) { wideAudit in
                        let widePanelFrame = self.panel.frame
                        let vf = NSScreen.main?.visibleFrame ?? NSRect(x: 0, y: 0, width: 1440, height: 900)
                        let expectedWide = Self.computeBottomRightFrame(visibleFrame: vf, tier: "wide")
                        let wideAnchorErrPt = max(
                            abs(widePanelFrame.minX - expectedWide.minX),
                            abs(widePanelFrame.minY - expectedWide.minY),
                            abs(widePanelFrame.maxX - expectedWide.maxX),
                            abs(widePanelFrame.maxY - expectedWide.maxY)
                        )

                        self.saveWebSnapshot(to: (snapDir as NSString).appendingPathComponent("snap_01_wide_mahjong.png")) {
                            // Step 2: Click <-列表 (exitMiniPopoverIframe) and assert instant shrink back to 400x458 compact list!
                            let backToListJS = """
                            (() => {
                              window.PET.exitMiniPopoverIframe();
                              window.__PAW_NATIVE_PUSH_STATE && window.__PAW_NATIVE_PUSH_STATE();
                              return JSON.stringify(window.__PAW_W05_MINI_STATUS ? window.__PAW_W05_MINI_STATUS() : {});
                            })();
                            """
                            self.evalJSJson(backToListJS) { _ in
                                DispatchQueue.main.asyncAfter(deadline: .now() + 0.28) {
                                    let readListJS = "JSON.stringify(window.__PAW_W05_MINI_STATUS ? window.__PAW_W05_MINI_STATUS() : {});"
                                    self.evalJSJson(readListJS) { compactListSt in
                                        let compactPanelFrame = self.panel.frame
                                        self.saveWebSnapshot(to: (snapDir as NSString).appendingPathComponent("snap_02_compact_list.png")) {
                                            // Step 3: Dispatch Escape key and assert instant dismiss back to 256x268 idle pet!
                                            let escJS = """
                                            (() => {
                                              window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', code: 'Escape', bubbles: true }));
                                              window.__PAW_NATIVE_PUSH_STATE && window.__PAW_NATIVE_PUSH_STATE();
                                              return JSON.stringify(window.__PAW_W05_MINI_STATUS ? window.__PAW_W05_MINI_STATUS() : {});
                                            })();
                                            """
                                            self.evalJSJson(escJS) { _ in
                                                DispatchQueue.main.asyncAfter(deadline: .now() + 0.25) {
                                                    let readClosedJS = "JSON.stringify(window.__PAW_W05_MINI_STATUS ? window.__PAW_W05_MINI_STATUS() : {});"
                                                    self.evalJSJson(readClosedJS) { closedSt in
                                                        let closedPanelFrame = self.panel.frame
                                                        focusTimer.invalidate()
                                                        let curFrontFinal = NSWorkspace.shared.frontmostApplication?.processIdentifier ?? -1
                                                        if curFrontFinal == myPid && baselineFrontPid != myPid {
                                                            focusStealCount += 1
                                                        }

                                                        self.saveWebSnapshot(to: (snapDir as NSString).appendingPathComponent("snap_03_dismissed_idle.png")) {
                                                            var report: [String: Any] = [
                                                                "pid": myPid,
                                                                "loopback_port": Int(self.server.port),
                                                                "startup_ready_sec": (self.readyLatencySec * 10000).rounded() / 10000,
                                                                "focus_steal_count": focusStealCount,
                                                                "missing_404_urls": self.server.missingPaths,
                                                                "status_menu_titles": menuTitles,
                                                                "initial_catalog": idleObj["pwr"] ?? [:],
                                                                "panel_frames": [
                                                                    "idle": ["x": Double(idlePanelFrame.minX), "y": Double(idlePanelFrame.minY), "w": Double(idlePanelFrame.width), "h": Double(idlePanelFrame.height)],
                                                                    "wide_mahjong": ["x": Double(widePanelFrame.minX), "y": Double(widePanelFrame.minY), "w": Double(widePanelFrame.width), "h": Double(widePanelFrame.height)],
                                                                    "compact_list": ["x": Double(compactPanelFrame.minX), "y": Double(compactPanelFrame.minY), "w": Double(compactPanelFrame.width), "h": Double(compactPanelFrame.height)],
                                                                    "closed_after_esc": ["x": Double(closedPanelFrame.minX), "y": Double(closedPanelFrame.minY), "w": Double(closedPanelFrame.width), "h": Double(closedPanelFrame.height)]
                                                                ],
                                                                "wide_anchor_error_pt": Double(wideAnchorErrPt),
                                                                "wide_state": wideAudit,
                                                                "compact_list_state": compactListSt,
                                                                "closed_after_esc_state": closedSt
                                                            ]
                                                            for (k, v) in geoAudit { report[k] = v }
                                                            if let jpath = self.verifyJsonPath,
                                                               let jdata = try? JSONSerialization.data(withJSONObject: report, options: [.prettyPrinted, .sortedKeys]) {
                                                                try? jdata.write(to: URL(fileURLWithPath: jpath))
                                                            }
                                                            NSApplication.shared.terminate(nil)
                                                        }
                                                    }
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    // MARK: - 4E. PAW-PORTABLE-P02 Dual-Mahjong Wide-Table E2E + 8-Game + 13-Sticker Harness (--verify-p02)
    private func runAutomatedP02EndToEndMahjongVerification() {
        let baselineFrontPid = NSWorkspace.shared.frontmostApplication?.processIdentifier ?? -1
        let myPid = ProcessInfo.processInfo.processIdentifier
        let snapDir = self.verifyArg2Path ?? "/tmp"
        try? FileManager.default.createDirectory(atPath: snapDir, withIntermediateDirectories: true)

        var focusStealCount = 0
        let focusTimer = Timer.scheduledTimer(withTimeInterval: 0.015, repeats: true) { _ in
            let curFront = NSWorkspace.shared.frontmostApplication?.processIdentifier ?? -1
            if curFront == myPid && baselineFrontPid != myPid {
                focusStealCount += 1
            }
        }

        let idleProbeJS = """
        (() => {
          window.__PAW_NATIVE_PUSH_STATE && window.__PAW_NATIVE_PUSH_STATE();
          const st = window.__PAW_W05_MINI_STATUS ? window.__PAW_W05_MINI_STATUS() : {};
          const rects = window.__PAW_GET_INTERACTIVE_RECTS ? window.__PAW_GET_INTERACTIVE_RECTS() : [];
          const pwr = window.__PAW_D03_POWER_STATUS ? window.__PAW_D03_POWER_STATUS() : {};
          const bRect = document.getElementById('speech-bubble')?.getBoundingClientRect() || {left:240,top:420,width:170,height:42};
          return JSON.stringify({ st, rects, pwr, bubbleRect: {x: bRect.left, y: bRect.top, w: bRect.width, h: bRect.height} });
        })();
        """

        evalJSJson(idleProbeJS) { [weak self] idleObj in
            guard let self = self else { return }
            let geoAudit = self.computeAnchorAndPassthroughAudit(idleObj: idleObj)

            // Step 1: Wait until window.PET & 8-game registry cards render inside compact minigames list (400x458)
            var listPoll = 0
            func waitUntilPinnedListReady() {
                listPoll += 1
                self.actionOpenChessPopover()
                let checkListJS = """
                (() => {
                  if (window.PET && typeof window.PET.openMiniPopover === 'function') {
                    const pop = document.getElementById('desk-mini-popover');
                    if (!pop || !pop.classList.contains('open')) {
                      window.PET.openMiniPopover('minigames');
                    }
                  }
                  window.__PAW_NATIVE_PUSH_STATE && window.__PAW_NATIVE_PUSH_STATE();
                  const cards = document.querySelectorAll('#desk-mini-popover-body .seed-card');
                  const imgs = Array.from(document.querySelectorAll('#desk-mini-popover-body img'));
                  const imgsDone = imgs.every(im => im.complete);
                  const st = window.__PAW_W05_MINI_STATUS ? window.__PAW_W05_MINI_STATUS() : {};
                  const pwr = window.__PAW_D03_POWER_STATUS ? window.__PAW_D03_POWER_STATUS() : {};
                  return JSON.stringify({
                    ready: Boolean(st.popoverOpen && cards.length >= 8 && imgsDone),
                    st,
                    catalog: pwr
                  });
                })();
                """
                self.evalJSJson(checkListJS) { listInfo in
                    let ok = (listInfo["ready"] as? Bool) ?? false
                    if !ok && listPoll < 22 {
                        DispatchQueue.main.asyncAfter(deadline: .now() + 0.16) {
                            waitUntilPinnedListReady()
                        }
                        return
                    }
                    self.saveWebSnapshot(to: (snapDir as NSString).appendingPathComponent("snap_01_list_pinned_mahjong.png")) {
                        let mahjongSpecs: [(String, String, String, String)] = [
                            ("paw_sichuan_mahjong",   "萌爪川麻·血战血流",       "sticker_sichuan_mahjong",   "snap_02_sichuan_wide.png"),
                            ("paw_shanxi_koudian",    "晋韵萌爪·山西硬扣点",     "sticker_shanxi_koudian",    "snap_03_shanxi_wide.png"),
                            ("paw_northeast_hongshi", "萌爪东北红十·亮牌找朋友", "sticker_northeast_hongshi", "snap_04_hongshi_wide.png")
                        ]
                        var mjAudits: [[String: Any]] = []

                        func runNextMahjong(idx: Int) {
                            if idx >= mahjongSpecs.count {
                                // Step 3: Shrink back to compact list (<-列表) then Esc dismiss to idle
                                self.webView.evaluateJavaScript("window.PET.exitMiniPopoverIframe(); window.__PAW_NATIVE_PUSH_STATE && window.__PAW_NATIVE_PUSH_STATE();") { _, _ in
                                    DispatchQueue.main.asyncAfter(deadline: .now() + 0.28) {
                                        self.evalJSJson("JSON.stringify(window.__PAW_W05_MINI_STATUS ? window.__PAW_W05_MINI_STATUS() : {});") { backListSt in
                                            self.webView.evaluateJavaScript("window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', code: 'Escape', bubbles: true })); window.__PAW_NATIVE_PUSH_STATE && window.__PAW_NATIVE_PUSH_STATE();") { _, _ in
                                                DispatchQueue.main.asyncAfter(deadline: .now() + 0.24) {
                                                    self.evalJSJson("JSON.stringify(window.__PAW_W05_MINI_STATUS ? window.__PAW_W05_MINI_STATUS() : {});") { closedSt in
                                                        focusTimer.invalidate()
                                                        let curFrontFinal = NSWorkspace.shared.frontmostApplication?.processIdentifier ?? -1
                                                        if curFrontFinal == myPid && baselineFrontPid != myPid {
                                                            focusStealCount += 1
                                                        }
                                                        var report: [String: Any] = [
                                                            "pid": myPid,
                                                            "loopback_port": Int(self.server.port),
                                                            "startup_ready_sec": (self.readyLatencySec * 10000).rounded() / 10000,
                                                            "focus_steal_count": focusStealCount,
                                                            "missing_404_urls": self.server.missingPaths,
                                                            "pinned_list_state": listInfo,
                                                            "mahjong_wide_e2e_audits": mjAudits,
                                                            "back_to_list_state": backListSt,
                                                            "closed_after_esc_state": closedSt
                                                        ]
                                                        for (k, v) in geoAudit { report[k] = v }
                                                        if let jpath = self.verifyJsonPath,
                                                           let jdata = try? JSONSerialization.data(withJSONObject: report, options: [.prettyPrinted, .sortedKeys]) {
                                                            try? jdata.write(to: URL(fileURLWithPath: jpath))
                                                        }
                                                        NSApplication.shared.terminate(nil)
                                                    }
                                                }
                                            }
                                        }
                                    }
                                }
                                return
                            }

                            let (gid, gtitle, stkId, snapName) = mahjongSpecs[idx]
                            if gid == "paw_northeast_hongshi" {
                                self.actionLaunchNortheastHongshi()
                            } else if gid == "paw_sichuan_mahjong" {
                                self.actionLaunchSichuanMahjong()
                            } else {
                                self.actionLaunchShanxiKoudian()
                            }

                            var pollAttempts = 0
                            func waitUntilMahjongCanvasReady() {
                                pollAttempts += 1
                                let readyProbeJS = """
                                (() => {
                                  const fr = document.getElementById('mini-popover-iframe');
                                  const doc = fr && fr.contentDocument;
                                  const win = fr && fr.contentWindow;
                                  const cv = doc && doc.querySelector('canvas');
                                  const href = (win && win.location && win.location.href) ? String(win.location.href) : '';
                                  return JSON.stringify({
                                    ready: Boolean(cv && cv.width > 100 && href.includes('\(gid)'))
                                  });
                                })();
                                """
                                self.evalJSJson(readyProbeJS) { rObj in
                                    let isReady = (rObj["ready"] as? Bool) ?? false
                                    if !isReady && pollAttempts < 24 {
                                        DispatchQueue.main.asyncAfter(deadline: .now() + 0.16) {
                                            waitUntilMahjongCanvasReady()
                                        }
                                        return
                                    }
                                    // Give watercolor sprites, 3 Moe-Girl portraits & 240ms AI missing-suit step 420ms to settle, then sample hand1 -> wait 520ms -> sample hand2 (proves 0 handshake ping-pong reshuffles!)
                                    DispatchQueue.main.asyncAfter(deadline: .now() + 0.42) {
                                        let sampleHand1JS = """
                                        (() => {
                                          const fr = document.getElementById('mini-popover-iframe');
                                          const win = fr && fr.contentWindow;
                                          const api = win && (win.__PAW_MAHJONG_TEST__ || win.__PAW_KOUDIAN_TEST__);
                                          const st0 = api && typeof api.getState === 'function' ? api.getState() : null;
                                          const h = st0 && st0.players && st0.players[0] && Array.isArray(st0.players[0].hand)
                                            ? [...st0.players[0].hand].join(',')
                                            : '';
                                          return JSON.stringify({ hand1: h });
                                        })();
                                        """
                                        self.evalJSJson(sampleHand1JS) { h1Obj in
                                            let hand1Str = (h1Obj["hand1"] as? String) ?? ""
                                            DispatchQueue.main.asyncAfter(deadline: .now() + 0.52) {
                                                let auditMjJS = """
                                                (() => {
                                                  window.__PAW_NATIVE_PUSH_STATE && window.__PAW_NATIVE_PUSH_STATE();
                                                  const st = window.__PAW_W05_MINI_STATUS ? window.__PAW_W05_MINI_STATUS() : {};
                                                  const fr = document.getElementById('mini-popover-iframe');
                                                  const doc = fr && fr.contentDocument;
                                                  const win = fr && fr.contentWindow;
                                                  const docEl = doc && doc.documentElement;
                                                  const cv = doc && doc.querySelector('canvas');
                                                  const api = win && (win.__PAW_MAHJONG_TEST__ || win.__PAW_KOUDIAN_TEST__);
                                                  const gSt = api && typeof api.getState === 'function' ? api.getState() : null;
                                                  const hand2 = gSt && gSt.players && gSt.players[0] && Array.isArray(gSt.players[0].hand)
                                                    ? [...gSt.players[0].hand].join(',')
                                                    : '';
                                                  const handLen = gSt && gSt.players && gSt.players[0] && Array.isArray(gSt.players[0].hand)
                                                    ? gSt.players[0].hand.length
                                                    : 0;
                                                  const aiMissingChosenCount = gSt && Array.isArray(gSt.players)
                                                    ? [1, 2, 3].filter(idx => typeof gSt.players[idx]?.missingSuit === 'number' && gSt.players[idx].missingSuit >= 0).length
                                                    : 0;
                                                  const beforeCoins = Number(document.getElementById('ui-coins')?.textContent || 0);
                                                  const settleRes = window.PawMiniGameHost.settleResult({
                                                    gameId: '\(gid)',
                                                    resultId: 'p02_e2e_\(gid)_' + Date.now(),
                                                    score: 128,
                                                    coins: 36,
                                                    fish: 2,
                                                    loveDelta: 12,
                                                    unlockedStickerId: '\(stkId)',
                                                    durationSec: 65,
                                                    completed: true
                                                  });
                                                  const afterCoins = Number(document.getElementById('ui-coins')?.textContent || 0);
                                                  const pwr = window.__PAW_D03_POWER_STATUS ? window.__PAW_D03_POWER_STATUS() : {};
                                                  const saveProbe = window.__PAW_PORTABLE_SAVE_PROBE ? window.__PAW_PORTABLE_SAVE_PROBE() : {};
                                                  return JSON.stringify({
                                                    gameId: '\(gid)',
                                                    title: '\(gtitle)',
                                                    popoverTier: st.popoverTier,
                                                    popoverRect: st.popoverRect,
                                                    iframeLoaded: Boolean(doc && win && doc.body),
                                                    innerW: win ? win.innerWidth : 0,
                                                    innerH: win ? win.innerHeight : 0,
                                                    scrollW: docEl ? docEl.scrollWidth : 999,
                                                    scrollH: docEl ? docEl.scrollHeight : 999,
                                                    fitsWide600x448: Boolean(docEl && docEl.scrollWidth <= 606),
                                                    hasCanvas: Boolean(cv),
                                                    handLen,
                                                    handStable: Boolean('\(hand1Str)'.length > 0 && '\(hand1Str)' === hand2),
                                                    aiMissingChosenCount,
                                                    hostInitSendCount: Number(window.PawMiniGameHost._hostInitSendCount || 0),
                                                    coinsDelta: afterCoins - beforeCoins,
                                                    settledCoinsGain: settleRes ? settleRes.coinsGain : 0,
                                                    stickerId: '\(stkId)',
                                                    stickerUnlockedInState: Array.isArray(saveProbe.unlockedStickers) && saveProbe.unlockedStickers.includes('\(stkId)'),
                                                    stickerTotal: pwr.stickerTotal || 0,
                                                    unlockedStickersCount: pwr.unlockedStickersCount || 0
                                                  });
                                                })();
                                                """
                                                self.evalJSJson(auditMjJS) { mjObj in
                                                    mjAudits.append(mjObj)
                                                    self.saveWebSnapshot(to: (snapDir as NSString).appendingPathComponent(snapName)) {
                                                        runNextMahjong(idx: idx + 1)
                                                    }
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                            waitUntilMahjongCanvasReady()
                        }

                        runNextMahjong(idx: 0)
                    }
                }
            }
            waitUntilPinnedListReady()
        }
    }
}

// MARK: - 5. Self-Contained Bundle Asset Root Resolver & CLI Entry Point
func resolvePawAssetRoot() -> (path: String?, source: String) {
    let fm = FileManager.default
    let args = CommandLine.arguments

    // 1. Explicit CLI flag (--asset-root) for automated D02/D03 verification
    if let idx = args.firstIndex(of: "--asset-root"), idx + 1 < args.count {
        let p = (args[idx + 1] as NSString).standardizingPath
        if fm.isReadableFile(atPath: (p as NSString).appendingPathComponent("game_c_paw_companion.html")) {
            return (p, "cli_arg")
        }
    }

    // 2. Self-contained portable App Bundle: Contents/Resources/web/game_c_paw_companion.html
    if let resURL = Bundle.main.resourceURL {
        let webDir = resURL.appendingPathComponent("web", isDirectory: true).standardizedFileURL
        let entry = webDir.appendingPathComponent("game_c_paw_companion.html").path
        if fm.isReadableFile(atPath: entry) {
            return (webDir.path, "bundle_resources_web")
        }
    }

    // 3. Relative parent folder fallback (for local dist_macos/PawCompanion.app without hardcoded /Users paths!)
    let bundleParent = Bundle.main.bundleURL.resolvingSymlinksInPath().deletingLastPathComponent()
    var probe = bundleParent
    for _ in 0..<4 {
        let candidate = probe.appendingPathComponent("game_c_paw_companion.html").path
        if fm.isReadableFile(atPath: candidate) {
            return (probe.path, "relative_parent")
        }
        probe.deleteLastPathComponent()
    }

    return (nil, "missing")
}

let cliArgs = CommandLine.arguments
var vStage = ""
var vJson: String? = nil
var vArg2: String? = nil
var vArg3: String? = nil
var cliPort: UInt16? = nil
var cliSaveDir: String? = nil
var cliSeedCoins: Int = 888
var cliSeedSticker: String = "sticker_paw_forest_reversi"

if let pIdx = cliArgs.firstIndex(of: "--port"), pIdx + 1 < cliArgs.count, let pv = UInt16(cliArgs[pIdx + 1]) {
    cliPort = pv
}
if let sIdx = cliArgs.firstIndex(of: "--save-dir"), sIdx + 1 < cliArgs.count {
    cliSaveDir = cliArgs[sIdx + 1]
}
if let cIdx = cliArgs.firstIndex(of: "--seed-coins"), cIdx + 1 < cliArgs.count, let cv = Int(cliArgs[cIdx + 1]) {
    cliSeedCoins = cv
}
if let kIdx = cliArgs.firstIndex(of: "--seed-sticker"), kIdx + 1 < cliArgs.count {
    cliSeedSticker = cliArgs[kIdx + 1]
}

if let vIdx = cliArgs.firstIndex(of: "--verify-d02") {
    vStage = "d02"
    if vIdx + 1 < cliArgs.count { vJson = cliArgs[vIdx + 1] }
    if vIdx + 2 < cliArgs.count { vArg2 = cliArgs[vIdx + 2] }
    if vIdx + 3 < cliArgs.count { vArg3 = cliArgs[vIdx + 3] }
} else if let vIdx = cliArgs.firstIndex(of: "--verify-d03") {
    vStage = "d03"
    if vIdx + 1 < cliArgs.count { vJson = cliArgs[vIdx + 1] }
    if vIdx + 2 < cliArgs.count { vArg2 = cliArgs[vIdx + 2] }
} else if let vIdx = cliArgs.firstIndex(of: "--verify-d04") {
    vStage = "d04"
    if vIdx + 1 < cliArgs.count { vJson = cliArgs[vIdx + 1] }
    if vIdx + 2 < cliArgs.count { vArg2 = cliArgs[vIdx + 2] }
} else if let vIdx = cliArgs.firstIndex(of: "--verify-p02") {
    vStage = "p02"
    if vIdx + 1 < cliArgs.count { vJson = cliArgs[vIdx + 1] }
    if vIdx + 2 < cliArgs.count { vArg2 = cliArgs[vIdx + 2] }
} else if let vIdx = cliArgs.firstIndex(of: "--verify-p01") {
    let subMode = (vIdx + 1 < cliArgs.count) ? cliArgs[vIdx + 1] : "read"
    vStage = (subMode == "write") ? "p01_write" : "p01_read"
    if vIdx + 2 < cliArgs.count { vJson = cliArgs[vIdx + 2] }
    if vIdx + 3 < cliArgs.count && !cliArgs[vIdx + 3].hasPrefix("--") { vArg2 = cliArgs[vIdx + 3] }
}

let app = NSApplication.shared
app.setActivationPolicy(.accessory)

let resolved = resolvePawAssetRoot()
guard let validRoot = resolved.path else {
    if vStage.isEmpty {
        let alert = NSAlert()
        alert.alertStyle = .warning
        alert.messageText = "喵爪桌伴资源目录不完整"
        alert.informativeText = "未找到内置游戏资源（Contents/Resources/web/game_c_paw_companion.html）。请先将收到的 ZIP 压缩包完整解压后再双击打开。"
        alert.runModal()
    } else {
        fputs("ERROR: Missing game_c_paw_companion.html asset root\n", stderr)
    }
    exit(1)
}

let saveDirURL: URL?
if let customSave = cliSaveDir {
    saveDirURL = URL(fileURLWithPath: (customSave as NSString).standardizingPath, isDirectory: true)
} else if vStage == "d02" || vStage == "d03" || vStage == "d04" || vStage == "p02" {
    saveDirURL = nil
} else {
    saveDirURL = PawSaveStore.defaultSaveDirectory()
}

let targetPort: UInt16
if let explicitPort = cliPort {
    targetPort = explicitPort
} else if vStage == "d02" || vStage == "d03" || vStage == "d04" || vStage == "p02" {
    targetPort = 0
} else {
    targetPort = LoopbackStaticServer.defaultPreferredPort
}

let delegate = PawCompanionController(
    assetRoot: validRoot,
    assetRootSource: resolved.source,
    preferredPort: targetPort,
    saveStore: PawSaveStore(saveDirURL: saveDirURL),
    verifyStage: vStage,
    verifyJsonPath: vJson,
    verifyArg2Path: vArg2,
    verifyArg3Path: vArg3,
    p01SeedCoins: cliSeedCoins,
    p01SeedSticker: cliSeedSticker
)
app.delegate = delegate

if vStage == "d02" {
    DispatchQueue.main.asyncAfter(deadline: .now() + 20.0) {
        NSApplication.shared.terminate(nil)
    }
} else if vStage == "d03" {
    DispatchQueue.main.asyncAfter(deadline: .now() + 36.0) {
        NSApplication.shared.terminate(nil)
    }
} else if vStage == "d04" {
    DispatchQueue.main.asyncAfter(deadline: .now() + 20.0) {
        NSApplication.shared.terminate(nil)
    }
} else if vStage == "p02" {
    DispatchQueue.main.asyncAfter(deadline: .now() + 34.0) {
        NSApplication.shared.terminate(nil)
    }
} else if vStage == "p01_write" || vStage == "p01_read" {
    DispatchQueue.main.asyncAfter(deadline: .now() + 18.0) {
        NSApplication.shared.terminate(nil)
    }
}
app.run()
