"""The browser action opens this app's local Gemma chat."""

import unittest
from unittest.mock import patch

from app import GEMMA_URL, open_gemma_chat


class BrowserLaunchTest(unittest.TestCase):
    def test_existing_gemma_server_opens_chat(self):
        with patch("app.urllib.request.urlopen") as health, \
             patch("app.subprocess.run") as launch, \
             patch("app.subprocess.Popen") as server:
            open_gemma_chat()

        health.assert_called_once_with(GEMMA_URL + "/api/health", timeout=2)
        launch.assert_called_once_with(["open", GEMMA_URL], check=True)
        server.assert_not_called()


if __name__ == "__main__":
    unittest.main()
