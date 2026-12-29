"""Build the local macOS app and optionally install its browser refresh job."""

import argparse
import plistlib
import platform
from pathlib import Path
import subprocess
import sys
import tempfile

from browser_agent.install_launchagent import install_launch_agent


ROOT = Path(__file__).resolve().parent
APP = ROOT / "dist" / "Voice Assistant.app"


def validate_app(bundle: Path) -> None:
    info_path = bundle / "Contents" / "Info.plist"
    if not info_path.is_file():
        raise RuntimeError(f"App build is missing Info.plist: {info_path}")
    with info_path.open("rb") as source:
        info = plistlib.load(source)
    if not isinstance(info.get("NSLocalNetworkUsageDescription"), str) or not info["NSLocalNetworkUsageDescription"].strip():
        raise RuntimeError("App build is missing its local-network permission explanation")
    icon_name = info.get("CFBundleIconFile")
    icon = bundle / "Contents" / "Resources" / str(icon_name)
    if not icon_name or not icon.is_file():
        raise RuntimeError(f"App build is missing its Gemma icon: {icon}")
    avatar = ROOT / "web" / "static" / "gemma-avatar.png"
    if not avatar.is_file():
        raise RuntimeError(f"The web avatar is missing: {avatar}")


def publish_app(staged: Path, target: Path, details: dict, *, trial: bool) -> Path:
    from native_build import record_app_launcher
    backup = staged.parent / 'previous.app'
    if backup.exists() or (trial and target.exists()):
        raise RuntimeError('Refusing to overwrite an existing trial or rollback app')
    target.parent.mkdir(parents=True, exist_ok=True)
    previous = target.exists()
    if previous:
        target.rename(backup)
    try:
        staged.rename(target)
        if not trial:
            record_app_launcher(target, details)
    except BaseException:
        if target.exists():
            target.rename(staged)
        if previous:
            backup.rename(target)
        raise
    return target


def build_app(*, stage_only: bool = False) -> Path:
    if platform.machine() == 'x86_64':
        from native_build import prepare_app_launcher
        runtime = ROOT / '.native-runtime'
        runtime.mkdir(exist_ok=True)
        stage = Path(tempfile.mkdtemp(prefix='app-build-', dir=runtime))
        subprocess.run([sys.executable, 'setup_app.py', 'py2app', '-A',
                        '--dist-dir', str(stage)], cwd=ROOT, check=True)
        staged = stage / APP.name
        details = prepare_app_launcher(staged)
        validate_app(staged)
        target = ROOT/'dist/Gemma Local Build.app' if stage_only else APP
        return publish_app(staged, target, details, trial=stage_only)
    if stage_only:
        raise RuntimeError('The staged launcher trial is currently Intel-only')
    subprocess.run([sys.executable, 'setup_app.py', 'py2app', '-A'], cwd=ROOT, check=True)
    validate_app(APP)
    return APP


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--install-launch-agent", action="store_true",
                        help="Write the per-user monthly browser hosts refresh plist")
    parser.add_argument('--stage-app', action='store_true',
                        help='Intel: build a verified separate trial, preserving the installed app')
    args = parser.parse_args()
    if args.install_launch_agent and not (ROOT / ".venv-stagehand315/bin/python").is_file():
        parser.error("Create .venv-stagehand315 before installing the LaunchAgent")
    app = build_app(stage_only=args.stage_app)
    print(f"Built {app} with Gemma.icns; web avatar is available in the checkout")
    if args.install_launch_agent:
        target = install_launch_agent()
        print(f"Wrote {target}; activate it with launchctl bootstrap")


if __name__ == "__main__":
    main()
