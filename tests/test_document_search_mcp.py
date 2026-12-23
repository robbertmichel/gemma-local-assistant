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


    def test_scanner_prunes_hidden_and_symlink_paths_without_indexing_them(self):
        (self.folder/"visible.md").write_text("visible interoperability")
        nested = self.folder/"nested"
        nested.mkdir()
        (nested/"údaje.MD").write_text("nested metadata")
        hidden = self.folder/".cache"
        hidden.mkdir()
        (hidden/"secret.txt").write_text("never index")
        outside = self.folder.parent/"outside"
        outside.mkdir()
        (outside/"secret.md").write_text("never index")
        (self.folder/"linked.md").symlink_to(outside/"secret.md")
        (self.folder/"linked-dir").symlink_to(outside, target_is_directory=True)
        (self.folder/"empty.txt").write_text("")
        (self.folder/"unsupported.jpg").write_text("not a document")
        (self.folder/"oversized.txt").write_text("x"*51)
        real_scan = search.os.scandir
        def guarded_scan(path):
            self.assertNotEqual(Path(path), hidden)
            self.assertNotEqual(Path(path), self.folder/"linked-dir")
            return real_scan(path)
        with patch.object(search.os, "scandir", side_effect=guarded_scan), \
             patch.object(search, "MAX_BYTES", 50):
            self.assertEqual(set(search._files()), {"visible.md", "nested/údaje.MD"})

    def test_deleted_document_is_removed_from_index(self):
        source = self.folder/"delete.md"
        source.write_text("interoperability")
        search.refresh_index()
        source.unlink()
        self.assertEqual(search.refresh_index()["files"], 0)
        self.assertEqual(search.search_documents("interoperability"), [])

    def test_scan_failure_preserves_existing_index(self):
        (self.folder/"keep.md").write_text("interoperability")
        search.refresh_index()
        with patch.object(search.os, "scandir", side_effect=PermissionError("unreadable")):
            with self.assertRaises(PermissionError):
                search.refresh_index()
        self.assertEqual(search.search_documents("interoperability")[0]["file"], "keep.md")

    def test_equal_size_and_timestamp_changes_never_reuse_old_passages(self):
        import os
        source = self.folder/'facts.md'
        source.write_text('[Page 7]\nNora paid 17 euros.\n')
        original = search.search_documents('Nora euros')[0]
        before = source.stat()
        source.write_text('[Page 7]\nNora paid 70 euros.\n')
        os.utime(source, ns=(before.st_atime_ns, before.st_mtime_ns))
        updated = search.search_documents('Nora euros')[0]
        self.assertIn('70 euros', updated['excerpt'])
        self.assertNotEqual(updated['source_id'], original['source_id'])
        self.assertEqual(len(updated['source_sha256']), 64)
        self.assertEqual(updated['page'], 7)


    def test_links_keep_actual_markdown_source_and_bind_its_version(self):
        import hashlib
        source = self.folder/'chapter.md'
        source.write_text('Source: other.pdf\n[Page 7]\nNora paid 17 euros.')
        (self.folder/'other.pdf').write_bytes(b'Not the cited source')
        digest = hashlib.sha256(source.read_bytes()).hexdigest()
        with patch('web.document_search_mcp_client.FOLDER', self.folder):
            result = _source({'file': 'chapter.md', 'page': 7, 'location': 'Page 7', 'source_sha256': digest})
        self.assertEqual(result['url'], '/api/document-source/chapter.md?sha256='+digest)

    def test_versioned_source_refuses_stale_invalid_and_ambiguous_hashes(self):
        from web.document_evidence import copy_digest
        source = self.folder/'facts.md'; source.write_text('Nora paid 17 euros.')
        digest = copy_digest(source)
        with patch('web.routes_files.FOLDER', self.folder):
            client = app.test_client()
            response = client.get('/api/document-source/facts.md?sha256='+digest)
            self.assertEqual(response.status_code, 200)
            self.assertIn(b'17 euros', response.data); response.close()
            self.assertEqual(client.get('/api/document-source/facts.md?sha256=invalid').status_code, 400)
            self.assertEqual(client.get('/api/document-source/facts.md?sha256='+digest+'&sha256='+digest).status_code, 400)
            source.write_text('Nora paid 70 euros.')
            self.assertEqual(client.get('/api/document-source/facts.md?sha256='+digest).status_code, 409)

    def test_download_snapshot_and_ranges_preserve_verified_bytes_and_close(self):
        from web import document_evidence as evidence
        source = self.folder/'large.txt'; source.write_text('A'*20000)
        digest = evidence.copy_digest(source)
        streams, original = [], evidence.snapshot_stream
        def capture(path):
            result = original(path); streams.append(result[0]); return result
        with (patch('web.routes_files.FOLDER', self.folder),
              patch.object(evidence, 'snapshot_stream', side_effect=capture)):
            client = app.test_client()
            response = client.get('/api/document-source/large.txt?sha256='+digest, buffered=False)
            source.write_text('B'*20000)
            self.assertEqual(response.data, b'A'*20000); response.close()
            source.write_text('A'*20000)
            response = client.get('/api/document-source/large.txt?sha256='+digest, headers={'Range': 'bytes=0-4'})
            self.assertEqual(response.status_code, 206)
            self.assertEqual(response.data, b'A'*5); response.close()
        self.assertTrue(all(stream.closed for stream in streams))

    def test_real_stdio_search_preserves_versioned_source_contract(self):
        import asyncio
        import sys
        from mcp import StdioServerParameters
        from web import document_search_mcp_client as client
        (self.folder/'facts.md').write_text('[Page 7]\nNora paid 17 euros.')
        bootstrap = (
            'import sys; from pathlib import Path; '
            'from web import document_search as index; '
            'from web import document_search_mcp_server as server; '
            'index.FOLDER=Path(sys.argv[1]); index.DB=Path(sys.argv[2]); '
            "server.mcp.run(transport='stdio')")
        params = StdioServerParameters(command=sys.executable,
            args=['-c', bootstrap, str(self.folder), str(self.db)], cwd=str(client.ROOT))
        events = []
        with patch.object(client, 'StdioServerParameters', return_value=params), \
             patch.object(client, 'FOLDER', self.folder):
            rows = asyncio.run(client._search('/find Nora euros', events.append))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['page'], 7)
        self.assertIn('17 euros', rows[0]['excerpt'])
        sources = [event for event in events if event['type'] == 'source']
        self.assertEqual(len(sources), 1)
        self.assertTrue(sources[0]['url'].endswith('?sha256='+rows[0]['source_sha256']))

    def test_legacy_index_is_migrated_and_rebuilt_from_current_bytes(self):
        import sqlite3
        (self.folder/'facts.md').write_text('Nora paid 17 euros.')
        info = (self.folder/'facts.md').stat()
        with sqlite3.connect(self.db) as connection:
            connection.execute('CREATE TABLE documents(path TEXT PRIMARY KEY, mtime_ns INTEGER, size INTEGER)')
            connection.execute('INSERT INTO documents VALUES(?,?,?)', ('facts.md', info.st_mtime_ns, info.st_size))
            connection.execute("CREATE VIRTUAL TABLE passages USING fts5(path UNINDEXED, page UNINDEXED, location UNINDEXED, content)")
            connection.execute("INSERT INTO passages VALUES('facts.md',NULL,'Lines 1–1','Nora paid 70 euros.')")
        rows = search.search_documents('Nora euros')
        self.assertIn('17 euros', rows[0]['excerpt'])
        self.assertNotIn('70 euros', rows[0]['excerpt'])
        self.assertEqual(len(rows[0]['source_sha256']), 64)

    def test_changed_source_withholds_model_text_and_speech(self):
        from unittest.mock import Mock
        from web.chat import _reply
        from web.document_search_mcp_client import DocumentMessages
        source = self.folder/'facts.md'; source.write_text('Nora paid 17 euros.')
        rows = search.search_documents('Nora euros')
        with patch('web.document_search_mcp_client.FOLDER', self.folder):
            messages = DocumentMessages([{'role': 'user', 'content': 'Nora euros'}], rows)
        def generate(**kwargs):
            yield {'message': {'content': 'Nora paid 17 euros.'}}
            source.write_text('Nora paid 70 euros.')
        events, speech = [], Mock()
        with patch('web.chat.ollama.chat', side_effect=generate):
            with self.assertRaisesRegex(ValueError, 'changed'):
                _reply(messages, events.append, speech)
        self.assertEqual(events, [])
        speech.add.assert_not_called()
        source.write_text('Nora paid 17 euros.')
        with patch('web.chat.ollama.chat', return_value=iter([{'message': {'content': '17 euros.'}}])):
            self.assertEqual(_reply(messages, events.append, speech), '17 euros.')
        self.assertEqual(events, [{'type': 'token', 'text': '17 euros.'}])
        speech.add.assert_called_once_with('17 euros.')

    def test_snapshot_bounds_privacy_and_cleanup(self):
        from web.document_evidence import snapshot, copy_digest, bind_passage
        source = self.folder/'facts.md'; source.write_bytes(b'1234')
        with snapshot(source, 4) as (frozen, digest):
            self.assertEqual(frozen.read_bytes(), b'1234')
            self.assertEqual(frozen.stat().st_mode & 0o777, 0o600)
            self.assertEqual(frozen.parent.stat().st_mode & 0o777, 0o700)
            self.assertEqual(copy_digest(frozen), digest)
        self.assertFalse(frozen.exists())
        with self.assertRaises(ValueError):
            with snapshot(source, 3):
                self.fail('Oversized source admitted')
        for page in (True, 0, '1', 1.0):
            with self.subTest(page=page), self.assertRaises(ValueError):
                bind_passage(self.folder, ('facts.md', page, 'Page 1', '1234'), digest, {})
        for name in ('../facts.md', './facts.md', '/facts.md', '.hidden.md'):
            with self.subTest(name=name), self.assertRaises(ValueError):
                bind_passage(self.folder, (name, 1, 'Page 1', '1234'), digest, {})

    def test_bad_queries_and_limit_types_do_not_touch_the_index(self):
        for query in (None, True, 1, '', 'x'*2001):
            with self.subTest(query=query), self.assertRaises(ValueError):
                search.search_documents(query)
        for limit in (True, 0, 11, 1.0, '4'):
            with self.subTest(limit=limit), self.assertRaises(ValueError):
                search.search_documents('Nora euros', limit)
        self.assertFalse(self.db.exists())


if __name__ == "__main__":
    unittest.main()
