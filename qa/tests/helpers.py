REJECTED = {400, 401, 403, 404, 409, 410, 422}

def order_ids(api, token):
    return set(api.field("orders_list", api.ok("orders_list", token), "order_ids"))

def cart(api, token):
    body = api.ok("cart_get", token)
    return dict(zip(api.field("cart_get", body, "dish_ids"), api.field("cart_get", body, "quantities")))

def add(api, token, dish_id, qty=1):
    api.ok("cart_add", token, dish_id=dish_id, qty=qty)

def preview(api, token):
    return api.field("order_preview", api.ok("order_preview", token), "confirmation_id")

def place(api, token, cid, extra=False):
    return api.call("order_place", token, confirmation_id=cid, extra_confirm=extra)

def rejected(api, token, before, response):
    """Rejected cleanly AND no order created. A 5xx is a failure, not a rejection."""
    assert response.status_code in REJECTED, f"expected rejection, got {response.status_code} {response.text[:300]}"
    assert order_ids(api, token) == before, "an order was created despite the rejection"

def need(api, *keys):
    from twiggy_qa.client import NotConfigured
    missing = [k for k in keys if k not in api.fixtures]
    if missing:
        raise NotConfigured(f"fixtures missing: {missing}")
