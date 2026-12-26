# REST API

Base URL in development: `http://localhost:8000`. Interactive reference: `/docs`. Send `Authorization: Bearer <token>` unless marked public.

Errors always look like this:

```json
{"error": {"code": "DIET_VIOLATION", "message": "Chicken 65 is nonveg, which is not veg.", "details": {}}}
```

## Accounts

| Method and path | Purpose |
|---|---|
| `POST /api/auth/register` (public) | `email`, `password` (8+), `full_name`, `city`. Returns a token and the user |
| `POST /api/auth/login` (public) | `email`, `password` |
| `POST /api/auth/logout` | Revokes the current token |
| `POST /api/auth/mcp-token` | Creates a separate token for an MCP client |
| `POST /api/eval/token` (public) | Creates a fresh user and returns `{"token": "..."}`. Unknown fields such as `id` are accepted and ignored |
| `GET /api/areas?q=&city=` (public) | Localities that can be picked by hand |
| `POST /api/locate` (public) | The served city and area for a shared position. Stores nothing |
| `GET /api/me`, `PATCH /api/me` | Profile: `full_name`, `phone`, `city`, `default_budget` |
| `PUT /api/me/preferences` | `diet`, `allergens`, `spice_preference` (0 to 3), `default_budget` |
| `GET /api/me/taste` | What past orders suggest: cuisines, dishes, last order |
| `POST /api/me/addresses`, `PUT /api/me/addresses/{id}` | Add or edit an address. Editing the delivery address cancels any open bill |
| `POST /api/me/addresses/{id}/default`, `DELETE /api/me/addresses/{id}` | Choose or delete an address |

Diets are `veg`, `jain`, `eggetarian` and `nonveg`. Known allergens are `peanuts`, `tree_nuts`, `dairy`, `gluten`, `eggs`, `soy`, `fish`, `shellfish`, `sesame` and `mustard`. Common synonyms are mapped, and unknown names are kept and matched exactly.

## Catalogue

| Method and path | Purpose |
|---|---|
| `GET /api/public/featured?city=` (public) | Top-rated restaurants |
| `GET /api/public/restaurants?city=` (public) | The search below, without a profile. Same filters |
| `GET /api/public/cuisines?city=` (public) | Cuisines in a city |
| `GET /api/cities` (public), `GET /api/cuisines` | Lists |
| `GET /api/restaurants` | Filters: `q`, `cuisine`, `diet` (tightens the profile, never loosens it), `pure_veg`, `min_price`, `max_price`, `min_rating`, `max_eta`, `open_only`, `sort`, `limit` |
| `GET /api/restaurants/{id}/menu` | Full menu. Unsafe dishes are included with `safe_for_you: false` and reasons; add `include_unsafe=false` to hide them |
| `GET /api/dishes/{id}` | One dish |

Restaurant and dish ids are the dataset's own (`R001`, `D0001`). Rows from the sample catalogue use UUIDs. Both forms are accepted.

Search results carry `price_band` (1 to 4) when the catalogue has no price for two.

## Discovery

| Method and path | Purpose |
|---|---|
| `GET /api/home` | Everything the Discover page needs in one request: sections, recommendations, best sellers, combos, recently viewed, highest rated dishes, closest and highest rated restaurants, active orders, past orders |
| `GET /api/dishes` | Dishes across open restaurants. Filters: `section`, `q`, `diet`, `kind=nonveg`, `max_price`, `min_spice`, `without` (allergens), `max_eta`, `sort`, `limit`. Also counts each section |
| `GET /api/public/dishes?city=` (public) | The same without a profile |
| `GET /api/suggest?q=` | Search suggestions: dishes, categories, restaurants |
| `GET /api/dishes/{id}/related` | What goes with a dish, and more like it, from the same kitchen |
| `GET /api/recommendations` | Dishes with the reason for each |
| `GET /api/best-sellers` | Counted from real orders. Empty until something has sold five portions |
| `GET /api/me/favourites`, `PUT` and `DELETE /api/me/favourites/{dish_id}` | Favourites |
| `GET /api/me/favourite-restaurants`, `PUT` and `DELETE /api/me/favourite-restaurants/{id}` | Saved restaurants |
| `GET`, `PUT` and `DELETE /api/me/searches` | The last eight searches. `PUT` takes `text`; `DELETE` forgets them all |
| `GET /api/me/recent`, `PUT /api/me/recent/{dish_id}` | Recently viewed |

