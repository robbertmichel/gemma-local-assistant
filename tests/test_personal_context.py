"""Personal prompt files are optional, private, bounded and scoped."""

import configparser
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

from web import personal_context as context


class PersonalContextTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)/'personal'
        self.config = configparser.ConfigParser()
        self.config.read_dict({'personal_context': {'enabled': 'true'}})
        for field, value in (('load', lambda _: self.config),
                             ('path_setting', lambda *args: self.folder)):
            patcher = patch.object(context, field, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_disabled_never_reads_context_directory(self):
        self.config['personal_context']['enabled'] = 'false'
        with patch.object(context, 'path_setting') as directory:
            self.assertEqual(context.context_instructions('Draft a company email.'), '')
            directory.assert_not_called()

    def test_missing_files_and_unfilled_examples_add_no_fictional_facts(self):
        self.assertEqual(context.context_instructions('Draft a company email.'), '')
        context.prepare_files(self.folder)
        self.assertEqual(context.context_instructions('Draft a company email.'), '')
        self.assertEqual({p.name for p in self.folder.iterdir()}, set(context.NAMES))
        self.assertEqual(self.folder.stat().st_mode & 0o777, 0o700)
        self.assertTrue(all(p.stat().st_mode & 0o777 == 0o600 for p in self.folder.iterdir()))

    def test_install_preserves_edits_and_rejects_symlink_targets(self):
        context.prepare_files(self.folder)
        private = self.folder/context.NAMES[0]
        private.write_text('Synthetic preference only.')
        before = {p.name: p.read_bytes() for p in self.folder.iterdir()}
        context.prepare_files(self.folder)
        self.assertEqual(before, {p.name: p.read_bytes() for p in self.folder.iterdir()})
        private.unlink()
        private.symlink_to(self.folder/context.NAMES[1])
        with self.assertRaises(ValueError):
            context.prepare_files(self.folder)
        with self.assertRaises(ValueError):
            context.context_instructions('Hello')

    def test_writing_and_company_context_are_relevant_only(self):
        context.prepare_files(self.folder)
        for name, text in zip(context.NAMES, ('IDENTITY', 'WRITING_RULE', 'COMPANY_FACT')):
            (self.folder/name).write_text(text)
        everyday = context.context_instructions('Explain rainbows.')
        self.assertIn('IDENTITY', everyday)
        self.assertNotIn('WRITING_RULE', everyday)
        self.assertNotIn('COMPANY_FACT', everyday)
        draft = context.context_instructions('Draft an introduction for my company.')
        for text in ('IDENTITY', 'WRITING_RULE', 'COMPANY_FACT'):
            self.assertIn(text, draft)
        self.assertIn('do not grant tools', draft)

    def test_oversize_is_rejected_without_truncation_and_boundary_is_allowed(self):
        context.prepare_files(self.folder)
        private = self.folder/context.NAMES[0]
        private.write_text('x'*1000)
        self.assertIn('x'*1000, context.context_instructions('Hello'))
        private.write_text('x'*1001)
        with self.assertRaisesRegex(ValueError, '1,000'):
            context.context_instructions('Hello')

    def test_invalid_ini_is_rejected(self):
        import gemma_config
        path = self.folder.parent/'invalid.ini'
        try:
            for value in ('enabled=maybe', 'directory=', 'unknown=true'):
                path.write_text('[personal_context]\n'+value+'\n')
                gemma_config.load.cache_clear()
                with self.assertRaises(ValueError):
                    gemma_config.load(path)
        finally:
            gemma_config.load.cache_clear()

    def test_selected_file_and_skill_budgets_are_bounded(self):
        context.prepare_files(self.folder)
        for name in context.NAMES:
            (self.folder/name).write_text('x'*1000)
        self.assertLessEqual(len(context.context_instructions('Draft a company guide.')), 4100)
        skill = self.folder.parent/'synthetic-skill.md'
        skill.write_text('x'*1001)
        with patch.object(context, 'SKILL', skill), self.assertRaises(ValueError):
            context.context_instructions('Hello')

    def test_chat_adds_context_only_after_opt_in_without_voice_or_tool_actions(self):
        from web.chat import run_chat

        context.prepare_files(self.folder)
        (self.folder/context.NAMES[0]).write_text('SYNTHETIC_USER_PREFERENCE')
        for enabled in ('false', 'true'):
            self.config['personal_context']['enabled'] = enabled
            with (self.subTest(enabled=enabled), patch('web.chat.SpeechQueue'),
                  patch('web.chat._reply', return_value='Synthetic answer') as model,
                  patch('web.library.mentioned_file', return_value=None),
                  patch('web.task_commands.task_command', return_value=None)):
                result = run_chat('Explain rainbows.', [], None, 'af_bella', False, lambda _: None)
                self.assertEqual(result, 'Synthetic answer')
                system = model.call_args.args[0][0]['content']
                self.assertEqual('SYNTHETIC_USER_PREFERENCE' in system, enabled == 'true')

    def test_shared_installer_main_prepares_private_copies(self):
        import configure_install
        import gemma_config

        path = self.folder.parent/'install.ini'
        path.write_text('[personal_context]\ndirectory='+str(self.folder)+'\n')
        gemma_config.load.cache_clear()
        try:
            with (patch.object(configure_install, 'config_path', return_value=path),
                  patch.object(configure_install, 'configure') as configure,
                  patch('sys.argv', ['configure_install.py']), patch('builtins.print')):
                configure_install.main()
            configure.assert_called_once()
            self.assertEqual({p.name for p in self.folder.iterdir()}, set(context.NAMES))
        finally:
            gemma_config.load.cache_clear()
