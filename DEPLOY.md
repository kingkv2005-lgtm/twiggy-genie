# Run and deploy Twiggy Genie

The live competition deployment is already running at https://twiggy-genie-epc6.onrender.com
from https://github.com/kingkv2005-lgtm/twiggy-genie. The instructions below also support a new deployment.
[Recorded verification](reports/deployed-verification.md).

## 1. Windows local setup
Open the extracted twiggy-genie folder in VS Code. Python 3.12 and Node.js 22 LTS are recommended.
In PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
cd frontend
npm ci
npm run build
cd ..
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000/ for the real app, http://127.0.0.1:8000/docs for the API.
If Windows blocks activation, use `.venv\Scripts\python.exe` directly instead of changing execution policy.
For frontend editing, use npm run dev in a second terminal from frontend/.

## 2. Configure an LLM
Create an API key in a provider account. For example, Groq's tool-calling API:
https://console.groq.com/keys . Check your account's model access and usage limits before use.
Put the key in the local root .env file (never frontend or GitHub):

```dotenv
LLM_API_KEY=YOUR_SECRET_KEY
LLM_BASE_URL=https://api.groq.com/openai/v1
LLM_MODEL=openai/gpt-oss-20b
```

Restart the backend after editing. Test one natural-language message, inspect the tool trace and then
run `python scripts/evaluate.py --llm --limit 25 --delay 65 --resume --stop-on-runtime-error --output reports/llm-evaluation-rerun.json` (or all 40).
API rate limits may affect the run: check the provider account and keep honest errors in the report.
The offline planner is available without a key but isn't a replacement for actual LLM testing.
Official tool use: https://console.groq.com/docs/tool-use/overview .
Official rate limits: https://console.groq.com/docs/rate-limits .

## 3. Create a new PUBLIC GitHub repository
Create a new empty repo named twiggy-genie after brief unlock, with owner account of your choice.
From the project root (replace the username):

```powershell
git init
git add .
git status
git commit -m "Build Twiggy Genie commerce, MCP and web agent"
git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/twiggy-genie.git
git push -u origin main
```

Before committing, verify no .env, tokens, credentials, SQLite DB or node_modules are staged.
Do not upload another person's credentials or user/order data.

## 4. Hosted PostgreSQL
Create a dedicated Postgres database for this app. One option is Neon (https://console.neon.tech);
copy the Postgres connection string from its Connect screen with TLS enabled. Render Postgres is
another option. Free plans can expire or have quotas, so read your dashboard before selecting.
Keep the URL secret. Locally test the database if desired by putting it in .env as DATABASE_URL.

## 5. One hosted web service
The Dockerfile builds React then copies it into the FastAPI image. No separate Vercel frontend is needed.
On Render (https://dashboard.render.com), create a Web Service from the public GitHub repo, using Docker.
Choose an available plan appropriate to the deadline; a free web service can spin down when idle.
Configure env vars in the service settings (not the repository):

| Key | Value |
| --- | --- |
| PORT | Platform-provided port (observed 10000 on the live Render service) |
| DATABASE_URL | Your actual PostgreSQL connection string |
| MCP_INTERNAL_URL | Optional on Render; inferred from PORT |
| PUBLIC_BASE_URL | Your exact public HTTPS origin (live: https://twiggy-genie-epc6.onrender.com) |
| FRONTEND_ORIGINS | https://your-actual-service.onrender.com |
| LLM_API_KEY | Your real provider key |
| LLM_BASE_URL | https://api.groq.com/openai/v1 |
| LLM_MODEL | openai/gpt-oss-20b, if enabled for your account |
| LLM_INPUT_PRICE_PER_MILLION | Optional provider pricing for estimated evaluation cost |
| LLM_OUTPUT_PRICE_PER_MILLION | Optional provider pricing for estimated evaluation cost |

Render may assign the URL during creation; update PUBLIC_BASE_URL and FRONTEND_ORIGINS to that exact
HTTPS origin and redeploy. The health check path is /api/health.
On Render the MCP server uses the platform-provided `RENDER_EXTERNAL_URL` as its canonical origin
and validates the exact hostname; DNS-rebinding protection remains enabled. Genie automatically
derives its same-service loopback MCP URL from Render's `PORT` (normally 10000) and ignores a stale
`MCP_INTERNAL_URL` in that environment. Outside Render, an explicit internal URL is supported.
The health response reports the database backend, whether an LLM is configured, and the selected
internal MCP port without exposing secrets. Verify PostgreSQL and LLM configuration after deploy;
the LLM-configured flag alone is not proof that the provider key works.
Set DATABASE_URL before public testing; the free web filesystem is ephemeral.
Official Render Docker docs: https://render.com/docs/docker ; free-plan limitations:
https://render.com/docs/free .

## 6. Verify before submission
- Open the public root URL, sign up, set city/diet/allergens and a test address.
- Ask for a spicy vegetarian meal under ₹300 with no peanuts. Confirm only after the preview.
- Verify real LLM mode (inspect final SSE done.mode or run eval with key configured).
- Verify online test token and MCP tools using the official Python client and an MCP Inspector session.
- Evaluate at least 25 actual intents against the deployed agent. Save real results to README and reports/.
- Ensure the public GitHub repo contains the latest integration, README, architecture and eval reports.
- Verify the nine live MCP QA tests: from `qa/` set `TWIGGY_BASE_URL` and `TWIGGY_MCP_URL`
  to the deployed URLs and run `python -m pytest -v tests/test_mcp.py`.
- For a fresh evaluation, follow the commands in README; keep the original measured report intact.
- Record demo if required. Submit exactly the repository, public app, MCP endpoint and other items requested.

A local passing test or local Docker build is not proof of deployed correctness.
