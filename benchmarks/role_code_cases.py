"""Fresh exact-money and dependency-order coding tasks."""

EUR_REFERENCE = '''def parse_eur(text):
    if type(text) is not str:
        raise TypeError('text')
    value = text[4:] if text.startswith('EUR ') else text[1:] if text.startswith('€') else ''
    parts = value.split('.')
    if len(parts) != 2:
        raise ValueError('format')
    euros, cents = parts
    if not euros or len(cents) != 2 or any(c not in '0123456789' for c in euros+cents):
        raise ValueError('digits')
    if len(euros) > 1 and euros[0] == '0':
        raise ValueError('leading zero')
    return int(euros)*100 + int(cents)
'''

TOPO_REFERENCE = '''def dependency_order(rows):
    if type(rows) is not list:
        raise TypeError('rows')
    names = []; dependencies = {}
    for row in rows:
        if type(row) is not dict:
            raise TypeError('row')
        if set(row) != {'id', 'deps'}:
            raise ValueError('fields')
        name, deps = row['id'], row['deps']
        if type(name) is not str or type(deps) is not list or any(type(d) is not str for d in deps):
            raise TypeError('types')
        if not name or name in dependencies or len(set(deps)) != len(deps):
            raise ValueError('duplicate or empty')
        names.append(name); dependencies[name] = set(deps)
    if any(d not in dependencies for deps in dependencies.values() for d in deps):
        raise ValueError('unknown')
    result = []; done = set()
    while len(result) != len(names):
        ready = [n for n in names if n not in done and dependencies[n] <= done]
        if not ready:
            raise ValueError('cycle')
        name = ready[0]; done.add(name); result.append(name)
    return result
'''


def fixtures():
    return [dict(id='strict-eur-v1', function='parse_eur', reference=EUR_REFERENCE,
        contract="""Implement parse_eur(text). Accept only exact strings 'EUR N.CC' or '€N.CC'.
N is one or more ASCII digits, no leading zero unless N is zero. CC is exactly two ASCII
digits. No signs, whitespace beyond the one literal EUR separator, commas or other text.
Return exact integer cents with arbitrary integer precision, never float. Non-str input
raises TypeError; malformed strings raise ValueError. Return only the complete Python
function; no imports, classes, decorators or prose. Standard built-ins/methods allowed.""",
        public=[dict(id='eur-basic', args=['EUR 1.01'], expected=101),
                dict(id='eur-symbol', args=['€0.17'], expected=17),
                dict(id='eur-precision', args=['EUR 1.001'], error='ValueError')]),
        dict(id='dependency-order-v1', function='dependency_order', reference=TOPO_REFERENCE,
        contract="""Implement dependency_order(rows). rows must be an exact list of exact dicts
with exactly id (exact nonempty str) and deps (exact list of exact str). Wrong types raise
TypeError. Wrong keys, duplicate IDs, duplicate deps, unknown dependencies and cycles
(including self-cycles) raise ValueError. Return IDs in dependency-before-dependent order.
At EACH step choose the ready node with the earliest index in the ORIGINAL input, even
if it became ready after another node. Preserve inputs; return a new independent list.
Only complete function code, no imports, classes, decorators or prose. Built-ins allowed.""",
        public=[dict(id='empty', args=[[]], expected=[]),
                dict(id='stable-ready', args=[[dict(id='B', deps=['A']), dict(id='A', deps=[]),
                    dict(id='C', deps=[])]], expected=['A','B','C']),
                dict(id='unknown', args=[[dict(id='A', deps=['X'])]], error='ValueError')])]


def hidden(identifier):
    if identifier == 'strict-eur-v1':
        tests = [dict(id='huge', args=['EUR 90071992547409.93'], expected=9007199254740993),
                 dict(id='zero', args=['€0.00'], expected=0),
                 dict(id='cents', args=['EUR 7.09'], expected=709)]
        malformed = ['', '1.00', 'EUR 01.00', 'EUR 1.0', 'EUR +1.00', '€-1.00',
                     'EUR 1,00', 'EUR 1.00 ', ' EUR 1.00', 'EUR  1.00',
                     '€1.00\n', 'EUR ١.٠١', 'EUR 1.²3', 'EUR 1e3.00', 'EUR .00']
        tests += [dict(id='malformed-'+str(i), args=[s], error='ValueError')
                  for i, s in enumerate(malformed)]
        tests += [dict(id='type-'+str(i), args=[v], error='TypeError')
                  for i, v in enumerate([None, True, 101, 1.01, [], {}])]
        return tests
    if identifier != 'dependency-order-v1':
        raise ValueError('Unknown coding fixture')
    def row(name, deps=()):
        return dict(id=name, deps=list(deps))
    tests = [dict(id='ready-priority', args=[[row('D',['B']), row('B',['A']),
                  row('A'), row('C')]], expected=['A','B','D','C']),
             dict(id='diamond', args=[[row('D',['B','C']), row('C',['A']),
                  row('B',['A']), row('A')]], expected=['A','C','B','D']),
             dict(id='independent-unicode', args=[[row('Z'), row('Å'), row('A')]],
                  expected=['Z','Å','A'])]
    invalid = [(None, 'TypeError'), ({}, 'TypeError'), ([None], 'TypeError'),
               ([dict(id='A')], 'ValueError'), ([dict(id='A', deps=[], extra=0)], 'ValueError'),
               ([row('', [])], 'ValueError'), ([row('A'),row('A')], 'ValueError'),
               ([row('A',['A'])], 'ValueError'), ([row('A',['B']),row('B',['A'])], 'ValueError'),
               ([row('A',['B','B']),row('B')], 'ValueError'),
               ([dict(id=1,deps=[])], 'TypeError'), ([dict(id='A',deps='B')], 'TypeError'),
               ([row('A',[False])], 'TypeError'), ([row('A',['absent'])], 'ValueError')]
    tests += [dict(id='invalid-'+str(i), args=[rows], error=error)
              for i, (rows,error) in enumerate(invalid)]
    return tests
