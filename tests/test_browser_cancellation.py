"""Stop must propagate through direct browsing and source selection."""

from threading import Event, Timer
import socket
from io import BytesIO
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from web.chat import run_chat
from browser_agent.bridge import browse, read_public_text
from tests.test_model_transport import response_pair


class BrowserCancellationTests(unittest.TestCase):
    def test_stop_during_connection_error_remains_cancellation(self):
        stop = Event()
        def fail(*args, **kwargs):
            stop.set()
            raise TimeoutError("Connection timed out")
        with patch("browser_agent.bridge.urlopen", side_effect=fail):
            with self.assertRaises(InterruptedError):
                read_public_text("https://example.com", "Explain", cancelled=stop)

    def test_static_page_stop_interrupts_stalled_body_without_model_request(self):
        with response_pair() as (response, peer):
            response.headers = {"Content-Type": "text/html"}
            response.url = "https://example.com"
            peer.sendall(b"<html><body>Partial page")
            stop = Event()
            timer = Timer(.02, stop.set)
            rescue = Timer(1, lambda: peer.shutdown(socket.SHUT_RDWR))
            try:
                with (patch("browser_agent.bridge.urlopen", return_value=response),
                      patch("browser_agent.bridge.local_gemma.chat") as chat):
                    timer.start()
                    rescue.start()
                    with self.assertRaises(InterruptedError):
                        read_public_text(response.url, "Explain", cancelled=stop)
                    chat.assert_not_called()
            finally:
                timer.cancel(); rescue.cancel()
                timer.join(timeout=1); rescue.join(timeout=1)

    def test_static_reader_forwards_stop_to_model_and_suppresses_late_answer(self):
        stop = Event()
        response = BytesIO(b"<html><body>" + b"Garden facts. " * 20 + b"</body></html>")
        response.headers = {"Content-Type": "text/html"}
        response.url = "https://example.com"
        def finish(**kwargs):
            self.assertIs(kwargs["cancelled"], stop)
            stop.set()
            return {"message": {"content": "Late answer"}}
        with (patch("browser_agent.bridge.urlopen", return_value=response),
              patch("browser_agent.bridge.local_gemma.chat", side_effect=finish)):
            with self.assertRaises(InterruptedError):
                read_public_text("https://example.com", "Explain", cancelled=stop)

    def test_browser_forwards_stop_through_start_and_worker(self):
        stop = Event()
        with (patch("browser_agent.bridge.STAGEHAND_PYTHON"),
              patch("browser_agent.bridge.local_gemma.ensure_server") as start,
              patch("browser_agent.ownership._browser_groups", return_value=set()),
              patch("browser_agent.bridge.run_agent", return_value=SimpleNamespace(
                  returncode=0, stdout='{"answer":"ok"}')) as worker):
            browse("https://example.com", "Explain", cancelled=stop)
        start.assert_called_once_with(cancelled=stop)
        self.assertIs(worker.call_args.kwargs["cancelled"], stop)

    def test_stop_is_not_an_error_or_a_reason_to_try_another_source(self):
        for prompt in ("/browse https://example.com explain", "Find garden advice"):
            with self.subTest(prompt=prompt):
                cancelled = Event()
                events = []

                def stop(*args, **kwargs):
                    self.assertIs(kwargs.get("cancelled"), cancelled)
                    cancelled.set()
                    raise InterruptedError("Browser cancelled")

                sources = [{"title": name, "url": "https://example.com/" + name}
                           for name in ("first", "second")]
                with (patch("browser_agent.bridge.browse", side_effect=stop) as browse,
                      patch("web.internet.browse_decision", return_value=("WEB", "garden")),
                      patch("web.internet.search_with_retries", return_value=sources),
                      patch("web.chat._reply") as reply):
                    with self.assertRaises(InterruptedError):
                        run_chat(prompt, [], None, "af_bella", False, events.append,
                                 allow_web=True, cancelled=cancelled)
                browse.assert_called_once()
                reply.assert_not_called()
                self.assertFalse(any(event["type"] == "token" for event in events))
