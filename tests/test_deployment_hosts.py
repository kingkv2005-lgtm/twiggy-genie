"""Check Render-style exact Host validation over actual MCP HTTP, without using Render."""
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlparse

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
        # Simulate a stale, incorrect MCP_INTERNAL_URL copied from a local .env.
        cls.server=live_server(mcp_override="http://127.0.0.1:1/mcp")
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

    async def test_render_internal_chat_ignores_stale_local_port(self):
        async with httpx.AsyncClient(base_url=self.url,trust_env=False,timeout=30) as http:
            health=(await http.get("/api/health")).json()
            self.assertEqual(health["mcp_internal_port"],urlparse(self.url).port)
            self.assertEqual(health["database_backend"],"sqlite" if not os.getenv("TEST_DATABASE_URL") else "postgresql")
            r=await http.post("/api/eval/token",json={"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500})
            r.raise_for_status()
            headers={"Authorization":"Bearer "+r.json()["token"]}
            r=await http.post("/api/chat",headers=headers,json={"message":"order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian"})
            r.raise_for_status()
            self.assertIn("event: preview",r.text)
            self.assertNotIn("event: error",r.text)
            self.assertEqual((await http.get("/api/orders",headers=headers)).json()["orders"],[])

