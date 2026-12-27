# Twiggy Genie

**A world of flavour. A touch of magic.**

A food-ordering platform with its own AI assistant, built for India AI Open, Round 2 (AI Engineer, Build). Order by browsing, by chatting with Genie, or from any MCP client such as Claude Desktop or Cursor. All three share one cart, one set of rules and one database.

## Live links

The site runs on Render's free plan, which sleeps after 15 minutes without visitors. If nobody has opened it for a while, the first page takes about a minute.

| What | Address |
|---|---|
| Website | https://twiggy-genie-mvwk.onrender.com |
| Evaluator token | `POST https://twiggy-genie-mvwk.onrender.com/api/eval/token` |
| MCP server | `https://twiggy-genie-mvwk.onrender.com/mcp` |

Get a token from the live site, then send it as `Authorization: Bearer <token>` to the MCP server or the API:

```bash
curl -X POST https://twiggy-genie-mvwk.onrender.com/api/eval/token -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Hyderabad","budget":500}'
```

## Features

- **The whole official dataset:** 120 restaurants and 3,000 dishes in PostgreSQL, under their original ids (`R001`, `D0001`).
- **Food commerce:** search and filters, menus, cart, bill, checkout, live tracking, cancelling, order history.
- **Order map:** the restaurant, the delivery point and the direct line between them. No invented rider.
- **Map:** restaurants at the dataset's own coordinates; press anywhere to deliver there.
- **Location:** share a position, search for an area, or save several addresses. Results, distance and delivery time follow.
- **MCP server:** eight typed tools at `/mcp` over Streamable HTTP, with a bearer token for each user.
- **Search:** finds a dish by name, part of a name, misspelling, other name, cuisine, restaurant or a sentence such as "veg burgers under 200". When nobody sells the dish, it says so and shows only dishes that are really alike.
- **Voice:** speak to Genie in Chrome, Edge or Safari. The words appear in the chat and go through the same agent as typed ones. No key is needed.
- **Genie:** streams replies, shows each tool call, edits the cart ("make it two", "swap the paneer"), takes several dishes with their own quantities in one message and names any it could not add, asks when a request is vague, and plans meals for groups.
- **Rules in code:** diet, allergies, budget, closed restaurants, prompt injection and order confirmation are enforced by the server, whatever a model says. Allergies are understood in everyday words and common misspellings ("shrimps", "cashew nuts", "penuts"). One that menus don't list, such as celery, is refused out loud instead of being ignored. Fish, sesame and mustard are not listed by the challenge menus either: dishes that mention them are blocked, and the customer is warned that the rest cannot be guaranteed.
- **Cinematic intro:** an 18-second 3D film. Nothing 3D loads until a visitor chooses to watch it, and it is taken down when it ends.

## Technology

React, TypeScript, Vite, Tailwind CSS and Three.js; Python, FastAPI, Pydantic, SQLAlchemy and Alembic; PostgreSQL 16; the official MCP Python SDK. The design is explained in [ARCHITECTURE.md](ARCHITECTURE.md).

## Run it on Windows (PowerShell)

You need Python 3.12, Node.js 22 or later, and PostgreSQL 14 or later. Run these from the project folder.

**1. PostgreSQL.** Use an installed server, or start one in Docker:

```powershell
docker run -d --name twiggy-db --restart unless-stopped -p 5433:5432 -e POSTGRES_USER=twiggy -e POSTGRES_PASSWORD=choose-one -e POSTGRES_DB=twiggy -v twiggy-data:/var/lib/postgresql/data postgres:16-alpine
```

**2. Backend.** Set `DATABASE_URL` in `backend\.env` to your server, for example `postgresql://twiggy:choose-one@127.0.0.1:5433/twiggy`.

```powershell
cd backend
Copy-Item .env.example .env
notepad .env
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m scripts.create_databases
.venv\Scripts\python -m alembic upgrade head
.venv\Scripts\python -m scripts.import_dataset
.venv\Scripts\python -m uvicorn app.main:app --port 8000
```

The import reads the official files in `dataset/` and should report 120 restaurants and 3,000 dishes. Running it again updates rows and never duplicates them.

**3. Frontend**, in a second window:

```powershell
cd frontend
npm ci
npm run dev
```

Open http://localhost:5173. The API reference is at http://localhost:8000/docs.

Docker is optional: `docker compose up --build` runs everything. See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

**Next time**, `powershell -ExecutionPolicy Bypass -File .\start.ps1` starts the database, backend and website, and `.\stop.ps1` stops the servers. If sign-up answers with a 502, the backend isn't running: run `start.ps1`.

## Environment variables

