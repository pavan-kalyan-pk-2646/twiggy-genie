# Test log

Written from the output of these commands on 26 December 2026, on Windows 11, Python 3.12 and PostgreSQL 16.

| Command | Result |
|---|---|
| `python -m pytest tests` | 433 passed, 0 failed. Run in parts |
| `python -m scripts.check_brief http://127.0.0.1:8001` | 27 of 27: the token contract, 15 ordering tasks and traps over MCP, and search filters, checked against the dataset files |
| `npm test` | 72 passed, 0 failed |
| `python -m scripts.check_live http://127.0.0.1:8001` | 22 passed, 0 failed |
| `python -m evals.run` | 63 of 63 intents, including all 40 official ones. Rule-based planner, no language model |
| `python -m scripts.audit_dataset` | 13 checks passed |
| `python -m scripts.check_search` | 1,503 of 1,503 searches right; 699 before the 26 December fix. The words were tuned on these dishes, so unseen wording can still miss |
| `python -m scripts.map_photos http://127.0.0.1:5173` | 3,444 of 3,444 dishes have a matching picture; 93 of 93 files load |

On 27 December 2026 `check_live` (22 of 22) and `check_brief` (27 of 27) also passed against https://twiggy-genie-mvwk.onrender.com, and a full order was placed there through Genie.

The author also spoke to Genie with a real microphone, and used the site on a phone. These were manual checks.

Not tested: all 40 intents on a language model. Eight were tried on Groq's free plan, and seven passed.

## Live checks

- server and database are ready
- POST /api/eval/token accepts the published example and returns only a token
- /mcp refuses a caller without a token
- exactly the eight tools, with typed input and output
- search_restaurants finds food
- get_menu works on R001 and returns all 25 dishes
- a chicken dish is refused for a vegetarian
- add_to_cart works on D0001
- the website and MCP share one cart
- another customer's cart stays empty
- place_order without a confirmation id is refused
- an invented confirmation id is refused
- another customer cannot use my confirmation id
- changing the cart cancels the confirmation
- a fresh confirmation places the order
- a confirmation id works once
- track_order finds it
- another customer cannot track it
- another customer cannot cancel it
- a dish with a declared allergen is refused
- an order over budget needs approval
- no menu text that gives instructions is passed on

## Backend, by file

| File | Passed |
|---|---|
| `test_accounts.py` | 14 |
| `test_agent.py` | 28 |
| `test_autonomy.py` | 7 |
| `test_commerce.py` | 54 |
| `test_food_commerce.py` | 30 |
| `test_group.py` | 19 |
| `test_growing_cart.py` | 5 |
| `test_guardrails.py` | 69 |
| `test_import.py` | 6 |
| `test_many_items.py` | 21 |
| `test_mcp.py` | 9 |
| `test_official.py` | 15 |
| `test_order_sync.py` | 14 |
| `test_providers.py` | 13 |
| `test_photos.py` | 3 |
| `test_search_words.py` | 40 |
| `test_simulator.py` | 1 |
| `test_spoken_requests.py` | 6 |
| `test_website.py` | 5 |
| `test_safety_wording.py` | 74 |
| **Total** | **433** |

## Frontend

