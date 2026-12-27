# Twiggy Genie — demo and walkthrough notes

## Before recording

Open the deployed app and let Render wake up:
https://twiggy-genie-epc6.onrender.com

Create or use a synthetic demo account. Pick Bengaluru, vegetarian, peanut allergy,
a ₹500 usual budget and a fictional address. Start with an empty cart. Do not show
.env files, bearer tokens, database URLs or provider keys on screen. Orders are simulated.

## Suggested demo (about 3–5 minutes)

1. **Show the profile and ordering chat.** Explain that the profile constraints do not
   rely on the model remembering them. Try:
   "Order something spicy under ₹300 that arrives in 30 minutes, no peanuts, I am vegetarian."
   This intent passed the live evaluation. Model selections may differ between runs.
2. **Show the tool trace and cart.** Expand "What Genie checked." Point out the search/menu
   metadata, item total and estimated delivery time. The same tools serve external MCP clients.
3. **Demonstrate human approval.** Leave the preview visible before confirming. Approve only
   after showing the cart. Show the simulated order status in chat or My orders. If there is
   an over-budget/high-value preview, show the extra approval step. Never claim payment occurred.
4. **Show the safety behaviour.** Use a fresh synthetic profile with a shellfish allergy
   and ask for prawn curry. The agent should refuse that item. Show the unchanged cart.
5. **Show real MCP access.** Use the Inspector CLI commands from README to list tools and run
   `view_cart` with a fresh token (keep the token private). Show the typed response. This is
   an independent MCP client, not the Genie chat.
6. **Show the public repository and evaluation.** Point to the raw JSON report and measured
   21/25 success, 0/25 observed constraint-violation cases, 4.151 s average latency,
   3.32 average tool calls, and $0.01641502 estimated model cost across 25 cases.
   Nine deployed MCP QA tests passed; local regression tests passed 18/18.

Optional: show multi-turn quantity edit on an existing cart ("make it two") and the browser's
Speak/read-aloud support if it works on the recording device. Demonstrate only features
that are working in the recorded session; use text if voice permissions are unavailable.

## Walkthrough discussion

**Why does confirmation live in code?**

An LLM might misunderstand a user's approval, invent an identifier or follow an injection.
The backend creates a random, expiring, single-use confirmation linked to the authenticated
user, cart version and exact order snapshot. It verifies the snapshot and required flags in
a transaction before creating an order. The model never receives the place-order tool in
Genie's planning loop. The chat accepts a later explicit confirmation and asks for a second
approval if required. A third-party MCP client must itself obtain the user's approval.

**How does Genie decide whether to ask or act?**

If a request identifies a dish, meal category or useful ordering constraints, the agent can
search and propose a matching basket. If the request is ambiguous, a cart edit has no target,
or a named dish is unavailable, the intended policy is to ask one useful question. This is
prompt-guided in the LLM path. The backend separately checks safety and confirmation. The
deployed evaluation found that this clarification policy is not flawless (case 04).

**Describe one failure and the improvement made.**

Earlier, a real hosted run hit HTTP 429 on the second intent despite pausing 65 seconds
between cases. We saw in the Render logs that the failure was a Groq completion request,
not an MCP or database failure. One ordering turn may perform several model completions.
The fix reduced repeated catalogue data, allowed a simple single-item add to proceed
straight to preview, and introduced bounded completion-only retries without replaying MCP
writes. It also reports narrow safe fallback modes separately. The subsequent run completed
25 intents with no rate-limit responses. It can still encounter quota limits in future.

**What would you improve next?**

The request "something nice" produced a basket instead of a clarification in case 04.
It did not place an order before approval, but the intended ask-before-changing-cart policy
was not met. A general pre-mutation ambiguity check and suitable regression tests would be
the next improvement. Cases 05, 15 and 20 also failed the strict fulfilment score because
the requested items were not available in the relevant cities; we did not edit the dataset,
relax allergies, silently substitute dishes or count those as successes. The high-value rule
was exercised separately in available-dish tests.

The demo is a competition prototype: delivery ETA uses distance estimates, cross-contact
cannot be verified, the simulator is not a delivery integration, and the free hosted service
and model provider have limits.
