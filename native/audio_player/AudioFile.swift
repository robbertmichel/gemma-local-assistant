import Foundation
import AVFAudio
import CryptoKit

enum AudioFailure: Error { case invalid(String) }

func loadAudio(_ request: [String: Any]) throws -> AVAudioPCMBuffer {
    var temporary: URL?
    defer { if let url = temporary { try? FileManager.default.removeItem(at: url) } }
    let url: URL
    if let encoded = request["audio"] as? String {
        guard encoded.utf8.count <= 24 * 1024 * 1024,
              let data = Data(base64Encoded: encoded), data.count <= 16 * 1024 * 1024 else {
            throw AudioFailure.invalid("Invalid or oversized base64 audio")
        }
        url = FileManager.default.temporaryDirectory.appendingPathComponent("gemma-audio-\(UUID()).wav")
        temporary = url
        try data.write(to: url, options: .atomic)
        try FileManager.default.setAttributes([.posixPermissions: 0o600], ofItemAtPath: url.path)
    } else if let path = request["path"] as? String, path.utf8.count < 4096 {
        url = URL(fileURLWithPath: path)
        let size = try url.resourceValues(forKeys: [.fileSizeKey]).fileSize ?? 0
        guard size <= 16 * 1024 * 1024 else { throw AudioFailure.invalid("Audio file too large") }
    } else { throw AudioFailure.invalid("Provide a file path or base64 audio") }
    let file = try AVAudioFile(forReading: url)
    guard file.length > 0, file.length <= 12_000_000,
          file.processingFormat.channelCount <= 2,
          let buffer = AVAudioPCMBuffer(pcmFormat: file.processingFormat,
                                        frameCapacity: AVAudioFrameCount(file.length)) else {
        throw AudioFailure.invalid("Unsupported audio dimensions")
    }
    try file.read(into: buffer)
    guard buffer.floatChannelData != nil else { throw AudioFailure.invalid("Expected float PCM") }
    return buffer
}

func audioInfo(_ buffer: AVAudioPCMBuffer, hash: Bool = false) -> [String: Any] {
    var result: [String: Any] = ["frames": Int(buffer.frameLength),
        "sample_rate": buffer.format.sampleRate, "channels": Int(buffer.format.channelCount),
        "decoded_bytes": Int(buffer.frameLength) * Int(buffer.format.channelCount) * 4]
    if hash {
        var digest = SHA256()
        for channel in 0..<Int(buffer.format.channelCount) {
            digest.update(data: Data(bytes: buffer.floatChannelData![channel], count: Int(buffer.frameLength) * 4))
        }
        result["float32_sha256"] = digest.finalize().map { String(format: "%02x", $0) }.joined()
    }
    return result
}

func milliseconds() -> Double { Double(DispatchTime.now().uptimeNanoseconds) / 1_000_000 }

let outputLock = NSLock()
func output(_ value: [String: Any]) {
    guard let data = try? JSONSerialization.data(withJSONObject: value, options: [.sortedKeys]) else { return }
    outputLock.lock()
    FileHandle.standardOutput.write(data + Data([10]))
    outputLock.unlock()
}
