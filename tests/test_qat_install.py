"""Pinned QAT publication, legacy configuration and installer-only conversion."""

from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import gemma_config
import model_profiles
import model_updates
import prepare_qat


class QATInstallTest(unittest.TestCase):
    def test_pinned_install_requires_explicit_draft_preparation_and_tracks_corruption(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            digest = hashlib.sha256(b'asset').hexdigest()
            profile = replace(model_profiles.MEDIUM, directory=root, files=('target.gguf',),
                              checksums=(digest,), draft='draft.gguf',
                              draft_build='qat12b', draft_checksum=digest)
            (root/'target.gguf.part').write_bytes(b'asset')
            with patch.object(prepare_qat, 'prepare') as build:
                with self.assertRaisesRegex(RuntimeError, 'installation-time'):
                    model_updates.install_gemma(profile)
                build.assert_not_called()
                build.side_effect = lambda _: (root/'draft.gguf').write_bytes(b'asset')
                model_updates.install_gemma(profile, prepare_draft=True)
                build.assert_called_once_with(profile)
            with patch.object(model_updates, 'active_profile', return_value=profile):
                self.assertFalse(model_updates._gemma_status(None).needs_update)
                (root/'draft.gguf').write_bytes(b'corrupt')
                self.assertEqual(model_updates._gemma_status(None).missing_files, ('draft.gguf',))

    def test_cached_draft_verified_before_atomic_publication(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root/'benchmarks').mkdir()
            digest = hashlib.sha256(b'good').hexdigest()
            (root/'benchmarks/qat-derived-provenance.json').write_text(json.dumps({
                'derived': [{}, {'sha256': digest}]}))
            store = root/'cache'
            (store/'assistant').mkdir(parents=True)
            cached = store/'assistant/mtp-qat-q4_0.gguf'
            cached.write_bytes(b'good')
            profile = replace(model_profiles.MEDIUM, directory=root/'installed', draft='draft.gguf',
                              draft_build='qat12b', draft_checksum=digest)
            with patch.object(prepare_qat, 'ROOT', root), patch.object(prepare_qat, 'STORE', store), \
                 patch.object(prepare_qat, '_convert') as convert:
                target = prepare_qat.prepare(profile)
                self.assertEqual(target.read_bytes(), b'good')
                convert.assert_not_called()
                cached.write_bytes(b'bad'); target.write_bytes(b'previous')
                convert.return_value = cached
                with self.assertRaisesRegex(RuntimeError, 'checksum mismatch'):
                    prepare_qat.prepare(profile)
                self.assertEqual(target.read_bytes(), b'previous')

    def test_new_template_uses_qat_but_existing_legacy_choice_remains(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/'gemma.ini'
            with patch.dict(os.environ, GEMMA_CONFIG=str(path)):
                gemma_config.load.cache_clear()
                self.assertEqual(model_profiles._profile('medium').draft_build, 'qat12b')
                path.write_text('[model.medium]\nrepo=unsloth/legacy\nfiles=q5.gguf draft.gguf projector.gguf\n'
                                'draft=draft.gguf\nprojector=projector.gguf\nchecksums=\n')
                gemma_config.load.cache_clear()
                self.assertEqual(model_profiles._profile('medium').draft_build, '')
                self.assertEqual(model_profiles._profile('medium').files[0], 'q5.gguf')
            gemma_config.load.cache_clear()
