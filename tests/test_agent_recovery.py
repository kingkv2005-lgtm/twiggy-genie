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
        prompt=next(m["content"] for m in reversed(payload["messages"]) if m["role"]=="user")
        retry_after=None
        status=200
        body={"choices":[{"message":{"role":"assistant","content":"Which cuisine would you like?"}}],
              "usage":{"prompt_tokens":100,"completion_tokens":10}}
        if prompt=="a light breakfast":
            status=503
            body={"error":{"message":"stub unavailable"}}
        elif prompt in ("get me a vegetarian lunch","dinner from unknown restaurant"):
            status=429
            retry_after="3600"
            body={"error":{"message":"stub daily limit"}}
        elif prompt=="a vegetarian dinner under 300" and not getattr(self.server,"retried",False):
            self.server.retried=True
            status=429
            retry_after="0.01"
            body={"error":{"message":"stub short rate limit"}}
        elif prompt in ("a vegetarian meal under 300","order two Mysore Masala Dosas"):
            step=sum(m["role"]=="tool" for m in payload["messages"])
            actions=[("search_restaurants",{"dish_name":"Mysore Masala Dosa","max_price":300}),
                     ("get_menu",{"restaurant_id":"R085","dish_name":"Mysore Masala Dosa","max_price":300}),
                     ("add_to_cart",{"dish_id":"D2114","quantity":1 if prompt.startswith("a ") else 2})]
            if step<len(actions):
                name,args=actions[step]
                body["choices"][0]["message"]={"role":"assistant","content":None,
                    "tool_calls":[{"id":f"call_{step}","type":"function",
                    "function":{"name":name,"arguments":json.dumps(args)}}]}
            else:
                status=429
                retry_after="3600"
                body={"error":{"message":"stub rate limit after cart write"}}
        self.send_response(status)
        self.send_header("Content-Type","application/json")
        if retry_after is not None:self.send_header("Retry-After",retry_after)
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

    async def test_daily_limit_uses_labelled_safe_recovery(self):
        headers=await self.profile()
        events=await turn(self.http,headers,"get me a vegetarian lunch")
        done=latest(events,"done")
        self.assertEqual(done["mode"],"rate_limited_hybrid")
        self.assertEqual(done["provider_rate_limits"],1)
        self.assertEqual(done["provider_retries"],0)
        self.assertIsNotNone(latest(events,"preview"))
        self.assertIsNone(latest(events,"error"))
        self.assertTrue(all(i["veg_type"]=="veg" for i in (await self.cart(headers))["items"]))
        self.assertEqual(await self.orders(headers),[])

    async def test_short_rate_limit_retries_completion_only(self):
        headers=await self.profile()
        events=await turn(self.http,headers,"a vegetarian dinner under 300")
        done=latest(events,"done")
        self.assertEqual(done["mode"],"hybrid")
        self.assertEqual(done["provider_rate_limits"],1)
        self.assertEqual(done["provider_retries"],1)
        self.assertIsNotNone(latest(events,"provider_wait"))
        self.assertIsNotNone(latest(events,"preview"))
        self.assertLessEqual((await self.cart(headers))["total"],300)
        self.assertEqual(await self.orders(headers),[])

    async def test_rate_limit_does_not_guess_unsupported_request(self):
        headers=await self.profile()
        events=await turn(self.http,headers,"dinner from unknown restaurant")
        self.assertEqual(latest(events,"done")["mode"],"llm")
        self.assertIsNotNone(latest(events,"error"))
        self.assertEqual((await self.cart(headers))["items"],[])
        self.assertEqual(await self.orders(headers),[])

    async def test_simple_add_previews_without_extra_provider_call(self):
        headers=await self.profile()
        events=await turn(self.http,headers,"a vegetarian meal under 300")
        done=latest(events,"done")
        self.assertEqual(done["mode"],"llm")
        self.assertEqual(done["provider_rate_limits"],0)
        self.assertEqual(done["tool_calls"],4)
        self.assertIsNotNone(latest(events,"preview"))
        cart=await self.cart(headers)
        self.assertEqual(cart["items"][0]["quantity"],1)
        self.assertEqual(await self.orders(headers),[])
        approved=await turn(self.http,headers,"yes")
        self.assertIsNotNone(latest(approved,"order"))
        self.assertEqual(len(await self.orders(headers)),1)

    async def test_rate_limit_after_cart_write_does_not_repeat_mutation(self):
        headers=await self.profile()
        events=await turn(self.http,headers,"order two Mysore Masala Dosas")
        done=latest(events,"done")
        self.assertEqual(done["mode"],"llm")
        self.assertEqual(done["provider_rate_limits"],1)
        self.assertIsNotNone(latest(events,"error"))
        self.assertIsNone(latest(events,"preview"))
        cart=await self.cart(headers)
        self.assertEqual(len(cart["items"]),1)
        self.assertEqual(cart["items"][0]["quantity"],2)
        self.assertEqual(await self.orders(headers),[])


if __name__=="__main__":unittest.main(verbosity=2)
