"""Checks for stable instructions and configured Gemma runtime behaviour."""

import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import assistant
import local_gemma
from model_profiles import FULL, MEDIUM, SMALL, active_profile
from model_runtime import CONTEXT_TOKENS
from web import chat
from web.context_filter import relevant_history


class GemmaRuntimeTest(unittest.TestCase):
    def setUp(self):
        # Exercise legacy/default contracts independently of the owner's INI.
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        environment = patch.dict(os.environ, GEMMA_CONFIG=str(Path(directory.name)/"absent.ini"))
        environment.start()
        self.addCleanup(environment.stop)

    def test_full_server_command_preserves_model_context_and_bounded_runtime_settings(self):
        for cpu_only in (False, True):
            layers = "0" if cpu_only else "all"
            with patch.multiple(local_gemma, PROFILE=FULL, TARGET=FULL.target,
                                DRAFT=FULL.directory / FULL.draft, MMPROJ=FULL.directory / FULL.projector,
                                CPU_ONLY=cpu_only), self.subTest(cpu_only=cpu_only):
                self.assertEqual(local_gemma._server_command(), [
                    "llama-server", "--model", str(FULL.target),
                    "--spec-type", "draft-mtp", "--spec-draft-model",
                    str(FULL.directory / FULL.draft), "--spec-draft-n-max", "2",
                    "--spec-draft-ngl", layers, "--host", "127.0.0.1",
                    "--port", "18082", "--ctx-size", "16384", "--parallel", "1",
                    "--batch-size", "512", "--ubatch-size", "512", "--cache-ram", "0",
                    "--gpu-layers", layers, "--flash-attn", "on", "--jinja", "--no-webui",
                    "--cors-origins", "localhost", "--no-mmproj",
                ])

    def test_previous_small_profile_names_select_e2b(self):
        with TemporaryDirectory() as directory:
            selection = Path(directory) / "gemma-profile"
            with patch("model_profiles.PROFILE_FILE", selection):
                for name in ("small", "small-q4", "e2b"):
                    with self.subTest(name=name):
                        selection.write_text(name + "\n")
                        self.assertEqual(active_profile(), SMALL)

    def test_medium_profile_selects_12b_with_drafter(self):
        with TemporaryDirectory() as directory:
            selection = Path(directory) / "gemma-profile"
            selection.write_text("medium\n")
            with patch("model_profiles.PROFILE_FILE", selection):
                self.assertEqual(active_profile(), MEDIUM)
        with patch.multiple(local_gemma, PROFILE=MEDIUM, TARGET=MEDIUM.target,
                            DRAFT=MEDIUM.directory / MEDIUM.draft,
                            MMPROJ=MEDIUM.directory / MEDIUM.projector):
            command = local_gemma._server_command()
        self.assertIn("--spec-type", command)
        self.assertEqual(command[command.index("--model") + 1], str(MEDIUM.target))
        self.assertEqual(command[command.index("--ctx-size") + 1], "16384")

    def test_projector_is_enabled_only_in_vision_mode(self):
        for profile in (SMALL, MEDIUM, FULL):
            projector = profile.directory / profile.projector
            draft = profile.directory / profile.draft if profile.draft else None
            with self.subTest(profile=profile.target.name), patch.multiple(
                local_gemma, PROFILE=profile, TARGET=profile.target, DRAFT=draft, MMPROJ=projector,
            ):
                text = local_gemma._server_command()
                vision = local_gemma._server_command(vision=True)
                self.assertNotIn("--mmproj", text)
                self.assertIn("--no-mmproj", text)
                self.assertEqual(vision[vision.index("--mmproj") + 1], str(projector))
                self.assertEqual(vision[vision.index("--model") + 1], str(profile.target))
                self.assertEqual(vision[vision.index("--ctx-size") + 1], str(profile.context))
                self.assertNotIn("--spec-type", vision)

    def test_server_restarts_when_a_healthy_worker_has_the_wrong_mode(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            projector = root / "projector.gguf"
            projector.touch()
            target = root / "model.gguf"
            target.touch()
            for vision in (True, False):
                with self.subTest(vision=vision), patch.multiple(
                    local_gemma, TARGET=target, DRAFT=None, MMPROJ=projector, _process=None,
                    PID_FILE=root / "server.pid", LOG_FILE=root / "server.log",
                ), patch.object(local_gemma, "_managed_pid", side_effect=[None] * len(local_gemma.PROFILES) + [10, None]), \
                     patch.object(local_gemma, "_healthy", side_effect=[False, True]), \
                     patch.object(local_gemma, "stop_server") as stop, \
                     patch.object(local_gemma.shutil, "which", side_effect=[None, "/opt/homebrew/bin/llama-server"]) as find, \
                     patch.object(local_gemma.subprocess, "Popen") as launch:
                    launch.return_value.pid = 20
                    launch.return_value.poll.return_value = None
                    local_gemma.ensure_server(vision=vision)
                    stop.assert_called_once_with()
                    self.assertEqual("--mmproj" in launch.call_args.args[0], vision)
                    self.assertEqual(launch.call_args.args[0][0], "/opt/homebrew/bin/llama-server")
                    find.assert_called_with("llama-server", path="/opt/homebrew/bin:/usr/local/bin")

    def test_full_vision_falls_back_to_ollama_when_local_weights_are_missing(self):
        image = {"role": "user", "content": "Describe this", "images": [b"image"]}
        answer = {"message": {"content": "A square."}}
        with TemporaryDirectory() as folder, patch.multiple(
            local_gemma, PROFILE=FULL, TARGET=Path(folder) / "model.gguf",
            MMPROJ=Path(folder) / "projector.gguf", PID_FILE=Path(folder) / "server.pid",
        ), patch.object(local_gemma, "stop_server"), \
             patch.object(local_gemma.native_ollama, "chat", return_value=answer) as ollama, \
             patch.object(local_gemma.native_ollama, "generate") as unload, \
             patch.object(local_gemma, "ensure_server") as start:
            self.assertEqual(local_gemma.chat("gemma", [image]), answer)
            ollama.assert_called_once()
            unload.assert_called_once()
            start.assert_not_called()

    def test_dama_files_remain_available_for_later_questions(self):
        history = [{"role": "assistant", "content": "DAMA page 261 defines interoperability."}]
        self.assertEqual(relevant_history("Tell me more", history), history)
        self.assertEqual(relevant_history("What does DAMA say?", history), history)
        self.assertEqual(relevant_history("How good are you at bookkeeping?", history), [])

    def test_bookkeeping_capability_question_ignores_old_dama_and_selected_excel(self):
        captured = {}
        def reply(messages, emit, speech, cancelled):
            captured["messages"] = messages
            return "I can check an attached workbook for discrepancies."

        history = [{"role": "assistant", "content": "DAMA extraction and chapter lists are in Gemma Files."}]
        prompt = "How good are you at bookkeeping? If I give you an Excel, can you check it for mistakes?"
        with patch("web.chat._reply", side_effect=reply), \
             patch("web.excel_mcp_client.run_excel") as excel:
            answer = chat.run_chat(prompt, history, "/tmp/2026_Financien.v1.1.xlsx",
                                   "bf_emma", False, lambda event: None)
        self.assertIn("workbook", answer)
        excel.assert_not_called()
        self.assertNotIn("DAMA", str(captured["messages"]))
        self.assertNotIn("Verified task state", str(captured["messages"]))

    def test_web_prompt_does_not_inject_task_ledger_into_routine_chat(self):
        captured = {}

        def reply(messages, emit, speech, cancelled):
            captured["messages"] = messages
            return "ok"

        with patch("web.chat._reply", side_effect=reply), \
             patch("web.task_commands.task_facts", return_value="one task doing") as facts, \
             patch("web.internet.browse_decision", return_value=None):
            self.assertEqual(chat.run_chat("Hello", [], None, "bf_emma", False,
                                           lambda event: None), "ok")
        messages = captured["messages"]
        facts.assert_not_called()
        self.assertNotIn("one task doing", str(messages))
        self.assertEqual(messages[-1]["content"], "Hello")

    def test_cli_uses_configured_model_without_residency_override(self):
        with patch("assistant.ollama.chat", return_value=[]) as model:
            assistant.stream_reply([{"role": "user", "content": "Hi"}])
        self.assertEqual(model.call_args.kwargs["model"], assistant.MODEL_NAME)
        self.assertNotIn("keep_alive", model.call_args.kwargs)

    def test_web_preserves_qualified_context_without_residency_override(self):
        with patch("web.chat.ollama.chat", return_value=[]) as model:
            answer = chat._reply([{"role": "user", "content": "Hi"}],
                                 lambda event: None, chat.SpeechQueue("bf_emma", False))
        self.assertEqual(answer, "")
        self.assertEqual(model.call_args.kwargs["model"], assistant.MODEL_NAME)
        self.assertEqual(model.call_args.kwargs["options"], {"num_ctx": CONTEXT_TOKENS})
        self.assertNotIn("keep_alive", model.call_args.kwargs)


if __name__ == "__main__":
    unittest.main()
