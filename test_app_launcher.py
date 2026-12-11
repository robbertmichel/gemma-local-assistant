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

    def test_microphone_permission_is_limited_to_local_chat(self):
        delegate = app.GemmaWebDelegate.alloc().init()
        origin = unittest.mock.Mock()
        origin.protocol.return_value = "http"
        origin.host.return_value = "127.0.0.1"
        origin.port.return_value = 8765
        decision = unittest.mock.Mock()
        delegate.webView_requestMediaCapturePermissionForOrigin_initiatedByFrame_type_decisionHandler_(
            None, origin, None, app.WKMediaCaptureTypeMicrophone, decision)
        decision.assert_called_once_with(app.WKPermissionDecisionGrant)
        origin.host.return_value = "example.com"
        decision.reset_mock()
        delegate.webView_requestMediaCapturePermissionForOrigin_initiatedByFrame_type_decisionHandler_(
            None, origin, None, app.WKMediaCaptureTypeMicrophone, decision)
        decision.assert_called_once_with(app.WKPermissionDecisionDeny)


if __name__ == "__main__":
    unittest.main()
