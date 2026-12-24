"""Exercise the desktop text entry without opening the microphone."""

import io
import os
import subprocess
import tkinter as tk
import unittest
from tkinter import ttk
from unittest.mock import patch

from update_window import launch_control_panel


def descendants(widget):
    for child in widget.winfo_children():
        yield child
        yield from descendants(child)


class FakeProcess:
    def __init__(self):
        self.stdin = io.StringIO()
        self.stdout = io.StringIO()

    def poll(self):
        return None

    def wait(self):
        return 0

    def send_signal(self, _signal):
        pass


class WindowTest(unittest.TestCase):
    @unittest.skipUnless(os.environ.get("GEMMA_TEST_TK") == "1",
                         "Optional real Tk window: set GEMMA_TEST_TK=1 on a Mac with working Tk")
    @unittest.skipIf(os.environ.get("CODEX_SANDBOX") == "seatbelt",
                     "Tk cannot register a macOS application inside the Codex seatbelt sandbox")
    def test_sending_text_starts_no_listen_mode(self):
        process = FakeProcess()

        def exercise(root):
            widgets = list(descendants(root))
            entry = next(widget for widget in widgets if type(widget) is ttk.Entry)
            send = next(widget for widget in widgets if isinstance(widget, ttk.Button)
                        and widget.cget("text") == "Send")
            entry.insert(0, "Hello Gemma")
            send.invoke()
            self.assertEqual(process.stdin.getvalue(), "Hello Gemma\n")
            transcript = next(widget for widget in widgets if isinstance(widget, tk.Text))
            self.assertEqual(transcript.get("1.0", "end-1c"), "You: Hello Gemma\n")
            root.destroy()

        with patch("update_window.subprocess.Popen", return_value=process) as popen, \
             patch.object(tk.Tk, "mainloop", exercise):
            launch_control_panel(lambda: None, lambda: None)
        self.assertIn("--no-listen", popen.call_args.args[0])
        self.assertIn(".venv-app/bin/python", popen.call_args.args[0][0])
        self.assertEqual(popen.call_args.kwargs["stdin"], subprocess.PIPE)
        self.assertEqual(popen.call_args.kwargs["env"]["KOKORO_VOICE"], "bf_emma")


if __name__ == "__main__":
    unittest.main()
