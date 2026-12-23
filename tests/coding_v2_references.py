"""Host-only reference solutions for the version-two coding fixture."""


def overlay_config(defaults, overrides):
    for source in (defaults, overrides):
        if type(source) is not dict:
            raise ValueError()
        for section, values in source.items():
            if type(section) is not str or type(values) is not dict:
                raise ValueError()
            if any(type(key) is not str or type(value) is not str for key, value in values.items()):
                raise ValueError()
    result = {section: values.copy() for section, values in defaults.items()}
    for section, values in overrides.items():
        if section not in result or any(key not in result[section] for key in values):
            raise ValueError()
        result[section].update(values)
    return result


def order_tool_results(calls, results):
    if type(calls) is not list or type(results) is not list:
        raise ValueError()
    ids, by_id = [], {}
    for call in calls:
        if (type(call) is not dict or set(call) != {'id', 'name'}
                or any(type(call[key]) is not str or not call[key] for key in ('id', 'name'))
                or call['id'] in ids):
            raise ValueError()
        ids.append(call['id'])
    for result in results:
        if (type(result) is not dict or set(result) != {'id', 'content'}
                or type(result['id']) is not str or not result['id']
                or result['id'] not in ids or result['id'] in by_id
                or type(result['content']) is not str):
            raise ValueError()
        by_id[result['id']] = result.copy()
    if len(by_id) != len(ids):
        raise ValueError()
    return [by_id[identifier] for identifier in ids]


def fit_context(messages, budget):
    if type(messages) is not list or type(budget) is not int or budget < 0:
        raise ValueError()
    prefix, rest, seen_other = [], [], False
    for message in messages:
        if (type(message) is not dict or set(message) != {'role', 'content', 'tokens'}
                or message['role'] not in ('system', 'user', 'assistant')
                or type(message['content']) is not str or type(message['tokens']) is not int
                or message['tokens'] < 0):
            raise ValueError()
        clean = message.copy()
        if message['role'] == 'system':
            if seen_other:
                raise ValueError()
            prefix.append(clean)
        else:
            seen_other = True
            rest.append(clean)
    remaining = budget-sum(message['tokens'] for message in prefix)
    if remaining < 0:
        raise ValueError()
    selected = []
    for message in reversed(rest):
        if message['tokens'] > remaining:
            break
        selected.append(message)
        remaining -= message['tokens']
    return prefix+list(reversed(selected))
