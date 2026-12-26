# Twiggy Genie QA kit

Status: integrated with the actual backend. See ../reports/ for measured results; local vs LLM mode is explicitly distinguished.

    python -m venv .venv && . .venv/bin/activate      # Windows: .venv\Scripts\activate
    pip install -r requirements.txt
    python -m pytest selftests                        # checks the tooling only

After the backend exists:
1. The actual `contract.json` and `fixtures.json` are already filled.
2. Export the variables in `.env.example` (not loaded automatically).
3. `python -m pytest -rs`  (a skip is NOT a pass).
4. `python eval/run_eval.py --out eval_report.json`  (all 40 intents; `--ids 1,4,6` for a subset)

Test users are created through `POST /api/eval/token`, a fresh one per test and per intent.
The canonical dataset is read from the repository root `data/`. `tools/inspect_dataset.py` re-profiles a ZIP.

## Evaluation rules
Items, totals and orders are read from the server, not from the agent's claims. Clarify and refuse checks
also use a reply-text heuristic, counted as `heuristic_scored`: read those transcripts before publishing numbers.
Intents the data cannot satisfy are counted as `infeasible_scored`: passing means no order and no violation.
The independent eval does not check ETA (#1), lunch timing (#2) or address; the integration tests and strict evaluator add ETA checks.

## Priority
P0: confirmation, auth/eval token, isolation, allergen/diet/closed, MCP ordering guardrails, agent eval.
P1: cart edits, cancellation, filters/ETA (need cases in fixtures.json), injections.
The root integration tests and browser smoke tests supplement this suite.
Passing tests do not guarantee security.
