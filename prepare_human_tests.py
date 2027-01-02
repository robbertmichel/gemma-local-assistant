"""Prepare private per-Mac test sheets, preserving every inline answer."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import stat

ROOT=Path(__file__).resolve().parent
MACHINES={'m5','small','intel'}


def fields(value,expected):
    if type(value) is not dict or set(value)!=set(expected):
        raise ValueError('Missing or unknown test-plan field')


def text(value,limit=8000):
    if (type(value) is not str or not value.strip() or len(value)>limit
            or '\0' in value or '<!-- GEMMA-' in value):
        raise ValueError('Invalid test instruction')


def validate(plan):
    fields(plan,{'version','source_revision','machines'})
    if type(plan['version']) is not int or plan['version']!=1:
        raise ValueError('Unknown test-plan version')
    if type(plan['source_revision']) is not str or not re.fullmatch(r'[a-f0-9]{7,40}',plan['source_revision']):
        raise ValueError('Source revision required')
    fields(plan['machines'],MACHINES)
    for machine,value in plan['machines'].items():
        fields(value,{'label','notes','already_verified','not_ready','tests'});text(value['label'],100)
        for key in ('notes','already_verified','not_ready'):
            if type(value[key]) is not list or len(value[key])>20:raise ValueError('Bounded notes required')
            for item in value[key]:text(item)
        if type(value['tests']) is not list or not 1<=len(value['tests'])<=20:
            raise ValueError('Bounded test list required')
        seen=set()
        for test in value['tests']:
            fields(test,{'id','title','steps','task_refs','evidence_revision'})
            if type(test['id']) is not str or not re.fullmatch(r'[A-Z0-9_-]{1,48}',test['id']) or test['id'] in seen:
                raise ValueError('Invalid or duplicate test ID')
            seen.add(test['id']);text(test['title'],200)
            if type(test['evidence_revision']) is not str or not re.fullmatch(r'[a-f0-9]{64}',test['evidence_revision']):
                raise ValueError('Source-bound test revision required')
            for key,limit in (('steps',16),('task_refs',20)):
                if type(test[key]) is not list or not 1<=len(test[key])<=limit:
                    raise ValueError('Missing or excessive test steps/references')
            if any(type(n) is not int or n<1 for n in test['task_refs']) or len(set(test['task_refs']))!=len(test['task_refs']):
                raise ValueError('Exact unique task numbers required')
            for step in test['steps']:text(step)
    return plan


def block(test):
    binding={key:test[key] for key in ('id','steps','evidence_revision')}
    revision=hashlib.sha256(json.dumps(binding,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
    token=test['id']+' '+revision
    begin='<!-- GEMMA-HUMAN-TEST '+token+' -->'
    end='<!-- GEMMA-HUMAN-END '+token+' -->'
    lines=[begin,'## '+test['id']+' — '+test['title'],'',
        'Test revision: `'+revision[:12]+'`.',
        'TODO references when prepared: '+', '.join(map(str,test['task_refs']))+'.',
        'Evidence revision: `'+test['evidence_revision']+'`.','']
    lines.extend(str(n)+'. '+step for n,step in enumerate(test['steps'],1))
    lines+=['','**Result (pass / fail / blocked / not tried):** Not tried',
        '**Date/time:**','', '**Job ID, if shown:**','', '**What happened:**','',
        '**Wait or speech observations (optional):**','',end,'']
    return begin,end,'\n'.join(lines)


def prepare(plan,machine,root=ROOT):
    validate(plan)
    if type(machine) is not str or machine not in MACHINES:raise ValueError('Unknown machine')
    value=plan['machines'][machine];directory=root/'tests'
    if directory.is_symlink():raise ValueError('Use the real project tests directory')
    directory.mkdir(exist_ok=True)
    path=directory/'HUMAN_TESTS.md';identity='<!-- GEMMA-HUMAN-MACHINE '+machine+' -->'
    descriptor=os.open(path,os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW|os.O_NONBLOCK,0o600)
    with os.fdopen(descriptor,'r+b') as stream:
        fcntl.flock(stream,fcntl.LOCK_EX|fcntl.LOCK_NB)
        info=os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size>2*1024**2:
            raise ValueError('Bounded regular private test sheet required')
        original=stream.read();existing=original.decode('utf-8')
        if existing and existing.splitlines()[0]!=identity:
            raise ValueError('Existing sheet has another or unknown machine; preserved')
        additions=[]
        if not existing:
            additions=[identity,'# Human tests — '+value['label'],'',
                'Initial source: `'+plan['source_revision']+'`.','',
                'Fill in the results below on this Mac. Save this file; there is no need to copy answers to another computer or this chat. '
                'I can collect the three local sheets later. It stays out of GitHub. '
                'Do not put passwords or keys in it. If an updated test ID appears again, '
                'use its last section; previous answers are retained.','']
            for heading,key in (('Before starting','notes'),('Already confirmed — no repeat needed','already_verified'),
                                ('Waiting for preparation or another tester','not_ready')):
                additions+=['## '+heading,'']+['- '+note for note in value[key]]+['']
        added=[]
        for test in value['tests']:
            begin,end,section=block(test)
            if begin in existing and end in existing[existing.index(begin):]:continue
            additions.append(section);added.append(test['id'])
        if additions:
            data=(('\n\n' if original else '')+'\n'.join(additions)).encode('utf-8')
            if len(original)+len(data)>2*1024**2:raise ValueError('Test sheet exceeds size limit')
            stream.seek(0,os.SEEK_END)
            stream.write(data)
            stream.flush();os.fsync(stream.fileno())
        os.fchmod(stream.fileno(),0o600)
    return dict(machine=machine,added=added,existing_answers_preserved=True)


def busy(root=ROOT):
    path=root/'benchmarks/gemma_mtp/app-server.lock'
    try:descriptor=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    except FileNotFoundError:return False
    with os.fdopen(descriptor,'rb') as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):raise ValueError('Invalid model lock')
        try:fcntl.flock(stream,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:return True
        return False


def unique(pairs):
    result={}
    for key,value in pairs:
        if key in result:raise ValueError('Duplicate test-plan key')
        result[key]=value
    return result


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan',type=Path);parser.add_argument('--machine',choices=sorted(MACHINES))
    parser.add_argument('--status',action='store_true')
    args=parser.parse_args(argv)
    if args.status:
        if args.plan or args.machine:parser.error('--status does not prepare a sheet')
        active=busy();print('Model work is active; wait before timing tests.' if active else
            'No local model task currently holds the lock. Also check that your selected worker is available.')
        return 2 if active else 0
    if not args.plan or not args.machine:parser.error('--plan and --machine are required')
    if args.plan.stat().st_size>128*1024:raise ValueError('Bounded test plan required')
    def reject(value):raise ValueError('Non-finite test-plan number')
    plan=json.loads(args.plan.read_text(),object_pairs_hook=unique,parse_constant=reject)
    print(json.dumps(prepare(plan,args.machine)))
    return 0


if __name__=='__main__':raise SystemExit(main())
