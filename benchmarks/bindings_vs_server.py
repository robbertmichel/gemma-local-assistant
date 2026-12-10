"""Compare local Gemma llama-server and llama-cpp-python on one fixed completion."""

import json
import os
from pathlib import Path
import subprocess
import sys
import time
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
MODEL = ROOT / "benchmarks/gemma_mtp/models/gemma-4-26B-A4B-it-UD-Q4_K_M.gguf"
PROMPT = (
    "Explain to a curious reader how a bicycle stays balanced while moving. "
    "Cover steering, speed, and what happens when the rider slows down. "
    "Use plain language and give a concrete example. "
) * 2
TOKENS = 48


def footprint(pid):
    result = subprocess.run(["footprint", "-p", str(pid)], capture_output=True, text=True)
    for line in result.stdout.splitlines():
        if "phys_footprint:" in line:
            return line.split(":", 1)[1].strip()
    return "unavailable"


def rss_mib(pid):
    result = subprocess.run(["ps", "-p", str(pid), "-o", "rss="], capture_output=True, text=True)
    return round(int(result.stdout.strip()) / 1024, 1) if result.stdout.strip() else None


def run_server(pid, port):
    samples = []
    for _ in range(2):
        payload = {"model": MODEL.stem,
                   "messages": [{"role": "user", "content": PROMPT}],
                   "max_tokens": TOKENS, "temperature": 0, "stream": False,
                   "cache_prompt": False}
        request = Request(f"http://127.0.0.1:{port}/v1/chat/completions",
                          data=json.dumps(payload).encode(),
                          headers={"Content-Type": "application/json"})
        start = time.monotonic()
        with urlopen(request, timeout=180) as response:
            result = json.load(response)
        elapsed = time.monotonic() - start
        timing = result.get("timings", {})
        usage = result.get("usage", {})
        samples.append({"wall_s": round(elapsed, 2), "generated_tokens": usage.get("completion_tokens"),
                        "prompt_tokens": usage.get("prompt_tokens"),
                        "prompt_tps": timing.get("prompt_per_second"),
                        "generation_tps": timing.get("predicted_per_second")})
    return {"samples": samples, "rss_mib": rss_mib(pid), "physical_footprint": footprint(pid)}


def run_standalone_server():
    port = 18083
    log_path = ROOT / "benchmarks/gemma_mtp/binding-comparison-server.log"
    with log_path.open("w") as log:
        process = subprocess.Popen(
            ["llama-server", "--model", str(MODEL), "--ctx-size", "4096",
             "--parallel", "1", "--gpu-layers", "all", "--flash-attn", "on",
             "--host", "127.0.0.1", "--port", str(port), "--no-webui"],
            cwd=ROOT, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT)
        try:
            deadline = time.monotonic() + 120
            while time.monotonic() < deadline:
                if process.poll() is not None:
                    raise RuntimeError(f"llama-server exited; see {log_path}")
                try:
                    with urlopen(f"http://127.0.0.1:{port}/health", timeout=2) as response:
                        if json.load(response).get("status") == "ok":
                            break
                except Exception:
                    time.sleep(0.5)
            else:
                raise TimeoutError("llama-server did not become ready")
            result = run_server(process.pid, port)
            result["load_s"] = None
            return result
        finally:
            process.terminate()
            try:
                process.wait(timeout=20)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


def run_binding():
    import llama_cpp

    start = time.monotonic()
    model = llama_cpp.Llama(model_path=str(MODEL), n_ctx=4096, n_gpu_layers=-1,
                            flash_attn=True, verbose=False)
    load_s = time.monotonic() - start
    samples = []
    for _ in range(2):
        llama_cpp.llama_perf_context_reset(model.ctx)
        start = time.monotonic()
        result = model.create_chat_completion(
            messages=[{"role": "user", "content": PROMPT}],
            max_tokens=TOKENS, temperature=0)
        elapsed = time.monotonic() - start
        perf = llama_cpp.llama_perf_context(model.ctx)
        samples.append({"wall_s": round(elapsed, 2),
                        "generated_tokens": result["usage"]["completion_tokens"],
                        "prompt_tokens": perf.n_p_eval,
                        "prompt_tps": round(perf.n_p_eval / (perf.t_p_eval_ms / 1000), 2)
                        if perf.t_p_eval_ms and perf.n_p_eval else None,
                        "generation_tps": round(perf.n_eval / (perf.t_eval_ms / 1000), 2)
                        if perf.t_eval_ms and perf.n_eval else None})
    return {"load_s": round(load_s, 2), "samples": samples,
            "rss_mib": rss_mib(os.getpid()), "physical_footprint": footprint(os.getpid())}


if __name__ == "__main__":
    if sys.argv[1:] == ["server"]:
        print(json.dumps(run_standalone_server(), indent=2))
    elif sys.argv[1:] == ["binding"]:
        print(json.dumps(run_binding(), indent=2))
    else:
        raise SystemExit("Use server or binding")
