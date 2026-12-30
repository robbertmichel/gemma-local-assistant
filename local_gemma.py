"""Ollama-shaped Gemma client backed by a private llama.cpp server."""

import atexit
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
from inference_backends import selection as backend_selection

PROFILE = backend_selection.profile(active_profile())
TARGET = PROFILE.target
DRAFT = PROFILE.directory / PROFILE.draft if PROFILE.draft else None
MMPROJ = PROFILE.directory / PROFILE.projector if PROFILE.projector else None
BASE = "http://127.0.0.1:18082"
PID_FILE = ROOT / "benchmarks" / "gemma_mtp" / "app-server.pid"
LOG_FILE = ROOT / "benchmarks" / "gemma_mtp" / "app-server.log"
_lock = threading.RLock()
_process = None
_runtime_locked = False
_detach_shared_worker = True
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
    except (RequestError, ResponseError, ConnectionError, TimeoutError, ValueError):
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
        if command.returncode == 0 and backend_selection.owns(
                command.stdout.strip(), target, port=int(BASE.rsplit(':', 1)[1])):
            return pid  # The qualified bundle handles both text and vision.
        if command.returncode == 0 and "llama-server" in command.stdout and str(target) in command.stdout:
            if vision is None or (" --mmproj " in command.stdout) == vision:
                return pid
    except (OSError, ValueError, subprocess.TimeoutExpired):
        pass
    return None


def _server_command(*, vision=False):
    if TARGET == backend_selection.target():
        return backend_selection.command()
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
                # Reject foreign browser origins/hosts before endpoint handling;
                # trusted server-side clients do not send an Origin header.
                "--no-webui", "--cors-origins", "localhost"]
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
        if setting('chat', 'work_backend') == 'litert' and TARGET != backend_selection.target():
            candidate = backend_selection.target()
            if _managed_pid(candidate) is not None:
                stop_server(candidate)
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
            lifecycle = ({'start_new_session': True} if _detach_shared_worker
                         and setting('chat', 'work_backend') == 'litert' else {})
            _process = subprocess.Popen(command, cwd=ROOT, stdin=subprocess.DEVNULL,
                                        stdout=log, stderr=subprocess.STDOUT, **lifecycle)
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
        if pid is None and target is None and setting('chat', 'work_backend') == 'litert':
            target = backend_selection.target()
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
    # Hybrid workers are shared by app and short-lived MCP clients. Keep the
    # single PID-managed worker available; explicit switch/stop still owns it.
    # Do not detach its process group: benchmark guards must retain cleanup.
    if setting('chat', 'work_backend') == 'litert':
        return
    if _process is not None and _process.poll() is None:
        targets = dict.fromkeys([TARGET, backend_selection.target(), *(p.target for p in PROFILES.values())])
        for target in targets:
            if _managed_pid(target) == _process.pid:
                stop_server(target)
                break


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
        self.reasoning_content = raw.get("reasoning_content") or raw.get("reasoning") or raw.get("thinking") or ""
        calls = raw.get('tool_calls')
        calls = [] if calls is None else calls
        if type(calls) is not list or len(calls) > 40:
            raise RequestError('Invalid or excessive tool-call batch')
        identifiers = set()
        for call in calls:
            if type(call) is not dict or type(call.get('function')) is not dict:
                raise RequestError('Invalid tool-call object')
            function = call["function"]
            name, identifier = function.get('name'), call.get('id')
            if type(name) is not str or not 0 < len(name) <= 128:
                raise RequestError('Invalid tool name')
            if identifier is not None:
                if type(identifier) is not str or not 0 < len(identifier) <= 128 or identifier in identifiers:
                    raise RequestError('Invalid or duplicate tool-call identity')
                identifiers.add(identifier)
            from tool_arguments import copy_object

            arguments = function.get("arguments", {})
            try:
                arguments = copy_object(arguments)
            except ValueError:
                pass  # Preserve invalid input so the tool boundary can report it for repair.
            self.tool_calls.append(_ToolCall(function["name"], arguments, call.get("id")))

    def model_dump(self, exclude_none=True):
        result = {"role": "assistant", "content": self.content}
        if self.tool_calls:
            result["tool_calls"] = [{"id": call.id, "function": {
                "name": call.function.name, "arguments": call.function.arguments}}
                for call in self.tool_calls]
        if self.tool_calls and self.reasoning_content:
            result["reasoning_content"] = self.reasoning_content
        return result


class _ChatResponse(dict):
    @property
    def message(self):
        return _Message(self["message"])


