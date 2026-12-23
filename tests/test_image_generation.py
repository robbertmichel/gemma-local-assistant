"""Local image requests, image serving, and chat handoff."""

import tempfile
from types import SimpleNamespace
import unittest
from pathlib import Path
from unittest.mock import patch

from web import image_generation as images
from web.app import app
from web.chat import run_chat


class ImageGenerationTest(unittest.TestCase):
    def test_explicit_draw_request_only(self):
        self.assertEqual(images.image_request("/draw a red fox"), "a red fox")
        self.assertEqual(images.image_request("/create-image stars"), "stars")
        self.assertIsNone(images.image_request("Explain image generation"))

    def test_natural_language_draw_requests(self):
        self.assertEqual(images.image_request("Can you have Flux draw a red fox?"),
                         "a red fox?")
        self.assertEqual(images.image_request("Please create an image of a blue boat"),
                         "an image of a blue boat")
        self.assertEqual(images.image_request("Gemma, can you use Flux to draw a lighthouse?"),
                         "a lighthouse?")
        self.assertEqual(images.image_request("I want a picture of a lighthouse"),
                         "picture of a lighthouse")
        self.assertEqual(images.image_request("Draw me a portrait of a fox"),
                         "me a portrait of a fox")
        self.assertEqual(images.image_request("Could you please draw a fox?"), "a fox?")
        self.assertEqual(images.image_request("Gemma, make me a drawing of a fox"),
                         "me a drawing of a fox")
        self.assertEqual(images.image_request("Can you create a picture of a fox?"),
                         "a picture of a fox?")
        self.assertEqual(images.image_request("please create a diagram of models used"),
                         "a diagram of models used")
        self.assertIsNone(images.image_request("Can you create a spreadsheet?"))
        self.assertIsNone(images.image_request("Draw conclusions from this data"))
        self.assertIsNone(images.image_request("What can you draw?"))

    def test_gemma_prompt_uses_conversation(self):
        history = [{"role": "user", "content": "We discussed a blue boat"}]
        with patch("web.image_generation.ollama.chat", return_value={"message": {"content": "A blue boat at dawn"}}) as chat:
            self.assertEqual(images.compose_prompt("Show that scene", history), "A blue boat at dawn")
        self.assertIn("blue boat", chat.call_args.kwargs["messages"][1]["content"])

    def test_vision_review_receives_image_and_requested_lettering(self):
        request = 'A six-armed character holding a sign that says "HELLO!"'
        with (patch.object(images, "read_image_attachment", return_value=b"image"),
              patch.object(images.ollama, "chat", return_value={
                  "message": {"content": "The lettering reads HEL0 instead of HELLO!"}
              }) as chat):
            review = images.review_image(Path("drawing.png"), request, request)
        messages = chat.call_args.kwargs["messages"]
        self.assertIn("unless the user requested otherwise", messages[0]["content"])
        self.assertIn('HELLO!', messages[1]["content"])
        self.assertEqual(messages[1]["images"], [b"image"])
        self.assertIn("HEL0", review)

    def test_chat_hands_draw_request_to_image_worker(self):
        events = []
        with patch("web.image_generation.generate_image", return_value="I made this image.") as generate:
            answer = run_chat("/draw the boat", [], None, "bf_emma", False, events.append)
        self.assertEqual(answer, "I made this image.")
        generate.assert_called_once()
        self.assertEqual(generate.call_args.args[0], "the boat")

    def test_chat_hands_natural_draw_request_to_image_worker(self):
        with (patch("web.image_generation.generate_image", return_value="I made this image.") as generate,
              patch("web.chat.ollama.chat") as chat):
            answer = run_chat("Can you have Flux draw a red fox?", [], None,
                              "bf_emma", False, lambda _event: None)
        self.assertEqual(answer, "I made this image.")
        self.assertEqual(generate.call_args.args[0], "a red fox?")
        chat.assert_not_called()

    def test_chat_hands_gemmas_draw_command_to_image_worker(self):
        chunks = [
            {"message": {"content": "I'll make that.\n/dr"}},
            {"message": {"content": "aw a fox under the moon"}},
        ]
        events = []
        with (patch("web.chat.ollama.chat", return_value=iter(chunks)),
              patch("web.image_generation.generate_image", return_value="Image ready.") as generate):
            answer = run_chat("Tell me your plan for our story", [], None,
                              "bf_emma", False, events.append)
        self.assertIn("Image ready.", answer)
        generate.assert_called_once()
        self.assertEqual(generate.call_args.args[0], "a fox under the moon")
        self.assertEqual(''.join(event['text'] for event in events if event['type'] == 'token'),
                         "I'll make that.\n/draw a fox under the moon")

    def test_image_route_rejects_bad_ids_and_serves_png(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(images, "IMAGES", Path(folder)):
            identifier = "a" * 32
            (Path(folder) / f"{identifier}.png").write_bytes(b"\x89PNG\r\n\x1a\n")
            client = app.test_client()
            response = client.get(f"/api/flux/images/{identifier}")
            self.assertEqual(response.status_code, 200)
            response.close()
            self.assertEqual(client.get("/api/flux/images/../../README.md").status_code, 404)
            self.assertEqual(client.get("/api/flux/images/" + "b" * 32).status_code, 404)

    def test_open_flux_files_opens_its_workfolder(self):
        with patch("web.routes_files.subprocess.run", return_value=SimpleNamespace(returncode=0)) as opener:
            response = app.test_client().post("/api/flux/open", json={})
        self.assertEqual(response.status_code, 200)
        opener.assert_called_once_with(["open", str(images.ROOT)], capture_output=True, text=True)


if __name__ == "__main__":
    unittest.main()
