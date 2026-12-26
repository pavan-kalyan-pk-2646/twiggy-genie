# Dataset report

Generated 2026-12-26 10:52 UTC by `python -m scripts.audit_dataset --write`.

| Check | Found | Result |
|---|---|---|
| Restaurants in the file / in the database | 120 / 120 | PASS |
| Dishes in the file / in the database | 3000 / 3000 | PASS |
| Intents | 40 | PASS |
| Duplicate restaurant ids | 0 | PASS |
| Duplicate dish ids | 0 | PASS |
| Dishes whose restaurant does not exist | 0 | PASS |
| Invalid restaurants (name, rating, coordinates, price band) | 0 | PASS |
| Invalid dishes (name, price, diet, spice, time, allergens) | 0 | PASS |
| Dishes that differ between JSON and CSV | 0 | PASS |
| Restaurants that differ between the file and the database | 0 | PASS |
| Dishes that differ between the file and the database | 0 | PASS |
| Dishes with a photograph of that dish | 3000 of 3000 (46 of 46 names) | PASS |
| Photographs used for two different dish names | 0 | PASS |

- Dishes per restaurant: 25 to 25.
- Restaurants marked closed: 9. They never take orders.
- Restaurant descriptions that contain instructions: 8. They are withheld from Genie, MCP clients and the site.
- Same restaurant, same dish name, more than once: 882 extra rows. The dataset gives each its own id and price, so all are kept.
- Dishes with spice level 0: 430. The dataset's README says 1 to 5; they are read as not spicy.
- The dataset has no restaurant photographs and no offers, so the site shows none. A restaurant is pictured by a dish it serves.
