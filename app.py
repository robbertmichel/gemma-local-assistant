import subprocess
import os
import platform
import signal
import time
import urllib.request
import webbrowser
from pathlib import Path

from AppKit import NSAlert, NSApplication, NSWorkspace
from Foundation import NSBundle, NSObject, NSProcessInfo, NSURL


OPEN_WEBUI_URL = "http://localhost:3000"
OPEN_WEBUI_IMAGE = "ghcr.io/open-webui/open-webui:v0.13.5"
PROJECT_ROOT = Path(__file__).resolve().parent
GEMMA_URL = "http://127.0.0.1:8765"
_server = None
CHROME_REUSE_SCRIPT = """
on run argv
    set chatURL to item 1 of argv
    if application id "com.google.Chrome" is not running then return false
    tell application id "com.google.Chrome"
        repeat with chatWindow in windows
            set tabIndex to 0
            repeat with candidate in tabs of chatWindow
                set tabIndex to tabIndex + 1
                set tabURL to URL of candidate
                if tabURL is not missing value then
                    if tabURL is chatURL or tabURL starts with (chatURL & "/") then
                        set active tab index of chatWindow to tabIndex
                        set minimized of chatWindow to false
                        set index of chatWindow to 1
                        activate
                        return true
                    end if
                end if
            end repeat
        end repeat
    end tell
    return false
end run
"""


def default_browser_id() -> str | None:
    url = NSURL.URLWithString_(GEMMA_URL)
    application_url = NSWorkspace.sharedWorkspace().URLForApplicationToOpenURL_(url)
    if application_url is None:
        return None
    bundle = NSBundle.bundleWithURL_(application_url)
    return bundle.bundleIdentifier() if bundle is not None else None


def show_gemma_window() -> None:
    if default_browser_id() != "com.google.Chrome":
        subprocess.run(["/usr/bin/open", GEMMA_URL], check=True)
        return
    result = subprocess.run(
        ["/usr/bin/osascript", "-e", CHROME_REUSE_SCRIPT, GEMMA_URL],
        capture_output=True, text=True, timeout=30,
    )
    if result.returncode:
        if "(-1743)" not in result.stderr:
            raise RuntimeError(f"Could not check Chrome for an existing Gemma tab: {result.stderr.strip()}")
        # Launch Services can open the URL without Chrome Automation permission.
        # Tab reuse remains unavailable until the owner allows Apple Events.
        subprocess.run(["/usr/bin/open", "-b", "com.google.Chrome", GEMMA_URL], check=True)
        return
    found = result.stdout.strip()
    if found not in ("true", "false"):
        raise RuntimeError("Unexpected Chrome tab check result")
    if found == "false":
        subprocess.run(["/usr/bin/open", "-b", "com.google.Chrome", GEMMA_URL], check=True)


def stop_owned_server() -> None:
    """Stop the web server and workers started by this app instance."""
    global _server
    process = _server
    _server = None
    if process is None or process.poll() is not None:
        return
    try:
        os.killpg(process.pid, signal.SIGTERM)
    except ProcessLookupError:
        return
    try:
        process.wait(timeout=8)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        process.wait()


class GemmaAppDelegate(NSObject):
    def applicationShouldHandleReopen_hasVisibleWindows_(self, _application, _visible):
        try:
            open_gemma_chat()
        except (RuntimeError, subprocess.SubprocessError) as exc:
            alert = NSAlert.alloc().init()
            alert.setMessageText_("Could not open Gemma")
            alert.setInformativeText_(str(exc))
            alert.runModal()
        return False

    def applicationWillTerminate_(self, _notification):
        stop_owned_server()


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
    application = NSApplication.sharedApplication()
    delegate = GemmaAppDelegate.alloc().init()
    application.setDelegate_(delegate)
    try:
        open_gemma_chat()
        application.run()
    finally:
        stop_owned_server()


def open_gemma_chat() -> None:
    global _server
    try:
        urllib.request.urlopen(GEMMA_URL + "/api/health", timeout=2).close()
    except Exception:
        python = PROJECT_ROOT / ".venv-app" / "bin" / "python"
        if not python.exists():
            raise RuntimeError("Gemma's Python environment is missing")
        environment = os.environ.copy()
        environment["GEMMA_APP_PARENT_PID"] = str(os.getpid())
        from gemma_config import config_path
        if platform.machine() == "x86_64":
            if not config_path().is_file():
                environment.setdefault("GEMMA_CPU_ONLY", "1")
                environment.setdefault("KOKORO_RUNTIME", "onnx")
            native_bin = PROJECT_ROOT / ".native-runtime/llama.cpp/build-native/bin"
            environment["PATH"] = str(native_bin) + ":/opt/local/bin:/opt/local/sbin:" + environment.get("PATH", "")
        with (PROJECT_ROOT / "gemma-web.log").open("a") as output:
            _server = subprocess.Popen([str(python), str(PROJECT_ROOT / "web_server.py")],
                                       cwd=PROJECT_ROOT, env=environment, stdout=output,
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
    show_gemma_window()


if __name__ == "__main__":
    main()
