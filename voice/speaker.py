"""CLI speech sessions share the same memory policy as browser replies."""

from contextlib import contextmanager

from voice.retention import acquire_voice


@contextmanager
def speech_session():
    engine = None

    def output(text: str) -> None:
        nonlocal engine
        if not text.strip():
            return
        if engine is None:
            engine = acquire_voice()
        engine.speak(text)

    try:
        yield output
    finally:
        if engine is not None:
            engine.close()


def speak(text: str) -> None:
    """Speak one standalone reply, then apply the installed retention policy."""
    with speech_session() as output:
        output(text)
