"""Compare Gemma 4 GGUF text generation with its matching MTP drafter."""

import json
from pathlib import Path
import subprocess
import time
import urllib.error
import urllib.request


HERE = Path(__file__).resolve().parent
TARGET = HERE / "models/gemma-4-26B-A4B-it-UD-Q4_K_M.gguf"
DRAFT = HERE / "models/mtp-gemma-4-26B-A4B-it.gguf"
PORT = 18081
BASE = f"http://127.0.0.1:{PORT}"
SYSTEM = "You are a careful Python coding assistant. Preserve existing behaviour and make scoped edits."
CASES = {
    "small_edit": "Change only the timeout default in this function to 5; return the function: def fetch(url, timeout=3): return get(url, timeout=timeout)",
    "new_code": "Write a Python function that parses a CSV of dates and values and returns a monthly average for each month.",
}


def get_json(path, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    request = urllib.request.Request(BASE + path, data=data,
                                     headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=180) as response:
        return json.load(response)


def run_case(name, prompt, iteration):
    started = time.monotonic()
    result = get_json("/v1/chat/completions", {
        "model": TARGET.stem,
        "messages": [{"role": "system", "content": SYSTEM},
                     {"role": "user", "content": prompt}],
        "temperature": 0,
        "seed": 42,
        "max_tokens": 256,
        "stream": False,
        "chat_template_kwargs": {"enable_thinking": False},
    })
    wall = time.monotonic() - started
    choice = result["choices"][0]
    content = choice["message"].get("content") or ""
    usage = result.get("usage", {})
    return {"case": name, "iteration": iteration,
            "wall_seconds": round(wall, 3),
            "prompt_tokens": usage.get("prompt_tokens"),
            "completion_tokens": usage.get("completion_tokens"),
            "finish_reason": choice.get("finish_reason"),
            "content": content,
            "timings": result.get("timings")}


def benchmark(mtp):
    log_path = HERE / ("server_mtp.log" if mtp else "server_plain.log")
    command = ["llama-server", "--model", str(TARGET),
               "--host", "127.0.0.1", "--port", str(PORT),
               "--ctx-size", "16384", "--parallel", "1",
               "--gpu-layers", "all", "--flash-attn", "on", "--jinja",
               "--no-webui"]
    if mtp:
        command += ["--spec-type", "draft-mtp", "--spec-draft-model", str(DRAFT),
                    "--spec-draft-n-max", "4", "--spec-draft-ngl", "all"]
    with log_path.open("w") as log:
        process = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT,
                                   start_new_session=True)
    try:
        deadline = time.monotonic() + 180
        while time.monotonic() < deadline:
            if process.poll() is not None:
                raise RuntimeError(f"llama-server exited {process.returncode}; see {log_path}")
            try:
                if get_json("/health").get("status") == "ok":
                    break
            except (urllib.error.URLError, TimeoutError):
                pass
            time.sleep(1)
        else:
            raise TimeoutError(f"llama-server was not ready; see {log_path}")
        runs = []
        for case, prompt in CASES.items():
            for iteration in range(4):
                row = run_case(case, prompt, iteration)
                runs.append(row)
                print(json.dumps({"mtp": mtp, **{k: v for k, v in row.items()
                                                if k != "content"}}), flush=True)
        return runs
    finally:
        process.terminate()
        try:
            process.wait(timeout=20)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


if __name__ == "__main__":
    if not TARGET.exists() or not DRAFT.exists():
        raise SystemExit("Download the matching target and MTP GGUF files first")
    results = {}
    for mode in (False, True):
        results["mtp" if mode else "plain"] = benchmark(mode)
        (HERE / "results.json").write_text(json.dumps(results, indent=2))
