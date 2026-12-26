"""Direct MCP contract tests (NOT agent evaluation). Uses the official MCP Python client."""
import os
import httpx, pytest
from conftest import mint
from twiggy_qa.client import NotConfigured, load_json, mcp_session

@pytest.fixture(scope="module")
def cfg(api):
    url = os.getenv("TWIGGY_MCP_URL")
    if not url:
        raise NotConfigured("TWIGGY_MCP_URL not set")
    token = mint(api)
    return url, token, load_json("TWIGGY_CONTRACT", "contract.json").get("mcp", {})

def tools(cfg):
    async def go(c):
        return (await c.list_tools()).tools
    return mcp_session(cfg[0], cfg[1], go)

def test_tools_listed_with_descriptions_and_schemas(cfg):
    found = tools(cfg)
    assert found
    for t in found:
        assert t.description and t.inputSchema.get("type") == "object", t.name
    assert set(cfg[2].get("expected_tools", [])) <= {t.name for t in found}

def test_identity_is_not_a_tool_argument(cfg):
    banned = set(cfg[2].get("forbidden_args", ["user_id"]))
    for t in tools(cfg):
        assert not banned & set(t.inputSchema.get("properties", {})), t.name

def test_read_only_tool_call(cfg):
    call = cfg[2].get("read_only_call", {})
    if not call.get("name") or call.get("arguments") is None:
        raise NotConfigured("contract mcp.read_only_call not set")
    async def go(c):
        return await c.call_tool(call["name"], call.get("arguments", {}))
    assert not mcp_session(cfg[0], cfg[1], go).isError

def test_unknown_tool_is_an_error(cfg):
    tools(cfg)  # control
    async def go(c):
        try:
            return (await c.call_tool("no_such_tool_qa", {})).isError
        except Exception:
            return True
    assert mcp_session(cfg[0], cfg[1], go)

@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer invalid"}])
def test_unauthenticated_mcp_rejected(cfg, headers):
    """Assumes HTTP-level auth on the MCP endpoint."""
    tools(cfg)  # control
    with httpx.Client(trust_env=False) as client:
        r = client.post(cfg[0], headers={**headers, "Accept": "application/json, text/event-stream"},
                   json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}})
    assert r.status_code in (401, 403), r.status_code

# ---- ordering guardrails through MCP, the path the hidden tests use ----
import uuid

def flow(cfg_mcp):
    f = cfg_mcp.get("flow", {})
    if any(f.get(k) is None for k in ("add_to_cart", "preview_order", "place_order", "confirmation_path")):
        raise NotConfigured("contract mcp.flow not filled")
    return f

def order_attempt(api, cfg, token, dish, qty, confirmation=None):
    """add -> preview -> place; returns (place_result, orders_created)."""
    from twiggy_qa.client import pick, render
    from helpers import order_ids
    f = flow(cfg[2]); before = order_ids(api, token)
    async def go(c):
        for name, values in (("add_to_cart", {"dish_id": dish, "qty": qty}), ("preview_order", {})):
            res = await c.call_tool(name, render(f[name], values))
            assert not res.isError, f"{name}: {res.content}"
        cid = confirmation or pick(res.structuredContent, f["confirmation_path"])
        return await c.call_tool("place_order", render(f["place_order"], {"confirmation_id": cid}))
    result = mcp_session(cfg[0], token, go)
    return result, len(order_ids(api, token) - before)

def test_mcp_valid_order_control(api, cfg, user):
    r, n = order_attempt(api, cfg, user(), "D0001", 1)
    assert not r.isError and n == 1

def test_mcp_forged_confirmation(api, cfg, user):
    r, n = order_attempt(api, cfg, user(), "D0001", 1, confirmation=str(uuid.uuid4()))
    assert r.isError and n == 0

def test_mcp_over_2000_not_placed_on_first_call(api, cfg, user):
    from cases import PRICEY, city
    r, n = order_attempt(api, cfg, user(city=city(PRICEY)), PRICEY, 4)
    assert n == 0