## Cart and orders

| Method and path | Purpose |
|---|---|
| `GET /api/cart`, `DELETE /api/cart` | View or empty |
| `POST /api/cart/items` | `dish_id`, `quantity`, `mode` (`add` or `set`), `replace_cart`, `options` (choice codes). The same dish with other choices is another line |
| `DELETE /api/cart/items/{dish_id}` | Remove a dish |
| `POST /api/orders/preview` | Checks everything and returns the bill with a `confirmation_id` |
| `POST /api/orders` | `confirmation_id`, plus `approve_over_budget` and `acknowledge_high_value` when the preview asks for them |
| `GET /api/orders?active=true` | History |
| `GET /api/orders/{id or code}` | Status and simulated progress |
| `GET /api/orders/{id}/stream` | The same as Server-Sent Events (`order`) until the order ends |
| `POST /api/orders/{id}/reorder?replace=` | Refills the cart at today's prices and names anything it had to leave out. Never orders |
| `POST /api/orders/{id}/cancel` | Before preparation starts |

## Genie

`POST /api/genie/chat` with `message`, optional `conversation_id`, and optional `confirm` (a confirmation id from the bill on screen). The response is a Server-Sent Event stream:

| Event | Data |
|---|---|
| `conversation` | `conversation_id` |
| `tool_start`, `tool_end` | Real tool executions: name, arguments, outcome, milliseconds |
| `cart` | The cart after a change |
| `card` | `results`, `menu`, `plan`, `preview` or `order` data to display. An order carries the `confirmation_id` of its bill; in saved conversations each `preview` card has `order` with the id and code it became, or null |
| `phase` | A step between tools that really ran: reading the request, checking preferences, comparing options |
| `review` | With `popup: true`: the customer is ready, open the confirmation screen for this `confirmation_id` |
| `memory` | What was just saved to the profile, after "remember…" |
| `delta` | A piece of the reply |
| `done` | Full text, tool count, latency, token usage |
| `error` | A safe message |

Also: `GET /api/genie/status`, `GET /api/genie/conversations`, and `GET` or `DELETE /api/genie/conversations/{id}`.

## Evaluation

`GET /api/evaluation` returns saved evaluation reports, past runs, catalogue counts and the tool list. It contains no customer data.

## Health

`GET /health` says the process is up. `GET /health/ready` also checks the database and returns the restaurant count.

## Error codes

`UNAUTHENTICATED` `BAD_CREDENTIALS` `EMAIL_TAKEN` `RATE_LIMITED` `INVALID_INPUT` `NOT_FOUND` `DIET_VIOLATION` `DIET_UNKNOWN` `DIET_CONFLICT` `ALLERGEN_VIOLATION` `ALLERGEN_UNKNOWN` `ALLERGEN_CONFLICT` `DISH_UNAVAILABLE` `RESTAURANT_CLOSED` `DIFFERENT_RESTAURANT` `BAD_QUANTITY` `BAD_OPTION` `WHICH_LINE` `CART_NOT_EMPTY` `NOTHING_TO_REORDER` `NOT_IN_CART` `EMPTY_CART` `NO_ADDRESS` `OUT_OF_AREA` `CONFIRMATION_INVALID` `CONFIRMATION_USED` `CONFIRMATION_EXPIRED` `CART_CHANGED` `BUDGET_APPROVAL_REQUIRED` `HIGH_VALUE_APPROVAL_REQUIRED` `ALREADY_CANCELLED` `TOO_LATE_TO_CANCEL`
