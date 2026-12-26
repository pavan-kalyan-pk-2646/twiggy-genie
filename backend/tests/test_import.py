import json
import zipfile

import pytest
from sqlalchemy import func, select

from app.db import session_scope
from app.models import Dish, Restaurant
from scripts.import_dataset import DATASET, discover, official_path, run, unpack


def load(root, **maps):
    with session_scope() as s:
        return run(s, discover(root), "official", maps, None)


def counts():
    with session_scope() as s:
        return s.scalar(select(func.count(Restaurant.id))), s.scalar(select(func.count(Dish.id)))


def test_csv_with_other_column_names(tmp_path):
    (tmp_path / "restaurants.csv").write_text("restaurant_id,restaurant_name,city,lat,lng,avg_rating,pure_veg,cuisine,opening_time,closing_time,avg_prep_time\nR1,Asha's,Bangalore,12.9,77.6,4.4,yes,\"Jain, Chinese\",10:30 AM,11 PM,18\n,Nameless,Pune,,,,,,,,\n", encoding="utf-8")
    (tmp_path / "menu_items.csv").write_text("item_id,rest_id,item_name,price_inr,is_veg,is_jain,contains_egg,spice,allergen_info,in_stock\nD1,R1,Thali,₹220,true,false,false,Hot,\"milk;wheat\",true\nD2,R1,Pulao,150,true,true,false,mild,none,true\nD3,R1,Cake,90,true,false,true,none,,true\nD4,R1,Broken,abc,true,false,false,,,true\nD5,R9,Orphan,10,true,false,false,,,true\nD6,R1,Kebab,300,false,false,false,medium,unknown,false\n", encoding="utf-8")
    r, d, rep = load(tmp_path)
    assert (r, d) == (1, 4) and len(rep.skipped) == 3
    with session_scope() as s:
        by = {x.external_id: x for x in s.scalars(select(Dish))}
        shop = s.scalar(select(Restaurant))
        assert shop.city == "Bengaluru" and shop.closes_at.hour == 23 and shop.is_pure_veg and [c.name for c in shop.cuisines] == ["Chinese", "Jain"]
        assert [a.code for a in by["D1"].allergens] == ["dairy", "gluten"] and by["D1"].allergens_known and by["D1"].spice_level == 3
        assert by["D2"].diet_type == "jain" and by["D2"].allergens_known and not by["D2"].allergens
        assert by["D3"].diet_type == "egg" and not by["D3"].allergens_known   # blank is unknown, not safe
        assert by["D6"].diet_type == "nonveg" and not by["D6"].allergens_known and not by["D6"].is_available


def test_nested_json_and_reimport(tmp_path):
    data = [{"id": 7, "name": "Nest", "location": {"lat": 19.0, "lng": 72.8}, "city": "Mumbai", "menu": [{"id": 1, "name": "Dosa", "price": 99.5, "diet": "Vegetarian", "allergens": []}, {"id": 2, "name": "Fish", "price": 200, "diet": "non-veg", "allergens": None}]}]
    f = tmp_path / "data.json"
    f.write_text(json.dumps({"restaurants": data}), encoding="utf-8")
    load(tmp_path)
    load(tmp_path)
    assert counts() == (1, 2)
    data[0]["menu"] = [{**data[0]["menu"][0], "price": 120}]
    f.write_text(json.dumps({"restaurants": data}), encoding="utf-8")
    load(tmp_path)
    with session_scope() as s:
        by = {x.external_id: x for x in s.scalars(select(Dish))}
        assert by["1"].price == 120 and by["2"].is_available is False


def test_column_override(tmp_path):
    (tmp_path / "restaurants.json").write_text(json.dumps([{"restaurant_id": "A", "name": "X", "city": "Pune"}]), encoding="utf-8")
    (tmp_path / "dishes.json").write_text(json.dumps([{"dish_id": "1", "restaurant_id": "A", "name": "Y", "price": 1, "offer_price": 80}]), encoding="utf-8")
    load(tmp_path, **{"dish.price": "offer_price"})
    with session_scope() as s:
        assert s.scalar(select(Dish.price)) == 80


def test_zip_slip_is_refused(tmp_path):
    z = tmp_path / "x.zip"
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("../evil.json", "[]")
    with pytest.raises(SystemExit, match="Unsafe"):
        unpack(z, tmp_path / "out")


def test_official_files_import_completely_and_repeatably():
    assert official_path().exists(), "the official dataset is missing from dataset/"
    raw = json.loads((DATASET / "dishes.json").read_text("utf-8"))
    for _ in range(2):  # the second run updates, it never duplicates
        r, d, rep = load(DATASET)
        assert (r, d) == (120, 3000) == counts() and not rep.skipped
    with session_scope() as s:
        rows = {ext: (rest, name, price, jain) for ext, rest, name, price, jain in s.execute(
            select(Dish.external_id, Restaurant.external_id, Dish.name, Dish.price, Dish.diet_type).join(Restaurant))}
    for x in raw:  # every dish kept its restaurant, name, price and diet
        kind = "jain" if x["jain_friendly"] and x["veg_type"] == "veg" else x["veg_type"]
        assert rows[x["id"]] == (x["restaurant_id"], x["name"], x["price"], kind), x["id"]


def test_invented_data_in_a_subfolder_is_ignored(tmp_path):
    for folder, name in ((tmp_path, "Real"), (tmp_path / "dev_seed", "Invented")):
        folder.mkdir(exist_ok=True)
        (folder / "restaurants.json").write_text(json.dumps([{"id": "R1", "name": name, "city": "Pune"}]), encoding="utf-8")
    assert [r["name"] for t in discover(tmp_path).values() for r in t] == ["Real"]
