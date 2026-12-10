"""Local document indexing, page citations, and safe source serving."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from web import document_search as search
from web.document_search_mcp_client import _source, wants_document_search
from web.app import app


class DocumentSearchMCPTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.folder = root / "Gemma Files"
        self.folder.mkdir()
        self.db = root / "index.sqlite"
        for module, attribute, value in ((search, "FOLDER", self.folder), (search, "DB", self.db)):
            patcher = patch.object(module, attribute, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_page_marker_and_incremental_update(self):
        source = self.folder / "chapter.md"
        source.write_text("# Chapter\n[Page 7]\nInteroperability connects systems.\n[Page 8]\nMetadata records meaning.\n")
        first = search.refresh_index()
        self.assertEqual(first["updated"], 1)
        self.assertEqual(search.refresh_index()["updated"], 0)
        found = search.search_documents("interoperability")
        self.assertEqual(found[0]["page"], 7)
        self.assertEqual(found[0]["file"], "chapter.md")
        source.write_text("[Page 9]\nData lineage records origins.\n")
        self.assertEqual(search.refresh_index()["updated"], 1)
        self.assertFalse(search.search_documents("interoperability"))
        self.assertEqual(search.search_documents("lineage")[0]["page"], 9)

    def test_source_links_and_intent(self):
        row = {"file": "chapter.md", "page": 7, "location": "Page 7"}
        self.assertEqual(_source(row)["url"], "/api/document-source/chapter.md")
        self.assertTrue(wants_document_search("/find metadata"))
        self.assertTrue(wants_document_search("search my files for lineage"))
        self.assertFalse(wants_document_search("What is metadata?"))

    def test_source_endpoint_restricts_paths(self):
        (self.folder / "chapter.md").write_text("hello")
        with patch("web.routes_files.FOLDER", self.folder):
            client = app.test_client()
            response = client.get("/api/document-source/chapter.md")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.mimetype, "text/plain")
            response.close()
            self.assertEqual(client.get("/api/document-source/../README.md").status_code, 404)


if __name__ == "__main__":
    unittest.main()
