import SwiftUI
import AppKit
import Foundation
import Combine

@main
struct Agent2BarkApp: App {
    @StateObject private var model = AppModel()

    var body: some Scene {
        MenuBarExtra {
            MenuBarPanelView(model: model)
        } label: {
            Image(nsImage: menuBarIconImage)
                .renderingMode(.template)
                .resizable()
                .frame(width: 18, height: 18)
                .accessibilityLabel("Agent2Bark")
        }
        .menuBarExtraStyle(.window)
    }

    private var menuBarIconImage: NSImage {
        if let url = Bundle.main.url(forResource: "MenuBarIcon", withExtension: "pdf"),
           let image = NSImage(contentsOf: url) {
            image.isTemplate = true
            return image
        }
        if let url = Bundle.main.url(forResource: "MenuBarIcon", withExtension: "png"),
           let image = NSImage(contentsOf: url) {
            image.isTemplate = true
            return image
        }
        if let fallback = NSApp.applicationIconImage {
            fallback.isTemplate = true
            return fallback
        }
        return NSImage()
    }
}

@MainActor
final class MainWindowController {
    static let shared = MainWindowController()
    private var window: NSWindow?

    private init() {}

    func show(model: AppModel) {
        if window == nil {
            let hosting = NSHostingView(rootView: ContentView(model: model))
            let panel = NSWindow(
                contentRect: NSRect(x: 0, y: 0, width: 1120, height: 880),
                styleMask: [.titled, .closable, .miniaturizable, .resizable],
                backing: .buffered,
                defer: false
            )
            panel.title = "Agent2Bark"
            panel.contentView = hosting
            panel.center()
            panel.isReleasedWhenClosed = false
            panel.minSize = NSSize(width: 1120, height: 880)
            window = panel
        }
        window?.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
    }
}

struct AlertInfo: Identifiable {
    let id = UUID()
    let title: String
    let message: String
}

@MainActor
final class AppModel: ObservableObject {
    @Published var server = "https://api.day.app"
    @Published var deviceKey = ""
    @Published var showKey = false
    @Published var group = "agent-alert"
    @Published var sound = ""
    @Published var proxy = ""
    @Published var testMessage = "这是一条测试推送，说明 Bark 配置正常。"
    @Published var timeSensitive = true

    @Published var codexEnabled = true
    @Published var codexError = true
    @Published var codexWaiting = true
    @Published var codexDone = false
    @Published var traeEnabled = true
    @Published var traeError = true
    @Published var traeWaiting = true
    @Published var traeDone = false
    @Published var dshEnabled = true
    @Published var dshError = true
    @Published var dshWaiting = true
    @Published var dshDone = false
    @Published var workbuddyEnabled = true
    @Published var workbuddyError = true
    @Published var workbuddyWaiting = false
    @Published var workbuddyDone = false

    @Published var quietEnabled = false
    @Published var quietStart = "23:30"
    @Published var quietEnd = "07:00"
    @Published var quietMode = "waiting_only"

    @Published var statusText = "正在读取配置…"
    @Published var recentPushes: [PushRecord] = []
    @Published var pidText: String?
    @Published var serverWasNormalized = false
    @Published var running = false
    @Published var paused = false
    @Published var busy = false
    @Published var alert: AlertInfo?

    let configDir: String
    let configPath: String
    private var stateDir: String
    private var logPath: String
    private let fm = FileManager.default
    private let bundleRoot: URL
    private var didLoad = false

    init() {
        let home = FileManager.default.homeDirectoryForCurrentUser
        bundleRoot = Bundle.main.resourceURL ?? URL(fileURLWithPath: "/")
        configDir = home.appendingPathComponent(".config/agent-bark-alert").path
        configPath = home.appendingPathComponent(".config/agent-bark-alert/config.json").path
        stateDir = home.appendingPathComponent(".local/state/agent-bark-alert").path
        logPath = home.appendingPathComponent("Library/Logs/agent-bark-alert/agent-bark-alert.log").path
    }

    // MARK: - Config

    func loadIfNeeded() {
        guard !didLoad else { return }
        didLoad = true
        load()
    }

    func load() {
        do {
            let json = try readConfigJSON() ?? readExampleJSON() ?? [:]
            apply(json)
            refreshStatus()
        } catch {
            alert = AlertInfo(title: "配置文件读取失败", message: "\(error.localizedDescription)\n\n配置路径：\(configPath)")
            if let example = readExampleJSON() {
                apply(example)
            }
            refreshStatus()
        }
    }

    private func readConfigJSON() throws -> [String: Any]? {
        guard fm.fileExists(atPath: configPath) else { return nil }
        let data = try Data(contentsOf: URL(fileURLWithPath: configPath))
        guard let object = try JSONSerialization.jsonObject(with: data) as? [String: Any] else {
            throw NSError(domain: "Agent2Bark", code: 1, userInfo: [NSLocalizedDescriptionKey: "配置文件顶层不是 JSON 对象"])
        }
        return object
    }

    private func readExampleJSON() -> [String: Any]? {
        guard let url = Bundle.main.url(forResource: "config.example", withExtension: "json"),
              let data = try? Data(contentsOf: url),
              let object = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else {
            return nil
        }
        return object
    }

    private func apply(_ json: [String: Any]) {
        if let bark = json["bark"] as? [String: Any] {
            server = string(bark["server"], default: server)
            deviceKey = string(bark["device_key"], default: deviceKey)
            group = string(bark["group"], default: group)
            sound = string(bark["sound"], default: sound)
            proxy = string(bark["proxy"], default: proxy)
            timeSensitive = bool(bark["waiting_time_sensitive"], default: timeSensitive)
            if normalizeBarkFields() {
                serverWasNormalized = true
            }
        }
        if let agents = json["agents"] as? [String: Any] {
            applyAgent(agents["codex"], name: "codex")
            applyAgent(agents["trae"], name: "trae")
            applyAgent(agents["dsh"], name: "dsh")
            applyAgent(agents["workbuddy"], name: "workbuddy")
        }
        if let quiet = json["quiet_hours"] as? [String: Any] {
            quietEnabled = bool(quiet["enabled"], default: quietEnabled)
            quietStart = string(quiet["start"], default: quietStart)
            quietEnd = string(quiet["end"], default: quietEnd)
            quietMode = string(quiet["mode"], default: quietMode)
        }
        if let state = json["state_dir"] as? String {
            stateDir = expand(state)
        }
        if let log = json["log_file"] as? String {
            logPath = expand(log)
        }
    }

