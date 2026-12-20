from ears_engine import EarsEngine

_ears = EarsEngine()

def listen_for_speech(*, wake: bool = False):
    """Listen and return transcribed speech."""
    text = _ears.listen(wake=wake)
    return text or None
