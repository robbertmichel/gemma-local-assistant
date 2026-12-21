"""Manual playback check for the FP16 Kokoro MLX speaker."""

from voice_engine import KokoroVoice


if __name__ == "__main__":
    voice = KokoroVoice()
    voice.speak("Hello! Kokoro is running in FP16 on your Mac.")
    voice.close()
