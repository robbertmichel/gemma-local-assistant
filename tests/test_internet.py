"""Checks for Gemma's optional web access and ad filtering."""

from io import BytesIO
from threading import Event
import unittest
from unittest.mock import patch

from browser_agent.pihole_filter import is_blocked, load_domains
from web.chat import run_chat
from web.internet import _search_duckduckgo, browse_decision, pick_source, rank_sources, search_pages


class InternetTests(unittest.TestCase):
    def test_search_retries_accepts_cancellation_event(self):
        from web.internet import search_with_retries

        cancelled = Event()
        source = {"title": "Aragorn", "url": "https://example.com/aragorn"}
        with patch("web.internet.search_pages", return_value=[source]) as search:
            self.assertEqual(search_with_retries("Aragorn", "WEB", "Aragorn",
                                                 lambda event: None, cancelled), [source])
            cancelled.set()
            self.assertEqual(search_with_retries("Aragorn", "WEB", "Aragorn",
                                                 lambda event: None, cancelled), [])
            search.assert_called_once()

    def setUp(self):
        # Provider-ranking cases override these mocks explicitly when relevant.
        # An unrelated fallback must never open Chrome during a unit test.
        for name in ("_search_duckduckgo", "_search_google"):
            patcher = patch("web.internet."+name, return_value=[])
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_duckduckgo_precedes_google_when_relevant(self):
        source = {"title": "Open WebUI", "url": "https://example.com/open-webui",
                  "provider": "DuckDuckGo"}
        with (patch("web.internet._search_duckduckgo", return_value=[source]) as duckduckgo,
              patch("web.internet._search_google") as google):
            self.assertEqual(search_pages("Open WebUI", "WEB"), [source])
        duckduckgo.assert_called_once()
        google.assert_not_called()

    def test_duckduckgo_lite_unwraps_only_organic_https_links(self):
        page = (b'<a class="result-link" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.com%2Fanswer">'
                b'Genghis Khan answer</a><a href="https://example.com/ad">Sponsored result</a>')
        with patch("web.internet.urlopen", return_value=BytesIO(page)):
            found = _search_duckduckgo("Genghis Khan", set())
        self.assertEqual(found, [{"title": "Genghis Khan answer",
                                  "url": "https://example.com/answer", "provider": "DuckDuckGo"}])

    def test_current_pope_lookup_uses_vatican(self):
        question = "who is the current pope?"
        with patch("web.internet.ollama.chat") as classify:
            kind, query = browse_decision(question)
        classify.assert_not_called()
        sources = rank_sources(search_pages(query, kind, question), question, query)
        self.assertEqual(kind, "WEB")
        self.assertEqual(sources[0]["url"], "https://www.vatican.va/content/vatican/en.html")

    def test_pope_runner_up_question_ignores_film_context(self):
        history = [{"role": "assistant", "content": "In the film Conclave, Benítez becomes Innocent XIV."}]
        with patch("web.internet.ollama.chat") as classify:
            for question in ("who was the runner up for pope?",
                             "at the last conclave, who was the runner up for pope",
                             "who was the runner up for pope? the most recent one",
                             "In the real 2025 papal conclave, was there an officially confirmed runner-up? "
                             "If not, who was reported as a leading contender? Please check sources and "
                             "ignore the film Conclave."):
                self.assertEqual(
                    browse_decision(question, history),
                    ("WEB", "2025 papal conclave runner up cardinal votes"),
                )
        classify.assert_not_called()
        results = [
            {"title": "Conclave movie: Innocent XIV", "url": "https://example.com/conclave-movie-2025"},
            {"title": "2025 papal conclave: Parolin vote reports",
             "url": "https://example.com/2025-conclave-parolin"},
        ]
        self.assertEqual(rank_sources(results, question, "2025 papal conclave runner up cardinal votes"),
                         [results[1]])

    def test_conclave_search_adds_reported_contender_results(self):
        question = "In the real 2025 papal conclave, who was the runner-up?"
        source = {"title": "2025 conclave: Parolin a leading contender",
                  "url": "https://example.com/2025-conclave-parolin", "provider": "DuckDuckGo"}
        with (patch("web.internet._search_duckduckgo", return_value=[source]) as search,
              patch("web.internet._search_google") as google):
            self.assertEqual(search_pages("2025 papal conclave runner up cardinal votes",
                                          "WEB", question), [source])
        self.assertIn("Parolin leading contender", search.call_args.args[0])
        google.assert_not_called()

    def test_news_always_combines_news_and_web_sources(self):
        news = {"title": "Public announcement", "url": "https://example.com/news"}
        web = {"title": "Official announcement", "url": "https://example.com/announcement"}
        for news_results, expected in (([news], [news, web]), ([], [web]),
                                       (OSError("News unavailable"), [web])):
            with (self.subTest(news_results=news_results),
                  patch("web.internet._search_duckduckgo", return_value=[web]) as duckduckgo,
                  patch("web.internet._search_google", return_value=[]) as google,
                  patch("web.internet._search_bing", side_effect=[news_results])):
                results = search_pages("announcement", "NEWS")
                self.assertEqual([source["url"] for source in results],
                                 [source["url"] for source in expected])
                self.assertEqual([source["news_search_mode"] for source in results],
                                 ["NEWS", "WEB"] if news_results == [news] else ["WEB"])
                self.assertEqual(google.call_args.args[1], "NEWS")
                duckduckgo.assert_called_once()

    def test_news_sources_rank_before_web_and_prefer_reuters_and_ground_news(self):
        results = [
            {"title": "Announcement", "url": "https://www.reuters.com/web",
             "news_search_mode": "WEB"},
            {"title": "Announcement", "url": "https://example.com/news",
             "news_search_mode": "NEWS"},
            {"title": "Announcement", "url": "https://ground.news/news",
             "news_search_mode": "NEWS"},
            {"title": "Announcement", "url": "https://www.reuters.com/news",
             "news_search_mode": "NEWS"},
        ]
        ranked = rank_sources(results, "Find the announcement", "announcement")
        self.assertEqual(ranked, [results[2], results[3], results[1], results[0]])

    def test_repository_model_question_reads_readme_without_search(self):
        question = "Hi gemma, what models are used in https://github.com/example/project"
        events = []
        with (patch("web.internet.read_github_readme", return_value="Gemma handles chat.") as read,
              patch("web.internet.search_pages") as search,
              patch("web.chat._reply", return_value="Gemma handles chat.") as reply):
            run_chat(question, [], None, "bf_emma", False, events.append, allow_web=True)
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
              patch("web.internet._search_bing", return_value=[{
                  "title": "Open WebUI", "url": "https://example.com/open-webui", "provider": "Bing fallback"}]) as search):
            self.assertEqual(search_pages("Open WebUI", "WEB")[0]["provider"], "Bing fallback")
        self.assertEqual(search.call_args.args[:2], ("Open WebUI", "WEB"))

    def test_irrelevant_search_feeds_fall_back_to_wikipedia_for_factual_question(self):
        article = {"title": "Wives of Genghis Khan",
                   "url": "https://en.wikipedia.org/wiki/Wives_of_Genghis_Khan",
                   "provider": "Wikipedia fallback"}
        query = "who was Genghis Khan's second wife"
        with (patch("web.internet._search_google", return_value=[]),
              patch("web.internet._search_bing", return_value=[{
                  "title": "Outlook help", "url": "https://example.com/outlook",
                  "provider": "Bing fallback"}]),
              patch("web.internet._search_wikipedia", return_value=[article]) as wikipedia):
            found = search_pages(query, "WEB", "who was genghis khan 2nd wife")
            self.assertEqual(rank_sources(found, "who was genghis khan 2nd wife",
                                          query), [{**article, "loose_match": "true"}])
        wikipedia.assert_called_once_with(query)

    def test_wikipedia_fallback_stops_after_verified_source(self):
        sources = [
            {"title": "Wives of Genghis Khan", "url": "https://en.wikipedia.org/wiki/Wives_of_Genghis_Khan",
             "provider": "Wikipedia fallback"},
            {"title": "Kublai Khan", "url": "https://en.wikipedia.org/wiki/Kublai_Khan",
             "provider": "Wikipedia fallback", "snippet": "Kublai was a grandson of Genghis Khan; his mother was a wife of Tolui, and he was a second son."},
        ]
        with (patch("web.internet.browse_decision", return_value=("WEB", "Genghis Khan second wife")),
              patch("web.internet.search_pages", return_value=sources),
              patch("browser_agent.bridge.browse", return_value={
                  "url": sources[0]["url"], "answer": "Yesugen was second-ranking khatun.",
                  "evidence": ["second-ranking khatun"]}) as browse,
              patch("web.chat._reply") as rewrite):
            answer = run_chat("Who was Genghis Khan's second wife?", [], None, "bf_emma", False,
                              lambda _event: None, allow_web=True)
            self.assertIn("Yesugen was second-ranking khatun.", answer)
            rewrite.assert_not_called()
        browse.assert_called_once()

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

    def test_auto_browse_keeps_source_links_with_findings(self):
        results = [{"title": f"Vane source {i}", "url": f"https://example.com/vane/{i}"}
                   for i in range(4)]
        events = []
        with (patch("web.internet.browse_decision", return_value=("WEB", "Vane")),
              patch("web.internet.search_pages", return_value=results),
              patch("browser_agent.bridge.browse", side_effect=lambda url, task, *, cancelled=None: {
                  "url": url, "answer": "Verified fact", "evidence": [],
              }),
              patch("web.chat._reply", return_value="Verified fact") as reply):
            run_chat("What is Vane?", [], None, "bf_emma", False, events.append, allow_web=True)
        self.assertEqual([event["url"] for event in events if event["type"] == "source"],
                         [source["url"] for source in results[:3]])
        self.assertIn("https://example.com/vane/0", reply.call_args.args[0][-1]["content"])
        self.assertIn("Publication date: not verified", reply.call_args.args[0][-1]["content"])

    def test_browser_finding_preserves_date_and_uncertainty(self):
        from web.chat import _source_finding

        finding = _source_finding({
            "url": "https://example.com/report", "title": "Conclave report",
            "source_date": "2025-05-09", "answer": "Parolin was a contender.",
            "evidence": ["Parolin entered as a favourite"],
            "uncertainty": "Ballot totals were not published.",
        }, 1)
        self.assertIn("Publication date: 2025-05-09", finding)
        self.assertIn("Uncertainty: Ballot totals were not published.", finding)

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
        self.assertIn("[1] Opened source: https://github.com/ItzCrazyKns/Vane",
                      reply.call_args.args[0][-1]["content"])
        self.assertIn("Reported finding: Verified fact", reply.call_args.args[0][-1]["content"])
        self.assertEqual(len([event for event in events if event["type"] == "source"]), 1)
        self.assertTrue(any("Could not read example.com" in event.get("text", "")
                            for event in events))

    def test_auto_browse_rejects_page_without_answer(self):
        results = [
            {"title": "Conclave blocked article", "url": "https://example.com/blocked"},
            {"title": "Conclave readable article", "url": "https://example.org/report"},
        ]
        events = []
        with (patch("web.internet.browse_decision", return_value=("WEB", "conclave")),
              patch("web.internet.search_pages", return_value=results),
              patch("browser_agent.bridge.browse", side_effect=[
                  {"url": results[0]["url"], "answer": "The provided text does not contain information regarding contenders.", "evidence": []},
                  {"url": results[1]["url"], "answer": "Parolin was a contender.", "evidence": ["Parolin"]},
              ]), patch("web.chat._reply", return_value="Parolin was a contender.") as reply):
            run_chat("Find conclave contenders", [], None, "bf_emma", False,
                     events.append, allow_web=True)
        self.assertEqual([event["url"] for event in events if event["type"] == "source"],
                         [results[1]["url"]])
        self.assertNotIn(results[0]["url"], reply.call_args.args[0][-1]["content"])

    def test_auto_browse_reports_failed_pages_without_exposing_raw_error(self):
        events = []
        with (patch("web.internet.browse_decision", return_value=("WEB", "Vane")),
              patch("web.internet.search_pages", return_value=[
                  {"title": "Vane", "url": "https://example.com/vane"}]),
              patch("browser_agent.bridge.browse", side_effect=RuntimeError(
                  "Unterminated string containing private page text"))):
            answer = run_chat("Find Vane online", [], None, "bf_emma", False,
                              events.append, allow_web=True)
            self.assertIn("couldn't read enough reliable information", answer)
        self.assertNotIn("private page text", str(events))

    def test_auto_browse_reports_search_stage_failure(self):
        with (patch("web.internet.browse_decision", return_value=("WEB", "Vane")),
              patch("web.internet.search_pages", side_effect=RuntimeError("search service failed")) as search):
            answer = run_chat("Find Vane online", [], None, "bf_emma", False,
                              lambda _event: None, allow_web=True)
            self.assertIn("can't verify this online", answer)
            self.assertGreater(search.call_count, 1)

    def test_explicit_browse_reports_page_stage_failure(self):
        with patch("browser_agent.bridge.browse", side_effect=RuntimeError("RPC client is closed")):
            with self.assertRaisesRegex(RuntimeError, "Web lookup failed while reading example.com: the browser session closed"):
                run_chat("/browse https://example.com What does it say?", [], None,
                         "bf_emma", False, lambda _event: None, allow_web=True)


if __name__ == "__main__":
    unittest.main()