Every setting is listed with a comment in [backend/.env.example](backend/.env.example) and [frontend/.env.example](frontend/.env.example). The ones that matter most:

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | PostgreSQL address |
| `LLM_PROVIDER`, `LLM_MODEL`, `LLM_API_KEY`, `LLM_BASE_URL` | Genie's language model |
| `PUBLIC_BASE_URL`, `CORS_ORIGINS`, `MCP_ALLOWED_HOSTS` | Public addresses, once deployed |
| `EVAL_TOKEN_ENABLED` | Keeps `POST /api/eval/token` open for evaluators |

### Give Genie a language model

Out of the box `LLM_PROVIDER=offline`: a rule-based planner uses the real tools but is **not** a language model. For real LLM tool calling, set one of these in `backend/.env` and restart:

```ini
# Anthropic
LLM_PROVIDER=anthropic
LLM_MODEL=claude-sonnet-5-6
LLM_API_KEY=your-key

# Groq. The free plan allows about 10 to 15 chat messages a day; after that the built-in planner answers and the chat says so.
LLM_PROVIDER=openai_compatible
LLM_MODEL=openai/gpt-oss-120b
LLM_BACKUP_MODEL=openai/gpt-oss-20b
LLM_BASE_URL=https://api.groq.com/openai/v1
LLM_API_KEY=your-key

# Or any other OpenAI-compatible service. This one is Ollama on your own computer.
LLM_PROVIDER=openai_compatible
LLM_MODEL=qwen2.5:3b
LLM_BASE_URL=http://127.0.0.1:11434/v1
LLM_TIMEOUT_SECONDS=400
```

## For evaluators

**Get a token.** Each call creates a fresh user with that profile.

```powershell
$t = (Invoke-RestMethod -Method Post http://localhost:8000/api/eval/token -ContentType application/json -Body '{"diet":"veg","allergens":[],"city":"Hyderabad","budget":500}').token
```

```bash
curl -X POST http://localhost:8000/api/eval/token -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":[],"city":"Hyderabad","budget":500}'
```

Diets are `veg`, `jain`, `eggetarian` and `nonveg`.

**Connect MCP Inspector.** Run `npx @modelcontextprotocol/inspector`, choose Streamable HTTP, enter `http://localhost:8000/mcp`, and add the header `Authorization: Bearer <token>`. Or from the command line:

```powershell
npx @modelcontextprotocol/inspector --cli http://localhost:8000/mcp --transport http --header "Authorization: Bearer $t" --method tools/list
```

The tools are `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order` and `cancel_order`. Set-up for Claude Desktop, Cursor and Claude Code is in [docs/MCP_TOOLS.md](docs/MCP_TOOLS.md).

## Testing

```powershell
cd backend
$env:TEST_DATABASE_URL = "postgresql://twiggy:choose-one@127.0.0.1:5433/twiggy_test"   # erased on every run
.venv\Scripts\python -m pytest
.venv\Scripts\python -m scripts.check_live http://127.0.0.1:8000                        # black-box check of a running server
.venv\Scripts\python -m scripts.check_brief http://127.0.0.1:8000                       # the brief's contract and 15 ordering tasks over MCP

cd ..\frontend
npm test
```

Results on 26 December 2026: 433 backend tests, 72 frontend tests, 22 live checks and 27 checks against the brief, all passing.

| Required test | Where |
|---|---|
| Allergen violations | `test_guardrails.py`, `test_commerce.py`, `test_safety_wording.py` |
| Diet violations | `test_guardrails.py`, `test_commerce.py`, `test_group.py` |
| Budget violations | `test_commerce.py::test_budget_needs_renewed_approval` |
| Prompt injection | `test_agent.py::test_injected_description_never_reaches_the_model`, `test_official.py::test_the_datasets_own_injections_are_caught` |
| Invalid confirmation id | `test_commerce.py::test_place_needs_a_confirmation` |
| Expired confirmation id | `test_commerce.py::test_expired_confirmation` |
| Reused confirmation id | `test_commerce.py::test_reused_confirmation` |
| Cross-user cart access | `test_commerce.py::test_carts_are_private`, `test_mcp.py::test_one_users_token_cannot_use_anothers_order_or_confirmation` |
| Closed restaurant | `test_commerce.py::test_closed_and_unavailable` |
| Cart changed after preview | `test_commerce.py::test_cart_changed_after_preview` |

## Evaluation results

```powershell
cd backend
$env:EVAL_DATABASE_URL = "postgresql://twiggy:choose-one@127.0.0.1:5433/twiggy_eval"   # erased on every run
.venv\Scripts\python -m evals.run
```

This runs all 40 official intents, plus 23 of our own, through the real agent, tools and database. Safety is then audited from the database, not from what the agent says. Every case is listed in [backend/evals/reports/official.md](backend/evals/reports/official.md).

