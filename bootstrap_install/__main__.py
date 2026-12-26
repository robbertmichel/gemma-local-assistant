"""Prepare private bootstrap metadata, inspect a plan or approve a source-only copy."""

import argparse
from pathlib import Path
import platform
import subprocess

from .manifest import read
from .plan import installation
from .prepare import prepare,write_private

ROOT=Path(__file__).resolve().parents[1]


def hardware():
    system=platform.system();memory=0
    if system=='Darwin':
        try:
            value=subprocess.check_output(['/usr/sbin/sysctl','-n','hw.memsize'],text=True,
                                          stderr=subprocess.DEVNULL,timeout=3).strip()
            if value.isdigit():memory=int(value)
        except (OSError,subprocess.SubprocessError):pass
    return {'system':system,'architecture':platform.machine(),'memory_bytes':memory}


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--prepare',action='store_true',help='Use this fully installed host and its public host key')
    mode.add_argument('--plan',type=Path,help='Read a private gemma-bootstrap.json; no installation')
    mode.add_argument('--fetch',type=Path,help='Copy pinned source using existing SSH access; no installation')
    mode.add_argument('--bundle',type=Path,help='Package matching private metadata into a source-only .app preview')
    parser.add_argument('--approve-source-copy',action='store_true',help='Explicitly approve source transfer only')
    parser.add_argument('--state',type=Path,help='Private resume state outside the destination; --fetch only')
    parser.add_argument('--output',type=Path,help='Fresh private artifact inside this checkout .native-runtime')
    parser.add_argument('--destination',type=Path,help='Proposed fresh destination checkout')
    parser.add_argument('--known-hosts',type=Path,help='Proposed temporary pinned-trust file outside the new checkout')
    parser.add_argument('--mode',choices=('full','core'))
    parser.add_argument('--host',help='This host SSH address; otherwise reuse its saved return address')
    parser.add_argument('--public-key',type=Path)
    args=parser.parse_args(argv)
    try:
        if not args.fetch and (args.approve_source_copy or args.state is not None):
            parser.error('--approve-source-copy and --state belong to --fetch')
        if args.bundle:
            if any(value is not None for value in (args.destination,args.known_hosts,args.host,args.mode,args.public_key)):
                parser.error('--bundle accepts only metadata and --output')
            if args.output is None:parser.error('--bundle requires a fresh private --output ending in .app')
            from .bundle import build
            build(ROOT,args.bundle.expanduser(),args.output.expanduser())
            print('Prepared a private source-only app preview. No app launched, installer run or keys enrolled.')
            return 0
        if args.prepare:
            if args.destination is not None or args.known_hosts is not None:
                parser.error('--destination and --known-hosts belong to --plan')
            from gemma_config import config_path,load,setting
            if not config_path().is_file() or load(config_path()).getboolean('installation','core_only'):
                raise ValueError('Complete a full-feature installation on this source Mac first')
            host=args.host or setting('helper','client_address')
            if not host:raise ValueError('Save this Mac return SSH address with configure_helper.py first')
            output=args.output or ROOT/'.native-runtime/bootstrap/gemma-bootstrap.json'
            prepare(ROOT,output,host,args.mode or 'full',args.public_key or Path('/etc/ssh/ssh_host_ed25519_key.pub'))
            print('Prepared private bootstrap metadata. No SSH login, installation or key enrolment performed.')
        else:
            if args.host is not None or args.public_key is not None or args.mode is not None:
                parser.error('--host, --public-key and --mode belong to --prepare')
            if args.destination is None:parser.error('--plan/--fetch requires an absolute --destination')
            target=args.destination.expanduser()
            if args.fetch:
                if args.output is not None or args.known_hosts is not None:
                    parser.error('--fetch records private resume state; --output/--known-hosts belong to planning')
                from .fetch import fetch
                fetch(read(args.fetch.expanduser()),target,
                      (args.state or ROOT/'.native-runtime/bootstrap/fetch-state').expanduser(),
                      hardware(),approved=args.approve_source_copy)
                print('Pinned source ready. No installer started and no SSH keys enrolled.')
                return 0
            if target.exists() or target.is_symlink():raise ValueError('Choose a fresh destination; existing checkouts are preserved')
            destination=str(target)
            trust=str((args.known_hosts or ROOT/'.native-runtime/bootstrap/known_hosts').expanduser())
            result=installation(read(args.plan.expanduser()),destination,trust,hardware())
            output=args.output or ROOT/'.native-runtime/bootstrap/plan-first.json'
            write_private(ROOT,output,result)
            print('Wrote a private plan only. No checkout, installation or key enrolment performed.')
    except ModuleNotFoundError:
        parser.error('Run --prepare with .venv-app/bin/python on the installed source Mac')
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as error:
        parser.error(str(error))
    return 0


if __name__=='__main__':raise SystemExit(main())
