"""Show Open WebUI in a native macOS WebKit window."""

import sys

import webview


def main() -> None:
    url = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:3000"
    webview.create_window("Open WebUI", url, width=1100, height=800,
                          min_size=(700, 500))
    webview.start()


if __name__ == "__main__":
    main()
