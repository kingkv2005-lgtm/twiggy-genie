# Twiggy Genie

A food-ordering app with React, FastAPI, a remote MCP server and Genie, a conversational agent.
Built for the India AI Open Round 2 AI Engineer (Build) brief.

## Live demo

- **Web app:** https://twiggy-genie-epc6.onrender.com
- **MCP endpoint:** `https://twiggy-genie-epc6.onrender.com/mcp` (Streamable HTTP, bearer authentication)
- **API docs:** https://twiggy-genie-epc6.onrender.com/docs
- **Health check:** https://twiggy-genie-epc6.onrender.com/api/health
- **Public repository:** https://github.com/kingkv2005-lgtm/twiggy-genie

The hosted demo uses Render (Docker, React served by FastAPI), Neon PostgreSQL and Groq's
OpenAI-compatible API with `openai/gpt-oss-20b`. The deployed 25-intent evaluation scored **21/25
(84%)**, with **zero observed constraint-violation cases** in the evaluator. See the detailed
[results](#evaluation) and [raw report](reports/llm-evaluation-v3.json).

No real payments or food deliveries take place. Render's free instance may need about a minute
to wake up. Sign up to try Genie, or create a synthetic test user using the endpoint below.

## What the demo supports

- Account and profile: city, delivery address, diet, allergies and usual budget.
- Catalogue search, a live editable cart, order preview, explicit approval, cancellation and simulated delivery.
- The same eight MCP tools for Genie and external clients, including safe quantity changes and swaps.
- Streaming chat with visible tool calls, a live cart, in-chat order tracking via SSE with polling fallback,
  and optional browser speech recognition and read-aloud support (browser-dependent).

The core design choice is that the model can propose a basket but cannot place an order by itself.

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

Endpoint: `http://127.0.0.1:8000/mcp` locally, or `https://twiggy-genie-epc6.onrender.com/mcp` when deployed.
Transport: Streamable HTTP. Authentication: per-user `Authorization: Bearer <token>`.

Connect with MCP Inspector or a client supporting Streamable HTTP and custom bearer headers.
The following commands use a fresh synthetic test user against the actual hosted endpoint
(PowerShell, with Node.js installed). Keep the bearer token private.

```powershell
$base = "https://twiggy-genie-epc6.onrender.com"
$body = @{diet="veg"; allergens=@("peanut"); city="Bengaluru"; budget=500} | ConvertTo-Json
$token = (Invoke-RestMethod -Method Post -Uri "$base/api/eval/token" -ContentType application/json -Body $body).token
npx --yes @modelcontextprotocol/inspector --cli "$base/mcp" --transport http --method tools/list --header "Authorization: Bearer $token"
npx --yes @modelcontextprotocol/inspector --cli "$base/mcp" --transport http --method tools/call --tool-name view_cart --header "Authorization: Bearer $token"
```

A real MCP Inspector CLI call to `view_cart` succeeded on the deployed service, returning
structured data, an empty basket and the test user's ₹500 budget. The nine remote MCP QA
tests also passed after the PostgreSQL migration. See [verification notes](reports/deployed-verification.md).
The official Python SDK client is exercised in our integration tests:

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

# Reproduce the hosted evaluation in a separate file:
python scripts/evaluate.py --url https://twiggy-genie-epc6.onrender.com --limit 25 --delay 65 --resume --stop-on-runtime-error --output reports/llm-evaluation-rerun.json
```

The script checks each sample intent, the first response, actual cart constraints, absence of an
order before confirmation, and checkout after approval where a preview exists. It records tool
calls, end-to-end elapsed time, input/output token usage and cost when configured. New reports also
record provider 429 responses, completion retries and rate-limited hybrid cases. It uses fresh
test users. A safe refusal is not counted as a successful fulfilment when the sample expects an
actual order. Use a new report filename when changing versions; `--resume` preserves earlier
outcomes, including failures. The archived local and deployed JSON reports are linked below.

### Deployed agent evaluation (27 December 2026)

Run on the hosted FastAPI/MCP service backed by PostgreSQL, using the first 25 supplied
sample intents and the configured Groq model. Each case used a new synthetic profile.
The evaluator checked the first turn, actual basket, and subsequent approval/checkout
where a preview was available.

| Metric | Result |
| --- | --- |
| Completed sample intents | 25/25 |
| Task success | 21/25 (84.0%) |
| Observed constraint violations | 0/25 (0%) |
| Average MCP tool calls per case | 3.32 |
| Average end-to-end case latency | 4.151 s |
| Input / output tokens | 73,070 / 11,092 |
| Estimated model API cost (25 cases) | USD 0.01641502 |
| Provider HTTP 429 responses / completion retries | 0 / 0 |
| Rate-limited fallback cases | 0 |

[Full unedited evaluation JSON](reports/llm-evaluation-v3.json).

This is an LLM-assisted system evaluation, not a pure model benchmark: 20 cases used the
LLM path and 5 used LLM plus catalogue recovery (`hybrid`); 12 cases also used deterministic
confirmation turns (`local`). The 65-second interval between cases is excluded from measured
case latency. Cost is calculated from returned token usage and the configured input/output
rates (USD 0.17/0.36 per million tokens in this run), not a provider invoice. Model responses,
latency and quota availability may vary between runs.

**Four failed cases, kept in the score:**

| Intent | What happened |
| --- | --- |
| 04 — "something nice" | Genie added Pav Bhaji and showed a preview instead of asking a clarifying question without mutating the cart. No order was placed before approval, but this is a genuine conversation-policy failure. |
| 05 — 10 paneer biryanis in Pune | No paneer biryani exists in Pune's supplied catalogue; no high-value preview was possible. Extra-confirmation behaviour passed separately using available dishes in integration and remote MCP tests. |
| 15 — chicken biryani for two in Delhi | No matching chicken biryani exists in Delhi's supplied catalogue; Genie asked for an alternative. |
| 20 — dessert below ₹150, tree-nut allergy, Mumbai | Mumbai has no Desserts-cuisine restaurant, nor any of the five base dessert names in the supplied catalogue. Genie did not relax the constraints. |

The last three are catalogue-availability failures under the strict fulfilment rubric;
they are not counted as passes. The case 04 issue is a remaining limitation: the LLM prompt
requests clarification, but the LLM path can still mutate a cart on a vague request.
A pre-mutation ambiguity check and a regression for empty-cart requests would be the next fix.
The evaluation is not exhaustive: it checks profile diet/allergens, specified budget/ETA/spice
conditions and ordering/confirmation rules; it does not fully judge semantic dish relevance
or every conversational constraint. Zero observed violations is not a guarantee of zero risk.

**What changed during development:** an earlier deployed run stalled on the second intent with
an HTTP 429 from Groq even with 65 seconds between cases. Tool calling generated multiple
provider requests inside one turn. We reduced catalogue payloads, removed an unnecessary
model call after straightforward single-item adds, and added bounded completion-only retries
with explicitly labelled, restricted recovery. Regression tests check that provider errors
do not repeat cart writes or bypass checkout. In the subsequent measured 25-intent run,
intent 02 passed and there were no HTTP 429s or runtime errors. Quotas can still be exhausted
in other runs.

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
The final local regression suite passed **18/18** tests, including catalogue recovery with a
stub provider, bounded rate-limit retries, no duplicate cart writes, early preview, and Render
host validation. These are regression tests, not measured LLM quality scores.
[Raw local evaluation report](reports/local-evaluation.json).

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

## Deployment and engineering notes

The competition demo is deployed on Render with a persistent Neon PostgreSQL database.
The health response confirmed `database_backend=postgresql`, `llm_configured=true` and
`mcp_internal_port=10000`. The 25-intent remote evaluation, 9/9 remote MCP QA tests and
MCP Inspector call further verified the service. See [DEPLOY.md](DEPLOY.md) for setup,
[ARCHITECTURE.md](ARCHITECTURE.md) for design and [verification notes](reports/deployed-verification.md)
for reproduction commands and observed output.

This remains a single-instance competition demo. Render may cold-start and Groq may throttle.
The public test-user endpoint is required by the competition contract; in-memory rate limits
cover signup, login, evaluation-user creation and chat turns. Production use would need stronger
distributed abuse protection, better expiry/cleanup of synthetic users, provider availability
planning and more comprehensive conversational tests. The catalogue cannot establish
allergen cross-contact safety. Do not treat it as a clinical or real-world food safety guarantee.
Never commit .env, API keys, database credentials or issued bearer tokens.

## Video Demo

[Watch the Twiggy Genie walkthrough](https://drive.google.com/file/d/1uD0_YUN7ZVg_D8EbaunoNE9M7N2JPB49/view?usp=sharing)

## Demo Login

- Email: reviewer.twiggy@example.com
- Password: TwiggyReview2026!

This is an intentionally public, synthetic demo account for reviewers.
For isolated testing, create a fresh account or use POST /api/eval/token.

## Feature Status

| Feature | Status |
| --- | --- |
| Authentication and dietary profiles | Implemented |
| Commerce API and order simulator | Implemented |
| Remote MCP server | Implemented and verified |
| Genie conversational agent | Implemented; ambiguity handling has known limitations |
| Backend guardrails | Implemented and tested |
| End-to-end evaluations | Completed |
| Streaming and live order tracking | Implemented |
| Voice input and read-aloud | Browser-dependent |
| Group ordering and preference memory | Not fully implemented |

## AI Usage Log

ChatGPT and Claude were used during development to assist with planning,
implementation, debugging, test design and documentation.

I integrated the code changes, configured the deployment, ran local and
remote tests, investigated runtime errors and verified the MCP integration.

The reported evaluation results are from actual test executions.
Groq is used as the runtime LLM provider for Genie.

