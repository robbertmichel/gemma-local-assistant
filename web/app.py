"""Loopback-only Flask app for the standalone Gemma assistant."""

from flask import Flask, abort, request, send_from_directory

from attachments import MAX_BYTES


app = Flask(__name__, static_folder="static", static_url_path="/assets")
app.config["MAX_CONTENT_LENGTH"] = MAX_BYTES + 1024 * 1024
app.config["TRUSTED_HOSTS"] = ["127.0.0.1:8765", "localhost:8765"]


@app.before_request
def same_origin() -> None:
    if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
        origin = request.headers.get("Origin")
        if origin and origin not in {"http://127.0.0.1:8765", "http://localhost:8765"}:
            abort(403)


@app.get("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


@app.get("/api/health")
def health():
    return {"ready": True, "name": "Gemma"}


from web.routes_chat import chat_api  # noqa: E402
from web.routes_files import file_api  # noqa: E402
from web.routes_tools import tool_api  # noqa: E402
from web.routes_speech import speech_api  # noqa: E402
from web.routes_tasks import task_api  # noqa: E402

app.register_blueprint(chat_api)
app.register_blueprint(file_api)
app.register_blueprint(tool_api)
app.register_blueprint(speech_api)
app.register_blueprint(task_api)
