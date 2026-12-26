"""Which photo belongs to which dish, by dish id. Written by scripts/map_photos.py from photos that were each compared with the dish by eye.

A dish that is not in the file has no photo and the website says so. Nothing is ever chosen by a similar name or by position in a list.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

FILE = Path(__file__).resolve().parents[1] / "data" / "dish_photos.json"


@lru_cache(maxsize=1)
def by_dish() -> dict[str, list[str]]:
    data = json.loads(FILE.read_text(encoding="utf-8"))
    return {i: [photo] for photo, ids in data["photos"].items() for i in ids} | data["combos"]


def of(dish) -> list[str]:
    """One photo. For a meal deal, one for each part of it that has a photo."""
    return by_dish().get(dish.public_id, []) if dish is not None else []
