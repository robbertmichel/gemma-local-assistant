"""Measure the former Ollama model as a reference baseline.

Run with a live local Ollama server: python benchmark_gemma.py > benchmark.json
Ollama reports prompt evaluation counts and durations, not an explicit cache hit count.
The active app uses llama.cpp with MTP; this script retains the Ollama baseline.
"""

import json
from statistics import median
import time

import ollama

from model_runtime import CONTEXT_TOKENS

MODEL_NAME = "gemma4-26b-16k:latest"


SYSTEM = "You are a careful Python coding assistant. Preserve existing behaviour and make scoped edits."
CASES = {
    "small_edit": "Change only the timeout default in this function to 5; return the function: def fetch(url, timeout=3): return get(url, timeout=timeout)",
    "new_code": "Write a Python function that parses a CSV of dates and values and returns a monthly average for each month.",
}


def measure(kind: str, prompt: str, repetition: int) -> dict:
    started = time.monotonic()
    chunks = ollama.chat(
        model=MODEL_NAME,
        messages=[{"role": "system", "content": SYSTEM},
                  {"role": "user", "content": prompt}],
        stream=True, think=False, options={"num_ctx": CONTEXT_TOKENS},
    )
    first_token = None
    output = ""
    response = None
    for chunk in chunks:
        response = chunk
        content = chunk["message"]["content"] or ""
        if content and first_token is None:
            first_token = time.monotonic() - started
        output += content
    if response is None:
        raise RuntimeError("Ollama returned no response")
    return {"case": kind, "repetition": repetition,
            "wall_seconds": round(time.monotonic() - started, 3),
            "first_token_seconds": round(first_token, 3) if first_token is not None else None,
            "prompt_eval_count": response.get("prompt_eval_count"),
            "prompt_eval_duration_ns": response.get("prompt_eval_duration"),
            "eval_count": response.get("eval_count"),
            "eval_duration_ns": response.get("eval_duration"),
            "output_characters": len(output)}


def summarise(runs: list[dict]) -> dict:
    return {kind: {field: median(row[field] for row in runs
                                 if row["case"] == kind and row[field] is not None)
                   for field in ("wall_seconds", "first_token_seconds",
                                 "prompt_eval_duration_ns", "eval_duration_ns")}
            for kind in CASES}


if __name__ == "__main__":
    runs = [
        measure(kind, prompt, repetition)
        for kind, prompt in CASES.items() for repetition in (1, 2, 3)
    ]
    print(json.dumps({"model": MODEL_NAME, "runs": runs,
                      "median_by_case": summarise(runs)}, indent=2))
