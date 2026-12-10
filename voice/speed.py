"""Shared bounds for Kokoro speech speed."""


DEFAULT_SPEED = 1.2


def speech_speed(value: object) -> float:
    try:
        speed = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("Speech speed must be between 0.8× and 1.6×") from exc
    if not 0.8 <= speed <= 1.6:
        raise ValueError("Speech speed must be between 0.8× and 1.6×")
    return speed
