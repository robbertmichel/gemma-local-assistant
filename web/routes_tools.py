"""MP3 exports, model updates, and background job status."""

import subprocess

from flask import Blueprint, request, send_file

from model_updates import check_updates, download_updates
from mp3_export import export_mp3
from voice import DEFAULT_VOICE
from web.jobs import get_job, start_job
from web.storage import export_path, uploaded_path
from voice.speed import DEFAULT_SPEED, speech_speed


tool_api = Blueprint("tool_api", __name__)


@tool_api.post("/api/open-webui")
def open_webui():
    existing = subprocess.run(["docker", "container", "inspect", "open-webui"],
                              capture_output=True, text=True)
    try:
        if existing.returncode == 0:
            subprocess.run(["docker", "start", "open-webui"], check=True,
                           capture_output=True, text=True)
        else:
            subprocess.run([
                "docker", "run", "-d", "--name", "open-webui", "-p", "3000:8080",
                "--add-host=host.docker.internal:host-gateway",
                "-e", "DEFAULT_MODELS=gemma4-26b-16k:latest",
                "-v", "open-webui:/app/backend/data",
                "ghcr.io/open-webui/open-webui:v0.13.5",
            ], check=True, capture_output=True, text=True)
    except (OSError, subprocess.CalledProcessError) as exc:
        return {"error": f"Could not start Open WebUI: {exc}"}, 503
    return {"url": "http://localhost:3000"}


@tool_api.post("/api/mp3")
def make_mp3():
    data = request.get_json(silent=True) or {}
    text = data.get("text", "")
    if not isinstance(text, str) or len(text) > 2_000_000:
        return {"error": "Text is too long"}, 400
    try:
        path = str(uploaded_path(data["upload_id"])) if data.get("upload_id") else None
    except ValueError as exc:
        return {"error": str(exc)}, 400
    if not path and not text.strip():
        return {"error": "Attach a file, type text, or wait for a reply"}, 400
    voice = data.get("voice", DEFAULT_VOICE)
    try:
        speed = speech_speed(data.get("speed", DEFAULT_SPEED))
    except ValueError as exc:
        return {"error": str(exc)}, 400
    identifier = start_job("mp3", lambda job: export_mp3(
        str(export_path(job)), voice, text=text, path=path, speed=speed))
    return {"job": identifier}, 202


@tool_api.get("/api/jobs/<identifier>")
def job_status(identifier: str):
    job = get_job(identifier)
    if job is None:
        return {"error": "Unknown job"}, 404
    if job["kind"] == "mp3" and job["state"] == "done":
        job["download"] = f"/api/mp3/{identifier}"
    return job


@tool_api.get("/api/mp3/<identifier>")
def download_mp3(identifier: str):
    job = get_job(identifier)
    if not job or job["kind"] != "mp3" or job["state"] != "done":
        return {"error": "MP3 is not ready"}, 404
    return send_file(export_path(identifier), as_attachment=True,
                     download_name="Gemma.mp3", mimetype="audio/mpeg")


@tool_api.post("/api/updates/check")
def check_models():
    def action(_identifier: str) -> list[dict]:
        return [{"repo": status.repo_id, "needed": status.needs_update,
                 "missing": list(status.missing_files)} for status in check_updates()]

    return {"job": start_job("updates", action)}, 202


@tool_api.post("/api/updates/download")
def download_models():
    def action(_identifier: str) -> list[str]:
        return download_updates(check_updates())

    return {"job": start_job("updates", action)}, 202
