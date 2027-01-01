from contextlib import nullcontext
import unittest
from unittest.mock import MagicMock, patch

from benchmarks import role_sdk_runtime


class RoleSDKRuntimeTests(unittest.TestCase):
    def test_configured_identity_does_not_invent_models_endpoint_support(self):
        engine = MagicMock()
        engine.start.return_value = {'ready_ms': 100}
        engine.snapshot.return_value = {'pid': 123}
        engine.get.return_value = [{'is_processing': False}]
        with patch.object(role_sdk_runtime, 'coding_configured', return_value=nullcontext()), \
             patch.object(role_sdk_runtime, 'Runtime') as factory:
            factory.return_value.__enter__.return_value = engine
            with role_sdk_runtime.running({'variant': 'gemma-litert'}, None) as runtime:
                self.assertEqual(runtime['model'], role_sdk_runtime.ASSET.name)
                self.assertEqual(runtime['context'], 16384)
                engine.get.assert_not_called()
                runtime['settle']()
                engine.get.assert_called_once_with('/slots')

    def test_wrong_variant_cannot_start_a_model(self):
        with patch.object(role_sdk_runtime, 'Runtime') as factory, self.assertRaises(ValueError):
            with role_sdk_runtime.running({'variant': 'qwen'}, None):
                pass
        factory.assert_not_called()


class RoleSDKPayloadTests(unittest.TestCase):
    def test_only_optional_wire_fields_change(self):
        import json
        from benchmarks.role_probe import payload as common
        from benchmarks.role_sdk_payload import payload
        case = {'messages': [{'role': 'user', 'content': 'Read only.'}]}
        before = json.loads(common(case, 'model', 'none', 1024))
        after = json.loads(payload(case, 'model', 'none', 1024))
        self.assertEqual(set(before)-set(after), {'stream_options', 'reasoning_effort'})
        self.assertTrue(all(before[key] == value for key, value in after.items()))
        self.assertFalse(after['chat_template_kwargs']['enable_thinking'])

    def test_semantic_unsupported_options_are_not_silently_removed(self):
        from benchmarks.role_sdk_payload import payload
        case = {'messages': [{'role': 'user', 'content': 'Read only.'}], 'tool_choice': 'required'}
        with self.assertRaises(ValueError):
            payload(case, 'model', 'none', 100)
        with self.assertRaises(ValueError):
            payload({'messages': []}, 'model', 'low', 100)


if __name__ == '__main__':
    unittest.main()
