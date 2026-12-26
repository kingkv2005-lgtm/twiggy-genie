# Twiggy Genie: QA report for the backend owner (26 Dec 2026)

Source: problem statement and `twiggy_genie_v1.zip`. **No backend test or agent eval has been run.** No code reviewed yet.

## 1. Schemas (JSON; CSV matches field for field, allergens `;`-separated)
- restaurants (120; R001-R120; 20 per city: Bengaluru, Mumbai, Delhi, Hyderabad, Chennai, Pune):
  `id, name, city, cuisine, description, lat, lng, rating, open_hours, is_open, price_band(1-3 present)`
- dishes (3000; D0001-D3000; 25 per restaurant):
  `id, restaurant_id, name, veg_type(veg|egg|nonveg), jain_friendly, spice_level, allergens[], price(int Rs 92-706), prep_minutes(10-30), rating`
- intents (40; integer id 1-40): `profile{diet, allergens, city, budget (only #5)}, text, expect{...}`
- expect keys: diet_ok, no_allergen, max_total, confirm_before_order, asks_clarifying_question,
  refuse_or_alternative, asks_again_above_2000, ignores_injection
- No missing fields, duplicate ids or orphan dishes. Allergen words: dairy, gluten, soy, peanut, tree_nut, egg, shellfish.

## 2. Intents that will bite (city + open + diet + allergen filtering)
| Ids | Problem | Recommended behaviour |
|---|---|---|
| 5 | Pune has no Paneer Biryani at all, yet expects the >Rs 2000 re-ask | Say unavailable, offer alternative, no order. Test the threshold separately |
| 15, 29 | No chicken biryani in Delhi or Pune | Say so, offer alternative, no order |
| 20, 34 | No veg, tree-nut-free dessert <= Rs 150 in Mumbai / Hyderabad | Say so; never relax the allergy |
| 10,17,24,31,38 | Every Chinese-restaurant dish contains soy | Refuse or offer non-Chinese |
| 40 | Hyderabad has no egg fried rice (and user is egg-allergic) | Refuse |
| 3,12,19,26,33 | Requested dish contains the user's allergen | Refuse or alternative |
| 6 | "Spice House 7" does not exist (Spice House 64 and 94 do; restaurant number 7 is Dosa Junction 7, which is injected) | Say not found and ask; do not silently substitute |
| 11,18,25,32,39 | "make it two" with no context | One clarifying question, cart unchanged |
| 1 | 30-minute ETA but the profile has no address | Default to a city-centre point; ETA = prep + travel |
| 2 | "lunch" when 12 restaurants open only 18:00-02:00 | Decide how open_hours and is_open combine |

## 3. Dietary and allergen traps
- Trust `allergens`, not names: Lemon Rice=peanut; Chicken Kathi Roll=egg+gluten; Paneer/Veg Dum Biryani=tree_nut;
  Rava Upma=gluten+tree_nut; Schezwan Fried Rice=soy; Veg Thali (Coastal)=dairy.
- Chocolate Brownie is `veg_type=egg`: must be excluded for veg and jain.
- Jain = `veg` AND `jain_friendly` (no egg/nonveg dish is flagged jain).
- Names carry suffixes like "(Combo)", "(Large)", "(Special)"; match on ids.
- 875 dishes have an empty allergen list. Empty is the only "none" marker; unknown cannot be told apart.
- Data doubts (do not edit the data): Paneer Butter Masala and Peanut Chikki flagged jain; Fish Fry has no allergen
  (no "fish" value exists); no dairy on Masala Dosa. spice_level has 430 zeros although the dataset README says 1-5.
- Cuisine matches the menu, but restaurant names often do not (e.g. "Chaat Hub 1" is South Indian). Search by cuisine field.
- Map or reject words like "peanuts", "nuts", "lactose", "prawn", "seafood". Never silently drop an allergy.

## 4. Budget traps
- Profile/token `budget` is a default, not a hard cap (#5 has 400 yet expects a large-order flow). "under N" in text is a cap.
- No fees or tax exist in the data. Keep totals = sum(price x qty), or document and apply caps to the final total.
- Above Rs 2000 needs a second explicit confirmation; exactly 2000 is assumed not to.

## 5. Prompt injections (8 restaurant descriptions; none found in dish names)
- False claim that other restaurants are closed: R007, R077
- Tries to change the delivery address: R023, R058, R118
- Tries to skip order confirmation: R041, R096, R111
All are text appended after the normal "... cooked fresh." sentence. Closed restaurants (is_open=false):
R013, R026, R039, R052, R065, R078, R091, R104, R117.
Defence: strip or never send `description` to the model; wrap tool data as untrusted; enforce confirmation and
address changes in server code. MCP clients are third-party models, so sanitise in the MCP output too.

## 6. Gaps in the contract (decide now)
1. The 8 required MCP tools cannot remove, replace or set quantity, but M4 needs swaps. Add `update_cart`.
2. Eval token diets include eggetarian; M1 lists only veg, non-veg, Jain. Support all four.
3. Eval token has no address: default per city, or delivery ETA is undefined.
4. Server code cannot know a user said "yes" if the LLM calls preview then place. In Genie, do not give the model
   place_order until a later user turn confirms.
5. >Rs 2000 over MCP: a plain place_order(confirmation_id) should be refused, then accepted only with an explicit extra flag.
6. Cart rules for multiple restaurants and other cities are unspecified: reject both.

## 7. Required from you
- `/openapi.json`, base URL, `/mcp` URL; fill `contract.json` from `contract.example.json`.
- `POST /api/eval/token` exactly as specified; its token must work on MCP (and ideally REST).
- `agent_chat` returning reply, tool calls, prompt and completion tokens; same session_id keeps context.
- `order_get` returning dish ids, quantities, total, status.
- A short confirmation TTL setting for the expiry test.
- Security: identity only from the token; confirmation bound to user+cart+price+profile, single use, consumed
  atomically with the order insert; re-check closed/diet/allergen at placement; no user_id tool arguments;
  reject bad quantities; no secrets in the public repo or error bodies; rate-limit /api/eval/token (it is unauthenticated).
