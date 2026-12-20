"""Speech boundaries and Markdown cleanup for streamed answers."""

import unittest
from unittest.mock import patch

import assistant
from web import chat as web_chat
from voice.speech_text import complete_sentences, prepare_for_speech


class SpeechTextTest(unittest.TestCase):
    def test_waits_for_sentence_end_across_tokens(self):
        spoken, pending = complete_sentences("This is a longer thought without a full stop")
        self.assertEqual(spoken, [])
        spoken, pending = complete_sentences(pending + ". Next thought")
        self.assertEqual(spoken, ["This is a longer thought without a full stop."])
        self.assertEqual(pending, " Next thought")

    def test_long_sentence_is_not_cut_mid_thought(self):
        text = "This sentence keeps going " * 12
        spoken, pending = complete_sentences(text)
        self.assertEqual(spoken, [])
        self.assertEqual(pending, text)

    def test_abbreviations_and_markdown(self):
        spoken, _ = complete_sentences("Dr. Smith said **hello.** Then left. ")
        self.assertEqual(spoken, ["Dr. Smith said **hello.**", "Then left."])
        self.assertEqual(prepare_for_speech("**Hello** [world](https://example.com)!"),
                         "Hello world!")

    def test_source_links_stay_out_of_speech(self):
        self.assertEqual(prepare_for_speech("The release is available. [Source](https://example.com/release)"),
                         "The release is available.")
        self.assertEqual(prepare_for_speech("See https://example.com/release for details."),
                         "See for details.")

    def test_pdf_figure_arrow_sequence_speaks_without_latex(self):
        text = ("The sequence follows: 1. Review $\\rightarrow$ 2. Identify "
                "$\\rightarrow$ 3. Create.")
        spoken, tail = complete_sentences(text + " ")
        self.assertEqual(spoken, [text])
        self.assertEqual(tail, " ")
        self.assertEqual(prepare_for_speech(spoken[0]),
                         "The sequence follows: 1. Review then 2. Identify then 3. Create.")

    def test_stream_preserves_markdown_but_speaks_clean_sentences(self):
        tokens = ["**Hello", " there.** ", "This is a long", " second sentence. "]
        chunks = ({"message": {"content": token}} for token in tokens)
        with patch("assistant.ollama.chat", return_value=chunks), patch("voice.speaker.acquire_voice") as factory:
            answer = assistant.stream_reply([{"role": "user", "content": "Hi"}])
        self.assertEqual(answer, "".join(tokens))
        self.assertEqual([call.args[0] for call in factory.return_value.speak.call_args_list],
                         ["Hello there.", "This is a long second sentence."])

    def test_browser_speaks_first_sentence_before_generation_finishes(self):
        order = []
        class Speech:
            enabled = True
            def add(self, text):
                order.append(("speech", text))

        def chunks():
            order.append(("generate", "first"))
            yield {"message": {"content": "First sentence. "}}
            order.append(("generate", "second"))
            yield {"message": {"content": "Second sentence."}}
        with patch("web.chat.ollama.chat", return_value=chunks()):
            answer = web_chat._reply([{"role": "user", "content": "Hello"}],
                                     lambda event: order.append(("token", event["text"])), Speech())
        self.assertEqual(answer, "First sentence. Second sentence.")
        self.assertEqual([kind for kind, _ in order],
                         ["generate", "token", "speech", "generate", "token", "speech"])


if __name__ == "__main__":
    unittest.main()
