"""Authenticated SSH registration; private peer addresses stay in gemma.ini."""

import json
import sys

from gemma_config import ROOT, setting
from helper_config import directory, save


def main() -> None:
    raw = sys.stdin.read(4097)
    if len(raw)>4096: raise ValueError('Peer registration is too large')
    data = json.loads(raw)
    save(peers=[data])
    identifier = setting('helper','client_id')
    local_address = setting('helper','client_address')
    local = ([{'id':identifier, 'address':local_address, 'project':str(ROOT), 'label':'Gemma host'}]
             if identifier and local_address else [])
    print(json.dumps({'registered':True, 'peers':directory()+local}))


if __name__=='__main__':main()
