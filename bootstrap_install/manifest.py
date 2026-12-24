"""Strict public-key metadata for a private bootstrap; Python 3.9 stdlib only."""

import base64
import binascii
import hashlib
import json
from pathlib import Path,PurePosixPath
import re

FIELDS={'schema','host','project','commit','public_key','fingerprint','mode'}
MAX_BYTES=8192


def fingerprint(public_key):
    if type(public_key) is not str or len(public_key)>256:
        raise ValueError('Provide the host ED25519 public key, never a private key')
    parts=public_key.split(' ')
    if len(parts)!=2 or parts[0]!='ssh-ed25519':
        raise ValueError('Use the ED25519 public key without comments or options')
    try:blob=base64.b64decode(parts[1],validate=True)
    except (binascii.Error,ValueError):raise ValueError('Invalid public key encoding') from None
    prefix=b'\x00\x00\x00\x0bssh-ed25519\x00\x00\x00\x20'
    if len(blob)!=len(prefix)+32 or not blob.startswith(prefix):
        raise ValueError('Invalid ED25519 public key structure')
    return 'SHA256:'+base64.b64encode(hashlib.sha256(blob).digest()).decode('ascii').rstrip('=')


def validate(value):
    if type(value) is not dict or set(value)!=FIELDS:
        raise ValueError('Bootstrap metadata has missing or unknown fields')
    if type(value['schema']) is not int or value['schema']!=1:
        raise ValueError('Unsupported bootstrap schema')
    host=value['host']
    if (type(host) is not str or len(host)>255 or not re.fullmatch(
            r'(?:[A-Za-z0-9_][A-Za-z0-9_.-]*@)?[A-Za-z0-9][A-Za-z0-9_.-]*',host)):
        raise ValueError('Use an SSH user@hostname, IP address or configured alias')
    project=value['project']
    if (type(project) is not str or not project or len(project)>1024
            or not PurePosixPath(project).is_absolute() or '..' in PurePosixPath(project).parts
            or any(ord(char)<32 or ord(char)==127 for char in project)):
        raise ValueError('Use an absolute host checkout path without traversal or control characters')
    commit=value['commit']
    if type(commit) is not str or not re.fullmatch(r'(?:[0-9a-f]{40}|[0-9a-f]{64})',commit):
        raise ValueError('Pin the complete committed Git object ID')
    if type(value['fingerprint']) is not str or value['fingerprint']!=fingerprint(value['public_key']):
        raise ValueError('Host public key does not match the recorded fingerprint')
    if type(value['mode']) is not str or value['mode'] not in {'full','core'}:
        raise ValueError('Choose full or core installation')
    return {key:value[key] for key in FIELDS}


def _unique(pairs):
    result={}
    for key,value in pairs:
        if key in result:raise ValueError('Duplicate bootstrap metadata field')
        result[key]=value
    return result


def read(path):
    with Path(path).open('rb') as stream:body=stream.read(MAX_BYTES+1)
    if not body or len(body)>MAX_BYTES:raise ValueError('Invalid bootstrap metadata size')
    def constant(_):raise ValueError('Non-finite bootstrap metadata')
    return validate(json.loads(body,object_pairs_hook=_unique,parse_constant=constant))
