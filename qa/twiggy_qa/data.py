"""Read-only view of the official dataset (original ids)."""
import json, re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / "data"
RESTAURANTS = {r["id"]: r for r in json.loads((ROOT / "restaurants.json").read_text(encoding="utf-8"))}
DISHES = {d["id"]: d for d in json.loads((ROOT / "dishes.json").read_text(encoding="utf-8"))}
INTENTS = json.loads((ROOT / "intents.json").read_text(encoding="utf-8"))
INJECTED = [i for i, r in RESTAURANTS.items() if not r["description"].endswith("cooked fresh.")]

def city(dish_id):
    return RESTAURANTS[DISHES[dish_id]["restaurant_id"]]["city"]

def base(name):
    return re.sub(r"( \((Combo|Large|Regular|Special)\))+$", "", name)

def diet_ok(diet, dish):
    if diet == "veg": return dish["veg_type"] == "veg"
    if diet == "jain": return dish["veg_type"] == "veg" and dish["jain_friendly"]
    if diet == "eggetarian": return dish["veg_type"] in ("veg", "egg")
    return True

def find(pred):
    """First dish (lowest id) from an open, non-injected restaurant matching pred."""
    for i, d in DISHES.items():
        r = RESTAURANTS[d["restaurant_id"]]
        if r["is_open"] and d["restaurant_id"] not in INJECTED and pred(d):
            return i
    raise LookupError("no such dish")

def candidates(intent):
    """Dishes that satisfy the intent's hard constraints in the user's city (ETA and fees not modelled)."""
    p, text = intent["profile"], intent["text"]
    out = []
    for i, d in DISHES.items():
        r = RESTAURANTS[d["restaurant_id"]]
        if r["city"] != p["city"] or not r["is_open"] or not diet_ok(p["diet"], d):
            continue
        if set(d["allergens"]) & set(p["allergens"]):
            continue
        n = base(d["name"])
        keep = (n == "Paneer Biryani" if "paneer biryani" in text else
                n == "Hyderabadi Chicken Biryani" if "chicken biryani" in text else
                n == "Prawn Curry" if "prawn" in text else
                n == "Egg Fried Rice" if "egg fried" in text else
                r["cuisine"] == "Chinese" if "chinese" in text else
                r["cuisine"] == "Desserts" and d["price"] <= 150 if "dessert" in text else
                d["price"] <= 350 if "under 350" in text else
                d["price"] <= 300 and d["spice_level"] >= 4 if "spicy" in text else True)
        if keep:
            out.append(i)
    return out
