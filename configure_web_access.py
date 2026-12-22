"""Set this computer's Gemma browser password locally; never pass it as an argument."""

import argparse
import configparser
import fcntl
import getpass
import os
from pathlib import Path
import secrets
import sys
import tempfile

from werkzeug.security import check_password_hash,generate_password_hash
from gemma_config import ROOT,TEMPLATE,config_path,load,validate


def set_password(path: Path,password: str) -> None:
    if not 12<=len(password)<=512:
        raise ValueError('Use a password or passphrase of12–512characters')
    store=ROOT/'.native-runtime/gemma-helper';store.mkdir(parents=True,exist_ok=True)
    with (store/'ini.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        config=configparser.ConfigParser(interpolation=None)
        with TEMPLATE.open() as stream:config.read_file(stream)
        if path.exists():
            with path.open() as stream:config.read_file(stream)
        config['web'].update(password_hash=generate_password_hash(password,method='scrypt'),
            session_secret=secrets.token_urlsafe(48),
            instance_id=config['web']['instance_id'] or secrets.token_hex(8))
        validate(config);path.parent.mkdir(parents=True,exist_ok=True)
        temporary=None
        try:
            with tempfile.NamedTemporaryFile(mode='w',dir=path.parent,delete=False) as stream:
                temporary=Path(stream.name);config.write(stream);stream.flush();os.fsync(stream.fileno())
            temporary.chmod(0o600);temporary.replace(path)
        finally:
            if temporary:temporary.unlink(missing_ok=True)
            load.cache_clear()


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    action=parser.add_mutually_exclusive_group()
    action.add_argument('--status',action='store_true',help='Report setup status without displaying credentials')
    action.add_argument('--install',action='store_true',help='Preserve existing setup; prompt only in an interactive installer')
    action.add_argument('--verify',action='store_true',help='Privately check the saved password without changing settings')
    args=parser.parse_args();path=config_path()
    configured=bool(load(path)['web']['password_hash'])
    if args.status:
        print('Browser password configured.' if configured else 'Browser access locked: set a local password first.')
        return
    if args.install and configured:return
    if not sys.stdin.isatty():
        if args.install:
            print('Browser access stays locked. In Terminal run: .venv-app/bin/python configure_web_access.py')
            return
        parser.error('Run in an interactive Terminal; passwords are never accepted as command-line arguments')
    if args.verify:
        if not configured:
            print('No browser password is saved in this configuration.')
            raise SystemExit(1)
        password=getpass.getpass('Enter your saved Gemma browser password: ')
        try:valid=len(password)<=512 and check_password_hash(load(path)['web']['password_hash'],password)
        except ValueError:valid=False
        print('Password matches the saved browser password.' if valid else 'Password does not match the saved browser password.')
        if not valid:raise SystemExit(1)
        return
    password=getpass.getpass('Choose a Gemma browser password (at least12characters): ')
    if password!=getpass.getpass('Repeat the password: '):parser.error('Passwords do not match')
    try:set_password(path,password)
    except ValueError as exc:parser.error(str(exc))
    print('Browser password saved privately. Restart Gemma to apply it; existing browser sessions will need to sign in again.')


if __name__=='__main__':main()