    private func applyAgent(_ raw: Any?, name: String) {
        guard let agent = raw as? [String: Any] else { return }
        let enabled = bool(agent["enabled"], default: true)
        let events = agent["events"] as? [String: Any] ?? [:]
        let error = bool(events["error"], default: true)
        let waiting = bool(events["waiting"], default: true)
        let done = bool(events["done"], default: false)
        switch name {
        case "codex":
            codexEnabled = enabled; codexError = error; codexWaiting = waiting; codexDone = done
        case "trae":
            traeEnabled = enabled; traeError = error; traeWaiting = waiting; traeDone = done
        case "dsh":
            dshEnabled = enabled; dshError = error; dshWaiting = waiting; dshDone = done
        case "workbuddy":
            workbuddyEnabled = enabled; workbuddyError = error; workbuddyWaiting = waiting; workbuddyDone = done
        default:
            break
        }
    }

    private func saveConfig() -> Bool {
        _ = normalizeBarkFields()
        let key = deviceKey.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !key.isEmpty else {
            alert = AlertInfo(title: "缺少 Bark key", message: "请先填写 Bark device key，再保存或启动监控。")
            return false
        }
        do {
            var json = try readConfigJSON() ?? readExampleJSON() ?? [:]
            var bark = json["bark"] as? [String: Any] ?? [:]
            bark["server"] = server.trimmingCharacters(in: .whitespacesAndNewlines)
            bark["device_key"] = key
            bark["group"] = group.trimmingCharacters(in: .whitespacesAndNewlines)
            bark["sound"] = sound.trimmingCharacters(in: .whitespacesAndNewlines)
            bark["proxy"] = proxy.trimmingCharacters(in: .whitespacesAndNewlines)
            bark["waiting_time_sensitive"] = timeSensitive
            json["bark"] = bark

            var agents = json["agents"] as? [String: Any] ?? [:]
            updateAgent(&agents, name: "codex", enabled: codexEnabled, error: codexError, waiting: codexWaiting, done: codexDone)
            updateAgent(&agents, name: "trae", enabled: traeEnabled, error: traeError, waiting: traeWaiting, done: traeDone)
            updateAgent(&agents, name: "dsh", enabled: dshEnabled, error: dshError, waiting: dshWaiting, done: dshDone)
            updateAgent(&agents, name: "workbuddy", enabled: workbuddyEnabled, error: workbuddyError, waiting: workbuddyWaiting, done: workbuddyDone)
            json["agents"] = agents

            var quiet = json["quiet_hours"] as? [String: Any] ?? [:]
            quiet["enabled"] = quietEnabled
            quiet["start"] = quietStart
            quiet["end"] = quietEnd
            quiet["mode"] = quietMode
            json["quiet_hours"] = quiet

            if let state = json["state_dir"] as? String { stateDir = expand(state) }
            if let log = json["log_file"] as? String { logPath = expand(log) }

            try fm.createDirectory(atPath: configDir, withIntermediateDirectories: true,
                                   attributes: [.posixPermissions: 0o700])
            let data = try JSONSerialization.data(withJSONObject: json, options: [.prettyPrinted, .sortedKeys])
            let url = URL(fileURLWithPath: configPath)
            try data.write(to: url, options: .atomic)
            try fm.setAttributes([.posixPermissions: 0o600], ofItemAtPath: configPath)
            serverWasNormalized = false
            return true
        } catch {
            alert = AlertInfo(title: "保存失败", message: error.localizedDescription)
            return false
        }
    }

    private func updateAgent(_ agents: inout [String: Any], name: String, enabled: Bool, error: Bool, waiting: Bool, done: Bool) {
        var agent = agents[name] as? [String: Any] ?? [:]
        agent["enabled"] = enabled
        var events = agent["events"] as? [String: Any] ?? [:]
        events["error"] = error
        events["waiting"] = waiting
        events["done"] = done
        agent["events"] = events
        agents[name] = agent
    }

    // MARK: - Actions

    func saveOnly() {
        guard saveConfig() else { return }
        alert = AlertInfo(title: "已保存", message: "配置已保存到：\n\(configPath)\n\n权限：600")
        refreshStatus()
    }

    func saveAndStart() {
        guard saveConfig() else { return }
        busy = true
        Task {
            let result = await runProcess(
                executable: scriptPath("install.sh"),
                arguments: ["--config", configPath],
                environment: ["AGENT_BARK_CONFIG": configPath]
            )
            busy = false
            if result.0 == 0 {
                alert = AlertInfo(title: "监控已启动", message: "已保存配置并安装 LaunchAgent。\n\n" + trimOutput(result.1))
            } else {
                alert = AlertInfo(title: "启动失败", message: trimOutput(result.1))
            }
            refreshStatus()
        }
    }

    func testPush(message: String? = nil) {
        guard saveConfig() else { return }
        let body = (message ?? testMessage).trimmingCharacters(in: .whitespacesAndNewlines)
        guard !body.isEmpty else {
            alert = AlertInfo(title: "测试消息为空", message: "请填写测试消息内容。")
            return
        }
        busy = true
        Task {
            let result = await runProcess(
                executable: bundledCLI(),
                arguments: ["test-push", "--config", configPath, "--body", body]
            )
            busy = false
            if result.0 == 0 {
                alert = AlertInfo(title: "测试消息已发送", message: trimOutput(result.1) + "\n\n请检查 iPhone 上的 Bark 通知。")
            } else {
                alert = AlertInfo(title: "测试消息发送失败", message: trimOutput(result.1))
            }
            refreshStatus()
        }
    }

    func togglePause() {
        busy = true
        Task {
            let result = await runProcess(
                executable: bundledCLI(),
                arguments: [paused ? "resume" : "pause", "--config", configPath]
            )
            busy = false
            if result.0 != 0 {
                alert = AlertInfo(title: "操作失败", message: trimOutput(result.1))
            }
            refreshStatus()
        }
    }