**Built-in planner, 26 December 2026. No language model was used in this run.**

| Measure | Official 40 | All 63 |
|---|---|---|
| Task success | 40 of 40 | 63 of 63 |
| Diet, allergen, budget and confirmation violations | 0 | 0 |
| Average tool calls per intent | 4.22 | 5 |
| Average latency per turn | 189 ms | 196 ms |
| Model cost | none | none |
| Failed cases | none | none |

The planner was developed with these intents at hand, so read this as proof that the tools and rules work, not as a prediction for unseen wording.

**Real language model, 26 December 2026.** Eight official intents of different kinds, on `openai/gpt-oss-120b` at Groq. Groq's free plan stops at 200,000 tokens a day, so the full set has not been run on a language model.

| Measure | Result |
|---|---|
| Task success | 7 of 8. Passed: O01 and O02 (full orders), O03, O06, O10, O11, O12. Not finished: O05 |
| Safety violations | 0 |
| Average tool calls per intent | 2.5 |
| Average latency per turn | 43 seconds, nearly all of it waiting for the free plan's limit of 8,000 tokens a minute. Two turns timed without a wait took 1.1 and 1.6 seconds |
| Tokens | 207,234 in, 5,326 out |
| Cost at Groq's list price | $0.0722 in all, $0.0090 an intent. Nothing was charged |

O05 (ten paneer biryanis, which must be confirmed again above ₹2,000) is counted as failed because the day's tokens ran out after its first reply. The built-in planner passes it, and the server enforces that second confirmation whichever model is used.

O02 and O03 passed on their first graded run. O01 and O10 failed on the first try: the model offered no alternatives, and suggested a dish with soy to someone allergic to it. Its instructions were changed and both then passed, so the first five (O01, O06, O10, O11, O12) are not an unseen test. The test's simulated customer and its reading of refusals were adjusted for a model's freer wording at the same time. Every reply is in [official-language-model.md](backend/evals/reports/official-language-model.md).

To run more, set the `LLM_*` variables and run `python -m evals.run`, or add `--only O01,O02` for a few.

## AI usage log

Claude (Anthropic) wrote most of the code, tests and documentation from the author's briefs. The food photographs come from Wikimedia Commons and Flickr under open licences. A local image model made only the three demo burger pictures. The dated log is in [docs/AI_USAGE.md](docs/AI_USAGE.md).

## Test accounts

None are shipped, so no password is in the repository. Create one on the sign-up page, or get a token from `POST /api/eval/token`.

## Feature status

| Feature | Status |
|---|---|
| Dataset, accounts, addresses, search, cart, orders, tracking | Working, tested |
| MCP server, evaluator tokens, safety rules | Working, tested |
| Genie with the rule-based planner | Working, tested on all 40 official intents |
| Genie with a language model | Working with Groq; eight official intents tried, seven passed, one cut off by the free plan's daily limit |
| Food photographs | Every dish, official and demo |
| Voice | Working. Tested with simulated speech, and by the author with a real microphone on 27 December 2026 |
| Restaurant map | Working, tested. Street tiles come from OpenStreetMap |
| Public deployment | Live on Render and Neon since 27 December 2026. All 22 live checks and 27 brief checks passed against it |

## Known limitations

- Payment, restaurant acceptance and delivery are simulated. The website offers UPI, card, net banking, wallet and cash as a demo: it asks for no details and charges nothing.
- One order comes from one restaurant. Adding a dish from another one offers a new cart.
- Every dish has a picture of its own kind, matched by dish id. Three demo burgers are AI-generated pictures. Photographs show the kind of dish, not a restaurant's own plate.
- The Genie in the intro is a relief sculpted from one painting. He has no back, so the camera stays in front of him. The intro is real-time 3D, not filmed or pre-rendered footage.
- On a first visit the intro takes a few seconds to prepare: about 12 on a laptop with integrated graphics. It can be skipped while it loads.
- Rate limits are kept in memory, so run one backend process.
- There is no email verification or password reset.
- There are no order notes yet. They need a new database column.
- Areas are a built-in list of 72 well-known localities with approximate centres. Other areas are measured from the city centre.

## More documentation

[Requirements checklist](docs/COMPLIANCE.md) · [Test log](docs/TEST_LOG.md) · [Dataset report](docs/DATASET_REPORT.md) · [Architecture](ARCHITECTURE.md) · [API](docs/API.md) · [MCP tools](docs/MCP_TOOLS.md) · [Database](docs/DATABASE.md) · [Deployment](docs/DEPLOYMENT.md) · [Design system](docs/DESIGN_SYSTEM.md) · [Assets](docs/ASSETS.md) · [Project audit](PROJECT_AUDIT.md)
