"""Saved peers keep their identity when status changes or discovery fails."""

import copy
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import helper_presence as presence
RECORD_STATUS = presence._record_status


class SavedServersTests(unittest.TestCase):
    def setUp(self):
        self.rows = [{'id': key, 'label': name, 'address': key + '.invalid', 'project': '/project'}
                     for key, name in [('self', 'This Mac'), ('one', 'Laptop'), ('two', 'Desktop')]]
        for target, value in (("helper_presence.directory", self.rows),
                              ("gemma_config.setting", 'self'),
                              ("helper_presence._record_status", None),
                              ("helper_presence.local_status", {'available': True, 'ready': True})):
            mock = patch(target, return_value=value)
            mock.start(); self.addCleanup(mock.stop)
        mock = patch.object(presence, '_snapshot', {'servers': [], 'unavailable': 0})
        mock.start(); self.addCleanup(mock.stop)

    def test_first_snapshot_contains_saved_names_while_checks_run(self):
        with patch.object(presence, '_running', True):
            result = presence.snapshot()
        self.assertEqual([row['label'] for row in result['servers']], ['This Mac', 'Laptop', 'Desktop'])
        self.assertTrue(all(row['checking'] for row in result['servers']))

    def test_offline_peers_stay_in_roster_and_snapshots_do_not_alias(self):
        original = copy.deepcopy(self.rows)
        with patch.object(presence, 'probe', side_effect=lambda row, **kwargs: presence._unavailable(row, 'timeout')):
            presence._refresh()
        with patch.object(presence, '_running', True):
            first = presence.snapshot()
            self.assertEqual([row['id'] for row in first['servers']], ['local', 'one', 'two'])
            self.assertEqual([row['label'] for row in first['servers']], ['This Mac', 'Laptop', 'Desktop'])
            self.assertEqual(first['unavailable'], 2)
            self.assertEqual(first['servers'][1]['status'], 'timeout')
            first['servers'][1]['label'] = 'changed'
            self.assertEqual(presence.snapshot()['servers'][1]['label'], 'Laptop')
        self.assertEqual(self.rows, original)

    def test_network_permission_failure_is_distinct_from_missing_ssh_credentials(self):
        for stderr, expected in (
            ('ssh: connect to host test port 22: Operation not permitted', 'network_blocked'),
            ('test: Permission denied (publickey).', 'ssh_auth'),
            ('Host key verification failed.', 'ssh_trust'),
            ('Traceback: PermissionError: Permission denied reading helper data', 'helper_unavailable'),
            ('ssh: connect to host test port 22: No route to host', 'network_unreachable'),
        ):
            with self.subTest(reason=expected), patch.object(presence.subprocess, 'run',
                    return_value=subprocess.CompletedProcess([], 255, '', stderr)):
                result = presence.probe(self.rows[1])
                self.assertEqual(result['status'], expected)
                self.assertIs(result['available'], False)
                self.assertNotIn('address', result)
                self.assertNotIn('stderr', result)

    def test_diagnostic_receipt_is_private_atomic_and_noncritical(self):
        value = {'servers': [{'id': 'local', 'label': 'This Mac', 'available': True}]}
        with tempfile.TemporaryDirectory() as name, patch('gemma_config.ROOT', Path(name)):
            RECORD_STATUS(value)
            store = Path(name) / '.native-runtime' / 'gemma-helper'
            path = store / f'presence-{os.getpid()}.json'
            original = path.read_bytes()
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(json.loads(original)['servers'], value['servers'])
            RECORD_STATUS({'bad': object()})
            self.assertEqual(path.read_bytes(), original)
            self.assertEqual(list(store.iterdir()), [path])

    def test_directory_read_failure_preserves_previous_saved_identities(self):
        with patch.object(presence, 'probe', side_effect=lambda row, **kwargs: presence._unavailable(row, 'timeout')):
            presence._refresh()
        with patch.object(presence, 'directory', side_effect=ValueError('temporary read failure')):
            presence._refresh()
            with patch.object(presence, '_running', True):
                result = presence.snapshot()
        self.assertEqual([row['id'] for row in result['servers']], ['local', 'one', 'two'])
        self.assertEqual([row['label'] for row in result['servers']], ['This Mac', 'Laptop', 'Desktop'])
        self.assertTrue(all(row['status'] == 'check_failed' for row in result['servers']))

    def test_transport_details_stay_in_private_receipt_not_status_api(self):
        stderr = 'owner@private.invalid: Permission denied (publickey).'
        with patch.object(presence.subprocess, 'run',
                return_value=subprocess.CompletedProcess([], 255, '', stderr)):
            presence._refresh()
        receipt = presence._record_status.call_args.args[0]
        self.assertEqual(receipt['diagnostics']['one']['stderr'], stderr)
        with patch.object(presence, '_running', True):
            public = presence.snapshot()
        self.assertNotIn('diagnostics', public)
        self.assertNotIn('private.invalid', json.dumps(public))
        self.assertEqual(public['servers'][1]['status'], 'ssh_auth')
