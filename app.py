import subprocess
import os
import signal
import time
import urllib.request
import webbrowser
from pathlib import Path

from AppKit import (NSApplication, NSBackingStoreBuffered, NSWindow,
                    NSWindowStyleMaskClosable, NSWindowStyleMaskMiniaturizable,
                    NSWindowStyleMaskResizable, NSWindowStyleMaskTitled)
from Foundation import NSObject, NSProcessInfo, NSRect, NSURL, NSURLRequest
from WebKit import (WKAudiovisualMediaTypeNone, WKMediaCaptureTypeMicrophone,
                    WKPermissionDecisionDeny, WKPermissionDecisionGrant,
                    WKWebView, WKWebViewConfiguration)


OPEN_WEBUI_URL = "http://localhost:3000"
OPEN_WEBUI_IMAGE = "ghcr.io/open-webui/open-webui:v0.13.5"
PROJECT_ROOT = Path(__file__).resolve().parent
GEMMA_URL = "http://127.0.0.1:8765"
_server = None
_chat_window = None
_web_delegate = None


class GemmaWebDelegate(NSObject):
    def webView_requestMediaCapturePermissionForOrigin_initiatedByFrame_type_decisionHandler_(
            self, _webview, origin, _frame, capture_type, decision_handler):
        local_microphone = (origin.protocol() == "http"
                            and origin.host() == "127.0.0.1"
                            and origin.port() == 8765
                            and capture_type == WKMediaCaptureTypeMicrophone)
        decision_handler(WKPermissionDecisionGrant if local_microphone else WKPermissionDecisionDeny)


def show_gemma_window() -> None:
    global _chat_window, _web_delegate
    style = (NSWindowStyleMaskTitled | NSWindowStyleMaskClosable
             | NSWindowStyleMaskMiniaturizable | NSWindowStyleMaskResizable)
    frame = NSRect((0, 0), (1440, 900))
    window = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
        frame, style, NSBackingStoreBuffered, False)
    window.setTitle_("Gemma")
    window.center()
    configuration = WKWebViewConfiguration.alloc().init()
    configuration.setMediaTypesRequiringUserActionForPlayback_(WKAudiovisualMediaTypeNone)
    webview = WKWebView.alloc().initWithFrame_configuration_(frame, configuration)
    _web_delegate = GemmaWebDelegate.alloc().init()
    webview.setUIDelegate_(_web_delegate)
    window.setContentView_(webview)
    _chat_window = window
    webview.loadRequest_(NSURLRequest.requestWithURL_(NSURL.URLWithString_(GEMMA_URL)))
    window.makeKeyAndOrderFront_(None)
    NSApplication.sharedApplication().activateIgnoringOtherApps_(True)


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
    def applicationShouldTerminateAfterLastWindowClosed_(self, _application):
        return True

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
        with (PROJECT_ROOT / "gemma-web.log").open("a") as output:
            _server = subprocess.Popen([str(python), str(PROJECT_ROOT / "web_server.py")],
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
    show_gemma_window()


if __name__ == "__main__":
    main()
