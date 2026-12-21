"""Ollama-shaped Gemma client backed by a private llama.cpp server."""

import atexit
import base64
from contextlib import contextmanager
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import ollama as native_ollama


from gemma_config import cpu_only, setting
from model_profiles import FULL, PROFILES, ROOT, active_profile
from model_transport import acquire_file_lock, cancellable_lock, cancellable_response, open_cancellable

PROFILE = active_profile()
TARGET = PROFILE.target
DRAFT = PROFILE.directory / PROFILE.draft if PROFILE.draft else None
MMPROJ = PROFILE.directory / PROFILE.projector if PROFILE.projector else None
BASE = "http://127.0.0.1:18082"
PID_FILE = ROOT / "benchmarks" / "gemma_mtp" / "app-server.pid"
LOG_FILE = ROOT / "benchmarks" / "gemma_mtp" / "app-server.log"
_lock = threading.RLock()
_process = None
_runtime_locked = False
CPU_ONLY = cpu_only()


@contextmanager
def exclusive_model_runtime(cancelled=None):
    """Keep local Gemma and FLUX from running at the same time."""
    global _runtime_locked
    with cancellable_lock(_lock, cancelled):
        if _runtime_locked:
            yield
            return
        with PID_FILE.with_suffix(".lock").open("a") as lock_file:
            acquire_file_lock(lock_file, cancelled)
            if cancelled is not None and cancelled.is_set():
                raise InterruptedError("Model wait cancelled")
            _runtime_locked = True
            try:
                yield
            finally:
                _runtime_locked = False


class RequestError(RuntimeError):
    pass


class ResponseError(RuntimeError):
    def __init__(self, message, status_code=None):
        super().__init__(message)
        self.status_code = status_code


def _request(path, payload=None, timeout=600, cancelled=None):
    data = json.dumps(payload).encode() if payload is not None else None
    request = Request(BASE + path, data=data,
                      headers={"Content-Type": "application/json"})
    try:
        return (urlopen(request, timeout=timeout) if cancelled is None else
                open_cancellable(request, timeout=timeout, cancelled=cancelled))
    except HTTPError as exc:
        with exc, cancellable_response(exc.fp, cancelled):
            detail = exc.read(2000).decode(errors="replace")[:500]
        raise ResponseError(detail or str(exc), exc.code) from exc
    except URLError as exc:
        raise RequestError(f"Gemma's local model server is unavailable: {exc.reason}") from exc


def _healthy(cancelled=None):
    try:
        with _request("/health", timeout=2, cancelled=cancelled) as response, cancellable_response(response, cancelled):
            return json.load(response).get("status") == "ok"
    except (RequestError, ResponseError, TimeoutError, ValueError):
        return False


def _startup_pause(cancelled: threading.Event | None):
    if cancelled is None:
        time.sleep(0.5)
    elif cancelled.wait(0.5):
        raise InterruptedError("Model startup wait cancelled")


def _managed_pid(target=None, *, vision=None):
    target = target or TARGET
    try:
        pid = int(PID_FILE.read_text().strip())
        command = subprocess.run(["ps", "-p", str(pid), "-o", "command="],
                                 capture_output=True, text=True, timeout=3)
        if command.returncode == 0 and "llama-server" in command.stdout and str(target) in command.stdout:
            if vision is None or (" --mmproj " in command.stdout) == vision:
                return pid
    except (OSError, ValueError, subprocess.TimeoutExpired):
        pass
    return None


def _server_command(*, vision=False):
    command = [setting("chat", "llama_server"), "--model", str(TARGET)]
    if DRAFT and not vision:
        command += ["--spec-type", "draft-mtp", "--spec-draft-model", str(DRAFT),
                    "--spec-draft-n-max", "2", "--spec-draft-ngl",
                    "0" if CPU_ONLY else "all"]
    command += ["--host", "127.0.0.1", "--port", "18082",
                "--ctx-size", str(PROFILE.context), "--parallel", "1",
                # Bound cancellation at a logical prompt batch boundary. Keep
                # the single slot's live KV prefix, without extra RAM snapshots.
                "--batch-size", setting("chat", "batch_size"),
                "--ubatch-size", setting("chat", "ubatch_size"),
                "--cache-ram", setting("chat", "cache_ram"),
                "--gpu-layers", "0" if CPU_ONLY else "all",
                # Gemma's quantized KV cache requires Flash Attention even for
                # CPU-only inference; gpu-layers=0 still keeps execution on CPU.
                "--flash-attn", "on", "--jinja",
                "--no-webui"]
    if vision:
        command += ["--mmproj", str(MMPROJ)]
    else:
        command.append("--no-mmproj")
    if MMPROJ and DRAFT is None:
        command += ["--cache-type-k", "q8_0", "--cache-type-v", "q8_0"]
    return command


