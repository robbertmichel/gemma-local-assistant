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
from urllib.request import Request, urlopen

from model_transport import cancellable_response, open_cancellable


def measure(mode: str, phase: str = "body") -> dict:
    disconnected, request_started = threading.Event(), threading.Event()
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args): pass
        def do_GET(self):
            self.connection.settimeout(0.5)  # Bound the legacy-control stall too.
            if phase == "body":
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'{"partial":')
                self.wfile.flush()
            request_started.set()
            try:
                if self.rfile.read(1) == b"": disconnected.set()
            except TimeoutError:
                pass
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=lambda: server.serve_forever(poll_interval=0.01))
    thread.start()
    cancelled, finished, times = threading.Event(), threading.Event(), []
    def cancel():
        if request_started.wait(1) and not finished.wait(0.02):
            times.append(time.perf_counter())
            cancelled.set()
    timer = threading.Thread(target=cancel)
    timer.start()
    try:
        request = Request(f"http://127.0.0.1:{server.server_port}")
        try:
            opened = (open_cancellable(request, timeout=2, cancelled=cancelled)
                if mode == "bounded" and phase == "headers" else urlopen(request, timeout=2))
            with opened as response:
                guard = cancellable_response(response, cancelled) if mode == "bounded" else nullcontext(response)
                with guard:
                    json.load(response)
        except (OSError, ValueError):
            if not times: raise
            elapsed = (time.perf_counter()-times[0])*1000
        else:
            raise RuntimeError("The stalled fixture unexpectedly completed")
        if mode == "bounded" and not disconnected.wait(0.2):
            raise RuntimeError("The HTTP peer did not observe cancellation disconnect")
    finally:
        finished.set()
        timer.join(1)
        server.shutdown()
        server.server_close()
        thread.join(1)
    scale = 1024**2 if sys.platform == "darwin" else 1024
    return {"mode": mode, "phase": phase, "cancel_return_ms": round(elapsed, 3),
            "process_peak_rss_mib": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/scale, 2),
            "peer_saw_disconnect": disconnected.is_set(),
            "watcher_left_alive": any(t.name == "gemma-response-cancel" for t in threading.enumerate())}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=["legacy", "bounded"])
    parser.add_argument("--phase", choices=["body", "headers"], default="body")
    parser.add_argument("--runs", type=int, default=3)
    args = parser.parse_args()
    if args.mode:
        print(json.dumps(measure(args.mode, args.phase)))
        return
    if args.runs < 1:
        parser.error("--runs must be positive")
    rows = []
    modes = ("legacy", "bounded")
    for index in range(args.runs):
        for mode in modes[index%2:]+modes[:index%2]:
            result = subprocess.run([sys.executable, "-m", "benchmarks.chat_transport", "--mode", mode, "--phase", args.phase],
                capture_output=True, text=True, timeout=15, check=True)
            rows.append({**json.loads(result.stdout), "round": index+1})
    report = {"phase": args.phase, "rows": rows, "medians": {mode: {key: statistics.median(row[key] for row in rows if row["mode"] == mode)
        for key in ("cancel_return_ms", "process_peak_rss_mib")} for mode in modes},
        "limits": "Real loopback HTTP, selected stalled body/headers phase, no model. Three fresh processes per mode, alternating order. Legacy control waits for the fixture's 500ms peer timeout, not the app network timeout. Cancel guard shuts down the connection without unloading weights. RSS includes fixture server/client/threads, not app/LLM memory. Does not measure stalled TCP connect, model loading or vision fallback cancellation."}
    name = "chat-transport-results.json" if args.phase == "body" else "chat-header-results.json"
    Path(__file__).with_name(name).write_text(json.dumps(report, indent=2)+"\n")
    print(json.dumps(report["medians"], indent=2))


if __name__ == "__main__":
    main()
