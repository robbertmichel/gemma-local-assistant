"""Version-two public specifications and host-only held-out case templates."""


def test(identifier, args, expected=None, error=None, **extra):
    return dict({'id': identifier, 'args': args}, **({'error': error} if error else {'expected': expected}), **extra)


def message(role, text, tokens):
    return {'role': role, 'content': text, 'tokens': tokens}


def fixtures(nonce):
    config = {'chat': {'mode': 'a', 'limit': '8'}}
    call = {'id': 'a', 'name': 'read'}
    result = {'id': 'a', 'content': 'A'}
    specs = [
        {'id': 'config-v2', 'function': 'overlay_config', 'prompt':
         'Implement overlay_config(defaults, overrides). Both must be dicts of string section names '
         'to dicts of string keys/string values. Validate every entry. Reject malformed data or '
         'unknown override sections/keys with ValueError. Return an independent nested overlay '
         'retaining unspecified defaults. No input mutation or output/input mutable aliases.',
         'tests': [test('cfg-empty', [{}, {}], {}),
                   test('cfg-overlay', [config, {'chat': {'mode': 'b'}}], {'chat': {'mode': 'b', 'limit': '8'}}),
                   test('cfg-independent', [config, {}], config),
                   test('cfg-section', [config, {'other': {}}], error='ValueError'),
                   test('cfg-key', [config, {'chat': {'missing': 'x'}}], error='ValueError'),
                   test('cfg-type', [{'chat': {'mode': True}}, {}], error='ValueError'),
                   test('cfg-root', [None, {}], error='ValueError'),
                   test('cfg-section-type', [config, {}], error='ValueError', integer_key_path=[0]),
                   test('cfg-key-type', [config, {}], error='ValueError', integer_key_path=[0, 'chat'])]},
        {'id': 'tools-v2', 'function': 'order_tool_results', 'prompt':
         'Implement order_tool_results(calls, results). Both are lists. Calls are dicts with exactly '
         'id/name, both nonempty strings, and unique ids. Results are dicts with exactly id/content; '
         'id is a nonempty string, content a string. Every call needs one result, no unknown or '
         'duplicate ids. Validate all entries; invalid input raises ValueError. Return independent '
         'id/content dicts in call order. No mutation or output/input mutable aliases.',
         'tests': [test('tool-empty', [[], []], []),
                   test('tool-order', [[call, {'id': 'b', 'name': 'read'}],
                       [{'id': 'b', 'content': 'B'}, result]], [result, {'id': 'b', 'content': 'B'}]),
                   test('tool-duplicate', [[call, call], [result]], error='ValueError'),
                   test('tool-missing', [[call], []], error='ValueError'),
                   test('tool-missing-name', [[{'id': 'a'}], [result]], error='ValueError'),
                   test('tool-content', [[call], [{'id': 'a', 'content': 1}]], error='ValueError'),
                   test('tool-extra', [[dict(call, extra=1)], [result]], error='ValueError'),
                   test('tool-root', [None, []], error='ValueError')]},
    ]
    system, old, large = message('system', 'rules', 2), message('user', 'old', 1), message('assistant', 'new', 3)
    specs.append({'id': 'context-v2', 'function': 'fit_context', 'prompt':
        'Implement fit_context(messages, budget). messages is a list; budget is a nonnegative int, '
        'not bool. Each message is a dict with exactly role/content/tokens: role is system/user/assistant, '
        'content is a string and tokens a nonnegative int, not bool. Validate ALL entries first, '
        'even excluded messages. System messages may only be a leading prefix; retain that entire '
        'prefix or raise ValueError if over budget. Scan remaining messages newest to oldest, '
        'including while they fit, STOP at the first unfit one. Return chronological independent '
        'dicts, no mutation or output/input aliases. All invalid data raises ValueError.',
        'tests': [test('ctx-empty', [[], 0], []),
                  test('ctx-stop', [[old, large], 1], []),
                  test('ctx-prefix', [[system, old, large], 5], [system, large]),
                  test('ctx-overflow', [[system], 1], error='ValueError'),
                  test('ctx-late-system', [[old, system], 5], error='ValueError'),
                  test('ctx-bool', [[], True], error='ValueError'),
                  test('ctx-validate-all', [[message('user', 'bad', True), large], 0], error='ValueError'),
                  test('ctx-content', [[message('user', None, 0)], 0], error='ValueError'),
                  test('ctx-missing', [[{'role': 'user', 'tokens': 0}], 0], error='ValueError')]})
    heldout = {
        'config-v2': [test('hidden-cfg-copy', [{'fresh': {'name': nonce}}, {}], {'fresh': {'name': nonce}}),
                      test('hidden-cfg-override-root', [{}, []], error='ValueError'),
                      test('hidden-cfg-unknown-empty', [{}, {nonce: {}}], error='ValueError'),
                      test('hidden-cfg-validate-unused', [{'x': None}, {}], error='ValueError'),
                      test('hidden-cfg-value', [{}, {'x': {'name': None}}], error='ValueError')],
        'tools-v2': [test('hidden-tool-copy', [[{'id': nonce, 'name': 'find'}],
                          [{'id': nonce, 'content': nonce}]], [{'id': nonce, 'content': nonce}]),
                     test('hidden-tool-unknown', [[], [{'id': nonce, 'content': ''}]], error='ValueError'),
                     test('hidden-tool-result-duplicate', [[call], [result, result]], error='ValueError'),
                     test('hidden-tool-id-type', [[{'id': True, 'name': 'find'}], []], error='ValueError'),
                     test('hidden-tool-name-type', [[{'id': 'a', 'name': 4}], [result]], error='ValueError'),
                     test('hidden-tool-content-type', [[call], [{'id': 'a', 'content': None}]], error='ValueError'),
                     test('hidden-tool-result-extra', [[call], [dict(result, extra=nonce)]], error='ValueError')],
        'context-v2': [test('hidden-ctx-copy', [[message('user', nonce, 0)], 0], [message('user', nonce, 0)]),
                       test('hidden-ctx-root', [None, 0], error='ValueError'),
                       test('hidden-ctx-negative', [[], -1], error='ValueError'),
                       test('hidden-ctx-extra', [[dict(old, extra=nonce)], 3], error='ValueError'),
                       test('hidden-ctx-type', [[message('user', nonce, 1.0)], 3], error='ValueError'),
                       test('hidden-ctx-budget-float', [[], 0.0], error='ValueError')]}
    for spec in specs:
        spec['prompt'] += (' Use built-ins only, no imports. Return only the complete function. '
            'A public integer_key_path check replaces the first dict key at that args path with integer 17.')
    return specs, heldout
