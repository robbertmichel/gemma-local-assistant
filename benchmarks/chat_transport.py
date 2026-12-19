"""Measure cancellation of a stalled loopback HTTP body; no model is loaded."""

import argparse
from contextlib import nullcontext
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import resource
import statistics
import subprocess
import sys
import threading
import time
from urllib.request import urlopen

from model_transport import cancellable_response


def measure(mode: str) -> dict:
    disconnected = threading.Event()
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args): pass
        def do_GET(self):
            self.connection.settimeout(0.5)  # Bound the legacy-control stall too.
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"partial":')
            self.wfile.flush()
            try:
                if self.rfile.read(1) == b"": disconnected.set()
            except TimeoutError:
                pass
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=lambda: server.serve_forever(poll_interval=0.01))
    thread.start()
    cancelled, times = threading.Event(), []
    def cancel():
        times.append(time.perf_counter())
        cancelled.set()
    timer = threading.Timer(0.02, cancel)
    try:
        with urlopen(f"http://127.0.0.1:{server.server_port}", timeout=2) as response:
            guard = cancellable_response(response, cancelled) if mode == "bounded" else nullcontext(response)
            try:
                with guard:
                    timer.start()
                    json.load(response)
            except (InterruptedError, ValueError):
                elapsed = (time.perf_counter()-times[0])*1000
            else:
                raise RuntimeError("The partial fixture unexpectedly completed")
        timer.cancel()
        timer.join(1)
        if mode == "bounded" and not disconnected.wait(0.2):
            raise RuntimeError("The HTTP peer did not observe cancellation disconnect")
    finally:
        server.shutdown()
        server.server_close()
        thread.join(1)
    scale = 1024**2 if sys.platform == "darwin" else 1024
    return {"mode": mode, "cancel_return_ms": round(elapsed, 3),
            "process_peak_rss_mib": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/scale, 2),
            "peer_saw_disconnect": disconnected.is_set(),
            "watcher_left_alive": any(t.name == "gemma-response-cancel" for t in threading.enumerate())}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=["legacy", "bounded"])
    parser.add_argument("--runs", type=int, default=3)
    args = parser.parse_args()
    if args.mode:
        print(json.dumps(measure(args.mode)))
        return
    if args.runs < 1:
        parser.error("--runs must be positive")
    rows = []
    modes = ("legacy", "bounded")
    for index in range(args.runs):
        for mode in modes[index%2:]+modes[:index%2]:
            result = subprocess.run([sys.executable, "-m", "benchmarks.chat_transport", "--mode", mode],
                capture_output=True, text=True, timeout=15, check=True)
            rows.append({**json.loads(result.stdout), "round": index+1})
    report = {"rows": rows, "medians": {mode: {key: statistics.median(row[key] for row in rows if row["mode"] == mode)
        for key in ("cancel_return_ms", "process_peak_rss_mib")} for mode in modes},
        "limits": "Real urllib loopback HTTP, partial body, no model. Three fresh processes per mode, alternating order. Legacy control waits for the fixture's 500ms peer timeout; that is not the application's network timeout. New guard shuts down the connection after cancellation, without model unload. RSS includes fixture server/client and threads, not app/LLM memory. Does not qualify request headers/connect, model loading, lock acquisition or vision fallback cancellation."}
    Path(__file__).with_name("chat-transport-results.json").write_text(json.dumps(report, indent=2)+"\n")
    print(json.dumps(report["medians"], indent=2))


if __name__ == "__main__":
    main()
