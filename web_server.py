"""Start Gemma's private local web interface."""

from web.app import app


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=8765, debug=False,
            use_reloader=False, threaded=True)
