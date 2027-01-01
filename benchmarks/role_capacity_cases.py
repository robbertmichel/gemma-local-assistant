"""Fresh coding extension; larger output capacity never resets earlier tasks."""

INTERVALS='''def coalesce_intervals(intervals):
    if type(intervals) is not list:
        raise TypeError('intervals')
    clean = []
    for pair in intervals:
        if type(pair) is not list:
            raise TypeError('pair')
        if len(pair) != 2:
            raise ValueError('length')
        left, right = pair
        if type(left) is not int or type(right) is not int:
            raise TypeError('endpoint')
        if left >= right:
            raise ValueError('nonempty')
        clean.append([left, right])
    result = []
    for left, right in sorted(clean):
        if result and left <= result[-1][1]:
            result[-1][1] = max(result[-1][1], right)
        else:
            result.append([left, right])
    return result
'''

PROJECTION='''def project_fields(records, fields):
    if type(records) is not list or type(fields) is not list:
        raise TypeError('containers')
    if any(type(f) is not str for f in fields):
        raise TypeError('field')
    if any(not f for f in fields) or len(set(fields)) != len(fields):
        raise ValueError('field names')
    def clone(value):
        if type(value) is list:
            return [clone(v) for v in value]
        if type(value) is dict:
            return {k: clone(v) for k, v in value.items()}
        return value
    result = []
    for row in records:
        if type(row) is not dict or any(type(k) is not str for k in row):
            raise TypeError('row')
        if any(f not in row for f in fields):
            raise KeyError('missing')
        result.append([[f, clone(row[f])] for f in fields])
    return result
'''


def cases():
    return [dict(id='capacity-intervals-v1',kind='function',arm='implementation',function='coalesce_intervals',reference=INTERVALS,
        contract='''Implement coalesce_intervals(intervals). Input must be an exact list of exact
lists of length two. Endpoints must be exact ints, never bool, with start < end.
Wrong container/endpoint types raise TypeError; wrong pair length or start >= end raises
ValueError. Return new independent [start,end] lists in ascending order, merging intervals
that overlap OR touch. Negative and arbitrarily large integer endpoints are valid.
Never mutate/alias inputs. Return only complete Python function code; no imports/classes,
decorators, dynamic execution, I/O or prose. Standard built-ins and methods permitted.''',
        public=[dict(id='empty',args=[[]],expected=[]),
            dict(id='touching',args=[[[3,5],[1,3]]],expected=[[1,5]]),
            dict(id='bool',args=[[[False,3]]],error='TypeError')]),
        dict(id='capacity-projection-v1',kind='function',arm='seeded_repair',function='project_fields',reference=PROJECTION,
        contract='''Repair project_fields(records, fields). Both containers must be exact lists.
Every row must be an exact dict with only exact str keys. fields contains unique nonempty
exact strings. Wrong container/row/key/field types raise TypeError; duplicate or empty fields
raise ValueError; a requested field absent from any row raises KeyError. Values are ordinary
finite JSON values. Return one new list per source row in source order. Each result row is
a list of [field_name, value] pairs in requested-field order, recursively independent of
ALL input lists/dicts. Never mutate inputs, including on failure. Empty fields yields one
new empty list per valid row.
Return only complete Python function code; no imports/classes/decorators, I/O or prose.
Defective starting function:
def project_fields(records, fields):
    return [{f: row.get(f) for f in sorted(fields)} for row in records]
''',public=[dict(id='basic',args=[[dict(a=1,b=2)],['b']],expected=[[['b',2]]]),
            dict(id='nested-independent',args=[[dict(a=[1,dict(x=2)])],['a']],expected=[[['a',[1,dict(x=2)]]]]),
            dict(id='missing',args=[[dict(a=1)],['b']],error='KeyError')])]


def hidden(identifier):
    if identifier=='capacity-intervals-v1':
        tests=[dict(id='negative-chain',args=[[[-5,-2],[0,2],[-2,0],[9,10]]],expected=[[-5,2],[9,10]]),
            dict(id='duplicates-nesting',args=[[[1,8],[2,3],[1,8],[8,11]]],expected=[[1,11]]),
            dict(id='huge',args=[[[10**80,10**80+1],[10**80+1,10**80+3]]],expected=[[10**80,10**80+3]]),
            dict(id='independent',args=[[[7,9],[1,2]]],expected=[[1,2],[7,9]])]
        bad=[(None,'TypeError'),({},'TypeError'),([None],'TypeError'),([[1]],'ValueError'),
            ([[1,2,3]],'ValueError'),([[1,1]],'ValueError'),([[3,1]],'ValueError'),
            ([[1,True]],'TypeError'),([[1.0,2]],'TypeError'),([['1',2]],'TypeError')]
        return tests+[dict(id='invalid-'+str(i),args=[value],error=error) for i,(value,error) in enumerate(bad)]
    if identifier!='capacity-projection-v1':raise ValueError('Unknown capacity task')
    tests=[dict(id='field-and-row-order',args=[[dict(a=1,z=2),dict(a=3,z=4)],['z','a']],
                expected=[[['z',2],['a',1]],[['z',4],['a',3]]]),
        dict(id='recursive-independent',args=[[dict(x=dict(k=[None,True,17,dict(v=2.5)]))],['x']],
             expected=[[['x',dict(k=[None,True,17,dict(v=2.5)])]]]),
        dict(id='empty-fields',args=[[dict(x=1),dict(x=2)],[]],expected=[[],[]]),
        dict(id='empty-records',args=[[],['x']],expected=[]),
        dict(id='space-field-valid',args=[[{' ':1}],[' ']],expected=[[[' ',1]]]),
        dict(id='nonstring-key',args=[[dict(x=1)],['x']],integer_key_path=[0,0],error='TypeError')]
    bad=[([None,[]],'TypeError'),([{},[]],'TypeError'),([[],None],'TypeError'),
         ([[None],[]],'TypeError'),([[],[17]],'TypeError'),([[],['']],'ValueError'),
         ([[],['x','x']],'ValueError'),([[dict(a=1),dict(b=2)],['a']],'KeyError')]
    return tests+[dict(id='invalid-'+str(i),args=args,error=error) for i,(args,error) in enumerate(bad)]
