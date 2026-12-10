import subprocess
import time
import urllib.request
import webbrowser
from pathlib import Path

from Foundation import NSProcessInfo


OPEN_WEBUI_URL = "http://localhost:3000"
OPEN_WEBUI_IMAGE = "ghcr.io/open-webui/open-webui:v0.13.5"
PROJECT_ROOT = Path(__file__).resolve().parent
GEMMA_URL = "http://127.0.0.1:8765"


def ensure_open_webui():
    existing = subprocess.run(
        ["docker", "container", "inspect", "open-webui"],
        capture_output=True,
        text=True,
    )
    if existing.returncode == 0:
        command = ["docker", "start", "open-webui"]
    else:
        command = [
            "docker", "run", "-d", "--name", "open-webui",
            "-p", "3000:8080", "--add-host=host.docker.internal:host-gateway",
            "-e", "DEFAULT_MODELS=gemma4-26b-16k:latest",
            "-v", "open-webui:/app/backend/data", OPEN_WEBUI_IMAGE,
        ]
    subprocess.run(command, check=True)


def wait_for_ui():
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(OPEN_WEBUI_URL, timeout=2):
                pass
            return
        except Exception:
            time.sleep(1)
    raise TimeoutError("Open WebUI did not become ready at " + OPEN_WEBUI_URL)


def open_webui() -> None:
    ensure_open_webui()
    wait_for_ui()
    webbrowser.open(OPEN_WEBUI_URL)


def open_webui_window() -> None:
    ensure_open_webui()
    wait_for_ui()
    python = PROJECT_ROOT / ".venv-stagehand315" / "bin" / "python"
    if not python.exists():
        raise RuntimeError("Desktop webview environment is missing")
    log = PROJECT_ROOT / "webui-window.log"
    with log.open("a") as output:
        subprocess.Popen([str(python), str(PROJECT_ROOT / "webui_window.py"), OPEN_WEBUI_URL],
                         cwd=PROJECT_ROOT, stdout=output, stderr=subprocess.STDOUT,
                         start_new_session=True)


def main() -> None:
    NSProcessInfo.processInfo().setProcessName_("Gemma")
    open_gemma_chat()


def open_gemma_chat() -> None:
    try:
        urllib.request.urlopen(GEMMA_URL + "/api/health", timeout=2).close()
    except Exception:
        python = PROJECT_ROOT / ".venv-app" / "bin" / "python"
        if not python.exists():
            raise RuntimeError("Gemma's Python environment is missing")
        with (PROJECT_ROOT / "gemma-web.log").open("a") as output:
            subprocess.Popen([str(python), str(PROJECT_ROOT / "web_server.py")],
                             cwd=PROJECT_ROOT, stdout=output,
                             stderr=subprocess.STDOUT, start_new_session=True)
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            try:
                urllib.request.urlopen(GEMMA_URL + "/api/health", timeout=1).close()
                break
            except Exception:
                time.sleep(0.3)
        else:
            raise RuntimeError("Gemma web interface did not start; see gemma-web.log")
    subprocess.run(["open", GEMMA_URL], check=True)


if __name__ == "__main__":
    main()
