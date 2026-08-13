import AppKit
import CoreGraphics
import Foundation
import HearthMirror
import WebKit

final class OverlayPanel: NSPanel {
    override var canBecomeKey: Bool { false }
    override var canBecomeMain: Bool { false }
}

final class AppDelegate: NSObject, NSApplicationDelegate, WKNavigationDelegate {
    private var window: NSWindow!
    private var webView: WKWebView!
    private var overlayPanel: OverlayPanel!
    private var overlayWebView: WKWebView!
    private var poolTogglePanel: OverlayPanel!
    private var poolToggleButton: NSButton!
    private var overlayTimer: Timer?
    private var overlayMenuItem: NSMenuItem!
    private var overlayEnabled = true
    private var poolRailCollapsed = false
    private var backendPort: Int?
    private var backend: Process?
    private var outputPipe: Pipe?
    private var outputBuffer = ""
    private var logHandle: FileHandle?
    private var terminating = false
    private var lastHoveredPlace = 0
    private var lastHoveredPoolTier = 0
    private var mirror: HearthMirror?
    private var mirrorPID: pid_t = 0
    private var lastReportedRaces: [String] = []
    private var lastMirrorAttempt = Date.distantPast
    private var lastMirrorRead = Date.distantPast
    private var lastRaceReport = Date.distantPast

