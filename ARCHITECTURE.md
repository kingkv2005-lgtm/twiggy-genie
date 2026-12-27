# Architecture

```
External MCP assistant ────────────────┐
                                      │ Bearer token / Streamable HTTP
Genie React UI → /api/chat (SSE) → MCP client
                                      ↓
                            /mcp (official Python SDK)
                                      ↓
REST HTTP endpoints ────────→ Commerce service
                                      ↓
                            SQL database + safety rules
```

## Deployed topology

Render runs a single Docker web service. The React build is served by FastAPI on the same
HTTPS origin, so a separate frontend deployment is unnecessary. A hosted Neon PostgreSQL
database stores users, cart versions, confirmations, orders and chat state. The LLM calls
Groq's OpenAI-compatible API using a server-side key. The agent's MCP client uses the same
official server endpoint over loopback, while external clients connect over HTTPS.

- Public app: https://twiggy-genie-epc6.onrender.com
- External MCP endpoint: `https://twiggy-genie-epc6.onrender.com/mcp`
- Internal MCP connection: `http://127.0.0.1:$PORT/mcp` (observed Render port: 10000)
- Canonical external hostname allowlisted; DNS rebinding protection remains enabled.
- Runtime: one process for the simulator/chat locks, PostgreSQL row locks for durable writes.

The health endpoint exposes non-secret diagnostics. Hosted PostgreSQL and real provider
configuration were exercised by the final deployed evaluation and remote MCP QA tests.

## Modules

- app/main.py — FastAPI routes, SSE responses, auth dependencies, MCP mount and built frontend serving.
- frontend/ — React screens, one API adapter, cart and streaming chat, order tracking, profile and voice UI.
- qa/ — independent contract-driven QA and evaluation harness.
- app/limits.py — single-instance rate limits.
- app/schemas.py — typed validation and response models shared by REST and MCP.
- app/db.py — relational schema, transaction boundaries, original dataset seed.
- app/auth.py — password hashing and opaque token issue/verification.
- app/commerce.py — filters, ETA calculation, cart mutations, snapshot checkout, simulator.
- app/mcp_server.py — 8 MCP tools and per-request SDK authentication.
- app/agent.py — official MCP client, LLM orchestration, local fallback, streaming events, explicit approval.
- scripts/evaluate.py — runnable sample-intent evaluation.
- tests/test_contract.py — live integration tests.

## Confirmation flow

1. Preview checks profile, item safety, restaurant availability, hard budget and ETA.
2. Database stores a random ID with user ID, current cart version, exact snapshot and expiry.
3. Agent records pending preview and displays total/items. Model cannot call place_order.
4. Explicit yes is recognized outside the model. High value or default-budget override requires a
   second yes. A remote MCP assistant must similarly obtain approvals before making tool calls.
5. Place locks user, checks unused/unexpired ID and same user, revalidates cart and snapshot,
   enforces approval flags, creates immutable order record, consumes ID and empties cart atomically.
6. Repeat/concurrent requests cannot create a second order from the same confirmation.

This limits damage from model hallucinations, stale user approvals and replay attacks; it doesn't
prove approval in third-party MCP UI, which is controlled by that client.

## Data model

users -> tokens, cart_items, confirmations, orders (one user to many);
restaurants -> dishes (one restaurant to many);
cart_items -> dishes; order.confirmation_id is unique.
Profiles and immutable cart snapshots are JSON text columns; core relationships are relational
and foreign-key constrained. Money stored in integer rupees (dataset prices are integers).
User address/profile changes clear the cart. No real payment or external delivery service.

## Conversation policy

The LLM can discover and mutate the cart through allowed MCP tools, but cannot directly place
an order. Backend code also parses common explicit hard limits from the actual user utterance.
The local planner handles common food requests, quantity edits, swaps, unavailable menu items
and vague requests without calling a paid model. It is intentionally less capable than an LLM.
For narrowly recognized actionable meal/cuisine requests, an unproductive successful LLM turn
can recover through that planner only when the cart is empty and no order or cart mutation
occurred during the turn. On HTTP 429 the completion request alone can be retried (at most two
retries and 70 seconds of total waiting); existing MCP actions are never replayed. If retries
cannot continue, the same restricted recovery can run for a recognized empty-cart request
(`rate_limited_hybrid`). Other provider failures and unsupported requests do not trigger recovery.
Hybrid turns retain LLM token metrics and report their mode explicitly. For a straightforward
single-item category request, a successful add can be followed immediately by a validated
preview without another model call.
Only server-issued preview IDs can be used for checkout. The chat turn emits tool-call metadata,
cart, preview, order and text events over SSE. LLM planning uses non-streaming provider calls;
tool progress is streamed immediately and final text is sent in SSE chunks. Order status is
streamed separately to the chat tracking card; the browser falls back to polling if needed.

### Ask versus act

The desired policy is to clarify when the target is ambiguous or the dish is unavailable;
when dish/cuisine or meal preferences establish an actionable intent, search the safe catalogue
and present a preview. In LLM mode the ask-versus-act choice is prompt-guided. The backend
enforces diet, allergen, budget, confirmation and cart integrity independently, but does not
yet enforce every semantic ambiguity rule. In the deployed evaluation, the LLM selected a
dish for "something nice" before clarifying (case 04). This failure remains in the report;
checkout still required a separate approval. Improving pre-mutation ambiguity detection is
a next step, rather than changing the recorded result.

## Threat model

- Catalogue prompt injection: keep untrusted descriptions out of model-facing data.
- Unsafe menu choices: code rejects conflicts against profile, request constraints and labels.
- Unauthorized cross-user access: user ID comes only from validated bearer token.
- Order replay/price changes: user-bound one-time preview + cart version + snapshot check.
- Concurrent requests: SQLite write transactions and PostgreSQL user row locks.
- Unknown allergen/cross-contact: no guarantee; unsupported allergens fail closed.

Known limits: single-instance rate limiter, no OAuth authorization UI, no geocoder, single restaurant basket,
single backend process recommended for chat state serialization, no actual payment processing.
Provider quotas and free-service cold starts can affect response time. Voice uses built-in
browser APIs; no dedicated speech model or group-order system is included.
Public deployments must use HTTPS, keep secrets server-side and set allowed frontend origins.
