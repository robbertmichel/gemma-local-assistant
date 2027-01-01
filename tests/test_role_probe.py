import json
import unittest

from benchmarks.role_probe import completed, consume, payload, tool_delta


class RoleProbeTests(unittest.TestCase):
    def row(self):
        return dict(answer='', reasoning_characters=0, finish_reason=None,
                    first_content_or_tool_ms=None, tool_calls=[])

    def test_fragmented_tool_call_is_reassembled_without_execution(self):
        calls = {}; row = self.row()
        consume(row, calls, {'choices': [{'delta': {'tool_calls': [
            {'index': 0, 'id': 'call_1', 'function': {'name': 'record_', 'arguments': '{"n":'}}]}}]}, 10)
        consume(row, calls, {'choices': [{'delta': {'tool_calls': [
            {'index': 0, 'function': {'name': 'amount', 'arguments': '17}'}}]},
            'finish_reason': 'tool_calls'}]}, 12)
        row['tool_calls'] = [calls[0]]
        self.assertEqual(row['first_content_or_tool_ms'], 10)
        self.assertEqual(calls[0], dict(id='call_1', name='record_amount', arguments='{"n":17}'))
        self.assertTrue(completed(row, tools=True))
        self.assertFalse(completed(row))

    def test_invalid_tool_fragments_and_sizes_are_rejected(self):
        for value in (None, [], {'index': True}, {'index': -1}, {'index': 4},
                      {'function': []}, {'function': {'arguments': {}}},
                      {'function': {'arguments': 'x'*16385}}):
            with self.subTest(value_type=type(value).__name__), self.assertRaises(ValueError):
                tool_delta({}, value)

    def test_duplicate_call_ids_and_incomplete_output_never_pass(self):
        row = dict(finish_reason='tool_calls', tool_calls=[
            dict(id='same', name='one', arguments='{}'),
            dict(id='same', name='two', arguments='{}')])
        self.assertFalse(completed(row, tools=True))
        for finish in (None, 'length'):
            self.assertFalse(completed(dict(answer='partial', finish_reason=finish)))

    def test_reasoning_is_counted_without_becoming_answer_or_latency(self):
        row = self.row()
        consume(row, {}, {'choices': [{'delta': {'reasoning_content': 'synthetic'}}]}, 1)
        self.assertEqual(row['reasoning_characters'], 9)
        self.assertEqual(row['answer'], '')
        self.assertIsNone(row['first_content_or_tool_ms'])

    def test_reasoning_policy_tools_and_input_objects_are_preserved(self):
        case = dict(messages=[dict(role='user', content='Read only')],
                    tools=[dict(type='function')])
        before = json.dumps(case)
        body = json.loads(payload(case, 'model', 'none', 100))
        self.assertFalse(body['chat_template_kwargs']['enable_thinking'])
        self.assertEqual(body['tools'], case['tools'])
        self.assertEqual(json.dumps(case), before)
        low = json.loads(payload(case, 'model', 'low', 100))
        self.assertEqual(low['chat_template_kwargs'], {'enable_thinking': True})
        for value in (True, 0, 6145):
            with self.assertRaises(ValueError):
                payload(case, 'model', 'none', value)


if __name__ == '__main__':
    unittest.main()