    func applicationDidFinishLaunching(_ notification: Notification) {
        overlayEnabled = UserDefaults.standard.object(forKey: "overlayEnabled") as? Bool ?? true
        poolRailCollapsed = UserDefaults.standard.bool(forKey: "poolRailCollapsed")
        configureMenu()
        configureWindow()
        configureOverlay()
        openLog()
        startBackend()
        startOverlayTracking()
        NSApp.activate(ignoringOtherApps: true)
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool {
        false
    }

    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool {
        showMainWindow(nil)
        return true
    }

    func applicationWillTerminate(_ notification: Notification) {
        terminating = true
        overlayTimer?.invalidate()
        outputPipe?.fileHandleForReading.readabilityHandler = nil
        if let backend, backend.isRunning {
            backend.terminate()
        }
        try? logHandle?.close()
    }

    private func configureMenu() {
        let mainMenu = NSMenu()
        let appItem = NSMenuItem()
        mainMenu.addItem(appItem)
        let appMenu = NSMenu()
        appMenu.addItem(withTitle: "关于酒馆战棋助手", action: #selector(NSApplication.orderFrontStandardAboutPanel(_:)), keyEquivalent: "")
        appMenu.addItem(NSMenuItem.separator())
        appMenu.addItem(withTitle: "打开主窗口", action: #selector(showMainWindow(_:)), keyEquivalent: "1").target = self
        overlayMenuItem = appMenu.addItem(withTitle: "显示局内覆盖层", action: #selector(toggleOverlay(_:)), keyEquivalent: "2")
        overlayMenuItem.target = self
        overlayMenuItem.state = overlayEnabled ? .on : .off
        appMenu.addItem(NSMenuItem.separator())
        appMenu.addItem(withTitle: "退出酒馆战棋助手", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        appItem.submenu = appMenu

        let windowItem = NSMenuItem()
        mainMenu.addItem(windowItem)
        let windowMenu = NSMenu(title: "窗口")
        windowMenu.addItem(withTitle: "打开主窗口", action: #selector(showMainWindow(_:)), keyEquivalent: "0").target = self
        windowMenu.addItem(withTitle: "最小化", action: #selector(NSWindow.performMiniaturize(_:)), keyEquivalent: "m")
        windowMenu.addItem(withTitle: "缩放", action: #selector(NSWindow.performZoom(_:)), keyEquivalent: "")
        windowItem.submenu = windowMenu
        NSApp.mainMenu = mainMenu
    }

    private func makeWebView() -> WKWebView {
        let configuration = WKWebViewConfiguration()
        configuration.websiteDataStore = .nonPersistent()
        let view = WKWebView(frame: .zero, configuration: configuration)
        view.navigationDelegate = self
        view.setValue(false, forKey: "drawsBackground")
        if #available(macOS 12.0, *) {
            view.underPageBackgroundColor = .clear
        }
        return view
    }

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        guard webView === overlayWebView else { return }
        webView.evaluateJavaScript("window.setPoolRailCollapsed(\(poolRailCollapsed ? "true" : "false"))")
    }

    private func configureWindow() {
        webView = makeWebView()
        window = NSWindow(
            contentRect: NSRect(x: 0, y: 0, width: 1180, height: 780),
            styleMask: [.titled, .closable, .miniaturizable, .resizable, .fullSizeContentView],
            backing: .buffered,
            defer: false
        )
        window.title = "酒馆战棋助手"
        window.titlebarAppearsTransparent = true
        window.minSize = NSSize(width: 760, height: 560)
        window.contentView = webView
        window.isReleasedWhenClosed = false
        window.center()
        window.makeKeyAndOrderFront(nil)
        showMessage(title: "正在启动本地助手", detail: "正在加载内置运行时并寻找 Hearthstone Power.log…")
    }

    private func configureOverlay() {
        overlayWebView = makeWebView()
        overlayWebView.isHidden = true
        overlayPanel = OverlayPanel(
            contentRect: .zero,
            styleMask: [.borderless, .nonactivatingPanel],
            backing: .buffered,
            defer: false
        )
        overlayPanel.contentView = overlayWebView
        overlayPanel.backgroundColor = .clear
        overlayPanel.isOpaque = false
        overlayPanel.hasShadow = false
        overlayPanel.ignoresMouseEvents = true
        overlayPanel.hidesOnDeactivate = false
        overlayPanel.level = .statusBar
        overlayPanel.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .stationary, .ignoresCycle]
        overlayPanel.isReleasedWhenClosed = false
        overlayPanel.orderOut(nil)

        poolToggleButton = NSButton(title: "", target: self, action: #selector(togglePoolRail(_:)))
        poolToggleButton.isBordered = false
        poolToggleButton.font = .systemFont(ofSize: 22, weight: .bold)
        poolToggleButton.contentTintColor = NSColor(calibratedWhite: 0.92, alpha: 1)
        poolToggleButton.wantsLayer = true
        poolToggleButton.layer?.backgroundColor = NSColor(calibratedRed: 0.07, green: 0.12, blue: 0.18, alpha: 0.94).cgColor
        poolToggleButton.layer?.cornerRadius = 7
        poolToggleButton.layer?.borderWidth = 1
        poolToggleButton.layer?.borderColor = NSColor(calibratedWhite: 1, alpha: 0.22).cgColor
        poolToggleButton.toolTip = "收起/展开右侧随从池"
        poolTogglePanel = OverlayPanel(
            contentRect: NSRect(x: 0, y: 0, width: 30, height: 52),
            styleMask: [.borderless, .nonactivatingPanel],
            backing: .buffered,
            defer: false
        )
        poolTogglePanel.contentView = poolToggleButton
        poolTogglePanel.backgroundColor = .clear
        poolTogglePanel.isOpaque = false
        poolTogglePanel.hasShadow = true
        poolTogglePanel.ignoresMouseEvents = false
        poolTogglePanel.hidesOnDeactivate = false
        poolTogglePanel.level = .statusBar
        poolTogglePanel.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .stationary, .ignoresCycle]
        poolTogglePanel.isReleasedWhenClosed = false
        poolTogglePanel.orderOut(nil)
        updatePoolToggleAppearance()
    }

    @objc private func showMainWindow(_ sender: Any?) {
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
    }

    @objc private func toggleOverlay(_ sender: Any?) {
        overlayEnabled.toggle()
        UserDefaults.standard.set(overlayEnabled, forKey: "overlayEnabled")
        overlayMenuItem.state = overlayEnabled ? .on : .off
        writeLog("overlay enabled=\(overlayEnabled)\n")
        updateOverlayPosition()
    }

    @objc private func togglePoolRail(_ sender: Any?) {
        poolRailCollapsed.toggle()
        UserDefaults.standard.set(poolRailCollapsed, forKey: "poolRailCollapsed")
        updatePoolToggleAppearance()
        overlayWebView.evaluateJavaScript("window.setPoolRailCollapsed(\(poolRailCollapsed ? "true" : "false"))")
        writeLog("pool rail collapsed=\(poolRailCollapsed)\n")
        updateOverlayPosition()
    }

    private func updatePoolToggleAppearance() {
        poolToggleButton?.title = poolRailCollapsed ? "‹" : "›"
        poolToggleButton?.setAccessibilityLabel(poolRailCollapsed ? "展开随从池" : "收起随从池")
    }

    private func startOverlayTracking() {
        overlayTimer = Timer.scheduledTimer(withTimeInterval: 0.2, repeats: true) { [weak self] _ in
            self?.updateOverlayPosition()
        }
        RunLoop.main.add(overlayTimer!, forMode: .common)
        updateOverlayPosition()
    }

    private func updateOverlayPosition() {
        guard overlayEnabled, backendPort != nil, isHearthstoneFrontmost(), let frame = hearthstoneWindowFrame() else {
            overlayPanel.orderOut(nil)
            poolTogglePanel.orderOut(nil)
            return
        }
        if overlayPanel.frame != frame {
            overlayPanel.setFrame(frame, display: true)
        }
        if overlayWebView.isHidden {
            overlayWebView.isHidden = false
        }
        overlayPanel.orderFrontRegardless()
        updatePoolTogglePosition(in: frame)
        poolTogglePanel.orderFrontRegardless()
        updateHoveredLeaderboardPlace(in: frame)
        updateOverlayPointer(in: frame)
        updateHoveredPoolTier(in: frame)
        updateAvailableRaces()
    }

    private func updatePoolTogglePosition(in frame: NSRect) {
        let railWidth = min(max(frame.width * 0.17, 210), 300)
        let x = poolRailCollapsed ? frame.maxX - 34 : frame.maxX - railWidth - 38
        let toggleFrame = NSRect(x: x, y: frame.midY - 26, width: 30, height: 52)
        if poolTogglePanel.frame != toggleFrame {
            poolTogglePanel.setFrame(toggleFrame, display: true)
        }
    }

    private let raceNames: [Int: String] = [
        11: "Undead", 14: "Murloc", 15: "Demon", 17: "Mech", 18: "Elemental",
        20: "Beast", 23: "Pirate", 24: "Dragon", 43: "Quilboar", 92: "Naga"
    ]

    private func updateAvailableRaces() {
        guard Date().timeIntervalSince(lastMirrorRead) >= 2 else { return }
        lastMirrorRead = Date()
        guard let game = NSWorkspace.shared.runningApplications.first(where: {
            isHearthstoneApplication(pid: $0.processIdentifier, name: $0.localizedName ?? "")
        }) else {
            mirror = nil
            mirrorPID = 0
            return
        }
        if mirror == nil || mirrorPID != game.processIdentifier {
            guard Date().timeIntervalSince(lastMirrorAttempt) >= 3 else { return }
            lastMirrorAttempt = Date()
            mirror = HearthMirror(pid: game.processIdentifier, blocking: false)
            mirrorPID = game.processIdentifier
            writeLog("mirror initialized pid=\(mirrorPID)\n")
        }
        let values = mirror?.getAvailableBattlegroundsRaces() ?? []
        let races = Array(Set(values.compactMap { raceNames[$0.intValue] })).sorted()
        guard races.count == 5 else { return }
        guard races != lastReportedRaces || Date().timeIntervalSince(lastRaceReport) >= 5 else { return }
        lastReportedRaces = races
        lastRaceReport = Date()
        writeLog("mirror available races=\(races.joined(separator: ","))\n")
        reportAvailableRaces(races)
    }

    private func reportAvailableRaces(_ races: [String]) {
        guard let backendPort,
              let url = URL(string: "http://127.0.0.1:\(backendPort)/api/pool-races") else { return }
        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.httpBody = try? JSONSerialization.data(withJSONObject: ["races": races])
        URLSession.shared.dataTask(with: request) { [weak self] _, response, error in
            let status = (response as? HTTPURLResponse)?.statusCode ?? 0
            self?.writeLog("pool races report status=\(status) error=\(error?.localizedDescription ?? "none")\n")
        }.resume()
    }

    private func updateHoveredLeaderboardPlace(in frame: NSRect) {
        let mouse = NSEvent.mouseLocation
        let normalizedX = (mouse.x - frame.minX) / frame.width
        let normalizedYFromTop = (frame.maxY - mouse.y) / frame.height
        var place = 0
        if normalizedX >= 0.015, normalizedX <= 0.19,
           normalizedYFromTop >= 0.105, normalizedYFromTop <= 0.91 {
            let firstCenter: CGFloat = 0.166
            let spacing: CGFloat = 0.072
            let candidate = Int(round((normalizedYFromTop - firstCenter) / spacing)) + 1
            if (1...8).contains(candidate) {
                let center = firstCenter + CGFloat(candidate - 1) * spacing
                if abs(normalizedYFromTop - center) <= 0.042 {
                    place = candidate
                }
            }
        }
        if place != lastHoveredPlace {
            lastHoveredPlace = place
            writeLog("hover leaderboard place=\(place)\n")
            overlayWebView.evaluateJavaScript("window.setHoveredLeaderboardPlace(\(place))")
        }
    }

    private func updateOverlayPointer(in frame: NSRect) {
        let mouse = NSEvent.mouseLocation
        let x = mouse.x - frame.minX
        let y = frame.maxY - mouse.y
        guard x >= 0, y >= 0, x <= frame.width, y <= frame.height else {
            overlayWebView.evaluateJavaScript("window.setOverlayPointer(-1, -1)")
            return
        }
        overlayWebView.evaluateJavaScript("window.setOverlayPointer(\(x), \(y))")
    }

    private func updateHoveredPoolTier(in frame: NSRect) {
        guard !poolRailCollapsed else {
            lastHoveredPoolTier = 0
            return
        }
        let mouse = NSEvent.mouseLocation
        let x = mouse.x - frame.minX
        let yFromTop = frame.maxY - mouse.y
        let railWidth = min(max(frame.width * 0.17, 210), 300)
        let railLeft = frame.width - railWidth - 4
        let railRight = frame.width - 4
        let compact = frame.height < 640
        let headerHeight: CGFloat = compact ? 34 : 38
        let tabsHeight: CGFloat = compact ? 40 : 46
        let horizontalPadding: CGFloat = compact ? 4 : 5
        let tabsLeft = railLeft + horizontalPadding
        let tabsRight = railRight - horizontalPadding
        guard x >= tabsLeft, x <= tabsRight,
              yFromTop >= headerHeight, yFromTop <= headerHeight + tabsHeight else {
            lastHoveredPoolTier = 0
            return
        }
        let tier = min(6, max(1, Int((x - tabsLeft) / ((tabsRight - tabsLeft) / 6)) + 1))
        guard tier != lastHoveredPoolTier else { return }
        lastHoveredPoolTier = tier
        writeLog("hover pool tier=\(tier)\n")
        overlayWebView.evaluateJavaScript("window.setPoolTier(\(tier))")
    }

    private func isHearthstoneFrontmost() -> Bool {
        guard let app = NSWorkspace.shared.frontmostApplication else { return false }
        return isHearthstoneApplication(pid: app.processIdentifier, name: app.localizedName ?? "")
    }

    private func isHearthstoneApplication(pid: pid_t, name: String) -> Bool {
        if name.caseInsensitiveCompare("Hearthstone") == .orderedSame {
            return true
        }
        guard let app = NSRunningApplication(processIdentifier: pid) else { return false }
        let executable = app.executableURL?.path.lowercased() ?? ""
        let bundle = app.bundleURL?.lastPathComponent.lowercased() ?? ""
        return executable.contains("hearthstone.app/") || bundle == "hearthstone.app"
    }

    private func hearthstoneWindowFrame() -> NSRect? {
        guard let rawWindows = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID) as? [[String: Any]] else {
            return nil
        }
        var best: (rect: CGRect, area: CGFloat)?
        for info in rawWindows {
            let ownerName = info[kCGWindowOwnerName as String] as? String ?? ""
            let pidNumber = info[kCGWindowOwnerPID as String] as? NSNumber
            guard let pidNumber, isHearthstoneApplication(pid: pid_t(pidNumber.int32Value), name: ownerName) else { continue }
            guard (info[kCGWindowLayer as String] as? NSNumber)?.intValue == 0 else { continue }
            guard let bounds = info[kCGWindowBounds as String] as? NSDictionary,
                  let rect = CGRect(dictionaryRepresentation: bounds),
                  rect.width >= 640, rect.height >= 400 else { continue }
            let area = rect.width * rect.height
            if best == nil || area > best!.area {
                best = (rect, area)
            }
        }
        guard let rect = best?.rect else { return nil }
        return appKitFrame(fromQuartzFrame: rect)
    }

    private func appKitFrame(fromQuartzFrame rect: CGRect) -> NSRect {
        let center = CGPoint(x: rect.midX, y: rect.midY)
        for screen in NSScreen.screens {
            guard let number = screen.deviceDescription[NSDeviceDescriptionKey("NSScreenNumber")] as? NSNumber else { continue }
            let displayBounds = CGDisplayBounds(CGDirectDisplayID(number.uint32Value))
            if displayBounds.contains(center) {
                return NSRect(
                    x: screen.frame.minX + rect.minX - displayBounds.minX,
                    y: screen.frame.maxY - (rect.maxY - displayBounds.minY),
                    width: rect.width,
                    height: rect.height
                )
            }
        }
        let mainFrame = NSScreen.main?.frame ?? .zero
        return NSRect(x: rect.minX, y: mainFrame.maxY - rect.maxY, width: rect.width, height: rect.height)
    }

    private func showMessage(title: String, detail: String) {
        let html = """
        <!doctype html><html lang="zh-CN"><meta charset="utf-8"><style>
        body{margin:0;background:#0a0d12;color:#eaf2f8;font-family:-apple-system,BlinkMacSystemFont,"PingFang SC",sans-serif;display:grid;place-items:center;height:100vh}
        main{text-align:center;max-width:620px;padding:40px}h1{font-size:34px;margin:0 0 14px}p{color:#8fa2b3;line-height:1.7}.dot{width:12px;height:12px;border-radius:50%;background:#5de2c1;display:inline-block;box-shadow:0 0 25px #5de2c1;margin-bottom:24px}
        </style><main><span class="dot"></span><h1>\(escapeHTML(title))</h1><p>\(escapeHTML(detail))</p></main></html>
        """
        webView.loadHTMLString(html, baseURL: nil)
    }

    private func escapeHTML(_ input: String) -> String {
        input
            .replacingOccurrences(of: "&", with: "&amp;")
            .replacingOccurrences(of: "<", with: "&lt;")
            .replacingOccurrences(of: ">", with: "&gt;")
    }

    private func openLog() {
        do {
            let logs = FileManager.default.homeDirectoryForCurrentUser
                .appendingPathComponent("Library/Logs/Battlegrounds Companion", isDirectory: true)
            try FileManager.default.createDirectory(at: logs, withIntermediateDirectories: true)
            let logURL = logs.appendingPathComponent("app.log")
            if !FileManager.default.fileExists(atPath: logURL.path) {
                FileManager.default.createFile(atPath: logURL.path, contents: nil)
            }
            logHandle = try FileHandle(forWritingTo: logURL)
            try logHandle?.seekToEnd()
            writeLog("\n=== application start \(ISO8601DateFormatter().string(from: Date())) ===\n")
        } catch {
            logHandle = nil
        }
    }

    private func writeLog(_ text: String) {
        guard let data = text.data(using: .utf8) else { return }
        try? logHandle?.write(contentsOf: data)
    }

    private func startBackend() {
        guard
            let resources = Bundle.main.resourceURL,
            let frameworks = Bundle.main.privateFrameworksURL
        else {
            showMessage(title: "应用包不完整", detail: "无法定位应用资源目录。请重新下载并安装完整的 .app。")
            return
        }

        let version = "3.14"
        let pythonHome = frameworks.appendingPathComponent("Python.framework/Versions/\(version)")
        let python = pythonHome.appendingPathComponent("Resources/Python.app/Contents/MacOS/Python")
        let appSource = resources.appendingPathComponent("App")
        guard FileManager.default.isExecutableFile(atPath: python.path) else {
            showMessage(title: "内置运行时缺失", detail: "找不到内置 Python。请重新下载 Release 安装包。")
            return
        }

        let process = Process()
        let pipe = Pipe()
        process.executableURL = python
        process.currentDirectoryURL = appSource
        process.arguments = ["-m", "bg_companion.cli", "serve", "--no-browser", "--host", "127.0.0.1", "--port", "0"]
        var environment = ProcessInfo.processInfo.environment
        environment["PYTHONHOME"] = pythonHome.path
        environment["PYTHONPATH"] = appSource.path
        environment["PYTHONDONTWRITEBYTECODE"] = "1"
        environment["PYTHONUNBUFFERED"] = "1"
        process.environment = environment
        process.standardOutput = pipe
        process.standardError = pipe
        process.terminationHandler = { [weak self] process in
            DispatchQueue.main.async {
                guard let self, !self.terminating else { return }
                self.writeLog("backend terminated status=\(process.terminationStatus)\n")
                self.overlayPanel.orderOut(nil)
                self.poolTogglePanel.orderOut(nil)
                self.showMessage(
                    title: "后台服务已停止",
                    detail: "退出状态：\(process.terminationStatus)。诊断日志位于 ~/Library/Logs/Battlegrounds Companion/app.log"
                )
            }
        }
        pipe.fileHandleForReading.readabilityHandler = { [weak self] handle in
            let data = handle.availableData
            guard !data.isEmpty, let text = String(data: data, encoding: .utf8) else { return }
            DispatchQueue.main.async { self?.consumeBackendOutput(text) }
        }

        do {
            try process.run()
            backend = process
            outputPipe = pipe
            writeLog("backend pid=\(process.processIdentifier)\n")
        } catch {
            writeLog("backend launch error=\(error)\n")
            showMessage(title: "无法启动后台", detail: "\(error.localizedDescription)")
        }
    }

    private func consumeBackendOutput(_ text: String) {
        writeLog(text)
        outputBuffer.append(text)
        while let newline = outputBuffer.firstIndex(of: "\n") {
            let line = String(outputBuffer[..<newline])
            outputBuffer.removeSubrange(...newline)
            if line.hasPrefix("READY_PORT="), let port = Int(line.dropFirst("READY_PORT=".count)) {
                backendPort = port
                let mainURL = URL(string: "http://127.0.0.1:\(port)/")!
                let overlayURL = URL(string: "http://127.0.0.1:\(port)/overlay.html")!
                webView.load(URLRequest(url: mainURL, cachePolicy: .reloadIgnoringLocalCacheData))
                overlayWebView.load(URLRequest(url: overlayURL, cachePolicy: .reloadIgnoringLocalCacheData))
                DispatchQueue.main.asyncAfter(deadline: .now() + 0.3) { [weak self] in
                    guard let self else { return }
                    self.overlayWebView.evaluateJavaScript("window.setPoolRailCollapsed(\(self.poolRailCollapsed ? "true" : "false"))")
                }
                updateOverlayPosition()
            }
        }
    }
}

let application = NSApplication.shared
application.setActivationPolicy(.regular)
let delegate = AppDelegate()
application.delegate = delegate
application.run()
