"""Start Gemma's private local web interface."""

import os
import signal
import threading

from web.app import app


def watch_app_parent() -> None:
    """Stop this app-owned process group if its launcher exits unexpectedly."""
    parent = os.getenv("GEMMA_APP_PARENT_PID")
    if not parent:
        return
    expected_parent = int(parent)
    # The app starts the server in a new session. Never signal a Terminal group.
    if os.getpgrp() != os.getpid():
        return
    while True:
        threading.Event().wait(1)
        if os.getppid() != expected_parent:
            os.killpg(os.getpgrp(), signal.SIGTERM)
            return


if __name__ == "__main__":
    threading.Thread(target=watch_app_parent, daemon=True).start()
    from helper_presence import snapshot
    snapshot()  # Prepare saved connection states without delaying the listener.
    app.run(host="127.0.0.1", port=8765, debug=False,
            use_reloader=False, threaded=True)
