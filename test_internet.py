"""Checks for Gemma's optional web access and ad filtering."""

import unittest
from types import SimpleNamespace
from unittest.mock import patch

from browser_agent.pihole_filter import is_blocked, load_domains
from web.chat import run_chat
from web.internet import browse_decision, pick_source, rank_sources, search_pages


class InternetTests(unittest.TestCase):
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
        with patch("web.internet.subprocess.run") as search:
            found = search_pages("Vane", "WEB", "Latest release of https://github.com/ItzCrazyKns/Vane?")
        self.assertEqual(found[0]["url"],
                         "https://github.com/ItzCrazyKns/Vane/releases/latest")
        search.assert_not_called()

    def test_qwant_is_first_and_fallback_is_used_on_failure(self):
        with (patch("web.internet.subprocess.run", return_value=SimpleNamespace(
                  returncode=1, stdout="")) as attempt,
              patch("web.internet.ensure_server"),
              patch("web.internet._search_bing", return_value=[{"provider": "Bing fallback"}]),
              patch("web.internet.load_domains", return_value=set())):
            self.assertEqual(search_pages("Open WebUI", "WEB")[0]["provider"],
                             "Bing fallback")
        self.assertIn("browser_agent.search_qwant", attempt.call_args.args[0])

    def test_release_question_uses_github_when_qwant_fails(self):
        with (patch("web.internet.subprocess.run", return_value=SimpleNamespace(
                  returncode=1, stdout="")),
              patch("web.internet.ensure_server"),
              patch("web.internet._search_github_releases", return_value=[
                  {"title": "repo", "url": "https://github.com/example/repo/releases/latest",
                   "provider": "GitHub fallback"}
              ]),
              patch("web.internet._search_bing") as generic,
              patch("web.internet.load_domains", return_value=set())):
            found = search_pages("example", "WEB", "Latest example release?")
        self.assertEqual(found[0]["provider"], "GitHub fallback")
        generic.assert_not_called()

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
        self.assertIn("[1] Vane project", reply.call_args.args[0][-1]["content"])
        self.assertEqual(len([event for event in events if event["type"] == "source"]), 1)


if __name__ == "__main__":
    unittest.main()
