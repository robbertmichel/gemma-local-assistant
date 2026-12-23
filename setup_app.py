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
            "CFBundleIdentifier": "com.gemma.voiceassistant",
            "CFBundleDisplayName": "Voice Assistant",
            "NSLocalNetworkUsageDescription": (
                "Gemma connects over SSH to Macs you save for shared local models and documents."
            ),
            "NSAppleEventsUsageDescription": (
                "Voice Assistant checks Chrome for an existing Gemma tab so it can reuse it."
            ),
        },
    }},
)
