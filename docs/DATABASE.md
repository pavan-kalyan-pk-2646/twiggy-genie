# Database

PostgreSQL 16, SQLAlchemy 2 and Alembic. Models are in `backend/app/models.py`.

```mermaid
erDiagram
  users ||--|| user_profiles : has
  users ||--|| dietary_preferences : has
  users ||--o{ user_allergens : avoids
  users ||--o{ addresses : has
  users ||--o{ access_tokens : holds
  users ||--o| carts : has
  users ||--o{ order_confirmations : receives
  users ||--o{ orders : places
  users ||--o{ conversations : has
  conversations ||--o{ conversation_messages : contains
  restaurants ||--o{ dishes : serves
  restaurants ||--o{ restaurant_cuisines : cooks
  cuisines ||--o{ restaurant_cuisines : groups
  dishes ||--o{ dish_allergens : contains
  allergens ||--o{ dish_allergens : names
  allergens ||--o{ user_allergens : names
  carts ||--o{ cart_items : holds
  dishes ||--o{ cart_items : in
  order_confirmations ||--o| orders : becomes
  orders ||--o{ order_items : lists
  orders ||--o{ order_status_events : records
```

## Rules the database enforces

- Money is `NUMERIC(10,2)`, never floating point.
- One cart per user; one row per dish in a cart; quantity 1 to 20.
- One order per confirmation (`orders.confirmation_id` is unique).
- One default address per user (partial unique index).
- One event per status per order.
- `(source, external_id)` is unique on restaurants and dishes, which makes imports repeatable.
- Diets, statuses, spice levels, ratings and prices are limited by check constraints.
- `order_items` stores the dish name and price at purchase, so later menu changes don't rewrite history.

`dishes.diet_type` is null when the dataset doesn't say, and `dishes.allergens_known` is false when no allergen information was published. Both are treated as unsafe for customers with matching limits.

## Migrations

```bash
cd backend
alembic upgrade head                              # apply
alembic revision --autogenerate -m "describe it"  # after changing models
alembic check                                     # models and migrations agree
alembic downgrade -1                              # step back
```

## Importing the challenge dataset

```bash
cd backend
python -m scripts.import_dataset               # import the files in dataset/
python -m scripts.import_dataset --download    # fetch the ZIP first, if dataset/ is empty
python -m scripts.import_dataset --if-empty    # only if nothing is imported yet (container start)
python -m scripts.import_dataset --inspect     # README, tables and column mapping; changes nothing
python -m scripts.import_dataset --dry-run     # validate and report, then roll back
```

It adds rows and updates its own. It does not touch users, orders or the sample catalogue. `--remove-dev-seed` deletes the sample catalogue; you don't need it, because the app shows only official restaurants once they exist (`CATALOGUE_SOURCE=auto`).

| Dataset column | Stored as |
|---|---|
| `id` | `external_id`, and the public id everywhere |
| `veg_type`, `jain_friendly` | `diet_type`: `jain` when a veg dish is Jain-friendly, else `veg`, `egg` or `nonveg` |
| `spice_level` 0 to 5 | 0 none, 1 mild (1, 2), 2 medium (3), 3 hot (4, 5) |
| `allergens` | `dish_allergens`. `[]` means the restaurant published that there are none |
| `open_hours`, `is_open` | `opens_at`, `closes_at`, `accepting_orders` |
| `price_band` | `price_band` |

Two things are derived because the dataset has no such columns: a dish's menu section, from its name, and `is_pure_veg`, true when every listed dish is vegetarian.

- Rows without an id, name, valid price or known restaurant are skipped and listed.
- Dishes that disappear from the source become unavailable instead of being deleted.
- Other files work too: columns are matched against alias lists, and `--map dish.price=cost_inr` overrides a match.

## Migrations so far

| Revision | Adds |
|---|---|
| `0002` | `restaurants.price_band` |
| `0003` | `tool_runs`, for the dashboard. No customer id, no arguments |
| `0004` | `dishes.options`, `cart_items.options`, `order_items.options`, `favourites`, `dish_views`. A cart may now hold one dish twice with different choices |
| `0005` | `favourite_restaurants`, `recent_searches` |

None of them removes data.

## Backup

```bash
docker exec twiggy-db pg_dump -U twiggy -Fc twiggy > backups/twiggy.dump
```
