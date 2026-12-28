"""Stream Gemma chat responses as newline-delimited JSON."""

import json
import logging
import queue
import re
import threading
import time
from uuid import uuid4
from pathlib import Path

import local_gemma as ollama

from flask import Blueprint, Response, abort, request, send_file, stream_with_context

from voice import DEFAULT_VOICE
from voice.speed import DEFAULT_SPEED
from web.chat import run_chat
from web.storage import uploaded_path
from web.task_store import add_task, update_task
from web.task_commands import status_intent
from web.custom_actions import delete_action, expand_action, list_actions, upsert_action


chat_api = Blueprint("chat_api", __name__)


@chat_api.get('/api/executions/<identifier>')
def execution_receipt(identifier):
    from web import execution_store as store

    try:
        store.identifier(identifier)
    except store.EvidenceError:
        return {'error': 'Invalid execution identifier'}, 400
    try:
        record = store.read(identifier)
    except store.EvidenceError:
        return {'error': 'Execution evidence unavailable'}, 503
    if record is None:
        return {'error': 'No execution evidence for this request'}, 404
    return dict(record, limitation='Recorded evidence is not worker liveness or proof that files are still unchanged.')


@chat_api.get("/api/actions")
def actions_list():
    return {"actions": list_actions()}


@chat_api.post("/api/actions")
def actions_save():
    payload = request.get_json(silent=True) or {}
    name, template = payload.get("name"), payload.get("template")
    if not isinstance(name, str) or not isinstance(template, str):
        return {"error": "Enter an action name and template"}, 400
    try:
        return upsert_action(name, template)
    except ValueError as exc:
        return {"error": str(exc)}, 400


@chat_api.delete("/api/actions/<name>")
def actions_delete(name: str):
    if not delete_action(name):
        return {"error": "Action not found"}, 404
    return {"deleted": name}


@chat_api.get("/api/flux/images/<identifier>")
def generated_image(identifier: str):
    from web.image_generation import image_path

    try:
        path = image_path(identifier)
    except ValueError:
        abort(404)
    return send_file(path, mimetype="image/png", conditional=True)
_active: dict[str, tuple[threading.Event, queue.Queue, str | None]] = {}
_active_lock = threading.Lock()
_request_id = re.compile(r"^[0-9a-f]{32}$")
_logger = logging.getLogger("gemma.chat")
if not _logger.handlers:
    error_file = Path(__file__).resolve().parent / "data" / "chat-errors.log"
    error_file.parent.mkdir(parents=True, exist_ok=True)
    handler = logging.FileHandler(error_file)
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    _logger.addHandler(handler)
    _logger.setLevel(logging.ERROR)


@chat_api.post("/api/chat/stop")
def stop_chat():
    identifier = (request.get_json(silent=True) or {}).get("request_id", "")
    if not isinstance(identifier, str) or not _request_id.fullmatch(identifier):
        return {"error": "Unknown chat request"}, 400
    with _active_lock:
        session = _active.get(identifier)
    if session:
        session[0].set()
        session[1].put({"type": "stopped"})
        if session[2]:
            update_task(session[2], state="stopped", progress="Stopped by you")
    return {"stopped": bool(session)}


@chat_api.post("/api/chat")
def chat():
    payload = request.get_json(silent=True) or {}
    prompt = payload.get("prompt", "")
    history = payload.get("history", [])
    if not isinstance(prompt, str) or not isinstance(history, list):
        return {"error": "Invalid chat request"}, 400
    speech_text = payload.get("speech_text")
    if speech_text is not None and type(speech_text) is not str:
        return {"error": "Invalid selected speech text"}, 400
    try:
        prompt = expand_action(prompt)
    except ValueError as exc:
        return {"error": str(exc)}, 400
    try:
        path = str(uploaded_path(payload["upload_id"])) if payload.get("upload_id") else None
    except ValueError as exc:
        return {"error": str(exc)}, 400
    if path and Path(path).suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}:
        refers_to_image = bool(re.search(r"\b(image|photo|picture|diagram|screenshot|attached|attachment)\b", prompt, re.I))
        recently_selected = time.time() - Path(path).stat().st_mtime < 300
        if history and not refers_to_image and (not payload.get("image_fresh") or not recently_selected):
            path = None
    events: queue.Queue[dict] = queue.Queue()
    cancelled = threading.Event()
    identifier = payload.get("request_id") or uuid4().hex
    if not isinstance(identifier, str) or not _request_id.fullmatch(identifier):
        return {"error": "Invalid chat request ID"}, 400
    from web.action_boundary import boundary_for_request

    unsupported = boundary_for_request(prompt, history, path, payload.get("speech_revision") is True)
    tracked = (unsupported is None and not status_intent(prompt, history) and
               bool(path or len(prompt) >= 140 or re.search(r"\b(DAMA|PDF|document|chapter)\b", prompt, re.I)))
    with _active_lock:
        if identifier in _active:
            return {"error": "Chat request is already active"}, 409
        task = (add_task(prompt[:180] or "Read document", source="Gemma", state="doing")
                if tracked and not prompt.startswith("/todo") else None)
        task_id = task["id"] if task else None
        _active[identifier] = (cancelled, events, task_id)

    def emit(event: dict) -> None:
        if cancelled.is_set():
            raise InterruptedError("Chat request cancelled")
        if task_id and event.get("type") == "status":
            update_task(task_id, progress=event.get("text", ""))
        events.put(event)

    def worker() -> None:
        heartbeat_stop = threading.Event()
        def pulse() -> None:
            while not heartbeat_stop.wait(15):
                if task_id and not cancelled.is_set():
                    update_task(task_id, heartbeat=True)
        if task_id:
            threading.Thread(target=pulse, daemon=True).start()
        try:
            from web.execution_scope import execution_scope

            with execution_scope(identifier, cancelled) as execution:
                answer = run_chat(prompt, history, path, payload.get("voice", DEFAULT_VOICE),
                                  bool(payload.get("speak", False)), emit,
                                  allow_web=payload.get("internet") is True,
                                  speed=payload.get("speed", DEFAULT_SPEED), cancelled=cancelled,
                                  **({"speech_revision": True, "speech_text": speech_text}
                                     if payload.get("speech_revision") is True else {}))
            if not cancelled.is_set():
                if task_id:
                    state, progress = execution.task_status()
                    update_task(task_id, state=state, progress=progress)
                events.put({"type": "done", "answer": answer})
        except InterruptedError:
            if task_id:
                update_task(task_id, state="stopped", progress="Request stopped; any saved files and evidence are retained.")
            events.put({"type": "stopped"})
        except Exception as exc:
            _logger.exception("Chat request %s failed (%s)", identifier, type(exc).__name__)
            message = str(exc)
            if isinstance(exc, (ollama.RequestError, ollama.ResponseError, ConnectionError)) or "network error" in message.lower():
                message = f"Local Gemma request failed: {message}"
            if task_id:
                update_task(task_id, state="error", progress=message)
            events.put({"type": "error", "message": message})
        finally:
            heartbeat_stop.set()
            with _active_lock:
                _active.pop(identifier, None)

    threading.Thread(target=worker, daemon=True).start()

    @stream_with_context
    def stream():
        try:
            while True:
                try:
                    event = events.get(timeout=15)
                except queue.Empty:
                    yield json.dumps({"type": "heartbeat"}) + "\n"
                    continue
                yield json.dumps(event) + "\n"
                if event["type"] in {"done", "error", "stopped"}:
                    break
        finally:
            cancelled.set()

    return Response(stream(), mimetype="application/x-ndjson",
                    headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
