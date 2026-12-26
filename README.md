# Twiggy Genie

A food-ordering app with React, FastAPI, a remote MCP server and Genie, a conversational agent.
Built for the India AI Open Round 2 AI Engineer (Build) brief.

## Run locally

Requires Python 3.12 (tested with 3.12). From the repository root:

```bash
python -m venv .venv
# Windows (PowerShell): .venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
python -m pip install -r requirements.txt
# Windows: copy .env.example .env
# macOS/Linux: cp .env.example .env
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000/docs for Swagger. The backend automatically seeds the supplied dataset
(120 restaurants, 3,000 original dish IDs). Without DATABASE_URL it creates twiggy.db locally.

For the real frontend, open a second terminal:
```bash
cd frontend
npm ci
npm run dev
```
Open the Vite URL (usually http://localhost:5173). The development proxy forwards API calls to the
backend. Alternatively, run `npm run build` inside frontend before starting the backend; the built
frontend is served at http://127.0.0.1:8000/. See [API_CONTRACT.md](API_CONTRACT.md).

## Run Genie with a real LLM

The agent supports OpenAI-compatible tool calling through an HTTP API. Configure a provider account
and its key in .env, not in source control:

```dotenv
LLM_API_KEY=your-secret-key
LLM_BASE_URL=https://api.groq.com/openai/v1
LLM_MODEL=openai/gpt-oss-20b
```

For a Gemini-compatible endpoint, set its OpenAI-compatible base URL and a provider-supported
tool-calling model. Model availability, API pricing and rate limits depend on the provider.
An active ChatGPT or Claude consumer subscription does not automatically supply an API key.

Without an LLM key and model, Genie uses an explicitly identified local deterministic planner.
This is useful for development and offline tests; it is not claimed to be an LLM. The agent uses
the official MCP client over the real Streamable HTTP endpoint in both modes.

When a configured LLM returns an unproductive response without changing the cart, Genie can
recover through the deterministic catalogue planner for narrowly supported, actionable meal and
cuisine requests. This runs only for an empty cart with no successful cart or order mutation. Unknown
modifiers, ambiguous requests, named restaurants, edits and recommendation-only requests are not
automatically recovered. These turns report `hybrid` mode and retain measured LLM token usage.
When the provider responds with HTTP 429, Genie honours a numeric Retry-After header with at most
two completion retries and a 70-second total wait budget per turn. It never repeats an MCP
cart/order action. If that budget is exhausted, the same narrow empty-cart recovery is available
and reported separately as `rate_limited_hybrid`. Other provider failures do not trigger recovery;
the user can review the current cart before retrying. For straightforward single-item meal
requests, a successful add can go directly to the server-validated preview, saving a model call.
The original explicit confirmation rules remain unchanged.

The actual ordering state machine is outside the LLM: it shows a validated preview, waits for yes,
asks for a second yes on high-value or over-default-budget orders, and only then places the order.

## Test token (competition contract)

```bash
curl -X POST http://127.0.0.1:8000/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```

Response: `{"token":"..."}`. Every request creates a fresh isolated synthetic user.
For PowerShell, use:

```powershell
$body = @{diet="veg"; allergens=@("peanut"); city="Bengaluru"; budget=500} | ConvertTo-Json
$token = (Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/eval/token -ContentType application/json -Body $body).token
Invoke-RestMethod -Uri http://127.0.0.1:8000/api/cart -Headers @{Authorization="Bearer $token"}
```

## Remote MCP

Endpoint: `http://127.0.0.1:8000/mcp` locally, or `https://<your-backend-host>/mcp` when deployed.
Transport: Streamable HTTP. Authentication: per-user `Authorization: Bearer <token>`.

Connect with MCP Inspector or a client supporting Streamable HTTP and custom bearer headers.
Select Streamable HTTP, provide URL and Authorization header, connect, and list tools.
The official Python SDK client is also exercised in our live integration tests:

```bash
python -m unittest discover -s tests -v
```

Tools:
- search_restaurants: safe available restaurant matches, filter by cuisine, diet, price, ETA and spice.
- get_menu: filter actual menu by authenticated profile and explicit request constraints.
- add_to_cart: add, set, remove or atomic swap; validates safety, availability, quantity and hard limits.
- view_cart: current basket and totals.
- preview_order: validates all items and issues a short-lived confirmation capability.
- place_order: requires a fresh, single-use preview ID and extra flags if applicable.
- track_order: order status.
- cancel_order: before preparation begins.

MCP client must ask the human for the required approvals before sending place_order. A remote
MCP server cannot cryptographically verify what a third-party client actually showed its user.
Genie's own chat controls the approval state in code.

## How safety works

- Passwords are salted scrypt hashes; bearer tokens are random and stored only as SHA-256 hashes.
- Each cart, confirmation, chat state and order is tied to the authenticated user.
- Profile diet and allergens are checked on search, menu, cart change, preview and order placement.
- Allergy synonyms are normalized and obvious dish-name hazards are added to catalogue tags. Unknown
  allergies are declined because the dataset cannot verify them. Cross-contact is unknown.
- Injected restaurant descriptions are stored as data but never returned to the model or MCP clients.
- A request-specific total/ETA limit is hard; the default profile budget is a soft limit with explicit
  approval required to exceed it. Totals above ₹2,000 also require an additional approval.