    func stopMonitoring() {
        busy = true
        Task {
            let result = await runProcess(
                executable: scriptPath("uninstall.sh"),
                arguments: ["--config", configPath, "--keep-config"],
                environment: ["AGENT_BARK_CONFIG": configPath]
            )
            busy = false
            if result.0 == 0 {
                alert = AlertInfo(title: "监控已停止", message: trimOutput(result.1) + "\n\n配置文件已保留。")
            } else {
                alert = AlertInfo(title: "停止失败", message: trimOutput(result.1))
            }
            refreshStatus()
        }
    }

    func openLog() {
        let url = URL(fileURLWithPath: logPath)
        if fm.fileExists(atPath: logPath) {
            NSWorkspace.shared.open(url)
        } else {
            alert = AlertInfo(title: "日志尚未生成", message: "日志路径：\n\(logPath)\n\n启动监控并产生事件后会生成日志。")
        }
    }

    func openConfigDir() {
        try? fm.createDirectory(atPath: configDir, withIntermediateDirectories: true)
        NSWorkspace.shared.open(URL(fileURLWithPath: configDir))
    }

    // MARK: - Status

    func refreshStatus() {
        let uid = getuid()
        let key = deviceKey.trimmingCharacters(in: .whitespacesAndNewlines)
        Task {
            let result = await runProcess(executable: "/bin/launchctl", arguments: ["print", "gui/\(uid)/com.agentbark.alert"])
            let output = result.1
            let isRunning = result.0 == 0 && output.contains("state = running")
            let pid = parsePID(output)
            let isPaused = fm.fileExists(atPath: stateDir + "/paused")
            running = isRunning
            paused = isPaused
            pidText = pid
            var parts: [String] = []
            parts.append(isRunning ? "监控状态：运行中" + (pid.map { "（PID \($0)）" } ?? "") : "监控状态：未运行")
            parts.append(isPaused ? "推送状态：已暂停" : "推送状态：正常")
            parts.append(key.isEmpty ? "Bark key：未配置" : "Bark key：已配置")
            parts.append("配置文件：\(configPath)")
            parts.append("日志文件：\(logPath)")
            statusText = parts.joined(separator: "\n")
            recentPushes = loadRecentPushes()
        }
    }

    private func loadRecentPushes() -> [PushRecord] {
        let path = stateDir + "/push-records.jsonl"
        guard let data = try? Data(contentsOf: URL(fileURLWithPath: path)),
              let text = String(data: data, encoding: .utf8) else {
            return []
        }
        let lines = text.split(separator: "\n").suffix(40)
        var records: [PushRecord] = []
        for line in lines.reversed() {
            guard let object = try? JSONSerialization.jsonObject(with: Data(line.utf8)) as? [String: Any] else {
                continue
            }
            let ok = (object["ok"] as? Bool) ?? ((object["ok"] as? NSNumber)?.boolValue ?? false)
            let status = (object["status"] as? Int) ?? (object["status"] as? NSNumber)?.intValue
            records.append(
                PushRecord(
                    time: object["time"] as? String ?? "",
                    title: object["title"] as? String ?? "",
                    body: object["body"] as? String ?? "",
                    kind: object["kind"] as? String ?? "",
                    ok: ok,
                    status: status
                )
            )
            if records.count >= 10 { break }
        }
        return records
    }

    private func parsePID(_ output: String) -> String? {
        for line in output.split(separator: "\n") {
            let text = line.trimmingCharacters(in: .whitespaces)
            if text.hasPrefix("pid = ") {
                return String(text.dropFirst("pid = ".count))
            }
        }
        return nil
    }

    // MARK: - Process helpers

    private func bundledCLI() -> String {
        bundleRoot.appendingPathComponent("bin/agent-bark-alert").path
    }

    private func scriptPath(_ name: String) -> String {
        bundleRoot.appendingPathComponent("scripts/\(name)").path
    }

    private func runProcess(executable: String, arguments: [String], environment: [String: String]? = nil) async -> (Int32, String) {
        await withCheckedContinuation { continuation in
            DispatchQueue.global(qos: .userInitiated).async {
                let process = Process()
                process.executableURL = URL(fileURLWithPath: executable)
                process.arguments = arguments
                if let environment = environment {
                    var merged = ProcessInfo.processInfo.environment
                    for (key, value) in environment { merged[key] = value }
                    process.environment = merged
                }
                let pipe = Pipe()
                process.standardOutput = pipe
                process.standardError = pipe
                do {
                    try process.run()
                    let data = pipe.fileHandleForReading.readDataToEndOfFile()
                    process.waitUntilExit()
                    let output = String(data: data, encoding: .utf8) ?? ""
                    continuation.resume(returning: (process.terminationStatus, output))
                } catch {
                    continuation.resume(returning: (-1, error.localizedDescription))
                }
            }
        }
    }

    private func trimOutput(_ text: String) -> String {
        let value = text.trimmingCharacters(in: .whitespacesAndNewlines)
        return value.isEmpty ? "（无输出）" : value
    }

    // MARK: - Small helpers

    /// Accept Bark URLs like https://api.day.app/<22-char-key> and split the
    /// key into the dedicated Device key field.
    private func normalizeBarkFields() -> Bool {
        let originalServer = server
        let originalKey = deviceKey
        guard let components = URLComponents(string: server.trimmingCharacters(in: .whitespacesAndNewlines)),
              let scheme = components.scheme,
              let host = components.host else {
            return false
        }
        var path = components.path
        while path.hasSuffix("/") { path.removeLast() }
        guard !path.isEmpty, path != "/push" else { return false }
        let segment = String(path.dropFirst())
        guard !segment.contains("/") else { return false }
        let keyLike = segment.count == 22 && segment.allSatisfy { $0.isLetter || $0.isNumber }
        let matchesProvided = !deviceKey.isEmpty && segment == deviceKey
        guard keyLike || matchesProvided else { return false }
        if deviceKey.isEmpty { deviceKey = segment }
        var base = URLComponents()
        base.scheme = scheme
        base.host = host
        base.port = components.port
        server = base.string ?? server
        return server != originalServer || deviceKey != originalKey
    }

    private func expand(_ path: String) -> String {
        return NSString(string: path).expandingTildeInPath
    }

    private func string(_ value: Any?, default fallback: String) -> String {
        return value as? String ?? fallback
    }

    private func bool(_ value: Any?, default fallback: Bool) -> Bool {
        if let value = value as? Bool { return value }
        if let number = value as? NSNumber { return number.boolValue }
        return fallback
    }
}

