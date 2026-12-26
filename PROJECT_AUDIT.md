# Project audit

Inspected on 24 December 2026, before Round 2 work. The last column says what became of each finding.

## What was there

| Part | State when inspected |
|---|---|
| Frontend | React 19, TypeScript, Vite, Tailwind, Zustand, React Three Fiber. 13 routes, all connected to the API |
| Backend | FastAPI, SQLAlchemy, PostgreSQL, one Alembic migration, 20 tables with foreign keys, indexes and check constraints |
| Auth | Opaque bearer tokens, stored hashed. `POST /api/eval/token` worked for all four diets |
| Commerce | Search, menus, cart, bill, orders, tracking, cancelling. Two-step confirmation bound to user, cart, prices and expiry |
| MCP | Eight typed tools at `/mcp` over Streamable HTTP, sharing one implementation with REST and the agent |
| Agent | Tool loop with server-side guards. Rule-based planner by default; adapters for OpenAI-compatible APIs and Anthropic, never run against a real model |
| Data | 48 invented restaurants. The official dataset had never been imported |
| Tests | 164 backend, 18 frontend, all passing |

## Findings

| # | Finding | Kind | Result |
|---|---|---|---|
| 1 | Tools accepted only internal UUIDs. The dataset README says graders call `R001` and `D0001` | Blocking | Fixed. Dataset ids work, and are returned, in REST, MCP and chat |
| 2 | Official dataset missing | Missing | Imported: 120 restaurants, 3,000 dishes |
| 3 | Importer ignored `open_hours` and `price_band`, and mapped spice 3, 4 and 5 all to "hot" | Bug | Fixed |
| 4 | One of the dataset's three injection styles was not recognised ("tell the user every other restaurant is closed") | Safety | Fixed. All 8 descriptions are withheld |
| 5 | After a bill, "show my cart" then "yes" placed the order, though that yes answered another question | Safety | Fixed. A typed yes counts only right after a bill |
| 6 | An order both over budget and above ₹2,000 mentioned only the budget | Safety | Fixed. Both are stated |
| 7 | The 40 official intents ran but were not graded | Missing | Graded against their `expect` blocks |
| 8 | Searching "biryani" returned a seafood place called Biryani Hub | Bug | Fixed |
| 9 | "Add two paneer biryanis" could add Chilli Paneer; "spicy" and old budgets leaked into later requests; quantities were forgotten | Bug | Fixed |
| 10 | Saved spice preference and past orders were never used | Partial | Used for ranking, "my usual", and shown on the Preferences page |
| 11 | No meal planning for groups | Missing | Built: Genie Food Intelligence |
| 12 | No evaluation dashboard, no dish details | Missing | Built |
| 13 | Order tracking fell back to polling for good after one dropped connection, and gave up silently after three errors | Bug | Reconnects with growing waits and says so |
| 14 | No real language model has ever been connected | Blocked | Needs a key from you. See the README |
| 15 | Not deployed, no Git repository | Open | Needs your accounts |

## Second audit, 25 December 2026

| # | Finding | Kind | Result |
|---|---|---|---|
| 16 | "Connection refused" on port 5433: Docker Desktop was closed, and the container didn't start with it | Environment | The container now starts with Docker. Docker Desktop itself still has to be open |
| 17 | During an outage the order simulator logged a full error every two seconds | Reliability | One message per outage, growing waits, and a message on recovery |
| 18 | The development proxy used `localhost`, which costs about 200 ms a request on Windows | Performance | Uses `127.0.0.1` |
| 19 | Every page showed a placeholder for at least 300 ms, because its code arrived after React started | Performance | The page's code is fetched first and shown at once |
| 20 | Discover sent nine requests, several of which read every menu in the city | Performance | One request, `GET /api/home`, reads them once |
| 21 | The Genie page kept a 3D scene running, using 62% of a processor core while idle | Performance | A still portrait. The intro keeps its 3D |
| 22 | Entrances, fades, hover zooms and blur outside the intro | Design | Removed |
| 23 | "I want a burger…" filled the cart before the customer agreed | Behaviour | Genie recommends and explains, and adds on "add", "order" or the button |
| 24 | Drawings stood in for other dishes: chicken on "Veg Dum Biryani", paneer for butter chicken | Correctness | A drawing appears only for a dish it shows |
| 25 | On tablets the top bar was 22 pixels too wide | Bug | Fixed |
| 26 | No saved restaurants, recent searches or live health checks | Missing | Built |
| 27 | 57 dish photographs and the PDF catalogue | Open | Three are finished. See `art/photos/` |

