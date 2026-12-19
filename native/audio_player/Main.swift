import Foundation
import Darwin

@main
struct GemmaAudioPlayer {
    static func main() {
        let player = AudioPlayer()
        var buffer = Data(), finished = false
        output(["event": "ready", "pid": getpid(), "protocol": 1])
        while !finished {
            let chunk = FileHandle.standardInput.availableData
            if chunk.isEmpty { break }
            buffer.append(chunk)
            if buffer.count > 24 * 1024 * 1024 {
                output(["event": "error", "error": "Input frame too large"]); break
            }
            // Avoid repeatedly scanning the entire base64 message as pipe chunks arrive.
            if !chunk.contains(10) { continue }
            while let end = buffer.firstIndex(of: 10) {
                let line = Data(buffer[..<end])
                buffer.removeSubrange(...end)
                let began = milliseconds()
                let shouldQuit: Bool = autoreleasepool { do {
                    guard let request = try JSONSerialization.jsonObject(with: line) as? [String: Any] else {
                        throw AudioFailure.invalid("Expected an object")
                    }
                    player.control.sync { autoreleasepool {
                        do {
                            var reply = try player.handle(request, began: began)
                            reply["handled_ms"] = milliseconds() - began
                            reply["event"] = "response"; reply["ok"] = true
                            reply["request"] = request["request"] ?? NSNull()
                            output(reply)
                        } catch {
                            output(["event": "response", "ok": false,
                                    "request": request["request"] ?? NSNull(),
                                    "error": String(describing: error)])
                        }
                    } }
                    return request["command"] as? String == "quit"
                } catch { output(["event": "error", "error": String(describing: error)]) }
                    return false
                }
                if shouldQuit { finished = true; break }
            }
        }
        player.control.sync { _ = try? player.handle(["command": "quit"], began: milliseconds()) }
    }
}