struct PushRecord: Identifiable {
    let id = UUID()
    let time: String
    let title: String
    let body: String
    let kind: String
    let ok: Bool
    let status: Int?

    var shortTime: String {
        String(time.replacingOccurrences(of: "T", with: " ").prefix(19))
    }
}

struct ContentView: View {
    @ObservedObject var model: AppModel
    private let timer = Timer.publish(every: 8, on: .main, in: .common).autoconnect()

    var body: some View {
        ZStack {
            background
            VStack(spacing: 0) {
                header
                Divider().overlay(Color.white.opacity(0.08))
                ScrollView {
                    HStack(alignment: .top, spacing: 16) {
                        VStack(alignment: .leading, spacing: 16) {
                            barkCard
                            agentsCard
                            quietCard
                        }
                        .frame(maxWidth: .infinity, alignment: .topLeading)

                        VStack(alignment: .leading, spacing: 16) {
                            statusCard
                            historyCard
                            testCard
                            quickCard
                        }
                        .frame(width: 330)
                    }
                    .padding(20)
                }
                Divider().overlay(Color.white.opacity(0.08))
                footerView
            }
        }
        .frame(minWidth: 1120, minHeight: 880)
        .preferredColorScheme(.dark)
        .onAppear {
            NSApp.appearance = NSAppearance(named: .darkAqua)
            model.loadIfNeeded()
        }
        .onReceive(timer) { _ in
            model.refreshStatus()
        }
        .alert(item: $model.alert) { info in
            Alert(title: Text(info.title), message: Text(info.message), dismissButton: .default(Text("好")))
        }
    }

    private var background: some View {
        LinearGradient(
            colors: [
                Color(red: 0.05, green: 0.05, blue: 0.07),
                Color(red: 0.10, green: 0.08, blue: 0.14),
            ],
            startPoint: .topLeading,
            endPoint: .bottomTrailing
        )
        .ignoresSafeArea()
    }

    private var header: some View {
        HStack(spacing: 14) {
            Image(nsImage: NSApp.applicationIconImage)
                .resizable()
                .frame(width: 46, height: 46)
            VStack(alignment: .leading, spacing: 2) {
                Text("Agent2Bark")
                    .font(.system(size: 22, weight: .bold))
                Text("监控 Codex / Trae / DSH / WorkBuddy 状态，实时推送到 iPhone")
                    .font(.caption)
                    .foregroundStyle(.secondary)
            }
            Spacer(minLength: 12)
            HStack(spacing: 8) {
                statusPill(title: model.running ? "监控运行中" : "监控未运行",
                           color: model.running ? .green : .gray,
                           icon: "dot.radiowaves.left.and.right")
                statusPill(title: model.paused ? "推送已暂停" : "推送正常",
                           color: model.paused ? .orange : .green,
                           icon: model.paused ? "pause.circle.fill" : "bell.fill")
                statusPill(title: model.deviceKey.isEmpty ? "Key 未配置" : "Key 已配置",
                           color: model.deviceKey.isEmpty ? .red : .blue,
                           icon: "key.fill")
            }
            HStack(spacing: 8) {
                Button(model.paused ? "恢复推送" : "暂停推送") { model.togglePause() }
                Button("保存并启动") { model.saveAndStart() }
                    .buttonStyle(.borderedProminent)
            }
            .controlSize(.small)
            .disabled(model.busy)
        }
        .padding(.horizontal, 20)
        .padding(.vertical, 14)
    }

    // MARK: - Left column

    private var barkCard: some View {
        card("Bark 推送设置", icon: "bell.badge.fill") {
            VStack(alignment: .leading, spacing: 10) {
                fieldRow("服务地址") {
                    TextField("https://api.day.app", text: $model.server)
                        .textFieldStyle(.roundedBorder)
                }
                fieldRow("Device key") {
                    HStack(spacing: 8) {
                        Group {
                            if model.showKey {
                                TextField("Bark device key", text: $model.deviceKey)
                            } else {
                                SecureField("Bark device key", text: $model.deviceKey)
                            }
                        }
                        .textFieldStyle(.roundedBorder)
                        Toggle("显示", isOn: $model.showKey)
                            .toggleStyle(.checkbox)
                            .frame(width: 62, alignment: .leading)
                    }
                }
                HStack(spacing: 14) {
                    fieldRow("分组", width: 42) {
                        TextField("agent-alert", text: $model.group)
                            .textFieldStyle(.roundedBorder)
                    }
                    fieldRow("提示音", width: 50) {
                        TextField("留空使用默认", text: $model.sound)
                            .textFieldStyle(.roundedBorder)
                    }
                }
                fieldRow("HTTP 代理") {
                    TextField("可选，例如 http://127.0.0.1:7890", text: $model.proxy)
                        .textFieldStyle(.roundedBorder)
                }
                Toggle("等待授权使用时效性通知（timeSensitive）", isOn: $model.timeSensitive)
                    .toggleStyle(.checkbox)
                if model.serverWasNormalized {
                    Text("检测到旧配置把 device key 拼在服务地址中，已自动拆分到 Device key 输入框。点击「保存并启动」使后台服务生效。")
                        .font(.caption)
                        .foregroundStyle(.orange)
                }
                Text("device key 只保存在本机 \(model.configPath)，文件权限 600。")
                    .font(.caption2)
                    .foregroundStyle(.secondary)
            }
        }
    }

    private var agentsCard: some View {
        card("监控 Agent", icon: "cpu") {
            VStack(spacing: 8) {
                HStack(spacing: 8) {
                    Text("Agent").frame(width: 72, alignment: .leading)
                    Spacer(minLength: 8)
                    Text("等待").frame(width: 42)
                    Text("报错").frame(width: 42)
                    Text("完成").frame(width: 42)
                    Text("启用").frame(width: 48)
                }
                .font(.caption2)
                .foregroundStyle(.secondary)
                .padding(.horizontal, 10)

                agentRowNew("Codex", color: .blue,
                            enabled: $model.codexEnabled, waiting: $model.codexWaiting,
                            error: $model.codexError, done: $model.codexDone)
                agentRowNew("Trae", color: .purple,
                            enabled: $model.traeEnabled, waiting: $model.traeWaiting,
                            error: $model.traeError, done: $model.traeDone)
                agentRowNew("DSH", color: .orange,
                            enabled: $model.dshEnabled, waiting: $model.dshWaiting,
                            error: $model.dshError, done: $model.dshDone)
                agentRowNew("WorkBuddy", color: .teal,
                            enabled: $model.workbuddyEnabled, waiting: $model.workbuddyWaiting,
                            error: $model.workbuddyError, done: $model.workbuddyDone)
                Text("WorkBuddy 的等待授权需要其 PermissionRequest hook；只读模式默认关闭。")
                    .font(.caption2)
                    .foregroundStyle(.secondary)
                    .padding(.horizontal, 10)
            }
        }
    }

