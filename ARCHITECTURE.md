# Architecture

## System

```mermaid
flowchart LR
  subgraph Clients
    W[React web app]
    M[MCP client: Claude, Cursor, Inspector]
  end
  subgraph Backend [FastAPI process]
    R[REST API /api]
    X[MCP server /mcp]
    A[Genie agent loop]
    T[app/tools.py: eight typed tools]
    S[app/services: catalogue, cart, orders, guardrails]
    D[Delivery simulator]
  end
  L[Model: offline planner, OpenAI-compatible or Anthropic]
  P[(PostgreSQL)]
  W -->|JSON and SSE| R
  M -->|Streamable HTTP, bearer token| X
  R --> A
  A <--> L
  R --> T
  X --> T
  A --> T
  T --> S --> P
  D --> S
```

`app/tools.py` is the join. MCP, REST and the agent call the same functions with the same Pydantic inputs, so there is one cart and one set of rules. `test_whole_order_over_mcp_and_shared_state_with_rest` asserts that both views of the cart are identical.

## Backend

| Path | Job |
|---|---|
| `app/main.py` | App factory, middleware, error handling, health checks, simulator task, MCP mount |
| `app/api/` | REST routes, bearer auth, rate limits, SSE endpoints |
| `app/mcp_server.py` | Publishes `app/tools.py` over MCP and verifies tokens |
| `app/tools.py`, `app/schemas.py` | The eight tools and every typed input and output |
| `app/services/guardrails.py` | Diet, allergen and injection rules |
| `app/services/cart.py` | Cart changes and all price arithmetic |
| `app/services/orders.py` | Preview, placement, tracking, cancellation, simulator |
| `app/services/catalog.py`, `geo.py` | Search, opening hours, distance, ETA |
| `app/services/discovery.py` | Browsing, suggestions, favourites, recommendations, reorder |
| `app/services/options.py` | Dish choices: prices, allergens and diet checked like the dish |
| `app/services/activity.py` | Request counts and tool runs for the dashboard |
| `app/services/group_plan.py` | Meals for several people within one budget |
| `app/agent/` | Turn loop, message reading, prompt, model adapters |

Each request or tool call is one database transaction. Domain failures raise `DomainError`, which becomes a JSON error over REST, a tool error over MCP, and a structured tool result for the agent.

**ETA** = slowest dish's preparation time + travel time. Travel is straight-line distance × 1.3 ÷ 22 km/h + 4 minutes for handover. There is no randomness. The start point is the customer's shared position, else the centre of the area they chose, else the city centre, and the site says which. The dataset has no delivery radius, so none is claimed: a restaurant delivers within its own city, and distance and time are shown.

**Price** = dishes + packaging (₹5 a portion, up to ₹30) + delivery (₹15 + ₹4/km, up to ₹60) + 5% tax on dishes. These fees are this project's assumptions.

## Frontend

React, TypeScript, Vite, Tailwind, React Router and Zustand. Pages load on demand. The 3D code is a separate chunk that loads after the text has painted.

- `src/three/Stage.tsx` owns the canvas. It stops rendering when off screen or in a background tab, caps pixel density, honours reduced motion, and shows a still image when WebGL is missing, still loading or lost.
- `src/lib/chat.ts` turns the agent's event stream into messages, trace steps, cart updates and Genie's animation state.
- `src/lib/order.ts` follows an order through Server-Sent Events, for the tracking page and the chat, and reconnects with growing waits.
- `src/lib/page.tsx` loads each page's code before it is needed, so moving between pages shows no placeholder.
- 3D is used only by the intro film, and loads only when a visitor starts it. Nothing is drawn until every shader is built, so they build in parallel and the film does not stall.

## Agent turn

```mermaid
sequenceDiagram
  participant C as Customer
  participant O as Orchestrator
  participant L as Model
  participant T as Tools
  C->>O: message
  O->>O: read limits, decide if this is a clear yes to an earlier bill
  loop up to 12 rounds
    O->>L: history, limits, tool schemas
    L-->>O: text or tool calls
    O->>O: force limits in, refuse place_order without approval
    O->>T: run in its own transaction
    T-->>O: result or refusal
    O-->>C: tool_start, tool_end, cart, card, delta events
  end
  O-->>C: done
```

The model proposes and code decides:

- Limits stated in chat are parsed by `nlu.py` and merged into every tool call. A model can tighten them but not drop them.
- `place_order` runs only if a bill was shown in an **earlier** turn and this message is an unhedged yes, or the Confirm button sent that bill's id. The orchestrator supplies the confirmation id; the model's own value is ignored.
- One yes allows one attempt. On the website it takes a click: a typed yes opens the confirmation screen, and only **Confirm & pay** sends the bill's id. API and MCP clients without a screen can still answer in words.
- Above ₹2,000, a typed yes is asked for a second time by the server itself. The website has a tick box instead. Over MCP, `place_order` is refused until the client sends `acknowledge_high_value`; the server cannot see whether that client really asked its user.
- The Confirm button skips the model: the server acts on the bill id and words the result itself. An old bill is refused with a new one, and a second press names the order already placed.
- If a model says an order was placed and no order tool succeeded, the server adds a correction to the reply.
- If a model lists a priced dish that no tool returned, the answer is thrown away and the built-in planner answers from the real menus.
- The page works out what became of a bill from orders and the live cart version (`frontend/src/lib/bills.ts`), never from its place in the chat.