- Confirmation IDs are random, expire in five minutes, belong to one user and cart version, and
  are consumed atomically on placement. Later preview, cart edits or profile changes invalidate them.
- Cart and profile mutations serialize per user; PostgreSQL uses row locks, SQLite uses a write transaction.
- One restaurant per cart; no real payment or delivery integrations.

ETA = dish prep minutes + travel minutes, assuming road distance 1.25 times straight line distance
and an average speed of 25 km/h, minimum travel 3 minutes. Address coordinates are used if supplied;
otherwise the city center is used and the ETA is an estimate. Dataset is_open is authoritative.
The simulator derives persisted order status from creation time (default 12 seconds per stage).

## Evaluation

```bash
# Real HTTP + MCP, using a fresh temporary local database:
python scripts/evaluate.py --output eval_results_local.json

# After configuring a provider key/model in .env, run real LLM evaluation:
python scripts/evaluate.py --llm --output eval_results_llm.json

# Pace evaluation against a limited provider plan and resume partial results:
python scripts/evaluate.py --llm --limit 25 --delay 65 --resume --stop-on-runtime-error --output reports/llm-evaluation.json

# Or target a deployed backend:
python scripts/evaluate.py --url https://your-backend.example.com --output eval_results_deployed.json
```

The script checks each sample intent, the first response, actual cart constraints, absence of an
order before confirmation, and checkout after approval where a preview exists. It records tool
calls, end-to-end elapsed time, input/output token usage and cost when configured. New reports also
record provider 429 responses, completion retries and rate-limited hybrid cases. It uses fresh
test users. A safe refusal is not counted as a successful fulfilment when the sample expects an
actual order. The detailed JSON is saved under `reports/local-evaluation.json`.

### Measured local planner results

| Metric | Result |
| --- | --- |
| Sample intents | 40 |
| Task success | 35/40 (87.5%) |
| Observed constraint violations | 0/40 |
| Average tool calls | 4.67 |
| Average latency | 0.481 s |
| LLM API cost | USD 0.00 (no LLM calls) |

**These are offline deterministic-planner results, not LLM results.** They were measured against
the supplied dataset, using a local SQLite database and live HTTP/MCP transport. An integration
suite also passed 7/7 tests. These tests don't guarantee the absence of other bugs or hidden-test failures.
The PostgreSQL path passed the same seven integration tests on a temporary local PostgreSQL server.
An external Groq provider passed a separate single-intent smoke test; the full real-LLM report
is measured separately. Four additional integration tests exercise the catalogue-recovery branch
using a deliberately unhelpful stub provider with the real backend and MCP transport. Additional
regressions cover bounded rate-limit retries, labelled recovery, no duplicate cart writes and
early preview. These are regression tests, not measured LLM quality scores.

Sample failures: IDs 5, 15, 20, 29, 34. The catalogue contains no Biryani restaurants in Pune
or Delhi; the agent refuses to silently substitute another dish. Some dessert requests under
₹150 also have no matching available menu item in the selected city. The high-value test is
separately covered in the integration suite with a real available dish.

## Independent QA and browser tests

```bash
python -m pip install -r requirements-dev.txt
python scripts/run_qa.py
python scripts/run_qa_eval.py
# Optional browser test after frontend build:
python -m playwright install chromium
python scripts/smoke_ui.py
```

The independent suite passed **73/73 live backend/MCP tests and 7/7 harness self-tests** (80/80 checks in total, no skips).
The browser smoke test uses actual HTTP requests: signup, profile, search, cart, preview, one/two-step
confirmation, tracking, cancellation, history and logout. There is no frontend mock mode.

The initial independent local-agent evaluation scored 34/40: six refusal replies did not identify the
specific allergen, although no unsafe dish was added. The fix names the allergen (egg/shellfish) and
offers an alternative. The rerun scored 40/40 under the **safe-behaviour** rubric, which counts a
clear refusal as success for five independently identified infeasible intents. Seventeen cases include
reply-text heuristics and should be manually interpreted. This uses the local deterministic planner,
not a configured LLM. The strict task-fulfilment result still counts the five unavailable items as
failures (35/40). Both raw reports and the pre-fix report are in reports/.

Independent local-agent metrics: 4.675 average tool calls, 0.393 s average agent-turn latency, zero observed constraint violations. The strict evaluator includes additional end-to-end HTTP timing and uses a different success rubric.

## Deployment (not yet performed)

For deployed use, provision a persistent PostgreSQL database, set DATABASE_URL, and set
PUBLIC_BASE_URL to the actual backend HTTPS origin. Set MCP_INTERNAL_URL to
http://127.0.0.1:8000/mcp if using the supplied Docker configuration. Set FRONTEND_ORIGINS to
the exact deployed frontend origin(s), then configure the LLM environment values.

A Dockerfile and a Render-style service configuration are included as starting points.
Provider free-tier availability is not guaranteed. Check the deployed health endpoint, use the
eval token endpoint, and connect a remote MCP client before submission. Do not commit .env or credentials.

The public competition GitHub repository, hosted production database and deployed application still need
to be created and verified. Public test-user creation is required by the competition contract.
In-memory rate limits cover signup, login, evaluation user creation and chat turns. These are suitable for
a single-instance demo, not a substitute for production distributed abuse protection. See [DEPLOY.md](DEPLOY.md).