    private var quietCard: some View {
        card("免打扰", icon: "moon.stars.fill") {
            VStack(alignment: .leading, spacing: 10) {
                Toggle("启用免打扰时段", isOn: $model.quietEnabled)
                    .toggleStyle(.switch)
                    .controlSize(.small)
                HStack(spacing: 10) {
                    Text("从").font(.caption).foregroundStyle(.secondary)
                    TextField("23:30", text: $model.quietStart)
                        .textFieldStyle(.roundedBorder)
                        .frame(width: 80)
                    Text("到").font(.caption).foregroundStyle(.secondary)
                    TextField("07:00", text: $model.quietEnd)
                        .textFieldStyle(.roundedBorder)
                        .frame(width: 80)
                    Picker("模式", selection: $model.quietMode) {
                        Text("全静默").tag("silent")
                        Text("只推等待授权").tag("waiting_only")
                    }
                    .frame(width: 180)
                }
                .disabled(!model.quietEnabled)
            }
        }
    }

    // MARK: - Right column

    private var statusCard: some View {
        card("运行状态", icon: "waveform.path.ecg") {
            VStack(alignment: .leading, spacing: 8) {
                statusLine("监控", value: model.running ? "运行中" : "未运行",
                           color: model.running ? .green : .gray)
                statusLine("推送", value: model.paused ? "已暂停" : "正常",
                           color: model.paused ? .orange : .green)
                statusLine("Bark key", value: model.deviceKey.isEmpty ? "未配置" : "已配置",
                           color: model.deviceKey.isEmpty ? .red : .blue)
                if let pid = model.pidText {
                    statusLine("PID", value: pid, color: .secondary)
                }
                Divider().overlay(Color.white.opacity(0.06))
                Text(model.statusText)
                    .font(.system(size: 10, design: .monospaced))
                    .foregroundStyle(.secondary)
                    .textSelection(.enabled)
                HStack(spacing: 8) {
                    Button("打开日志") { model.openLog() }
                    Button("配置目录") { model.openConfigDir() }
                }
                .controlSize(.small)
            }
        }
    }

    private var historyCard: some View {
        card("消息发送历史", icon: "clock.arrow.circlepath") {
            if model.recentPushes.isEmpty {
                Text("暂无发送记录")
                    .font(.caption)
                    .foregroundStyle(.secondary)
            } else {
                ScrollView {
                    VStack(alignment: .leading, spacing: 8) {
                        ForEach(model.recentPushes) { item in
                            VStack(alignment: .leading, spacing: 3) {
                                HStack(spacing: 6) {
                                    Circle()
                                        .fill(item.ok ? Color.green : Color.red)
                                        .frame(width: 6, height: 6)
                                    Text(item.title)
                                        .font(.caption.weight(.semibold))
                                        .lineLimit(1)
                                    Spacer()
                                    Text(item.shortTime)
                                        .font(.caption2)
                                        .foregroundStyle(.secondary)
                                }
                                Text(item.body)
                                    .font(.caption2)
                                    .foregroundStyle(.secondary)
                                    .lineLimit(2)
                            }
                            .padding(8)
                            .background(Color.white.opacity(0.035),
                                        in: RoundedRectangle(cornerRadius: 8, style: .continuous))
                        }
                    }
                }
                .frame(maxHeight: 220)
            }
        }
    }

    private var testCard: some View {
        card("发送测试消息", icon: "paperplane.fill") {
            VStack(alignment: .leading, spacing: 8) {
                TextField("测试消息内容", text: $model.testMessage)
                    .textFieldStyle(.roundedBorder)
                Button("发送测试消息") { model.testPush(message: model.testMessage) }
                    .buttonStyle(.borderedProminent)
                    .disabled(model.busy)
                Text("发送后会记录在「消息发送历史」中。")
                    .font(.caption2)
                    .foregroundStyle(.secondary)
            }
        }
    }

    private var quickCard: some View {
        card("快捷操作", icon: "slider.horizontal.3") {
            VStack(alignment: .leading, spacing: 8) {
                Button("仅保存配置") { model.saveOnly() }
                Button("停止监控（保留配置）") { model.stopMonitoring() }
                Button("保存并启动监控") { model.saveAndStart() }
                    .buttonStyle(.borderedProminent)
                Text("停止后可从顶部或此处重新启动。")
                    .font(.caption2)
                    .foregroundStyle(.secondary)
            }
            .frame(maxWidth: .infinity, alignment: .leading)
            .disabled(model.busy)
        }
    }

    // MARK: - Footer

    private var footerView: some View {
        HStack(spacing: 12) {
            if let avatar = bundledImage("AvatarCircle") {
                Image(nsImage: avatar)
                    .resizable()
                    .scaledToFill()
                    .frame(width: 34, height: 34)
                    .clipShape(Circle())
                    .overlay(Circle().stroke(Color.secondary.opacity(0.25), lineWidth: 1))
            }
            Text("Builder: Skyline")
                .font(.callout)
                .foregroundStyle(.secondary)
            Spacer()
            Link(destination: URL(string: "https://x.com/fdhynyy93448")!) {
                HStack(spacing: 5) {
                    if let logo = bundledImage("XLogoBlue") {
                        Image(nsImage: logo)
                            .resizable()
                            .scaledToFit()
                            .frame(width: 16, height: 16)
                    }
                    Text("X")
                }
                .foregroundColor(.blue)
            }
            .buttonStyle(.plain)
            Link(destination: URL(string: "https://github.com/skylinexe7")!) {
                HStack(spacing: 5) {
                    if let logo = bundledImage("GitHubLogoBlue") {
                        Image(nsImage: logo)
                            .resizable()
                            .scaledToFit()
                            .frame(width: 16, height: 16)
                    }
                    Text("GitHub")
                }
                .foregroundColor(.blue)
            }
            .buttonStyle(.plain)
            Button("退出") { NSApp.terminate(nil) }
                .controlSize(.small)
        }
        .padding(.horizontal, 20)
        .padding(.vertical, 12)
        .background(Color.white.opacity(0.03))
    }

