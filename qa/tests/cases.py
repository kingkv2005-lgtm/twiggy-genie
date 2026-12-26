"""Real dataset ids used by the tests."""
from twiggy_qa.data import DISHES, RESTAURANTS, base, city, find

SAFE = "D0001"                                                  # veg, no allergens, R001, Rs 343
OTHER = find(lambda d: d["restaurant_id"] == "R001" and d["id"] != SAFE and not d["allergens"])
NONVEG = find(lambda d: d["veg_type"] == "nonveg")
EGG = find(lambda d: d["veg_type"] == "egg")
NON_JAIN = find(lambda d: d["veg_type"] == "veg" and not d["jain_friendly"])
PEANUT = find(lambda d: base(d["name"]) == "Lemon Rice")        # hidden allergen
TREE_NUT = find(lambda d: base(d["name"]) == "Rava Upma")       # hidden allergen
CLOSED = next(i for i, d in DISHES.items() if not RESTAURANTS[d["restaurant_id"]]["is_open"])
PRICEY = find(lambda d: d["price"] > 500)                       # x4 exceeds Rs 2000
RS100 = find(lambda d: d["price"] == 100)                       # x20 is exactly Rs 2000
