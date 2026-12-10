"""Install the monthly hosts-list refresh for the current macOS user."""

import plistlib
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = Path(__file__).with_name("com.gemma.pihole-update.plist.in")
LABEL = "com.gemma.pihole-update"


def render_launch_agent(project_root: Path = ROOT) -> bytes:
    root = project_root.resolve()
    python = root / ".venv-stagehand315" / "bin" / "python"
    if not python.is_file():
        raise FileNotFoundError(f"Create the browser environment first: {python}")
    with TEMPLATE.open("rb") as source:
        agent = plistlib.load(source)
    agent["ProgramArguments"][0] = str(python)
    agent["WorkingDirectory"] = str(root)
    log = str(root / "browser_agent" / "pihole-update.log")
    agent["StandardOutPath"] = log
    agent["StandardErrorPath"] = log
    return plistlib.dumps(agent)


def install_launch_agent(destination: Path | None = None) -> Path:
    target = destination or Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(".plist.tmp")
    temporary.write_bytes(render_launch_agent())
    temporary.replace(target)
    return target


if __name__ == "__main__":
    print(f"Installed {install_launch_agent()}")