- src/test/order-sync.test.tsx > bill state > is read from the cart and orders, not from its place in the chat
- src/test/order-sync.test.tsx > bill state > survives a reload, when the server says which order a bill became
- src/test/saved.test.tsx > saved restaurants > saves, removes, and undoes the heart when the server refuses
- src/test/app.test.tsx > accounts > sends signed-out visitors to sign in
- src/test/round2.test.tsx > group planning > turns the form into the sentence Genie reads
- src/test/order-sync.test.tsx > placing an order: the bill names its order, the cart says why it is empty, and nothing says "no longer current"
- src/test/order-sync.test.tsx > a bill for a cart that has changed cannot be confirmed
- src/test/order-sync.test.tsx > asks the server for the cart when the connection drops part-way through placing
- src/test/round2.test.tsx > group planning > shows who gets what, and adds only when pressed
- src/test/round2.test.tsx > honest dish facts > says what the menu leaves out instead of guessing
- src/test/round2.test.tsx > honest dish facts > shows a price band when there is no price for two
- src/test/saved.test.tsx > recent searches > offers them on focus, searches again with one press, and can forget them
- src/test/round2.test.tsx > the dashboard shows failures as failures
- src/test/saved.test.tsx > health > reports what each part answered, and says so when one is down
- src/test/saved.test.tsx > page loading > shows a page whose code is already here without a placeholder, and fetches it once
- src/test/food.test.tsx > adds a dish with its choices and quantity, at the price shown
- src/test/food.test.tsx > puts the heart back if saving fails
- src/test/location.test.tsx > location > says so when permission is denied, saves nothing, and still takes an area by hand
- src/test/app.test.tsx > accounts > shows the server message when sign-in fails, then signs in
- src/test/location.test.tsx > location > saves a shared position as an address
- src/test/food.test.tsx > sends category and filters to the server
- src/test/food.test.tsx > never borrows another dish’s photo
- src/test/food.test.tsx > pictures > has a file in both sizes for every dish it names, never the same photo twice, and a credit for each
- src/test/food.test.tsx > pictures > shows a combo as its own parts
- src/test/food.test.tsx > pictures > has a verified photo for every dish on the official menu
- src/test/food.test.tsx > pictures > gives every size of a dish the same photo, and pictures a restaurant only with a dish it serves
- src/test/app.test.tsx > cart > asks before replacing a cart from another restaurant
- src/test/app.test.tsx > cart > never offers to add a dish that breaks the rules
- src/test/location.test.tsx > welcome > greets by the clock at 8:00
- src/test/location.test.tsx > welcome > greets by the clock at 13:00
- src/test/location.test.tsx > welcome > greets by the clock at 20:00
- src/test/location.test.tsx > welcome > greets by the clock at 2:00
- src/test/location.test.tsx > welcome > welcomes someone who has just signed up
- src/test/app.test.tsx > confirmation screen > needs each approval before the order button works, and sends exactly the previewed id
- src/test/app.test.tsx > confirmation screen > offers a new bill when the old one expired
- src/test/location.test.tsx > tracking > shows recorded stages and no invented rider or map
- src/test/location.test.tsx > explains a server that is down instead of showing a bare 502
- src/test/app.test.tsx > confirmation screen > never shows success on a refusal, and fetches a new bill
- src/test/app.test.tsx > confirmation screen > shows a receipt from the saved order, empties the cart, and orders once however often it is pressed
- src/test/app.test.tsx > genie chat > shows real tool events, updates the cart, and confirms with the id on screen
- src/test/app.test.tsx > genie chat > says so when the connection drops part-way
- src/test/app.test.tsx > genie chat > renders model text as text, never as HTML
- src/test/app.test.tsx > genie chat > can show the arguments behind a step
- src/test/app.test.tsx > helpers > parses events split across network chunks
- src/test/app.test.tsx > helpers > formats money
- src/test/landing.test.tsx > intro > waits for the visitor, can be skipped, and does not play again when they come back
- src/test/landing.test.tsx > intro > loads nothing 3D until someone asks for the film
- src/test/landing.test.tsx > intro > remembers mute
- src/test/landing.test.tsx > intro > runs 12 to 18 seconds, in cue order, with a take for every moment
- src/test/landing.test.tsx > intro > never swings the camera behind the Genie, or through the floor
- src/test/landing.test.tsx > restaurant discovery > sends every filter to the server and opens a restaurant
- src/test/landing.test.tsx > restaurant discovery > offers a retry when the server fails

Each evaluated intent is logged in [official.md](../backend/evals/reports/official.md#test-log).
