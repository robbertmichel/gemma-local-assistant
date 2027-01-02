"""Experimental parameters live in the isolated private gemma.ini."""
import configparser
from pathlib import Path
from large_trial.core import ROOT,pins

DEFAULTS={'metal_budget':'auto','output_tokens':'6144','response_seconds':'600','attempts':'3'}


def settings(root=ROOT):
    config=configparser.ConfigParser(interpolation=None)
    config.read(root/'gemma.ini')
    if ('large_trial' not in config or dict(config['large_trial'])!=DEFAULTS
            or config['installation']['profile']!='full'
            or config.getboolean('programmer','enabled')):
        raise ValueError('Unqualified Large trial settings; production worker must stay disabled')
    row=config['programmer'];qwen=pins()['qwen']
    expected=dict(model=qwen['weights']['repository']+':UD-Q4_K_M',
        revision=qwen['weights']['revision'],draft=qwen['draft']['repository'],
        draft_revision=qwen['draft']['revision'],context='16384',reasoning_effort='low')
    if any(row[key]!=value for key,value in expected.items()):
        raise ValueError('Trial model/context/thinking differs from pinned plan')
    result=dict(expected,metal_bytes=config['large_trial']['metal_budget'],context=16384,
        response_seconds=int(config['large_trial']['response_seconds']),
        output_tokens=int(config['large_trial']['output_tokens']))
    for key in ('package','cache','data'):
        path=Path(row[key]);result[key]=path if path.is_absolute() else root/path
    return result
