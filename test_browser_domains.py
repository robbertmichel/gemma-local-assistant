"""Hosts parsing preserves aliases, exclusions and offline snapshot behaviour."""

import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

from browser_agent import pihole_filter as hosts


class BrowserDomainsTest(unittest.TestCase):
    def test_streamed_snapshot_preserves_domain_semantics_and_input(self):
        content = (b"# header\r\n0.0.0.0 ADS.Example alias.example # ignored.example\n"
                   b"127.0.0.1 localhost\r0.0.0.0 x -bad.example good.example-\n"
                   b"192.0.2.1 unlisted.example\n0.0.0.0 duplicate.example\n"
                   b"0.0.0.0 DUPLICATE.EXAMPLE\n0.0.0.0 bad\xff.example\n" +
                   "# comment\u20280.0.0.0 unicode-separator.example\u0085".encode() +
                   b"127.0.0.1 final.example")
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary)/"hosts"
            path.write_bytes(content)
            with patch.object(hosts, "LIST_FILE", path), \
                 patch.object(hosts, "update_filter_list", return_value=False) as refresh:
                result = hosts.load_domains()
            refresh.assert_called_once_with()
            self.assertEqual(result, {"ads.example", "alias.example", "duplicate.example",
                                      "unicode-separator.example", "final.example"})
            self.assertEqual(path.read_bytes(), content)
            self.assertTrue(hosts.is_blocked("sub.ADS.example.", result))
            self.assertFalse(hosts.is_blocked("notads.example", result))

    def test_offline_failure_uses_existing_snapshot(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary)/"hosts"
            path.write_text("0.0.0.0 offline.example\n")
            with patch.object(hosts, "LIST_FILE", path), \
                 patch.object(hosts, "update_filter_list", side_effect=OSError("offline")):
                self.assertEqual(hosts.load_domains(), {"offline.example"})

    def test_missing_offline_snapshot_is_actionable(self):
        with tempfile.TemporaryDirectory() as temporary, \
             patch.object(hosts, "LIST_FILE", Path(temporary)/"missing"), \
             patch.object(hosts, "update_filter_list", side_effect=OSError("offline")):
            with self.assertRaisesRegex(RuntimeError, "filter list is unavailable"):
                hosts.load_domains()


if __name__ == "__main__":
    unittest.main()
