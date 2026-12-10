from ears_engine import EarsEngine

_ears = EarsEngine()

def listen_for_speech():
    """Listen and return transcribed speech."""
    text = _ears.listen()
    return text or None
