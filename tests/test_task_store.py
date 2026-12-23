"""Persistent Gemma tasks, chat commands, and installed schedule listing."""

import plistlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock

from web.task_commands import progress_reply, task_command, status_intent
from web.task_store import add_task, delete_task, list_tasks, scheduled_jobs, update_task
from web.app import app
from web.chat import run_chat


class TaskStoreTest(unittest.TestCase):
    def test_workbook_check_does_not_become_old_task_status(self):
        prompt = "check this file for discrepancies. note that the year is not complete. don't alter the file, just report"
        history = [{"role": "assistant", "content": "DAMA extraction is stopped. Shall I continue?"}]
        self.assertFalse(status_intent(prompt, history))
        with patch("web.excel_mcp_client.run_excel", return_value="Workbook checked") as excel:
            answer = run_chat(prompt, history, "/tmp/2026_Financien.v1.1.xlsx",
                              "bf_emma", False, lambda event: None)
        self.assertEqual(answer, "Workbook checked")
        excel.assert_called_once()

    def test_progress_question_uses_task_state_even_with_pdf_attached(self):
        with tempfile.TemporaryDirectory() as temporary, \
             patch("web.task_store.TASKS_FILE", Path(temporary) / "tasks.json"), \
             patch("document_chat.discuss_pdf") as discuss:
            task = add_task("Extract DAMA abbreviations", state="doing")
            update_task(task["id"], progress="101/257 sections · Data Security")
            answer = run_chat("How far are you?", [], "/tmp/book.pdf", "bf_emma",
                              False, lambda event: None)
            self.assertIn("101/257 sections", answer)
            self.assertIn("101/257 sections", progress_reply("Status of DAMA extraction task?"))
            discuss.assert_not_called()

    def test_long_chat_tracks_progress_and_completion(self):
        def fake_chat(*args, **kwargs):
            args[5]({"type": "status", "text": "Reading chapter 1"})
            return "Finished"
        with tempfile.TemporaryDirectory() as temporary, \
             patch("web.task_store.TASKS_FILE", Path(temporary) / "tasks.json"), \
             patch("web.routes_chat.run_chat", side_effect=fake_chat):
            reply = app.test_client().post("/api/chat", json={"prompt": "Analyse the DAMA document", "history": []})
            self.assertIn(b'"type": "done"', reply.data)
            self.assertEqual(list_tasks()[0]["state"], "done")
            self.assertEqual(list_tasks()[0]["progress"], "Reply finished; no external action confirmed.")

    def test_heartbeat_does_not_count_as_progress_and_completed_job_is_reported(self):
        with tempfile.TemporaryDirectory() as temporary, \
             patch("web.task_store.TASKS_FILE", Path(temporary) / "tasks.json"):
            task = add_task("Extract DAMA chapters", state="doing")
            update_task(task["id"], progress="131/257 sections")
            progress_at = list_tasks()[0]["progress_at"]
            update_task(task["id"], heartbeat=True)
            self.assertEqual(list_tasks()[0]["progress_at"], progress_at)
            self.assertIn("131/257 sections", progress_reply("How is the DAMA chapter going?"))
            update_task(task["id"], state="done", progress="Saved 22 chapter lists")
            answer = progress_reply("How is the DAMA chapter going?")
            self.assertIn("is done", answer)
            self.assertIn("Saved 22 chapter lists", answer)

    def test_status_question_does_not_create_new_work(self):
        with tempfile.TemporaryDirectory() as temporary, \
             patch("web.task_store.TASKS_FILE", Path(temporary) / "tasks.json"):
            add_task("Extract DAMA chapters", state="done")
            reply = app.test_client().post("/api/chat", json={"prompt": "How is the DAMA chapter going?", "history": []})
            self.assertIn(b'"type": "done"', reply.data)
            self.assertEqual(len(list_tasks()), 1)

    def test_update_and_agreement_after_false_claim_use_completed_ledger(self):
        with tempfile.TemporaryDirectory() as temporary, \
             patch("web.task_store.TASKS_FILE", Path(temporary) / "tasks.json"), \
             patch("web.chat.ollama.chat") as model:
            task = add_task("Extract abbreviations and regulations from the DAMA book", state="done")
            update_task(task["id"], progress="Saved 22 chapter lists")
            history = [{"role": "assistant", "content": "I am processing Document and Content Management sections 131 to 135. Shall I continue?"}]
            for prompt in ("Give me an update", "Yes", "Verify your current status against the persistent records"):
                answer = run_chat(prompt, history, None, "bf_emma", False, lambda event: None)
                self.assertIn("is done", answer)
                self.assertIn("Saved 22 chapter lists", answer)
            model.assert_not_called()

    def test_unrelated_chat_excludes_old_dama_context(self):
        seen = []
        history = [{"role": "assistant", "content": "I am processing DAMA sections 131 to 135."}]
        with patch("web.chat._reply", side_effect=lambda messages, *_: seen.extend(messages) or "A joke"):
            answer = run_chat("Tell me a joke", history, None, "bf_emma", False, lambda event: None)
        self.assertEqual(answer, "A joke")
        self.assertNotIn("DAMA", str(seen))

    def test_tasks_survive_reads_and_chat_commands(self):
        with tempfile.TemporaryDirectory() as temporary, \
             patch("web.task_store.TASKS_FILE", Path(temporary) / "tasks.json"):
            self.assertEqual(task_command("/todo"), "My to-do list is empty.")
            self.assertIn("Added", task_command("add Review DAMA to your to-do list"))
            task = list_tasks()[0]
            self.assertEqual(task["title"], "Review DAMA")
            update_task(task["id"], progress="Reading chapter 1")
            self.assertIn("Reading chapter 1", list_tasks()[0]["progress"])
            self.assertIn("Marked done", task_command("mark Review DAMA done"))
            self.assertEqual(list_tasks()[0]["state"], "done")
            delete_task(task["id"])
            self.assertEqual(list_tasks(), [])

    def test_schedule_reads_installed_launch_agent(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            path = folder / "com.gemma.pihole-update.plist"
            path.write_bytes(plistlib.dumps({"Label": "com.gemma.pihole-update",
                                             "StartCalendarInterval": {"Day": 1, "Hour": 9, "Minute": 0}}))
            with patch("web.task_store.LAUNCH_AGENTS", folder), \
                 patch("web.task_store.subprocess.run", return_value=Mock(returncode=0)):
                jobs = scheduled_jobs()
            self.assertEqual(jobs[0]["schedule"], "Monthly on day 1 at 09:00")
            self.assertTrue(jobs[0]["active"])
            with patch("web.task_commands.scheduled_jobs", return_value=jobs):
                self.assertIn("Pi-hole hosts refresh", task_command("/jobs"))

    def test_schedule_still_reads_legacy_launch_agent(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            path = folder / "com.example.gemma-pihole-update.plist"
            path.write_bytes(plistlib.dumps({"Label": "com.example.gemma-pihole-update",
                                             "StartCalendarInterval": {"Day": 1, "Hour": 9}}))
            with patch("web.task_store.LAUNCH_AGENTS", folder), \
                 patch("web.task_store.subprocess.run", return_value=Mock(returncode=0)):
                jobs = scheduled_jobs()
            self.assertEqual(len(jobs), 1)
            self.assertEqual(jobs[0]["title"], "Pi-hole hosts refresh")


if __name__ == "__main__":
    unittest.main()