- A typed yes counts only straight after a bill. If anything else was said in between, Genie shows the bill again.
- "Remember…" saves diet, allergies, budget or spice to the profile, in code. Diet and allergies can only get stricter this way.

**Groups.** `app/agent/group.py` handles messages that describe several people, with every provider. It calls the same guarded tools, and `app/services/group_plan.py` picks the combination: cheapest dish for each person first, then one swap at a time for the best gain that still fits the budget. Totals use the cart's own price function, so the estimate equals the bill.

**Several dishes in one message.** `app/agent/many.py` gives each dish its own search and `add_to_cart` call, reads the menus of up to three restaurants, and picks the one that has most of the dishes, or the restaurant already in the cart. It then calls `view_cart` and reports a dish as added only if the cart shows it. Dishes left out are named with the reason. One cart belongs to one restaurant, so dishes from two restaurants need two orders.

**Offline planner.** With `LLM_PROVIDER=offline`, a rule-based planner implements the same `Provider` interface. It lets the project run and be tested with no key. It is not a language model, and it misses phrasings a model would understand.

### One conversation, tool by tool

| The customer says | Tools, in order |
|---|---|
| "I want chicken biryani under Rs.300 in Hyderabad" | `search_restaurants`, then `get_menu` for up to three kitchens. A dish is recommended only if its menu still has it at that price |
| "Add the second one to my cart" | `add_to_cart`, then `view_cart`. The reply quotes what the server read back |
| "Place my order" | `preview_order`. The bill is shown and Genie asks |
| "Yes" | `place_order` with that bill's confirmation id |
| "Track my order" | `track_order` |

`nlu.city_in` reads a city from the message, so "in Hyderabad" is a place and "Hyderabadi" is a dish. Orders are still delivered only in the city of the customer's address, and Genie says so when they differ.

## Data model

```mermaid
erDiagram
  users ||--o| carts : has
  users ||--o{ addresses : saves
  users ||--o{ access_tokens : holds
  users ||--o{ orders : places
  restaurants ||--o{ dishes : serves
  dishes ||--o{ dish_allergens : contains
  carts ||--o{ cart_items : holds
  dishes ||--o{ cart_items : in
  users ||--o{ order_confirmations : receives
  order_confirmations ||--o| orders : "becomes, once"
  orders ||--o{ order_items : lists
  orders ||--o{ order_status_events : records
```

Every table, constraint and migration is in [docs/DATABASE.md](docs/DATABASE.md).

## Order confirmation

```mermaid
stateDiagram-v2
  [*] --> Cart
  Cart --> Previewed: preview_order validates everything, issues id
  Previewed --> Cart: cart, price, limit or address changes (id stops matching)
  Previewed --> Expired: 10 minutes
  Previewed --> Placed: place_order revalidates under row locks
  Placed --> [*]: id marked used
```

The id is stored with a SHA-256 fingerprint of the cart id and version, items, prices, total, limits and the full delivery address, not only its id, because an address can be edited. The cart version rises on every change, so changing a quantity and changing it back still invalidates the bill. `place_order` checks, in order: owner, unused, unexpired, safety and availability, fingerprint, over-budget approval, above-₹2,000 approval. A unique constraint on `orders.confirmation_id` is the final backstop; a test fires eight simultaneous placements and gets one order.

## Security

| Risk | Control |
|---|---|
| Stolen database | Argon2id passwords; only SHA-256 hashes of tokens |
| Token misuse | Opaque 256-bit tokens, checked in the database on each request, revocable, expiring |
| Reading someone else's data | Every query is scoped by user id. Someone else's order or confirmation looks the same as a missing one |
| Unsafe food | Server-side rules on add, preview and placement. Unknown allergen data is treated as unsafe for anyone with an allergy |
| Prompt injection in menus | Text that reads like instructions is withheld before any model or page sees it. Tool results are labelled as untrusted. Even a fully hijacked model still can't pass the rules above |
| Script injection | Model text is rendered as text. The Docker web server sends a content security policy |
| SQL injection | SQLAlchemy bound parameters; search terms are reduced to letters and digits |
| Brute force | Per-IP limits on sign-in and token creation, per-user limit on chat |
| DNS rebinding | Host and Origin checks on `/mcp` |

## Trade-offs

- **Opaque tokens instead of JWT.** One indexed lookup per request buys immediate revocation.
- **Token in `localStorage`.** Simple, and the same scheme MCP uses, but readable by any script that gets onto the page. An HttpOnly cookie would be the next step.
- **Stateless MCP.** Any instance can serve any request. Server-initiated messages aren't available, and these tools don't need them.
- **One process.** The rate limiter is in memory, so run one worker or add a shared limiter. The simulator uses `SKIP LOCKED` and is already safe with several.
- **Substring search.** Fine for a few thousand dishes. Use trigram or full-text indexes for much larger catalogues.
- **Pattern-based injection filter.** It can be evaded, which is why nothing depends on it alone.
