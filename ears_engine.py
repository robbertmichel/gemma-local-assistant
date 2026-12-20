from voice.small_transcription import load_transcriber
from voice.transcription import wake_text
import sounddevice as sd
import numpy as np
from collections import deque

class EarsEngine:
    def __init__(self, model_size="small"):
        print(f"--- Initializing Ears (Whisper {model_size} model) ---")
        self.model = load_transcriber(model_size)
        self.fs = 16000  # Whisper expects 16kHz audio

    def listen(self, max_duration: float = 30, silence_seconds: float = 1.2, *, wake: bool = False) -> str:
        """Capture speech until a pause, then transcribe the completed utterance."""
        print("🎤 Listening... speak now (pause to finish)")
        try:
            block_size = self.fs // 10
            blocks = []
            pre_roll = deque(maxlen=5)
            heard_speech = False
            speech_blocks = 0
            quiet_blocks = 0
            with sd.InputStream(samplerate=self.fs, channels=1, dtype="float32",
                                blocksize=block_size) as stream:
                for _ in range(int(max_duration * 10)):
                    block, overflowed = stream.read(block_size)
                    if overflowed:
                        print("Microphone input overflowed; audio may be incomplete")
                    audio = block[:, 0].copy()
                    level = float(np.sqrt(np.mean(audio * audio)))
                    active = level > 0.008
                    if not heard_speech:
                        pre_roll.append(audio)
                        speech_blocks = speech_blocks + 1 if active else 0
                        if speech_blocks >= 2:
                            heard_speech = True
                            blocks.extend(pre_roll)
                            print("👂 Speech detected")
                    else:
                        blocks.append(audio)
                        quiet_blocks = 0 if active else quiet_blocks + 1
                        if quiet_blocks >= int(silence_seconds * 10):
                            break
            if not heard_speech:
                return ""
            recording = np.concatenate(blocks)
            print("👂 Transcribing...")
            options = {"fp16": False}
            if wake:
                options.update(initial_prompt="Hey Gemma. Bye Gemma.",
                               condition_on_previous_text=False, temperature=0.0)
            result = self.model.transcribe(recording, **options)
            return wake_text(result) if wake else result["text"].strip()
        except Exception as e:
            print(f"Error during listening: {e}")
            return ""

