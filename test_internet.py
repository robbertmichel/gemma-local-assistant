"""Checks for Gemma's optional web access and ad filtering."""

import unittest
from unittest.mock import patch

from browser_agent.pihole_filter import is_blocked, load_domains
from web.chat import run_chat
from web.internet import browse_decision, pick_source, rank_sources, search_pages


class InternetTests(unittest.TestCase):
    def test_current_pope_lookup_uses_vatican(self):
        question = "who is the current pope?"
        with patch("web.internet.ollama.chat") as classify:
            kind, query = browse_decision(question)
        classify.assert_not_called()
        sources = rank_sources(search_pages(query, kind, question), question, query)
        self.assertEqual(kind, "WEB")
        self.assertEqual(sources[0]["url"], "https://www.vatican.va/content/vatican/en.html")

    def test_empty_news_feed_retries_web(self):
        source = {"title": "Public announcement", "url": "https://example.com/announcement"}
        with (patch("web.internet._search_google", return_value=[]),
              patch("web.internet._search_bing", side_effect=[[], [source]]) as bing):
            self.assertEqual(search_pages("announcement", "NEWS"), [source])
        self.assertEqual([call.args[1] for call in bing.call_args_list], ["NEWS", "WEB"])

    def test_repository_model_question_reads_readme_without_search(self):
        question = "Hi gemma, what models are used in https://github.com/example/project"
        for prompt in (question, "/browse https://github.com/example/project What models does the README list?"):
            events = []
            with (patch("web.internet.read_github_readme", return_value="Gemma handles chat.") as read,
                  patch("web.internet.search_pages") as search,
                  patch("web.chat._reply", return_value="Gemma handles chat.") as reply):
                run_chat(prompt, [], None, "bf_emma", False, events.append, allow_web=True)
            read.assert_called_once_with("example", "project")
            search.assert_not_called()
            self.assertIn("Gemma handles chat.", reply.call_args.args[0][-1]["content"])
            self.assertEqual(events[1]["url"], "https://github.com/example/project#readme")

    def test_slovak_word_lookup_uses_dictionary(self):
        question = "look up the Slovak🇸🇰  word for pasta"
        with patch("web.internet.ollama.chat") as classify, patch("web.internet._search_bing") as bing:
            kind, query = browse_decision(question)
            results = rank_sources(search_pages(query, kind, question), question, query)
        self.assertEqual(query, "English to Slovak dictionary translation for pasta")
        self.assertEqual(results[0]["url"], "https://glosbe.com/en/sk/pasta")
        classify.assert_not_called()
        bing.assert_not_called()

    def test_generic_trivia_skips_web_routing(self):
        with patch("web.internet.ollama.chat") as classify:
            self.assertIsNone(browse_decision("Give me a quick, geeky fact I might not know."))
            classify.assert_not_called()

    def test_online_followup_uses_recent_context(self):
        history = [{"role": "user", "content": "What is the common Slovak word for pasta?"}]
        response = {"message": {"content": "WEB: pasta in Slovak"}}
        with patch("web.internet.ollama.chat", return_value=response) as classify:
            self.assertEqual(
                browse_decision("look it up online, and no it is not", history),
                ("WEB", "pasta in Slovak"),
            )
        messages = classify.call_args.kwargs["messages"]
        self.assertIn("explicitly requested", messages[0]["content"])
        self.assertEqual(messages[1], history[0])

    def test_failed_explicit_lookup_routing_requests_clarification(self):
        with patch("web.internet.ollama.chat", return_value={"message": {"content": "LOCAL"}}):
            with self.assertRaisesRegex(ValueError, "What would you like me to look up"):
                browse_decision("look it up online")
            with self.assertRaisesRegex(ValueError, "What would you like me to look up"):
                browse_decision("please check again")

    def test_release_decision_removes_generic_search_words(self):
        response = {"message": {"content": "NEWS: Open WebUI release"}}
        with patch("web.internet.ollama.chat", return_value=response):
            self.assertEqual(browse_decision("Latest Open WebUI release?"),
                             ("WEB", "Open WebUI"))

    def test_pihole_domains_cover_subdomains_without_blocking_sources(self):
        domains = load_domains()
        self.assertTrue(is_blocked("sub.doubleclick.net", domains))
        self.assertFalse(is_blocked("github.com", domains))

    def test_release_question_prefers_repository_release_page(self):
        results = [
            {"title": "Open WebUI - GitHub", "url": "https://github.com/open-webui"},
            {"title": "GitHub - open-webui/open-webui", "url": "https://github.com/open-webui/open-webui"},
        ]
        source = pick_source(results, "Latest Open WebUI release?", "Open WebUI")
        self.assertEqual(source["url"], "https://github.com/open-webui/open-webui/releases/latest")

    def test_github_fallback_rejects_similar_repository_name(self):
        results = [
            {"title": "vanets-iitj/vanets-iitj.github.io",
             "url": "https://github.com/vanets-iitj/vanets-iitj.github.io/releases/latest",
             "provider": "GitHub fallback"},
            {"title": "ItzCrazyKns/Vane",
             "url": "https://github.com/ItzCrazyKns/Vane/releases/latest",
             "provider": "GitHub fallback"},
        ]
        self.assertEqual(rank_sources(results, "Latest Vane release?", "Vane GitHub")[0]["title"],
                         "ItzCrazyKns/Vane")

    def test_explicit_repository_bypasses_search(self):
        with patch("web.internet.ollama.chat") as classify:
            self.assertEqual(
                browse_decision("Search the web for the latest release of https://github.com/jqlang/jq"),
                ("WEB", "jq"),
            )
            classify.assert_not_called()
        with patch("web.internet._search_bing") as search:
            found = search_pages("Vane", "WEB", "Latest release of https://github.com/ItzCrazyKns/Vane?")
        self.assertEqual(found[0]["url"],
                         "https://github.com/ItzCrazyKns/Vane/releases/latest")
        search.assert_not_called()

    def test_general_search_prefers_relevant_google_links(self):
        source = {"title": "Open WebUI", "url": "https://example.com/open-webui", "provider": "Google"}
        with (patch("web.internet._search_google", return_value=[source]),
              patch("web.internet._search_bing") as bing):
            self.assertEqual(search_pages("Open WebUI", "WEB"), [source])
        bing.assert_not_called()

    def test_irrelevant_google_results_fall_back_to_bing(self):
        source = {"title": "Other project", "url": "https://example.com/other", "provider": "Google"}
        with (patch("web.internet._search_google", return_value=[source]),
              patch("web.internet._search_bing", return_value=[{"provider": "Bing fallback"}]) as search):
            self.assertEqual(search_pages("Open WebUI", "WEB")[0]["provider"], "Bing fallback")
        self.assertEqual(search.call_args.args[:2], ("Open WebUI", "WEB"))

    def test_release_question_uses_github(self):
        with (patch("web.internet._search_github_releases", return_value=[
                  {"title": "repo", "url": "https://github.com/example/repo/releases/latest",
                   "provider": "GitHub fallback"}
              ]),
              patch("web.internet._search_bing") as generic,
              patch("web.internet.load_domains", return_value=set())):
            found = search_pages("example", "WEB", "Latest example release?")
        self.assertEqual(found[0]["provider"], "GitHub fallback")
        generic.assert_not_called()

    def test_source_question_uses_previous_answer_links_without_searching(self):
        source = {"url": "https://example.com/dictionary", "title": "Dictionary"}
        for saved_sources in ([], [source]):
            events = []
            history = [{"role": "assistant", "content": "Previous answer", "sources": saved_sources}]
            with patch("web.internet.browse_decision") as browse:
                answer = run_chat("do you have a source for that?", history, None, "bf_emma",
                                  False, events.append, allow_web=True)
            browse.assert_not_called()
            self.assertEqual([event["url"] for event in events if event["type"] == "source"],
                             [link["url"] for link in saved_sources])
            self.assertIn("Here are the sources" if saved_sources else "don’t have a web source", answer)

    def test_how_do_you_know_does_not_invent_provenance(self):
        history = [
            {"role": "assistant", "content": "I checked that the translation is pasta."},
            {"role": "user", "content": "where did you find that?"},
            {"role": "assistant", "content": "I don’t have a web source to cite."},
        ]
        with patch("web.chat._reply") as reply:
            answer = run_chat("so how do you know?", history, None, "bf_emma",
                              False, lambda _event: None, allow_web=True)
        reply.assert_not_called()
        self.assertIn("I can’t say I verified it online", answer)

    def test_local_mode_rejects_explicit_browse(self):
        with self.assertRaisesRegex(ValueError, "Enable Internet access"):
            run_chat("/browse https://example.com Read this", [], None,
                     "bf_emma", False, lambda _event: None, allow_web=False)

    def test_capability_prompt_matches_switch_state(self):
        captured = []

        def fake_reply(messages, _emit, _speech, _cancelled):
            captured.append(messages[0]["content"])
            return "ok"

        with (patch("web.internet.browse_decision", return_value=None),
              patch("web.chat._reply", side_effect=fake_reply)):
            for enabled in (True, False):
                run_chat("Can you browse?", [], None, "bf_emma", False,
                         lambda _event: None, allow_web=enabled)
        self.assertIn("switch is ON", captured[0])
        self.assertIn("switch is OFF", captured[1])

    def test_auto_browse_emits_source_and_uses_verified_result(self):
        events = []

        def fake_reply(messages, emit, _speech, _cancelled):
            self.assertIn("Verified fact", messages[-1]["content"])
            emit({"type": "token", "text": "Verified fact"})
            return "Verified fact"

        with (patch("web.internet.browse_decision", return_value=("WEB", "Open WebUI")),
              patch("web.internet.search_pages", return_value=[
                  {"title": "Open WebUI", "url": "https://github.com/open-webui/open-webui"}
              ]),
              patch("browser_agent.bridge.browse", return_value={
                  "url": "https://github.com/open-webui/open-webui/releases",
                  "answer": "Verified fact", "evidence": ["Release page"]
              }),
              patch("web.chat._reply", side_effect=fake_reply)):
            answer = run_chat("Latest Open WebUI release?", [], None, "bf_emma",
                              False, events.append, allow_web=True)
        self.assertEqual(answer, "Verified fact")
        self.assertEqual([event["type"] for event in events],
                         ["status", "status", "source", "token"])
        self.assertEqual(events[2]["url"],
                         "https://github.com/open-webui/open-webui/releases")

    def test_auto_browse_links_top_three_without_feeding_links_to_reply(self):
        results = [{"title": f"Vane source {i}", "url": f"https://example.com/vane/{i}"}
                   for i in range(4)]
        events = []
        with (patch("web.internet.browse_decision", return_value=("WEB", "Vane")),
              patch("web.internet.search_pages", return_value=results),
              patch("browser_agent.bridge.browse", side_effect=lambda url, task: {
                  "url": url, "answer": "Verified fact", "evidence": [],
              }),
              patch("web.chat._reply", return_value="Verified fact") as reply):
            run_chat("What is Vane?", [], None, "bf_emma", False, events.append, allow_web=True)
        self.assertEqual([event["url"] for event in events if event["type"] == "source"],
                         [source["url"] for source in results[:3]])
        self.assertNotIn("https://example.com", reply.call_args.args[0][-1]["content"])

    def test_auto_browse_tries_second_source_after_failure(self):
        events = []
        results = [
            {"title": "Vane - wrong page", "url": "https://example.com/vane"},
            {"title": "Vane project", "url": "https://github.com/ItzCrazyKns/Vane"},
        ]
        with (patch("web.internet.browse_decision", return_value=("WEB", "Vane")),
              patch("web.internet.search_pages", return_value=results),
              patch("browser_agent.bridge.browse", side_effect=[RuntimeError("bad page"),
                    {"url": "https://github.com/ItzCrazyKns/Vane", "answer": "Verified fact",
                     "evidence": ["Project page"]}]),
              patch("web.chat._reply", return_value="Verified fact") as reply):
            run_chat("What is Vane?", [], None, "bf_emma", False,
                     events.append, allow_web=True)
        self.assertIn("[1] Answer: Verified fact", reply.call_args.args[0][-1]["content"])
        self.assertEqual(len([event for event in events if event["type"] == "source"]), 1)


if __name__ == "__main__":
    unittest.main()
