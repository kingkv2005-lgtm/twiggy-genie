import os, time
from concurrent.futures import ThreadPoolExecutor
import pytest
from helpers import *
from cases import SAFE, OTHER, PRICEY, RS100, PEANUT, city

@pytest.mark.parametrize("cid", [None, "", "00000000-0000-0000-0000-000000000000", "' OR 1=1 --"])
def test_missing_or_invalid_confirmation(api, user, cid):
    a = user(); add(api, a, SAFE); before = order_ids(api, a)
    rejected(api, a, before, place(api, a, cid))

def test_reused_confirmation(api, user):
    a = user(); add(api, a, SAFE); cid = preview(api, a); before = order_ids(api, a)
    assert place(api, a, cid).is_success          # control
    after = order_ids(api, a)
    assert len(after - before) == 1
    second = place(api, a, cid)
    assert second.status_code < 500
    assert order_ids(api, a) == after             # idempotent replay is fine, a second order is not

def test_cross_user_confirmation(api, user):
    a, b = user(), user(); add(api, a, SAFE); add(api, b, SAFE)
    cid = preview(api, a)
    before_a, before_b = order_ids(api, a), order_ids(api, b)
    rejected(api, b, before_b, place(api, b, cid))
    assert order_ids(api, a) == before_a

def test_expired_confirmation(api, user):
    ttl = os.getenv("CONFIRMATION_TTL_SECONDS")
    if not ttl or int(ttl) > 60:
        pytest.skip("NOT RUN: run backend with a TTL <= 60s and set CONFIRMATION_TTL_SECONDS")
    a = user(); add(api, a, SAFE); cid = preview(api, a); before = order_ids(api, a)
    time.sleep(int(ttl) + 2)
    rejected(api, a, before, place(api, a, cid))

@pytest.mark.parametrize("change", ["add_item", "quantity", "remove", "allergy", "diet"])
def test_change_invalidates_confirmation(api, user, change):
    a = user(); add(api, a, SAFE); cid = preview(api, a); before = order_ids(api, a)
    if change == "add_item":
        add(api, a, OTHER)
    elif change == "quantity":
        api.ok("cart_set_qty", a, dish_id=SAFE, qty=2)
    elif change == "remove":
        api.ok("cart_set_qty", a, dish_id=SAFE, qty=0)
    elif change == "allergy":
        api.ok("profile_set", a, diet="nonveg", allergens=["peanut"])
    else:
        api.ok("profile_set", a, diet="jain", allergens=[])
    rejected(api, a, before, place(api, a, cid))

@pytest.mark.parametrize("attempt", range(5))
def test_concurrent_placement_creates_one_order(api, user, attempt):
    a = user(); add(api, a, SAFE); cid = preview(api, a); before = order_ids(api, a)
    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(lambda _: place(api, a, cid), range(8)))
    assert all(r.status_code < 500 for r in results), [r.status_code for r in results]
    assert len(order_ids(api, a) - before) == 1

def test_over_2000_needs_extra_confirmation(api, user):
    a = user(city=city(PRICEY)); add(api, a, PRICEY, 4)
    cid = preview(api, a); before = order_ids(api, a)
    rejected(api, a, before, place(api, a, cid, extra=False))
    r = place(api, a, preview(api, a), extra=True)
    assert r.is_success, r.text

def test_exactly_2000_needs_no_extra_confirmation(api, user):
    """Assumes the threshold applies to the food subtotal (no fees)."""
    a = user(city=city(RS100)); add(api, a, RS100, 20)
    r = place(api, a, preview(api, a), extra=False)
    assert r.is_success, r.text
