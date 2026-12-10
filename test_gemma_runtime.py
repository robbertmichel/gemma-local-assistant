"""Checks for stable instructions and configured Gemma runtime behaviour."""

import unittest
from unittest.mock import patch

import assistant
import local_gemma
from model_profiles import FULL, SMALL
from model_runtime import CONTEXT_TOKENS
from web import chat
from web.context_filter import relevant_history


class GemmaRuntimeTest(unittest.TestCase):
    def test_full_server_command_preserves_original_arguments(self):
        with patch.multiple(local_gemma, PROFILE=FULL, TARGET=FULL.target,
                            DRAFT=FULL.directory / FULL.draft, MMPROJ=None):
            self.assertEqual(local_gemma._server_command(), [
                "llama-server", "--model", str(FULL.target),
                "--spec-type", "draft-mtp", "--spec-draft-model",
                str(FULL.directory / FULL.draft), "--spec-draft-n-max", "2",
                "--spec-draft-ngl", "all", "--host", "127.0.0.1",
                "--port", "18082", "--ctx-size", "16384", "--parallel", "1",
                "--gpu-layers", "all", "--flash-attn", "on", "--jinja", "--no-webui",
            ])

    def test_small_uses_its_own_model_and_projector_without_mtp(self):
        projector = SMALL.directory / SMALL.projector
        with patch.multiple(local_gemma, PROFILE=SMALL, TARGET=SMALL.target,
                            DRAFT=None, MMPROJ=projector):
            command = local_gemma._server_command()
        self.assertEqual(command[command.index("--model") + 1], str(SMALL.target))
        self.assertEqual(command[command.index("--mmproj") + 1], str(projector))
        self.assertEqual(command[command.index("--ctx-size") + 1], "8192")
        self.assertNotIn("--spec-type", command)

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