def ensure_server(*, vision=False, cancelled=None):
    global _process
    with exclusive_model_runtime(cancelled=cancelled):
        for profile in PROFILES.values():
            if profile.target != TARGET and _managed_pid(profile.target) is not None:
                stop_server(profile.target)
        if vision and (MMPROJ is None or not MMPROJ.is_file()):
            raise RequestError(f"Gemma vision projector is missing: {MMPROJ}")
        pid = _managed_pid()
        if pid is not None and _managed_pid(vision=vision) != pid:
            stop_server()
            pid = None
        if _healthy(cancelled=cancelled):
            if pid is None:
                raise RequestError(f"Port 18082 is occupied by a different server; see {BASE}")
            return
        if pid is not None:
            deadline = time.monotonic() + 180
            while time.monotonic() < deadline:
                if _healthy(cancelled=cancelled):
                    return
                if _managed_pid() is None:
                    break
                _startup_pause(cancelled)
            if _managed_pid() is not None:
                raise RequestError(f"Existing Gemma model server did not become ready; see {LOG_FILE}")
        for path in (TARGET, None if vision else DRAFT):
            if path is not None and not path.is_file():
                raise RequestError(f"Gemma model file is missing: {path}")
        command = _server_command(vision=vision)
        executable = shutil.which(command[0]) or shutil.which(
            command[0], path="/opt/homebrew/bin:/usr/local/bin",
        )
        if executable is None:
            raise RequestError("llama-server is missing. Install it with brew install llama.cpp.")
        command[0] = executable
        if cancelled is not None and cancelled.is_set():
            raise InterruptedError("Model startup wait cancelled")
        with LOG_FILE.open("a") as log:
            _process = subprocess.Popen(command, cwd=ROOT, stdin=subprocess.DEVNULL,
                                        stdout=log, stderr=subprocess.STDOUT)
        started_process = _process
        try:
            PID_FILE.write_text(str(started_process.pid))
            deadline = time.monotonic() + 180
            while time.monotonic() < deadline:
                return_code = started_process.poll()
                if return_code is not None:
                    detail = f"signal {-return_code}" if return_code < 0 else f"exit status {return_code}"
                    raise RequestError(f"Gemma model server exited ({detail}); see {LOG_FILE}")
                if _healthy(cancelled=cancelled):
                    return
                _startup_pause(cancelled)
            raise RequestError(f"Gemma model server did not start; see {LOG_FILE}")
        except BaseException:
            # Only discard a process created by this request. A cancelled wait
            # for an existing server must preserve that server and its users.
            if _process is started_process:
                try:
                    if started_process.poll() is None:
                        started_process.terminate()
                    try:
                        started_process.wait(timeout=1)
                    except subprocess.TimeoutExpired:
                        started_process.kill()
                        started_process.wait(timeout=1)
                finally:
                    if PID_FILE.exists() and PID_FILE.read_text().strip() == str(started_process.pid):
                        PID_FILE.unlink()
                    _process = None
            raise


def stop_server(target=None):
    """Release the managed model server and its unified memory."""
    global _process
    with _lock:
        pid = _managed_pid(target)
        if pid is None:
            return
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        if _process is not None and _process.pid == pid:
            try:
                _process.wait(timeout=20)
            except subprocess.TimeoutExpired:
                _process.kill()
                _process.wait()
        else:
            deadline = time.monotonic() + 20
            while time.monotonic() < deadline and _managed_pid(target) == pid:
                time.sleep(0.2)
            if _managed_pid(target) == pid:
                raise RequestError("Gemma model server did not stop")
        PID_FILE.unlink(missing_ok=True)
        _process = None


def _on_exit():
    if _process is not None:
        stop_server()


atexit.register(_on_exit)


class _Function:
    def __init__(self, name, arguments):
        self.name = name
        self.arguments = arguments


class _ToolCall:
    def __init__(self, name, arguments, identifier):
        self.function = _Function(name, arguments)
        self.id = identifier


class _Message:
    def __init__(self, raw):
        self.content = raw.get("content") or ""
        self.tool_calls = []
        for call in raw.get("tool_calls") or []:
            function = call["function"]
            arguments = function.get("arguments") or {}
            if isinstance(arguments, str):
                try:
                    arguments = json.loads(arguments)
                except json.JSONDecodeError:
                    pass  # The tool boundary reports invalid JSON to Gemma for repair.
            self.tool_calls.append(_ToolCall(function["name"], arguments, call.get("id")))

    def model_dump(self, exclude_none=True):
        result = {"role": "assistant", "content": self.content}
        if self.tool_calls:
            result["tool_calls"] = [{"id": call.id, "function": {
                "name": call.function.name, "arguments": call.function.arguments}}
                for call in self.tool_calls]
        return result


class _ChatResponse(dict):
    @property
    def message(self):
        return _Message(self["message"])


