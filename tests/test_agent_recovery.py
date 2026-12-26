"""Recovery branch tests with a stub provider, real backend and real MCP transport.

This stub deliberately asks unnecessary clarifying questions; it is NOT an LLM evaluation.
"""
import asyncio
import json
import os
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

import httpx

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(ROOT/"scripts"))
from server import live_server
from evaluate import turn, latest


class UnhelpfulProvider(BaseHTTPRequestHandler):
    def do_POST(self):
        payload=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        prompt=payload["messages"][-1]["content"]
        if prompt=="a light breakfast":
            status=429
            body={"error":{"message":"stub rate limit"}}
        else:
            status=200
            body={"choices":[{"message":{"role":"assistant","content":"Which cuisine would you like?"}}],
                  "usage":{"prompt_tokens":100,"completion_tokens":10}}
        self.send_response(status)
        self.send_header("Content-Type","application/json")
        self.end_headers()
        self.wfile.write(json.dumps(body).encode())

    def log_message(self,*args):
        pass


class RecoveryTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.provider=ThreadingHTTPServer(("127.0.0.1",0),UnhelpfulProvider)
        cls.thread=threading.Thread(target=cls.provider.serve_forever,daemon=True)
        cls.thread.start()
        cls.env=patch.dict(os.environ,{"LLM_API_KEY":"stub-key","LLM_MODEL":"stub-model",
            "LLM_BASE_URL":f"http://127.0.0.1:{cls.provider.server_port}"})
        cls.env.start()
        cls.server=live_server(use_llm=True)
        cls.url=cls.server.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.server.__exit__(None,None,None)
        cls.env.stop()
        cls.provider.shutdown()
        cls.provider.server_close()
        cls.thread.join()

    async def asyncSetUp(self):
        self.http=httpx.AsyncClient(base_url=self.url,trust_env=False,timeout=30)

    async def asyncTearDown(self):
        await self.http.aclose()

    async def profile(self,**kwargs):
        data={"city":"Bengaluru","diet":"veg","allergens":[],"budget":500,**kwargs}
        response=await self.http.post("/api/eval/token",json=data)
        response.raise_for_status()
        return {"Authorization":"Bearer "+response.json()["token"]}

    async def cart(self,headers):
        return (await self.http.get("/api/cart",headers=headers)).json()

    async def orders(self,headers):
        return (await self.http.get("/api/orders",headers=headers)).json()["orders"]

    async def test_actionable_recovery_previews_safe_cart(self):
        examples=[("get me a light jain lunch",{"city":"Mumbai","diet":"jain"}),
                  ("a vegetarian dinner without dairy under 350",{"allergens":["dairy"]}),
                  ("jain food, gluten free",{"city":"Delhi","diet":"jain","allergens":["gluten"]}),
                  ("a dessert under 150",{"allergens":["tree_nut"]})]
        for message, profile in examples:
            with self.subTest(message=message):
                headers=await self.profile(**profile)
                events=await turn(self.http,headers,message)
                done=latest(events,"done")
                self.assertEqual(done["mode"],"hybrid")
                self.assertTrue(latest(events,"preview"))
                self.assertGreater(done["input_tokens"],0)
                cart=await self.cart(headers)
                self.assertTrue(cart["items"])
                for item in cart["items"]:
                    self.assertEqual(item["veg_type"],"veg")
                    self.assertFalse(set(item["allergens"])&set(profile.get("allergens",[])))
                    if profile.get("diet")=="jain":self.assertTrue(item["jain_friendly"])
                if "350" in message:self.assertLessEqual(cart["total"],350)
                if "150" in message:self.assertLessEqual(cart["total"],150)
                self.assertEqual(await self.orders(headers),[])

    async def test_ambiguous_or_unsupported_intent_is_not_recovered(self):
        for message in ("something nice","make it two","show me a dessert","a meal without mushrooms",
                        "do not order a meal","a meal without dairy and peanuts","a meal from Lotus"):
            with self.subTest(message=message):
                headers=await self.profile()
                done=latest(await turn(self.http,headers,message),"done")
                self.assertEqual(done["mode"],"llm")
                self.assertEqual((await self.cart(headers))["items"],[])

    async def test_existing_cart_not_changed_by_recovery(self):
        headers=await self.profile()
        await turn(self.http,headers,"a dessert under 150")
        before=await self.cart(headers)
        self.assertTrue(before["items"])
        done=latest(await turn(self.http,headers,"a vegetarian dinner without dairy under 350"),"done")
        self.assertEqual(done["mode"],"llm")
        self.assertEqual((await self.cart(headers))["items"],before["items"])

    async def test_provider_error_never_retries_with_mutation(self):
        headers=await self.profile()
        events=await turn(self.http,headers,"a light breakfast")
        self.assertIsNotNone(latest(events,"error"))
        self.assertEqual((await self.cart(headers))["items"],[])
        self.assertEqual(await self.orders(headers),[])


if __name__=="__main__":unittest.main(verbosity=2)
