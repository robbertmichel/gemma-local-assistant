"""Choose a model host using private saved facts; never ask for known self facts."""

import getpass
import socket
from uuid import NAMESPACE_DNS, uuid5

from gemma_config import setting
from helper_config import directory


def known_hosts() -> list[dict]:
    own=setting('helper','client_address')
    identifier=setting('helper','client_id')
    hosts={row['address']:row for row in directory()
           if row.get('address')!=own and row.get('id')!=identifier}
    saved=setting('helper','ssh_host')
    if saved and saved not in hosts:
        hosts[saved]={'id':str(uuid5(NAMESPACE_DNS,saved)), 'address':saved,
                      'project':setting('helper','ssh_project'),'label':'Saved model host'}
    return list(hosts.values())


def choose_host(args,hosts: list[dict]) -> None:
    print('Choose the computer that will run the model:')
    print('  1. This computer (local model)')
    for number,row in enumerate(hosts,2):
        print(f"  {number}. {row.get('label','Known computer')} (SSH)")
    new=len(hosts)+2
    print(f'  {new}. Add another SSH host')
    while True:
        choice=input('Select a number (or local/new): ').strip().lower()
        if choice=='local': choice='1'
        if choice in {'new','ssh'}: choice=str(new)
        if choice.isdigit() and 1<=int(choice)<=new: break
        print('Choose one of the listed model hosts.')
    number=int(choice)
    override=args.remote_root
    args.local=number==1
    if args.local:
        args.ssh_host=None;args.remote_root=None
    elif number==new:
        args.ssh_host=input('Model host SSH address (user@host): ').strip()
        args.remote_root=override
    else:
        row=hosts[number-2]
        args.ssh_host=row['address'];args.remote_root=override or row.get('project') or None


def choose_connection(args,*,interactive: bool) -> bool:
    hosts=known_hosts()
    saved_host=setting('helper','ssh_host')
    if not args.ssh_host and not args.local:
        if not interactive:
            print('Optional shared RAG: rerun configure_helper.py --install interactively; no connection assumed.')
            return False
        remembered=bool(setting('helper','client_id') or saved_host)
        if remembered and not getattr(args,'choose_host',False):
            args.local=not bool(saved_host)
            args.ssh_host=saved_host or None
            args.remote_root=setting('helper','ssh_project') or None
            print('Using the saved model host. Use --choose-host to select another computer.')
        else:
            if not remembered and not getattr(args,'choose_host',False):
                if input('Use Gemma RAG/review assistance? [y/N] ').strip().lower() not in {'y','yes'}:
                    return False
            choose_host(args,hosts)
    if not args.local and not args.remote_root:
        row=next((row for row in hosts if row['address']==args.ssh_host),{})
        args.remote_root=row.get('project') or None
        if not args.remote_root:
            if not interactive: raise ValueError('Provide --remote-root for an unknown host checkout')
            args.remote_root=input('Checkout path on the selected model host: ').strip()
    if not args.client_address:
        saved=setting('helper','client_address')
        args.client_address=saved or getpass.getuser()+'@'+socket.getfqdn()
        print('Using the saved return address.' if saved else 'Return address detected automatically.')
    return True
