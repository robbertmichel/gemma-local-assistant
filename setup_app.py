"""Build the local macOS app wrapper with py2app alias mode."""

from setuptools import setup


setup(
    name="Voice Assistant",
    app=["app.py"],
    options={"py2app": {
        "alias": True,
        "argv_emulation": False,
        "iconfile": "Gemma.icns",
        "plist": {
            "CFBundleIdentifier": "com.robbertmichel.voiceassistant",
            "CFBundleDisplayName": "Voice Assistant",
            "NSMicrophoneUsageDescription": (
                "Voice Assistant uses the microphone only when voice mode is started."
            ),
        },
    }},
)
