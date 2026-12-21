import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from web import custom_actions
from web.app import app


class CustomActionsTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "actions.json"
        patcher = patch.object(custom_actions, "ACTION_FILE", self.path)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.client = app.test_client()

    def test_create_expand_edit_delete(self):
        reply = self.client.post("/api/actions", json={"name": "anime", "template": "/draw anime-style {input}"})
        self.assertEqual(reply.status_code, 200)
        self.assertEqual(self.client.get("/api/actions").json["actions"][0]["name"], "anime")
        self.assertEqual(custom_actions.expand_action("/anime a fox"), "/draw anime-style a fox")
        self.client.post("/api/actions", json={"name": "anime", "template": "Draw {input} as anime"})
        self.assertEqual(custom_actions.expand_action("/anime a fox"), "Draw a fox as anime")
        self.assertEqual(len(json.loads(self.path.read_text())), 1)
        self.assertEqual(self.client.delete("/api/actions/anime").status_code, 200)
        self.assertEqual(custom_actions.expand_action("/anime a fox"), "/anime a fox")

    def test_reserved_and_missing_input(self):
        reply = self.client.post("/api/actions", json={"name": "draw", "template": "Make {input}"})
        self.assertEqual(reply.status_code, 400)
        self.client.post("/api/actions", json={"name": "anime", "template": "/draw {input}"})
        reply = self.client.post("/api/chat", json={"prompt": "/anime", "history": []})
        self.assertEqual(reply.status_code, 400)
        self.assertIn("Add a description", reply.json["error"])

    def test_chat_receives_expanded_prompt(self):
        self.client.post("/api/actions", json={"name": "anime", "template": "/draw anime-style {input}"})
        with patch("web.routes_chat.run_chat", return_value="done") as run_chat:
            reply = self.client.post("/api/chat", json={"prompt": "/anime a fox", "history": []})
            self.assertEqual(reply.status_code, 200)
            self.assertIn(b'"type": "done"', reply.data)
            self.assertEqual(run_chat.call_args.args[0], "/draw anime-style a fox")


if __name__ == "__main__":
    unittest.main()
