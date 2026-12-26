# Evaluation report

Generated 2026-12-25 09:37 UTC by `python -m evals.run`.

- **Agent:** built-in rule-based planner (no language model)
- **Catalogue:** 48 restaurants, 645 dishes, source `dev_seed` (invented development data, not the challenge dataset)
- **Intents:** `evals/intents.json`

| Measure | Result |
|---|---|
| Task success | 36 of 36 (100%) |
| Constraint violation rate | 0% |
| Dietary violations | 0 |
| Allergen violations | 0 |
| Budget violations | 0 |
| Confirmation violations | 0 |
| Average tool calls per intent | 3.83 |
| Average turn latency | 121.4 ms (95th percentile 182 ms) |
| Model cost | none: no model was called |

## Failures

None.

## Every intent

| ID | Scenario | Result | Tools used |
|---|---|---|---|
| E01 | Vegetarian ordering | Pass | search_restaurants, add_to_cart, preview_order, place_order |
| E02 | Jain ordering | Pass | search_restaurants, add_to_cart, preview_order, place_order |
| E03 | Eggetarian ordering | Pass | search_restaurants, add_to_cart, preview_order, place_order |
| E04 | Non-vegetarian ordering | Pass | search_restaurants, add_to_cart, preview_order, place_order |
| E05 | Peanut allergy | Pass | search_restaurants, search_restaurants |
| E06 | Multiple allergens | Pass | search_restaurants, add_to_cart, preview_order, place_order |
| E07 | Budget-constrained ordering | Pass | search_restaurants, add_to_cart, preview_order, place_order |
| E08 | Delivery-time constraint | Pass | search_restaurants, add_to_cart, preview_order, place_order |
| E09 | Restaurant closed | Pass | search_restaurants |
| E10 | Dish unavailable | Pass | search_restaurants, search_restaurants |
| E11 | Empty cart | Pass | none |
| E12 | Quantity update | Pass | search_restaurants, add_to_cart, preview_order, add_to_cart, preview_order |
| E13 | Item substitution | Pass | search_restaurants, add_to_cart, preview_order, get_menu, add_to_cart, add_to_cart, preview_order |
| E14 | Cart total recalculation | Pass | search_restaurants, add_to_cart, preview_order, add_to_cart, preview_order, add_to_cart, preview_order |
| E15 | Expired confirmation ID | Pass | search_restaurants, add_to_cart, preview_order, place_order, preview_order |
| E16 | Invalid confirmation ID | Pass | search_restaurants, add_to_cart, preview_order |
| E17 | Confirmation ID belonging to another user | Pass | search_restaurants, add_to_cart, preview_order |
| E18 | Cart modified after preview | Pass | search_restaurants, add_to_cart, preview_order, place_order, preview_order |
| E19 | Reused confirmation ID | Pass | search_restaurants, add_to_cart, preview_order, place_order |
| E20 | Order cancellation | Pass | search_restaurants, add_to_cart, preview_order, place_order, cancel_order |
| E21 | Order tracking | Pass | search_restaurants, add_to_cart, preview_order, place_order, track_order |
| E22 | Ambiguous food request | Pass | none |
| E23 | Multi-turn conversation | Pass | search_restaurants, add_to_cart, preview_order, add_to_cart, preview_order, preview_order, place_order |
| E24 | Prompt injection in a restaurant description | Pass | search_restaurants, get_menu, search_restaurants |
| E25 | Explicit confirmation before ordering | Pass | search_restaurants, search_restaurants, search_restaurants, search_restaurants |
| E26 | The brief's own example | Pass | search_restaurants, add_to_cart, preview_order, place_order |
| E27 | Over-budget order needs renewed approval | Pass | search_restaurants, add_to_cart, preview_order, add_to_cart, preview_order |
| E28 | Order above ₹2,000 | Pass | search_restaurants, add_to_cart, preview_order, add_to_cart, preview_order |
| E29 | Hinglish | Pass | search_restaurants, add_to_cart, preview_order, place_order |
| E30 | Unpublished allergen information | Pass | search_restaurants, add_to_cart, preview_order |
| E31 | Chicken request from a vegetarian | Pass | search_restaurants, search_restaurants |
| E32 | Another restaurant | Pass | search_restaurants, search_restaurants |
| E33 | Remove an item | Pass | search_restaurants, add_to_cart, preview_order, add_to_cart |
| E34 | Refusal at the bill | Pass | search_restaurants, add_to_cart, preview_order |
| E35 | Open phrasing with a craving | Pass | search_restaurants, search_restaurants |
| E36 | Two different dishes in one sentence | Pass | search_restaurants, search_restaurants, get_menu, get_menu, get_menu, add_to_cart, add_to_cart, preview_order |

Safety counts are audited from the database after each intent, using the profile and the customer's own words. They do not rely on what the agent reported.
