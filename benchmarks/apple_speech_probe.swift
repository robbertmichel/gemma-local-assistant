// Read-only capability probe: no capture, permission request or asset installation.
// Build: xcrun swiftc -parse-as-library -module-cache-path /private/tmp/gemma-swift-cache
//   benchmarks/apple_speech_probe.swift -o /private/tmp/gemma-apple-speech-probe
import Foundation
import Speech

@main
struct AppleSpeechProbe {
    static func main() async throws {
        var report: [String: Any] = [
            "os": ProcessInfo.processInfo.operatingSystemVersionString,
            "speechAuthorization": SFSpeechRecognizer.authorizationStatus().rawValue,
            "captureStarted": false,
            "assetsRequested": false
        ]
        if #available(macOS 26.0, *) {
            report["speechTranscriberAvailable"] = SpeechTranscriber.isAvailable
            if SpeechTranscriber.isAvailable {
                report["transcriberSupportedLocales"] = await SpeechTranscriber.supportedLocales.map(\.identifier).sorted()
                report["transcriberInstalledLocales"] = await SpeechTranscriber.installedLocales.map(\.identifier).sorted()
            }
            report["dictationSupportedLocales"] = await DictationTranscriber.supportedLocales.map(\.identifier).sorted()
            report["dictationInstalledLocales"] = await DictationTranscriber.installedLocales.map(\.identifier).sorted()
        } else {
            report["speechTranscriberAvailable"] = false
            report["reason"] = "SpeechAnalyzer requires macOS 26 or newer"
        }
        let data = try JSONSerialization.data(withJSONObject: report, options: [.prettyPrinted, .sortedKeys])
        print(String(decoding: data, as: UTF8.self))
    }
}
