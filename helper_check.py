"""Local rollout check; private connection results are never written to Git."""

import argparse
import asyncio
import json

from gemma_config import ROOT,setting
from helper_presence import local_status,probe


async def exercise() -> dict:
    from configure_helper import connection,stdio_environment
    from mcp import ClientSession,StdioServerParameters
    from mcp.client.stdio import stdio_client
    settings=connection(setting('helper','ssh_host') or None,setting('helper','ssh_project') or None)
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
            return {'ready':True,'model':status['model'],'synthetic_answer':result,
                    'arithmetic_preserved':'4' in result['answer']}


def main() -> int:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--exercise',action='store_true',help='Also run a synthetic MCP review; requires installed MCP client package')
    args=parser.parse_args()
    host=setting('helper','ssh_host')
    if host:
        result=probe({'id':'configured-host','address':host,
                      'project':setting('helper','ssh_project'),'label':'Configured Gemma host'})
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
            result['mcp_trial']=asyncio.run(asyncio.wait_for(exercise(),timeout=120))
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
