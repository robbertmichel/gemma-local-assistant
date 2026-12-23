"""Build the local macOS app and optionally install its browser refresh job."""

import argparse
import plistlib
from pathlib import Path
import subprocess
import sys

from browser_agent.install_launchagent import install_launch_agent


ROOT = Path(__file__).resolve().parent
APP = ROOT / "dist" / "Voice Assistant.app"


def build_app() -> Path:
    subprocess.run([sys.executable, "setup_app.py", "py2app", "-A"], cwd=ROOT, check=True)
    info_path = APP / "Contents" / "Info.plist"
    if not info_path.is_file():
        raise RuntimeError(f"App build is missing Info.plist: {info_path}")
    with info_path.open("rb") as source:
        info = plistlib.load(source)
    if not isinstance(info.get("NSLocalNetworkUsageDescription"), str) or not info["NSLocalNetworkUsageDescription"].strip():
        raise RuntimeError("App build is missing its local-network permission explanation")
    icon_name = info.get("CFBundleIconFile")
    icon = APP / "Contents" / "Resources" / str(icon_name)
    if not icon_name or not icon.is_file():
        raise RuntimeError(f"App build is missing its Gemma icon: {icon}")
    avatar = ROOT / "web" / "static" / "gemma-avatar.png"
    if not avatar.is_file():
        raise RuntimeError(f"The web avatar is missing: {avatar}")
    return APP


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--install-launch-agent", action="store_true",
                        help="Write the per-user monthly browser hosts refresh plist")
    args = parser.parse_args()
    if args.install_launch_agent and not (ROOT / ".venv-stagehand315/bin/python").is_file():
        parser.error("Create .venv-stagehand315 before installing the LaunchAgent")
    app = build_app()
    print(f"Built {app} with Gemma.icns; web avatar is available in the checkout")
    if args.install_launch_agent:
        target = install_launch_agent()
        print(f"Wrote {target}; activate it with launchctl bootstrap")


if __name__ == "__main__":
    main()
