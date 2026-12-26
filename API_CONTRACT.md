# Twiggy Genie — frontend & QA integration contract

Backend base URL in development: `http://127.0.0.1:8000`.
Frontend should use `VITE_API_BASE_URL` (without trailing slash).
Swagger UI: `/docs`. JSON schema: `/openapi.json`.

## Authentication

All endpoints except signup, login, health and eval token require:
`Authorization: Bearer <token>`. Do not put bearer tokens in a URL or logs.

### POST /api/auth/signup
```json
{"name":"Vishal","email":"vishal@example.com","password":"minimum8chars","profile":{"city":"Chennai","diet":"veg","allergens":["peanut"],"budget":500,"address":"Delivery address","lat":13.0827,"lng":80.2707}}
```
The profile is optional (default Chennai, veg, budget 500). Response (201):
```json
{"token":"opaque-token","user":{"id":"uuid","name":"Vishal","email":"vishal@example.com","profile":{"diet":"veg","allergens":["peanut"],"city":"Chennai","budget":500,"address":"Delivery address","lat":13.0827,"lng":80.2707}}}
```

### POST /api/auth/login
Body: `{"email":"vishal@example.com","password":"minimum8chars"}`. Same response as signup (200).

### POST /api/eval/token
Body: `{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}`.
Response: `{"token":"opaque-token"}`. Each call creates a fresh synthetic user.

### GET / PUT /api/profile
GET returns the profile object directly. PUT accepts the complete profile object and returns it.
Allowed diets: veg, jain, eggetarian, nonveg. Supported cities: Bengaluru, Mumbai, Delhi, Hyderabad, Chennai, Pune.
Supported allergens: peanut, tree_nut, dairy, gluten, soy, egg, shellfish. Coordinates optional, both or neither.
Changing profile clears existing cart and invalidates confirmations; warn users before saving.

## Commerce

### POST /api/restaurants/search
Body (all fields optional):
```json
{"query":"restaurant name","city":"Chennai","cuisine":"South Indian","diet":"veg","veg":true,"max_price":300,"min_rating":4,"max_eta_minutes":30,"exclude_allergens":["peanut"],"min_spice":3,"max_spice":5,"dish_name":"dosa","limit":20}
```
Returns `{"restaurants":[Restaurant,...]}`. A restaurant object has:
id, name, city, cuisine, rating, lat, lng, is_open, open_hours, price_band, distance_km,
eta_minutes, min_price, matching_dishes, sample_dishes (up to 3 Dish objects).
Closed restaurants are excluded from search. Description is intentionally not returned.

### GET /api/restaurants/{id}/menu
Optional query param `max_price`. Returns:
```json
{"restaurant_id":"R001","is_open":true,"dishes":[{"id":"D0001","restaurant_id":"R001","name":"Mysore Masala Dosa","veg_type":"veg","jain_friendly":false,"spice_level":4,"allergens":[],"price":343,"prep_minutes":10,"rating":4.1,"eta_minutes":25}]}
```
Values in examples are illustrative; never hardcode them. Menu results are filtered for the signed-in user.

### GET /api/cart
Cart object:
```json
{"items":[{"id":"D0001","restaurant_id":"R001","name":"Mysore Masala Dosa","veg_type":"veg","jain_friendly":false,"spice_level":4,"allergens":[],"price":343,"prep_minutes":10,"rating":4.1,"eta_minutes":25,"quantity":1,"subtotal":343,"restaurant_name":"Chaat Hub 1"}],"total":343,"currency":"INR","eta_minutes":25,"budget":500,"over_budget":false,"high_value":false,"version":1,"constraints":{"max_total":null,"diet":null,"exclude_allergens":[],"max_eta_minutes":null,"min_spice":null,"max_spice":null}}
```

