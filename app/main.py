"""REST commerce endpoints and same-process remote MCP endpoint."""
from contextlib import asynccontextmanager
import json
import os
from fastapi import FastAPI, Depends, Request
from fastapi.responses import JSONResponse, StreamingResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pathlib import Path
from urllib.parse import urlparse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.middleware.cors import CORSMiddleware
from . import auth, commerce
from .db import initialize, POSTGRES
from .limits import limit, limit_ip
from .schemas import Profile, Signup, Login, Filters, CartChange, PlaceOrder, ChatRequest
from .mcp_server import mcp, streamable_app

@asynccontextmanager
async def lifespan(app):
    initialize()
    async with mcp.session_manager.run():
        yield

app=FastAPI(title="Twiggy Genie Commerce",version="1.0.0",lifespan=lifespan)
app.add_middleware(CORSMiddleware,allow_origins=os.getenv("FRONTEND_ORIGINS",
    "http://localhost:5173,http://127.0.0.1:5173").split(","),
    allow_credentials=False,allow_methods=["GET","POST","PUT","OPTIONS"],allow_headers=["Authorization","Content-Type","Accept"])
bearer=HTTPBearer(auto_error=False)

@app.exception_handler(auth.CommerceError)
async def handle_error(request,exc):
    return JSONResponse({"detail":str(exc),"code":exc.code},status_code=exc.status,
                        headers={"WWW-Authenticate":"Bearer"} if exc.status==401 else None)

def current_token(credentials:HTTPAuthorizationCredentials|None=Depends(bearer)):
    if not credentials:
        raise auth.CommerceError("A bearer token is required",401,"unauthorized")
    return credentials.credentials

def current_user(token=Depends(current_token)):
    return auth.require_token(token)

@app.get("/api/health")
def health():
    # Non-secret configuration diagnostics; never expose URLs with credentials or API keys.
    from .agent import MCP_URL, LLM_KEY, LLM_MODEL
    try: internal_port=urlparse(MCP_URL).port
    except ValueError: internal_port=None
    return {"status":"ok","database_backend":"postgresql" if POSTGRES else "sqlite",
            "llm_configured":bool(LLM_KEY and LLM_MODEL),"mcp_internal_port":internal_port}

@app.post("/api/auth/signup",status_code=201)
def signup(body:Signup,request:Request):
    limit_ip(request,"signup",20)
    return auth.create_user(body.profile,body.name,body.email,body.password)

@app.post("/api/auth/login")
def login(body:Login,request:Request):
    limit_ip(request,"login",30)
    return auth.login(body.email,body.password)

@app.post("/api/eval/token")
def eval_token(profile:Profile,request:Request):
    limit_ip(request,"eval_token",300)
    # Competition interface: intentionally creates fresh isolated synthetic test users.
    return {"token":auth.create_user(profile)["token"]}

@app.get("/api/profile")
def profile(uid=Depends(current_user)):
    return commerce.get_profile(uid)

@app.put("/api/profile")
def update_profile(body:Profile,uid=Depends(current_user)):
    return commerce.update_profile(uid,body)

@app.post("/api/restaurants/search")
def search(body:Filters,uid=Depends(current_user)):
    return commerce.search_restaurants(uid,body)

@app.get("/api/restaurants/{restaurant_id}/menu")
def menu(restaurant_id:str,uid=Depends(current_user),max_price:int|None=None):
    return commerce.get_menu(uid,restaurant_id,Filters(max_price=max_price,limit=100))

@app.get("/api/cart")
def cart(uid=Depends(current_user)):
    return commerce.view_cart(uid)

@app.post("/api/cart/items")
def cart_items(body:CartChange,uid=Depends(current_user)):
    return commerce.change_cart(uid,body)

@app.post("/api/orders/preview")
def preview(uid=Depends(current_user)):
    return commerce.preview_order(uid)

@app.post("/api/orders/place")
def place(body:PlaceOrder,uid=Depends(current_user)):
    return commerce.place_order(uid,body)

@app.get("/api/orders")
def orders(uid=Depends(current_user)):
    return {"orders":commerce.orders(uid)}

@app.get("/api/orders/{order_id}")
def track(order_id:str,uid=Depends(current_user)):
    return commerce.track_order(uid,order_id)

@app.post("/api/orders/{order_id}/cancel")
def cancel(order_id:str,uid=Depends(current_user)):
    return commerce.cancel_order(uid,order_id)

@app.get("/api/orders/{order_id}/stream")
async def tracking_stream(order_id:str,uid=Depends(current_user)):
    import asyncio
    commerce.track_order(uid,order_id)
    async def events():
        last=None
        while True:
            order=commerce.track_order(uid,order_id)
            if order.status!=last:
                yield "event: order\ndata: "+order.model_dump_json()+"\n\n"
                last=order.status
            if last in ("DELIVERED","CANCELLED"): break
            await asyncio.sleep(2)
    return StreamingResponse(events(),media_type="text/event-stream",
        headers={"Cache-Control":"no-cache","X-Accel-Buffering":"no"})

@app.post("/api/chat")
async def chat(body:ChatRequest,token=Depends(current_token),uid=Depends(current_user)):
    from .agent import chat_events
    limit(("chat",uid),max(1,int(os.getenv("CHAT_RPM","30"))))
    async def events():
        async for event,data in chat_events(uid,token,body.message,body.confirmation_id):
            yield "event: "+event+"\ndata: "+json.dumps(data,ensure_ascii=False)+"\n\n"
    return StreamingResponse(events(),media_type="text/event-stream",
        headers={"Cache-Control":"no-cache","X-Accel-Buffering":"no"})

# In production, serve the compiled React frontend and API from the same HTTPS origin.
# Known SPA routes are registered before the MCP mount, so /mcp is never shadowed.
dist=Path(__file__).resolve().parents[1]/"frontend"/"dist"
if (dist/"index.html").is_file():
    app.mount("/assets",StaticFiles(directory=dist/"assets"),name="assets")
    @app.get("/",include_in_schema=False)
    @app.get("/login",include_in_schema=False)
    @app.get("/signup",include_in_schema=False)
    @app.get("/profile",include_in_schema=False)
    @app.get("/orders",include_in_schema=False)
    @app.get("/orders/{order_id}",include_in_schema=False)
    def frontend(order_id:str|None=None):
        return FileResponse(dist/"index.html")

# Register after REST and UI routes, keeping the exact /mcp path without redirects.
app.mount("/",streamable_app)
