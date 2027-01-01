"""Loopback-only Flask app for the standalone Gemma assistant."""

import os

from flask import Flask, request, render_template

from gemma_config import cpu_only
from attachments import MAX_BYTES
from local_gemma import PROFILE
from voice import DEFAULT_VOICE
from voice.speed import DEFAULT_SPEED
from voice.apple_transcription import configured_backend


app = Flask(__name__, static_folder="static", static_url_path="/assets", template_folder="static")
app.config["MAX_CONTENT_LENGTH"] = MAX_BYTES + 1024 * 1024
app.config["TRUSTED_HOSTS"] = ["127.0.0.1", "localhost"]


@app.get("/")
def index():
    from helper_presence import saved_servers

    return render_template("index.html", model_name=PROFILE.target.stem,
                           model_repo=PROFILE.repo, default_voice=DEFAULT_VOICE,
                           default_speed=DEFAULT_SPEED,
                           flux_enabled=not cpu_only(),
                           apple_speech=configured_backend() == "apple",
                           saved_servers=saved_servers())


@app.get("/api/health")
def health():
    return {"ready": True, "name": "Gemma"}


@app.get("/api/diagnostics")
def diagnostics():
    from web.diagnostics import snapshot
    return snapshot()


@app.get("/api/helper/servers")
def helper_servers():
    from helper_presence import snapshot
    return snapshot(force=request.args.get('refresh') == '1')


from web.routes_chat import chat_api  # noqa: E402
from web.routes_files import file_api  # noqa: E402
from web.routes_tools import tool_api  # noqa: E402
from web.routes_speech import speech_api  # noqa: E402
from web.routes_tasks import task_api  # noqa: E402
from web.routes_programmer import programmer_api  # noqa: E402

app.register_blueprint(chat_api)
app.register_blueprint(file_api)
app.register_blueprint(tool_api)
app.register_blueprint(speech_api)
app.register_blueprint(task_api)
app.register_blueprint(programmer_api)

from web.access import install as install_access  # noqa: E402
install_access(app)
