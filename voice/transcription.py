"""Conservative segment filtering for unattended wake-mode transcription.

Uses metadata exposed by openai-whisper; thresholds are trial settings, not VAD.
Explicit dictation retains Whisper's complete result for user review.
"""

import math


def wake_text(result: dict) -> str:
    """Reject an unreliable utterance without dropping negation or amounts."""
    if not isinstance(result, dict) or not isinstance(result.get('segments'), list):
        return ''
    accepted = []
    for segment in result['segments']:
        if not isinstance(segment, dict) or not isinstance(segment.get('text'), str):
            return ''
        text = segment['text'].strip()
        if not text:
            continue
        values = [segment.get(key) for key in
                  ("no_speech_prob", "avg_logprob", "compression_ratio")]
        if any(isinstance(value, bool) or not isinstance(value, (int, float))
               for value in values):
            return ''
        silence, logprob, compression = values
        # Check bounded ranges before conversion, including enormous integers.
        if (not (0 <= silence < .6 and -1 <= logprob <= 0 and 0 < compression <= 2.4)
                or any(not math.isfinite(value) for value in values)):
            return ''
        accepted.append(text)
    return " ".join(text for text in accepted if text)
