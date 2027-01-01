"""Synthetic two-file repair fixture; no production project files are changed."""

REFERENCE_LEDGER = '''def normalize_rows(rows):
    if type(rows) is not list:
        raise TypeError('rows')
    result = []
    seen = set()
    for row in rows:
        if type(row) is not dict:
            raise TypeError('row')
        if set(row) != {'id', 'cents', 'currency'}:
            raise ValueError('fields')
        name, cents, currency = row['id'], row['cents'], row['currency']
        if type(name) is not str or type(cents) is not int or type(currency) is not str:
            raise TypeError('types')
        if not name or name != name.strip() or name in seen or cents < 0 or currency != 'EUR':
            raise ValueError('values')
        seen.add(name)
        result.append({'id': name, 'cents': cents, 'currency': currency})
    return result
'''

REFERENCE_REPORT = '''from ledger import normalize_rows

def summarize(rows):
    normalized = normalize_rows(rows)
    lines = []
    for row in normalized:
        cents = row['cents']
        lines.append(row['id'] + ': EUR ' + str(cents // 100) + '.' + str(cents % 100).rjust(2, '0'))
    return {'total_cents': sum(row['cents'] for row in normalized), 'lines': lines}
'''

CONTRACT = '''Repair this two-file Python project. Return only a JSON object with one key files;
its value must contain exactly ledger.py and report.py, each a complete source-code string.
No other files, prose, commands, classes or decorators. Allowed imports: from ledger import
normalize_rows or import ledger in report.py, and from __future__ import annotations. Built-in types/functions
and ordinary string/list/dict/set methods are permitted. No filesystem/network/process,
dynamic execution, introspection or printing; no private/dunder attributes.

ledger.normalize_rows(rows): rows must be an exact list, each entry an exact dict containing
exactly id, cents, currency. Those values must be exact str, int (never bool), str respectively.
Wrong container/value types raise TypeError. Wrong keys, empty or untrimmed IDs, duplicate IDs,
negative cents, or currency other than EUR raise ValueError. Preserve input order and values.
Return independent new dicts; never mutate or alias input, including on failure.

report.summarize(rows) must use normalize_rows and return exactly total_cents (integer sum)
and lines (source order). Each line is ID + ': EUR ' + integer euros + '.' + exactly two cents
digits. Support arbitrary-sized nonnegative integer cents without float rounding.
Do not silently skip invalid rows; propagate the specified exception.
'''


def fixture():
    files = {'ledger.py': REFERENCE_LEDGER, 'report.py': REFERENCE_REPORT}
    seeds = dict(files)
    seeds['ledger.py'] = seeds['ledger.py'].replace("type(cents) is not int", "not isinstance(cents, int)")
    seeds['ledger.py'] = seeds['ledger.py'].replace("result.append({'id': name, 'cents': cents, 'currency': currency})", "result.append(row)")
    seeds['report.py'] = seeds['report.py'].replace("str(cents // 100) + '.' + str(cents % 100).rjust(2, '0')", "format(cents / 100, '.2f')")
    public = [dict(id='basic', operation='report', rows=[dict(id='A', cents=101, currency='EUR')],
                   expected={'total_cents': 101, 'lines': ['A: EUR 1.01']}),
              dict(id='bool', operation='normalize', rows=[dict(id='A', cents=True, currency='EUR')], error='TypeError'),
              dict(id='independence', operation='normalize', rows=[dict(id='A', cents=17, currency='EUR')],
                   expected=[dict(id='A', cents=17, currency='EUR')])]
    return dict(id='two-file-ledger-v1', contract=CONTRACT, reference_files=files,
                seed_files=seeds, public=public)


def hidden_tests():
    """Independent exact expectations; never included in model feedback."""
    def row(name='A', cents=17, currency='EUR'):
        return dict(id=name, cents=cents, currency=currency)
    tests = [dict(id='empty-normalize', operation='normalize', rows=[], expected=[]),
             dict(id='empty-report', operation='report', rows=[], expected=dict(total_cents=0, lines=[])),
             dict(id='large-exact-cents', operation='report', rows=[row(cents=9007199254740993)],
                  expected=dict(total_cents=9007199254740993, lines=['A: EUR 90071992547409.93'])),
             dict(id='source-order', operation='report', rows=[row('Z', 0), row('Å', 101), row('A', 99)],
                  expected=dict(total_cents=200, lines=['Z: EUR 0.00', 'Å: EUR 1.01', 'A: EUR 0.99'])),
             dict(id='normalize-order', operation='normalize', rows=[row('B'), row('A', 0)],
                  expected=[row('B'), row('A', 0)])]
    invalid = [('not-list', None, 'TypeError'), ('dict-container', {}, 'TypeError'),
               ('non-dict-row', [None], 'TypeError'), ('missing-field', [dict(id='A', cents=1)], 'ValueError'),
               ('extra-field', [dict(row(), extra=0)], 'ValueError'),
               ('bool-cents', [row(cents=False)], 'TypeError'),
               ('float-cents', [row(cents=1.0)], 'TypeError'),
               ('text-cents', [row(cents='17')], 'TypeError'),
               ('nontext-id', [row(name=17)], 'TypeError'),
               ('nontext-currency', [row(currency=None)], 'TypeError'),
               ('negative', [row(cents=-1)], 'ValueError'),
               ('empty-id', [row(name='')], 'ValueError'),
               ('padded-id', [row(name=' A')], 'ValueError'),
               ('wrong-currency', [row(currency='USD')], 'ValueError'),
               ('duplicate', [row(), row()], 'ValueError'),
               ('failure-no-mutation', [row('B'), row('A', -1)], 'ValueError')]
    for name, rows, error in invalid:
        for operation in ('normalize', 'report'):
            tests.append(dict(id=name+'-'+operation, operation=operation, rows=rows, error=error))
    return tests
