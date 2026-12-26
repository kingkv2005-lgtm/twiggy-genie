"""Check Render-style exact Host validation over actual MCP HTTP, without using Render."""
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.server import live_server


class DeploymentHostTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.host="twiggy-test.onrender.com"
        cls.env=patch.dict(os.environ,{"RENDER_EXTERNAL_URL":"https://"+cls.host})
        cls.env.start()
        cls.server=live_server()
        cls.url=cls.server.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.server.__exit__(None,None,None)
        cls.env.stop()

    async def test_render_host_with_valid_token(self):
        async with httpx.AsyncClient(base_url=self.url,trust_env=False) as http:
            r=await http.post("/api/eval/token",json={"diet":"veg","allergens":[],"city":"Chennai","budget":500})
            r.raise_for_status()
            token=r.json()["token"]
        for host in (self.host,self.host+":443"):
            headers={"Authorization":"Bearer "+token,"Host":host}
            async with httpx.AsyncClient(headers=headers,trust_env=False) as http:
                async with streamable_http_client(self.url+"/mcp",http_client=http) as (rd,wr,_):
                    async with ClientSession(rd,wr) as session:
                        await session.initialize()
                        self.assertEqual(len((await session.list_tools()).tools),8)
                        self.assertFalse((await session.call_tool("view_cart",{})).isError)
                bad=await http.post(self.url+"/mcp",headers={"Host":"untrusted.example.test","Accept":"application/json, text/event-stream"},
                    json={"jsonrpc":"2.0","method":"tools/list","id":1})
                self.assertEqual(bad.status_code,421)
                self.assertIn("Invalid Host",bad.text)

