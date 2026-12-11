"""Run the separate Stagehand browser agent from the voice assistant."""

import json
import os
import subprocess
from pathlib import Path
from urllib.parse import urlparse

import local_gemma


ROOT = Path(__file__).resolve().parents[1]
STAGEHAND_PYTHON = ROOT / ".venv-stagehand315" / "bin" / "python"
def ensure_server() -> None:
    local_gemma.ensure_server()


def model_environment() -> dict[str, str]:
    environment = os.environ.copy()
    environment["LLAMA_SERVER_URL"] = local_gemma.BASE
    environment["LLAMA_MODEL"] = local_gemma.TARGET.stem
    return environment


def browse(url: str, task: str) -> dict:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("Use a full http:// or https:// URL after /browse")
    if not task.strip():
        raise ValueError("Add a question after the URL")
    if not STAGEHAND_PYTHON.exists():
        raise RuntimeError("Stagehand environment is missing; see browser_agent/README.md")
    ensure_server()
    result = subprocess.run(
        [str(STAGEHAND_PYTHON), "-m", "browser_agent.agent", "--headless", "--", url, task],
        cwd=ROOT, env=model_environment(), capture_output=True, text=True, timeout=300,
    )
    if result.returncode:
        detail = result.stderr.strip() or result.stdout.strip()
        if "400 Bad Request" in detail or "Unterminated string" in detail:
            raise RuntimeError("The browser model could not read this page; try another source")
        if "RPC client is closed" in detail:
            raise RuntimeError("The browser session closed while reading this page; try again")
        raise RuntimeError(detail.splitlines()[-1] if detail else "Browser agent failed")
    return json.loads(result.stdout)