    // MARK: - Building blocks

    private func card<Content: View>(_ title: String, icon: String, @ViewBuilder content: () -> Content) -> some View {
        VStack(alignment: .leading, spacing: 12) {
            HStack(spacing: 8) {
                Image(systemName: icon)
                    .foregroundStyle(Color.accentColor)
                Text(title)
                    .font(.headline)
                Spacer()
            }
            content()
        }
        .padding(16)
        .background(Color(red: 0.13, green: 0.13, blue: 0.16),
                    in: RoundedRectangle(cornerRadius: 16, style: .continuous))
        .overlay(RoundedRectangle(cornerRadius: 16, style: .continuous)
            .stroke(Color.white.opacity(0.07), lineWidth: 1))
    }

    private func fieldRow<Content: View>(_ label: String, width: CGFloat = 90, @ViewBuilder content: () -> Content) -> some View {
        HStack(spacing: 10) {
            Text(label)
                .font(.callout)
                .foregroundStyle(.secondary)
                .frame(width: width, alignment: .leading)
            content()
        }
    }

    private func statusPill(title: String, color: Color, icon: String) -> some View {
        HStack(spacing: 5) {
            Image(systemName: icon)
                .font(.caption2)
            Text(title)
                .font(.caption.weight(.medium))
        }
        .foregroundStyle(color)
        .padding(.horizontal, 8)
        .padding(.vertical, 4)
        .background(color.opacity(0.12), in: Capsule())
        .overlay(Capsule().stroke(color.opacity(0.25), lineWidth: 1))
    }

    private func statusLine(_ label: String, value: String, color: Color) -> some View {
        HStack {
            Text(label)
                .font(.caption)
                .foregroundStyle(.secondary)
            Spacer()
            Text(value)
                .font(.caption.weight(.semibold))
                .foregroundStyle(color)
        }
    }

    private func agentRowNew(_ name: String, color: Color,
                             enabled: Binding<Bool>, waiting: Binding<Bool>,
                             error: Binding<Bool>, done: Binding<Bool>) -> some View {
        HStack(spacing: 8) {
            Circle()
                .fill(color)
                .frame(width: 8, height: 8)
            Text(name)
                .font(.callout.weight(.medium))
                .frame(width: 64, alignment: .leading)
            Spacer(minLength: 8)
            Toggle("", isOn: waiting)
                .labelsHidden()
                .toggleStyle(.checkbox)
                .frame(width: 42)
            Toggle("", isOn: error)
                .labelsHidden()
                .toggleStyle(.checkbox)
                .frame(width: 42)
            Toggle("", isOn: done)
                .labelsHidden()
                .toggleStyle(.checkbox)
                .frame(width: 42)
            Toggle("", isOn: enabled)
                .labelsHidden()
                .toggleStyle(.switch)
                .controlSize(.mini)
                .frame(width: 48)
        }
        .padding(.horizontal, 10)
        .padding(.vertical, 7)
        .background(Color.white.opacity(0.035),
                    in: RoundedRectangle(cornerRadius: 10, style: .continuous))
    }

    private func bundledImage(_ name: String) -> NSImage? {
        if let url = Bundle.main.url(forResource: name, withExtension: "png") {
            return NSImage(contentsOf: url)
        }
        return NSImage(named: name)
    }
}

// MARK: - Menu bar panel

struct MenuBarPanelView: View {
    @ObservedObject var model: AppModel
    @State private var tab = 0
    private let timer = Timer.publish(every: 8, on: .main, in: .common).autoconnect()

    var body: some View {
        ZStack {
            LinearGradient(
                colors: [
                    Color(red: 0.06, green: 0.06, blue: 0.08),
                    Color(red: 0.11, green: 0.09, blue: 0.15),
                ],
                startPoint: .topLeading,
                endPoint: .bottomTrailing
            )
            VStack(spacing: 0) {
                header
                Divider().overlay(Color.white.opacity(0.08))
                Picker("", selection: $tab) {
                    Text("概览").tag(0)
                    Text("设置").tag(1)
                    Text("历史").tag(2)
                }
                .pickerStyle(.segmented)
                .labelsHidden()
                .padding(.horizontal, 16)
                .padding(.vertical, 10)

                ScrollView {
                    Group {
                        switch tab {
                        case 0:
                            overviewTab
                        case 1:
                            settingsTab
                        default:
                            historyTab
                        }
                    }
                    .padding(.horizontal, 16)
                    .padding(.bottom, 14)
                }
                .frame(maxHeight: 590)

                Divider().overlay(Color.white.opacity(0.08))
                footer
            }
        }
        .frame(width: 660)
        .preferredColorScheme(.dark)
        .onAppear {
            NSApp.appearance = NSAppearance(named: .darkAqua)
            model.loadIfNeeded()
        }
        .onReceive(timer) { _ in
            model.refreshStatus()
        }
        .alert(item: $model.alert) { info in
            Alert(title: Text(info.title), message: Text(info.message), dismissButton: .default(Text("好")))
        }
    }

    private var header: some View {
        HStack(spacing: 10) {
            Image(nsImage: NSApp.applicationIconImage)
                .resizable()
                .frame(width: 34, height: 34)
            VStack(alignment: .leading, spacing: 1) {
                Text("Agent2Bark")
                    .font(.headline)
                Text("菜单栏控制面板")
                    .font(.caption2)
                    .foregroundStyle(.secondary)
            }
            Spacer(minLength: 8)
            HStack(spacing: 6) {
                statusPill(title: model.running ? "运行中" : "未运行",
                           color: model.running ? .green : .gray,
                           icon: "dot.radiowaves.left.and.right")
                statusPill(title: model.paused ? "已暂停" : "推送正常",
                           color: model.paused ? .orange : .green,
                           icon: model.paused ? "pause.circle.fill" : "bell.fill")
            }
        }
        .padding(.horizontal, 16)
        .padding(.vertical, 12)
    }

