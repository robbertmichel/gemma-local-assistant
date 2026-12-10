from voice_engine import KokoroVoice

_voice = None

def speak(text: str) -> None:
    """Speak text using the shared Kokoro engine."""
    global _voice
    if _voice is None:
        _voice = KokoroVoice()
    _voice.speak(text)