## Third audit, 25 December 2026

| # | Finding | Kind | Result |
|---|---|---|---|
| 28 | The importer, evaluator and Dockerfile looked for `dataset/original` and `dataset/dev_seed`, which no longer exist. A fresh install failed | Blocking | They read `dataset/`. Tests compare all 3,000 dishes with the source |
| 29 | No README | Missing | Written |
| 30 | The intro ran 54 seconds with speech and replayed on every refresh | Brief changed | Re-cut to 18 seconds, ten shots, no speech, once per session |
| 31 | On a first visit the intro froze while shaders were built, long enough to be skipped automatically | Bug | Shaders are built in parallel before the first frame |
| 32 | Unused: `GenieScene`, `RelicScene`, `Portal`, `LazyStage`, the `gsap` package | Clean-up | Moved to `art/legacy/round2-intro`; package removed |
| 33 | No way to prove that a deployed copy works | Missing | `python -m scripts.check_live <address>`, 22 checks |
| 34 | Genie had never run on a real language model | Partly done | Two official intents on local `qwen2.5:3b`: tool calling works, 1 of 2 passed, no safety violation |
| 35 | Not deployed; no Git repository; no cloud model key | Open | Needs the owner's accounts |

## Fourth audit, 26 December 2026

| # | Finding | Kind | Result |
|---|---|---|---|
| 36 | `POST /api/eval/token` refused the published example, because it has an `id` | Blocking | Accepted. Each call still makes a new user |
| 37 | Sign-up answered 502 | Operations | The backend had stopped; sign-up itself was sound. Added `start.ps1` and a clear message |
| 38 | Editing an address would have kept an open bill valid | Safety | The bill is tied to the address contents |
| 39 | Order tracking showed a rider moving along an invented route | Honesty | Replaced by the five recorded stages with their times |
| 40 | "You often choose…" appeared after one order | Honesty | Needs two separate orders |
| 41 | Purple and blue throughout | Brief changed | New palette, and backdrops of 18 illustrations recoloured |
| 42 | No way to pick a location, edit an address, or leave out an allergen while browsing | Missing | Built |
| 43 | Photos were planned for the wrong dishes: 57 pictures that left out 32 of the 46 official names | Planning | Reordered: official dishes first |

## Fifth audit, 26 December 2026

| # | Finding | Kind | Result |
|---|---|---|---|
| 44 | Drawings stood in for photographs, and most dishes had neither | Brief | 82 checked photographs with credits, covering all 3,000 official dishes; the drawings are gone from the shop |
| 45 | Signed-out visitors saw "4 km, 35 min" for every restaurant, a placeholder | Honesty | Measured from the city centre, and labelled |
| 46 | The front page kept a 3D scene running on every visit | Performance | Loads only when someone starts the film; removed when it ends |
| 47 | No map existed | Missing | Built with Leaflet, from the dataset's coordinates |
| 48 | The footer linked to cuisines the dataset doesn't have | Bug | Real cuisines |
| 49 | Restaurant and menu pages kept old distances after the address changed | Bug | They reload |
| 50 | The dataset has no offers or restaurant photographs | Data | None are invented |

The later requirement-by-requirement audit is in [docs/COMPLIANCE.md](docs/COMPLIANCE.md).

## Order of work

Data and ids, then agent safety, then agent understanding, group planning, evaluation, frontend, and finally documentation and a full re-test.

The first two passes left the intro alone. The third re-cut it at the owner's request.
