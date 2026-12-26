"""Contract-driven REST and MCP helpers. Nothing about the API is hard-coded: see contract.example.json."""
import asyncio, json, os, re
from pathlib import Path
import httpx

class NotConfigured(Exception):
    pass

def load_json(env, default):
    p = Path(os.getenv(env, default))
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}

def render(template, values):
    """Fill {name} placeholders. A string that is only a placeholder keeps the value's type."""
    if isinstance(template, dict):
        return {k: render(v, values) for k, v in template.items()}
    if isinstance(template, list):
        return [render(v, values) for v in template]
    if not isinstance(template, str):
        return template
    def get(name):
        if name not in values:
            raise NotConfigured(f"no value for placeholder {{{name}}} (add it to fixtures.json)")
        return values[name]
    whole = re.fullmatch(r"\{(\w+)\}", template)
    return get(whole[1]) if whole else re.sub(r"\{(\w+)\}", lambda m: str(get(m[1])), template)

def pick(data, path):
    """pick(body, 'orders[].id') -> list of ids;  pick(body, 'cart.total') -> value;  missing -> KeyError."""
    head, _, rest = path.partition(".")
    if head.endswith("[]"):
        items = data[head[:-2]] if head[:-2] else data
        return [pick(i, rest) if rest else i for i in items]
    value = data[head]
    return pick(value, rest) if rest else value

class Api:
    def __init__(self, contract, fixtures, base_url):
        self.contract, self.fixtures = contract, fixtures
        self.http = httpx.Client(base_url=base_url, timeout=float(os.getenv("TWIGGY_TIMEOUT", "60")), trust_env=False)

    def spec(self, op):
        spec = self.contract.get("ops", {}).get(op)
        if not spec or not spec.get("method") or not spec.get("path"):
            raise NotConfigured(f"contract op '{op}' not defined")
        return spec

    def call(self, op, token=None, headers=None, **values):
        spec = self.spec(op)
        values = {**self.fixtures, **values}
        headers = dict(headers or {})
        if token:
            headers["Authorization"] = f"Bearer {token}"
        kw = {"headers": headers}
        for part, arg in (("body", "json"), ("query", "params")):
            if spec.get(part) is not None:
                kw[arg] = render(spec[part], values)
        return self.http.request(spec["method"], render(spec["path"], values), **kw)

    def ok(self, op, token=None, **values):
        r = self.call(op, token, **values)
        assert r.is_success, f"{op}: HTTP {r.status_code} {r.text[:300]}"
        if op == "agent_chat":
            # Parse the actual chat SSE response; do not invent metric values.
            event = None
            for line in r.text.splitlines():
                if line.startswith("event: "): event = line[7:]
                elif line.startswith("data: ") and event == "done":
                    body = json.loads(line[6:])
                    assert body.get("mode") != "error", body
                    return body
            raise AssertionError("Chat stream ended without done")
        return r.json() if r.content else {}

    def field(self, op, body, name):
        path = self.spec(op).get("extract", {}).get(name)
        if not path:
            raise NotConfigured(f"contract op '{op}' has no extract.{name}")
        return pick(body, path)

def mcp_session(url, token, fn):
    """Official MCP 1.x Python SDK over Streamable HTTP."""
    from mcp import ClientSession
    from mcp.client.streamable_http import streamable_http_client
    async def run():
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        async with httpx.AsyncClient(headers=headers, trust_env=False, timeout=30) as http:
            async with streamable_http_client(url, http_client=http) as (read, write, _):
                async with ClientSession(read, write) as client:
                    await client.initialize()
                    return await fn(client)
    return asyncio.run(run())