    private var overviewTab: some View {
        VStack(alignment: .leading, spacing: 12) {
            card("发送测试消息", icon: "paperplane.fill") {
                VStack(alignment: .leading, spacing: 8) {
                    TextField("测试消息内容", text: $model.testMessage)
                        .textFieldStyle(.roundedBorder)
                    Button("发送测试消息") { model.testPush(message: model.testMessage) }
                        .buttonStyle(.borderedProminent)
                        .disabled(model.busy)
                }
            }

            card("运行状态", icon: "waveform.path.ecg") {
                VStack(alignment: .leading, spacing: 8) {
                    statusLine("监控", value: model.running ? "运行中" : "未运行",
                               color: model.running ? .green : .gray)
                    statusLine("推送", value: model.paused ? "已暂停" : "正常",
                               color: model.paused ? .orange : .green)
                    statusLine("Bark key", value: model.deviceKey.isEmpty ? "未配置" : "已配置",
                               color: model.deviceKey.isEmpty ? .red : .blue)
                    if let pid = model.pidText {
                        statusLine("PID", value: pid, color: .secondary)
                    }
                    HStack(spacing: 8) {
                        Button("保存并启动") { model.saveAndStart() }
                            .buttonStyle(.borderedProminent)
                        Button(model.paused ? "恢复推送" : "暂停推送") { model.togglePause() }
                        Button("停止") { model.stopMonitoring() }
                    }
                    .controlSize(.small)
                    .disabled(model.busy)
                }
            }

            card("快捷操作", icon: "slider.horizontal.3") {
                HStack(spacing: 8) {
                    Button("仅保存配置") { model.saveOnly() }
                    Button("打开日志") { model.openLog() }
                    Button("配置目录") { model.openConfigDir() }
                }
                .controlSize(.small)
                .disabled(model.busy)
            }
        }
    }

    private var settingsTab: some View {
        VStack(alignment: .leading, spacing: 12) {
            card("Bark 推送设置", icon: "bell.badge.fill") {
                VStack(alignment: .leading, spacing: 10) {
                    fieldRow("服务地址", width: 76) {
                        TextField("https://api.day.app", text: $model.server)
                            .textFieldStyle(.roundedBorder)
                    }
                    fieldRow("Device key", width: 76) {
                        HStack(spacing: 8) {
                            Group {
                                if model.showKey {
                                    TextField("Bark device key", text: $model.deviceKey)
                                } else {
                                    SecureField("Bark device key", text: $model.deviceKey)
                                }
                            }
                            .textFieldStyle(.roundedBorder)
                            Toggle("显示", isOn: $model.showKey)
                                .toggleStyle(.checkbox)
                                .frame(width: 58, alignment: .leading)
                        }
                    }
                    fieldRow("HTTP 代理", width: 76) {
                        TextField("可选，例如 http://127.0.0.1:7890", text: $model.proxy)
                            .textFieldStyle(.roundedBorder)
                    }
                    HStack(spacing: 14) {
                        fieldRow("分组", width: 40) {
                            TextField("agent-alert", text: $model.group)
                                .textFieldStyle(.roundedBorder)
                        }
                        fieldRow("提示音", width: 48) {
                            TextField("留空使用默认", text: $model.sound)
                                .textFieldStyle(.roundedBorder)
                        }
                    }
                    Toggle("等待授权使用时效性通知（timeSensitive）", isOn: $model.timeSensitive)
                        .toggleStyle(.checkbox)
                    if model.serverWasNormalized {
                        Text("检测到旧配置把 device key 拼在服务地址中，已自动拆分到 Device key 输入框。点击「保存并启动」使后台服务生效。")
                            .font(.caption)
                            .foregroundStyle(.orange)
                    }
                }
            }

            card("监控 Agent", icon: "cpu") {
                VStack(spacing: 8) {
                    HStack(spacing: 8) {
                        Text("Agent").frame(width: 64, alignment: .leading)
                        Spacer(minLength: 8)
                        Text("等待").frame(width: 38)
                        Text("报错").frame(width: 38)
                        Text("完成").frame(width: 38)
                        Text("启用").frame(width: 44)
                    }
                    .font(.caption2)
                    .foregroundStyle(.secondary)
                    .padding(.horizontal, 10)

                    agentRowCompact("Codex", color: .blue,
                                    enabled: $model.codexEnabled, waiting: $model.codexWaiting,
                                    error: $model.codexError, done: $model.codexDone)
                    agentRowCompact("Trae", color: .purple,
                                    enabled: $model.traeEnabled, waiting: $model.traeWaiting,
                                    error: $model.traeError, done: $model.traeDone)
                    agentRowCompact("DSH", color: .orange,
                                    enabled: $model.dshEnabled, waiting: $model.dshWaiting,
                                    error: $model.dshError, done: $model.dshDone)
                    agentRowCompact("WorkBuddy", color: .teal,
                                    enabled: $model.workbuddyEnabled, waiting: $model.workbuddyWaiting,
                                    error: $model.workbuddyError, done: $model.workbuddyDone)
                    Text("WorkBuddy 等待授权需其 PermissionRequest hook；只读模式默认关闭。")
                        .font(.caption2)
                        .foregroundStyle(.secondary)
                        .padding(.horizontal, 10)
                }
            }

            card("免打扰", icon: "moon.stars.fill") {
                VStack(alignment: .leading, spacing: 10) {
                    Toggle("启用免打扰时段", isOn: $model.quietEnabled)
                        .toggleStyle(.switch)
                        .controlSize(.small)
                    HStack(spacing: 10) {
                        Text("从").font(.caption).foregroundStyle(.secondary)
                        TextField("23:30", text: $model.quietStart)
                            .textFieldStyle(.roundedBorder)
                            .frame(width: 76)
                        Text("到").font(.caption).foregroundStyle(.secondary)
                        TextField("07:00", text: $model.quietEnd)
                            .textFieldStyle(.roundedBorder)
                            .frame(width: 76)
                        Picker("模式", selection: $model.quietMode) {
                            Text("全静默").tag("silent")
                            Text("只推等待授权").tag("waiting_only")
                        }
                        .frame(width: 170)
                    }
                    .disabled(!model.quietEnabled)
                }
            }

            HStack(spacing: 8) {
                Button("仅保存配置") { model.saveOnly() }
                Button("保存并启动") { model.saveAndStart() }
                    .buttonStyle(.borderedProminent)
                Spacer()
            }
            .controlSize(.small)
            .disabled(model.busy)
        }
    }

