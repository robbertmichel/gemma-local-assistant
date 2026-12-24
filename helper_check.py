"""Local rollout check; private connection results are never written to Git."""

import argparse
import asyncio
import json

from gemma_config import ROOT,setting
from helper_presence import local_status,probe


async def exercise(*, local=False, host=None, remote_root=None) -> dict:
    from configure_helper import connection,stdio_environment
    from mcp import ClientSession,StdioServerParameters
    from mcp.client.stdio import stdio_client
    settings=connection(None if local else host or setting('helper','ssh_host') or None,
                        None if local else remote_root or setting('helper','ssh_project') or None)
    def unpack(result):
        if result.isError:raise RuntimeError('Helper call failed; inspect local logs/settings')
        return result.structuredContent or json.loads(next(b.text for b in result.content if b.type=='text'))
    async with stdio_client(StdioServerParameters(command=settings['command'],args=settings['args'],
                                                 cwd=settings.get('cwd'),env=stdio_environment())) as (read,write):
        async with ClientSession(read,write) as session:
            await session.initialize()
            status=unpack(await session.call_tool('helper_status',{}))
            if not status['ready']:raise RuntimeError('Host model inactive; start helper_host.py first')
            result=unpack(await session.call_tool('review_excerpt',{
                'question':'What does this function return? Reply briefly.',
                'excerpt':'def answer():\n    return2+2\n'.replace('return2','return 2')}))
            actual_model=result.get('model',status['model'])
            if not isinstance(actual_model,str) or not actual_model.strip() or len(actual_model)>200:
                raise RuntimeError('Invalid helper model identity')
            return {'ready':True,'model':actual_model,'synthetic_answer':result,
                    'arithmetic_preserved':'4' in result['answer']}


def main() -> int:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--exercise',action='store_true',help='Also run a synthetic MCP review; requires installed MCP client package')
    target=parser.add_mutually_exclusive_group()
    target.add_argument('--local',action='store_true',help='Check this computer own selected model, ignoring the saved remote default')
    target.add_argument('--peer',help='Check a registered peer ID without changing the saved default')
    parser.add_argument('--list-peers',action='store_true',help='List registered IDs/labels without displaying SSH destinations')
    args=parser.parse_args()
    from helper_setup import known_hosts
    rows=known_hosts()
    if args.list_peers:
        for row in rows:print(row['id']+': '+row.get('label','Gemma computer'))
        return 0
    selected=next((row for row in rows if row['id']==args.peer),None) if args.peer else None
    if args.peer and not selected:parser.error('Select a registered ID from --list-peers')
    host='' if args.local else selected['address'] if selected else setting('helper','ssh_host')
    root=selected.get('project') if selected else setting('helper','ssh_project')
    if host:
        result=probe({'id':'configured-host','address':host,
                      'project':root,'label':'Selected Gemma peer'})
    else:
        result=dict(local_status(),id='local',label='This computer')
    output=ROOT/'.native-runtime/gemma-helper/connection-check.json'
    output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(json.dumps(result,indent=2)+'\n')
    if not result.get('available'):
        print('Connection pending. Ensure the host is awake, Remote Login permits your account, '
              'and a normal SSH login plus BatchMode key/agent login succeeds. Full Disk Access stays OFF.')
        print('Settings/results remain local in ignored gemma.ini and .native-runtime/.')
        return 1
    if result.get('setup_pending'):
        print('SSH reachable; finish helper installation/checkout registration on that computer.')
        return 1
    if not result.get('ready'):
        print('Computer reachable; Gemma text service inactive. Start helper_host.py on that computer.')
        return 1
    if args.exercise:
        try:
            result['mcp_trial']=asyncio.run(asyncio.wait_for(
                exercise(local=args.local,host=host or None,remote_root=root),timeout=120))
            result['model']=result['mcp_trial']['model']
            if 'backend' in result['mcp_trial']['synthetic_answer']:
                result['backend']=result['mcp_trial']['synthetic_answer']['backend']
            output.write_text(json.dumps(result,indent=2)+'\n')
            if not result['mcp_trial']['arithmetic_preserved']:return 1
        except Exception as exc:
            result['mcp_error']=type(exc).__name__
            output.write_text(json.dumps(result,indent=2)+'\n')
            print('MCP exercise failed; inspect the local connection settings and model service.')
            return 1
    print('Gemma helper host reachable and ready. Restart Codex to discover the configured MCP tools.')
    return 0


if __name__=='__main__':raise SystemExit(main())