def _messages_for_api(messages):
    output = []
    pending = {}
    for item in messages:
        if not isinstance(item, dict):
            item = item.model_dump(exclude_none=True)
        role = item["role"]
        if role == "tool":
            name = item.get("tool_name") or item.get("name") or ""
            identifiers = pending.get(name, [])
            if not identifiers:
                raise RequestError(f"Missing tool call ID for {name}")
            output.append({"role": "tool", "tool_call_id": identifiers.pop(0),
                           "content": item.get("content") or ""})
            continue
        message = {"role": role, "content": item.get("content") or ""}
        if item.get("images"):
            content = [{"type": "text", "text": message["content"]}]
            for image in item["images"]:
                if isinstance(image, bytes):
                    encoded = base64.b64encode(image).decode("ascii")
                    url = "data:image/png;base64," + encoded
                else:
                    url = image
                content.append({"type": "image_url", "image_url": {"url": url}})
            message["content"] = content
        if item.get("tool_calls"):
            calls = []
            for index, call in enumerate(item["tool_calls"]):
                function = call["function"]
                identifier = call.get("id") or f"call_{len(output)}_{index}"
                pending.setdefault(function["name"], []).append(identifier)
                arguments = function.get("arguments") or {}
                calls.append({"id": identifier, "type": "function", "function": {
                    "name": function["name"], "arguments": (
                        arguments if isinstance(arguments, str) else json.dumps(arguments))}})
            message["tool_calls"] = calls
        output.append(message)
    return output


def chat(model, messages, stream=False, think=False, options=None, tools=None, cancelled=None, **_kwargs):
    if cancelled is not None and cancelled.is_set():
        raise InterruptedError("Gemma response cancelled")
    options = options or {}
    api_messages = _messages_for_api(messages)
    vision = any(isinstance(message["content"], list) for message in api_messages)
    if vision and PROFILE == FULL and (not TARGET.is_file() or not MMPROJ.is_file()):
        if stream:
            def vision_chunks():
                with exclusive_model_runtime(cancelled=cancelled):
                    stop_server()
                    try:
                        response = native_ollama.chat(
                            model="gemma4-26b-16k:latest", messages=messages,
                            stream=False, think=think, options=options)
                    finally:
                        native_ollama.generate(model="gemma4-26b-16k:latest", prompt="", keep_alive=0)
                content = response["message"]["content"] or ""
                if content:
                    yield {"message": {"content": content}}
            return vision_chunks()
        with exclusive_model_runtime(cancelled=cancelled):
            stop_server()
            try:
                return native_ollama.chat(model="gemma4-26b-16k:latest",
                                          messages=messages, stream=False,
                                          think=think, options=options)
            finally:
                native_ollama.generate(model="gemma4-26b-16k:latest", prompt="", keep_alive=0)
    payload = {"model": TARGET.stem, "messages": api_messages,
               "stream": stream, "chat_template_kwargs": {"enable_thinking": bool(think)}}
    if "num_predict" in options:
        payload["max_tokens"] = options["num_predict"]
    if "temperature" in options:
        payload["temperature"] = options["temperature"]
    if tools:
        payload["tools"] = tools
    if stream:
        def chunks():
            with exclusive_model_runtime(cancelled=cancelled):
                if cancelled is not None and cancelled.is_set():
                    raise InterruptedError("Gemma response cancelled")
                ensure_server(vision=vision, cancelled=cancelled)
                if cancelled is not None and cancelled.is_set():
                    raise InterruptedError("Gemma response cancelled")
                with _request("/v1/chat/completions", payload, cancelled=cancelled) as response, cancellable_response(response, cancelled):
                    for line in response:
                        if cancelled is not None and cancelled.is_set():
                            raise InterruptedError("Gemma response cancelled")
                        if not line.startswith(b"data: "):
                            continue
                        data = line[6:].strip()
                        if data == b"[DONE]":
                            break
                        event = json.loads(data)
                        for choice in event.get("choices", []):
                            content = choice.get("delta", {}).get("content") or ""
                            if content:
                                yield {"message": {"content": content}}
        return chunks()
    with exclusive_model_runtime(cancelled=cancelled):
        if cancelled is not None and cancelled.is_set():
            raise InterruptedError("Gemma response cancelled")
        ensure_server(vision=vision, cancelled=cancelled)
        if cancelled is not None and cancelled.is_set():
            raise InterruptedError("Gemma response cancelled")
        with _request("/v1/chat/completions", payload, cancelled=cancelled) as response, cancellable_response(response, cancelled):
            result = json.load(response)
    return _ChatResponse({"message": result["choices"][0]["message"]})


def generate(model, prompt, keep_alive=None, **_kwargs):
    if keep_alive == 0:
        stop_server()
        return {}
    return chat(model, [{"role": "user", "content": prompt}])