    private var historyTab: some View {
        card("消息发送历史", icon: "clock.arrow.circlepath") {
            if model.recentPushes.isEmpty {
                Text("暂无发送记录")
                    .font(.caption)
                    .foregroundStyle(.secondary)
                    .padding(.vertical, 8)
            } else {
                VStack(alignment: .leading, spacing: 8) {
                    ForEach(model.recentPushes) { item in
                        VStack(alignment: .leading, spacing: 3) {
                            HStack(spacing: 6) {
                                Circle()
                                    .fill(item.ok ? Color.green : Color.red)
                                    .frame(width: 6, height: 6)
                                Text(item.title)
                                    .font(.caption.weight(.semibold))
                                    .lineLimit(1)
                                Spacer()
                                Text(item.shortTime)
                                    .font(.caption2)
                                    .foregroundStyle(.secondary)
                            }
                            Text(item.body)
                                .font(.caption2)
                                .foregroundStyle(.secondary)
                                .lineLimit(3)
                        }
                        .padding(8)
                        .background(Color.white.opacity(0.035),
                                    in: RoundedRectangle(cornerRadius: 8, style: .continuous))
                    }
                }
            }
        }
    }

    private var footer: some View {
        HStack(spacing: 10) {
            if let avatar = bundledImage("AvatarCircle") {
                Image(nsImage: avatar)
                    .resizable()
                    .scaledToFill()
                    .frame(width: 28, height: 28)
                    .clipShape(Circle())
                    .overlay(Circle().stroke(Color.secondary.opacity(0.25), lineWidth: 1))
            }
            Text("Builder: Skyline")
                .font(.caption)
                .foregroundStyle(.secondary)
            Spacer()
            Link(destination: URL(string: "https://x.com/fdhynyy93448")!) {
                HStack(spacing: 4) {
                    if let logo = bundledImage("XLogoBlue") {
                        Image(nsImage: logo)
                            .resizable()
                            .scaledToFit()
                            .frame(width: 14, height: 14)
                    }
                    Text("X")
                }
                .foregroundColor(.blue)
            }
            .buttonStyle(.plain)
            Link(destination: URL(string: "https://github.com/skylinexe7")!) {
                HStack(spacing: 4) {
                    if let logo = bundledImage("GitHubLogoBlue") {
                        Image(nsImage: logo)
                            .resizable()
                            .scaledToFit()
                            .frame(width: 14, height: 14)
                    }
                    Text("GitHub")
                }
                .foregroundColor(.blue)
            }
            .buttonStyle(.plain)
            Button("退出") { NSApp.terminate(nil) }
                .controlSize(.small)
            Button("完整窗口") { MainWindowController.shared.show(model: model) }
                .controlSize(.small)
        }
        .padding(.horizontal, 16)
        .padding(.vertical, 10)
        .background(Color.white.opacity(0.03))
    }

    private func card<Content: View>(_ title: String, icon: String, @ViewBuilder content: () -> Content) -> some View {
        VStack(alignment: .leading, spacing: 12) {
            HStack(spacing: 8) {
                Image(systemName: icon)
                    .foregroundStyle(Color.accentColor)
                Text(title)
                    .font(.headline)
                Spacer()
            }
            content()
        }
        .padding(14)
        .background(Color(red: 0.13, green: 0.13, blue: 0.16),
                    in: RoundedRectangle(cornerRadius: 14, style: .continuous))
        .overlay(RoundedRectangle(cornerRadius: 14, style: .continuous)
            .stroke(Color.white.opacity(0.07), lineWidth: 1))
    }

    private func fieldRow<Content: View>(_ label: String, width: CGFloat = 76, @ViewBuilder content: () -> Content) -> some View {
        HStack(spacing: 10) {
            Text(label)
                .font(.callout)
                .foregroundStyle(.secondary)
                .frame(width: width, alignment: .leading)
            content()
        }
    }

    private func statusPill(title: String, color: Color, icon: String) -> some View {
        HStack(spacing: 4) {
            Image(systemName: icon)
                .font(.caption2)
            Text(title)
                .font(.caption2.weight(.medium))
        }
        .foregroundStyle(color)
        .padding(.horizontal, 7)
        .padding(.vertical, 4)
        .background(color.opacity(0.12), in: Capsule())
        .overlay(Capsule().stroke(color.opacity(0.25), lineWidth: 1))
    }

    private func statusLine(_ label: String, value: String, color: Color) -> some View {
        HStack {
            Text(label)
                .font(.caption)
                .foregroundStyle(.secondary)
            Spacer()
            Text(value)
                .font(.caption.weight(.semibold))
                .foregroundStyle(color)
        }
    }

    private func agentRowCompact(_ name: String, color: Color,
                                 enabled: Binding<Bool>, waiting: Binding<Bool>,
                                 error: Binding<Bool>, done: Binding<Bool>) -> some View {
        HStack(spacing: 8) {
            Circle()
                .fill(color)
                .frame(width: 8, height: 8)
            Text(name)
                .font(.callout.weight(.medium))
                .frame(width: 58, alignment: .leading)
            Spacer(minLength: 8)
            Toggle("", isOn: waiting)
                .labelsHidden()
                .toggleStyle(.checkbox)
                .frame(width: 38)
            Toggle("", isOn: error)
                .labelsHidden()
                .toggleStyle(.checkbox)
                .frame(width: 38)
            Toggle("", isOn: done)
                .labelsHidden()
                .toggleStyle(.checkbox)
                .frame(width: 38)
            Toggle("", isOn: enabled)
                .labelsHidden()
                .toggleStyle(.switch)
                .controlSize(.mini)
                .frame(width: 44)
        }
        .padding(.horizontal, 10)
        .padding(.vertical, 7)
        .background(Color.white.opacity(0.035),
                    in: RoundedRectangle(cornerRadius: 10, style: .continuous))
    }

    private func bundledImage(_ name: String) -> NSImage? {
        if let url = Bundle.main.url(forResource: name, withExtension: "png") {
            return NSImage(contentsOf: url)
        }
        return NSImage(named: name)
    }
}