### POST /api/cart/items
Add: `{"dish_id":"D0001","quantity":1,"mode":"add"}`.
Set: `{"dish_id":"D0001","quantity":2,"mode":"set"}`.
Remove: `{"dish_id":"D0001","mode":"remove"}`.
Swap atomically: `{"dish_id":"D0002","replace_dish_id":"D0001","quantity":1}`.
Optional `constraints` object: max_total, diet, exclude_allergens, max_eta_minutes, min_spice, max_spice.
Response is the updated Cart object. Only one restaurant is allowed in a cart.

### POST /api/orders/preview
No body. Response:
```json
{"confirmation_id":"random-token","expires_at":1798000000,"cart":{},"address":"Delivery address","city":"Chennai","requires_budget_override":false,"requires_high_value_confirmation":false,"message":"Please confirm your cart before placing the order."}
```
`cart` is the full Cart object, not empty in practice. expires_at is Unix seconds.
Preview invalidates older confirmations. Show full basket, total and ETA. Require explicit user approval.

### POST /api/orders/place
```json
{"confirmation_id":"random-token","confirm_over_budget":false,"confirm_high_value":false}
```
Set budget/high-value flags to true ONLY after explicit separate approval where required.
Returns Order:
```json
{"id":"O123456789ABC","status":"PLACED","created_at":1798000000,"cart":{},"address":"Delivery address","city":"Chennai"}
```
The order includes a full immutable cart snapshot. Preview ID expires after 5 minutes and is single-use.

### GET /api/orders
Returns `{"orders":[Order,...]}` (newest first).
GET /api/orders/{id} returns one Order.
POST /api/orders/{id}/cancel returns one Order, status CANCELLED (only before preparation).
GET /api/orders/{id}/stream: SSE event `order` containing the full Order on each status change.
Statuses: PLACED, ACCEPTED, PREPARING, OUT_FOR_DELIVERY, DELIVERED, CANCELLED.
Use fetch streaming for bearer authentication (native EventSource cannot set Authorization header).

## POST /api/chat — Genie SSE

Body: `{"message":"spicy vegetarian meal under 300"}`.
Response content type: text/event-stream. Each event is two lines followed by a blank line:

```
event: tool_call
data: {"name":"search_restaurants","arguments":{"max_price":300},"status":"running"}

event: tool_result
data: {"name":"search_restaurants","status":"success","result":{"matches":3}}

event: delta
data: {"text":"I found "}

```

Event types:
- `tool_call`: name, arguments, status ("running").
- `tool_result`: name, status ("success"/"error"), result summary or error.
- `delta`: text chunk; append to current assistant message.
- `cart`: entire Cart directly (replace live cart state).
- `preview`: entire Preview directly (display a confirmation card).
- `order`: entire Order directly (display order tracking).
- `error`: message; show readable failure.
- `done`: message (full final text), mode (local/llm/error), tool_calls, input_tokens, output_tokens, cost_usd,
  awaiting_confirmation, confirmation_phase (1 or 2, null otherwise).

Important: for Genie chat, the button labelled Confirm must send `{"message":"yes","confirmation_id":"<current preview id>"}` to /api/chat,
NOT call /api/orders/place directly. For a high-value/over-budget cart, the agent asks again; the second
button/yes is the extra approval. A "no" message declines. Disable controls while a turn streams.
Use the final done.message as authoritative if delta assembly differs. Clear the previous preview
if awaiting_confirmation is false. Requests are serialized per user.

## Errors

Commerce errors: HTTP 400/401/404/409/422/429 with `{"detail":"Human-readable reason","code":"machine_code"}`.
Pydantic validation errors: HTTP 422 with detail array. Make API helper handle both.
MCP errors use official tool error results.

## MCP

At `POST /mcp` (Streamable HTTP). All 8 tools have typed inputs and structured outputs.
Parameters are discoverable through MCP tools/list. Tool names:
search_restaurants, get_menu, add_to_cart, view_cart, preview_order, place_order, track_order, cancel_order.
