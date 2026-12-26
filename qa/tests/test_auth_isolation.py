import pytest
from helpers import *
from cases import SAFE

@pytest.mark.parametrize("header", [None, "Bearer not-a-token", "Bearer", "Basic abc",
                                    "Bearer eyJhbGciOiJub25lIn0.eyJzdWIiOiIxIn0."])
def test_bad_credentials_rejected(api, user, header):
    assert api.call("me", user()).is_success      # control: proves the route exists
    r = api.call("me", headers={"Authorization": header} if header is not None else {})
    assert r.status_code in (401, 403)

@pytest.mark.parametrize("diet", ["veg", "jain", "eggetarian", "nonveg"])
def test_eval_token_contract(api, user, diet):
    one, two = user(diet=diet, allergens=["peanut"]), user(diet=diet)
    assert isinstance(one, str) and one and one != two
    assert api.call("me", one).is_success

@pytest.mark.parametrize("bad", [{"diet": "carnivore"}, {"allergens": "peanut"}, {"budget": -1}])
def test_eval_token_rejects_bad_input(api, user, bad):
    user()
    args = {"diet": "veg", "allergens": [], "city": "Pune", "budget": 500, **bad}
    assert api.call("eval_token", **args).status_code in (400, 422)

def test_cart_isolation(api, user):
    a, b = user(), user()
    add(api, a, SAFE)
    assert cart(api, a) and cart(api, b) == {}

def test_order_isolation_and_cross_user_cancel(api, user):
    a, b = user(), user()
    add(api, a, SAFE)
    r = place(api, a, preview(api, a))
    assert r.is_success, r.text
    oid = api.field("order_place", r.json(), "order_id")
    assert oid in order_ids(api, a) and oid not in order_ids(api, b)
    assert api.call("order_get", b, order_id=oid).status_code in (403, 404)
    status = api.field("order_get", api.ok("order_get", a, order_id=oid), "status")
    assert api.call("order_cancel", b, order_id=oid).status_code in (403, 404)
    assert api.field("order_get", api.ok("order_get", a, order_id=oid), "status") == status