def _messages_for_api(messages):
    from model_messages import messages_for_api
    try:
        return messages_for_api(messages)
    except ValueError as exc:
        raise RequestError(str(exc)) from exc


def chat(model, messages, stream=False, think=False, options=None, tools=None, cancelled=None, format=None, response_format=None, **_kwargs):
    from inference_backends import routing
    arguments = dict(model=model, messages=messages, stream=stream, think=think,
                     options=options, tools=tools, cancelled=cancelled, **_kwargs)
    if format is not None:
        arguments['format'] = format
    if response_format is not None:
        arguments['response_format'] = response_format
    if routing.current() is not None or not setting('chat', 'work_backend'):
        return _chat(**arguments)
    prompt, path, history = routing.message_task(messages)
    if stream:
        def routed():
            with routing.scope(prompt, path, history, cancelled=cancelled):
                yield from _chat(**arguments)
        return routed()
    with routing.scope(prompt, path, history, cancelled=cancelled):
        return _chat(**arguments)


def _chat(model, messages, stream=False, think=False, options=None, tools=None, cancelled=None, format=None, response_format=None, **_kwargs):
    if cancelled is not None and cancelled.is_set():
        raise InterruptedError("Gemma response cancelled")
    if format is not None:
        if response_format is not None:
            raise ValueError('Specify format or response_format, not both')
        if format == 'json':
            response_format = {'type':'json_object'}
        elif type(format) is dict:
            response_format = {'type':'json_schema','json_schema':{
                'name':'gemma_response','strict':True,'schema':format}}
        else:
            raise ValueError('Use json or an explicit JSON schema')
    structured_options = {}
    if response_format is not None:
        if tools or think:
            raise ValueError('Structured replies require tools absent and thinking off')
        from inference_backends.litert_constraints import schema
        from tool_arguments import copy_object
        definition = schema(response_format)
        structured_options['format'] = 'json' if definition == {'type':'object'} else definition
        response_format = copy_object(response_format)
    options = options or {}
    api_messages = _messages_for_api(messages)
    if tools and TARGET != backend_selection.target():
        from tool_fidelity import messages_with_fidelity
        api_messages = messages_with_fidelity(api_messages)
    from model_messages import has_images
    vision = has_images(api_messages)
    if vision and PROFILE == FULL and (not TARGET.is_file() or not MMPROJ.is_file()):
        if stream:
            def vision_chunks():
                with exclusive_model_runtime(cancelled=cancelled):
                    stop_server()
                    try:
                        response = native_ollama.chat(
                            model="gemma4-26b-16k:latest", messages=messages,
                            stream=False, think=think, options=options, **structured_options)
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
                                          think=think, options=options, **structured_options)
            finally:
                native_ollama.generate(model="gemma4-26b-16k:latest", prompt="", keep_alive=0)
    payload = {"model": TARGET.stem, "messages": api_messages,
               "stream": stream, "chat_template_kwargs": {"enable_thinking": bool(think)}}
    if response_format is not None:
        payload["response_format"] = response_format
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
                finish = None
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
                        if event.get('error'):
                            raise RequestError('Model stream failed; partial response is incomplete')
                        for choice in event.get("choices", []):
                            finish = choice.get('finish_reason') or finish
                            content = choice.get("delta", {}).get("content") or ""
                            if content:
                                yield {"message": {"content": content}}
                            if finish == 'length':
                                raise RequestError('Reply reached its output limit; partial response is incomplete')
                if finish not in ('stop','tool_calls'):
                    raise RequestError('Model stream ended without a complete response')
        return chunks()
    with exclusive_model_runtime(cancelled=cancelled):
        if cancelled is not None and cancelled.is_set():
            raise InterruptedError("Gemma response cancelled")
        ensure_server(vision=vision, cancelled=cancelled)
        if cancelled is not None and cancelled.is_set():
            raise InterruptedError("Gemma response cancelled")
        with _request("/v1/chat/completions", payload, cancelled=cancelled) as response, cancellable_response(response, cancelled):
            result = json.load(response)
    if result.get('error') or not result.get('choices') or result['choices'][0].get('finish_reason') not in ('stop','tool_calls'):
        raise RequestError('Model response is incomplete; no complete answer or tool request was accepted')
    return _ChatResponse({"message": result["choices"][0]["message"]})


def generate(model, prompt, keep_alive=None, **_kwargs):
    if keep_alive == 0:
        stop_server()
        return {}
    return chat(model, [{"role": "user", "content": prompt}])
