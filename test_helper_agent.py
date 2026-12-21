"""MCP must keep local SSH-agent access without inheriting unrelated secrets."""

import os
from pathlib import Path
import sys
import tempfile
import tomllib
import unittest
from unittest.mock import patch

from configure_helper import launcher_settings,register,stdio_environment
from helper_check import exercise


class AgentEnvironmentTest(unittest.IsolatedAsyncioTestCase):
    async def test_real_mcp_child_receives_agent_but_not_unrelated_secret(self):
        script='''import os
from mcp.server.fastmcp import FastMCP
mcp=FastMCP("Synthetic agent check")
@mcp.tool()
def helper_status():
    return {"ready":os.environ.get("SSH_AUTH_SOCK")=="/tmp/synthetic-agent.sock","model":"synthetic"}
@mcp.tool()
def review_excerpt(question:str,excerpt:str):
    return {"answer":"4","unrelated_secret_present":"GEMMA_TEST_SECRET" in os.environ}
mcp.run(transport="stdio")
'''
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'agent_probe.py';path.write_text(script)
            settings={'command':sys.executable,'args':[str(path)]}
            with patch.dict(os.environ,SSH_AUTH_SOCK='/tmp/synthetic-agent.sock',GEMMA_TEST_SECRET='do-not-forward'), \
                 patch('configure_helper.connection',return_value=settings):
                self.assertEqual(stdio_environment(),{'SSH_AUTH_SOCK':'/tmp/synthetic-agent.sock'})
                result=await exercise()
            self.assertTrue(result['arithmetic_preserved'])
            self.assertFalse(result['synthetic_answer']['unrelated_secret_present'])

    def test_codex_refresh_keeps_existing_forwarded_names_and_uses_no_socket_path(self):
        settings=launcher_settings()
        self.assertEqual(settings['env_vars'],['SSH_AUTH_SOCK'])
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'config.toml'
            old=dict(settings,env_vars=['CUSTOM_HELPER_SETTING'])
            register(path,old)
            register(path,settings,replace_owned=True)
            updated=tomllib.loads(path.read_text())['mcp_servers']['gemma_helper']
            self.assertEqual(updated['env_vars'],['CUSTOM_HELPER_SETTING','SSH_AUTH_SOCK'])
            self.assertNotIn('/tmp/synthetic-agent.sock',path.read_text())
