import Foundation
import AVFAudio

final class AudioPlayer: @unchecked Sendable {
    let control = DispatchQueue(label: "com.gemma.audio-player")
    private var engine: AVAudioEngine?
    private var player: AVAudioPlayerNode?
    private var generation = 0
    private var timeline: AVAudioFramePosition = 0
    private var timer: DispatchSourceTimer?
    private var ignoredCallbacks = 0
    private struct Pending {
        let start: AVAudioFramePosition
        let began: Double
        let buffer: AVAudioPCMBuffer
        var rendered = false
    }
    private var pending: [String: Pending] = [:]

    private func prepare(_ format: AVAudioFormat) throws {
        if let node = player {
            guard node.outputFormat(forBus: 0) == format else {
                throw AudioFailure.invalid("Release the engine before changing audio format")
            }
            return
        }
        let candidate = AVAudioEngine(), node = AVAudioPlayerNode()
        candidate.attach(node)
        candidate.connect(node, to: candidate.mainMixerNode, format: format)
        candidate.prepare()
        try candidate.start()
        engine = candidate; player = node
    }

    private func pollRender() {
        guard timer == nil else { return }
        let clock = DispatchSource.makeTimerSource(queue: control)
        clock.schedule(deadline: .now(), repeating: .milliseconds(2))
        clock.setEventHandler { [weak self] in
            guard let self, let node = self.player,
                  let render = node.lastRenderTime,
                  let time = node.playerTime(forNodeTime: render) else { return }
            for id in Array(self.pending.keys) {
                guard var item = self.pending[id], !item.rendered, time.sampleTime > item.start else { continue }
                item.rendered = true; self.pending[id] = item
                output(["event": "render", "id": id, "generation": self.generation,
                        "render_observed_ms": milliseconds() - item.began])
            }
            if self.pending.values.allSatisfy({ $0.rendered }) {
                self.timer?.cancel(); self.timer = nil
            }
        }
        timer = clock; clock.resume()
    }

    private func stop(_ epoch: Int, release: Bool) throws -> [String: Any] {
        guard epoch > generation else { throw AudioFailure.invalid("Stale stop generation") }
        generation = epoch
        let cancelled = Array(pending.keys).sorted()
        timer?.cancel(); timer = nil
        player?.stop(); pending.removeAll(); timeline = 0
        if release { engine?.stop(); player = nil; engine = nil }
        return ["generation": generation, "cancelled": cancelled, "pending": pending.count,
                "playing": player?.isPlaying ?? false, "engine_running": engine?.isRunning ?? false]
    }

    private func play(_ request: [String: Any], began: Double) throws -> [String: Any] {
        guard let epoch = request["generation"] as? Int, epoch == generation,
              let id = request["id"] as? String,
              id.range(of: "^[a-zA-Z0-9_-]{1,64}$", options: .regularExpression) != nil,
              pending[id] == nil, pending.count < 4 else {
            throw AudioFailure.invalid("Stale generation, invalid/duplicate id or full queue")
        }
        let decodeBegan = milliseconds(), buffer = try loadAudio(request)
        let decoded = milliseconds(), cold = engine == nil
        try prepare(buffer.format)
        guard let node = player else { throw AudioFailure.invalid("Audio engine unavailable") }
        let volume = (request["volume"] as? NSNumber)?.floatValue ?? 0
        guard volume.isFinite, volume >= 0, volume <= 1 else { throw AudioFailure.invalid("Invalid volume") }
        engine?.mainMixerNode.outputVolume = volume
        if pending.isEmpty, let render = node.lastRenderTime,
           let time = node.playerTime(forNodeTime: render) {
            timeline = max(timeline, time.sampleTime)
        }
        pending[id] = Pending(start: timeline, began: began, buffer: buffer)
        timeline += AVAudioFramePosition(buffer.frameLength)
        node.scheduleBuffer(buffer, completionCallbackType: .dataPlayedBack) { [weak self] _ in
            self?.control.async { [weak self] in
                guard let self else { return }
                guard self.generation == epoch, self.pending[id] != nil else {
                    self.ignoredCallbacks += 1; return
                }
                self.pending.removeValue(forKey: id)
                output(["event": "complete", "id": id, "generation": epoch])
            }
        }
        if !node.isPlaying { node.play() }
        pollRender()
        var result = audioInfo(buffer)
        result.merge(["id": id, "generation": epoch, "cold_engine": cold,
            "decode_ms": decoded - decodeBegan, "schedule_ms": milliseconds() - began,
            "pending": pending.count]) { _, new in new }
        return result
    }

    func handle(_ request: [String: Any], began: Double) throws -> [String: Any] {
        switch request["command"] as? String {
        case "inspect": return audioInfo(try loadAudio(request), hash: true)
        case "play": return try play(request, began: began)
        case "stop", "release":
            guard let epoch = request["generation"] as? Int else { throw AudioFailure.invalid("Missing generation") }
            return try stop(epoch, release: request["command"] as? String == "release")
        case "status": return ["generation": generation, "pending": pending.count,
            "playing": player?.isPlaying ?? false, "engine_running": engine?.isRunning ?? false,
            "ignored_callbacks": ignoredCallbacks]
        case "quit": return try stop(generation + 1, release: true)
        default: throw AudioFailure.invalid("Unknown command")
        }
    }
}
