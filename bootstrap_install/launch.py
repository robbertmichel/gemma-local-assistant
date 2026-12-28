"""Terminal confirmation for the source-only bootstrap app preview."""

import hashlib
import json
from pathlib import Path
import subprocess

from .bundle import verify
from .commands import TransferError
from .fetch import fetch
from .plan import installation


def run(bundle,*,ask=input,tell=print,facts=None,home=None):
    source=verify(bundle)
    if facts is None:
        from .__main__ import hardware
        facts=hardware()
    home=Path.home() if home is None else Path(home)
    signature=hashlib.sha256(json.dumps(source,sort_keys=True).encode()).hexdigest()
    state=home/'Library/Application Support/Gemma Bootstrap'/signature
    default=home/'GitHub/gemma-new'
    tell('Gemma source setup preview: copies code using existing SSH key access.')
    tell('Source: '+source['host'])
    tell('Pinned version: '+source['commit'])
    tell('Host public fingerprint: '+source['fingerprint'])
    tell('Check these details against your first Mac before continuing.')
    try:
        entered=ask('Destination ['+str(default)+']: ').strip()
        destination=Path(entered).expanduser() if entered else default
        plan=installation(source,str(destination),str(state/'known-hosts-preview'),facts)
        tell('Planned profile: '+plan['profile']+'. Installers are not run by this preview.')
        tell('Existing folders require a matching receipt; local work is preserved.')
        if ask('Type COPY to approve this source copy: ').strip()!='COPY':
            tell('Source copy not approved.');return {'stage':'declined'}
    except EOFError:
        tell('Source copy not approved.');return {'stage':'declined'}
    result=_copy_with_retry(source,destination,state,facts,ask,tell)
    if result['stage']=='retry-pending':return result
    tell('Pinned source ready. No installer started and no SSH keys enrolled.')
    tell('Keep the resume state at: '+str(state))
    return result


def _copy_with_retry(source,destination,state,facts,ask,tell):
    for attempt in range(1,4):
        try:return fetch(source,destination,state,facts,approved=True)
        except (TransferError,subprocess.TimeoutExpired) as error:
            tell('Source copy did not finish: '+str(error))
            tell('Keep the destination and resume folder: '+str(state))
            tell('Check that your first Mac is awake and SSH key access works. '
                 'If its fingerprint changed, verify it on that Mac; do not bypass the check.')
            if attempt==3:break
            try:answer=ask('Type RETRY to try this same pinned copy again, or press Enter to stop: ')
            except EOFError:break
            if answer.strip()!='RETRY':break
    tell('Setup paused. Reopen this app with the same destination to resume; '
         'no installer started and no SSH keys enrolled.')
    return {'stage':'retry-pending','attempts':attempt,'installer_started':False,'keys_enrolled':False}


def main():
    try:
        result=run(Path(__file__).resolve().parents[3])
        return 0 if result.get('stage') in {'source-ready','declined'} else 1
    except KeyboardInterrupt:
        print('Setup stopped. Retained partial transfers can be resumed.');return 130
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as error:
        print('Setup could not finish: '+str(error));return 1


if __name__=='__main__':raise SystemExit(main())
