"""Conservative segment filtering for unattended wake-mode transcription.

Uses metadata exposed by openai-whisper; thresholds are trial settings, not VAD.
Explicit dictation retains Whisper's complete result for user review.
"""

import math


def wake_text(result: dict) -> str:
    """Reject uncertain/repetitive segments before automatic command handling."""
    accepted = []
    for segment in result.get("segments", []):
        values = [segment.get(key) for key in
                  ("no_speech_prob", "avg_logprob", "compression_ratio")]
        if any(not isinstance(value, (int, float)) or not math.isfinite(value)
               for value in values):
            continue
        silence, logprob, compression = values
        if silence >= 0.6 or logprob < -1.0 or compression > 2.4:
            continue
        accepted.append(segment.get("text", "").strip())
    return " ".join(text for text in accepted if text)
