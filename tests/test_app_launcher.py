"""The browser action opens this app's local Gemma chat."""

import unittest
from unittest.mock import patch

import app
from app import GEMMA_URL, open_gemma_chat, stop_owned_server


class AppWindowTest(unittest.TestCase):
    def test_existing_gemma_server_opens_chat_window(self):
        with patch("app.urllib.request.urlopen") as health, \
             patch("app.show_gemma_window") as launch, \
             patch("app.subprocess.Popen") as server:
            open_gemma_chat()

        health.assert_called_once_with(GEMMA_URL + "/api/health", timeout=2)
        launch.assert_called_once_with()
        server.assert_not_called()

    def test_quit_stops_only_server_owned_by_app(self):
        process = unittest.mock.Mock(pid=4321)
        process.poll.return_value = None
        with patch.object(app, "_server", process), patch("app.os.killpg") as kill_group:
            stop_owned_server()
        kill_group.assert_called_once_with(4321, app.signal.SIGTERM)
        process.wait.assert_called_once_with(timeout=8)
        self.assertIsNone(app._server)

    def test_quit_leaves_preexisting_server_alone(self):
        with patch.object(app, "_server", None), patch("app.os.killpg") as kill_group:
            stop_owned_server()
        kill_group.assert_not_called()

    def test_other_default_browser_opens_through_macos(self):
        for browser in ("com.apple.Safari", "org.mozilla.firefox", None):
            with (self.subTest(browser=browser),
                  patch("app.default_browser_id", return_value=browser),
                  patch("app.subprocess.run") as run):
                app.show_gemma_window()
            run.assert_called_once_with(["/usr/bin/open", GEMMA_URL], check=True)

    def test_existing_chrome_tab_does_not_open_another(self):
        with (patch("app.default_browser_id", return_value="com.google.Chrome"),
              patch("app.subprocess.run") as run):
            run.return_value.returncode = 0
            run.return_value.stdout = "true"
            app.show_gemma_window()
        run.assert_called_once()
        self.assertEqual(run.call_args.args[0][-1], GEMMA_URL)

    def test_missing_chrome_tab_opens_in_regular_chrome(self):
        with (patch("app.default_browser_id", return_value="com.google.Chrome"),
              patch("app.subprocess.run") as run):
            run.return_value.returncode = 0
            run.return_value.stdout = "false"
            app.show_gemma_window()
        self.assertEqual(run.call_count, 2)
        run.assert_called_with(["/usr/bin/open", "-b", "com.google.Chrome", GEMMA_URL], check=True)

    def test_denied_apple_events_opens_url_without_changing_permissions(self):
        denied = unittest.mock.Mock(returncode=1, stderr="Not authorised to send Apple events (-1743)")
        opened = unittest.mock.Mock(returncode=0)
        with (patch("app.default_browser_id", return_value="com.google.Chrome"),
              patch("app.subprocess.run", side_effect=[denied, opened]) as run,
              patch("app.subprocess.Popen") as spawn,
              patch("app.os.killpg") as kill):
            app.show_gemma_window()
        self.assertEqual(run.call_count, 2)
        run.assert_called_with(["/usr/bin/open", "-b", "com.google.Chrome", GEMMA_URL], check=True)
        spawn.assert_not_called()
        kill.assert_not_called()

    def test_denied_apple_events_preserves_open_failure(self):
        denied = unittest.mock.Mock(returncode=1, stderr="Not authorised (-1743)")
        failure = app.subprocess.CalledProcessError(1, ["/usr/bin/open"])
        with (patch("app.default_browser_id", return_value="com.google.Chrome"),
              patch("app.subprocess.run", side_effect=[denied, failure]) as run):
            with self.assertRaises(app.subprocess.CalledProcessError):
                app.show_gemma_window()
        self.assertEqual(run.call_count, 2)

    def test_unexpected_tab_check_result_is_not_success(self):
        with (patch("app.default_browser_id", return_value="com.google.Chrome"),
              patch("app.subprocess.run") as run):
            run.return_value.returncode = 0
            run.return_value.stdout = "maybe"
            with self.assertRaisesRegex(RuntimeError, "Unexpected Chrome tab"):
                app.show_gemma_window()
        run.assert_called_once()

    def test_automation_failure_does_not_open_duplicate_tab(self):
        with (patch("app.default_browser_id", return_value="com.google.Chrome"),
              patch("app.subprocess.run") as run):
            run.return_value.returncode = 1
            run.return_value.stderr = "Automation denied"
            with self.assertRaisesRegex(RuntimeError, "Automation denied"):
                app.show_gemma_window()
        run.assert_called_once()


if __name__ == "__main__":
    unittest.main()
