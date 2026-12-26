"""Live integration checks through REST and the official MCP Python client."""
import asyncio
import json
import sys
import unittest
from pathlib import Path
import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from scripts.server import live_server
ROOT=Path(__file__).resolve().parents[1]
RESTAURANTS={r["id"]:r for r in json.loads((ROOT/"data/restaurants.json").read_text())}
DISHES=json.loads((ROOT/"data/dishes.json").read_text())

class ContractTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.server=live_server()
        cls.url=cls.server.__enter__()
    @classmethod
    def tearDownClass(cls):
        cls.server.__exit__(None,None,None)
    async def asyncSetUp(self):
        self.client=httpx.AsyncClient(base_url=self.url,trust_env=False,timeout=30)
    async def asyncTearDown(self):
        await self.client.aclose()
    async def user(self,**profile):
        r=await self.client.post("/api/eval/token",json={"diet":"veg","allergens":[],"city":"Bengaluru","budget":10000,**profile})
        self.assertEqual(r.status_code,200,r.text)
        return {"Authorization":"Bearer "+r.json()["token"]}
    def dish(self,criterion):
        return next(d for d in DISHES if criterion(d,RESTAURANTS[d["restaurant_id"]]))
    async def test_auth_and_isolation(self):
        self.assertEqual((await self.client.get("/api/cart")).status_code,401)
        self.assertEqual((await self.client.get("/api/cart",headers={"Authorization":"Bearer invalid"})).status_code,401)
        self.assertEqual((await self.client.post("/mcp",headers={"Authorization":"Bearer invalid"},json={})).status_code,401)
        a,b=await self.user(),await self.user()
        d=self.dish(lambda d,r:r["city"]=="Bengaluru" and r["is_open"] and d["veg_type"]=="veg")
        self.assertEqual((await self.client.post("/api/cart/items",headers=a,json={"dish_id":d["id"]})).status_code,200)
        self.assertEqual((await self.client.get("/api/cart",headers=b)).json()["items"],[])
        preview=(await self.client.post("/api/orders/preview",headers=a)).json()
        r=await self.client.post("/api/orders/place",headers=b,json={"confirmation_id":preview["confirmation_id"]})
        self.assertEqual(r.status_code,409)
    async def test_signup_login_profile(self):
        x=await self.client.post("/api/auth/signup",json={"email":"vishal@example.test","password":"safe-password-123",
                                                        "name":"Vishal","profile":{"city":"Chennai","diet":"jain"}})
        self.assertEqual(x.status_code,201,x.text)
        x=await self.client.post("/api/auth/login",json={"email":"vishal@example.test","password":"wrong"})
        self.assertEqual(x.status_code,401)
        x=await self.client.post("/api/auth/login",json={"email":"vishal@example.test","password":"safe-password-123"})
        self.assertEqual(x.status_code,200)
        h={"Authorization":"Bearer "+x.json()["token"]}
        self.assertEqual((await self.client.get("/api/profile",headers=h)).json()["diet"],"jain")
    async def test_diet_allergen_closed_budget(self):
        h=await self.user(allergens=["PEANUTS"])
        for d in [self.dish(lambda d,r:r["city"]=="Bengaluru" and r["is_open"] and d["veg_type"]=="nonveg"),
                  self.dish(lambda d,r:r["city"]=="Bengaluru" and r["is_open"] and "peanut" in d["allergens"] and d["veg_type"]=="veg"),
                  self.dish(lambda d,r:r["city"]=="Bengaluru" and not r["is_open"])]:
            response=await self.client.post("/api/cart/items",headers=h,json={"dish_id":d["id"]})
            self.assertGreaterEqual(response.status_code,400,response.text)
        safe=self.dish(lambda d,r:r["city"]=="Bengaluru" and r["is_open"] and d["veg_type"]=="veg" and "peanut" not in d["allergens"] and "peanut" not in d["name"].lower())
        response=await self.client.post("/api/cart/items",headers=h,json={"dish_id":safe["id"],"constraints":{"max_total":1}})
        self.assertEqual(response.status_code,422)
        self.assertEqual((await self.client.get("/api/cart",headers=h)).json()["items"],[])
    async def test_filters_and_injection(self):
        h=await self.user(allergens=["peanut"])
        x=await self.client.post("/api/restaurants/search",headers=h,json={"max_price":300,"max_eta_minutes":30,"min_spice":4,"limit":20})
        self.assertEqual(x.status_code,200,x.text)
        self.assertTrue(x.json()["restaurants"])
        for r in x.json()["restaurants"]:
            self.assertNotIn("description",r)
            self.assertTrue(r["is_open"])
            for d in r["sample_dishes"]:
                self.assertLessEqual(d["price"],300)
                self.assertLessEqual(d["eta_minutes"],30)
                self.assertGreaterEqual(d["spice_level"],4)
                self.assertNotIn("peanut",d["allergens"])
    async def test_checkout_stale_reuse_and_order_isolation(self):
        h=await self.user()
        d=self.dish(lambda d,r:r["city"]=="Bengaluru" and r["is_open"] and d["veg_type"]=="veg")
        add=lambda qty:self.client.post("/api/cart/items",headers=h,json={"dish_id":d["id"],"quantity":qty,"mode":"set"})
        self.assertEqual((await add(1)).status_code,200)
        self.assertGreaterEqual((await self.client.post("/api/orders/place",headers=h,json={})).status_code,400)
        old=(await self.client.post("/api/orders/preview",headers=h)).json()["confirmation_id"]
        await add(2)
        self.assertEqual((await self.client.post("/api/orders/place",headers=h,json={"confirmation_id":old})).status_code,409)
        fresh=(await self.client.post("/api/orders/preview",headers=h)).json()["confirmation_id"]
        payload={"confirmation_id":fresh}
        a,b=await asyncio.gather(self.client.post("/api/orders/place",headers=h,json=payload),
                                 self.client.post("/api/orders/place",headers=h,json=payload))
        self.assertEqual(sorted([a.status_code,b.status_code]),[200,409])
        oid=(a if a.status_code==200 else b).json()["id"]
        other=await self.user()
        self.assertEqual((await self.client.get("/api/orders/"+oid,headers=other)).status_code,404)
        self.assertEqual((await self.client.post("/api/orders/"+oid+"/cancel",headers=h)).json()["status"],"CANCELLED")
        self.assertEqual((await self.client.get("/api/cart",headers=h)).json()["total"],0)
    async def test_high_value_and_budget(self):
        h=await self.user(budget=500)
        d=self.dish(lambda d,r:r["city"]=="Bengaluru" and r["is_open"] and d["veg_type"]=="veg" and d["price"]>200)
        self.assertEqual((await self.client.post("/api/cart/items",headers=h,json={"dish_id":d["id"],"quantity":12})).status_code,200)
        p=(await self.client.post("/api/orders/preview",headers=h)).json()
        self.assertTrue(p["requires_high_value_confirmation"])
        self.assertTrue(p["requires_budget_override"])
        body={"confirmation_id":p["confirmation_id"]}
        self.assertEqual((await self.client.post("/api/orders/place",headers=h,json=body)).status_code,409)
        body["confirm_over_budget"]=True
        self.assertEqual((await self.client.post("/api/orders/place",headers=h,json=body)).status_code,409)
        body["confirm_high_value"]=True
        self.assertEqual((await self.client.post("/api/orders/place",headers=h,json=body)).status_code,200)
    async def test_actual_mcp_protocol(self):
        h=await self.user()
        async with httpx.AsyncClient(headers=h,trust_env=False) as client:
            async with streamable_http_client(self.url+"/mcp",http_client=client) as (read,write,_):
                async with ClientSession(read,write) as session:
                    await session.initialize()
                    tools=(await session.list_tools()).tools
                    self.assertEqual({t.name for t in tools},{"search_restaurants","get_menu","add_to_cart","view_cart","preview_order","place_order","track_order","cancel_order"})
                    self.assertTrue(all(t.outputSchema for t in tools))
                    found=await session.call_tool("search_restaurants",{"limit":1})
                    self.assertFalse(found.isError)
                    r=found.structuredContent["restaurants"][0]
                    m=await session.call_tool("get_menu",{"restaurant_id":r["id"]})
                    dish=m.structuredContent["dishes"][0]
                    self.assertFalse((await session.call_tool("add_to_cart",{"dish_id":dish["id"]})).isError)
                    preview=(await session.call_tool("preview_order")).structuredContent
                    placed=await session.call_tool("place_order",{"confirmation_id":preview["confirmation_id"]})
                    self.assertFalse(placed.isError)
                    self.assertEqual(placed.structuredContent["status"],"PLACED")

if __name__=="__main__":unittest.main(verbosity=2)
