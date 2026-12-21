"""Trusted small reference functions used only to validate benchmark fixtures."""


def available_peers(rows,now,ttl,capability):
    if any(type(value) is not int or value<0 for value in (now,ttl)):raise ValueError()
    newest={}
    for row in rows:
        if not isinstance(row,dict):continue
        if not all(isinstance(row.get(key),str) and row[key] for key in ('id','model')):continue
        seen=row.get('seen')
        if type(seen) is not int or not 0<=seen<=now:continue
        if type(row.get('ready')) is not bool or not isinstance(row.get('capabilities'),list):continue
        if row['id'] not in newest or seen>=newest[row['id']]['seen']:newest[row['id']]=row
    return [{'id':row['id'],'model':row['model']} for key,row in sorted(newest.items())
            if row['ready'] and now-row['seen']<=ttl and capability in row['capabilities']]


def overlay_config(defaults,overrides):
    for source in (defaults,overrides):
        if not isinstance(source,dict):raise ValueError()
        for section,values in source.items():
            if not isinstance(section,str) or not isinstance(values,dict):raise ValueError()
            if any(not isinstance(key,str) or not isinstance(value,str)
                   for key,value in values.items()):raise ValueError()
    result={section:values.copy() for section,values in defaults.items()}
    for section,values in overrides.items():
        if section not in result or any(key not in result[section] for key in values):raise ValueError()
        result[section].update(values)
    return result


def fit_context(messages,budget):
    if type(budget) is not int or budget<0:raise ValueError()
    prefix=[];rest=[];seen_other=False
    for message in messages:
        if (not isinstance(message,dict) or message.get('role') not in ('system','user','assistant')
            or not isinstance(message.get('content'),str) or type(message.get('tokens')) is not int
            or message['tokens']<0):raise ValueError()
        clean={key:message[key] for key in ('role','content','tokens')}
        if message['role']=='system':
            if seen_other:raise ValueError()
            prefix.append(clean)
        else:seen_other=True;rest.append(clean)
    remaining=budget-sum(message['tokens'] for message in prefix)
    if remaining<0:raise ValueError()
    selected=[]
    for message in reversed(rest):
        if message['tokens']>remaining:break
        selected.append(message);remaining-=message['tokens']
    return prefix+list(reversed(selected))


def order_tool_results(calls,results):
    if not isinstance(calls,list) or not isinstance(results,list):raise ValueError()
    ids=[];by_id={}
    for call in calls:
        if not isinstance(call,dict):raise ValueError()
        identifier=call.get('id')
        if not isinstance(identifier,str) or not identifier or identifier in ids:raise ValueError()
        ids.append(identifier)
    for result in results:
        if not isinstance(result,dict):raise ValueError()
        identifier=result.get('id')
        if (not isinstance(identifier,str) or not identifier or identifier in by_id
            or identifier not in ids or not isinstance(result.get('content'),str)):raise ValueError()
        by_id[identifier]={'id':identifier,'content':result['content']}
    if len(by_id)!=len(ids):raise ValueError()
    return [by_id[identifier] for identifier in ids]


def context_sections(files,budget):
    if not isinstance(files,dict) or type(budget) is not int or budget<0:raise ValueError()
    names=('about-me.md','anti-ai-writing-style.md','my-company.md')
    if any(name in files and not isinstance(files[name],str) for name in names):raise ValueError()
    result=[]
    for name in names:
        if name not in files:continue
        text=files[name][:min(2000,budget)]
        if text:result.append({'name':name,'text':text});budget-=len(text)
    return result


def summarize_trials(rows):
    if not isinstance(rows,list):raise ValueError()
    groups={}
    for row in rows:
        if (not isinstance(row,dict) or not isinstance(row.get('variant'),str)
            or not row['variant'] or type(row.get('passed')) is not bool
            or any(type(row.get(key)) is not int or row[key]<0 for key in ('ms','rss'))):raise ValueError()
        groups.setdefault(row['variant'],[]).append(row)
    result=[]
    for variant,values in sorted(groups.items()):
        samples=sorted(row['ms'] for row in values if row['passed']);count=len(samples)
        median=(samples[(count-1)//2]+samples[count//2])/2 if count else None
        result.append({'variant':variant,'total':len(values),'passed':count,
                       'median_success_ms':median,'peak_rss':max(row['rss'] for row in values)})
    return result
