import Foundation
import Speech
import Darwin

func output(_ value: [String: Any]) throws {
    let data = try JSONSerialization.data(withJSONObject: value, options: [.sortedKeys])
    print(String(decoding: data, as: UTF8.self))
}

@main
struct GemmaSpeech {
    static func main() async {
        do { try output(await run(Array(CommandLine.arguments.dropFirst()))) }
        catch {
            let failure = error as? SpeechFailure
            try? output(["ok": false, "code": failure?.code ?? "analysis_failed",
                         "error": failure?.message ?? error.localizedDescription])
            exit(1)
        }
    }

    static func run(_ args: [String]) async throws -> [String: Any] {
        guard #available(macOS 26.0, *) else {
            throw SpeechFailure(code: "unsupported_os", message: "Apple speech requires macOS 26 or newer.")
        }
        if args == ["status"] { return await status() }
        if args.first == "status", args.count == 3 {
            guard ["auto", "transcriber", "dictation"].contains(args[2]) else {
                throw SpeechFailure(code: "arguments", message: "Choose auto, transcriber or dictation.")
            }
            let locale = Locale(identifier: args[1])
            let (module, selected) = try await selectModule(engine: args[2], locale: locale)
            return ["ok": true, "locale": locale.identifier, "engine": selected,
                    "installed": await AssetInventory.status(forModules: [module]) == .installed,
                    "capture_started": false, "assets_requested": false]
        }
        if args.first == "batch", args.count == 5 {
            var runs: [[String: Any]] = []
            for _ in 0..<6 {
                runs.append(try await run(["transcribe"] + Array(args.dropFirst())))
            }
            return ["ok": true, "runs": runs]
        }
        guard let command = args.first, ["prepare", "transcribe"].contains(command),
              (command == "prepare" ? args.count == 3 : (4...5).contains(args.count)) else {
            throw SpeechFailure(code: "arguments", message: "Use: status [LOCALE ENGINE] | prepare LOCALE ENGINE | transcribe FILE LOCALE ENGINE [RETENTION] | batch FILE LOCALE ENGINE RETENTION.")
        }
        let engine = args[command == "prepare" ? 2 : 3]
        let retentionName = args.count == 5 ? args[4] : "while-in-use"
        let retentions: [String: SpeechAnalyzer.Options.ModelRetention] = [
            "while-in-use": .whileInUse, "lingering": .lingering, "process-lifetime": .processLifetime]
        guard ["auto", "transcriber", "dictation"].contains(engine),
              let retention = retentions[retentionName] else {
            throw SpeechFailure(code: "arguments", message: "Invalid engine or retention. Use auto/transcriber/dictation and while-in-use/lingering/process-lifetime.")
        }
        let began = ContinuousClock.now
        let locale = Locale(identifier: args[command == "prepare" ? 1 : 2])
        let (module, selected) = try await selectModule(engine: engine, locale: locale)
        if command == "prepare" {
            if let installation = try await AssetInventory.assetInstallationRequest(supporting: [module]) {
                try await installation.downloadAndInstall()
            }
            return ["ok": true, "engine": selected,
                    "installed": await AssetInventory.status(forModules: [module]) == .installed]
        }
        guard await AssetInventory.status(forModules: [module]) == .installed else {
            throw SpeechFailure(code: "assets_missing", message: "Apple language model is not installed. Run the helper's prepare command explicitly, or use Whisper.")
        }
        let selectedAt = ContinuousClock.now
        let text = try await transcribeFile(args[1], module: module, retention: retention)
        let finished = ContinuousClock.now
        var usage = rusage()
        let measured = getrusage(RUSAGE_SELF, &usage) == 0
        return ["ok": true, "text": text, "engine": selected, "locale": locale.identifier,
                "retention": retentionName,
                "peak_process_rss_bytes": measured ? usage.ru_maxrss : -1,
                "timings": ["setup_ms": milliseconds(began.duration(to: selectedAt)),
                            "analysis_ms": milliseconds(selectedAt.duration(to: finished)),
                            "total_ms": milliseconds(began.duration(to: finished))]]
    }

    @available(macOS 26.0, *)
    static func status() async -> [String: Any] {
        let available = SpeechTranscriber.isAvailable
        return ["ok": true, "speech_transcriber_available": available,
                "transcriber_supported": available ? await SpeechTranscriber.supportedLocales.map(\.identifier).sorted() : [],
                "transcriber_installed": available ? await SpeechTranscriber.installedLocales.map(\.identifier).sorted() : [],
                "dictation_supported": await DictationTranscriber.supportedLocales.map(\.identifier).sorted(),
                "dictation_installed": await DictationTranscriber.installedLocales.map(\.identifier).sorted(),
                "capture_started": false, "assets_requested": false]
    }

    static func milliseconds(_ duration: Duration) -> Double {
        Double(duration.components.seconds) * 1000 + Double(duration.components.attoseconds) / 1e15
    }
}
