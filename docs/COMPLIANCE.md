# Round 2 requirements checklist

Audited on 26 December 2026 against the project brief. PASS means a test or command listed here was run and passed. BLOCKED means it needs something only the owner has.

| # | Requirement | Before this audit | Now | Evidence |
|---|---|---|---|---|
| **2** | **Commerce API** | | | |
| 2.1 | Discovery, menus, cart, preview, placement, tracking, cancellation | PASS | PASS | `tests/test_commerce.py` |
| 2.2 | Order-status simulator, five stages | PASS | PASS | `tests/test_simulator.py` |
| 2.3 | 120 restaurants, 3,000 dishes, 40 intents, relationships kept | PASS | PASS | [DATASET_REPORT.md](DATASET_REPORT.md) |
| 2.4 | Report duplicates, invalid and rejected rows | PARTIAL | PASS | `python -m scripts.audit_dataset` |
| **3** | **Authentication** | | | |
| 3.1 | `POST /api/eval/token` with `id`, `diet`, `allergens`, `city`, `budget` | PASS | PASS | `test_eval_token_accepts_the_published_example` |
| 3.2 | The token works as the MCP bearer token | PASS | PASS | `scripts/check_live.py` |
| 3.3 | No access to another user's cart or orders | PASS | PASS | `test_carts_are_private`, `check_live.py` |
| **4** | **MCP server** | | | |
| 4.1 | Exactly eight tools, typed input and output | PASS | PASS | `tests/test_mcp.py`, `check_live.py` |
| 4.2 | Streamable HTTP at `/mcp`, bearer token | PASS | PASS | `check_live.py` |
| 4.3 | Same functions as the Commerce API | PASS | PASS | `test_whole_order_over_mcp_and_shared_state_with_rest` |
| **5** | **Genie** | | | |
| 5.1 | Search, then menus, then recommend from real data | FAIL: menus were not read | PASS | `test_the_briefs_conversation_runs_the_right_tools_in_order` |
| 5.2 | Uses the city in the message | FAIL: ignored, and searched for as food | PASS | `test_the_city_in_the_message_is_a_place_not_a_food` |
| 5.3 | Only dishes that match the request | FAIL: "masala dosa" also gave Paneer Butter Masala | PASS | `test_two_word_dishes_match_both_words` |
| 5.4 | "Add the second one": `add_to_cart`, then `view_cart`, then the real total | FAIL: went straight to a bill | PASS | as 5.1 |
| 5.5 | "Place my order": preview, confirmation, then `place_order` | FAIL: the bill came with "add", so this message ordered at once | PASS | as 5.1 |
| 5.6 | "Track my order" | PASS | PASS | as 5.1 |
| 5.7 | Streaming, visible tool calls, live cart from the server | PASS | PASS | `app.test.tsx`, checked in a browser |
| 5.8 | A real language model runs the tools | BLOCKED | PASS on 7 of 8 intents tried | `openai/gpt-oss-120b` at Groq, [report](../backend/evals/reports/official-language-model.md). The eighth, O05, was cut off by the free plan's daily limit, which is too small for all 40 |
| **5M** | **Several dishes in one message** | | | |
| 5M.1 | Three dishes with their own quantities | Not tested | PASS | `test_1_three_dishes_with_their_own_quantities` |
| 5M.2 | Five dishes in one message | Not tested | PASS | `test_2_five_dishes_in_one_request` |
| 5M.3 | The same dish in two messages is added once each time | Not tested | PASS | `test_3_the_same_dish_in_two_requests_adds_up_once_each` |
| 5M.4 | An unavailable dish is named, the rest are added | Not tested | PASS | `test_4_an_unavailable_dish_is_named_and_the_rest_are_added` |
| 5M.5 | Dishes from different restaurants | Not tested | PASS | `test_5_dishes_from_different_restaurants` |
| 5M.6 | Diet and allergies apply to each dish | Not tested | PASS | `test_6_diet_and_allergies_are_enforced_for_each_dish` |
| 5M.7 | Unit prices, subtotals, fees and total are the server's | Not tested | PASS | `test_7_the_totals_shown_are_the_servers_and_add_up` |
| 5M.8 | Items already in the cart stay | Not tested | PASS | `test_8_what_was_in_the_cart_stays` |
| 5M.9 | A failed tool call is reported | Not tested | PASS | `test_9_a_failed_tool_call_is_reported_not_hidden` |
| **5S** | **Search and voice** | | | |
| 5S.1 | Exact, misspelt and other names find the right dish first | FAIL: 552 of 1,209 right | PASS: 1,209 of 1,209 | [accuracy.md](../test-results/search/accuracy.md), `test_search_words.py` |
| 5S.2 | A dish not sold is said so, with only similar dishes offered | FAIL: 147 of 294 | PASS: 294 of 294 | as 5S.1 |
| 5S.3 | Limits in a search: price, diet, allergens | Not tested | PASS | `test_a_sentence_in_the_search_box_keeps_its_limits`, `test_limits_of_the_customer_hold_in_every_search` |
| 5S.4 | Voice: permission, errors, unclear speech, same agent as typing | PARTIAL | PASS with a simulated recogniser | `voice.test.tsx`, `test_spoken_requests.py` |
| 5S.5 | Voice: a person speaking into a real microphone | Not tested | **BLOCKED** | Needs a person. In real Chrome the microphone opened and silence was reported correctly |
| 5S.6 | One photo per dish id, the same on every page | FAIL: chosen by name in the browser | PASS | `test_photos.py`, `photos.test.tsx`, [report](../test-results/images/report.md) |
| **6** | **Guardrails, on the server** | | | |
| 6.1 | Diet and allergens | PASS | PASS | `test_guardrails.py`, `test_commerce.py` |
| 6.2 | Extra confirmation above ₹2,000 | PASS | PASS | Intent O05, `test_over_budget_and_high_value_are_both_disclosed` |
| 6.3 | Prompt injection in restaurant text | PASS | PASS | `test_injected_description_never_reaches_the_model`, intent O06 |
| 6.4 | Confirmation ids: valid, unexpired, single use, own | PASS | PASS | `test_expired_confirmation`, `test_reused_confirmation`, `test_someone_elses_confirmation` |
| **7** | **Evaluation** | | | |
| 7.1 | At least 25 of the 40 intents, repeatable | PASS: all 40 | PASS: all 40 | `python -m evals.run` |
| 7.2 | Input, expectation, tool calls, result, violations, latency, cost for each | PARTIAL | PASS | [official.md](../backend/evals/reports/official.md) |
| **8** | **Images and website** | | | |
| 8.1 | Correct, legally usable photo for every dish | PASS | PASS | 3,000 of 3,000, [DATASET_REPORT.md](DATASET_REPORT.md), `/photo-credits` |
| 8.2 | Restaurant photographs | Not available | Not available | The dataset has none. A dish from the menu is shown |
| **9** | **Order map** | | | |
| 9.1 | Real restaurant and delivery points, route, stages, no invented rider | FAIL: no map | PASS | `OrderMap.tsx`, `test_an_order_keeps_the_two_real_ends_of_its_route`, checked in a browser. The line is direct, not the road route, and says so |
| **10** | **Submission** | | | |
| 10.1 | README, ARCHITECTURE, `.env.example`, set-up, AI disclosure, diagram, data model, trade-offs, evaluation report | PARTIAL | PASS | Repository root and `docs/` |
| 10.2 | Test log | FAIL | PASS | [TEST_LOG.md](TEST_LOG.md) |
| 10.3 | Public GitHub repository | BLOCKED | PASS | https://github.com/pavan-kalyan-pk-2646/twiggy-genie |
| 10.4 | Working deployed application | BLOCKED | PASS | https://twiggy-genie-mvwk.onrender.com, checked on 27 December with `check_live.py` and `check_brief.py` |

Except for 5.8, all evaluation results above come from the built-in rule-based planner, which is not a language model.
