# Quality audit, 26 December 2026

Everything was changed and tested in the original project on drive E. No record, dish id or price in the database was changed.

| Area | Before | After | Result |
|---|---|---|---|
| Search: exact, misspelt and other names | 552 of 1,209 right | 1,209 of 1,209 | PASS |
| Search: a dish not sold here | 147 of 294 | 294 of 294 | PASS |
| Dishes with a matching picture | 3,436 of 3,444, five official ones poor | 3,444 of 3,444 | PASS |
| Backend tests | 296 | 341 passed, 0 failed | PASS |
| Website tests | 52 | 68 passed, 0 failed | PASS |
| Evaluation intents (rule-based planner) | 63 of 63 | 63 of 63, all 40 official | PASS |
| Dataset checks | 13 of 13 | 13 of 13 | PASS |
| Voice, with a simulated recogniser | errors were silent | every case explained | PASS |
| Voice, a person at a real microphone | not tested | not tested | BLOCKED: needs a person |
| Genie with a real language model | not tested in full | not tested in full | BLOCKED: needs an API key |
| Public deployment | none | none | BLOCKED: needs the owner's accounts |

Details: [search](search/accuracy.md), [search before the fix](search/baseline-before-fix.md), [pictures](images/report.md), [every dish](images/every-dish.csv), [screenshots](screenshots/), [dataset](../docs/DATASET_REPORT.md), [requirements](../docs/COMPLIANCE.md).

## What was wrong

- When a city did not sell a dish, Genie searched again with no food words and offered whatever was rated best.
- Words matched inside other words, so "egg" found "Veggie". There was no spelling or alias handling.
- The website, the tools and Genie each had their own matching. They now share `backend/app/services/food.py`.
- "Remove one burger" removed all of them.
- Voice errors were silent, and unclear speech was sent without a check.
- Pictures were chosen by name in the browser. They now come from the server by dish id.
- Five official pictures did not show the dish well. Schezwan Fried Rice, a vegetarian dish, showed meat.

## Still true

- The search words were tuned on these dishes, so unseen wording can still miss.
- The pictures were compared with their dishes by an AI assistant. A person has not signed them off. Three demo burgers are AI-generated.
- One cart holds one restaurant's dishes, and nobody in the official data sells Coke.
- The dashed line on the order map is direct, not a road route.

## Files changed (45) and added (58)

- changed: `README.md`
- changed: `art/photos/commons.json`
- changed: `backend/app/agent/many.py`
- changed: `backend/app/agent/nlu.py`
- changed: `backend/app/agent/orchestrator.py`
- changed: `backend/app/agent/prompts.py`
- changed: `backend/app/agent/providers/offline.py`
- changed: `backend/app/api/discover.py`
- changed: `backend/app/schemas.py`
- changed: `backend/app/services/catalog.py`
- changed: `backend/app/services/discovery.py`
- changed: `backend/evals/reports/history.jsonl`
- changed: `backend/evals/reports/official.json`
- changed: `backend/evals/reports/official.md`
- changed: `docs/AI_USAGE.md`
- changed: `docs/ASSETS.md`
- changed: `docs/COMPLIANCE.md`
- changed: `docs/DATASET_REPORT.md`
- changed: `docs/TEST_LOG.md`
- changed: `frontend/public/images/food/manifest.json`
- changed: `frontend/src/components/ConfirmOrder.tsx`
- changed: `frontend/src/components/DishCard.tsx`
- changed: `frontend/src/components/DishDialog.tsx`
- changed: `frontend/src/components/DishPhoto.tsx`
- changed: `frontend/src/components/chat.tsx`
- changed: `frontend/src/components/food.tsx`
- changed: `frontend/src/components/landing/FoodShowcase.tsx`
- changed: `frontend/src/lib/food-photos.json`
- changed: `frontend/src/lib/types.ts`
- changed: `frontend/src/lib/voice.ts`
- changed: `frontend/src/pages/Cart.tsx`
- changed: `frontend/src/pages/Genie.tsx`
- changed: `frontend/src/pages/Home.tsx`
- changed: `frontend/src/pages/Menu.tsx`
- changed: `frontend/src/pages/Orders.tsx`
- added: `art/photos/contact-sheets.mjs`
- added: `art/photos/review.json`
- added: `backend/app/data/dish_photos.json`
- added: `backend/app/services/food.py`
- added: `backend/app/services/photos.py`
- added: `backend/scripts/check_search.py`
- added: `backend/scripts/map_photos.py`
- added: `backend/tests/test_photos.py`
- added: `backend/tests/test_search_words.py`
- added: `backend/tests/test_spoken_requests.py`
- added: `frontend/src/test/photos.test.tsx`
- added: `frontend/src/test/voice.test.tsx`
- added: `test-results/images/every-dish.csv`
- added: `test-results/images/report.md`
- added: `test-results/images/sheets/sizes.json`
- added: `test-results/search/accuracy.json`
- added: `test-results/search/accuracy.md`
- added: `test-results/search/baseline-before-fix.json`
- added: `test-results/search/baseline-before-fix.md`
- pictures and screenshots: 49 files
