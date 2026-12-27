# Deployed verification — 27 December 2026

Recorded from the project's actual deployment and terminal runs during final verification.
These notes distinguish live evidence from earlier local regression tests. Raw deployed
intent results are in [llm-evaluation-v3.json](llm-evaluation-v3.json).

## Service

- App: https://twiggy-genie-epc6.onrender.com
- MCP: `https://twiggy-genie-epc6.onrender.com/mcp`
- Repository: https://github.com/kingkv2005-lgtm/twiggy-genie
- Render Docker web service, persistent Neon PostgreSQL.

PowerShell health check:

```powershell
Invoke-RestMethod "https://twiggy-genie-epc6.onrender.com/api/health"
```

Observed terminal response after switching to PostgreSQL:

```text
status database_backend llm_configured mcp_internal_port
------ ---------------- -------------- -----------------
ok     postgresql       True           10000
```

The health flag confirms configuration, not provider access by itself. The two-intent
smoke test then passed 2/2 with no rate-limit responses or fallback cases; the full
25-intent run subsequently passed 21/25 with zero measured constraint-violation cases.

## Remote MCP QA

From the repository root, with the Python environment activated:

```powershell
cd qa
$env:TWIGGY_BASE_URL = "https://twiggy-genie-epc6.onrender.com"
$env:TWIGGY_MCP_URL = "https://twiggy-genie-epc6.onrender.com/mcp"
python -m pytest -v tests/test_mcp.py
cd ..
```

Final deployed run (after PostgreSQL migration): **9 passed in 18.80s**.

| Check | Result |
| --- | --- |
| Tool list, descriptions and schemas | PASS |
| Identity cannot be supplied as a tool argument | PASS |
| Read-only tool call | PASS |
| Unknown tool is an error | PASS |
| Missing auth header is rejected | PASS |
| Invalid auth header is rejected | PASS |
| Valid order workflow | PASS |
| Forged confirmation is rejected | PASS |
| Above ₹2,000 cannot be placed on first call | PASS |

This suite checks the deployed MCP protocol, not just direct function calls.

## Official MCP Inspector client

```powershell
$base = "https://twiggy-genie-epc6.onrender.com"
$body = @{diet="veg"; allergens=@("peanut"); city="Bengaluru"; budget=500} | ConvertTo-Json
$token = (Invoke-RestMethod -Method Post -Uri "$base/api/eval/token" -ContentType application/json -Body $body).token
npx --yes @modelcontextprotocol/inspector --cli "$base/mcp" --transport http --method tools/list --header "Authorization: Bearer $token"
npx --yes @modelcontextprotocol/inspector --cli "$base/mcp" --transport http --method tools/call --tool-name view_cart --header "Authorization: Bearer $token"
```

The submitted terminal output for the real `view_cart` invocation returned
`isError: false`, text content and structured content. Relevant response fields
(excerpt, not a new execution):

```json
{
  "structuredContent": {
    "items": [],
    "total": 0,
    "currency": "INR",
    "eta_minutes": 0,
    "budget": 500,
    "over_budget": false,
    "high_value": false,
    "version": 0
  },
  "isError": false
}
```

The fresh user's budget and empty cart were returned over Streamable HTTP with a bearer
token. Tokens and database credentials are intentionally not included in this report.

## Local results (separate evidence)

- Final local integration/regression tests: 18/18 passed.
- Earlier independent QA: 73/73 live backend/MCP checks and 7/7 harness self-tests.
- Earlier temporary PostgreSQL integration suite: 7/7 passed.
- Earlier browser smoke and React production build: passed. See [test-results.txt](test-results.txt).
- Strict local planner evaluation: [35/40 (87.5%)](local-evaluation.json). Not a real-LLM result.

These runs cover different versions, scopes and environments, so no combined pass-rate
is calculated. The final hosted evaluation is the primary agent-quality evidence.
