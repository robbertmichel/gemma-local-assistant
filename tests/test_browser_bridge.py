"""Checks the assistant's explicit Stagehand browser command."""

import unittest
from types import SimpleNamespace
from unittest.mock import patch

import assistant
from browser_agent.bridge import browse
from model_profiles import FULL, MEDIUM, SMALL


class BrowserBridgeTest(unittest.TestCase):
    def test_bad_url_is_rejected_before_launch(self):
        with self.assertRaises(ValueError):
            browse("example.com", "What is on this page?")

    def test_browser_agent_uses_gemma_server(self):
        for profile in (FULL, MEDIUM, SMALL):
            with self.subTest(model=profile.target.stem), \
                 patch("browser_agent.bridge.STAGEHAND_PYTHON"), \
                 patch("browser_agent.bridge.local_gemma.TARGET", profile.target), \
                 patch("browser_agent.bridge.local_gemma.ensure_server") as start, \
                 patch("browser_agent.ownership._browser_groups", return_value=set()), \
                 patch("browser_agent.bridge.run_agent", return_value=SimpleNamespace(
                     returncode=0, stdout='{"url":"https://example.com","answer":"ok"}')) as launch:
                result = browse("https://example.com", "Read this page")
                start.assert_called_once()
                self.assertIn("--headless", launch.call_args.args[0])
                environment = launch.call_args.kwargs["env"]
                self.assertEqual(environment["LLAMA_SERVER_URL"], "http://127.0.0.1:18082")
                self.assertEqual(environment["LLAMA_MODEL"], profile.target.stem)
                self.assertEqual(result["answer"], "ok")

    def test_browser_answer_is_spoken_and_returned(self):
        with patch("browser_agent.bridge.browse", return_value={"answer": "**Version 0.13.5.**"}) as agent, \
             patch("assistant.speak") as speak:
            answer = assistant.browser_reply("/browse http://localhost:3000/api/version What version?")
        agent.assert_called_once_with("http://localhost:3000/api/version", "What version?")
        speak.assert_called_once_with("Version 0.13.5.")
        self.assertEqual(answer, "**Version 0.13.5.**")


if __name__ == "__main__":
    unittest.main()
