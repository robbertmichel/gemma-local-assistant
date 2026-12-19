// Gemma's file-only adapter for Apple's public SpeechAnalyzer APIs.
import AVFoundation
import Foundation
import Speech

struct SpeechFailure: LocalizedError {
    let code: String
    let message: String
    var errorDescription: String? { message }
}

@available(macOS 26.0, *)
func selectModule(engine: String, locale: Locale) async throws -> (any SpeechModule, String) {
    if engine != "dictation", SpeechTranscriber.isAvailable,
       let supported = await SpeechTranscriber.supportedLocale(equivalentTo: locale) {
        return (SpeechTranscriber(locale: supported, preset: .transcription), "transcriber")
    }
    if engine != "transcriber",
       let supported = await DictationTranscriber.supportedLocale(equivalentTo: locale) {
        return (DictationTranscriber(locale: supported, preset: .longDictation), "dictation")
    }
    throw SpeechFailure(code: "unsupported_locale", message: "No Apple on-device module supports this device and locale. Check status or use Whisper.")
}

@available(macOS 26.0, *)
func collectResults(_ module: any SpeechModule) async throws -> String {
    var parts: [String] = []
    if let transcriber = module as? SpeechTranscriber {
        for try await result in transcriber.results where result.isFinal {
            parts.append(String(result.text.characters))
        }
    } else if let transcriber = module as? DictationTranscriber {
        for try await result in transcriber.results where result.isFinal {
            parts.append(String(result.text.characters))
        }
    }
    return parts.joined(separator: " ").trimmingCharacters(in: .whitespacesAndNewlines)
}

@available(macOS 26.0, *)
func transcribeFile(_ path: String, module: any SpeechModule,
                    retention: SpeechAnalyzer.Options.ModelRetention = .whileInUse) async throws -> String {
    let audio = try AVAudioFile(forReading: URL(fileURLWithPath: path))
    let options = SpeechAnalyzer.Options(priority: .userInitiated, modelRetention: retention)
    let analyzer = SpeechAnalyzer(modules: [module], options: options)
    let results = Task { try await collectResults(module) }
    do {
        if let end = try await analyzer.analyzeSequence(from: audio) {
            try await analyzer.finalizeAndFinish(through: end)
        } else {
            await analyzer.cancelAndFinishNow()
        }
        return try await results.value
    } catch {
        await analyzer.cancelAndFinishNow()
        results.cancel()
        throw error
    }
}
